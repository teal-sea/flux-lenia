"""Runner tests. Stepping uses the outside seed 99 only, with very short settings."""
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import run_loop as R  # noqa: E402

S = R.SC
TINY = {"mature_steps": 40, "leg_cells": 1, "step_interval": 100, "hold_steps": 100, "steps": 500,
        "frame_every": 100}
BOUNDARIES = (1, 500, 501, 15500, 16000, 16001, 32000, 32001, 48000, 48001, 63500, 63501, 64000,
              80000)
CW = ((-1, 0), (-1, 0), (-2, 0), (-31, 0), (-32, 0), (-32, 1), (-32, 32), (-31, 32), (0, 32),
      (0, 31), (0, 1), (0, 0), (0, 0), (0, 0))
CCW = ((0, 1), (0, 1), (0, 2), (0, 31), (0, 32), (-1, 32), (-32, 32), (-32, 31), (-32, 0),
       (-31, 0), (-1, 0), (0, 0), (0, 0), (0, 0))


class Schedule(unittest.TestCase):
    def test_every_leg_boundary(self):
        for step, cw, ccw in zip(BOUNDARIES, CW, CCW):
            self.assertEqual(R.sched_offset("cw", step, R.REAL), cw, step)
            self.assertEqual(R.sched_offset("ccw", step, R.REAL), ccw, step)
            for copy in ("home", "twin", "food"):
                self.assertEqual(R.sched_offset(copy, step, R.REAL), (0, 0))
        self.assertEqual(R.sched_offset("cw", 0, R.REAL), (0, 0))
        self.assertEqual(R.sched_offset("cw", 63000, R.REAL), (0, 2))

    def test_loops_move_one_cell_and_close(self):
        for copy in ("cw", "ccw"):
            path = [R.sched_offset(copy, t, R.REAL) for t in range(0, 80001, 100)]
            moves = [abs(a[0] - b[0]) + abs(a[1] - b[1]) for a, b in zip(path, path[1:])]
            self.assertEqual(max(moves), 1)
            every = [R.sched_offset(copy, t, R.REAL) for t in range(0, 80001)]
            self.assertEqual(sum(abs(a[0] - b[0]) + abs(a[1] - b[1])
                                 for a, b in zip(every, every[1:])), 128)

    def test_cw_and_ccw_are_mirror_orders(self):
        first_cw, first_ccw = (R.sched_offset(c, 1, R.REAL) for c in ("cw", "ccw"))
        self.assertEqual(first_cw[0] * first_ccw[0] + first_cw[1] * first_ccw[1], 0)
        t1, t2, t3, t4 = R.wall_times(R.REAL)
        corners = S.corners(32)
        for t, a, b in ((t1, "N", "E"), (t2, "NE", "NE"), (t3, "E", "N"), (t4, "H", "H")):
            self.assertEqual(R.sched_offset("cw", t, R.REAL), corners[a])
            self.assertEqual(R.sched_offset("ccw", t, R.REAL), corners[b])
        for t in range(1, 80001, 77):
            dy, dx = R.sched_offset("cw", t, R.REAL)
            self.assertEqual(R.sched_offset("ccw", t, R.REAL), (-dx, -dy))

    def test_checkpoints_and_stops(self):
        self.assertEqual(sorted(R.checkpoints(R.REAL)),
                         [20, 15990, 16010, 63490, 63510, 79980, 80000])
        self.assertEqual(sorted(R.checkpoints(R.PRACTICE)), [20, 190, 210, 690, 710, 980, 1000])
        for cfg in (R.REAL, R.PRACTICE, TINY):
            R.check_cfg(cfg)
            stops = R.stop_times(cfg)
            self.assertEqual(stops[-1], cfg["steps"])
            self.assertTrue(set(range(100, cfg["steps"] + 1, 100)) <= set(stops))
        self.assertEqual(len(range(0, 80001, 4000)), 21)
        with self.assertRaises(R.GateError):
            R.stop_times({**R.PRACTICE, "step_interval": 150, "steps": 1400})


class Maps(unittest.TestCase):
    def test_distinct_densities(self):
        A = np.random.default_rng(1).random((3, 128, 128))
        M, a = R.fixed_body_mirror(A), A.sum(axis=0)
        self.assertEqual(M.ravel()[np.argmin(a)], 0.021)
        self.assertEqual(M.ravel()[np.argmax(a)], 0.012)
        self.assertLessEqual(abs(M.sum() - 270.336), 1e-9)

    def test_ties_share_the_mean_level(self):
        A = np.zeros((3, 128, 128))
        A[0, :64] = 1.0
        M = R.fixed_body_mirror(A)
        half = 128 * 64
        self.assertEqual(len(np.unique(M)), 2)
        self.assertAlmostEqual(M[100, 3], R.LEVELS[:half].mean(), places=15)
        self.assertAlmostEqual(M[3, 100], R.LEVELS[half:].mean(), places=15)
        self.assertLessEqual(abs(M.sum() - 270.336), 1e-9)
        flat = R.fixed_body_mirror(np.ones((3, 128, 128)))
        self.assertAlmostEqual(flat.min(), 0.0165, places=15)
        self.assertEqual(flat.min(), flat.max())

    def test_twin_perturbation(self):
        A = np.ones((3, 128, 128))
        d = R.twin_body(A) - A
        self.assertTrue(np.array_equal(R.twin_body(A), R.twin_body(A)))
        self.assertTrue(1e-9 < np.abs(d).max() < 1e-8)


class Arguments(unittest.TestCase):
    def test_seeds(self):
        self.assertEqual(R.parse_seeds("101..103,110"), [101, 102, 103, 110])
        with self.assertRaises(R.GateError):
            R.parse_seeds("101,101")

    def test_test_seeds_are_guarded(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(R, "run_worlds") as run:
            with self.assertRaises(R.GateError):
                R.main(["--practice", "--practice-seed", "101", "--out", d])
            with self.assertRaises(R.GateError):
                R.main(["--seeds", "99", "--out", d])
            with mock.patch.object(R, "MANIFEST", Path(d) / "none.json"), \
                    self.assertRaises(R.GateError):
                R.main(["--seeds", "101", "--out", d])
            run.assert_not_called()
            R.main(["--practice", "--practice-seed", "99", "--out", d])
            self.assertEqual(run.call_args.args[:3], ([99], list(R.COPIES), R.PRACTICE))

    def test_manifest_check(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "manifest.json"
            with mock.patch.object(R, "MANIFEST", path):
                R.write_json(path, {"source_sha256": R.source_hashes()})
                R.check_manifest()
                R.write_json(path, {"source_sha256": {**R.source_hashes(), R.SOURCES[0]: "0"}})
                with self.assertRaises(R.GateError):
                    R.check_manifest()

    def test_maturation_gate(self):
        A, F = np.ones((3, 4, 4)), np.ones((4, 4))
        self.assertTrue(R.maturation_gate(A, F, 1e-10))
        self.assertFalse(R.maturation_gate(A, F, 1.1e-10))
        self.assertFalse(R.maturation_gate(A / 48.0, F, 0.0))
        self.assertFalse(R.maturation_gate(A, F * 0.0, 0.0))
        self.assertFalse(R.maturation_gate(A, -F, 0.0))


class Engine(unittest.TestCase):
    """One short world on seed 99: maturation, all five copies, resume and scoring."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.out = Path(cls.tmp.name)
        cls.folder = cls.out / "99"
        R.prepare_world(99, TINY, cls.out)
        for copy in R.COPIES:
            R.copy_world(99, copy, TINY, cls.out)
        cls.written = R.write_meta(99, TINY, cls.out)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def load(self, name):
        with np.load(self.folder / f"{name}.npz") as z:
            return {k: np.array(z[k]) for k in z.files}

    def rollout(self, r, state, n):
        import jax.numpy as jnp
        from engine import nutrient as nu
        got = nu.rollout_logged(*map(jnp.asarray, state), r.w.light, r.p, r.w.bank, r.cfg, r.food,
                                n)
        return [np.asarray(x) for x in got[:3]]

    def test_maturation(self):
        start, meta = R.load_start(self.folder, 99, TINY)
        r = R.build_world(99)
        for got, ref in zip((start["A"], start["G"], start["F"]),
                            self.rollout(r, (r.A, r.G, r.F), 40)):
            np.testing.assert_allclose(got, ref, rtol=0, atol=1e-9)
        again = self.rollout(r, (start["A_pre20"], start["G_pre20"], start["F_pre20"]), 20)
        np.testing.assert_allclose(start["A"], again[0], rtol=0, atol=1e-12)
        self.assertEqual(meta["group"], "outside")
        self.assertEqual(meta["initial_state_sha256"], S.digest(r.A, r.G, r.F))
        self.assertLessEqual(meta["max_rel_drift"], 1e-10)

    def test_live_copy_equals_the_engine(self):
        start, _ = R.load_start(self.folder, 99, TINY)
        food = self.load("food")
        r = R.build_world(99)
        ref = self.rollout(r, (start["A"], start["G"], start["F"]), 20)
        for name, want in zip("AGF", ref):
            np.testing.assert_allclose(food[f"{name}_early20"], want, rtol=0, atol=1e-10)

    def test_arrays_and_conservation(self):
        keys = {"t", "body", "food", "max_a", "corr_H", "corr_N", "corr_NE", "corr_E",
                "corr_sched", "frame_t", "frames", "B_w1", "B_w2", "B_w3", "B_w4"}
        keys |= {f"{a}_{tag}" for a in "AGF"
                 for tag in ("early20", "t1_pre", "t1_post", "arr_pre", "arr_post", "pre20", "end")}
        total = None
        for copy in R.COPIES:
            z = self.load(copy)
            self.assertEqual(set(z), keys, copy)
            self.assertEqual(z["t"].tolist(), [0, 100, 200, 300, 400, 500])
            self.assertEqual(z["frames"].shape, (6, 128, 128))
            self.assertEqual(z["frames"].dtype, np.float32)
            self.assertEqual(z["G_end"].shape, (9, 128, 128))
            s = z["body"] + z["food"]
            np.testing.assert_allclose(s, s[0], rtol=1e-10, atol=0)
            self.assertGreaterEqual(z["A_end"].min(), 0.0)
            total = z
        self.assertIsNotNone(total)

    def test_copies_differ_only_as_scheduled(self):
        z = {c: self.load(c) for c in R.COPIES}
        for copy in ("cw", "ccw", "food"):
            self.assertGreater(np.abs(z[copy]["A_early20"] - z["home"]["A_early20"]).max(), 1e-6)
        self.assertGreater(np.abs(z["cw"]["A_early20"] - z["ccw"]["A_early20"]).max(), 1e-6)
        d = np.abs(z["twin"]["A_early20"] - z["home"]["A_early20"]).max()
        self.assertTrue(0 < d < 1e-5)

    def test_resume_keeps_results(self):
        before = {p.name: p.stat().st_mtime_ns for p in self.folder.iterdir()
                  if p.name != "meta.json"}
        self.assertEqual(R.run_worlds([99], list(R.COPIES), TINY, self.out, 1), 0)
        for name, stamp in before.items():
            self.assertEqual((self.folder / name).stat().st_mtime_ns, stamp, name)
        with self.assertRaises(R.GateError):
            R.load_start(self.folder, 99, {**TINY, "mature_steps": 60})
        start, meta = R.load_start(self.folder, 99, TINY)
        with self.assertRaises(R.GateError):
            R.finished(self.folder, "cw", TINY, "0" * 64)
        self.assertIsNone(R.finished(self.out / "98", "cw", TINY, meta["start_state_sha256"]))

    def test_meta_and_scoring(self):
        self.assertTrue(self.written)
        meta = json.loads((self.folder / "meta.json").read_text())
        self.assertEqual([c["copy"] for c in meta["copies"]], list(R.COPIES))
        with mock.patch.object(S, "PRACTICE", TINY):
            out = S.score_dir(self.out, practice=True)
            self.assertEqual((out["world_count"], out["invalid_seeds"]), (1, []))
            side = self.folder / "cw.run.json"
            text = side.read_text()
            side.write_text(json.dumps({**json.loads(text), "max_rel_drift": 1e-9}))
            try:
                self.assertEqual(S.score_dir(self.out, practice=True)["invalid_seeds"], [99])
            finally:
                side.write_text(text)


if __name__ == "__main__":
    unittest.main()
