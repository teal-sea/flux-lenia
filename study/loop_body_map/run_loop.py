"""Closed loop body map: can a slid frozen body map take an unseen creature round a square loop and
back? (OSCILLIS, 10 new worlds, five copies each.)

Design, gates and rules: PROTOCOL.md.

    python -B study/loop_body_map/run_loop.py --freeze
    python -B study/loop_body_map/run_loop.py --check-manifest
    python -B study/loop_body_map/run_loop.py --prepare --seeds 101..110 --out DIR [--workers N]
    python -B study/loop_body_map/run_loop.py --seeds 101..110 [--copy NAME] --out DIR [--workers N]
    python -B study/loop_body_map/run_loop.py --practice --practice-seed 99 --out DIR

Nothing here prints a steering or feeding result.
"""
from __future__ import annotations

import argparse
import importlib.metadata
import importlib.util
import json
import math
import os
import platform
import subprocess
import sys
import time
from pathlib import Path
from types import SimpleNamespace

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


SC = _load("loop_body_map_score", HERE / "score.py")

COPIES, TEST_SEEDS, REAL, PRACTICE = SC.COPIES, SC.TEST_SEEDS, SC.REAL, SC.PRACTICE
SAMPLE_EVERY = SC.SAMPLE_EVERY
MANIFEST = SC.MANIFEST
SPECIES = "SPECIES_001_OSCILLIS"
MATURE_CHUNK, PRE = 1000, 20
STRADDLE = 10
EARLY = 20
LOW, HIGH, N = 0.012, 0.021, 128 * 128
LEVELS = np.linspace(LOW, HIGH, N, dtype=np.float64)[::-1].copy()   # LEVELS[0] is for the emptiest cell
TWIN_SEED, TWIN_SIZE = 7, 1e-9
SOURCES = (
    "study/loop_body_map/PROTOCOL.md", "study/loop_body_map/run_loop.py",
    "study/loop_body_map/score.py", "study/loop_body_map/test_run_loop.py",
    "study/loop_body_map/test_score.py", "outputs/species/SPECIES_001_OSCILLIS_genome.json",
    "engine/neural_field.py", "engine/nutrient.py", "scripts/food_selection.py")


class GateError(RuntimeError):
    pass


def require(ok, what):
    if not ok:
        raise GateError(what)


# ------------------------------- schedule -------------------------------
def wall_times(cfg: dict) -> tuple:
    leg = cfg["leg_cells"] * cfg["step_interval"]
    return (leg, 2 * leg, 3 * leg, 4 * leg)


def sched_offset(copy: str, step: int, cfg: dict) -> tuple:
    """Offset (rows, columns) of the frozen map during 1-indexed step `step`; (0, 0) at step 0."""
    if copy not in SC.LOOPS or step <= 0:
        return (0, 0)
    L, I = cfg["leg_cells"], cfg["step_interval"]
    t1, t2, t3, t4 = wall_times(cfg)
    if step > t4:
        return (0, 0)
    leg = 0 if step <= t1 else 1 if step <= t2 else 2 if step <= t3 else 3
    k = (step - leg * L * I - 1) // I + 1
    if copy == "cw":
        return ((-k, 0), (-L, k), (-L + k, L), (0, L - k))[leg]
    return ((0, k), (-k, L), (-L, L - k), (-L + k, 0))[leg]


def checkpoints(cfg: dict) -> dict:
    """step -> tag of the full state stored after that step (A_tag, G_tag, F_tag)."""
    t1, t4, I, steps = wall_times(cfg)[0], wall_times(cfg)[3], cfg["step_interval"], cfg["steps"]
    pairs = ((EARLY, "early20"), (t1 - STRADDLE, "t1_pre"), (t1 + STRADDLE, "t1_post"),
             (t4 - I - STRADDLE, "arr_pre"), (t4 - I + STRADDLE, "arr_post"),
             (steps - PRE, "pre20"), (steps, "end"))
    out = dict(pairs)
    require(len(out) == len(pairs) and min(out) > 0 and max(out) == steps, "checkpoints collide")
    return out


def stop_times(cfg: dict) -> list:
    """Steps after which the state is looked at. The sensor offset is constant between stops."""
    stops = set(range(SAMPLE_EVERY, cfg["steps"] + 1, SAMPLE_EVERY))
    stops |= set(checkpoints(cfg)) | set(wall_times(cfg))
    stops = sorted(stops)
    for copy in SC.LOOPS:
        for a, b in zip([0] + stops, stops):
            require(sched_offset(copy, a + 1, cfg) == sched_offset(copy, b, cfg),
                    "the map moves inside a block")
    return stops


def check_cfg(cfg: dict):
    require(cfg["steps"] == 4 * cfg["leg_cells"] * cfg["step_interval"] + cfg["hold_steps"],
            "steps do not match the loop")
    require(cfg["steps"] % SAMPLE_EVERY == 0 and cfg["frame_every"] % SAMPLE_EVERY == 0,
            "steps and frames must fall on sample times")
    require(cfg["mature_steps"] > PRE, "maturation is too short")


def fixed_body_mirror(A) -> np.ndarray:
    """Fixed range body map: the densest cell gets the lowest level. Cells of equal density share
    the mean of the levels they span, so position is never used to break a tie."""
    a = np.asarray(A, dtype=np.float64).sum(axis=0)
    require(a.size == N, "unexpected grid")
    s = np.sort(a, axis=None)
    lo = np.searchsorted(s, a.ravel(), side="left")
    hi = np.searchsorted(s, a.ravel(), side="right")
    return (0.5 * (LEVELS[lo] + LEVELS[hi - 1])).reshape(a.shape)


def twin_body(A0) -> np.ndarray:
    z = np.random.default_rng(TWIN_SEED).standard_normal(A0.shape)
    return A0 * (1.0 + TWIN_SIZE * z)


# ------------------------------- engine -------------------------------
def build_world(seed: int) -> SimpleNamespace:
    import jax
    jax.config.update("jax_enable_x64", True)
    from scripts.food_selection import build_run

    r = build_run(SPECIES, seed, "treat", True, transport="per_channel", kappa=3.0,
                  food_sense=10.0)
    require(r.cfg.food_sense == 10.0, "food sensing is not on")
    require(float(np.abs(np.asarray(r.w.light)).sum()) == 0.0, "light must be zero")
    return r


def make_block(r, live: bool):
    """f(A, G, F, sensor_map, n) -> (A, G, F, smallest density): n steps of the engine's order.
    With live the food sensor reads the current food field and sensor_map is ignored."""
    import jax
    import jax.numpy as jnp
    from engine import neural_field as nf
    from engine import nutrient as nu

    cfg, food = r.cfg, r.food

    def block(A, G, F, smap, n, light, p, bank):
        khat, ksrc = bank

        def body(_, carry):
            a, g, f, low = carry
            U = nf.perceive(a, khat, ksrc)
            Ff = nf.food_features(f if live else smap, p, bank, cfg)
            E, gain, theta = nf.sensorimotor(U, a, g, light, p, cfg, Ff)
            dy, dx = nf.flow_field(E, gain, theta, a, cfg, g)
            a, g = nf.reintegrate(a, g, dy, dx, cfg)
            a, f, _, _ = nu.react_stats(a, f, food)
            f = nu.diffuse(f, food.diffusion)
            return a, g, f, jnp.minimum(low, jnp.minimum(jnp.min(a), jnp.min(f)))

        return jax.lax.fori_loop(0, n, body, (A, G, F, jnp.full((), jnp.inf)))

    fn = jax.jit(block)
    return lambda A, G, F, smap, n: fn(A, G, F, smap, n, r.w.light, r.p, r.w.bank)


def mature(r, mature_steps: int):
    """Live sensing from the constructed world. Returns (state at mature_steps - 20, state at
    mature_steps, largest relative drift of body plus food over the chunks)."""
    from engine import nutrient as nu

    A, G, F = r.A, r.G, r.F
    total0 = float(np.sum(np.asarray(A))) + float(np.sum(np.asarray(F)))
    t, drift = 0, 0.0

    def advance(n):
        nonlocal A, G, F, t, drift
        A, G, F, _, _ = nu.rollout_logged(A, G, F, r.w.light, r.p, r.w.bank, r.cfg, r.food, n)
        t += n
        total = float(np.sum(np.asarray(A))) + float(np.sum(np.asarray(F)))
        drift = float(np.maximum(drift, abs(total - total0) / total0))

    while t < mature_steps - PRE:
        advance(min(MATURE_CHUNK, mature_steps - PRE - t))
    pre = tuple(np.array(x, dtype=np.float64) for x in (A, G, F))
    advance(PRE)
    return pre, tuple(np.array(x, dtype=np.float64) for x in (A, G, F)), drift


def run_copy(block, copy: str, A0, G0, F0, cfg: dict, progress=lambda t: None):
    """One copy from the matured state. Returns (arrays for the npz, run facts)."""
    import jax.numpy as jnp

    steps, L = cfg["steps"], cfg["leg_cells"]
    B0 = A0.sum(axis=0)
    M0 = fixed_body_mirror(A0)
    start = (twin_body(A0) if copy == "twin" else A0, G0, F0)
    A, G, F = (jnp.asarray(x) for x in start)
    total0 = float(np.sum(start[0])) + float(np.sum(start[2]))
    shifted = {k: np.roll(B0, off, axis=(0, 1)) for k, off in SC.corners(L).items()}
    series = {k: [] for k in ("t", "body", "food", "max_a", "corr_H", "corr_N", "corr_NE",
                              "corr_E", "corr_sched")}
    frame_t, frames, rec = [], [], {}
    walls = {t: f"B_w{i + 1}" for i, t in enumerate(wall_times(cfg))}
    marks = checkpoints(cfg)
    maps = {}
    drift = 0.0
    low = float(min(start[0].min(), start[2].min()))

    def sample(t, a, f):
        B = a.sum(axis=0)
        series["t"].append(t)
        series["body"].append(float(a.sum()))
        series["food"].append(float(f.sum()))
        series["max_a"].append(float(a.max()))
        for k, m in shifted.items():
            series[f"corr_{k}"].append(SC.rank_corr(B, m))
        series["corr_sched"].append(
            SC.rank_corr(B, np.roll(B0, sched_offset(copy, t, cfg), axis=(0, 1))))
        if t % cfg["frame_every"] == 0:
            frame_t.append(t)
            frames.append(B.astype(np.float32))

    sample(0, start[0], start[2])
    t = 0
    for stop in stop_times(cfg):
        offset = sched_offset(copy, t + 1, cfg)
        if offset not in maps:
            maps[offset] = jnp.asarray(np.roll(M0, offset, axis=(0, 1)))
        A, G, F, seen = block(A, G, F, maps[offset], stop - t)
        t = stop
        a, f = np.asarray(A), np.asarray(F)
        drift = float(np.maximum(drift, abs(float(a.sum()) + float(f.sum()) - total0) / total0))
        low = float(np.minimum(low, float(seen)))
        if t % SAMPLE_EVERY == 0:
            sample(t, a, f)
        if t in walls:
            rec[walls[t]] = a.sum(axis=0)
        if t in marks:
            for name, value in (("A", A), ("G", G), ("F", F)):
                rec[f"{name}_{marks[t]}"] = np.array(value, dtype=np.float64)
        if t % 4000 == 0 or t == steps:
            progress(t)

    rec["t"] = np.array(series.pop("t"), dtype=np.int64)
    rec.update({k: np.array(v, dtype=np.float64) for k, v in series.items()})
    rec["frame_t"] = np.array(frame_t, dtype=np.int64)
    rec["frames"] = np.stack(frames).astype(np.float32)
    require(all(np.isfinite(v).all() for v in rec.values()) and math.isfinite(low),
            "a value is not finite")
    require(low >= 0.0, "negative density")
    require(drift <= SC.MASS_TOL, "body plus food is not conserved")
    return rec, {"max_rel_drift": drift, "min_density": low,
                 "end_state_sha256": SC.digest(rec["A_end"], rec["G_end"], rec["F_end"])}


# ------------------------------- files -------------------------------
def atomic(path: Path, write) -> None:
    tmp = path.with_name(path.name + ".tmp")
    with open(tmp, "wb") as f:
        write(f)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


def write_json(path: Path, obj) -> None:
    text = json.dumps(obj, indent=1, sort_keys=True, allow_nan=False) + "\n"
    atomic(path, lambda f: f.write(text.encode()))


def machine() -> dict:
    cpu = platform.processor()
    try:
        cpu = next(line.split(":", 1)[1].strip() for line in
                   Path("/proc/cpuinfo").read_text().splitlines() if line.startswith("model name"))
    except (OSError, StopIteration):
        pass
    return {"cpu": cpu, "python": platform.python_version(), "numpy": np.__version__,
            "jax": importlib.metadata.version("jax")}


def source_hashes() -> dict:
    return {f: SC.file_sha(ROOT / f) for f in SOURCES}


def check_manifest() -> dict:
    require(MANIFEST.is_file(), "no frozen manifest; run --freeze first")
    manifest = json.loads(MANIFEST.read_text())
    want, got = manifest["source_sha256"], source_hashes()
    bad = sorted(f for f in set(want) | set(got) if want.get(f) != got.get(f))
    require(not bad, f"source files differ from the frozen manifest: {bad}")
    return manifest


def git(*args) -> str:
    return subprocess.run(["git", "-C", str(ROOT), *args], check=True, capture_output=True,
                          text=True).stdout.strip()


def freeze() -> int:
    """Write the manifest. No world is advanced."""
    require(not MANIFEST.exists(), "the manifest already exists")
    require(not git("status", "--porcelain", "--untracked-files=all"),
            "the working tree is not clean")
    MANIFEST.parent.mkdir(exist_ok=True)
    write_json(MANIFEST, {"schema": "loop-body-map-manifest/1",
                          "code_commit": git("rev-parse", "HEAD"),
                          "source_sha256": source_hashes()})
    print("manifest written:", len(SOURCES), "source files")
    return 0


# ------------------------------- phase A -------------------------------
def load_start(folder: Path, seed: int, cfg: dict):
    """The verified matured start of a world, or None when it has not been written. A start that
    exists but does not verify is kept and stops the run."""
    npz, side = folder / "start.npz", folder / "start.meta.json"
    if not (npz.is_file() and side.is_file()):
        return None
    meta = json.loads(side.read_text())
    with np.load(npz, allow_pickle=False) as z:
        arrays = {k: np.array(z[k]) for k in ("A", "G", "F", "A_pre20", "G_pre20", "F_pre20")}
    require(meta["seed"] == seed and meta["mature_steps"] == cfg["mature_steps"]
            and meta["source_sha256"] == source_hashes()
            and meta["start_state_sha256"] == SC.digest(arrays["A"], arrays["G"], arrays["F"])
            and meta["npz_sha256"] == SC.file_sha(npz),
            f"existing start of seed {seed} does not verify; it is kept, use a new output folder")
    return arrays, meta


def maturation_gate(A, F, drift) -> bool:
    return bool(np.isfinite(A).all() and np.isfinite(F).all() and A.sum() > 1.0 and F.sum() > 0.0
                and A.min() >= 0.0 and F.min() >= 0.0 and drift <= SC.MASS_TOL)


def prepare_world(seed: int, cfg: dict, out: Path) -> None:
    folder = out / str(seed)
    folder.mkdir(parents=True, exist_ok=True)
    if load_start(folder, seed, cfg) is not None:
        return
    r = build_world(seed)
    initial = SC.digest(r.A, r.G, r.F)
    pre, end, drift = mature(r, cfg["mature_steps"])
    A, G, F = end
    require(maturation_gate(A, F, drift) and np.isfinite(G).all(),
            f"seed {seed} fails the maturation gate")
    arrays = dict(A=A, G=G, F=F, A_pre20=pre[0], G_pre20=pre[1], F_pre20=pre[2])
    atomic(folder / "start.npz", lambda f: np.savez(f, **arrays))
    write_json(folder / "start.meta.json", {
        "seed": seed, "group": SC.group_of(seed), "mature_steps": cfg["mature_steps"],
        "initial_state_sha256": initial, "start_state_sha256": SC.digest(A, G, F),
        "body_0": float(A.sum()), "food_0": float(F.sum()), "max_rel_drift": drift,
        "machine": machine(), "source_sha256": source_hashes(),
        "npz_sha256": SC.file_sha(folder / "start.npz")})


# ------------------------------- phase B -------------------------------
def finished(folder: Path, copy: str, cfg: dict, start_sha: str):
    """The sidecar of a complete copy, else None. A complete copy made from other code, start or
    settings is never replaced: it stops the run."""
    side, npz = folder / f"{copy}.run.json", folder / f"{copy}.npz"
    if not (side.is_file() and npz.is_file()):
        return None
    got = json.loads(side.read_text())
    want = {"copy": copy, "steps": cfg["steps"], "leg_cells": cfg["leg_cells"],
            "step_interval": cfg["step_interval"], "hold_steps": cfg["hold_steps"],
            "start_state_sha256": start_sha, "source_sha256": source_hashes(),
            "npz_sha256": SC.file_sha(npz)}
    bad = sorted(k for k, v in want.items() if got.get(k) != v)
    require(not bad, f"existing result {folder.name}/{copy} differs in {bad}; "
                     "it is kept, use a new output folder")
    return got


def copy_world(seed: int, copy: str, cfg: dict, out: Path) -> None:
    t0 = time.perf_counter()
    folder = out / str(seed)
    got = load_start(folder, seed, cfg)
    require(got is not None, f"seed {seed} has no start")
    arrays, start = got
    if finished(folder, copy, cfg, start["start_state_sha256"]):
        return
    require(machine() == start["machine"], f"seed {seed} was matured on another machine")
    r = build_world(seed)
    rec, facts = run_copy(
        make_block(r, live=copy == "food"), copy, arrays["A"], arrays["G"], arrays["F"], cfg,
        progress=lambda t: print(f"seed {seed} copy {copy} step {t} "
                                 f"wall {time.perf_counter() - t0:.1f}", flush=True))
    npz = folder / f"{copy}.npz"
    atomic(npz, lambda f: np.savez(f, **rec))
    write_json(folder / f"{copy}.run.json", {
        "seed": seed, "copy": copy, **{k: cfg[k] for k in ("steps", "leg_cells", "step_interval",
                                                         "hold_steps")},
        "wall_s": time.perf_counter() - t0, **facts, "machine": machine(),
        "start_state_sha256": start["start_state_sha256"], "source_sha256": source_hashes(),
        "npz_sha256": SC.file_sha(npz)})


def write_meta(seed: int, cfg: dict, out: Path) -> bool:
    """meta.json, once all five copies exist. Returns whether it was written."""
    folder = out / str(seed)
    got = load_start(folder, seed, cfg)
    if got is None:
        return False
    arrays, start = got
    runs = [finished(folder, c, cfg, start["start_state_sha256"]) for c in COPIES]
    if any(r is None for r in runs):
        return False
    require(all(r["machine"] == start["machine"] for r in runs),
            f"seed {seed}: the copies and the start come from different machines")
    M0 = fixed_body_mirror(arrays["A"])
    require(M0.min() >= LOW and M0.max() <= HIGH and abs(M0.sum() - SC.MAP_SUM) <= SC.MAP_SUM_TOL,
            f"seed {seed}: the body map is out of range")
    write_json(folder / "meta.json", {
        "seed": seed, "group": SC.group_of(seed), **{k: cfg[k] for k in SC.PROFILE_KEYS},
        "start_state_sha256": start["start_state_sha256"], "m0_sha256": SC.digest(M0),
        "copies": [{k: r[k] for k in ("copy", "wall_s", "max_rel_drift", "end_state_sha256")}
                   for r in runs],
        "machine": start["machine"]})
    return True


# ------------------------------- processes -------------------------------
def pool(jobs: list, workers: int) -> int:
    """Each job in its own process pinned to one core, at most `workers` at once."""
    cores = sorted(os.sched_getaffinity(0))
    require(1 <= workers <= len(cores), f"--workers must be between 1 and {len(cores)}")
    env = dict(os.environ, JAX_PLATFORMS="cpu", JAX_ENABLE_X64="1", OMP_NUM_THREADS="1",
               OPENBLAS_NUM_THREADS="1", MKL_NUM_THREADS="1",
               XLA_FLAGS="--xla_cpu_multi_thread_eigen=false intra_op_parallelism_threads=1")
    queue, free, running, failed = list(jobs), cores[:workers], {}, 0
    try:
        while queue or running:
            while queue and free:
                job, core = queue.pop(0), free.pop(0)
                proc = subprocess.Popen(
                    [sys.executable, "-B", str(Path(__file__).resolve()), "--worker",
                     json.dumps(dict(job, core=core))], env=env)
                running[proc] = (job, core)
            time.sleep(0.2)
            for proc in [p for p in running if p.poll() is not None]:
                job, core = running.pop(proc)
                free.append(core)
                if proc.returncode:
                    failed += 1
                    print(f"seed {job['seed']} {job.get('copy', 'maturation')} FAILED, "
                          f"exit {proc.returncode}", flush=True)
    finally:
        for proc in running:
            proc.kill()
    return failed


def worker(job: dict) -> int:
    os.sched_setaffinity(0, {job["core"]})
    if "copy" in job:
        copy_world(job["seed"], job["copy"], job["cfg"], Path(job["out"]))
    else:
        prepare_world(job["seed"], job["cfg"], Path(job["out"]))
    return 0


def run_worlds(seeds: list, copies: list, cfg: dict, out: Path, workers: int) -> int:
    """Phase A for every seed that needs it, then the listed copies (none for --prepare)."""
    check_cfg(cfg)
    base = {"cfg": cfg, "out": str(out)}
    need = []
    for seed in seeds:
        (out / str(seed)).mkdir(parents=True, exist_ok=True)
        if load_start(out / str(seed), seed, cfg) is None:
            need.append({**base, "seed": seed})
    failed = pool(need, workers)
    jobs = []
    for seed in seeds:
        got = load_start(out / str(seed), seed, cfg)
        if got is None:
            continue
        sha = got[1]["start_state_sha256"]
        jobs += [{**base, "seed": seed, "copy": c} for c in copies
                 if not finished(out / str(seed), c, cfg, sha)]
    failed += pool(jobs, workers)
    if copies:
        for seed in seeds:
            done = write_meta(seed, cfg, out)
            print(f"seed {seed} {'closed' if done else 'open'}", flush=True)
    print("FAILED JOBS" if failed else "done", flush=True)
    return 1 if failed else 0


def parse_seeds(spec: str) -> list:
    out = []
    for part in spec.split(","):
        if ".." in part:
            a, b = part.split("..")
            require(int(a) <= int(b), "empty seed range")
            out += range(int(a), int(b) + 1)
        else:
            out.append(int(part))
    require(len(set(out)) == len(out) and out, "seeds must be distinct")
    return out


def main(argv) -> int:
    if argv[:1] == ["--worker"] and len(argv) == 2:
        return worker(json.loads(argv[1]))
    ap = argparse.ArgumentParser(allow_abbrev=False)
    for flag in ("--freeze", "--check-manifest", "--prepare", "--practice"):
        ap.add_argument(flag, action="store_true")
    ap.add_argument("--seeds")
    ap.add_argument("--practice-seed", type=int)
    ap.add_argument("--copy", choices=COPIES)
    ap.add_argument("--out", type=Path)
    ap.add_argument("--workers", type=int, default=1)
    a = ap.parse_args(argv)
    if a.freeze or a.check_manifest:
        require(len(argv) == 1, "--freeze and --check-manifest take no other option")
        if a.freeze:
            return freeze()
        check_manifest()
        print("sources match the frozen manifest")
        return 0
    require(a.out is not None, "--out is required")
    if a.practice:
        require(a.seeds is None and a.practice_seed is not None,
                "--practice takes --practice-seed and no --seeds")
        require(a.practice_seed not in TEST_SEEDS, "seeds 101..110 are test worlds")
        seeds, cfg = [a.practice_seed], PRACTICE
    else:
        require(a.seeds is not None and a.practice_seed is None, "--seeds is required")
        seeds, cfg = parse_seeds(a.seeds), REAL
        require(set(seeds) <= set(TEST_SEEDS), "real runs take seeds within 101..110 only")
        check_manifest()
    require(not (a.prepare and a.copy), "--prepare takes no --copy")
    copies = [] if a.prepare else [a.copy] if a.copy else list(COPIES)
    return run_worlds(seeds, copies, cfg, a.out, a.workers)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
