import unittest

import numpy as np

import replay as R
import rules

PLAN = R.Plan(0, 4, 100, 200, 100)


def body():
    return np.random.default_rng(3).random((16, 16))


def copies(B0, L=4, food=10.0):
    out = {}
    t = np.arange(0, PLAN.steps + 1, 100)
    for copy in R.COPIES:
        ws = [B0] * 3
        if copy in R.LOOPS:
            ws = [R.shifted(B0, R.offset(copy, i * 400, PLAN)) for i in (1, 2, 3)]
        out[copy] = {"B_w1": ws[0], "B_w2": ws[1], "B_w3": ws[2], "B_end": B0.copy(), "t": t,
                     "food": np.full(t.size, food), "corr_sched": np.ones(t.size)}
    return out


def world(seed, flag=True):
    w = rules.score_world(seed, body(), copies(body()), PLAN)
    for k in ("both_complete_loop", "both_loop_and_feed", "home_stands_in", "c1_pass"):
        w[k] = flag
    return w


class Ranks(unittest.TestCase):
    def test_ties_get_average_ranks(self):
        np.testing.assert_array_equal(rules._ranks([5.0, 1.0, 5.0, 7.0]), [2.5, 1.0, 2.5, 4.0])
        self.assertAlmostEqual(rules.rank_corr([1, 2, 3, 4], [1, 8, 27, 64]), 1.0, delta=1e-15)

    def test_shift_error_wraps_round_the_torus(self):
        B = np.zeros((16, 16))
        B[0, 0] = 1.0
        self.assertAlmostEqual(rules.circular_shift_error(np.roll(B, -3, 0), B, (0, 0)), 3.0, delta=1e-12)
        self.assertAlmostEqual(rules.circular_shift_error(np.roll(B, (-3, 4), (0, 1)), B, (-3, 4)),
                               0.0, delta=1e-12)


class Waypoints(unittest.TestCase):
    def test_away_boundaries(self):
        m = {"H": 0.0, "N": 0.2, "NE": 0.1, "E": 0.0}
        self.assertTrue(rules.away_waypoint(m, "N", 1, 0.4)["hit"])
        self.assertFalse(rules.away_waypoint({**m, "H": 0.01}, "N", 1, 0.4)["hit"])
        self.assertFalse(rules.away_waypoint({**m, "NE": 0.11}, "N", 1, 0.4)["hit"])
        self.assertFalse(rules.away_waypoint(m, "N", 1, 0.41)["hit"])

    def test_return_boundaries(self):
        m = {"H": 0.2, "N": 0.0, "NE": -0.1, "E": 0.0}
        self.assertTrue(rules.return_waypoint(m, 1, 0.4)["hit"])
        self.assertFalse(rules.return_waypoint({**m, "N": 0.01}, 1, 0.4)["hit"])
        self.assertFalse(rules.return_waypoint(m, 1, 0.41)["hit"])


class Worlds(unittest.TestCase):
    def test_a_followed_loop_completes_and_order_matters(self):
        B0 = body()
        data = copies(B0)
        w = rules.score_world(101, B0, data, PLAN)
        self.assertTrue(w["c1_pass"] and w["both_complete_loop"] and w["both_loop_and_feed"])
        self.assertEqual(w["loops"]["cw"]["waypoints"]["w1"]["target"], "N")
        self.assertEqual(w["loops"]["ccw"]["waypoints"]["w1"]["target"], "E")
        data["cw"], data["ccw"] = data["ccw"], data["cw"]
        w = rules.score_world(101, B0, data, PLAN)
        self.assertEqual(w["loops"]["cw"]["waypoints_hit"], 2)

    def test_no_anchor_means_no_loop(self):
        B0 = body()
        data = copies(B0)
        data["home"]["B_end"] = R.shifted(B0, (5, 5))
        w = rules.score_world(101, B0, data, PLAN)
        self.assertFalse(w["c1_pass"] or w["either_completes_loop"] or w["home_stands_in"])

    def test_late_window_and_five_percent(self):
        B0 = body()
        data = copies(B0)
        data["cw"]["food"] = np.where(data["cw"]["t"] > 1600, 10.5, 99.0)
        data["ccw"]["food"] = np.where(data["ccw"]["t"] > 1600, 10.51, 0.0) + (data["ccw"]["t"] == 0)
        w = rules.score_world(101, B0, data, PLAN)
        self.assertTrue(w["loops"]["cw"]["feeds_within_5pct"])
        self.assertFalse(w["loops"]["ccw"]["feeds_within_5pct"])
        self.assertEqual(w["loops"]["cw"]["left"], 10.5)


class Study(unittest.TestCase):
    def test_needs_eight_total_and_three_per_group(self):
        def verdict(passing):
            ws = [world(s, s in passing) for s in R.TEST_SEEDS]
            return rules.study_score(ws, False, [], [])["primary"]["verdict"]

        self.assertEqual(verdict(range(101, 109)), "pass")
        self.assertEqual(verdict(range(103, 111)), "pass")
        self.assertEqual(verdict(range(101, 108)), "fail")

    def test_incomplete_and_practice(self):
        ws = [world(s) for s in R.TEST_SEEDS]
        self.assertEqual(rules.study_score(ws[:9], False, [110], [])["primary"]["verdict"], "incomplete")
        p = rules.study_score([world(99)], True, [], [])
        self.assertEqual((p["world_count"], p["primary"]["total"], p["complete"]), (1, 0, False))
        self.assertEqual(p["loop_totals"]["total_waypoints"], 8)
        self.assertIsNone(rules.study_score([], False, [], [101])["aggregates"]["median_w1_match"])

    def test_compare_is_strict_about_types_and_keys(self):
        self.assertEqual(rules.compare({"a": 1.0, "b": [True]}, {"a": 1.0 + 1e-14, "b": [True]}), [])
        for other in ({"a": 1.0, "b": [1]}, {"a": 1.1, "b": [True]}, {"a": 1.0},
                      {"a": 1.0, "b": [True], "c": 0}):
            self.assertTrue(rules.compare({"a": 1.0, "b": [True]}, other), other)


if __name__ == "__main__":
    unittest.main()
