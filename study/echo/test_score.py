"""Tests of score.py. Fixtures are hand-made states, never engine trajectories.

    OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 TMPDIR=... python -B study/echo/test_score.py -v

The end-to-end case writes about 1.1 GB under TMPDIR and removes it afterwards.
"""
import contextlib
import hashlib
import importlib.util
import io
import json
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("echo_score", HERE / "score.py")
S = importlib.util.module_from_spec(spec)
spec.loader.exec_module(S)
ARC = S.load_archive()
TURN = S.ROOT / "study/turn/results/runs/102"


def mask3():
    m = np.zeros((128, 128), bool)
    m[0, :3] = True
    return m


def body(density, second=(0, 0, 0), third=(0, 0, 0)):
    """Three pixels with the given densities and shares of channels 1 and 2."""
    a = np.zeros((3, 128, 128))
    d, f, g = (np.array(v, float) for v in (density, second, third))
    a[0, 0, :3], a[1, 0, :3], a[2, 0, :3] = d * (1 - f - g), d * f, d * g
    return a


class Rules(unittest.TestCase):
    """Stage 2 verdicts on three-pixel cores. self (2,1,1), retained (1,1,2)."""

    def setUp(self):
        self.masks = {4: mask3(), 5: mask3()}
        self.w = {i: mask3() / 3 for i in (4, 5)}
        me, ret = body((2, 1, 1)), body((1, 1, 2), (.5, .5, .5))
        arm = {"self": me, "retained": ret, "echo": ret, "tiny": ret, "reverse": me, "shuffle": me}
        self.arms = {(h, a): {"late": np.stack([x] * 5)} for h in S.HOSTS for a, x in arm.items()}

    def run_rule(self):
        return S.restoration(self.arms, self.w, self.masks)

    def test_success(self):
        r = self.run_rule()
        self.assertEqual((r["status"], r["restored"]), ("restored", True))
        self.assertEqual(r["checks_close"]["echo"], {"density": 20, "mix": 20})

    def test_one_sided_miss_in_one_measure_fails(self):
        self.arms["ccw", "echo"]["late"][3] = body((1, 1, 2))        # density there, mix not
        r = self.run_rule()
        self.assertEqual(r["status"], "echo_does_not_restore")
        self.assertEqual(r["checks_close"]["echo"], {"density": 20, "mix": 18})

    def test_exact_half_counts_and_just_beyond_does_not(self):
        q = (.25, .25, .25)          # mix: .25 from retained, .5 from self, pair .5 apart
        self.arms["cw", "echo"]["late"][:] = body((2, 1, 5), q, q)    # density .125 of .25
        r = self.run_rule()
        rows = [v for v in r["values"] if v["arm"] == "echo" and v["host"] == "cw"]
        self.assertEqual(({v["ratio"] for v in rows}, r["status"]), ({0.5}, "restored"))
        for beyond, measure in ((body((2, .99, 5), q, q), "density"),
                                (body((2, 1, 5), (.24, .24, .24), q), "mix")):
            self.arms["cw", "echo"]["late"][0] = beyond
            r = self.run_rule()
            self.assertEqual(r["status"], "echo_does_not_restore")
            self.assertEqual(r["checks_close"]["echo"][measure], 18)

    def test_sham_false_positive(self):
        self.arms.update({(h, "shuffle"): self.arms[h, "retained"] for h in S.HOSTS})
        self.assertEqual(self.run_rule()["status"], "not_specific_a_sham_also_restores")

    def test_tiny_and_weak_reference_are_separate(self):
        self.arms["cw", "tiny"] = self.arms["cw", "self"]
        self.assertEqual(self.run_rule()["status"], "restoration_lost_under_tiny_disturbance")
        self.arms["ccw", "retained"]["late"][2] = body((2, 1, 1), (.5, .5, .5))
        r = self.run_rule()
        self.assertEqual((r["status"], r["readable"]), ("unreadable_weak_reference", False))
        self.assertEqual({v["measure"] for v in r["weak_reference_checks"]}, {"density"})

    def test_empty_weighted_pixel_is_refused(self):
        self.arms["cw", "echo"]["late"][0] = body((0, 1, 1))
        with self.assertRaises(S.Invalid):
            self.run_rule()


class Gate(unittest.TestCase):
    def setUp(self):
        self.masks = {i: mask3() for i in range(7)}
        cw, ccw = body((2, 1, 1)), body((1, 1, 2), (.5, .5, .5))
        self.arms = {}
        for h, me, op in (("cw", cw, ccw), ("ccw", ccw, cw)):
            for a in S.ARMS[1]:
                x = me if a in ("self", "upper", "lower") else op
                self.arms[h, a] = {"late": np.stack([x] * 5), "start": (me,)}

    def test_pass_and_diagnostics_do_not_gate(self):
        g = S.gate_metrics(self.arms, self.masks)
        self.assertTrue(g["references_separated"])
        self.assertEqual(g["arm_all_closer_to_opposite"],
                         {"full": True, "upper": False, "lower": False, "both": True, "tiny": True})

    def test_one_host_one_time_one_region_tie_fails(self):
        self.arms["ccw", "both"]["late"][4] = body((3, 2, 3))     # equally far from both
        g = S.gate_metrics(self.arms, self.masks)
        self.assertFalse(g["arm_all_closer_to_opposite"]["both"])
        self.assertTrue(g["arm_all_closer_to_opposite"]["full"])

    def test_separation_boundary_is_inclusive(self):
        with mock.patch.object(S, "SEP_GATE", 0.25):
            self.assertTrue(S.gate_metrics(self.arms, self.masks)["references_separated"])
        with mock.patch.object(S, "SEP_GATE", np.nextafter(0.25, 1)):
            self.assertFalse(S.gate_metrics(self.arms, self.masks)["references_separated"])


class Archive(unittest.TestCase):
    """Real saved fixed controls of world 102. Nothing is advanced beyond one replay step."""

    def test_full_and_self_starts_match_prior_captures(self):
        for h in S.HOSTS:
            host, donor = ARC["hosts"][h]["A"], ARC["hosts"][S.other(h)]["A"]
            with np.load(TURN / f"{h}_swap_hold.npz") as z:
                swap = z["A0"]
            want, _ = S.stage1_start(host, donor, "full")
            self.assertTrue((np.abs(want - swap) <= S.START_TOL * host.sum(0)).all())
            both, exact = S.stage1_start(host, donor, "both")
            union = S.disks()[0] | S.disks()[1]
            self.assertTrue(S.same(both[:, ~union], host[:, ~union]))
            self.assertTrue(exact[~union].all())

    def test_controls_are_constructible_on_prior_endpoints(self):
        arms = {}
        for h in S.HOSTS:
            a = ARC["hosts"][h]["A"]
            for arm, old in (("self", "self"), ("both", "swap")):
                with np.load(TURN / f"{h}_{old}_hold.npz") as z:
                    rho = z["body"][-1]
                s = a.sum(0)
                arms[h, arm] = {"end": (a * (rho / np.where(s > 0, s, 1)),)}
        new, facts = S.controls(arms, ARC["masks"])
        self.assertEqual(len(facts), 10)
        self.assertLess(max(v["abs_cosine"] for v in facts.values()), S.COS_MAX)
        for h in S.HOSTS:
            for i in S.CORES:
                m = ARC["masks"][i]
                self.assertTrue(S.same(new[h]["echo"][:, m], arms[h, "self"]["end"][0][:, m]))

    def test_one_step_replay_of_a_prior_capture(self):
        h = ARC["hosts"]["cw"]
        with np.load(TURN / "cw_self_hold.npz") as z:
            a0, a1 = z["A0"], z["A1"]
        eng = S._module("replay_t", "study/loop_body_map/independent/replay.py").Engine()
        got = eng.step(a0, h["G"], h["F"], eng.cue(ARC["M"]))[0]
        self.assertLessEqual(np.abs(got - a1).max(), S.REPLAY_TOL)


# ------------------------------- end to end -------------------------------
def write(runs, stage, host, arm, start, late):
    """Sample 0 is `start`; every later sample holds `late` (A, G, F)."""
    A, G, F = (np.repeat(late[k][None], len(S.T), 0) for k in range(3))
    A[0], G[0], F[0] = start
    p = runs / f"s{stage}" / f"{host}_{arm}.npz"
    p.parent.mkdir(exist_ok=True)
    np.savez(p, t=np.array(S.T, "<i8"), A=A, G=G, F=F, low=np.zeros(len(S.T) - 1))
    seal(p, stage, host, arm)


def seal(p, stage, host, arm, **change):
    with np.load(p) as z:
        a, g, f = z["A"], z["G"], z["F"]
    meta = {"schema": "echo-v1", "seed": 102, "stage": stage, "host": host, "arm": arm,
            "lane": S.ARMS[stage].index(arm), "steps": 12000, "valid": True, "seconds": 1.0,
            "map_sha256": ARC["map_sha"], "start_sha256": S.digest(a[0], g[0], f[0]),
            "end_sha256": S.digest(a[-1], g[-1], f[-1]),
            "npz_sha256": hashlib.sha256(p.read_bytes()).hexdigest()}
    p.with_suffix(".json").write_text(json.dumps({**meta, **change}))


def cli(runs, stage, out):
    with contextlib.redirect_stdout(io.StringIO()):
        code = S.main(["--stage", str(stage), "--runs", str(runs), "--out", str(out)])
    return code, json.loads(out.read_text())


class EndToEnd(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="echo-score-"))
        cls.addClassCleanup(shutil.rmtree, cls.tmp)
        runs = cls.runs = cls.tmp / "runs"
        runs.mkdir()
        ends = {}
        for h in S.HOSTS:
            me, op = ARC["hosts"][h], ARC["hosts"][S.other(h)]
            for arm in S.ARMS[1]:
                a0 = S.stage1_start(me["A"], op["A"], arm)[0]
                late = op["A"] * (a0.sum() / op["A"].sum()) if arm in ("full", "both", "tiny") else a0
                write(runs, 1, h, arm, (a0, me["G"], me["F"]), (late, me["G"], me["F"]))
                ends[h, arm] = {"end": (late, me["G"], me["F"])}
        code, gate = cli(runs, 1, runs / "gate.json")
        assert code == 0 and gate["proceed"], gate["reason"]
        new, _ = S.controls(ends, ARC["masks"])
        cores = ARC["masks"][4] | ARC["masks"][5]
        checker = 1 + 0.2 * (-1.0) ** np.indices((128, 128)).sum(0)
        for h in S.HOSTS:
            me = ARC["hosts"][h]
            own = ends[h, "self"]["end"][0]
            changed = np.where(cores, own[[1, 0, 2]] * checker, own)
            changed *= own.sum() / changed.sum()
            for arm in S.ARMS[2]:
                start = ((ends[h, "self" if arm == "self" else "both"]["end"])
                         if arm in ("self", "retained") else (new[h][arm], me["G"], me["F"]))
                if arm in ("retained", "echo", "tiny"):
                    late = changed * (start[0].sum() / changed.sum())
                else:
                    late = own * (start[0].sum() / own.sum())
                write(runs, 2, h, arm, start, (late, me["G"], me["F"]))

    @contextlib.contextmanager
    def tampered(self, stage, host, arm):
        p = self.runs / f"s{stage}" / f"{host}_{arm}.npz"
        keep = p.read_bytes(), p.with_suffix(".json").read_bytes()
        try:
            yield p
        finally:
            p.write_bytes(keep[0])
            p.with_suffix(".json").write_bytes(keep[1])

    def refuse(self, stage, word):
        out = Path(tempfile.mkdtemp(dir=self.tmp)) / "o.json"
        code, r = cli(self.runs, stage, out)
        self.assertEqual((code, r["valid"], r["proceed"]), (1, False, False))
        self.assertIn(word, r["reason"])
        self.assertNotIn(str(self.tmp), r["reason"])

    def edit(self, p, key, index, stage, host, arm, value=None):
        with np.load(p) as z:
            d = {k: z[k] for k in z.files}
        d[key][index] = np.nextafter(d[key][index], np.inf) if value is None else value
        np.savez(p, **d)
        seal(p, stage, host, arm)

    def test_1_pass_is_deterministic_and_reports_values(self):
        a, b = self.tmp / "a.json", self.tmp / "b.json"
        (code, r), _ = cli(self.runs, 2, a), cli(self.runs, 2, b)
        self.assertEqual((code, r["valid"], r["reason"], r["restored"]), (0, True, "restored", True))
        self.assertEqual(a.read_bytes(), b.read_bytes())
        self.assertNotIn(str(self.tmp), a.read_text())
        self.assertEqual(cli(self.runs, 1, self.tmp / "g.json")[1], r["gate"])
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(S.main(["--stage", "2", "--runs", str(self.runs), "--out", str(a)]), 2)

    def test_tamper_hash_and_sidecar(self):
        with self.tampered(1, "cw", "upper") as p:
            p.write_bytes(p.read_bytes() + b"x")
            self.refuse(1, "npz_sha256")
        for change in ({"seconds": 0}, {"lane": 0}, {"valid": 1}, {"seed": 101}):
            with self.tampered(1, "cw", "upper") as p:
                seal(p, 1, "cw", "upper", **change)
                self.refuse(1, "sidecar")

    def test_tamper_initial_state_clock_and_drift(self):
        cell = (0,) + tuple(int(v) for v in np.argwhere(ARC["masks"][0])[0])
        for key, index, value, word in (("A", (0,) + cell, None, "changed where it must not"),
                                        ("G", (0, 0, 0, 0), None, "starting G or F"),
                                        ("t", 1, 2, "sample times"),
                                        ("F", (9, 0, 0), 1.0, "mass drift"),
                                        ("A", (9,) + cell, np.nan, "not finite")):
            with self.tampered(1, "ccw", "both") as p:
                self.edit(p, key, index, 1, "ccw", "both", value)
                self.refuse(1, word)

    def test_tamper_stage2_parent_and_controls(self):
        with self.tampered(2, "cw", "retained") as p:
            self.edit(p, "F", (0, 0, 0), 2, "cw", "retained")
            self.refuse(2, "bit-exact")
        with self.tampered(2, "cw", "tiny") as p:
            with self.tampered(2, "cw", "echo") as q:
                p.write_bytes(q.read_bytes())               # echo passed off as tiny
                seal(p, 2, "cw", "tiny")
                self.refuse(2, "tiny")
        with self.tampered(2, "ccw", "shuffle") as p:
            with np.load(p) as z:
                d = {k: z[k] for k in z.files}
            d["A"][0] = d["A"][-1]                          # no edit at all
            np.savez(p, **d)
            seal(p, 2, "ccw", "shuffle")
            self.refuse(2, "shuffle")

    def test_scientific_stop_is_a_valid_exit_zero(self):
        with self.tampered(1, "cw", "both") as p:
            me = ARC["hosts"]["cw"]
            with np.load(p) as z:
                a0 = z["A"][0]
            write(self.runs, 1, "cw", "both", (a0, me["G"], me["F"]), (a0, me["G"], me["F"]))
            code, r = cli(self.runs, 1, self.tmp / "stop.json")
            self.assertEqual((code, r["valid"], r["proceed"], r["reason"]),
                             (0, True, False, "effect_not_recovered: both"))
            self.refuse(2, "recomputed gate")

    def test_replay_refuses_states_that_are_not_one_step_apart(self):
        out = self.tmp / "replay.json"
        with contextlib.redirect_stdout(io.StringIO()):
            code = S.main(["--stage", "1", "--runs", str(self.runs), "--out", str(out), "--replay"])
        self.assertEqual(code, 1)
        self.assertIn("does not replay", json.loads(out.read_text())["reason"])

    def test_missing_extra_and_missing_gate(self):
        extra = self.runs / "s1" / "x.npz"
        extra.write_bytes(b"")
        self.refuse(1, "unexpected")
        extra.unlink()
        gate = self.runs / "gate.json"
        gate.rename(self.tmp / "held")
        try:
            self.refuse(2, "gate.json")
        finally:
            (self.tmp / "held").rename(gate)


if __name__ == "__main__":
    unittest.main()
