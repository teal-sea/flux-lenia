"""Tests for the NumPy replay: published-meal parity, schedule and genome mask."""
import json
import unittest

import numpy as np

import replay as R

ENGINE = R.Engine(R.load_constants(R.ROOT))


class Parity(unittest.TestCase):
    def test_step_reproduces_a_published_meal_and_map(self):
        A, G, F = R.archive_state(R.ROOT, 56)
        M = R.body_map(A)
        pub = R.published_home(R.ROOT, 56)
        self.assertEqual(R.digest(M), pub["cue_sha256"])
        out = ENGINE.run("home", M, A, G, F, 1, 1)
        self.assertLessEqual(abs(out["first_eaten"][0] / out["first_food"][0] - pub["fraction"]), 1e-12)
        self.assertLessEqual(abs(out["A"].sum() + out["F"].sum() - A.sum() - F.sum()) / (A.sum() + F.sum()), 1e-10)
        self.assertGreaterEqual(min(out["A"].min(), out["F"].min()), 0.0)


class Schedule(unittest.TestCase):
    def test_stage_boundaries(self):
        want = {1: 1, 500: 1, 501: 2, 1000: 2, 15001: 31, 15500: 31, 15501: 32, 50000: 32}
        self.assertEqual({s: R.stage_at(s) for s in want}, want)

    def test_offsets_are_constant_inside_chunks(self):
        for k in (0, 4, 5, 154, 155, 499):
            self.assertEqual(R.step_offset("east", 100 * k + 1), R.step_offset("east", 100 * k + 100))
        self.assertEqual(R.step_offset("north", 15501), R.OFFSETS["north"])
        self.assertEqual(R.step_offset("twin", 15501), (0, 0))

    def test_turn_step(self):
        self.assertEqual([R.turn_step(t) for t in (100, 500, 510, 600, 15509, 15510, 50000)],
                         [None, None, 500, 500, 500, 15500, 15500])


class Straddle(unittest.TestCase):
    def test_a_stuck_or_early_schedule_is_told_apart_across_a_stage_advance(self):
        A, G, F = R.archive_state(R.ROOT, 56)
        M = R.body_map(A)
        ran = ENGINE.run("north", M, A, G, F, 491, 510)["A"]
        for stage in (R.stage_at(500), R.stage_at(501)):
            other = ENGINE.run("north", M, A, G, F, 491, 510, stage=stage)["A"]
            self.assertGreater(np.max(np.abs(other - ran)), 1e-4)


class Maps(unittest.TestCase):
    def test_fixed_range_map_averages_ties(self):
        A = np.zeros((3, 128, 128))
        A[0, 0, 0] = 1.0
        M = R.body_map(A)
        ladder = np.linspace(0.012, 0.021, 16384)[::-1]
        self.assertEqual(M[0, 0], ladder[-1])
        self.assertEqual(M[5, 5], 0.5 * (ladder[0] + ladder[-2]))

    def test_rank_correlation(self):
        a = np.arange(12.0).reshape(3, 4)
        self.assertAlmostEqual(R.rank_corr(a, a ** 3), 1.0, places=14)
        self.assertAlmostEqual(R.rank_corr(a, -a), -1.0, places=14)


class GenomeMask(unittest.TestCase):
    def test_each_component_uses_its_own_channel(self):
        A = np.zeros((3, 4, 4))
        A[0, 0, 0] = 1.0
        A[1, 1, 1] = 1.0                      # channel 2 stays empty
        want = np.zeros((9, 4, 4))
        got = want.copy()
        got[0, 1, 1] = 5.0                    # component 0: channel 0 is empty there
        got[8, 0, 0] = 7.0                    # component 8: channel 2 is empty everywhere
        self.assertEqual(R.g_diff_where_channel_body(got, want, A), 0.0)
        got[3, 1, 1] = 0.25                   # component 3: channel 1 has body there
        self.assertEqual(R.g_diff_where_channel_body(got, want, A), 0.25)
        self.assertEqual(R.g_diff_where_channel_body(got, want, np.zeros_like(A)), 0.0)


if __name__ == "__main__":
    unittest.main()