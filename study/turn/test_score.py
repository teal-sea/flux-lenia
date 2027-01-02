"""Tests on archived starts and made-up pictures only: python -B study/turn/test_score.py"""
import contextlib
import copy
import importlib.util
import io
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("turn_score", HERE / "score.py")
S = importlib.util.module_from_spec(spec)
spec.loader.exec_module(S)

START = "study/loop_body_map/results/runs/{}/start.npz"
with np.load(S.ROOT / START.format(106)) as z:
    A106 = np.array(z["A"])
HOME = A106.sum(axis=0)
PLUS, MINUS = S.roll(HOME, (12, 12)), S.roll(HOME, (-12, -12))
RULER = S.Ruler(HOME, S.MAIN)
EDIT, HOST = "directional_change_with_edit", "directional_change_with_host"
ROWS = np.arange(128)[:, None]


def reads(*pictures):
    """25 readings; the last picture fills the rest."""
    r = [RULER.read(S.ranked(b), b) for b in pictures]
    return r + [r[-1]] * (25 - len(r))


STAY = reads(HOME)


def call(*pictures, hold=STAY):
    return S.exit_of(reads(*pictures), hold)


def table(self_cw, self_ccw, swap_cw, swap_ccw, flat_cw=0, flat_ccw=0):
    """A healthy, stable world with the given fork calls."""
    out = {}
    for h, a, b, f in (("cw", self_cw, swap_cw, flat_cw), ("ccw", self_ccw, swap_ccw, flat_ccw)):
        out[h] = {f"{m}_{p}": 0 for m, p in S.ARMS}
        out[h].update(self_fork=a, tiny_self_fork=a, swap_fork=b, tiny_swap_fork=b, flat_fork=f,
                      self_plus=1, self_minus=-1)
    return out


def judged(calls, beyond=None):
    return S.judge(calls, beyond or {h: {k: float(v) for k, v in c.items()}
                                     for h, c in calls.items()})


class Exits(unittest.TestCase):
    def test_known_shift_both_ways_and_home(self):
        self.assertEqual(call(HOME, PLUS)["call"], 1)
        self.assertEqual(call(HOME, PLUS)["sustained_from_sample"], 1)
        self.assertEqual(call(HOME, MINUS)["call"], -1)
        self.assertEqual(call(HOME)["call"], 0)

    def test_shift_across_the_periodic_edge(self):
        for by in ((64, 0), (0, 64), (50, 70)):
            ruler = S.Ruler(S.roll(HOME, by), S.MAIN)
            b = S.roll(PLUS, by)
            self.assertAlmostEqual(ruler.read(S.ranked(b), b)["lead"][0],
                                   reads(PLUS)[0]["lead"][0], places=12)

    def test_window_sum_wraps(self):
        x = np.random.default_rng(2).random((128, 128))
        near = S.nearby(x)
        for i, j in ((0, 0), (5, 120), (127, 64)):
            rows, cols = np.arange(i - 16, i + 16) % 128, np.arange(j - 16, j + 16) % 128
            self.assertAlmostEqual(near[i, j], x[np.ix_(rows, cols)].sum(), places=9)

    def test_real_deformed_bodies(self):
        missed = []
        for arm in ("home", "cw", "ccw"):
            with np.load(S.ROOT / f"study/theseus/results/runs/106/{arm}.npz") as z:
                A, off = z["gate_A"], z["offsets"][32::32]
            for stop, (a, o) in enumerate(zip(A, off)):
                b = S.roll(a.sum(axis=0), (-int(o[0]), -int(o[1])))
                hold = reads(b)
                for sign in (1, -1):
                    got = call(S.roll(b, (12 * sign, 12 * sign)), hold=hold)["call"]
                    self.assertNotEqual(got, -sign)
                    if got == 0:
                        missed.append((arm, stop, sign))
                self.assertEqual(call(b, hold=hold)["call"], 0)
        # The weak spot named in PROTOCOL.md. Every other real body is called, both ways.
        self.assertEqual(missed, [("cw", 3, -1), ("cw", 4, -1)])

    def test_split_blend_tear_and_halfway_are_not_exits(self):
        bad = {"even blend": (PLUS + MINUS) / 2, "70% blend": .7 * PLUS + .3 * MINUS,
               "part left home": .7 * PLUS + .3 * HOME, "even tear": np.where(ROWS < 64, PLUS, MINUS),
               "70% tear": np.where(ROWS < 90, PLUS, MINUS), "halfway": S.roll(HOME, (6, 6)),
               "scrambled": np.random.default_rng(1).permutation(HOME.ravel()).reshape(128, 128)}
        for name, b in bad.items():
            got = call(b)
            self.assertEqual(got["call"], 0, name)
            self.assertTrue(got["failed"], name)
        # A sign or a lead alone would have called this one.
        self.assertGreater(call(bad["70% blend"])["late"]["lead"], S.LEAD)

    def test_must_last_the_whole_window(self):
        path = [PLUS] * 25
        path[22] = HOME
        self.assertEqual(call(*path)["call"], 0)
        self.assertEqual(call(*[HOME] * 21, PLUS)["call"], 0)
        self.assertEqual(call(*[HOME] * 20, PLUS)["call"], 1)

    def test_drift_is_not_an_exit(self):
        got = call(PLUS, hold=reads(PLUS))
        self.assertEqual((got["call"], got["failed"], got["beyond_hold"]), (0, ["beyond_hold"], 0.0))
        self.assertEqual(S.exit_of(reads(PLUS))["call"], 1)   # a wandering hold shows as an exit

    def test_near_tie_is_strict(self):
        r = {"home": 0.0, "match": [0.6, 0.4], "side": 0.2, "lead": [0.2, -0.2],
             "clean": [0.8, 0.2], "whole": [0.65, 0.35]}
        zero = {**r, "side": 0.0}
        self.assertEqual(S.exit_of([r] * 25, [zero] * 25)["call"], 1)
        for key in ("lead", "clean", "whole"):
            low = copy.deepcopy(r)
            low[key][0] = np.nextafter(low[key][0], 0)
            self.assertEqual(S.exit_of([low] * 25, [zero] * 25)["failed"], [key])


class Worlds(unittest.TestCase):
    def test_turn_and_its_near_misses(self):
        good = judged(table(1, -1, -1, 1))
        self.assertTrue(good["turn_candidate"])
        self.assertEqual(good["flat"], "flat falls short")
        self.assertTrue(judged(table(-1, 1, 1, -1))["turn_candidate"])
        for name, t in {"nothing traded": (1, -1, 1, -1), "one way": (1, -1, -1, -1),
                        "donor stalls": (1, -1, -1, 0), "all one side": (1, 1, 1, 1),
                        "no native split": (1, 1, -1, -1), "one native stall": (1, 0, 0, 1),
                        "nothing leaves": (0, 0, 0, 0)}.items():
            got = judged(table(*t))
            self.assertFalse(got["turn_candidate"], name)
            self.assertEqual(got["flat"], "not asked", name)
        self.assertTrue(judged(table(1, -1, -1, -1))["one_way"])
        self.assertFalse(judged(table(1, 1, -1, -1))["reciprocal"])

    def test_health_and_tiny_block_a_candidate(self):
        for h, arm, value in (("cw", "self_plus", 0), ("ccw", "self_minus", 1),
                              ("cw", "self_hold", 1), ("ccw", "tiny_swap_fork", 0),
                              ("cw", "tiny_self_fork", -1)):
            t = table(1, -1, -1, 1)
            t[h][arm] = value
            got = judged(t)
            self.assertTrue(got["reciprocal"])
            self.assertFalse(got["turn_candidate"], arm)
            self.assertEqual(S.status(got), "miss" if arm.startswith("tiny") else "unreadable")
        self.assertEqual(S.status(judged(table(0, 0, 0, 0))), "miss")

    def test_flat(self):
        self.assertEqual(judged(table(1, -1, -1, 1, -1, 1))["flat"], "flat also follows")
        self.assertEqual(judged(table(1, -1, -1, 1, -1, 0))["flat"], "mixed")
        t = table(1, -1, -1, 1)
        b = {h: {k: float(v) for k, v in c.items()} for h, c in t.items()}
        b["cw"]["flat_fork"] = -0.9   # misses the exit but responds almost as much
        self.assertEqual(judged(t, b)["flat"], "mixed")

    def test_continuous_contrasts(self):
        def at(self_cw, self_ccw, swap_cw, swap_ccw):
            return S.contrasts({"cw": {"self_fork": self_cw, "swap_fork": swap_cw},
                                "ccw": {"self_fork": self_ccw, "swap_fork": swap_ccw}}, "fork")
        c = at(.5, -.5, -.5, .5)
        self.assertEqual((c["swap"][EDIT], c["swap"][HOST]), (1, 0))
        self.assertEqual(c["swap"]["fraction_of_native"], {"cw": 1, "ccw": 1})
        c = at(.5, -.5, .5, -.5)
        self.assertEqual((c["swap"][EDIT], c["swap"][HOST]), (0, 1))
        c = at(.05, -.05, .02, .01)   # a miss still gives numbers, but no unstable ratio
        self.assertEqual(c["swap"]["fraction_of_native"], {"cw": None, "ccw": None})
        self.assertAlmostEqual(c["swap"][EDIT] + c["swap"][HOST],
                               c["native_difference"])

    def test_panel_counts_worlds(self):
        worlds = []
        for s in S.SEEDS:
            t = table(1, -1, -1, 1) if s == 106 else table(0, 0, 0, 0)
            if s == 108:
                t["cw"]["self_plus"] = 0
            p = judged(t)
            worlds.append({"seed": s, "calls": t, "primary": p, "status": S.status(p)})
        p = S.panel(worlds)
        self.assertEqual(p["turn_candidate"], [106])
        self.assertEqual((p["status_candidate"], p["status_unreadable"]), ([106], [108]))
        self.assertEqual(len(p["status_miss"]), 8)
        self.assertAlmostEqual(p["illustration_only"]["tail"], 1 - .875 ** 10)
        with self.assertRaises(S.Invalid):
            S.panel(worlds[:9])


class Exchange(unittest.TestCase):
    A = np.array([[2, 1, 1], [1, 2, 3], [0, 0, 0], [1, 1, 2], [1, 0, 0]], float).T[:, None]
    B = np.array([[0, 1, 1], [0, 0, 0], [1, 2, 3], [1, 1, 2], [0, 0, 1e-20]], float).T[:, None]

    def pair(self, new_a, new_b):
        arms = lambda a, b: {k: {"A0": v} for k, v in (("self_fork", a), ("swap_fork", b),
                                                       ("flat_fork", b), ("tiny_self_fork", a))}
        return S.check_pair({"cw": arms(self.A, new_a), "ccw": arms(self.B, new_b)})

    def test_by_hand(self):
        a, b = S.exchange(self.A, self.B)[0], S.exchange(self.B, self.A)[0]
        self.assertEqual(a[:, 0, 0].tolist(), [1, 1.5, 1.5])     # half traded, half kept
        self.assertEqual(b[:, 0, 0].tolist(), [1, .5, .5])
        for k in (1, 2, 3):                                      # empty donor, empty host, same mix
            self.assertEqual(a[:, 0, k].tolist(), self.A[:, 0, k].tolist())
        self.assertEqual(a[:, 0, 4].tolist(), [1, 0, 1e-20])     # a trace stays a trace
        got = self.pair(a, b)
        self.assertEqual(got["cell_residual_abs"], 0)
        self.assertAlmostEqual(got["reassigned_fraction"]["swap"]["cw"], 1 / 15)

    def test_wrong_exchanges_are_refused(self):
        def copy_all(a, b):
            h, d = a.sum(axis=0), b.sum(axis=0)
            return np.where(d > 0, h * b / np.where(d > 0, d, 1), a)
        a, b = S.exchange(self.A, self.B)[0], S.exchange(self.B, self.A)[0]
        with self.assertRaisesRegex(S.Invalid, "each channel in each cell"):
            self.pair(copy_all(self.A, self.B), copy_all(self.B, self.A))
        with self.assertRaisesRegex(S.Invalid, "not the shared-mass"):
            self.pair(self.A, self.B)      # conserves the pair, but nothing was traded
        a, b = a.copy(), b.copy()
        a[0, 0, 3] += 1e-13
        b[0, 0, 3] -= 1e-13
        with self.assertRaisesRegex(S.Invalid, "nothing to exchange"):
            self.pair(a, b)


# ------------------------------- files -------------------------------
def make_inputs(root):
    """A made-up outside world 99 that borrows the archived 106 start."""
    start = root / START.format(99)
    start.parent.mkdir(parents=True)
    shutil.copy(S.ROOT / START.format(106), start)
    base = root / "study/theseus/results/runs/99"
    base.mkdir(parents=True)
    for h, x in (("cw", "a"), ("ccw", "b")):
        (base / f"{h}.json").write_text(json.dumps({
            "seed": 99, "arm": h, "npz_sha256": x * 64, "start_sha256": S.file_sha(start),
            "map_sha256": S.SC.digest(S.RL.fixed_body_mirror(A106))}))


def make_arms(folder, root):
    """Channels carry the exit: the made-up creature follows its mix."""
    folder.mkdir(parents=True)
    source = S.load_source(99, True, root)
    cue = S.cues(source["M"])
    density = {"cw": HOME, "ccw": S.roll(HOME, (1, 0))}   # unequal cells, so excess mass exists
    shares = {"cw": np.array([.6, .3, .1]), "ccw": np.array([.2, .3, .5])}
    move = {"plus": (12, 12), "minus": (-12, -12)}
    own = {h: density[h] * shares[h][:, None, None] for h in S.HOSTS}
    for h in S.HOSTS:
        body0 = own[h].sum(axis=0)
        swap = S.exchange(own[h], own[S.OTHER[h]])[0]
        noise = np.random.default_rng(0).standard_normal(A106.shape)
        for m, p in S.ARMS:
            who = S.OTHER[h] if m in ("swap", "tiny_swap", "flat") else h
            A0 = swap if m in ("swap", "tiny_swap") else own[h]
            if m == "flat":
                A0 = body0 * (swap.sum(axis=(1, 2)) / swap.sum())[:, None, None]
            if m.startswith("tiny"):
                A0 = A0 * (1 + 1e-9 * noise)
                t = A0.sum(axis=0)
                A0 = A0 * np.divide(body0, t, out=np.ones_like(t), where=t > 0)
            sign = 1 if who == "cw" else -1
            by = move.get(p) or {"fork": (12 * sign,) * 2, "ramp": (12 * sign,) * 2,
                                 "cross": (-12 * sign, 12 * sign)}.get(p, (0, 0))
            if m == "flat":
                by = (0, 0)
            body = np.stack([body0] + [S.roll(body0, by)] * 24)
            name = f"{h}_{m}_{p}"
            np.savez(folder / f"{name}.npz", t=np.arange(25) * 10, body=body, A0=A0, A1=A0,
                     food=np.full(25, 5.0), low=np.zeros(24))
            side = {"schema": 1, "seed": 99, "host": h, "mix": m, "probe": p, "practice": True,
                    "interval": 10, "steps": 240, "seconds": 2.0, "steady_seconds": 1.0,
                    "npz_sha256": S.file_sha(folder / f"{name}.npz"),
                    "host_sha256": source["npz"][h], "donor_sha256": source["npz"][S.OTHER[h]],
                    "start_sha256": source["start"], "state_sha256": S.SC.digest(A0),
                    "map_sha256": source["map"], "cue_sha256": cue[p], "end_sha256": "c" * 64,
                    "finite": True, "valid": True, "exchange_rule": "shared-mass-v1"}
            (folder / f"{name}.json").write_text(json.dumps(side))


class Files(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.root = Path(cls.tmp.name)
        make_inputs(cls.root)
        cls.runs = cls.root / "runs"
        make_arms(cls.runs / "99", cls.root)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def cli(self, *args):
        old, S.ROOT = S.ROOT, self.root
        out, err = io.StringIO(), io.StringIO()
        try:
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                code = S.main(["--runs", str(self.runs), *map(str, args)])
        finally:
            S.ROOT = old
        return code, out.getvalue() + err.getvalue()

    def test_1_whole_practice_path(self):
        out = self.root / "score.json"
        code, text = self.cli("--out", out, "--practice")
        self.assertEqual(code, 0, text)
        got = json.loads(out.read_text())
        self.assertIsNone(got["panel"])
        w = got["worlds"][0]
        self.assertTrue(w["primary"]["turn_candidate"])
        self.assertEqual((w["status"], w["primary"]["flat"]), ("candidate", "flat falls short"))
        self.assertIn("99 candidate", text)
        self.assertTrue(w["separate"]["cross"]["reciprocal"] and w["separate"]["ramp"]["reciprocal"])
        self.assertEqual(self.cli("--out", out, "--practice", "--check")[0], 0)
        self.assertEqual(self.cli("--out", out, "--practice")[0], 1)   # never overwrites
        code, text = self.cli("--out", self.root / "real.json")        # practice is not the study
        self.assertEqual(code, 1)
        self.assertFalse((self.root / "real.json").exists())

    def refuse(self, name, what, side=None, arrays=None):
        """Damage one arm, expect a named refusal, restore it."""
        paths = [self.runs / "99" / f"{name}{e}" for e in (".json", ".npz")]
        saved = [p.read_bytes() for p in paths]
        meta = json.loads(saved[0])
        try:
            if arrays:
                with np.load(paths[1]) as z:
                    rec = {k: np.array(z[k]) for k in z.files}
                arrays(rec)
                np.savez(paths[1], **rec)
                meta["npz_sha256"] = S.file_sha(paths[1])
            meta.update(side or {})
            paths[0].write_text(json.dumps(meta).replace("Infinity", "1e999"))
            with self.assertRaisesRegex(S.Invalid, what):
                S.load_world(self.runs / "99", 99, True, self.root)
        finally:
            for p, b in zip(paths, saved):
                p.write_bytes(b)

    def test_2_refusals(self):
        n = "cw_swap_fork"
        self.refuse(n, "host is missing", {"host": "ccw"})
        self.refuse(n, "seed is missing", {"seed": 101})
        self.refuse(n, "practice is missing", {"practice": 1})
        self.refuse(n, "donor_sha256", {"donor_sha256": "a" * 64})
        self.refuse(n, "cue_sha256", {"cue_sha256": ["live"] * 24})
        self.refuse(n, "start differs", {"state_sha256": "d" * 64})
        self.refuse(n, "npz_sha256", {"npz_sha256": "d" * 64})
        self.refuse(n, "not finite", arrays=lambda r: r["body"].__setitem__((3, 0, 0), np.nan))
        self.refuse(n, "drifts", arrays=lambda r: r["food"].__setitem__(9, 5.1))
        self.refuse(n, "clock", arrays=lambda r: r["t"].__setitem__(1, 11))
        self.refuse(n, "negative", arrays=lambda r: r["low"].__setitem__(1, -1e-9))

        self.refuse(n, "exchange_rule", {"exchange_rule": "copy"})
        self.refuse(n, "exchange_rule", {"exchange_rule": None})
        self.refuse("cw_self_hold", "valid is missing", {"valid": False})
        self.refuse("cw_self_hold", "valid is missing", {"valid": 1})
        self.refuse(n, "positive and finite", {"seconds": float("inf")})   # written as 1e999
        self.refuse(n, "negative starting",
                    arrays=lambda r: r["A0"].__setitem__((2, 0, 0), -1e-30))
        # Far inside 1e-12, yet the shown float32 picture changes.
        faint = np.unravel_index(HOME.argmin(), HOME.shape)
        self.refuse("cw_flat_hold", "float32", arrays=lambda r: r["body"].__setitem__(
            (0, *faint), r["body"][0][faint] + 1e-13))
        self.refuse("cw_tiny_self_fork", "float32", arrays=lambda r: r["A0"].__setitem__(
            (0, *faint), r["A0"][0][faint] + 1e-13))

        def one_cell(r):   # move a little mass between two cells of the start
            r["body"][0, 5, 5] += 1e-6
            r["body"][0, 6, 6] -= 1e-6
        self.refuse("ccw_flat_hold", "density differs", arrays=one_cell)

    def test_2b_unhealthy_probe_is_not_called_a_miss(self):
        """The cw body never reaches plus; the rest of the made-up cohort still trades exits."""
        paths = [self.runs / "99" / f"cw_self_plus{e}" for e in (".json", ".npz")]
        saved = [p.read_bytes() for p in paths]
        try:
            with np.load(paths[1]) as z:
                rec = {k: np.array(z[k]) for k in z.files}
            rec["body"][:] = rec["body"][0]
            np.savez(paths[1], **rec)
            meta = {**json.loads(saved[0]), "npz_sha256": S.file_sha(paths[1])}
            paths[0].write_text(json.dumps(meta))
            code, text = self.cli("--out", self.root / "unhealthy.json", "--practice")
            self.assertEqual(code, 0, text)
            self.assertIn("99 unreadable (unhealthy probe)", text)
            self.assertNotIn("miss", text)
        finally:
            for p, b in zip(paths, saved):
                p.write_bytes(b)

    def test_3_incomplete_cohort(self):
        p = self.runs / "99" / "cw_self_plus.npz"
        keep = p.read_bytes()
        p.unlink()
        try:
            with self.assertRaisesRegex(S.Invalid, "missing"):
                S.load_world(self.runs / "99", 99, True, self.root)
        finally:
            p.write_bytes(keep)

    def test_4_archived_sources_verify(self):
        for seed in S.SEEDS:
            self.assertEqual(S.load_source(seed, False, S.ROOT)["home"].shape, (128, 128))


if __name__ == "__main__":
    unittest.main()
