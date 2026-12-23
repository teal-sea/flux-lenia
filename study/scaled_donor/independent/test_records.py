"""Rows, scaled donor cues, meals, scoring and paired answers on invented evidence. No Git, no archive."""
import math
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
        k = syn.ratio(self.s[53, "Y"]["F"], donor)
        self.assertNotEqual(k, 1)
        self.assertEqual(check.pair_scale(self.s[53, "Y"]["F"], donor), k)
        for arm in syn.ARMS:
            np.testing.assert_array_equal(check.arm_cue(check.donor_cue(a, donor, k), arm),
                                          syn.loop_cue(a, donor, arm, k))

    def test_cue_total_is_the_recipients_and_ratios_are_the_donors(self):
        for (s, d) in ((53, 55), (55, 53), (58, 60), (61, 65)):
            own, donor = self.s[s, "Y"]["F"], self.s[d, "Y"]["F"]
            k = check.pair_scale(own, donor)
            cue = check.donor_cue(self.s[s, "Y"]["a"], donor, k)
            self.assertLess(abs(syn.exact_total(cue) / syn.exact_total(own) - 1), 1e-12)
            np.testing.assert_array_equal(np.sort(cue, axis=None), np.sort(k * donor, axis=None))
            np.testing.assert_allclose(np.sort(cue, axis=None) / cue.max(), np.sort(donor, axis=None) / donor.max(),
                                       rtol=1e-15 * 4)
            self.assertGreater(np.abs(np.sort(cue, axis=None) - np.sort(own, axis=None)).max(), 1e-5)

    def test_no_clipping_and_scale_one_is_the_old_cue(self):
        a, donor = self.s[53, "Y"]["a"], self.s[55, "Y"]["F"]
        plain = check.donor_cue(a, donor, 1.0)
        np.testing.assert_array_equal(np.sort(plain, axis=None), np.sort(donor, axis=None))
        self.assertEqual((plain.ravel()[a.argmax()], plain.ravel()[a.argmin()]), (donor.min(), donor.max()))
        for k in (1e6, 1e-6):
            np.testing.assert_array_equal(check.donor_cue(a, donor, k), plain * k)
        self.assertEqual(check.pair_scale(donor, donor), 1.0)

    def test_only_the_recipient_total_enters_not_its_places(self):
        a, own, donor = self.s[53, "Y"]["a"], self.s[53, "Y"]["F"], self.s[55, "Y"]["F"]
        rng = np.random.default_rng(1)
        mix = lambda F: rng.permutation(F.ravel()).reshape(128, 128)  # noqa: E731
        k = check.pair_scale(own, donor)
        self.assertEqual(check.pair_scale(mix(own), donor), k)
        self.assertEqual(check.pair_scale(own, mix(donor)), k)
        np.testing.assert_array_equal(check.donor_cue(a, mix(donor), k), check.donor_cue(a, donor, k))
        self.assertAlmostEqual(check.pair_scale(own * 1.5, donor), 1.5 * k, 12)
        moved = check.donor_cue(np.roll(a, (2, 3), (0, 1)), donor, k)
        np.testing.assert_array_equal(moved, np.roll(check.donor_cue(a, donor, k), (2, 3), (0, 1)))

    def test_changed_recipient_total_breaks_scale_cue_and_meal(self):
        self.s[58, "Y"] = dict(self.s[58, "Y"], F=self.s[58, "Y"]["F"] * 1.5)
        got = self.bad()
        self.assertLessEqual({"raw_scale", "frozen_scale", "raw_cue_digest", "meal_reconstruction"}, set(got))
        self.assertEqual(got["raw_scale"]["count"], 24)

    def test_moved_recipient_food_changes_the_meal_but_no_cue(self):
        F = self.s[58, "Y"]["F"]
        self.s[58, "Y"] = dict(self.s[58, "Y"], F=np.roll(F, 9, 0))
        got = self.bad()
        self.assertIn("meal_reconstruction", got)
        self.assertFalse({"raw_scale", "raw_cue_digest", "frozen_cue_digest"} & set(got))

    def wrong_cue(self, make, says):
        """A runner that built one donor's six cues wrongly, consistently in both files."""
        for doc in (self.f, self.r):
            for m in syn.ARMS:
                row(doc, 58, "Y", 60, m)["cue_sha256"] = syn.dig(np.roll(make(), syn.ROLL[m], (0, 1)))
        got = self.rejects("raw_cue_digest")
        self.assertEqual(set(got), {"raw_cue_digest", "frozen_cue_digest"})
        self.assertEqual(got["raw_cue_digest"]["count"], 6)
        self.assertIn(says, got["raw_cue_digest"]["examples"][0])

    def test_wrong_normalizations_are_rejected_and_named(self):
        a, own, d = self.s[58, "Y"]["a"], self.s[58, "Y"]["F"], self.s[60, "Y"]["F"]
        k, cue = syn.ratio(own, d), check.donor_cue
        spread = (d - d.mean()) / d.std() * own.std() + own.mean()
        for make, says in ((lambda: cue(a, d, 1.0), "donor values not scaled"),
                           (lambda: cue(a, d, 1 / k), "scaled the wrong way round"),
                           (lambda: cue(a, d, k * k), "scaled twice"),
                           (lambda: cue(a, d, own.max() / d.max()), "scaled to recipient maximum"),
                           (lambda: cue(a, d - d.mean() + own.mean(), 1.0), "shifted to recipient mean"),
                           (lambda: cue(a, spread, 1.0), "mean and spread"),
                           (lambda: np.clip(cue(a, d, k), d.min(), d.max()), "clipped"),
                           (lambda: cue(a, own, 1.0), "recipient's own values"),
                           (lambda: cue(a, d, syn.ratio(self.s[58, "X"]["F"], d)), "other history's total")):
            with self.subTest(says):
                self.setUp()
                self.wrong_cue(make, says)

    def test_wrong_donor_history_or_places_rejected_though_totals_match(self):
        a, own = self.s[58, "Y"]["a"], self.s[58, "Y"]["F"]
        d = self.s[60, "Y"]["F"]
        k = syn.ratio(own, d)

        def scaled(key):
            return check.donor_cue(a, self.s[key]["F"], syn.ratio(own, self.s[key]["F"]))
        for make, says in ((lambda: scaled((57, "Y")), "is this state's [(57, "), (lambda: scaled((60, "X")), "scaled donor 60X"),
                           (lambda: check.donor_cue(self.s[60, "Y"]["a"], d, k), "donor's body"),
                           (lambda: check.donor_cue(self.s[58, "X"]["a"], d, k), "recipient's other history"),
                           (lambda: k * d, "donor food in place"), (lambda: own, "recipient food in place"),
                           (lambda: -check.donor_cue(a, -d, k), "dense gets most"),
                           (lambda: scaled((61, "Y")), "no known map")):
            with self.subTest(says):
                self.setUp()
                self.wrong_cue(make, says)

    def test_scale_field_must_be_the_exact_ratio(self):
        good = row(self.r, 58, "Y", 60, "H")["scale"]
        for v in (1.0, 1 / good, float(np.nextafter(good, 2)), row(self.r, 58, "Y", 57, "H")["scale"],
                  row(self.r, 58, "X", 60, "H")["scale"]):
            self.setUp()
            for r in self.both(58, "Y", 60, "H"):
                r["scale"] = v
            self.assertEqual(set(self.bad()), {"raw_scale", "frozen_scale"})
        for v in (None, True, "1", -good, 0.0, float("nan")):
            self.setUp()
            for r in self.both(58, "Y", 60, "H"):
                r["scale"] = v
            self.rejects("raw_scale")
        self.setUp()
        row(self.r, 58, "Y", 60, "H")["scale"] = 1.0
        self.assertEqual(set(self.bad()), {"raw_scale", "frozen_raw_binding"})
        self.setUp()
        del row(self.r, 58, "Y", None, "blind")["scale"]
        self.rejects("raw_blind_null")

    def test_scaled_label_on_unscaled_motion(self):
        """Right cue digest and factor, but the sensor or the body used the earlier unscaled map."""
        for n in ("features_sha256", "displacement_sha256"):
            self.setUp()
            for r in self.both(58, "Y", 60, "H"):
                r[n] = self.s[58, "Y"]["unscaled"][60, "H"][n]
            self.assertEqual(set(self.bad()), {"earlier_motion_reused"})
        self.setUp()                                  # own-value features passed off as a donor's
        for r in self.both(58, "Y", 60, "E"):
            r["features_sha256"] = self.s[58, "Y"]["prior"]["hist_E"]["features_sha256"]
        self.assertEqual(set(self.bad()), {"earlier_motion_reused"})
        self.setUp()                                  # whole outcome copied from the earlier unscaled row
        old, new = self.s[58, "Y"]["unscaled"][60, "H"], row(self.r, 58, "Y", 60, "H")
        new.update({n: old[n] for n in OUT})
        self.arrive((58, "Y", 60, "H"), self.s[58, "Y"]["unscaled_arrivals"]()[slot(58, 60, "H")])
        self.assertEqual(set(self.bad()), {"earlier_motion_reused", "forecast_arrival_identity"})

    def test_earlier_unscaled_rows_are_bound_to_the_same_pair(self):
        for n in ("state_sha256", "food_sha256", "donor_food_sha256", "cue_sha256", "gain", "arrival_sha256", "fraction",
                  "packing"):
            self.setUp()
            st = dict(self.s[58, "Y"])
            old = dict(st["unscaled"][60, "S"])
            old[n] = old[n] + 1e-9 if isinstance(old[n], float) else "3" * 64
            st["unscaled"] = {**st["unscaled"], (60, "S"): old}
            self.s[58, "Y"] = st
            self.assertEqual(set(self.bad()), {"earlier_unscaled_rows"}, n)

    def test_signal_table_shows_totals_and_gaps_before_and_after(self):
        self.assertEqual(self.bad(), {})
        v = self.info["signal"]["60"]
        own, d = (np.sort(self.s[k, "Y"]["F"], axis=None) for k in (58, 60))
        k = syn.exact_total(own) / syn.exact_total(d)
        self.assertEqual((v["scale"], v["recipient_total"], v["donor_total"]),
                         (k, syn.exact_total(own), syn.exact_total(d)))
        self.assertAlmostEqual(v["sorted_gap_before"], np.abs(d - own).mean(), 15)
        self.assertAlmostEqual(v["sorted_gap_after"], np.abs(k * d - own).mean(), 15)
        self.assertGreater(v["arrival_moved_vs_unscaled"], 0)

    def test_two_donors_relabelled_in_both_files(self):
        names = ("cue_sha256", "donor_food_sha256", "scale", "features_sha256", "displacement_sha256", "pred")
        for m in syn.ARMS:
            self.swap((58, "Y", 57, m), (58, "Y", 60, m), *names)
        got = self.rejects("raw_cue_digest")
        self.assertLessEqual({"raw_donor_food", "raw_scale"}, set(got))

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
        a[0, 0] = a[5, 9]          # one tie among 16384 totals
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
        for n in ("features_sha256", "displacement_sha256", "donor_food_sha256", "cue_sha256"):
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

    def test_one_arrival_or_movement_for_two_states(self):
        for n in ("displacement_sha256", "arrival_sha256"):
            self.setUp()
            row(self.r, 58, "Y", 60, "H")[n] = row(self.r, 58, "X", 60, "H")[n]
            if n != "arrival_sha256":
                row(self.f, 58, "Y", 60, "H")[n] = row(self.f, 58, "X", 60, "H")[n]
            self.rejects("digest_shared_between_states")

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
        for food in (check.donor_cue(st["a"], donor, syn.ratio(st["F"], donor)), donor):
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


def run(change=lambda s, x, d: {}, old=lambda s, x: {}, blind=.4, before=lambda s, x, d: {}, old_blind=.4):
    """Score exact made-up levels. change edits one donor's new reading, before its unscaled reading,
    old the earlier non-donor rows."""
    cells, prior, unscaled = {}, {}, {}
    for s in syn.SEEDS:
        for x in "XY":
            for d in syn.MATES[s]:
                for m, q in {**BASE_Q, **change(s, x, d)}.items():
                    cells[s, x, d, m] = cell(q)
                for m, q in {**BASE_Q, **before(s, x, d)}.items():
                    unscaled[s, x, d, m] = cell(q)
            cells[s, x, None, "blind"], unscaled[s, x, None, "blind"] = cell(blind), cell(old_blind)
            for m, q in {**OLD_Q, **old(s, x)}.items():
                prior[s, x, m] = cell(q)
    return check.score(cells, prior, unscaled)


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
            return check.score(cells, prior, cells)["forecast"]["Y"]
        self.assertTrue(go(1)["pass"])
        self.assertFalse(go(-1)["pass"])
        self.assertFalse(go(1, off=.07)["pass"])      # right signs, larger error than zero
        self.assertEqual(go(1, few=4)["signs_correct"], 11)
        self.assertFalse(go(1, few=4)["pass"])
        self.assertTrue(go(1, few=3)["pass"])



FAIL = {"H": .3}


class Paired(unittest.TestCase):
    def test_four_outcomes_are_counted_pair_by_pair(self):
        # donor place 0 lost, 1 rescued, 2 fails twice, 3 passes twice
        s = run(lambda s, x, d: FAIL if nth(s, d) in (0, 2) else {}, before=lambda s, x, d: FAIL if nth(s, d) in (1, 2) else {})
        p = s["paired"]["Y"]
        self.assertEqual(p["all"], {"pairs": 60, "before": 30, "after": 30, "still_passing": 15, "lost": 15,
                                    "rescued": 15, "still_failing": 15, "net": 0})
        self.assertEqual(p["by_recipient"]["57"], {"pairs": 4, "before": 2, "after": 2, "still_passing": 1, "lost": 1,
                                                   "rescued": 1, "still_failing": 1, "net": 0})
        self.assertEqual(p["by_group"]["pulse"]["rescued"], 5)
        # donor 56 is place 0 for 57..60; donor 51 likewise in its own group
        self.assertEqual((p["by_donor"]["56"]["lost"], p["by_donor"]["56"]["pairs"]), (4, 4))
        self.assertIn([57, 56], p["lists"]["lost"])
        self.assertIn([57, 58], p["lists"]["rescued"])
        self.assertEqual(p["majority"], {"prior_failures": 30, "prior_passes": 30, "rescued": 15, "lost": 15,
                                         "net": 0, "gross_rescue_at_least_10": True, "net_gain_at_least_10": False})
        self.assertEqual(sum(v["pairs"] for v in p["by_donor"].values()), 60)

    def test_equal_totals_can_hide_exchanges(self):
        same = run(FAIL_IF(lambda s, d: nth(s, d) == 0), before=FAIL_IF(lambda s, d: nth(s, d) == 0))["paired"]["Y"]["all"]
        swap = run(FAIL_IF(lambda s, d: nth(s, d) == 0), before=FAIL_IF(lambda s, d: nth(s, d) == 1))["paired"]["Y"]["all"]
        self.assertEqual((same["before"], same["after"]), (swap["before"], swap["after"]))
        self.assertEqual((same["rescued"], same["lost"], swap["rescued"], swap["lost"]), (0, 0, 15, 15))

    def test_majority_edges(self):
        pairs = [(s, d) for s in syn.SEEDS for d in syn.MATES[s]]
        old_bad = set(pairs[:19])
        for keep, lose, gross, net in ((9, 0, True, True), (10, 0, False, False), (9, 1, True, False),
                                       (8, 1, True, True)):
            new_bad = set(pairs[:keep]) | set(pairs[30:30 + lose])
            m = run(FAIL_IF(lambda s, d: (s, d) in new_bad), before=FAIL_IF(lambda s, d: (s, d) in old_bad))["paired"]["Y"]["majority"]
            self.assertEqual((m["prior_failures"], m["gross_rescue_at_least_10"], m["net_gain_at_least_10"]), (19, gross, net))

    def test_paired_answer_cannot_change_the_primary(self):
        s = run(FAIL_IF(lambda s, d: nth(s, d) < 2), before=lambda s, x, d: FAIL)
        self.assertEqual(s["paired"]["Y"]["all"]["net"], 30)
        self.assertTrue(s["paired"]["Y"]["majority"]["net_gain_at_least_10"])
        self.assertFalse(s["primary"]["pass"])
        s = run(before=lambda s, x, d: {})
        self.assertEqual((s["paired"]["Y"]["all"]["rescued"], s["primary"]["pass"]), (0, True))

    def test_split_by_own_values_and_named_seeds(self):
        s = run(before=FAIL_IF(lambda s, d: s in (51, 53)), old=lambda s, x: {"hist_H": .3} if s in (53, 55) else {})
        p = s["paired"]["Y"]
        self.assertEqual((p["own_values_passed"]["pairs"], p["own_values_passed"]["rescued"]), (52, 4))
        self.assertEqual((p["own_values_failed"]["pairs"], p["own_values_failed"]["rescued"]), (8, 4))
        n = p["named"]
        self.assertEqual({k: v["pairs"] for k, v in n.items()},
                         {"recipients_51_52_54": 12, "recipients_53_55": 8, "donor_56_to_57_58_59_60": 4,
                          "recipients_57_58_59_60_other_donors": 12, "recipient_56": 4})
        self.assertEqual((n["recipients_51_52_54"]["rescued"], n["recipients_53_55"]["rescued"]), (4, 4))

    def test_recipients_before_and_after(self):
        # 57: 3 -> 2 passes; 58: 2 -> 3; 59: 4 -> 3; the rest 4 -> 4
        new, old = {57: 2, 58: 3, 59: 3}, {57: 3, 58: 2}
        s = run(FAIL_IF(lambda s, d: nth(s, d) >= new.get(s, 4)), before=FAIL_IF(lambda s, d: nth(s, d) >= old.get(s, 4)))
        r = s["paired"]["Y"]["recipients"]
        self.assertEqual((r["robust"]["lost"], r["robust"]["gained"]), ([57], [58]))
        self.assertEqual((r["unanimous"]["lost"], r["any"]["lost"]), ([59], []))
        self.assertEqual((r["robust"]["before"]["count"], r["robust"]["after"]["count"]), (14, 14))
        self.assertEqual(r["passes_per_recipient"]["58"], {"before": 2, "after": 3})

    def test_unscaled_rule_uses_its_own_blind(self):
        s = run(old_blind=.5)
        self.assertEqual((s["paired"]["Y"]["all"]["before"], s["paired"]["Y"]["all"]["after"]), (0, 60))
        s = run(blind=.5)
        self.assertEqual((s["paired"]["Y"]["all"]["before"], s["paired"]["Y"]["all"]["after"]), (60, 0))

    def test_changes_components_and_reasons(self):
        s = run(lambda s, x, d: {"H": .47, "mean": .46, "W": .40}, before=lambda s, x, d: {"H": .51, "mean": .52})
        q = s["paired"]["Y"]["per_pair"]["57<-60"]
        c = q["change"]["fraction"]
        for k, v in (("A0", -.04), ("M", -.06), ("A0_minus_M", .02), ("shift_average", -.01), ("A0_minus_shift_west", 0.),
                     ("A0_minus_T", -.04), ("A0_minus_O", -.04), ("A0_minus_B", -.04), ("shift_average_minus_M", .05)):
            self.assertAlmostEqual(c[k], v, 12, k)
        self.assertAlmostEqual(q["change"]["packing"]["A0"], -.02, 12)
        self.assertAlmostEqual(q["change"]["overlap"]["A0_minus_M"], .01, 12)
        self.assertEqual((q["before"]["failed"], q["after"]["failed"]), (["J_above_p"], ["within_p_of_native"]))
        self.assertEqual((q["before"]["J_set_by"], q["after"]["J_set_by"]), ("A0_minus_M", "A0_minus_M"))
        self.assertEqual(q["outcome"], "still_failing")
        self.assertAlmostEqual(s["paired"]["Y"]["donor_mean_change"]["fraction"]["A0_minus_M"]["median"], .02, 12)

    def test_X_is_reported_apart(self):
        s = run(before=lambda s, x, d: FAIL if x == "X" else {})
        self.assertEqual((s["paired"]["X"]["all"]["rescued"], s["paired"]["Y"]["all"]["rescued"]), (60, 0))

    def test_exact_arithmetic_agrees_or_is_reported(self):
        self.assertEqual(run()["decisions_that_change_in_exact_arithmetic"], [])
        # .1 + 1e-6 minus .1 rounds to just under 1e-6; the exact difference of the stored numbers is what it is
        v = {"A0": .1 + 1e-6, "N": 0., "E": 0., "S": 0., "W": 0., "M": .1, "B": 0., "T": 0.}
        want = check.Fraction(v["A0"]) - check.Fraction(.1) > check.Fraction(1e-6)
        self.assertEqual(check.exact_pass(v), want)
        self.assertTrue(math.isfinite(v["A0"]))

    def test_known_earlier_counts_are_demanded(self):
        bad = check.Failures()
        check.reconcile(run(), bad)
        self.assertIn("earlier_counts", bad)
        # The recorded pattern: 19 failures, own values failing for 53 and 55, no X pass.
        lost = {51: 2, 52: 3, 54: 2, 53: 4, 55: 4}

        def before(s, x, d):
            return FAIL if x == "X" or nth(s, d) < lost.get(s, 0) or (d == 56 and s > 56) else {}
        bad = check.Failures()
        check.reconcile(run(before=before, old=lambda s, x: {"hist_H": .3} if s in (53, 55) else {}), bad)
        self.assertEqual(bad, {})


def FAIL_IF(test):
    return lambda s, x, d: FAIL if test(s, d) else {}


if __name__ == "__main__":
    unittest.main()
