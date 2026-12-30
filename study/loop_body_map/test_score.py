"""Scorer tests on made up records: every threshold at and just past its boundary."""
import json
import math
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import score as S  # noqa: E402

UP = math.inf


def blob(row=40, col=50):
    y, x = np.mgrid[0:128, 0:128]
    dy = (y - row + 64) % 128 - 64
    dx = (x - col + 64) % 128 - 64
    return np.exp(-(dy ** 2 / 60.0 + dx ** 2 / 90.0))


def world(seed=101, loop_food=1.0, home_food=1.0, live_food=1.0, follow=True):
    """A small loop (L = 32) in which the loop copies sit exactly on their corners."""
    B0, corners = blob(), S.corners(32)
    t = np.arange(0, 1001, 100)

    def copy(places, late):
        food = np.full(t.size, 1.0)
        food[t > 256] = late  # after t_w4 = 4 * 32 * 2
        out = {"t": t, "food": food, "corr_sched": np.linspace(1.0, 0.7, t.size)}
        for tag, place in zip(("B_w1", "B_w2", "B_w3", "B_end"), places):
            out[tag] = np.roll(B0, corners[place], axis=(0, 1))
        return out

    still = ("H",) * 4
    copies = {"home": copy(still, home_food), "twin": copy(still, home_food),
              "food": copy(still, live_food),
              "cw": copy(("N", "NE", "E", "H") if follow else still, loop_food),
              "ccw": copy(("E", "NE", "N", "H") if follow else still, loop_food)}
    return {"seed": seed, "group": S.group_of(seed), "leg_cells": 32, "step_interval": 2,
            "steps": 1000, "B0": B0, "copies": copies}


def matches(H=0.0, N=0.0, NE=0.0, E=0.0):
    return {"H": H, "N": N, "NE": NE, "E": E}


class Quantities(unittest.TestCase):
    def test_rank_corr_with_ties(self):
        x = np.array([1.0, 1.0, 2.0, 3.0])
        self.assertEqual(S.average_ranks(x).tolist(), [1.5, 1.5, 3.0, 4.0])
        self.assertAlmostEqual(S.rank_corr(x, x), 1.0, places=15)
        self.assertAlmostEqual(S.rank_corr(x, -x), -1.0, places=15)
        self.assertTrue(math.isnan(S.rank_corr(x, np.ones(4))))

    def test_circular_shift_error(self):
        B = blob(2, 126)
        self.assertLess(S.circular_shift_error(B, B, (0, 0)), 1e-9)
        self.assertAlmostEqual(S.circular_shift_error(np.roll(B, (-5, 4), (0, 1)), B, (0, 0)),
                               math.hypot(5, 4), places=9)
        self.assertLess(S.circular_shift_error(np.roll(B, (-32, 32), (0, 1)), B, (-32, 32)), 1e-9)

    def test_late_window(self):
        t = np.arange(0, 80001, 100)
        food = np.where(t > 64000, 2.0, 100.0)
        self.assertEqual(int(((t > 64000) & (t <= 80000)).sum()), 160)
        self.assertEqual(S.late_left(t, food, 64000, 80000), 2.0)
        p = np.arange(0, 1001, 100)
        self.assertEqual(S.late_left(p, p.astype(float), 800, 1000), 950.0)


class Rules(unittest.TestCase):
    def test_anchor(self):
        self.assertTrue(S.anchor(matches(H=0.40, N=0.19))[2])
        self.assertFalse(S.anchor(matches(H=np.nextafter(0.40, 0), N=0.0))[2])
        self.assertTrue(S.anchor(matches(H=0.5, E=0.3))[2])
        self.assertFalse(S.anchor(matches(H=0.5, E=np.nextafter(0.3, UP)))[2])

    def test_away_waypoint(self):
        hit = lambda m, stay=0.8, target="N": S.away_waypoint(m, stay, target, 1)["hit"]
        self.assertTrue(hit(matches(N=0.5, H=0.3)))
        self.assertFalse(hit(matches(N=0.5, H=np.nextafter(0.3, UP))))
        self.assertTrue(hit(matches(N=0.5, NE=0.375)))
        self.assertFalse(hit(matches(N=0.5, E=0.45)))
        self.assertTrue(hit(matches(N=0.4)))
        self.assertFalse(hit(matches(N=np.nextafter(0.4, 0))))
        self.assertEqual(S.away_waypoint(matches(N=0.5, H=0.45), 0.8, "N", 1)["other_max"], 0.45)

    def test_return_waypoint(self):
        hit = lambda m, stay=0.8: S.return_waypoint(m, stay, 1)["hit"]
        self.assertTrue(hit(matches(H=0.5, NE=0.3)))
        self.assertFalse(hit(matches(H=0.5, NE=np.nextafter(0.3, UP))))
        self.assertTrue(hit(matches(H=0.4)))
        self.assertFalse(hit(matches(H=np.nextafter(0.4, 0))))

    def test_feeding_bar(self):
        self.assertTrue(S.feeds(1.05 * 2.0, 2.0))
        self.assertFalse(S.feeds(np.nextafter(1.05 * 2.0, UP), 2.0))


class World(unittest.TestCase):
    def test_full_loop(self):
        w = S.judge(world())
        self.assertTrue(w["c1_pass"] and w["both_complete_loop"] and w["both_loop_and_feed"])
        self.assertTrue(w["home_stands_in"])
        self.assertEqual(w["loops"]["cw"]["waypoints_hit"], 4)
        self.assertEqual([w["loops"]["ccw"]["waypoints"][k]["target"]
                          for k in ("w1", "w2", "w3", "end")], ["E", "NE", "N", "H"])
        self.assertLess(w["loops"]["cw"]["final_pos_error_cells"], 1e-9)
        self.assertEqual(w["loops"]["cw"]["min_sched_corr"], 0.7)

    def test_wrong_direction_misses(self):
        bad = world()
        bad["copies"]["cw"], bad["copies"]["ccw"] = bad["copies"]["ccw"], bad["copies"]["cw"]
        w = S.judge(bad)
        self.assertEqual(w["loops"]["cw"]["waypoints_hit"], 2)
        self.assertFalse(w["either_completes_loop"])

    def test_staying_home_hits_only_the_return(self):
        w = S.judge(world(follow=False))
        self.assertEqual(w["loops"]["cw"]["waypoints_hit"], 1)

    def test_no_anchor_means_no_completed_loop(self):
        bad = world()
        bad["copies"]["home"]["B_end"] = np.roll(bad["B0"], (-32, 0), axis=(0, 1))
        w = S.judge(bad)
        self.assertFalse(w["c1_pass"] or w["either_completes_loop"] or w["home_stands_in"])

    def test_feeding(self):
        w = S.judge(world(loop_food=1.2))
        self.assertTrue(w["both_complete_loop"])
        self.assertFalse(w["both_loop_and_feed"])
        self.assertAlmostEqual(w["loops"]["cw"]["food_ratio_vs_home"], 1.2)
        self.assertEqual(w["loops"]["cw"]["peak_food_ratio"], 1.2)
        self.assertFalse(S.judge(world(home_food=1.1))["home_stands_in"])


def judged(seed, value=True):
    return {"seed": seed, "group": S.group_of(seed), "flag": value}


class Study(unittest.TestCase):
    def rule(self, fails=(), invalid=(), drop=()):
        rows = [judged(s, s not in fails) for s in S.TEST_SEEDS if s not in drop]
        return S.study_rule(rows, "flag", list(invalid))

    def test_bars(self):
        self.assertEqual(self.rule()["verdict"], "pass")
        self.assertEqual(self.rule(fails=(101, 106))["verdict"], "pass")
        self.assertEqual(self.rule(fails=(101, 102, 106))["verdict"], "fail")
        got = self.rule(fails=(101, 102))
        self.assertEqual((got["verdict"], got["by_group"]), ("pass", {"batch_a": 3, "batch_b": 5}))
        self.assertEqual(self.rule(fails=(101, 102, 103))["verdict"], "fail")
        self.assertEqual(self.rule(drop=(110,))["verdict"], "incomplete")
        self.assertEqual(self.rule(invalid=(110,), drop=(110,))["verdict"], "incomplete")
        self.assertEqual(S.study_rule([judged(99)], "flag", [])["total"], 0)

    def test_output_schema(self):
        out = S.evaluate([S.judge(world(s)) for s in (106, 101)])
        self.assertEqual(set(out), {
            "study", "practice", "complete", "world_count", "invalid_seeds", "incomplete_seeds",
            "primary", "loops_and_feeds", "home_stands_in", "c1_anchor", "loop_totals",
            "aggregates", "worlds"})
        self.assertEqual([w["seed"] for w in out["worlds"]], [101, 106])
        self.assertEqual(out["loop_totals"], {
            "total_loops": 4, "completes_loop": 4, "feeds_within_5pct": 4, "loops_and_feeds": 4,
            "waypoints_hit": 16, "total_waypoints": 16})
        self.assertEqual(set(out["worlds"][0]["loops"]["cw"]), {
            "copy", "waypoints", "waypoints_hit", "completes_loop", "left", "food_ratio_vs_home",
            "feeds_within_5pct", "loops_and_feeds", "peak_food_ratio", "min_sched_corr",
            "final_pos_error_cells"})
        self.assertEqual(set(out["worlds"][0]["loops"]["cw"]["waypoints"]["w1"]),
                         {"target", "step", "target_match", "home_match", "other_max", "hit"})
        self.assertEqual(len(out["aggregates"]), 9)
        json.loads(S.text_of(out))

    def test_empty_and_partial_folders(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "101").mkdir()
            out = S.score_dir(Path(d))
            self.assertEqual(out["incomplete_seeds"], list(S.TEST_SEEDS))
            self.assertEqual(out["primary"]["verdict"], "incomplete")
            self.assertIsNone(out["aggregates"]["median_w1_match"])
            with self.assertRaises(ValueError):
                S.score_dir(Path(d), practice=True)

    def test_write_once_and_check(self):
        with tempfile.TemporaryDirectory() as d:
            out = str(Path(d) / "score.json")
            args = ["--runs", d, "--out", out]
            self.assertEqual(S.main(args), 0)
            self.assertEqual(S.main(args + ["--check"]), 0)
            with self.assertRaises(FileExistsError):
                S.main(args)


if __name__ == "__main__":
    unittest.main()
