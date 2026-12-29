"""Small offline fixtures; no JAX, no actual study starts."""
import copy
import tempfile
import unittest
from pathlib import Path

import numpy as np

from study.light.intact import common as C, run, score


def blob():
    a = np.zeros((3, C.SIZE, C.SIZE))
    a[:, 59:69, 59:69] = np.arange(1, 4)[:, None, None] / 3
    return a


class ScreenTests(unittest.TestCase):
    def test_fixed_roster_and_tie_break(self):
        rows = C.screen_roster('screen')
        self.assertEqual(len(rows), 62)
        verdicts = {C.key(s, seed): True for s, seed in reversed(rows)}
        verdicts[C.key(*rows[0])] = False
        self.assertEqual(C.select_hosts('screen', verdicts), list(C.SPECIES[1:4]))
        self.assertEqual(C.select_hosts('screen', dict.fromkeys(verdicts, False)), [])

    def test_periodic_four_neighbors_and_circular_conditioning(self):
        a = np.zeros((3, C.SIZE, C.SIZE))
        a[:, :3, 10:14] = a[:, -3:, 10:14] = 1
        self.assertEqual(C.body_failures(C.sample(a, 0), False), [])
        # Equal separated lobes make the x circular moment ill-conditioned.
        a += np.roll(a, C.SIZE // 2, axis=-1)
        bad = C.body_failures(C.sample(a, 0), False)
        self.assertIn('whole_moment', bad)
        self.assertIn('component_count', bad)
        a[:] = 0
        a[:, 1:5, 1:5] = a[:, 5:9, 5:9] = 1
        self.assertIn('component_count', C.body_failures(C.sample(a, 0), False))

    def test_exact_mass_dose_and_layout(self):
        a = blob()
        for layout in C.LAYOUTS:
            x = C.split_start(a, layout, 123)
            np.testing.assert_array_equal(x.sum(axis=0), a)
            self.assertAlmostEqual(x[0].sum() / a.sum(), .4)
            np.testing.assert_array_equal(x, C.split_start(a, layout, 123))
        self.assertFalse(np.array_equal(C.split_start(a, 'edge', 123),
                                        C.split_start(a, 'scattered', 123)))


class OpticalTests(unittest.TestCase):
    def test_routing_and_nonconverting_transport(self):
        class Engine:
            @staticmethod
            def perceive(a, khat, src):
                return a * 2

            @staticmethod
            def sensorimotor(u, a, g, light, p, cfg):
                np.testing.assert_array_equal(u, a * 2)
                np.testing.assert_array_equal(a, state.sum(axis=0))
                return light, None, None

            @staticmethod
            def flow_field(e, gain, theta, a, cfg, g):
                return e, e

            @staticmethod
            def reintegrate(a, g, dy, dx, cfg):
                return np.roll(a, 1, axis=-1) if dy.any() else a, g

        a = blob()
        state = C.split_start(a, 'scattered', 123)
        env = (None, {}, (None, None), None)
        lamp = np.ones(a.shape[1:])
        for trial, expected in [('immutable', [lamp, lamp * 0]),
                                ('full', [lamp, lamp]),
                                ('dim', [lamp * .4, lamp * .4]),
                                ('dark', [lamp * 0, lamp * 0])]:
            spec = C.case('scattered', trial, None if trial == 'dark' else 'pN')
            lamps = C.effective_inputs(np, state, lamp, *C.route(spec))
            np.testing.assert_array_equal(lamps, expected)
            result = run.advance_split(Engine, np, state, lamp, *C.route(spec), *env)[0]
            np.testing.assert_allclose(result.sum(axis=(2, 3)), state.sum(axis=(2, 3)))
            if trial == 'immutable':
                np.testing.assert_array_equal(result[1], state[1])
                np.testing.assert_array_equal(result[0], np.roll(state[0], 1, axis=-1))
        mixed = np.stack((a * .4, a * .6))
        spec = C.case('scattered', 'fractional', 'pN')
        lamps = C.effective_inputs(np, mixed, lamp, *C.route(spec))
        np.testing.assert_allclose(lamps[:, 62, 62], [.4, .4])

    def test_rejects_bad_closure_geometry(self):
        s0 = C.sample(blob(), 0)
        s1 = C.sample(np.roll(blob(), -5, axis=-2), 20)
        n = score.track([s0, s1], [25.6, 64.0], 'whole')
        s = score.track([s0, s1], [102.4, 64.0], 'whole')
        self.assertGreater(n['closure'], .05)
        self.assertLess(s['closure'], -.05)
        self.assertIsNone(score.track([s0, s1], [0.0, 64.0], 'whole')['closure'])
        antipode = C.sample(blob() + np.roll(blob(), 64, axis=-1), 20)
        self.assertIsNone(score.track([s0, antipode], [25.6, 64.0], 'whole')['closure'])

    def test_matched_directional_gain_and_fragmentation(self):
        a = C.split_start(blob(), 'scattered', 123)
        initial = C.sample(a, 0)
        dark = dict(timeseries=[initial, C.sample(a, 20)])
        moved = C.sample(np.roll(a, -5, axis=-2), 20)
        trial = dict(lamp='pN', timeseries=[initial, moved])
        self.assertTrue(score.comparison(trial, dark)['intact_signal'])
        self.assertFalse(score.comparison(dict(trial, lamp='pS'), dark)['intact_signal'])
        split = copy.deepcopy(trial)
        split['timeseries'][1]['components'].append([12, .5, .25])
        self.assertFalse(score.comparison(split, dark)['intact_signal'])
        self.assertFalse(score.comparison(trial, trial)['intact_signal'])


class ArchiveTests(unittest.TestCase):
    def fixture(self, path, mode='smoke', admit=False):
        """Real archive writer and verifier; numerical trajectories are synthetic."""
        base = blob()
        fake = base + np.roll(base, 64, axis=-1) if mode == 'screen' else base
        C.prepare(path, mode)
        for sp, seed in C.screen_roster(mode):
            x = base if admit and sp == C.SPECIES[0] else fake
            start = C.key(sp, seed)
            run.record(path, start, dict(species=sp, seed=seed, stage='screen'), mode,
                       x, lambda s: (s, C.channel_mass(s), C.channel_mass(s), s.min()))
            if mode == 'smoke' or admit and sp == C.SPECIES[0]:
                run.save_start(path, start, x)
                for spec in C.assay_roster():
                    split = C.split_start(x, spec['layout'], seed)
                    checks = dict.fromkeys(C.identity_keys(spec), 0.0)
                    if spec['arm'] == 'immutable':
                        checks['optical_velocity_delta'] = .01
                    run.record(path, C.assay_key(start, spec),
                               dict(species=sp, seed=seed, stage='assay', **spec), mode,
                               split, lambda s: (s, C.channel_mass(s), C.channel_mass(s), s.min()),
                               identity=lambda s: checks)
        C.finish(path, mode, [C.SPECIES[0]] if admit else [])

    def test_smoke_archive_checks_integrity_not_behavior(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d)
            self.fixture(path)
            result = score.verify(path)
            self.assertEqual(result['status'], 'smoke_plumbing_pass')
            self.assertEqual(result['assays_expected'], 26)
            self.assertEqual(result['scientific_status'], 'not_tested_smoke')
            out = path / 'derived'
            self.assertEqual(score.main(['--input', str(path), '--out', str(out)]), 0)
            self.assertTrue((out / 'score.json').exists())

    def test_no_candidate_is_valid_not_tested(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d)
            self.fixture(path, 'screen')
            result = score.verify(path)
            self.assertEqual(result['scientific_status'], 'not_tested_no_qualified_host')
            self.assertEqual(result['assays_expected'], 0)
            self.assertEqual(len(result['screen']), 62)
            receipt = C.read_json(path / 'complete.json')
            receipt['selected'] = [C.SPECIES[0]]
            C.write_json(path / 'complete.json', receipt)
            with self.assertRaisesRegex(ValueError, 'unlit recount'):
                score.verify(path)

    def test_passed_host_with_failed_behavior_is_not_no_host(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d)
            self.fixture(path, 'screen', admit=True)
            result = score.verify(path)
            self.assertEqual(result['scientific_status'], 'tested_no_consistent_intact_signal')
            self.assertEqual(result['assays_expected'], 52)

    def test_missing_extra_and_corrupt_records_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d)
            self.fixture(path)
            first = sorted((path / 'records').glob('*.json'))[0]
            orig = first.read_bytes()
            first.unlink()
            with self.assertRaises(ValueError):
                score.verify(path)
            first.write_bytes(orig)
            extra = first.with_name('unexpected.json')
            extra.write_bytes(orig)
            with self.assertRaises(ValueError):
                score.verify(path)
            extra.unlink()
            data = C.read_json(first)
            data['timeseries'][0]['t'] = 1
            C.write_json(first, data)
            with self.assertRaises(ValueError):
                score.verify(path)
            first.write_bytes(orig)
            assay = next((path / 'records').glob('*__dim__pW.json'))
            assay.unlink()
            with self.assertRaisesRegex(ValueError, 'missing'):
                score.verify(path)

    def test_corrupt_frame_mass_and_identity_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d)
            self.fixture(path)
            rec = next((path / 'records').glob('*immutable*pN.json'))
            raw = C.read_json(rec)
            for mutate in (lambda x: x['mass_hi'][0].__setitem__(0, 100000),
                           lambda x: x['identity'][0].__setitem__('blind_dark_next', 1e-4),
                           lambda x: x['identity'][0].__setitem__('optical_velocity_delta', 0.),
                           lambda x: x.__setitem__('frame_sha256', '0' * 64),
                           lambda x: x.__setitem__('effective_initial_sha256', '0' * 64),
                           lambda x: x.__setitem__('lamp_sha256', '0' * 64)):
                x = copy.deepcopy(raw)
                mutate(x)
                C.write_json(rec, x)
                with self.assertRaises(ValueError):
                    score.verify(path)

    def test_completion_digest_rejects_plausible_edit(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d)
            self.fixture(path)
            rec = next((path / 'records').glob('*immutable*pN.json'))
            raw = C.read_json(rec)
            raw['identity'][0]['optical_velocity_delta'] = .02  # Still passes the instrument bounds.
            C.write_json(rec, raw)
            with self.assertRaisesRegex(ValueError, 'payload digest'):
                score.verify(path)


if __name__ == '__main__':
    unittest.main()
