"""Strict offline verification and scoring of a `retreat-v1` archive; no JAX, no simulation.

PROTOCOL.md is the frozen rule.  Exit status 2 means the archive is invalid; an honest miss
or a broken body is a valid result and exits 0.
"""
from __future__ import annotations

import argparse
import importlib
import math
import re
import sys
import zipfile
from functools import lru_cache
from pathlib import Path

import numpy as np

from study.light.intact import common as C

SCHEMA = 'retreat-v1'
SPECIES = ('SPECIES_008_TENDRIL', 'SPECIES_016_NODULUS', 'SPECIES_029_BIFIDA')
MODES = {
    'screen': dict(seeds=[3103, 3104, 3105, 3106], settle=360, half=1000, every=20, steps=2000, frame_every=100),
    'smoke': dict(seeds=[3198], settle=20, half=40, every=20, steps=80, frame_every=20),
}
LAMPS = ('pN', 'pS')
AWAY = dict(pN=1, pS=-1)  # positive y is south
GAINS = dict(full=(1., 1.), dim=(.4, .4), immutable=(1., 0.), reverse=(1., 1.), dark=(0., 0.))
PATHS = (('dark', None), *((arm, first) for arm in ('full', 'dim', 'immutable', 'reverse') for first in LAMPS))
BANDS = ('north', 'middle', 'south')
LEVELS = ('bias', 'sustained', 'transfer', 'countersteer')
SUPPORT = 10
SIZE_LIMIT = 200_000_000
MAX_CENTER_STEP = 32.
MASS_RTOL, TAG_RTOL, TAG_ATOL, TAG_FLOOR, INPUT_ATOL, STEP_ATOL = 1e-10, 1e-9, 1e-9, -1e-10, 1e-12, 1e-10
HEX = re.compile(r'[0-9a-f]{64}')
REQUIRED_SOURCES = (
    'engine/__init__.py', 'engine/neural_field.py', 'study/light/fable/common.py',
    'study/light/graft/helpers.py', 'study/light/graft/run.py', 'study/light/results/graft/guest-lamps.npz',
    'study/light/intact/common.py', 'study/light/intact/run.py',
    *(f'study/light/retreat/{f}' for f in ('__init__.py', 'common.py', 'run.py', 'score.py', 'PROTOCOL.md')),
    *(f'outputs/species/{s}_genome.json' for s in SPECIES))
RECORD_KEYS = ('id mode species seed arm first initial_sha256 frame_sha256 tag_mass mass_lo mass_hi min_mass '
               'tag_error tag_mass_error tag_min segments timeseries').split()


def need(ok, what):
    if not ok:
        raise ValueError(what)


def arr(raw, shape, where):
    x = np.asarray(raw)
    need(x.shape == shape and x.dtype.kind in 'iuf' and np.isfinite(x).all(), where)
    return x.astype(np.float64)


def num(x, where):
    need(type(x) in (int, float) and math.isfinite(x), where)
    return float(x)


def rid(species, seed, arm, first):
    return f'{species}__{seed}__{arm}__{first or "off"}'


def lamp_at(arm, first, t, half):
    if arm == 'dark':
        return None
    if t < half:
        return first
    return LAMPS[1 - LAMPS.index(first)] if arm == 'reverse' else None


def expected_input(arm, lamp):
    field = C.offered(lamp)
    g = GAINS[arm] if lamp is not None else (0., 0.)
    return np.stack((g[0] * field, g[1] * field))


@lru_cache(maxsize=None)
def input_digest(arm, lamp):
    return C.H.array_digest(expected_input(arm, lamp))


# ------------------------------------------------------------------ archive checks

def read_npz(path, names, limit):
    with zipfile.ZipFile(path) as z:
        files = z.infolist()
        need(sorted(i.filename for i in files) == sorted(n + '.npy' for n in names)
             and sum(i.file_size for i in files) <= limit, f'{path.name}: NPZ members/size')
    with np.load(path, allow_pickle=False) as z:
        return [z[n] for n in names]


def expect_files(path, wanted):
    need(path.is_dir(), f'{path.name}: not a directory')
    actual = {p.name for p in path.iterdir()}
    need(actual == set(wanted), f'{path.name}: missing {sorted(set(wanted) - actual)[:4]}, '
         f'extra {sorted(actual - set(wanted))[:4]}')
    need(all(p.is_file() for p in path.iterdir()), f'{path.name}: non-regular file')


def check_manifest(m, mode):
    p = MODES[mode]
    frames = list(range(0, p['steps'] + 1, p['frame_every']))
    for k, v in dict(schema=SCHEMA, mode=mode, seeds=p['seeds'], species=list(SPECIES), settle=p['settle'],
                     half=p['half'], every=p['every'], frames=frames).items():
        need(m.get(k) == v, f'manifest: wrong {k}')
    R = importlib.import_module('study.light.retreat.common')
    need(m == R.manifest(mode), 'stale manifest, source, or input mismatch')
    sources = m.get('sources')
    need(isinstance(sources, dict) and set(REQUIRED_SOURCES) <= set(sources), 'manifest: missing runtime sources')
    for rel, digest in sources.items():
        need(not Path(rel).is_absolute() and '..' not in Path(rel).parts and (C.ROOT / rel).is_file()
             and C.H.sha256_file(C.ROOT / rel) == digest, f'manifest: source hash mismatch {rel}')
    for rel in sources.keys() & C.F.PINNED.keys():
        need(sources[rel] == C.F.PINNED[rel], f'pinned input mismatch {rel}')
    return p, frames


def check_sample(s, t, where):
    need(set(s) == {'t', 'channel_mass', 'components', 'peak', 'whole', 'blind', 'travel', 'q_y'}
         and type(s['t']) is int and s['t'] == t, where + 'sample schema/time')
    cm = arr(s['channel_mass'], (2, C.CHANNELS), where + 'channel mass')
    peak = arr(s['peak'], (2,), where + 'peak')
    need(np.all(cm >= 0.) and np.all(peak > 0.) and peak[1] <= peak[0], where + 'mass/peak bounds')
    for pop in ('whole', 'blind'):
        moment = arr(s[pop], (2, 2), where + 'moment')
        need(np.all(np.linalg.norm(moment, axis=1) <= 1. + 1e-12), where + 'moment bounds')
    parts = s['components']
    need(isinstance(parts, list), where + 'components')
    if parts:
        c = arr(parts, (len(parts), 3), where + 'components')
        slack = 1e-10 * cm.sum()
        need(np.all(c[:, 0] >= C.F.BODY_MIN_AREA) and np.all(c >= 0.) and np.all(c[:, 2] <= c[:, 1] + slack)
             and c[:, 1].sum() <= cm.sum() + slack and c[:, 2].sum() <= cm[1].sum() + slack,
             where + 'component bounds')
    arr(s['travel'], (2, 3), where + 'travel')
    q = arr(s['q_y'], (3,), where + 'q_y')
    need(q[0] <= q[1] <= q[2], where + 'quantile order')


def sample_match(a, b):
    if a['t'] != b['t'] or len(a['components']) != len(b['components']):
        return False
    return all(np.allclose(a[k], b[k], atol=1e-12, rtol=1e-12)
               for k in ('whole', 'blind', 'channel_mass', 'peak', 'components', 'travel', 'q_y') if k in b)


def check_frame(frame, sample, where):
    """A uint8 frame must be compatible with the full-precision sample beside it."""
    cm = np.asarray(sample['channel_mass'])
    for i, (pop, mass) in enumerate((('whole', cm.sum()), ('blind', cm[1].sum()))):
        img, step = frame[i], sample['peak'][i] / 255.
        y = img * step
        lower = np.maximum(0., y - step / 2.)
        upper = np.minimum(sample['peak'][i], y + step / 2.)
        eps = 1e-10 * mass
        need(img.max() == 255 and lower.sum() <= mass + eps and upper.sum() >= mass - eps,
             where + 'frame mass incompatible')
        err = np.maximum(y - lower, upper - y).sum()
        need(np.all(np.abs(np.asarray(C.F.moments(y)) * y.sum() - np.asarray(sample[pop]) * mass) <= err + eps),
             where + 'frame moments incompatible')


def check_record(src, ident, species, seed, arm, first, mode, a0, frame_times):
    p = MODES[mode]
    where = ident + ': '
    rec = C.read_json(src / 'records' / (ident + '.json'))
    keys = RECORD_KEYS + (['switch_verified'] if mode == 'smoke' else [])
    need(isinstance(rec, dict) and set(keys) <= set(rec), where + 'record schema')
    for k, v in dict(id=ident, mode=mode, species=species, seed=seed, arm=arm, first=first).items():
        need(rec[k] == v and type(rec[k]) is type(v), where + f'wrong {k}')
    if mode == 'smoke':
        need(rec['switch_verified'] is True, where + 'switch not verified')
    need(rec['initial_sha256'] == C.H.array_digest(a0), where + 'initial split state digest')

    initial = a0.sum(axis=(-2, -1))
    total = initial.sum()
    tags = arr(rec['tag_mass'], (2, 3), where + 'tag_mass')
    need(np.all(tags >= 0.) and np.all(np.abs(tags.sum(axis=1) - initial.sum(axis=1)) <= TAG_RTOL * total)
         and np.all(np.abs(tags.sum(axis=0) - total / 3.) <= TAG_RTOL * total) and np.all(tags.sum(axis=0) > 0.),
         where + 'tag_mass is not mass thirds of the split state')
    for k in ('mass_lo', 'mass_hi'):
        x = arr(rec[k], (2, C.CHANNELS), where + k)
        need(np.all(np.abs(x - initial) <= MASS_RTOL * initial), where + 'physical mass not conserved')
    need(np.all(np.asarray(rec['mass_lo']) <= np.asarray(rec['mass_hi'])), where + 'mass extrema order')
    need(num(rec['min_mass'], where + 'min_mass') >= 0., where + 'negative material')
    need(0. <= num(rec['tag_error'], where + 'tag_error') <= TAG_ATOL, where + 'tags do not sum to state')
    need(0. <= num(rec['tag_mass_error'], where + 'tag_mass_error') <= TAG_RTOL, where + 'tag mass not conserved')
    need(num(rec['tag_min'], where + 'tag_min') >= TAG_FLOOR, where + 'negative tag')

    segments, half, every, steps = rec['segments'], p['half'], p['every'], p['steps']
    need(isinstance(segments, list) and len(segments) == steps // every, where + 'segment count')
    controls = {0, half - every, half, steps - every}
    for i, g in enumerate(segments):
        t = i * every
        at = f'{where}segment t={t} '
        need(set(g) >= {'t', 'lamp', 'effective_sha256', 'state_sha256', 'input_error', 'step_error'}
             and type(g['t']) is int and g['t'] == t, at + 'schema/time')
        lamp = lamp_at(arm, first, t, half)
        need(g['lamp'] == lamp, at + 'wrong lamp schedule')
        need(g['effective_sha256'] == input_digest(arm, lamp), at + 'wrong effective input')
        need(isinstance(g['state_sha256'], str) and HEX.fullmatch(g['state_sha256']), at + 'state digest')
        for k, tol in (('input_error', INPUT_ATOL), ('step_error', STEP_ATOL)):
            need(g[k] is not None or t not in controls, at + f'missing required {k}')
            need(g[k] is None or 0. <= num(g[k], at + k) <= tol, at + f'{k} above tolerance')

    samples = rec['timeseries']
    times = list(range(0, steps + 1, every))
    need(isinstance(samples, list) and len(samples) == len(times), where + 'sample count')
    for s, t in zip(samples, times):
        at = f'{where}t={t} '
        check_sample(s, t, at)
        need(np.all(np.abs(np.asarray(s['channel_mass']) - initial) <= MASS_RTOL * initial),
             at + 'sampled mass not conserved')
    travel = np.asarray([s['travel'] for s in samples], dtype=np.float64)
    need(np.all(travel[0] == 0.) and np.all(np.abs(np.diff(travel, axis=0)) <= every),
         where + 'travel not zero at start or faster than one cell per update')
    reference = C.sample(a0, 0)
    need(sample_match(samples[0], reference), where + 'step-0 sample differs from the split state')

    fp = src / 'frames' / (ident + '.npz')
    need(C.H.sha256_file(fp) == rec['frame_sha256'], where + 'frame digest')
    shape = (len(frame_times), 2, C.SIZE, C.SIZE)
    grids, stamps = read_npz(fp, ('grids', 'steps'), math.prod(shape) + 4096)
    need(grids.dtype == np.uint8 and grids.shape == shape and stamps.dtype.kind in 'iu'
         and np.array_equal(stamps, frame_times), where + 'frame dtype/shape/steps')
    need(np.all(np.abs(grids[0].astype(int) - C.encode_frame(a0)) <= 1), where + 'step-0 frame differs')
    for grid, t in zip(grids, frame_times):
        check_frame(grid, samples[t // every], f'{where}t={t} ')
    return rec, grids


def verify(src):
    """Check the whole tree and return (mode, {(species, seed): {(arm, first): record}})."""
    src = Path(src)
    need(src.is_dir() and {p.name for p in src.iterdir()} ==
         {'manifest.json', 'complete.json', 'records', 'frames', 'starts'}, 'wrong archive root roster')
    need(not src.is_symlink() and not any(p.is_symlink() for p in src.rglob('*')), 'archive contains symlink')
    need(sum(p.stat().st_size for p in src.rglob('*') if p.is_file()) <= SIZE_LIMIT, 'archive too large')
    manifest = C.read_json(src / 'manifest.json')
    mode = manifest.get('mode') if isinstance(manifest, dict) else None
    need(mode in MODES, 'unknown mode')
    p, frame_times = check_manifest(manifest, mode)
    starts = [(s, seed) for s in SPECIES for seed in p['seeds']]
    ids = [rid(s, seed, *path) for s, seed in starts for path in PATHS]
    expect_files(src / 'records', [i + '.json' for i in ids])
    expect_files(src / 'frames', [i + '.npz' for i in ids])
    expect_files(src / 'starts', [C.key(s, seed) + '.npz' for s, seed in starts])
    receipt = C.read_json(src / 'complete.json')
    need(receipt == dict(records=len(ids), payload_sha256=C.payload_digest(src)),
         'completion receipt or payload digest mismatch')
    out = {}
    for species, seed in starts:
        key = C.key(species, seed)
        a, = read_npz(src / 'starts' / (key + '.npz'), ('a',), C.CHANNELS * C.SIZE**2 * 8 + 512)
        need(a.dtype == np.float64 and a.shape == (C.CHANNELS, C.SIZE, C.SIZE) and np.isfinite(a).all()
             and (a >= 0.).all() and a.sum() > 0., key + ': bad settled state')
        a0 = C.split_start(a, 'scattered', seed)
        records, grids = {}, {}
        for arm, first in PATHS:
            records[arm, first], grids[arm, first] = check_record(
                src, rid(species, seed, arm, first), species, seed, arm, first, mode, a0, frame_times)
        for path in PATHS[1:]:
            need(np.allclose(records[path]['tag_mass'], records['dark', None]['tag_mass'],
                             rtol=TAG_RTOL, atol=0.), key + ': tag_mass differs between paired paths')
            need(sample_match(records[path]['timeseries'][0], records['dark', None]['timeseries'][0]),
                 key + ': paired paths differ at step 0')
        for first in LAMPS:
            full, rev = records['full', first], records['reverse', first]
            blocks, n = p['half'] // p['every'], p['half'] // p['every'] + 1
            need(all(x['state_sha256'] == y['state_sha256'] and x['effective_sha256'] == y['effective_sha256']
                     for x, y in zip(full['segments'][:blocks], rev['segments'][:blocks])),
                 f'{key} {first}: reverse/full prefix state differs')
            need(all(sample_match(x, y) for x, y in zip(full['timeseries'][:n], rev['timeseries'][:n])),
                 f'{key} {first}: reverse/full prefix samples differ')
            shared = sum(t <= p['half'] for t in frame_times)
            need(np.array_equal(grids['full', first][:shared], grids['reverse', first][:shared]),
                 f'{key} {first}: reverse/full prefix frames differ')
        out[species, seed] = records
    return mode, out


# ------------------------------------------------------------------ measurements and decisions

def circular(samples, pop):
    """Unwrapped signed y displacement of a circular center, or why it is undefined."""
    m = np.asarray([s[pop] for s in samples], dtype=np.float64)
    if np.any(np.linalg.norm(m[:, 0], axis=1) < C.F.MIN_MOMENT):
        return None, 'low_moment'
    y = np.arctan2(m[:, 0, 1], m[:, 0, 0]) * C.SIZE / (2 * np.pi)
    d = (np.diff(y) + C.SIZE / 2.) % C.SIZE - C.SIZE / 2.
    if np.any(np.abs(d) >= MAX_CENTER_STEP):
        return None, 'center_jump'
    return np.concatenate(([0.], np.cumsum(d))), 'ok'


def measure(rec):
    s = rec['timeseries']
    times = [x['t'] for x in s]
    w = np.asarray(rec['tag_mass'], dtype=np.float64)
    travel = np.asarray([x['travel'] for x in s], dtype=np.float64)
    q = np.asarray([x['q_y'] for x in s], dtype=np.float64)
    whole_c, whole_g = circular(s, 'whole')
    blind_c, blind_g = circular(s, 'blind')
    body = {int(t): bad for t, bad in C.body_report(s, True).items()}
    return dict(times=times, whole=(travel * w).sum(axis=(1, 2)) / w.sum(),
                bands=(travel * w).sum(axis=1) / w.sum(axis=0),
                classes=(travel * w).sum(axis=2) / w.sum(axis=1),
                class_bands=travel, q=q - q[0], center=dict(whole=whole_c, blind=blind_c),
                geometry=dict(whole=whole_g, blind=blind_g), body=body,
                healthy=not body and whole_g == blind_g == 'ok')


def health_report(m, t):
    failed = [k for k in sorted(m['body']) if k <= t]
    return dict(through_t=t, body_ok=not failed, first_body_failure_t=failed[0] if failed else None,
                body_failures=m['body'][failed[0]] if failed else [],
                geometry_full_run=m['geometry'], healthy_full_run=m['healthy'])


def values(x):
    return np.asarray(x, dtype=np.float64).tolist()


def describe(ms, t):
    """Signed values at time t for one start: raw paths and dark-relative contrasts."""
    dark = ms['dark', None]
    i = dark['times'].index(t)

    def raw(m):
        return dict(whole=float(m['whole'][i]), bands=values(m['bands'][i]),
                    marked=float(m['classes'][i, 0]), unmarked=float(m['classes'][i, 1]),
                    class_separation_unmarked_minus_marked=float(m['classes'][i, 1] - m['classes'][i, 0]),
                    class_bands=values(m['class_bands'][i]), q10_q50_q90_motion=values(m['q'][i]),
                    circular_center={k: None if v is None else float(v[i]) for k, v in m['center'].items()})

    def contrast(n, s):
        d_n = {k: np.asarray(n[k]) - np.asarray(dark_raw[k]) for k in keys}
        d_s = {k: np.asarray(dark_raw[k]) - np.asarray(s[k]) for k in keys}
        out = {k: dict(D_N=values(d_n[k]), D_S=values(d_s[k]), R=values((d_n[k] + d_s[k]) / 2.)) for k in keys}
        out['circular_center'] = {}
        for pop in ('whole', 'blind'):
            vals = [x['circular_center'][pop] for x in (n, s, dark_raw)]
            if None in vals:
                out['circular_center'][pop] = None
            else:
                a, b, d = vals
                out['circular_center'][pop] = dict(D_N=a - d, D_S=d - b, R=(a - b) / 2.)
        return out

    keys = ('whole', 'bands', 'marked', 'unmarked', 'class_bands', 'q10_q50_q90_motion')
    dark_raw = raw(dark)
    out = dict(raw=dict(dark=dark_raw), contrast={})
    for arm in ('full', 'dim', 'immutable', 'reverse'):
        pair = {first: raw(ms[arm, first]) for first in LAMPS}
        out['raw'][arm] = pair
        out['contrast'][arm] = contrast(pair['pN'], pair['pS'])
    r = {arm: out['contrast'][arm] for arm in ('full', 'dim', 'immutable')}
    out['R_gaps'] = {f'{a}_minus_{b}': {k: values(np.subtract(r[a][k]['R'], r[b][k]['R']))
                                        for k in ('whole', 'bands', 'unmarked')}
                     for a, b in (('full', 'dim'), ('full', 'immutable'), ('dim', 'immutable'))}
    return out


def verdict(checks):
    """checks: ordered (name, bool); every component is kept, the first failure is named."""
    failed = [name for name, ok in checks if not ok]
    return dict(passed=not failed, first_failure=failed[0] if failed else None,
                components={name: bool(ok) for name, ok in checks})


def judge(ms):
    """Four nested or separate decisions for one screen start (nine measured paths)."""
    dark = ms['dark', None]
    at = dark['times'].index
    i4, i10, i20 = at(400), at(1000), at(2000)

    def D(arm, series, i):
        """(D_N, D_S) of one series; positive is away from that lamp relative to darkness."""
        get = lambda m: m[series[0]][i] if len(series) == 1 else m[series[0]][i][series[1]]
        return get(ms[arm, 'pN']) - get(dark), get(dark) - get(ms[arm, 'pS'])

    def R(arm, series, i):
        n, s = D(arm, series, i)
        return (n + s) / 2.

    def away(arm, i):
        return [(f'{arm}_{f}_world_travel_away_t1000', AWAY[f] * ms[arm, f]['whole'][i] > 0.) for f in LAMPS]

    def healthy(*arms):
        return [('dark_healthy', dark['healthy']),
                *((f'{a}_{f}_healthy', ms[a, f]['healthy']) for a in arms for f in LAMPS)]

    def positive(arm, name, series, i, t):
        n, s = D(arm, series, i)
        return [(f'{arm}_{name}_D_N_positive_t{t}', n > 0.), (f'{arm}_{name}_D_S_positive_t{t}', s > 0.)]

    bias = [*healthy('full'), *positive('full', 'whole', ('whole',), i10, 1000)]

    r4, r10, r20 = (R('full', ('whole',), i) for i in (i4, i10, i20))
    sustained = [*bias, *away('full', i10), ('full_R1000_at_least_1', r10 >= 1.),
                 ('full_R1000_above_R400', r10 > r4), ('full_R2000_retains_80pct', r20 >= .8 * r10)]
    for b, name in enumerate(BANDS):
        sustained += [(f'full_band_{name}_R1000_at_least_half_whole', R('full', ('bands', b), i10) >= .5 * r10),
                      (f'full_band_{name}_R2000_positive', R('full', ('bands', b), i20) > 0.)]
    for i, t in ((i10, 1000), (i20, 2000)):
        sustained += positive('full', 'median', ('q', 1), i, t)

    transfer = [('full_sustained', verdict(sustained)['passed']), *healthy('immutable')]
    transfer += positive('immutable', 'whole', ('whole',), i10, 1000)
    transfer += positive('immutable', 'blind', ('classes', 1), i10, 1000)
    transfer += away('immutable', i10)
    for name, series in (('whole', ('whole',)), ('blind', ('classes', 1))):
        a, b = R('immutable', series, i10), R('immutable', series, i20)
        transfer += [(f'immutable_{name}_R1000_at_least_40pct_full', a >= .4 * r10),
                     (f'immutable_{name}_R2000_retains_80pct', b >= .8 * a)]
    for b, name in enumerate(BANDS):
        for i, t in ((i10, 1000), (i20, 2000)):
            x = (ms['immutable', 'pN']['class_bands'][i][1][b] - dark['class_bands'][i][1][b]
                 + dark['class_bands'][i][1][b] - ms['immutable', 'pS']['class_bands'][i][1][b]) / 2.
            transfer.append((f'immutable_blind_band_{name}_R{t}_positive', x > 0.))

    counter = [*healthy('full', 'reverse'), ('full_directional_bias', verdict(bias)['passed'])]
    after = {}
    for f in LAMPS:
        new = -AWAY[f]  # the second lamp is opposite, so the away direction flips
        rev, full = ms['reverse', f], ms['full', f]
        d_rev = rev['whole'][i20] - rev['whole'][i10]
        d_full = full['whole'][i20] - full['whole'][i10]
        rel = (rev['bands'][i20] - rev['bands'][i10]) - (full['bands'][i20] - full['bands'][i10])
        counter += [(f'first_{f}_reverse_moves_new_away', new * d_rev > 0.),
                    (f'first_{f}_reverse_beats_released_twin', new * (d_rev - d_full) > 0.),
                    *((f'first_{f}_band_{name}_relative_to_twin', new * rel[b] > 0.)
                      for b, name in enumerate(BANDS))]
        after[f] = dict(new_away_sign=new, reverse_change=float(d_rev), released_change=float(d_full),
                        band_change_minus_released=values(rel),
                        reverse_band_change=values(rev['bands'][i20] - rev['bands'][i10]))

    band_r = {str(t): [float(R('full', ('bands', b), i)) for b in range(3)] for i, t in ((i10, 1000), (i20, 2000))}
    return dict(levels=dict(bias=verdict(bias), sustained=verdict(sustained), transfer=verdict(transfer),
                            countersteer=verdict(counter)),
                after_switch_2000_minus_1000=after,
                full_band_R=band_r, full_band_R_spread={t: max(v) - min(v) for t, v in band_r.items()})


def score(mode, data):
    starts, judged = {}, []
    for (species, seed), records in data.items():
        ms = {path: measure(rec) for path, rec in records.items()}
        dark = ms['dark', None]
        end = MODES[mode]['steps']
        times = (400, 1000, 2000) if mode == 'screen' else (MODES[mode]['half'], end)
        entry = dict(species=species, seed=seed, dark_healthy=dark['healthy'],
                     health={f'{arm}__{first or "off"}': [health_report(ms[arm, first], t) for t in times]
                             for arm, first in PATHS},
                     signed={str(t): describe(ms, t) for t in times})
        if mode == 'screen':
            entry.update(judge(ms))
            judged.append(entry)
        starts[C.key(species, seed)] = entry
    out = dict(schema=SCHEMA, mode=mode, integrity='pass', starts_expected=len(data),
               dark_healthy_starts=sum(s['dark_healthy'] for s in starts.values()), starts=starts)
    out['untestable_dark_starts'] = [k for k, s in starts.items() if not s['dark_healthy']]
    if mode == 'smoke':
        out['scientific_status'] = 'not_tested_smoke'
        return out
    out['scientific_status'] = 'scored_exploratory'
    enough = out['dark_healthy_starts'] >= SUPPORT
    out['decisions'] = {}
    for level in LEVELS:
        n = sum(s['levels'][level]['passed'] for s in judged)
        status = ('not_established_insufficient_intact_controls' if not enough
                  else 'cohort_support' if n >= SUPPORT else 'not_established')
        out['decisions'][level] = dict(passed=n, of=len(data), required=SUPPORT, status=status)
    return out


def summary(out):
    lines = [f"Flux Lenia mirrored retreat ({out['schema']}, {out['mode']})",
             'Archive integrity: pass',
             f"Healthy dark controls: {out['dark_healthy_starts']} of {out['starts_expected']}"]
    if out['mode'] == 'smoke':
        lines.append('Smoke is an integrity rehearsal only. No scientific result.')
        return '\n'.join(lines) + '\n'
    for level, d in out['decisions'].items():
        lines.append(f"{level}: {d['passed']} of {d['of']} starts (need {d['required']}): {d['status']}")
    lines.append('')
    lines.append('Per start: full R at 1000 and 2000 in cells; first failed component of each level.')
    for key, s in out['starts'].items():
        c = {t: s['signed'][t]['contrast']['full']['whole']['R'] for t in ('1000', '2000')}
        fails = '; '.join(f"{lv}={s['levels'][lv]['first_failure'] or 'pass'}" for lv in LEVELS)
        lines.append(f"{key}: R1000={c['1000']:+.3f} R2000={c['2000']:+.3f}; {fails}")
    lines.append('')
    lines.append('Local exploratory engineering criteria. Not significance tests, not evidence of '
                 'intent or navigation.')
    return '\n'.join(lines) + '\n'


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--input', type=Path, required=True)
    ap.add_argument('--out', type=Path, required=True)
    args = ap.parse_args(argv)
    try:
        src, dst = args.input.resolve(), args.out.resolve()
        need(dst != src and src not in dst.parents, 'score output must be outside the archive')
        need(not dst.exists() or (dst.is_dir() and not any(dst.iterdir())), 'score output must be fresh')
        out = score(*verify(args.input))
        text = summary(out)
        dst.mkdir(parents=True, exist_ok=True)
        C.write_json(dst / 'score.json', out)
        (dst / 'summary.txt').write_text(text)
    except (ValueError, KeyError, TypeError, AttributeError, OSError, IndexError, ImportError,
            zipfile.BadZipFile) as e:
        print(f'retreat: rejected archive: {e}', file=sys.stderr)
        return 2
    print(text, end='')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
