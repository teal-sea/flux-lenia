"""Faults that the checker must catch, on a short practice run of an outside world.

Uses LIVE_BODY_PRACTICE (a practice.py output folder) with LIVE_BODY_OUTSIDE (the starts) when
both are set. Otherwise it makes its own start state and a 100-step run, which takes longer.
"""
from __future__ import annotations

import contextlib
import hashlib
import io
import json
import os
import shutil
import tempfile
import unittest
from pathlib import Path

import numpy as np

import check as C
import practice
import replay as R

REPO = Path(__file__).resolve().parents[3]
SEED = 66
NA_GATES = ("first_meal", "step0_map", "sources_equal_manifest")
_REAL_RUN, _CACHE = R.run, {}


def cached_run(A, G, F, copy, n, frozen=None):
    """Replays of unchanged inputs are computed once. The step is deterministic."""
    h = hashlib.sha256()
    for a in (A, G, F, np.zeros(1) if frozen is None else frozen):
        h.update(np.ascontiguousarray(a).tobytes())
    key = (h.hexdigest(), copy, n)
    if key not in _CACHE:
        _CACHE[key] = _REAL_RUN(A, G, F, copy, n, frozen)
    return _CACHE[key]


def synthetic_start():
    rng = np.random.default_rng(3)
    k = np.fft.fftfreq(128)
    smooth = np.exp(-(k[:, None] ** 2 + k[None, :129] ** 2) * 600.0)
    field = lambda: np.real(np.fft.ifft2(np.fft.fft2(rng.standard_normal((128, 128))) * smooth))
    y, x = np.mgrid[:128, :128]
    disc = (y - 64) ** 2 + (x - 64) ** 2 < 24 ** 2       # a body with empty room around it
    A = np.stack([np.maximum(field() * 8.0, 0.0) * disc for _ in range(3)])
    G = np.stack([np.full((128, 128), v) for v in rng.standard_normal(9)])
    return A, G, np.full((128, 128), 0.02)


def setUpModule():
    global TMP, RUNS, OUTSIDE
    R.run = cached_run
    TMP = tempfile.TemporaryDirectory()
    given = os.environ.get("LIVE_BODY_PRACTICE"), os.environ.get("LIVE_BODY_OUTSIDE")
    if all(given):
        RUNS, OUTSIDE = Path(given[0]), Path(given[1])
    else:
        RUNS, OUTSIDE = Path(TMP.name) / "runs", Path(TMP.name) / "starts"
        (OUTSIDE / str(SEED)).mkdir(parents=True)
        A, G, F = synthetic_start()
        np.savez(OUTSIDE / str(SEED) / "spatial.npz", A=A, G=G, F=F)
        start, _, digest = R.load_outside(OUTSIDE, SEED)
        with contextlib.redirect_stdout(io.StringIO()):
            practice.make_world(start, digest, SEED, RUNS, 100)


def tearDownModule():
    R.run = _REAL_RUN
    TMP.cleanup()


class Faults(unittest.TestCase):
    def setUp(self):
        self.work = tempfile.TemporaryDirectory()
        self.addCleanup(self.work.cleanup)
        self.runs = Path(self.work.name) / "runs"
        shutil.copytree(RUNS / str(SEED), self.runs / str(SEED))
        self.folder = self.runs / str(SEED)

    def edit(self, copy, change):
        path = self.folder / f"{copy}.npz"
        with np.load(path) as z:
            data = {k: np.array(z[k]) for k in z.files}
        change(data)
        np.savez(path, **data)

    def main(self, *extra, outside=None):
        out = Path(self.work.name) / f"out{len(os.listdir(self.work.name))}.json"
        with contextlib.redirect_stdout(io.StringIO()):
            code = C.main(["--repo", str(REPO), "--runs", str(self.runs), "--outside",
                           str(outside or OUTSIDE), "--out", str(out), *extra])
        return code, json.loads(out.read_text()), out

    def caught(self, text, *extra, **kw):
        code, out, _ = self.main(*extra, **kw)
        self.assertEqual(code, 1)
        self.assertFalse(out["valid"])
        self.assertTrue(any(text in f for f in out["faults"]), out["faults"][:8])
        return out

    def test_00_untouched_run_is_valid(self):
        code, out, _ = self.main()
        self.assertEqual((code, out["faults"]), (0, []))
        last = out["worlds"][0]["replay_last20"]
        self.assertTrue(last["live"]["wrong_rule"]["test_can_tell"])
        self.assertTrue(last["frozen"]["wrong_rule"]["test_can_tell"])

    def test_live_and_frozen_swapped(self):
        a, b, t = (self.folder / n for n in ("live.npz", "frozen.npz", "t.npz"))
        a.rename(t)
        b.rename(a)
        t.rename(b)
        out = self.caught("live: replay")
        self.assertTrue(any("frozen: replay" in f for f in out["faults"]))

    def test_food_total_nudged(self):
        def nudge(d):
            d["food"][1] *= 1 + 1e-6
        self.edit("blind", nudge)
        self.caught("blind: food_book")

    def test_truncated_file(self):
        path = self.folder / "flat.npz"
        path.write_bytes(path.read_bytes()[:-1000])
        self.caught("flat: unreadable")

    def test_wrong_start(self):
        starts = Path(self.work.name) / "starts"
        shutil.copytree(OUTSIDE / str(SEED), starts / str(SEED), ignore=lambda d, n: [
            x for x in n if x != "spatial.npz"])
        path = starts / str(SEED) / "spatial.npz"
        with np.load(path) as z:
            data = {k: np.array(z[k]) for k in z.files}
        data["A"] = np.roll(data["A"], 1, axis=-1)
        np.savez(path, **data)
        out = self.caught("meta: wrong start state digest", outside=starts)
        self.assertTrue(any("replay of steps" in f for f in out["faults"]))

    def test_altered_end_body(self):
        def bump(d):
            d["A_end"][0, 3, 4] += 1e-7
        self.edit("food", bump)
        self.caught("food: replay of the last 20 steps differs in A_end")

    def test_altered_a20(self):
        def bump(d):
            d["a20"][5, 6] += 1e-7
        self.edit("twin", bump)
        self.caught("twin: replay of steps 1..20 differs in a20")

    def test_wrong_score_field(self):
        code, out, _ = self.main()
        self.assertEqual(code, 0)
        score = {"worlds": out["per_world"]}
        good = Path(self.work.name) / "score.json"
        good.write_text(json.dumps(score))
        code, out, _ = self.main("--score", str(good))
        self.assertEqual((code, out["score_comparison"]["wrong"]), (0, []))
        self.assertGreater(out["score_comparison"]["matched"], 50)
        score["worlds"][str(SEED)]["copies"]["live"]["left"] *= 1 + 1e-6
        good.write_text(json.dumps(score))
        self.caught("score: ", "--score", str(good))

    def set_meta(self, gates, **top):
        path = self.folder / "meta.json"
        meta = json.loads(path.read_text())
        meta.update(top)
        meta["gates"] = {"finite": True, **gates}
        path.write_text(json.dumps(meta))

    def test_not_applicable_accepted_in_practice(self):
        self.set_meta({g: "not applicable" for g in NA_GATES}, practice=True)
        code, out, _ = self.main()
        self.assertEqual((code, out["faults"]), (0, []))

    def test_not_applicable_needs_practice_exactly_true(self):
        for flag in (False, "true", 1):
            self.set_meta({"first_meal": "not applicable"}, practice=flag)
            self.caught("meta: not every gate is true")

    def test_not_applicable_refused_for_any_other_gate_or_string(self):
        for gates in ({"mass_conserved": "not applicable"}, {"first_meal": "n/a"}, {"step0_map": False}):
            self.set_meta(gates, practice=True)
            self.caught("meta: not every gate is true")

    def nudge_genome(self, inside_body):
        """Add 1e-7 to one G_end value of the first copy that has a cell of the wanted kind."""
        for copy in R.COPIES:
            with np.load(self.folder / f"{copy}.npz") as z:
                body = z["A_end"].sum(axis=0)
            cells = np.argwhere(body > 1e-3 if inside_body else body < 1e-9)
            if len(cells):
                y, x = cells[0]

                def bump(d):
                    d["G_end"][2, y, x] += 1e-7
                self.edit(copy, bump)
                return copy
        self.fail("the practice run has no such cell")

    def test_genome_error_inside_the_body(self):
        copy = self.nudge_genome(True)
        self.caught(f"{copy}: replay of the last 20 steps differs in G_end")

    def test_genome_difference_in_nearly_empty_cells_is_only_reported(self):
        copy = self.nudge_genome(False)
        code, out, _ = self.main()
        self.assertEqual((code, out["faults"]), (0, []))
        world = out["worlds"][0]
        last = world["replay_last20"][copy]
        self.assertGreater(last["G_end"], 5e-8)
        self.assertLessEqual(last["G_end_where_body"], 1e-9)
        self.assertGreater(out["largest_differences"]["replay_last20.G_end"], 5e-8)
        self.assertTrue(any(f"{copy}: G_end differs" in n for n in world["notes"]))
        if "wrong_rule" in last:
            self.assertTrue(last["wrong_rule"]["test_can_tell"])

    def test_score_as_a_list_of_records(self):
        _, out, _ = self.main()
        rows = [{"seed": SEED, "copy": c, "left": m["left"]}
                for c, m in out["per_world"][str(SEED)]["copies"].items()]
        path = Path(self.work.name) / "rows.json"
        rows[1]["left"] += 1e-3
        path.write_text(json.dumps({"rows": rows}))
        found = C.compare_score(json.loads(path.read_text()), out)
        self.assertEqual(found["matched"], 6)
        self.assertEqual([w["field"] for w in found["wrong"]], [f"rows.{SEED}.live.left"])

    def test_missing_copy(self):
        (self.folder / "twin.npz").unlink()
        self.caught("twin: file is missing")

    def test_extra_seed(self):
        (self.runs / "99").mkdir()
        self.caught("unexpected seed directory 99", "--seeds", str(SEED))

    def test_merge_keeps_faults(self):
        (self.folder / "twin.npz").unlink()
        _, _, part = self.main()
        out = Path(self.work.name) / "merged.json"
        with contextlib.redirect_stdout(io.StringIO()):
            code = C.main(["--merge", str(part), "--out", str(out)])
        self.assertEqual(code, 1)

    def test_no_practice_on_test_seeds(self):
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            practice.main(["--outside", str(OUTSIDE), "--seeds", "51", "--out", "unused"])


class Gates(unittest.TestCase):
    def faults(self, seed, group, outside_practice, gates):
        meta = {"practice": outside_practice, "gates": gates}
        found = C.Faults()
        C.check_meta(meta, seed, group, 50000, {c: "" for c in R.COPIES}, REPO, found, [])
        return "meta: not every gate is true" in found

    def test_test_worlds_need_exactly_true(self):
        for seed, group in ((51, "reversal"), (56, "pulse"), (65, "density")):
            for name in NA_GATES:
                self.assertTrue(self.faults(seed, group, True, {name: "not applicable"}))
            self.assertTrue(self.faults(seed, group, True, {"finite": 1}))
            self.assertFalse(self.faults(seed, group, True, {"finite": True}))
        # a test seed passed off as an outside world
        self.assertTrue(self.faults(51, "outside", True, {"first_meal": "not applicable"}))
        self.assertFalse(self.faults(66, "outside", True, {"first_meal": "not applicable"}))


class Seeds(unittest.TestCase):
    def test_two_parts_merge_into_a_study_verdict(self):
        import test_rules
        worlds = [dict(w, faults=[], notes=[]) for w in test_rules.fifteen()]
        with tempfile.TemporaryDirectory() as tmp:
            parts = []
            for i, chunk in enumerate((worlds[:7], worlds[7:])):
                part = C.assemble(chunk, [], [w["seed"] for w in chunk])
                part["run_faults"] = []
                parts.append(str(Path(tmp) / f"p{i}.json"))
                Path(parts[-1]).write_text(json.dumps(C.clean(part)))
            out = Path(tmp) / "all.json"
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(C.main(["--merge", *parts, "--out", str(out)]), 0)
                self.assertEqual(json.loads(out.read_text())["summary"]["primary"], "stands in")
                self.assertEqual(C.main(["--merge", parts[0], "--out", str(Path(tmp) / "half.json")]), 1)


    def test_test_world_without_run_files(self):
        # Loads the published state and takes only the published single meal.
        with tempfile.TemporaryDirectory() as tmp:
            w = C.check_world(REPO, tmp, 51)
        self.assertEqual(w["group"], "reversal")
        self.assertEqual(len(w["faults"]), 1)
        self.assertIn("meta: unreadable", w["faults"][0])

    def test_test_set_expects_all_fifteen(self):
        with tempfile.TemporaryDirectory() as tmp:
            for n in ("51", "66"):
                (Path(tmp) / n).mkdir()
            chosen, extra = C.selection(tmp, None, None)
            self.assertEqual((chosen, extra), (list(range(51, 66)), ["66"]))
            out = C.assemble([], [], chosen)
            self.assertEqual(len(out["faults"]), 15)


if __name__ == "__main__":
    unittest.main()
