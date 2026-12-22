"""Scorer tests on made-up numbers only (standard library)."""
import copy
import hashlib
import importlib.util
import math
import struct
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location("body_mirror_score", HERE / "score.py")
S = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(S)
ORDER = ["mirror_H", "mirror_N", "mirror_E", "mirror_S", "mirror_W", "mirror_mean",
         "hist_H", "hist_N", "hist_E", "hist_S", "hist_W", "hist_mean",
         "direct_H", "direct_mean", "real_H", "real_mean", "blind"]
# fraction offsets, in units of the floor 1e-6, that satisfy all three parts of the rule
GOOD = {"H": 60.0, "N": 10.0, "E": 12.0, "S": 8.0, "W": 6.0, "mean": 20.0}
FIXED = {"direct_H": 5.0, "direct_mean": 21.0, "real_H": 55.0, "real_mean": 30.0, "blind": 0.0}


def sha(*parts):
    return hashlib.sha256(repr(parts).encode()).hexdigest()


def make(units=None, pred=None):
    """All 510 rows. units(seed, side, arm) may replace an offset, or return None to keep it."""
    raw, frozen = [], []
    for seed in range(51, 66):
        for side in "XY":
            for arm in ORDER:
                fam, _, pos = arm.partition("_")
                u = FIXED[arm] if arm in FIXED else GOOD[pos]
                v = units(seed, side, arm) if units else None
                u = u if v is None else v
                pack, over = 0.005 + 0.75e-6 * u, 0.25e-6 * u
                blind = arm == "blind"
                cue = "H" if pos == "mean" else pos
                ident = {"seed": seed, "side": side, "arm": arm, "gain": 0.0 if blind else 10.0,
                         "state_sha256": sha("s", seed, side), "food_sha256": sha("f", seed, side),
                         "cue_sha256": None if blind else sha("f", seed, side) if fam == "real"
                         else sha("c", seed, side, fam, cue),
                         "features_sha256": None if blind else sha("u", seed, side, arm),
                         "displacement_sha256": sha("d", seed, side, arm)}
                p = (1e-6 * u if pred is None else pred(seed, side, arm)) if not blind else 0.0
                spatial = not blind and pos != "mean"
                frozen.append(dict(ident, pred=p, cue_body_correlation=0.5 if spatial else None,
                                   cue_food_correlation=0.25 if spatial else None))
                raw.append(dict(ident, fraction=pack + over, eaten=200.0 * (pack + over),
                                food_total=200.0, mass_drift=0.0, arrival_drift=0.0,
                                min_density=0.0, packing=pack, overlap=over,
                                arrival_sha256=sha("a", seed, side, arm)))
    return raw, frozen


def only(side, arm, seeds, value):
    return lambda s, x, a: value if (x, a) == (side, arm) and s in seeds else None


class Registry(unittest.TestCase):
    def test_order(self):
        self.assertEqual(list(S.ARMS), ORDER)
        self.assertEqual(len(make()[0]), 510)


class Rule(unittest.TestCase):
    def verdict(self, units=None, gates=True):
        out = S.score(*make(units), gates)
        return out["primary"]["verdict"], out

    def test_all_three_parts_pass(self):
        v, out = self.verdict()
        self.assertEqual((v, out["primary"]["count"]), ("supported", 15))
        st = next(r for r in out["states"] if (r["seed"], r["side"], r["family"]) == (51, "Y", "mirror"))
        self.assertAlmostEqual(st["contrasts"]["A0_minus_W"], 51e-6, delta=1e-15)
        self.assertAlmostEqual(st["contrasts"]["J"], 40e-6, delta=1e-15)
        for d, v in {"N": 50e-6, "E": 48e-6, "S": 52e-6, "W": 54e-6}.items():
            self.assertAlmostEqual(st["contrasts"][f"A0_minus_shift_{d}"], v, delta=1e-15)
        self.assertAlmostEqual(st["packing"]["A0_minus_W"], 0.75 * 51e-6, delta=1e-15)
        self.assertAlmostEqual(st["overlap"]["A0_minus_W"], 0.25 * 51e-6, delta=1e-15)
        self.assertAlmostEqual(st["contrasts"]["A0_minus_best_shift"], 48e-6, delta=1e-15)
        self.assertAlmostEqual(st["contrasts"]["best_shift_minus_M"], -8e-6, delta=1e-15)
        self.assertAlmostEqual(st["contrasts"]["best_shift_minus_W"], 3e-6, delta=1e-15)
        self.assertAlmostEqual(st["contrasts"]["polarity_difference"], 56e-6, delta=1e-15)

    def test_each_part_can_fail_alone(self):
        every = range(51, 66)
        cases = {"J_above_p": only("Y", "mirror_mean", every, 59.5),
                 "no_worse_than_real": only("Y", "real_H", every, 61.5),
                 "shift_no_better_than_mean": lambda s, x, a: (
                     {"mirror_N": 30.0, "mirror_E": 30.0, "mirror_S": 30.0, "mirror_W": 30.0}.get(a)
                     if x == "Y" else None)}
        for part, units in cases.items():
            with self.subTest(part):
                v, out = self.verdict(units)
                self.assertEqual((v, out["primary"]["count"]), ("not_supported", 0))
                got = {k: out["primary"]["parts"][k]["count"] for k in cases}
                self.assertEqual(got, {k: 0 if k == part else 15 for k in cases})

    def test_parts_must_hold_in_the_same_seed(self):
        def units(s, x, a):
            if x == "Y" and a == "mirror_mean" and s in (51, 56, 61):
                return 59.5
            if x == "Y" and a == "real_H" and s in (52, 57):
                return 61.5
            return None
        v, out = self.verdict(units)
        self.assertEqual((v, out["primary"]["count"]), ("not_supported", 10))
        self.assertEqual(out["primary"]["parts"]["J_above_p"]["count"], 12)
        self.assertEqual(out["primary"]["parts"]["no_worse_than_real"]["count"], 13)

    def test_group_minimum(self):
        self.assertEqual(self.verdict(only("Y", "mirror_H", (56, 57), -5.0))[0], "supported")
        self.assertEqual(self.verdict(only("Y", "mirror_H", (56, 61, 51), -5.0))[0], "supported")
        v, out = self.verdict(only("Y", "mirror_H", (56, 57, 58), -5.0))
        self.assertEqual((v, out["primary"]["count"]), ("not_supported", 12))

    def test_x_or_hist_cannot_replace_the_primary(self):
        for side, arm in (("X", "mirror_H"), ("Y", "hist_H")):
            v, out = self.verdict(only(side, arm, range(51, 66), -5.0))
            self.assertEqual(v, "supported")
            self.assertEqual(out["rules"][f"{side}_{arm[:-2]}"]["joint"]["count"], 0)

    def test_boundaries_as_written(self):
        p = S.P
        self.assertFalse(S.parts({"J": p, "A0_minus_T": 0.0, "W_minus_M": 0.0})["J_above_p"])
        self.assertTrue(S.parts({"J": 1.0, "A0_minus_T": -p, "W_minus_M": p})["joint"])
        self.assertFalse(S.parts({"J": 1.0, "A0_minus_T": -1.01 * p, "W_minus_M": 0.0})["joint"])
        self.assertFalse(S.parts({"J": 1.0, "A0_minus_T": 0.0, "W_minus_M": 1.01 * p})["joint"])

    def test_subset_needs_real_map_to_help_too(self):
        out = self.verdict(only("Y", "real_H", (51, 52), 29.0))[1]
        self.assertEqual(out["primary"]["count"], 15)
        self.assertEqual(out["primary"]["subset_real_map_also_helps"]["count"], 13)

    def test_failed_gate_is_invalid_not_negative(self):
        v, out = self.verdict(gates=False)
        self.assertEqual((v, out["valid"]), ("invalid", False))
        self.assertFalse(out["forecast"]["primary"]["pass"])


class Forecast(unittest.TestCase):
    def test_exact_forecast_passes(self):
        f = S.score(*make(), True)["forecast"]["primary"]
        self.assertEqual((f["pass"], f["sign_hits"]), (True, 15))
        self.assertLess(f["MAE"], 1e-15)

    def test_zero_and_wrong_sign_fail(self):
        for scale in (0.0, -1.0):
            raw, frozen = make(pred=lambda s, x, a: scale * 1e-6 * (GOOD.get(a.split("_")[1], 0)))
            f = S.score(raw, frozen, True)["forecast"]["primary"]
            self.assertEqual((f["pass"], f["sign_hits"]), (False, 0))

    def test_right_signs_with_large_error_fail(self):
        raw, frozen = make(pred=lambda s, x, a: 3e-6 * GOOD.get(a.split("_")[1], 0))
        f = S.score(raw, frozen, True)["forecast"]["primary"]
        self.assertEqual((f["pass"], f["sign_hits"]), (False, 15))


class Validation(unittest.TestCase):
    def test_rejections(self):
        def edit(which, i, **kw):
            def f(raw, frozen):
                (raw if which == "raw" else frozen)[i].update(kw)
            return f
        def swap_labels(raw, frozen):
            raw[1]["arm"], raw[2]["arm"] = raw[2]["arm"], raw[1]["arm"]
        def swap_both(raw, frozen):
            for t in (raw, frozen):
                t[0], t[1] = dict(t[1], arm="mirror_H"), dict(t[0], arm="mirror_N")
        cases = {"missing": lambda r, f: r.pop(), "duplicate": lambda r, f: r.append(dict(r[-1])),
                 "order": lambda r, f: r.insert(0, r.pop(1)), "labels": swap_labels,
                 "bool seed": edit("raw", 0, seed=True), "nan": edit("raw", 3, fraction=math.nan),
                 "above one": edit("raw", 3, fraction=1.5), "gain": edit("raw", 3, gain=0.0),
                 "blind gain": edit("raw", 16, gain=10.0), "drift": edit("raw", 3, mass_drift=2e-12),
                 "arrival drift": edit("raw", 3, arrival_drift=2e-12),
                 "negative": edit("raw", 3, min_density=-1e-9),
                 "split": edit("raw", 3, packing=0.006), "cue": edit("raw", 3, cue_sha256=sha("z")),
                 "food": edit("raw", 3, food_sha256=sha("z")),
                 "features": edit("raw", 3, features_sha256=sha("z")),
                 "motion": edit("raw", 3, displacement_sha256=sha("z")),
                 "real cue is not the food": lambda r, f: [t[14].update(cue_sha256=sha("z")) for t in (r, f)],
                 "blind cue": edit("raw", 16, cue_sha256=sha("z")),
                 "arrival": edit("raw", 3, arrival_sha256="x"),
                 "denominator": edit("raw", 3, food_total=0.0),
                 "pred": edit("frozen", 3, pred=None), "blind pred": edit("frozen", 16, pred=1e-9),
                 "swapped mirror pair in both files": swap_both}
        good = make()
        S.validate(*good)
        for name, act in cases.items():
            with self.subTest(name):
                raw, frozen = copy.deepcopy(good)
                act(raw, frozen)
                with self.assertRaises(ValueError):
                    S.validate(raw, frozen)

    def test_arrival_files_are_checked_against_rows(self):
        with tempfile.TemporaryDirectory() as t:
            head = str({"descr": "<f8", "fortran_order": False, "shape": (17, 128, 128)}).encode()
            head += b" " * (-(len(head) + 11) % 64) + b"\n"
            body = b"".join(struct.pack("<d", k) * 16384 for k in range(17))
            p = Path(t) / "51X.npy"
            p.write_bytes(b"\x93NUMPY\x01\x00" + struct.pack("<H", len(head)) + head + body)
            want = [hashlib.sha256(struct.pack("<d", k) * 16384).hexdigest() for k in range(17)]
            self.assertEqual(S.arrival_digests(p), want)
            p.write_bytes(p.read_bytes()[:-8])
            with self.assertRaises(ValueError):
                S.arrival_digests(p)


if __name__ == "__main__":
    unittest.main()
