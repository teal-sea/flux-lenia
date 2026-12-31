"""Frozen roster, light schedule and archive layout of memory-v1. Imports no JAX.

Public API (run.py and tests; validate.py derives its own expectations)
    TIMES, FAMILIES, GAINS                  frozen durations, shared-prefix jobs, class gains
    starts(mode)                            [(species, seed), ...]
    roster(mode)                            [(species, seed, arm, first), ...]
    jobs(mode)                              [(species, seed, family, first), ...], longest first
    pieces(mode, species, seed, arm, first) ((begin, end, lamp, gains), ...), constant light each
    field(lamp), class_fields(lamp, gains)  float64 [128, 128] and [2, 128, 128]
    counterfactuals(arm, first, lamp, gains) wrong (lamp, gains) for the smoke step controls
    remix(keep)                             within-channel placement erased, whole state kept
    record_id, manifest, prepare, finish, record_errors

Times are local to a record. Light at t acts on the update t -> t+1. Lamps are
'pN', 'pS', 'uniform' or None. Optical class 0 is marked, 1 unmarked. y grows
south and travel is positive south.

Smoke records carry `controls`: for the first and last update t of every
constant piece, `expected_error` is the native one-step error with the scheduled
field and `wrong_error` the SMALLEST error over all `counterfactuals`. The same
alternatives are used by every arm that shares a history, so shared prefixes
have identical controls. At a change they include the old field held one update
too long and the new one applied one update too early.
"""
from __future__ import annotations

from functools import lru_cache

import numpy as np

from study.light.intact import common as C
from study.light.retreat import common as K

SCHEMA = 'memory-v1'
ROOT = C.ROOT
EVERY = 20
RAW_LIMIT = 1_200_000_000
WRONG_MIN = 1e-8  # a wrong field must miss by 100x the one-step limit
TOLERANCE = K.TOLERANCE
TENDRIL, NODULUS, BIFIDA = K.SPECIES
SEEDS = {
    'screen': {TENDRIL: range(3107, 3111), NODULUS: range(3107, 3115), BIFIDA: range(3107, 3111)},
    'smoke': dict.fromkeys(K.SPECIES, (3197,)),
}
EXTRA = {(NODULUS, seed) for seed in range(3111, 3115)}  # recoil only
# (first interval, second interval) of each test; reads restart their clock.
TIMES = {
    'screen': dict(settle=360, frames=100, write=(400, 100), read=200, recoil=(400, 400),
                   sort=(500, 1000), delay=(1000, 1000)),
    'smoke': dict(settle=20, frames=20, write=(40, 20), read=40, recoil=(40, 40),
                  sort=(60, 80), delay=(80, 80)),
}
GAINS = dict(min=(1., 0.), dim=(C.DOSE, C.DOSE))
OFF = (None, (0., 0.))
READS = tuple(f'{layout}_{light}' for layout in ('keep', 'mix') for light in ('flash', 'dark'))
# Arms of one family share their first interval exactly and fork at its end.
FAMILIES = dict(dark=('dark',), write_min=('write_min',), write_dim=('write_dim',),
                recoil=('recoil_on', 'recoil_off', 'recoil_switch'),
                sort_min=('sort_switch', 'sort_off'), sort_dim=('sort_dim',),
                delay_min=('delay_min',), delay_dim=('delay_dim',))

_LANE, _OLD = 'study/light/memory/', 'study/light/retreat/'
SOURCES = (*(p for p in K.SOURCES if p not in (_OLD + 'PROTOCOL.md', _OLD + 'score.py')),
           *(_LANE + f for f in ('__init__.py', 'common.py', 'run.py', 'validate.py', 'score.py', 'PROTOCOL.md')))
PINNED = {
    **K.PINNED,
    _OLD + '__init__.py': 'e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855',
    _OLD + 'common.py': '21d47b74285e18eef1029f10cf6a972d1eeea7250e1e9e9394d4c90033765234',
    _OLD + 'run.py': '1035a4b0e85e229e112193383621a6e86d611c24580200d2c643a4e4fb874422',
}
record_id = K.record_id


# ------------------------------------------------------------------ roster

def starts(mode):
    return [(s, seed) for s, seeds in SEEDS[mode].items() for seed in seeds]


def families(species, seed):
    core = species != TENDRIL and (species, seed) not in EXTRA
    return ('dark', *(('write_min', 'write_dim') if core else ()),
            *(('recoil',) if species == NODULUS else ()),
            *(('sort_min', 'sort_dim') if (species, seed) not in EXTRA else ()),
            *(('delay_min', 'delay_dim') if core else ()))


def _firsts(family):
    return (None,) if family == 'dark' else K.LAMPS


def arms(family):
    """Every record a job writes: the forked arms, or a write and its four reads."""
    return FAMILIES[family] + (tuple(f'read_{family[6:]}_{r}' for r in READS) if family.startswith('write') else ())


def roster(mode):
    return [(s, seed, arm, first) for s, seed in starts(mode) for family in families(s, seed)
            for arm in arms(family) for first in _firsts(family)]


@lru_cache(maxsize=None)
def _rows(mode):
    return frozenset(roster(mode))


def pieces(mode, species, seed, arm, first):
    """((begin, end, lamp, gains), ...). recoil_on keeps two pieces, like its siblings."""
    if (species, seed, arm, first) not in _rows(mode):
        raise ValueError(f'not in the {mode} roster: {species} {seed} {arm} {first}')
    m = TIMES[mode]
    if arm == 'dark':
        have = families(species, seed)
        longest = 'delay' if 'delay_min' in have else 'sort' if 'sort_min' in have else 'recoil'
        return ((0, sum(m[longest]), *OFF),)
    if arm.startswith('read'):
        return ((0, m['read'], *(('uniform', GAINS['min']) if arm.endswith('_flash') else OFF)),)
    test, kind = arm.split('_')
    gains = GAINS['dim' if kind == 'dim' else 'min']
    lit, opposite = (first, gains), (K.OPPOSITE[first], gains)
    after = dict(recoil_on=lit, recoil_switch=opposite, sort_switch=opposite, sort_dim=opposite).get(arm, OFF)
    fork, rest = m[test]
    return ((0, fork, *lit), (fork, fork + rest, *after))


def job_updates(mode, species, seed, family, first):
    """Engine updates of one job; its shared first interval counts once."""
    spans = [pieces(mode, species, seed, arm, first) for arm in arms(family)]
    n = sum(p[-1][1] for p in spans)
    return n - (len(FAMILIES[family]) - 1) * spans[0][0][1]


@lru_cache(maxsize=None)
def _jobs(mode):
    rows = [(s, seed, family, first) for s, seed in starts(mode)
            for family in families(s, seed) for first in _firsts(family)]
    return tuple(sorted(rows, key=lambda j: -job_updates(mode, *j)))


def jobs(mode):
    return list(_jobs(mode))


def updates(mode):
    return len(starts(mode)) * TIMES[mode]['settle'] + sum(job_updates(mode, *j) for j in jobs(mode))


# ------------------------------------------------------------------- light

def field(lamp):
    return np.ones((C.SIZE, C.SIZE)) if lamp == 'uniform' else C.offered(lamp)


def class_fields(lamp, gains):
    """The independent NumPy oracle for the two class input fields."""
    out = np.zeros((2, C.SIZE, C.SIZE))
    if lamp is not None:
        for i, gain in enumerate(gains):
            if gain:
                out[i] = gain * field(lamp)
    return out


def counterfactuals(arm, first, lamp, gains):
    """Wrong (lamp, gains) at one update: dark, held, early, opposite and mislabeled light."""
    lamps = (('uniform', first) if arm.startswith('read') else
             K.LAMPS if first is None else (first, K.OPPOSITE[first]))
    dim = arm in ('write_dim', 'sort_dim', 'delay_dim')
    choices = (GAINS['dim'], GAINS['min']) if dim else (GAINS['min'], (0., 1.))
    return [w for w in (OFF, *((name, g) for name in lamps for g in choices)) if w != (lamp, gains)]


# ---------------------------------------------------------------- material

def remix(keep):
    """Every cell gets its channel's marked fraction; the whole state is unchanged.

    The complement is formed by subtraction, so the two classes add back to the
    original whole within one rounding. Class masses per channel are preserved.
    """
    if keep.dtype != np.float64 or keep.shape != (2, C.CHANNELS, C.SIZE, C.SIZE) or \
            not np.isfinite(keep).all() or keep.min() < 0 or C.channel_mass(keep).min() <= 0:
        raise ValueError('remix needs a finite float64 split state with positive class masses')
    total = keep[0] + keep[1]
    r = keep[0].sum(axis=(-2, -1)) / total.sum(axis=(-2, -1))
    marked = r[:, None, None] * total
    mix = np.stack((marked, total - marked))
    old, new = C.channel_mass(keep), C.channel_mass(mix)
    if mix.min() < 0 or np.abs(mix[0] + mix[1] - total).max() > 1e-12 or np.any(np.abs(new - old) > 1e-10 * old):
        raise ValueError('remix changed the whole state or a class mass')
    return mix


def record_errors(r):
    """Numerical limit violations only. Shape and movement never appear here."""
    tol, bad = TOLERANCE, []

    def within(value, limit):
        return value is not None and 0 <= value <= limit

    lo, hi = np.asarray(r['mass_lo']), np.asarray(r['mass_hi'])
    m0 = np.asarray(r['timeseries'][0]['channel_mass'])
    if not np.isfinite([lo, hi]).all() or np.any(m0 <= 0) or \
            np.any(np.abs(np.stack((lo, hi)) - m0) > tol['mass'] * m0):
        bad.append('physical mass')
    if not np.isfinite(r['tag_mass']).all() or np.min(r['tag_mass']) <= 0:
        bad.append('empty tag')
    for name, limit in (('tag_error', 'tag'), ('tag_mass_error', 'tag_mass'), ('travel_error', 'travel')):
        if not within(r[name], tol[limit]):
            bad.append(f'{name}={r[name]}')
    if not r['tag_min'] >= tol['tag_min']:
        bad.append(f'tag_min={r["tag_min"]}')
    if not r['min_mass'] >= 0:
        bad.append(f'min_mass={r["min_mass"]}')
    spans = pieces(r['mode'], r['species'], r['seed'], r['arm'], r['first'])
    checked = {t for begin, end, *_ in spans for t in (begin, end - EVERY)}
    for s in r['segments']:
        if not within(s['input_error'], tol['input']):
            bad.append(f'input_error={s["input_error"]} at t={s["t"]}')
        if not within(s['step_error'], tol['step']) and (s['step_error'] is not None or s['t'] in checked):
            bad.append(f'step_error={s["step_error"]} at t={s["t"]}')
    if r['mode'] == 'smoke':
        if r['switch_verified'] is not True or not controls_pass(r['controls'], spans):
            bad.append(f'switch not verified: {r["controls"]}')
        if not within(r['native_block_error'], tol['step']):
            bad.append(f'native_block_error={r["native_block_error"]}')
    return bad


def controls_pass(controls, spans):
    """All piece edges present, scheduled light reproduced, every wrong light visibly different."""
    want = sorted({t for begin, end, *_ in spans for t in (begin, end - 1)})
    return [c['t'] for c in controls] == want and all(
        0 <= c['expected_error'] <= TOLERANCE['step'] and c['wrong_error'] > WRONG_MIN for c in controls)


# ------------------------------------------------------------------- files

def manifest(mode):
    """Exactly manifest.json. Every listed file must be installed and match its pin."""
    hashes = {p: C.H.sha256_file(ROOT / p) for p in SOURCES}
    if bad := [p for p, want in PINNED.items() if hashes[p] != want]:
        raise ValueError(f'pinned input mismatch: {bad}')
    return dict(schema=SCHEMA, mode=mode, every=EVERY, settle=TIMES[mode]['settle'],
                versions=dict(C.F.VERSIONS), sources=hashes, records=len(roster(mode)), updates=updates(mode))


def prepare(out, mode):
    if out.exists() and (not out.is_dir() or any(out.iterdir())):
        raise ValueError(f'not a fresh output directory: {out}')
    value = manifest(mode)
    for d in ('starts', 'records', 'frames'):
        (out / d).mkdir(parents=True, exist_ok=True)
    C.write_json(out / 'manifest.json', value)


def finish(out, mode):
    """Write the receipt only for the exact full tree within the size limit."""
    ids = [record_id(*row) for row in roster(mode)]
    files = {'manifest.json', *(f'starts/{K.start_key(*s)}.npz' for s in starts(mode)),
             *(f'records/{i}.json' for i in ids), *(f'frames/{i}.npz' for i in ids)}
    want = files | {'starts', 'records', 'frames'}
    found = {p.relative_to(out).as_posix(): p for p in out.rglob('*')}
    odd = [name for name, p in found.items() if p.is_symlink() or p.is_file() != (name in files)]
    if found.keys() != want or odd:
        raise ValueError(f'inexact tree: missing={sorted(want - found.keys())[:5]} '
                         f'extra={sorted(found.keys() - want)[:5]} odd={odd[:5]}')
    size = sum(found[name].stat().st_size for name in files)
    if size > RAW_LIMIT - 1024:
        raise ValueError(f'raw size limit exceeded: {size} bytes')
    C.write_json(out / 'complete.json', dict(records=len(ids), payload_sha256=C.payload_digest(out)))
    return size
