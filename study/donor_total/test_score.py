"""Scorer tests: made-up numbers, plus the pinned earlier records (standard library)."""
import copy
import importlib.util
import math
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


S = _load("donor_total_score", HERE / "score.py")
D = _load("donor_mirror_score_tests", HERE.parent / "donor_mirror/test_score.py")
ALL, others, sha = D.ALL, D.others, D.sha
SIX = {(51, 53), (52, 55), (54, 55), (57, 56), (58, 56), (60, 56)}
total = lambda s, x: 150.0 + 7.3 * (s - 50) + (1.7 if x == "Y" else 0)


def fail(chosen, side="Y"):
    """The aligned reading loses its advantage for these directed (recipient, donor) pairs."""
    return lambda s, x, d, a: -5.0 if x == side and a == "H" and (s, d) in chosen else None


def make(od=None, dd=fail(SIX), do=None, oo=None):
    """Unit functions of the four cells. od, dd, do: (seed, side, donor, arm); oo: (seed, side, prior arm)."""
    raw, frozen, foods, prior = D.make(od, old=oo)
    own = {(r["seed"], r["side"], r["arm"]): r for r in prior}
    for r in prior:                              # maps of the own-value arms
        if r["arm"].startswith("hist"):
            at = r["arm"].split("_")[1]
            r.update(cue_sha256=sha("own", r["seed"], r["side"], "H" if at == "mean" else at), gain=10.0)
    totals = lambda f: {"donor_total": total(f["donor"], f["side"]), "recipient_total": total(f["seed"], f["side"])}
    for f in foods:
        f.update(totals(f), own_gap=.001, scaled_total_error=0.0)
        f["scale"] = f["donor_total"] / f["recipient_total"]
    for t in (raw, frozen):
        for r in t:
            blind = r["arm"] == "blind"
            r["scale"] = None if blind else total(r["donor"], r["side"]) / total(r["seed"], r["side"])
            r["unscaled_cue_sha256"] = None if blind else own[(r["seed"], r["side"], f"hist_{r['arm']}")]["cue_sha256"]
    cells = []
    for unit in (dd, do):
        a, b, c, _ = D.make(unit, old=oo)
        for f in c:
            f.update(totals(f))
            f["scale"] = f["recipient_total"] / f["donor_total"]
        cells.append({"raw": a, "frozen": b, "foods": c})
    return [raw, frozen, foods, prior] + cells


def run(gates=True, **k):
    return S.score(*make(**k), gates)


def pair(out, s, d, x="Y"):
    return next(q for q in out["pairs"] if (q["seed"], q["side"], q["donor"]) == (s, x, d))


class Primary(unittest.TestCase):
    def test_all_six_and_nothing_else(self):
        p = run(od=fail(SIX))["primary"]
        self.assertEqual((p["verdict"], p["all_six_supported"], p["targets"]["count"], p["targets"]["of"]), ("all_six_recur", True, 6, 6))
        self.assertEqual((p["other_eligible"]["count"], p["other_eligible"]["of"]), (0, 54))     # no ineligible recipients here
        self.assertTrue(p["loss_set_equals_the_six"])

    def test_partial_none_and_invalid(self):
        for n, want in ((5, "partial_recurrence"), (1, "partial_recurrence"), (0, "no_recurrence")):
            lost = set(sorted(SIX)[:n]) | {(61, 62)}
            p = run(od=fail(lost))["primary"]
            self.assertEqual((p["verdict"], p["all_six_supported"], p["targets"]["count"], p["other_eligible"]["count"]), (want, False, n, 1))
        p = run(od=fail(SIX), gates=False)["primary"]
        self.assertEqual((p["verdict"], p["all_six_supported"]), ("invalid", False))

    def test_all_six_with_collateral_is_not_the_same_loss_set(self):
        p = run(od=fail(SIX | {(51, 52), (59, 56), (56, 57)}))["primary"]
        self.assertEqual((p["verdict"], p["loss_set_equals_the_six"], p["other_eligible"]["pairs"]),
                         ("all_six_recur", False, [[51, 52], [56, 57], [59, 56]]))
        self.assertEqual({k: p[k]["count"] for k in ("same_recipients_other_donors", "recipient_59_donor_56", "recipient_56", "target_reversal", "target_pulse")},
                         {"same_recipients_other_donors": 1, "recipient_59_donor_56": 1, "recipient_56": 1, "target_reversal": 3, "target_pulse": 3})
        self.assertEqual(p["same_recipients_other_donors"]["of"], 18)

    def test_partition_and_ineligible_gains(self):
        oo = lambda s, x, a: -5.0 if x == "Y" and a == "hist_H" and s in (53, 55) else None
        stuck = {(s, d) for s in (53, 55) for d in others(s)} | {(51, 54), (52, 53), (52, 54), (54, 53), (59, 56)}
        out = run(od=fail({(53, 51), (53, 52), (51, 54), (61, 62)}), dd=fail(SIX | stuck), do=fail(stuck), oo=oo)
        p = out["primary"]
        self.assertEqual({k: (p[k]["count"], p[k]["of"]) for k in ("other_eligible", "DD_and_DO_passed", "DD_and_DO_failed", "gained_ineligible")},
                         {"other_eligible": (2, 46), "DD_and_DO_passed": (1, 41), "DD_and_DO_failed": (1, 5), "gained_ineligible": (6, 8)})
        t = out["transitions"]["Y"]["all"]
        self.assertEqual(t, {"still_passing": 50, "lost": 2, "gained": 6, "still_failing": 2, "OO": 52, "OD": 56, "of": 60})

    def test_a_different_recovered_set_is_refused(self):
        for bad in (dict(dd=fail(SIX - {(51, 53)})), dict(dd=fail(SIX | {(61, 62)})), dict(do=fail({(57, 56)})),
                    dict(oo=lambda s, x, a: -5.0 if (s, x, a) == (57, "Y", "hist_H") else None)):
            with self.assertRaises(ValueError):
                run(**bad)

    def test_X_does_not_enter(self):
        out = run(od=fail(SIX, "X"))
        self.assertEqual((out["primary"]["verdict"], out["transitions"]["X"]["all"]["lost"]), ("no_recurrence", 6))

    def test_robustness_is_separate(self):
        out = run(od=fail({(s, d) for s in (51, 52, 53, 54) for d in others(s)[:2]} | SIX))
        self.assertEqual((out["primary"]["verdict"], out["secondary_robustness"]["pass"], out["secondary_robustness"]["count"]), ("all_six_recur", False, 11))


class Cells(unittest.TestCase):
    def test_effects_orientation_and_interaction(self):
        unit = lambda h, m: lambda s, x, d, a: {"H": h, "mean": m}.get(a) if (s, x, d) == (61, "Y", 62) else None
        oo = lambda s, x, a: {"hist_H": 60.0, "hist_mean": 20.0}.get(a)
        q = pair(run(od=unit(57.0, 21.0), dd=lambda *k: fail(SIX)(*k) or unit(58.0, 24.0)(*k), do=unit(63.0, 25.0), oo=oo), 61, 62)
        e = q["effects"]["fraction"]
        for k, own, donor in (("H", 3, 5), ("mean", -1, 1), ("average_shift", 0, 0), ("A0_minus_M", 4, 4), ("A0_minus_average_shift", 3, 5),
                              ("A0_minus_B", 3, 5), ("A0_minus_T", 3, 5), ("average_shift_minus_M", 1, -1), ("J", 4, 4)):
            for n, v in (("own", own), ("donor", donor), ("interaction", own - donor)):
                self.assertAlmostEqual(e[k][n], v * 1e-6, delta=1e-15, msg=(k, n))
        self.assertAlmostEqual(q["effects"]["packing"]["H"]["own"], .75 * 3e-6, delta=1e-15)
        self.assertAlmostEqual(q["effects"]["overlap"]["A0_minus_average_shift"]["interaction"], .25 * -2e-6, delta=1e-15)
        self.assertAlmostEqual(q["OD_H_against"]["packing"]["DO"], .75 * -6e-6, delta=1e-15)
        self.assertNotIn("J", q["effects"]["packing"])

    def test_level_of_the_average_shift(self):
        r = S.reading({"H": 9.0, "N": 1.0, "E": 2.0, "S": 3.0, "W": 6.0, "mean": 4.0, "blind": 0.0}, 8.0)
        self.assertEqual([r[k] for k in ("average_shift", "A0_minus_average_shift", "A0_minus_best_shift", "A0_minus_shift_west", "A0_minus_T")], [3.0, 6.0, 3.0, 3.0, 1.0])

    def test_effects_exact(self):
        v = {"OO": {"H": 7.0}, "OD": {"H": 4.0}, "DD": {"H": 1.0}, "DO": {"H": 6.0}}
        self.assertEqual(S.effects(v), {"H": {"own": 3.0, "donor": 5.0, "interaction": -2.0}})

    def test_signs_and_deadband(self):
        rows = [(1, 2), (1, -2), (-1, -3), (S.EPS, 1), (2 * S.EPS, 1), (0, 0)]
        c = S.concordance([{"own": a, "donor": b, "interaction": a - b} for a, b in rows], lambda q: q)
        self.assertEqual([c[k] for k in ("both_positive", "both_negative", "opposite", "unresolved", "of")], [2, 1, 1, 2, 6])
        self.assertEqual((c["own"]["min"], c["donor"]["max"]), (-1, 2))

    def test_same_or_different_failure(self):
        self.assertEqual([S.compare_reasons(*v) for v in ((["mean"], ["mean"]), (["mean", "real"], ["mean"]), (["real"], ["mean"]), ([], ["mean"]))],
                         ["same", "overlapping", "different", None])
        bad = lambda s, x, d, a: {"mean": 59.5}.get(a) if (s, x, d) == (51, "Y", 53) else None
        q = pair(run(od=bad), 51, 53)
        self.assertEqual((q["cells"]["OD"]["failed"], q["cells"]["DD"]["failed"], q["OD_failures_against_DD"]),
                         (["mean"], ["average shift", "mean", "blind", "real"], "overlapping"))

    def test_strict_and_inclusive_edges(self):
        up = lambda v: math.nextafter(v, math.inf)
        base = {"A0_minus_average_shift": 1.0, "A0_minus_M": 1.0, "A0_minus_B": 1.0, "A0_minus_T": -S.P, "average_shift_minus_M": S.P}
        ok = lambda **k: (lambda c: (S.DS.parts(dict(c, J=min(c[n] for n in ("A0_minus_average_shift", "A0_minus_M", "A0_minus_B"))))["joint"],
                                     S.SD.failure_reasons(c)))(dict(base, **k))
        self.assertEqual(ok(), (True, []))
        for k, v, why in (("A0_minus_M", S.P, "mean"), ("A0_minus_average_shift", S.P, "average shift"), ("A0_minus_B", S.P, "blind"),
                          ("A0_minus_T", math.nextafter(-S.P, -1), "real"), ("average_shift_minus_M", up(S.P), "shift over mean")):
            self.assertEqual(ok(**{k: v}), (False, [why]))
        self.assertEqual(ok(A0_minus_M=up(S.P)), (True, []))

    def test_donor_average_then_recipients(self):
        out = run(od=lambda s, x, d, a: 56.0 if (s, x, d, a) == (61, "Y", 62, "H") else None)
        r = next(r for r in out["recipients"] if (r["seed"], r["side"]) == (61, "Y"))
        self.assertAlmostEqual(r["effects"]["fraction"]["H"]["own"], 1e-6, delta=1e-15)
        self.assertEqual(r["passes"], {"OO": 4, "OD": 4, "DD": 4, "DO": 4})

    def test_forecast_rule(self):
        self.assertTrue(run()["secondary_forecast"]["pass"])
        flat = make()
        for r in flat[1]:
            r["pred"] = 0.0
        self.assertFalse(S.score(*flat, True)["secondary_forecast"]["pass"])


class Validation(unittest.TestCase):
    def test_rejections(self):
        both = lambda i, **kw: lambda f: [f[t][i].update(kw) for t in (0, 1)]
        food = lambda **kw: lambda f: f[2][0].update(kw)

        def everywhere(v):
            def act(f):
                for t in f[:2]:
                    for i in range(6):
                        t[i]["scale"] = v
                f[2][0]["scale"] = v
            return act

        def swap(f):
            for t in f[:2]:
                for i in range(6):
                    t[i], t[i + 6] = dict(t[i + 6], donor=52), dict(t[i], donor=53)

        good = make()
        d, r = good[2][0]["donor_total"], good[2][0]["recipient_total"]
        cases = {"inverse scale": everywhere(r / d), "one arm scale": both(3, scale=1.3), "missing scale": both(3, scale=None), "blind scale": both(24, scale=1.0),
                 "unscaled": everywhere(1.0), "one ulp": everywhere(math.nextafter(d / r, 9)), "donor total": food(donor_total=d + 1), "gap": food(own_gap=None),
                 "total error": food(scaled_total_error=2e-12), "own map": both(3, unscaled_cue_sha256=sha("z")), "swapped donors": swap,
                 "duplicate": lambda f: f[0].insert(1, dict(f[0][0])), "missing": lambda f: f[0].pop(7), "order": lambda f: f[0].insert(0, f[0].pop(1)),
                 "map left unscaled": lambda f: [f[t][3].update(cue_sha256=f[t][3]["unscaled_cue_sha256"]) for t in (0, 1)],
                 "denominator": lambda f: f[0][3].update(food_total=201.0, eaten=201.0 * f[0][3]["fraction"]),
                 "DD denominator": lambda f: f[4]["raw"][3].update(food_total=201.0), "DO blind": lambda f: f[5]["raw"][24].update(arrival_sha256=sha("z")),
                 "DO donor": lambda f: f[5]["raw"][3].update(donor_food_sha256=sha("z")), "DD missing": lambda f: f[4]["raw"].pop(),
                 "other food": lambda f: f[5]["foods"][0].update(sorted_gap=.5), "features": lambda f: f[0][2].update(features_sha256=sha("z"))}
        S.validate_total(*good)
        for name, act in cases.items():
            with self.subTest(name):
                bad = copy.deepcopy(good)
                act(bad)
                with self.assertRaises(ValueError):
                    S.validate_total(*bad)

    def test_rounded_reciprocal_is_not_the_scale(self):
        n = [(a, b) for a in range(101, 140) for b in range(101, 140) if a / b != 1 / (b / a)]
        self.assertGreater(len(n), 10)


class Pinned(unittest.TestCase):
    """The pinned earlier records with one of them standing in for the new cell. No new reading."""
    @classmethod
    def setUpClass(cls):
        cls.dd, cls.do = S.load_cells()
        cls.prior = S.load_prior()

    def stand_in(self, cell):
        own = {(r["seed"], r["side"], r["arm"]): r for r in self.prior}
        foods = [dict(f, scale=f["donor_total"] / f["recipient_total"], own_gap=0.0, scaled_total_error=0.0) for f in self.do["foods"]]
        scale = {(f["seed"], f["side"], f["donor"]): f["scale"] for f in foods}
        more = lambda r: dict(r, scale=None, unscaled_cue_sha256=None) if r["donor"] is None else dict(
            r, scale=scale[(r["seed"], r["side"], r["donor"])], unscaled_cue_sha256=own[(r["seed"], r["side"], f"hist_{r['arm']}")]["cue_sha256"])
        return [more(r) for r in cell["raw"]], [more(r) for r in cell["frozen"]], foods, self.prior

    def test_known_answers(self):
        for cell, six, rest in ((self.dd, 6, 5), (self.do, 0, 5)):
            out = S.score(*self.stand_in(cell), self.dd, self.do, True)
            self.assertTrue(all(v is True for v in out["reconciliation"].values()), out["reconciliation"])
            p = out["primary"]
            self.assertEqual([p[k]["count"] for k in ("targets", "other_eligible", "DD_and_DO_failed", "DD_and_DO_passed", "gained_ineligible")], [six, rest, rest, 0, 0])
            self.assertEqual([p[k]["of"] for k in ("other_eligible", "same_recipients_other_donors", "DD_and_DO_passed", "DD_and_DO_failed", "gained_ineligible")],
                             [46, 18, 41, 5, 8])
            self.assertIn("### The six fixed pairs", S.tables(out))
        self.assertTrue(all(q["effects"]["fraction"]["H"]["donor"] == q["OD_H_against"]["fraction"]["DD"] for q in out["pairs"]))

    def test_swapped_earlier_cells_are_refused(self):
        with self.assertRaises(ValueError):
            S.score(*self.stand_in(self.dd), self.do, self.dd, True)
        out = S.score(*self.stand_in(self.dd), self.dd, self.do, True)
        for q in out["pairs"]:
            q["cells"]["DD"], q["cells"]["DO"] = q["cells"]["DO"], q["cells"]["DD"]
        self.assertFalse(all(S.reconcile(out["pairs"]).values()))


class Tables(unittest.TestCase):
    def test_tables(self):
        text = S.tables(run(od=fail(SIX | {(61, 62)})))
        self.assertIn("| **The six fixed pairs** | 6 lost | 6 | 51<-53, 52<-55, 54<-55, 57<-56, 58<-56, 60<-56 |", text)
        self.assertIn("| Y, all | 60 | 60 | 53 | 53 | 7 | 0 | 0 |", text)
        self.assertEqual(text.count("| lost |"), 7)

    def test_aliases_are_recorded(self):
        f = make()
        for t in (0, 1):
            f[t][1]["features_sha256"] = f[t][0]["features_sha256"]
        a = S.score(*f, True)["aliases"]
        self.assertEqual((a["features_sha256"], a["cue_sha256"]), ([[51, "X", [[52, "H"], [52, "N"]]]], []))


if __name__ == "__main__":
    unittest.main()
