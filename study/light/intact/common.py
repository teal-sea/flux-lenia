"""Frozen roster and numerical observations; imports no JAX."""
from __future__ import annotations

import json
from functools import lru_cache
from hashlib import sha256

import numpy as np

from study.light.fable import common as F
from study.light.graft import helpers as H

ROOT = H.ROOT
SIZE = F.SIZE
CHANNELS = 3
DOSE = .4
MASS_RTOL = 1e-10
IDENTITY_ATOL = 1e-12
CAP = 3
RAW_LIMIT = 40_000_000
LAYOUTS = ('scattered', 'edge')
LIT_ARMS = ('immutable', 'full', 'dim', 'fractional')
NAMES = ('OSCILLIS MITOSA VAGRANT CORONA SPLITTER DRIFTER NUCLEUS TENDRIL ARBORIS '
         'CILIATA FLAGELLA GLOBULA HELIX LUMINA MEDUSA NODULUS ORBITA PULSARA '
         'QUASARIA RADIATA SPIRALIS TORQUATA UNDULA VESICA XENIA YGGRA ZONATA '
         'ANTENNA BIFIDA CATENA').split()
SPECIES = tuple(f'SPECIES_{i:03d}_{s}' for i, s in enumerate(NAMES, 1)) + ('SYNTH_001',)
GENOMES = {s: f'outputs/species/{s}_genome.json' for s in SPECIES[:-1]} | {'SYNTH_001': H.GENOME_REL}
MODES = {
    'screen': dict(settle=360, steps=400, every=20, frames=[0, 100, 200, 300, 400], seeds=[3101, 3102]),
    'smoke': dict(settle=20, steps=40, every=20, frames=[0, 20, 40], seeds=[3199]),
}
RELS = ('engine/__init__.py', 'engine/neural_field.py', 'study/light/fable/common.py',
        'study/light/graft/helpers.py', F.LAMPS_REL,
        *(f'study/light/intact/{f}' for f in ('PROTOCOL.md', 'common.py', 'run.py', 'score.py')),
        *GENOMES.values())
write_json, write_npz = F.write_json, F.write_npz


def read_json(path):
    def fields(pairs):
        value = dict(pairs)
        if len(pairs) != len(value):
            raise ValueError(f'{path}: duplicate JSON key')
        return value

    def nonfinite(text):
        raise ValueError(f'{path}: invalid constant {text}')

    return json.loads(path.read_text(), object_pairs_hook=fields, parse_constant=nonfinite)


def screen_roster(mode):
    return [(s, seed) for s in (SPECIES if mode == 'screen' else ('SYNTH_001',))
            for seed in MODES[mode]['seeds']]


def key(species, seed):
    return f'{species}__{seed}'


def case(layout, arm, lamp):
    return dict(layout=layout, arm=arm, lamp=lamp)


def assay_roster():
    return [spec for layout in LAYOUTS for spec in
            [case(layout, 'dark', None), *(case(layout, arm, lamp)
              for lamp in F.LAMPS for arm in LIT_ARMS)]]


def assay_key(start, spec):
    return f"{start}__{spec['layout']}__{spec['arm']}__{spec['lamp'] or 'off'}"


def select_hosts(mode, verdicts):
    return [s for s in SPECIES if mode == 'screen' and all(
        verdicts[key(s, seed)] for seed in MODES[mode]['seeds'])][:CAP]


def admitted(mode, selected):
    return [(s, seed) for s, seed in screen_roster(mode) if mode == 'smoke' or s in selected]


def manifest(mode):
    hashes = {p: H.sha256_file(ROOT / p) for p in RELS}
    for p in hashes.keys() & F.PINNED.keys():
        if hashes[p] != F.PINNED[p]:
            raise ValueError(f'pinned input mismatch: {p}')
    spawn = {}
    for s, p in GENOMES.items():
        d = read_json(ROOT / p)
        spawn[s] = [d['spawn_radius'], d['spawn_peak']]
    return dict(schema='intact-v1', mode=mode, params=MODES[mode],
                screen=[[s, seed] for s, seed in screen_roster(mode)],
                source_sha256=hashes, lamp_digests=F.LAMP_DIGESTS,
                assay=assay_roster(), selection_cap=CAP, spawn_radius_peak=spawn,
                spawn_center=[SIZE // 2] * 2, genome_vector='zero', dose=DOSE,
                physics='native configs; x64 CPU; food off', versions=F.VERSIONS)


def prepare(out, mode):
    if out.exists() and any(out.iterdir()):
        raise ValueError(f'not a fresh output directory: {out}')
    for d in ('records', 'frames', 'starts'):
        (out / d).mkdir(parents=True, exist_ok=True)
    write_json(out / 'manifest.json', manifest(mode))


def finish(out, mode, selected):
    n = sum(p.stat().st_size for p in out.rglob('*') if p.is_file())
    if n > RAW_LIMIT - 1024:
        raise ValueError(f'raw size limit exceeded: {n} bytes')
    write_json(out / 'complete.json', dict(mode=mode, selected=selected,
               records=len(list((out / 'records').glob('*.json'))), payload_sha256=payload_digest(out)))


def payload_digest(out):
    paths = [out / 'manifest.json', *(p for d in ('records', 'frames', 'starts')
                                      for p in (out / d).iterdir())]
    index = ''.join(f'{p.relative_to(out).as_posix()} {H.sha256_file(p)}\n' for p in sorted(paths))
    return sha256(index.encode()).hexdigest()


def split_start(a, layout, seed):
    # Same seed across species; a deterministic cell order per settled support.
    g, _ = H.select_region(a.sum(axis=0), DOSE,
                           'dispersed' if layout == 'scattered' else layout, seed=9876000 + seed)
    sighted = a * g
    return np.stack((sighted, a - sighted))


@lru_cache(maxsize=1)
def lamps():
    return F.load_lamps()


def offered(lamp):
    return np.zeros((SIZE, SIZE)) if lamp is None else lamps()[lamp]


def route(spec):
    # Dynamic argument to the JIT so all lamp/layout/arm cases share one trace.
    return dict(dark=(0., 0., False), immutable=(1., 0., False), full=(1., 1., False),
                dim=(DOSE, DOSE, False), fractional=(1., 1., True))[spec['arm']]


def effective_inputs(xp, a, light, sighted_gain, blind_gain, fractional):
    local = a[0].sum(axis=0)
    total = local + a[1].sum(axis=0)
    frac = xp.clip(local / xp.where(total > 0., total, 1.), 0., 1.)
    field = xp.where(fractional, light * frac, light)
    return xp.stack((field * sighted_gain, field * blind_gain))


def reference_inputs(a, light, arm):
    """Independent arm oracle for matched-state identities and offline validation."""
    match arm:
        case 'dark':
            return np.zeros((2, *light.shape), dtype=light.dtype)
        case 'immutable':
            return np.stack((light, np.zeros_like(light)))
        case 'full':
            return np.stack((light, light))
        case 'dim':
            return np.stack((DOSE * light, DOSE * light))
        case 'fractional':
            sight = a[0].sum(axis=0)
            total = a[1].sum(axis=0) + sight
            share = np.divide(sight, total, out=np.zeros_like(total), where=total > 0.)
            field = light * share
            return np.stack((field, field))
        case _:
            raise ValueError(f'unknown optical arm: {arm}')


def channel_mass(a):
    return a.sum(axis=(-2, -1))


def sample(a, step):
    split = a.ndim == 4
    fields = a.sum(axis=-3)
    whole = fields.sum(axis=0) if split else fields
    blind = fields[1] if split else whole
    parts = []
    for y, x in F.components(whole > F.BODY_REL_THR * whole.max()):
        if len(y) >= F.BODY_MIN_AREA:
            parts.append([len(y), float(whole[y, x].sum()), float(blind[y, x].sum())])
    parts.sort(key=lambda c: -c[1])
    return dict(t=step, channel_mass=channel_mass(a).tolist(), components=parts,
                peak=[float(whole.max())] + ([float(blind.max())] if split else []),
                whole=F.moments(whole), blind=F.moments(blind) if split else None)


def body_failures(sample, split):
    cm = np.asarray(sample['channel_mass'])
    parts = sample['components']
    failures = []
    if len(parts) != 1:
        failures.append('component_count')
    body = parts[0] if parts else (0, 0., 0.)
    if body[1] < F.BODY_MIN_FRAC * cm.sum():
        failures.append('whole_mass_in_body')
    if split and body[2] < F.BODY_MIN_FRAC * cm[1].sum():
        failures.append('blind_mass_in_body')
    for pop in ('whole', 'blind') if split else ('whole',):
        moment = sample[pop]
        if moment is None or np.any(np.linalg.norm(moment, axis=1) < F.MIN_MOMENT):
            failures.append(pop + '_moment')
    return failures


def body_report(samples, split):
    return {str(s['t']): bad for s in samples if (bad := body_failures(s, split))}


def identity_keys(spec):
    return (('input_error', 'blind_dark_next', 'sighted_full_next') if spec['arm'] == 'immutable'
            else ('input_error', 'common_native_next'))


def encode_frame(a):
    d = a.sum(axis=-3)
    fields = np.stack((d.sum(axis=0), d[1])) if a.ndim == 4 else d[None]
    peak = fields.max(axis=(-2, -1), keepdims=True)
    return np.rint(fields / np.where(peak > 0., peak, 1.) * 255).astype(np.uint8)
