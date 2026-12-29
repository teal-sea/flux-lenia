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


S = _load("scaled_donor_score", HERE / "score.py")
D = _load("donor_mirror_score_tests", HERE.parent / "donor_mirror/test_score.py")
ALL, others, sha = D.ALL, D.others, D.sha


def make(new=None, old=None, prior=None, scale=1.25, **k):
    """new, old: unit functions (seed, side, donor, arm) of the scaled and unscaled readings."""
    raw, frozen, foods, prior_rows = D.make(new, old=prior, **k)
    raw0, frozen0, foods0, _ = D.make(old, old=prior)
    for t in (raw, frozen):
        for r in t:
            blind = r["arm"] == "blind"
            r["scale"], r["unscaled_cue_sha256"] = None if blind else scale, r["cue_sha256"]
            if not blind and scale != 1:
                r["cue_sha256"] = sha("scaled", r["cue_sha256"])
    for f in foods:
        f.update(scale=scale, donor_total=200.0, recipient_total=200.0 * scale, scaled_gap=.001, scaled_total_error=0.0)
    return raw, frozen, foods, prior_rows, {"raw": raw0, "frozen": frozen0, "foods": foods0}


def run(new=None, old=None, gates=True, **k):
    return S.score(*make(new, old, **k), gates)


def fail(side, chosen):
    """H loses its advantage for the directed (recipient, donor) pairs in chosen."""
    return lambda s, x, d, a: -5.0 if x == side and a == "H" and (s, d) in chosen else None


def ring(n):
    """n directed pairs, one donor per recipient first."""
    return {(s, others(s)[j]) for j in range(4) for s in ALL if ALL.index(s) + 15 * j < n}


class Pairing(unittest.TestCase):
    def test_four_transitions(self):
        self.assertEqual([S.transition(a, b) for a, b in ((1, 1), (1, 0), (0, 1), (0, 0))],
                         ["still_passing", "lost", "rescued", "still_failing"])

    def test_counts_by_everything(self):
        old, new = {(51, 52), (51, 53), (57, 56), (58, 56)}, {(51, 53), (57, 56), (61, 62)}
        out = run(fail("Y", new), fail("Y", old))["paired"]["Y"]
        want = {"still_passing": 55, "lost": 1, "rescued": 2, "still_failing": 2, "before": 56, "after": 57, "of": 60}
        self.assertEqual(out["all"], want)
        self.assertEqual({g: out["by_group"][g]["rescued"] for g in S.GROUPS}, {"reversal": 1, "pulse": 1, "density": 0})
        self.assertEqual(out["by_donor"]["56"]["still_failing"], 1)
        self.assertEqual(out["by_donor"]["56"]["rescued"], 1)
        self.assertEqual((out["by_recipient"]["51"]["before"], out["by_recipient"]["51"]["after"]), (2, 3))
        self.assertEqual(out["rescued_pairs"], [[51, 52], [58, 56]])
        self.assertEqual(out["lost_pairs"], [[61, 62]])
        self.assertEqual((out["subsets"]["donor_56_to_57_60"]["before"], out["subsets"]["donor_56_to_57_60"]["after"]), (2, 3))
        self.assertEqual(out["subsets"]["recipient_56"]["of"], 4)
        self.assertEqual((out["subsets"]["reversal_51_52_54"]["of"], out["subsets"]["reversal_53_55"]["of"]), (12, 8))

    def test_split_by_own_values(self):
        prior = lambda s, x, a: -5.0 if x == "Y" and a == "hist_H" and s in (53, 55) else None
        bad = {(53, d) for d in others(53)} | {(51, 52)}
        out = run(fail("Y", {(51, 52)}), fail("Y", bad), prior=prior)["paired"]["Y"]["subsets"]
        self.assertEqual((out["own_values_passed"]["of"], out["own_values_failed"]["of"]), (52, 8))
        self.assertEqual((out["own_values_passed"]["still_failing"], out["own_values_failed"]["rescued"]), (1, 4))

    def test_gross_and_net_edges(self):
        nineteen = ring(19)
        for left, extra, want in ((9, 0, (10, 10, True, True)), (10, 0, (9, 9, False, False)),
                                  (9, 1, (10, 9, True, False))):
            now = set(sorted(nineteen)[:left]) | set(sorted(ring(60) - nineteen)[:extra])
            a = run(fail("Y", now), fail("Y", nineteen))["paired"]["Y"]["answer"]
            self.assertEqual((a["rescued"], a["net"], a["gross_majority_rescue"], a["net_majority_improvement"]), want)

    def test_paired_gain_does_not_replace_the_primary(self):
        # 2 of 4 donors fail everywhere before; after, only the pulse recipients still have 2 failures
        two = {(s, d) for s in ALL for d in others(s)[:2]}
        out = run(fail("Y", {p for p in two if 56 <= p[0] <= 60}), fail("Y", two))
        self.assertTrue(out["paired"]["Y"]["answer"]["net_majority_improvement"])
        self.assertEqual((out["primary"]["verdict"], out["primary"]["count"]), ("not_supported", 10))
        self.assertEqual(out["recipient_transitions"]["Y"]["unscaled"]["gained"], [51, 52, 53, 54, 55, 61, 62, 63, 64, 65])

    def test_recipient_thresholds_before_and_after(self):
        out = run(fail("Y", {(51, 52)}), fail("Y", {(51, d) for d in others(51)}))
        r = next(q for q in out["recipients"] if (q["seed"], q["side"]) == (51, "Y"))
        self.assertEqual((r["unscaled_passes"], r["passes"]["joint"]), (0, 3))
        c = out["recipient_counts"]["Y"]
        self.assertEqual((c["unscaled"]["any"]["count"], c["scaled"]["any"]["count"]), (14, 15))
        self.assertEqual((c["unscaled"]["robust"]["count"], c["scaled"]["robust"]["count"]), (14, 15))
        self.assertEqual((c["unscaled"]["unanimous"]["count"], c["scaled"]["unanimous"]["count"]), (14, 14))

    def test_continuous_changes(self):
        new = lambda s, x, d, a: {"H": 63.0, "mean": 21.0, "W": 2.0}.get(a) if (s, x, d) == (52, "Y", 55) else None
        out = run(new)
        q = next(r for r in out["pairs"] if (r["seed"], r["side"], r["donor"]) == (52, "Y", 55))
        want = {"H": 3, "mean": 1, "average_shift": -1, "W": -4, "N": 0, "blind": 0, "A0_minus_M": 2, "A0_minus_T": 3,
                "A0_minus_O": 3, "A0_minus_average_shift": 4, "average_shift_minus_M": -2, "A0_minus_shift_west": 7,
                "A0_minus_best_shift": 3, "A0_minus_B": 3, "J": 2}
        for k, v in want.items():
            self.assertAlmostEqual(q["change"][k], v * 1e-6, delta=1e-15, msg=k)
        self.assertAlmostEqual(q["packing"]["A0_minus_unscaled"], .75 * 3e-6, delta=1e-15)
        self.assertAlmostEqual(q["overlap"]["A0_minus_unscaled"], .25 * 3e-6, delta=1e-15)
        r = next(r for r in out["recipients"] if (r["seed"], r["side"]) == (52, "Y"))
        self.assertAlmostEqual(r["change"]["H"], .75e-6, delta=1e-15)

    def test_failure_reasons(self):
        c = {"A0_minus_average_shift": 1.0, "A0_minus_M": S.P, "A0_minus_B": 1.0, "A0_minus_T": -2 * S.P,
             "average_shift_minus_M": 0.0}
        self.assertEqual(S.failure_reasons(c), ["mean", "real"])
        self.assertEqual(S.failure_reasons(dict(c, A0_minus_M=1.0, A0_minus_T=-S.P, average_shift_minus_M=S.P)), [])
        self.assertEqual(S.failure_reasons(dict(c, A0_minus_M=1.0, A0_minus_T=0.0, A0_minus_B=0.0, A0_minus_average_shift=0.0,
                                                average_shift_minus_M=math.nextafter(S.P, 1))), ["average shift", "blind", "shift over mean"])

    def test_X_separate_and_invalid_gate(self):
        out = run(fail("X", ring(60)), fail("X", ring(19)))
        self.assertEqual((out["paired"]["X"]["all"]["lost"], out["paired"]["Y"]["all"]["still_passing"]), (41, 60))
        self.assertEqual(out["primary"]["verdict"], "supported")
        self.assertEqual(run(gates=False)["primary"]["verdict"], "invalid")


class Validation(unittest.TestCase):
    def test_rejections(self):
        edit = lambda i, t=0, **kw: lambda *f: f[t][i].update(kw)
        both = lambda i, **kw: lambda *f: [f[t][i].update(kw) for t in (0, 1)]
        food = lambda **kw: lambda *f: f[2][0].update(kw)

        def everywhere(v):
            def act(*f):
                for t in f[:2]:
                    for i in range(6):
                        t[i]["scale"] = v
            return act

        def inverse(*f):
            everywhere(.8)(*f)
            f[2][0].update(scale=.8)

        def swap(*f):              # two donors exchange labels in both new files
            for t in f[:2]:
                for i in range(6):
                    t[i], t[i + 6] = dict(t[i + 6], donor=52), dict(t[i], donor=53)
        cases = {"raw scale": edit(3, scale=1.3), "one arm": both(3, scale=1.3), "missing": both(3, scale=None),
                 "bool": everywhere(True), "not the table's": everywhere(1.3), "inverse": inverse, "negative": food(scale=-1.25),
                 "total": food(donor_total=201.0), "total error": food(scaled_total_error=2e-12), "gap": food(sorted_gap=.003),
                 "no scaled gap": food(scaled_gap=None), "blind scale": both(24, scale=1.0),
                 "unscaled map": both(3, unscaled_cue_sha256=sha("z")), "swapped donors": swap,
                 "map left unscaled": lambda *f: [f[t][3].update(cue_sha256=f[4]["raw"][3]["cue_sha256"]) for t in (0, 1)],
                 "unscaled blind": lambda *f: f[4]["raw"][24].update(arrival_sha256=sha("z")),
                 "unscaled donor": lambda *f: f[4]["raw"][3].update(donor_food_sha256=sha("z")),
                 "unscaled missing": lambda *f: f[4]["raw"].pop()}
        good = make()
        S.validate_scaled(*good)
        S.validate_scaled(*make(scale=1.0))
        for name, act in cases.items():
            with self.subTest(name):
                bad = copy.deepcopy(good)
                act(*bad)
                with self.assertRaises(ValueError):
                    S.validate_scaled(*bad)


class Tables(unittest.TestCase):
    def test_every_pair_is_listed_once_per_state(self):
        text = S.tables(run(fail("Y", {(61, 62)}), fail("Y", {(51, 52)})))
        self.assertEqual(text.count("**rescued**"), 1)
        self.assertEqual(text.count("**lost**"), 1)
        self.assertEqual(text.count("still passing |"), 118)
        self.assertIn("| All | 60 | 59 | 59 | 58 | 1 | 1 | 0 |", text)


class Pinned(unittest.TestCase):
    def test_earlier_results_rebuilt_from_raw(self):
        old = S.load_unscaled()
        sc = S.DS.score(old["raw"], old["frozen"], old["foods"], S.load_prior(), True)
        r = S.reconcile(sc)
        self.assertTrue(r and all(v is True for v in r.values()), r)
        sc["pairs"] = copy.deepcopy(sc["pairs"])
        next(q for q in sc["pairs"] if q["side"] == "Y" and q["parts"]["joint"])["parts"]["joint"] = False
        self.assertFalse(all(S.reconcile(sc).values()))


if __name__ == "__main__":
    unittest.main()
