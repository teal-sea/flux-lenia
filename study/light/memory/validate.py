"""Read-only validation of a sealed memory-v1 archive. No physics replay or JAX.

The archive carries native-control and per-update input-error evidence, not
native inputs/states for every update. We check that evidence against the
schedule and retained states, not against a second simulation. Hashes bind
retained bytes; they do not authenticate the producer. Validate a stable archive.
"""
from __future__ import annotations

from hashlib import sha256
from itertools import combinations
import importlib
import json
import math
from pathlib import Path
import re
import stat
import zipfile
import zlib

import numpy as np

from study.light.intact import common as C
from study.light.retreat import common as K


T, N, B = 'SPECIES_008_TENDRIL', 'SPECIES_016_NODULUS', 'SPECIES_029_BIFIDA'
LAMPS = ('pN', 'pS')
OTHER = {'pN': 'pS', 'pS': 'pN'}
OFF, MIN, DIM = (0., 0.), (1., 0.), (.4, .4)
SIZE, CHANNELS, EVERY = 128, 3, 20
STATE = (2, CHANNELS, SIZE, SIZE)
NATIVE = STATE[1:]
SETTLE = {'smoke': 20, 'screen': 360}
COUNT = {'smoke': 75, 'screen': 328}
UPDATES = {'smoke': 6040, 'screen': 258160}
RAW_LIMIT = 1_200_000_000
MASS_RTOL, TAG_RTOL, TAG_ATOL = 1e-10, 1e-9, 1e-9
INPUT_ATOL, STEP_ATOL, TRAVEL_ATOL = 1e-12, 1e-10, 1e-9
EQUIV_ATOL = 1e-8
ROUND = 1e-12
# All three pinned genomes have max_step=.85. Tags use the before-update mass.
MAX_BLOCK_TRAVEL = EVERY * .85 * (1. + TAG_RTOL) + ROUND
HEX = re.compile(r'[0-9a-f]{64}')
RECORD = frozenset('id mode species seed arm first initial_sha256 frame_sha256 tag_mass mass_lo mass_hi '
                   'min_mass tag_error tag_mass_error tag_min travel_error y_center segments timeseries'.split())
SAMPLE = frozenset('t channel_mass components peak whole blind travel q_y'.split())
SEGMENT = frozenset('t lamp effective_sha256 state_sha256 input_error step_error'.split())
RETREAT_BASE = {
    'study/light/retreat/__init__.py': 'e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855',
    'study/light/retreat/common.py': '21d47b74285e18eef1029f10cf6a972d1eeea7250e1e9e9394d4c90033765234',
    'study/light/retreat/run.py': '1035a4b0e85e229e112193383621a6e86d611c24580200d2c643a4e4fb874422',
}


def _need(ok, where):
    if not ok:
        raise ValueError(where)


def _starts(mode):
    for species in (T, N, B):
        seeds = (3197,) if mode == 'smoke' else range(3107, 3115 if species == N else 3111)
        for seed in seeds:
            yield species, seed


def _paths(mode, species, seed):
    """Independent local schedules, (end-exclusive update index, lamp, gains)."""
    smoke = mode == 'smoke'
    core = species != T and seed <= 3110 or smoke and species != T
    all_three = smoke or seed <= 3110
    dark_end = (140 if species == T else 160) if smoke else (1500 if species == T else 2000 if core else 800)
    yield ('dark', None), ((dark_end, None, OFF),)
    for first in LAMPS:
        other = OTHER[first]
        if species == N:
            recoil = 40 if smoke else 400
            for tail, lamp in [('on', first), ('off', None), ('switch', other)]:
                yield ('recoil_' + tail, first), ((recoil, first, MIN), (2 * recoil, lamp, MIN if lamp else OFF))
        if all_three:
            pivot, end = (60, 140) if smoke else (500, 1500)
            yield ('sort_switch', first), ((pivot, first, MIN), (end, other, MIN))
            yield ('sort_off', first), ((pivot, first, MIN), (end, None, OFF))
            yield ('sort_dim', first), ((pivot, first, DIM), (end, other, DIM))
        if core:
            delay = 80 if smoke else 1000
            write, end, read = (40, 60, 40) if smoke else (400, 500, 200)
            for write_type, gains in [('min', MIN), ('dim', DIM)]:
                yield ('delay_' + write_type, first), ((delay, first, gains), (2 * delay, None, OFF))
                yield ('write_' + write_type, first), ((write, first, gains), (end, None, OFF))
                for layout in ('keep', 'mix'):
                    stem = f'read_{write_type}_{layout}_'
                    yield (stem + 'flash', first), ((read, 'uniform', MIN),)
                    yield (stem + 'dark', first), ((read, None, OFF),)


def _id(species, seed, arm, first):
    return f'{species}__{seed}__{arm}__{first or "off"}'


def _field_digests():
    lamps = C.lamps()
    fields = {None: np.zeros((SIZE, SIZE), dtype=np.float64),
              'uniform': np.ones((SIZE, SIZE), dtype=np.float64),
              **{name: lamps[name] for name in LAMPS}}
    out = {}
    for name, field in fields.items():
        _need(field.dtype == np.float64 and field.shape == (SIZE, SIZE) and np.isfinite(field).all(),
              f'bad runtime lamp {name}')
        for gains in ((OFF,) if name is None else (MIN, DIM)):
            out[name, gains] = C.H.array_digest(np.stack([g * field for g in gains]))
    return out


def _read_json(path):
    def pairs(xs):
        d = dict(xs)
        _need(len(d) == len(xs), f'{path.name}: duplicate JSON key')
        return d

    def finite(text):
        x = float(text)
        _need(math.isfinite(x), f'{path.name}: nonfinite JSON number')
        return x

    return json.loads(path.read_text(encoding='utf-8'), object_pairs_hook=pairs,
                      parse_float=finite, parse_constant=finite)


def _json_exact(x, y):
    # Python equality alone also accepts true == 1 and integer == float.
    return json.dumps(x, sort_keys=True, allow_nan=False) == json.dumps(y, sort_keys=True, allow_nan=False)


def _sha_file(path):
    with path.open('rb') as f:
        return sha256_iter(f)


def sha256_iter(f):
    digest = sha256()
    for data in iter(lambda: f.read(1024 * 1024), b''):
        digest.update(data)
    return digest.hexdigest()


def _bind_sources(sources):
    obsolete = {'study/light/retreat/PROTOCOL.md', 'study/light/retreat/score.py'}
    required = (set(K.SOURCES) - obsolete) | {f'study/light/memory/{f}' for f in (
        '__init__.py', 'common.py', 'run.py', 'validate.py', 'score.py', 'PROTOCOL.md')}
    _need(isinstance(sources, dict) and sources.keys() == required, 'manifest: wrong runtime source roster')
    pin = {**{p: k for p, k in K.PINNED.items() if p in required}, **RETREAT_BASE}
    for rel, digest in sorted(sources.items()):
        _need(isinstance(digest, str) and HEX.fullmatch(digest), f'manifest: invalid source hash {rel}')
        path = C.ROOT / rel
        _need(stat.S_ISREG(path.lstat().st_mode) and path.resolve() == path,
              f'manifest: unsafe runtime source path {rel}')
        _need(_sha_file(path) == digest, f'manifest: runtime source hash mismatch {rel}')
        _need(rel not in pin or digest == pin[rel], f'manifest: pinned input mismatch {rel}')


def _manifest(m, mode):
    required = dict(schema='memory-v1', mode=mode, every=EVERY, settle=SETTLE[mode],
                    versions=C.F.VERSIONS, records=COUNT[mode], updates=UPDATES[mode])
    for key, value in required.items():
        _need(_json_exact(m.get(key), value), f'manifest: wrong {key}')
    # This producer module is intentionally not an import-time dependency.
    current = importlib.import_module('study.light.memory.common').manifest(mode)
    _need(_json_exact(m, current), 'manifest: differs from current memory.common.manifest')
    _bind_sources(m.get('sources'))


def _inventory(path, dirs, files):
    _need(stat.S_ISDIR(path.lstat().st_mode), f'{path}: archive directory (not a symlink) required')
    actual = set()
    size = 0
    for p in path.iterdir():
        st = p.lstat()
        _need(not stat.S_ISLNK(st.st_mode), f'{p}: archive symlink')
        name = p.name
        if name in dirs:
            _need(stat.S_ISDIR(st.st_mode), f'{p}: not a directory')
        elif name in files:
            _need(stat.S_ISREG(st.st_mode), f'{p}: not a regular file')
            size += st.st_size
            _need(size <= RAW_LIMIT, 'archive too large')
        else:
            raise ValueError(f'{path.name}: extraneous archive entry {name}')
        actual.add(name)
    missing = (dirs | files) - actual
    _need(not missing, f'{path.name}: missing archive entries {sorted(missing)[:4]}')
    return size


def _archive_hashes(src, files, count):
    # Same canonical index as C.payload_digest, streaming bounded chunks.
    hashes = {p: _sha_file(src / p) for p in sorted(files)}
    index = ''.join(f'{p} {digest}\n' for p, digest in hashes.items())
    want = dict(records=count, payload_sha256=sha256(index.encode()).hexdigest())
    got = _read_json(src / 'complete.json')
    _need(_json_exact(got, want), 'archive: completion receipt or payload digest mismatch')
    return hashes


def _npz(path, specs):
    """Inspect bounded NPY headers before allocating; never load pickle data."""
    sizes = {k: (np.dtype(dtype), math.prod(shape) * np.dtype(dtype).itemsize)
             for k, (shape, dtype) in specs.items()}
    _need(path.stat().st_size <= 2 * sum(n for _, n in sizes.values()) + 65536,
          f'{path.name}: NPZ file too large')
    with zipfile.ZipFile(path) as archive:
        infos = archive.infolist()
        _need(sorted(i.filename for i in infos) == sorted(k + '.npy' for k in specs),
              f'{path.name}: wrong NPZ members (missing, extra, or duplicate)')
        result = {}
        for info in infos:
            k = info.filename[:-4]
            shape = specs[k][0]
            dtype, size = sizes[k]
            where = f'{path.name}: NPZ {k}'
            _need(info.compress_type == zipfile.ZIP_DEFLATED and size < info.file_size <= size + 4096,
                  where + ' compression/size')
            with archive.open(info) as inp:
                version = np.lib.format.read_magic(inp)
                _need(version in ((1, 0), (2, 0)), where + ' NPY version')
                header = (np.lib.format.read_array_header_1_0 if version == (1, 0)
                          else np.lib.format.read_array_header_2_0)
                actual, fortran, found = header(inp, max_header_size=4096)
                _need(found == dtype and actual == shape and not found.hasobject, where + ' dtype/shape')
                _need(inp.tell() + size == info.file_size, where + ' array byte count')
                data = inp.read(size)
                _need(len(data) == size and not inp.read(1), where + ' truncated or trailing bytes')
            result[k] = np.frombuffer(data, dtype=dtype).reshape(shape, order='F' if fortran else 'C')
    return result


def _num(raw, where):
    _need(type(raw) in (float, int) and math.isfinite(raw), where + ' not a finite number')
    return float(raw)


def _arr(raw, shape, where):
    a = np.asarray(raw, dtype=object)
    _need(a.shape == shape and all(type(x) in (int, float) for x in a.flat), where + ' wrong array shape/type')
    x = a.astype(np.float64)
    _need(np.isfinite(x).all(), where + ' nonfinite array')
    return x


def _error(raw, limit, where):
    _need(0. <= _num(raw, where) <= limit, where + ' outside tolerance')


def _state(a, where):
    _need(np.isfinite(a).all() and (a >= 0.).all(), where + ' negative or nonfinite state')
    m = a.sum(axis=(-2, -1))
    _need(np.isfinite(m.sum()) and np.all(m > 0.), where + ' empty channel or nonfinite mass')
    return m


def _same_state(a, b, where):
    # Compare every bit, including signed zeros, in the canonical array-digest order.
    aa, bb = np.ascontiguousarray(a), np.ascontiguousarray(b)
    _need(np.array_equal(aa.view(np.uint64), bb.view(np.uint64)), where)


def _close(a, b, *, rtol=ROUND, atol=ROUND):
    return bool(np.allclose(a, b, rtol=rtol, atol=atol))


def _sample(s, t, cm0, lo, hi, cut, previous, where):
    _need(isinstance(s, dict) and s.keys() == SAMPLE and type(s['t']) is int and s['t'] == t,
          where + ' sample schema/time')
    cm = _arr(s['channel_mass'], (2, CHANNELS), where + ' sample channel_mass')
    _need(np.all(np.abs(cm - cm0) <= MASS_RTOL * cm0), where + ' sample mass not conserved')
    _need(np.all(lo - ROUND * cm0 <= cm) and np.all(cm <= hi + ROUND * cm0), where + ' sample mass outside extrema')
    masses = np.array([cm.sum(), cm[1].sum()])
    peak = _arr(s['peak'], (2,), where + ' sample peak')
    _need(np.all(peak >= (1. - ROUND) * masses / SIZE**2) and np.all(peak <= (1. + ROUND) * masses)
          and peak[1] <= peak[0], where + ' sample peak bounds')
    for pop in ('whole', 'blind'):
        moment = _arr(s[pop], (2, 2), where + f' sample {pop} moment')
        _need(np.all(np.linalg.norm(moment, axis=1) <= 1. + ROUND), where + f' sample {pop} moment bound')
    parts = s['components']
    _need(isinstance(parts, list) and len(parts) <= SIZE**2 // C.F.BODY_MIN_AREA, where + ' sample components')
    if parts:
        c = _arr(parts, (len(parts), 3), where + ' sample components')
        slack = ROUND * masses[0]
        _need(all(type(p[0]) is int for p in parts) and np.all(c[:, 0] >= C.F.BODY_MIN_AREA)
              and c[:, 0].sum() <= SIZE**2 and np.all(c[:, 1:] >= 0.)
              and np.all(np.diff(c[:, 1]) <= 0.) and np.all(c[:, 2] <= c[:, 1] + slack)
              and np.all(c[:, 1] + slack >= c[:, 0] * C.F.BODY_REL_THR * peak[0])
              and np.all(c[:, 1:] <= c[:, :1] * peak + slack)
              and np.all(c[:, 1:].sum(axis=0) <= masses + slack), where + ' sample component bounds')
    q = _arr(s['q_y'], (3,), where + ' sample q_y')
    _need(cut - .5 - ROUND <= q[0] <= q[1] <= q[2] <= cut + SIZE - .5 + ROUND, where + ' sample quantile bounds')
    travel = _arr(s['travel'], (2, 3), where + ' sample travel')
    if previous is None:
        _need(np.all(travel == 0.), where + ' travel not zero at start')
    else:
        _need(np.all(np.abs(travel - previous) <= MAX_BLOCK_TRAVEL), where + ' impossible block travel')
    return travel


def _exact_sample(s, a, grid, cut, where):
    ref = C.sample(a, s['t'])
    ref['q_y'] = K.quantiles(a.sum(axis=(0, 1)), cut)
    for key in ('peak', 'channel_mass', 'whole', 'blind', 'components', 'q_y'):
        _need(np.shape(s[key]) == np.shape(ref[key]) and _close(s[key], ref[key]),
              where + f' full-precision state does not match sample {key}')
    _need(np.array_equal(grid, C.encode_frame(a)), where + ' full-precision state does not match frame')


def _frame(grid, sample, where):
    """Check admissible mass and first moments under half-LSB display error."""
    cm = np.asarray(sample['channel_mass'])
    cm = (cm.sum(), cm[1].sum())
    for i, pop in enumerate(('whole', 'blind')):
        img, peak, m = grid[i], sample['peak'][i], cm[i]
        step = peak / 255.
        density = img.astype(np.float64) * step
        lo = np.maximum(0., density - step / 2.)
        hi = np.minimum(peak, density + step / 2.)
        eps = MASS_RTOL * m
        _need(img.max() == 255 and lo.sum() <= m + eps and hi.sum() >= m - eps,
              where + f' frame {pop} mass incompatible with sample')
        err = np.maximum(density - lo, hi - density).sum()
        moment_mass = np.asarray(C.F.moments(density)) * density.sum()
        _need(np.all(np.abs(moment_mass - np.asarray(sample[pop]) * m) <= err + eps),
              where + f' frame {pop} moment incompatible with sample')


def _dark_totals(totals, samples, initial, final, grids, frames, cut, min_mass, where):
    _same_state(totals[0], initial.sum(axis=0), where + ' initial dark totals do not match split state')
    _same_state(totals[-1], final.sum(axis=0), where + ' final dark totals do not match split state')
    frame_index = {t: k for k, t in enumerate(frames)}
    for s, a in zip(samples, totals):
        t = s['t']
        at = where + f' t={t} dark totals'
        mass = _state(a, at)
        cm = np.asarray(s['channel_mass']).sum(axis=0)
        _need(_close(mass, cm, atol=0.) and np.min(a) + ROUND * np.max(a) >= 2. * min_mass,
              at + ' contradict sample mass or record minimum')
        whole = a.sum(axis=0)
        peak = whole.max()
        _need(_close(peak, s['peak'][0], atol=0.) and _close(C.F.moments(whole), s['whole']),
              at + ' contradict sample peak or moment')
        _need(_close(K.quantiles(whole, cut), s['q_y']), at + ' contradict sample quantile')
        # C.sample sums channels within classes first; the retained sums reverse
        # that order. Only classify exact components when the strict threshold
        # cannot move across a cell due to rounding. Bounds always apply.
        threshold = C.F.BODY_REL_THR * peak
        if not np.any(np.abs(whole - threshold) <= 16 * np.finfo(np.float64).eps * peak):
            components = [(len(y), float(whole[y, x].sum()))
                          for y, x in C.F.components(whole > threshold) if len(y) >= C.F.BODY_MIN_AREA]
            parts = s['components']
            _need(len(parts) == len(components), at + ' contradict sample component count')
            # Equal-mass components may swap the C.sample sort order with a
            # different summation order. Check sorted masses and finite areas.
            _need(_close(sorted(p[1] for p in parts), sorted(p[1] for p in components), atol=0.)
                  and sorted(p[0] for p in parts) == sorted(p[0] for p in components),
                  at + ' contradict sample component mass/area')
        if t in frame_index:
            grid = grids[frame_index[t]][0].astype(np.float64)
            _need(np.all(np.abs(grid - (whole / peak * 255.)) <= .5 + ROUND), at + ' contradict whole display frame')


def _segments(r, pieces, digests, mode, where):
    segments, end = r['segments'], pieces[-1][0]
    _need(isinstance(segments, list) and len(segments) == end // EVERY, where + ' segment count')
    expected_times, begin = [], 0
    for stop, lamp, gains in pieces:
        # Actual first and last updates are distinct from the first update of
        # each checked block. Keep explicit schedule pieces even for recoil_on.
        expected_times.extend((begin, stop - 1))
        for t in range(begin, stop, EVERY):
            g = segments[t // EVERY]
            at = where + f' segment t={t}'
            _need(isinstance(g, dict) and SEGMENT <= g.keys() and type(g['t']) is int and g['t'] == t,
                  at + ' schema/time')
            _need(g['lamp'] == lamp, at + ' wrong lamp schedule')
            _need(g['effective_sha256'] == digests[lamp, gains], at + ' wrong effective class fields')
            sh = g['state_sha256']
            _need(isinstance(sh, str) and HEX.fullmatch(sh), at + ' invalid state digest')
            _error(g['input_error'], INPUT_ATOL, at + ' input_error')
            if g['step_error'] is not None or t in (begin, stop - EVERY):
                _error(g['step_error'], STEP_ATOL, at + ' step_error')
        begin = stop
    if mode == 'smoke':
        _need(r.get('switch_verified') is True, where + ' switch_verified must be true')
        _error(r.get('native_block_error'), STEP_ATOL, where + ' native_block_error')
        controls = r.get('controls')
        _need(isinstance(controls, list) and bool(controls), where + ' missing smoke controls')
        actual_times, seen = [], set()
        for c in controls:
            _need(isinstance(c, dict) and {'t', 'expected_error', 'wrong_error'} <= c.keys(),
                  where + ' smoke controls schema')
            t = c['t']
            _need(type(t) is int and 0 <= t < end and t not in seen, where + ' smoke controls time')
            _error(c['expected_error'], STEP_ATOL, where + f' controls t={t} expected_error')
            _need(_num(c['wrong_error'], where + ' controls wrong_error') > 1e-8,
                  where + f' controls t={t} wrong_error not distinguishable')
            seen.add(t)
            actual_times.append(t)
        _need(set(expected_times) <= seen, where + ' missing smoke controls at schedule boundary')
        _need(actual_times == expected_times, where + ' extra or out-of-order smoke controls')


def _record(src, key, pieces, mode, initial, parent, digests, hashes, allow_synthetic):
    species, seed, arm, first = key
    ident = _id(*key)
    where = f'{ident}:'
    r = _read_json(src / f'records/{ident}.json')
    _need(isinstance(r, dict) and RECORD <= r.keys(), where + ' record schema')
    for name, want in dict(id=ident, mode=mode, species=species, seed=seed, arm=arm, first=first).items():
        _need(type(r[name]) is type(want) and r[name] == want, where + f' wrong {name}')
    _need('dark_equivalence' not in r, where + ' reserved dark_equivalence supplied by archive')
    _need(r.get('synthetic_fixture') is True if allow_synthetic else 'synthetic_fixture' not in r,
          where + ' synthetic records require an all-synthetic smoke opt-in')
    rel = f'frames/{ident}.npz'
    _need(r['frame_sha256'] == hashes[rel], where + ' frame digest mismatch')
    frame_every = EVERY if mode == 'smoke' else 100
    end = pieces[-1][0]
    frames = list(range(0, end + 1, frame_every))
    if frames[-1] != end:
        frames.append(end)
    specs = {'steps': ((len(frames),), np.int64), 'grids': ((len(frames), 2, SIZE, SIZE), np.uint8)}
    if parent is not None:
        _need(r.get('parent_id') == parent, where + ' wrong parent_id')
        specs['initial'] = (STATE, np.float64)
        if arm.endswith('_dark'):
            specs['totals'] = ((end // EVERY + 1, *NATIVE), np.float64)
    if parent is not None or arm.startswith('write_'):
        specs['final'] = (STATE, np.float64)
    z = _npz(src / rel, specs)
    _need(np.array_equal(z['steps'], frames), where + ' wrong frame steps')
    if parent is not None:
        _same_state(z['initial'], initial, where + ' read initial does not match exact parent keep/mix')
    _need(r['initial_sha256'] == C.H.array_digest(initial), where + ' initial state digest mismatch')
    m0 = _state(initial, where + ' initial')
    start_total = initial.sum(axis=(0, 1))
    center, cut = K.cut_row(start_total)
    _need(_close(_num(r['y_center'], where + ' y_center'), center), where + ' y_center differs from initial state')
    material = K.origin_bands(initial)
    expected_tags = material.sum(axis=(-3, -2, -1))
    tags = _arr(r['tag_mass'], (2, 3), where + ' tag_mass')
    _need(np.all(tags > 0.) and _close(tags, expected_tags, atol=0.), where + ' tag_mass differs from initial class/bands')
    _need(_close(tags.sum(axis=0), m0.sum() / 3., atol=0.)
          and _close(tags.sum(axis=1), m0.sum(axis=1), atol=0.), where + ' wrong tag mass thirds/classes')
    lo = _arr(r['mass_lo'], (2, CHANNELS), where + ' mass_lo')
    hi = _arr(r['mass_hi'], (2, CHANNELS), where + ' mass_hi')
    _need(np.all(lo <= hi) and np.all(np.abs(lo - m0) <= MASS_RTOL * m0)
          and np.all(np.abs(hi - m0) <= MASS_RTOL * m0), where + ' physical mass extrema')
    min_mass = _num(r['min_mass'], where + ' min_mass')
    _need(0. <= min_mass <= initial.min() + ROUND * initial.max(), where + ' min_mass outside initial bounds')
    tag_min = _num(r['tag_min'], where + ' tag_min')
    _need(-1e-10 <= tag_min <= material.min() + ROUND * initial.max(), where + ' tag_min outside initial bounds')
    for name, limit in [('tag_error', TAG_ATOL), ('tag_mass_error', TAG_RTOL), ('travel_error', TRAVEL_ATOL)]:
        _error(r[name], limit, where + ' ' + name)
    _segments(r, pieces, digests, mode, where)
    samples = r['timeseries']
    _need(isinstance(samples, list) and len(samples) == end // EVERY + 1, where + ' sample count')
    prev = None
    for t, s in enumerate(samples):
        t *= EVERY
        prev = _sample(s, t, m0, lo, hi, cut, prev, where + f' t={t}')
    grids = z['grids']
    for t, grid in zip(frames, grids):
        _frame(grid, samples[t // EVERY], where + f' t={t}')
    _exact_sample(samples[0], initial, grids[0], cut, where + ' initial')
    final = z.get('final')
    if final is not None:
        _state(final, where + ' final')
        _need(C.H.array_digest(final) == r['segments'][-1]['state_sha256'], where + ' final state digest mismatch')
        _need(min_mass <= final.min() + ROUND * final.max(), where + ' final state contradicts min_mass')
        _exact_sample(samples[-1], final, grids[-1], cut, where + ' final')
    totals = z.get('totals')
    if totals is not None:
        _dark_totals(totals, samples, initial, final, grids, frames, cut, min_mass, where)
    return r, grids, final, totals


def _prefix(paths, records, frames, mode):
    """Check every common root-to-fork path, even across different proposals."""
    frame_every = EVERY if mode == 'smoke' else 100
    bases = [p for p in paths if not p[0].startswith('read_')]
    for pa, pb in combinations(bases, 2):
        a, b = records[pa], records[pb]
        where = f'{a["id"]} / {b["id"]}: prefix'
        for k in ('initial_sha256', 'tag_mass', 'y_center'):
            _need(a[k] == b[k], where + f' {k} differs')
        common = 0
        for x, y in zip(a['segments'], b['segments']):
            if x['effective_sha256'] != y['effective_sha256']:
                break
            for k in ('lamp', 'state_sha256', 'input_error', 'step_error'):
                # Across proposals one schedule may call for additional controls.
                if k == 'step_error' and (x[k] is None or y[k] is None):
                    continue
                _need(x[k] == y[k], where + f' {k} differs at t={x["t"]}')
            common += EVERY
        n = common // EVERY + 1
        _need(a['timeseries'][:n] == b['timeseries'][:n], where + ' sample differs')
        f = common // frame_every + 1
        _need(np.array_equal(frames[pa][:f], frames[pb][:f]), where + ' frames differ')
        if mode == 'smoke':
            # The wrong-field alternative can differ by branch, particularly
            # at the last pre-switch update. Its contrast bound is per-record.
            ea = {c['t']: c['expected_error'] for c in a['controls'] if c['t'] < common}
            eb = {c['t']: c['expected_error'] for c in b['controls'] if c['t'] < common}
            _need(all(ea[t] == eb[t] for t in ea.keys() & eb.keys()), where + ' expected control differs')


def _remix(keep, where):
    before = _state(keep, where + ' write final')
    whole = keep[0] + keep[1]
    totals = whole.sum(axis=(-2, -1))
    _need(np.isfinite(totals).all() and np.all(totals > 0.), where + ' nonpositive remix channel totals')
    marked = (before[0] / totals)[:, None, None] * whole
    mix = np.stack((marked, whole - marked))
    after = _state(mix, where + ' remixed state')
    _need(np.max(np.abs(mix.sum(axis=0) - whole)) <= 1e-12, where + ' remix whole-state conservation')
    _need(_close(before, after, rtol=MASS_RTOL, atol=0.), where + ' remix class/channel mass conservation')
    return mix


def _dark_equivalence(mode, write, keep, mix):
    def whole(r):
        tags = np.asarray(r['tag_mass'])
        travel = np.asarray([s['travel'] for s in r['timeseries']])
        # Normalize before multiplying so that large, finite masses cannot
        # overflow the weighted mean.
        return (travel * (tags / tags.sum())).sum(axis=(1, 2))

    r0, a0 = keep
    r1, a1 = mix
    density = float(np.max(np.abs(a0 - a1)))
    travel = float(np.max(np.abs(whole(r0) - whole(r1))))
    ok = max(density, travel) <= EQUIV_ATOL
    _need(mode != 'smoke' or ok, f'{write["id"]}: dark equivalence failure: density={density}, travel={travel}')
    write['dark_equivalence'] = dict(density_max_abs=density, travel_max_abs=travel, ok=ok)


def _verify(src, allow_synthetic):
    dirs = {'records', 'frames', 'starts'}
    size = _inventory(src, dirs, {'manifest.json', 'complete.json'})
    m = _read_json(src / 'manifest.json')
    mode = m.get('mode') if isinstance(m, dict) else None
    _need(type(mode) is str and mode in SETTLE, 'manifest: unknown mode')
    _need(type(allow_synthetic) is bool and (not allow_synthetic or mode == 'smoke'),
          'synthetic archive option is for smoke only')
    _manifest(m, mode)
    roster = {(s, seed): dict(_paths(mode, s, seed)) for s, seed in _starts(mode)}
    ids = {_id(s, seed, *p) for (s, seed), paths in roster.items() for p in paths}
    _need(len(ids) == COUNT[mode], 'internal record roster mismatch')
    contents = {'records': {i + '.json' for i in ids}, 'frames': {i + '.npz' for i in ids},
                'starts': {f'{s}__{seed}.npz' for s, seed in roster}}
    for directory, files in contents.items():
        size += _inventory(src / directory, set(), files)
        _need(size <= RAW_LIMIT, 'archive too large')
    hashes = _archive_hashes(src, {'manifest.json', *(f'{d}/{p}' for d, ps in contents.items() for p in ps)}, len(ids))
    digests = _field_digests()
    out = {}
    for (species, seed), paths in roster.items():
        stem = f'{species}__{seed}'
        native = _npz(src / f'starts/{stem}.npz', {'a': (NATIVE, np.float64)})['a']
        mass = _state(native, stem + ': settled state')
        start = C.split_start(native, 'scattered', seed)
        split_mass = _state(start, stem + ': scattered start')
        _need(_close(split_mass.sum(axis=0), mass, rtol=MASS_RTOL, atol=0.)
              and _close(split_mass[0].sum(), .4 * mass.sum(), rtol=MASS_RTOL, atol=0.)
              and np.max(np.abs(start.sum(axis=0) - native)) <= 1e-12,
              stem + ': wrong scattered split mass/identity')
        records, grids = {}, {}

        def load(path, initial, parent=None):
            k = (species, seed, *path)
            r, grid, final, totals = _record(src, k, paths[path], mode, initial, parent, digests, hashes, allow_synthetic)
            out[k] = records[path] = r
            if parent is None:
                grids[path] = grid
            return final, totals

        for p in paths:
            arm, first = p
            if arm.startswith('read_'):
                continue
            keep, _ = load(p, start)
            if not arm.startswith('write_'):
                continue
            r = records[p]
            mix = _remix(keep, r['id'])
            twin = {}
            for lay, a in [('keep', keep), ('mix', mix)]:
                for stim in ('flash', 'dark'):
                    read = (f'read_{arm[6:]}_{lay}_{stim}', first)
                    _, totals = load(read, a, r['id'])
                    if stim == 'dark':
                        twin[lay] = (records[read], totals)
            _dark_equivalence(mode, r, twin['keep'], twin['mix'])
        _prefix(paths, records, grids, mode)
    return mode, out


def verify(src: Path, *, allow_synthetic=False):
    """Return (mode, original record dicts keyed by (species, seed, arm, first)).

    Raises ValueError for invalid artifacts. For a structurally valid screen,
    computed dark-twin discrepancies are retained on their write records.
    """
    try:
        return _verify(Path(src), allow_synthetic)
    except (OSError, EOFError, zipfile.BadZipFile, zlib.error, KeyError, TypeError,
            AttributeError, IndexError, RuntimeError, OverflowError, ImportError) as exc:
        raise ValueError(f'invalid memory archive: {exc}') from exc
