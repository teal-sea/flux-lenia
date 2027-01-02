"""Synthetic fixtures for score.py: 8x8 grid, no world is advanced.

    python -B -m unittest study/conflict/test_score.py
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

_spec = importlib.util.spec_from_file_location("conflict_score", Path(__file__).with_name("score.py"))
S = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(S)

N = 8
RHO = (np.array([1.3] * 4 + [0.7] * 4), np.array([0.7] * 4 + [1.3] * 4))       # displayed density
SHARES = ((0.6, 0.4, 0.0), (0.4, 0.6, 0.0))
FOOD = (np.array([0.3] * 4 + [0.1] * 4), np.array([0.1] * 4 + [0.3] * 4))
MID = 0.5                                                                      # halfway body
MASKS = [np.zeros((N, N), bool), np.zeros((N, N), bool)]
MASKS[0][:2, :4] = True
MASKS[1][4:6, :4] = True


def region(setting):
    """(A (3, 8), F (8,)) of a region with setting 0, 1 or MID."""
    def one(s):
        return np.array(SHARES[s])[:, None] * RHO[s], FOOD[s]
    if setting != MID:
        return one(int(setting))
    return tuple(0.5 * (a + b) for a, b in zip(one(0), one(1)))


def body(s1, s2):
    A, F = np.full((3, N, N), 0.0), np.full((N, N), 0.05)
    A[:2] = 0.01
    for m, s in zip(MASKS, (s1, s2)):
        a, f = region(s)
        A[:, m], F[m] = a, f
    return A, F


def arc_for(world):
    G = np.zeros((9, N, N))
    hosts = {}
    for i, h in enumerate(S.HOSTS):
        A, F = body(i, i)
        hosts[h] = {"A": A, "G": G + i, "F": F}
    return {"world": world, "hosts": hosts, "M": np.full((N, N), 0.015), "map_sha": "m" * 64,
            "start_sha": "s" * 64, "masks": MASKS, "mask_sha": ["a", "b"], "write": MASKS,
            "sums_sha": None}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def save(folder, stem, arrays, meta):
    folder.mkdir(parents=True, exist_ok=True)
    buf = io.BytesIO()
    np.savez(buf, **arrays)
    data = buf.getvalue()
    (folder / f"{stem}.npz").write_bytes(data)
    A, G, F = arrays["A"], arrays["G"], arrays["F"]
    meta = dict(meta, npz_sha256=sha(data), start_sha256=S.digest(A[0], G[0], F[0]),
                end_sha256=S.digest(A[-1], G[-1], F[-1]))
    (folder / f"{stem}.json").write_text(json.dumps(meta, sort_keys=True))
    return sha(data)


def load(folder, stem):
    with np.load(folder / f"{stem}.npz") as z:
        arrays = {k: z[k].copy() for k in z.files}
    return arrays, json.loads((folder / f"{stem}.json").read_text())


def settings(h, a):
    return [int(S.setting(h, a, i)) for i in range(2)]


def write_formed(folder, arc, override=None):
    """Forming runs. override: {(host, arm): (s1, s2) of the formed state}."""
    world, ends, shas = arc["world"], {}, {}
    for h, a in S.BODIES:
        own, donor = arc["hosts"][h], arc["hosts"][S.other(h)]
        bits = S.ARMS.index(a)
        where = np.zeros((N, N), bool)
        for i in range(2):
            if bits >> i & 1:
                where |= arc["write"][i]
        A0 = np.where(where & S.CHECK.exchange_sites(own["A"], donor["A"]),
                      S.CHECK.shared_exchange(own["A"], donor["A"]), own["A"])
        A1, F1 = body(*(override or {}).get((h, a), settings(h, a)))
        # the end keeps the total A + F of the start
        F1 = F1 + (own["A"].sum() + own["F"].sum() - A1.sum() - F1.sum()) / F1.size
        n = len(S.FORM_T)
        A = np.repeat(A1[None], n, 0)
        F = np.repeat(F1[None], n, 0)
        A[0], F[0] = A0, own["F"]
        arrays = {"t": np.array(S.FORM_T, "<i8"), "A": A, "G": np.repeat(own["G"][None], n, 0),
                  "F": F, "low": np.zeros(n - 1)}
        name = S.ECHO_ARM[a] if world == 102 else a
        meta = {"schema": "echo-v1" if world == 102 else "conflict-form-v1", "seed": world,
                "stage": 1 if world == 102 else "form", "host": h, "arm": name, "lane": bits,
                "steps": 12000, "valid": True, "map_sha256": arc["map_sha"],
                "input_start_sha256": arc["start_sha"], "source_sha256": {"run.py": "x"}}
        shas[h, a] = save(folder, f"{h}_{name}", arrays, meta)
        ends[h, a] = (A1, own["G"], F1)
    return ends, shas


def write_conflict(folder, arc, ends, shas, outcome):
    """outcome(condition, host, arm, i) -> the setting that region shows after the fork."""
    for c in S.CONDITIONS:
        bits = S.FOOD_BITS.get(c)
        for h, a in S.BODIES:
            A1, G1, F1 = ends[h, a]
            A2, F2 = body(*(outcome(c, h, a, i) for i in range(2)))
            F0 = F1
            meta = {"schema": "conflict-v1", "seed": arc["world"], "stage": "conflict", "host": h,
                    "arm": a, "condition": c, "lane": S.CONDITIONS.index(c), "steps": 24000,
                    "valid": True, "seconds": 1.0, "map_sha256": arc["map_sha"],
                    "parent_npz_sha256": shas[h, a], "source_sha256": {"run.py": "y"}}
            if bits:
                donor = S.ARMS[S.ARMS.index(a) ^ bits]
                Fd = ends[h, donor][2]
                F0 = Fd * (F1.sum() / Fd.sum())
                meta.update(donor_arm=donor, donor_npz_sha256=shas[h, donor], food_total_residual=0.0,
                            food_moved_fraction=float(0.5 * np.abs(F0 / F0.sum() - F1 / F1.sum()).sum()))
            F2 = F2 + (A1.sum() + F0.sum() - A2.sum() - F2.sum()) / F2.size
            n = len(S.RUN_T)
            A, F = np.repeat(A2[None], n, 0), np.repeat(F2[None], n, 0)
            A[0], F[0] = A1, F0
            arrays = {"t": np.array(S.RUN_T, "<i8"), "A": A, "F": F, "G": np.repeat(G1[None], 4, 0),
                      "G_index": np.array(S.G_INDEX, "<i8"), "low": np.zeros(n - 1)}
            save(folder, f"{h}_{a}_{c}", arrays, meta)


def keeps(c, h, a, i):
    return int(S.setting(h, a, i))


def flips_on(cells):
    """cells: {(condition, region index)} that take the other setting."""
    return lambda c, h, a, i: int(S.setting(h, a, i)) ^ int((c, i) in cells)


TARGETS = {("food_one", 0), ("food_two", 1), ("food_both", 0), ("food_both", 1)}


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)

    def make(self, outcome=keeps, world=106, override=None):
        arc = arc_for(world)
        runs = self.tmp / "runs"
        form = runs / "106/form" if world == 106 else self.tmp / "e/runs/s1"
        ends, shas = write_formed(form, arc, override)
        if world == 102:
            text = "".join(f"{sha(p.read_bytes())}  ./runs/s1/{p.name}\n" for p in sorted(form.iterdir()))
            (self.tmp / "e/SHA256SUMS").write_text(text)
            arc["sums_sha"] = sha(text.encode())
        if outcome:
            write_conflict(runs / str(world) / "conflict", arc, ends, shas, outcome)
        self.arc, self.runs, self.form = arc, runs, form
        return arc

    def main(self, *extra, gate=False, name="out.json"):
        out = self.tmp / name
        argv = ["--world", str(self.arc["world"]), "--runs", str(self.runs), "--form-dir",
                str(self.form), "--out", str(out), *extra] + (["--gate"] if gate else [])
        with mock.patch.object(S, "load_arc", lambda world: self.arc), \
                contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            code = S.main(argv)
        return code, json.loads(out.read_text()) if out.exists() else None

    def scored(self):
        code, r = self.main()
        self.assertEqual((code, r["valid"]), (0, True), r["reason"])
        return r

    def refused(self, fragment):
        code, r = self.main()
        self.assertEqual((code, r["valid"], r["verdict"]), (1, False, None))
        self.assertIn(fragment, r["reason"])
        self.assertNotIn(str(self.tmp), r["reason"])

    def rewrite(self, stem, change, folder=None):
        folder = folder or self.runs / str(self.arc["world"]) / "conflict"
        arrays, meta = load(folder, stem)
        change(arrays, meta)
        save(folder, stem, arrays, meta)


class Verdicts(Base):
    def test_body_wins_deterministic_and_complete(self):
        self.make(keeps)
        r = self.scored()
        self.assertEqual(r["verdict"], "body_wins")
        self.assertEqual(r["summary"]["late"]["food_one"]["targets"]["kept"], 8)
        self.assertEqual(r["summary"]["late"]["food_both"]["targets"]["kept"], 16)
        self.assertTrue(r["summary"]["early"]["live"]["persists"])
        rows = r["time_course"]["food_one"]["cw_one"]["R1"]["shape"]
        self.assertEqual([x["t"] for x in rows], [t for t in S.RUN_T if t >= 500])
        self.assertEqual(len(r["food_trace"]["fixed"]["cw_self"]["R2"]), len(S.RUN_T))
        self.main(name="again.json")
        text = (self.tmp / "out.json").read_text()
        self.assertEqual(text, (self.tmp / "again.json").read_text())
        self.assertNotIn(str(self.tmp), text)
        before = text
        self.assertEqual(self.main()[0], 2)                       # never overwrites
        self.assertEqual((self.tmp / "out.json").read_text(), before)

    def test_environment_rewrites(self):
        self.make(flips_on(TARGETS))
        r = self.scored()
        self.assertEqual(r["verdict"], "environment_rewrites")
        self.assertEqual(r["summary"]["late"]["food_two"]["targets"]["flipped"], 8)
        self.assertEqual(r["summary"]["late"]["food_two"]["bystanders"]["kept"], 8)

    def test_one_region_rewritten(self):
        self.make(flips_on({("food_two", 1), ("food_both", 1)}))
        r = self.scored()
        self.assertEqual((r["verdict"], r["rewritten_region"]), ("one_region_rewritten", "R2"))

    def test_between_is_mixed(self):
        self.make(lambda c, h, a, i: MID if c == "food_one" and i == 0 else keeps(c, h, a, i))
        r = self.scored()
        self.assertEqual(r["verdict"], "mixed")
        cell = r["tables"]["late"]["food_one"]["cw_self"]["R1"]
        self.assertEqual((cell["cell"], cell["counts"]["shape"]["between"]), ("mixed", 5))

    def test_bystander_flip_is_mixed_not_environment(self):
        self.make(flips_on(TARGETS | {("food_one", 1)}))
        self.assertEqual(self.scored()["verdict"], "mixed")

    def test_live_reference_failure(self):
        self.make(lambda c, h, a, i: MID if (c, h, a, i) == ("live", "cw", "one", 0) else keeps(c, h, a, i))
        r = self.scored()
        self.assertEqual(r["verdict"], "live_reference_not_stable")
        self.assertFalse(r["summary"]["late"]["live"]["persists"])
        self.assertIn("food_one", r["tables"]["late"])

    def test_world_102_formed_unreadable(self):
        self.make(keeps, world=102, override={("cw", "one"): (MID, 0)})
        r = self.scored()
        self.assertEqual(r["verdict"], "formed_settings_unreadable")

    def test_world_102_path_and_sums(self):
        self.make(keeps, world=102)
        self.assertEqual(self.scored()["verdict"], "body_wins")
        with open(self.tmp / "e/SHA256SUMS", "a") as f:
            f.write("\n")
        code, r = self.main(name="b.json")
        self.assertEqual((code, r["valid"]), (1, False))

    def test_invalid_run_is_unreadable_not_refused(self):
        self.make(keeps)
        self.rewrite("cw_self_food_one", lambda d, m: m.update(valid=False))
        r = self.scored()
        self.assertEqual(r["invalid_runs"], ["cw_self_food_one"])
        self.assertEqual(r["tables"]["late"]["food_one"]["cw_self"]["R1"]["cell"], "unreadable")
        self.assertEqual(r["verdict"], "mixed")


class Checks(unittest.TestCase):
    @staticmethod
    def item(a, frac=1.0, frac0=1.0, valid=True):
        return np.array(a, float), frac, frac0, valid

    def dens(self, p):
        return self.item([p, [0] * len(p), [0] * len(p)])

    def test_exact_half_boundary(self):
        keep, flip = self.dens([1, 0, 0]), self.dens([0, 1, 0])
        row = S.one_check(self.dens([.5, 0, .5]), keep, flip)["shape"]
        self.assertEqual((row["d_keep"], row["d_ref"], row["result"]), (0.5, 1.0, "kept"))
        self.assertEqual(S.one_check(self.dens([0, .5, .5]), keep, flip)["shape"]["result"], "flipped")
        self.assertEqual(S.one_check(self.dens([.4375, 0, .5625]), keep, flip)["shape"]["result"], "between")
        self.assertEqual(S.judge(0.5, 0.5, 1.0), "between")

    def test_weak_reference(self):
        a = self.dens([.51, .49])
        rows = S.one_check(a, a, self.dens([.49, .51]))
        self.assertEqual(rows["shape"]["why"], ["weak_reference"])
        self.assertIn("weak_reference", rows["mix"]["why"])

    def test_lost_mass(self):
        x, k, f = (self.item(region(s)[0]) for s in (0, 0, 1))
        lost = (x[0], 0.49, 1.0, True)
        for three in ((lost, k, f), (x, lost, f), (x, k, lost)):
            self.assertEqual({r["why"][0] for r in S.one_check(*three).values()}, {"region_mass_lost"})
        self.assertEqual(S.one_check((x[0], 0.5, 1.0, True), k, f)["shape"]["result"], "kept")
        empty = (np.zeros((3, 8)), 0.0, 1.0, True)
        self.assertEqual(S.one_check(empty, k, f)["mix"]["result"], "unreadable")

    def test_low_overlap_hits_mix_only(self):
        x = self.item([[.9, .1, 0], [0, 0, 0], [0, 0, 0]])
        keep = self.item([[.8, .2, 0], [0, 0, 0], [0, 0, 0]])
        flip = self.item([[0, 0, 0], [0, .2, .8], [0, 0, 0]])
        rows = S.one_check(x, keep, flip)
        self.assertEqual(rows["shape"]["result"], "kept")
        self.assertEqual(rows["mix"]["result"], "unreadable")
        self.assertIn("low_overlap", rows["mix"]["why"])


class Refusals(Base):
    def test_tampered_file(self):
        self.make(keeps)
        path = self.runs / "106/conflict/cw_self_fixed.npz"
        data = bytearray(path.read_bytes())
        data[len(data) // 2] ^= 1
        path.write_bytes(bytes(data))
        self.refused("cw_self_fixed: sidecar npz_sha256")

    def test_extra_file(self):
        self.make(keeps)
        (self.runs / "106/conflict/note.txt").write_text("x")
        self.refused("unexpected")

    def test_wrong_start(self):
        self.make(keeps)

        def change(d, m):
            d["A"][0, 0, 7, 7] += 1e-15
        self.rewrite("ccw_two_fixed", change)
        self.refused("starting A or G")

    def test_wrong_food_edit(self):
        self.make(keeps)

        def change(d, m):
            d["F"][0, 0, 0] += 1e-6
            d["F"][0, 0, 1] -= 1e-6
        self.rewrite("cw_self_food_two", change)
        self.refused("food is not the required edit")

    def test_wrong_forming_start(self):
        self.make(None)

        def change(d, m):
            d["A"][0, 0, 7, 7] += 1e-9
        self.rewrite("cw_one", change, self.form)
        code, r = self.main(gate=True)
        self.assertEqual((code, r["proceed"]), (1, False))
        self.assertIn("changed where it must not", r["reason"])


class Gate(Base):
    def test_proceeds(self):
        self.make(None)
        code, r = self.main(gate=True)
        self.assertEqual((code, r["proceed"], r["reason"]), (0, True, "gate_passed"))
        self.assertEqual(r["forming"]["kept_cells"], 16)

    def test_stops(self):
        self.make(None, override={("ccw", "both"): (MID, 0)})
        code, r = self.main(gate=True)
        self.assertEqual((code, r["valid"], r["proceed"]), (0, True, False))
        self.assertTrue(r["reason"].startswith("formed_settings_unreadable"))

    def test_invalid_forming_run(self):
        self.make(None)
        self.rewrite("cw_two", lambda d, m: m.update(valid=False), self.form)
        code, r = self.main(gate=True)
        self.assertEqual((code, r["proceed"]), (0, False))
        self.assertEqual(r["reason"], "forming_run_invalid: cw_two")


class Replay(Base):
    def test_cues_and_mismatch(self):
        self.make(keeps)
        seen = []

        def step(before, after, cue):
            seen.append(cue)
            return {"A": 0.0, "F": 0.0, "G": 0.0}

        with mock.patch.object(S, "replayer", lambda: step):
            code, r = self.main("--replay")
        self.assertEqual((code, r["replayed"], len(seen)), (0, True, 96))
        self.assertEqual([k for k, _ in seen[::16]], ["map", "food", "food", "food", "food", "food"])
        with mock.patch.object(S, "replayer", lambda: lambda *a: {"A": 1.0, "F": 0.0, "G": 0.0}):
            code, r = self.main("--replay", name="b.json")
        self.assertEqual((code, r["valid"]), (1, False))
        self.assertIn("does not replay", r["reason"])

    def test_replayer_uses_the_given_cue(self):
        """One step of the pure NumPy reader on a random 128x128 fixture state."""
        spec = importlib.util.spec_from_file_location(
            "r", S.ROOT / "study/loop_body_map/independent/replay.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        eng = mod.Engine()
        rng = np.random.default_rng(1)
        before = (rng.random((3, 128, 128)) * 0.1, rng.random((9, 128, 128)), rng.random((128, 128)))
        field = rng.random((128, 128)) * 0.1
        after = eng.step(*before, eng.cue(field))[:3]
        step = S.replayer()
        self.assertEqual(max(step(before, after, ("food", field)).values()), 0.0)
        self.assertGreater(max(step(before, after, ("map", before[2])).values()), S.REPLAY_TOL)


if __name__ == "__main__":
    unittest.main()
