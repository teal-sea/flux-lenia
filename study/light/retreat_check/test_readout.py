"""Small synthetic arithmetic and reader tests; no simulation."""
import io
import json
import math
import tempfile
import unittest
from contextlib import redirect_stderr
from hashlib import sha256
from pathlib import Path

from . import readout as r


class ReadoutTests(unittest.TestCase):
    def test_literal_reversal_separate_from_favorable_switch(self):
        n = r.lamp_motion('pN', -5, -2, -2, -2, -4)
        self.assertEqual(n['first_vs_dark_away'], 3)
        self.assertEqual(n['new_world_away'], 2)
        self.assertEqual(n['new_extra_vs_released_away'], 2)
        self.assertFalse(n['reverse_literal_reversal'])
        s = r.lamp_motion('pS', 0, -2, -2, -4, 1)
        self.assertEqual(s['first_world_away'], 2)
        self.assertEqual(s['new_world_away'], 3)
        self.assertTrue(s['reverse_literal_reversal'])
        self.assertFalse(s['released_literal_reversal'])
        self.assertFalse(r.lamp_motion('pN', 0, 0, 0, 1, -1)['reverse_literal_reversal'])

    def test_sector_uses_absolute_torus_positions_not_displacement(self):
        def moment(y, a=1):
            theta = math.tau * y / 128
            return [a * math.cos(theta), a * math.sin(theta)]

        drift = r.center_report([moment(87), moment(89), moment(91, .1), moment(129), [0, 0]])
        self.assertAlmostEqual(drift['y_min'], 1)
        self.assertAlmostEqual(drift['y_max'], 91)
        self.assertEqual(drift['outside_sector_samples'], 2)
        self.assertEqual(drift['low_moment_samples'], 2)
        self.assertEqual(drift['undefined_samples'], 1)
        self.assertAlmostEqual(drift['minimum_moment'], 0)
        self.assertEqual(r.center_report([moment(38), moment(90)])['outside_sector_samples'], 2)
        self.assertEqual(r.center_report([moment(125), moment(3)])['center_jump_samples'], 0)

    def test_reaggregate_nonuniform_class_mass_and_reject_corrupt_score(self):
        n = r.material([[2, 4, 6], [0, 1, 2]], [[1, 2, 1], [3, 2, 3]])
        d = r.material([[1, 1, 1], [1, 1, 1]], [[1, 2, 1], [3, 2, 3]])
        s = r.material([[-2, -4, -6], [0, -1, -2]], [[1, 2, 1], [3, 2, 3]])
        true = {'D_N': 1, 'D_S': 3, 'R': 2}
        contrast = r.contrast(n, s, d)['whole']
        self.assertEqual(contrast, true)
        r.ScoreCheck().numeric(contrast, true, 'full whole')
        with self.assertRaisesRegex(ValueError, 'full whole.R'):
            r.ScoreCheck().numeric(contrast, dict(true, R=2.01), 'full whole')
        self.assertEqual(n['marked'], 4)
        self.assertEqual(n['unmarked'], 1)
        self.assertEqual(n['bands'], [.5, 2.5, 3])

    def test_driver_rejects_smoke_without_creating_output(self):
        with tempfile.TemporaryDirectory() as temp:
            root, out = Path(temp) / 'smoke', Path(temp) / 'no-output'
            root.mkdir()
            (root / 'manifest.json').write_text('{"schema":"retreat-v1","mode":"smoke"}')
            stderr = io.StringIO()
            with redirect_stderr(stderr):
                rc = r.main(['--input', str(root), '--score', str(root / 'ignored'), '--out', str(out)])
            self.assertEqual(rc, 2)
            self.assertIn('manifest: wrong mode', stderr.getvalue())
            self.assertFalse(out.exists())

    def test_receipt_rejects_payload_mutation(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            names = ['manifest.json']
            for folder in ('starts', 'records', 'frames'):
                (root / folder).mkdir()
            names.append('starts/Toy__7.npz')
            for arm, lamp in r.K.paths():
                key = f'Toy__7__{arm}__{lamp or "off"}'
                names.extend([f'records/{key}.json', f'frames/{key}.npz'])
            for rel in names:
                (root / rel).write_text(rel)
            payload = sha256(''.join(f'{rel} {sha256(rel.encode()).hexdigest()}\n'
                                     for rel in sorted(names)).encode()).hexdigest()
            (root / 'complete.json').write_text(json.dumps(dict(records=9, payload_sha256=payload)))
            _, hashes = r.archive_index(root, [('Toy', 7)])
            self.assertEqual(hashes['payload_sha256'], payload)
            (root / 'starts/Toy__7.npz').write_text('drift')
            with self.assertRaisesRegex(ValueError, 'completion receipt'):
                r.archive_index(root, [('Toy', 7)])

    def test_record_to_descriptive_report_and_altered_switch(self):
        records, measured, primary = toy_start()
        comparison = r.ScoreCheck()
        report = r.describe_start(records, measured, primary, comparison, 'toy')
        result = r.summarize({'Toy__7': report})
        self.assertEqual(result['first']['all']['both_first_world_away'], 0)
        self.assertEqual(result['first']['all']['both_first_vs_dark_away'], 1)
        switches = result['switch']['matched_healthy']['counts']
        self.assertEqual(switches['reverse_literal_reversal'], dict(pN=0, pS=1, both=0))
        self.assertEqual(switches['published_countersteer_without_both_reversals'], 1)
        self.assertEqual(result['R']['full']['common_healthy']['by_t']['1000']['whole']['median'], 2.5)
        self.assertEqual(result['sector']['whole']['outside_sector_samples'], 1)
        self.assertEqual(result['sector']['whole']['samples'], 909)
        json.dumps(result, allow_nan=False)
        text = r.text_summary(dict(summary=result, source=dict(payload_sha256='0' * 64),
                                   crosscheck=dict(compared_numeric_score_values=comparison.count)))
        self.assertIn('literal reversal for both lamps 0/1', text)
        self.assertIn('published countersteer 1/1', text)
        primary['after_switch_2000_minus_1000']['pS']['reverse_change'] += .125
        with self.assertRaisesRegex(ValueError, r'pS\.switch\.reverse_change'):
            r.describe_start(records, measured, primary, r.ScoreCheck(), 'toy')

    def test_per_class_band_validation_detects_invisible_margin_swap(self):
        records, _, _ = toy_start()
        record = records['dark', None]
        record['tag_mass'] = [[1.1, .9, 1], [1.9, 2.1, 2]]
        with self.assertRaisesRegex(ValueError, 'per-class band mass'):
            r.read_record(record, record['id'], 'a', r.np.array([[1, 1, 1], [2, 2, 2]]), 'f',
                          ('Toy', 7, 'dark', None))
        record['synthetic_fixture'] = True
        with self.assertRaisesRegex(ValueError, 'synthetic or smoke record'):
            r.read_record(record, record['id'], 'a', r.np.array([[1, 1, 1], [2, 2, 2]]), 'f',
                          ('Toy', 7, 'dark', None))

    def test_settled_npz_split_counts_fractional_band_rows(self):
        a = r.np.zeros((3, 128, 128))
        a[:, 64, 64] = 1.
        b = io.BytesIO()
        r.np.savez_compressed(b, a=a)
        digest, tags = r.start_weights(b.getvalue(), 7, 'toy')
        self.assertRegex(digest, r'^[0-9a-f]{64}$')
        r.np.testing.assert_allclose(tags, [[.4, .4, .4], [.6, .6, .6]])


def toy_start():
    # Hand-authored checkpoint travel. Nothing here is evolved or saved as a screen.
    paths = {('dark', None): [-1, -4, -6],
             ('full', 'pN'): [0, -1, -1], ('full', 'pS'): [-2, -6, -7],
             ('dim', 'pN'): [0, -2, -2], ('dim', 'pS'): [-1, -5, -6],
             ('immutable', 'pN'): [0, -3, -5], ('immutable', 'pS'): [-2, -6, -8],
             ('reverse', 'pN'): [0, -1, -3], ('reverse', 'pS'): [-2, -6, -3]}
    tags = [[1, 1, 1], [2, 2, 2]]
    shapes = dict(whole=(), bands=(3,), marked=(), unmarked=(), class_bands=(2, 3))

    def filled(value):
        return {k: r.np.full(shape, value).tolist() for k, shape in shapes.items()}

    def signed(n, s, d):
        values = [filled(n - d), filled(d - s), filled((n - s) / 2)]
        return {k: {label: row[k] for label, row in zip(('D_N', 'D_S', 'R'), values)} for k in shapes}

    records, measured = {}, {}
    primary = dict(health={}, dark_healthy=True, signed={}, full_band_R={}, full_band_R_spread={},
                   after_switch_2000_minus_1000={})
    components = dict(dark_healthy=True, full_directional_bias=True)
    clocks = (0, *r.CHECKPOINTS)
    for (arm, lamp), ys in paths.items():
        spec = 'Toy', 7, arm, lamp
        ident = r.K.record_id(*spec)
        samples, segments = [], []
        for t in r.SAMPLE_TIMES:
            y = r.np.interp(t, clocks, [0, *ys]).item()
            # One dim sample leaves the sector without violating the health jump bound.
            moment_y = 91 if (arm, lamp, t) == ('dim', 'pN', 2000) else 64
            m = [math.cos(math.tau * moment_y / 128), math.sin(math.tau * moment_y / 128)]
            blind = [[-1., 0.], [1., 0.]]
            samples.append(dict(t=t, whole=[m, [1., 0.]], blind=blind, travel=[[y] * 3] * 2,
                                channel_mass=[[1.] * 3, [2.] * 3], components=[[20, 9., 6.]],
                                q_y=[50., 64., 75.], peak=[2., 1.]))
            if t < 2000:
                cue, gains = r.K.applied(arm, lamp, t, 1000)
                segments.append(dict(t=t, lamp=cue, effective_sha256=r.K.fields_digest(cue, gains),
                                     state_sha256='0' * 64))
        rec = dict(id=ident, mode='screen', species='Toy', seed=7, arm=arm, first=lamp,
                   initial_sha256='a', frame_sha256='f', tag_mass=tags, timeseries=samples, segments=segments)
        records[arm, lamp] = rec
        measured[arm, lamp] = r.read_record(rec, ident, 'a', r.np.array(tags), 'f', spec)
        primary['health'][f'{arm}__{lamp or "off"}'] = [dict(through_t=t, body_ok=True,
            first_body_failure_t=None, body_failures=[], geometry_full_run=dict(whole='ok', blind='ok'),
            healthy_full_run=True) for t in r.CHECKPOINTS]
    for i, t in enumerate(r.CHECKPOINTS):
        d = paths['dark', None][i]
        ref = dict(raw=dict(dark=filled(d)), contrast={}, R_gaps={})
        primary['signed'][str(t)] = ref
        for a in (*r.ARMS, 'reverse'):
            n, s = paths[a, 'pN'][i], paths[a, 'pS'][i]
            ref['raw'][a] = dict(pN=filled(n), pS=filled(s))
            ref['contrast'][a] = signed(n, s, d)
        for a, b in (('full', 'dim'), ('full', 'immutable'), ('dim', 'immutable')):
            gap = ref['contrast'][a]['whole']['R'] - ref['contrast'][b]['whole']['R']
            ref['R_gaps'][f'{a}_minus_{b}'] = dict(whole=gap, bands=[gap] * 3, unmarked=gap)
    primary['full_band_R'] = {'1000': [2.5] * 3, '2000': [3.] * 3}
    primary['full_band_R_spread'] = {'1000': 0, '2000': 0}
    for lamp, new, switched, released in (('pN', -1, -2, 0), ('pS', 1, 3, -1)):
        primary['after_switch_2000_minus_1000'][lamp] = dict(new_away_sign=new, reverse_change=switched,
            released_change=released, band_change_minus_released=[switched - released] * 3,
            reverse_band_change=[switched] * 3)
        components[f'full_{lamp}_healthy'] = components[f'reverse_{lamp}_healthy'] = True
        components[f'first_{lamp}_reverse_moves_new_away'] = True
        components[f'first_{lamp}_reverse_beats_released_twin'] = True
        for b in ('north', 'middle', 'south'):
            components[f'first_{lamp}_band_{b}_relative_to_twin'] = True
    primary['levels'] = dict(countersteer=dict(passed=True, components=components))
    return records, measured, primary


if __name__ == '__main__':
    unittest.main()
