"""python -B study/light/fable_check/test_check.py"""
import unittest

import numpy as np

import check as K


class Definitions(unittest.TestCase):
    def test_periodic_distance(self):
        self.assertAlmostEqual(K.dist((1, 64), (127, 64)), 2)
        self.assertAlmostEqual(K.dist((126, 2), (2, 127)), 5)      # 4 and 3 across a corner
        self.assertAlmostEqual(K.dist((0, 0), (64, 0)), 64)
        w = np.zeros((K.N, K.N))
        w[126:, 10] = w[:3, 10] = 1                                # rows 126..2 across the edge
        self.assertLess(K.dist(K.center(w), (0, 10)), 1e-9)
        self.assertAlmostEqual(K.approach((120, 64), (124, 64), (4, 64)), 1 / 3)

    def test_nested_cutoffs(self):
        yes, no = [True] * 3, [True, True, False]
        self.assertFalse(K.mask_passes(no))
        # Every lamp passes for some two masks, but only one mask passes all three.
        masks = [K.mask_passes(m) for m in (yes, no, [False, True, True])]
        self.assertFalse(K.start_passes(masks))
        self.assertTrue(K.start_passes([True, False, True]))
        self.assertFalse(K.study_passes([True] * 9 + [False] * 3))
        self.assertTrue(K.study_passes([True] * 10 + [False] * 2))
        self.assertFalse(K.study_passes([True] * 11))              # incomplete panel


if __name__ == "__main__":
    unittest.main()
