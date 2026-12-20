"""Tests for the reached-flow runner. Synthetic data and archive identities only; no engine
step and no new outcome is computed here.

Run (pinned offline command, see PROTOCOL.md):  python -B study/reached_flow/test_reached_flow.py
"""
import copy
import importlib.util
import io
import subprocess
import sys
import types
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("rf", HERE / "run_reached.py")
M = importlib.util.module_from_spec(spec)
spec.loader.exec_module(M)
K, TH = 0.05, 0.3


def synth_state(seed=0, H=12, W=13):
    rng = np.random.default_rng(seed)
    A = rng.uniform(0, 0.4, (3, H, W))
    F = rng.uniform(0.5, 2.0, (H, W))
    fon = (rng.uniform(-0.9, 0.9, A.shape), rng.uniform(-0.9, 0.9, A.shape))
    foff = (rng.uniform(-0.9, 0.9, A.shape), rng.uniform(-0.9, 0.9, A.shape))
    return A, F, fon, foff


# ---------------- forecast ----------------
def test_threshold_model_is_frozen_estimator_and_models_differ():
    A, F, fon, foff = synth_state()
    out = M.forecast_all(A, F, fon, foff, K, TH)
    assert out["threshold"] == M.TF.forecast(A, F, fon, foff, K, TH)["Rhat"]
    assert len({out[m] for m in M.MODELS}) == 3
    w = M.weights(A, F, K, TH)
    a = A.sum(0)
    assert np.array_equal(w["food"], K * F)
    assert np.allclose(w["smooth"], K * np.exp(-K * a) * F, rtol=0, atol=0)
    # threshold weight = F h'(a), finite difference check
    eps = 1e-6
    fd = F * (M.TF.h(a + eps, K, TH) - M.TF.h(a - eps, K, TH)) / (2 * eps)
    assert np.max(np.abs(fd - w["threshold"])) < 1e-8


def test_ablation_constant_food_kills_food_model_not_threshold():
    A, F, fon, foff = synth_state(1)
    Fc = np.full_like(F, 1.3)
    out = M.forecast_all(A, Fc, fon, foff, K, TH)
    assert abs(out["food"]) < 1e-14            # bilinear weights sum to 1: no food contrast
    assert abs(out["threshold"]) > 1e-6 and abs(out["smooth"]) > 1e-9


def test_ablation_equal_flows_predict_zero_for_all_models():
    A, F, fon, _ = synth_state(2)
    out = M.forecast_all(A, F, fon, fon, K, TH)
    assert all(out[m] == 0.0 for m in M.MODELS)


def test_pair_predictions_each_state_once_Y_minus_X():
    rows = [{"seed": s, "side": side, "threshold": i * 1.0, "food": i * 2.0, "smooth": -i}
            for i, (s, side) in enumerate((s, side) for s in (51, 52) for side in "XY")]
    p = M.pair_predictions(rows)
    assert [q["seed"] for q in p] == [51, 52]
    assert p[0] == {"seed": 51, "threshold": 1.0, "food": 2.0, "smooth": -1}
    bad = rows[:1] + rows[:1]
    try:
        M.pair_predictions(bad)
        raise AssertionError("duplicate side accepted")
    except AssertionError as e:
        assert "accepted" not in str(e)


# ---------------- guard ----------------
def test_guard_blocks_transport_reaction_step():
    nf = types.SimpleNamespace(**{n: (lambda *a: 1) for n in M.TF.BLOCKED["nf"]})
    nu = types.SimpleNamespace(**{n: (lambda *a: 1) for n in M.TF.BLOCKED["nu"]})
    names = M.TF.install_guard(nf, nu)
    assert "nu.rollout_logged" in names and "nf.reintegrate" in names
    for mod, key in ((nf, "nf"), (nu, "nu")):
        for n in M.TF.BLOCKED[key]:
            try:
                getattr(mod, n)()
                raise AssertionError(f"{n} not blocked")
            except M.TF.TransportBlocked:
                pass


# ---------------- tampering / archive ----------------
def npz_bytes(**arrs):
    b = io.BytesIO()
    np.savez(b, **arrs)
    return b.getvalue()


def test_state_digest_convention_and_bitflip():
    rng = np.random.default_rng(3)
    A, G, F = (rng.normal(size=s) for s in M.SHAPES.values())
    d = M.state_digest(A, G, F)
    import hashlib
    assert d == hashlib.sha256(A.tobytes() + G.tobytes() + F.tobytes()).hexdigest()
    A2 = A.copy()
    A2.view(np.uint64)[0, 0, 0] ^= 1
    assert M.state_digest(A2, G, F) != d


def test_npz_loader_rejects_tampering():
    rng = np.random.default_rng(4)
    good = {k: rng.normal(size=s) for k, s in M.SHAPES.items()}
    M.load_npz_bytes(npz_bytes(**good))
    for bad in ({**good, "extra": np.zeros(1)}, {**good, "F": good["F"].astype(np.float32)},
                {**good, "A": good["A"][:, :-1]}, {**good, "F": np.where(good["F"] > 0, np.nan, 0)}):
        try:
            M.load_npz_bytes(npz_bytes(**bad))
            raise AssertionError("tampered npz accepted")
        except ValueError:
            pass


def test_meta_check_labels():
    g = M.ARCHIVE[2]
    meta = {"seed": 61, "species": "SPECIES_001_OSCILLIS", "genome_sha256": M.GENOME_SHA256,
            "steps": 300000, "arms": ["normal_off", "normal_on", "free_off", "free_on"],
            "gains": [0, 10, 0, 10], "thresholds": [0.3, 0.3, 0, 0],
            "sha256": {"normal_off": "x", "normal_on": "y"}}
    exp, ok = M.meta_check(meta, g, 61, "Y")
    assert exp == "y" and all(ok.values())
    m2 = copy.deepcopy(meta)
    m2["gains"] = [10, 0, 0, 10]
    assert not all(M.meta_check(m2, g, 61, "Y")[1].values())
    assert not all(M.meta_check(meta, g, 62, "Y")[1].values())


def test_archive_inventory_old_data_and_tamper():
    """Archived identities only (git show, SHA256SUMS, meta hashes). No engine."""
    inv, _ = M.inventory(with_arrays=False)
    gates = M.inventory_gates(inv)
    assert all(gates.values()), gates
    assert [r["arm"] for r in inv[:2]] == ["control", "switch"]
    assert [r["arm"] for r in inv[-2:]] == ["normal_off", "normal_on"]
    t = copy.deepcopy(inv)
    t[3]["state_sha256"] = t[2]["state_sha256"]
    assert not M.inventory_gates(t)["unique_state_sha256"]
    t = copy.deepcopy(inv)
    t[5]["checks"]["file_in_sums"] = False
    assert not M.inventory_gates(t)["all_archive_checks"]
    assert not M.inventory_gates(inv[:-1])["n_starts_30"]


# ---------------- scorer ----------------
def synth_pairs(pred_fn, n=15, seed=5):
    rng = np.random.default_rng(seed)
    out = []
    for i in range(n):
        Xoff, Yoff = rng.uniform(0.01, 0.03, 2)
        Xon, Yon = Xoff + rng.normal(0, 1e-4), Yoff + rng.normal(0, 1e-4)
        g = (Yon - Yoff) - (Xon - Xoff)
        out.append({"seed": 51 + i, "X_on": Xon, "X_off": Xoff, "Y_on": Yon, "Y_off": Yoff,
                    **{f"pred_{m}": pred_fn(m, g, Yoff - Xoff) for m in M.MODELS}})
    return out


def test_scorer_perfect_threshold_passes_and_added_value():
    s = M.score(synth_pairs(lambda m, g, d: g if m == "threshold" else 0.5 * g), 0.0, True)
    assert s["primary_transfer"] == "pass" and s["added_value_over_food_and_smooth"]
    assert s["sign_hits"]["threshold"] == 15 and s["sign_denominator"] == 15


def test_scorer_strict_ties_fail():
    # threshold identical to food: primary may pass but added value must fail (strict >M)
    s = M.score(synth_pairs(lambda m, g, d: g if m in ("threshold", "food") else 0.0), 0.0, True)
    assert s["primary_transfer"] == "pass" and not s["added_value_over_food_and_smooth"]
    # threshold equal to the equal-on baseline exactly: fail
    s = M.score(synth_pairs(lambda m, g, d: -d), 0.0, True)
    assert s["primary_transfer"] == "fail" and not s["threshold_beats_by_margin"]["equal_on"]
    # threshold all-zero equals zero baseline: fail
    s = M.score(synth_pairs(lambda m, g, d: 0.0), 0.0, True)
    assert s["primary_transfer"] == "fail"


def test_scorer_margin_from_noise_and_gates():
    pr = synth_pairs(lambda m, g, d: g if m == "threshold" else 0.0)
    s = M.score(pr, 1.0, True)                  # M = 20: nothing beats by margin
    assert s["margin_M"] == 20.0 and s["primary_transfer"] == "fail"
    assert s["resolved_pairs"] == 0 and s["sign_hits"]["threshold"] == 0
    assert s["sign_denominator"] == 15
    assert M.score(pr, 0.0, False)["primary_transfer"] == "gate_failure"
    assert M.score(pr[:-1], 0.0, True)["primary_transfer"] == "gate_failure"
    assert not M.score(pr, 0.0, False)["added_value_over_food_and_smooth"]


def test_scorer_keeps_zero_gap_pairs_and_zero_prediction_not_a_hit():
    pr = synth_pairs(lambda m, g, d: g)
    pr[0]["Y_on"] = pr[0]["Y_off"] + (pr[0]["X_on"] - pr[0]["X_off"])   # g == 0
    s = M.score(pr, 0.0, True)
    assert s["n_pairs"] == 15 and s["resolved_pairs"] == 14
    assert s["sign_hits"]["zero"] == 0 and s["g_misses"]["zero"] == 14
    assert s["groups"]["reversal"]["n"] == 5 and s["groups"]["density"]["n"] == 5


def test_measure_refuses_without_frozen_sha():
    r = subprocess.run([sys.executable, "-B", str(HERE / "run_reached.py"), "--measure", "0" * 40],
                       capture_output=True, text=True, cwd=M.ROOT)
    assert r.returncode != 0 and "refusing" in r.stderr + r.stdout


if __name__ == "__main__":
    fails = 0
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            try:
                fn()
                print("ok  ", name, flush=True)
            except Exception as e:  # noqa: BLE001
                fails += 1
                print("FAIL", name, repr(e), flush=True)
    print("failures", fails)
    sys.exit(1 if fails else 0)
