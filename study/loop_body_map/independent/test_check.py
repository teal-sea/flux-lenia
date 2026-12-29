"""Checker tests on small synthetic runs made with a toy engine (16x16 grid, short schedule)."""
import json
import shutil
import tempfile
import unittest
from pathlib import Path

import numpy as np

import check
import replay as R
import rules

PLAN = R.Plan(40, 2, 20, 40, 20, 20)
SIZE = 16
MACHINE = {"cpu": "test", "python": "3", "jax": "none", "numpy": np.__version__}


class Toy:
    """Deterministic, mass conserving, and sharply sensitive to what is sensed."""

    def run(self, state, M0, senses):
        A, G, F = state
        for off in senses:
            S = F if off is None else R.shifted(M0, off)
            w = (S / S.max()) ** 8
            w = w / w.sum()
            moved = 0.3 * A
            A = A - moved + moved.sum(axis=(1, 2), keepdims=True) * w
            G = 0.9 * G + 0.1 * w * SIZE
        return A, G, F


def put(out, tag, state):
    out.update(zip(check.state_keys(tag), state))


def make_run(root, seed, plan=PLAN, engine=None, state=None, size=SIZE):
    """A run directory as the contract lays it out."""
    engine = engine or Toy()
    d = Path(root) / str(seed)
    d.mkdir(parents=True)
    if state is None:
        rng = np.random.default_rng(seed)
        state = (rng.random((3, size, size)), rng.random((9, size, size)), 1.0 + rng.random((size, size)))
    pre = engine.run(state, None, [None] * (plan.mature_steps - 20))
    A0, G0, F0 = start = engine.run(pre, None, [None] * 20)
    B0, M0 = A0.sum(axis=0), R.fixed_body_mirror(A0)
    saved = dict(zip(("A", "G", "F"), start))
    put(saved, "pre20", pre)
    np.savez(d / "start.npz", **saved)
    common = {"seed": seed, "group": R.group_of(seed), "mature_steps": plan.mature_steps,
              "start_state_sha256": R.digest(*start), "machine": MACHINE}
    (d / "start.meta.json").write_text(json.dumps({
        **common, "initial_state_sha256": R.digest(*state), "body_0": float(A0.sum()),
        "food_0": float(F0.sum()), "max_rel_drift": 0.0}))
    sched = {"steps": plan.steps, "leg_cells": plan.leg_cells,
             "step_interval": plan.step_interval, "hold_steps": plan.hold_steps}
    T1, arrive, W4 = plan.waypoint(1), plan.waypoint(4) - plan.step_interval, plan.waypoint(4)
    marks = {20: "early20", T1 - 10: "t1_pre", T1 + 10: "t1_post", arrive - 10: "arr_pre",
             arrive + 10: "arr_post", plan.steps - 20: "pre20", plan.steps: "end"}
    for copy in R.COPIES:
        cur = (R.start_body(copy, A0), G0, F0)
        out, series, frames = {}, {k: [] for k in check.SERIES}, []
        for s in range(plan.steps + 1):
            if s:
                cur = engine.run(cur, M0, R.senses(copy, s, s, plan))
            B = cur[0].sum(axis=0)
            if s in marks:
                tag = marks[s]
                out.update(zip(("A_end", "G_end", "F_end") if tag == "end" else check.state_keys(tag), cur))
            for i in range(1, 5):
                if s == i * W4 // 4:
                    out[f"B_w{i}"] = B
            if s % plan.frame_every == 0:
                frames.append(B.astype(np.float32))
            if s % plan.sample_every == 0:
                series["body"].append(B.sum())
                series["food"].append(cur[2].sum())
                series["max_a"].append(cur[0].max())
                for name, off in R.corners(plan.leg_cells).items():
                    series["corr_" + name].append(rules.rank_corr(B, R.shifted(B0, off)))
                series["corr_sched"].append(
                    rules.rank_corr(B, R.shifted(B0, R.offset(copy, s, plan))))
        out.update({k: np.array(v, np.float64) for k, v in series.items()})
        out["t"] = np.arange(0, plan.steps + 1, plan.sample_every, dtype=np.int64)
        out["frame_t"] = np.arange(0, plan.steps + 1, plan.frame_every, dtype=np.int64)
        out["frames"] = np.stack(frames)
        np.savez(d / f"{copy}.npz", **out)
        (d / f"{copy}.run.json").write_text(json.dumps({
            "seed": seed, "copy": copy, **sched, "wall_s": 1.0, "max_rel_drift": 0.0,
            "end_state_sha256": R.digest(out["A_end"], out["G_end"], out["F_end"]),
            "machine": MACHINE}))
    (d / "meta.json").write_text(json.dumps({
        **common, **sched, "m0_sha256": R.digest(M0), "copies": [{"copy": c} for c in R.COPIES]}))


def edit_npz(path, key, fn):
    with np.load(path) as z:
        data = {k: z[k] for k in z.files}
    data[key] = fn(data[key].copy())
    np.savez(path, **data)


def bump(a):
    a.flat[0] += 1e-6
    return a


class Checker(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.base = Path(cls.tmp.name) / "base"
        make_run(cls.base, 101)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def check(self, runs, practice=False, seed=101):
        return check.check_world(seed, runs, Toy(), PLAN, practice, SIZE)

    def broken(self, edit):
        runs = Path(tempfile.mkdtemp(dir=self.tmp.name))
        shutil.copytree(self.base / "101", runs / "101")
        edit(runs / "101")
        return self.check(runs)

    def test_honest_run_is_valid(self):
        out = self.check(self.base)
        self.assertEqual((out["status"], out["failures"]), ("valid", []))
        self.assertEqual(len(out["replays"]), 1 + 5 + 4 + 5)
        self.assertTrue(all(c["met"] for c in out["controls"].values()))
        self.assertEqual(out["score"]["seed"], 101)

    def test_tampered_records_are_invalid(self):
        cases = {
            "cw.early": ("cw.npz", "A_early20", bump),
            "food.late": ("food.npz", "F_pre20", bump),
            "ccw.turn1": ("ccw.npz", "G_t1_post", lambda a: a + 1e-6),
            "cw.arrival": ("cw.npz", "A_arr_post", bump),
            "maturation": ("start.npz", "A_pre20", bump),
            "body at": ("home.npz", "body", bump),
            "drift": ("home.npz", "food", lambda a: a + 1e-3),
            "corr_NE": ("twin.npz", "corr_NE", lambda a: a - 0.1),
            "frame at": ("home.npz", "frames", lambda a: a * 2),
            "negative": ("home.npz", "A_pre20", lambda a: a - 1.0),
        }
        for word, (name, key, fn) in cases.items():
            with self.subTest(word):
                out = self.broken(lambda d: edit_npz(d / name, key, fn))
                self.assertEqual(out["status"], "invalid")
                self.assertIsNone(out["score"])
                self.assertTrue(any(word in f for f in out["failures"]), out["failures"])

    def test_wrong_schedule_is_caught(self):
        def swap(d):
            for ext in ("npz", "run.json"):
                shutil.copy(d / f"ccw.{ext}", d / f"cw.{ext}")
        out = self.broken(swap)
        self.assertTrue(any("cw.early differs" in f for f in out["failures"]))

    def test_machine_mismatch_and_missing_file(self):
        def other_machine(d):
            run = json.loads((d / "twin.run.json").read_text())
            run["machine"] = {**MACHINE, "cpu": "other"}
            (d / "twin.run.json").write_text(json.dumps(run))
        self.assertIn("twin: machine differs", self.broken(other_machine)["failures"])
        self.assertEqual(self.broken(lambda d: (d / "ccw.npz").unlink())["status"], "incomplete")

    def test_merge_and_score_comparison(self):
        good = self.check(self.base)
        bad = {**good, "seed": 106, "status": "invalid", "score": None}
        parts = [check.assemble([e], False, R.TEST_SEEDS) for e in (good, bad)]
        parts = json.loads(json.dumps(parts))
        merged = check.merge(parts)
        self.assertEqual(merged["invalid_seeds"], [106])
        self.assertEqual(merged["incomplete_seeds"], [102, 103, 104, 105, 107, 108, 109, 110])
        self.assertEqual(merged["score"]["primary"]["verdict"], "incomplete")
        score = json.loads(json.dumps(merged["score"]))
        self.assertTrue(check.merge(parts, score)["score_comparison"]["agrees"])
        part = check.assemble([good], False, R.TEST_SEEDS, score)["score_comparison"]
        self.assertEqual((part["scope"], part["agrees"]), ("worlds", True))
        score["worlds"][0]["c1_pass"] = not score["worlds"][0]["c1_pass"]
        self.assertFalse(check.assemble([good], False, R.TEST_SEEDS, score)["score_comparison"]["agrees"])
        self.assertRaises(ValueError, check.merge, [parts[0], parts[0]])

    def test_full_score_agreement_and_command_line_merge(self):
        entry = check.assemble([self.check(self.base)], True, [101])
        self.assertTrue(check.assemble(entry["worlds"], True, [101], entry["score"])
                        ["score_comparison"]["agrees"])
        d = Path(tempfile.mkdtemp(dir=self.tmp.name))
        (d / "part.json").write_text(json.dumps(entry))
        (d / "score.json").write_text(json.dumps(entry["score"]))
        args = ["--merge", str(d / "part.json"), "--score", str(d / "score.json"),
                "--out", str(d / "out.json")]
        self.assertEqual(check.main(args), 0)
        out = json.loads((d / "out.json").read_text())
        self.assertEqual(out["invalid_seeds"], [])
        self.assertTrue(out["score_comparison"]["agrees"])
        self.assertRaises(SystemExit, check.main, args)

    def test_seed_spec(self):
        self.assertEqual(check.parse_seeds("101-103,106"), [101, 102, 103, 106])


if __name__ == "__main__":
    unittest.main()
