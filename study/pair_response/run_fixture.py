"""Precommitted one-step pair-blind fixture for the OSCILLIS food sensor.

Question (PROTOCOL.md, committed before this measurement): do ALL spatial pair
statistics of the full world state determine the food-sensor response, measured
as one actual engine step's eaten fraction with the sensor on minus off?

States X and Y are exact 32x32 tilings of the 4x4 binary tile

    1 1 1 1
    0 1 0 0
    0 1 1 0
    0 1 0 0

and its complement on the 128-torus, with each binary value mapped to one of two
full site types covering every field the engine reads (A channels, genome rows +
lineage tag, food). Both tiles have density 1/2, so X and Y have identical
oriented pair histograms of full site types at every offset (verified by exact
integers on the fundamental cell and by brute force over all 16,384 torus
offsets), while their higher-order statistics differ.

Run (single invocation, one CPU core):

    env -u PYTHONPATH OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 JAX_PLATFORMS=cpu \
        taskset -c 0 <python> study/pair_response/run_fixture.py
"""
from __future__ import annotations

import dataclasses
import hashlib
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

import jax
import jax.numpy as jnp  # noqa: F401  (import order: engine enables x64)

from engine import nutrient as nu
from scripts.food_selection import build_run

# --------------------- fixed configuration (precommitted) ---------------------
SPECIES = "SPECIES_001_OSCILLIS"
SEED = 442                     # OSCILLIS discovery seed (README table)
TRANSPORT = "per_channel"      # docs/GENOME-TRANSPORT-2026-11-10.md
KAPPA = 3.0                    # repulsion on, as in the FOOD-SENSING cells
FOOD_SENSE_ON = 10.0            # sensor gain, docs/FOOD-SENSING-2026-11-16.md
TILE = np.array([[1, 1, 1, 1],
                 [0, 1, 0, 0],
                 [0, 1, 1, 0],
                 [0, 1, 0, 0]], dtype=bool)
FOOD_SPLIT = (0.7, 0.3)        # (share of total food on S0, on S1)
SHIFTS = [(1, 0), (0, 1), (1, 1), (2, 3)]
TRIPLE_OFFSETS = [((0, 1), (0, 2)), ((0, 1), (1, 0)), ((1, 0), (0, 1)),
                  ((1, 1), (0, 1)), ((0, 1), (1, 1))]
MASS_DRIFT_LIMIT = 1e-12
MARGIN_FLOOR = 1e-12
MARGIN_X_NOISE = 20.0
OUT = HERE / "results" / "raw.json"


def log(*a) -> None:
    print(*a, flush=True)


# ------------------------------ integer pair math ------------------------------
def pair_counts(P: np.ndarray, off: tuple[int, int]) -> tuple[int, int, int, int]:
    """(#00, #01, #10, #11) of ordered pairs (P[x], P[x+off]) over the torus."""
    S = np.roll(P, (-off[0], -off[1]), axis=(0, 1))
    return (int(np.count_nonzero(~P & ~S)), int(np.count_nonzero(~P & S)),
            int(np.count_nonzero(P & ~S)), int(np.count_nonzero(P & S)))


def compare(P, Q, offsets, store_rows=False):
    rows, n_mismatch, first = [], 0, None
    for off in offsets:
        cp, cq = pair_counts(P, off), pair_counts(Q, off)
        if store_rows:
            rows.append({"offset": list(off), "X": list(cp), "Y": list(cq)})
        if cp != cq:
            n_mismatch += 1
            if first is None:
                first = list(off)
    return rows, n_mismatch, first


def triple_count(B: np.ndarray, e1, e2) -> int:
    S1 = np.roll(B, (-e1[0], -e1[1]), axis=(0, 1))
    S2 = np.roll(B, (-e2[0], -e2[1]), axis=(0, 1))
    return int(np.count_nonzero(B & S1 & S2))


def digest(a: np.ndarray) -> str:
    return hashlib.sha256(np.ascontiguousarray(a).tobytes()).hexdigest()


def git_info() -> dict:
    def g(*args):
        return subprocess.run(["git", *args], cwd=ROOT, capture_output=True,
                              text=True).stdout.strip()
    return {"sha": g("rev-parse", "HEAD"), "dirty": bool(g("status", "--porcelain"))}


# ------------------------------------ main -------------------------------------
def main() -> int:
    t_start = time.time()
    gates: dict[str, bool] = {}
    rec: dict = {"schema": "pair-blind-one-step/1"}

    log("# engine configuration (documented parameters)")
    run = build_run(SPECIES, SEED, "treat", True, TRANSPORT, KAPPA, FOOD_SENSE_ON)
    cfg, p, food, bank, u = run.cfg, run.p, run.food, run.w.bank, run.u
    assert cfg.size == 128 and cfg.genome_transport == TRANSPORT
    assert cfg.repulsion_kappa == KAPPA and cfg.food_sense == FOOD_SENSE_ON
    assert cfg.advect_genome and cfg.genome_dim == 9
    assert float(np.asarray(run.w.light).sum()) == 0.0, "light must be zero"
    light = jnp.zeros((cfg.size, cfg.size))
    off_cfg = dataclasses.replace(cfg, food_sense=0.0)
    n, reps = cfg.size, cfg.size // 4

    # site types (PROTOCOL.md)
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

    Bx = np.tile(TILE, (reps, reps))
    By = ~Bx
    XA, XG, XF = build(Bx)
    YA, YG, YF = build(By)

    # ---- g5: full-resolution construction checks ----
    ok5 = True
    for A, G, F in ((XA, XG, XF), (YA, YG, YF)):
        ok5 &= np.array_equal(A, np.tile(A[:, :4, :4], (1, reps, reps)))
        ok5 &= np.array_equal(G, np.tile(G[:, :4, :4], (1, reps, reps)))
        ok5 &= np.array_equal(F, np.tile(F[:4, :4], (reps, reps)))
        ok5 &= np.array_equal(A, np.roll(A, 4, axis=(1, 2)))
        ok5 &= np.array_equal(G, np.roll(G, 4, axis=(1, 2)))
        ok5 &= np.array_equal(F, np.roll(F, 4, axis=(0, 1)))
    for A in (XA, YA):      # exactly the two site-type values per field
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
    log(f"g5 construction: {gates['g5_construction']} (distinct site types: {distinct})")

    # ---- g1/g2/g3: pair statistics by exact integers ----
    cell_offs = [(dy, dx) for dy in range(4) for dx in range(4)]
    cell_rows, cell_mm, _ = compare(TILE, ~TILE, cell_offs, store_rows=True)
    gates["g1_cell_pair_equality"] = cell_mm == 0
    log(f"g1 fundamental-cell pair equality (16 offsets): {cell_mm == 0}")

    torus_offs = [(dy, dx) for dy in range(n) for dx in range(n)]
    t_t = time.time()
    _, torus_mm, torus_first = compare(Bx, By, torus_offs)
    gates["g2_torus_pair_equality"] = torus_mm == 0
    log(f"g2 torus pair equality (16384 offsets): {torus_mm == 0} "
        f"({time.time() - t_t:.1f}s)")

    Bbad = Bx.copy()
    Bbad[64, 64] = not Bbad[64, 64]
    Tbad = TILE.copy()
    Tbad[0, 0] = not Tbad[0, 0]
    _, mm_bad_t, _ = compare(Bx, Bbad, cell_offs)
    _, mm_bad_T, _ = compare(TILE, Tbad, cell_offs)
    _, mm_pos, _ = compare(Bx, np.roll(Bx, (1, 0), axis=(0, 1)), cell_offs)
    gates["g3_pair_checker_controls"] = bool(mm_bad_t > 0 and mm_bad_T > 0 and mm_pos == 0)
    log(f"g3 checker controls: broken-pair flagged (cell={mm_bad_T > 0}), "
        f"translation passed ({mm_pos == 0})")

    # ---- g4: the states genuinely differ beyond pairs ----
    triples = []
    for e1, e2 in TRIPLE_OFFSETS:
        tx, ty = triple_count(Bx, e1, e2), triple_count(By, e1, e2)
        triples.append({"offsets": [list(e1), list(e2)], "X_111": tx, "Y_111": ty})
    gates["g4_states_differ"] = bool(
        (not np.array_equal(XA, YA)) and any(t["X_111"] != t["Y_111"] for t in triples))
    log(f"g4 states differ beyond pairs: {gates['g4_states_differ']} "
        f"(111-triples {[ (t['X_111'], t['Y_111']) for t in triples ]})")

    # ---- engine measurement: the 4-way one-step fixture ----
    log("# engine one-step measurement (JAX CPU, float64)")

    def step(A, G, F, cfg_):
        A2, G2, F2, eaten, decayed = nu.rollout_logged(
            jnp.asarray(A), jnp.asarray(G), jnp.asarray(F), light, p, bank,
            cfg_, food, 1)
        return (float(eaten), float(decayed), np.asarray(A2), np.asarray(G2),
                np.asarray(F2))

    meas: dict = {}
    fracs: dict = {}
    ftot = {"X": float(XF.sum()), "Y": float(YF.sum())}
    total0 = {"X": float(XA.sum() + XF.sum()), "Y": float(YA.sum() + YF.sum())}

    def run_arm(name, A, G, F, cfg_):
        t = time.time()
        eaten, decayed, A2, G2, F2 = step(A, G, F, cfg_)
        fin = bool(np.isfinite(A2).all() and np.isfinite(G2).all()
                   and np.isfinite(F2).all() and np.isfinite(eaten)
                   and np.isfinite(decayed))
        meas[name] = {
            "eaten": eaten, "decayed": decayed, "eaten_frac": eaten / ftot[name[0]],
            "finite": fin,
            "digest_A2": digest(A2), "digest_G2": digest(G2), "digest_F2": digest(F2),
            "total_after": float(A2.sum() + F2.sum()),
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
    gates["g10_eaten_bounds"] = all(
        0.0 <= meas[k]["eaten"] <= ftot[k[0]] * (1 + 1e-12) for k in meas)
    log(f"eaten_frac  X_on={fx_on:.17g}  X_off={fx_off:.17g}")
    log(f"eaten_frac  Y_on={fy_on:.17g}  Y_off={fy_off:.17g}")
    log(f"g7 finite={gates['g7_finite']} g8 conservation="
        f"{gates['g8_conservation']} (max drift "
        f"{max(meas[k]['mass_drift'] for k in meas):.3g}) g10 bounds={gates['g10_eaten_bounds']}")

    # g6: determinism — repeat X_on, require bit-identical arrays
    rep = run_arm("X_on_repeat", XA, XG, XF, cfg)
    gates["g6_determinism"] = bool(
        rep["eaten"] == meas["X_on"]["eaten"]
        and rep["decayed"] == meas["X_on"]["decayed"]
        and rep["digest_A2"] == meas["X_on"]["digest_A2"]
        and rep["digest_G2"] == meas["X_on"]["digest_G2"]
        and rep["digest_F2"] == meas["X_on"]["digest_F2"])
    log(f"g6 bit-exact determinism: {gates['g6_determinism']}")

    # translation controls (noise envelope)
    trans = []
    for s in SHIFTS:
        As = np.roll(XA, s, axis=(1, 2))
        Gs = np.roll(XG, s, axis=(1, 2))
        Fs = np.roll(XF, s, axis=(0, 1))
        f_on = run_arm(f"Xs{s}_on", As, Gs, Fs, cfg)["eaten_frac"]
        f_off = run_arm(f"Xs{s}_off", As, Gs, Fs, off_cfg)["eaten_frac"]
        trans.append({"shift": list(s), "R": f_on - f_off,
                      "delta_R": (f_on - f_off) - (fx_on - fx_off)})

    # g9: zero-food no-op — eaten must be exactly 0.0 in both arms
    ZF = np.zeros_like(XF)
    e_on, _, _, _, _ = step(XA, XG, ZF, cfg)
    e_off, _, _, _, _ = step(XA, XG, ZF, off_cfg)
    gates["g9_zero_food_noop"] = bool(e_on == 0.0 and e_off == 0.0)
    log(f"g9 zero-food no-op: {gates['g9_zero_food_noop']} "
        f"(eaten on={e_on!r}, off={e_off!r})")

    # ---- response and precommitted decision rule ----
    RX, RY = fx_on - fx_off, fy_on - fy_off
    D = abs(RX - RY)
    D_on = abs(fx_on - fy_on)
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
    log(f"secondary D_on=|obs(X,on)-obs(Y,on)|={D_on:.17g}")
    log(f"VERDICT: {verdict}   half-gap lower bound B={half_gap_bound:.17g}")

    # ---- raw record ----
    rec["meta"] = {
        "host": platform.node(), "affinity": sorted(os.sched_getaffinity(0)),
        "python": sys.version.split()[0], "numpy": np.__version__,
        "jax": jax.__version__, "backend": jax.default_backend().name
        if hasattr(jax.default_backend(), "name") else str(jax.default_backend()),
        "x64": bool(jax.config.jax_enable_x64), "git": git_info(),
        "wall_seconds": time.time() - t_start,
    }
    rec["config"] = {
        "species": SPECIES, "seed": SEED, "arm": "treat", "food_on": True,
        "transport": TRANSPORT, "kappa": KAPPA, "food_sense_on": FOOD_SENSE_ON,
        "food_sense_off": 0.0, "light": "constant zero (asserted)",
        "cfg": dataclasses.asdict(cfg), "food_params": dataclasses.asdict(food),
        "spawn_radius": float(run.data["spawn_radius"]), "spawn_peak": peak,
        "channel_mix": mix.tolist(),
        "W1f_seed": int(__import__("engine.neural_field", fromlist=["x"]).food_weight_seed(SPECIES)),
        "steps": 1,
    }
    rec["site_types"] = {
        "binary0_S0": {"A": S0_A.tolist(), "G": S0_G.tolist(), "F": S0_F},
        "binary1_S1": {"A": S1_A.tolist(), "G": S1_G.tolist(), "F": S1_F},
        "food_split": list(FOOD_SPLIT),
        "total_body_mass": {"X": float(XA.sum()), "Y": float(YA.sum())},
        "total_food": ftot, "total0": total0,
    }
    rec["pair_statistics"] = {
        "tile": TILE.astype(int).tolist(),
        "cell_table": cell_rows, "cell_mismatches": cell_mm,
        "torus_offsets_checked": len(torus_offs), "torus_mismatches": torus_mm,
        "torus_first_mismatch": torus_first,
        "checker_negative_control": {"flipped_torus_cell_offsets_with_mismatch": mm_bad_t,
                                      "flipped_tile_mismatches": mm_bad_T},
        "checker_positive_control_translation_mismatches": mm_pos,
        "triples_111": triples,
    }
    rec["measurements"] = meas
    rec["translations"] = trans
    rec["zero_food_noop"] = {"eaten_on": e_on, "eaten_off": e_off}
    rec["response"] = {
        "RX": RX, "RY": RY, "D": D, "D_on": D_on, "noise_envelope_N": N,
        "margin": margin, "verdict": verdict,
        "half_gap_bound": half_gap_bound, "half_gap_nominal": D / 2.0,
        "gates": gates,
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(rec, indent=1, sort_keys=True))
    log(f"raw record: {OUT}")
    return 0 if all_gates else 2


if __name__ == "__main__":
    sys.exit(main())
