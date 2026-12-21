"""Scorer and row-schema tests on synthetic numbers only (standard library)."""
import copy
import importlib.util
import math
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location("cue_score", HERE / "score.py")
S = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(S)


def make_rows(fn, pred=None):
    """Full registered table; fn(seed, side, source, food, cue) -> (packing, overlap)."""
    raw, frozen = [], []
    for seed in S.SEEDS:
        for side in "XY":
            for source, food, cue in S.cells():
                u, v = fn(seed, side, source, food, cue)
                ident = {"seed": seed, "side": side, "source": source, "food": food, "cue": cue,
                         "state_sha256": f"{seed * 2 + (side == 'Y'):064x}",
                         "food_sha256": f"{hash((source, food)) & 0xffff:064x}"}
                raw.append(dict(ident, fraction=u + v, packing=u, overlap=v, mass_drift=0.0,
                                food_total=100.0, eaten=100.0 * (u + v)))
                p = 0.0 if pred is None else pred(seed, side, source, food, cue)
                frozen.append(dict(ident, pred=p))
    return raw, frozen


def additive(seed, side, source, food, cue):
    """Cue effect only in packing, food effect only in overlap: no location benefit."""
    cu = {"H": 5e-5, "N": 1e-5, "E": 4e-5, "S": 2e-5, "W": 9e-5, "mean": 0.0, "blind": -3e-5}[cue]
    fo = {"H": 1e-4, "N": 3e-4, "E": 0.0, "S": 2e-4, "W": 1e-4}[food]
    return 0.005 + cu, fo


def matched(gain):
    def fn(seed, side, source, food, cue):
        u, v = additive(seed, side, source, food, cue)
        return u, v + (gain(seed, side, source) if food == cue else 0.0)
    return fn


class Registry(unittest.TestCase):
    def test_exact_cells(self):
        c = S.cells()
        self.assertEqual((len(c), len(set(c))), (55, 55))
        self.assertEqual(sum(x[0] == "home" for x in c), 7)
        for src in ("own", "foreign"):
            self.assertEqual(sum(x[0] == src for x in c), 24)
            self.assertNotIn("H", {x[1] for x in c if x[0] == src})
            self.assertNotIn("H", {x[2] for x in c if x[0] == src})
        self.assertEqual(len(make_rows(additive)[0]), 1650)


class Contrasts(unittest.TestCase):
    def test_additive_cue_and_food_effects_cancel_in_accuracy(self):
        raw, frozen = make_rows(additive)
        out = S.score(raw, frozen, True)
        for r in out["states"]:
            if r["source"] != "home":
                self.assertLess(abs(r["D"]), 1e-15)
                self.assertGreater(abs(r["T_minus_B"]), 1e-5)   # a sensing effect, not accuracy
                self.assertLess(abs(r["packing"]["D"]), 1e-15)
        self.assertEqual(out["primary"]["verdict"], "not_supported")

    def test_matching_interaction_recovered_exactly(self):
        raw, frozen = make_rows(matched(lambda *_: 7e-5))
        out = S.score(raw, frozen, True)
        for r in out["states"]:
            if r["source"] != "home":
                self.assertAlmostEqual(r["D"], 7e-5, delta=1e-15)
                self.assertAlmostEqual(r["overlap"]["D"], 7e-5, delta=1e-15)
                self.assertEqual(r["J"], min(r["D"], r["T_minus_M"], r["T_minus_B"]))
        self.assertEqual(out["primary"]["verdict"], "supported")

    def test_home_uses_one_true_and_four_wrong(self):
        raw, _ = make_rows(additive)
        r = S.state_contrasts([x for x in raw if x["seed"] == 51 and x["side"] == "X"], "home")
        self.assertAlmostEqual(r["D"], 5e-5 - (1 + 4 + 2 + 9) / 4 * 1e-5, delta=1e-15)
        self.assertAlmostEqual(r["T_minus_B"], 8e-5, delta=1e-15)

    def test_accuracy_without_beating_mean_is_not_useful(self):
        def fn(seed, side, source, food, cue):
            u, v = matched(lambda *_: 7e-5)(seed, side, source, food, cue)
            return u + (1e-3 if cue == "mean" else 0.0), v
        out = S.score(*make_rows(fn), True)
        self.assertEqual(out["primary"]["verdict"], "not_supported")
        self.assertTrue(out["rules"]["Y_foreign"]["D_above_p"]["pass"])

    def test_only_primary_group_counts(self):
        out = S.score(*make_rows(matched(lambda s, side, src: 7e-5 if side == "X" else 0.0)), True)
        self.assertEqual(out["primary"]["verdict"], "not_supported")
        self.assertTrue(out["rules"]["X_foreign"]["J_above_p"]["pass"])

    def test_opposite_direction_reported(self):
        out = S.score(*make_rows(matched(lambda *_: -7e-5)), True)
        self.assertTrue(out["rules"]["Y_foreign"]["D_below_minus_p"]["pass"])
        self.assertFalse(out["rules"]["Y_foreign"]["D_above_p"]["pass"])

    def test_history_and_donor_difference(self):
        g = {("X", "own"): 1e-5, ("X", "foreign"): 2e-5, ("Y", "own"): 5e-5, ("Y", "foreign"): 9e-5}
        out = S.score(*make_rows(matched(lambda s, side, src: g.get((side, src), 0.0))), True)
        h = out["history"]["rows"][0]
        self.assertAlmostEqual(h["Y_minus_X"]["own"], 4e-5, delta=1e-15)
        self.assertAlmostEqual(h["Y_minus_X"]["foreign"], 7e-5, delta=1e-15)
        self.assertAlmostEqual(h["within_donor"], ((5 - 2) + (9 - 1)) / 2 * 1e-5, delta=1e-15)


class Rule(unittest.TestCase):
    def vals(self, good):
        return {s: (2e-6 if s in good else 0.0) for s in S.SEEDS}

    def test_strict_threshold(self):
        at = {s: S.P for s in S.SEEDS}
        self.assertEqual(S.agreement(at, +1)["count"], 0)
        above = {s: math.nextafter(S.P, 1.0) for s in S.SEEDS}
        self.assertTrue(S.agreement(above, +1)["pass"])

    def test_total_and_every_group(self):
        s = list(S.SEEDS)
        self.assertTrue(S.agreement(self.vals(s[:4] + s[5:9] + s[10:14]), +1)["pass"])
        self.assertFalse(S.agreement(self.vals(s[:4] + s[5:9] + s[10:13]), +1)["pass"])  # 11
        self.assertFalse(S.agreement(self.vals(s[:10] + s[10:12]), +1)["pass"])   # 12, group 2/5

    def test_incomplete_never_passes(self):
        v = self.vals(S.SEEDS)
        del v[60]
        with self.assertRaises(ValueError):
            S.agreement(v, +1)


class Forecast(unittest.TestCase):
    def test_ties_are_kept_and_not_hits(self):
        obs = {s: 1e-5 for s in S.SEEDS}
        obs[51] = 0.0
        prd = {s: 9e-6 for s in S.SEEDS}
        f = S.forecast_test(obs, prd)
        self.assertEqual((f["denominator"], f["sign_hits"], f["resolved"]), (15, 14, 14))
        self.assertTrue(f["pass"])
        prd2 = {**prd, **{s: 1e-13 for s in (52, 53, 54)}}
        self.assertFalse(S.forecast_test(obs, prd2)["pass"])      # 11/15 resolved correct

    def test_equal_mae_is_not_success(self):
        obs = {s: 1e-5 for s in S.SEEDS}
        self.assertFalse(S.forecast_test(obs, {s: 2e-5 for s in S.SEEDS})["pass"])


class Validation(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw, cls.frozen = make_rows(additive)

    def bad(self, mutate, which="raw"):
        raw, frozen = copy.deepcopy(self.raw), copy.deepcopy(self.frozen)
        mutate(raw if which == "raw" else frozen)
        with self.assertRaises(ValueError):
            S.validate(raw, frozen)

    def test_good(self):
        S.validate(self.raw, self.frozen)

    def test_rejections(self):
        cases = {
            "missing": lambda r: r.pop(),
            "duplicate": lambda r: r.append(dict(r[0])),
            "swapped duplicate": lambda r: r.__setitem__(1, dict(r[0])),
            "nan": lambda r: r[3].update(fraction=float("nan")),
            "inf": lambda r: r[3].update(overlap=float("inf")),
            "bool": lambda r: r[3].update(eaten=True),
            "string": lambda r: r[3].update(packing="0.1"),
            "field missing": lambda r: r[3].pop("mass_drift"),
            "unknown cue": lambda r: r[3].update(cue="Q"),
            "drift": lambda r: r[3].update(mass_drift=1e-12),
            "decomposition": lambda r: r[3].update(packing=r[3]["packing"] + 3e-12),
            "above one": lambda r: r[3].update(fraction=1.1, packing=1.1, overlap=0.0, eaten=110.0),
            "eaten": lambda r: r[3].update(eaten=r[3]["eaten"] + 1e-3),
            "zero food": lambda r: r[3].update(food_total=0.0),
            "food digest differs": lambda r: r[3].update(food_sha256="f" * 64),
            "state digest differs": lambda r: r[3].update(state_sha256="f" * 64),
            "malformed digest": lambda r: r[3].update(food_sha256="xyz"),
        }
        for name, m in cases.items():
            with self.subTest(name):
                self.bad(m)

    def test_frozen_rejections(self):
        self.bad(lambda r: r[3].update(pred=float("nan")), "frozen")
        self.bad(lambda r: r.pop(), "frozen")
        i = next(i for i, r in enumerate(self.frozen) if r["cue"] == "blind")
        self.bad(lambda r: r[i].update(pred=1e-9), "frozen")

    def test_failed_gate_is_invalid_not_negative(self):
        for g in (False,):
            out = S.score(self.raw, self.frozen, g)
            self.assertEqual(out["primary"]["verdict"], "invalid")
            self.assertFalse(out["forecast"]["primary"]["pass"])


if __name__ == "__main__":
    unittest.main()
