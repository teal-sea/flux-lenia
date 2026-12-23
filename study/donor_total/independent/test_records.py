"""Rows, cues at a borrowed total, meals and earlier cells on invented evidence. No Git, no archive."""
import sys
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import check  # noqa: E402
import synthetic as syn  # noqa: E402

GOOD = syn.world()
OUT = ("arrival_sha256", "fraction", "eaten", "packing", "overlap", "mass_drift")
SPATIAL = ("H", "N", "E", "S", "W")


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
        self.assertEqual((sum(k[0] == "OD" for k in cells), len(cells), len(info["states"])), (750, 4 * 750 + 60, 30))
        self.assertGreater(info["smallest_forecast_gap"]["gap"], 1e-12)
        self.assertEqual(info["swaps_the_transport_identity_may_miss"], 0)

    # the recipe: own values, own places, borrowed total
    def test_cue_matches_a_loop_version_for_every_arm(self):
        a, own = self.s[53, "Y"]["a"], self.s[53, "Y"]["F"]
        k = syn.ratio(self.s[55, "Y"]["F"], own)
        self.assertNotEqual(k, 1)
        self.assertEqual(check.pair_scale(own, self.s[55, "Y"]["F"]), k)
        for arm in syn.ARMS:
            np.testing.assert_array_equal(check.arm_cue(check.own_cue(a, own, k), arm), syn.loop_cue(a, own, arm, k))

    def test_cue_total_is_the_donors_and_profile_is_the_recipients(self):
        for s, d in ((53, 55), (55, 53), (58, 60), (61, 65)):
            own, donor = self.s[s, "Y"]["F"], self.s[d, "Y"]["F"]
            k = check.pair_scale(own, donor)
            cue = check.own_cue(self.s[s, "Y"]["a"], own, k)
            self.assertLess(abs(syn.exact_total(cue) / syn.exact_total(donor) - 1), 1e-12)
            self.assertGreater(abs(syn.exact_total(cue) / syn.exact_total(own) - 1), 1e-4)
            np.testing.assert_array_equal(np.sort(cue, axis=None), np.sort(k * own, axis=None))
            np.testing.assert_allclose(np.sort(cue, axis=None) / cue.max(), np.sort(own, axis=None) / own.max(), rtol=4e-15)
            self.assertGreater(np.abs(np.sort(cue, axis=None) - np.sort(donor, axis=None)).max(), 1e-5)

    def test_no_clipping_and_scale_one_is_the_own_cue(self):
        a, own = self.s[53, "Y"]["a"], self.s[53, "Y"]["F"]
        plain = check.own_cue(a, own, 1.0)
        self.assertEqual((plain.ravel()[a.argmax()], plain.ravel()[a.argmin()]), (own.min(), own.max()))
        for k in (1e6, 1e-6):
            np.testing.assert_array_equal(check.own_cue(a, own, k), plain * k)
        self.assertGreater(check.own_cue(a, own, 1e6).max(), 1)
        self.assertEqual(check.pair_scale(own, own), 1.0)
        self.assertEqual(syn.dig(plain), self.s[53, "Y"]["OO"]["hist_H"]["cue_sha256"])

    def test_only_the_donor_total_enters(self):
        a, own, donor = self.s[53, "Y"]["a"], self.s[53, "Y"]["F"], self.s[55, "Y"]["F"]
        rng = np.random.default_rng(1)
        mix = lambda F: rng.permutation(F.ravel()).reshape(128, 128)  # noqa: E731
        k, cue = check.pair_scale(own, donor), lambda d: check.own_cue(a, own, check.pair_scale(own, d))
        self.assertEqual(check.pair_scale(own, mix(donor)), k)
        flat = np.zeros((128, 128))                              # another profile, exactly the same total
        flat[3, 7] = syn.exact_total(donor)
        np.testing.assert_array_equal(cue(flat), cue(donor))
        self.assertAlmostEqual(check.pair_scale(own, donor * 1.5), 1.5 * k, 12)
        self.assertNotEqual(syn.dig(cue(donor * 1.5)), syn.dig(cue(donor)))
        np.testing.assert_array_equal(check.own_cue(a, mix(own), k), check.own_cue(a, own, k))     # no food places
        moved = check.own_cue(np.roll(a, (2, 3), (0, 1)), own, k)
        np.testing.assert_array_equal(moved, np.roll(check.own_cue(a, own, k), (2, 3), (0, 1)))

    def test_changed_donor_total_breaks_scale_and_cue_but_no_meal(self):
        self.s[60, "Y"] = dict(self.s[60, "Y"], F=self.s[60, "Y"]["F"] * 1.5)
        got = self.bad()
        self.assertLessEqual({"raw_scale", "frozen_scale", "raw_cue_digest", "raw_donor_food"}, set(got))
        self.assertEqual((got["raw_scale"]["count"], got["raw_cue_digest"]["count"]), (6, 6))
        self.assertFalse({"meal_reconstruction", "raw_unscaled_cue"} & set(got))

    def test_moved_recipient_food_changes_the_meal_but_no_cue(self):
        F = self.s[58, "Y"]["F"]
        self.s[58, "Y"] = dict(self.s[58, "Y"], F=np.roll(F, 9, 0))
        got = self.bad()
        self.assertIn("meal_reconstruction", got)
        self.assertFalse({"raw_scale", "raw_cue_digest", "frozen_cue_digest", "raw_unscaled_cue"} & set(got))

    def wrong_cue(self, make, says):
        """A runner that built one donor's six cues wrongly, consistently in both files."""
        for doc in (self.f, self.r):
            for m in syn.ARMS:
                row(doc, 58, "Y", 60, m)["cue_sha256"] = syn.dig(np.roll(make(), syn.ROLL[m], (0, 1)))
        got = self.rejects("raw_cue_digest")
        self.assertEqual(set(got), {"raw_cue_digest", "frozen_cue_digest"})
        self.assertEqual(got["raw_cue_digest"]["count"], 6)
        self.assertIn(says, got["raw_cue_digest"]["examples"][0])

    def test_wrong_normalizations_and_cells_are_rejected_and_named(self):
        a, own, d = self.s[58, "Y"]["a"], self.s[58, "Y"]["F"], self.s[60, "Y"]["F"]
        k, cue = syn.ratio(d, own), check.own_cue
        for make, says in ((lambda: cue(a, own, 1.0), "OO, own values at own total"),
                           (lambda: cue(a, d, 1.0), "DD, donor values at donor total"),
                           (lambda: cue(a, d, 1 / k), "donor values at own total"),
                           (lambda: cue(a, own, 1 / k), "scaled the wrong way round"),
                           (lambda: cue(a, own, k * k), "scaled twice"),
                           (lambda: cue(a, own, d.max() / own.max()), "scaled to donor maximum"),
                           (lambda: cue(a, own - own.mean() + d.mean(), 1.0), "shifted to donor mean"),
                           (lambda: np.clip(cue(a, own, k), own.min(), own.max()), "clipped"),
                           (lambda: cue(a, own, syn.ratio(self.s[60, "X"]["F"], own)), "total of 60X"),
                           (lambda: cue(a, own, syn.ratio(self.s[57, "X"]["F"], own)), "total of 57X"),
                           (lambda: cue(self.s[60, "Y"]["a"], own, k), "donor's body"),
                           (lambda: cue(self.s[58, "X"]["a"], own, k), "recipient's other history"),
                           (lambda: k * own, "scaled recipient food in place"),
                           (lambda: -cue(a, -own, k), "dense gets most"),
                           (lambda: cue(a, own, syn.ratio(self.s[61, "Y"]["F"], own)), "no known map")):
            with self.subTest(says):
                self.setUp()
                self.wrong_cue(make, says)

    def test_scale_field_must_be_the_exact_ratio(self):
        good = row(self.r, 58, "Y", 60, "H")["scale"]
        for v in (1.0, 1 / good, float(np.nextafter(good, 2)), row(self.r, 58, "Y", 57, "H")["scale"],
                  row(self.r, 58, "X", 60, "H")["scale"], self.s[58, "Y"]["DO"][60, "H"]["scale"]):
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

    def test_reciprocal_of_a_rounded_ratio_is_rejected_where_its_bits_differ(self):
        hit = next(((s, x, d) for s in syn.SEEDS for x in "XY" for d in syn.MATES[s]
                    if 1 / self.s[s, x]["DO"][d, "H"]["scale"] != row(self.r, s, x, d, "H")["scale"]), None)
        self.assertIsNotNone(hit)
        s, x, d = hit
        k = 1 / self.s[s, x]["DO"][d, "H"]["scale"]
        for r in self.both(s, x, d, "H"):
            r["scale"] = k
            r["cue_sha256"] = syn.dig(syn.fast_cue(self.s[s, x]["a"], self.s[s, x]["F"], "H", k))
        got = self.rejects("raw_scale", s, x)
        self.assertIn("rounded reciprocal", got["raw_cue_digest"]["examples"][0])

    def test_unscaled_cue_field_is_the_recipients_own_map(self):
        k = row(self.r, 58, "Y", 60, "E")
        for v in (self.s[58, "Y"]["DD"][60, "E"]["cue_sha256"], k["cue_sha256"], None,
                  self.s[58, "Y"]["OO"]["hist_H"]["cue_sha256"]):
            self.setUp()
            for r in self.both(58, "Y", 60, "E"):
                r["unscaled_cue_sha256"] = v
            self.assertEqual(set(self.bad()), {"raw_unscaled_cue", "frozen_unscaled_cue"})
        self.setUp()
        row(self.r, 58, "Y", 60, "E")["unscaled_cue_sha256"] = "1" * 64
        self.assertIn("frozen_raw_binding", self.bad())
        self.setUp()                                  # the mean arm carries the unshifted map
        self.assertEqual(row(self.r, 58, "Y", 60, "mean")["unscaled_cue_sha256"], self.s[58, "Y"]["OO"]["hist_H"]["cue_sha256"])

    # digests repeated under another cue
    def test_motion_of_another_cell_under_all_five_labels_is_rejected(self):
        for cell, name in (("OO", lambda m: f"hist_{m}"), ("DD", lambda m: (60, m)), ("DO", lambda m: (60, m)), ("DD", lambda m: (57, m))):
            for n in ("features_sha256", "displacement_sha256"):
                self.setUp()
                for m in SPATIAL:
                    for r in self.both(58, "Y", 60, m):
                        r[n] = self.s[58, "Y"][cell][name(m)][n]
                got = self.bad()
                self.assertEqual(set(got), {"motion_of_another_cell"}, cell)
                self.assertIn(cell, got["motion_of_another_cell"]["examples"][0])
        self.setUp()                                  # one new donor's movements under another's label
        for m in SPATIAL:
            for r, q in zip(self.both(58, "Y", 60, m), self.both(58, "Y", 57, m)):
                r["displacement_sha256"] = q["displacement_sha256"]
        self.assertEqual(set(self.bad()), {"motion_of_another_cell"})

    def test_a_single_repeated_digest_is_listed_for_a_look_not_failed(self):
        for r in self.both(58, "Y", 60, "E"):
            r["features_sha256"] = self.s[58, "Y"]["OO"]["hist_E"]["features_sha256"]
        self.assertEqual(self.bad(), {})
        self.assertEqual(self.info["aliases_to_investigate"],
                         [{"digest": "features_sha256", "row": [60, "E"], "same_as": ["OO", "hist_E"]}])
        self.setUp()
        for r, q in zip(self.both(58, "Y", 60, "mean"), self.both(58, "Y", 57, "mean")):
            r["displacement_sha256"] = q["displacement_sha256"]
        self.assertEqual(self.bad(), {})
        self.assertEqual(self.info["aliases_to_investigate"],
                         [{"digest": "displacement_sha256", "row": [60, "mean"], "same_as": ["OD", "(57, 'mean')"]}])
        self.setUp()
        self.assertEqual(self.bad(), {})
        self.assertEqual(self.info["aliases_to_investigate"], [])

    def test_mean_arm_that_was_not_averaged(self):
        for n in ("features_sha256", "displacement_sha256"):
            self.setUp()
            for r, q in zip(self.both(58, "Y", 60, "mean"), self.both(58, "Y", 60, "H")):
                r[n] = q[n]
            self.assertEqual(set(self.bad()), {"mean_equals_aligned"})

    def test_equal_totals_may_repeat_the_own_cell(self):
        same = np.roll(self.s[58, "Y"]["F"], 5, 0)
        self.s[60, "Y"] = dict(self.s[60, "Y"], F=same)
        for m in syn.ARMS:
            old = self.s[58, "Y"]["OO"][f"hist_{m}"]
            for r in self.both(58, "Y", 60, m):
                r.update(scale=1.0, donor_food_sha256=syn.dig(same), cue_sha256=old["cue_sha256"],
                         features_sha256=old["features_sha256"], displacement_sha256=old["displacement_sha256"])
        self.assertEqual(set(self.bad()), {"earlier_cells"})   # only the invented DD and DO rows of the old donor food
        self.assertEqual(self.info["aliases_to_investigate"], [])

    # the three earlier cells
    def test_earlier_cells_are_bound_to_the_same_pair_and_rebuilt(self):
        for cell, key in (("OO", "hist_S"), ("OO", "real_H"), ("DD", (60, "S")), ("DO", (60, "S"))):
            for n in ("state_sha256", "food_sha256", "cue_sha256", "gain", "arrival_sha256", "fraction", "packing", "overlap",
                      *(("donor_food_sha256",) if cell != "OO" else ()), *(("scale", "unscaled_cue_sha256") if cell == "DO" else ())):
                self.setUp()
                st = dict(self.s[58, "Y"])
                old = dict(st[cell][key])
                old[n] = old[n] + 1e-9 if isinstance(old[n], float) else "3" * 64
                st[cell] = {**st[cell], key: old}
                self.s[58, "Y"] = st
                got = self.bad()
                self.assertEqual(set(got), {"earlier_cells"}, (cell, n))
                self.assertIn(cell, got["earlier_cells"]["examples"][0])

    def test_earlier_meals_are_rebuilt_from_their_own_arrivals(self):
        cells, old = check.check_state(58, "Y", self.s, *check.check_tables(self.f, self.r, check.Failures()),
                                       self.a[58, "Y"], check.Failures(), {})[0], self.s[58, "Y"]
        self.assertEqual({k[0] for k in cells}, {"OD", "OO", "DD", "DO", "TRUE"})
        for key, q in ((("OO", 58, "Y", 60, "W"), old["OO"]["hist_W"]), (("OO", 58, "Y", 57, "W"), old["OO"]["hist_W"]),
                       (("DD", 58, "Y", 60, "E"), old["DD"][60, "E"]), (("DO", 58, "Y", 59, "mean"), old["DO"][59, "mean"]),
                       (("TRUE", 58, "Y", None, "H"), old["OO"]["real_H"]), (("TRUE", 58, "Y", None, "mean"), old["OO"]["real_mean"]),
                       (("OD", 58, "Y", 60, "N"), row(self.r, 58, "Y", 60, "N"))):
            self.assertEqual(cells[key]["fraction"], q["fraction"])
            self.assertAlmostEqual(cells[key]["rebuilt"], q["fraction"], 14)

    def test_signal_table(self):
        self.assertEqual(self.bad(), {})
        v, st = self.info["signal"]["60"], self.s[58, "Y"]
        own, d = (np.sort(self.s[k, "Y"]["F"], axis=None) for k in (58, 60))
        k = syn.exact_total(d) / syn.exact_total(own)
        self.assertEqual((v["scale"], v["recipient_total"], v["donor_total"]), (k, syn.exact_total(own), syn.exact_total(d)))
        self.assertAlmostEqual(v["sorted_gap_OD_OO"], np.abs(k * own - own).mean(), 15)
        self.assertAlmostEqual(v["sorted_gap_OD_DD"], np.abs(k * own - d).mean(), 15)
        cue = syn.fast_cue(st["a"], st["F"], "E", k)
        self.assertAlmostEqual(v["with_recipient_food"]["E"], np.corrcoef(cue.ravel(), st["F"].ravel())[0, 1], 12)
        self.assertAlmostEqual(v["with_body"]["E"], np.corrcoef(cue.ravel(), st["a"].ravel())[0, 1], 12)
        self.assertGreater(min(v["arrival_moved_from"].values()), 0)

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
        for n in ("features_sha256", "cue_sha256", "donor_food_sha256", "unscaled_cue_sha256", "scale"):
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
        for food in (check.own_cue(st["a"], st["F"], syn.ratio(donor, st["F"])), donor):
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

    def test_blind_must_repeat_all_three_earlier_blind_rows(self):
        for cell, key in (("OO", "blind"), ("DD", (None, "blind")), ("DO", (None, "blind"))):
            for n, v in (("fraction", None), ("displacement_sha256", "2" * 64), ("arrival_sha256", "2" * 64)):
                self.setUp()
                st = dict(self.s[58, "Y"])
                old = st[cell][key]
                st[cell] = {**st[cell], key: {**old, n: v or old[n] + 2e-12}}
                self.s[58, "Y"] = st
                self.assertIn(cell, self.rejects("calibration")["calibration"]["examples"][0])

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


if __name__ == "__main__":
    unittest.main()
