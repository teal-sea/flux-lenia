"""The rule, the six targets, transitions and four-cell effects on exact made-up levels. No arrays, no Git."""
import math
import sys
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import check  # noqa: E402
import synthetic as syn  # noqa: E402

PAIRS = [(s, d) for s in syn.SEEDS for d in syn.MATES[s]]
SIX = [(51, 53), (52, 55), (54, 55), (57, 56), (58, 56), (60, 56)]
NEVER = [(51, 52), (52, 51), (52, 53), (54, 51), (59, 56)]                # fail with donor values at both totals
LOST_OWN = [(s, d) for s in (53, 55) for d in syn.MATES[s]]
PASS = {"H": .5, "N": .44, "E": .44, "S": .44, "W": .44, "mean": .45}
FAIL = {"H": .3}


def cell(q, packing=.5):
    return {"fraction": q, "packing": packing * q, "overlap": (1 - packing) * q, "pred": q - .4}


def when(test, change=FAIL):
    return lambda s, x, d: change if test(s, d) else {}


def recorded(cell_name):
    """The pattern of passes on record; X fails everywhere."""
    lost = {"OO": LOST_OWN, "DO": LOST_OWN + NEVER, "DD": LOST_OWN + NEVER + SIX}[cell_name]
    return lambda s, x, d: FAIL if x == "X" or (s, d) in lost else {}


def cells(new=None, blind=.4, true=(.5, .45), packing=.5, **old):
    out = {}
    makers = {"OD": new or (lambda *_: {}), **{c: old.get(c, recorded(c)) for c in ("OO", "DD", "DO")}}
    for x in "XY":
        for s in syn.SEEDS:
            out["TRUE", s, x, None, "H"], out["TRUE", s, x, None, "mean"] = cell(true[0], packing), cell(true[1], packing)
            for c, make in makers.items():
                b = blind.get(c, .4) if isinstance(blind, dict) else blind
                out[c, s, x, None, "blind"] = cell(b, packing)
                for d in syn.MATES[s]:
                    for m, q in {**PASS, **make(s, x, d)}.items():
                        out[c, s, x, d, m] = cell(q, packing)
    return out


def run(new=None, **kw):
    return check.score(cells(new, **kw))


class Primary(unittest.TestCase):
    def test_all_six_and_nothing_else(self):
        s = run(when(lambda s, d: (s, d) in SIX + LOST_OWN))
        p, q = s["primary"], s["specificity"]
        self.assertEqual((p["lost"], p["of"], p["all_six"], p["answer"]), (6, 6, True, "all six recur"))
        self.assertEqual(p["pairs_lost"], [list(k) for k in SIX])
        self.assertEqual((q["collateral_lost"], q["of"], q["target_rate"], q["other_rate"]), (0, 46, 1.0, 0.0))
        self.assertTrue(q["loss_set_is_exactly_the_six"])

    def test_partial_and_none(self):
        for n, words in ((5, "partial recurrence"), (1, "partial recurrence"), (0, "no recurrence")):
            p = run(when(lambda s, d: (s, d) in SIX[:n]))["primary"]
            self.assertEqual((p["lost"], p["all_six"], p["answer"]), (n, False, words))

    def test_six_losses_elsewhere_do_not_count(self):
        others = [k for k in PAIRS if k not in SIX + LOST_OWN][:6]
        s = run(when(lambda s, d: (s, d) in others))
        self.assertEqual((s["primary"]["lost"], s["primary"]["answer"]), (0, "no recurrence"))
        self.assertEqual((s["specificity"]["collateral_lost"], s["specificity"]["loss_set_is_exactly_the_six"]), (6, False))
        s = run(when(lambda s, d: True))                 # everything breaks: six of six, and all 46
        self.assertTrue(s["primary"]["all_six"])
        self.assertEqual((s["specificity"]["other_rate"], s["specificity"]["loss_set_is_exactly_the_six"]), (1.0, False))

    def test_only_Y_enters(self):
        s = run(lambda s, x, d: FAIL if x == "X" else {})
        self.assertEqual(s["primary"]["lost"], 0)

    def test_recipient_and_donor_are_not_exchangeable(self):
        s = run(when(lambda s, d: (d, s) in SIX))         # 53<-51, 55<-52, 55<-54, 56<-57, 56<-58, 56<-60
        self.assertEqual((s["primary"]["lost"], s["specificity"]["collateral_lost"]), (0, 3))
        self.assertEqual(s["sides"]["Y"]["transitions"]["named"]["recipient_56"]["lost"], 3)

    def test_a_lower_meal_is_not_a_lost_pass_and_the_reverse(self):
        s = run(when(lambda s, d: (s, d) in SIX, {"H": .49, "N": .3, "E": .3, "S": .3, "W": .3, "mean": .4}), true=(.45, .4))
        self.assertEqual(s["primary"]["lost"], 0)         # the aligned meal fell, the rule still holds
        self.assertLess(s["sides"]["Y"]["per_pair"]["57<-56"]["cells"]["OD"]["levels"]["H"], .5)
        s = run(when(lambda s, d: (s, d) in SIX, {"H": .6, "mean": .61}))
        self.assertTrue(s["primary"]["all_six"])          # the aligned meal rose, its mean rose more

    def test_targets_are_rederived_and_the_record_is_demanded(self):
        bad = check.Failures()
        check.reconcile(run(), bad)
        self.assertEqual(bad, {})
        for change in ({"DD": when(lambda s, d: False)}, {"OO": when(lambda s, d: s in (51, 53))},
                       {"DO": when(lambda s, d: (s, d) in LOST_OWN + NEVER + SIX[:1])},
                       {"DO": lambda s, x, d: {} if x == "X" else recorded("DO")(s, x, d)},
                       {"DD": when(lambda s, d: (s, d) in LOST_OWN + NEVER + SIX[1:] + [(51, 54)])}):
            bad = check.Failures()
            check.reconcile(run(**change), bad)
            self.assertEqual(set(bad), {"earlier_counts"}, change)


class Rule(unittest.TestCase):
    def test_floor_is_strict_for_gains_and_inclusive_for_losses(self):
        names = ("H_minus_shift_average", "H_minus_M", "H_minus_B", "H_minus_T", "shift_average_minus_M")
        edge = dict(zip(names, (1e-6, 1e-6, 1e-6, -1e-6, 1e-6)))
        self.assertEqual(list(check.components(edge).values()), [False, False, False, True, True])
        past = {k: float(np.nextafter(v, 10 * v)) for k, v in edge.items()}
        self.assertEqual(list(check.components(past).values()), [True, True, True, False, False])

    def test_each_inequality_alone_breaks_a_pass_and_is_named(self):
        for change, blind, name in (({"H": .46, "N": .47, "E": .47, "S": .47, "W": .47, "mean": .455}, .4, "beats_shift_average"),
                                    ({"mean": .5}, .4, "beats_mean"), ({}, {"OD": .5}, "beats_blind"),
                                    ({"H": .4999}, .4, "not_below_true"), ({"mean": .43}, .4, "shift_average_not_above_mean")):
            s = run(lambda s, x, d: change, blind=blind, true=(.5 if name == "not_below_true" else .3, .2))
            r = s["sides"]["Y"]["per_pair"]["57<-56"]["cells"]["OD"]
            self.assertIn(name, r["failed"])
            self.assertFalse(r["pass"])
            if name != "beats_shift_average":              # with an average above the aligned meal, more can fail
                self.assertEqual(r["failed"], [name])

    def test_blind_is_each_cells_own(self):
        for c in ("OO", "OD", "DD", "DO"):
            got = run(blind={c: .5}, **{k: lambda s, x, d: {} for k in ("OO", "DD", "DO")})["sides"]["Y"]["cells"]
            self.assertEqual({k: v["pairs"] for k, v in got.items()}, {k: 0 if k == c else 60 for k in got})

    def test_west_average_and_best_are_kept_apart(self):
        r = run(lambda s, x, d: {"W": .40, "S": .49})["sides"]["Y"]["per_pair"]["57<-58"]["cells"]["OD"]
        c = r["contrasts"]
        self.assertAlmostEqual(r["levels"]["shift_average"], .4425, 12)
        self.assertAlmostEqual(c["H_minus_shift_average"], .0575, 12)
        self.assertAlmostEqual(c["H_minus_shift_west"], .10, 12)
        self.assertAlmostEqual(c["H_minus_best_shift"], .01, 12)
        self.assertEqual((r["best_shift"], c["J"]), ("S", min(c["H_minus_shift_average"], c["H_minus_M"], c["H_minus_B"])))
        self.assertAlmostEqual(r["margins"]["beats_mean"], .05 - 1e-6, 12)
        self.assertAlmostEqual(r["margins"]["shift_average_not_above_mean"], 1e-6 + .0075, 12)

    def test_average_uses_a_correct_sum(self):
        q = {"N": .1, "E": .2, "S": .3, "W": .7}
        r = run(lambda s, x, d: q)["sides"]["Y"]["per_pair"]["57<-58"]["cells"]["OD"]
        self.assertEqual(r["levels"]["shift_average"], math.fsum(q.values()) / 4)

    def test_exact_arithmetic_is_compared(self):
        self.assertEqual(run()["decisions_that_change_in_exact_arithmetic"], [])
        v = {"H": .1 + 1e-6, "N": 0., "E": 0., "S": 0., "W": 0., "M": .1, "B": 0., "T": 0.}
        want = check.Fraction(v["H"]) - check.Fraction(.1) > check.Fraction(1e-6)
        self.assertEqual(check.exact_components(v)["beats_mean"], want)
        for change in ({"M": .2}, {"N": .5}, {"N": 9.}, {"B": 1.}, {"T": 1.}, {"M": -1., "N": .1}):
            w = {**v, "H": .15, **change}
            avg = math.fsum(w[m] for m in "NESW") / 4
            c = {"H_minus_shift_average": w["H"] - avg, "H_minus_M": w["H"] - w["M"], "H_minus_B": w["H"] - w["B"],
                 "H_minus_T": w["H"] - w["T"], "shift_average_minus_M": avg - w["M"]}
            self.assertEqual(check.exact_components(w), check.components(c))


class Transitions(unittest.TestCase):
    def test_partitions_have_the_registered_sizes(self):
        n = run()["sides"]["Y"]["transitions"]["named"]
        self.assertEqual({k: v["pairs"] for k, v in n.items()}, {
            "targets": 6, "targets_reversal": 3, "targets_donor_56": 3, "other_eligible": 46,
            "other_eligible_same_recipients": 18, "other_eligible_DD_and_DO_pass": 41, "other_eligible_DD_and_DO_fail": 5,
            "ineligible": 8, "59_from_56": 1, "recipient_56": 4, "donor_56": 4})

    def test_each_kind_is_counted_where_it_belongs(self):
        s = run(when(lambda s, d: (s, d) in [(57, 56), (57, 58), (59, 56), (61, 65), (53, 51)]))
        t = s["sides"]["Y"]["transitions"]
        self.assertEqual(t["all"], {"pairs": 60, "OO_pass": 52, "OD_pass": 55, "still_passing": 48, "lost": 4, "gained": 7,
                                    "still_failing": 1, "pairs_lost": [[57, 56], [57, 58], [59, 56], [61, 65]],
                                    "pairs_gained": [[s, d] for s, d in LOST_OWN if (s, d) != (53, 51)]})
        n = t["named"]
        self.assertEqual([n[k]["lost"] for k in ("targets", "other_eligible", "other_eligible_same_recipients",
                                                 "other_eligible_DD_and_DO_pass", "other_eligible_DD_and_DO_fail", "59_from_56")],
                         [1, 3, 1, 2, 1, 1])
        self.assertEqual((n["ineligible"]["gained"], n["ineligible"]["still_failing"]), (7, 1))
        self.assertEqual((t["by_donor"]["56"]["lost"], t["by_recipient"]["57"]["lost"], t["by_group"]["pulse"]["lost"]), (2, 2, 3))
        self.assertEqual(sum(v["pairs"] for v in t["by_donor"].values()), 60)

    def test_cross_tab_and_order_of_cells(self):
        x = run(when(lambda s, d: (s, d) in SIX[:2]))["sides"]["Y"]["cross_tab"]      # OO OD DD DO
        self.assertEqual({k: v["count"] for k, v in x.items()}, {"PFFP": 2, "PPFP": 4, "PPPP": 41, "PPFF": 5, "FPFF": 8})
        self.assertEqual(x["PFFP"]["pairs"], [[51, 53], [52, 55]])

    def test_robust_any_unanimous(self):
        # 57 keeps 2 donors, 58 keeps 3, the ineligible 53 gains all four, 55 gains none
        s = run(when(lambda s, d: (s, d) in [(57, 56), (57, 58), (58, 56)] or s == 55))
        r = s["sides"]["Y"]["recipients"]
        self.assertEqual((r["robust"]["lost"], r["robust"]["gained"], r["unanimous"]["lost"]), ([57], [53], [57, 58]))
        self.assertEqual((r["any"]["OD"]["count"], r["robust"]["OD"]["count"], r["unanimous"]["OD"]["count"]), (14, 13, 12))
        self.assertEqual(r["passes_per_recipient"]["57"], {"OO": 4, "OD": 2, "DD": 3, "DO": 4})
        self.assertTrue(s["robust_panel_secondary"]["pass"])
        few = run(when(lambda s, d: s in (51, 52, 53)))["robust_panel_secondary"]
        self.assertEqual((few["count"], few["pass"]), (12, False))       # 12 of 15, but 2 of 5 in reversal
        self.assertFalse(run(when(lambda s, d: s in (51, 52, 56, 61)))["robust_panel_secondary"]["pass"])


class FourCells(unittest.TestCase):
    def test_effects_and_interaction_signs(self):
        k = {"OO": {"H": .50}, "OD": {"H": .47}, "DO": {"H": .49}, "DD": {"H": .48}}
        s = run(lambda *_: k["OD"], **{c: (lambda s, x, d, c=c: k[c]) for c in ("OO", "DD", "DO")}, packing=.25)
        e = s["sides"]["Y"]["per_pair"]["57<-56"]["effects"]
        for part, share in (("fraction", 1), ("packing", .25), ("overlap", .75)):
            for n in ("H", "H_minus_shift_average", "H_minus_M"):
                self.assertAlmostEqual(e[part][n]["D_own"], .03 * share, 12)
                self.assertAlmostEqual(e[part][n]["D_donor"], .01 * share, 12)
                self.assertAlmostEqual(e[part][n]["interaction"], .02 * share, 12)
        self.assertAlmostEqual(e["fraction"]["H_minus_T"]["D_own"], .03, 12)
        self.assertAlmostEqual(e["fraction"]["J"]["interaction"], .02, 12)
        self.assertEqual(e["fraction"]["M"], {"D_own": 0, "D_donor": 0, "interaction": 0})
        self.assertLessEqual({"H", "M", "H_minus_shift_average", "H_minus_M", "H_minus_B", "H_minus_T", "shift_average_minus_M", "J"},
                             set(e["fraction"]))

    def test_same_direction_but_only_one_profile_crosses(self):
        # J rises by the same amount under both profiles; only the donor profile starts below the floor
        k = {"OO": {"H": .60}, "OD": {"H": .58}, "DO": {"H": .46}, "DD": {"H": .44}}
        s = run(lambda *_: k["OD"], true=(.4, .3), **{c: (lambda s, x, d, c=c: k[c]) for c in ("OO", "DD", "DO")})
        y = s["sides"]["Y"]
        p = y["per_pair"]["57<-56"]
        self.assertEqual((p["pattern"], p["flip"]), ("PPFP", {"own_profile": 0, "donor_profile": 1}))
        c = y["concordance"]["targets"]["fraction"]["J"]
        self.assertEqual((c["pairs"], c["both_up"], c["both_down"], c["opposite"], c["unresolved"]), (6, 6, 0, 0, 0))
        f = y["flips"]["targets"]
        self.assertEqual((f["donor_profile_only"], f["own_profile_only"], f["both"], f["neither"]), (6, 0, 0, 0))
        self.assertEqual(f["J_moves_alike_but_flips_differ"], [list(q) for q in SIX])
        self.assertEqual(c["interaction"], {"up": 0, "down": 0, "unresolved": 6})    # equal steps, different flips

    def test_opposite_and_unresolved_changes(self):
        def make(c):
            def go(s, x, d):
                up = {"OO": .5, "OD": .5, "DO": .5, "DD": .5 - 5e-13}[c] if s == 57 else {"OO": .5, "OD": .52, "DO": .5, "DD": .48}[c]
                return {"H": up}
            return go
        c = run(make("OD"), **{k: make(k) for k in ("OO", "DD", "DO")})["sides"]["Y"]["concordance"]["targets"]["fraction"]["H"]
        self.assertEqual((c["both_up"], c["opposite"], c["unresolved"]), (0, 5, 1))
        self.assertEqual((c["D_own"], c["D_donor"]), ({"up": 0, "down": 5, "unresolved": 1}, {"up": 5, "down": 0, "unresolved": 1}))
        self.assertAlmostEqual(c["median_interaction"], -.04, 12)

    def test_same_and_different_failure_reasons(self):
        reason = {(51, 53): {"mean": .5}, (52, 55): {"H": .4999}, (54, 55): {"H": .4999, "mean": .5}}

        def new(s, x, d):
            return reason.get((s, d), {})
        dd = lambda s, x, d: {"mean": .5} if (s, d) in SIX else recorded("DD")(s, x, d)  # noqa: E731
        t = {tuple(q["pair"]): q for q in run(new, DD=dd)["primary"]["targets"]}
        self.assertEqual([t[k]["failure_compared_with_DD"] for k in SIX], ["same", "different", "overlapping", *["OD passes"] * 3])
        self.assertEqual((t[51, 53]["failed"]["OD"], t[52, 55]["failed"]["OD"]), (["beats_mean"], ["not_below_true"]))
        self.assertEqual(t[51, 53]["passes"], {"OO": True, "OD": False, "DD": False, "DO": True})
        self.assertEqual(set(t[51, 53]["changes"]), {"J", "H_minus_M", "H_minus_shift_average"})

    def test_parts_against_each_reference_can_differ(self):
        c = cells(lambda *_: {"H": .5}, OO=lambda *_: {"H": .55}, DD=lambda *_: {"H": .4}, DO=lambda *_: {"H": .6})
        for x in "XY":
            c["TRUE", 57, x, None, "H"] = {"fraction": .45, "packing": .30, "overlap": .15}
        p = check.score(c)["sides"]["Y"]["per_pair"]["57<-56"]["OD_H_minus"]
        self.assertEqual(set(p), {"shift_average", "mean", "true", "own_values", "DD_H", "DO_H"})
        self.assertAlmostEqual(p["true"]["packing"], -.05, 12)
        self.assertAlmostEqual(p["true"]["overlap"], .10, 12)
        self.assertAlmostEqual(p["own_values"]["packing"], -.025, 12)
        self.assertAlmostEqual(p["DD_H"]["packing"], .05, 12)
        self.assertAlmostEqual(p["DO_H"]["overlap"], -.05, 12)
        for q in p.values():
            self.assertAlmostEqual(q["packing"] + q["overlap"], q["fraction"], 12)

    def test_donor_means_then_medians(self):
        s = run(lambda s, x, d: {"H": .5 + .01 * syn.MATES[s].index(d) + .1 * (s == 61)}, **{k: lambda *_: {} for k in ("OO", "DD", "DO")})
        y = s["sides"]["Y"]
        self.assertAlmostEqual(y["donor_mean"]["per_recipient"]["57"]["contrasts"]["H_minus_T"], .015, 12)
        v = y["donor_mean"]["summary"]["contrasts"]["H_minus_T"]
        self.assertAlmostEqual(v["median"], .015, 12)
        self.assertAlmostEqual(v["max"], .115, 12)
        self.assertAlmostEqual(v["group_range"]["density"][1], .115, 12)
        e = y["donor_mean"]["summary"]["effects"]["fraction"]["H"]
        self.assertAlmostEqual(e["D_own"]["median"], -.015, 12)
        self.assertAlmostEqual(e["interaction"]["median"], -.015, 12)

    def test_forecast_rule(self):
        def go(sign, off=0.0, few=0):
            c = cells()
            for (name, s, x, d, m), v in c.items():
                if name == "OD" and m == "H":
                    v["pred"] = .04 + sign * .06 + off if s >= 51 + few else .04 - .001
            return check.score(c)["forecast"]["Y"]
        self.assertTrue(go(1)["pass"])
        self.assertFalse(go(-1)["pass"])
        self.assertFalse(go(1, off=.07)["pass"])          # right signs, larger error than zero
        self.assertEqual((go(1, few=4)["signs_correct"], go(1, few=4)["pass"], go(1, few=3)["pass"]), (11, False, True))


if __name__ == "__main__":
    unittest.main()
