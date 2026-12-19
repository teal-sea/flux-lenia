"""Precommitted marked-L prediction fixture (OSCILLIS, one engine step).

Frozen rule under test (fitted on the single prior pair, study/triple_response):
    R(Y) - R(X) = SLOPE * (L_Y - L_X),
L = count of 16x16-tile placements with all four cells {(0,0),(0,1),(0,2),(1,0)}
(row, col) of site type S1 ("###/#.."). R = eaten fraction (sensor on) - (off).
SLOPE = (R_Y - R_X)/(71 - 66) from triple_response/results/raw.json.

Primary: a NEW triple-matched noncongruent pair with equal L -> predicts zero gap.
Panel: 4 NEW triple-matched noncongruent pairs with L_X != L_Y -> fitted rule vs
zero, scored on exactly the same contrasts. All chosen by geometry only.

Modes (from repo root, see REPORT.md for the full offline command):
    python -B study/marked_l/run_fixture.py --freeze   # geometry only, writes frozen/selection.json
    python -B study/marked_l/run_fixture.py --check    # geometry only, compare to frozen file
    python -B study/marked_l/run_fixture.py            # engine run, writes results/raw.json
"""
from __future__ import annotations

import dataclasses
import importlib.util
import json
import os
import platform
import sys
import time
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))


def _load(name, rel):
    spec = importlib.util.spec_from_file_location(name, ROOT / rel)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


TR = _load("triple_response_fixture", "study/triple_response/run_fixture.py")
VT = _load("triple_law_verify_tiles", "study/triple_law/verify_tiles.py")

FROZEN = HERE / "frozen" / "selection.json"
OUT = HERE / "results" / "raw.json"
PRIOR_RAW = ROOT / "study/triple_response/results/raw.json"
L_SHAPE = ((0, 1), (0, 2), (1, 0))            # plus (0,0)
PRIOR_LX, PRIOR_LY = 66, 71
PRIOR_Q, PRIOR_P = 19, 2
N_PANEL = 4
MOTIFS = {"hline4": [(0, 0), (0, 1), (0, 2), (0, 3)],
          "vline4": [(0, 0), (1, 0), (2, 0), (3, 0)],
          "square2x2": [(0, 0), (0, 1), (1, 0), (1, 1)]}
log = TR.log


# ------------------------------- geometry -------------------------------
def l_count(B: np.ndarray) -> int:
    return TR.quad_counts(B, [L_SHAPE])[0]


def motif_hist(B: np.ndarray, cells) -> list[int]:
    code = np.zeros(B.shape, dtype=np.int64)
    for k, (dy, dx) in enumerate(cells):
        code = code * 2 + np.roll(B, (-dy, -dx), (0, 1)).astype(np.int64)
    return np.bincount(code.reshape(-1), minlength=16).tolist()


def canon(s: np.ndarray) -> bytes:
    """Class key of a signed tile under torus translations x D4 x complement."""
    return min(TR.torus_orbit_keys(s))


def admissible(q, p):
    """Frozen family criteria of triple_response.select_pair (geometry only)."""
    Q, P = TR.q_from_index(q), TR.p_from_index(p)
    if not TR.q_nonsymmetric(Q) or not TR.p_nonsymmetric(P):
        return None
    Pr = P[::-1, ::-1]
    return Q, P, Pr


def describe(q, p, Q, P, Pr):
    sx, sy = TR.field(Q, P), TR.field(Q, Pr)
    TX, TY = sx > 0, sy > 0
    return {"q": q, "p": p, "Q": Q.tolist(), "P": P.tolist(),
            "X_tile": TX.astype(int).tolist(), "Y_tile": TY.astype(int).tolist(),
            "L_X": l_count(TX), "L_Y": l_count(TY), "dL": l_count(TY) - l_count(TX),
            "motifs_X": {k: motif_hist(TX, c) for k, c in MOTIFS.items()},
            "motifs_Y": {k: motif_hist(TY, c) for k, c in MOTIFS.items()}}


def search(kind, used: set, t_limit=35.0, t0=None):
    """kind 'primary_full': L equal AND hline4/vline4/2x2 16-bin histograms equal;
    kind 'primary_L': L equal only (fallback, used only if primary_full finds none);
    kind 'panel': L differs. Order q = 0..255 outer, p = 0..65535 inner. Requires
    X, Y noncongruent, >= 1 four-site 1111 count differing (select_pair rule) and
    both field classes new (not in `used`, not equal to each other)."""
    t0 = t0 or time.time()
    shapes = TR.quad_shapes()
    for q in range(1 << (TR.H_ANTI[0] * TR.Q_SIZE)):
        if not TR.q_nonsymmetric(TR.q_from_index(q)):
            continue
        for p in range(1 << (TR.M_BLOCK * TR.M_BLOCK)):
            if time.time() - t0 > t_limit:
                return None
            a = admissible(q, p)
            if a is None:
                continue
            Q, P, Pr = a
            sx, sy = TR.field(Q, P), TR.field(Q, Pr)
            TX, TY = sx > 0, sy > 0
            lx, ly = l_count(TX), l_count(TY)
            if kind == "panel" and lx == ly:
                continue
            if kind.startswith("primary") and lx != ly:
                continue
            if kind == "primary_full" and any(
                    motif_hist(TX, c) != motif_hist(TY, c) for c in MOTIFS.values()):
                continue
            if TR.quad_counts(TX, shapes) == TR.quad_counts(TY, shapes):
                continue
            kx = canon(sx)
            if kx in used:
                continue
            ky_orbit = TR.torus_orbit_keys(sy)
            if kx in ky_orbit:          # X congruent to Y
                continue
            ky = min(ky_orbit)
            if ky in used:
                continue
            return q, p, Q, P, Pr, kx, ky
    return None


def select():
    t0 = time.time()
    Qp, Pp = TR.q_from_index(PRIOR_Q), TR.p_from_index(PRIOR_P)
    used = {canon(TR.field(Qp, Pp)), canon(TR.field(Qp, Pp[::-1, ::-1]))}
    prim = search("primary_full", used, t_limit=30.0, t0=t0)
    primary_kind = "primary_full"
    if prim is None:
        primary_kind = "primary_L"
        prim = search("primary_L", used, t_limit=38.0, t0=t0)
    if prim is None:
        raise RuntimeError("no primary pair within the geometry time bound")
    used |= {prim[5], prim[6]}
    panel = []
    for _ in range(N_PANEL):
        c = search("panel", used, t_limit=42.0, t0=t0)
        if c is None:
            raise RuntimeError("panel incomplete within the geometry time bound")
        used |= {c[5], c[6]}
        panel.append(c)
    return primary_kind, prim, panel, time.time() - t0


def prior_slope():
    raw = json.loads(PRIOR_RAW.read_text())
    rx, ry = raw["response"]["RX"], raw["response"]["RY"]
    tile = raw["triple_statistics"]
    TX, TY = np.array(tile["X_tile"], bool), np.array(tile["Y_tile"], bool)
    assert (l_count(TX), l_count(TY)) == (PRIOR_LX, PRIOR_LY)
    return {"RX_prior": rx, "RY_prior": ry, "dL_prior": PRIOR_LY - PRIOR_LX,
            "slope_frac_per_L": (ry - rx) / (PRIOR_LY - PRIOR_LX)}


def freeze_record():
    kind, prim, panel, wall = select()
    sl = prior_slope()
    pairs = [dict(describe(*prim[:5]), role="primary")]
    pairs += [dict(describe(*c[:5]), role=f"panel{i + 1}") for i, c in enumerate(panel)]
    for d in pairs:
        d["predicted_dR_fitted"] = sl["slope_frac_per_L"] * d["dL"]
        d["predicted_dR_zero"] = 0.0
    return {
        "schema": "marked-l-frozen/1", "primary_kind": kind, "pairs": pairs,
        "fitted_rule": sl, "selection_wall_seconds": wall,
        "L_shape": [[0, 0]] + [list(c) for c in L_SHAPE], "L_units": "per 16x16 tile",
        "dR_definition": "R(Y) - R(X); R = eaten_frac(on) - eaten_frac(off), "
                         "fraction of initial food (x100 = percentage points)",
        "source_revisions": {"triple_response_results": "35e0f398",
                             "branch_base": "ee1702af241014dea401fe236bbe291a33285986"},
    }


def strip_wall(r):
    return {k: v for k, v in r.items() if k != "selection_wall_seconds"}


# ---------------------------- exact gates ----------------------------
def exact_gates(pairs) -> tuple[dict, list]:
    gates, ev = {}, []
    reps = TR.N_TORUS // TR.L_TILE
    rng = np.random.default_rng(TR.SPOT_SEED)
    spots = [((0, 0), (0, 0)), ((0, 5), (0, 5)), ((3, 0), (0, 0)), ((127, 1), (64, 64))]
    spots += [(tuple(int(v) for v in rng.integers(0, TR.N_TORUS, 2)),
               tuple(int(v) for v in rng.integers(0, TR.N_TORUS, 2))) for _ in range(TR.N_SPOT)]
    g1 = g2 = g4 = gL = True
    for d in pairs:
        TX, TY = np.array(d["X_tile"], bool), np.array(d["Y_tile"], bool)
        sx, sy = 2 * TX.astype(int) - 1, 2 * TY.astype(int) - 1
        tx, ty = TR.triple_tables(TX), TR.triple_tables(TY)
        mism = int(np.count_nonzero((tx != ty).any(-1)))
        Bx, By = np.tile(TX, (reps, reps)), np.tile(TY, (reps, reps))
        bad = 0
        for a, b in spots:
            fx, fy = TR.triple_full(Bx, a, b), TR.triple_full(By, a, b)
            ai = (a[0] % 16) * 16 + a[1] % 16
            bi = (b[0] % 16) * 16 + b[1] % 16
            bad += int(fx != fy or fx != (tx[ai, bi] * reps * reps).tolist())
        nonc = not TR.congruent(sx, sy)
        lx, ly = l_count(TX), l_count(TY)
        lfull = (TR.quad_counts(Bx, [L_SHAPE])[0], TR.quad_counts(By, [L_SHAPE])[0])
        g1 &= mism == 0 and tx.shape[0] * tx.shape[1] == 65536
        g2 &= bad == 0
        g4 &= nonc
        gL &= (lx, ly) == (d["L_X"], d["L_Y"]) and lfull == (64 * lx, 64 * ly)
        ev.append({"role": d["role"], "tile_pairs": 65536, "tile_mismatches": mism,
                   "spot_checks": len(spots), "spot_bad": bad, "noncongruent": nonc,
                   "L_tile": [lx, ly], "L_torus": list(lfull),
                   "digest_X": TR.digest(tx), "digest_Y": TR.digest(ty)})
    gates["g1_tile_triple_equality_all_pairs"] = bool(g1)
    gates["g2_lift_spot_checks_all_pairs"] = bool(g2)
    gates["g4_noncongruent_all_pairs"] = bool(g4)
    gates["gL_L_counts_exact"] = bool(gL)
    # checker controls (non-vacuous)
    T0 = np.array(pairs[0]["X_tile"], bool)
    t0 = TR.triple_tables(T0)
    Tb = np.array(pairs[0]["Y_tile"], bool).copy()
    Tb[5, 9] = ~Tb[5, 9]
    s0 = 2 * T0.astype(int) - 1
    ctrl = {"translation_mismatches": int(np.count_nonzero(
                (TR.triple_tables(np.roll(T0, (3, 7), (0, 1))) != t0).any(-1))),
            "flipped_site_mismatches": int(np.count_nonzero(
                (TR.triple_tables(Tb) != t0).any(-1))),
            "congruence_detects_rot180_complement_translation": bool(
                TR.congruent(s0, np.rot90(s0, 2)) and TR.congruent(s0, -s0)
                and TR.congruent(s0, np.roll(s0, (1, 2), (0, 1)))),
            "L_after_flip_Y_5_9": l_count(Tb), "L_Y": pairs[0]["L_Y"]}
    gates["g3_checker_controls"] = bool(ctrl["translation_mismatches"] == 0
                                        and ctrl["flipped_site_mismatches"] > 0
                                        and ctrl["congruence_detects_rot180_complement_translation"])
    return gates, ev + [{"controls": ctrl}]


def independent_check(d):
    rows = lambda t: "/".join("".join(str(v) for v in r) for r in t)
    rep = VT.verify(rows(d["X_tile"]), rows(d["Y_tile"]), cap=1)
    return {k: rep[k] for k in ("triple_offset_pairs_checked", "triple_bins_checked",
                                "triple_mismatches", "triples_equal", "pairs_equal",
                                "congruences", "noncongruent")}


# ------------------------------- engine -------------------------------
def engine_run(frozen, rec, gates):
    import jax
    import jax.numpy as jnp
    from engine import nutrient as nu
    from scripts.food_selection import build_run

    run = build_run(TR.SPECIES, TR.SEED, "treat", True, TR.TRANSPORT, TR.KAPPA, TR.FOOD_SENSE_ON)
    cfg, p, food, bank, u = run.cfg, run.p, run.food, run.w.bank, run.u
    assert cfg.size == TR.N_TORUS and cfg.genome_transport == TR.TRANSPORT
    assert cfg.repulsion_kappa == TR.KAPPA and cfg.food_sense == TR.FOOD_SENSE_ON
    assert cfg.advect_genome and cfg.genome_dim == 9
    assert float(np.asarray(run.w.light).sum()) == 0.0, "light must be zero"
    light = jnp.zeros((cfg.size, cfg.size))
    off_cfg = dataclasses.replace(cfg, food_sense=0.0)
    mix = np.random.default_rng(1000 + TR.SEED).uniform(0.4, 1.0, size=cfg.channels)
    peak = float(run.data["spawn_peak"])
    S1_A, S0_A = peak * mix, np.full(cfg.channels, food.threshold / cfg.channels)
    S1_G, S0_G = np.concatenate([u, [1.0]]), np.concatenate([-u, [-1.0]])
    atot = float(S0_A.sum() + S1_A.sum())
    S0_F, S1_F = TR.FOOD_SPLIT[0] * atot, TR.FOOD_SPLIT[1] * atot
    reps = TR.N_TORUS // TR.L_TILE

    def build(T):
        B = np.tile(np.array(T, bool), (reps, reps))
        return (np.where(B[None], S1_A[:, None, None], S0_A[:, None, None]),
                np.where(B[None], S1_G[:, None, None], S0_G[:, None, None]),
                np.where(B, S1_F, S0_F))

    meas = {}

    def step(A, G, F, cfg_):
        A2, G2, F2, eaten, decayed = nu.rollout_logged(
            jnp.asarray(A), jnp.asarray(G), jnp.asarray(F), light, p, bank, cfg_, food, 1)
        return float(eaten), float(decayed), np.asarray(A2), np.asarray(G2), np.asarray(F2)

    def arm(name, A, G, F, cfg_):
        t = time.time()
        tot0 = float(A.sum() + F.sum())
        e, dc, A2, G2, F2 = step(A, G, F, cfg_)
        fin = bool(np.isfinite(A2).all() and np.isfinite(G2).all() and np.isfinite(F2).all()
                   and np.isfinite(e) and np.isfinite(dc))
        meas[name] = {"eaten": e, "decayed": dc, "eaten_frac": e / float(F.sum()),
                      "food_total": float(F.sum()), "finite": fin,
                      "digest_A2": TR.digest(A2), "digest_G2": TR.digest(G2),
                      "digest_F2": TR.digest(F2),
                      "mass_drift": abs(float(A2.sum() + F2.sum()) - tot0) / tot0,
                      "wall": time.time() - t}
        return meas[name]["eaten_frac"]

    ok5 = True
    R = {}
    for d in frozen["pairs"]:
        for side in ("X", "Y"):
            A, G, F = build(d[f"{side}_tile"])
            ok5 &= set(np.unique(F)) == {S0_F, S1_F} and A.shape == (cfg.channels, 128, 128)
            on = arm(f"{d['role']}_{side}_on", A, G, F, cfg)
            off = arm(f"{d['role']}_{side}_off", A, G, F, off_cfg)
            R[(d["role"], side)] = on - off
    gates["g5_construction"] = bool(ok5)
    # controls on the primary X (identical to triple_response: repeat + 4 translations)
    A, G, F = build(frozen["pairs"][0]["X_tile"])
    RX0 = R[("primary", "X")]
    rep_on = arm("primary_X_on_repeat", A, G, F, cfg)
    gates["g6_determinism"] = all(meas["primary_X_on_repeat"][k] == meas["primary_X_on"][k]
                                  for k in ("eaten", "decayed", "digest_A2", "digest_G2", "digest_F2"))
    trans = []
    for s in TR.SHIFTS:
        As, Gs, Fs = np.roll(A, s, (1, 2)), np.roll(G, s, (1, 2)), np.roll(F, s, (0, 1))
        r = arm(f"primary_Xs{s}_on", As, Gs, Fs, cfg) - arm(f"primary_Xs{s}_off", As, Gs, Fs, off_cfg)
        trans.append({"shift": list(s), "R": r, "delta_R": r - RX0})
    e_on = step(A, G, np.zeros_like(F), cfg)[0]
    e_off = step(A, G, np.zeros_like(F), off_cfg)[0]
    gates["g7_finite"] = all(m["finite"] for m in meas.values())
    gates["g8_conservation"] = all(m["mass_drift"] < TR.MASS_DRIFT_LIMIT for m in meas.values())
    gates["g9_zero_food_noop"] = bool(e_on == 0.0 and e_off == 0.0)
    gates["g10_eaten_bounds"] = all(0 <= m["eaten"] <= m["food_total"] * (1 + 1e-12)
                                    for m in meas.values())
    N = max([abs(t["delta_R"]) for t in trans]
            + [abs((rep_on - meas["primary_X_off"]["eaten_frac"]) - RX0)])
    M = max(TR.MARGIN_FLOOR, TR.MARGIN_X_NOISE * N)
    rec["meta"] = {"host": "redacted", "python": sys.version.split()[0], "numpy": np.__version__,
                   "jax": jax.__version__, "backend": str(jax.default_backend()),
                   "x64": bool(jax.config.jax_enable_x64),
                   "affinity": sorted(os.sched_getaffinity(0)), "git": TR.git_info()}
    rec["config"] = {"species": TR.SPECIES, "seed": TR.SEED, "transport": TR.TRANSPORT,
                     "kappa": TR.KAPPA, "food_sense_on": TR.FOOD_SENSE_ON, "food_sense_off": 0.0,
                     "steps": 1, "food_split": list(TR.FOOD_SPLIT), "spawn_peak": peak,
                     "channel_mix": mix.tolist(), "cfg": dataclasses.asdict(cfg),
                     "food_params": dataclasses.asdict(food)}
    rec["site_types"] = {"S0": {"A": S0_A.tolist(), "G": S0_G.tolist(), "F": S0_F},
                         "S1": {"A": S1_A.tolist(), "G": S1_G.tolist(), "F": S1_F}}
    rec["measurements"], rec["translations"] = meas, trans
    rec["zero_food_noop"] = {"eaten_on": e_on, "eaten_off": e_off}
    return R, N, M


def score(frozen, R, N, M, gates):
    rows = []
    for d in frozen["pairs"]:
        obs = R[(d["role"], "Y")] - R[(d["role"], "X")]
        fit, zero = d["predicted_dR_fitted"], 0.0
        rows.append({"role": d["role"], "dL": d["dL"], "R_X": R[(d["role"], "X")],
                     "R_Y": R[(d["role"], "Y")], "observed_dR": obs,
                     "predicted_fitted": fit, "abs_err_fitted": abs(obs - fit),
                     "abs_err_zero": abs(obs - zero), "resolved": abs(obs) > M,
                     "signed_hit_fitted": bool(abs(obs) > M and np.sign(obs) == np.sign(fit)),
                     "zero_hit": bool(abs(obs) <= M)})
    allg = all(gates.values())
    prim = rows[0]
    verdict = ("gate_failure" if not allg else
               "prediction_held_null_gap" if abs(prim["observed_dR"]) <= M else
               "prediction_refuted_gap")
    panel = rows[1:]
    mae_fit = float(np.mean([r["abs_err_fitted"] for r in panel]))
    mae_zero = float(np.mean([r["abs_err_zero"] for r in panel]))
    hits = sum(r["signed_hit_fitted"] for r in panel)
    pv = ("gate_failure" if not allg else
          "fitted_beats_zero" if (mae_fit < mae_zero and hits >= 3) else "fitted_not_better")
    return {"rows": rows, "noise_envelope_N": N, "margin_M": M, "primary_verdict": verdict,
            "primary_D": abs(prim["observed_dR"]),
            "panel_MAE_fitted_frac": mae_fit, "panel_MAE_zero_frac": mae_zero,
            "panel_MAE_fitted_pp": 100 * mae_fit, "panel_MAE_zero_pp": 100 * mae_zero,
            "panel_signed_hits_fitted": hits, "panel_zero_hits": sum(r["zero_hit"] for r in panel),
            "panel_verdict": pv, "gates": gates, "all_gates": allg}


def main(argv) -> int:
    if "--freeze" in argv:
        if FROZEN.exists():
            raise SystemExit(f"refusing to overwrite {FROZEN.relative_to(ROOT)}")
        rec = freeze_record()
        rec["independent_verify_tiles_primary"] = independent_check(rec["pairs"][0])
        FROZEN.parent.mkdir(parents=True, exist_ok=True)
        FROZEN.write_text(json.dumps(rec, indent=1, sort_keys=True))
        for d in rec["pairs"]:
            log(d["role"], "q", d["q"], "p", d["p"], "L", d["L_X"], d["L_Y"], "pred", d["predicted_dR_fitted"])
        log("primary_kind", rec["primary_kind"], "wall", rec["selection_wall_seconds"])
        log("independent", rec["independent_verify_tiles_primary"])
        return 0
    frozen = json.loads(FROZEN.read_text())
    if "--check" in argv:
        again = freeze_record()
        same = json.loads(json.dumps(strip_wall(again), sort_keys=True)) == \
            {k: v for k, v in strip_wall(frozen).items() if k != "independent_verify_tiles_primary"}
        log("frozen selection reproduced:", same)
        return 0 if same else 3
    if OUT.exists():
        raise SystemExit(f"refusing to overwrite {OUT.relative_to(ROOT)}")
    t0 = time.time()
    gates, ev = exact_gates(frozen["pairs"])
    log("exact gates", gates)
    rec = {"schema": "marked-l-one-step/1", "frozen": frozen, "exact_evidence": ev}
    R, N, M = engine_run(frozen, rec, gates)
    sc = score(frozen, R, N, M, gates)
    rec["score"] = sc
    rec["meta"]["wall_seconds"] = time.time() - t0
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(rec, indent=1, sort_keys=True, default=str))
    for r in sc["rows"]:
        log(f"{r['role']}: dL={r['dL']} R_X={r['R_X']:.17g} R_Y={r['R_Y']:.17g} "
            f"obs={r['observed_dR']:.6g} fit={r['predicted_fitted']:.6g}")
    log({k: v for k, v in sc.items() if k not in ("rows", "gates")})
    log("gates", gates)
    return 0 if sc["all_gates"] else 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
