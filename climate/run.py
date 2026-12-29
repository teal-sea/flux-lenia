"""Run one OSCILLIS climate world with eight pinned workers.

    python -B -m climate.run OUT
    python -B -m climate.run --pilot OUT
    python -B -m climate.run --poc OUT

Study and pilot require explicit approval. Both warm up and time all arms
together on world 903 before release. The short serial POC uses 903 only.
"""
from __future__ import annotations

from dataclasses import replace
from functools import partial
import hashlib
from itertools import combinations
import json
import os
from pathlib import Path
import platform
import select
import subprocess
import sys
import time
from types import SimpleNamespace
from typing import NamedTuple

import jax
import jax.numpy as jnp
import numpy as np

from common import batch as cb
from engine import neural_field as nf
from engine import nutrient as nu
from reversal import run
from scripts import food_selection as fs

ROOT = Path(__file__).resolve().parents[1]
STUDY = (76, 77, 78, 79, 80)
PROBE = 903
ARMS = ("loop1_fast", "loop1_slow", "loop2_fast", "loop2_slow",
        "loop3_fast", "loop3_slow", "none", "fixed69")
MATRIX_SEEDS = (2026122001, 2026122002, 2026122003)
TAUS = {"fast": 1_000, "slow": 20_000}
KAPPA = 6.0
STEPS = 300_000
SAMPLE = 1_000
FRAME_EVERY = 10_000
PILOT_STEPS = 100_000
POC_STEPS = 300
FINE = 100
CHECKPOINTS = (100_000, 200_000)
APPROVAL = "OSCILLIS_CLIMATE_APPROVED"
WORLD = "OSCILLIS_CLIMATE_WORLD"
DEADLINE = "OSCILLIS_DEADLINE_UNIX"
MAX_WINDOW = 43_200
_ADMITTED = object()
WORKER_MODULE = "climate.run"
_CLIMATE = sys.modules[__name__]

# Frozen traveler reading. The guest snapshot need not include traveler.
FEATURES = 32
SIGNAL_FILE = "unseen/inputs.json"
SIGNAL_FILE_SHA256 = "200e19d610c5856c32b69926999e60837ffbd385b69ab4165b2c476972991569"
SIGNAL_BYTES_SHA256 = "4c720cffa9feb6072a99313b4b790fce147f60a0c6c198ae6c2459001d0940a8"


def _sha_file(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _read_signal(root=ROOT):
    """Read random['69'] from unseen/inputs.json bit for bit."""
    raw = (Path(root) / SIGNAL_FILE).read_bytes()
    if hashlib.sha256(raw).hexdigest() != SIGNAL_FILE_SHA256:
        raise ValueError("unseen inputs digest differs from the frozen protocol")
    data = json.loads(raw)
    row = data["random"]["69"]
    if (not isinstance(row, list) or len(row) != FEATURES
            or not all(type(x) is float for x in row) or not np.isfinite(row).all()):
        raise ValueError("held signal is not 32 finite floats")
    host = np.array(row, dtype=np.float64)
    if hashlib.sha256(host.astype("<f8").tobytes()).hexdigest() != SIGNAL_BYTES_SHA256:
        raise ValueError("held signal bytes differ from the frozen digest")
    host.setflags(write=False)
    device = jax.device_put(host)
    _validate_signal(device)
    return device, host


def _validate_signal(signal):
    row = np.asarray(signal)
    if (row.shape != (FEATURES,) or row.dtype != np.float64
            or hashlib.sha256(row.astype("<f8").tobytes()).hexdigest() != SIGNAL_BYTES_SHA256):
        raise ValueError("device signal differs from frozen binary64 vector")


def _deadline(raw, now, *, max_window=MAX_WINDOW):
    if not isinstance(raw, str) or not raw.isascii() or not raw.isdecimal():
        raise ValueError("OSCILLIS_DEADLINE_UNIX must be whole epoch seconds")
    value = int(raw)
    if value <= now:
        raise RuntimeError("deadline expired")
    if value - now > max_window:
        raise ValueError(f"deadline more than {max_window} seconds ahead")
    return value


def _check_deadline(deadline):
    if deadline is not None and time.time() >= deadline:
        raise RuntimeError("deadline expired")


def _world(raw):
    if raw not in tuple(map(str, STUDY)):
        raise ValueError(f"{WORLD} must be 76..80")
    return int(raw)


def _check_runtime(check, *, min_cores):
    avail = sorted(os.sched_getaffinity(0))
    check.update(
        backend=jax.default_backend(), jax=jax.__version__, x64=bool(jax.config.x64_enabled),
        devices=[dict(id=d.id, platform=d.platform, kind=d.device_kind) for d in jax.devices()],
        python=platform.python_version(), cpu_count=os.cpu_count(),
        available_cores=avail, worker_width=1,
    )
    if check["backend"] != "cpu":
        raise RuntimeError(f"requires CPU backend, got {check['backend']}")
    if check["jax"] != "0.11.1" or not check["x64"]:
        raise RuntimeError("requires JAX 0.11.1 with float64")
    if len(avail) < min_cores:
        raise RuntimeError(f"requires at least {min_cores} CPU cores, got {len(avail)}")
    return avail[:min_cores]


def _worker_env(env=None):
    out = dict(os.environ if env is None else env)
    out.update(
        JAX_PLATFORMS="cpu", JAX_ENABLE_X64="1",
        XLA_FLAGS="--xla_cpu_multi_thread_eigen=false intra_op_parallelism_threads=1",
        OMP_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1", MKL_NUM_THREADS="1",
        NUMEXPR_NUM_THREADS="1", PYTHONHASHSEED="0", PYTHONDONTWRITEBYTECODE="1",
    )
    return out


def _commit():
    manifest = ROOT / "MANIFEST.json"
    if manifest.exists():
        return json.loads(manifest.read_bytes())["commit"]
    return subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()


# ---------------------------------------------------------------------------
# Initial fields and feedback
# ---------------------------------------------------------------------------

def _triangle():
    u = fs.lineage_axis(8)
    r = np.random.default_rng(20261220).normal(size=8)
    r = r - (r @ u) * u
    v = r / np.linalg.norm(r)
    dv = (np.sqrt(3) / 2) * v
    return u, v, np.stack((u, -0.5 * u + dv, -0.5 * u - dv))


def placements(seed):
    rng = np.random.default_rng(seed)
    while True:
        points = np.array([rng.uniform(0, 128, size=2) for _ in range(3)])
        for p, q in combinations(points, 2):
            d = np.abs(p - q)
            if np.hypot(*np.minimum(d, 128 - d)) < 40:
                break
        else:
            return points


def _build(seed):
    """Build the same tagged species as food_selection with three spawns."""
    _check_runtime({}, min_cores=1)
    raw = (fs.ROOT / "outputs" / "species" / f"{run.SPECIES}_genome.json").read_bytes()
    if hashlib.sha256(raw).hexdigest() != run.GENOME_SHA256:
        raise ValueError("unexpected OSCILLIS genome")
    data = json.loads(raw)
    w = nf.World.from_json(data, seed=seed)
    w.cfg = replace(w.cfg, advect_genome=True, genome_transport="per_channel")
    cfg, params = nu.tagged(w.cfg, w.params)
    cfg = replace(cfg, repulsion_kappa=KAPPA, food_sense=10.0)
    params["W1f"] = nf.sample_food_weights(run.SPECIES, cfg)
    p = nf.params_to_jax(params)
    u, v, founders = _triangle()
    centres = placements(seed)
    for (y, x), genome in zip(centres, founders, strict=True):
        w.spawn(y, x, genome, radius=float(data["spawn_radius"]),
                peak=float(data["spawn_peak"]), seed=1000 + seed)
    A = w.A
    G = jnp.concatenate((w.Gf, jnp.zeros_like(w.Gf[:1])))
    M0 = float(jnp.sum(A))
    F = jnp.full((128, 128), M0 / 128**2)
    r = SimpleNamespace(seed=seed, w=w, cfg=cfg, p=p, food=nu.Food(), u=u, v=v,
                        founders=founders, centres=centres, A=A, G=G, F=F,
                        M0=M0, total0=M0 + float(jnp.sum(F)))
    cb._check_fixed(r)
    run._arrays((A, G, F))
    if (cfg.repulsion_genome_dims != 8 or cfg.genome_dim != 9
            or any(np.any(np.asarray(p[k])[-1]) for k in ("Wg1", "Wg2"))):
        raise ValueError("unexpected contact or tag weights")
    return r


class Rule(NamedTuple):
    tau: int | None
    matrix: jax.Array | None
    c: float | None
    fixed: jax.Array | None


def _matrix_seed(arm):
    if arm not in ARMS:
        raise ValueError(f"unknown arm {arm}")
    return MATRIX_SEEDS[int(arm[4]) - 1] if arm.startswith("loop") else None


def _rule(r, arm, signal):
    _validate_signal(signal)
    w = np.asarray(r.p["W1f"])
    target = float(np.linalg.norm(w.T @ np.asarray(signal)))
    seed = _matrix_seed(arm)
    if seed is None:
        fixed = signal if arm == "fixed69" else jnp.zeros_like(signal)
        return Rule(None, None, None, fixed), target
    matrix = np.random.default_rng(seed).normal(size=(32, 8))
    rms = np.sqrt(np.mean([np.linalg.norm(w.T @ matrix @ f)**2 for f in r.founders]))
    tau = TAUS[arm.split("_")[1]]
    return Rule(tau, jnp.asarray(matrix), float(target / rms), None), target


def _gbar(A, G):
    mass = A.sum(axis=0)
    return (mass * G[:8]).sum(axis=(1, 2)) / mass.sum()


def _start(r, rule):
    m = _gbar(r.A, r.G) if rule.tau is not None else jnp.zeros(8)
    return r.A, r.G, r.F, m


def _smell(rule, m):
    if rule.tau is None:
        return rule.fixed
    return rule.c * (rule.matrix @ m)


def _step(state, rule, light, p, bank, cfg, food):
    A, G, F, m = state
    if rule.tau is not None:
        m = m + (_gbar(A, G) - m) / rule.tau
    s = _smell(rule, m)
    A, G, F, _, _ = cb._held_step(A, G, F, s, light, p, bank, cfg, food)
    return (A, G, F, m), (m, s)


@partial(jax.jit, static_argnames=("cfg", "food", "steps"))
def _scan(state, rule, light, p, bank, cfg, food, steps):
    def body(carry, _):
        return _step(carry, rule, light, p, bank, cfg, food)

    return jax.lax.scan(body, state, None, length=steps)


def _advance(r, state, rule, steps):
    return _scan(state, rule, r.w.light, r.p, r.w.bank, r.cfg, r.food, steps)


# ---------------------------------------------------------------------------
# Sampling and records
# ---------------------------------------------------------------------------

def _barycentric(g, u, v):
    a = np.tensordot(u, g, axes=1)
    b = np.tensordot(v, g, axes=1)
    weights = np.stack((1 + 2*a, 1 - a + np.sqrt(3)*b, 1 - a - np.sqrt(3)*b)) / 3
    return a, b, weights


def _deposit(mass, w1, w2):
    """Split mass between four bin centres, folding overflow onto the boundary."""
    x, y = 50 * np.clip([w1, w2], 0, 1) - 0.5
    i, j = np.floor(x).astype(int), np.floor(y).astype(int)
    fx, fy = x - i, y - j
    comp = np.zeros((50, 50))
    for ix, wx in ((i, 1-fx), (i+1, fx)):
        for iy, wy in ((j, 1-fy), (j+1, fy)):
            np.add.at(comp, (ix.clip(0, 49), iy.clip(0, 49)), mass * wx * wy)
    return comp


def _measure(r, state, smell):
    A, G, F, mem = map(np.asarray, state)
    mass = A.sum(axis=0)
    body = mass.sum()
    g = G[:8]
    a, b, weights = _barycentric(g, r.u, r.v)
    da = a - (mass * a).sum() / body
    db = b - (mass * b).sum() / body
    cov = (mass * np.stack((da*da, da*db, db*db))).sum(axis=(1, 2)) / body
    active = mass > 1e-3
    delta = g[:, active] - (r.u[:, None] * a[active] + r.v[:, None] * b[active])
    outside = np.any((weights < -1e-6) | (weights > 1 + 1e-6), axis=0)
    row = dict(body=body, food=F.sum(), gbar=np.asarray(_gbar(*state[:2])),
               mem=mem, smell=np.asarray(smell), comp=_deposit(mass, *weights[:2]),
               gcov=cov, wmass=(mass * weights).sum(axis=(1, 2)),
               ncells=np.int64(active.sum()), resid=np.linalg.norm(delta, axis=0).max(initial=0.),
               outside=mass[outside & (mass > 1e-6)].sum())
    return row, (mass, *weights[:2])


def _finite_row(row):
    """True when every recorded value of a sample is finite."""
    return all(np.isfinite(np.asarray(x, dtype=np.float64)).all() for x in row.values())


def _gate(row, total0):
    drift = float(abs(row["body"] + row["food"] - total0) / total0)
    if row["body"] <= 0 or not all(np.isfinite(x).all() for x in row.values()):
        return drift, "nonfinite sample or nonpositive body"
    if drift > 1e-10:
        return drift, "relative total mass drift exceeds 1e-10"
    if row["resid"] > 1e-9:
        return drift, "resid exceeds 1e-9"
    if row["outside"] > 1e-9 * row["body"]:
        return drift, "outside exceeds 1e-9 times body"
    if abs(row["comp"].sum() - row["body"]) > 1e-9 * row["body"]:
        return drift, "composition mass differs from body"
    return drift, None


def _save_state(path, state):
    A, G, F, mem = map(np.asarray, state)
    np.savez(path, A=A, G=G, F=F, mem=mem)


def _identity(mode, env):
    if mode == "pilot" and env.get(APPROVAL) == "PILOT":
        return PROBE, PILOT_STEPS
    if mode == "study" and env.get(APPROVAL) == "YES":
        return _world(env.get(WORLD)), STEPS
    raise PermissionError(f"missing {APPROVAL} for {mode}")


def run_arm(*, r, arm, out_dir, signal, mode="study", deadline=None,
            admission=None, steps=POC_STEPS, sample=FINE, frame_every=FINE):
    """Record a full admitted arm or a short serial probe on 903."""
    if mode == "poc":
        if r.seed != PROBE or not 0 < steps <= 600:
            raise PermissionError("POC requires a short run on world 903")
    else:
        seed, steps = _identity(mode, os.environ)
        if (admission is not _ADMITTED or r.seed != seed
                or deadline != _deadline(os.environ.get(DEADLINE), time.time())):
            raise PermissionError("loaded admission required")
        sample, frame_every = SAMPLE, FRAME_EVERY
    if (sample <= 0 or sample % FINE or steps % sample
            or frame_every <= 0 or frame_every % sample):
        raise ValueError("incompatible recording intervals")
    _check_deadline(deadline)
    started = time.monotonic()
    rule, target = _rule(r, arm, signal)
    state = _start(r, rule)
    smell = _smell(rule, state[3])
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=False)
    _save_state(out / "initial.npz", state)
    rows, frames = [], []
    fine = [np.asarray(state[3])[None]]
    progress = max(1, steps // sample // 5) * sample
    max_drift = 0.
    for t in range(0, steps + 1, sample):
        if t:
            _check_deadline(deadline)
            state, (memories, smells) = _advance(r, state, rule, sample)
            fine.append(np.asarray(memories)[FINE-1::FINE].copy())
            smell = smells[-1]
        row, frame = _measure(r, state, smell)
        rows.append(dict(t=np.int64(t), **row))
        if t % frame_every == 0:
            mass, w1, w2 = frame
            frames.append(dict(t=np.int64(t), body=mass.astype(np.float32),
                               w1=w1.astype(np.float16), w2=w2.astype(np.float16)))
        if t in CHECKPOINTS:
            _save_state(out / f"ckpt_{t}.npz", state)
        drift, reason = _gate(row, r.total0)
        max_drift = max(max_drift, drift) if np.isfinite(drift) else None
        if reason:
            if not _finite_row(rows[-1]) and len(rows) > 1:
                rows.pop()
                if frames and frames[-1]["t"] == t:
                    frames.pop()
            break
        if t and (t % progress == 0 or t == steps):
            print(f"mode={mode} seed={r.seed} arm={arm} step={t}/{steps}", flush=True)

    return _write_records(out, state, rows, frames, fine, r=r, mode=mode, arm=arm,
                          rule=rule, target=target, matrix_seed=_matrix_seed(arm),
                          sample=sample, frame_every=frame_every, t=t, max_drift=max_drift,
                          reason=reason, started=started)


def _write_records(out, state, rows, frames, fine, *, r, mode, arm, rule, target,
                   matrix_seed, sample, frame_every, t, max_drift, reason, started, **extra):
    _save_state(out / "final.npz", state)
    series = {k: np.stack([row[k] for row in rows]) for k in rows[0]}
    np.savez_compressed(out / "series.npz", **series, mem_fine=np.concatenate(fine),
                        w1f=np.asarray(r.p["W1f"]), target=target)
    np.savez_compressed(out / "frames.npz",
                        **{k: np.stack([f[k] for f in frames]) for k in frames[0]})
    hashes = {p.name: _sha_file(p) for p in sorted(out.glob("*.npz"))}
    meta = dict(mode=mode, world=r.seed, seed=r.seed, arm=arm, tau=rule.tau,
                matrix_seed=matrix_seed, c=rule.c, kappa=r.cfg.repulsion_kappa,
                food_sense=r.cfg.food_sense, steps=t, sample=sample, frame_every=frame_every,
                founders=r.founders.tolist(), u=r.u.tolist(), v=r.v.tolist(),
                placements=r.centres.tolist(), M0=r.M0, total0=r.total0, max_drift=max_drift,
                signal_sha256=SIGNAL_BYTES_SHA256, v69_sha256=SIGNAL_BYTES_SHA256,
                commit=_commit(), sha256=hashes, invalid=reason is not None, reason=reason,
                wall_seconds=time.monotonic() - started, **extra)
    (out / "meta.json").write_text(json.dumps(meta, allow_nan=False, indent=2) + "\n")
    return meta


# ---------------------------------------------------------------------------
# Probe, loaded timing and worker protocol
# ---------------------------------------------------------------------------

def _probe_checks(r, signal, *, steps=4):
    if r.seed != PROBE:
        raise ValueError("probe requires world 903")
    rule, _ = _rule(r, "fixed69", signal)
    start = _start(r, rule)
    state, _ = _advance(r, start, rule, steps)
    plain = cb._brollout_held(r.A[None], r.G[None], r.F[None], signal[None],
                              r.w.light, r.p, r.w.bank, r.cfg, r.food, steps)
    if not all(np.allclose(x, y[0], atol=1e-12, rtol=0)
               for x, y in zip(state[:3], plain[:3], strict=True)):
        raise RuntimeError("fixed69 differs from the held rollout")
    tagged = r.G.at[-1].set(jnp.where(r.A.sum(axis=0) > 0, 1., 0.))
    other, _ = _advance(r, (r.A, tagged, r.F, start[3]), rule, steps)
    if (not np.array_equal(other[0], state[0]) or not np.array_equal(other[2], state[2])
            or not np.array_equal(other[1][:8], state[1][:8])):
        raise RuntimeError("neutral tag changed dynamics")
    row, _ = _measure(r, state, signal)
    _, reason = _gate(row, r.total0)
    if reason:
        raise RuntimeError(reason)
    return dict(seed=PROBE, arm="fixed69", steps=steps, parity=True, tag_blind=True,
                mass_conserved=True, body=float(row["body"]), food=float(row["food"]))


def _timing(r, signal, arm):
    """Compile and time a full sample from the same probe start."""
    if r.seed != PROBE:
        raise ValueError("timing requires world 903")
    rule, _ = _rule(r, arm, signal)
    initial = _start(r, rule)

    def once():
        start = time.monotonic()
        state, (_, smells) = jax.block_until_ready(_advance(r, initial, rule, SAMPLE))
        row, _ = _measure(r, state, smells[-1])
        _, reason = _gate(row, r.total0)
        if reason:
            raise RuntimeError(reason)
        return start, time.monotonic()

    return _time_sample(arm, once)


def _time_sample(arm, once):
    start, end = once()
    print("ready", flush=True)
    if input() != "time":
        raise PermissionError("missing timing release")
    t0, t1 = once()
    return dict(seed=PROBE, arm=arm, pid=os.getpid(), chunk_steps=SAMPLE,
                warm_seconds=end - start, timed_seconds=t1 - t0,
                started=t0, finished=t1)


def _worker(core, arm, folder, *, runner=_CLIMATE):
    mode = "pilot" if os.environ.get(runner.APPROVAL) == "PILOT" else "study"
    seed, _ = runner._identity(mode, os.environ)
    if arm not in runner.ARMS or os.sched_getaffinity(0) != {core}:
        raise RuntimeError("worker arm or affinity mismatch")
    deadline = _deadline(os.environ.get(DEADLINE), time.time())
    signal, _ = _read_signal()
    probe = _build(PROBE)
    slot = runner._timing(probe, signal, arm)
    slot["core"] = core
    print(json.dumps(slot, allow_nan=False), flush=True)
    if input() != mode:
        raise PermissionError("missing worker release")
    _check_deadline(deadline)
    r = probe if mode == "pilot" else _build(seed)
    if run._fixed(r) != run._fixed(probe):
        raise ValueError("fixed inputs differ from probe")
    runner.run_arm(r=r, arm=arm, out_dir=folder, mode=mode, signal=signal,
                   deadline=deadline, admission=_ADMITTED)


def _spawn(core, arm, folder, env, *, module=WORKER_MODULE):
    # Set affinity in a fresh interpreter before importing even NumPy or JAX.
    bootstrap = ("import os,sys; core=int(sys.argv[1]); os.sched_setaffinity(0,{core}); "
                 f"from {module} import _worker; _worker(core,*sys.argv[2:])")
    return subprocess.Popen(
        [sys.executable, "-B", "-u", "-c", bootstrap, str(core), arm, str(folder)],
        env=env, cwd=ROOT, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)


def _timing_required(timing, *, chunks, warm, slack=300.0, margin=1.15):
    return margin * chunks * timing["timed_seconds"] + warm + slack


def _release(workers, phase):
    for proc in workers.values():
        proc.stdin.write(phase + "\n")
        proc.stdin.flush()


def _receive(proc, deadline):
    if not select.select([proc.stdout], [], [], max(0, deadline - time.time()))[0]:
        raise RuntimeError("worker deadline expired")
    line = proc.stdout.readline()
    if not line:
        raise RuntimeError(f"worker {proc.pid} exited before admission")
    return line.strip()


def _loaded_gate(workers, cores, deadline, check, out, now, *, arms=ARMS):
    if (tuple(workers) != arms or len(set(cores)) != len(arms)
            or len({p.pid for p in workers.values()}) != len(arms)
            or not check["probe_passed"]):
        raise RuntimeError("requires probe and eight distinct workers and cores")
    for proc in workers.values():
        if _receive(proc, deadline) != "ready":
            raise RuntimeError("worker did not finish warmup")
    _check_deadline(deadline)
    _release(workers, "time")
    slots = []
    for (arm, proc), core in zip(workers.items(), cores, strict=True):
        row = json.loads(_receive(proc, deadline))
        if (row["arm"], row["pid"], row["core"], row["seed"], row["chunk_steps"]) != (
                arm, proc.pid, core, PROBE, SAMPLE):
            raise RuntimeError("loaded timing identity mismatch")
        if (not all(np.isfinite(row[k]) and row[k] > 0
                    for k in ("timed_seconds", "warm_seconds", "started", "finished"))
                or row["finished"] - row["started"] != row["timed_seconds"]):
            raise RuntimeError("invalid worker duration")
        slots.append(row)
    overlap = min(s["finished"] for s in slots) - max(s["started"] for s in slots)
    if overlap <= 0:
        raise RuntimeError("timed chunks did not overlap")
    timing = check["timing"]
    timing.update(slots=slots, concurrent_slots=len(slots), overlap_seconds=overlap,
                  chunk_steps=SAMPLE, timed_seconds=max(s["timed_seconds"] for s in slots),
                  warm_seconds=max(s["warm_seconds"] for s in slots))
    required = _timing_required(timing, chunks=check["steps"] // SAMPLE, warm=timing["warm_seconds"])
    remaining = deadline - now()
    timing.update(required_seconds=required, remaining_seconds=remaining)
    if remaining < required:
        raise RuntimeError(f"insufficient time: required {required:.1f}s > remaining {remaining:.1f}s")
    if any(p.poll() is not None for p in workers.values()):
        raise RuntimeError("worker exited before release")
    check["timing_passed"] = True
    _write_check(out, check)
    _check_deadline(deadline)
    _release(workers, check["mode"])


def _schedule(work, cores, env, check, deadline, now, *, runner=_CLIMATE):
    workers = {}
    try:
        for arm, core in zip(runner.ARMS, cores, strict=True):
            folder = work / f"{check['seed']}_{arm}"
            workers[arm] = _spawn(core, arm, folder, _worker_env(env), module=runner.WORKER_MODULE)
        _loaded_gate(workers, cores, deadline, check, work.parent, now, arms=runner.ARMS)
        # Forward progress as it arrives, including the last buffered lines.
        pending = {p.stdout: p for p in workers.values()}
        while pending:
            _check_deadline(deadline)
            for stream in select.select(list(pending), [], [], 1.0)[0]:
                line = stream.readline()
                if line:
                    print(line, end="", flush=True)
                elif pending.pop(stream).wait(timeout=max(0, deadline - time.time())):
                    raise RuntimeError("worker failed")
    finally:
        for proc in workers.values():
            if proc.poll() is None:
                proc.kill()
            proc.wait()
            proc.stdin.close()
            proc.stdout.close()


def _write_check(out, check):
    text = json.dumps(check, allow_nan=False, indent=2) + "\n"
    tmp = out / "check.json.tmp"
    tmp.write_text(text)
    tmp.replace(out / "check.json")


def _verify_arm(folder, arm, check, *, runner=_CLIMATE):
    """Check worker identity and schedule, including truncated invalid records."""
    meta = json.loads((folder / "meta.json").read_bytes())
    if (meta["world"] != check["seed"] or meta["arm"] != arm
            or meta["mode"] != check["mode"] or meta["commit"] != check["commit"]
            or meta["signal_sha256"] != SIGNAL_BYTES_SHA256 or meta["kappa"] != KAPPA
            or meta["matrix_seed"] != runner._matrix_seed(arm)):
        raise ValueError(f"worker identity mismatch for {arm}")
    steps, sample, frame = meta["steps"], check["sample"], check["frame_every"]
    if (meta["sample"] != sample or meta["frame_every"] != frame
            or steps % sample or not 0 <= steps <= check["steps"]
            or (steps != check["steps"] and not meta["invalid"])
            or meta["invalid"] != bool(meta["reason"])):
        raise ValueError(f"worker schedule mismatch for {arm}")
    files = {"initial.npz", "final.npz", "series.npz", "frames.npz"}
    files.update(f"ckpt_{t}.npz" for t in runner.CHECKPOINTS if t <= steps)
    if files != set(meta["sha256"]):
        raise ValueError("unexpected record names")
    for name in files:
        if _sha_file(folder / name) != meta["sha256"][name]:
            raise ValueError(f"{name} hash mismatch for {arm}")
    with np.load(folder / "initial.npz", allow_pickle=False) as data:
        initial = run._arrays(data[k] for k in ("A", "G", "F"))
    with np.load(folder / "series.npz", allow_pickle=False) as data:
        if (not np.array_equal(data["t"], np.arange(0, steps + 1, sample))
                or data["mem_fine"].shape != (steps // FINE + 1, 8)
                or not np.array_equal(data["mem_fine"][::sample // FINE], data["mem"],
                                      equal_nan=True)):
            raise ValueError("invalid series schedule")
    with np.load(folder / "frames.npz", allow_pickle=False) as data:
        if not np.array_equal(data["t"], np.arange(0, steps + 1, frame)):
            raise ValueError("invalid frame schedule")
    return run._digest(initial), meta["reason"]


def _assemble(out, check, *, runner=_CLIMATE):
    seed = check["seed"]
    work = out / "work"
    starts = set()
    invalid = {}
    for arm in runner.ARMS:
        digest, reason = _verify_arm(work / f"{seed}_{arm}", arm, check, runner=runner)
        starts.add(digest)
        if reason:
            invalid[arm] = reason
    if len(starts) != 1:
        raise ValueError("initial fields differ across arms")
    records = out / "records" / str(seed)
    records.mkdir(parents=True)
    for arm in runner.ARMS:
        (work / f"{seed}_{arm}").rename(records / arm)
    # A stopped trajectory is a completed record. Keep it for both scorers.
    check.update(start_sha256=starts.pop(), invalid_arms=invalid, completed=True, passed=True)
    _write_check(out, check)


def run_study(out_dir, *, mode="study", env=None, now=time.time, runner=_CLIMATE):
    """Run the selected module's arms through the same admission and collection gates."""
    env = dict(os.environ if env is None else env)
    poc = mode == "poc"
    if not poc and env.get(runner.APPROVAL) != {"study": "YES", "pilot": "PILOT"}.get(mode):
        raise PermissionError(f"missing {runner.APPROVAL} for {mode}")
    out = Path(out_dir).absolute()
    out.mkdir(parents=True, exist_ok=False)
    check = dict(passed=False, completed=False, seed=None, backend=None, jax=None,
                 x64=None, probe_passed=False, timing_passed=False, mode=mode)
    try:
        _write_check(out, check)
        if poc:
            seed, steps, sample, frame = PROBE, runner.POC_STEPS, FINE, FINE
            deadline = None
            check["timing"] = {"loaded": False, "reason": "POC only"}
        else:
            seed, steps = runner._identity(mode, env)
            sample, frame = SAMPLE, FRAME_EVERY
            if mode == "pilot" and DEADLINE not in env:
                env[DEADLINE] = str(int(now()) + MAX_WINDOW)
            deadline = _deadline(env.get(DEADLINE), now())
            check["timing"] = {"deadline_unix": deadline}
        check.update(seed=seed, world=seed, steps=steps, sample=sample, frame_every=frame,
                     commit=_commit())
        cores = _check_runtime(check, min_cores=1 if poc else len(runner.ARMS))
        _write_check(out, check)
        signal, _ = _read_signal()
        probe = _build(PROBE)
        check["probe"] = runner._probe_checks(probe, signal)
        check["probe_passed"] = True
        _write_check(out, check)
        _check_deadline(deadline)
        work = out / "work"
        work.mkdir()
        if poc:
            for arm in runner.ARMS:
                runner.run_arm(r=probe, arm=arm, signal=signal, mode=mode, steps=steps,
                               sample=sample, frame_every=frame, out_dir=work / f"{seed}_{arm}")
        else:
            _schedule(work, cores, env, check, deadline, now, runner=runner)
        _check_deadline(deadline)
        _assemble(out, check, runner=runner)
        return 0
    except Exception as exc:
        check["error"] = f"{type(exc).__name__}: {exc}"
        _write_check(out, check)
        print(f"ERROR: {check['error']}", file=sys.stderr, flush=True)
        return 1


def main(argv=None):
    args = list(sys.argv[1:] if argv is None else argv)
    mode = "study"
    if args and args[0] in ("--pilot", "--poc"):
        mode = args.pop(0)[2:]
    if len(args) != 1 or args[0].startswith("-"):
        print("usage: python -B -m climate.run [--pilot | --poc] OUT", file=sys.stderr)
        return 2
    return run_study(args[0], mode=mode)


if __name__ == "__main__":
    raise SystemExit(main())
