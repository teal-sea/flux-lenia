"""Focused checks of the renderer's guards and encoding. No archive or simulation."""
import unittest

import numpy as np

from study.light.visuals.retreat import render as V


class Guards(unittest.TestCase):
    def test_restore_uses_each_frames_whole_peak(self):
        g = np.zeros((2, 2, 4, 4), dtype=np.uint8)
        g[:, 0, 1, 2], g[:, 1, 0, 0] = 255, 255
        d = V.restore(g, [2., 6.])
        self.assertEqual((d[0, 1, 2], d[1, 1, 2], d[0, 0, 0]), (2., 6., 0.))

    def test_smoke_and_fabricated_records_are_rejected(self):
        V.reject_unreal('screen', [{}])
        for mode, records in (('smoke', [{}]), ('screen', [{}, {'synthetic_fixture': True}])):
            with self.assertRaises(ValueError):
                V.reject_unreal(mode, records)

    def test_score_comparison(self):
        self.assertTrue(V.same({'a': [1.0, True]}, {'a': [1.0 + 1e-12, True]}))
        self.assertFalse(V.same({'a': [1.0]}, {'a': [1.1]}))
        self.assertFalse(V.same({'a': True}, {'a': 1}))

    def test_display_is_fixed(self):
        self.assertEqual((V.SEED, V.FIRST, V.ARMS, len(V.STEPS)), (3103, 'pN', ('full', 'reverse'), 21))
        self.assertEqual([V.lamp_state('full', t)[:2] for t in (900, 1000)], [(True, False), (False, False)])
        self.assertEqual(V.lamp_state('reverse', 1000)[:2], (False, True))


if __name__ == '__main__':
    unittest.main()
