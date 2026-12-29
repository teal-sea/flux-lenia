"""Tests for the decision rules and the score schema on synthetic worlds."""
import copy
import unittest

import numpy as np

import replay as R
import rules

KEYS = {"schema", "unscored", "controls", "primary", "follows", "beats_jump_food", "beats_jump_match",
        "all_four_follow", "all_four_steer_and_feed", "by_direction", "direction_totals", "reading",
        "worlds", "values"}


def value(at, left=100.0, match=0.6):
    matches = {p: 0.0 for p in R.PLACES}
    matches[at] = match
    return {"left": left, "peak_food": 120.0, "food0": 100.0, "matches": matches,
            "first20": 0.003, "course": {}}


def world(seed, moved=True, fed=True, valid=True):
    copies = {"home": value("home"), "twin": value("home")}
    for d in R.DIRS:
        copies[d] = value(d if moved else "home", left=100.0 if fed else 110.0)
    return {"seed": seed, "group": R.group_of(seed), "valid": valid, "copies": copies if valid else None}


def jump():
    values = []
    for s in R.TEST_SEEDS:
        c = {d: value(d, left=103.0, match=0.5) for d in R.DIRS}
        c["home"] = value("home")
        values.append({"seed": s, "copies": c})
    return {"values": values}


def score(worlds):
    return rules.evaluate(worlds, jump())


class Rules(unittest.TestCase):
    def test_all_steer_and_feed(self):
        s = score([world(n) for n in reversed(R.TEST_SEEDS)])
        self.assertEqual(set(s), KEYS)
        self.assertEqual(s["schema"], "gradual-body-map-score/1")
        self.assertEqual((s["primary"]["verdict"], s["primary"]["count"], s["primary"]["by_group"]),
                         ("pass", 10, {"pulse": 5, "density": 5}))
        self.assertEqual(s["reading"], "steers and stays fed")
        self.assertEqual(s["controls"]["c1_home_anchor"], {"met": True, "count": 10})
        self.assertEqual(s["direction_totals"], {"follows": 40, "steers_and_feeds": 40, "beats_jump_food": 40,
                                                 "beats_jump_match": 40, "home_preferred": 0, "of": 40})
        self.assertEqual([w["seed"] for w in s["worlds"]], list(R.TEST_SEEDS))
        self.assertNotIn("copies", s["worlds"][0])
        d = s["worlds"][0]["directions"]["north"]
        self.assertEqual((d["food_ratio"], d["peak_over_start"], d["jump_ratio"], d["jump_match"]),
                         (1.0, 1.2, 1.03, 0.5))

    def test_readings_at_a_cost_near_home_and_lost(self):
        self.assertEqual(score([world(n, fed=False) for n in R.TEST_SEEDS])["reading"],
                         "steers at a feeding cost")
        self.assertEqual(score([world(n, moved=False) for n in R.TEST_SEEDS])["reading"],
                         "stays near home")
        lost = [world(n, moved=False) for n in R.TEST_SEEDS]
        for w in lost:
            for d in R.DIRS:
                w["copies"][d]["matches"] = {p: 0.0 for p in R.PLACES}
        self.assertEqual(score(lost)["reading"], "loses lock during slide")

    def test_thresholds(self):
        w = world(56)
        w["copies"]["north"]["left"] = 105.0
        w["copies"]["east"]["left"] = 105.001
        w["copies"]["south"]["matches"] = dict(w["copies"]["south"]["matches"], north=0.55)
        r = score([w])["worlds"][0]
        self.assertEqual([r["directions"][d]["fed"] for d in ("north", "east")], [True, False])
        self.assertFalse(r["directions"]["south"]["right_way"])
        self.assertEqual((r["n_follows"], r["world_follows"], r["all_four_follow"]), (3, True, False))

    def test_noise_and_anchor_controls_override_the_verdict(self):
        noisy = [world(n) for n in R.TEST_SEEDS]
        for w in noisy[:3]:
            w["copies"]["twin"]["left"] = 120.0
        self.assertEqual(score(noisy)["primary"]["verdict"], "unresolved, copies diverge too much")
        weak = copy.deepcopy(noisy)
        for w in weak[:3]:
            w["copies"]["home"]["matches"]["home"] = 0.1
        self.assertEqual(score(weak)["follows"]["verdict"], "not testable")

    def test_invalid_is_listed_incomplete_is_unscored(self):
        s = score([world(56), world(57, valid=False)])
        self.assertEqual(s["unscored"], list(range(58, 66)))
        self.assertEqual(s["worlds"][1], {"seed": 57, "group": "pulse", "valid": False})
        self.assertEqual(s["values"][1], {"seed": 57, "copies": None})
        self.assertIsNone(s["primary"]["met"])
        self.assertEqual(s["primary"]["verdict"], "undetermined")

    def test_practice_only_has_no_study_counts(self):
        s = score([world(66)])
        self.assertEqual(s["unscored"], [])
        self.assertEqual(s["controls"]["c2_noise"], {"met": None, "count": 0})
        self.assertIsNone(s["primary"]["met"])
        self.assertIsNone(s["reading"])
        self.assertEqual(s["direction_totals"]["of"], 0)
        w = s["worlds"][0]
        self.assertIsNone(w["world_beats_jump_food"])
        self.assertIsNone(w["directions"]["west"]["beats_jump_match"])

    def test_copy_record_windows(self):
        A = np.random.default_rng(1).random((3, 128, 128))
        t = np.arange(0, 1001, 100)
        rec = rules.copy_record(t, np.arange(11.0), np.full(100, 2.0), np.full(100, 4.0), A,
                                A.sum(axis=0), {k: np.arange(11.0) for k in rules.HELD})
        self.assertEqual((rec["left"], rec["peak_food"], rec["food0"], rec["first20"]),
                         (9.5, 10.0, 0.0, 0.5))
        self.assertEqual(list(rec["course"]), ["1000"])
        self.assertEqual(rec["course"]["1000"]["held_current"], 10.0)
        self.assertAlmostEqual(rec["matches"]["home"], 1.0, places=14)

    def test_score_comparison(self):
        a = score([world(n) for n in R.TEST_SEEDS])
        b = copy.deepcopy(a)
        b["worlds"][0]["directions"]["north"]["food_ratio"] += 1e-15
        self.assertTrue(rules.compare(a, b)["match"])
        b["worlds"][0]["directions"]["north"]["fed"] = 1
        b["values"][0]["copies"]["home"]["left"] += 1e-6
        del b["reading"]
        out = rules.compare(a, b)
        self.assertFalse(out["match"])
        self.assertEqual(out["differences"], 3)


if __name__ == "__main__":
    unittest.main()
