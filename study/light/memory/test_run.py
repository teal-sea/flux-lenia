"""Synthetic checks only: no engine update is executed here, on any world.

    python -m unittest study.light.memory.test_run
    python -m study.light.memory.test_run --fixture DIR

The second form (also `make_fixture(DIR)`) writes a complete smoke archive with
the production recorder from a motionless body. Its records all carry
`synthetic_fixture: true`, which run.py has no option to produce.
"""
from study.light.memory import run  # noqa: I001  (pins threads before JAX)

import argparse
import contextlib
import copy
import io
import os
import re
import sys
import tempfile
import unittest
from concurrent.futures import Future
from pathlib import Path
from unittest import mock

import numpy as np

from study.light.intact import common as C
from study.light.memory import common as M
from study.light.retreat import common as K
from study.light.retreat import run as Q

T, N, B = K.SPECIES
EVERY = 20
WRITES = [f'write_{x}' for x in ('min', 'dim')]
READS = [f'read_{x}_{y}_{z}' for x in ('min', 'dim') for y in ('keep', 'mix') for z in ('flash', 'dark')]


def blob():
    a = np.zeros((3, C.SIZE, C.SIZE))
    y, x = np.mgrid[:C.SIZE, :C.SIZE]
    body = np.clip(1 - ((y - 64) ** 2 + (x - 64) ** 2) / 15 ** 2, 0, None)
    a[:] = body * np.array([.5, .8, 1.1])[:, None, None]
    return a


# --------------------------------------------------------- fake providers

class Fake:
    """NumPy stand-in with the interface of retreat.run.Simulator."""
    synthetic = True

    def block(self, a, tags, lamp, gains, steps):
        effective = np.repeat(C.effective_inputs(np, a, lamp, *gains, False)[None], steps, axis=0)
        states, seen = [], []
        for fields in effective:
            dy = self.displacement(a, fields)
            travel = (tags * dy[:, None]).sum(axis=(-3, -2, -1))
            whole = (a * dy).sum(axis=(-3, -2, -1))
            a, tags = self.move(a, dy), self.move(tags, dy[:, None])
            states.append(a)
            seen.append(dict(travel=travel, whole_travel=whole, tag_error=np.abs(tags.sum(axis=1) - a).max(),
                             tag_mass=tags.sum(axis=(-3, -2, -1)), tag_min=tags.min(),
                             mass=C.channel_mass(a), min_mass=a.min()))
        self.applied = effective[-1]
        return np.stack(states), effective, tags, {k: np.stack([s[k] for s in seen]) for k in seen[0]}

    def prior_block(self, a, lamp, gains, steps):
        fields = C.effective_inputs(np, a, lamp, *gains, False)
        for _ in range(steps):
            a = self.move(a, self.displacement(a, fields))
        return a


class Drift(Fake):
    """A toy that moves: a density- and light-dependent fraction goes one row south."""

    @staticmethod
    def displacement(a, fields):
        whole = a.sum(axis=(0, 1))
        dark = .1 * whole / (1 + whole)
        return np.broadcast_to((dark + .3 * fields)[:, None], a.shape)

    @staticmethod
    def move(a, dy):
        gone = a * dy
        return a - gone + np.roll(gone, 1, axis=-2)

    def native(self, a, fields):
        return self.move(a, self.displacement(a, fields))


class Still(Fake):
    """Motionless. `native` reports the gap between asked and applied light instead of motion."""

    def __init__(self, late=False):
        self.late = late

    @staticmethod
    def displacement(a, fields):
        return np.zeros_like(a)

    @staticmethod
    def move(a, dy):
        return a

    def block(self, *args):
        states, effective, tags, seen = super().block(*args)
        if self.late:
            effective[0] = 0
        return states, effective, tags, seen

    def native(self, a, fields):
        return a * (1 + .01 * (fields - self.applied)[:, None])


def make_fixture(out):
    """Complete non-evolving smoke archive. Needs every manifest source installed."""
    out = Path(out).resolve()
    M.prepare(out, 'smoke')
    a = blob()
    for species, seed in M.starts('smoke'):
        run.R.save_start(out, K.start_key(species, seed), a)
    for job in M.jobs('smoke'):
        run.run_job(Still(), out, 'smoke', *job[:2], a, *job[2:])
    return M.finish(out, 'smoke')


@contextlib.contextmanager
def absent_peers():
    """validate.py, score.py and PROTOCOL.md live in other worktrees until integration."""
    real = C.H.sha256_file
    lane = M.ROOT / 'study/light/memory'

    def digest(path):
        return real(path) if path.exists() or path.parent != lane else '0' * 64

    with mock.patch.object(C.H, 'sha256_file', digest):
        yield


@contextlib.contextmanager
def without_jax():
    """Other tests may have loaded JAX; main() must see a parent that has not."""
    loaded = sys.modules.pop('jax', None)
    try:
        yield
    finally:
        if loaded is not None:
            sys.modules['jax'] = loaded


def fake_settle(species, seed, mode, outdir):
    run.R.save_start(Path(outdir), K.start_key(species, seed), blob())
    return 0.


def fake_path_job(species, seed, mode, outdir, family, first):
    return 0., run.run_job(Still(), Path(outdir), mode, species, seed, blob(), family, first)


def load(out, species, seed, arm, first):
    rid = M.record_id(species, seed, arm, first)
    with np.load(out / 'frames' / f'{rid}.npz', allow_pickle=False) as z:
        return C.read_json(out / 'records' / f'{rid}.json'), {k: z[k] for k in z.files}


# ----------------------------------------------------------------- tests

class ScheduleTests(unittest.TestCase):
    def test_exact_counts(self):
        for mode, starts, counts, jobs, updates in (
                ('screen', 16, dict(dark=16, write=32, read=128, recoil=48, sort=72, delay=32), 144, 258160),
                ('smoke', 3, dict(dark=3, write=8, read=32, recoil=6, sort=18, delay=8), 33, 6040)):
            roster = M.roster(mode)
            got = {k: sum(r[2].split('_')[0] == k for r in roster) for k in counts}
            self.assertEqual((len(M.starts(mode)), got, len(M.jobs(mode)), M.updates(mode)),
                             (starts, counts, jobs, updates))
            self.assertEqual(len(roster), sum(counts.values()))
            self.assertEqual(len(set(roster)), len(roster))
        seeds = lambda mode, s: [seed for name, seed in M.starts(mode) if name == s]
        self.assertEqual([seeds('screen', s) for s in (T, N, B)],
                         [[3107, 3108, 3109, 3110], list(range(3107, 3115)), [3107, 3108, 3109, 3110]])
        self.assertEqual(M.starts('smoke'), [(s, 3197) for s in (T, N, B)])

    def test_arms_by_start(self):
        both = lambda *arms: {(a, f) for a in arms for f in ('pN', 'pS')}
        core = both(*WRITES, *READS, 'delay_min', 'delay_dim')
        sort, recoil = both('sort_switch', 'sort_off', 'sort_dim'), both('recoil_on', 'recoil_off', 'recoil_switch')
        dark = {('dark', None)}
        for mode, key, want in (('screen', (T, 3107), dark | sort), ('screen', (N, 3110), dark | sort | core | recoil),
                                ('screen', (N, 3111), dark | recoil), ('screen', (B, 3110), dark | sort | core),
                                ('smoke', (N, 3197), dark | sort | core | recoil), ('smoke', (T, 3197), dark | sort)):
            self.assertEqual({r[2:] for r in M.roster(mode) if r[:2] == key}, want)

    def test_literal_schedules(self):
        lo, hi, off = (1., 0.), (.4, .4), (None, (0., 0.))
        def p(mode, arm, first='pN', start=(N, None)):
            seed = start[1] or (3107 if mode == 'screen' else 3197)
            return M.pieces(mode, start[0], seed, arm, first)
        for mode, w, r, c, s, d in (('screen', (400, 500), 200, (400, 800), (500, 1500), (1000, 2000)),
                                    ('smoke', (40, 60), 40, (40, 80), (60, 140), (80, 160))):
            for first, other in (('pN', 'pS'), ('pS', 'pN')):
                two = lambda t, a, b: ((0, t[0], *a), (t[0], t[1], *b))
                self.assertEqual(p(mode, 'write_min', first), two(w, (first, lo), off))
                self.assertEqual(p(mode, 'write_dim', first), two(w, (first, hi), off))
                self.assertEqual(p(mode, 'recoil_on', first), two(c, (first, lo), (first, lo)))
                self.assertEqual(p(mode, 'recoil_off', first), two(c, (first, lo), off))
                self.assertEqual(p(mode, 'recoil_switch', first), two(c, (first, lo), (other, lo)))
                self.assertEqual(p(mode, 'sort_switch', first), two(s, (first, lo), (other, lo)))
                self.assertEqual(p(mode, 'sort_off', first), two(s, (first, lo), off))
                self.assertEqual(p(mode, 'sort_dim', first), two(s, (first, hi), (other, hi)))
                self.assertEqual(p(mode, 'delay_min', first), two(d, (first, lo), off))
                self.assertEqual(p(mode, 'delay_dim', first), two(d, (first, hi), off))
                for arm in READS:
                    light = ('uniform', lo) if arm.endswith('flash') else off
                    self.assertEqual(p(mode, arm, first), ((0, r, *light),))
        for key, end in (((T, 3107), 1500), ((N, 3110), 2000), ((B, 3107), 2000), ((N, 3111), 800)):
            self.assertEqual(p('screen', 'dark', None, key), ((0, end, *off),))
        for key, end in (((T, 3197), 140), ((N, 3197), 160), ((B, 3197), 160)):
            self.assertEqual(p('smoke', 'dark', None, key), ((0, end, *off),))
        for arm, first, key in (('dark', 'pN', (N, 3107)), ('write_min', None, (N, 3107)), ('write_min', 'pW', (N, 3107)),
                                ('recoil_on', 'pN', (B, 3107)), ('write_min', 'pN', (T, 3107)),
                                ('sort_off', 'pN', (N, 3111)), ('dark', None, (N, 3197))):
            with self.assertRaises(ValueError):
                p('screen', arm, first, key)

    def test_fields_are_the_pinned_bytes(self):
        lamps = C.lamps()
        np.testing.assert_array_equal(M.class_fields('pN', (1., 0.)), np.stack((lamps['pN'], lamps['pN'] * 0)))
        np.testing.assert_array_equal(M.class_fields('pS', (.4, .4)), np.stack([.4 * lamps['pS']] * 2))
        flash = M.class_fields('uniform', (1., 0.))
        self.assertEqual((flash.dtype, flash.shape), (np.float64, (2, 128, 128)))
        self.assertTrue((flash[0] == 1.).all() and not flash[1].any())
        self.assertFalse(M.class_fields(None, (0., 0.)).any())

    def test_every_wrong_control_differs_and_siblings_share_prefix(self):
        for mode in M.TIMES:
            for species, seed, arm, first in M.roster(mode):
                for begin, end, lamp, gains in M.pieces(mode, species, seed, arm, first):
                    true, wrong = M.class_fields(lamp, gains), M.counterfactuals(arm, first, lamp, gains)
                    self.assertGreaterEqual(len(wrong), 2)
                    for w in wrong:
                        self.assertGreater(np.abs(M.class_fields(*w) - true).max(), .1)
                    self.assertEqual((begin % EVERY, end % EVERY), (0, 0))
            for species, seed, family, first in M.jobs(mode):
                self.assertEqual(len({M.pieces(mode, species, seed, arm, first)[0]
                                      for arm in M.FAMILIES[family]}), 1)
        # Both the held old lamp and the early new one are tested at a change.
        self.assertIn(('pN', (1., 0.)), M.counterfactuals('recoil_switch', 'pN', 'pS', (1., 0.)))
        self.assertIn(('pS', (1., 0.)), M.counterfactuals('recoil_switch', 'pN', 'pN', (1., 0.)))
        self.assertIn((None, (0., 0.)), M.counterfactuals('write_min', 'pN', 'pN', (1., 0.)))
        self.assertIn(('uniform', (1., 0.)), M.counterfactuals('read_min_mix_dark', 'pN', None, (0., 0.)))


class ManifestTests(unittest.TestCase):
    def test_sources_and_pins(self):
        lane, old = 'study/light/memory/', 'study/light/retreat/'
        with absent_peers():
            m = M.manifest('screen')
            self.assertEqual({k: v for k, v in m.items() if k != 'sources'}, dict(
                schema='memory-v1', mode='screen', every=20, settle=360, versions=C.F.VERSIONS,
                records=328, updates=258160))
            self.assertEqual((M.manifest('smoke')['records'], M.manifest('smoke')['settle']), (75, 20))
        self.assertEqual(set(m['sources']), set(K.SOURCES) - {old + 'PROTOCOL.md', old + 'score.py'} | {
            lane + f for f in ('__init__.py', 'common.py', 'run.py', 'validate.py', 'score.py', 'PROTOCOL.md')})
        for path in [*K.PINNED, *(old + f for f in ('__init__.py', 'common.py', 'run.py'))]:
            self.assertEqual(m['sources'][path], M.PINNED[path])
            with absent_peers(), mock.patch.dict(M.PINNED, {path: '1' * 64}), \
                    self.assertRaisesRegex(ValueError, 'pinned'):
                M.manifest('smoke')

    @unittest.skipIf(all((M.ROOT / p).is_file() for p in M.SOURCES), 'all peer files are installed')
    def test_missing_source_is_never_excused(self):
        with self.assertRaises(FileNotFoundError):
            M.manifest('smoke')


class RemixTests(unittest.TestCase):
    def test_recipe_and_identities(self):
        keep = np.random.default_rng(3).uniform(0, 1, (2, 3, 128, 128)) * blob()
        before = keep.copy()
        mix = M.remix(keep)
        np.testing.assert_array_equal(keep, before)
        total = keep[0] + keep[1]
        r = keep[0].sum(axis=(-2, -1)) / total.sum(axis=(-2, -1))
        marked = r[:, None, None] * total
        np.testing.assert_array_equal(mix, np.stack((marked, total - marked)))
        self.assertLessEqual(np.abs(mix.sum(axis=0) - keep.sum(axis=0)).max(), 1e-12)
        np.testing.assert_allclose(C.channel_mass(mix), C.channel_mass(keep), rtol=1e-10)
        self.assertGreater(np.abs(mix - keep).max(), .1)
        self.assertGreaterEqual(mix.min(), 0)
        share = mix[0][total > 0] / total[total > 0]
        self.assertLess(np.ptp(share.reshape(3, -1), axis=1).max(), 1e-12)

    def test_refusals(self):
        keep = np.stack((blob(), blob()))
        for bad in (keep.astype(np.float32), keep * np.array([1, 1, 0])[:, None, None], keep * np.nan,
                    keep * np.array([0, 1])[:, None, None, None]):
            with self.assertRaises(ValueError):
                M.remix(bad)


class RecordingTests(unittest.TestCase):
    """The real job code with a moving toy; nothing here is the engine."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.out = Path(cls.tmp.name)
        for d in ('records', 'frames'):
            (cls.out / d).mkdir()
        cls.seconds = {}
        for job in M.jobs('smoke'):
            if job[0] == N and job[3] in (None, 'pS'):
                cls.seconds[job[2]] = run.run_job(Drift(), cls.out, 'smoke', N, 3197, blob(), *job[2:])

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def get(self, arm, first='pS'):
        return load(self.out, N, 3197, arm, first)

    def test_record_contents_follow_schedule(self):
        for s, seed, arm, first in M.roster('smoke'):
            if s != N or first == 'pN':
                continue
            r, z = self.get(arm, first)
            pieces = M.pieces('smoke', s, seed, arm, first)
            end = pieces[-1][1]
            self.assertEqual(M.record_errors(r), [])
            self.assertEqual([x['t'] for x in r['timeseries']], list(range(0, end + 1, 20)))
            self.assertEqual((z['steps'].dtype, z['steps'].tolist()), (np.int64, list(range(0, end + 1, 20))))
            self.assertEqual((z['grids'].dtype, z['grids'].shape), (np.uint8, (end // 20 + 1, 2, 128, 128)))
            self.assertEqual(r['frame_sha256'], C.H.sha256_file(self.out / 'frames' / f'{r["id"]}.npz'))
            self.assertEqual(len(r['segments']), end // 20)
            for begin, stop, lamp, gains in pieces:
                digest = C.H.array_digest(M.class_fields(lamp, gains))
                for g in r['segments'][begin // 20:stop // 20]:
                    self.assertEqual((g['lamp'], g['effective_sha256']), (lamp, digest))
                    self.assertEqual(g['step_error'] is None, g['t'] not in (begin, stop - 20))
                    self.assertIsNotNone(g['input_error'])
            self.assertEqual({c['t'] for c in r['controls']}, {t for b, e, *_ in pieces for t in (b, e - 1)})
            for c in r['controls']:
                self.assertLessEqual(c['expected_error'], 1e-10)
                self.assertGreater(c['wrong_error'], 1e-8)
            self.assertIs(r['switch_verified'], True)
            self.assertEqual(r['timeseries'][0]['travel'], [[0.] * 3] * 2)
            want = {'grids', 'steps'}
            want |= {'final'} if arm.startswith(('write', 'read')) else set()
            want |= {'initial'} if arm.startswith('read') else set()
            want |= {'totals'} if arm.startswith('read') and arm.endswith('dark') else set()
            self.assertEqual(set(z), want)
            self.assertEqual('parent_id' in r, arm.startswith('read'))

    def test_saved_states_and_remix_are_full_precision(self):
        for kind in ('min', 'dim'):
            w, wz = self.get(f'write_{kind}')
            final = wz['final']
            self.assertEqual((final.dtype, final.shape), (np.float64, (2, 3, 128, 128)))
            self.assertEqual(C.H.array_digest(final), w['segments'][-1]['state_sha256'])
            for layout, start in (('keep', final), ('mix', M.remix(final))):
                for light in ('flash', 'dark'):
                    r, z = self.get(f'read_{kind}_{layout}_{light}')
                    np.testing.assert_array_equal(z['initial'], start)
                    self.assertEqual(r['initial_sha256'], C.H.array_digest(start))
                    self.assertEqual(r['parent_id'], w['id'])
                    self.assertEqual(C.H.array_digest(z['final']), r['segments'][-1]['state_sha256'])
                    # Bands belong to the read's own start, not to the write's.
                    np.testing.assert_array_equal(r['tag_mass'], K.origin_bands(start).sum(axis=(-3, -2, -1)))
                    self.assertNotEqual(r['tag_mass'], w['tag_mass'])

    def test_dark_twins_evolve_independently_and_agree(self):
        for kind in ('min', 'dim'):
            (a, x), (b, y) = (self.get(f'read_{kind}_{layout}_dark') for layout in ('keep', 'mix'))
            for r, z in ((a, x), (b, y)):
                self.assertEqual((z['totals'].dtype, z['totals'].shape), (np.float64, (3, 3, 128, 128)))
                np.testing.assert_array_equal(z['totals'][0], z['initial'].sum(axis=0))
                np.testing.assert_array_equal(z['totals'][-1], z['final'].sum(axis=0))
            self.assertLessEqual(np.abs(x['totals'] - y['totals']).max(), 1e-12)
            self.assertGreater(np.abs(x['final'] - y['final']).max(), 1e-3)
            self.assertGreater(np.abs(x['totals'][-1] - x['totals'][0]).max(), 1e-3)
        # A dynamics that depends on placement must show up in the saved evidence.
        class Leaky(Drift):
            @staticmethod
            def displacement(a, fields):
                return Drift.displacement(a, fields) + .05 * a[:1] / (1 + a[:1])
        with tempfile.TemporaryDirectory() as d:
            out = Path(d)
            (out / 'records').mkdir(), (out / 'frames').mkdir()
            run.run_job(Leaky(), out, 'smoke', N, 3197, blob(), 'write_min', 'pN')
            x, y = (load(out, N, 3197, f'read_min_{layout}_dark', 'pN')[1]['totals'] for layout in ('keep', 'mix'))
            self.assertGreater(np.abs(x - y).max(), 1e-8)

    def test_forks_share_exact_prefix_then_part(self):
        for arms, blocks in ((('recoil_on', 'recoil_off', 'recoil_switch'), 2), (('sort_switch', 'sort_off'), 3)):
            (a, x), *rest = (self.get(arm) for arm in arms)
            for b, y in rest:
                self.assertEqual(a['segments'][:blocks], b['segments'][:blocks])
                self.assertEqual(a['timeseries'][:blocks + 1], b['timeseries'][:blocks + 1])
                np.testing.assert_array_equal(x['grids'][:blocks + 1], y['grids'][:blocks + 1])
                before = lambda r: [c for c in r['controls'] if c['t'] < blocks * 20]
                self.assertEqual(before(a), before(b))
                self.assertEqual(len(before(a)), 2)
                self.assertNotEqual(a['segments'][blocks]['state_sha256'], b['segments'][blocks]['state_sha256'])
        # Same lamp history in separately run jobs.
        jobs = [self.get(arm)[0] for arm in ('write_min', 'recoil_on', 'sort_off', 'delay_min')]
        for r in jobs[1:]:
            self.assertEqual(r['timeseries'][:3], jobs[0]['timeseries'][:3])
            self.assertEqual([s['state_sha256'] for s in r['segments'][:2]],
                             [s['state_sha256'] for s in jobs[0]['segments'][:2]])

    def test_fork_equals_uninterrupted_path(self):
        for arm in ('recoil_on', 'recoil_off', 'recoil_switch', 'sort_off'):
            whole = run.Trace('smoke', N, 3197, arm, 'pS', C.split_start(blob(), 'scattered', 3197))
            whole.advance(Drift(), whole.end, [])
            r, _ = self.get(arm)
            self.assertEqual((r['segments'], r['timeseries'], r['mass_lo'], r['tag_error'], r['travel_error']),
                             (whole.segments, whole.samples, whole.lo.tolist(), whole.tag_error, whole.travel_error))

    def test_travel_matches_moved_mass(self):
        r, z = self.get('read_min_keep_flash')
        w = np.asarray(r['tag_mass'])
        got = (np.asarray(r['timeseries'][-1]['travel']) * w).sum() / w.sum()
        rows = lambda a: (a.sum(axis=(0, 1, 3)) * np.arange(128)).sum() / a.sum()  # far from the seam
        self.assertAlmostEqual(got, rows(z['final']) - rows(z['initial']), places=9)
        self.assertGreater(got, .1)

    def test_block_timing_covers_each_shared_prefix_once(self):
        self.assertEqual({k: len(v) for k, v in self.seconds.items()}, dict(
            dark=8, write_min=11, write_dim=11, recoil=8, sort_min=11, sort_dim=7, delay_min=8, delay_dim=8))
        total = sum(len(v) for k, v in self.seconds.items() if k == 'dark') + \
            2 * sum(len(v) for k, v in self.seconds.items() if k != 'dark')
        self.assertEqual(20 * total, sum(M.job_updates('smoke', *j) for j in M.jobs('smoke') if j[0] == N))


class ScreenScheduleTests(unittest.TestCase):
    def test_one_screen_write_job(self):
        with tempfile.TemporaryDirectory() as d:
            out = Path(d)
            (out / 'records').mkdir(), (out / 'frames').mkdir()
            seconds = run.run_job(Still(), out, 'screen', B, 3108, blob(), 'write_dim', 'pS')
            self.assertEqual(len(seconds), 65)
            self.assertEqual(len(list((out / 'records').iterdir())), 5)
            for arm, end, checked in (('write_dim', 500, {0, 380, 400, 480}), ('read_dim_mix_dark', 200, {0, 180}),
                                      ('read_dim_keep_flash', 200, {0, 180})):
                r, z = load(out, B, 3108, arm, 'pS')
                self.assertEqual(z['steps'].tolist(), list(range(0, end + 1, 100)))
                self.assertEqual([x['t'] for x in r['timeseries']], list(range(0, end + 1, 20)))
                self.assertEqual({g['t'] for g in r['segments'] if g['step_error'] is not None}, checked)
                self.assertFalse({'controls', 'switch_verified', 'native_block_error'} & set(r))
                if arm.endswith('dark'):  # every sample, not just the frames
                    self.assertEqual(z['totals'].shape, (11, 3, 128, 128))


class RefusalTests(unittest.TestCase):
    def trace(self, arm='write_min', first='pN'):
        return run.Trace('smoke', N, 3197, arm, first, C.split_start(blob(), 'scattered', 3197))

    def test_late_wrong_or_nonfinite_light_is_refused(self):
        with self.assertRaisesRegex(ValueError, 'wrong applied'):
            self.trace().advance(Still(late=True), 60, [])

        class Swapped(Still):
            def block(self, a, tags, lamp, gains, steps):
                return super().block(a, tags, lamp, gains[::-1], steps)

        class Broken(Still):
            def block(self, *args):
                states, effective, tags, seen = super().block(*args)
                effective[7] = np.nan
                return states, effective, tags, seen
        for sim in (Swapped(), Broken()):
            with self.assertRaisesRegex(ValueError, 'wrong applied'):
                self.trace().advance(sim, 60, [])

    def test_step_controls_catch_a_wrong_or_insensitive_update(self):
        class Off(Drift):
            """Reports the intended light but moves by something else on one chosen update."""
            def __init__(self, k):
                self.k = k

            def block(self, a, tags, lamp, gains, steps):
                out = super().block(a, tags, lamp, gains, steps)
                out[0][self.k] = np.roll(out[0][self.k], 1, axis=-1)
                return out

        class Insensitive(Drift):
            def displacement(self, a, fields):
                return Drift.displacement(a, fields * 0)

        class LabelBlind(Drift):
            """Sees dark and moved lamps but not which class is lit: the weakest contrast must fail it."""
            def displacement(self, a, fields):
                return Drift.displacement(a, np.stack([fields.mean(axis=0)] * 2))
        for sim, reason in ((Off(0), 'step_error'), (Off(-1), 'switch'), (Insensitive(), 'switch'),
                            (LabelBlind(), 'switch')):
            trace = self.trace()
            trace.advance(sim, trace.end, [])
            with self.assertRaisesRegex(ValueError, reason), tempfile.TemporaryDirectory() as d:
                trace.write(Path(d), True)

    def test_record_errors_name_each_violation(self):
        trace = self.trace('dark', None)
        trace.advance(Still(), trace.end, [])
        good = trace.record()
        self.assertEqual(M.record_errors(good), [])
        for path, value in ((('mass_hi', 0, 0), 1e9), (('tag_mass', 0, 0), 0.), (('tag_error',), 2e-9),
                            (('tag_mass_error',), float('nan')), (('tag_min',), -2e-10), (('min_mass',), -1e-300),
                            (('travel_error',), 2e-9), (('segments', 3, 'input_error'), None),
                            (('segments', 3, 'input_error'), 2e-12), (('segments', 7, 'step_error'), None),
                            (('segments', 0, 'step_error'), 2e-10), (('switch_verified',), False),
                            (('native_block_error',), 2e-10), (('controls',), []),
                            (('controls', 0, 'wrong_error'), 1e-9), (('controls', 1, 'expected_error'), 1e-9)):
            bad = copy.deepcopy(good)
            at = bad
            for k in path[:-1]:
                at = at[k]
            at[path[-1]] = value
            self.assertEqual(len(M.record_errors(bad)), 1, path)

    def test_unfinished_path_is_not_written(self):
        trace = self.trace()
        trace.advance(Still(), 40, [])
        with self.assertRaisesRegex(ValueError, 'unfinished'), tempfile.TemporaryDirectory() as d:
            trace.write(Path(d), True)


class Faulty(Still):
    """Canned healthy values except one nonfinite entry, on the last update or cell of one output."""

    def __init__(self, where, value, fields=None):
        super().__init__()
        self.where, self.value, self.fields, self.replays = where, value, fields, 0

    def spoil(self, where, array):
        if where == self.where:
            array = array.copy()
            array.reshape(-1)[-1] = self.value
        return array

    def block(self, *args):
        states, effective, tags, seen = super().block(*args)
        return states, effective, self.spoil('tags', tags), {k: self.spoil(k, v) for k, v in seen.items()}

    def prior_block(self, *args):
        self.replays += 1
        return self.spoil('prior', super().prior_block(*args))

    def native(self, a, fields):
        self.replays += 1
        hit = self.fields is not None and np.array_equal(fields, self.fields)
        return self.spoil('native' if hit else None, super().native(a, fields))


class NonfiniteTests(unittest.TestCase):
    """min and max drop a NaN or a harmless-looking infinity, so none may reach them."""
    BAD = (np.nan, np.inf, -np.inf)
    SEEN = ('travel', 'whole_travel', 'tag_error', 'tag_mass', 'tag_min', 'mass', 'min_mass')

    def paths(self, mode='smoke'):
        """A fresh write and one healthy up to its last block."""
        first = run.Trace(mode, N, 3107 if mode == 'screen' else 3197, 'write_min', 'pN',
                          C.split_start(blob(), 'scattered', 3197))
        last = copy.deepcopy(first)
        last.advance(Still(), last.end - EVERY, [])
        return first, last

    def refuse(self, base, sim, reason):
        trace = copy.deepcopy(base)
        with self.assertRaisesRegex(ValueError, f'non-finite {reason}'):
            trace.advance(sim, trace.t + EVERY, [])
        return trace

    def test_passive_observations_and_returned_tags(self):
        self.assertEqual(set(self.SEEN), set(Still().block(*self.block_args())[3]))
        for mode in ('smoke', 'screen'):
            for base in self.paths(mode):
                for where in (*self.SEEN, 'tags'):
                    for value in self.BAD:
                        with self.subTest(mode=mode, t=base.t, where=where, value=value), \
                                mock.patch.object(Q.Trace, 'note') as inherited:
                            sim = Faulty(where, value)
                            trace = self.refuse(base, sim, f'passive {where}')
                            inherited.assert_not_called()
                            self.assertEqual((sim.replays, trace.t, len(trace.samples)),
                                             (0, base.t, len(base.samples)))

    @staticmethod
    def block_args():
        a = C.split_start(blob(), 'scattered', 3197)
        return a, K.origin_bands(a), M.field(None), (0., 0.), EVERY

    def test_prior_replay(self):
        for base in self.paths():
            for value in self.BAD:
                with self.subTest(t=base.t, value=value):
                    self.refuse(base, Faulty('prior', value), 'prior block')

    def test_every_native_reference(self):
        for base in self.paths():
            lamp, gains = next(p[2:] for p in base.pieces if p[0] <= base.t < p[1])
            wrong = M.counterfactuals(base.arm, base.first, lamp, gains)
            self.assertGreaterEqual(len(wrong), 4)
            for i, light in enumerate(((lamp, gains), *wrong)):
                for value in self.BAD:
                    with self.subTest(t=base.t, alternative=i, value=value):
                        self.refuse(base, Faulty('native', value, M.class_fields(*light)), 'native reference')

    def test_errors_that_overflow_from_finite_values(self):
        class Far:
            @staticmethod
            def native(a, fields):
                return np.full(2, -1e308)
        with self.subTest('native error'), np.errstate(over='ignore'), \
                self.assertRaisesRegex(ValueError, 'non-finite native error'):
            run.Trace.miss(Far(), None, None, np.full(2, 1e308))

        class Runaway(Still):
            def __init__(self, travel, whole):
                super().__init__()
                self.moved = travel, whole

            def block(self, *args):
                out = super().block(*args)
                for k, v in zip(('travel', 'whole_travel'), self.moved):
                    out[3][k][-2:] = v
                return out
        first, _ = self.paths()
        self.assertGreater(first.tag_mass.min(), 10)
        # Travel and whole travel both overflow; or only their class sums do, on the second block.
        for name, travel, whole, blocks in (('travel', 1e308, 1e308, 1),
                                            ('travel error', np.array([8e307, -8e307, 0.]), 0., 2)):
            with self.subTest(name), np.errstate(over='ignore', invalid='ignore'):
                base, sim = copy.deepcopy(first), Runaway(travel, whole)
                base.advance(sim, (blocks - 1) * EVERY, [])
                self.refuse(base, sim, name)

    def test_healthy_and_finite_bad_values_are_untouched(self):
        class Unguarded(run.Trace):
            note = Q.Trace.note

            @staticmethod
            def miss(sim, before, fields, after):
                return float(np.abs(sim.native(before, fields) - after).max())
        for arm in ('write_min', 'read_min_keep_flash'):
            got = []
            for kind in (run.Trace, Unguarded):
                trace = kind('smoke', N, 3197, arm, 'pN', C.split_start(blob(), 'scattered', 3197))
                trace.advance(Drift(), trace.end, [])
                got.append((trace.record(), [C.H.array_digest(x) for x in (trace.a, trace.tags, *trace.frames)]))
            self.assertEqual(got[0], got[1])
            self.assertEqual(M.record_errors(got[0][0]), [])
        _, last = self.paths()
        last.advance(Faulty('tag_error', 1.), last.end, [])  # finite: recorded, then refused as before
        self.assertEqual((last.tag_error, M.record_errors(last.record())), (1., ['tag_error=1.0']))


class ProductionShapeTests(unittest.TestCase):
    def test_recorder_accepts_the_traced_production_shapes(self):
        """Abstract tracing of the pinned programs with a uniform field; no update is executed."""
        jax, jnp, nf = run.R.worker_engine()
        S, n, f8 = jax.ShapeDtypeStruct, C.SIZE, jnp.float64
        d = C.read_json(C.ROOT / C.GENOMES[N])
        cfg = nf.Config(**d['config'])
        p = {k: S(np.shape(v), f8) for k, v in d['params'].items()}
        bank = (S((cfg.n_kernels, n, n // 2 + 1), jnp.complex128), S((cfg.n_kernels,), jnp.int32))
        trace = run.Trace('smoke', N, 3197, 'read_min_keep_flash', 'pN', C.split_start(blob(), 'scattered', 3197))
        g, shape = S((cfg.genome_dim, n, n), f8), lambda v: S(v.shape, v.dtype)
        physical, passive, native = Q.programs(cfg)
        lamp, gains = M.field('uniform'), np.asarray((1., 0.))
        out = jax.eval_shape(lambda *a: physical(*a, steps=EVERY), shape(trace.a), shape(lamp), shape(gains), g, p, bank)
        new, seen = jax.eval_shape(passive, shape(trace.a), shape(trace.tags), out[0], *out[2:], g)
        ref = jax.eval_shape(native, shape(trace.a), shape(M.class_fields('uniform', (1., 0.))), g, p, bank)
        self.assertEqual((ref.shape, ref.dtype), (trace.a.shape, f8))
        fake = Still().block(trace.a, trace.tags, lamp, (1., 0.), EVERY)
        describe = lambda v: (v.shape, v.dtype)
        self.assertEqual([describe(v) for v in fake[:3]], [describe(v) for v in (*out[:2], new)])
        self.assertEqual({k: describe(v) for k, v in fake[3].items()}, {k: describe(v) for k, v in seen.items()})


class ArchiveTests(unittest.TestCase):
    def test_full_fixture_and_receipt_refusals(self):
        with tempfile.TemporaryDirectory() as d, absent_peers():
            out = Path(d) / 'smoke'
            make_fixture(out)
            self.assertEqual(C.read_json(out / 'manifest.json'), M.manifest('smoke'))
            self.assertEqual(C.read_json(out / 'complete.json'), dict(records=75, payload_sha256=C.payload_digest(out)))
            self.assertEqual(len(list((out / 'records').iterdir())), 75)
            for row in M.roster('smoke'):
                r, _ = load(out, *row)
                self.assertTrue(r['synthetic_fixture'] and r['switch_verified'])
                self.assertEqual((r['species'], r['seed'], r['arm'], r['first']), row)
                self.assertEqual(M.record_errors(r), [])
                self.assertEqual({s['state_sha256'] for s in r['segments']}, {r['initial_sha256']})
            with np.load(out / 'starts' / f'{N}__3197.npz') as z:
                self.assertEqual((z.files, z['a'].dtype, z['a'].shape), (['a'], np.float64, (3, 128, 128)))
            with self.assertRaisesRegex(ValueError, 'fresh'):
                M.prepare(out, 'smoke')
            (out / 'complete.json').unlink()
            (out / 'stray').mkdir()
            with self.assertRaisesRegex(ValueError, 'tree'):
                M.finish(out, 'smoke')
            (out / 'stray').rmdir()
            path = out / 'records' / f'{r["id"]}.json'
            path.rename(Path(d) / 'moved')
            with self.assertRaisesRegex(ValueError, 'tree'):
                M.finish(out, 'smoke')
            path.symlink_to(Path(d) / 'moved')
            with self.assertRaisesRegex(ValueError, 'tree'):
                M.finish(out, 'smoke')
            path.unlink()
            (Path(d) / 'moved').rename(path)
            with mock.patch.object(M, 'RAW_LIMIT', 10_000), self.assertRaisesRegex(ValueError, 'size'):
                M.finish(out, 'smoke')
            self.assertFalse((out / 'complete.json').exists())
            M.finish(out, 'smoke')


class CommandTests(unittest.TestCase):
    def test_calibration_line(self):
        with contextlib.redirect_stdout(io.StringIO()) as text:
            run.calibration([(9., [5., .8, .8]), (9., [7., .8, .8, .8])], 6, 100.)
        got = text.getvalue()
        self.assertRegex(got, r'\Astage=calibration ms_per_update=40\.00 p90_ms=40\.00 slowest_first_block_seconds=7\.0 '
                              r'screen_updates=258160 workers=6 projected_screen_seconds=1742 smoke_seconds=100\n\Z')
        with contextlib.redirect_stdout(io.StringIO()) as old:
            Q.calibration([(9., [5., .8, .8]), (9., [7., .8, .8, .8])], 6, 100.)
        shape = lambda s: re.sub(r'\d+', '#', s)
        self.assertEqual(shape(got), shape(old.getvalue()))

    def test_limits_and_absence_of_a_synthetic_option(self):
        self.assertEqual(run.LIMIT_SECONDS, dict(smoke=1140, screen=9600))
        for extra in (['--synthetic'], ['--allow-synthetic'], ['--workers', '7'], ['--workers', '0'],
                      ['--limit-seconds', '9601'], ['--limit-seconds', '0'], ['--limit-seconds', 'nan']):
            with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as e:
                run.main(['--mode', 'screen', '--out', '/nonexistent/x', *extra])
            self.assertEqual(e.exception.code, 2)
        self.assertFalse(Q.Simulator.synthetic)

    def drive(self, mode, fail=(), hang=()):
        """main() with an in-process pool and stub jobs; checks order, progress and exit status."""
        calls = []

        class Pool:
            _processes = {}

            def __init__(self, **kw):
                calls.append(kw)

            def submit(self, fn, *args):
                f = Future()
                calls.append((fn, args))
                if fn in fail:
                    f.set_exception(RuntimeError('boom'))
                elif fn not in hang:
                    f.set_result(1. if fn is run.settle else (1., [2., .5, .5]))
                return f

            def shutdown(self, **kw):
                pass
        with without_jax(), mock.patch.object(run, 'ProcessPoolExecutor', Pool), \
                mock.patch.object(run.os, 'sched_getaffinity', lambda _: set(range(6))), \
                mock.patch.object(M, 'prepare'), mock.patch.object(M, 'finish', return_value=5) as finish, \
                contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(io.StringIO()):
            code = run.main(['--mode', mode, '--out', '/nonexistent/x', '--workers', '6',
                             *(['--limit-seconds', '1'] if hang else [])])
        return code, calls, out.getvalue(), finish.called

    def test_main_runs_the_roster_once(self):
        for mode, starts, jobs in (('smoke', 3, 33), ('screen', 16, 144)):
            code, calls, text, finished = self.drive(mode)
            self.assertEqual((code, finished), (0, True))
            self.assertEqual((calls[0]['max_workers'], calls[0]['mp_context'].get_start_method()), (6, 'spawn'))
            self.assertEqual([c[1][:2] for c in calls[1:starts + 1]], M.starts(mode))
            got = [(*c[1][:2], *c[1][4:]) for c in calls[starts + 1:]]
            self.assertEqual((len(got), got), (jobs, M.jobs(mode)))
            self.assertEqual(text.count('stage=calibration'), mode == 'smoke')
            self.assertEqual(text.count('stage=path'), jobs)
            self.assertNotIn('/nonexistent', text)
            sizes = [M.job_updates(mode, *j) for j in got]
            self.assertEqual(sizes, sorted(sizes, reverse=True))

    def test_failed_job_gives_no_receipt_or_calibration(self):
        for bad in (run.settle, run.path_job):
            code, _, text, finished = self.drive('smoke', {bad})
            self.assertEqual((code, finished, 'stage=calibration' in text), (1, False, False))
        code, _, text, finished = self.drive('smoke', hang={run.path_job})
        self.assertEqual((code, finished, 'stage=calibration' in text), (124, False, False))

    def test_real_spawn_pool_writes_a_complete_archive_from_fake_jobs(self):
        """Real main, pickling, pinned spawn worker, progress and receipt; stand-in settle and simulator."""
        with tempfile.TemporaryDirectory() as d, absent_peers(), without_jax(), \
                mock.patch.object(run, 'settle', fake_settle), mock.patch.object(run, 'path_job', fake_path_job), \
                contextlib.redirect_stdout(io.StringIO()) as text:
            out = Path(d) / 'smoke'
            self.assertEqual(run.main(['--mode', 'smoke', '--out', str(out), '--workers', '6']), 0)
            self.assertNotIn('jax', sys.modules)
            self.assertEqual(C.read_json(out / 'complete.json'), dict(records=75, payload_sha256=C.payload_digest(out)))
            self.assertTrue(load(out, N, 3197, 'read_dim_mix_dark', 'pS')[0]['synthetic_fixture'])
        lines = text.getvalue().splitlines()
        self.assertEqual([sum(x.startswith('stage=' + k) for x in lines) for k in
                          ('begin', 'settle', 'path', 'calibration', 'complete')], [1, 3, 33, 1, 1])


if __name__ == '__main__':
    ap = argparse.ArgumentParser(add_help=False)
    ap.add_argument('--fixture', type=Path)
    args, rest = ap.parse_known_args()
    if args.fixture:
        print(f'synthetic fixture bytes={make_fixture(args.fixture)}')
    else:
        unittest.main(argv=[os.path.basename(__file__), *rest])
