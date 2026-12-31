"""Synthetic offline validator tests. No runner imports or physical evolution."""
from __future__ import annotations

import importlib
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
import warnings
import zipfile

import numpy as np

from study.light.intact import common as C
from study.light.retreat import common as K

try:
    from . import validate as V
except ImportError as exc:
    if exc.name != __package__:
        raise
    V = None


T, N, B = 'SPECIES_008_TENDRIL', 'SPECIES_016_NODULUS', 'SPECIES_029_BIFIDA'
SEED = 3197
MIN, DIM, OFF = (1., 0.), (.4, .4), (0., 0.)
COMMON = 'study.light.memory.common'


def schedules(species):
    out = {('dark', None): [(140 if species == T else 160, None, OFF)]}
    for first, other in [('pN', 'pS'), ('pS', 'pN')]:
        def add(arm, *pieces):
            out[arm, first] = pieces
        add('sort_switch', (60, first, MIN), (140, other, MIN))
        add('sort_off', (60, first, MIN), (140, None, OFF))
        add('sort_dim', (60, first, DIM), (140, other, DIM))
        if species == N:
            add('recoil_on', (40, first, MIN), (80, first, MIN))
            add('recoil_off', (40, first, MIN), (80, None, OFF))
            add('recoil_switch', (40, first, MIN), (80, other, MIN))
        if species != T:
            for write, gains in [('min', MIN), ('dim', DIM)]:
                add('write_' + write, (40, first, gains), (60, None, OFF))
                add('delay_' + write, (80, first, gains), (160, None, OFF))
                for layout in ('keep', 'mix'):
                    add(f'read_{write}_{layout}_flash', (40, 'uniform', MIN))
                    add(f'read_{write}_{layout}_dark', (40, None, OFF))
    return out


def sample(a, t):
    whole = a.sum(axis=(0, 1))
    return dict(C.sample(a, t), travel=[[0., 0., 0.], [0., 0., 0.]],
                q_y=K.quantiles(whole, K.cut_row(whole)[1]))


def write_json(path, value):
    path.write_text(json.dumps(value, allow_nan=False))


def read_json(path):
    return json.loads(path.read_text())


def fake_archive(root, manifest):
    for dirname in ('starts', 'records', 'frames'):
        (root / dirname).mkdir()
    native = np.zeros((3, 128, 128), dtype=np.float64)
    native[:, 60:69, 60:69] = np.random.default_rng(42).uniform(.05, .2, (3, 9, 9))
    split = C.split_start(native, 'scattered', SEED)
    total = split.sum(axis=0)
    frac = split[0].sum(axis=(1, 2)) / total.sum(axis=(1, 2))
    marked = frac[:, None, None] * total
    mix = np.stack((marked, total - marked))
    fields = {**C.lamps(), 'uniform': np.ones((128, 128)), None: np.zeros((128, 128))}
    field_digest = {(name, gains): C.H.array_digest(np.stack([g * field for g in gains]))
                    for name, field in fields.items() for gains in (MIN, DIM, OFF)}
    for species in (T, N, B):
        np.savez_compressed(root / 'starts' / f'{species}__{SEED}.npz', a=native)
        for (arm, first), pieces in schedules(species).items():
            ident = K.record_id(species, SEED, arm, first)
            read = arm.startswith('read_')
            a = mix if '_mix_' in arm else split
            times = np.arange(0, pieces[-1][0] + 1, 20, dtype=np.int64)
            frames = dict(steps=times, grids=np.stack([C.encode_frame(a)] * len(times)))
            if read or arm.startswith('write_'):
                frames['final'] = a
            if read:
                frames['initial'] = a
                if arm.endswith('_dark'):
                    frames['totals'] = np.stack([a.sum(axis=0)] * len(times))
            path = root / 'frames' / (ident + '.npz')
            np.savez_compressed(path, **frames)
            state = C.H.array_digest(a)
            cm = C.channel_mass(a).tolist()
            rec = dict(id=ident, mode='smoke', species=species, seed=SEED, arm=arm, first=first,
                       initial_sha256=state, frame_sha256=C.H.sha256_file(path),
                       tag_mass=K.origin_bands(a).sum(axis=(-3, -2, -1)).tolist(),
                       mass_lo=cm, mass_hi=cm, min_mass=0., tag_error=0., tag_mass_error=0.,
                       tag_min=0., travel_error=0., y_center=K.cut_row(a.sum(axis=(0, 1)))[0],
                       segments=[], timeseries=[sample(a, int(t)) for t in times],
                       switch_verified=True, native_block_error=0., controls=[], synthetic_fixture=True)
            if read:
                rec['parent_id'] = K.record_id(species, SEED, 'write_' + arm.split('_')[1], first)
            begin = 0
            for end, lamp, gains in pieces:
                for t in range(begin, end, 20):
                    rec['segments'].append(dict(t=t, lamp=lamp, effective_sha256=field_digest[lamp, gains],
                                                state_sha256=state, input_error=0.,
                                                step_error=0. if t in (begin, end - 20) else None))
                rec['controls'].append(dict(t=begin, expected_error=0., wrong_error=1e-5))
                rec['controls'].append(dict(t=end - 1, expected_error=0., wrong_error=1e-5))
                begin = end
            write_json(root / 'records' / (ident + '.json'), rec)
    write_json(root / 'manifest.json', manifest)
    seal(root)


def seal(root):
    write_json(root / 'complete.json', dict(records=75, payload_sha256=C.payload_digest(root)))


class ArchiveTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if V is None:
            raise AssertionError('missing offline validator')
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.root = Path(tmp.name)
        cls.manifest = dict(schema='memory-v1', mode='smoke', every=20, settle=20,
                            versions=C.F.VERSIONS, sources={}, records=75, updates=6040)
        fake_archive(cls.root, cls.manifest)

    def setUp(self):
        provider = type(sys)(COMMON)
        provider.manifest = lambda mode: self.manifest
        modules = patch.dict(sys.modules, {COMMON: provider})
        modules.start()
        self.addCleanup(modules.stop)
        sources = patch.object(V, '_bind_sources')
        sources.start()
        self.addCleanup(sources.stop)

    def verify(self, **kw):
        return V.verify(self.root, **{'allow_synthetic': True, **kw})

    def record(self, arm='write_min', first='pN', species=N):
        return self.root / 'records' / (K.record_id(species, SEED, arm, first) + '.json')

    def edit(self, path, change):
        self.remember(path)
        value = read_json(path)
        change(value)
        write_json(path, value)
        seal(self.root)

    def remember(self, path):
        self.addCleanup(seal, self.root)
        self.addCleanup(path.write_bytes, path.read_bytes())

    def change_npz(self, arm, change):
        rec = self.record(arm)
        path = self.root / 'frames' / rec.with_suffix('.npz').name
        self.remember(path)
        with np.load(path, allow_pickle=False) as z:
            arrays = {k: z[k] for k in z.files}
        change(arrays)
        np.savez_compressed(path, **arrays)
        self.edit(rec, lambda r: r.update(frame_sha256=C.H.sha256_file(path)))
        return arrays

    def rejects(self, message):
        return self.assertRaisesRegex(ValueError, message)

    def test_complete_archive_and_in_memory_only_dark_result(self):
        before = C.payload_digest(self.root)
        mode, rec = self.verify()
        self.assertEqual((mode, len(rec)), ('smoke', 75))
        key = (N, SEED, 'write_min', 'pN')
        eq = rec[key]['dark_equivalence']
        self.assertIs(eq['ok'], True)
        self.assertLessEqual(eq['density_max_abs'], 1e-12)
        self.assertEqual(eq['travel_max_abs'], 0.)
        self.assertNotIn('dark_equivalence', read_json(self.record()))
        self.assertEqual(C.payload_digest(self.root), before)

    def test_synthetic_requires_explicit_opt_in(self):
        with self.rejects('synthetic'):
            self.verify(allow_synthetic=False)

    def test_fixture_cannot_mix_marked_and_unmarked_records(self):
        self.edit(self.record(), lambda r: r.pop('synthetic_fixture'))
        with self.rejects('synthetic'):
            self.verify()

    def test_self_consistent_but_stale_manifest(self):
        self.edit(self.root / 'manifest.json', lambda m: m.update(notes='not current'))
        with self.rejects('manifest'):
            self.verify()

    def test_unrehashed_record_rejected(self):
        path = self.record()
        self.remember(path)
        path.write_text(path.read_text() + ' ')
        with self.rejects('receipt|payload'):
            self.verify()

    def test_duplicate_json_key_rejected_after_rehash(self):
        p = self.record()
        self.remember(p)
        p.write_text(p.read_text()[:-1] + ', "seed": 3197}')
        seal(self.root)
        with self.rejects('duplicate'):
            self.verify()

    def test_nonfinite_optional_metadata_rejected(self):
        p = self.record()
        self.remember(p)
        p.write_text(p.read_text()[:-1] + ', "optional": 1e999}')
        seal(self.root)
        with self.rejects('nonfinite'):
            self.verify()

    def test_symlink_with_matching_bytes_rejected(self):
        p = self.record()
        self.remember(p)
        alias_dir = tempfile.TemporaryDirectory()
        self.addCleanup(alias_dir.cleanup)
        other = Path(alias_dir.name) / 'alias-target'
        self.addCleanup(other.unlink)
        p.rename(other)
        self.addCleanup(p.unlink)
        p.symlink_to(other)
        with self.rejects('symlink'):
            self.verify()

    def test_wrong_seed_in_rehashed_record(self):
        self.edit(self.record(), lambda r: r.update(seed=3107))
        with self.rejects('seed'):
            self.verify()

    def test_wrong_field_with_correct_lamp_name(self):
        self.edit(self.record('write_dim'), lambda r: r['segments'][0].update(
            effective_sha256=read_json(self.record())['segments'][0]['effective_sha256']))
        with self.rejects('effective'):
            self.verify()

    def test_input_error_is_required_even_without_step_control(self):
        self.edit(self.record('delay_min'), lambda r: r['segments'][1].update(input_error=None))
        with self.rejects('input_error'):
            self.verify()

    def test_missing_last_piece_step_control(self):
        self.edit(self.record('sort_switch'), lambda r: r['segments'][-1].update(step_error=None))
        with self.rejects('step_error'):
            self.verify()

    def test_smoke_flag_does_not_replace_pre_switch_control(self):
        self.edit(self.record('sort_switch'), lambda r: r['controls'].pop(1))
        with self.rejects('controls'):
            self.verify()

    def test_smoke_wrong_control_must_be_distinguishable(self):
        self.edit(self.record('write_min'), lambda r: r['controls'][1].update(wrong_error=1e-8))
        with self.rejects('wrong_error'):
            self.verify()

    def test_exact_actual_update_controls_are_accepted(self):
        _, records = self.verify()
        for arm, first, times in [('recoil_switch', 'pN', [0, 39, 40, 79]),
                                  ('recoil_on', 'pN', [0, 39, 40, 79]),
                                  ('dark', None, [0, 159]),
                                  ('read_min_keep_flash', 'pN', [0, 39])]:
            with self.subTest(arm=arm):
                controls = records[N, SEED, arm, first]['controls']
                self.assertEqual([c['t'] for c in controls], times)

    def test_actual_update_controls_reject_missing_t79_even_with_last_block_step_error(self):
        path = self.record('recoil_switch')
        self.assertEqual(read_json(path)['controls'][-1]['t'], 79)
        self.assertEqual(read_json(path)['segments'][-1]['step_error'], 0.)
        self.edit(path, lambda r: r['controls'].pop())
        with self.rejects('controls'):
            self.verify()

    def test_actual_update_controls_require_single_piece_dark_end(self):
        self.edit(self.record('dark', None), lambda r: r['controls'].pop())
        with self.rejects('controls'):
            self.verify()

    def test_actual_update_controls_require_single_piece_flash_end(self):
        self.edit(self.record('read_min_keep_flash'), lambda r: r['controls'].pop())
        with self.rejects('controls'):
            self.verify()

    def test_actual_update_controls_require_same_lamp_second_piece_end(self):
        self.edit(self.record('recoil_on'), lambda r: r['controls'].pop())
        with self.rejects('controls'):
            self.verify()

    def test_actual_update_controls_reject_extra_update(self):
        self.edit(self.record('recoil_switch'), lambda r: r['controls'].insert(1, dict(r['controls'][0], t=1)))
        with self.rejects('controls'):
            self.verify()

    def test_actual_update_controls_reject_duplicate_update(self):
        self.edit(self.record('recoil_switch'), lambda r: r['controls'].append(r['controls'][-1]))
        with self.rejects('controls'):
            self.verify()

    def test_actual_update_controls_reject_shuffled_updates(self):
        self.edit(self.record('recoil_switch'), lambda r: r['controls'].reverse())
        with self.rejects('controls'):
            self.verify()

    def test_cross_study_minority_prefix_state(self):
        self.edit(self.record('delay_min'), lambda r: r['segments'][0].update(state_sha256='e' * 64))
        with self.rejects('prefix.*state_sha256'):
            self.verify()

    def test_cross_study_dim_prefix_sample(self):
        self.edit(self.record('sort_dim'), lambda r: r['timeseries'][1]['travel'][0].__setitem__(0, .1))
        with self.rejects('prefix.*sample'):
            self.verify()

    def test_same_recoil_prefix_includes_step_error(self):
        self.edit(self.record('recoil_off'), lambda r: r['segments'][0].update(step_error=1e-11))
        with self.rejects('prefix.*step_error'):
            self.verify()

    def test_read_parent_not_just_any_valid_write(self):
        self.edit(self.record('read_min_keep_flash'), lambda r: r.update(
            parent_id=K.record_id(N, SEED, 'write_min', 'pS')))
        with self.rejects('parent_id'):
            self.verify()

    def test_keep_must_match_parent_below_display_precision(self):
        def change(a):
            value = a['initial']
            y, x = np.unravel_index(value[0, 0].argmax(), value[0, 0].shape)
            value[0, 0, y, x] = np.nextafter(value[0, 0, y, x], 1.)
        self.change_npz('read_min_keep_flash', change)
        with self.rejects('initial|keep'):
            self.verify()

    def test_valid_whole_and_mass_do_not_substitute_for_exact_mix(self):
        keep = self.root / 'frames' / self.record('read_min_keep_flash').with_suffix('.npz').name
        with np.load(keep, allow_pickle=False) as z:
            wrong = z['initial']
        self.change_npz('read_min_mix_flash', lambda a: a.update(initial=wrong))
        with self.rejects('mix'):
            self.verify()

    def test_write_final_bound_to_last_state_digest(self):
        def change(a):
            a['final'][0, 0, 60, 60] += 1e-9
        self.change_npz('write_min', change)
        with self.rejects('final.*digest'):
            self.verify()

    def test_dark_total_at_intermediate_step_bound_to_sample(self):
        def change(a):
            a['totals'][1] = np.roll(a['totals'][1], 1, axis=-2)
        self.change_npz('read_min_keep_dark', change)
        with self.rejects('total.*(sample|moment|quantile)'):
            self.verify()

    def test_smoke_dark_equivalence_uses_every_sample_not_endpoints(self):
        def change(r):
            r['timeseries'][1]['travel'][0][0] = 1e-5
        self.edit(self.record('read_min_mix_dark'), change)
        with self.rejects('dark equivalence'):
            self.verify()

    def test_forged_dark_equivalence_not_admitted(self):
        self.edit(self.record(), lambda r: r.update(dark_equivalence={'ok': True}))
        with self.rejects('dark_equivalence'):
            self.verify()

    def test_frame_steps_must_be_int64(self):
        self.change_npz('write_min', lambda a: a.update(steps=a['steps'].astype(np.int32)))
        with self.rejects('steps.*dtype|dtype.*steps'):
            self.verify()

    def test_object_payload_not_loaded(self):
        self.change_npz('write_min', lambda a: a.update(final=a['final'].astype(object)))
        with self.rejects('NPZ|dtype|object'):
            self.verify()

    def test_duplicate_npz_member_not_loaded(self):
        rec = self.record()
        path = self.root / 'frames' / rec.with_suffix('.npz').name
        self.remember(path)
        with warnings.catch_warnings(), zipfile.ZipFile(path, 'a', compression=zipfile.ZIP_DEFLATED) as z:
            warnings.simplefilter('ignore', UserWarning)
            z.writestr('steps.npy', z.read('steps.npy'))
        self.edit(rec, lambda r: r.update(frame_sha256=C.H.sha256_file(path)))
        with self.rejects('NPZ.*members'):
            self.verify()


if __name__ == '__main__':
    unittest.main()
