"""One gated five-world OSCILLIS run. Usage: python -B -u -m reversal.batch OUT."""
from __future__ import annotations

import json
import os
import sys
import time
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory

import jax
import numpy as np

from reversal import run
from scripts.gpu_batch import brollout_logged


STUDY = (51, 52, 53, 54, 55)
PROBES = (902, 903, 904, 905, 906)
HALF = 150_000
CHUNK = 1_000


def _stack(states):
    return tuple(jax.device_put(np.stack(fields)) for fields in zip(*states, strict=True))


def _worlds(state):
    """Transfer each batched field once, keeping the original seed order."""
    return zip(*map(np.asarray, state), strict=True)


def _build(seeds, *, backend="cpu"):
    runs = [run._build(seed, backend=backend) for seed in seeds]
    r = runs[0]
    fixed = run._fixed(r)
    if any(run._fixed(other) != fixed for other in runs[1:]):
        raise ValueError("batch inputs differ")
    return r, _stack([run._arrays((w.A, w.G, w.F)) for w in runs])


def _advance(r, state, cfg, steps):
    return brollout_logged(*state, r.w.light, r.p, r.w.bank, cfg, r.food, steps)[:3]


class _Record:
    """One seed's host-side measurements and individual full-state checkpoints."""

    def __init__(self, root, seed, half, sample, frame):
        self.folder = root / str(seed)
        self.folder.mkdir()
        self.sample, self.frame = sample, frame
        self.times = np.arange(0, 2 * half + 1, sample)
        self.images = np.arange(0, 2 * half + 1, frame)
        self.series = {key: np.full((2, len(self.times)), np.nan)
                       for key in ("share", "hybrid", "body", "food")}
        self.frames = {key: np.full((2, len(self.images), 128, 128), np.nan, np.float32)
                       for key in ("body", "ancestry")}
        self.meta = dict(seed=seed, species=run.SPECIES, genome_sha256=run.GENOME_SHA256,
                         gain=[0, 10], fork_step=half, steps=2 * half, max_drift=0.0,
                         start_sha256=[], end_sha256=[])

    def record(self, state, step, arm):
        row, mass, ancestry = run._measure(state)
        total = row["body"] + row["food"]
        if step == 0:
            self.total0 = total
        drift = abs(total - self.total0) / self.total0
        if drift > 1e-12 or not np.isfinite(list(row.values())).all():
            raise ValueError(f"invalid sample for seed {self.meta['seed']} at step {step}")
        self.meta["max_drift"] = max(self.meta["max_drift"], drift)
        for key, value in row.items():
            self.series[key][arm, step // self.sample] = value
        if step % self.frame == 0:
            self.frames["body"][arm, step // self.frame] = mass
            self.frames["ancestry"][arm, step // self.frame] = ancestry
            # Keep sampled evidence even if interrupted before the first checkpoint.
            self._snapshot("series", self.times, self.series)

    def _snapshot(self, name, times, data):
        partial = self.folder / f"{name}.tmp.npz"
        np.savez(partial, t=times, **data)
        partial.replace(self.folder / f"{name}.npz")

    def restart(self):
        state, digest = run._load(self.folder / "fork.npz", self.meta["fork_sha256"])
        self.meta["start_sha256"].append(digest)
        return state

    def checkpoint(self, name, state):
        digest = run._save(self.folder / f"{name}.npz", state)
        if name == "fork":
            self.meta["fork_sha256"] = digest
        else:
            self.meta["end_sha256"].append(digest)
        self._snapshot("frames", self.images, self.frames)

    def finish(self, tail):
        self.meta.update(run.finish(self.series["share"], tail))
        (self.folder / "meta.json").write_text(json.dumps(self.meta, allow_nan=False) + "\n")


def _pairs(seeds, out, *, backend="cpu", half=HALF, sample=CHUNK, frame=5_000, tail=30):
    """One common history, then two consecutive batches reloaded from disk."""
    if not seeds or len(set(seeds)) != len(seeds) or half % frame or frame % sample:
        raise ValueError("invalid batch or sample schedule")
    out.mkdir(parents=True, exist_ok=False)
    started = time.monotonic()
    r, initial = _build(seeds, backend=backend)
    fixed = run._fixed(r)
    off = replace(r.cfg, food_sense=0.0)
    records = [_Record(out, seed, half, sample, frame) for seed in seeds]

    def record(state, step, mode, arm):
        for rec, world in zip(records, _worlds(state), strict=True):
            rec.record(world, step, arm)
        if step % 5_000 == 0:
            print(f"mode={mode} step={step} wall_seconds={time.monotonic() - started:.3f}",
                  flush=True)

    def segment(state, start, cfg, mode, arm):
        if run._fixed(r) != fixed:
            raise ValueError("rollout inputs changed")
        for step in range(start + sample, start + half + 1, sample):
            state = _advance(r, state, cfg, sample)
            record(state, step, mode, arm)
        if run._fixed(r) != fixed:
            raise ValueError("rollout inputs changed")
        return state

    both = slice(None)
    record(initial, 0, "prefix", both)
    fork = segment(initial, 0, off, "prefix", both)
    for rec, world in zip(records, _worlds(fork), strict=True):
        rec.checkpoint("fork", world)

    for arm, (mode, cfg) in enumerate((("control", off), ("switch", r.cfg))):
        state = _stack([rec.restart() for rec in records])
        for rec, world in zip(records, _worlds(state), strict=True):
            if run._digest(run._arrays(world)) != rec.meta["fork_sha256"]:
                raise ValueError("batched fork changed")
        final = segment(state, half, cfg, mode, arm)
        for rec, world in zip(records, _worlds(final), strict=True):
            rec.checkpoint(mode, world)

    for rec in records:
        rec.finish(tail)
    return r, initial, [rec.meta for rec in records]


def _write_check(out, check):
    path = out / "check.json.tmp"
    path.write_text(json.dumps(check, allow_nan=False, indent=2) + "\n")
    path.replace(out / "check.json")


def _device(check):
    check.update(backend=jax.default_backend(), jax=jax.__version__,
                 x64=jax.config.x64_enabled)
    devices = jax.devices()
    check["devices"] = [dict(id=d.id, platform=d.platform, kind=d.device_kind)
                        for d in devices]
    if (check["backend"] != "gpu" or len(devices) != 1 or devices[0].platform != "gpu"
            or "A100" not in devices[0].device_kind or "40GB" not in devices[0].device_kind
            or "MIG" in devices[0].device_kind):
        raise RuntimeError("requires one A100-40GB GPU")
    if check["jax"] != "0.11.1" or not check["x64"]:
        raise RuntimeError("requires JAX 0.11.1 with float64")


def _time_chunks(r, initial, timing):
    """Include host transfer and sampling in each synchronized chunk measurement."""
    timing.update(chunk_steps=CHUNK, width=len(PROBES))
    for mode, cfg in (("off", replace(r.cfg, food_sense=0.0)), ("on", r.cfg)):
        state = initial
        for phase in ("warm", "timed"):
            started = time.perf_counter()
            state = jax.block_until_ready(_advance(r, state, cfg, CHUNK))
            for world in _worlds(state):
                run._measure(world)
            elapsed = time.perf_counter() - started
            if not np.isfinite(elapsed) or elapsed <= 0:
                raise RuntimeError("invalid chunk timing")
            timing[f"{mode}_{phase}_seconds"] = elapsed


def _gates(out, check):
    raw = os.environ.get("OSCILLIS_DEADLINE_UNIX", "")
    if not raw.isascii() or not raw.isdecimal():
        raise ValueError("OSCILLIS_DEADLINE_UNIX must be whole epoch seconds")
    deadline = int(raw)
    timing = check["timing"]
    timing["deadline_unix"] = deadline
    if deadline <= time.time():
        raise RuntimeError("deadline expired")
    _write_check(out, check)

    with TemporaryDirectory(dir=out) as folder:
        scalar = Path(folder) / "scalar"
        status = run._check(scalar, backend="gpu")
        check["scalar"] = json.loads((scalar / "check.json").read_text())
        if status or check["scalar"]["passed"] is not True:
            raise RuntimeError("scalar GPU check failed")
        _write_check(out, check)

        # Use the production save, verify, re-stack and branch path at full width.
        r, initial, metas = _pairs(PROBES, Path(folder) / "probe", backend="gpu",
                                   half=2, sample=2, frame=2, tail=1)
        off = replace(r.cfg, food_sense=0.0)
        continuous = _advance(r, initial, off, 4)
        uninterrupted = [run._digest(run._arrays(w)) for w in _worlds(continuous)]
        split = [m["end_sha256"][0] for m in metas]
        check["batch"] = dict(seeds=PROBES, split_sha256=split, continuous_sha256=uninterrupted,
                              split_exact=split == uninterrupted)
        if len(split) != len(STUDY) or split != uninterrupted:
            raise RuntimeError("batched restart differs from continuous off")
        _write_check(out, check)

    _time_chunks(r, initial, timing)
    estimate = (2 * timing["off_timed_seconds"] + timing["on_timed_seconds"]) * (HALF // CHUNK)
    required = estimate * 1.15 + 45
    remaining = deadline - time.time()
    timing.update(projected_seconds=estimate, required_seconds=required, remaining_seconds=remaining)
    if remaining < required:
        raise RuntimeError("insufficient time for the registered batch")


def main(argv=None):
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 1 or args[0].startswith("-"):
        print("usage: python -B -u -m reversal.batch OUT", file=sys.stderr)
        return 2
    out = Path(args[0])
    try:
        out.mkdir(parents=True, exist_ok=False)
    except OSError as exc:
        print(str(exc), file=sys.stderr)
        return 1

    check = dict(passed=False, completed=False, backend=None, devices=[], timing={})
    try:
        _write_check(out, check)
        _device(check)
        _gates(out, check)
        check["passed"] = True
        _write_check(out, check)
        _pairs(STUDY, out / "records", backend="gpu")
        check["completed"] = True
    except Exception as exc:
        check["error"] = str(exc)
        print(str(exc), file=sys.stderr)
        return 1
    finally:
        _write_check(out, check)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
