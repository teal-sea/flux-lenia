"""Precommitted one-step triple-blind fixture for the OSCILLIS food sensor.

Question (PROTOCOL.md, committed before this measurement): do ALL spatial
three-site statistics of the full world state -- every ordered 8-bin histogram
of (site z, site z+d, site z+e) for EVERY pair of offsets (d, e) on the
128-torus -- determine the food-sensor response, measured as one actual engine
step's eaten fraction with the sensor on minus off?

Construction (sign-polynomial factorisation, one factor reversed):
  s_X(m*b + i) = Q(b) * P(i),   s_Y(m*b + i) = Q(b) * P(m-1-i)
with P an m x m signed (+/-1) patch, Q a small signed grid of blocks with
Q(b + h) = -Q(b). Then s(z + m*h) = -s(z), so every odd correlation of each
field vanishes; the autocorrelation factorises as |Q(x^m)|^2 |P(x)|^2 and is
invariant under reversing P alone. Hence all 8-bin three-site histograms match.
Reversing BOTH factors is a global 180-degree rotation (congruent); reversing
one is not (checked exhaustively).

The (P, Q) pair is chosen SOLELY by the frozen geometric rule in select_pair()
(first in a fixed enumeration order passing the geometric criteria); no engine
quantity enters the choice.

Run (single invocation, one CPU core) from the worktree root:

    env -u PYTHONPATH OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 JAX_PLATFORMS=cpu \
      timeout 75s taskset -c 0 uv run --offline --no-project --python 3.14.10 \
      --with 'jax==0.12.1' --with 'numpy==2.5.5' python -B \
      study/triple_response/run_fixture.py [--geometry-only]

--geometry-only runs the selection and exact-integer gates only (no engine).
"""
from __future__ import annotations

import dataclasses
import hashlib
import itertools
import json
import os
import platform
import subprocess
import sys
import time
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))

# --------------------- fixed configuration (precommitted) ---------------------
SPECIES = "SPECIES_001_OSCILLIS"
SEED = 442
TRANSPORT = "per_channel"
KAPPA = 3.0
FOOD_SENSE_ON = 10.0
FOOD_SPLIT = (0.7, 0.3)          # (share of total food on S0, on S1) -- as pair fixture
SHIFTS = [(1, 0), (0, 1), (1, 1), (2, 3)]
MASS_DRIFT_LIMIT = 1e-12
MARGIN_FLOOR = 1e-12
MARGIN_X_NOISE = 20.0
N_TORUS = 128
M_BLOCK = 4                      # P is M_BLOCK x M_BLOCK
Q_SIZE = 4                       # Q is Q_SIZE x Q_SIZE blocks, antiperiod H_ANTI
H_ANTI = (2, 0)
L_TILE = M_BLOCK * Q_SIZE        # fundamental tile 16 x 16; 16 | 128
N_SPOT = 64                      # random full-torus (d, e) spot checks (seeded)
SPOT_SEED = 20261219
OUT = HERE / "results" / "raw.json"


def log(*a) -> None:
    print(*a, flush=True)


# ------------------------------ geometry helpers ------------------------------
def d4_images(a: np.ndarray):
    """The 8 dihedral images of a square array (index 0 = identity)."""
    out = []
    for t in (a, a.T):
        for k in range(4):
            out.append(np.rot90(t, k))
    return out


def torus_orbit_keys(s: np.ndarray) -> set[bytes]:
    """All images of a signed square torus field under translations x D4 x sign."""
    L = s.shape[0]
    keys = set()
    for g in d4_images(s):
        for sg in (1, -1):
            for ty in range(L):
                for tx in range(L):
                    keys.add(np.ascontiguousarray(
                        sg * np.roll(g, (ty, tx), axis=(0, 1))).astype(np.int8).tobytes())
    return keys


def congruent(a: np.ndarray, b: np.ndarray) -> bool:
    return np.ascontiguousarray(b).astype(np.int8).tobytes() in torus_orbit_keys(a)


def p_nonsymmetric(P: np.ndarray) -> bool:
    """No nontrivial dihedral symmetry of the m x m patch (about its centre)."""
    return all(not np.array_equal(g, P) for g in d4_images(P)[1:])


def q_nonsymmetric(Q: np.ndarray) -> bool:
    """No nontrivial dihedral element g with g(Q) = +/- translate(Q) on the Q torus."""
    imgs = d4_images(Q)
    orbit = set()
    for sg in (1, -1):
        for ty in range(Q.shape[0]):
            for tx in range(Q.shape[1]):
                orbit.add((sg * np.roll(Q, (ty, tx), axis=(0, 1))).astype(np.int8).tobytes())
    return all(g.astype(np.int8).tobytes() not in orbit for g in imgs[1:])


def q_from_index(q: int) -> np.ndarray:
    half = H_ANTI[0]
    bits = [(q >> k) & 1 for k in range(half * Q_SIZE)]
    top = np.array([1 - 2 * b for b in bits], dtype=np.int64).reshape(half, Q_SIZE)
    return np.concatenate([top, -top], axis=0)


def p_from_index(p: int) -> np.ndarray:
    bits = [(p >> k) & 1 for k in range(M_BLOCK * M_BLOCK)]
    return np.array([1 - 2 * b for b in bits], dtype=np.int64).reshape(M_BLOCK, M_BLOCK)


def field(Q: np.ndarray, P: np.ndarray) -> np.ndarray:
    """s(m*b + i) = Q(b) P(i) on the L x L tile."""
    return np.kron(Q, P)


def quad_shapes():
    win = [(dy, dx) for dy in range(4) for dx in range(4) if (dy, dx) != (0, 0)]
    return list(itertools.combinations(win, 3))


def quad_counts(B: np.ndarray, shapes) -> list[int]:
    out = []
    for a, b, c in shapes:
        v = B & np.roll(B, (-a[0], -a[1]), (0, 1)) & np.roll(B, (-b[0], -b[1]), (0, 1)) \
            & np.roll(B, (-c[0], -c[1]), (0, 1))
        out.append(int(np.count_nonzero(v)))
    return out


def select_pair():
    """FROZEN geometric rule: first (q, p) in order q = 0..255 (outer), p = 0..65535
    such that Q is antiperiodic (by construction) and nonsymmetric, P is
    nonsymmetric, P != reversed P, X and Y are noncongruent under torus translations
    x D4 x complement, and at least one four-site 1111 count (window 4x4) differs."""
    shapes = quad_shapes()
    for q in range(1 << (H_ANTI[0] * Q_SIZE)):
        Q = q_from_index(q)
        if not q_nonsymmetric(Q):
            continue
        for p in range(1 << (M_BLOCK * M_BLOCK)):
            P = p_from_index(p)
            if not p_nonsymmetric(P):
                continue
            Pr = P[::-1, ::-1]
            sx, sy = field(Q, P), field(Q, Pr)
            if congruent(sx, sy):
                continue
            if quad_counts(sx > 0, shapes) == quad_counts(sy > 0, shapes):
                continue
            return q, p, Q, P, Pr
    raise RuntimeError("no pair satisfies the frozen geometric rule")


def triple_tables(B: np.ndarray) -> np.ndarray:
    """counts[d, e, k] for every ordered offset pair (d, e) on the tile (flattened
    offsets, repeated positions included), k = 4*B(z) + 2*B(z+d) + B(z+e)."""
    L = B.shape[0]
    yy, xx = np.divmod(np.arange(L * L), L)
    add = ((yy[:, None] + yy[None, :]) % L) * L + (xx[:, None] + xx[None, :]) % L  # [z, d]
    b = B.reshape(-1).astype(np.uint8)
    bd = b[add]                                  # [z, d] = B(z+d)
    code = (4 * b[None, None, :] + 2 * bd.T[:, None, :] + bd.T[None, :, :]).astype(np.uint8)
    return np.stack([(code == k).sum(-1, dtype=np.int64) for k in range(8)], axis=-1)


def triple_full(B: np.ndarray, d, e) -> list[int]:
    S1 = np.roll(B, (-d[0], -d[1]), (0, 1)).astype(np.int64)
    S2 = np.roll(B, (-e[0], -e[1]), (0, 1)).astype(np.int64)
    code = 4 * B.astype(np.int64) + 2 * S1 + S2
    return np.bincount(code.reshape(-1), minlength=8).tolist()


def digest(a: np.ndarray) -> str:
    return hashlib.sha256(np.ascontiguousarray(a).tobytes()).hexdigest()


def git_info() -> dict:
    def g(*args):
        return subprocess.run(["git", *args], cwd=ROOT, capture_output=True,
                              text=True).stdout.strip()
    return {"sha": g("rev-parse", "HEAD"), "dirty": bool(g("status", "--porcelain"))}


# --------------------------------- geometry gates ---------------------------------
def geometry(gates: dict, rec: dict):
    t0 = time.time()
    q, p, Q, P, Pr = select_pair()
    sx, sy = field(Q, P), field(Q, Pr)
    TX, TY = sx > 0, sy > 0
    reps = N_TORUS // L_TILE
    Bx, By = np.tile(TX, (reps, reps)), np.tile(TY, (reps, reps))
    log(f"selected q={q} p={p} ({time.time() - t0:.1f}s)\nQ=\n{Q}\nP=\n{P}")
    log(f"X tile (1=S1):\n{TX.astype(int)}\nY tile:\n{TY.astype(int)}")

    # g1: exact 8-bin equality for every (d, e) on the fundamental tile
    tx, ty = triple_tables(TX), triple_tables(TY)
    n_pairs = tx.shape[0] * tx.shape[1]
    mism = int(np.count_nonzero((tx != ty).any(-1)))
    gates["g1_tile_triple_equality"] = mism == 0 and n_pairs == L_TILE ** 4
    log(f"g1 tile triple equality: {n_pairs} (d,e) pairs, {mism} mismatches")

    # g2: lifting -- full fields are exact tilings of the tile (so full-torus counts
    # are (128/L)^2 x tile counts), plus a seeded full-torus brute-force spot check
    lift = (np.array_equal(Bx, np.tile(Bx[:L_TILE, :L_TILE], (reps, reps)))
            and np.array_equal(By, np.tile(By[:L_TILE, :L_TILE], (reps, reps)))
            and np.array_equal(Bx, np.roll(Bx, L_TILE, 0))
            and np.array_equal(Bx, np.roll(Bx, L_TILE, 1))
            and np.array_equal(By, np.roll(By, L_TILE, 0))
            and np.array_equal(By, np.roll(By, L_TILE, 1)))
    rng = np.random.default_rng(SPOT_SEED)
    spots = [((0, 0), (0, 0)), ((0, 5), (0, 5)), ((3, 0), (0, 0)), ((127, 1), (64, 64))]
    spots += [(tuple(int(v) for v in rng.integers(0, N_TORUS, 2)),
               tuple(int(v) for v in rng.integers(0, N_TORUS, 2))) for _ in range(N_SPOT)]
    spot_bad = 0
    for d, e in spots:
        fx, fy = triple_full(Bx, d, e), triple_full(By, d, e)
        di = (d[0] % L_TILE) * L_TILE + d[1] % L_TILE
        ei = (e[0] % L_TILE) * L_TILE + e[1] % L_TILE
        pred = (tx[di, ei] * reps * reps).tolist()
        spot_bad += int(fx != fy or fx != pred)
    gates["g2_lift_to_torus"] = bool(lift and spot_bad == 0)
    log(f"g2 lifting: tiles exact={lift}, {len(spots)} full-torus spot checks, "
        f"{spot_bad} bad")

    # g3: checker controls (translation passes; broken match flagged)
    T_shift = np.roll(TX, (3, 7), (0, 1))
    mm_shift = int(np.count_nonzero((triple_tables(T_shift) != tx).any(-1)))
    Tbad = TY.copy()
    Tbad[5, 9] = ~Tbad[5, 9]
    mm_bad = int(np.count_nonzero((triple_tables(Tbad) != tx).any(-1)))
    # structural control: same P vs reversed P but Q replaced by a NON-antiperiodic
    # grid (Q with second half not negated) -- reported, expected to break triples
    Q0 = np.concatenate([Q[:H_ANTI[0]], Q[:H_ANTI[0]] * np.array([[1, 1, 1, -1]])], 0)
    t0x, t0y = triple_tables(field(Q0, P) > 0), triple_tables(field(Q0, Pr) > 0)
    mm_q0 = int(np.count_nonzero((t0x != t0y).any(-1)))
    # pair-level for Q0 (subset d == e or e == 0) for the record
    gates["g3_checker_controls"] = bool(mm_shift == 0 and mm_bad > 0)
    log(f"g3 controls: translation mismatches={mm_shift}, broken-match mismatches="
        f"{mm_bad}, non-antiperiodic-Q control mismatches={mm_q0}")

    # g4: noncongruent (translations x D4 x complement) & four-site count differs;
    # congruence checker non-vacuous: both-factors-reversed (global 180) and
    # complement of X must be detected as congruent
    noncong = not congruent(sx, sy)
    both_rev = field(Q[::-1, ::-1], Pr)
    chk = congruent(sx, both_rev) and congruent(sx, -sx) and congruent(sx, np.roll(sx, (1, 2), (0, 1)))
    shapes = quad_shapes()
    qx, qy = quad_counts(TX, shapes), quad_counts(TY, shapes)
    qdiff = [{"shape": [list(a) for a in shapes[i]], "X_1111": qx[i], "Y_1111": qy[i]}
             for i in range(len(shapes)) if qx[i] != qy[i]]
    gates["g4_noncongruent_and_quad_differs"] = bool(noncong and chk and qdiff)
    log(f"g4 noncongruent={noncong}, congruence-checker controls={chk}, "
        f"four-site shapes differing: {len(qdiff)}/{len(shapes)} "
        f"(first {qdiff[:2]})")

    rec["triple_statistics"] = {
        "q_index": q, "p_index": p, "Q": Q.tolist(), "P": P.tolist(),
        "P_reversed": Pr.tolist(), "H_anti": list(H_ANTI), "L_tile": L_TILE,
        "X_tile": TX.astype(int).tolist(), "Y_tile": TY.astype(int).tolist(),
        "tile_pairs_checked": n_pairs, "tile_mismatches": mism,
        "tile_table_digest_X": digest(tx), "tile_table_digest_Y": digest(ty),
        "sample_rows": [{"d": [0, 1], "e": [1, 0],
                         "X": tx[1, L_TILE].tolist(), "Y": ty[1, L_TILE].tolist()},
                        {"d": [0, 0], "e": [0, 0], "X": tx[0, 0].tolist(),
                         "Y": ty[0, 0].tolist()}],
        "lift_tiles_exact": lift, "spot_checks": len(spots), "spot_bad": spot_bad,
        "translation_control_mismatches": mm_shift,
        "broken_match_control_mismatches": mm_bad,
        "nonantiperiodic_Q_control_mismatches": mm_q0, "Q0": Q0.tolist(),
        "noncongruent": noncong, "congruence_checker_controls": chk,
        "quad_shapes": len(shapes), "quad_differing": len(qdiff), "quad_examples": qdiff[:5],
        "density_X": float(Bx.mean()), "density_Y": float(By.mean()),
    }
    return Bx, By


# ------------------------------------ main -------------------------------------
def main() -> int:
    t_start = time.time()
    gates: dict[str, bool] = {}
    rec: dict = {"schema": "triple-blind-one-step/1"}
    Bx, By = geometry(gates, rec)
    if "--geometry-only" in sys.argv:
        log(f"geometry-only: gates={gates}")
        return 0 if all(gates.values()) else 2

    import jax
    import jax.numpy as jnp
    from engine import nutrient as nu
    from scripts.food_selection import build_run

    log("# engine configuration (documented parameters)")
    run = build_run(SPECIES, SEED, "treat", True, TRANSPORT, KAPPA, FOOD_SENSE_ON)
    cfg, p, food, bank, u = run.cfg, run.p, run.food, run.w.bank, run.u
    assert cfg.size == N_TORUS and cfg.genome_transport == TRANSPORT
    assert cfg.repulsion_kappa == KAPPA and cfg.food_sense == FOOD_SENSE_ON
    assert cfg.advect_genome and cfg.genome_dim == 9
    assert float(np.asarray(run.w.light).sum()) == 0.0, "light must be zero"
    light = jnp.zeros((cfg.size, cfg.size))
    off_cfg = dataclasses.replace(cfg, food_sense=0.0)

    # site types: identical to the pair fixture
    mix = np.random.default_rng(1000 + SEED).uniform(0.4, 1.0, size=cfg.channels)
    peak = float(run.data["spawn_peak"])
    S1_A = peak * mix
    S0_A = np.full(cfg.channels, food.threshold / cfg.channels)
    S1_G = np.concatenate([u, [1.0]])
    S0_G = np.concatenate([-u, [-1.0]])
    atot = float(S0_A.sum() + S1_A.sum())
    S0_F, S1_F = FOOD_SPLIT[0] * atot, FOOD_SPLIT[1] * atot

    def build(B):
        A = np.where(B[None], S1_A[:, None, None], S0_A[:, None, None])
        G = np.where(B[None], S1_G[:, None, None], S0_G[:, None, None])
        F = np.where(B, S1_F, S0_F)
        return A, G, F

    XA, XG, XF = build(Bx)
    YA, YG, YF = build(By)
    reps = N_TORUS // L_TILE
    ok5 = True
    for A, G, F in ((XA, XG, XF), (YA, YG, YF)):
        ok5 &= np.array_equal(A, np.tile(A[:, :L_TILE, :L_TILE], (1, reps, reps)))
        ok5 &= np.array_equal(G, np.tile(G[:, :L_TILE, :L_TILE], (1, reps, reps)))
        ok5 &= np.array_equal(F, np.tile(F[:L_TILE, :L_TILE], (reps, reps)))
    for A in (XA, YA):
        for c in range(cfg.channels):
            ok5 &= set(np.unique(A[c])) == {S0_A[c], S1_A[c]}
    for G in (XG, YG):
        for k in range(cfg.genome_dim):
            ok5 &= set(np.unique(G[k])) == {S0_G[k], S1_G[k]}
    for F in (XF, YF):
        ok5 &= set(np.unique(F)) == {S0_F, S1_F}
    distinct = (not np.array_equal(S0_A, S1_A) and not np.array_equal(S0_G, S1_G)
                and S0_F != S1_F)
    gates["g5_construction"] = bool(ok5 and distinct)
    log(f"g5 construction: {gates['g5_construction']}")

    log("# engine one-step measurement (JAX CPU, float64)")

    def step(A, G, F, cfg_):
        A2, G2, F2, eaten, decayed = nu.rollout_logged(
            jnp.asarray(A), jnp.asarray(G), jnp.asarray(F), light, p, bank, cfg_, food, 1)
        return (float(eaten), float(decayed), np.asarray(A2), np.asarray(G2), np.asarray(F2))

    meas: dict = {}
    ftot = {"X": float(XF.sum()), "Y": float(YF.sum())}
    total0 = {"X": float(XA.sum() + XF.sum()), "Y": float(YA.sum() + YF.sum())}

    def run_arm(name, A, G, F, cfg_):
        t = time.time()
        eaten, decayed, A2, G2, F2 = step(A, G, F, cfg_)
        fin = bool(np.isfinite(A2).all() and np.isfinite(G2).all() and np.isfinite(F2).all()
                   and np.isfinite(eaten) and np.isfinite(decayed))
        meas[name] = {
            "eaten": eaten, "decayed": decayed, "eaten_frac": eaten / ftot[name[0]],
            "finite": fin, "digest_A2": digest(A2), "digest_G2": digest(G2),
            "digest_F2": digest(F2), "total_after": float(A2.sum() + F2.sum()),
            "mass_drift": abs(float(A2.sum() + F2.sum()) - total0[name[0]]) / total0[name[0]],
            "wall": time.time() - t,
        }
        return meas[name]

    fx_on = run_arm("X_on", XA, XG, XF, cfg)["eaten_frac"]
    fx_off = run_arm("X_off", XA, XG, XF, off_cfg)["eaten_frac"]
    fy_on = run_arm("Y_on", YA, YG, YF, cfg)["eaten_frac"]
    fy_off = run_arm("Y_off", YA, YG, YF, off_cfg)["eaten_frac"]
    gates["g7_finite"] = all(meas[k]["finite"] for k in meas)
    gates["g8_conservation"] = all(meas[k]["mass_drift"] < MASS_DRIFT_LIMIT for k in meas)
    gates["g10_eaten_bounds"] = all(0.0 <= meas[k]["eaten"] <= ftot[k[0]] * (1 + 1e-12)
                                    for k in meas)
    log(f"eaten_frac  X_on={fx_on:.17g}  X_off={fx_off:.17g}")
    log(f"eaten_frac  Y_on={fy_on:.17g}  Y_off={fy_off:.17g}")

    rep = run_arm("X_on_repeat", XA, XG, XF, cfg)
    gates["g6_determinism"] = bool(all(rep[k] == meas["X_on"][k] for k in
                                       ("eaten", "decayed", "digest_A2", "digest_G2",
                                        "digest_F2")))
    trans = []
    for s in SHIFTS:
        As, Gs, Fs = (np.roll(XA, s, axis=(1, 2)), np.roll(XG, s, axis=(1, 2)),
                      np.roll(XF, s, axis=(0, 1)))
        f_on = run_arm(f"Xs{s}_on", As, Gs, Fs, cfg)["eaten_frac"]
        f_off = run_arm(f"Xs{s}_off", As, Gs, Fs, off_cfg)["eaten_frac"]
        trans.append({"shift": list(s), "R": f_on - f_off,
                      "delta_R": (f_on - f_off) - (fx_on - fx_off)})
    gates["g7_finite"] = all(meas[k]["finite"] for k in meas)
    gates["g8_conservation"] = all(meas[k]["mass_drift"] < MASS_DRIFT_LIMIT for k in meas)

    ZF = np.zeros_like(XF)
    e_on = step(XA, XG, ZF, cfg)[0]
    e_off = step(XA, XG, ZF, off_cfg)[0]
    gates["g9_zero_food_noop"] = bool(e_on == 0.0 and e_off == 0.0)
    log(f"g6 determinism={gates['g6_determinism']} g7 finite={gates['g7_finite']} "
        f"g8 conservation={gates['g8_conservation']} (max drift "
        f"{max(meas[k]['mass_drift'] for k in meas):.3g}) g9 no-op={gates['g9_zero_food_noop']} "
        f"g10 bounds={gates['g10_eaten_bounds']}")

    RX, RY = fx_on - fx_off, fy_on - fy_off
    D, D_on = abs(RX - RY), abs(fx_on - fy_on)
    noise_terms = [abs(t["delta_R"]) for t in trans]
    noise_terms.append(abs((meas["X_on_repeat"]["eaten_frac"] - meas["X_off"]["eaten_frac"]) - RX))
    N = max(noise_terms)
    margin = max(MARGIN_FLOOR, MARGIN_X_NOISE * N)
    all_gates = all(gates.values())
    verdict = ("counterexample" if all_gates and D > margin
               else "null" if all_gates else "gate_failure")
    half_gap_bound = max(D - 2.0 * N, 0.0) / 2.0
    log("# precommitted verdict")
    log(f"R(X)={RX:.17g}  R(Y)={RY:.17g}")
    log(f"D=|R(X)-R(Y)|={D:.17g}   noise N={N:.3g}   margin={margin:.3g}")
    log(f"secondary D_on={D_on:.17g}")
    log(f"VERDICT: {verdict}   half-gap lower bound B={half_gap_bound:.17g}")

    rec["meta"] = {
        "host": platform.node(), "affinity": sorted(os.sched_getaffinity(0)),
        "python": sys.version.split()[0], "numpy": np.__version__, "jax": jax.__version__,
        "backend": str(jax.default_backend()), "x64": bool(jax.config.jax_enable_x64),
        "git": git_info(), "wall_seconds": time.time() - t_start,
        "provenance": "Claude Opus 5.5 (Claude subscription), scientist role",
    }
    rec["config"] = {
        "species": SPECIES, "seed": SEED, "arm": "treat", "food_on": True,
        "transport": TRANSPORT, "kappa": KAPPA, "food_sense_on": FOOD_SENSE_ON,
        "food_sense_off": 0.0, "light": "constant zero (asserted)",
        "cfg": dataclasses.asdict(cfg), "food_params": dataclasses.asdict(food),
        "spawn_peak": peak, "channel_mix": mix.tolist(), "steps": 1,
    }
    rec["site_types"] = {
        "binary0_S0": {"A": S0_A.tolist(), "G": S0_G.tolist(), "F": S0_F},
        "binary1_S1": {"A": S1_A.tolist(), "G": S1_G.tolist(), "F": S1_F},
        "food_split": list(FOOD_SPLIT), "total_food": ftot, "total0": total0,
    }
    rec["measurements"] = meas
    rec["translations"] = trans
    rec["zero_food_noop"] = {"eaten_on": e_on, "eaten_off": e_off}
    rec["response"] = {
        "RX": RX, "RY": RY, "D": D, "D_on": D_on, "noise_envelope_N": N, "margin": margin,
        "verdict": verdict, "half_gap_bound": half_gap_bound, "gates": gates,
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(rec, indent=1, sort_keys=True, default=str))
    log(f"raw record: {OUT}")
    return 0 if all_gates else 2


if __name__ == "__main__":
    sys.exit(main())
