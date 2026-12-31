"""Renderer tests on tiny SYNTHETIC records and arrays. No physics, no JAX, no measurements.

    python -m study.light.visuals.memory.test_render                 run tests
    python -m study.light.visuals.memory.test_render --samples DIR   write labelled fixture PNGs
"""
import contextlib
import hashlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np
from PIL import Image

from study.light.memory import score as S
from study.light.memory import test_score as F
from study.light.visuals.memory import render as R

N, B = F.N, F.B
LABEL = 'SYNTHETIC FIXTURE, NOT A MEASUREMENT'


def arrays(species, arm, first):
    """Invented (initial, final) split states: same visible body, marked placed differently."""
    y, x = np.mgrid[0:128, 0:128].astype(np.float64)
    wide = 15. if species == B else 11.

    def body(cy):
        return np.exp(-((y - cy) ** 2 + (x - 64) ** 2) / (2 * wide ** 2))

    def split(cy, layout):
        total = np.stack([body(cy) * g for g in (.3, .2, .1)])
        share = np.full((128, 128), .4)
        if layout == 'keep':
            share = .4 + (.3 if first == 'pN' else -.3) * np.tanh((y - cy) / 6)
        return np.stack((total * share, total * (1 - share)))

    layout = 'mix' if '_mix_' in arm else 'keep'
    shift = (4 if first == 'pN' else -4) if arm.endswith('flash') else 0
    return split(64, layout), split(64 + shift, layout)


def world(edit=None):
    records = F.world()
    if edit:
        edit(records)
    return records


def scored(records):
    return S.score('screen', records)


def loader(species, seed, arm, first):
    return arrays(species, arm, first)


def corners(records):
    """One invalid twin, one failed parent with recovered reads, one broken read, one negative start."""
    records[N, 3107, 'write_min', 'pS']['dark_equivalence'] = dict(density_max_abs=1e-3, travel_max_abs=0., ok=False)
    F.split_body(records[B, 3107, 'write_min', 'pN'], 200)
    F.split_body(records[N, 3107, 'read_min_mix_flash', 'pN'], 100)
    for f in F.SIGN:
        for x in records[N, 3108, 'read_min_keep_flash', f]['timeseries']:
            x['travel'] = (-np.asarray(x['travel'])).tolist()


class View(unittest.TestCase):
    def test_all_core_starts_and_both_signs(self):
        rows = R.outcome_rows(scored(world()))
        self.assertEqual([(r['key'], r['lamp']) for r in rows],
                         [(f'{s}__{d}', f) for s in (N, B) for d in range(3107, 3111) for f in ('pN', 'pS')])
        for r in rows:
            sign = F.SIGN[r['lamp']]
            self.assertAlmostEqual(r['raw_J_min'], sign * .1)
            self.assertAlmostEqual(r['adj_J_min'], .1)
            self.assertEqual((r['met'], r['erasure'], r['result']), (True, True, 'PASS'))

    def test_invalid_twin_and_failed_parent_hide_values_even_when_reads_recover(self):
        out = scored(world(corners))
        rows = {(r['key'], r['lamp']): r for r in R.outcome_rows(out)}
        twin, parent = rows[f'{N}__3107', 'pS'], rows[f'{B}__3107', 'pN']
        # failed write: the scorer drops derived J but keeps the locally healthy raw read;
        # invalid twins: the scorer keeps diagnostic numbers, which the view must not show
        failed = out['starts'][f'{B}__3107']
        self.assertIsNone(failed['memory']['directions']['pN']['min']['J'])
        raw = failed['paths']['read_min_keep_flash__pN']
        self.assertTrue(raw['healthy'])
        self.assertEqual(raw['series'][-1]['t'], 200)
        self.assertIsNotNone(raw['series'][-1]['whole'])
        self.assertIsNotNone(out['starts'][f'{N}__3107']['memory']['directions']['pS']['min']['J'])
        for r in (twin, parent):
            for k in ('raw_J_min', 'adj_J_min', 'adj_J_center', 'adj_E_keep', 'abs_E_mix', 'met', 'erasure'):
                self.assertIsNone(r[k], k)
        self.assertIn('INVALID TWINS', twin['result'])
        self.assertIn('UNHEALTHY', parent['result'])
        self.assertIn('write_min pN failed at t=200', ' '.join(parent['flags']))
        other = rows[f'{B}__3107', 'pS']
        self.assertIsNotNone(other['adj_J_min'])
        self.assertIsNone(other['met'])  # a start that cannot count is not judged
        neg = rows[f'{N}__3108', 'pS']
        self.assertLess(neg['adj_J_min'], 0)
        self.assertEqual((neg['met'], neg['result']), (False, 'MISS'))

    def test_failed_dark_hides_whole_start(self):
        out = scored(world(lambda r: F.split_body(r[N, 3109, 'dark', None], 700)))
        rows = [r for r in R.outcome_rows(out) if r['key'] == f'{N}__3109']
        self.assertTrue(all(r['adj_J_min'] is None and r['adj_J_dim'] is None for r in rows))
        late = scored(world(lambda r: F.split_body(r[N, 3109, 'dark', None], 720)))
        self.assertEqual({r['result'] for r in R.outcome_rows(late)}, {'PASS'})

    def test_secondary_lines_carry_eligibility(self):
        text = '\n'.join(R.secondary_lines(scored(world())))
        for want in ('Recoil', '8 of 8', 'healthy', 'eligible 12 of 12 (need 8)', 'dim mimic paths',
                     'Delay N', 'Delay B', '4 of 4'):
            self.assertIn(want, text)

    def test_branch_labels(self):
        out = scored(world(corners))
        good = R.branch(out, f'{B}__3108', 'keep_flash', 'pS')
        self.assertAlmostEqual(good['travel'], -.1)
        broken = R.branch(out, f'{N}__3107', 'mix_flash', 'pN')
        self.assertIsNone(broken['travel'])
        self.assertIn('broke at read t=100', broken['health'])
        self.assertIsNone(R.branch(out, f'{B}__3107', 'keep_flash', 'pN')['travel'])
        self.assertIsNone(R.branch(out, f'{N}__3107', 'keep_dark', 'pS')['travel'])


class Scales(unittest.TestCase):
    def test_one_scale_per_quantity_never_per_twin(self):
        data = {k: {f: {a: arrays(k, 'read_min_' + a, f) for a in R.BRANCHES} for f in R.LAMPS} for k in (N, B)}
        big = data[N]['pN']['mix_flash'][1].copy()
        big *= 2
        data[N]['pN']['mix_flash'] = (data[N]['pN']['mix_flash'][0], big)
        total, marked = R.scales(data)
        self.assertEqual(total, big.sum(axis=(0, 1)).max())
        self.assertGreaterEqual(marked, big[0].sum(axis=0).max())
        same = R.shade(np.full((2, 2), .25), 1.)
        self.assertTrue(np.array_equal(same, R.shade(np.full((2, 2), .25), 1.)))
        self.assertLess(same.sum(), R.shade(np.full((2, 2), .5), 1.).sum())

    def test_render_is_deterministic_and_complete(self):
        records = world(corners)
        a = R.render(scored(records), loader, LABEL)
        b = R.render(scored(records), loader, LABEL)
        self.assertEqual(sorted(a), ['example_bifida_3107.png', 'example_nodulus_3107.png', 'outcome.png'])
        self.assertEqual(a, b)
        for data in a.values():
            self.assertGreaterEqual(Image.open(io.BytesIO(data)).width, 1600)


class Cli(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.src = self.tmp / 'screen'
        (self.src / 'frames').mkdir(parents=True)
        self.records = world()
        for f in R.LAMPS:
            for species in (N, B):
                for b in R.BRANCHES:
                    arm = 'read_min_' + b
                    initial, final = arrays(species, arm, f)
                    path = self.src / 'frames' / f'{species}__3107__{arm}__{f}.npz'
                    np.savez_compressed(path, initial=initial, final=final)
                    self.records[species, 3107, arm, f]['frame_sha256'] = hashlib.sha256(path.read_bytes()).hexdigest()
        self.score = self.tmp / 'score.json'
        self.score.write_text(json.dumps(scored(self.records), sort_keys=True, indent=1, allow_nan=False) + '\n')
        self.out = self.tmp / 'figures'

    def run_cli(self, out=None, mode='screen'):
        err = io.StringIO()
        with mock.patch('study.light.memory.validate.verify', return_value=(mode, self.records)) as v, \
                contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
            code = R.main(['--input', str(self.src), '--score', str(self.score), '--out', str(out or self.out)])
        if v.called:
            self.assertEqual(v.call_args, mock.call(self.src.resolve()))  # strict: no synthetic opt-in
        return code, err.getvalue()

    def test_writes_three_pngs_and_leaves_input_alone(self):
        before = {p: p.read_bytes() for p in self.src.rglob('*.npz')}
        self.assertEqual(self.run_cli()[0], 0)
        self.assertEqual(len(list(self.out.glob('*.png'))), 3)
        self.assertEqual(before, {p: p.read_bytes() for p in self.src.rglob('*.npz')})

    def refused(self, why, **kw):
        code, err = self.run_cli(**kw)
        self.assertEqual(code, 2)
        self.assertIn(why, err)

    def test_refuses(self):
        self.refused('outside the input archive', out=self.src / 'figures')
        self.refused('outside the input archive', out=self.src)
        self.assertFalse((self.src / 'figures').exists())
        self.refused('only a genuine screen', mode='smoke')
        self.out.mkdir()
        self.refused('already exists')
        self.out.rmdir()
        (self.tmp / 'link').symlink_to(self.tmp / 'nowhere')
        self.refused('already exists', out=self.tmp / 'link')
        good = self.score.read_text()
        for bad in (good.replace('"supported"', '"missed_prediction"', 1), good + ' ', '{}'):
            self.score.write_text(bad)
            self.refused('does not match')
        self.score.write_text(good)
        self.records[N, 3107, 'dark', None]['synthetic_fixture'] = True
        self.refused('only a genuine screen')
        del self.records[N, 3107, 'dark', None]['synthetic_fixture']
        path = self.src / 'frames' / f'{N}__3107__read_min_keep_flash__pN.npz'
        path.write_bytes(path.read_bytes() + b'x')
        self.refused('changed since verification')
        self.assertFalse(self.out.exists())

    def test_real_verify_rejects_a_non_archive(self):
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            code = R.main(['--input', str(self.src), '--score', str(self.score), '--out', str(self.out)])
        self.assertEqual(code, 2)
        self.assertFalse(self.out.exists())


def samples(dst):
    dst.mkdir(parents=True, exist_ok=True)
    for name, data in R.render(scored(world(corners)), loader, LABEL).items():
        path = dst / f'SYNTHETIC_{name}'
        with path.open('xb') as f:
            f.write(data)
        print(path)


if __name__ == '__main__':
    if sys.argv[1:2] == ['--samples']:
        samples(Path(sys.argv[2]))
    else:
        unittest.main()
