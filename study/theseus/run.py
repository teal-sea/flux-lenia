"""Material itinerary capture: proportional passive dye on the unchanged OSCILLIS engine.

Design: PROTOCOL.md. One process writes one seed and one arm. Nothing here prints a result.

    python -B study/theseus/run.py --seed SEED --arm home|cw|ccw --out DIR \
        --manifest study/theseus/frozen/manifest.json
    python -B study/theseus/run.py --seed 99 --arm cw --out DIR \
        --practice-start PATH_TO_99_DIRECTORY --interval N

Labels are amounts, six of them in this order: P, Q, cw_P, cw_Q, ccw_P, ccw_Q. DA has shape
(6, channels, rows, columns), DF has shape (6, rows, columns). The physical fields never read them.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
import sys
import tempfile
import time
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
OLD = ROOT / "study" / "loop_body_map"

ARMS = ("home", "cw", "ccw")
TEST_SEEDS = tuple(range(101, 111))
PRACTICE_SEED, PRACTICE_MATURE = 99, 300
BASE = "16492de41621817a85e1a9ba1ce5ca59f54622dd"
REAL_INTERVAL, LEG_CELLS, RADIUS = 500, 32, 8
LABELS = ("P", "Q", "cw_P", "cw_Q", "ccw_P", "ccw_Q")
# Disk offset (rows, columns) of inspections 1..5 in each scoring order.
TARGETS = {"cw": ((-32, 0), (-32, 32), (0, 32), (0, 0), (0, 0)),
           "ccw": ((0, 32), (-32, 32), (-32, 0), (0, 0), (0, 0))}
VERSIONS = {"python": "3.14.10", "numpy": "2.5.5", "jax": "0.12.1"}
MAX_BYTES = 70 * 1024 * 1024
SOURCES = (
    "engine/__init__.py", "engine/mutation.py", "engine/neural_field.py", "engine/novelty_oracle.py",
    "engine/nutrient.py", "scripts/food_selection.py",
    "outputs/species/SPECIES_001_OSCILLIS_genome.json", "study/loop_body_map/run_loop.py",
    "study/loop_body_map/score.py", "study/loop_body_map/results/SHA256SUMS",
    "study/theseus/run.py", "study/theseus/PROTOCOL.md")


class RunError(RuntimeError):
    pass


def require(ok, what):
    if not ok:
        raise RunError(what)


def load_old():
    """The earlier study's runner: clock, body map, world construction and digests."""
    spec = importlib.util.spec_from_file_location("theseus_run_loop", OLD / "run_loop.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


# ------------------------------- labels -------------------------------
def disk(shape, center, offset=(0, 0), radius=RADIUS) -> np.ndarray:
    """Closed disk on the torus about center + offset."""
    d = []
    for axis in (0, 1):
        n = shape[axis]
        x = (np.arange(n) - center[axis] - offset[axis]) % n
        d.append(np.minimum(x, n - x))
    return d[0][:, None] ** 2 + d[1][None, :] ** 2 <= radius * radius


def body_center(A) -> tuple:
    B = np.asarray(A, dtype=np.float64).sum(axis=0)
    y, x = np.unravel_index(int(np.argmax(B)), B.shape)   # first maximum, row major
    return int(y), int(x)


def initial_labels(A, F, center, radius=RADIUS):
    m = disk(F.shape, center, radius=radius)
    P, Q = np.where(m, A, 0.0), np.where(m, 0.0, A)
    DA = np.stack([P, Q, P, Q, P, Q]).astype(np.float64)
    zero = np.zeros_like(F)
    DF = np.stack([zero, F, zero, F, zero, F]).astype(np.float64)
    return DA, DF


def filter_counters(DA, DF, masks):
    """Inspection: each order's two counters keep only body labels in that order's disk; their
    food labels are erased. masks = (cw mask, ccw mask). P and Q are not touched."""
    DA, DF = np.array(DA, dtype=np.float64), np.array(DF, dtype=np.float64)
    for first, mask in zip((2, 4), masks):
        DA[first:first + 2] = np.where(mask, DA[first:first + 2], 0.0)
        DF[first:first + 2] = 0.0
    return DA, DF


def transport_labels(DA, dy, dx, cfg):
    """Each channel's labels move with that channel's own periodic bilinear weights, in the same
    order of operations as neural_field.reintegrate."""
    import jax.numpy as jnp

    w, ax = cfg.window, (-2, -1)
    out = jnp.zeros_like(DA)
    for oi in range(-w, w + 1):
        for oj in range(-w, w + 1):
            sh = (oi, oj)
            wy = jnp.clip(1.0 - jnp.abs(oi - jnp.roll(dy, sh, axis=ax)), 0.0, 1.0)
            wx = jnp.clip(1.0 - jnp.abs(oj - jnp.roll(dx, sh, axis=ax)), 0.0, 1.0)
            out = out + (wy * wx)[None] * jnp.roll(DA, sh, axis=ax)
    return out


def react_labels(DA, DF, A, F, food):
    """Labels through one reaction and food diffusion. A is the transported physical body and F
    the old food, exactly the inputs of nutrient.react_stats. Gross exchange, both ways."""
    import jax
    import jax.numpy as jnp
    from engine import nutrient as nu

    Atot = jnp.sum(A, axis=0)
    U = nu.uptake(Atot, F, food)
    share = jnp.where(Atot > 0.0, A / jnp.where(Atot > 0.0, Atot, 1.0), 0.0)
    gain = U[None] * share
    marked = jnp.where(F > 0.0, DF / jnp.where(F > 0.0, F, 1.0), 0.0)
    taken = marked[:, None] * gain[None]
    loss = food.decay * DA
    DA_new = DA - loss + taken
    DF_new = DF + jnp.sum(loss, axis=1) - jnp.sum(taken, axis=1)
    return DA_new, jax.vmap(lambda f: nu.diffuse(f, food.diffusion))(DF_new)


def make_block(r):
    """block(state, sensor_map, n) -> state after n updates; state = (A, G, F, DA, DF).
    One compiled program for every n: the trip count is traced."""
    import jax
    from engine import neural_field as nf
    from engine import nutrient as nu

    cfg, food = r.cfg, r.food

    def block(state, smap, n, light, p, bank):
        khat, ksrc = bank

        def body(_, carry):
            a, g, f, da, df = carry
            U = nf.perceive(a, khat, ksrc)
            Ff = nf.food_features(smap, p, bank, cfg)
            E, gain, theta = nf.sensorimotor(U, a, g, light, p, cfg, Ff)
            dy, dx = nf.flow_field(E, gain, theta, a, cfg, g)
            at, g = nf.reintegrate(a, g, dy, dx, cfg)
            a2, f2, _, _ = nu.react_stats(at, f, food)
            f2 = nu.diffuse(f2, food.diffusion)
            # The label program must not be fused into the physical one.
            ldy, ldx, lat, lf = jax.lax.optimization_barrier((dy, dx, at, f))
            da = transport_labels(da, ldy, ldx, cfg)
            da, df = react_labels(da, df, lat, lf, food)
            return a2, g, f2, da, df

        return jax.lax.fori_loop(0, n, body, state)

    fn = jax.jit(block)
    return lambda state, smap, n: fn(state, smap, n, r.w.light, r.p, r.w.bank)


# ------------------------------- measurement -------------------------------
def diagnostics(A, G, F, DA, DF, start) -> dict:
    """Pre-filter numbers of one sampled state. start = (physical total, P0, Q0)."""
    total0, P0, Q0 = start
    P = float(DA[0].sum() + DF[0].sum())
    Q = float(DA[1].sum() + DF[1].sum())
    tv = 0.5 * float(np.abs(DA[0] / P0 - DA[1] / Q0).sum() + np.abs(DF[0] / P0 - DF[1] / Q0).sum())
    drift = np.max([abs(float(A.sum() + F.sum()) - total0) / total0,
                    abs(P - P0) / P0, abs(Q - Q0) / Q0])
    residual = np.max([np.abs(DA[0] + DA[1] - A).max(), np.abs(DF[0] + DF[1] - F).max()])
    minimum = np.min([A.min(), F.min(), DA.min(), DF.min()])
    excess = [0.0]
    for first in (2, 4):
        excess += [(DA[first:first + 2] - DA[0:2]).max(), (DF[first:first + 2] - DF[0:2]).max()]
    out = {"tv": tv, "drift": float(drift), "residual": float(residual),
           "minimum": float(minimum), "subset": float(np.max(excess))}
    out["finite"] = bool(np.isfinite(G).all() and np.isfinite(list(out.values())).all()
                         and np.isfinite(DA).all() and np.isfinite(DF).all())
    return out


def capture(block, offset_of, sensor_map, A0, G0, F0, interval, progress=lambda t: None,
            start_marker=lambda: None):
    """One arm from the exact start. Returns (npz arrays, center, seconds, steady, finite).

    offset_of(step) is the sensor offset during 1-based update `step`; sensor_map(offset) the
    device sensor map. Full states are stored before the filter of that step."""
    import jax
    import jax.numpy as jnp

    N = interval
    steps = 160 * N
    gate_t = [LEG_CELLS * N * k for k in range(1, 6)]
    probe_t = [1] + [t + 1 for t in gate_t[:4]]
    sample_t = list(range(0, steps + 1, N))
    frame_t = list(range(0, steps + 1, 4 * N))

    center = body_center(A0)
    DA0, DF0 = initial_labels(A0, F0, center)
    P0 = float(DA0[0].sum() + DF0[0].sum())
    Q0 = float(DA0[1].sum() + DF0[1].sum())
    require(P0 > 0 and Q0 > 0, "empty marked or background denominator")
    start = (float(A0.sum() + F0.sum()), P0, Q0)
    masks = [tuple(disk(F0.shape, center, TARGETS[d][k]) for d in ("cw", "ccw"))
             for k in range(5)]

    state = tuple(jnp.asarray(x) for x in (A0, G0, F0, DA0, DF0))
    for sent, got in zip((A0, G0, F0), state[:3]):
        require(np.asarray(got, dtype="<f8").tobytes() == np.asarray(sent, dtype="<f8").tobytes(),
                "the start changed on its way through the device")

    series = {k: [] for k in ("tv", "drift", "residual", "minimum", "subset")}
    full = {p: {k: [] for k in ("A", "G", "F", "DA", "DF")} for p in ("gate", "probe")}
    views = {"body": [], "mark_body": [], "mark_food": []}
    finite = True

    def look(t, host):
        nonlocal finite
        A, G, F, DA, DF = host
        if t % N == 0:
            row = diagnostics(A, G, F, DA, DF, start)
            finite = row.pop("finite") and finite
            for k, v in row.items():
                series[k].append(v)
        if t % (4 * N) == 0:
            views["body"].append(A.sum(axis=0).astype(np.float32))
            views["mark_body"].append(DA[0].sum(axis=0).astype(np.float32))
            views["mark_food"].append(DF[0].astype(np.float32))
        for prefix, when in (("gate", gate_t), ("probe", probe_t)):
            if t in when:
                for key, value in zip(("A", "G", "F", "DA", "DF"), host):
                    full[prefix][key].append(np.array(value, dtype=np.float64))

    look(0, (np.asarray(A0), np.asarray(G0), np.asarray(F0), DA0, DF0))
    stops = sorted(set(sample_t[1:]) | set(probe_t))
    maps, t, steady0 = {}, 0, None
    start_marker()
    t0 = time.perf_counter()
    for stop in stops:
        offset = offset_of(t + 1)
        require(offset == offset_of(stop), "the map moves inside a block")
        if offset not in maps:
            maps[offset] = sensor_map(offset)
        state = block(state, maps[offset], stop - t)
        t = stop
        jax.block_until_ready(state)
        if t == 1:
            steady0 = time.perf_counter()
        host = tuple(np.asarray(x) for x in state)
        look(t, host)
        if t in gate_t:
            DA, DF = filter_counters(host[3], host[4], masks[gate_t.index(t)])
            state = state[:3] + (jnp.asarray(DA), jnp.asarray(DF))
        if t % (4 * N) == 0:
            progress(t)
    end = time.perf_counter()

    ints = lambda x: np.array(x, dtype=np.int64)
    arrays = {"gate_t": ints(gate_t), "probe_t": ints(probe_t), "frame_t": ints(frame_t),
              "sample_t": ints(sample_t),
              "offsets": ints([offset_of(s) if s else (0, 0) for s in sample_t])}
    for prefix, group in full.items():
        arrays.update({f"{prefix}_{k}": np.stack(v) for k, v in group.items()})
    arrays.update({k: np.stack(v) for k, v in views.items()})
    arrays.update({k: np.array(v, dtype=np.float64) for k, v in series.items()})
    return arrays, center, end - t0, end - steady0, finite


# ------------------------------- inputs -------------------------------
def file_sha(path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def check_manifest(path: Path, root: Path = ROOT) -> dict:
    """Verify every listed file and that the required inputs are listed. Returns the file map."""
    require(path.is_file(), f"manifest not found: {path}")
    doc = json.loads(path.read_text())
    require(isinstance(doc, dict) and set(doc) == {"schema", "base", "files"}
            and doc["schema"] == 1 and doc["base"] == BASE and isinstance(doc["files"], dict),
            "manifest is not schema 1 on the expected base")
    files = doc["files"]
    need = set(SOURCES) | {f"study/loop_body_map/results/runs/{s}/{n}"
                           for s in TEST_SEEDS for n in ("start.npz", "start.meta.json")}
    missing = sorted(need - set(files))
    require(not missing, f"manifest does not list required files: {missing[:6]}")
    for name, want in sorted(files.items()):
        rel = Path(name)
        require(not rel.is_absolute() and ".." not in rel.parts, f"manifest path {name} is not relative")
        require((root / rel).is_file() and file_sha(root / rel) == want,
                f"file differs from the manifest: {name}")
    return files


def check_loaded_sources(files: dict, root: Path = ROOT) -> None:
    """Every module imported from the repository must be a listed source."""
    for mod in list(sys.modules.values()):
        f = getattr(mod, "__file__", None)
        if f and Path(f).resolve().is_relative_to(root):
            name = Path(f).resolve().relative_to(root).as_posix()
            require(name in files, f"imported source is not in the manifest: {name}")


def prior_checksums(seed: int) -> dict:
    out = {}
    for line in (OLD / "results" / "SHA256SUMS").read_text().splitlines():
        sha, _, name = line.partition("  ")
        if name.startswith(f"runs/{seed}/start."):
            out[name.rsplit("/", 1)[1]] = sha
    require(set(out) == {"start.npz", "start.meta.json"}, f"no prior checksums for seed {seed}")
    return out


def load_start(folder: Path, seed: int, old):
    """Exact archived A, G, F after checking the sidecar, and for test seeds the old checksums."""
    npz, side = folder / "start.npz", folder / "start.meta.json"
    require(npz.is_file() and side.is_file(), f"start.npz and start.meta.json not found for seed {seed}")
    if seed in TEST_SEEDS:
        for name, sha in prior_checksums(seed).items():
            require(file_sha(folder / name) == sha, f"seed {seed} {name} differs from the old record")
    meta = json.loads(side.read_text())
    with np.load(npz, allow_pickle=False) as z:
        A, G, F = (np.array(z[k]) for k in ("A", "G", "F"))
    require(all(x.dtype == np.float64 for x in (A, G, F)) and A.shape == (3, 128, 128)
            and G.shape == (9, 128, 128) and F.shape == (128, 128), "unexpected start arrays")
    require(meta["seed"] == seed and meta["npz_sha256"] == file_sha(npz)
            and meta["start_state_sha256"] == old.SC.digest(A, G, F), f"start of seed {seed} does not verify")
    if seed == PRACTICE_SEED:
        require(meta["mature_steps"] == PRACTICE_MATURE, "not the outside practice start")
    for name, sha in meta["source_sha256"].items():
        if name.startswith(("engine/", "scripts/", "outputs/")):
            require(file_sha(ROOT / name) == sha, f"{name} changed since the start was made")
    return A, G, F, file_sha(npz)


# ------------------------------- output -------------------------------
def atomic_new(path: Path, write) -> None:
    """Write beside the target, then link it into place. Never replaces an existing file."""
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.")
    try:
        with os.fdopen(fd, "wb") as f:
            write(f)
            f.flush()
            os.fsync(f.fileno())
        os.link(tmp, path)
    finally:
        os.unlink(tmp)


def parse(argv):
    ap = argparse.ArgumentParser(allow_abbrev=False)
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument("--arm", choices=ARMS, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--manifest", type=Path)
    ap.add_argument("--practice-start", type=Path)
    ap.add_argument("--interval", type=int)
    a = ap.parse_args(argv)
    if a.practice_start is None:
        if a.seed not in TEST_SEEDS or a.manifest is None or a.interval is not None:
            ap.error("a real run takes --seed 101..110 and --manifest, and no --interval")
    elif a.seed != PRACTICE_SEED or a.interval is None or a.interval < 1 or a.manifest is not None:
        ap.error("practice takes --seed 99, --interval N >= 1, and no --manifest")
    return a


def run(a) -> None:
    practice = a.practice_start is not None
    N = a.interval if practice else REAL_INTERVAL
    folder = a.out / str(a.seed)
    npz, side = folder / f"{a.arm}.npz", folder / f"{a.arm}.json"
    require(not (os.path.lexists(npz) or os.path.lexists(side)),
            f"{a.seed}/{a.arm} already exists in the output; it is kept, use a new folder")
    files = None if practice else check_manifest(a.manifest)
    manifest_sha = None if practice else file_sha(a.manifest)

    old = load_old()
    machine = old.machine()
    for key, want in VERSIONS.items():
        require(machine[key] == want, f"{key} {machine[key]} is not the pinned {want}")
    start_dir = a.practice_start if practice else OLD / "results" / "runs" / str(a.seed)
    A0, G0, F0, start_sha = load_start(start_dir, a.seed, old)

    import jax.numpy as jnp
    r = old.build_world(a.seed)   # constants only; its fields are not used
    block = make_block(r)
    if files is not None:
        check_loaded_sources(files)
    M0 = old.fixed_body_mirror(A0)
    clock = {"leg_cells": LEG_CELLS, "step_interval": N}
    tag = f"seed={a.seed} arm={a.arm}"
    folder.mkdir(parents=True, exist_ok=True)
    arrays, center, seconds, steady, finite = capture(
        block, lambda step: tuple(int(v) for v in old.sched_offset(a.arm, step, clock)),
        lambda off: jnp.asarray(np.roll(M0, off, axis=(0, 1))), A0, G0, F0, N,
        progress=lambda t: print(f"PROGRESS {tag} step={t}", flush=True),
        start_marker=lambda: print(f"START {tag}", flush=True))

    atomic_new(npz, lambda f: np.savez_compressed(f, **arrays))
    require(finite, f"a sampled value is not finite; {npz.name} is kept without a sidecar")
    require(npz.stat().st_size < MAX_BYTES, f"{npz.name} exceeds 70 MiB; it is kept without a sidecar")
    meta = {"schema": 1, "seed": a.seed, "arm": a.arm, "practice": practice, "interval": N,
            "steps": 160 * N, "center": list(center), "start_sha256": start_sha,
            "state_sha256": old.SC.digest(A0, G0, F0), "map_sha256": old.SC.digest(M0),
            "manifest_sha256": manifest_sha, "npz_sha256": file_sha(npz), **machine,
            "seconds": seconds, "steady_seconds": steady}
    text = json.dumps(meta, indent=1, sort_keys=True, allow_nan=False) + "\n"
    atomic_new(side, lambda f: f.write(text.encode()))
    print(f"DONE {tag}", flush=True)


def main(argv) -> int:
    a = parse(argv)
    try:
        run(a)
    except (RunError, OSError, KeyError, ValueError) as e:
        print(f"ERROR {type(e).__name__}: {e}", file=sys.stderr, flush=True)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
