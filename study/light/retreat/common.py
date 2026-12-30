"""Shared frozen schema for the mirrored-lamp retreat lane. Imports no JAX.

Public API (used by run.py, score.py and tests)
    MODES, SPECIES, ARMS, LAMPS, TOLERANCE      frozen roster and limits
    paths()                                     nine (arm, first) pairs per start
    roster(mode)                                every (species, seed, arm, first)
    start_key(species, seed), record_id(...)    file stems
    applied(arm, first, t, half)                (lamp name or None, two class gains)
    expected_inputs(arm, first, t, half)        float64 [2, 128, 128] class fields
    expected_segments(mode, arm, first)         [{t, lamp, effective_sha256}, ...]
    control_times(mode)                         segment starts with one-step controls
    manifest(mode), prepare(out, mode), finish(out, mode)
    cut_row(whole), origin_bands(a0), quantiles(whole, start)
    record_errors(record)                       numerical limit violations, as text

Axes: optical class (0 marked, 1 unmarked), origin band (0 north, 1 middle,
2 south), native channel, y (increasing south), x.  `travel` is positive south.
A lamp for update t acts on the transition t -> t+1; the switch acts first at
t = half.  The digests cover float64 bytes in C order (C.H.array_digest).

Record fields beyond the contract's required list, all diagnostic:
    travel_error        largest gap between tag-summed and state-summed travel
    y_center            unwrapped initial circular y center (the q_y frame)
    switch              smoke only: one-step errors for correct and wrong fields
    native_block_error  smoke only: largest gap from the prior intact scan
    synthetic_fixture   true only in fabricated fixtures, never in run.py output
"""
from __future__ import annotations

import math
from functools import lru_cache

import numpy as np

from study.light.intact import common as C

SCHEMA = 'retreat-v1'
ROOT = C.ROOT
SPECIES = ('SPECIES_008_TENDRIL', 'SPECIES_016_NODULUS', 'SPECIES_029_BIFIDA')
LAMPS = ('pN', 'pS')
OPPOSITE = dict(pN='pS', pS='pN')
ARMS = ('full', 'dim', 'immutable', 'reverse')
GAINS = dict(dark=(0., 0.), full=(1., 1.), dim=(C.DOSE, C.DOSE),
             immutable=(1., 0.), reverse=(1., 1.))
BANDS = ('north', 'middle', 'south')
QUANTILES = (.1, .5, .9)
MODES = {
    'screen': dict(seeds=[3103, 3104, 3105, 3106], settle=360, half=1000, every=20,
                   frames=list(range(0, 2001, 100))),
    'smoke': dict(seeds=[3198], settle=20, half=40, every=20, frames=[0, 20, 40, 60, 80]),
}
RAW_LIMIT = 200_000_000
TOLERANCE = dict(mass=1e-10, tag_mass=1e-9, tag=1e-9, tag_min=-1e-10,
                 input=1e-12, step=1e-10, travel=1e-9)

_LANE = 'study/light/retreat/'
SOURCES = ('engine/__init__.py', 'engine/neural_field.py', 'study/light/fable/common.py',
           'study/light/graft/helpers.py', 'study/light/graft/run.py', C.F.LAMPS_REL,
           'study/light/intact/common.py', 'study/light/intact/run.py',
           *(_LANE + f for f in ('__init__.py', 'common.py', 'run.py', 'score.py', 'PROTOCOL.md')),
           *(C.GENOMES[s] for s in SPECIES))
PINNED = {
    **{p: h for p, h in C.F.PINNED.items() if p in SOURCES},
    'study/light/intact/common.py': '826028f91cc542f060b394552faa4c00d6677750832dc1a7b93824c6ea908c15',
    'study/light/intact/run.py': 'a4c16cc928136dc36b67e1cc0a63444f0101086c3a6d090a2a57af921956b7eb',
    C.GENOMES[SPECIES[0]]: 'ece1c21950a49fe5e556e9080ea6974db3b251859a11e064b85311eefce6d057',
    C.GENOMES[SPECIES[1]]: 'd21145f0623fa45bb40b1ce62482e7fe07d8ca411e1de05a8db11f5478a55ce4',
    C.GENOMES[SPECIES[2]]: 'ba752f54a2aee34630d9e48ebac7a200c8bf11d7125f7a1eb39f85f75f1de040',
}


# ------------------------------------------------------------------ roster

def paths():
    return [('dark', None), *((arm, first) for arm in ARMS for first in LAMPS)]


def starts(mode):
    return [(s, seed) for s in SPECIES for seed in MODES[mode]['seeds']]


def roster(mode):
    return [(s, seed, arm, first) for s, seed in starts(mode) for arm, first in paths()]


def start_key(species, seed):
    return f'{species}__{seed}'


def record_id(species, seed, arm, first):
    return f'{species}__{seed}__{arm}__{first or "off"}'


# ---------------------------------------------------------------- schedule

def applied(arm, first, t, half):
    """Lamp name and per-class gains acting on update t -> t+1."""
    if arm not in GAINS or (first is None) != (arm == 'dark') or first not in (None, *LAMPS):
        raise ValueError(f'unknown path: {arm} {first}')
    if not 0 <= t < 2 * half:
        raise ValueError(f'update outside trajectory: {t}')
    if arm == 'dark' or t >= half and arm != 'reverse':
        return None, (0., 0.)
    return (first if t < half else OPPOSITE[first]), GAINS[arm]


def class_fields(lamp, gains):
    """The independent NumPy oracle for the two class input fields."""
    out = np.zeros((2, C.SIZE, C.SIZE))
    if lamp is not None:
        for i, gain in enumerate(gains):
            if gain:
                out[i] = gain * C.lamps()[lamp]
    return out


def expected_inputs(arm, first, t, half):
    return class_fields(*applied(arm, first, t, half))


@lru_cache(maxsize=None)
def fields_digest(lamp, gains):
    return C.H.array_digest(class_fields(lamp, gains))


def expected_segments(mode, arm, first):
    m = MODES[mode]
    out = []
    for t in range(0, 2 * m['half'], m['every']):
        lamp, gains = applied(arm, first, t, m['half'])
        out.append(dict(t=t, lamp=lamp, effective_sha256=fields_digest(lamp, gains)))
    return out


def control_times(mode):
    half, every = MODES[mode]['half'], MODES[mode]['every']
    return (0, half - every, half, 2 * half - every)


# ------------------------------------------------------------------- files

def manifest(mode):
    """Exactly manifest.json. Every listed file must be installed and match its pin."""
    hashes = {p: C.H.sha256_file(ROOT / p) for p in SOURCES}
    bad = [p for p, want in PINNED.items() if hashes[p] != want]
    if bad:
        raise ValueError(f'pinned input mismatch: {bad}')
    m = MODES[mode]
    return dict(schema=SCHEMA, mode=mode, seeds=list(m['seeds']), species=list(SPECIES),
                settle=m['settle'], half=m['half'], every=m['every'], frames=list(m['frames']),
                versions=dict(C.F.VERSIONS), sources=hashes)


def prepare(out, mode):
    if out.exists() and (not out.is_dir() or any(out.iterdir())):
        raise ValueError(f'not a fresh output directory: {out}')
    value = manifest(mode)
    for d in ('starts', 'records', 'frames'):
        (out / d).mkdir(parents=True, exist_ok=True)
    C.write_json(out / 'manifest.json', value)


def finish(out, mode):
    """Write the receipt only for the exact full tree within the size limit."""
    ids = {record_id(*row) for row in roster(mode)}
    want = {'manifest.json', *(f'starts/{start_key(*s)}.npz' for s in starts(mode)),
            *(f'records/{i}.json' for i in ids), *(f'frames/{i}.npz' for i in ids)}
    got = {p.relative_to(out).as_posix() for p in out.rglob('*') if p.is_file()}
    if got != want:
        raise ValueError(f'incomplete tree: missing={sorted(want - got)[:5]} extra={sorted(got - want)[:5]}')
    size = sum((out / p).stat().st_size for p in got)
    if size > RAW_LIMIT - 1024:
        raise ValueError(f'raw size limit exceeded: {size} bytes')
    C.write_json(out / 'complete.json', dict(records=len(ids), payload_sha256=C.payload_digest(out)))
    return size


# ---------------------------------------------------------------- material

def cut_row(whole):
    """(initial circular y center, first unwrapped row after the opposite cut).

    Rows start, ..., start+127 are the 128 lattice rows in [center-64, center+64).
    Row r is stored at r % 128 and covers [r-0.5, r+0.5].
    """
    center = C.H.circular_centroid(whole)
    if center is None:
        raise ValueError('empty initial body')
    return center[0], math.ceil(center[0] - C.SIZE / 2)


def band_shares(whole):
    """Row shares [3, 128], summing to 1 per row, at thirds of cumulative mass.

    A boundary row belongs fractionally to both sides, so the three bands of the
    whole body carry equal mass to rounding. The largest share of each row is
    formed as one minus the others, so no tag mass is created or lost.
    """
    _, start = cut_row(whole)
    rows = np.arange(start, start + C.SIZE) % C.SIZE
    mass = whole.sum(axis=1)[rows]
    hi = np.cumsum(mass)
    lo, edge = hi - mass, hi[-1] * np.arange(4) / 3
    edge[0], edge[-1] = -np.inf, np.inf
    ordered = np.zeros((3, C.SIZE))
    for b in range(3):
        part = np.clip(np.minimum(hi, edge[b + 1]) - np.maximum(lo, edge[b]), 0., None)
        ordered[b] = np.divide(part, mass, out=((lo >= edge[b]) & (lo < edge[b + 1])).astype(float),
                               where=mass > 0.)
    top, j = ordered.argmax(axis=0), np.arange(C.SIZE)
    ordered[top, j] = 0.
    ordered[top, j] = 1. - ordered.sum(axis=0)
    shares = np.empty_like(ordered)
    shares[:, rows] = ordered
    return shares


def origin_bands(a0):
    """Passive tag masses [class, band, channel, y, x] for a split start [2, 3, y, x]."""
    shares = band_shares(a0.sum(axis=(0, 1)))
    return a0[:, None] * shares[None, :, None, :, None]


def quantiles(whole, start):
    """q10, q50, q90 of whole density in y, uniform within a row.

    `start` is the t=0 cut row and never moves, so positions share one unwrapped
    frame. Material crossing that cut would reappear at the other end: this is a
    density diagnostic, not tracked particles.
    """
    mass = whole.sum(axis=1)[np.arange(start, start + C.SIZE) % C.SIZE]
    total = np.cumsum(mass)
    out = []
    for q in QUANTILES:
        target = q * total[-1]
        j = int(np.searchsorted(total, target))
        out.append(float(start - .5 + j + (target - (total[j] - mass[j])) / mass[j]))
    return out


def record_errors(r):
    """Numerical limit violations only. Shape and movement never appear here."""
    tol, bad = TOLERANCE, []
    lo, hi = np.asarray(r['mass_lo']), np.asarray(r['mass_hi'])
    m0 = np.asarray(r['timeseries'][0]['channel_mass'])
    if not np.isfinite([lo, hi]).all() or np.any(m0 <= 0) or \
            np.any(np.abs(np.stack((lo, hi)) - m0) > tol['mass'] * m0):
        bad.append('physical mass')
    if not np.isfinite(r['tag_mass']).all() or np.min(r['tag_mass']) <= 0:
        bad.append('empty tag')
    for name, limit in (('tag_error', 'tag'), ('tag_mass_error', 'tag_mass'), ('travel_error', 'travel')):
        if not 0 <= r[name] <= tol[limit]:
            bad.append(f'{name}={r[name]}')
    if not r['tag_min'] >= tol['tag_min']:
        bad.append(f'tag_min={r["tag_min"]}')
    if not r['min_mass'] >= 0:
        bad.append(f'min_mass={r["min_mass"]}')
    for s in r['segments']:
        for name, limit in (('input_error', 'input'), ('step_error', 'step')):
            if s[name] is None:
                if s['t'] in control_times(r['mode']):
                    bad.append(f'{name} missing at t={s["t"]}')
            elif not 0 <= s[name] <= tol[limit]:
                bad.append(f'{name}={s[name]} at t={s["t"]}')
    if r['mode'] == 'smoke' and r.get('switch_verified') is not True:
        bad.append(f'switch not verified: {r.get("switch")}')
    if not 0 <= r.get('native_block_error', 0.) <= tol['step']:
        bad.append(f'native_block_error={r["native_block_error"]}')
    return bad
