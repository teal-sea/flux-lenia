"""Gradual body map: does sliding the frozen body map one cell at a time let the creature steer and
stay fed? (OSCILLIS, 10 saved states)

Six copies of each saved world are stepped for 50,000 steps. The only thing that differs between
them is the map given to the food sensor (and a 1e-9 perturbation of one starting body). In four of
them the map slides 1 cell every 500 steps until it is 32 cells from where it started.
Design, gates and rule: PROTOCOL.md.

    python -B study/gradual_body_map/run_gradual.py --freeze
    python -B study/gradual_body_map/run_gradual.py --batch 56,57,... --out DIR --workers N
    python -B study/gradual_body_map/run_gradual.py --outside FILE.npz --seed ID --steps T --out DIR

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
SC = _load("gradual_body_map_score", HERE / "score.py")                      # rank correlation, offsets
GateError = RC.GateError

BASE = "1baada17797ebba6c139353f9e3cf062d4c79251"
MANIFEST = HERE / "frozen" / "manifest.json"
COPIES, OFFSETS, TEST_SEEDS = SC.COPIES, SC.OFFSETS, SC.TEST_SEEDS
UNIT_OFFSETS, DIRS = SC.UNIT_OFFSETS, SC.DIRS
SLIDE_PERIOD, MAX_SHIFT = SC.SLIDE_PERIOD, SC.MAX_SHIFT
T_REAL = 50000
CHUNK = 100
LOW, HIGH, N = 0.012, 0.021, 128 * 128
LEVELS = np.linspace(LOW, HIGH, N, dtype=np.float64)[::-1].copy()   # LEVELS[0] is for the emptiest cell
TWIN_SEED, TWIN_SIZE = 7, 1e-9
LATE_SEEDS = (56, 61)
FRAME_TIMES = (0, 100, 300, 1000, 3000, 5000)
MAP_ARM = {"home": "mirror_H", "north": "mirror_N", "east": "mirror_E", "south": "mirror_S",
           "west": "mirror_W", "twin": "mirror_H"}
MEAL_COPY = "home"   # the only copy whose step 1 map equals a published one meal arm
MEAL_TOL, DECAY_TOL, MASS_TOL, BOOK_TOL = 1e-12, 1e-12, 1e-10, 1e-9
MIRROR_RAW = "study/body_mirror/results/raw.json"
IDENTITIES = "study/reached_flow/verification/archive-identities.json"
SOURCES = (
    "study/gradual_body_map/PROTOCOL.md", "study/gradual_body_map/run_gradual.py",
    "study/gradual_body_map/score.py", SC.JUMP_SCORE, "engine/__init__.py", "engine/neural_field.py",
    "engine/nutrient.py", "engine/novelty_oracle.py", "scripts/food_selection.py",
    "outputs/species/SPECIES_001_OSCILLIS_genome.json", "study/cue_accuracy/run_cue.py",
    "study/cue_accuracy/score.py", "study/reached_flow/run_reached.py",
    "study/threshold_flow/run_fixture.py", "study/threshold_flow/frozen/predictions.json",
    "study/triple_response/run_fixture.py", "study/marked_l/run_fixture.py",
    "study/triple_law/verify_tiles.py", IDENTITIES, MIRROR_RAW)
COPY_GATES = ("archive_and_settings", "map_digests", "schedule", "finite", "no_negative_density",
              "mass_conserved", "decayed_equals_rate_times_arrived", "books_balanced")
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


def stage_at(step: int) -> int:
    """Cells of shift in force during 1-indexed step `step`."""
    return min(MAX_SHIFT, (step - 1) // SLIDE_PERIOD + 1)


def step_offset(copy, step: int) -> tuple:
    stage = stage_at(step)
    return (stage * UNIT_OFFSETS[copy][0], stage * UNIT_OFFSETS[copy][1])


def sensor_map_at(copy, M0, step: int) -> np.ndarray:
    """The food sensor input of a copy during 1-indexed step `step`."""
    return np.roll(M0, step_offset(copy, step), axis=(0, 1))


def final_map(copy, M0) -> np.ndarray:
    return np.roll(M0, OFFSETS[copy], axis=(0, 1))


def turn_step(steps: int):
    """The stage boundary that the two turn checkpoints straddle, or None."""
    return 15500 if steps >= 15510 else 500 if steps >= 510 else None


def _step(env, A, G, F, smap, light, p, bank):
    """engine.nutrient._step_core with a constant food sensor input. Also returns the body total
    after transport and the smallest density seen in the step."""
    jnp, nf, nu, food, cfg = env.jnp, env.nf, env.nu, env.food, env.cfg
    khat, ksrc = bank
    U = nf.perceive(A, khat, ksrc)
    Ff = nf.food_features(smap, p, bank, cfg)
    E, gain, theta = nf.sensorimotor(U, A, G, light, p, cfg, Ff)
    dy, dx = nf.flow_field(E, gain, theta, A, cfg, G)
    A, G = nf.reintegrate(A, G, dy, dx, cfg)
    arrived, low = jnp.sum(A), jnp.min(A)
    A, F, eaten, decayed = nu.react_stats(A, F, food)
    F = nu.diffuse(F, food.diffusion)
    return A, G, F, eaten, decayed, arrived, jnp.minimum(low, jnp.minimum(jnp.min(A), jnp.min(F)))


def compiled_step(env):
    """f(A, G, F, sensor_map) -> (A, G, F, eaten, decayed, arrived_total, min_density)."""
    fn = env.jax.jit(lambda *a: _step(env, *a))
    return lambda A, G, F, smap: fn(A, G, F, smap, env.light, env.p, env.bank)


def compiled_chunk(env):
    """CHUNK steps as one lax.scan: (A, G, F, eaten sum, decayed sum, min density)."""
    jax, jnp = env.jax, env.jnp

    def chunk(A, G, F, smap, light, p, bank):
        def body(carry, _):
            a, g, f, e, d, low = carry
            a, g, f, de, dd, _, m = _step(env, a, g, f, smap, light, p, bank)
            return (a, g, f, e + de, d + dd, jnp.minimum(low, m)), None
        zero = jnp.zeros(())
        return jax.lax.scan(body, (A, G, F, zero, zero, jnp.full((), jnp.inf)), None,
                            length=CHUNK)[0]

    fn = jax.jit(chunk)
    return lambda A, G, F, smap: fn(A, G, F, smap, env.light, env.p, env.bank)


def start_state(copy, A, G, F):
    if copy == "twin":
        z = np.random.default_rng(TWIN_SEED).standard_normal((3, 128, 128))
        A = A * (1.0 + TWIN_SIZE * z)
    return A, G, F


def check_steps(steps):
    if steps < CHUNK or steps % CHUNK:
        raise GateError("steps must be a positive multiple of 100")


def run_copy(env, copy, A0, G0, F0, steps, extra=False, progress=lambda t: None):
    """One copy from the published start (A0, G0, F0). Returns (arrays for the npz, checks).
    Steps 1..100 and the last 100 are single steps, the rest are scans of 100. With extra (the
    checkpoint worlds) the late state and the states around the turn step are stored too, and the
    two blocks next to the turn step are stepped singly."""
    check_steps(steps)
    jnp = env.jnp
    home = A0.sum(axis=0)
    target = np.roll(home, OFFSETS[copy], axis=(0, 1))
    M0 = body_map(env, A0)
    maps = {}

    def map_for(step):
        offset = step_offset(copy, step)
        if offset not in maps:
            maps[offset] = jnp.asarray(sensor_map_at(copy, M0, step))
        return offset, maps[offset]

    turn = turn_step(steps) if extra else None
    turn_blocks = () if turn is None else (turn - CHUNK, turn)
    start = start_state(copy, A0, G0, F0)
    A, G, F = map(jnp.asarray, start)
    single, chunk = compiled_step(env), compiled_chunk(env)
    rate = env.food.decay
    total0 = float(np.sum(start[0])) + float(np.sum(start[2]))

    rec = {k: np.zeros(CHUNK) for k in ("first_eaten", "first_decayed", "first_food")}
    series = {k: [] for k in ("t", "body", "food", "eaten", "decayed", "held_home", "held_target",
                              "held_current")}
    frame_t, frames = [], []
    worst = {"drift": 0.0, "decay": 0.0, "low": float(min(start[0].min(), start[2].min())),
             "books": 0.0}
    applied, used = (0, 0), None     # offset and map of the step that just finished
    schedule_ok = SLIDE_PERIOD == 500 and MAX_SHIFT == 32

    def drift(body, food):
        worst["drift"] = float(np.maximum(worst["drift"], abs(body + food - total0) / total0))

    def record(t, eaten, decayed):
        nonlocal schedule_ok
        a, f = np.asarray(A), np.asarray(F)
        total = a.sum(axis=0)
        body, food = float(np.sum(a)), float(np.sum(f))
        if t:
            pb, pf = series["body"][-1], series["food"][-1]
            for miss in (abs((body - pb) - (eaten - decayed)) / pb,
                         abs((food - pf) - (decayed - eaten)) / pf):
                worst["books"] = float(np.maximum(worst["books"], miss))
        drift(body, food)
        current = np.roll(home, step_offset(copy, t) if t else (0, 0), axis=(0, 1))
        schedule_ok = schedule_ok and applied == (step_offset(copy, t) if t else (0, 0))
        for k, v in zip(series, (t, body, food, eaten, decayed, SC.rank_corr(total, home),
                                 SC.rank_corr(total, target), SC.rank_corr(total, current))):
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
        block = t - t % CHUNK
        if block < CHUNK or block >= steps - CHUNK or block in turn_blocks:
            before = float(np.sum(np.asarray(F))) if t < CHUNK else None
            applied, used = map_for(t + 1)
            A, G, F, e, d, arrived, low = single(A, G, F, used)
            e, d, arrived = float(e), float(d), float(arrived)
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
            if extra and t == steps - 20:
                rec["A_late"], rec["G_late"], rec["F_late"] = np.array(A), np.array(G), np.array(F)
            if turn is not None and t in (turn - 10, turn + 10):
                tag = "turn_pre" if t < turn else "turn_post"
                for name, value in (("A", A), ("G", G), ("F", F)):
                    rec[f"{name}_{tag}"] = np.array(value)
            if t % CHUNK == 0:
                record(t, math.fsum(eaten_block), math.fsum(decayed_block))
                eaten_block, decayed_block = [], []
        else:
            applied, used = map_for(t + 1)
            schedule_ok = schedule_ok and applied == step_offset(copy, t + CHUNK)
            A, G, F, e, d, low = chunk(A, G, F, used)
            t += CHUNK
            worst["low"] = float(np.minimum(worst["low"], float(low)))
            record(t, float(e), float(d))

    if turn is not None:
        rec["turn_t"] = np.int64(turn)
    if steps >= MAX_SHIFT * SLIDE_PERIOD - SLIDE_PERIOD + 1:
        schedule_ok = schedule_ok and digest(np.asarray(used)) == digest(final_map(copy, M0))
    rec["A_end"], rec["G_end"], rec["F_end"] = np.array(A), np.array(G), np.array(F)
    rec["t"] = np.array(series.pop("t"), dtype=np.int64)
    rec.update({k: np.array(v, dtype=np.float64) for k, v in series.items()})
    rec["frame_t"] = np.array(frame_t, dtype=np.int64)
    rec["frames"] = np.stack(frames).astype(np.float32)
    finite = all(np.isfinite(v).all() for v in rec.values()) and math.isfinite(worst["low"])
    checks = {
        "gates": {"schedule": bool(schedule_ok), "finite": bool(finite),
                  "no_negative_density": bool(worst["low"] >= 0),
                  "mass_conserved": bool(worst["drift"] <= MASS_TOL),
                  "decayed_equals_rate_times_arrived": bool(worst["decay"] <= DECAY_TOL),
                  "books_balanced": bool(worst["books"] <= BOOK_TOL)},
        "max_rel_drift": worst["drift"], "start_sha256": state_digest(*start),
        "step1_map_sha256": digest(sensor_map_at(copy, M0, 1)),
        "final_map_sha256": digest(final_map(copy, M0)),
        "meal_fraction": float(rec["first_eaten"][0] / rec["first_food"][0])}
    return rec, checks


# ------------------------------- inputs -------------------------------
def load_inventory() -> dict:
    """The 10 test states (sensing on, seeds 56..65), verified by the earlier study's inventory()."""
    rows, arrays = RC.inventory()
    return {r["seed"]: {"arrays": a, "group": r["group"], "state_sha256": r["state_sha256"],
                        "file_sha256": r["file_sha256"], "path": r["path"]}
            for r, a in zip(rows, arrays) if r["side"] == "Y" and r["seed"] in TEST_SEEDS}


def published() -> dict:
    """Published one meal records of the body mirror study: map digests of the 32 cell maps and
    the home fraction."""
    rows = {(r["seed"], r["arm"]): r for r in json.loads((ROOT / MIRROR_RAW).read_text())["rows"]
            if r["side"] == "Y"}
    return {s: {"state_sha256": rows[(s, "mirror_H")]["state_sha256"],
                "map_sha256": {c: rows[(s, a)]["cue_sha256"] for c, a in MAP_ARM.items()},
                "fraction": rows[(s, "mirror_H")]["fraction"]}
            for s in TEST_SEEDS}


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


def maps_match(copy, checks, M0, published_maps) -> bool:
    """The full 32 cell map equals the published one, and the step 1 map is that of home (home,
    twin) or a fresh 1 cell shift of it (the four directions)."""
    step1 = (digest(np.roll(M0, UNIT_OFFSETS[copy], axis=(0, 1))) if copy in DIRS
             else published_maps["home"])
    return (checks["final_map_sha256"] == published_maps[copy]
            and checks["step1_map_sha256"] == step1)


# ------------------------------- one copy, one process -------------------------------
def worker(job: dict) -> int:
    t0 = time.perf_counter()
    os.sched_setaffinity(0, {job["core"]})
    seed, copy, batch = job["seed"], job["copy"], not job["practice"]
    env = world_env()
    A, G, F = load_inventory()[seed]["arrays"] if batch else load_world_file(job["start_file"])
    if state_digest(A, G, F) != job["start_state_sha256"]:
        raise GateError("start state differs from the one the batch was set up with")
    settings = RC.config_gates(SimpleNamespace(cfg=env.cfg, off_cfg=env.off_cfg, food=env.food))
    rec, checks = run_copy(
        env, copy, A, G, F, job["steps"], extra=job["extra"],
        progress=lambda t: print(f"seed {seed} copy {copy} step {t} "
                                 f"wall {time.perf_counter() - t0:.1f}", flush=True))
    checks["gates"].update(
        archive_and_settings=all(settings.values()),
        map_digests=maps_match(copy, checks, body_map(env, A), job["published_map_sha256"])
        if batch else NA)
    fraction = checks.pop("meal_fraction")
    meal = NA
    if batch and copy == MEAL_COPY:
        want = job["published_fraction"]
        meal = {"arm": MAP_ARM[copy], "published": want, "got": fraction, "abs": abs(fraction - want)}
    folder = Path(job["out"]) / str(seed)
    npz = folder / f"{copy}.npz"
    atomic(npz, lambda f: np.savez(f, **rec))          # numeric arrays only, uncompressed
    write_json(folder / f"{copy}.run.json", clean_json({
        **checks, "first_meal": meal, "machine": machine(),
        "wall_seconds": time.perf_counter() - t0, "max_rss_kb":
        resource.getrusage(resource.RUSAGE_SELF).ru_maxrss, "npz_sha256": file_sha(npz),
        "source_sha256": source_hashes(),
        **{k: job[k] for k in ("steps", "start_state_sha256")}}))
    return 0


def load_world_file(path):
    with np.load(path, allow_pickle=False) as z:
        return tuple(np.array(z[k], dtype=np.float64) for k in ("A", "G", "F"))


# ------------------------------- worlds -------------------------------
def world_gates(done: dict, world: dict) -> dict:
    """done: copy -> sidecar, for the copies that finished."""
    batch = not world["practice"]
    all_in = set(done) == set(COPIES)
    gates = {g: all_in and all(d["gates"][g] is True for d in done.values()) for g in COPY_GATES}
    gates["same_machine"] = all_in and len(
        {json.dumps([d["machine"], d["source_sha256"]], sort_keys=True) for d in done.values()}) == 1
    frozen = world["frozen_sha256"]
    if not batch:
        gates["manifest"] = NA
    else:
        gates["manifest"] = (frozen is not None and world["source_sha256"] == frozen
                             and all(d["source_sha256"] == frozen for d in done.values()))
    if batch:
        meal = done[MEAL_COPY]["first_meal"] if MEAL_COPY in done else None
        gates["first_meal"] = (isinstance(meal, dict) and meal["abs"] is not None
                               and meal["abs"] <= MEAL_TOL)
    else:
        gates["first_meal"] = gates["map_digests"] = NA
    return gates


def write_meta(folder: Path, world: dict, done: dict) -> bool:
    gates = world_gates(done, world)
    by = lambda key: {c: done[c][key] for c in COPIES if c in done}
    write_json(folder / "meta.json", {
        "seed": world["seed"], "group": world["group"], "practice": world["practice"],
        "start_file": world["start_file"] if world["practice"] else None, "steps": world["steps"],
        "slide_period": SLIDE_PERIOD, "max_shift": MAX_SHIFT,
        "copies": list(COPIES), "complete": set(done) == set(COPIES),
        "start_state_sha256": world["start_state_sha256"], "start_sha256": by("start_sha256"),
        "step1_map_sha256": by("step1_map_sha256"),
        "final_map_sha256": by("final_map_sha256"), "source_sha256": world["source_sha256"],
        "machine": next((d["machine"] for d in done.values()), None),
        "wall_seconds": by("wall_seconds"), "first_meal": by("first_meal"),
        "max_rel_drift": by("max_rel_drift"), "gates": gates})
    return all(v is True or v == NA for v in gates.values())


def run_worlds(worlds: list, out: Path, workers: int) -> int:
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
            ok &= write_meta(folder, st["world"], st["done"])
        else:
            gates = json.loads((folder / "meta.json").read_text())["gates"]
            ok &= all(v is True or v == NA for v in gates.values())
        print(f"seed {st['world']['seed']} closed, copies complete {len(st['done'])}/{len(COPIES)}", flush=True)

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
    if len(set(seeds)) != len(seeds) or not set(seeds) <= set(TEST_SEEDS):
        raise GateError("seeds must be distinct and within 56..65")
    inv = load_inventory()                                   # archive checksums and state digests
    worlds = []
    for s in seeds:
        frozen = manifest["worlds"][str(s)]
        if (inv[s]["state_sha256"] != frozen["state_sha256"]
                or inv[s]["file_sha256"] != frozen["file_sha256"]):
            raise GateError(f"start state of seed {s} differs from the manifest")
        worlds.append({"seed": s, "group": SC.group_of(s), "steps": T_REAL, "practice": False,
                       "extra": s in LATE_SEEDS, "start_file": None,
                       "start_state_sha256": frozen["state_sha256"],
                       "source_sha256": manifest["source_sha256"],
                       "frozen_sha256": manifest["source_sha256"],
                       "published_map_sha256": frozen["final_map_sha256"],
                       "published_fraction": frozen["first_meal"]})
    return run_worlds(worlds, out, workers)


def outside(path: Path, seed: int, steps: int, out: Path, workers: int) -> int:
    if seed in TEST_SEEDS:
        raise GateError("seeds 56..65 are test worlds, not practice worlds")
    check_steps(steps)
    A, G, F = load_world_file(path)
    state = state_digest(A, G, F)
    test_states = {r["state_sha256"] for r in json.loads((ROOT / IDENTITIES).read_text())
                   if r["side"] == "Y" and r["seed"] in TEST_SEEDS}
    if state in test_states:
        raise GateError("this file holds a test world state")
    world = {"seed": seed, "group": "outside", "steps": steps, "practice": True, "extra": True,
             "start_file": str(path.resolve()), "start_state_sha256": state,
             "source_sha256": source_hashes(), "frozen_sha256": None}
    return run_worlds([world], out, workers)


# ------------------------------- freeze -------------------------------
def git(*args) -> str:
    return RC.git(ROOT, *args)


def freeze() -> int:
    """Verify inputs and settings and write the manifest. No world is advanced."""
    if MANIFEST.exists():
        raise GateError("the manifest already exists")
    if git("status", "--porcelain", "--untracked-files=all"):
        raise GateError("the working tree is not clean")
    if git("diff", "--name-only", BASE, "--", ".", ":(exclude)study/gradual_body_map"):
        raise GateError("files outside study/gradual_body_map differ from the base commit")
    inv, pub, env = load_inventory(), published(), world_env()
    RC.require(RC.config_gates(SimpleNamespace(cfg=env.cfg, off_cfg=env.off_cfg, food=env.food)))
    worlds = {}
    for s in TEST_SEEDS:
        w = inv[s]
        M0 = body_map(env, w["arrays"][0])
        maps = {c: digest(final_map(c, M0)) for c in COPIES}
        step1 = {c: digest(sensor_map_at(c, M0, 1)) for c in COPIES}
        if maps != pub[s]["map_sha256"] or w["state_sha256"] != pub[s]["state_sha256"]:
            raise GateError(f"seed {s}: sensor maps or start state differ from the published ones")
        if step1["home"] != maps["home"] or step1["twin"] != maps["home"]:
            raise GateError(f"seed {s}: the step 1 map of home or twin is not the unshifted map")
        worlds[str(s)] = {"group": SC.group_of(s), "state_sha256": w["state_sha256"],
                          "file_sha256": w["file_sha256"], "path": w["path"],
                          "final_map_sha256": maps, "step1_map_sha256": step1,
                          "first_meal": pub[s]["fraction"]}
    MANIFEST.parent.mkdir(exist_ok=True)
    write_json(MANIFEST, {
        "schema": "gradual-body-map-manifest/1", "base_commit": BASE,
        "code_commit": git("rev-parse", "HEAD"), "source_sha256": source_hashes(), "worlds": worlds,
        "settings": {"cfg": dataclasses.asdict(env.cfg), "food": dataclasses.asdict(env.food),
                     "species": "SPECIES_001_OSCILLIS", "world_seed": 442, "light": 0,
                     "steps": T_REAL, "chunk": CHUNK, "copies": list(COPIES),
                     "offsets": {c: list(OFFSETS[c]) for c in COPIES},
                     "unit_offsets": {c: list(UNIT_OFFSETS[c]) for c in COPIES},
                     "slide_period": SLIDE_PERIOD, "max_shift": MAX_SHIFT, "levels": [LOW, HIGH, N],
                     "twin": [TWIN_SEED, TWIN_SIZE], "late_seeds": list(LATE_SEEDS),
                     "tolerances": {"first_meal": MEAL_TOL, "decayed": DECAY_TOL,
                                    "mass": MASS_TOL, "books": BOOK_TOL}},
        "software": {k: v for k, v in machine().items() if k != "cpu"}})
    print("manifest written:", len(worlds), "worlds,", len(SOURCES), "source files")
    return 0


def main(argv) -> int:
    if argv[:1] == ["--worker"] and len(argv) == 2:
        return worker(json.loads(argv[1]))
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
