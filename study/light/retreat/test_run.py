"""Synthetic checks only: no study start is evolved here.

    python -m unittest study.light.retreat.test_run
    python -m study.light.retreat.test_run --fixture DIR [--fixture-mode smoke|screen]

The second form writes a complete archive through the production recorder from a
motionless synthetic body, for scorer integration. Its records carry
`synthetic_fixture: true`; run.py cannot produce that field.
"""
from study.light.retreat import run  # noqa: I001  (pins threads before JAX)

import argparse
import copy
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

from study.light.intact import common as C
from study.light.retreat import common as K

EVERY = 20


def blob():
    a = np.zeros((3, C.SIZE, C.SIZE))
    y, x = np.mgrid[:C.SIZE, :C.SIZE]
    body = np.clip(1 - ((y - 64) ** 2 + (x - 64) ** 2) / 15 ** 2, 0, None)
    a[:] = body * np.array([.5, .8, 1.1])[:, None, None]
    return a


class Still:
    """Motionless stand-in for Simulator; inputs still take the real route."""
    synthetic = True

    def __init__(self, late=False):
        self.late = late

    def block(self, a, tags, lamp, gains, steps):
        fields = C.effective_inputs(np, a, lamp, *gains, False)
        effective = np.repeat(fields[None], steps, axis=0)
        if self.late:
            effective[0] = 0
        zero = np.zeros((steps, 2, 3))
        mass = np.broadcast_to(C.channel_mass(a), (steps, 2, 3))
        tag_mass = np.broadcast_to(tags.sum(axis=(-3, -2, -1)), (steps, 2, 3))
        error = np.full(steps, np.abs(tags.sum(axis=1) - a).max())
        return np.repeat(a[None], steps, axis=0), effective, tags, dict(
            travel=zero, whole_travel=zero[..., 0], tag_error=error, tag_mass=tag_mass,
            tag_min=np.full(steps, tags.min()), mass=mass, min_mass=np.full(steps, a.min()))

    def native(self, a, fields):
        return a

    def prior_block(self, a, lamp, gains, steps):
        return a

    def switch(self, arm, first, half, tail, after):
        # A toy responsive step supplies the contrast a motionless body cannot.
        respond = lambda a, f: a * (1 + .01 * f[:, None])
        e0, e1, w0, w1 = run.switch_fields(arm, first, half)
        at = respond(tail[0], e0)
        return run.switch_evidence(respond, tail[0], at, respond(at, e1), e0, e1, w0, w1)


def write_fixture(out, mode='smoke'):
    K.prepare(out, mode)
    for species, seed in K.starts(mode):
        a = blob()
        run.R.save_start(out, K.start_key(species, seed), a)
        for arm, first in run.groups():
            run.run_group(Still(), out, mode, species, seed, a, arm, first)
    return K.finish(out, mode)


def small_world(size=32):
    """A tiny random engine configuration that is not any archived organism."""
    jax, jnp, nf = run.R.worker_engine()
    cfg = nf.Config(size=size, n_kernels=4, hidden=6, r_max=9., advect_genome=False)
    rng = np.random.default_rng(5)
    env = (jnp.zeros((cfg.genome_dim, size, size)), nf.params_to_jax(nf.sample_params(rng, cfg)),
           nf.build_bank(nf.KernelSpec.sample(rng, cfg), cfg))
    y, x = np.mgrid[:size, :size] - size // 2
    body = np.clip(1 - (y ** 2 + x ** 2) / 36, 0, None) * rng.uniform(.5, 1.5, (3, size, size))
    a = np.stack((.4 * body, .6 * body))
    lamp = np.exp(-(y + 8.) ** 2 / 50) * np.ones((size, size))
    return cfg, env, a, lamp


class ScheduleTests(unittest.TestCase):
    def test_roster(self):
        self.assertEqual(len(K.paths()), 9)
        self.assertEqual((len(K.roster('screen')), len(K.roster('smoke'))), (108, 27))
        self.assertFalse(set(K.MODES['smoke']['seeds']) & set(K.MODES['screen']['seeds']))
        done = [p for p in run.groups()] + [('reverse', p) for p in K.LAMPS]
        self.assertCountEqual(done, K.paths())

    def test_applied_fields_at_both_sides_of_the_switch(self):
        lamps = C.lamps()
        for arm, gains in dict(full=(1, 1), dim=(.4, .4), immutable=(1, 0), reverse=(1, 1)).items():
            for first, other in (('pN', 'pS'), ('pS', 'pN')):
                want = np.stack([g * lamps[first] for g in gains])
                for t in (0, 999):
                    np.testing.assert_array_equal(K.expected_inputs(arm, first, t, 1000), want)
                after = np.stack([lamps[other]] * 2) if arm == 'reverse' else want * 0
                for t in (1000, 1999):
                    np.testing.assert_array_equal(K.expected_inputs(arm, first, t, 1000), after)
        self.assertFalse(K.expected_inputs('dark', None, 0, 1000).any())
        for bad in (('dark', 'pN', 0), ('full', None, 0), ('full', 'pW', 0), ('full', 'pN', 2000)):
            with self.assertRaises(ValueError):
                K.applied(*bad, 1000)

    def test_wrong_switch_is_detected(self):
        step = lambda a, f: a + f[:, None]
        a = C.split_start(blob(), 'scattered', 3198)
        for arm, first in K.paths():
            fields = run.switch_fields(arm, first, 40)
            at = step(a, fields[0])
            self.assertTrue(run.switch_evidence(step, a, at, step(at, fields[1]), *fields)[0])
            if arm != 'dark':
                self.assertFalse(run.switch_evidence(step, a, at, step(at, fields[0]), *fields)[0])
                early = step(a, fields[1])
                self.assertFalse(run.switch_evidence(step, a, early, step(early, fields[1]), *fields)[0])
            blind = lambda x, f: x
            self.assertFalse(run.switch_evidence(blind, a, a, a, *fields)[0])

    def test_late_lamp_inside_a_block_is_refused(self):
        trace = run.Trace(K.SPECIES[0], 3198, 'smoke', blob())
        with self.assertRaisesRegex(ValueError, 'wrong applied lamp'):
            trace.advance(Still(late=True), 'full', 'pN', 40)


class MaterialTests(unittest.TestCase):
    def test_thirds_partition_and_seam(self):
        for shift in (0, 60, -41):
            a = C.split_start(np.roll(blob(), shift, axis=1), 'scattered', 3198)
            tags = K.origin_bands(a)
            self.assertLessEqual(np.abs(tags.sum(axis=1) - a).max(), 1e-15)
            self.assertGreaterEqual(tags.min(), 0)
            np.testing.assert_allclose(tags.sum(axis=(0, 2, 3, 4)), a.sum() / 3, rtol=1e-12)
            whole = a.sum(axis=(0, 1))
            center, start = K.cut_row(whole)
            q = K.quantiles(whole, start)
            self.assertAlmostEqual(q[1], center, places=6)
            self.assertAlmostEqual(q[2] - q[1], q[1] - q[0], places=6)
            np.testing.assert_allclose(K.quantiles(np.roll(whole, 7, axis=0), start), np.add(q, 7))
            rows = np.arange(start, start + C.SIZE) % C.SIZE
            means = (tags.sum(axis=(0, 2, 4))[:, rows] * np.arange(C.SIZE)).sum(axis=1)
            self.assertTrue(np.all(np.diff(means) > 0))  # north, middle, south


class TransportTests(unittest.TestCase):
    """Small random 32-cell worlds; genuine compiled production programs."""

    @classmethod
    def setUpClass(cls):
        cls.cfg, cls.env, cls.a, cls.lamp = small_world()
        cls.sim = run.Simulator(cls.cfg, *cls.env)
        rows = np.zeros((3, 32))
        rows[0, :14] = rows[1, 14:18] = rows[2, 18:] = 1
        rows[:2, 14] = .3, .7
        cls.tags = cls.a[:, None] * rows[None, :, None, :, None]
        cls.got = cls.sim.block(cls.a, cls.tags, cls.lamp, (1., 0.), EVERY)

    def test_physics_matches_prior_scan_and_engine_step(self):
        states, effective, _, _ = self.got
        prior = self.sim.prior_block(self.a, self.lamp, (1., 0.), EVERY)
        self.assertLessEqual(np.abs(states[-1] - prior).max(), 1e-12)
        want = np.stack((self.lamp, self.lamp * 0))
        np.testing.assert_array_equal(effective, np.repeat(want[None], EVERY, axis=0))
        self.assertLessEqual(np.abs(self.sim.native(self.a, want) - states[0]).max(), 1e-12)
        self.assertGreater(np.abs(self.sim.native(self.a, want[::-1]) - states[0]).max(), 1e-6)

    def test_tags_cannot_reach_physics(self):
        states, _, tags, _ = self.got
        other = self.sim.block(self.a, self.tags[:, ::-1] * 7, self.lamp, (1., 0.), EVERY)
        np.testing.assert_array_equal(other[0], states)
        np.testing.assert_allclose(other[2], tags[:, ::-1] * 7, atol=1e-12)

    def test_exact_transport_and_travel(self):
        states, _, tags, seen = self.got
        self.assertLessEqual(seen['tag_error'].max(), 1e-13)
        self.assertGreaterEqual(seen['tag_min'].min(), 0)
        start = self.tags.sum(axis=(-3, -2, -1))
        np.testing.assert_allclose(seen['tag_mass'], np.broadcast_to(start, (EVERY, 2, 3)), rtol=1e-12)
        np.testing.assert_allclose(seen['travel'].sum(axis=-1), seen['whole_travel'], atol=1e-11)
        # Away from the seam the first moment change equals the recorded travel.
        self.assertLess(states[0][..., :2, :].max() + states[0][..., -2:, :].max(), 1e-12)
        y = np.arange(32)
        change = ((states[0] - self.a).sum(axis=(1, 3)) * y).sum(axis=1)
        np.testing.assert_allclose(seen['whole_travel'][0], change, atol=1e-10)
        self.assertGreater(np.abs(seen['whole_travel']).max(), 1e-3)

    def test_passive_matches_engine_transport_bit_for_bit(self):
        """Tags and diagnostics against a reference built only on the engine's `reintegrate`."""
        jax, jnp, nf = run.R.worker_engine()
        g, p, bank = self.env
        lamp, gains = jnp.asarray(self.lamp), jnp.asarray((1., 0.))
        states, _, dys, dxs = self.sim.physical(self.a, lamp, gains, g, p, bank, EVERY)
        # Unrelated random tags and large displacements of both signs also cross the seam.
        rng = np.random.default_rng(11)
        wild = rng.uniform(-.849, .849, (2, EVERY, 2, 3, 32, 32))
        cases = ((self.tags, dys, dxs),
                 (rng.uniform(0., 1., self.tags.shape), jnp.asarray(wild[0]), jnp.asarray(wild[1])))
        move = jax.jit(lambda t, dy, dx: nf.reintegrate(t, g, dy, dx, self.cfg)[0])
        for start, dy, dx in cases:
            got, seen = self.sim.passive(self.a, start, states, dy, dx, g)
            tags, a = jnp.asarray(start), jnp.asarray(self.a)
            for k in range(EVERY):
                travel = (tags * dy[k][:, None]).sum(axis=(-3, -2, -1))
                whole = (a * dy[k]).sum(axis=(-3, -2, -1))
                tags, a = jnp.stack([move(tags[i], dy[k, i], dx[k, i]) for i in (0, 1)]), states[k]
                want = dict(travel=travel, whole_travel=whole, tag_error=jnp.abs(tags.sum(axis=1) - a).max(),
                            tag_mass=tags.sum(axis=(-3, -2, -1)), tag_min=tags.min(),
                            mass=a.sum(axis=(-2, -1)), min_mass=a.min())
                self.assertEqual(set(seen), set(want))
                for name, value in want.items():
                    np.testing.assert_allclose(seen[name][k], value, rtol=0, atol=1e-12, err_msg=name)
            np.testing.assert_array_equal(np.asarray(got), np.asarray(tags))

    def test_no_recompile_for_switch_or_arm(self):
        size = self.sim.physical._cache_size()
        for lamp, gains in ((self.lamp * 0, (0., 0.)), (self.lamp[::-1].copy(), (1., 1.))):
            self.sim.block(self.a, self.tags, lamp, gains, EVERY)
        self.assertEqual(self.sim.physical._cache_size(), size)


class ShapeTests(unittest.TestCase):
    def test_production_segment_shapes_fit_recording(self):
        """Abstract trace of one full-size 20-update block; nothing is executed."""
        jax, jnp, nf = run.R.worker_engine()
        S = jax.ShapeDtypeStruct
        n, f8 = C.SIZE, jnp.float64
        d = C.read_json(C.ROOT / C.GENOMES[K.SPECIES[0]])
        cfg = nf.Config(**d['config'])
        p = {k: S(np.shape(v), f8) for k, v in d['params'].items()}
        bank = (S((cfg.n_kernels, n, n // 2 + 1), jnp.complex128), S((cfg.n_kernels,), jnp.int32))
        a, tags, g = S((2, 3, n, n), f8), S((2, 3, 3, n, n), f8), S((cfg.genome_dim, n, n), f8)
        physical, passive, native = run.programs(cfg)
        states, effective, dys, dxs = jax.eval_shape(
            partial_steps(physical), a, S((n, n), f8), S((2,), f8), g, p, bank)
        self.assertEqual(states.shape, (EVERY, 2, 3, n, n))
        self.assertEqual(effective.shape, (EVERY, 2, n, n))
        self.assertEqual(dys.shape, dxs.shape)
        self.assertEqual(dys.shape, states.shape)
        new, seen = jax.eval_shape(passive, a, tags, states, dys, dxs, g)
        self.assertEqual((new.shape, new.dtype), (tags.shape, f8))
        ref = jax.eval_shape(native, a, S((2, n, n), f8), g, p, bank)
        self.assertEqual((ref.shape, ref.dtype), (a.shape, f8))
        # The recorder's stand-in must have exactly the traced shapes and types.
        trace = run.Trace(K.SPECIES[0], 3198, 'smoke', blob())
        fake = Still().block(trace.a, trace.tags, np.zeros((n, n)), (0., 0.), EVERY)
        for got, want in zip(fake[:3], (states, effective, new), strict=True):
            self.assertEqual((got.shape, got.dtype), (want.shape, want.dtype))
        self.assertEqual({k: (v.shape, v.dtype) for k, v in fake[3].items()},
                         {k: (v.shape, v.dtype) for k, v in seen.items()})
        trace.advance(Still(), 'dark', None, EVERY)
        self.assertEqual(len(trace.samples), 2)


def partial_steps(physical):
    return lambda *args: physical(*args, steps=EVERY)


class HostTests(unittest.TestCase):
    def test_pinned_hosts_load_without_running(self):
        for species in K.SPECIES:
            sim = run.simulator(species)
            self.assertEqual((sim.cfg.size, sim.cfg.channels, sim.cfg.advect_genome), (128, 3, False))
        for path, digest in K.PINNED.items():
            self.assertEqual(C.H.sha256_file(K.ROOT / path), digest)


class ArchiveTests(unittest.TestCase):
    def test_smoke_fixture_prefixes_digests_and_refusals(self):
        real = C.H.sha256_file

        def digest(path):  # score.py and PROTOCOL.md live in another worktree until integration
            return real(path) if path.exists() else '0' * 64

        with tempfile.TemporaryDirectory() as d, mock.patch.object(C.H, 'sha256_file', digest):
            out = Path(d) / 'smoke'
            write_fixture(out)
            self.assertEqual(C.read_json(out / 'manifest.json'), K.manifest('smoke'))
            self.assertEqual(C.read_json(out / 'complete.json'),
                             dict(records=27, payload_sha256=C.payload_digest(out)))
            for species, seed in K.starts('smoke'):
                get = lambda arm, first: C.read_json(
                    out / 'records' / f'{K.record_id(species, seed, arm, first)}.json')
                for arm, first in K.paths():
                    r = get(arm, first)
                    self.assertEqual(K.record_errors(r), [])
                    self.assertTrue(r['switch_verified'] and r['synthetic_fixture'])
                    keys = ('t', 'lamp', 'effective_sha256')
                    self.assertEqual([{k: s[k] for k in keys} for s in r['segments']],
                                     K.expected_segments('smoke', arm, first))
                    self.assertEqual([s['t'] for s in r['timeseries']], [0, 20, 40, 60, 80])
                    with np.load(out / 'frames' / f'{r["id"]}.npz') as z:
                        self.assertEqual((z['grids'].shape, z['grids'].dtype), ((5, 2, 128, 128), np.uint8))
                        self.assertEqual(z['steps'].tolist(), [0, 20, 40, 60, 80])
                for first in K.LAMPS:
                    a, b = get('full', first), get('reverse', first)
                    self.assertEqual(a['segments'][:2], b['segments'][:2])
                    self.assertEqual(a['timeseries'][:3], b['timeseries'][:3])
                    self.assertNotEqual(a['segments'][2]['effective_sha256'],
                                        b['segments'][2]['effective_sha256'])
            bad = copy.deepcopy(r)
            bad['tag_error'] = float('nan')
            bad['segments'][0]['step_error'] = None
            self.assertEqual(len(K.record_errors(bad)), 2)
            with self.assertRaisesRegex(ValueError, 'fresh'):
                K.prepare(out, 'smoke')
            (out / 'records' / f'{r["id"]}.json').unlink()
            with self.assertRaisesRegex(ValueError, 'incomplete'):
                K.finish(out, 'smoke')

    def test_branch_does_not_alias_parent(self):
        t = run.Trace(K.SPECIES[0], 3198, 'smoke', blob())
        t.advance(Still(), 'full', 'pN', 40)
        b = copy.deepcopy(t)
        t.advance(Still(), 'full', 'pN', 80)
        self.assertEqual((b.t, len(b.samples), len(b.segments)), (40, 3, 2))


if __name__ == '__main__':
    ap = argparse.ArgumentParser(add_help=False)
    ap.add_argument('--fixture', type=Path)
    ap.add_argument('--fixture-mode', choices=tuple(K.MODES), default='smoke')
    args, rest = ap.parse_known_args()
    if args.fixture:
        print(f'synthetic fixture bytes={write_fixture(args.fixture.resolve(), args.fixture_mode)}')
    else:
        unittest.main(argv=[os.path.basename(__file__), *rest])
