"""Synthetic, tamper and archive tests for the independent reached-flow checker.

Run from the repository root (pinned prefix, NumPy only):
  python -B study/reached_flow/independent/test_check.py
"""
from __future__ import annotations

import copy
import hashlib
import io
import json
import sys
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import check as C  # noqa: E402


def fake_cert():
    rng = np.random.default_rng(7)
    states = []
    for i, (seed, side, arm, grp) in enumerate(C.expected_order()):
        states.append({"seed": seed, "side": side, "arm": arm, "group": grp,
                       "file_sha256": hashlib.sha256(f"f{i}".encode()).hexdigest(),
                       "state_sha256": hashlib.sha256(f"s{i}".encode()).hexdigest(),
                       "food_total": float(200 + 100 * rng.random())})
    return {"all_gates": True, "states": states}


def make(cert, quality="good", noise=1e-9, seed=3):
    """Synthetic delivery. quality: 'good' threshold close to truth, 'bad' far."""
    rng = np.random.default_rng(seed)
    prows, rrows = [], []
    for c in cert["states"]:
        F = c["food_total"]
        off = 0.01 + 0.002 * rng.random()
        R = (rng.random() - 0.5) * 2e-3
        on = off + R
        thr = R + (1e-6 * rng.standard_normal() if quality == "good" else 5e-3 * rng.standard_normal())
        prows.append({"seed": c["seed"], "side": c["side"], "arm": c["arm"],
                      "file_sha256": c["file_sha256"], "state_sha256": c["state_sha256"],
                      "food_total": F, "threshold": thr, "food": 0.5 * R + 1e-4 * rng.random(),
                      "smooth": 0.3 * R + 2e-4 * rng.random()})
        rrows.append({"seed": c["seed"], "side": c["side"], "arm": c["arm"],
                      "state_sha256": c["state_sha256"], "food_total": F,
                      "eaten_on": on * F, "eaten_off": off * F,
                      "on": (on * F) / F, "off": (off * F) / F})
    pb = C.dumps({"rows": prows}).encode()
    raw = {"frozen_predictions_sha256": hashlib.sha256(pb).hexdigest(), "frozen_sha": "0" * 40,
           "gates": {"repeat_bit_identical": True, "shift_controls": True}, "noise": noise,
           "rows": rrows, "score": {}, "controls": {}}
    return pb, raw


def run(pb, raw, cert):
    r = C.check_delivery(pb, C.dumps(raw).encode(), cert, None)
    json.loads(C.dumps(r))   # every result must serialize deterministically
    return r


def rebind(pred, raw):
    pb = C.dumps(pred).encode()
    raw["frozen_predictions_sha256"] = hashlib.sha256(pb).hexdigest()
    return pb


class Synthetic(unittest.TestCase):
    def setUp(self):
        self.cert = fake_cert()

    def test_good_passes(self):
        pb, raw = make(self.cert)
        r = run(pb, raw, self.cert)
        self.assertTrue(r["integrity_ok"], r.get("failed_gates"))
        self.assertEqual(r["verdict"], "pass")
        self.assertEqual(r["frozen_commit_check"], "not_verified_no_repo")
        self.assertEqual(r["external_unverified_runner_gates"], ["repeat_bit_identical", "shift_controls"])
        self.assertEqual(r["science"]["sign"]["threshold"]["denominator"], 15)
        self.assertEqual(len(r["science"]["pairs"]), 15)
        self.assertEqual(r["science"]["loo_descriptive"]["n"], 15)

    def test_bad_fails_not_gate(self):
        pb, raw = make(self.cert, quality="bad")
        r = run(pb, raw, self.cert)
        self.assertTrue(r["integrity_ok"])
        self.assertEqual(r["verdict"], "fail")
        self.assertFalse(r["added_value"])

    def test_tie_at_margin_is_not_a_win(self):
        # Huge noise makes M exceed every MAE difference: strict > M must fail.
        pb, raw = make(self.cert, noise=1.0)
        r = run(pb, raw, self.cert)
        self.assertEqual(r["science"]["margin_M"], 20.0)
        self.assertEqual(r["verdict"], "fail")

    def test_exact_equal_mae_tie(self):
        pb, raw = make(self.cert, noise=0.0)
        pred = json.loads(pb)
        for p, w in zip(pred["rows"], raw["rows"]):
            p["threshold"] = 0.0 if p["side"] == "X" else 0.0  # predicts zero, ties zero baseline
        pred["rows"][0]["threshold"] = 1e-30   # keep it non constant
        pb = rebind(pred, raw)
        r = run(pb, raw, self.cert)
        self.assertNotEqual(r["verdict"], "pass")

    def test_swapped_histories_fail(self):
        pb, raw = make(self.cert)
        pred = json.loads(pb)
        pred["rows"][0], pred["rows"][1] = pred["rows"][1], pred["rows"][0]
        pb = rebind(pred, raw)
        r = run(pb, raw, self.cert)
        self.assertEqual(r["verdict"], "gate_failure")
        self.assertIn("pred_order", r["failed_gates"])

    def test_swapped_state_digest_with_labels_kept(self):
        pb, raw = make(self.cert)
        a, b = raw["rows"][0], raw["rows"][1]
        a["state_sha256"], b["state_sha256"] = b["state_sha256"], a["state_sha256"]
        r = run(pb, raw, self.cert)
        self.assertIn("raw_identity_vs_archive", r["failed_gates"])

    def test_digest_binding_tamper(self):
        pb, raw = make(self.cert)
        pred = json.loads(pb)
        pred["rows"][4]["threshold"] += 1e-9
        r = run(C.dumps(pred).encode(), raw, self.cert)
        self.assertIn("frozen_digest_binding", r["failed_gates"])

    def test_archive_identity_tamper(self):
        pb, raw = make(self.cert)
        pred = json.loads(pb)
        pred["rows"][7]["file_sha256"] = "f" * 64
        pb = rebind(pred, raw)
        self.assertIn("pred_identity_vs_archive", run(pb, raw, self.cert)["failed_gates"])

    def test_coupled_baseline(self):
        pb, raw = make(self.cert)
        x, y = raw["rows"][2], raw["rows"][3]
        y["eaten_off"] = x["eaten_off"]
        y["food_total"] = x["food_total"]
        r = run(pb, raw, self.cert)
        self.assertIn("no_coupled_controls_within_pair", r["failed_gates"])

    def test_on_equals_off(self):
        pb, raw = make(self.cert)
        w = raw["rows"][5]
        w["eaten_on"], w["on"] = w["eaten_off"], w["off"]
        self.assertIn("on_differs_from_off_every_state", run(pb, raw, self.cert)["failed_gates"])

    def test_nonfinite(self):
        pb, raw = make(self.cert)
        raw["rows"][9]["on"] = float("nan")
        txt = json.dumps(raw).encode()
        r = C.check_delivery(pb, txt, self.cert, None)
        self.assertEqual(r["verdict"], "gate_failure")
        self.assertFalse(r["gates"]["raw_finite"])

    def test_on_not_from_eaten(self):
        pb, raw = make(self.cert)
        raw["rows"][11]["on"] += 1e-6
        self.assertIn("on_off_recomputed_from_eaten", run(pb, raw, self.cert)["failed_gates"])

    def test_eaten_bounds(self):
        pb, raw = make(self.cert)
        w = raw["rows"][12]
        w["eaten_on"] = 2 * w["food_total"]
        w["on"] = 2.0
        self.assertIn("eaten_bounds", run(pb, raw, self.cert)["failed_gates"])

    def test_runner_gate_false(self):
        pb, raw = make(self.cert)
        raw["gates"]["shift_controls"] = False
        r = run(pb, raw, self.cert)
        self.assertEqual(r["verdict"], "gate_failure")

    def test_missing_row(self):
        pb, raw = make(self.cert)
        raw["rows"] = raw["rows"][:29]
        self.assertEqual(run(pb, raw, self.cert)["verdict"], "gate_failure")

    def test_degenerate_models(self):
        pb, raw = make(self.cert)
        pred = json.loads(pb)
        for p in pred["rows"]:
            p["food"] = p["threshold"]
        pb = rebind(pred, raw)
        self.assertIn("pred_nondegenerate", run(pb, raw, self.cert)["failed_gates"])

    def test_food_total_tamper(self):
        pb, raw = make(self.cert)
        pred = json.loads(pb)
        pred["rows"][0]["food_total"] *= 1.001
        pb = rebind(pred, raw)
        self.assertIn("food_total_matches_archive", run(pb, raw, self.cert)["failed_gates"])

    def test_added_value_needs_primary(self):
        pb, raw = make(self.cert, quality="bad")
        r = run(pb, raw, self.cert)
        self.assertFalse(r["science"]["added_value_rule"] and not r["science"]["primary_transfer_rule"])

    def test_equal_on_baseline_formula(self):
        pb, raw = make(self.cert)
        r = run(pb, raw, self.cert)
        p0 = r["science"]["pairs"][0]
        x, y = raw["rows"][0], raw["rows"][1]
        self.assertEqual(p0["pred"]["equal_on"], -(y["off"] - x["off"]))
        self.assertEqual(p0["g"], (y["on"] - y["off"]) - (x["on"] - x["off"]))


class Archive(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cert = C.build_certificate()

    def test_all_gates(self):
        self.assertTrue(self.cert["all_gates"], self.cert["errors"])

    def test_deterministic_and_matches_committed(self):
        txt = C.dumps(self.cert)
        self.assertEqual(txt, C.dumps(C.build_certificate()))
        if C.CERT_PATH.exists():
            self.assertEqual(txt, C.CERT_PATH.read_text())

    def _src(self, seed):
        return next(s for s in C.SOURCES if seed in s["seeds"])

    def test_byte_tamper_detected(self):
        src = self._src(61)
        root = src["root"]
        raw = C.git_bytes(src["commit"], f"{root}/records/61/normal_off.npz")
        meta = C.git_bytes(src["commit"], f"{root}/records/61/meta.json")
        sums = C.parse_sums(C.git_bytes(src["commit"], f"{root}/SHA256SUMS").decode())
        z = np.load(io.BytesIO(raw))
        arrs = {k: z[k].copy() for k in z.files}
        arrs["F"][5, 5] = np.nextafter(arrs["F"][5, 5], 1.0)
        buf = io.BytesIO()
        np.savez(buf, **arrs)
        r = C.validate_state(src, 61, "X", buf.getvalue(), meta, sums)
        self.assertFalse(r["checks"]["meta_state_hash"])
        self.assertFalse(r["checks"]["sums_npz"])

    def test_swapped_side_detected(self):
        src = self._src(51)
        root = src["root"]
        raw = C.git_bytes(src["commit"], f"{root}/records/51/switch.npz")
        meta = C.git_bytes(src["commit"], f"{root}/records/51/meta.json")
        sums = C.parse_sums(C.git_bytes(src["commit"], f"{root}/SHA256SUMS").decode())
        r = C.validate_state(src, 51, "X", raw, meta, sums)   # Y bytes presented as X
        self.assertFalse(r["ok"])
        self.assertFalse(r["checks"]["meta_state_hash"])

    def test_wrong_seed_meta_detected(self):
        src = self._src(57)
        root = src["root"]
        raw = C.git_bytes(src["commit"], f"{root}/records/57/never.npz")
        meta = C.git_bytes(src["commit"], f"{root}/records/58/meta.json")
        sums = C.parse_sums(C.git_bytes(src["commit"], f"{root}/SHA256SUMS").decode())
        r = C.validate_state(src, 57, "X", raw, meta, sums)
        self.assertFalse(r["ok"])

    def test_dh_matches_finite_difference(self):
        a = np.array([0.01, 0.15, 0.3, 0.45, 2.0])
        h = lambda x: (1 - np.exp(-0.05 * x)) * x ** 2 / (x ** 2 + 0.09)  # noqa: E731
        fd = (h(a + 1e-7) - h(a - 1e-7)) / 2e-7
        self.assertTrue(np.allclose(C.dh(a), fd, rtol=1e-6, atol=1e-12))


if __name__ == "__main__":
    unittest.main(verbosity=1)
