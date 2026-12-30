"""Focused scorer tests on tiny hand-built trajectories and archives. No simulation, no JAX."""
import contextlib
import copy
import io
import json
import shutil
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

from study.light.intact import common as C
from study.light.retreat import score as S

TIMES = list(range(0, 2001, 20))


def body(shift_y=0.):
    moment = [[float(np.cos(2 * np.pi * (64 + shift_y) / 128)) * .9,
               float(np.sin(2 * np.pi * (64 + shift_y) / 128)) * .9], [-.9, 0.]]
    return dict(channel_mass=[[1., 1., 1.], [1.5, 1.5, 1.5]], components=[[100, 7.5, 4.5]],
                peak=[.5, .3], whole=moment, blind=copy.deepcopy(moment))


def record(push=lambda t: 0., median=None, centre=None):
    """push(t): y travel in cells, scalar or 2x3."""
    samples = []
    for t in TIMES:
        travel = np.broadcast_to(np.asarray(push(t), dtype=float), (2, 3))
        y = float(median(t)) if median else float(travel.mean())
        samples.append(dict(t=t, **body(centre(t) if centre else 0.), travel=travel.tolist(),
                            q_y=[54. + y, 64. + y, 74. + y]))
    return dict(tag_mass=[[.4] * 3, [.6] * 3], timeseries=samples)


def ramp(sign, rate=.004, after=0.):
    return lambda t: sign * (rate * min(t, 1000) + after * max(t - 1000, 0))


def steering():
    """A start that passes all four levels."""
    out = {('dark', None): record()}
    for f, sign in (('pN', 1), ('pS', -1)):
        out['full', f] = record(ramp(sign))
        out['dim', f] = record(ramp(sign, .002))
        out['immutable', f] = record(ramp(sign, .002))
        out['reverse', f] = record(ramp(sign, after=-.004))
    return out


def passes(records):
    levels = S.judge({k: S.measure(v) for k, v in records.items()})['levels']
    return {k: v['passed'] for k, v in levels.items()}, levels


def both(records, arm, fn):
    for f, sign in (('pN', 1), ('pS', -1)):
        records[arm, f] = fn(f, sign)
    return records


class Decisions(unittest.TestCase):
    def test_positive_control(self):
        self.assertEqual(passes(steering())[0], dict.fromkeys(S.LEVELS, True))

    def test_null_and_common_drift_do_not_pass(self):
        for push in (lambda t: 0., ramp(1)):
            records = {k: record(push) for k in steering()}
            self.assertEqual(passes(records)[0], dict.fromkeys(S.LEVELS, False))

    def test_slower_approach_is_not_retreat(self):
        records = {('dark', None): record(ramp(1, .01))}
        for arm in ('full', 'dim', 'immutable', 'reverse'):
            records[arm, 'pN'] = record(ramp(1, .014))
            records[arm, 'pS'] = record(ramp(1, .006))
        ok, levels = passes(records)
        self.assertTrue(ok['bias'])
        self.assertEqual(levels['sustained']['first_failure'], 'full_pS_world_travel_away_t1000')

    def test_centre_shape_shift_without_material_travel_fails(self):
        records = {('dark', None): record()}
        for arm in ('full', 'dim', 'immutable', 'reverse'):
            for f, sign in (('pN', 1), ('pS', -1)):
                records[arm, f] = record(centre=ramp(sign), median=ramp(sign))
        self.assertEqual(passes(records)[0], dict.fromkeys(S.LEVELS, False))

    def test_translation_without_median_motion_is_not_coherent(self):
        records = both(steering(), 'full', lambda f, s: record(ramp(s), median=lambda t: 0.))
        records = both(records, 'reverse', lambda f, s: record(ramp(s, after=-.004), median=lambda t: 0.))
        ok, levels = passes(records)
        self.assertEqual((ok['bias'], ok['sustained'], ok['transfer']), (True, False, False))
        self.assertIn('median', levels['sustained']['first_failure'])

    def test_one_band_left_behind(self):
        def lag(sign):
            return lambda t: sign * min(t, 1000) * np.array([[.004, .004, .001]] * 2)
        records = both(steering(), 'full', lambda f, s: record(lag(s), median=ramp(s)))
        ok, levels = passes(records)
        self.assertEqual(levels['sustained']['first_failure'], 'full_band_south_R1000_at_least_half_whole')

    def test_boundaries(self):
        def full(rate, after=0.):
            r = both(steering(), 'full', lambda f, s: record(ramp(s, rate, after)))
            return passes(r)[1]['sustained']['components']
        self.assertTrue(full(.001)['full_R1000_at_least_1'])
        self.assertFalse(full(.000999)['full_R1000_at_least_1'])
        self.assertTrue(full(.004, -.00079)['full_R2000_retains_80pct'])
        self.assertFalse(full(.004, -.00081)['full_R2000_retains_80pct'])
        for rate, want in ((.00161, True), (.00159, False)):
            r = both(steering(), 'immutable', lambda f, s: record(ramp(s, rate)))
            got = passes(r)[1]['transfer']['components']['immutable_whole_R1000_at_least_40pct_full']
            self.assertEqual(got, want)

    def test_blind_left_behind_is_not_transfer(self):
        def marked_only(sign):
            return lambda t: sign * min(t, 1000) * np.array([[.008] * 3, [0.] * 3])
        records = both(steering(), 'immutable', lambda f, s: record(marked_only(s)))
        ok, levels = passes(records)
        self.assertEqual((ok['sustained'], ok['transfer']), (True, False))
        self.assertEqual(levels['transfer']['first_failure'], 'immutable_blind_D_N_positive_t1000')

    def test_missed_and_wrong_switch(self):
        for after in (0., .004):  # release only, or keeps fleeing the first lamp
            records = both(steering(), 'reverse', lambda f, s: record(ramp(s, after=after)))
            ok = passes(records)[0]
            self.assertEqual((ok['sustained'], ok['countersteer']), (True, False))
        records = steering()
        records['reverse', 'pS'] = record(ramp(-1))  # only one direction switches
        self.assertFalse(passes(records)[0]['countersteer'])

    def test_broken_body_and_geometry_cannot_pass(self):
        records = steering()
        records['full', 'pN']['timeseries'][-1]['components'] = [[50, 4., 2.], [50, 3.5, 2.]]
        self.assertEqual(passes(records)[0], dict(bias=False, sustained=False, transfer=False,
                                                  countersteer=False))
        records = steering()
        records['dark', None]['timeseries'][7].update(body(40.))
        self.assertEqual(set(passes(records)[0].values()), {False})

    def test_insufficient_controls_and_denominator(self):
        good, bad = steering(), steering()
        bad['dark', None]['timeseries'][5]['components'] = []
        for healthy, status in ((10, 'cohort_support'), (9, 'not_established_insufficient_intact_controls')):
            data = {(S.SPECIES[i % 3], 3103 + i // 3): good if i < healthy else bad for i in range(12)}
            out = S.score('screen', data)
            self.assertEqual({d['status'] for d in out['decisions'].values()}, {status})
            self.assertEqual({(d['passed'], d['of']) for d in out['decisions'].values()}, {(healthy, 12)})


# ------------------------------------------------------------------ archive integrity

def settled():
    y, x = np.mgrid[:128, :128]
    blob = np.exp(-((y - 64.) ** 2 + (x - 64.) ** 2) / (2 * 7. ** 2))
    return np.stack((blob, .8 * blob, .6 * blob))


def fixture_manifest(mode):
    p = S.MODES[mode]
    present = [r for r in S.REQUIRED_SOURCES if (C.ROOT / r).is_file()]
    return dict(schema=S.SCHEMA, mode=mode, seeds=p['seeds'], species=list(S.SPECIES), settle=p['settle'],
                half=p['half'], every=p['every'],
                frames=list(range(0, p['steps'] + 1, p['frame_every'])), versions=C.F.VERSIONS,
                sources={r: C.H.sha256_file(C.ROOT / r) for r in present})


def build(out, mode):
    """A non-evolving synthetic archive: every path holds the split start still."""
    p = S.MODES[mode]
    for d in ('records', 'frames', 'starts'):
        (out / d).mkdir(parents=True)
    C.write_json(out / 'manifest.json', fixture_manifest(mode))
    a = settled()
    frame_times = list(range(0, p['steps'] + 1, p['frame_every']))
    digests = {}
    for seed in p['seeds']:
        a0 = C.split_start(a, 'scattered', seed)
        cm = a0.sum(axis=(-2, -1))
        base = C.sample(a0, 0)
        tags = np.repeat(cm.sum(axis=1)[:, None] / 3., 3, axis=1)
        series = [dict(base, t=t, travel=[[0.] * 3] * 2, q_y=[58., 64., 70.])
                  for t in range(0, p['steps'] + 1, p['every'])]
        frames = np.stack([C.encode_frame(a0)] * len(frame_times))
        for species in S.SPECIES:
            C.write_npz(out / 'starts' / f'{C.key(species, seed)}.npz', a=a)
            for arm, first in S.PATHS:
                ident = S.rid(species, seed, arm, first)
                sha = C.write_npz(out / 'frames' / f'{ident}.npz', grids=frames, steps=np.array(frame_times))
                segments = []
                for t in range(0, p['steps'], p['every']):
                    lamp = S.lamp_at(arm, first, t, p['half'])
                    if (arm, lamp) not in digests:
                        digests[arm, lamp] = C.H.array_digest(S.expected_input(arm, lamp))
                    segments.append(dict(t=t, lamp=lamp, effective_sha256=digests[arm, lamp],
                                         state_sha256='0' * 64, input_error=0., step_error=0.))
                rec = dict(id=ident, mode=mode, species=species, seed=seed, arm=arm, first=first,
                           initial_sha256=C.H.array_digest(a0), frame_sha256=sha, tag_mass=tags.tolist(),
                           mass_lo=cm.tolist(), mass_hi=cm.tolist(), min_mass=0., tag_error=0.,
                           tag_mass_error=0., tag_min=0., segments=segments, timeseries=series)
                if mode == 'smoke':
                    rec['switch_verified'] = True
                C.write_json(out / 'records' / f'{ident}.json', rec)
    seal(out)


def seal(out):
    C.write_json(out / 'complete.json', dict(records=len(list((out / 'records').iterdir())),
                                             payload_sha256=C.payload_digest(out)))


def run(src, dst):
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()) as err:
        code = S.main(['--input', str(src), '--out', str(dst)])
    return code, err.getvalue()


class Archive(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.root = Path(cls.tmp.name)
        # Stub only the runner-owned constructor; drop files that the isolated worktree lacks.
        stub = types.ModuleType('study.light.retreat.common')
        stub.manifest = fixture_manifest
        required = tuple(r for r in S.REQUIRED_SOURCES if (C.ROOT / r).is_file())
        cls.patches = [mock.patch.dict(sys.modules, {stub.__name__: stub}),
                       mock.patch.object(S, 'REQUIRED_SOURCES', required)]
        for p in cls.patches:
            p.start()
        cls.smoke = cls.root / 'smoke'
        build(cls.smoke, 'smoke')

    @classmethod
    def tearDownClass(cls):
        for p in reversed(cls.patches):
            p.stop()
        cls.tmp.cleanup()

    def test_smoke_is_integrity_only_and_deterministic(self):
        outputs = []
        for i in (1, 2):
            dst = self.root / f'score{i}'
            self.assertEqual(run(self.smoke, dst), (0, ''))
            outputs.append((dst / 'score.json').read_bytes() + (dst / 'summary.txt').read_bytes())
        self.assertEqual(*outputs)
        out = json.loads((self.root / 'score1' / 'score.json').read_text())
        self.assertEqual(out['scientific_status'], 'not_tested_smoke')
        self.assertNotIn('decisions', out)

    def test_null_screen_is_an_honest_miss(self):
        src = self.root / 'screen'
        build(src, 'screen')
        self.assertEqual(run(src, self.root / 'screen_score'), (0, ''))
        out = json.loads((self.root / 'screen_score' / 'score.json').read_text())
        self.assertEqual({d['passed'] for d in out['decisions'].values()}, {0})
        self.assertEqual(out['dark_healthy_starts'], 12)

    def test_invalid_archives_are_rejected(self):
        name = S.rid(S.SPECIES[0], 3198, 'reverse', 'pN')

        def edit(fn, ident=name):
            def go(d):
                path = d / 'records' / f'{ident}.json'
                rec = json.loads(path.read_text())
                fn(rec)
                path.write_text(json.dumps(rec))
            return go

        def seg(i, **kw):
            return edit(lambda r: r['segments'][i].update(kw))

        def swap(d):
            a, b = (d / 'records' / f'{S.rid(S.SPECIES[0], 3198, "full", f)}.json' for f in S.LAMPS)
            x, y = a.read_bytes(), b.read_bytes()
            a.write_bytes(y)
            b.write_bytes(x)

        wrong = C.H.array_digest(S.expected_input('reverse', 'pN'))
        cases = {
            'missing': lambda d: (d / 'records' / f'{name}.json').unlink(),
            'extra': lambda d: (d / 'records' / 'x.json').write_text('{}'),
            'swapped rows': swap,
            'held first lamp': seg(2, lamp='pN', effective_sha256=wrong),
            'held first input only': seg(2, effective_sha256=wrong),
            'late last input': seg(3, effective_sha256=wrong),
            'first input': seg(0, effective_sha256='0' * 64),
            'null midpoint control': seg(2, step_error=None),
            'input error': seg(0, input_error=2e-12),
            'prefix state': seg(0, state_sha256='1' * 64),
            'switch unverified': edit(lambda r: r.update(switch_verified=False)),
            'mass': edit(lambda r: r['mass_hi'][0].__setitem__(0, r['mass_hi'][0][0] * (1 + 1e-9))),
            'tag bands': edit(lambda r: r['tag_mass'][0].__setitem__(0, r['tag_mass'][0][0] * 1.001)),
            'tag error': edit(lambda r: r.update(tag_error=2e-9)),
            'tag negative': edit(lambda r: r.update(tag_min=-2e-10)),
            'nonfinite': edit(lambda r: r.update(min_mass=float('nan'))),
            'travel start': edit(lambda r: r['timeseries'][0]['travel'][0].__setitem__(0, 1.)),
            'manifest': lambda d: C.write_json(d / 'manifest.json', dict(fixture_manifest('smoke'), half=60)),
        }
        for label, damage in cases.items():
            with self.subTest(label):
                d = self.root / 'bad'
                shutil.rmtree(d, ignore_errors=True)
                shutil.copytree(self.smoke, d)
                damage(d)
                if label != 'missing':
                    seal(d)  # reseal so the specific check, not the digest, has to catch it
                code, err = run(d, self.root / 'never')
                self.assertEqual(code, 2, label)
                self.assertNotIn('payload digest', err)
                self.assertFalse((self.root / 'never').exists())
        d = self.root / 'bad'
        shutil.rmtree(d)
        shutil.copytree(self.smoke, d)
        edit(lambda r: r.update(extra=1))(d)
        self.assertIn('payload digest', run(d, self.root / 'never')[1])


if __name__ == '__main__':
    unittest.main()
