"""The NumPy step against the published one-meal numbers, and the pieces around it."""
from __future__ import annotations

import shutil
import tempfile
import unittest
from pathlib import Path

import numpy as np

import check as C
import replay as R

REPO = Path(__file__).resolve().parents[3]


class BodyMap(unittest.TestCase):
    def test_without_ties_it_is_the_published_recipe(self):
        a = np.random.default_rng(1).permutation(R.CELLS).reshape(128, 128).astype(float)
        want = np.linspace(0.012, 0.021, R.CELLS)[R.CELLS - 1 - a.astype(int)]
        self.assertTrue(np.array_equal(R.body_map(a), want))
        self.assertEqual(R.body_map(a)[a == 0][0], 0.021)
        self.assertEqual(R.body_map(a)[a == R.CELLS - 1][0], 0.012)

    def test_ties_share_the_middle_of_their_ranks(self):
        a = np.arange(R.CELLS, dtype=float).reshape(128, 128)
        a.ravel()[:10] = -1.0
        m = R.body_map(a).ravel()
        self.assertTrue(np.all(m[:10] == 0.5 * (R.LEVELS[0] + R.LEVELS[9])))
        self.assertEqual(m[10], R.LEVELS[10])

    def test_rank_correlation_with_ties(self):
        x = np.array([1.0, 1.0, 2.0, 3.0])
        self.assertTrue(np.array_equal(C.ranks(x), [1.5, 1.5, 3.0, 4.0]))
        self.assertAlmostEqual(C.rank_correlation(x, x), 1.0)
        self.assertAlmostEqual(C.rank_correlation(x, -x), -1.0)


class Published(unittest.TestCase):
    def test_all_sixty_published_meals(self):
        seen, worst = set(), 0.0
        for seed in R.TEST_SEEDS:
            start, _, _ = R.load_published(REPO, seed)
            rec, faults = R.published_calibration(REPO, seed, start)
            self.assertEqual(faults, [])
            for m in rec["meals"].values():
                seen.add((seed, m["arm"]))
                worst = max(worst, m["abs"])
        self.assertEqual(len(seen), 60)
        self.assertLessEqual(worst, 1e-12)

    def test_loader_refuses_a_changed_archive(self):
        with tempfile.TemporaryDirectory() as tmp:
            rel = "density/results/modal-61-65"
            shutil.copytree(REPO / rel, Path(tmp) / rel,
                            ignore=shutil.ignore_patterns("verification", "*off.npz", "initial.npz",
                                                          "series.npz"))
            path = Path(tmp) / rel / "records/61/normal_on.npz"
            raw = bytearray(path.read_bytes())
            raw[-200] ^= 1
            path.write_bytes(raw)
            with self.assertRaises(R.CheckError):
                R.load_published(tmp, 61)


if __name__ == "__main__":
    unittest.main()
