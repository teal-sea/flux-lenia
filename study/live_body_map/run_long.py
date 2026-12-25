"""Long run: can a map of its own body do the job of food sensing? (OSCILLIS, 15 saved states)

Six copies of each saved world are stepped for 50,000 steps. The only thing that differs between
them is what the food sensor receives. Design, gates and rule: PROTOCOL.md.

    python -B study/live_body_map/run_long.py --freeze
    python -B study/live_body_map/run_long.py --batch 51,52,... --out DIR --workers N
    python -B study/live_body_map/run_long.py --outside FILE.npz --seed ID --steps T --out DIR

--freeze writes frozen/manifest.json and advances no world. It needs a clean git tree. --batch and
--outside need no git. --outside is practice on a world that is not in the test set.
Nothing here prints a feeding or pattern result.
"""
from __future__ import annotations

import dataclasses
import hashlib
import importlib.metadata
import importlib.util
import json
import math
import os
import platform
import resource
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


RC = _load("cue_accuracy_runner", ROOT / "study/cue_accuracy/run_cue.py")   # inventory, digest
SC = _load("live_body_map_score", HERE / "score.py")                         # rank correlation
GateError = RC.GateError

BASE = "2875bc415d469d8ed5079838a8323b134d554812"
MANIFEST = HERE / "frozen" / "manifest.json"
COPIES = SC.COPIES
T_REAL = 50000
CHUNK = 100
SEEDS = SC.TEST_SEEDS
LOW, HIGH, N = 0.012, 0.021, 128 * 128
LEVELS = np.linspace(LOW, HIGH, N, dtype=np.float64)[::-1].copy()   # LEVELS[0] is for the emptiest cell
TWIN_SEED, TWIN_SIZE = 7, 1e-9
LATE_SEEDS = (51, 56, 61)
FRAME_TIMES = (0, 100, 300, 1000, 3000, 5000)
MEAL_ARM = {"food": "real_H", "live": "mirror_H", "frozen": "mirror_H", "flat": "mirror_mean",
            "blind": "blind"}
MEAL_TOL, DECAY_TOL, MASS_TOL, BOOK_TOL = 1e-12, 1e-12, 1e-10, 1e-9
MIRROR_PRED = "study/body_mirror/frozen/predictions.json"
MIRROR_RAW = "study/body_mirror/results/raw.json"
SOURCES = (
    "study/live_body_map/PROTOCOL.md", "study/live_body_map/run_long.py",
    "study/live_body_map/score.py", "engine/__init__.py", "engine/neural_field.py",
    "engine/nutrient.py", "engine/novelty_oracle.py", "scripts/food_selection.py",
    "outputs/species/SPECIES_001_OSCILLIS_genome.json", "study/cue_accuracy/run_cue.py",
    "study/cue_accuracy/score.py", "study/reached_flow/run_reached.py",
    "study/threshold_flow/run_fixture.py", "study/threshold_flow/frozen/predictions.json",
    "study/triple_response/run_fixture.py", "study/marked_l/run_fixture.py",
    "study/triple_law/verify_tiles.py", "study/reached_flow/verification/archive-identities.json",
    MIRROR_PRED, MIRROR_RAW)
COPY_GATES = ("settings", "step0_map", "finite", "no_negative_density", "mass_conserved",
              "decayed_equals_rate_times_arrived", "books_balanced")
NA = "not applicable"

digest = RC.digest


def state_digest(A, G, F) -> str:
    return RC.RR.state_digest(A, G, F)


def file_sha(path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


# ------------------------------- world and copies -------------------------------
def world_env() -> SimpleNamespace:
    """The published world construction (seed 442), with sensing on and off."""
    import jax
    jax.config.update("jax_enable_x64", True)
    import jax.numpy as jnp
    from engine import neural_field as nf
    from engine import nutrient as nu
    from scripts.food_selection import build_run

    run = build_run("SPECIES_001_OSCILLIS", 442, "treat", True, "per_channel", 3.0, 10.0)
    cfg = run.cfg
    if float(np.asarray(run.w.light).sum()) != 0.0:
        raise GateError("light must be zero")
    return SimpleNamespace(jax=jax, jnp=jnp, nf=nf, nu=nu, cfg=cfg,
                           off_cfg=dataclasses.replace(cfg, food_sense=0.0), food=run.food,
                           p=run.p, bank=run.w.bank, light=jnp.zeros((cfg.size, cfg.size)))


def _map(env, A):
    """Fixed-range body map. Cells of equal density share the mean of the levels they span, so
    position is never used to break a tie."""
    jnp = env.jnp
    a = jnp.sum(A, axis=0).ravel()
    s = jnp.sort(a)
    lo = jnp.searchsorted(s, a, side="left")
    hi = jnp.searchsorted(s, a, side="right")
    levels = jnp.asarray(LEVELS)
    return (0.5 * (levels[lo] + levels[hi - 1])).reshape(A.shape[-2:])


def body_map(env, A) -> np.ndarray:
    return np.asarray(_map(env, env.jnp.asarray(A)))


def _sensor_map(env, copy, A, F, frozen):
    if copy in ("food", "twin"):
        return F
    if copy in ("live", "flat"):
        return _map(env, A)
    if copy == "frozen":
        return frozen
    return None                                                       # blind


def _features(env, copy, A, F, frozen, p, bank):
    m = _sensor_map(env, copy, A, F, frozen)
    if m is None:
        return None
    f = env.nf.food_features(m, p, bank, env.cfg)
    if copy == "flat":
        f = env.jnp.broadcast_to(f.mean(axis=(1, 2), keepdims=True), f.shape)
    return f


def sensor_map(env, copy, A, F, frozen):
    return _sensor_map(env, copy, env.jnp.asarray(A), env.jnp.asarray(F),
                       None if frozen is None else env.jnp.asarray(frozen))


def sensor_features(env, copy, A, F, frozen):
    return _features(env, copy, env.jnp.asarray(A), env.jnp.asarray(F), env.jnp.asarray(frozen),
                     env.p, env.bank)


def _step(env, copy, A, G, F, frozen, light, p, bank):
    """engine.nutrient._step_core with only the food sensor input chosen by the copy. Also returns
    the body total after transport and the smallest density seen in the step."""
    jnp, nf, nu, food = env.jnp, env.nf, env.nu, env.food
    cfg = env.off_cfg if copy == "blind" else env.cfg
    khat, ksrc = bank
    U = nf.perceive(A, khat, ksrc)
    Ff = _features(env, copy, A, F, frozen, p, bank)
    E, gain, theta = nf.sensorimotor(U, A, G, light, p, cfg, Ff)
    dy, dx = nf.flow_field(E, gain, theta, A, cfg, G)
    A, G = nf.reintegrate(A, G, dy, dx, cfg)
    arrived, low = jnp.sum(A), jnp.min(A)
    A, F, eaten, decayed = nu.react_stats(A, F, food)
    F = nu.diffuse(F, food.diffusion)
    return A, G, F, eaten, decayed, arrived, jnp.minimum(low, jnp.minimum(jnp.min(A), jnp.min(F)))


def compiled_step(env, copy):
    """f(A, G, F, frozen_map) -> (A, G, F, eaten, decayed, arrived_total, min_density)."""
    fn = env.jax.jit(lambda *a: _step(env, copy, *a))
    return lambda A, G, F, frozen: fn(A, G, F, frozen, env.light, env.p, env.bank)


def compiled_chunk(env, copy):
    """CHUNK steps as one lax.scan: (A, G, F, eaten sum, decayed sum, min density)."""
    jax, jnp = env.jax, env.jnp

    def chunk(A, G, F, frozen, light, p, bank):
        def body(carry, _):
            a, g, f, e, d, low = carry
            a, g, f, de, dd, _, m = _step(env, copy, a, g, f, frozen, light, p, bank)
            return (a, g, f, e + de, d + dd, jnp.minimum(low, m)), None
        zero = jnp.zeros(())
        return jax.lax.scan(body, (A, G, F, zero, zero, jnp.full((), jnp.inf)), None,
                            length=CHUNK)[0]

    fn = jax.jit(chunk)
    return lambda A, G, F, frozen: fn(A, G, F, frozen, env.light, env.p, env.bank)


def start_state(copy, A, G, F):
    if copy == "twin":
        z = np.random.default_rng(TWIN_SEED).standard_normal((3, 128, 128))
        A = A * (1 + TWIN_SIZE * z)
    return A, G, F


def run_copy(env, copy, A0, G0, F0, steps, late=False, progress=lambda t: None):
    """One copy from the published start (A0, G0, F0). Returns (arrays for the npz, checks).
    Steps 1..100 and the last 100 are single steps, the rest are scans of 100."""
    if steps % CHUNK or steps < 2 * CHUNK:
        raise GateError("steps must be a multiple of 100 and at least 200")
    jnp = env.jnp
    reference = A0.sum(axis=0)
    frozen = jnp.asarray(_map(env, jnp.asarray(A0)))
    start = start_state(copy, A0, G0, F0)
    A, G, F = map(jnp.asarray, start)
    single, chunk = compiled_step(env, copy), compiled_chunk(env, copy)
    rate = env.food.decay
    total0 = float(np.sum(start[0])) + float(np.sum(start[2]))

    rec = {k: np.zeros(CHUNK) for k in ("first_eaten", "first_decayed", "first_food")}
    series = {k: [] for k in ("t", "body", "food", "eaten", "decayed", "held")}
    frame_t, frames = [], []
    worst = {"drift": 0.0, "decay": 0.0, "low": math.inf, "books": 0.0}
    seconds = {"single": [], "chunk": []}

    def drift(body, food):
        worst["drift"] = float(np.maximum(worst["drift"], abs(body + food - total0) / total0))

    def record(t, eaten, decayed):
        a, f = np.asarray(A), np.asarray(F)
        total = a.sum(axis=0)
        body, food = float(np.sum(a)), float(np.sum(f))
        if t:
            pb, pf = series["body"][-1], series["food"][-1]
            for miss in (abs((body - pb) - (eaten - decayed)) / pb,
                         abs((food - pf) - (decayed - eaten)) / pf):
                worst["books"] = float(np.maximum(worst["books"], miss))
        drift(body, food)
        for k, v in zip(series, (t, body, food, eaten, decayed, SC.rank_corr(total, reference))):
            series[k].append(v)
        if t in FRAME_TIMES or (t and t % 5000 == 0):
            frame_t.append(t)
            frames.append(total.astype(np.float32))
        if t and (t % 5000 == 0 or t == steps):
            progress(t)

    record(0, 0.0, 0.0)
    eaten_block, decayed_block = [], []
    t = 0
    while t < steps:
        if t < CHUNK or t >= steps - CHUNK:
            before = float(np.sum(np.asarray(F))) if t < CHUNK else None
            c0 = time.perf_counter()
            A, G, F, e, d, arrived, low = single(A, G, F, frozen)
            e, d, arrived = float(e), float(d), float(arrived)
            seconds["single"].append(time.perf_counter() - c0)
            t += 1
            if t <= CHUNK:
                rec["first_eaten"][t - 1], rec["first_decayed"][t - 1] = e, d
                rec["first_food"][t - 1] = before
            eaten_block.append(e)
            decayed_block.append(d)
            worst["decay"] = float(np.maximum(worst["decay"], abs(d - rate * arrived) / (rate * arrived)))
            worst["low"] = float(np.minimum(worst["low"], float(low)))
            drift(float(np.sum(np.asarray(A))), float(np.sum(np.asarray(F))))
            if t == 20:
                rec["a20"], rec["F20"] = np.asarray(A).sum(axis=0), np.array(F)
            if late and t == steps - 20:
                rec["A_late"], rec["G_late"], rec["F_late"] = np.array(A), np.array(G), np.array(F)
            if t % CHUNK == 0:
                record(t, math.fsum(eaten_block), math.fsum(decayed_block))
                eaten_block, decayed_block = [], []
        else:
            c0 = time.perf_counter()
            A, G, F, e, d, low = chunk(A, G, F, frozen)
            e, d = float(e), float(d)
            seconds["chunk"].append(time.perf_counter() - c0)
            t += CHUNK
            worst["low"] = float(np.minimum(worst["low"], float(low)))
            record(t, e, d)

    rec["A_end"], rec["G_end"], rec["F_end"] = np.array(A), np.array(G), np.array(F)
    rec["t"] = np.array(series.pop("t"), dtype=np.int64)
    rec.update({k: np.array(v, dtype=np.float64) for k, v in series.items()})
    rec["frame_t"] = np.array(frame_t, dtype=np.int64)
    rec["frames"] = np.stack(frames).astype(np.float32)
    finite = all(np.isfinite(v).all() for v in rec.values()) and math.isfinite(worst["low"])
    checks = {
        "gates": {"finite": bool(finite), "no_negative_density": bool(worst["low"] >= 0),
                  "mass_conserved": bool(worst["drift"] <= MASS_TOL),
                  "decayed_equals_rate_times_arrived": bool(worst["decay"] <= DECAY_TOL),
                  "books_balanced": bool(worst["books"] <= BOOK_TOL)},
        "max_rel_drift": worst["drift"], "max_rel_decay_gap": worst["decay"],
        "max_rel_book_gap": worst["books"], "start_sha256": state_digest(*start),
        "meal_fraction": float(rec["first_eaten"][0] / rec["first_food"][0]),
        # first call of each kind holds the compilation
        "ms_per_step": {
            "single": 1e3 * float(np.median(seconds["single"][1:])),
            "chunk": (1e3 * float(np.median(seconds["chunk"][1:])) / CHUNK
                      if len(seconds["chunk"]) > 1 else None),
            "first_single_call_s": seconds["single"][0],
            "first_chunk_call_s": seconds["chunk"][0] if seconds["chunk"] else None}}
    return rec, checks


# ------------------------------- inputs -------------------------------
def load_inventory() -> dict:
    """The 15 sensing-on states, verified by the earlier study's inventory()."""
    rows, arrays = RC.inventory()
    return {r["seed"]: {"arrays": a, "group": r["group"], "state_sha256": r["state_sha256"],
                        "file_sha256": r["file_sha256"], "path": r["path"]}
            for r, a in zip(rows, arrays) if r["side"] == "Y"}


def published() -> dict:
    """Published one-meal records of the body mirror study: map digests and fractions."""
    maps = {r["seed"]: r["cue_sha256"] for r in json.loads((ROOT / MIRROR_PRED).read_text())["rows"]
            if r["side"] == "Y" and r["arm"] == "mirror_H"}
    frac = {(r["seed"], r["arm"]): r["fraction"]
            for r in json.loads((ROOT / MIRROR_RAW).read_text())["rows"] if r["side"] == "Y"}
    return {s: {"map_sha256": maps[s], "fraction": {c: frac[(s, a)] for c, a in MEAL_ARM.items()}}
            for s in SEEDS}


def source_hashes() -> dict:
    return {f: file_sha(ROOT / f) for f in SOURCES}


def check_manifest() -> dict:
    if not MANIFEST.exists():
        raise GateError("no frozen manifest; run --freeze first")
    manifest = json.loads(MANIFEST.read_text())
    want, got = manifest["source_sha256"], source_hashes()
    bad = sorted(f for f in set(want) | set(got) if want.get(f) != got.get(f))
    if bad:
        raise GateError(f"source files differ from the frozen manifest: {bad}")
    return manifest


def machine() -> dict:
    cpu = platform.processor()
    try:
        cpu = next(line.split(":", 1)[1].strip() for line in
                   Path("/proc/cpuinfo").read_text().splitlines() if line.startswith("model name"))
    except (OSError, StopIteration):
        pass
    return {"cpu": cpu, "python": platform.python_version(), "numpy": np.__version__,
            "jax": importlib.metadata.version("jax"), "jaxlib": importlib.metadata.version("jaxlib")}


# ------------------------------- files -------------------------------
def atomic(path: Path, write) -> None:
    tmp = path.with_name(path.name + ".tmp")
    with open(tmp, "wb") as f:
        write(f)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


def write_json(path: Path, obj) -> None:
    atomic(path, lambda f: f.write((json.dumps(obj, indent=1, sort_keys=True, allow_nan=False)
                                    + "\n").encode()))


def clean_json(x):
    """A non-finite number (which fails its gate) is stored as null."""
    if isinstance(x, dict):
        return {k: clean_json(v) for k, v in x.items()}
    return None if isinstance(x, float) and not math.isfinite(x) else x


def finished(folder: Path, job: dict):
    """The sidecar of a complete copy, else None. A complete copy made from other code, start or
    length is never replaced: it stops the run."""
    side, npz = folder / f"{job['copy']}.run.json", folder / f"{job['copy']}.npz"
    if not (side.exists() and npz.exists()):
        return None
    got = json.loads(side.read_text())
    if file_sha(npz) != got["npz_sha256"]:
        return None
    for key in ("steps", "source_sha256", "start_state_sha256"):
        if got[key] != job[key]:
            raise GateError(f"existing result {folder.name}/{job['copy']} has another {key}; "
                            "it is kept, use a new output folder")
    return got


# ------------------------------- one copy, one process -------------------------------
def worker(job: dict) -> int:
    t0 = time.perf_counter()
    os.sched_setaffinity(0, {job["core"]})
    seed, copy, batch = job["seed"], job["copy"], not job["practice"]
    env = world_env()
    if batch:
        A, G, F = load_inventory()[seed]["arrays"]
    else:
        A, G, F = load_world_file(job["start_file"])
    if state_digest(A, G, F) != job["start_state_sha256"]:
        raise GateError("start state differs from the one the batch was set up with")
    settings = RC.config_gates(SimpleNamespace(cfg=env.cfg, off_cfg=env.off_cfg, food=env.food))
    map_ok = True
    if batch and copy in ("live", "frozen", "flat"):
        map_ok = digest(body_map(env, A)) == job["published_map_sha256"]
    rec, checks = run_copy(
        env, copy, A, G, F, job["steps"], late=job["late"],
        progress=lambda t: print(f"seed {seed} copy {copy} step {t} "
                                 f"wall {time.perf_counter() - t0:.1f}", flush=True))
    checks["gates"].update(settings=all(settings.values()), step0_map=bool(map_ok))
    meal = None
    if batch and copy in MEAL_ARM:
        want = job["published_fraction"]
        meal = {"published": want, "got": checks["meal_fraction"],
                "abs": abs(checks["meal_fraction"] - want)}
    del checks["meal_fraction"]
    folder = Path(job["out"]) / str(seed)
    npz = folder / f"{copy}.npz"
    atomic(npz, lambda f: np.savez(f, **rec))          # numeric arrays only, uncompressed
    write_json(folder / f"{copy}.run.json", clean_json({
        **checks, "first_meal": meal, "machine": machine(), "core": job["core"],
        "wall_seconds": time.perf_counter() - t0, "cpu_seconds": time.process_time(),
        "max_rss_kb": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        "npz_sha256": file_sha(npz), "npz_bytes": npz.stat().st_size,
        **{k: job[k] for k in ("steps", "source_sha256", "start_state_sha256")}}))
    return 0


def load_world_file(path):
    with np.load(path, allow_pickle=False) as z:
        return tuple(np.array(z[k], dtype=np.float64) for k in ("A", "G", "F"))


# ------------------------------- worlds -------------------------------
def world_gates(done: dict, batch: bool) -> dict:
    """done: copy -> sidecar, for the copies that finished."""
    all_in = set(done) == set(COPIES)
    gates = {g: all_in and all(d["gates"][g] is True for d in done.values()) for g in COPY_GATES}
    gates["all_copies_complete"] = all_in
    gates["same_machine_and_software"] = len({json.dumps(d["machine"], sort_keys=True)
                                              for d in done.values()}) == 1
    if batch:
        meals = [done[c]["first_meal"] if c in done else None for c in MEAL_ARM]
        gates["first_meal"] = all(m is not None and m["abs"] is not None and m["abs"] <= MEAL_TOL
                                  for m in meals)
    else:
        gates["first_meal"] = gates["step0_map"] = NA
    return gates


def write_meta(folder: Path, world: dict, done: dict, extra: dict) -> bool:
    batch = not world["practice"]
    gates = {**world_gates(done, batch), **extra}
    by = lambda key: {c: done[c][key] for c in COPIES if c in done}
    write_json(folder / "meta.json", {
        "seed": world["seed"], "group": world["group"], "steps": world["steps"],
        "copies": list(COPIES), "practice": world["practice"], "start_file": world["start_file"],
        "start_state_sha256": world["start_state_sha256"], "start_sha256": by("start_sha256"),
        "source_sha256": world["source_sha256"],
        "software": next(({k: v for k, v in d["machine"].items() if k != "cpu"}
                          for d in done.values()), None),
        "cpu": next((d["machine"]["cpu"] for d in done.values()), None),
        "wall_seconds": by("wall_seconds"), "first_meal": by("first_meal") if batch else NA,
        "gates": gates, "max_rel_drift": by("max_rel_drift"), "complete": set(done) == set(COPIES)})
    return all(v is True or v == NA for v in gates.values())


def run_worlds(worlds: list, out: Path, workers: int, extra: dict) -> int:
    """Every copy in its own pinned process, at most `workers` at once. A failure in one world
    does not stop the others."""
    cores = sorted(os.sched_getaffinity(0))
    if not 1 <= workers <= len(cores):
        raise GateError(f"--workers must be between 1 and the {len(cores)} usable cores")
    queue, state = [], {}
    for w in worlds:
        folder = out / str(w["seed"])
        folder.mkdir(parents=True, exist_ok=True)
        st = state[w["seed"]] = {"world": w, "folder": folder, "done": {}, "left": 0, "ran": False}
        for copy in COPIES:
            job = {**w, "copy": copy, "out": str(out)}
            got = finished(folder, job)
            if got:
                st["done"][copy] = got
            else:
                queue.append(job)
                st["left"] += 1
    env = dict(os.environ, JAX_PLATFORMS="cpu", JAX_ENABLE_X64="1", OMP_NUM_THREADS="1",
               OPENBLAS_NUM_THREADS="1", MKL_NUM_THREADS="1",
               XLA_FLAGS="--xla_cpu_multi_thread_eigen=false intra_op_parallelism_threads=1")
    ok = True

    def close(st):
        nonlocal ok
        folder = st["folder"]
        if st["ran"] or not (folder / "meta.json").exists():
            ok &= write_meta(folder, st["world"], st["done"], extra)
        else:
            gates = json.loads((folder / "meta.json").read_text())["gates"]
            ok &= all(v is True or v == NA for v in gates.values())
        print(f"seed {st['world']['seed']} closed, copies complete {len(st['done'])}/6", flush=True)

    for st in state.values():
        if not st["left"]:
            close(st)
    free, running = cores[:workers], {}
    try:
        while queue or running:
            while queue and free:
                job = queue.pop(0)
                core = free.pop(0)
                proc = subprocess.Popen(
                    [sys.executable, "-B", str(Path(__file__).resolve()), "--worker",
                     json.dumps(dict(job, core=core))], env=env)
                running[proc] = (job, core)
            time.sleep(0.2)
            for proc in [p for p in running if p.poll() is not None]:
                job, core = running.pop(proc)
                free.append(core)
                st = state[job["seed"]]
                st["left"] -= 1
                st["ran"] = True
                got = finished(st["folder"], job) if proc.returncode == 0 else None
                if got:
                    st["done"][job["copy"]] = got
                else:
                    ok = False
                    print(f"seed {job['seed']} copy {job['copy']} FAILED, exit {proc.returncode}",
                          flush=True)
                if not st["left"]:
                    close(st)
    finally:
        for proc in running:
            proc.kill()
    print("all gates passed" if ok else "SOME GATES FAILED (see meta.json)", flush=True)
    return 0 if ok else 1


def batch(seeds: list, out: Path, workers: int) -> int:
    manifest = check_manifest()
    if len(set(seeds)) != len(seeds) or not set(seeds) <= set(SEEDS):
        raise GateError("seeds must be distinct and within 51..65")
    inv = load_inventory()                                   # archive checksums and state digests
    worlds = []
    for s in seeds:
        frozen = manifest["worlds"][str(s)]
        if inv[s]["state_sha256"] != frozen["state_sha256"]:
            raise GateError(f"start state of seed {s} differs from the manifest")
        worlds.append({"seed": s, "group": inv[s]["group"], "steps": T_REAL, "practice": False,
                       "late": s in LATE_SEEDS, "start_file": inv[s]["path"],
                       "start_state_sha256": frozen["state_sha256"],
                       "source_sha256": manifest["source_sha256"],
                       "published_map_sha256": frozen["map_sha256"],
                       "published_fraction_by_copy": frozen["first_meal"]})
    return run_worlds(worlds, out, workers, {"sources_equal_manifest": True,
                                             "archive_verified": True})


def outside(path: Path, seed: int, steps: int, out: Path, workers: int) -> int:
    if seed in SEEDS:
        raise GateError("seeds 51..65 are test worlds, not practice worlds")
    if steps % CHUNK or steps < 2 * CHUNK:
        raise GateError("steps must be a multiple of 100 and at least 200")
    A, G, F = load_world_file(path)
    sources = source_hashes()
    frozen = json.loads(MANIFEST.read_text())["source_sha256"] if MANIFEST.exists() else None
    world = {"seed": seed, "group": "outside", "steps": steps, "practice": True, "late": True,
             "start_file": str(path.resolve()), "start_state_sha256": state_digest(A, G, F),
             "source_sha256": sources}
    return run_worlds([world], out, workers,
                      {"sources_equal_manifest": NA if frozen is None else frozen == sources})


# ------------------------------- freeze -------------------------------
def git(*args) -> str:
    return RC.git(ROOT, *args)


def freeze() -> int:
    """Verify inputs and settings and write the manifest. No world is advanced."""
    if MANIFEST.exists():
        raise GateError("the manifest already exists")
    if git("status", "--porcelain", "--untracked-files=all"):
        raise GateError("the working tree is not clean")
    if git("diff", "--name-only", BASE, "--", ".", ":(exclude)study/live_body_map"):
        raise GateError("files outside study/live_body_map differ from the base commit")
    inv, pub, env = load_inventory(), published(), world_env()
    RC.require(RC.config_gates(SimpleNamespace(cfg=env.cfg, off_cfg=env.off_cfg, food=env.food)))
    states = {r["seed"]: r["state_sha256"] for r in
              json.loads((ROOT / MIRROR_PRED).read_text())["inputs"] if r["side"] == "Y"}
    worlds = {}
    for s in SEEDS:
        w = inv[s]
        got = digest(body_map(env, w["arrays"][0]))
        if got != pub[s]["map_sha256"] or w["state_sha256"] != states[s]:
            raise GateError(f"seed {s}: step-0 map or start state differs from the published one")
        worlds[str(s)] = {"group": w["group"], "state_sha256": w["state_sha256"],
                          "file_sha256": w["file_sha256"], "path": w["path"], "map_sha256": got,
                          "first_meal": pub[s]["fraction"]}
    MANIFEST.parent.mkdir(exist_ok=True)
    write_json(MANIFEST, {
        "schema": "live-body-map-manifest/1", "base_commit": BASE,
        "code_commit": git("rev-parse", "HEAD"), "source_sha256": source_hashes(), "worlds": worlds,
        "settings": {"cfg": dataclasses.asdict(env.cfg), "food": dataclasses.asdict(env.food),
                     "blind_gain": env.off_cfg.food_sense, "species": "SPECIES_001_OSCILLIS",
                     "world_seed": 442, "light": 0, "steps": T_REAL, "chunk": CHUNK,
                     "copies": list(COPIES), "levels": [LOW, HIGH, N],
                     "twin": [TWIN_SEED, TWIN_SIZE], "late_seeds": list(LATE_SEEDS),
                     "tolerances": {"first_meal": MEAL_TOL, "decayed": DECAY_TOL,
                                    "mass": MASS_TOL, "books": BOOK_TOL}},
        "software": {k: v for k, v in machine().items() if k != "cpu"}})
    print("manifest written:", len(worlds), "worlds,", len(SOURCES), "source files")
    return 0


def main(argv) -> int:
    if argv[:1] == ["--worker"] and len(argv) == 2:
        job = json.loads(argv[1])
        if "published_fraction_by_copy" in job:
            job["published_fraction"] = job["published_fraction_by_copy"].get(job["copy"])
        return worker(job)
    if argv == ["--freeze"]:
        return freeze()
    opts = dict(zip(argv[::2], argv[1::2]))
    if len(argv) == 6 and set(opts) == {"--batch", "--out", "--workers"}:
        return batch([int(s) for s in opts["--batch"].split(",")], Path(opts["--out"]),
                     int(opts["--workers"]))
    if set(opts) - {"--workers"} == {"--outside", "--seed", "--steps", "--out"} and len(argv) % 2 == 0:
        return outside(Path(opts["--outside"]), int(opts["--seed"]), int(opts["--steps"]),
                       Path(opts["--out"]), int(opts.get("--workers", 1)))
    raise SystemExit(__doc__)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
