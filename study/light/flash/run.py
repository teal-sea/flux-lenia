"""Timed uniform flash runner for SYNTH_001.

Usage (from the archive root):
    python -m study.light.flash.run --mode smoke  --out DIR  --workers 6
    python -m study.light.flash.run --mode screen --out DIR  --workers 6

Workers are pinned BEFORE JAX import: thread env vars are set at module
import (the only top-level side effect), JAX is imported lazily inside each
single-threaded worker process, and all cases share ONE compiled chunked
rollout (chunk length, world size and channel counts never vary, so there is
no per-case recompilation).
"""

from __future__ import annotations

import os

# ---- pin one thread per worker before anything can import a BLAS/JAX ----
for _v in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS",
           "NUMEXPR_NUM_THREADS", "VECLIB_MAXIMUM_THREADS"):
    os.environ.setdefault(_v, "1")
os.environ.setdefault("JAX_PLATFORMS", "cpu")

import argparse
import concurrent.futures as cf
import json
import multiprocessing as mp
import sys
import time
import traceback

from study.light.flash import common as C

_CHUNK_STATE = {}


# ================================================================ rollout
def _build_chunk(nf, cfg, params, bank):
    """One jitted chunked rollout, reused for every case and phase.

    Carries mass A (3,H,W), the uniform SYNTH_001 genome Gf, a neutral
    2-channel dye D and per-dye centroid accumulators.

    Label transport (per-channel conservative): the dye rides the ACTUAL
    mass. Each step, D is converted to neutral per-cell fractions F = D / A_tot
    and advected by nf.reintegrate on the real A with the engine's exact
    per-channel genome scheme (fractions are never a dynamics input). The
    label mass of each body is conserved exactly, the per-site dye sum equals
    the real mass, and the scheme is invariant to swapping the two labels.
    Preflight checks all three; per-run dye conservation is re-checked from
    the recorded series by the scorer.
    """
    import dataclasses

    import jax
    import jax.numpy as jnp

    n = cfg.size
    yy = jnp.arange(n, dtype=jnp.float64)[:, None]
    xx = jnp.arange(n, dtype=jnp.float64)[None, :]
    cfg_pc = dataclasses.replace(cfg, advect_genome=True,
                                 genome_transport="per_channel")

    def _cent(dch, prev_theta, acc):
        """Circular (angle-domain) centroid: exact under torus wrap. The
        unwrapped accumulator advances by the principal angle delta, so a
        body straddling the seam produces no spurious jump."""
        k = (2.0 * jnp.pi) / n
        th_y = jnp.atan2(jnp.sum(dch * jnp.sin(k * yy)),
                         jnp.sum(dch * jnp.cos(k * yy)) + 1e-30)
        th_x = jnp.atan2(jnp.sum(dch * jnp.sin(k * xx)),
                         jnp.sum(dch * jnp.cos(k * xx)) + 1e-30)
        ok = jnp.sum(dch) > 1e-12
        d_th = th_y - prev_theta[0]
        d_th = d_th - 2.0 * jnp.pi * jnp.round(d_th / (2.0 * jnp.pi))
        delta_y = jnp.where(ok, d_th / k, 0.0)
        d_th = th_x - prev_theta[1]
        d_th = d_th - 2.0 * jnp.pi * jnp.round(d_th / (2.0 * jnp.pi))
        delta_x = jnp.where(ok, d_th / k, 0.0)
        theta = jnp.stack([th_y, th_x])
        return theta, acc + jnp.stack([delta_y, delta_x]), jnp.sum(dch)

    def _rg(dch, theta):
        """Radius of gyration about the circular centroid (wrap-safe)."""
        k = (2.0 * jnp.pi) / n
        cy, cx = theta[0] / k, theta[1] / k
        m = jnp.sum(dch)
        ry = ((yy - cy + n // 2) % n) - n // 2
        rx = ((xx - cx + n // 2) % n) - n // 2
        return jnp.sqrt(jnp.sum(dch * (ry ** 2 + rx ** 2)) / (m + 1e-30))

    def body(carry, amp_t):
        A, Gf, D, raw, acc = carry
        light = jnp.full((n, n), amp_t)      # uniform: no direction, timing only
        A2, Gf2, dy, dx = nf.step(A, Gf, light, params, bank, cfg)
        Atot = jnp.sum(A, axis=0)
        has = Atot > 1e-30
        F = jnp.where(has[None], D / jnp.where(has, Atot, 1.0)[None], 0.0)
        _, F2 = nf.reintegrate(A, F, dy, dx, cfg_pc)   # on the ACTUAL mass
        Atot2 = jnp.sum(A2, axis=0)
        has2 = Atot2 > 1e-12
        D2 = jnp.where(has2[None], F2 * Atot2[None], 0.0)
        raw0, acc0, m0 = _cent(D2[0], raw[0], acc[0])
        raw1, acc1, m1 = _cent(D2[1], raw[1], acc[1])
        # stacked FIELD-LAST: scan yields (CHUNK, 9), not a tuple of 9
        out = jnp.stack([jnp.sum(A2), m0, m1, _rg(D2[0], raw0), _rg(D2[1], raw1),
                         acc0[0], acc0[1], acc1[0], acc1[1]])
        return (A2, Gf2, D2, jnp.stack([raw0, raw1]),
                jnp.stack([acc0, acc1])), out

    @jax.jit
    def chunk(A, Gf, D, raw, acc, amp_seq):
        return jax.lax.scan(body, (A, Gf, D, raw, acc), amp_seq)

    return chunk


# ================================================================ case setup
def _init_engine():
    """Import numpy and the engine in the worker process (env already pinned
    at module import, BEFORE this call imports JAX)."""
    global np, nf
    import numpy as np
    sys.path.insert(0, os.getcwd())  # archive root for the `engine` package
    import engine.neural_field as nf
    return np, nf


def _pin_cpu(cpu):
    """Pin THIS worker to one core before JAX is imported."""
    if cpu is None:
        return
    try:
        os.sched_setaffinity(0, {int(cpu)})
    except (AttributeError, OSError) as e:
        print(f"[worker] cpu pin skipped: {e}", flush=True)


def _spawn(cfg_w, cy, cx, genome, seed):
    """SYNTH_001 spawn parameters from its genome JSON, frozen."""
    cfg_w.spawn(cy, cx, genome, radius=20.0, peak=1.2, noise=0.25, seed=seed)


def _make_initial(case):
    """Deterministic initial state for one case. Every arm of a start is
    built from the same seeds, so the initial arrays are identical (the
    scorer verifies this by digest)."""
    np, nf = _init_engine()
    w = nf.World.from_json(json.load(open(C.SYNTH001_PATH)))
    cfg = w.cfg
    genome = np.zeros(cfg.genome_dim)   # weight-space species: uniform Gf
    D = np.zeros((2, cfg.size, cfg.size))
    if case.kind == "solitary":
        _spawn(w, case.seeds["cy"], case.seeds["cx"], genome,
               case.seeds["seed"])
        D[0] = np.asarray(w.A).sum(axis=0)
        amp = C.amp_schedule(
            case.horizon, case.arm,
            onset=case.schedule[0] if case.schedule else None,
            dur=case.schedule[1] if case.schedule else C.FLASH_DUR)
        phases = [("recorded", case.horizon, amp)]
    else:
        _spawn(w, C.PAIR_A[0], C.PAIR_A[1], genome, case.seeds["seed_a"])
        D[0] = np.asarray(w.A).sum(axis=0)
        pre_t = int(case.seeds["pre_t"])
        phases = [("pre", pre_t, np.zeros(pre_t))]
        arm = "flash" if case.arm == "pair_flash" else "dark"
        amp = C.amp_schedule(
            case.horizon, arm,
            onset=case.schedule[0] if case.schedule else None,
            dur=case.schedule[1] if case.schedule else C.FLASH_DUR)
        phases.append(("recorded", case.horizon, amp))
    return w, cfg, D, phases


def _spawn_b_into(w, D):
    """Drop copy B into the live dish: shared field, neutral per-body label."""
    np, nf = _init_engine()
    genome = np.zeros(w.cfg.genome_dim)
    old = np.asarray(w.A).sum(axis=0)
    _spawn(w, C.PAIR_B[0], C.PAIR_B[1], genome, C.PAIR_SEED_B)
    new = np.asarray(w.A).sum(axis=0)
    D = D.copy()
    D[1] = np.clip(new - old, 0.0, None)       # label of B's matter
    D[0] = np.asarray(w.A).sum(axis=0) - D[1]  # label of A's matter
    return D


def _frame(A, D, step):
    """RGB frame: red = dye0, green = dye1, blue = mass (display + fission)."""
    a = np.asarray(A).sum(axis=0)
    img = np.zeros((a.shape[0], a.shape[1], 3), dtype=np.uint8)
    img[..., 2] = np.clip(a * (255.0 / max(a.max(), 1e-9)), 0, 255)
    for ch, col in ((np.asarray(D[0]), 0), (np.asarray(D[1]), 1)):
        img[..., col] = np.clip(ch * (255.0 / max(ch.max(), 1e-9)), 0, 255)
    return (step, img)


# ================================================================ one case
def run_case(case, mode, out_dir):
    import jax.numpy as jnp

    w, cfg, D0, phases = _make_initial(case)
    if "chunk" not in _CHUNK_STATE:
        _CHUNK_STATE["chunk"] = _build_chunk(nf, cfg, w.params, w.bank)
    chunk = _CHUNK_STATE["chunk"]

    t0 = time.time()
    A, Gf, D = w.A, w.Gf, jnp.asarray(D0)
    raw = jnp.zeros((2, 2))
    acc = jnp.zeros((2, 2))
    rows, frames = [], []
    mass0 = float(jnp.sum(A))
    dye_m0 = (float(D0[0].sum()), float(D0[1].sum()))
    pair_meta = None
    gstep = 0

    for name, steps, amp_seq in phases:
        assert steps % C.CHUNK == 0, (name, steps)
        if name == "recorded":
            A0_rec, D0_rec = np.asarray(A), np.asarray(D)
            mass0 = float(jnp.sum(A))
            dye_m0 = (float(D0_rec[0].sum()), float(D0_rec[1].sum()))
            frames.append(_frame(A, D, 0))
        for ci in range(steps // C.CHUNK):
            sl = jnp.asarray(amp_seq[ci * C.CHUNK:(ci + 1) * C.CHUNK])
            (A, Gf, D, raw, acc), out = chunk(A, Gf, D, raw, acc, sl)
            gstart = gstep + 1
            gstep += C.CHUNK
            if name != "recorded":
                continue
            ys = np.asarray(out)                       # (CHUNK, 9), field-last
            assert ys.shape == (C.CHUNK, C.N_SERIES - 1), \
                f"scan output shape {ys.shape}"
            ts = np.arange(gstart, gstep + 1)
            sel = ts % C.SAMPLE_EVERY == 0
            for tt, yy in zip(ts[sel], ys[sel]):
                rows.append(np.concatenate([[float(tt)], yy]))
            if gstep % C.FRAME_EVERY == 0:
                frames.append(_frame(A, D, gstep))
        if name == "pre":
            # copy B enters the live shared dish at the phase boundary
            w.A, w.Gf = A, Gf
            D_np = _spawn_b_into(w, np.asarray(D))
            A, Gf, D = w.A, w.Gf, jnp.asarray(D_np)
            pair_meta = {
                "A_digest": C.digest_array(np.asarray(A)),
                "D_digest": C.digest_array(D_np),
                "mass": float(jnp.sum(A)),
                "dye_mass": [float(D_np[0].sum()), float(D_np[1].sum())],
            }
            raw = jnp.zeros((2, 2))
            acc = jnp.zeros((2, 2))
            gstep = 0

    # sample rows: only every SAMPLE_EVERY-th step (plus the last one)
    ser = []
    for i, r in enumerate(rows):
        if r[0] % C.SAMPLE_EVERY == 0:
            ser.append(r)
    ser = np.asarray(ser, dtype=np.float64)

    init = {"A0": A0_rec, "D0": D0_rec}
    meta = {
        "case_id": case.case_id, "kind": case.kind, "start_id": case.start_id,
        "arm": case.arm, "schedule": list(case.schedule), "seeds": case.seeds,
        "horizon": case.horizon, "mode": mode, "amp": C.AMP,
        "chunk": C.CHUNK, "sample_every": C.SAMPLE_EVERY,
        "frame_every": C.FRAME_EVERY, "measure_window": C.MEASURE_WINDOW,
        "dye_scheme": "per_channel_fractions",
        "frame_steps": [f[0] for f in frames],
        "mass_0": mass0, "dye_mass_0": list(dye_m0),
        "init_A_digest": C.digest_array(init["A0"]),
        "init_D_digest": C.digest_array(init["D0"]),
        "pair_boundary": pair_meta,
        "input_sha256": {
            "synth001": C.sha256_file(C.SYNTH001_PATH),
            "roster": C.sha256_file(C.ROSTER_PATH),
            "engine_neural_field": C.sha256_file(C.ENGINE_PATH),
        },
        "wall_s": round(time.time() - t0, 3),
    }
    C.write_case(out_dir, case.case_id, meta, ser, init, frames)
    print(f"[case] {case.case_id} done wall={meta['wall_s']}s", flush=True)
    return {"case_id": case.case_id, "wall_s": meta["wall_s"]}


def _worker_main(case_ids, mode, out_dir, cpu=None):
    _pin_cpu(cpu)          # before _init_engine imports JAX
    _init_engine()
    table = {c.case_id: c for c in C.case_table(mode)}
    return [run_case(table[cid], mode, out_dir) for cid in case_ids]


# ================================================================ preflight
def _validate_cfg(cfg):
    """Validate the live engine Config (NOT raw JSON keys, which may be
    absent: Config supplies defaults, so cfg is the authority)."""
    assert cfg.size == 128, f"size {cfg.size}"
    assert cfg.channels == 3, f"channels {cfg.channels}"
    assert cfg.genome_dim == 8, f"genome_dim {cfg.genome_dim}"
    assert cfg.food_sense == 0.0, "food must be off"
    assert cfg.advect_genome is False, \
        "SYNTH_001 runs a uniform genome; advection must be off in the engine"


def preflight(mode):
    """Fail loudly before burning the guest: input digests, x64, one chunk of
    real physics with exact label checks (conservation, per-site dye sum vs
    real mass, and invariance to a label swap)."""
    _init_engine()
    import jax
    import jax.numpy as jnp
    assert jax.config.jax_enable_x64, "x64 must be enabled"
    got = C.sha256_file(C.SYNTH001_PATH)
    assert got == C.SYNTH001_SHA256, f"SYNTH001 digest mismatch: {got}"
    got = C.sha256_file(C.ROSTER_PATH)
    assert got == C.ROSTER_SHA256, f"roster digest mismatch: {got}"
    j = json.load(open(C.SYNTH001_PATH))
    assert j["name"] == "SYNTH001"
    # one real dark chunk of the actual species, label-neutral by construction
    case = C.case_table(mode)[0]
    w, cfg, D0, _ = _make_initial(case)
    _validate_cfg(cfg)
    chunk = _build_chunk(nf, cfg, w.params, w.bank)
    _CHUNK_STATE["chunk"] = chunk
    (A, _, D, _, _), out = chunk(
        w.A, w.Gf, jnp.asarray(D0), jnp.zeros((2, 2)),
        jnp.zeros((2, 2)), jnp.zeros(C.CHUNK))
    assert np.asarray(out).shape == (C.CHUNK, C.N_SERIES - 1), \
        f"scan output shape {np.asarray(out).shape}"
    A_np, D_np = np.asarray(A), np.asarray(D)
    assert np.all(np.isfinite(A_np)) and np.all(np.isfinite(D_np)), "nonfinite"
    m0, m1 = float(jnp.sum(w.A)), float(jnp.sum(A))
    assert abs(m1 - m0) / m0 < 1e-10, "mass not conserved in preflight chunk"
    d0, d1 = float(D0.sum()), float(D_np.sum())
    assert abs(d0 - d1) / d0 < 1e-10, "dye not conserved in preflight chunk"
    atot2 = A_np.sum(axis=0)
    per_site = np.abs(D_np.sum(axis=0) - atot2)
    scale = max(atot2.max(), 1.0)
    assert per_site.max() <= 1e-9 * scale, \
        f"per-site dye sum vs real mass: {per_site.max():.2e}"
    # label swap must not touch the dynamics nor the label arithmetic
    (A_sw, _, D_sw, _, _), _ = chunk(
        w.A, w.Gf, jnp.asarray(D0)[::-1], jnp.zeros((2, 2)),
        jnp.zeros((2, 2)), jnp.zeros(C.CHUNK))
    assert np.array_equal(np.asarray(A_sw), A_np), "label leaked into dynamics"
    assert np.array_equal(np.asarray(D_sw), D_np[::-1]), \
        "label transport not swap-invariant"
    print(f"[preflight] ok mass={m1:.6f} dye={d1:.6f} per_site="
          f"{per_site.max():.2e} swap_invariant=True x64=True", flush=True)


# ================================================================ CLI
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=("smoke", "screen"), required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--workers", type=int, default=6)
    a = ap.parse_args()

    os.makedirs(a.out, exist_ok=True)
    if os.listdir(a.out):
        sys.exit(f"refusing non-fresh out dir {a.out}")
    cases = C.case_table(a.mode)

    preflight(a.mode)
    C.write_manifest(a.out, a.mode, cases, {
        "protocol_sha256": C.sha256_file(os.path.join(
            os.path.dirname(os.path.abspath(__file__)), "PROTOCOL.md")),
    })

    t0 = time.time()
    nw = max(1, min(a.workers, 6, len(cases)))
    cpus = sorted(os.sched_getaffinity(0)) if hasattr(os, "sched_getaffinity") \
        else []
    if nw == 1:
        _worker_main([c.case_id for c in cases], a.mode, a.out,
                     cpu=cpus[0] if cpus else None)
    else:
        ctx = mp.get_context("spawn")
        buckets = [[c.case_id for c in cases[i::nw]] for i in range(nw)]
        with cf.ProcessPoolExecutor(max_workers=nw, mp_context=ctx) as ex:
            futs = [ex.submit(_worker_main, b, a.mode, a.out,
                              cpu=cpus[i % len(cpus)] if cpus else None)
                    for i, b in enumerate(buckets) if b]
            for f in futs:
                f.result()
    n_ok = sum(os.path.isfile(os.path.join(a.out, c.case_id, "DONE"))
               for c in cases)
    print(f"[run] mode={a.mode} expected={len(cases)} done={n_ok} "
          f"wall={time.time() - t0:.1f}s", flush=True)
    if n_ok != len(cases):
        sys.exit(2)
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception:
        traceback.print_exc()
        raise
