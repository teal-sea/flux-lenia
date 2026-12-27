"""Run one registered OSCILLIS pair or the short restart check."""
from __future__ import annotations

import hashlib
import json
import sys
import time
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory

import jax
import numpy as np

from scripts import food_selection as fs


SPECIES = "SPECIES_001_OSCILLIS"
GENOME_SHA256 = "c5f81ab67ae9b646e0d21f51684a42d94e1bbe8c73a97fbdc7b68e9acaa2f3cb"
SHAPES = {"A": (3, 128, 128), "G": (9, 128, 128), "F": (128, 128)}


def finish(share, tail=30):
    from fractions import Fraction

    fork = float(share[0, share.shape[1] // 2])
    # A strict win or decline can round to a tie in the reported means.
    control, switch = (
        sum(Fraction.from_float(float(x)) for x in samples) / len(samples)
        for samples in share[:, -tail:]
    )
    return dict(fork_share=fork, control_mean=float(control), switch_mean=float(switch),
                reversal=control < fork < 0.5 < switch)


def _arrays(state):
    arrays = tuple(map(np.asarray, state))
    for (name, shape), a in zip(SHAPES.items(), arrays, strict=True):
        if a.shape != shape or a.dtype != np.float64 or not np.isfinite(a).all():
            raise ValueError(f"invalid {name} field")
    return arrays


def _digest(state):
    digest = hashlib.sha256()
    for a in state:
        digest.update(np.asarray(a, dtype="<f8").tobytes(order="C"))
    return digest.hexdigest()


def _save(path, state):
    arrays = _arrays(state)
    np.savez(path, **dict(zip(SHAPES, arrays)))
    return _digest(arrays)


def _load(path, expected):
    with np.load(path, allow_pickle=False) as data:
        if set(data.files) != SHAPES.keys():
            raise ValueError(f"unexpected fields in {path}")
        state = _arrays(data[key] for key in SHAPES)
    digest = _digest(state)
    if digest != expected:
        raise ValueError(f"state hash mismatch in {path}")
    return state, digest


def _measure(state):
    A, G, F = _arrays(state)
    mass = A.sum(axis=0)
    body = float(mass.sum())
    food = float(F.sum())
    if body <= 0 or not np.isfinite(body + food):
        raise ValueError("invalid sampled mass")
    ancestry = np.clip((1 + G[-1]) / 2, 0, 1)
    share = (mass * ancestry).sum() / body
    hybrid = mass[(ancestry > 0.1) & (ancestry < 0.9)].sum() / body
    return dict(share=share, hybrid=hybrid, body=body, food=food), mass, ancestry


def _build(seed, *, ordinary=False, backend="cpu"):
    if jax.__version__ != "0.11.1" or jax.default_backend() != backend or not jax.config.x64_enabled:
        raise RuntimeError(f"requires {backend.upper()} JAX 0.11.1 with float64")
    raw = (fs.ROOT / "outputs" / "species" / f"{SPECIES}_genome.json").read_bytes()
    if hashlib.sha256(raw).hexdigest() != GENOME_SHA256:
        raise ValueError("unexpected OSCILLIS genome")
    kwargs = {} if ordinary else {"food_sense": 10.0}
    r = fs.build_run(SPECIES, seed, "treat", True, transport="per_channel", kappa=3.0,
                     genome_data=json.loads(raw), **kwargs)
    if ordinary:
        if "W1f" in r.p or r.cfg.food_sense != 0:
            raise ValueError("ordinary run must have no food weights")
    elif (r.cfg.food_sense != 10 or fs.nf.food_weight_seed(SPECIES) != 610146212
          or not np.array_equal(r.p["W1f"], fs.nf.sample_food_weights(SPECIES, r.cfg))):
        raise ValueError("unexpected food sensing configuration")
    return r


def _fixed(r, *, omit_weights=False):
    """Snapshot all non-state inputs used by rollout_logged, including complex kernels."""
    params = {k: v for k, v in sorted(r.p.items()) if not (omit_weights and k == "W1f")}
    arrays = [*params.values(), *r.w.bank, r.w.light]
    return (tuple(params), tuple((a.shape, a.dtype, np.asarray(a).tobytes()) for a in arrays),
            replace(r.cfg, food_sense=0.0) if omit_weights else r.cfg, r.food)


def _advance(r, state, cfg, steps):
    return fs.nu.rollout_logged(*state, r.w.light, r.p, r.w.bank, cfg, r.food, steps)[:3]


def _pair(seed, out, *, half=150_000, sample=1_000, frame=5_000, tail=30, backend="cpu"):
    """Run the common prefix once. Only internal short tests use smaller intervals."""
    out.mkdir(parents=True, exist_ok=False)
    started = time.monotonic()
    r = _build(seed, backend=backend)
    fixed = _fixed(r)
    off = replace(r.cfg, food_sense=0.0)
    steps = 2 * half
    times = np.arange(0, steps + 1, sample)
    images = np.arange(0, steps + 1, frame)
    series = {key: np.empty((2, len(times))) for key in ("share", "hybrid", "body", "food")}
    frames = {key: np.empty((2, len(images), 128, 128), dtype=np.float32)
              for key in ("body", "ancestry")}
    initial = r.A, r.G, r.F
    total0 = None
    max_drift = 0.0

    def record(state, step, mode, arm):
        nonlocal total0, max_drift
        row, mass, ancestry = _measure(state)
        total = row["body"] + row["food"]
        if step == 0:
            total0 = total
        max_drift = max(max_drift, abs(total - total0) / total0)
        if max_drift > 1e-12 or not np.isfinite(list(row.values())).all():
            raise ValueError(f"invalid sample at {mode} step {step}")
        for key, value in row.items():
            series[key][arm, step // sample] = value
        if step % frame == 0:
            frames["body"][arm, step // frame] = mass
            frames["ancestry"][arm, step // frame] = ancestry
            print(f"mode={mode} step={step} wall_seconds={time.monotonic() - started:.3f}", flush=True)

    def segment(state, start, cfg, mode, arm):
        if _fixed(r) != fixed:
            raise ValueError("rollout inputs changed")
        for step in range(start + sample, start + half + 1, sample):
            state = _advance(r, state, cfg, sample)
            record(state, step, mode, arm)
        if _fixed(r) != fixed:
            raise ValueError("rollout inputs changed")
        return state

    both = slice(None)
    record(initial, 0, "prefix", both)
    fork = segment(initial, 0, off, "prefix", both)
    path = out / "fork.npz"
    fork_hash = _save(path, fork)
    starts, ends = [], []
    for arm, (mode, cfg) in enumerate((("control", off), ("switch", r.cfg))):
        state, digest = _load(path, fork_hash)
        if not all(np.array_equal(a, b) for a, b in zip(state, fork)):
            raise ValueError("fork arrays changed")
        starts.append(digest)
        final = segment(state, half, cfg, mode, arm)
        ends.append(_save(out / f"{mode}.npz", final))

    np.savez(out / "series.npz", t=times, **series)
    np.savez(out / "frames.npz", t=images, **frames)
    meta = dict(seed=seed, species=SPECIES, gain=[0, 10], fork_step=half, steps=steps,
                genome_sha256=GENOME_SHA256, fork_sha256=fork_hash, start_sha256=starts,
                end_sha256=ends, max_drift=max_drift, **finish(series["share"], tail))
    (out / "meta.json").write_text(json.dumps(meta, allow_nan=False) + "\n")
    return r, meta



def _response(r, state, cfg):
    """Measure the food input, hidden activation and velocity at the same fork."""
    A, G, F = state
    U = fs.nf.perceive(A, *r.w.bank)
    features = fs.nf.food_features(F, r.p, r.w.bank, cfg) if cfg.food_sense else None
    E, gain, theta, hidden = fs.nf.sensorimotor(
        U, A, G, r.w.light, r.p, cfg, features, return_hidden=True
    )
    velocity = fs.nf.flow_field(E, gain, theta, A, cfg, G)
    return features, np.asarray(hidden), np.asarray(velocity)


def _check_pair(folder, *, backend="cpu"):
    seed = 901
    r, meta = _pair(seed, folder, half=2, sample=2, frame=2, tail=1, backend=backend)
    fork, _ = _load(folder / "fork.npz", meta["fork_sha256"])
    control, switch = [_load(folder / f"{name}.npz", digest)[0]
                       for name, digest in zip(("control", "switch"), meta["end_sha256"])]
    off = replace(r.cfg, food_sense=0.0)
    continuous = _advance(r, (r.A, r.G, r.F), off, 4)
    split_exact = _digest(_arrays(continuous)) == meta["end_sha256"][0]

    plain = _build(seed, ordinary=True, backend=backend)
    fixed_inputs = _fixed(r, omit_weights=True) == _fixed(plain)
    state = plain.A, plain.G, plain.F
    ordinary_exact = _digest(state) == _digest((r.A, r.G, r.F))
    for expected in (meta["fork_sha256"], meta["end_sha256"][0]):
        state = _advance(plain, state, plain.cfg, 2)
        ordinary_exact &= _digest(_arrays(state)) == expected

    _, h0, v0 = _response(r, fork, off)
    features, h1, v1 = _response(r, fork, r.cfg)
    occupied = fork[0] >= fs.BODY_MIN
    signal = r.cfg.food_sense * np.einsum("fh,fyx->hyx", r.p["W1f"], features)
    deltas = dict(food_signal=float(np.max(np.abs(signal[:, occupied.any(axis=0)]))),
                  hidden_delta=float(np.max(np.abs((h1 - h0)[:, occupied.any(axis=0)]))),
                  velocity_delta=float(np.max(np.abs((v1 - v0)[:, occupied]))),
                  body_delta=float(np.max(np.abs(switch[0] - control[0]))))
    if not np.isfinite(list(deltas.values())).all():
        raise ValueError("nonfinite sensing or motion difference")
    passed = split_exact and ordinary_exact and fixed_inputs and min(deltas.values()) > 1e-12
    return dict(passed=passed, seed=seed, split_exact=split_exact, ordinary_exact=ordinary_exact,
                fixed_inputs=fixed_inputs, **deltas)


def _check(out, *, backend="cpu"):
    out.mkdir(parents=True, exist_ok=False)
    try:
        with TemporaryDirectory(dir=out) as folder:
            result = _check_pair(Path(folder) / "pair", backend=backend)
    except Exception as exc:
        result = dict(passed=False, error=str(exc))
    (out / "check.json").write_text(json.dumps(result, allow_nan=False) + "\n")
    return 0 if result["passed"] else 1


def main(argv=None):
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 2 or args[0] not in ("check", "51", "52", "53", "54", "55"):
        print("usage: python -B -m reversal.run {check,51,52,53,54,55} OUT", file=sys.stderr)
        return 2
    mode, out = args[0], Path(args[1])
    try:
        if mode == "check":
            return _check(out)
        _pair(int(mode), out)
        return 0
    except (OSError, ValueError, RuntimeError) as exc:
        print(str(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
