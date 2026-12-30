"""Mirrored-lamp retreat runner. JAX is loaded only inside CPU-pinned workers.

    python -m study.light.retreat.run --mode smoke|screen --out DIR --workers 6

Two separately compiled programs per species configuration:
    physical  the intact lane's `advance_split` under lax.scan. It has no tag
              argument, so tags cannot change a physical state even in rounding.
    passive   reads the finished states and displacements of that block and moves
              the tags by `transport_tags`, which is bit for bit the mass
              transport of the engine's `reintegrate`.
Both take the lamp and gains as ordinary array arguments, so switching lamps or
arms does not recompile. The reverse path continues from a copy of the full
path's recorder at the switch, which makes the shared prefix exact.
"""
from __future__ import annotations

# First: importing the intact runner pins threads, x64 and the CPU backend.
from study.light.intact import run as R  # noqa: I001

import argparse
import copy
import multiprocessing
import os
import sys
import time
import traceback
from concurrent.futures import ProcessPoolExecutor, as_completed
from functools import lru_cache, partial
from pathlib import Path

import numpy as np

from study.light.intact import common as C
from study.light.retreat import common as K

LIMIT_SECONDS = dict(smoke=840, screen=4800)  # smoke ends before the guest's own 900 s cap
MAX_LIMIT_SECONDS = dict(smoke=3000, screen=4800)
SWITCH_CONTRAST = 1e-8  # a wrong field must miss by 100x the one-step limit


# ---------------------------------------------------------------- programs

def transport_tags(jax, jnp, tags, dy, dx, w):
    """The engine's `reintegrate` mass loop for tags [band, channel, y, x].

    Same weights, source cells and summation order, so the result is identical.
    Each weight is formed once per channel instead of once per band, and periodic
    shifts are slices of one wrapped copy instead of a roll per use.
    """
    ny, nx = tags.shape[-2:]

    def wrap(v):
        return jnp.pad(v, [(0, 0)] * (v.ndim - 2) + [(w, w), (w, w)], mode='wrap')

    def shifted(v, oi, oj):  # jnp.roll(original, (oi, oj))
        return v[..., w - oi:w - oi + ny, w - oj:w - oj + nx]

    offsets = [(oi, oj) for oi in range(-w, w + 1) for oj in range(-w, w + 1)]
    wide_y, wide_x, wide = wrap(dy), wrap(dx), wrap(tags)
    # The barrier keeps XLA from recomputing each weight inside every band's sum.
    weights = jax.lax.optimization_barrier(tuple(
        jnp.clip(1.0 - jnp.abs(oi - shifted(wide_y, oi, oj)), 0.0, 1.0) *
        jnp.clip(1.0 - jnp.abs(oj - shifted(wide_x, oi, oj)), 0.0, 1.0) for oi, oj in offsets))
    out = jnp.zeros_like(tags)
    for weight, (oi, oj) in zip(weights, offsets):
        out = out + weight * shifted(wide, oi, oj)
    return out


@lru_cache(maxsize=None)
def programs(cfg):
    jax, jnp, nf = R.worker_engine()

    @partial(jax.jit, static_argnames='steps')
    def physical(a, lamp, gains, g, p, bank, steps):
        def body(state, _):
            out, effective, vs, vb = R.advance_split(
                nf, jnp, state, lamp, gains[0], gains[1], False, g, p, bank, cfg,
                cond=jax.lax.cond)
            return out, (out, effective, jnp.stack((vs[0], vb[0])), jnp.stack((vs[1], vb[1])))
        return jax.lax.scan(body, a, None, length=steps)[1]

    @jax.jit
    def passive(before, tags, states, dys, dxs, g):
        def body(carry, xs):
            a, tags = carry
            state, dy, dx = xs
            travel = (tags * dy[:, None]).sum(axis=(-3, -2, -1))
            whole = (a * dy).sum(axis=(-3, -2, -1))
            new = jnp.stack([transport_tags(jax, jnp, tags[i], dy[i], dx[i], cfg.window)
                                 for i in (0, 1)])
            return (state, new), dict(
                travel=travel, whole_travel=whole, tag_error=jnp.abs(new.sum(axis=1) - state).max(),
                tag_mass=new.sum(axis=(-3, -2, -1)), tag_min=new.min(),
                mass=state.sum(axis=(-2, -1)), min_mass=state.min())
        (_, tags), seen = jax.lax.scan(body, (before, tags), (states, dys, dxs))
        return tags, seen

    @jax.jit
    def native(a, fields, g, p, bank):
        """One update from the engine's own step, given the intended class fields."""
        total = a[0] + a[1]
        out = []
        for i in (0, 1):
            _, _, dy, dx = nf.step(total, g, fields[i], p, bank, cfg)
            out.append(nf.reintegrate(a[i], g, dy, dx, cfg)[0])
        return jnp.stack(out)

    return physical, passive, native


class Simulator:
    """Production numerics for one species. Arrays in and out are NumPy."""
    synthetic = False

    def __init__(self, cfg, g, p, bank):
        self.physical, self.passive, self._native = programs(cfg)
        self.cfg, self.env = cfg, (g, p, bank)

    def block(self, a, tags, lamp, gains, steps):
        """(states, effective inputs, new tags, per-update observations)."""
        gains = np.asarray(gains, dtype=np.float64)
        states, effective, dys, dxs = self.physical(a, lamp, gains, *self.env, steps)
        tags, seen = self.passive(a, tags, states, dys, dxs, self.env[0])
        return np.asarray(states), np.asarray(effective), np.asarray(tags), \
            {k: np.asarray(v) for k, v in seen.items()}

    def native(self, a, fields):
        return np.asarray(self._native(a, fields, *self.env))

    def prior_block(self, a, lamp, gains, steps):
        """Final state from the unmodified intact scan."""
        return np.asarray(R.compiled(self.cfg)[0](a, lamp, (*gains, False), *self.env, steps, True)[0])

    def switch(self, arm, first, half, tail, after):
        return switch_evidence(self.native, tail[0], tail[1], after, *switch_fields(arm, first, half))


@lru_cache(maxsize=None)
def simulator(species):
    _, jnp, nf = R.worker_engine()
    _, cfg, spec, params = R.species_data(species)
    return Simulator(cfg, jnp.zeros((cfg.genome_dim, C.SIZE, C.SIZE)),
                     nf.params_to_jax(params), nf.build_bank(spec, cfg))


# ------------------------------------------------------------------ switch

def switch_fields(arm, first, half):
    """Correct fields either side of the switch and a wrong field for each.

    Wrong before: the opposite lamp. Wrong after: dark for the reversing path
    (a missed new lamp), otherwise the opposite lamp left on.
    """
    e0, e1 = (K.expected_inputs(arm, first, t, half) for t in (half - 1, half))
    gains = K.GAINS['full' if arm == 'dark' else arm]
    other = K.class_fields(K.OPPOSITE[first or 'pS'], gains)
    return e0, e1, other, np.zeros_like(other) if arm == 'reverse' else other


def switch_evidence(native, before, at, after, e0, e1, wrong0, wrong1):
    """One-step errors of the real last-before and first-after updates.

    `before` -> `at` is the last pre-switch production update; `at` -> `after` is
    the first post-switch one. `early` tests the new field one update too soon,
    `held` the old field one update too long. None marks identical fields.
    """
    def error(state, fields, got):
        return float(np.abs(native(state, fields) - got).max())

    changes = not np.array_equal(e0, e1)
    out = dict(before_expected=error(before, e0, at), after_expected=error(at, e1, after),
               early=error(before, e1, at) if changes else None,
               held=error(at, e0, after) if changes else None,
               wrong_before=error(before, wrong0, at), wrong_after=error(at, wrong1, after))
    ok = max(out['before_expected'], out['after_expected']) <= K.TOLERANCE['step'] and all(
        out[k] is None or out[k] > SWITCH_CONTRAST for k in ('early', 'held', 'wrong_before', 'wrong_after'))
    return bool(ok), out


# --------------------------------------------------------------- recording

class Trace:
    """Everything observed on one path so far; deepcopy gives an exact branch."""

    def __init__(self, species, seed, mode, native_start):
        self.species, self.seed, self.mode, self.t = species, seed, mode, 0
        self.a = C.split_start(native_start, 'scattered', seed)
        self.initial = C.H.array_digest(self.a)
        self.tags = K.origin_bands(self.a)
        whole = self.a.sum(axis=(0, 1))
        self.center, self.start = K.cut_row(whole)
        self.tag_mass = self.tags.sum(axis=(-3, -2, -1))
        self.lo = self.hi = C.channel_mass(self.a)
        self.min_mass, self.tag_min = float(self.a.min()), float(self.tags.min())
        self.tag_error = float(np.abs(self.tags.sum(axis=1) - self.a).max())
        self.tag_mass_error = self.travel_error = 0.
        self.travel, self.whole_travel = np.zeros((2, 3)), np.zeros(2)
        self.tail = self.switch = self.prior_error = None
        self.samples, self.frames, self.segments, self.seconds = [], [], [], []
        self.observe()

    def observe(self):
        self.samples.append(dict(C.sample(self.a, self.t), travel=self.travel.tolist(),
                                 q_y=K.quantiles(self.a.sum(axis=(0, 1)), self.start)))
        if self.t in K.MODES[self.mode]['frames']:
            self.frames.append(C.encode_frame(self.a))

    def advance(self, sim, arm, first, stop):
        m = K.MODES[self.mode]
        half, every = m['half'], m['every']
        while self.t < stop:
            t, a, clock = self.t, self.a, time.monotonic()
            name, gains = K.applied(arm, first, t, half)
            offered = C.offered(name)
            states, effective, tags, seen = sim.block(a, self.tags, offered, gains, every)
            if states.dtype != np.float64 or not np.isfinite(states).all():
                raise ValueError(f'non-finite or non-x64 material after t={t}')
            # Every applied field is compared with its own update's schedule.
            input_error = max(float(np.abs(e - K.expected_inputs(arm, first, t + k, half)).max())
                              for k, e in enumerate(effective))
            if not input_error <= K.TOLERANCE['input'] or any(
                    not np.array_equal(e, effective[0]) for e in effective[1:]):
                raise ValueError(f'wrong applied lamp in block t={t}: {input_error}')
            self.note(seen)
            self.a, self.tags, self.t = states[-1].copy(), tags, t + every
            self.observe()
            segment = dict(t=t, lamp=name, effective_sha256=C.H.array_digest(effective[0]),
                           state_sha256=C.H.array_digest(self.a), input_error=None, step_error=None)
            self.seconds.append(time.monotonic() - clock)
            if t in K.control_times(self.mode):
                ref = sim.native(a, K.expected_inputs(arm, first, t, half))
                segment.update(input_error=input_error, step_error=float(np.abs(ref - states[0]).max()))
            if self.mode == 'smoke':
                gap = float(np.abs(sim.prior_block(a, offered, gains, every) - self.a).max())
                self.prior_error = max(self.prior_error or 0., gap)
                if t == half:
                    self.switch = sim.switch(arm, first, half, self.tail, states[0])
            self.segments.append(segment)
            self.tail = states[-2:].copy()

    def note(self, seen):
        self.lo = np.minimum(self.lo, seen['mass'].min(axis=0))
        self.hi = np.maximum(self.hi, seen['mass'].max(axis=0))
        self.min_mass = min(self.min_mass, float(seen['min_mass'].min()))
        self.tag_min = min(self.tag_min, float(seen['tag_min'].min()))
        self.tag_error = max(self.tag_error, float(seen['tag_error'].max()))
        self.tag_mass_error = max(self.tag_mass_error, float(
            np.abs(seen['tag_mass'] / self.tag_mass - 1.).max()))
        self.travel = self.travel + seen['travel'].sum(axis=0) / self.tag_mass
        self.whole_travel = self.whole_travel + seen['whole_travel'].sum(axis=0) / self.tag_mass.sum(axis=1)
        by_tags = (self.travel * self.tag_mass).sum(axis=1) / self.tag_mass.sum(axis=1)
        self.travel_error = max(self.travel_error, float(np.abs(by_tags - self.whole_travel).max()))

    def write(self, out, arm, first, synthetic=False):
        rid, m = K.record_id(self.species, self.seed, arm, first), K.MODES[self.mode]
        if self.t != 2 * m['half']:
            raise ValueError(f'unfinished path: {rid}')
        r = dict(id=rid, mode=self.mode, species=self.species, seed=self.seed, arm=arm, first=first,
                 initial_sha256=self.initial, frame_sha256=None, tag_mass=self.tag_mass.tolist(),
                 mass_lo=self.lo.tolist(), mass_hi=self.hi.tolist(), min_mass=self.min_mass,
                 tag_error=self.tag_error, tag_mass_error=self.tag_mass_error, tag_min=self.tag_min,
                 travel_error=self.travel_error, y_center=self.center,
                 segments=self.segments, timeseries=self.samples)
        if self.mode == 'smoke':
            r.update(switch_verified=self.switch[0], switch=self.switch[1],
                     native_block_error=self.prior_error)
        if synthetic:
            r['synthetic_fixture'] = True
        if bad := K.record_errors(r):
            raise ValueError(f'invalid trajectory {rid}: {bad}')
        r['frame_sha256'] = C.write_npz(out / 'frames' / f'{rid}.npz', grids=np.stack(self.frames),
                                        steps=np.array(m['frames'], dtype=np.int64))
        C.write_json(out / 'records' / f'{rid}.json', r)


def groups():
    """Independent jobs, longest first. Full carries reverse past the switch."""
    return [('full', p) for p in K.LAMPS] + [('dark', None)] + [
        (arm, p) for arm in ('dim', 'immutable') for p in K.LAMPS]


def run_group(sim, out, mode, species, seed, native_start, arm, first):
    half = K.MODES[mode]['half']
    trace = Trace(species, seed, mode, native_start)
    trace.advance(sim, arm, first, half)
    branch = copy.deepcopy(trace) if arm == 'full' else None
    trace.advance(sim, arm, first, 2 * half)
    trace.write(out, arm, first, sim.synthetic)
    seconds = trace.seconds
    if branch is not None:
        branch.advance(sim, 'reverse', first, 2 * half)
        branch.write(out, 'reverse', first, sim.synthetic)
        seconds = seconds + branch.seconds[half // K.MODES[mode]['every']:]
    return seconds


# ----------------------------------------------------------------- workers

def settle(species, seed, mode, outdir):
    clock = time.monotonic()
    _, jnp, nf = R.worker_engine()
    d, cfg, spec, params = R.species_data(species)
    world = nf.World(cfg, spec, params, seed=seed)
    world.spawn(C.SIZE // 2, C.SIZE // 2, np.zeros(cfg.genome_dim),
                radius=d['spawn_radius'], peak=d['spawn_peak'], seed=seed)
    a, lo, hi, low = R.compiled(cfg)[0](world.A, jnp.zeros((C.SIZE, C.SIZE)), (0., 0., False),
                                        world.Gf, world.params, world.bank,
                                        K.MODES[mode]['settle'], False)
    a, cm = np.asarray(a), C.channel_mass(np.asarray(world.A))
    if (a.dtype != np.float64 or not np.isfinite(a).all() or not float(low) >= 0. or
            np.max(np.abs(np.stack((lo, hi)) - cm) / cm) > C.MASS_RTOL):
        raise ValueError(f'invalid settle: {species} {seed}')
    R.save_start(Path(outdir), K.start_key(species, seed), a)
    return time.monotonic() - clock


def path_job(species, seed, mode, outdir, arm, first):
    clock, out = time.monotonic(), Path(outdir)
    with np.load(out / 'starts' / f'{K.start_key(species, seed)}.npz', allow_pickle=False) as z:
        a = z['a']
    blocks = run_group(simulator(species), out, mode, species, seed, a, arm, first)
    return time.monotonic() - clock, blocks


def collect(pool, jobs, stage, mode, deadline):
    """Finish every job even if some fail; return results and failure count."""
    futures = {pool.submit(fn, *args): args for fn, *args in jobs}
    results, failed = [], 0
    for n, f in enumerate(as_completed(futures, timeout=max(1., deadline - time.monotonic())), 1):
        label = ' '.join(str(x) for x in futures[f] if not str(x).startswith('/') and x != mode)
        try:
            results.append(f.result())
            sec = results[-1] if isinstance(results[-1], float) else results[-1][0]
            print(f'stage={stage} mode={mode} done={n}/{len(futures)} job="{label}" seconds={sec:.1f}', flush=True)
        except Exception:
            failed += 1
            print(f'stage={stage} mode={mode} done={n}/{len(futures)} job="{label}" FAILED\n'
                  f'{traceback.format_exc()}', file=sys.stderr, flush=True)
    return results, failed


def calibration(results, workers, elapsed):
    """Projected screen wall time from steady smoke blocks (compilation excluded)."""
    every = K.MODES['smoke']['every']
    steady = np.array([s for _, blocks in results for s in blocks[1:]]) / every
    m = K.MODES['screen']
    updates = len(K.starts('screen')) * (m['settle'] + 8 * 2 * m['half'])
    each = float(np.median(steady))
    first = max(blocks[0] for _, blocks in results)
    print(f'stage=calibration ms_per_update={1000 * each:.2f} p90_ms={1000 * np.quantile(steady, .9):.2f} '
          f'slowest_first_block_seconds={first:.1f} screen_updates={updates} workers={workers} '
          f'projected_screen_seconds={updates * each / workers + 3 * first:.0f} '
          f'smoke_seconds={elapsed:.0f}', flush=True)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--mode', choices=tuple(K.MODES), required=True)
    ap.add_argument('--out', type=Path, required=True)
    ap.add_argument('--workers', type=int, default=6)
    ap.add_argument('--limit-seconds', type=float, help=f'default {LIMIT_SECONDS}; maximum {MAX_LIMIT_SECONDS}')
    args = ap.parse_args(argv)
    if not 1 <= args.workers <= 6:
        ap.error('workers must be in [1,6]')
    mode, out = args.mode, args.out.resolve()
    limit = LIMIT_SECONDS[mode] if args.limit_seconds is None else args.limit_seconds
    if not 0 < limit <= MAX_LIMIT_SECONDS[mode]:
        ap.error(f'limit-seconds must be in (0,{MAX_LIMIT_SECONDS[mode]}]')
    if 'jax' in sys.modules:
        raise RuntimeError('JAX must not be loaded in the parent')
    K.prepare(out, mode)
    begun = time.monotonic()
    deadline, workers = begun + limit, min(args.workers, len(os.sched_getaffinity(0)))
    print(f'stage=begin mode={mode} starts={len(K.starts(mode))} records={len(K.roster(mode))} '
          f'workers={workers} limit_seconds={limit:.0f}', flush=True)
    ctx = multiprocessing.get_context('spawn')
    pool = ProcessPoolExecutor(max_workers=workers, mp_context=ctx, initializer=R.init_worker,
                               initargs=(ctx.Value('i', 0),))
    try:
        _, failed = collect(pool, [(settle, s, seed, mode, str(out)) for s, seed in K.starts(mode)],
                            'settle', mode, deadline)
        results = []
        if not failed:
            results, failed = collect(pool, [(path_job, s, seed, mode, str(out), arm, first)
                                             for arm, first in groups() for s, seed in K.starts(mode)],
                                      'path', mode, deadline)
    except BaseException as e:
        # Partial records stay on disk without a receipt; workers must not linger.
        for p in list((pool._processes or {}).values()):
            p.terminate()
        pool.shutdown(wait=False, cancel_futures=True)
        if isinstance(e, TimeoutError):
            print(f'stage=timeout mode={mode} limit_seconds={limit:.0f}', file=sys.stderr, flush=True)
            return 124
        raise
    pool.shutdown()
    if failed:
        print(f'stage=failed mode={mode} jobs={failed}; no completion receipt', file=sys.stderr, flush=True)
        return 1
    if mode == 'smoke':
        calibration(results, workers, time.monotonic() - begun)
    size = K.finish(out, mode)
    print(f'stage=complete mode={mode} bytes={size} seconds={time.monotonic() - begun:.1f} scored=no', flush=True)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
