"""Graft lane runner: blind-host, light-sensitive patch screen.

Executes the frozen protocol encoded in study/light/graft/helpers.py against
the real Flux Lenia engine (engine/neural_field.py, unmodified). The
intervention multiplies the per-cell light input by a gate field transported
with the mass; mass dynamics are the engine's own, expected bit-identical to
the dark control at 0% dose and to the native lamp run at 100% dose.

Usage (from the archive root, on the guest with JAX CPU):
    python -m study.light.graft.run --mode smoke  --out DIR --workers 6
    python -m study.light.graft.run --mode screen --out DIR --workers 6
"""

from __future__ import annotations

# Thread pinning MUST happen before numpy/JAX import anywhere in the process
# tree (spawn workers re-execute this module top-level before touching JAX).
import os

for _v in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS",
           "NUMEXPR_NUM_THREADS", "VECLIB_MAXIMUM_THREADS"):
    os.environ.setdefault(_v, "1")
os.environ.setdefault("XLA_FLAGS", "--xla_cpu_multi_thread_eigen=false")

import argparse  # noqa: E402
import dataclasses  # noqa: E402
import json  # noqa: E402
import multiprocessing  # noqa: E402
import sys  # noqa: E402
import time  # noqa: E402
import traceback  # noqa: E402
from functools import partial  # noqa: E402
from concurrent.futures import ProcessPoolExecutor  # noqa: E402
from pathlib import Path  # noqa: E402

from study.light.graft import helpers as H  # noqa: E402

# ---------------------------------------------------------------------------
# Worker-side engine setup. Everything JAX-heavy is imported lazily and
# cached in the module-global _G so each worker process compiles once and
# reuses the JIT across all of its cases.
# ---------------------------------------------------------------------------

_G: dict = {}


def _load_engine(mode: str) -> dict:
    if "ready" in _G:
        return _G
    import jax
    import numpy as np
    import jax.numpy as jnp
    from engine import neural_field as nf

    data = json.loads((H.ROOT / H.GENOME_REL).read_text())
    cfg = nf.Config(**data["config"])
    if cfg.food_sense != 0.0:
        raise SystemExit("food must be off (species food_sense != 0)")
    p = {k: np.asarray(v, dtype=np.float64) for k, v in data["params"].items()}
    spec = nf.KernelSpec(**data["kernels"])
    pj = nf.params_to_jax(p)
    bank = nf.build_bank(spec, cfg)

    # Spawn exactly as discovery does: centre, zero genome vector, the
    # species' own spawn parameters and seed (all from the genome JSON).
    world = nf.World(cfg, spec, p, seed=H.SPAWN_SEED)
    n = cfg.size
    world.spawn(n / 2, n / 2, np.zeros(cfg.genome_dim),
                radius=H.SPAWN_RADIUS, peak=H.SPAWN_PEAK, seed=H.SPAWN_SEED)
    world.clear_light()

    # Settle in the dark with the engine's own compiled rollout (normal
    # physics, no gate machinery). This snapshot is the single matched start
    # state shared by every arm.
    A = jnp.asarray(np.asarray(world.A))
    Gf = jnp.asarray(np.asarray(world.Gf))
    lamp0 = jnp.zeros((n, n))
    A, Gf, _ = nf.rollout(A, Gf, lamp0, pj, bank, cfg,
                          H.MODES[mode]["settle"])

    cfg_gate = dataclasses.replace(cfg, advect_genome=True,
                                   genome_transport="per_channel")
    _G.update(
        ready=True, nf=nf, jnp=jnp, jax=jax, cfg=cfg, cfg_gate=cfg_gate,
        pj=pj, bank=bank, A0=np.asarray(A), Gf0=np.asarray(Gf),
        jax_version=jax.__version__, numpy_version=np.__version__)
    return _G


def _gate_seg(g):
    """JIT-compiled assay segment for grafted arms. The engine's own
    sense/flow/transport runs the mass and genome; a second, mass-identical
    engine transport carries a STACK of passive rows with the mass: row 0 is
    the gate (local light-responsiveness fraction) used for the light input,
    row 1 the neutral tag, and for the paired dark all 18 (dose, layout)
    selection tracers. With transport=False the stack is frozen (control)."""
    nf, jnp, jax = g["nf"], g["jnp"], g["jax"]
    khat, ksrc = g["bank"]
    pj, cfg, cfg_gate = g["pj"], g["cfg"], g["cfg_gate"]

    def body_(A, Gf, stack, lamp, transport: bool):
        U = nf.perceive(A, khat, ksrc)
        light_eff = lamp * stack[0]        # the graft: local light gating
        E, gain, theta = nf.sensorimotor(U, A, Gf, light_eff, pj, cfg)
        dy, dx = nf.flow_field(E, gain, theta, A, cfg, Gf)
        A2, Gf2 = nf.reintegrate(A, Gf, dy, dx, cfg)        # native physics
        if transport:
            _, stack2 = nf.reintegrate(A, stack, dy, dx, cfg_gate)
            return A2, Gf2, stack2
        return A2, Gf2, stack             # frozen-gate control

    @partial(jax.jit, static_argnames=("transport", "n_seg"))
    def seg(A, Gf, stack, lamp, transport: bool, n_seg: int):
        def body(carry, _):
            return body_(*carry, lamp, transport), None
        out, _ = jax.lax.scan(body, (A, Gf, stack), None, length=n_seg)
        return out

    return seg


def _native_seg(g):
    """JIT-compiled assay segment on the pure engine step (dark/native)."""
    nf, jax = g["nf"], g["jax"]
    pj, cfg = g["pj"], g["cfg"]
    bank = g["bank"]

    @partial(jax.jit, static_argnames=("n_seg",))
    def seg(A, Gf, lamp, n_seg: int):
        def body(carry, _):
            A, Gf = carry
            A2, Gf2, _, _ = nf.step(A, Gf, lamp, pj, bank, cfg)
            return (A2, Gf2), None
        out, _ = jax.lax.scan(body, (A, Gf), None, length=n_seg)
        return out

    return seg


def _get_fns(mode: str) -> dict:
    g = _load_engine(mode)
    if "gate_seg" not in g:
        g["gate_seg"] = _gate_seg(g)
        g["native_seg"] = _native_seg(g)
    return g


def _worker_init(mode: str, out_dir: str, input_digests: dict,
                 cpu_counter) -> None:
    # Explicit single-CPU affinity per worker, BEFORE any JAX import.
    allowed = sorted(os.sched_getaffinity(0)) or [0]
    with cpu_counter.get_lock():
        idx = cpu_counter.value
        cpu_counter.value += 1
    os.sched_setaffinity(0, {allowed[idx % len(allowed)]})
    _G["input_digests"] = input_digests
    _get_fns(mode)


# ---------------------------------------------------------------------------
# One case
# ---------------------------------------------------------------------------

def run_case(case: dict, out_dir: str, mode: str) -> dict:
    t0 = time.time()
    c = H.Case(**case)
    out = Path(out_dir)
    rec_path = out / "records" / f"{c.case_id}.json"
    try:
        import numpy as np
        g = _get_fns(mode)
        jnp = g["jnp"]
        mp = H.MODES[mode]
        n = g["cfg"].size
        A0, Gf0 = g["A0"], g["Gf0"]
        tot0 = A0.sum(axis=0)

        # -- light ------------------------------------------------------
        lamp_pos = None
        if c.light == "lamp":
            fy, fx = H.PLACEMENTS[c.placement]
            lamp_np = H.lamp_field(n, fy * n, fx * n)
            lamp_pos = [fy * n, fx * n]
        elif c.light == "uniform":
            lamp_np = np.full((n, n), H.uniform_level(n))
        else:  # dark
            lamp_np = np.zeros((n, n))

        # -- routing and graft -------------------------------------------
        route = c.arm_path()
        sel_info = dict(n_cells=0, gated_mass=0.0,
                        total_mass=float(tot0.sum()),
                        live_mass=float(tot0.sum()), target_mass=0.0,
                        achieved_frac=0.0, partial_weight=0.0)
        dye_rows = None
        if c.kind == "paireddark":
            # compact paired dark: all 18 (dose, layout) selections ride the
            # mass as passive tracers under the exact per-channel advection
            rows = H.DOSE_LAYOUT_ROWS
            gates = [H.select_region(tot0, d, lay)[0] for d, lay in rows]
            stack = jnp.asarray(np.stack(gates))
            dye_rows = [dict(dose=d, layout=lay,
                             target_mass=d * float(tot0.sum()),
                             gated_mass=float((tot0 * gg).sum()))
                        for (d, lay), gg in zip(rows, gates)]
        elif route == "gate":
            gate0, sel_info = H.select_region(tot0, c.dose, c.layout)
            if c.gate_mode == "zero":      # sham: same surgery, zero treatment
                gate0 = np.zeros_like(gate0)
                sel_info = dict(sel_info, gated_mass=0.0,
                                achieved_frac=0.0,
                                planned_gated_mass=sel_info["gated_mass"])
            stack = jnp.asarray(np.stack([gate0, H.tag_field(tot0)]))
        else:
            stack = None
            if c.kind == "full":
                gg, sel_info = H.select_region(tot0, 1.0, "core")
                # guarantee the 100% gate is all ones (native identity)
                if not np.all(gg == 1.0):
                    raise AssertionError("full gate is not all ones")

        # Effective light reaching the engine: 0% -> 0 (identical to dark),
        # 100% -> lamp (identical to native); both run through the engine's
        # own compiled step, so the identities hold by construction.
        eff_lamp_np = (np.zeros_like(lamp_np)
                       if route == "native" and c.kind in ("dark", "zero")
                       else lamp_np)
        lamp_run = jnp.asarray(eff_lamp_np)

        A = jnp.asarray(A0)
        Gf = jnp.asarray(Gf0)

        seg_n = mp["sample_every"]
        n_seg = mp["assay"] // seg_n
        frames_a, frames_g, frame_t = [], [], []

        def metrics_gate():
            """Gate field reported in the metrics: transported stack row 0
            for grafted arms, all-ones for 100% (all mass is graft), None
            for blind arms (dark/native/0%)."""
            if c.kind == "paireddark" or route == "native":
                return np.ones((n, n)) if c.kind == "full" else None
            return np.asarray(stack)[0]

        def sample(t: int) -> dict:
            An = np.asarray(A)
            gn = metrics_gate()
            s = H.sample_metrics(An, gn, lamp_pos)
            if c.kind == "paireddark":
                tot = An.sum(axis=0)
                Sn = np.asarray(stack)
                s["dye_tracks"] = [
                    dict(dose=d, layout=lay,
                         gated_mass=float((tot * Sn[i]).sum()),
                         cent=H.circular_centroid(tot * Sn[i]),
                         host_cent=H.circular_centroid(tot * (1.0 - Sn[i])),
                         host_mass=float((tot * (1.0 - Sn[i])).sum()))
                    for i, (d, lay) in enumerate(H.DOSE_LAYOUT_ROWS)]
            s["t"] = t
            if t % mp["frame_every"] == 0 or t == mp["assay"]:
                frames_a.append(An.sum(axis=0).astype(np.float16))
                frames_g.append((np.zeros(An.shape[-2:]) if gn is None
                                 else gn).astype(np.float16))
                frame_t.append(t)
            return s

        samples = [sample(0)]
        for i in range(n_seg):
            if route == "native":
                A, Gf = g["native_seg"](A, Gf, lamp_run, seg_n)
            else:
                A, Gf, stack = g["gate_seg"](A, Gf, stack, lamp_run,
                                             c.transport_gate, seg_n)
            samples.append(sample((i + 1) * seg_n))

        A_final = np.asarray(A, dtype=np.float64).sum(axis=0)
        gn_final = metrics_gate()
        gate_final = (np.asarray(gn_final, dtype=np.float64)
                      if gn_final is not None else np.zeros_like(A_final))

        rec = dict(
            case_id=c.case_id, **{k: c.to_dict()[k] for k in
                                  ("kind", "dose", "layout", "placement",
                                   "light", "gate_mode", "transport_gate")},
            route=route, dye_rows=dye_rows,
            size=n, mode=mode,
            settle_steps=mp["settle"], assay_steps=mp["assay"],
            sample_every=seg_n, frame_every=mp["frame_every"],
            lamp_pos=lamp_pos, lamp_digest=H.array_digest(lamp_np),
            light_sigma=H.LIGHT_SIGMA, light_amp=H.LIGHT_AMP,
            spawn=dict(seed=H.SPAWN_SEED, radius=H.SPAWN_RADIUS,
                       peak=H.SPAWN_PEAK, genome="zeros",
                       cy=n / 2, cx=n / 2),
            selection=sel_info,
            a0_digest=H.array_digest(A0),
            final_a_digest=H.array_digest(np.asarray(A)),
            mass0=float(samples[0]["mass"]),
            versions=dict(jax=g["jax_version"], numpy=g["numpy_version"]),
            input_digests=_G.get("input_digests", {}),
            timeseries=samples,
            duration_s=time.time() - t0,
        )
        H.dump_json(rec_path, rec)
        np.savez_compressed(
            out / "frames" / f"{c.case_id}.npz",
            a_tot=np.stack(frames_a), gate=np.stack(frames_g),
            times=np.asarray(frame_t),
            final_a_tot=A_final, final_gate=gate_final)
        H.progress_line(out, dict(case_id=c.case_id, ok=True,
                                  seconds=round(time.time() - t0, 2)))
        return dict(case_id=c.case_id, ok=True)
    except Exception as e:  # preserve the failure, keep other cases running
        err = f"{type(e).__name__}: {e}"
        H.progress_line(out, dict(case_id=c.case_id, ok=False, error=err))
        try:
            H.dump_json(rec_path, dict(
                case_id=c.case_id, kind=c.kind, dose=c.dose, layout=c.layout,
                placement=c.placement, light=c.light, gate_mode=c.gate_mode,
                transport_gate=c.transport_gate, mode=mode, error=err,
                traceback=traceback.format_exc()))
        except Exception:
            pass
        return dict(case_id=c.case_id, ok=False, error=err)


# ---------------------------------------------------------------------------
# Parent process (no JAX import here)
# ---------------------------------------------------------------------------

def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="graft lane runner")
    ap.add_argument("--mode", choices=("smoke", "screen"), required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--workers", type=int, default=6)
    args = ap.parse_args(argv)

    out = Path(args.out)
    if out.exists() and any(out.iterdir()):
        raise SystemExit(f"output dir {out} must be fresh")
    (out / "records").mkdir(parents=True)
    (out / "frames").mkdir(parents=True)

    digests = H.input_digests()
    bad = H.check_pinned_inputs(digests)
    if bad:
        raise SystemExit("input digest mismatch vs SPEC pins:\n" +
                         "\n".join(bad))

    cases = H.build_cases(args.mode)
    H.dump_json(out / "manifest.json", H.build_manifest(args.mode, digests))

    workers = max(1, min(args.workers, 6))
    ctx = multiprocessing.get_context("spawn")
    cpu_counter = ctx.Value("i", 0)
    t0 = time.time()
    if workers == 1:
        _worker_init(args.mode, str(out), digests, ctx.Value("i", 0))
        results = [run_case(c.to_dict(), str(out), args.mode)
                   for c in cases]
    else:
        with ProcessPoolExecutor(
                max_workers=workers, mp_context=ctx,
                initializer=_worker_init,
                initargs=(args.mode, str(out), digests, cpu_counter)) as ex:
            results = [f.result() for f in [
                ex.submit(run_case, c.to_dict(), str(out), args.mode)
                for c in cases]]

    failures = [r for r in results if not r.get("ok")]
    print(f"mode={args.mode} cases={len(results)} "
          f"failures={len(failures)} wall={time.time() - t0:.0f}s",
          file=sys.stderr)
    for r in failures:
        print(f"  FAILED {r['case_id']}: {r.get('error')}", file=sys.stderr)
    print(f"score with: python -m study.light.graft.score --input {out} "
          f"--out {out}_scored")
    return 1 if failures or len(results) != len(cases) else 0


if __name__ == "__main__":
    raise SystemExit(main())
