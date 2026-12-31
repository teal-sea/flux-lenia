"""Vanished-lamp runner. JAX is loaded only inside CPU-pinned workers.

    python -m study.light.memory.run --mode smoke|screen --out DIR --workers 6

The simulator, settle and transport programs are those of study.light.retreat.run,
unchanged. Lamps, the uniform flash and gains are array arguments, so each worker
compiles once per species. A job owns one light history: its arms continue from
deep copies of the recorder at the fork, and a write's four reads start from its
exact float64 final state. Neither passes through a saved or rounded copy.
"""
from __future__ import annotations

# First: importing the retreat runner pins threads, x64 and the CPU backend.
from study.light.retreat import run as Q  # noqa: I001

import argparse
import copy
import multiprocessing
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

from study.light.intact import common as C
from study.light.memory import common as M
from study.light.retreat import common as K

R, settle = Q.R, Q.settle  # retreat settles 20 (smoke) and 360 (screen), as here
LIMIT_SECONDS = dict(smoke=1140, screen=9600)  # defaults and maxima


# --------------------------------------------------------------- recording

def finite(name, value):
    """Refuse NaN and infinity here, because a later min or max can silently drop them."""
    if not np.isfinite(value).all():
        raise ValueError(f'non-finite {name}')
    return value


class Trace(Q.Trace):
    """Everything observed on one path so far; deepcopy gives an exact branch.

    Only the arithmetic of `note` (passive travel, mass and tag bounds) is inherited.
    """

    def __init__(self, mode, species, seed, arm, first, a):
        self.mode, self.species, self.seed, self.arm, self.first = mode, species, seed, arm, first
        self.t, self.a = 0, a.copy()
        self.initial = C.H.array_digest(self.a)
        self.initial_state = self.a if self.reading else None
        self.tags = K.origin_bands(self.a)
        self.center, self.start = K.cut_row(self.a.sum(axis=(0, 1)))
        self.tag_mass = self.tags.sum(axis=(-3, -2, -1))
        self.lo = self.hi = C.channel_mass(self.a)
        self.min_mass, self.tag_min = float(self.a.min()), float(self.tags.min())
        self.tag_error = float(np.abs(self.tags.sum(axis=1) - self.a).max())
        self.tag_mass_error = self.travel_error = self.prior_error = 0.
        self.travel, self.whole_travel = np.zeros((2, 3)), np.zeros(2)
        self.samples, self.frames, self.steps, self.totals = [], [], [], []
        self.segments, self.controls = [], []
        self.observe()

    @property
    def reading(self):
        return self.arm.startswith('read')

    @property
    def pieces(self):
        return M.pieces(self.mode, self.species, self.seed, self.arm, self.first)

    @property
    def end(self):
        return self.pieces[-1][1]

    def observe(self):
        self.samples.append(dict(C.sample(self.a, self.t), travel=self.travel.tolist(),
                                 q_y=K.quantiles(self.a.sum(axis=(0, 1)), self.start)))
        if self.t % M.TIMES[self.mode]['frames'] == 0:
            self.frames.append(C.encode_frame(self.a))
            self.steps.append(self.t)
        if self.reading and self.arm.endswith('_dark'):
            self.totals.append(self.a.sum(axis=0))

    def advance(self, sim, stop, seconds):
        """Run to `stop`; append each block's wall time (without its controls) to `seconds`."""
        while self.t < stop:
            t, a, clock = self.t, self.a, time.monotonic()
            begin, end, lamp, gains = next(p for p in self.pieces if p[0] <= t < p[1])
            offered, intended = M.field(lamp), M.class_fields(lamp, gains)
            states, effective, tags, seen = sim.block(a, self.tags, offered, gains, M.EVERY)
            if states.dtype != np.float64 or states.shape != (M.EVERY, *a.shape) or not np.isfinite(states).all():
                raise ValueError(f'non-finite, misshapen or non-x64 material after t={t}')
            input_error = float(np.abs(effective - intended).max())  # every update; NaN fails below
            if effective.dtype != np.float64 or effective.shape != (M.EVERY, *intended.shape) or \
                    not input_error <= M.TOLERANCE['input'] or (effective != effective[0]).any():
                raise ValueError(f'wrong applied light in block t={t}: {input_error}')
            finite(f'passive tags in block t={t}', tags)
            self.note(seen)
            self.a, self.tags, self.t = states[-1].copy(), tags, t + M.EVERY
            self.observe()
            segment = dict(t=t, lamp=lamp, effective_sha256=C.H.array_digest(effective[0]),
                           state_sha256=C.H.array_digest(self.a), input_error=input_error, step_error=None)
            self.segments.append(segment)
            seconds.append(time.monotonic() - clock)
            if t == begin or self.t == end:
                segment['step_error'] = self.miss(sim, a, intended, states[0])
            if self.mode == 'smoke':
                prior = finite(f'prior block t={t}', sim.prior_block(a, offered, gains, M.EVERY))
                gap = finite(f'prior error in block t={t}', float(np.abs(prior - self.a).max()))
                self.prior_error = max(self.prior_error, gap)
                if t == begin:
                    self.control(sim, t, a, states[0], lamp, gains)
                if self.t == end:
                    self.control(sim, end - 1, states[-2], states[-1], lamp, gains)

    def note(self, seen):
        """The inherited accumulation, with its inputs and every error it reduces checked."""
        for k, v in seen.items():
            finite(f'passive {k} in block t={self.t}', v)
        super().note(seen)
        # Finite observations can still overflow, and inf - inf would vanish in the inherited max.
        w = self.tag_mass
        finite('travel', self.travel)
        finite('whole travel', self.whole_travel)
        finite('travel error', (self.travel * w).sum(axis=1) / w.sum(axis=1) - self.whole_travel)
        finite('tag mass error', seen['tag_mass'] / w - 1.)

    @staticmethod
    def miss(sim, before, fields, after):
        reference = finite('native reference', sim.native(before, fields))
        return finite('native error', float(np.abs(reference - after).max()))

    def control(self, sim, t, before, after, lamp, gains):
        """Replay the real production update t -> t+1 with the right and each wrong field."""
        self.controls.append(dict(
            t=t, expected_error=self.miss(sim, before, M.class_fields(lamp, gains), after),
            wrong_error=min(self.miss(sim, before, M.class_fields(*wrong), after)
                            for wrong in M.counterfactuals(self.arm, self.first, lamp, gains))))

    def record(self, synthetic=False):
        rid = M.record_id(self.species, self.seed, self.arm, self.first)
        if self.t != self.end:
            raise ValueError(f'unfinished path: {rid}')
        r = dict(id=rid, mode=self.mode, species=self.species, seed=self.seed, arm=self.arm, first=self.first,
                 initial_sha256=self.initial, frame_sha256=None, tag_mass=self.tag_mass.tolist(),
                 mass_lo=self.lo.tolist(), mass_hi=self.hi.tolist(), min_mass=self.min_mass,
                 tag_error=self.tag_error, tag_mass_error=self.tag_mass_error, tag_min=self.tag_min,
                 travel_error=self.travel_error, y_center=self.center,
                 segments=self.segments, timeseries=self.samples)
        if self.reading:
            r['parent_id'] = M.record_id(self.species, self.seed, f'write_{self.arm.split("_")[1]}', self.first)
        if self.mode == 'smoke':
            r.update(switch_verified=M.controls_pass(self.controls, self.pieces), controls=self.controls,
                     native_block_error=self.prior_error)
        if synthetic:
            r['synthetic_fixture'] = True
        return r

    def write(self, out, synthetic=False):
        r = self.record(synthetic)
        if bad := M.record_errors(r):
            raise ValueError(f'invalid trajectory {r["id"]}: {bad}')
        arrays = dict(grids=np.stack(self.frames), steps=np.array(self.steps, dtype=np.int64))
        if self.reading:
            arrays['initial'] = self.initial_state
        if self.totals:
            arrays['totals'] = np.stack(self.totals)
        if self.reading or self.arm.startswith('write'):
            arrays['final'] = self.a
        r['frame_sha256'] = C.write_npz(out / 'frames' / f'{r["id"]}.npz', **arrays)
        C.write_json(out / 'records' / f'{r["id"]}.json', r)


def run_job(sim, out, mode, species, seed, native_start, family, first):
    """All records of one light history. Returns per-block seconds, shared blocks once."""
    seconds, arms = [], M.FAMILIES[family]
    trace = Trace(mode, species, seed, arms[0], first, C.split_start(native_start, 'scattered', seed))
    paths = [trace]
    if len(arms) > 1:
        trace.advance(sim, trace.pieces[0][1], seconds)
        for arm in arms[1:]:
            paths.append(copy.deepcopy(trace))
            paths[-1].arm = arm
    for path in paths:
        path.advance(sim, path.end, seconds)
        path.write(out, sim.synthetic)
    if family.startswith('write'):
        layouts = dict(keep=trace.a, mix=M.remix(trace.a))
        for arm in M.arms(family)[1:]:
            read = Trace(mode, species, seed, arm, first, layouts[arm.split('_')[2]])
            read.advance(sim, read.end, seconds)
            read.write(out, sim.synthetic)
    return seconds


# ----------------------------------------------------------------- workers

def path_job(species, seed, mode, outdir, family, first):
    clock, out = time.monotonic(), Path(outdir)
    with np.load(out / 'starts' / f'{K.start_key(species, seed)}.npz', allow_pickle=False) as z:
        a = z['a']
    blocks = run_job(Q.simulator(species), out, mode, species, seed, a, family, first)
    return time.monotonic() - clock, blocks


def calibration(results, workers, elapsed):
    """Projected screen wall time from steady smoke blocks (compilation and controls excluded)."""
    steady = np.array([s for _, blocks in results for s in blocks[1:]]) / M.EVERY
    updates, each = M.updates('screen'), float(np.median(steady))
    first = max(blocks[0] for _, blocks in results)
    print(f'stage=calibration ms_per_update={1000 * each:.2f} p90_ms={1000 * np.quantile(steady, .9):.2f} '
          f'slowest_first_block_seconds={first:.1f} screen_updates={updates} workers={workers} '
          f'projected_screen_seconds={updates * each / workers + 3 * first:.0f} '
          f'smoke_seconds={elapsed:.0f}', flush=True)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--mode', choices=tuple(M.TIMES), required=True)
    ap.add_argument('--out', type=Path, required=True)
    ap.add_argument('--workers', type=int, default=6)
    ap.add_argument('--limit-seconds', type=float, help=f'default and maximum {LIMIT_SECONDS}')
    args = ap.parse_args(argv)
    if not 1 <= args.workers <= 6:
        ap.error('workers must be in [1,6]')
    mode, out = args.mode, args.out.resolve()
    limit = LIMIT_SECONDS[mode] if args.limit_seconds is None else args.limit_seconds
    if not 0 < limit <= LIMIT_SECONDS[mode]:
        ap.error(f'limit-seconds must be in (0,{LIMIT_SECONDS[mode]}]')
    if 'jax' in sys.modules:
        raise RuntimeError('JAX must not be loaded in the parent')
    M.prepare(out, mode)
    begun = time.monotonic()
    deadline, workers = begun + limit, min(args.workers, len(os.sched_getaffinity(0)))
    print(f'stage=begin mode={mode} starts={len(M.starts(mode))} records={len(M.roster(mode))} '
          f'jobs={len(M.jobs(mode))} updates={M.updates(mode)} workers={workers} limit_seconds={limit:.0f}', flush=True)
    ctx = multiprocessing.get_context('spawn')
    pool = ProcessPoolExecutor(max_workers=workers, mp_context=ctx, initializer=R.init_worker,
                               initargs=(ctx.Value('i', 0),))
    try:
        _, failed = Q.collect(pool, [(settle, *start, mode, str(out)) for start in M.starts(mode)],
                              'settle', mode, deadline)
        results = []
        if not failed:
            results, failed = Q.collect(pool, [(path_job, s, seed, mode, str(out), family, first)
                                               for s, seed, family, first in M.jobs(mode)], 'path', mode, deadline)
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
    size = M.finish(out, mode)
    print(f'stage=complete mode={mode} bytes={size} seconds={time.monotonic() - begun:.1f} scored=no', flush=True)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
