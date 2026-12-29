import tempfile
import unittest
from pathlib import Path

import numpy as np

import replay as R

ROOT = Path(__file__).resolve().parents[3]


class Maps(unittest.TestCase):
    def test_constants_are_the_pinned_file(self):
        self.assertEqual(R.sha256_bytes((ROOT / R.CONSTANTS_REL).read_bytes()), R.CONSTANTS_SHA256)

    def test_body_map_is_fixed_range_with_averaged_ties(self):
        a = np.arange(R.CELLS, dtype=float).reshape(128, 128)
        m = R.body_map(a)
        self.assertEqual((m[0, 0], m[-1, -1]), (0.021, 0.012))
        flat = R.body_map(np.ones((128, 128)))
        self.assertTrue(np.all(flat == 0.5 * (R.LEVELS[0] + R.LEVELS[-1])))

    def test_shifts_point_the_stated_way(self):
        A = np.zeros((3, 128, 128))
        A[0, 64, 64] = 1.0
        maps = R.sensor_maps(A)
        for copy, cell in (("home", (64, 64)), ("north", (32, 64)), ("east", (64, 96)),
                           ("south", (96, 64)), ("west", (64, 32)), ("twin", (64, 64))):
            self.assertEqual(np.unravel_index(np.argmin(maps[copy]), (128, 128)), cell, copy)
        self.assertIs(maps["twin"], maps["home"])

    def test_only_the_twin_start_is_perturbed(self):
        start = (np.ones((3, 128, 128)), np.ones((9, 128, 128)), np.ones((128, 128)))
        for copy in R.COPIES:
            A, G, F = R.copy_start(start, copy)
            self.assertIs(G, start[1])
            self.assertIs(F, start[2])
            self.assertEqual(A is start[0], copy != "twin")
        twin = R.copy_start(start, "twin")[0]
        self.assertLess(np.abs(twin - 1).max(), 1e-8)
        self.assertGreater(np.abs(twin - 1).max(), 0)

    def test_frame_grid(self):
        self.assertEqual(R.frame_steps(200), [0, 100])
        self.assertEqual(R.frame_steps(10000), [0, 100, 300, 1000, 3000, 5000, 10000])


class Inputs(unittest.TestCase):
    def test_practice_is_refused_on_test_worlds(self):
        with tempfile.TemporaryDirectory() as d:
            for seed in R.TEST_SEEDS:
                with self.assertRaises(R.CheckError):
                    R.practice_run(None, seed, 100, d, "x")
                with self.assertRaises(R.CheckError):
                    R.load_outside(d, seed)
            with self.assertRaises(R.CheckError):
                R.practice_run(None, 68, 150, d, "x")

    def test_one_published_meal_and_a_wrong_start(self):
        start = R.load_published(ROOT, 56)[0]
        record, faults = R.published_calibration(ROOT, 56, start)
        self.assertEqual((faults, len(record["meals"])), ([], 5))
        moved = (np.roll(start[0], 1, axis=1), start[1], start[2])
        self.assertTrue(R.published_calibration(ROOT, 56, moved)[1])


if __name__ == "__main__":
    unittest.main()
