"""Boundary tests for the independent checker (stdlib unittest only).

All outcome-like numbers below are SYNTHETIC test fixtures built in temp dirs;
they are not forecasts and not engine outcomes.

    taskset -c 0 timeout 60s python3 -B -m unittest \
        study/threshold_flow/independent/test_check.py -v
"""
import copy
import json
import os
import random
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import check as C  # noqa: E402

SEL, LOG, PUB = C.select()


def docs(g=0.25, err=0.0, y_off=0.0):
    """Synthetic rows: X_on = X_off = 0, Y_off = y_off, Y_on = g + y_off, so
    g_obs = g, D_on = g + y_off, forecast = g - err."""
    pr, rw = [], []
    for s in SEL:
        f = g - err
        pr.append({"q": s["q"], "p": s["p"], "X_tile": copy.deepcopy(s["X_tile"]),
                   "Y_tile": copy.deepcopy(s["Y_tile"]), "Rhat_X": 0.0, "Rhat_Y": f,
                   "predicted": f})
        rw.append({"q": s["q"], "p": s["p"], "X_on": 0.0, "X_off": 0.0,
                   "Y_on": g + y_off, "Y_off": y_off})
    return {"rows": pr}, {"rows": rw}


class Selection(unittest.TestCase):
    def test_rng_replay_and_order(self):
        rng = random.Random(20261220)
        for t, q, p, why in LOG:
            self.assertEqual((rng.randrange(256), rng.randrange(65536)), (q, p))
        self.assertEqual([(r["q"], r["p"]) for r in SEL],
                         [(q, p) for _, q, p, w in LOG if w == "accepted"])
        self.assertEqual(len(SEL), 12)
        self.assertTrue(all(w == "skip_q19" for _, q, _, w in LOG if q == 19))
        self.assertNotIn(19, [r["q"] for r in SEL])

    def test_freshness(self):
        keys = {int(r[k], 16) for r in SEL for k in ("canon_X", "canon_Y")}
        self.assertEqual(len(keys), 24)
        self.assertFalse(keys & set(PUB.values()))
        self.assertEqual(len(PUB), 14)

    def test_canon_invariance(self):
        t = SEL[3]["Y_tile"]
        k = C.canon(t)
        for g in C.d4(t):
            self.assertEqual(C.canon(C.roll(g, 5, 2)), k)
        self.assertEqual(C.canon([[1 - v for v in r] for r in t]), k)
        b = copy.deepcopy(t); b[0][0] ^= 1
        self.assertNotEqual(C.canon(b), k)

    def test_symmetry_predicates(self):
        sym = C.p_grid(0)                    # all +1: fully symmetric
        self.assertFalse(C.p_nonsymmetric(sym))
        self.assertFalse(C.q_nonsymmetric(C.q_grid(0)))
        for r in SEL:
            self.assertTrue(C.p_nonsymmetric(r["P"]) and C.q_nonsymmetric(r["Q"]))

    def test_repeated_sites_mask_vs_loop(self):
        t = SEL[-1]["X_tile"]
        for d, e in [((0, 0), (0, 0)), ((0, 0), (9, 9)), ((9, 9), (9, 9)), ((4, 1), (0, 0))]:
            self.assertEqual(C.triple_hist_mask(t, d, e), C.triple_hist_direct(t, d, e))

    def test_committed_evidence_matches(self):
        rec = C.geometry_record()
        self.assertTrue(all(rec["gates"].values()), rec["gates"])
        self.assertEqual(C.strip(json.loads(C.EVIDENCE.read_text())), C.strip(rec))


class Scoring(unittest.TestCase):
    def test_strict_margin_boundary(self):
        p, r = docs(g=0.25, err=0.125)             # MAE_f 0.125, both baselines 0.25
        self.assertFalse(C.score(p, r, SEL, margin=0.125)[
            "predictive_success_conditional_on_external_controls"])   # equal, not >
        p, r = docs(g=0.25, err=0.0625)
        res = C.score(p, r, SEL, margin=0.125)
        self.assertTrue(res["predictive_success_conditional_on_external_controls"])
        self.assertEqual(res["mae"], {"forecast": 0.0625, "zero": 0.25, "equal_on": 0.25})

    def test_noise_multiplier_and_floor(self):
        p, r = docs(g=0.25, err=0.125)
        self.assertEqual(C.score(p, r, SEL, noise=0.25 / 40)["threshold"], 0.125)
        self.assertEqual(C.score(p, r, SEL, margin=0.0)["threshold"], 1e-12)
        p, r = docs(g=0.25, err=0.25 - 1e-13)      # beats by 1e-13 < floor
        self.assertFalse(C.score(p, r, SEL, margin=0.0)["beats_zero"])

    def test_equal_on_coupling(self):
        # on-arms identical (D_on = 0): the equal-on baseline is exact by algebra,
        # so even a perfect forecast cannot beat it -> no success.
        p, r = docs(g=0.25, err=0.0, y_off=-0.25)
        res = C.score(p, r, SEL, margin=0.0)
        self.assertEqual(res["mae"]["equal_on"], 0.0)
        self.assertTrue(res["beats_zero"])
        self.assertFalse(res["predictive_success_conditional_on_external_controls"])
        self.assertEqual(res["equal_on_error_identity_max_dev"], 0.0)

    def test_signs_and_reversals(self):
        p, r = docs(g=0.25, err=0.5)               # forecast -0.25 vs g +0.25
        res = C.score(p, r, SEL, margin=0.0)
        self.assertEqual((res["sign_agree"], res["sign_reversals"]), (0, 12))
        p, r = docs(g=0.25, err=0.25)              # forecast exactly 0
        self.assertEqual(C.score(p, r, SEL, margin=0.0)["zero_signs"], 12)

    def test_rejections(self):
        base_p, base_r = docs()
        bad = []
        p = copy.deepcopy(base_p); p["rows"][0], p["rows"][1] = p["rows"][1], p["rows"][0]
        bad.append((p, base_r))
        p = copy.deepcopy(base_p); p["rows"][4]["Y_tile"][7][3] ^= 1; bad.append((p, base_r))
        p = copy.deepcopy(base_p); p["rows"][2]["X_tile"][0][0] = True; bad.append((p, base_r))
        p = copy.deepcopy(base_p); p["rows"][2]["X_tile"] = p["rows"][2]["X_tile"][:15]
        bad.append((p, base_r))
        p = copy.deepcopy(base_p); p["rows"][5]["predicted"] += 1e-6; bad.append((p, base_r))
        p = copy.deepcopy(base_p); p["rows"][5]["Rhat_X"] = float("nan"); bad.append((p, base_r))
        r = copy.deepcopy(base_r); r["rows"][9]["Y_on"] = "0.1"; bad.append((base_p, r))
        r = copy.deepcopy(base_r); r["rows"][9]["p"] += 1; bad.append((base_p, r))
        r = copy.deepcopy(base_r); r["rows"] = r["rows"][:11]; bad.append((base_p, r))
        bad.append(({"pred": base_p["rows"]}, base_r))
        for p, r in bad:
            with self.assertRaises(ValueError):
                C.score(p, r, SEL, margin=0.0)
        with self.assertRaises(ValueError):
            C.score(base_p, base_r, SEL, noise=0.1, margin=0.1)
        with self.assertRaises(ValueError):
            C.score(base_p, base_r, SEL)

    def test_cli_exit_codes(self):
        with tempfile.TemporaryDirectory() as d:
            def run(p, r, *extra):
                pp, rp = os.path.join(d, "p.json"), os.path.join(d, "r.json")
                Path(pp).write_text(json.dumps(p)); Path(rp).write_text(json.dumps(r))
                return subprocess.run([sys.executable, "-B", str(HERE / "check.py"), "score",
                                       "--predictions", pp, "--raw", rp, *extra],
                                      capture_output=True, text=True).returncode
            self.assertEqual(run(*docs(err=0.0625), "--margin", "0.125"), 0)
            self.assertEqual(run(*docs(err=0.125), "--margin", "0.125"), 1)
            p, r = docs(); p["rows"][0]["q"] += 1
            self.assertEqual(run(p, r, "--noise", "0"), 3)


if __name__ == "__main__":
    unittest.main()
