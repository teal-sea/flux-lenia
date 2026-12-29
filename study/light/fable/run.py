"""Fable lane runner (guest only): writes raw records, never a verdict.

    python -m study.light.fable.run --mode smoke|screen --workers 6 --out DIR

Each start is settled once and saved; every condition of that start loads the
same file. Compiled segments are reused for all cases of a worker.
"""
from __future__ import annotations

# Before numpy or JAX is imported anywhere in the process tree.
import os

for _v in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS",
           "NUMEXPR_NUM_THREADS"):
    os.environ.setdefault(_v, "1")
os.environ.setdefault("XLA_FLAGS", "--xla_cpu_multi_thread_eigen=false")
os.environ.setdefault("JAX_PLATFORMS", "cpu")
os.environ.setdefault("JAX_ENABLE_X64", "1")

import argparse  # noqa: E402
import dataclasses  # noqa: E402
import json  # noqa: E402
import multiprocessing  # noqa: E402
import sys  # noqa: E402
import time  # noqa: E402
import traceback  # noqa: E402
from concurrent.futures import ProcessPoolExecutor  # noqa: E402
from pathlib import Path  # noqa: E402

import numpy as np  # noqa: E402

from study.light.fable import common as C  # noqa: E402
from study.light.graft import helpers as H  # noqa: E402
from study.light.graft import run as graft_run  # noqa: E402  (no JAX at import)

_G: dict = {}  # per-worker engine, compiled segments, lamps, current start


# ---------------------------------------------------------------- worker

def pin_worker(cpu_counter) -> int:
    """One CPU for this worker, before JAX creates its thread pools."""
    if "jax" in sys.modules:
        raise RuntimeError("JAX imported before CPU pinning")
    allowed = sorted(os.sched_getaffinity(0))
    with cpu_counter.get_lock():
        idx = cpu_counter.value
        cpu_counter.value += 1
    os.sched_setaffinity(0, {allowed[idx % len(allowed)]})
    return idx


def _worker_init(cpu_counter) -> None:
    pin_worker(cpu_counter)
    import jax
    import jax.numpy as jnp
    from engine import neural_field as nf

    if jax.default_backend() != "cpu" or jnp.zeros(1).dtype != np.float64:
        raise RuntimeError("x64 CPU backend required")
    data = json.loads((C.ROOT / H.GENOME_REL).read_text())
    cfg = nf.Config(**data["config"])
    if cfg.food_sense != 0.0 or cfg.size != C.SIZE:
        raise RuntimeError("unexpected species config")
    p = {k: np.asarray(v, dtype=np.float64) for k, v in data["params"].items()}
    spec = nf.KernelSpec(**data["kernels"])
    _G.update(jax=jax, jnp=jnp, nf=nf, cfg=cfg, spec=spec, params=p,
              cfg_gate=dataclasses.replace(cfg, advect_genome=True,
                                           genome_transport="per_channel"),
              pj=nf.params_to_jax(p), bank=nf.build_bank(spec, cfg),
              lamps=C.load_lamps())
    # The original lane's compiled assay segments, unmodified.
    _G["gate_seg"] = graft_run._gate_seg(_G)
    _G["native_seg"] = graft_run._native_seg(_G)


def settle(spawn: int, mode: str, out_dir: str) -> dict:
    """Spawn, settle in the dark, choose the five regions, save exactly."""
    nf, jnp, n = _G["nf"], _G["jnp"], C.SIZE
    world = nf.World(_G["cfg"], _G["spec"], _G["params"], seed=spawn)
    world.spawn(n / 2, n / 2, np.zeros(_G["cfg"].genome_dim),
                radius=H.SPAWN_RADIUS, peak=H.SPAWN_PEAK, seed=spawn)
    A, Gf, _ = nf.rollout(world.A, world.Gf, jnp.zeros((n, n)), _G["pj"],
                          _G["bank"], _G["cfg"], C.MODES[mode]["settle"])
    A, Gf = np.asarray(A), np.asarray(Gf)
    if not np.isfinite(A).all() or np.any(Gf != 0.0):
        raise RuntimeError("settled start is not finite with a zero vector")
    chosen = C.select_layouts(A.sum(axis=0), mode, spawn)
    name = "s%d" % spawn
    sha = C.write_npz(Path(out_dir) / "starts" / (name + ".npz"), A0=A, Gf0=Gf,
                      **{"gate_" + lay: g for lay, (g, _) in chosen.items()})
    info = dict(spawn=spawn, mode=mode, npz_sha256=sha, a0_digest=H.array_digest(A),
                gate_digests={lay: H.array_digest(g) for lay, (g, _) in chosen.items()},
                selections={lay: i for lay, (_, i) in chosen.items()})
    C.write_json(Path(out_dir) / "starts" / (name + ".json"), info)
    return info


def load_start(spawn: int, out_dir: str) -> dict:
    if _G.get("start", {}).get("spawn") != spawn:
        base = Path(out_dir) / "starts"
        info = C.read_json(base / ("s%d.json" % spawn))
        if H.sha256_file(base / ("s%d.npz" % spawn)) != info["npz_sha256"]:
            raise RuntimeError("settled start changed on disk")
        with np.load(base / ("s%d.npz" % spawn)) as z:
            _G["start"] = dict(spawn=spawn, info=info, A0=z["A0"], Gf0=z["Gf0"],
                               gates={lay: z["gate_" + lay] for lay in C.LAYOUTS})
    return _G["start"]


def simulate(case: dict, mode: str, out_dir: str) -> dict:
    t0 = time.time()
    jnp, mp, kind = _G["jnp"], C.MODES[mode], case["kind"]
    start = load_start(case["spawn"], out_dir)
    A0, gates = start["A0"], start["gates"]
    tot0 = A0.sum(axis=0)
    field = C.light_field(case, _G["lamps"])
    lamp_pos = C.lamp_position(case["lamp"])
    gated = kind in ("partial", "label", "sham", "paireddark")

    tag_seed = stack = None
    if kind == "paireddark":
        stack = np.stack([gates[lay] for lay in C.LAYOUTS])
    elif gated:
        tag_seed = C.LABEL_TAG_SEED if kind == "label" else H.TAG_SEED
        stack = np.stack([C.condition_gate(case, gates), H.tag_field(tot0, tag_seed)])
    stack0 = stack
    lamp_run = jnp.asarray(np.zeros_like(field) if kind == "zero" else field)
    A, Gf = jnp.asarray(A0), jnp.asarray(start["Gf0"])
    stack = None if stack is None else jnp.asarray(stack)

    samples, frames_a, frames_g, times = [], [], [], []

    def sample(t):
        An = np.asarray(A)
        S = None if stack is None else np.asarray(stack)
        if kind == "full":
            gate = np.ones((C.SIZE, C.SIZE))
        else:
            gate = S[0] if gated and kind != "paireddark" else None
        s = C.measure(An, gate, lamp_pos, t)
        if kind == "paireddark":
            s["dye_tracks"] = C.dark_tracks(An, S)
        samples.append(s)
        if t % mp["frame_every"] == 0 and 0 < t < mp["assay"]:
            frames_a.append(An.sum(axis=0).astype(np.float16))
            times.append(t)
            if stack is not None:
                frames_g.append((S if kind == "paireddark" else S[:1]).astype(np.float16))
        return An, S

    sample(0)
    for t in range(mp["sample_every"], mp["assay"] + 1, mp["sample_every"]):
        if gated:
            A, Gf, stack = _G["gate_seg"](A, Gf, stack, lamp_run, True, mp["sample_every"])
        else:
            A, Gf = _G["native_seg"](A, Gf, lamp_run, mp["sample_every"])
        An, S = sample(t)

    exact = case["local"] in C.EXACT_FINAL
    keep = np.float64 if exact else np.float32
    arrays = dict(a_tot=np.stack(frames_a), times=np.array(times),
                  final_a_tot=An.sum(axis=0).astype(keep))
    if gated:  # gate rows: the sensing gate, or all five passive selections
        arrays.update(gate=np.stack(frames_g),
                      final_gate=(S if kind == "paireddark" else S[:1]).astype(
                          np.float64 if kind in ("partial", "label") and exact
                          else np.float32))
    sha = C.write_npz(Path(out_dir) / "frames" / (case["case_id"] + ".npz"), **arrays)
    return dict(
        case, mode=mode, size=C.SIZE, settle_steps=mp["settle"],
        assay_steps=mp["assay"], sample_every=mp["sample_every"], lamp_pos=lamp_pos,
        light_digest=H.array_digest(field),
        initial_light=C.initial_light(tot0, C.condition_gate(case, gates), field),
        a0_digest=H.array_digest(A0),
        gate0_digests=None if stack0 is None else [
            H.array_digest(g) for g in (stack0 if kind == "paireddark" else stack0[:1])],
        tag_digest=None if tag_seed is None else H.array_digest(stack0[1]),
        final_a_digest=H.array_digest(An), frames_sha256=sha,
        versions=dict(jax=_G["jax"].__version__, numpy=np.__version__),
        cpu_affinity=sorted(os.sched_getaffinity(0)),
        timeseries=samples, duration_s=time.time() - t0)


def _guard(kind: str, name: str, out_dir: str, fn, *args) -> dict:
    """Keep the failure as a record and let the other cases finish."""
    t0, out = time.time(), Path(out_dir)
    try:
        value, error = fn(*args), None
    except Exception as e:  # noqa: BLE001
        value, error = None, "%s: %s" % (type(e).__name__, e)
        C.write_json(out / "failures" / (name + ".json"),
                     dict(name=name, error=error, traceback=traceback.format_exc()))
    H.progress_line(out, dict(stage=kind, name=name, ok=error is None, error=error,
                              seconds=round(time.time() - t0, 2)))
    return dict(name=name, error=error, value=value)


def settle_task(spawn: int, mode: str, out_dir: str) -> dict:
    return _guard("settle", "s%d" % spawn, out_dir, settle, spawn, mode, out_dir)


def _case(case: dict, mode: str, out_dir: str) -> None:
    C.write_json(Path(out_dir) / "records" / (case["case_id"] + ".json"),
                 simulate(case, mode, out_dir))


def case_task(case: dict, mode: str, out_dir: str) -> dict:
    return _guard("case", case["case_id"], out_dir, _case, case, mode, out_dir)


# ---------------------------------------------------------------- parent

def uniqueness_errors(infos: list[dict]) -> list[str]:
    bad = []
    if len({i["a0_digest"] for i in infos}) != len(infos):
        bad.append("settled starts are not unique")
    gates = [d for i in infos for d in i["gate_digests"].values()]
    if len(gates) != len(infos) * len(C.LAYOUTS) or len(set(gates)) != len(gates):
        bad.append("region choices are not unique")
    return bad


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="fable lane runner")
    ap.add_argument("--mode", choices=tuple(C.MODES), required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--workers", type=int, default=6, choices=range(1, 7))
    args = ap.parse_args(argv)
    out = Path(args.out)
    if out.exists() and any(out.iterdir()):
        raise SystemExit("output directory must be fresh")
    hashes = C.source_hashes()
    bad = C.pin_errors(hashes) + [r for r, h in hashes.items() if h is None]
    if bad:
        raise SystemExit("input hash mismatch:\n" + "\n".join(bad))
    C.load_lamps()
    for d in ("starts", "records", "frames", "failures"):
        (out / d).mkdir(parents=True)
    C.write_json(out / "manifest.json", C.frozen_manifest(args.mode, hashes))

    t0, roster = time.time(), C.build_roster(args.mode)
    ctx = multiprocessing.get_context("spawn")
    with ProcessPoolExecutor(args.workers, mp_context=ctx, initializer=_worker_init,
                             initargs=(ctx.Value("i", 0),)) as ex:
        starts = [f.result() for f in
                  [ex.submit(settle_task, s, args.mode, str(out))
                   for s in C.SPAWNS[args.mode]]]
        bad = [r["name"] + ": " + r["error"] for r in starts if r["error"]] \
            or uniqueness_errors([r["value"] for r in starts])
        if bad:
            print("START FAILURE " + "; ".join(bad), file=sys.stderr)
            return 1
        done = [f.result() for f in
                [ex.submit(case_task, c, args.mode, str(out)) for c in roster]]
    failed = [r for r in done if r["error"]]
    for r in failed:
        print("FAILED %(name)s: %(error)s" % r, file=sys.stderr)
    print("mode=%s records=%d/%d failures=%d wall=%.0fs" % (
        args.mode, len(done) - len(failed), len(roster), len(failed), time.time() - t0),
        file=sys.stderr)
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
