"""Scorer tests on made-up records: every inclusive and strict boundary. NumPy only."""
import sys
import unittest
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import score as S  # noqa: E402

GROUPS = {s: g for g, r in (("reversal", range(51, 56)), ("pulse", range(56, 61)),
                            ("density", range(61, 66))) for s in r}


def world(seed, **over):
    """Made-up world: food holds 0.75, blind 0.25, so the line for staying is 0.5."""
    held = {"food": 0.75, "live": 0.75, "frozen": 0.75, "flat": 0.25, "blind": 0.25, "twin": 0.75}
    copies = {c: {"left": 100.0, "held_end": held[c], "first20": 0.004, "course": {}} for c in S.COPIES}
    for key, value in over.items():
        copy, field = key.split("__")
        copies[copy][field] = value
    return {"seed": seed, "group": GROUPS[seed], "valid": True, "copies": copies}


def study(change=None, **over):
    """15 worlds; `over` is applied to the seeds in `change`."""
    change = set(change or ())
    return S.evaluate([world(s, **over) if s in change else world(s) for s in GROUPS])


class Rules(unittest.TestCase):
    def test_left_and_held(self):
        t = np.arange(0, 1001, 100)
        food = np.arange(11.0)
        self.assertEqual(S.left_uneaten(t, food, 1000), (9 + 10) / 2)      # t > 800 only
        t = np.arange(0, 50001, 100)
        self.assertEqual(int((5 * t > 4 * 50000).sum()), 100)
        a = np.arange(16.0)
        self.assertAlmostEqual(S.rank_corr(a, a ** 3), 1.0, places=12)
        self.assertAlmostEqual(S.rank_corr([1, 1, 2, 3], [1, 2, 3, 4]),
                               np.corrcoef([1.5, 1.5, 3, 4], [1, 2, 3, 4])[0, 1], places=15)

    def test_fed_and_stays_are_inclusive(self):
        w = S.evaluate([world(51, live__left=1.05 * 100.0, live__held_end=0.5)])["worlds"][0]
        self.assertEqual(w["live"], {"fed": True, "stays": True, "stands_in": True})
        w = S.evaluate([world(51, live__left=np.nextafter(105.0, 200),
                              live__held_end=np.nextafter(0.5, 0))])["worlds"][0]
        self.assertEqual(w["live"], {"fed": False, "stays": False, "stands_in": False})

    def test_group_rule(self):
        miss = {"live__held_end": 0.25}
        self.assertEqual(study([51, 52, 56], **miss)["primary"]["verdict"], "pass")          # 12, 3/5
        self.assertEqual(study([51, 52, 56, 61], **miss)["primary"]["verdict"], "fail")      # 11
        three = study([51, 52, 53], **miss)["primary"]                                       # 12 but 2/5
        self.assertEqual((three["verdict"], three["count"]), ("fail", 12))

    def test_invalid_world_is_not_a_miss(self):
        rows = [world(s) for s in GROUPS]
        for r in rows[:4]:
            r["valid"] = False
        self.assertEqual(S.evaluate(rows)["primary"]["verdict"], "undetermined")
        rows[0]["valid"] = True
        rows[1]["valid"] = True
        self.assertEqual(S.evaluate(rows)["primary"]["verdict"], "pass")

    def test_c1(self):
        c1 = lambda food: S.evaluate([world(51, food__held_end=food, blind__held_end=0.0)]
                                     )["worlds"][0]["c1"]
        self.assertTrue(c1(0.2))                                     # >= 0.2 inclusive
        self.assertFalse(c1(np.nextafter(0.2, 0)))
        low = {"blind__held_end": 0.6}
        self.assertEqual(study([51, 52, 53], **low)["primary"]["verdict"], "pass")
        got = study([51, 52, 53, 54], **low)
        self.assertEqual(got["primary"]["verdict"], "not testable")
        self.assertIsNone(got["reading"])

    def test_c2(self):
        w = lambda **o: S.evaluate([world(51, **o)])["worlds"][0]["c2"]
        self.assertTrue(w(twin__left=105.0, twin__held_end=0.5))
        self.assertTrue(w(twin__left=95.0))
        self.assertFalse(w(twin__left=np.nextafter(105.0, 200)))
        self.assertFalse(w(twin__held_end=np.nextafter(0.5, 0)))
        bad = {"twin__left": 200.0}
        self.assertEqual(study([51, 56, 61, 62], **bad)["primary"]["verdict"],
                         "unresolved, copies diverge too much")

    def test_c3(self):
        got = study(GROUPS, flat__held_end=0.75)
        self.assertEqual(got["primary"]["verdict"], "pass")
        self.assertTrue(got["controls"]["c3_flat_also_stands"])
        self.assertIn("any steady signal", got["primary"]["wording"])
        self.assertFalse(study()["controls"]["c3_flat_also_stands"])

    def test_four_readings(self):
        miss = {"live__held_end": 0.25}, {"frozen__held_end": 0.25}
        self.assertEqual(study()["reading"], "both")
        self.assertEqual(study(GROUPS, **miss[0])["reading"], "only frozen")
        self.assertEqual(study(GROUPS, **miss[1])["reading"], "only live")
        self.assertEqual(study(GROUPS, **miss[0], **miss[1])["reading"], "neither")

    def test_updating_and_blindness(self):
        u = study(GROUPS, frozen__left=105.0)["updating"]
        self.assertEqual((u["live_better"]["count"], u["frozen_better"]["count"]), (15, 0))
        u = study(GROUPS, live__left=105.0, frozen__held_end=0.25)["updating"]
        self.assertEqual((u["frozen_better"]["count"], u["only_live_stays"]["count"]), (15, 15))
        u = study(GROUPS, frozen__left=np.nextafter(105.0, 0))["updating"]
        self.assertEqual(u["live_better"]["count"], 0)
        self.assertEqual(study(GROUPS, blind__left=105.0)["blindness"]["count"], 15)
        self.assertEqual(study(GROUPS, blind__left=np.nextafter(105.0, 0))["blindness"]["count"], 0)

    def test_first_20_meals(self):
        self.assertEqual(S.first20([0.5] * 100, [10.0] * 100), 0.05)
        base = 0.0
        row = lambda **o: S.evaluate([world(51, **{f"{c}__first20": o.get(c, base) for c in S.COPIES})]
                                     )["worlds"][0]["first20"]
        self.assertTrue(row(food=1e-6)["live_minus_food_ok"])          # >= -1e-6 inclusive
        self.assertFalse(row(food=2e-6)["live_minus_food_ok"])
        self.assertFalse(row(live=1e-6)["live_minus_frozen_ok"])       # > 1e-6 strict
        self.assertTrue(row(live=np.nextafter(1e-6, 1))["live_minus_blind_ok"])
        self.assertEqual(row(live=2e-6)["live_minus_food_1e6"], 2.0)


if __name__ == "__main__":
    unittest.main()
