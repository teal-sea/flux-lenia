"""Made-up worlds for every boundary and control branch of the decision rule."""
from __future__ import annotations

import math
import unittest

import rules

UP = lambda x: math.nextafter(x, math.inf)
DOWN = lambda x: math.nextafter(x, -math.inf)


def world(seed, **over):
    """A world where every judged copy stands in and both controls hold.
    over: copy_left, copy_held, copy_s for any copy."""
    base = {"food": (100.0, 0.9), "live": (100.0, 0.9), "frozen": (100.0, 0.9),
            "flat": (130.0, 0.1), "blind": (120.0, 0.1), "twin": (100.0, 0.9)}
    copies = {}
    for c, (left, held) in base.items():
        copies[c] = {"left": over.get(f"{c}_left", left), "held_end": over.get(f"{c}_held", held),
                     "s20": over.get(f"{c}_s", 0.0), "course": {"1000": {"held": held, "food": left}}}
    group = next(g for g, seeds in rules.GROUPS.items() if seed in seeds)
    return {"seed": seed, "group": group, "valid": over.get("valid", True), "copies": copies}


def fifteen(bad=(), invalid=(), **over):
    return [world(s, valid=s not in invalid, **(over if s in bad else {})) for s in range(51, 66)]


class PerWorld(unittest.TestCase):
    def test_fed_boundary(self):
        edge = 1.05 * 100.0
        self.assertTrue(rules.judge(world(51, live_left=edge))["live"]["fed"])
        self.assertFalse(rules.judge(world(51, live_left=UP(edge)))["live"]["fed"])

    def test_stays_boundary(self):
        mid = (0.9 + 0.1) / 2
        self.assertTrue(rules.judge(world(51, live_held=mid))["live"]["stays"])
        self.assertFalse(rules.judge(world(51, live_held=DOWN(mid)))["live"]["stays"])

    def test_stands_in_needs_both(self):
        self.assertFalse(rules.judge(world(51, live_left=200.0))["live"]["stands_in"])
        self.assertFalse(rules.judge(world(51, live_held=0.0))["live"]["stands_in"])

    def test_c1_boundary(self):
        self.assertTrue(rules.controls_world(world(51, food_held=0.2, blind_held=0.0))["C1_pinning_visible"])
        self.assertFalse(rules.controls_world(
            world(51, food_held=DOWN(0.2), blind_held=0.0))["C1_pinning_visible"])

    def test_c2_food_and_held(self):
        ok = lambda **k: rules.controls_world(world(51, **k))["C2_noise_small"]
        self.assertTrue(ok(twin_left=105.0))
        self.assertFalse(ok(twin_left=105.001))
        self.assertFalse(ok(twin_left=94.999))
        self.assertTrue(ok(food_held=0.5, blind_held=0.0, twin_held=0.25))
        self.assertFalse(ok(food_held=0.5, blind_held=0.0, twin_held=0.2499))

    def test_updating_blindness_and_stays(self):
        f = rules.world_flags(world(51, live_left=100.0, frozen_left=1.05 * 100.0))
        self.assertTrue(f["live_better_than_frozen"])
        self.assertFalse(f["frozen_better_than_live"])
        f = rules.world_flags(world(51, frozen_left=100.0, live_left=1.05 * 100.0, frozen_held=0.0))
        self.assertTrue(f["frozen_better_than_live"])
        self.assertTrue(f["only_live_stays"] and f["only_one_stays"])
        self.assertFalse(f["only_frozen_stays"])
        self.assertTrue(rules.world_flags(world(51, blind_left=1.05 * 100.0))["blind_worse_than_live"])
        self.assertFalse(rules.world_flags(world(51, blind_left=104.9))["blind_worse_than_live"])

    def test_first_twenty_meals(self):
        f = rules.world_flags(world(51, live_s=-1e-6))
        self.assertTrue(f["first20_live_food"])
        self.assertFalse(rules.world_flags(world(51, live_s=DOWN(-1e-6)))["first20_live_food"])
        f = rules.world_flags(world(51, live_s=1e-6))
        self.assertFalse(f["first20_live_frozen"] or f["first20_live_blind"])
        f = rules.world_flags(world(51, live_s=UP(1e-6)))
        self.assertTrue(f["first20_live_frozen"] and f["first20_live_blind"])
        self.assertEqual(rules.first20(world(51, live_s=3e-6))["live_minus_food"], 3e-6 / 1e-6)
        self.assertEqual(rules.meal20([2.0] * 20 + [1e9] * 80, [4.0]), 0.5)

    def test_left_window(self):
        t = list(range(0, 50001, 100))
        food = [1000.0 if s <= 40000 else 2.0 for s in t]
        self.assertEqual(sum(5 * s > 4 * 50000 for s in t), 100)
        self.assertEqual(rules.left(t, food, 50000), 2.0)


class Study(unittest.TestCase):
    def test_all_pass_and_reading(self):
        s = rules.summarize(fifteen())
        self.assertEqual(s["primary"], "stands in")
        self.assertEqual(s["verdicts"]["flat"], "does not stand in")
        self.assertIs(s["controls"]["C3_any_steady_signal_does_it"], False)
        self.assertEqual(s["reading"], "a body map does the job and it need not be refreshed")
        self.assertEqual(s["time_course"]["1000"]["live"]["worlds"], 15)

    def test_twelve_of_fifteen(self):
        self.assertEqual(rules.summarize(fifteen((51, 56, 61), live_left=200.0))["primary"], "stands in")
        self.assertEqual(rules.summarize(fifteen((51, 52, 56, 61), live_left=200.0))["primary"],
                         "does not stand in")

    def test_group_floor(self):
        s = rules.summarize(fifteen((61, 62, 63), live_left=200.0))
        self.assertEqual(s["counts"]["live_stands_in"]["count"], 12)
        self.assertEqual(s["primary"], "does not stand in")

    def test_other_readings(self):
        bad = tuple(range(51, 56))
        self.assertIn("outside record", rules.summarize(fifteen(bad, live_left=200.0))["reading"])
        self.assertIn("current map", rules.summarize(fifteen(bad, frozen_left=200.0))["reading"])
        self.assertIn("real food carries",
                      rules.summarize(fifteen(bad, live_left=200.0, frozen_left=200.0))["reading"])

    def test_c1_fails(self):
        s = rules.summarize(fifteen((51, 52, 53, 54), blind_held=0.8))
        self.assertIs(s["controls"]["C1"], False)
        self.assertEqual(s["primary"], "not testable")
        self.assertIsNotNone(s["counts"]["live_fed"]["meets"])
        self.assertIs(rules.summarize(fifteen((51, 52, 53), blind_held=0.8))["controls"]["C1"], True)

    def test_c2_fails(self):
        s = rules.summarize(fifteen((51, 52, 53, 54), twin_left=200.0))
        self.assertIs(s["controls"]["C2"], False)
        self.assertEqual(s["primary"], "unresolved, copies diverge too much")

    def test_c3_flat_also_stands_in(self):
        s = rules.summarize(fifteen(tuple(range(51, 66)), flat_left=100.0, flat_held=0.9))
        self.assertIs(s["controls"]["C3_any_steady_signal_does_it"], True)
        self.assertEqual(s["wording"], "any steady signal of that strength does it")

    def test_invalid_world_is_not_a_miss(self):
        s = rules.summarize(fifteen(invalid=(51,)))
        self.assertEqual(s["primary"], "stands in")
        s = rules.summarize(fifteen((52, 53, 56), invalid=(51,), live_left=200.0))
        self.assertEqual(s["primary"], "undetermined, invalid worlds")
        s = rules.summarize(fifteen((52, 53, 56, 61), invalid=(51,), live_left=200.0))
        self.assertEqual(s["primary"], "does not stand in")

    def test_partial_and_outside_sets_have_no_verdict(self):
        self.assertEqual(rules.summarize(fifteen()[:8])["primary"], "not applicable")
        w = world(51)
        w.update(seed=66, group="outside")
        self.assertEqual(rules.summarize([w])["primary"], "not applicable")

    def test_world_listed_twice(self):
        with self.assertRaises(ValueError):
            rules.summarize([world(51), world(51)])


if __name__ == "__main__":
    unittest.main()
