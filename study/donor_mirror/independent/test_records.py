"""Rows, donor cues, meals and scoring on invented evidence. No Git, no archive."""
import sys
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import check  # noqa: E402
import synthetic as syn  # noqa: E402

GOOD = syn.world()
OUT = ("arrival_sha256", "fraction", "eaten", "packing", "overlap", "mass_drift")


def row(doc, *key):
    return next(r for r in doc["rows"] if (r["seed"], r["side"], r["donor"], r["arm"]) == key)


def slot(seed, donor, arm):
    return check.SLOTS[seed].index((donor, arm))


class Evidence(unittest.TestCase):
    def setUp(self):
        self.s, self.f, self.r, self.a = syn.clone(GOOD)

    def tearDown(self):
        del self.s, self.f, self.r, self.a

    def bad(self, seed=58, side="Y"):
        """Both tables in full, then the one state a test touches."""
        bad = check.Failures()
        f, r = check.check_tables(self.f, self.r, bad)
        if f is not None:
            _, self.info = check.check_state(seed, side, self.s, f, r, self.a[seed, side], bad, {})
        return bad

    def rejects(self, name, *state):
        got = self.bad(*state)
        self.assertIn(name, got, f"wanted {name}, got {dict(got)}")
        return got

    def both(self, *key):
        return row(self.f, *key), row(self.r, *key)

    def arrive(self, key, a2):
        self.a[key[:2]] = self.a[key[:2]].copy()
        self.a[key[:2]][slot(key[0], *key[2:])] = a2

    def swap(self, p, q, *names):
        for doc in (self.f, self.r):
            x, y = row(doc, *p), row(doc, *q)
            for n in names:
                if n in x:
                    x[n], y[n] = y[n], x[n]

    # accepted
    def test_all_750_good_rows_are_accepted(self):
        cells, info, bad = check.check_records(self.f, self.r, lambda *k: self.a[k], self.s)
        self.assertEqual(bad, {})
        self.assertEqual((len(cells), len(info["states"])), (750, 30))
        self.assertGreater(info["smallest_forecast_gap"]["gap"], 1e-12)
        self.assertEqual(info["swaps_the_transport_identity_may_miss"], 0)

    # the donor recipe
    def test_cue_matches_a_loop_version_for_every_arm(self):
        a, donor = self.s[53, "Y"]["a"], self.s[55, "Y"]["F"]
        for arm in syn.ARMS:
            np.testing.assert_array_equal(check.arm_cue(check.donor_cue(a, donor), arm), syn.loop_cue(a, donor, arm))

    def test_cue_keeps_the_raw_donor_values(self):
        a, donor = self.s[53, "Y"]["a"], self.s[55, "Y"]["F"]
        cue = check.donor_cue(a, donor)
        np.testing.assert_array_equal(np.sort(cue, axis=None), np.sort(donor, axis=None))
        self.assertEqual(cue.ravel()[a.argmax()], donor.min())
        self.assertEqual(cue.ravel()[a.argmin()], donor.max())

    def test_donor_places_do_not_matter_and_recipient_places_do(self):
        a, donor = self.s[53, "Y"]["a"], self.s[55, "Y"]["F"]
        cue = check.donor_cue(a, donor)
        mixed = np.random.default_rng(1).permutation(donor.ravel()).reshape(128, 128)
        np.testing.assert_array_equal(check.donor_cue(a, mixed), cue)
        moved = check.donor_cue(np.roll(a, (2, 3), (0, 1)), donor)
        np.testing.assert_array_equal(moved, np.roll(cue, (2, 3), (0, 1)))
        self.assertFalse(np.array_equal(moved, cue))

    def test_recipient_food_changes_the_meal_but_no_cue(self):
        self.s[58, "Y"] = dict(self.s[58, "Y"], F=self.s[58, "Y"]["F"] * 1.5 + .001)
        got = self.bad()
        self.assertIn("meal_reconstruction", got)
        self.assertNotIn("raw_cue_digest", got)

    def wrong_cue(self, make, says):
        """A runner that built one donor's six cues wrongly, consistently in both files."""
        for doc in (self.f, self.r):
            for m in syn.ARMS:
                row(doc, 58, "Y", 60, m)["cue_sha256"] = syn.dig(np.roll(make(), syn.ROLL[m], (0, 1)))
        got = self.rejects("raw_cue_digest")
        self.assertIn("frozen_cue_digest", got)
        self.assertEqual(got["raw_cue_digest"]["count"], 6)
        self.assertIn(says, got["raw_cue_digest"]["examples"][0])

    def test_normalized_donor_values_rejected(self):
        a, own, d = self.s[58, "Y"]["a"], self.s[58, "Y"]["F"], self.s[60, "Y"]["F"]
        self.wrong_cue(lambda: check.donor_cue(a, d * (own.sum() / d.sum())), "scaled to recipient total")
        self.setUp()
        self.wrong_cue(lambda: check.donor_cue(a, d - d.mean() + own.mean()), "shifted to recipient mean")

    def test_recipient_values_or_other_history_or_other_body_rejected(self):
        a = self.s[58, "Y"]["a"]
        for make, says in ((lambda: check.donor_cue(a, self.s[58, "Y"]["F"]), "donor 58Y"),
                           (lambda: check.donor_cue(a, self.s[60, "X"]["F"]), "donor 60X"),
                           (lambda: check.donor_cue(self.s[60, "Y"]["a"], self.s[60, "Y"]["F"]), "donor's body"),
                           (lambda: self.s[60, "Y"]["F"], "donor food in place"),
                           (lambda: -check.donor_cue(a, -self.s[60, "Y"]["F"]), "dense gets most"),
                           (lambda: check.donor_cue(a, self.s[61, "Y"]["F"]), "no known map")):
            self.setUp()
            self.wrong_cue(make, says)

    def test_two_donors_relabelled_in_both_files(self):
        names = ("cue_sha256", "donor_food_sha256", "features_sha256", "displacement_sha256", "pred")
        for m in syn.ARMS:
            self.swap((58, "Y", 57, m), (58, "Y", 60, m), *names)
        got = self.rejects("raw_cue_digest")
        self.assertIn("raw_donor_food", got)

    def test_shift_cues_swapped_and_mean_with_shifted_map(self):
        self.swap((58, "Y", 57, "W"), (58, "Y", 57, "N"), "cue_sha256")
        self.rejects("raw_cue_digest")
        self.setUp()
        for doc in (self.f, self.r):
            row(doc, 58, "Y", 57, "mean")["cue_sha256"] = row(doc, 58, "Y", 57, "S")["cue_sha256"]
        self.rejects("frozen_cue_digest")

    def test_donor_food_label_from_recipient_or_other_history(self):
        for wrong in ((58, "Y"), (60, "X")):
            self.setUp()
            for r in self.both(58, "Y", 60, "H"):
                r["donor_food_sha256"] = syn.dig(self.s[wrong]["F"])
            self.rejects("raw_donor_food")

    def test_tied_densities_rejected(self):
        a = self.s[58, "Y"]["a"].copy()
        a[0, 0] = a[5, 9]
        self.s[58, "Y"] = dict(self.s[58, "Y"], a=a)
        self.rejects("density_ties")

    # tables
    def test_rosters_are_complete_and_leave_out_the_recipient(self):
        self.assertEqual(len(check.ORDER), 750)
        self.assertEqual(check.DONORS[58], (56, 57, 59, 60))
        self.assertEqual(check.ORDER[:7], [(51, "X", 52, m) for m in syn.ARMS] + [(51, "X", 53, "H")])
        self.assertEqual(check.ORDER[24], (51, "X", None, "blind"))

    def test_missing_repeated_foreign_and_misordered_rows(self):
        self.r["rows"].pop(100)
        self.rejects("raw_coverage")
        for donor in (58, 61, 51):                    # self, another group, another group
            self.setUp()
            row(self.f, 58, "Y", 60, "H")["donor"] = donor
            self.rejects("frozen_coverage")
        self.setUp()
        self.r["rows"][3] = dict(self.r["rows"][4])
        self.rejects("raw_coverage")
        self.setUp()
        self.r["rows"][3], self.r["rows"][4] = self.r["rows"][4], self.r["rows"][3]
        self.rejects("raw_order")

    def test_bad_numbers_and_types(self):
        for name, v in (("fraction", True), ("fraction", "0.1"), ("packing", None), ("eaten", 10 ** 400),
                        ("seed", 51.0), ("donor", 52.0), ("donor", True)):
            self.setUp()
            self.r["rows"][3][name] = v
            self.rejects("raw_schema")
        self.setUp()
        del self.r["rows"][24]["donor"]
        self.rejects("raw_schema")

    def test_gain_blind_and_state_labels(self):
        for r in self.both(58, "Y", 60, "W"):
            r["gain"] = 0.0
        self.rejects("raw_gain")
        for n in ("features_sha256", "cue_sha256", "donor_food_sha256"):
            self.setUp()
            row(self.r, 58, "Y", None, "blind")[n] = "0" * 64
            self.rejects("raw_blind_null")
        for n in ("state_sha256", "food_sha256"):
            self.setUp()
            row(self.r, 58, "Y", 60, "H")[n] = row(self.r, 58, "X", 60, "H")[n]
            self.rejects("raw_identity")

    def test_files_bound_to_each_other(self):
        for n in ("features_sha256", "displacement_sha256", "donor_food_sha256"):
            self.setUp()
            row(self.r, 58, "Y", 60, "H")[n] = "1" * 64
            self.rejects("frozen_raw_binding")

    def test_one_motion_for_two_arms(self):
        for r, s in zip(self.both(58, "Y", 60, "H"), self.both(58, "Y", 57, "H")):
            r["displacement_sha256"] = s["displacement_sha256"]
        self.rejects("motion_collision")
        self.setUp()                                  # two donors' mean signals may coincide; it is noted
        for r, s in zip(self.both(58, "Y", 60, "mean"), self.both(58, "Y", 57, "mean")):
            r["displacement_sha256"] = s["displacement_sha256"]
        self.assertEqual(self.bad(), {})
        self.assertEqual(self.info["repeated_mean_arm_digests"][0], [["displacement_sha256", 57, 60]])

    def test_outcome_in_forecast_and_gates_not_true(self):
        self.f["rows"][0]["fraction"] = .1
        self.rejects("forecast_has_outcome")
        for name in ("f", "r"):
            for g in ({}, {"a": 1}, {"a": False}, None):
                self.setUp()
                getattr(self, name)["gates"] = g
                self.rejects("runner_gates")

    # meals
    def test_arrivals_swapped_without_or_with_digests(self):
        p, q = (58, "Y", 57, "H"), (58, "Y", 60, "H")
        i, j = slot(58, 57, "H"), slot(58, 60, "H")
        turned = list(range(25))
        turned[i], turned[j] = j, i
        self.a[58, "Y"] = self.a[58, "Y"][turned]
        self.rejects("arrival_digest")
        self.swap(p, q, "arrival_sha256")
        self.rejects("meal_reconstruction")
        self.swap(p, q, *OUT[1:])                     # the whole outcome of two donors changes places
        got = self.bad()
        self.assertEqual(set(got), {"forecast_arrival_identity"})
        self.assertEqual(got["forecast_arrival_identity"]["count"], 2)

    def test_meal_eaten_from_the_cue_or_the_donor_food(self):
        st, donor = self.s[58, "Y"], self.s[60, "Y"]["F"]
        b = syn.bite(self.a[58, "Y"][slot(58, 60, "H")])
        for food in (check.donor_cue(st["a"], donor), donor):
            self.setUp()
            r = row(self.r, 58, "Y", 60, "H")
            r.update(fraction=float((food * b).sum() / food.sum()), packing=float(b.mean()))
            r.update(eaten=r["fraction"] * r["food_total"], overlap=r["fraction"] - r["packing"])
            self.rejects("meal_reconstruction")

    def test_packing_overlap_trade_and_donor_denominator(self):
        r = row(self.r, 58, "Y", 60, "H")
        r["packing"] += 1e-9
        r["overlap"] -= 1e-9
        self.rejects("meal_reconstruction")
        self.setUp()
        row(self.r, 58, "Y", 60, "H")["food_total"] = float(self.s[60, "Y"]["F"].sum())
        self.rejects("food_total")

    def test_mass_drift_and_density_values(self):
        key = (58, "Y", 60, "H")
        good = self.a[58, "Y"][slot(*key[:1], *key[2:])]
        self.arrive(key, good * (1 - 1e-9))
        self.rejects("arrival_mass")
        for v in (-1e-9, np.nan, np.inf):
            self.setUp()
            a2 = good.copy()
            a2[3, 3] = v
            self.arrive(key, a2)
            self.rejects("arrival_values")
        self.setUp()
        heap = np.zeros((128, 128))
        heap[7, 9] = good.sum()
        self.arrive(key, heap)
        self.rejects("arrival_reach")
        for v in (1e-12, -1e-16):
            self.setUp()
            row(self.r, *key)["mass_drift"] = v
            self.rejects("mass_drift")

    def test_blind_must_repeat_the_earlier_blind_row(self):
        for n, v in (("fraction", None), ("displacement_sha256", "2" * 64), ("arrival_sha256", "2" * 64)):
            self.setUp()
            st = dict(self.s[58, "Y"])
            old = st["prior"]["blind"]
            st["prior"] = {**st["prior"], "blind": {**old, n: v or old[n] + 2e-12}}
            self.s[58, "Y"] = st
            self.rejects("calibration")

    def test_forecasts_too_close_to_tell_apart_are_listed(self):
        p, q = ((58, "Y", d, "mean") for d in (57, 60))
        self.arrive(q, self.a[58, "Y"][slot(58, 57, "mean")])
        for n in OUT:
            row(self.r, *q)[n] = row(self.r, *p)[n]
        row(self.f, *q)["pred"] = row(self.f, *p)["pred"]
        self.assertEqual(self.bad(), {})
        self.assertEqual(self.info["smallest_forecast_gap"]["gap"], 0)
        self.assertEqual(len(self.info["swaps_the_transport_identity_may_miss"]), 1)

    def test_npy_and_json_formats(self):
        a = self.a[51, "X"]
        np.testing.assert_array_equal(check.read_arrivals(syn.npy(a)), a)
        for b in (syn.npy(a.astype("<f4")), syn.npy(np.asfortranarray(a)), syn.npy(a[:17]),
                  syn.npy(a.astype(">f8")), syn.npy(a) + b"x", syn.npy(a)[:-8], b"junk"):
            with self.assertRaises(check.Malformed):
                check.read_arrivals(b)
        for t in (b'{"a": NaN}', b'{"a": 1e999}', b'{"a":1,"a":1}', b"[1]", b"{", b"\xff"):
            with self.assertRaises(check.Malformed):
                check.strict_json(t)


# exact levels: every donor passes unless a test changes one
BASE_Q = {"H": .5, "N": .44, "E": .44, "S": .44, "W": .44, "mean": .45}
OLD_Q = {"real_H": .5, "real_mean": .45, "blind": .4,
         **{f"{f}_{m}": q for f in ("hist", "mirror") for m, q in BASE_Q.items()}}


def cell(q):
    return {"fraction": q, "packing": q / 2, "overlap": q / 2, "pred": q - .4}


def run(change=lambda s, x, d: {}, old=lambda s, x: {}, blind=.4):
    """Score exact made-up levels. change edits one donor's reading, old edits the earlier rows."""
    cells, prior = {}, {}
    for s in syn.SEEDS:
        for x in "XY":
            for d in syn.MATES[s]:
                for m, q in {**BASE_Q, **change(s, x, d)}.items():
                    cells[s, x, d, m] = cell(q)
            cells[s, x, None, "blind"] = cell(blind)
            for m, q in {**OLD_Q, **old(s, x)}.items():
                prior[s, x, m] = cell(q)
    return check.score(cells, prior)


def nth(s, d):
    return syn.MATES[s].index(d)


class Scoring(unittest.TestCase):
    def test_all_pass_and_only_Y_decides(self):
        s = run(lambda s, x, d: {} if x == "Y" else {"H": .3})
        self.assertEqual((s["primary"]["count"], s["primary"]["pass"]), (15, True))
        self.assertEqual(s["primary"]["by_group"], {"reversal": 5, "pulse": 5, "density": 5})
        self.assertEqual(s["sides"]["X"]["robust"]["count"], 0)

    def test_three_of_four_donors(self):
        three = run(lambda s, x, d: {"H": .3} if nth(s, d) == 0 else {})
        self.assertEqual(three["primary"]["count"], 15)
        self.assertEqual(three["sides"]["Y"]["all_four"]["count"], 0)
        two = run(lambda s, x, d: {"H": .3} if nth(s, d) < 2 else {})
        self.assertEqual((two["primary"]["count"], two["sides"]["Y"]["any"]["count"]), (0, 15))
        self.assertEqual(two["sides"]["Y"]["donor_level"]["joint"]["pairs"], 30)      # half the pairs is a miss

    def test_twelve_recipients_and_three_per_group(self):
        lose = lambda bad: run(lambda s, x, d: {"H": .3} if s in bad else {})["primary"]  # noqa: E731
        self.assertTrue(lose((51, 52, 56))["pass"])
        self.assertFalse(lose((51, 52, 56, 61))["pass"])
        p = lose((51, 52, 53))
        self.assertEqual((p["count"], p["pass"]), (12, False))

    def test_conditions_must_hold_for_the_same_donor(self):
        # Two donors fail against native, two fail against the mean. Every part is true somewhere,
        # and the donor averages satisfy the whole rule, but no more than zero donors pass.
        s = run(lambda s, x, d: {"H": .499} if nth(s, d) < 2 else {"H": .56, "mean": .42})
        y = s["sides"]["Y"]
        self.assertEqual(s["primary"]["count"], 0)
        self.assertEqual(y["donor_level"]["within_p_of_native"]["pairs"], 30)
        self.assertEqual(y["donor_level"]["shift_average_not_above_mean"]["pairs"], 30)
        m = y["per_recipient"]["57"]["donor_mean"]["contrasts"]
        self.assertTrue(m["J"] > check.P and m["A0_minus_T"] >= 0)

    def test_near_own_must_be_the_same_three_donors_that_pass(self):
        # Pass: donors 0,1,2. Not below own: donors 1,2,3. Each alone reaches three, together two.
        def change(s, x, d):
            return {0: {"H": .5}, 3: {"H": .6, "mean": .43}}.get(nth(s, d), {"H": .6})
        y = run(change, lambda s, x: {"hist_H": .55})["sides"]["Y"]
        self.assertEqual(y["robust"]["count"], 15)
        self.assertEqual(y["donor_level"]["not_more_than_p_below_own"]["at_least_3_of_4"]["count"], 15)
        both = y["donor_level"]["joint_and_not_more_than_p_below_own"]
        self.assertEqual((both["at_least_3_of_4"]["count"], both["pairs"]), (0, 30))

    def test_each_condition_is_needed(self):
        for change in ({"mean": .5}, {"mean": .43}, {"N": .7}, {"H": .4999}):
            self.assertEqual(run(lambda s, x, d: change)["primary"]["count"], 0, change)
        self.assertEqual(run(blind=.5)["primary"]["count"], 0)

    def test_floor_is_strict_for_gains_and_inclusive_for_losses(self):
        edge = {"J": 1e-6, "A0_minus_T": -1e-6, "shift_average_minus_M": 1e-6}
        self.assertEqual(list(check.conditions(edge).values()), [False, True, True])
        out = {k: float(np.nextafter(v, 10 * v)) for k, v in edge.items()}
        self.assertEqual(list(check.conditions(out).values()), [True, False, False])

    def test_west_copy_and_average_are_kept_apart(self):
        r = run(lambda s, x, d: {"W": .40, "S": .49})["sides"]["Y"]["per_recipient"]["57"]["donors"]["58"]
        c, v = r["contrasts"], r["levels"]
        self.assertAlmostEqual(v["shift_average"], .4425, 12)
        self.assertEqual(v["W"], .40)
        self.assertAlmostEqual(c["A0_minus_shift_average"], .0575, 12)
        self.assertAlmostEqual(c["A0_minus_shift_west"], .10, 12)
        self.assertAlmostEqual(c["A0_minus_best_shift"], .01, 12)
        self.assertEqual(r["best_shift"], "S")
        self.assertEqual(c["J"], min(c["A0_minus_shift_average"], c["A0_minus_M"], c["A0_minus_B"]))
        self.assertAlmostEqual(r["packing"]["A0_minus_shift_west"], .05, 12)
        self.assertNotIn("A0_minus_W", c)

    def test_transitions_and_watched_seeds(self):
        fixed_miss, new_miss = (51, 52, 53, 54, 55), (53, 55, 60)
        s = run(lambda s, x, d: {"H": .3} if s in new_miss else {},
                lambda s, x: {**({"mirror_H": .3} if s in fixed_miss else {}),
                              **({"hist_H": .3} if s in (53, 55) else {})})
        t = s["sides"]["Y"]["transitions"]
        self.assertEqual((t["fixed_ladder"]["gained"], t["fixed_ladder"]["lost"], t["fixed_ladder"]["neither"]),
                         ([51, 52, 54], [60], [53, 55]))
        self.assertEqual((t["own_values"]["gained"], t["own_values"]["lost"]), ([], [60]))
        w = s["sides"]["Y"]["watched_seeds"]
        self.assertEqual((w["51"]["fixed_ladder"], w["51"]["own_values"], w["51"]["count"]), (False, True, 4))
        self.assertEqual((w["53"]["own_values"], w["53"]["robust"]), (False, False))

    def test_earlier_decisions_use_the_earlier_blind(self):
        s = run(old=lambda s, x: {"blind": .5})
        self.assertEqual(s["sides"]["Y"]["earlier"]["own_values"]["count"], 0)
        self.assertEqual(s["primary"]["count"], 15)

    def test_own_value_contrasts_donor_means_and_medians(self):
        s = run(lambda s, x, d: {"H": .5 + .01 * nth(s, d)}, lambda s, x: {"hist_H": .51, "hist_mean": .44})
        r = s["sides"]["Y"]["per_recipient"]["57"]
        c = r["donors"]["59"]["contrasts"]            # third of 56, 58, 59, 60
        self.assertAlmostEqual(c["A0_minus_O"], .01, 12)
        self.assertAlmostEqual(c["spatial_gain_minus_own"], .07 - .07, 12)
        self.assertAlmostEqual(r["donor_mean"]["contrasts"]["A0_minus_O"], .005, 12)
        self.assertAlmostEqual(s["sides"]["Y"]["donor_mean_summary"]["contrasts"]["A0_minus_O"]["median"], .005, 12)
        n = s["sides"]["Y"]["donor_level"]
        self.assertEqual((n["above_native_by_p"]["pairs"], n["within_p_of_native_both_ways"]["pairs"],
                          n["not_more_than_p_below_own"]["pairs"]), (45, 15, 45))

    def test_forecast_rule(self):
        def go(sign, off=0.0, few=0):
            cells, prior = {}, {}
            for s in syn.SEEDS:
                for x in "XY":
                    for d in syn.MATES[s]:
                        for m, q in BASE_Q.items():
                            cells[s, x, d, m] = cell(q)
                        cells[s, x, d, "H"]["pred"] = .04 + sign * .06 + off if s >= 51 + few else .04 - .001
                    cells[s, x, None, "blind"] = cell(.4)
                    prior.update({(s, x, m): cell(q) for m, q in OLD_Q.items()})
            return check.score(cells, prior)["forecast"]["Y"]
        self.assertTrue(go(1)["pass"])
        self.assertFalse(go(-1)["pass"])
        self.assertFalse(go(1, off=.07)["pass"])      # right signs, larger error than zero
        self.assertEqual(go(1, few=4)["signs_correct"], 11)
        self.assertFalse(go(1, few=4)["pass"])
        self.assertTrue(go(1, few=3)["pass"])


if __name__ == "__main__":
    unittest.main()
