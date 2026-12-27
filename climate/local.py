"""Run OSCILLIS with a fading neighbourhood trail.

    python -B -m climate.local [--pilot | --poc] OUT

Study and pilot require OSCILLIS_LOCAL_APPROVED and loaded timing on 903.
The serial POC stays on 903 and uses the same record layout.
"""
from functools import cache, partial
import os
from pathlib import Path
import sys
import time

import jax
import jax.numpy as jnp
import numpy as np

from climate import run as cr
from climate.run import (CHECKPOINTS, DEADLINE, FINE, FRAME_EVERY, KAPPA, MATRIX_SEEDS,
                         PILOT_STEPS, POC_STEPS, SAMPLE, STEPS, TAUS)
from engine import neural_field as nf
from engine import nutrient as nu

STUDY = (76, 77, 78, 79, 80)
PROBE = 903
ARMS = ("local1_fast", "local1_slow", "local2_fast", "local2_slow",
        "local3_fast", "local3_slow", "none", "fixed69")
SIGMA = 8.0
FLOOR_FACTOR = 1e-6
APPROVAL = "OSCILLIS_LOCAL_APPROVED"
WORLD = "OSCILLIS_LOCAL_WORLD"
WORKER_MODULE = "climate.local"
_GRID = (128, 128)


def _climate_arm(arm):
    if arm not in ARMS:
        raise ValueError(f"unknown arm {arm}")
    return arm.replace("local", "loop")


def _matrix_seed(arm):
    return cr._matrix_seed(_climate_arm(arm))


def _rule(r, arm, signal):
    return cr._rule(r, _climate_arm(arm), signal)


def _kernel():
    d = (np.arange(128) + 64) % 128 - 64
    k = np.exp(-(d[:, None]**2 + d**2) / (2 * SIGMA**2))
    return k / k.sum()


@cache
def _khat():
    spectrum = np.fft.rfft2(_kernel())
    spectrum.setflags(write=False)
    return spectrum


def _floor(r):
    return FLOOR_FACTOR * r.M0 / 128**2


def _gloc(A, G, khat, floor, *, xp=jnp):
    mass = A.sum(axis=0)
    fields = xp.concatenate((mass * G[:8], mass[None]))
    smooth = xp.fft.irfft2(xp.fft.rfft2(fields) * khat, s=_GRID)
    return smooth[:8] / xp.maximum(smooth[8], floor)


def _start(r, rule, *, khat=None):
    if rule.tau is None:
        return cr._start(r, rule)
    # Fix the initial field with NumPy's float64 FFT. In nearly empty cells
    # division amplifies FFT rounding, which memory retains as cells fill.
    spectrum = _khat() if khat is None else np.asarray(khat)
    m = _gloc(np.asarray(r.A), np.asarray(r.G), spectrum, _floor(r), xp=np)
    return r.A, r.G, r.F, jnp.asarray(m)


def _smell_field(rule, m):
    return rule.c * jnp.einsum("ij,jyx->iyx", rule.matrix, m)


def _transport(A, G, field, light, p, bank, cfg):
    """Match common.batch._held_transport with a reading at each cell."""
    if cfg.food_sense == 0.0 or cfg.food_spatial_mean:
        raise ValueError("local reading needs food sensing without the live mean flag")
    U = nf.perceive(A, *bank)
    E, gain, theta = nf.sensorimotor(U, A, G, light, p, cfg, field)
    dy, dx = nf.flow_field(E, gain, theta, A, cfg, G)
    return nf.reintegrate(A, G, dy, dx, cfg)


_mean_memory = jax.jit(cr._gbar)


def _step(state, rule, khat, floor, light, p, bank, cfg, food):
    A, G, F, m = state
    m = m + (_gloc(A, G, khat, floor) - m) / rule.tau
    A, G = _transport(A, G, _smell_field(rule, m), light, p, bank, cfg)
    if food.enabled:
        A, F, _, _ = nu.react_stats(A, F, food)
        F = nu.diffuse(F, food.diffusion)
    return (A, G, F, m), _mean_memory(A, m)


@partial(jax.jit, static_argnames=("cfg", "food", "steps"))
def _scan(state, rule, khat, floor, light, p, bank, cfg, food, steps):
    def body(carry, _):
        return _step(carry, rule, khat, floor, light, p, bank, cfg, food)

    return jax.lax.scan(body, state, None, length=steps)


def _advance(r, state, rule, steps, *, khat=None):
    if rule.tau is None:
        state, (memories, _) = cr._advance(r, state, rule, steps)
        return state, memories
    return _scan(state, rule, _khat() if khat is None else khat, _floor(r),
                 r.w.light, r.p, r.w.bank, r.cfg, r.food, steps)


def _measure(r, state, rule, target, mem, previous):
    """Keep the previous sampled field only, outside the step scan."""
    row, frame = cr._measure(r, (*state[:3], mem), cr._smell(rule, mem))
    mass = frame[0]
    w = np.asarray(r.p["W1f"])

    def strength(field):
        projected = w.T @ field.reshape(32, -1)
        return (np.linalg.norm(projected, axis=0) / target).reshape(_GRID)

    if rule.tau is None:
        field = None
        values = np.full(_GRID, np.linalg.norm(w.T @ row["smell"]) / target)
    else:
        field = np.asarray(_smell_field(rule, state[3]))
        values = strength(field)
    row["strength"] = (mass * values).sum() / row["body"]
    row["smell_step"] = (0.0 if previous is None else
                         (mass * strength(field - previous)).sum() / row["body"])
    return row, (*frame, values), field


def _identity(mode, env):
    if mode == "pilot" and env.get(APPROVAL) == "PILOT":
        return PROBE, PILOT_STEPS
    if mode == "study" and env.get(APPROVAL) == "YES":
        if env.get(WORLD) not in tuple(map(str, STUDY)):
            raise ValueError(f"{WORLD} must be 76..80")
        return int(env[WORLD]), STEPS
    raise PermissionError(f"missing {APPROVAL} for {mode}")


def run_arm(*, r, arm, out_dir, signal, mode="study", deadline=None,
            admission=None, steps=POC_STEPS, sample=FINE, frame_every=FINE):
    """Record a full admitted arm or a short serial probe on 903."""
    if mode == "poc":
        if r.seed != PROBE or not 0 < steps <= 600:
            raise PermissionError("POC requires a short run on world 903")
    else:
        seed, steps = _identity(mode, os.environ)
        if (admission is not cr._ADMITTED or r.seed != seed
                or deadline != cr._deadline(os.environ.get(DEADLINE), time.time())):
            raise PermissionError("loaded admission required")
        sample, frame_every = SAMPLE, FRAME_EVERY
    if (sample <= 0 or sample % FINE or steps % sample
            or frame_every <= 0 or frame_every % sample):
        raise ValueError("incompatible recording intervals")
    cr._check_deadline(deadline)
    started = time.monotonic()
    rule, target = _rule(r, arm, signal)
    state = _start(r, rule)
    initial = state[3] if rule.tau is None else _mean_memory(state[0], state[3])
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=False)
    cr._save_state(out / "initial.npz", state)
    rows, frames, fine = [], [], []
    previous = None
    progress = max(1, steps // sample // 5) * sample
    max_drift = 0.
    for t in range(0, steps + 1, sample):
        if t:
            cr._check_deadline(deadline)
            candidate, memories = _advance(r, state, rule, sample)
            chunk = np.asarray(memories)[FINE-1::FINE].copy()
        else:
            candidate, chunk = state, np.asarray(initial)[None]
        # Discard the whole interval if it cannot end in a finite sample.
        # The final checkpoint and both memory grids then end at the same time.
        finite = all(np.isfinite(np.asarray(x)).all() for x in (*candidate, chunk))
        if finite:
            row, frame, previous = _measure(r, candidate, rule, target, chunk[-1], previous)
            finite = cr._finite_row(row)
        if not finite:
            reason = "nonfinite sample or nonpositive body"
            if not rows:
                raise RuntimeError("nonfinite initial sample")
            break
        drift, reason = cr._gate(row, r.total0)
        state = candidate
        fine.append(chunk)
        rows.append(dict(t=np.int64(t), **row))
        if t % frame_every == 0:
            mass, w1, w2, strength = frame
            frames.append(dict(t=np.int64(t), body=mass.astype(np.float32),
                               w1=w1.astype(np.float16), w2=w2.astype(np.float16),
                               strength=strength.astype(np.float16)))
        if t in CHECKPOINTS:
            cr._save_state(out / f"ckpt_{t}.npz", state)
        max_drift = max(max_drift, drift)
        if reason:
            break
        if t and (t % progress == 0 or t == steps):
            print(f"mode={mode} seed={r.seed} arm={arm} step={t}/{steps}", flush=True)

    return cr._write_records(
        out, state, rows, frames, fine, r=r, mode=mode, arm=arm, rule=rule,
        target=target, matrix_seed=_matrix_seed(arm), sample=sample, frame_every=frame_every,
        t=int(rows[-1]["t"]), max_drift=max_drift, reason=reason, started=started,
        variant="local", sigma=SIGMA, floor=_floor(r))


def _probe_checks(r, signal, *, steps=4):
    result = cr._probe_checks(r, signal, steps=steps)
    rule, target = _rule(r, "local1_fast", signal)
    state, memories = _advance(r, _start(r, rule), rule, steps)
    row, _, _ = _measure(r, state, rule, target, memories[-1], None)
    _, reason = cr._gate(row, r.total0)
    if reason:
        raise RuntimeError(reason)
    result.update(local_arm="local1_fast", strength=float(row["strength"]))
    return result


def _timing(r, signal, arm):
    if r.seed != PROBE:
        raise ValueError("timing requires world 903")
    rule, target = _rule(r, arm, signal)
    initial = _start(r, rule)
    previous = None if rule.tau is None else np.asarray(_smell_field(rule, initial[3]))

    def once():
        start = time.monotonic()
        state, memories = jax.block_until_ready(_advance(r, initial, rule, SAMPLE))
        row, _, _ = _measure(r, state, rule, target, memories[-1], previous)
        _, reason = cr._gate(row, r.total0)
        if reason:
            raise RuntimeError(reason)
        return start, time.monotonic()

    return cr._time_sample(arm, once)


def _worker(core, arm, folder):
    cr._worker(core, arm, folder, runner=sys.modules[__name__])


def run_study(out_dir, *, mode="study", env=None, now=time.time):
    return cr.run_study(out_dir, mode=mode, env=env, now=now, runner=sys.modules[__name__])


def main(argv=None):
    args = list(sys.argv[1:] if argv is None else argv)
    mode = "study"
    if args and args[0] in ("--pilot", "--poc"):
        mode = args.pop(0)[2:]
    if len(args) != 1 or args[0].startswith("-"):
        print("usage: python -B -m climate.local [--pilot | --poc] OUT", file=sys.stderr)
        return 2
    return run_study(args[0], mode=mode)


if __name__ == "__main__":
    raise SystemExit(main())
