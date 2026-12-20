"""Tests for the threshold-flow fixture. No engine outcomes are computed here.

Run (pinned offline command, see PROTOCOL.md):  python -B study/threshold_flow/test_threshold_flow.py
"""
import copy
import importlib.util
import json
import random
import subprocess
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("tf", HERE / "run_fixture.py")
M = importlib.util.module_from_spec(spec)
spec.loader.exec_module(M)
_SEL = {}


def selected():
    if not _SEL:
        _SEL["v"] = M.select()
    return _SEL["v"]


# ---------------- forecast numerics ----------------
def scatter_reference(A, dy, dx):
    """Independent numpy reintegration (mass split of every source over the 3x3 window,
    the reintegrate formula with explicit periodic offsets)."""
    C, H, W = A.shape
    out = np.zeros_like(A)
    for oi in range(-1, 2):
        for oj in range(-1, 2):
            sh = (oi, oj)
            wy = np.clip(1 - np.abs(oi - np.roll(dy, sh, (-2, -1))), 0, 1)
            wx = np.clip(1 - np.abs(oj - np.roll(dx, sh, (-2, -1))), 0, 1)
            out += wy * wx * np.roll(A, sh, (-2, -1))
    return out


def test_bilinear_negative_offsets_and_wrap():
    w = np.arange(20.0).reshape(4, 5) ** 1.5
    assert M.bilinear_sample(w, np.array(-1.0), np.array(-1.0)) == w[3, 4]
    v = M.bilinear_sample(w, np.array(-0.25), np.array(0.0))
    assert abs(v - (0.25 * w[3, 0] + 0.75 * w[0, 0])) < 1e-12
    v = M.bilinear_sample(w, np.array(3.5), np.array(4.5))     # wraps both axes
    assert abs(v - 0.25 * (w[3, 4] + w[3, 0] + w[0, 4] + w[0, 0])) < 1e-12
    assert M.bilinear_sample(w, np.array(2.0), np.array(3.0)) == w[2, 3]


def test_pull_back_equals_reintegrated_mass_dot_w():
    rng = np.random.default_rng(1)
    A = rng.uniform(0, 2, (3, 8, 9))
    dy = rng.uniform(-0.95, 0.95, A.shape)
    dx = rng.uniform(-0.95, 0.95, A.shape)
    dy[0, 0, 0], dx[0, 0, 0], dy[1, 2, 3], dx[2, 7, 8] = -0.5, -0.999, 0.0, -0.3
    w = rng.normal(size=(8, 9))
    lhs = M.pull_back(w, A, dy, dx)
    rhs = float(np.sum(w[None] * scatter_reference(A, dy, dx)))
    assert abs(lhs - rhs) < 1e-10 * abs(rhs), (lhs, rhs)


def test_derivative_matches_finite_difference():
    k, th = 0.05, 0.3
    assert M.dh(0.0, k, th) == 0.0
    for a in (1e-3, 0.05, 0.3, 1.0, 2.7, 10.0):
        eps = 1e-6 * max(a, 1e-3)
        fd = (M.h(a + eps, k, th) - M.h(a - eps, k, th)) / (2 * eps)
        assert abs(fd - M.dh(a, k, th)) < 1e-7 * max(1.0, abs(fd)), (a, fd, M.dh(a, k, th))


def test_forecast_zero_when_flows_equal_and_sign():
    rng = np.random.default_rng(2)
    A = rng.uniform(0.1, 2, (3, 6, 6))
    F = rng.uniform(0.1, 1, (6, 6))
    d = (rng.uniform(-0.5, 0.5, A.shape), rng.uniform(-0.5, 0.5, A.shape))
    assert M.forecast(A, F, d, d, 0.05, 0.3)["Rhat"] == 0.0
    # mass moved onto a high-w cell raises Rhat
    A = np.zeros((1, 4, 4)); A[0, 1, 1] = 1.0
    F = np.zeros((4, 4)); F[1, 2] = 5.0
    A_bg = A + 0.5
    z = np.zeros_like(A_bg)
    right = (z, np.where(A > 0, 0.5, 0.0))
    assert M.forecast(A_bg, F, right, (z, z), 0.05, 0.3)["Rhat"] > 0


def test_two_valued_decomposition_is_exact():
    rng = np.random.default_rng(3)
    B = rng.integers(0, 2, (8, 8)).astype(bool)
    A = np.where(B[None], np.array([1.0, 2.0])[:, None, None], np.array([0.1, 0.1])[:, None, None])
    F = np.where(B, 0.3, 0.7)
    fon = (rng.uniform(-0.9, 0.9, A.shape), rng.uniform(-0.9, 0.9, A.shape))
    foff = (rng.uniform(-0.9, 0.9, A.shape), rng.uniform(-0.9, 0.9, A.shape))
    fc = M.forecast(A, F, fon, foff, 0.05, 0.3)
    dec = M.two_valued_decomposition(B, A, F, fon, foff, 0.05, 0.3)
    assert abs(fc["Rhat"] - dec["product"]) < 1e-12 * max(1.0, abs(fc["Rhat"]))


# ---------------- scorer ----------------
def synth_rows(pred_fn, n=12, seed=4):
    rng = np.random.default_rng(seed)
    rows = []
    for i in range(n):
        xo, yo = rng.uniform(0.03, 0.035, 2)
        rx, ry = rng.uniform(-3e-3, -1e-3, 2)
        r = {"q": i, "p": i, "X_off": xo, "Y_off": yo, "X_on": xo + rx, "Y_on": yo + ry}
        r["predicted"] = pred_fn(r)
        rows.append(r)
    return rows


def g_of(r):
    return (r["Y_on"] - r["Y_off"]) - (r["X_on"] - r["X_off"])


def test_scorer_perfect_forecast_passes():
    s = M.score(synth_rows(g_of), 0.0, True)
    assert s["verdict"] == "pass" and s["MAE_frac"]["forecast"] == 0.0
    assert s["sign_hits_forecast"] == 12 and s["sign_denominator"] == 12


def test_scorer_fails_against_equal_feeding_and_gates():
    eq = lambda r: -(r["Y_off"] - r["X_off"])
    s = M.score(synth_rows(eq), 0.0, True)        # ties the equal-feeding baseline
    assert s["verdict"] == "fail" and not s["beats_by_margin"]["equal_feeding"]
    assert M.score(synth_rows(g_of), 0.0, False)["verdict"] == "gate_failure"
    assert M.score(synth_rows(g_of, n=11), 0.0, True)["verdict"] == "gate_failure"
    # margin: better by less than 20 x noise does not count
    s = M.score(synth_rows(lambda r: 0.9 * g_of(r)), 1.0, True)
    assert s["verdict"] == "fail" and s["margin_M"] == 20.0


def test_scorer_near_zero_excluded_from_hits_not_denominator():
    rows = synth_rows(g_of)
    rows[0]["Y_on"] = rows[0]["Y_off"] + (rows[0]["X_on"] - rows[0]["X_off"])   # g = 0
    rows[0]["predicted"] = 1e-3
    s = M.score(rows, 0.0, True)
    assert not s["rows"][0]["resolved"] and not s["rows"][0]["sign_hit_forecast"]
    assert s["sign_hits_forecast"] == 11 and s["sign_denominator"] == 12
    o = s["rows"][1]
    assert o["pred_equal_feeding"] == -(rows[1]["Y_off"] - rows[1]["X_off"])
    assert s["MAE_pp"]["zero"] == 100 * s["MAE_frac"]["zero"]


def test_scorer_leader_and_rank_reversal():
    r = {"q": 0, "p": 0, "X_off": 0.030, "Y_off": 0.031, "X_on": 0.029, "Y_on": 0.0285,
         "predicted": 0.0}
    o = M.score([r], 0.0, True)["rows"][0]
    assert o["leader_bigger_hit"] is True and o["rank_reversal"] is True and o["g"] < 0


# ---------------- selector and geometry ----------------
def test_prior_layouts_match_stored_tiles():
    pri = M.prior_layouts()
    assert len(pri) == 14
    root = M.ROOT
    tr = json.loads((root / "study/triple_response/results/raw.json").read_text())["triple_statistics"]
    assert pri[2]["tile"].astype(int).tolist() == tr["X_tile"]
    assert pri[3]["tile"].astype(int).tolist() == tr["Y_tile"]
    ml = json.loads((root / "study/marked_l/frozen/selection.json").read_text())["pairs"]
    for i, d in enumerate(ml):
        assert d["q"] == 19 and d["p"] == M.PRIOR_Q19_P[i + 1]
        assert pri[4 + 2 * i]["tile"].astype(int).tolist() == d["X_tile"]
        assert pri[5 + 2 * i]["tile"].astype(int).tolist() == d["Y_tile"]


def test_selector_deterministic_and_rules():
    pairs, sel = selected()
    again, sel2 = M.select()
    assert [(d["q"], d["p"]) for d in pairs] == [(d["q"], d["p"]) for d in again] and sel == sel2
    assert len(pairs) == 12 and sel["trials"] <= M.MAX_TRIALS
    rng = random.Random(M.SELECT_SEED)
    draws = [(rng.randrange(256), rng.randrange(65536)) for _ in range(sel["trials"])]
    assert [draws[d["trial"] - 1] for d in pairs] == [(d["q"], d["p"]) for d in pairs]
    assert sum(sel["rejections"].values()) + 12 == sel["trials"]
    assert all(d["q"] != 19 for d in pairs)
    assert sel["prior_classes"] + 24 == sel["final_classes"]


def test_selected_pairs_pass_exact_gates():
    pairs, _ = selected()
    gates, ev = M.geometry_gates(pairs)
    assert all(gates.values()), gates
    assert all(e["tile_mismatches"] == 0 and e["spot_bad"] == 0 for e in ev[:-1])


def test_broken_pair_fails_gates():
    pairs, _ = selected()
    bad = copy.deepcopy(pairs)
    bad[0]["Y_tile"][5][9] ^= 1
    g, _ = M.geometry_gates(bad)
    assert not g["g1_tile_triple_equality_all_pairs"] and not g["g_density_half"]
    dup = copy.deepcopy(pairs)
    dup[1]["X_tile"] = np.rot90(np.array(pairs[0]["X_tile"]), 1).tolist()
    assert not M.geometry_gates(dup)[0]["g_distinct_24_new_vs_14_prior"]


# ---------------- run guards ----------------
def test_guard_blocks_transport_and_step():
    from engine import neural_field as nf
    from engine import nutrient as nu
    saved = {(m, f): getattr(mod, f) for m, mod in (("nf", nf), ("nu", nu)) for f in M.BLOCKED[m]}
    try:
        names = M.install_guard(nf, nu)
        assert "nu.rollout_logged" in names and "nf.reintegrate" in names
        for mod, f in ((nu, "rollout_logged"), (nf, "reintegrate"), (nu, "react_stats")):
            try:
                getattr(mod, f)(1, 2)
                raise AssertionError(f"{f} not blocked")
            except M.TransportBlocked:
                pass
    finally:
        for (m, f), v in saved.items():
            setattr(nf if m == "nf" else nu, f, v)


def test_engine_forecast_smoke_prior_layout_guarded():
    """Pre-transport forecast pipeline on the PRIOR q19 p2 pair (values not printed or
    used): runs with transport/step blocked, finite, two-valued identity, repeatable."""
    env = M.setup_engine()
    from engine import neural_field as nf
    from engine import nutrient as nu
    saved = {(m, f): getattr(mod, f) for m, mod in (("nf", nf), ("nu", nu)) for f in M.BLOCKED[m]}
    try:
        M.install_guard(env["nf"], env["nu"])
        pri = M.prior_layouts()
        d = {"q": 19, "p": 2, "X_tile": pri[2]["tile"].astype(int).tolist(),
             "Y_tile": pri[3]["tile"].astype(int).tolist()}
        r1, i1 = M.forecast_rows(env, [d])
        r2, i2 = M.forecast_rows(env, [d])
    finally:
        for (m, f), v in saved.items():
            setattr(nf if m == "nf" else nu, f, v)
    assert r1 == r2 and i1 == i2
    r = r1[0]
    assert np.isfinite([r["Rhat_X"], r["Rhat_Y"]]).all()
    for s in "XY":
        assert abs(r[f"Rhat_{s}"] - r[f"decomp_{s}"]["product"]) <= 1e-10 * abs(r[f"Rhat_{s}"]) + 1e-18
    assert i1["k_uptake"] == 0.05 and i1["theta"] == 0.3


def test_measure_refuses_without_frozen_sha():
    r = subprocess.run([sys.executable, "-B", str(HERE / "run_fixture.py"), "--measure", "0" * 40],
                       capture_output=True, text=True, cwd=M.ROOT)
    assert r.returncode != 0 and "refusing" in (r.stdout + r.stderr)


if __name__ == "__main__":
    for name, f in list(globals().items()):
        if name.startswith("test_"):
            f()
            print("PASS", name, flush=True)
