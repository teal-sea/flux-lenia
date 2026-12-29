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
_spec = importlib.util.spec_from_file_location("donor_mirror_score", HERE / "score.py")
S = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(S)
ARMS = ["H", "N", "E", "S", "W", "mean"]
# fraction offsets, in units of the floor 1e-6, that satisfy all three parts of the rule
GOOD = {"H": 60.0, "N": 10.0, "E": 12.0, "S": 8.0, "W": 6.0, "mean": 20.0}
ALL = tuple(range(51, 66))


def sha(*parts):
    return hashlib.sha256(repr(parts).encode()).hexdigest()


def others(s):
    first = 51 + 5 * ((s - 51) // 5)
    return [d for d in range(first, first + 5) if d != s]


def nums(u):
    pack, over = 0.005 + 0.75e-6 * u, 0.25e-6 * u
    return {"fraction": pack + over, "eaten": 200.0 * (pack + over), "food_total": 200.0,
            "packing": pack, "overlap": over}


def make(units=None, pred=None, old=None):
    """units(seed, side, donor, arm) and old(seed, side, prior arm) may replace an offset."""
    raw, frozen, foods, prior = [], [], [], []
    for s in ALL:
        for x in "XY":
            same = {"seed": s, "side": x, "state_sha256": sha("s", s, x), "food_sha256": sha("f", s, x)}
            for d, a in [(d, a) for d in others(s) for a in ARMS] + [(None, "blind")]:
                blind = a == "blind"
                v = units(s, x, d, a) if units else None
                u = v if v is not None else 0.0 if blind else GOOD[a]
                row = dict(same, donor=d, arm=a, gain=0.0 if blind else 10.0,
                           donor_food_sha256=None if blind else sha("f", d, x),
                           cue_sha256=None if blind else sha("c", s, x, d, "H" if a == "mean" else a),
                           features_sha256=None if blind else sha("u", s, x, d, a),
                           displacement_sha256=sha("d", s, x, d, a))
                p = 0.0 if blind else 1e-6 * u if pred is None else pred(s, x, d, a)
                flat = a in ("mean", "blind")
                frozen.append(dict(row, pred=p, cue_body_correlation=None if flat else -0.5,
                                   cue_food_correlation=None if flat else 0.25))
                raw.append(dict(row, **nums(u), mass_drift=0.0, arrival_drift=0.0, min_density=0.0,
                                arrival_sha256=sha("a", s, x, d, a)))
            foods += [{"seed": s, "side": x, "donor": d, "donor_mean": 0.02, "recipient_mean": 0.018,
                       "sorted_gap": 0.002} for d in others(s)]
            for f in ("mirror", "hist"):
                for a in ARMS:
                    v = old(s, x, f"{f}_{a}") if old else None
                    prior.append(dict(same, arm=f"{f}_{a}", **nums(GOOD[a] if v is None else v)))
            prior += [dict(same, arm="real_H", **nums(55.0)), dict(same, arm="real_mean", **nums(30.0)),
                      dict(same, arm="blind", **nums(0.0), displacement_sha256=sha("d", s, x, None, "blind"),
                           arrival_sha256=sha("a", s, x, None, "blind"))]
    return raw, frozen, foods, prior


def run(units=None, gates=True, **k):
    return S.score(*make(units, **k), gates)


def spoil(side, seeds, n):
    """The first n donors of these recipients lose the aligned advantage."""
    return lambda s, x, d, a: -5.0 if x == side and s in seeds and a == "H" and d in others(s)[:n] else None


class Registry(unittest.TestCase):
    def test_roster_and_order(self):
        for s in ALL:
            self.assertEqual(list(S.donors_of(s)), others(s))
        self.assertEqual(len(S.KEYS), 750)
        self.assertEqual(S.KEYS[:7], [(51, "X", 52, a) for a in ARMS] + [(51, "X", 53, "H")])
        self.assertEqual(S.KEYS[24], (51, "X", None, "blind"))
        self.assertEqual(S.KEYS[25], (51, "Y", 52, "H"))


class Rule(unittest.TestCase):
    def test_all_pass_and_contrast_values(self):
        out = run()
        self.assertEqual((out["primary"]["verdict"], out["primary"]["count"]), ("supported", 15))
        q = next(r for r in out["pairs"] if (r["seed"], r["side"], r["donor"]) == (51, "Y", 53))
        want = {"A0_minus_average_shift": 51, "A0_minus_M": 40, "A0_minus_B": 60, "J": 40, "A0_minus_T": 5,
                "average_shift_minus_M": -11, "average_shift_minus_B": 9, "M_minus_B": 20,
                "A0_minus_best_shift": 48, "A0_minus_shift_north": 50, "A0_minus_shift_east": 48,
                "A0_minus_shift_south": 52, "A0_minus_shift_west": 54, "T_minus_R": 25, "T_minus_B": 55,
                "A0_minus_O": 0, "alignment_gain_minus_own": 0}
        for k, v in want.items():
            self.assertAlmostEqual(q["contrasts"][k], v * 1e-6, delta=1e-15, msg=k)
        self.assertAlmostEqual(q["packing"]["A0_minus_average_shift"], .75 * 51e-6, delta=1e-15)
        self.assertAlmostEqual(q["overlap"]["A0_minus_T"], .25 * 5e-6, delta=1e-15)

    def test_three_of_four_donors_needed(self):
        self.assertEqual(run(spoil("Y", ALL, 1))["primary"]["count"], 15)
        out = run(spoil("Y", ALL, 2))
        self.assertEqual((out["primary"]["count"], out["primary"]["verdict"]), (0, "not_supported"))
        self.assertEqual(out["rules"]["Y"]["any_donor"]["count"], 15)
        self.assertEqual(out["rules"]["Y"]["all_four"]["count"], 0)

    def test_parts_must_hold_for_the_same_donor(self):
        # every part alone holds for 3 donors, all together for only 2
        def units(s, x, d, a):
            i = None if d is None else others(s).index(d)
            if x == "Y" and i == 0 and a == "mean":
                return 59.5
            if x == "Y" and i == 1 and a in "NESW":
                return 30.0
        out = run(units)
        self.assertEqual(out["primary"]["count"], 0)
        self.assertEqual([out["rules"]["Y"][k]["count"] for k in S.PARTS], [15, 15, 15])

    def test_group_minimum_and_total(self):
        self.assertEqual(run(spoil("Y", (51, 56, 61), 2))["primary"]["verdict"], "supported")
        out = run(spoil("Y", (56, 57, 58), 2))
        self.assertEqual((out["primary"]["count"], out["primary"]["verdict"]), (12, "not_supported"))
        self.assertEqual(run(spoil("Y", (51, 52, 56, 61), 2))["primary"]["verdict"], "not_supported")

    def test_X_does_not_replace_Y(self):
        out = run(spoil("X", ALL, 4))
        self.assertEqual((out["primary"]["verdict"], out["rules"]["X"]["joint"]["count"]), ("supported", 0))

    def test_strict_and_inclusive_edges(self):
        p = S.P
        ok = {"J": 1.0, "A0_minus_T": -p, "average_shift_minus_M": p}
        self.assertTrue(S.parts(ok)["joint"])
        self.assertFalse(S.parts(dict(ok, J=p))["joint"])
        self.assertTrue(S.parts(dict(ok, J=math.nextafter(p, 1)))["joint"])
        self.assertFalse(S.parts(dict(ok, A0_minus_T=math.nextafter(-p, -1)))["joint"])
        self.assertFalse(S.parts(dict(ok, average_shift_minus_M=math.nextafter(p, 1)))["joint"])

    def test_failed_gate_is_invalid(self):
        out = run(gates=False)
        self.assertEqual((out["primary"]["verdict"], out["valid"]), ("invalid", False))


class Comparisons(unittest.TestCase):
    def test_transitions(self):
        old = lambda s, x, a: -5.0 if x == "Y" and ((a == "hist_H" and s in (53, 55)) or (
            a == "mirror_H" and s < 56)) else None
        t = run(spoil("Y", (51, 53, 60), 2), old=old)["transitions"]["Y"]
        self.assertEqual(t["own_values"], {"retained": [52, 54, 56, 57, 58, 59, 61, 62, 63, 64, 65],
                                           "gained": [55], "lost": [51, 60], "still_missed": [53]})
        self.assertEqual(t["fixed_values"]["gained"], [52, 54, 55])
        self.assertEqual(t["fixed_values"]["lost"], [60])

    def test_near_own_must_be_the_same_donors(self):
        def units(s, x, d, a):         # H 2 floors below own values for the last two donors
            if x == "Y" and a == "H" and d in others(s)[2:]:
                return 58.0
        out = run(units)["rules"]["Y"]
        self.assertEqual((out["joint"]["count"], out["joint_and_near_own"]["count"]), (15, 0))

    def test_donor_mean_not_a_pooled_decision(self):
        r = next(q for q in run(spoil("Y", ALL, 2))["recipients"] if (q["seed"], q["side"]) == (51, "Y"))
        self.assertAlmostEqual(r["donor_means"]["A0_minus_B"], 27.5e-6, delta=1e-15)
        self.assertEqual(r["passes"]["joint"], 2)
        self.assertFalse(r["robust"]["joint"])


class Forecast(unittest.TestCase):
    def test_exact_zero_wrong_and_large(self):
        self.assertTrue(run()["forecast"]["Y"]["pass"])
        for k, hits in ((0.0, 0), (-1.0, 0), (3.0, 15)):
            f = run(pred=lambda s, x, d, a: k * 1e-6 * GOOD[a])["forecast"]["Y"]
            self.assertEqual((f["pass"], f["sign_hits"]), (False, hits))


class Validation(unittest.TestCase):
    def test_rejections(self):
        z = sha("z")
        edit = lambda i, t=0, **kw: lambda *f: f[t][i].update(kw)
        both = lambda i, **kw: lambda *f: [f[t][i].update(kw) for t in (0, 1)]

        def swap(*f):
            for t in f[:2]:
                t[0], t[1] = dict(t[1], arm="H"), dict(t[0], arm="N")

        def wrong_donor(*f):
            for t in f[:2]:
                for i in range(6):
                    t[i]["donor_food_sha256"] = sha("f", 53, "X")

        cases = {"missing": lambda *f: f[0].pop(), "duplicate": lambda *f: f[0].append(dict(f[0][-1])),
                 "order": lambda *f: f[0].insert(0, f[0].pop(1)), "bool seed": edit(0, seed=True),
                 "donor label": edit(0, donor=53), "nan": edit(3, fraction=math.nan),
                 "above one": edit(3, fraction=1.5), "gain": edit(3, gain=0.0), "drift": edit(3, mass_drift=2e-12),
                 "arrival drift": edit(3, arrival_drift=2e-12), "negative": edit(3, min_density=-1e-9),
                 "split": edit(3, packing=.006), "cue": edit(3, cue_sha256=z), "motion": edit(3, displacement_sha256=z),
                 "features": edit(3, features_sha256=z), "recipient food": both(3, food_sha256=z),
                 "donor food": both(3, donor_food_sha256=z), "wrong donor's food": wrong_donor,
                 "state": both(3, state_sha256=z), "blind cue": both(24, cue_sha256=z),
                 "blind motion": both(24, displacement_sha256=z), "blind arrival": edit(24, arrival_sha256=z),
                 "blind meal": edit(24, **nums(1e-3)), "mean from another map": both(5, cue_sha256=z),
                 "swapped pair, both files": swap, "pred": edit(3, 1, pred=None), "blind pred": edit(24, 1, pred=1e-9),
                 "foods": lambda *f: f[2].pop()}
        good = make()
        S.validate(*good)
        for name, act in cases.items():
            with self.subTest(name):
                bad = copy.deepcopy(good)
                act(*bad)
                with self.assertRaises(ValueError):
                    S.validate(*bad)

    def test_arrival_file_layout(self):
        with tempfile.TemporaryDirectory() as t:
            head = str({"descr": "<f8", "fortran_order": False, "shape": (25, 128, 128)}).encode()
            head += b" " * (-(len(head) + 11) % 64) + b"\n"
            p = Path(t) / "51X.npy"
            p.write_bytes(b"\x93NUMPY\x01\x00" + struct.pack("<H", len(head)) + head
                          + b"".join(struct.pack("<d", k) * 16384 for k in range(25)))
            self.assertEqual(S.arrival_digests(p), [hashlib.sha256(struct.pack("<d", k) * 16384).hexdigest()
                                                    for k in range(25)])
            p.write_bytes(p.read_bytes()[:-8])
            with self.assertRaises(ValueError):
                S.arrival_digests(p)


class Prior(unittest.TestCase):
    def test_known_decisions_rebuilt_from_pinned_raw(self):
        old = S.prior_decisions(S.load_prior())
        got = {f: [s for s in ALL if old[(s, "Y", f)]["joint"]] for f in ("hist", "mirror")}
        self.assertEqual(got["hist"], [51, 52, 54] + list(range(56, 66)))
        self.assertEqual(got["mirror"], list(range(56, 66)))


if __name__ == "__main__":
    unittest.main()
