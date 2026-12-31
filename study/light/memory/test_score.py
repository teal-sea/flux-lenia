"""Scorer tests on tiny hand-built records. Explicitly synthetic: no physics, no JAX."""
import contextlib
import io
import json
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

from study.light.memory import score as S

N, B, T = 'SPECIES_016_NODULUS', 'SPECIES_029_BIFIDA', 'SPECIES_008_TENDRIL'
SIGN = dict(pN=1, pS=-1)


def lin(t, a, b):
    return float(np.clip((t - a) / (b - a), 0., 1.))


def both(marked, unmarked):
    return np.array([[marked] * 3, [unmarked] * 3], dtype=float)


def good(species, seed, arm, first, t):
    """Travel [class, band] that makes every screen rule pass."""
    s = SIGN.get(first, 0)
    if arm.startswith('read_min_keep_flash'):
        return both(s * .1 * lin(t, 0, 200), s * .1 * lin(t, 0, 200))
    if arm.startswith('recoil'):
        a, b = lin(t, 0, 400), lin(t, 400, 800)
        marked, blind = dict(recoil_on=(0., 0.), recoil_off=(0., .05), recoil_switch=(-.2, .3))[arm]
        return both(s * (.2 * a + marked * b), s * (.2 * a + blind * b))
    if arm in ('sort_switch', 'sort_off'):
        x = lin(t, 0, 500) - (2 * lin(t, 500, 1500) if arm == 'sort_switch' else 0.)
        return both(s * .5 * x, -s * .5 * x)
    if arm == 'delay_min':
        if species == B:
            return both(.3 * lin(t, 0, 1000), 0.)
        u = .3 * lin(t, 200, 1000) + .2 * lin(t, 1000, 2000)
        return both(u + .2 * lin(t, 0, 200), u)
    return both(0., 0.)


def segments(arm, first, end):
    other = dict(pN='pS', pS='pN').get(first)

    def lamp(t):
        if first is None:
            return None
        if arm.startswith('write'):
            return first if t < 400 else None
        if arm.startswith('read'):
            return 'uniform' if arm.endswith('flash') else None
        if arm.startswith('recoil'):
            return first if t < 400 else dict(recoil_on=first, recoil_off=None, recoil_switch=other)[arm]
        if arm.startswith('sort'):
            return first if t < 500 else (None if arm == 'sort_off' else other)
        return first if t < 1000 else None
    return [dict(t=t, lamp=lamp(t)) for t in range(0, end, 20)]


def moment(y):
    a = 2 * np.pi * y / 128
    return [[.9 * float(np.cos(a)), .9 * float(np.sin(a))], [-.9, 0.]]


def record(species, seed, arm, first, push=good, end=None):
    end = end or S.end_time('screen', species, seed, arm)
    samples = []
    for t in range(0, end + 1, 20):
        travel = push(species, seed, arm, first, t)
        y = float(travel.mean())
        samples.append(dict(t=t, channel_mass=[[1.] * 3, [1.5] * 3], components=[[100, 7.5, 4.5]],
                            peak=[.5, .3], whole=moment(64 + y), blind=moment(64 + y),
                            travel=travel.tolist(), q_y=[54., 64., 74.]))
    r = dict(tag_mass=[[.4] * 3, [.6] * 3], timeseries=samples, segments=segments(arm, first, end))
    if arm.startswith('write'):
        r['dark_equivalence'] = dict(density_max_abs=0., travel_max_abs=0., ok=True)
    return r


def world(push=good, mode='screen'):
    return {k: record(*k, push=push, end=S.end_time(mode, k[0], k[1], k[2])) for k in S.roster(mode)}


def zero(*_):
    return both(0., 0.)


def status(out):
    return {k: v['status'] for k, v in out['tests'].items()}


def split_body(rec, t):
    rec['timeseries'][t // 20]['components'] = [[50, 3.7, 2.2], [50, 3.7, 2.2]]


class Decisions(unittest.TestCase):
    def test_roster_counts(self):
        self.assertEqual((len(S.roster('screen')), len(S.roster('smoke'))), (328, 75))
        self.assertEqual(len(set(S.roster('screen'))), 328)

    def test_positive_control(self):
        out = S.score('screen', world())
        self.assertEqual(status(out), dict.fromkeys(('memory', 'recoil', 'sorting', 'delay_N', 'delay_B'),
                                                    'supported'))
        m, s = out['tests']['memory'], out['tests']['sorting']
        self.assertEqual((m['passed'], m['erasure_passed'], s['passed'], s['in_place_passed']), (8, 8, 12, 12))
        start = out['starts'][f'{N}__3107']['memory']
        self.assertAlmostEqual(start['H']['min']['J'], .1)
        self.assertEqual(start['directions']['pS']['min']['adjusted_sign'], 1)
        self.assertEqual(start['directions']['pS']['min']['raw_sign'], -1)
        json.dumps(out, allow_nan=False)

    def test_null_is_missed_not_invalid(self):
        out = S.score('screen', world(zero))
        self.assertEqual(set(status(out).values()), {'missed_prediction'})

    def test_memory_thresholds_dim_center_and_negative_signs(self):
        def scaled(gain, dim=0.):
            def push(sp, seed, arm, first, t):
                if arm == 'read_dim_keep_flash':
                    return both(*[SIGN[first] * dim * lin(t, 0, 200)] * 2)
                x = good(sp, seed, arm, first, t)
                return x * gain if arm.startswith('read') else x
            return push
        self.assertEqual(S.score('screen', world(scaled(.49)))['tests']['memory']['passed'], 0)
        self.assertEqual(S.score('screen', world(scaled(1., .11)))['tests']['memory']['passed'], 0)
        out = S.score('screen', world(scaled(-1.)))['tests']['memory']
        self.assertEqual((out['passed'], out['both_negative']), (0, 8))
        data = world()
        for first in SIGN:  # travel passes but the circular observable disagrees
            for x in data[N, 3107, 'read_min_keep_flash', first]['timeseries']:
                x['whole'] = x['blind'] = moment(64.)
        out = S.score('screen', data)
        self.assertEqual(out['tests']['memory']['passed'], 7)
        self.assertFalse(out['starts'][f'{N}__3107']['memory']['passed'])

    def test_erasure_is_stricter_than_primary(self):
        def push(sp, seed, arm, first, t):
            x = good(sp, seed, arm, first, t)
            if arm.startswith('read_min_') and arm.endswith('flash'):
                x = x + SIGN[first] * .06 * lin(t, 0, 200)
            return x
        m = S.score('screen', world(push))['tests']['memory']
        self.assertEqual((m['passed'], m['erasure_passed'], m['erasure_six_met']), (8, 0, False))

    def test_dark_twin_failure_is_reported_and_only_hits_memory(self):
        data = world()
        for species in (N, B):
            for seed in (3107, 3108):
                data[species, seed, 'write_min', 'pN']['dark_equivalence'] = dict(
                    density_max_abs=1e-6, travel_max_abs=0., ok=False)
        out = S.score('screen', data)
        self.assertEqual(status(out)['memory'], 'invalid_dark_twins')
        self.assertEqual(out['tests']['memory']['dark_mismatch_writes'], 4)
        self.assertEqual(out['tests']['recoil']['status'], 'supported')
        self.assertEqual(out['tests']['delay_N']['status'], 'supported')

    def test_missing_or_forged_artifacts_raise(self):
        data = world()
        del data[N, 3107, 'write_min', 'pN']['dark_equivalence']
        with self.assertRaises(ValueError):
            S.score('screen', data)
        data = world()
        data[N, 3107, 'write_min', 'pN']['dark_equivalence'] = dict(
            density_max_abs=1., travel_max_abs=0., ok=True)
        with self.assertRaises(ValueError):
            S.score('screen', data)
        data = world()
        del data[N, 3114, 'recoil_on', 'pS']
        with self.assertRaises(ValueError):
            S.score('screen', data)
        data = world()
        data[N, 3114, 'recoil_on', 'pS']['timeseries'].pop()
        with self.assertRaises(ValueError):
            S.score('screen', data)

    def test_broken_body_is_a_miss_with_values_up_to_failure(self):
        data = world()
        split_body(data[N, 3111, 'recoil_off', 'pN'], 600)
        for seed in (3112, 3113):
            split_body(data[N, seed, 'dark', None], 800)
        out = S.score('screen', data)
        start = out['starts'][f'{N}__3111']
        self.assertFalse(start['recoil']['passed'])
        self.assertIsNone(start['recoil']['directions']['pN']['blind_switch_minus_off'])
        path = start['paths']['recoil_off__pN']
        self.assertEqual((path['first_failure_t'], path['series'][-1]['t']), (600, 580))
        self.assertIn('component_count', path['reasons'])
        self.assertEqual(out['tests']['recoil']['passed'], 5)
        self.assertEqual(status(out)['recoil'], 'insufficient_healthy_starts')

    def test_later_break_does_not_disqualify_shorter_analysis(self):
        data = world()
        split_body(data[N, 3107, 'dark', None], 720)  # after memory 700, before recoil 800
        out = S.score('screen', data)['starts'][f'{N}__3107']
        self.assertEqual((out['memory']['passed'], out['recoil']['passed'], out['sorting']['eligible']),
                         (True, False, False))

    def test_read_failure_reports_absolute_time(self):
        data = world()
        split_body(data[N, 3107, 'read_dim_mix_dark', 'pS'], 100)
        out = S.score('screen', data)['starts'][f'{N}__3107']
        path = out['paths']['read_dim_mix_dark__pS']
        self.assertEqual((path['first_failure_t'], path['first_failure_absolute_t']), (100, 600))
        self.assertFalse(out['memory']['passed'])

    def test_lamp_sector_only_while_directionally_lit_and_center_jump(self):
        rec = record(N, 3107, 'write_min', 'pN')
        for x in rec['timeseries']:
            x['whole'] = x['blind'] = moment(95.)
        self.assertEqual(S.health(rec)[:2], (0, ['whole_lamp_sector', 'blind_lamp_sector']))
        for arm, first in (('dark', None), ('read_min_keep_flash', 'pN')):
            other = record(N, 3107, arm, first)
            for x in other['timeseries']:
                x['whole'] = x['blind'] = moment(95.)
            self.assertIsNone(S.health(other)[0])
        rec = record(N, 3107, 'dark', None)
        rec['timeseries'][3]['blind'] = moment(110.)
        self.assertEqual(S.health(rec)[:2], (60, ['blind_center_jump']))

    def test_recoil_requires_marked_counterflow(self):
        def push(sp, seed, arm, first, t):
            x = good(sp, seed, arm, first, t)
            if arm == 'recoil_switch':
                x[0] = x[1]
            return x
        r = S.score('screen', world(push))['tests']['recoil']
        self.assertEqual((r['passed'], r['blind_control_passed']), (0, 8))

    def test_sorting_dim_veto_counts_paths(self):
        data = world()
        for first in SIGN:
            data[T, 3107, 'sort_dim', first] = record(T, 3107, 'sort_dim', first, push=lambda sp, sd, a, f, t:
                                                       good(sp, sd, 'sort_switch', f, t))
        s = S.score('screen', data)['tests']['sorting']
        self.assertEqual((s['dim_mimic_paths_eligible'], s['passed'], s['status']), (2, 12, 'dim_mimicked'))

    def test_sorting_eligibility_and_in_place(self):
        data = world()
        for species, seed in [(s, d) for s in (T, N) for d in (3107, 3108, 3109)][:5]:
            split_body(data[species, seed, 'dark', None], 1500)
        self.assertEqual(S.score('screen', data)['tests']['sorting']['status'], 'insufficient_eligible_dark')
        data = world()
        for k, rec in data.items():
            if k[2] == 'sort_switch':
                rec['timeseries'][-1]['q_y'] = [55., 65., 75.]
        s = S.score('screen', data)['tests']['sorting']
        self.assertEqual((s['passed'], s['in_place_passed']), (12, 0))

    def test_delay_crossing_order_and_dim_mimic(self):
        def together(sp, seed, arm, first, t):
            x = good(sp, seed, arm, first, t)
            if arm == 'delay_min' and sp == N:
                x[0] = x[1]
            return x
        d = S.score('screen', world(together))['tests']['delay_N']
        self.assertEqual((d['passed'], d['simultaneous_crossings']), (0, 8))

        def mimic(sp, seed, arm, first, t):
            return good(sp, seed, 'delay_min' if arm == 'delay_dim' else arm, first, t)
        out = S.score('screen', world(mimic))['tests']
        self.assertEqual((out['delay_N']['passed'], out['delay_N']['dim_mimics'], out['delay_N']['status']),
                         (4, 4, 'dim_mimicked'))
        self.assertTrue(out['delay_B']['unmarked_below_005_at_1000_and_2000'])
        data = world()
        for seed in (3107, 3108):
            split_body(data[N, seed, 'delay_min', 'pS'], 2000)
        self.assertEqual(S.score('screen', data)['tests']['delay_N']['status'], 'inconclusive')

    def test_smoke_has_no_science_and_fails_on_twins(self):
        data = world(zero, 'smoke')
        out = S.score('smoke', data)
        self.assertEqual((out['scientific_status'], 'tests' in out), ('not_tested_smoke', False))
        data[N, 3197, 'write_dim', 'pS']['dark_equivalence'] = dict(
            density_max_abs=0., travel_max_abs=1e-7, ok=False)
        with self.assertRaises(ValueError):
            S.score('smoke', data)


READ_METRICS = ('E_keep', 'E_mix', 'J', 'J_center', 'J_marked_unmarked', 'E_keep_marked_unmarked',
                'E_mix_marked_unmarked', 'flash_alone_keep', 'flash_alone_mix', 'flash_alone_contrast',
                'raw_sign', 'adjusted_sign')


def one_start(push=good, breaks=(), bad_twins=()):
    """memory_start for one core start; breaks are (arm, first, t) bodies that split then recover."""
    data = {(a, f): record(N, 3107, a, f, push=push) for a, f in S.paths(N, 3107)}
    for arm, first, t in breaks:
        split_body(data[arm, first], t)
    p = {k: S.Trace(v, S.end_time('screen', N, 3107, k[0]), str(k)) for k, v in data.items()}
    twins = {f'write_{x}__{f}': dict(density_max_abs=0., travel_max_abs=0., ok=True)
             for x in S.TREAT for f in S.LAMPS}
    for key in bad_twins:
        twins[key] = dict(density_max_abs=2e-8, travel_max_abs=0., ok=False)
    return S.memory_start(p, twins)


def negative(sp, seed, arm, first, t):
    x = good(sp, seed, arm, first, t)
    return -x if arm.startswith('read') else x


class Leaks(unittest.TestCase):
    def test_failed_parent_write_nulls_only_its_descendants(self):
        clean = one_start()
        for t in (240, 500):
            out = one_start(breaks=[('write_min', 'pN', t)])
            hit = out['directions']['pN']['min']
            self.assertEqual({k: hit[k] for k in READ_METRICS}, dict.fromkeys(READ_METRICS))
            self.assertFalse(hit['parent_write_healthy'])
            self.assertEqual(set(out['H']['min'].values()), {None})
            self.assertEqual(out['H']['dim'], clean['H']['dim'])
            self.assertEqual(out['directions']['pS'], clean['directions']['pS'])
            self.assertEqual(out['directions']['pN']['dim'], clean['directions']['pN']['dim'])
            self.assertEqual((out['prediction'], out['erasure']),
                             (dict(pN=False, pS=True), dict(pN=False, pS=True)))
            self.assertEqual((out['passed'], out['erasure_passed']), (False, False))

    def test_failed_dim_parent_blocks_prediction_but_keeps_min_erasure(self):
        out = one_start(breaks=[('write_dim', 'pS', 240)])
        self.assertIsNone(out['directions']['pS']['dim']['flash_alone_keep'])
        self.assertIsNone(out['H']['dim']['J'])
        self.assertAlmostEqual(out['H']['min']['J'], .1)
        self.assertEqual((out['prediction'], out['erasure']),
                         (dict(pN=True, pS=False), dict(pN=True, pS=True)))

    def test_invalid_twins_block_predicates_and_keep_diagnostics(self):
        for x, erased in (('min', False), ('dim', True)):
            out = one_start(bad_twins=[f'write_{x}__pN'])
            self.assertEqual(out['prediction'], dict(pN=False, pS=True))
            self.assertEqual(out['erasure'], dict(pN=erased, pS=True))
            self.assertAlmostEqual(out['directions']['pN'][x]['J'], .1 if x == 'min' else 0.)
            self.assertEqual(out['dark_equivalence'][f'write_{x}__pN']['density_max_abs'], 2e-8)

    def test_both_negative_needs_a_complete_matched_history(self):
        good_negative = one_start(negative)
        self.assertEqual((good_negative['complete'], good_negative['both_negative']), (True, True))
        invalid = [one_start(negative, bad_twins=['write_dim__pS']),
                   one_start(negative, breaks=[('dark', None, 600)]),
                   one_start(negative, breaks=[('read_dim_mix_dark', 'pN', 100)]),
                   one_start(negative, breaks=[('write_min', 'pN', 240)])]
        self.assertEqual([x['both_negative'] for x in invalid], [False] * 4)
        self.assertEqual(invalid[0]['directions']['pN']['min']['adjusted_sign'], -1)
        positive = one_start()
        self.assertEqual((positive['complete'], positive['both_negative']), (True, False))
        entries = {str(i): dict(memory=m) for i, m in enumerate([good_negative, positive, *invalid])}
        report = S.cohorts(entries)['memory']
        self.assertEqual((report['both_negative'], report['both_negative_of'], report['of']), (1, 2, 6))

    def test_report_keeps_raw_reads_labeled_local_and_renders_nulls(self):
        data = world()
        split_body(data[N, 3107, 'write_min', 'pN'], 240)
        out = S.score('screen', data)
        paths = out['starts'][f'{N}__3107']['paths']
        read = paths['read_min_keep_flash__pN']
        self.assertEqual((read['healthy'], read['health_scope'], read['parent_write'],
                          read['parent_write_healthy']), (True, 'local_read', 'write_min__pN', False))
        self.assertAlmostEqual(read['series'][-1]['whole'], .1)
        self.assertEqual(paths['write_min__pN']['first_failure_t'], 240)
        self.assertTrue(paths['read_min_keep_flash__pS']['parent_write_healthy'])
        self.assertEqual(out['tests']['memory']['passed'], 7)
        json.dumps(out, allow_nan=False)
        self.assertIn('both signs negative 0 of 7 complete', S.summary(out))


class CLI(unittest.TestCase):
    def run_cli(self, verify, src, out):
        fake = types.ModuleType('study.light.memory.validate')
        fake.verify = verify
        with mock.patch.dict(sys.modules, {fake.__name__: fake}), \
                contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            return S.main(['--input', str(src), '--out', str(out)])

    def test_exit_codes_determinism_and_fresh_output(self):
        data = world(zero)
        calls = []

        def verify(src, **kw):
            calls.append(kw)
            return 'screen', dict(reversed(list(data.items()))) if len(calls) > 1 else data

        def bad(src):
            raise ValueError('synthetic bad archive')

        with tempfile.TemporaryDirectory() as d:
            src, d = Path(d) / 'in', Path(d)
            src.mkdir()
            self.assertEqual(self.run_cli(verify, src, d / 'a'), 0)
            self.assertEqual(self.run_cli(verify, src, d / 'b'), 0)
            self.assertEqual(calls, [{}, {}])
            for name in ('score.json', 'summary.txt'):
                self.assertEqual((d / 'a' / name).read_bytes(), (d / 'b' / name).read_bytes())
            self.assertEqual(self.run_cli(bad, src, d / 'c'), 2)
            self.assertFalse((d / 'c').exists())
            self.assertEqual(self.run_cli(verify, src, d / 'a'), 2)
            self.assertEqual(self.run_cli(verify, src, src / 'x'), 2)
            self.assertEqual(list(src.iterdir()), [])


if __name__ == '__main__':
    unittest.main()
