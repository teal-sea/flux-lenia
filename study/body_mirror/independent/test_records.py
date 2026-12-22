"""Rows, cues, meals and scoring on invented evidence. No Git, no archive."""
import sys
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import check  # noqa: E402
import synthetic as syn  # noqa: E402

GOOD = syn.world()


def row(doc, seed, side, arm):
    return next(r for r in doc["rows"] if (r["seed"], r["side"], r["arm"]) == (seed, side, arm))


class Evidence(unittest.TestCase):
    def setUp(self):
        self.s, self.f, self.r, self.a = syn.clone(GOOD)

    def tearDown(self):
        del self.s, self.f, self.r, self.a       # failed tests are kept by unittest; their data is not

    def bad(self):
        return check.check_records(self.f, self.r, lambda *k: self.a[k], self.s)[2]

    def rejects(self, name):
        got = self.bad()
        self.assertIn(name, got, f"wanted {name}, got {dict(got)}")

    def both(self, *key):
        return row(self.f, *key), row(self.r, *key)

    def slot(self, seed, side, arm, a2):
        """Replace one arrived density without touching the shared fixture."""
        self.a[seed, side] = self.a[seed, side].copy()
        self.a[seed, side][syn.ARMS.index(arm)] = a2

    # cues
    def test_good_evidence_is_accepted(self):
        self.assertEqual(self.bad(), {})

    def test_cue_construction_matches_a_loop_version(self):
        st = self.s[53, "Y"]
        cues = check.raw_cues(st["a"], st["F"])
        for arm in syn.ARMS:
            want = syn.raw_cue(arm, st["a"], st["F"])
            if want is None:
                self.assertIsNone(cues[arm])
            else:
                np.testing.assert_array_equal(cues[arm], want, arm)

    def test_fixed_cues_ignore_food_and_hist_ignores_its_places(self):
        st = self.s[53, "Y"]
        mixed = np.random.default_rng(1).permutation(st["F"].ravel()).reshape(128, 128)
        one, two = check.raw_cues(st["a"], st["F"]), check.raw_cues(st["a"], mixed)
        for arm in syn.ARMS[:14]:
            np.testing.assert_array_equal(one[arm], two[arm], arm)

    def test_tied_densities_rejected(self):
        self.s[51, "X"] = dict(self.s[51, "X"], a=self.s[51, "X"]["a"].copy())
        self.s[51, "X"]["a"][0, 0] = self.s[51, "X"]["a"][5, 9]
        self.rejects("density_ties")

    def test_two_shift_cues_swapped_in_both_files(self):
        for doc in (self.f, self.r):
            p, q = (row(doc, 57, "Y", m) for m in ("mirror_N", "mirror_E"))
            p["cue_sha256"], q["cue_sha256"] = q["cue_sha256"], p["cue_sha256"]
        self.rejects("raw_cue_digest")

    def test_mean_arm_must_report_the_unshifted_map(self):
        for doc in (self.f, self.r):
            row(doc, 60, "X", "hist_mean")["cue_sha256"] = row(doc, 60, "X", "hist_S")["cue_sha256"]
        self.rejects("frozen_cue_digest")

    def test_blind_must_have_no_cue_or_features(self):
        self.both(60, "X", "blind")[1]["features_sha256"] = "0" * 64
        self.rejects("raw_blind_null")

    def test_wrong_gain(self):
        for r in self.both(52, "Y", "mirror_W"):
            r["gain"] = 0.0
        self.rejects("raw_gain")

    # binding
    def test_features_and_displacements_bound_across_files(self):
        for name in ("features_sha256", "displacement_sha256"):
            self.setUp()
            self.both(61, "Y", "mirror_H")[1][name] = "1" * 64
            self.rejects("frozen_raw_binding")

    def test_one_motion_for_two_cues(self):
        for i, r in enumerate(self.both(61, "Y", "mirror_H")):
            r["displacement_sha256"] = self.both(61, "Y", "mirror_S")[i]["displacement_sha256"]
        self.rejects("motion_collision")

    def test_state_and_food_identity(self):
        for name in ("state_sha256", "food_sha256"):
            self.setUp()
            self.both(61, "Y", "mirror_H")[1][name] = self.both(61, "X", "mirror_H")[1][name]
            self.rejects("raw_identity")

    def test_missing_duplicate_unknown_and_misordered_rows(self):
        self.r["rows"].pop(100)
        self.rejects("raw_coverage")
        self.setUp()
        self.r["rows"][3] = dict(self.r["rows"][4])
        self.rejects("raw_coverage")
        self.setUp()
        self.f["rows"][3]["arm"] = "mirror_Q"
        self.rejects("frozen_coverage")
        self.setUp()
        self.r["rows"][3], self.r["rows"][4] = self.r["rows"][4], self.r["rows"][3]
        self.rejects("raw_order")

    def test_bad_numbers_and_types(self):
        for name, v in (("fraction", True), ("fraction", "0.1"), ("packing", None), ("eaten", 10 ** 400)):
            self.setUp()
            self.r["rows"][3][name] = v
            self.rejects("raw_schema")
        self.setUp()
        self.r["rows"][3]["seed"] = 51.0
        self.rejects("raw_schema")

    def test_outcome_in_forecast_file(self):
        self.f["rows"][0]["fraction"] = .1
        self.rejects("forecast_has_outcome")

    def test_gate_not_true(self):
        for name in ("f", "r"):
            for g in ({}, {"a": 1}, {"a": False}, None):
                self.setUp()
                getattr(self, name)["gates"] = g
                self.rejects("runner_gates")

    # meals
    def test_arrivals_swapped_without_digests(self):
        a = self.a[58, "Y"].copy()
        self.a[58, "Y"] = a[[1, 0, *range(2, 17)]]
        self.rejects("arrival_digest")

    def test_arrivals_and_digests_swapped_but_not_meals(self):
        self.a[58, "Y"] = self.a[58, "Y"][[1, 0, *range(2, 17)]]
        p, q = (row(self.r, 58, "Y", m) for m in ("mirror_H", "mirror_N"))
        p["arrival_sha256"], q["arrival_sha256"] = q["arrival_sha256"], p["arrival_sha256"]
        self.rejects("meal_reconstruction")

    def test_full_outcome_swap_is_caught_by_the_transport_identity(self):
        self.a[58, "Y"] = self.a[58, "Y"][[1, 0, *range(2, 17)]]
        p, q = (row(self.r, 58, "Y", m) for m in ("mirror_H", "mirror_N"))
        for k in ("arrival_sha256", "fraction", "eaten", "packing", "overlap", "mass_drift"):
            p[k], q[k] = q[k], p[k]
        got = self.bad()
        self.assertEqual(set(got), {"forecast_arrival_identity"})
        self.assertEqual(got["forecast_arrival_identity"]["count"], 2)

    def test_meal_eaten_from_the_cue_instead_of_food(self):
        st = self.s[59, "Y"]
        cue = check.raw_cues(st["a"], st["F"])["mirror_H"]
        b = syn.bite(self.a[59, "Y"][0])
        r = row(self.r, 59, "Y", "mirror_H")
        r.update(fraction=float((cue * b).sum() / cue.sum()), packing=float(b.mean()))
        r.update(eaten=r["fraction"] * r["food_total"], overlap=r["fraction"] - r["packing"])
        self.rejects("meal_reconstruction")

    def test_packing_overlap_trade(self):
        r = row(self.r, 59, "Y", "mirror_H")
        r["packing"] += 1e-9
        r["overlap"] -= 1e-9
        self.rejects("meal_reconstruction")

    def test_lost_mass(self):
        a2 = self.a[59, "Y"][0] * (1 - 1e-9)
        self.slot(59, "Y", "mirror_H", a2)
        self.rejects("arrival_mass")

    def test_reported_drift(self):
        for v in (1e-12, -1e-16):
            self.setUp()
            self.r["rows"][0]["mass_drift"] = v
            self.rejects("mass_drift")

    def test_negative_or_nonfinite_density(self):
        for v in (-1e-9, np.nan, np.inf):
            self.setUp()
            a2 = self.a[59, "Y"][0].copy()
            a2[3, 3] = v
            self.slot(59, "Y", "mirror_H", a2)
            self.rejects("arrival_values")

    def test_mass_further_than_one_cell(self):
        heap = np.zeros((128, 128))
        heap[7, 9] = self.a[59, "Y"][0].sum()      # all of the body on one site
        self.slot(59, "Y", "mirror_H", heap)
        self.rejects("arrival_reach")

    def test_calibration(self):
        for c in ("H", "mean", "blind"):
            self.setUp()
            st = dict(self.s[55, "X"])
            st["prior"] = dict(st["prior"], **{c: st["prior"][c] + 2e-12})
            self.s[55, "X"] = st
            self.rejects("calibration")

    def test_npy_format(self):
        a = self.a[51, "X"]
        np.testing.assert_array_equal(check.read_arrivals(syn.npy(a)), a)
        for b in (syn.npy(a.astype("<f4")), syn.npy(np.asfortranarray(a)), syn.npy(a[:16]),
                  syn.npy(a.astype(">f8")), syn.npy(a) + b"x", syn.npy(a)[:-8], b"junk"):
            with self.assertRaises(check.Malformed):
                check.read_arrivals(b)

    def test_strict_json(self):
        for t in (b'{"a": NaN}', b'{"a": 1e999}', b'{"a":1,"a":1}', b"[1]", b"{", b"\xff"):
            with self.assertRaises(check.Malformed):
                check.strict_json(t)


def flat(**change):
    """Cells with every arm equal, then exact changes, for threshold arithmetic."""
    q = {m: .5 for m in syn.ARMS}
    q.update(blind=.4, mirror_mean=.45, mirror_N=.44, mirror_E=.44, mirror_S=.44, mirror_W=.44)
    q.update(change)
    return q


def table(fn):
    return {(s, x, m): {"fraction": q, "packing": q / 2, "overlap": q / 2, "pred": q - .4}
            for s in syn.SEEDS for x in "XY" for m, q in fn(s, x).items()}


class Scoring(unittest.TestCase):
    def primary(self, fn):
        return check.score(table(fn))["primary"]

    def test_all_seeds_pass(self):
        p = self.primary(lambda s, x: flat())
        self.assertTrue(p["pass"])
        self.assertEqual((p["count"], p["by_group"]), (15, {"reversal": 5, "pulse": 5, "density": 5}))

    def test_end_to_end_positive_and_negative_worlds(self):
        for change, want in (({}, 15), ({"mirror_N": .3, "mirror_E": .3}, 0)):
            s, f, r, a = GOOD if not change else syn.world(lambda *_: change)
            cells, _, bad = check.check_records(f, r, lambda *k: a[k], s)
            self.assertEqual(bad, {})
            p = check.score(cells)["primary"]
            self.assertEqual((p["count"], p["pass"]), (want, want == 15))

    def test_each_condition_is_needed(self):
        for change in ({"real_H": .51}, {"blind": .5}, {"mirror_mean": .5}, {"mirror_mean": .43},
                       {"mirror_N": .7}):
            self.assertEqual(self.primary(lambda s, x: flat(**change))["count"], 0, change)

    def test_conditions_must_hold_in_the_same_seed(self):
        p = self.primary(lambda s, x: flat(real_H=.51) if s % 2 else flat(mirror_mean=.43))
        self.assertEqual(p["count"], 0)

    def test_joint_component_counts_are_kept_when_the_rule_misses(self):
        f = check.score(table(lambda s, x: flat(real_H=.51)))["families"]["mirror"]["Y"]
        self.assertEqual(f["components"]["J_above_p"]["count"], 15)
        self.assertEqual(f["components"]["within_p_of_native"]["count"], 0)

    def test_agreement_needs_twelve_and_three_per_group(self):
        lose = lambda bad: lambda s, x: flat(blind=.5) if s in bad else flat()  # noqa: E731
        self.assertTrue(self.primary(lose((51, 52, 56)))["pass"])
        self.assertFalse(self.primary(lose((51, 52, 56, 61)))["pass"])
        p = self.primary(lose((51, 52, 53)))
        self.assertEqual((p["count"], p["pass"]), (12, False))

    def test_only_Y_decides_the_primary(self):
        s = check.score(table(lambda s, x: flat() if x == "Y" else flat(blind=.6)))
        self.assertTrue(s["primary"]["pass"])
        self.assertFalse(s["families"]["mirror"]["X"]["joint"]["pass"])

    def test_floor_is_strict_for_gains_and_inclusive_for_losses(self):
        self.assertEqual(check.conditions({"J": 1e-6, "A0_minus_T": -1e-6, "W_minus_M": 1e-6}),
                         {"J_above_p": False, "within_p_of_native": True, "shifted_not_above_mean": True})
        self.assertEqual(check.conditions({"J": 1.1e-6, "A0_minus_T": -1.1e-6, "W_minus_M": 1.1e-6}),
                         {"J_above_p": True, "within_p_of_native": False, "shifted_not_above_mean": False})

    def test_max_shift_and_polarity_contrasts(self):
        r = check.score(table(lambda s, x: flat(mirror_S=.49, direct_H=.42, direct_mean=.41)))[
            "families"]["mirror"]["Y"]["per_seed"]["57"]
        for k, v in {"A0_minus_max_shift": .01, "max_shift_minus_M": .04, "A0_minus_direct": .08,
                     "direct_minus_direct_mean": .01, "spatial_gain_minus_direct": .04,
                     "W_minus_B": .0525, "T_minus_R": 0., "T_minus_B": .1}.items():
            self.assertAlmostEqual(r["contrasts"][k], v, 12, k)
        self.assertEqual(r["best_shift"], "S")

    def test_average_and_west_shift_are_reported_apart(self):
        r = check.score(table(lambda s, x: flat(mirror_W=.40)))["families"]["mirror"]["Y"]["per_seed"]["57"]
        c = r["contrasts"]
        self.assertAlmostEqual(c["A0_minus_W"], .07, 12)              # W is the average of the four
        self.assertAlmostEqual(c["A0_minus_shift_W"], .10, 12)        # the west copy alone
        self.assertAlmostEqual(c["A0_minus_W"], c["A0_minus_M"] - c["W_minus_M"], 12)
        self.assertEqual(c["J"], min(c["A0_minus_W"], c["A0_minus_M"], c["A0_minus_B"]))

    def test_restoration_subset(self):
        s = check.score(table(lambda s, x: flat(real_mean=.4) if s < 58 else flat()))
        self.assertEqual(s["primary"]["with_native_gain_seeds"], list(range(51, 58)))

    def test_forecast_rule(self):
        def go(sign, off=0.0, few=0):
            t = table(lambda s, x: flat())
            for s in syn.SEEDS:
                t[s, "Y", "mirror_H"]["pred"] = .04 + sign * .06 + off if s >= 51 + few else .04 - .001
            return check.score(t)["forecast"]["mirror"]["Y"]
        self.assertTrue(go(1)["pass"])
        self.assertFalse(go(-1)["pass"])
        self.assertFalse(go(1, off=.07)["pass"])          # right signs, larger error than zero
        self.assertEqual(go(1, few=4)["signs_correct"], 11)
        self.assertFalse(go(1, few=4)["pass"])


if __name__ == "__main__":
    unittest.main()
