import unittest

import numpy as np

import rules


def copy(matches=None, left=100.0, first20=0.0):
    return {"left": left, "first20": first20, "course": {},
            "matches": {**{p: 0.0 for p in rules.PLACES}, **(matches or {})}}


def good_copies(follow=rules.DIRS, unfed=()):
    out = {"home": copy({"home": 0.8}, first20=1e-3), "twin": copy({"home": 0.8})}
    for d in rules.DIRS:
        out[d] = copy({d: 0.8} if d in follow else {"home": 0.8}, left=200.0 if d in unfed else 100.0)
    return out


def world(seed, valid=True, **kw):
    w = {"seed": seed, "group": rules.group_of(seed), "valid": valid}
    w["copies"] = good_copies(**kw) if valid else None
    return w


def flags(dir_matches, left=100.0, home_match=0.4):
    copies = {"home": copy({"home": home_match}), "north": copy(dir_matches, left=left)}
    return rules.direction_flags(copies, "north")


class Boundaries(unittest.TestCase):
    def test_left_home_right_way_formed(self):
        self.assertTrue(flags({"north": 0.2})["left_home"])
        self.assertFalse(flags({"north": np.nextafter(0.2, 0)})["left_home"])
        self.assertTrue(flags({"north": 0.2, "east": 0.1})["right_way"])
        self.assertFalse(flags({"north": 0.2, "east": np.nextafter(0.1, 1)})["right_way"])
        self.assertTrue(flags({"north": 0.4}, home_match=0.8)["formed"])
        self.assertFalse(flags({"north": np.nextafter(0.4, 0)}, home_match=0.8)["formed"])

    def test_fed(self):
        self.assertTrue(flags({}, left=1.05 * 100.0)["fed"])
        self.assertFalse(flags({}, left=np.nextafter(1.05 * 100.0, 200))["fed"])

    def test_c1(self):
        c = good_copies()
        c["home"]["matches"] = {"home": 0.4, "north": 0.2, "east": 0.0, "south": 0.0, "west": 0.0}
        self.assertTrue(rules.c1_holds(c))
        c["home"]["matches"]["north"] = np.nextafter(0.2, 1)
        self.assertFalse(rules.c1_holds(c))
        c["home"]["matches"].update(home=np.nextafter(0.4, 0), north=0.0)
        self.assertFalse(rules.c1_holds(c))

    def test_c2(self):
        def c2(left=100.0, home=0.15, twin_home=0.15, north=0.0):
            return rules.c2_holds({"home": copy({"home": home}),
                                   "twin": copy({"home": twin_home, "north": north}, left=left)})
        self.assertTrue(c2(left=105.0))
        self.assertFalse(c2(left=np.nextafter(105.0, 200)))
        self.assertTrue(c2(twin_home=0.0))
        self.assertFalse(c2(twin_home=0.0, north=0.2))
        self.assertFalse(c2(home=np.nextafter(0.15, 1), twin_home=0.0))

    def test_quantities(self):
        self.assertEqual(rules.left([0, 100, 200, 300, 400, 500], [9, 9, 9, 9, 9, 3], 500), 3.0)
        self.assertEqual(rules.first20(np.full(100, 2.0), [10.0]), 0.2)
        self.assertEqual(rules.rank_corr([1, 2, 2, 3], [10, 20, 20, 30]), 1.0)


class Study(unittest.TestCase):
    def test_clean_pass(self):
        s = rules.evaluate([world(x) for x in rules.TEST_SEEDS])
        self.assertEqual(s["primary"], {"verdict": "pass", "count": 10, "valid": 10,
                                        "by_group": {"pulse": 5, "density": 5}, "met": True})
        self.assertEqual(s["reading"], "steers and stays fed")
        self.assertEqual(s["direction_totals"],
                         {"follows": 40, "steers_and_feeds": 40, "home_preferred": 0, "of": 40})
        self.assertEqual(s["unscored"], [])

    def test_feeding_cost_and_staying_home(self):
        cost = rules.evaluate([world(x, unfed=("north", "east")) for x in rules.TEST_SEEDS])
        self.assertEqual(cost["reading"], "steers at a feeding cost")
        stay = rules.evaluate([world(x, follow=()) for x in rules.TEST_SEEDS])
        self.assertEqual((stay["primary"]["verdict"], stay["reading"]), ("fail", "stays near home"))

    def test_invalid_worlds_are_neither_hit_nor_miss(self):
        def run(bad):
            return rules.evaluate([world(x, valid=x not in bad) for x in rules.TEST_SEEDS])
        two = run((56, 61))
        self.assertIs(two["primary"]["met"], True)
        self.assertEqual(two["worlds"][0], {"seed": 56, "group": "pulse", "valid": False})
        self.assertEqual(two["values"][0], {"seed": 56, "copies": None})
        three = run((56, 57, 58))
        self.assertIsNone(three["primary"]["met"])
        self.assertIsNone(three["controls"]["c1_home_anchor"]["met"])
        self.assertEqual(three["primary"]["verdict"], "undetermined")
        self.assertIsNone(three["reading"])

    def test_false_when_open_slots_cannot_help(self):
        rows = [rules.judge(world(x, follow=() if x < 59 else rules.DIRS)) for x in rules.TEST_SEEDS]
        self.assertIs(rules.tally(rows, lambda w: w["world_follows"])["met"], False)

    def test_verdict_order(self):
        t = {"met": True}
        self.assertEqual(rules.verdict_of(t, False, False), "not testable")
        self.assertEqual(rules.verdict_of(t, None, False), "unresolved, copies diverge too much")
        self.assertEqual(rules.verdict_of(t, None, True), "undetermined")
        self.assertEqual(rules.verdict_of({"met": False}, True, True), "fail")

    def test_missing_world_is_listed(self):
        s = rules.evaluate([world(x) for x in range(56, 65)])
        self.assertEqual(s["unscored"], [65])

    def test_directions_are_nested(self):
        entry = rules.judge(world(56))
        self.assertEqual(set(entry["directions"]), set(rules.DIRS))
        self.assertFalse(set(rules.DIRS) & set(entry))
        s = rules.evaluate([world(x, follow=("north",)) for x in rules.TEST_SEEDS])
        self.assertEqual(s["by_direction"]["north"]["follows"]["count"], 10)
        self.assertEqual(s["by_direction"]["east"]["follows"]["count"], 0)

    def test_outside_worlds_add_nothing_to_study_counts(self):
        tests = [world(x) for x in rules.TEST_SEEDS]
        self.assertEqual(rules.evaluate(tests)["controls"],
                         rules.evaluate(tests + [world(68)])["controls"])
        self.assertEqual(rules.evaluate(tests + [world(68)])["primary"]["count"], 10)
        self.assertEqual(rules.evaluate(tests + [world(68)])["primary"]["valid"], 10)

    def test_no_scored_world(self):
        self.assertEqual(rules.evaluate([], outside=False)["unscored"], list(rules.TEST_SEEDS))
        self.assertEqual(rules.evaluate([], outside=True)["unscored"], [])

    def test_practice_only(self):
        s = rules.evaluate([world(68)])
        self.assertEqual(s["unscored"], [])
        self.assertIsNone(s["primary"]["met"])
        self.assertEqual((s["primary"]["count"], s["primary"]["valid"]), (0, 0))
        self.assertEqual(s["by_direction"]["west"]["follows"]["count"], 0)
        self.assertEqual([s["controls"][k]["count"] for k in ("c1_home_anchor", "c2_noise")], [0, 0])
        self.assertEqual((len(s["worlds"]), len(s["values"])), (1, 1))
        self.assertIsNone(s["controls"]["c2_noise"]["met"])
        self.assertIsNone(s["reading"])
        self.assertEqual(s["direction_totals"]["of"], 0)


if __name__ == "__main__":
    unittest.main()
