"""Offline archive verification and exploratory scoring; never imports JAX."""
from __future__ import annotations

import argparse
import math
import re
import sys
import zipfile
from pathlib import Path

import numpy as np

from study.light.intact import common as C


CLOSURE_FLOOR = .05
PAIRED_FLOOR = .01
PROJECTION_FLOOR = .5
MOTION_FLOOR = 8.
MAX_CENTER_STEP = 32.
HEX = re.compile(r'[0-9a-f]{64}')


def need(ok, what):
    if not ok:
        raise ValueError(what)


def arr(raw, shape, where):
    x = np.asarray(raw)
    need(x.shape == shape and x.dtype.kind in 'iuf' and np.isfinite(x).all(), where)
    return x.astype(np.float64, copy=False)


def read_npz(path, names, uncompressed_limit):
    with zipfile.ZipFile(path) as z:
        files = z.infolist()
        need(len(files) == len(names) and {i.filename for i in files} == {n + '.npy' for n in names}
             and sum(i.file_size for i in files) <= uncompressed_limit, f'{path}: NPZ members/size')
    with np.load(path, allow_pickle=False) as z:
        return [z[n] for n in names]


def expect_files(path, wanted):
    actual = {p.name for p in path.iterdir()}
    need(actual == set(wanted), f'{path}: missing {sorted(set(wanted)-actual)}, extra {sorted(actual-set(wanted))}')
    need(all(p.is_file() and not p.is_symlink() for p in path.iterdir()), f'{path}: non-regular file')


def verify_sample(s, step, channels, split, rid):
    where = f'{rid} t={step}'
    need(set(s) == {'t', 'channel_mass', 'components', 'peak', 'whole', 'blind'} and
         type(s['t']) is int and s['t'] == step, where + ': sample schema/time')
    cm = arr(s['channel_mass'], channels, where + ': channel masses')
    need(np.all(cm > 0.), where + ': empty material')
    mass = [cm.sum()] + ([cm[1].sum()] if split else [])
    peaks = arr(s['peak'], (len(mass),), where + ': peak')
    need(np.all(peaks > 0.) and np.all(peaks <= mass) and (not split or peaks[1] <= peaks[0]),
         where + ': peak bounds')
    for pop in ('whole', 'blind') if split else ('whole',):
        moment = arr(s[pop], (2, 2), where + ': moment')
        need(np.all(np.linalg.norm(moment, axis=1) <= 1. + 1e-12), where + ': moment bounds')
    need(split or s['blind'] is None, where + ': blind absent on screen')
    parts = s['components']
    comp = arr(parts, (len(parts), 3), where + ': components') if parts else np.empty((0, 3))
    area, whole, blind = comp.T
    slack = 1e-10 * mass[0]
    need(np.all(area == area.astype(int)) and np.all(area >= C.F.BODY_MIN_AREA) and
         area.sum() <= C.SIZE**2 and np.all(whole > 0.) and np.all(np.diff(whole) <= 0.) and
         np.all(whole + slack >= area * C.F.BODY_REL_THR * peaks[0]) and
         np.all(whole <= area * peaks[0] + slack) and np.all(blind >= 0.) and
         np.all(blind <= whole + slack) and whole.sum() <= mass[0] + slack and
         blind.sum() <= mass[-1] + slack and (split or np.array_equal(whole, blind)),
         where + ': component bounds')
    return cm


def verify_frame(frame, sample, label, split):
    cm = np.asarray(sample['channel_mass'])
    for i, pop in enumerate(('whole', 'blind') if split else ('whole',)):
        img = frame[i]
        step = sample['peak'][i] / 255.
        mass = cm.sum() if i == 0 else cm[1].sum()
        y = img * step
        # A rounded-zero pixel may still contain up to half a bin.
        lower = np.maximum(0., y - step / 2.)
        upper = np.minimum(sample['peak'][i], y + step / 2.)
        eps = 1e-10 * mass
        need(img.max() == 255 and lower.sum() <= mass + eps and upper.sum() >= mass - eps,
             label + ': frame mass incompatible')
        moment = C.F.moments(y)
        # Bound signed first moment numerator error by pixel L1 rounding error.
        err = np.maximum(y - lower, upper - y).sum()
        need(np.all(np.abs(np.asarray(moment) * y.sum() - np.asarray(sample[pop]) * mass) <= err + eps),
             label + ': frame moments incompatible')


def sample_match(saved, expected):
    """Float reductions/trigonometry may differ across CPU NumPy dispatch paths."""
    if saved['t'] != expected['t'] or len(saved['components']) != len(expected['components']):
        return False
    for k in ('whole', 'blind', 'channel_mass', 'peak', 'components'):
        if saved[k] is None or expected[k] is None:
            if saved[k] is not expected[k]:
                return False
        elif not np.allclose(saved[k], expected[k], atol=1e-12, rtol=1e-12):
            return False
    return True


def verify_record(src, rid, info, mode, initial=None):
    rp = src / 'records' / (rid + '.json')
    need(rp.is_file(), f'missing record {rid}')
    rec = C.read_json(rp)
    where = f'{rid}: '
    for k, v in dict(id=rid, mode=mode, **info).items():
        need(rec.get(k) == v and type(rec[k]) is type(v), where + f'wrong {k}')
    split = info['stage'] == 'assay'
    expected = set(info) | {'id', 'mode', 'initial_sha256', 'frame_sha256', 'lamp_sha256',
                            'effective_initial_sha256', 'mass_lo', 'mass_hi', 'min_mass',
                            'identity', 'timeseries'}
    need(set(rec) == expected, where + 'record schema')
    lamp = C.offered(info.get('lamp'))
    need(rec['lamp_sha256'] == C.H.array_digest(lamp), where + 'wrong offered lamp')
    for k in ('initial_sha256', 'frame_sha256', 'effective_initial_sha256'):
        need(isinstance(rec[k], str) and HEX.fullmatch(rec[k]), where + f'invalid {k}')
    if not split:
        need(rec['effective_initial_sha256'] == C.H.array_digest(lamp[None]), where + 'not unlit')
    params = C.MODES[mode]
    steps = list(range(0, params['steps'] + 1, params['every']))
    samples = rec['timeseries']
    need(len(samples) == len(steps), where + 'sample count')
    ch = (2, C.CHANNELS) if split else (C.CHANNELS,)
    masses = np.stack([verify_sample(s, t, ch, split, rid) for s, t in zip(samples, steps)])
    lo = arr(rec['mass_lo'], ch, where + 'bad mass low')
    hi = arr(rec['mass_hi'], ch, where + 'bad mass high')
    mass_tol = C.MASS_RTOL * masses[0]
    need(np.all(lo <= masses + mass_tol) and np.all(hi >= masses - mass_tol) and np.all(lo <= hi) and
         np.all(np.abs(masses - masses[0]) <= mass_tol) and np.all(np.abs(lo - masses[0]) <= mass_tol) and
         np.all(np.abs(hi - masses[0]) <= mass_tol) and
         np.isfinite(rec['min_mass']) and rec['min_mass'] >= 0., where + 'mass conservation/nonnegativity')
    if split:
        need(abs(masses[0, 0].sum() / masses[0].sum() - C.DOSE) <= C.MASS_RTOL,
             where + 'dose mismatch')
        ids = rec['identity']
        need([d['t'] for d in ids] == [0, params['steps'] // 2, params['steps']], where + 'identity cadence')
        for row in ids:
            keys = C.identity_keys(info)
            if info['arm'] == 'immutable':
                keys = (*keys, 'optical_velocity_delta')
                contrast = row['optical_velocity_delta']
                need(0. <= contrast < 2. and (mode != 'smoke' or row['t'] != 0 or contrast > 1e-8),
                     where + 'optical path not exercised or velocity out of bounds')
            need(set(row) == {'t', *keys}, where + 'identity fields')
            need(all(0 <= row[k] <= C.IDENTITY_ATOL for k in C.identity_keys(info)),
                 where + 'identity mismatch')
    else:
        need(rec['identity'] == [], where + 'unexpected identity rows')
    fp = src / 'frames' / (rid + '.npz')
    need(fp.is_file() and C.H.sha256_file(fp) == rec['frame_sha256'], where + 'missing frame or frame digest')
    layout = (len(params['frames']), 2 if split else 1, C.SIZE, C.SIZE)
    frames, times = read_npz(fp, ('grids', 'steps'), math.prod(layout) + 1024)
    need(frames.dtype == np.uint8 and frames.shape == layout and times.dtype.kind in 'iu' and
         np.array_equal(times, params['frames']), where + 'frame dtype/shape/steps')
    for frame, t in zip(frames, times):
        verify_frame(frame, samples[t // params['every']], where + f't={t}', split)
    if initial is not None:
        need(rec['initial_sha256'] == C.H.array_digest(initial), where + 'matched state digest')
        if split:
            eff = C.reference_inputs(initial, lamp, info['arm'])
            need(rec['effective_initial_sha256'] == C.H.array_digest(eff), where + 'wrong effective input')
        need(sample_match(samples[0], C.sample(initial, 0)) and
             np.all(np.abs(frames[0].astype(int) - C.encode_frame(initial)) <= 1),
             where + 'matched step-0 observation differs')
    return rec


def wrap(x):
    return (x + C.SIZE / 2.) % C.SIZE - C.SIZE / 2.


def track(samples, lamp, pop):
    missing = dict(closure=None, projection_cells=None, displacement_cells=None)
    moments = np.asarray([s[pop] for s in samples])
    if moments.ndim != 3 or np.any(np.linalg.norm(moments, axis=2) < C.F.MIN_MOMENT):
        return dict(missing, geometry='low_moment')
    centers = np.mod(np.arctan2(moments[..., 1], moments[..., 0]), 2 * np.pi) * C.SIZE / (2 * np.pi)
    initial = wrap(np.asarray(lamp) - centers[0])
    distance = np.linalg.norm(initial)
    if distance < MOTION_FLOOR or np.any(np.abs(initial) >= C.SIZE / 2. - 1.):
        return dict(missing, geometry='near_cue_or_antipode')
    shifts = wrap(np.diff(centers, axis=0))
    if np.any(np.linalg.norm(shifts, axis=1) >= MAX_CENTER_STEP):
        return dict(missing, geometry='center_jump')
    disp = shifts.sum(axis=0)
    closing = (distance - np.linalg.norm(wrap(np.asarray(lamp) - centers[-1]))) / distance
    return dict(geometry='ok', closure=float(closing), projection_cells=float(disp @ initial / distance),
                displacement_cells=disp.tolist(), initial_distance_cells=float(distance))


def comparison(rec, dark):
    lamp = C.F.lamp_position(rec['lamp'])
    a, d = rec['timeseries'], dark['timeseries']
    body, dark_body = C.body_report(a, True), C.body_report(d, True)
    out = dict(body_failures=body, dark_body_failures=dark_body)
    passes = not body and not dark_body
    for pop in ('whole', 'blind'):
        t, b = track(a, lamp, pop), track(d, lamp, pop)
        good = t['geometry'] == b['geometry'] == 'ok'
        gain = t['closure'] - b['closure'] if good else None
        projected_gain = t['projection_cells'] - b['projection_cells'] if good else None
        met = bool(good and t['closure'] > CLOSURE_FLOOR and gain > PAIRED_FLOOR and
                   t['projection_cells'] > PROJECTION_FLOOR and projected_gain > PROJECTION_FLOOR)
        out[pop] = dict(lamp=t, dark=b, gain=gain, projection_gain_cells=projected_gain, met=met)
        passes = passes and met
    out['intact_signal'] = passes
    out['evaluable'] = not dark_body and all(out[p]['lamp']['geometry'] == out[p]['dark']['geometry'] == 'ok'
                                            for p in ('whole', 'blind'))
    return out


def verify(src):
    src = Path(src)
    need(set(p.name for p in src.iterdir()) == {'manifest.json', 'complete.json', 'records', 'frames', 'starts'},
         'wrong archive root roster')
    need(not any(p.is_symlink() for p in src.rglob('*')), 'archive contains symlink')
    need(sum(p.stat().st_size for p in src.rglob('*') if p.is_file()) < C.RAW_LIMIT, 'archive too large')
    manifest = C.read_json(src / 'manifest.json')
    mode = manifest.get('mode')
    need(mode in C.MODES and manifest == C.manifest(mode), 'stale manifest, source, or input mismatch')
    receipt = C.read_json(src / 'complete.json')
    roster = C.screen_roster(mode)
    screen, records, verdicts = {}, {}, {}
    for species, seed in roster:
        start = C.key(species, seed)
        info = dict(species=species, seed=seed, stage='screen')
        rec = verify_record(src, start, info, mode)
        records[start] = rec
        failures = C.body_report(rec['timeseries'], False)
        verdicts[start] = not failures
        screen[start] = dict(species=species, seed=seed, pass_body=not failures, failure_steps=failures)
    selected = C.select_hosts(mode, verdicts)
    cases = C.assay_roster()
    starts = C.admitted(mode, selected)
    assays_expected = len(starts) * len(cases)
    need({k: v for k, v in receipt.items() if k != 'payload_sha256'} ==
         dict(mode=mode, selected=selected, records=len(roster) + assays_expected),
         'completion/admission receipt disagrees with unlit recount')
    rids = list(screen) + [C.assay_key(C.key(s, seed), spec) for s, seed in starts for spec in cases]
    expect_files(src / 'records', [r + '.json' for r in rids])
    expect_files(src / 'frames', [r + '.npz' for r in rids])
    expect_files(src / 'starts', [C.key(s, seed) + '.npz' for s, seed in starts])
    contrasts = {}
    outcomes = {}
    for species, seed in starts:
        start = C.key(species, seed)
        fp = src / 'starts' / (start + '.npz')
        a, = read_npz(fp, ('a',), C.CHANNELS * C.SIZE**2 * 8 + 512)
        need(a.dtype == np.float64 and a.shape == (C.CHANNELS, C.SIZE, C.SIZE) and
             np.isfinite(a).all() and (a >= 0).all() and a.sum() > 0., start + ': bad settled state')
        rec = records[start]
        need(C.H.array_digest(a) == rec['initial_sha256'] and sample_match(rec['timeseries'][0], C.sample(a, 0)),
             start + ': start does not match screen')
        split = {layout: C.split_start(a, layout, seed) for layout in C.LAYOUTS}
        local = {}
        for spec in cases:
            rid = C.assay_key(start, spec)
            local[rid] = verify_record(src, rid, dict(species=species, seed=seed, stage='assay', **spec),
                                       mode, initial=split[spec['layout']])
        for layout in C.LAYOUTS:
            dark = local[C.assay_key(start, C.case(layout, 'dark', None))]
            # Report free-running dark drift separately: not a matched-state identity.
            outcomes[start + '__' + layout] = dict(
                dark_vs_native_whole_max_moment_delta=float(np.max(np.abs(
                    np.array([s['whole'] for s in dark['timeseries']]) -
                    np.array([s['whole'] for s in rec['timeseries']])))))
            for lamp in C.F.LAMPS:
                group = {}
                for arm in C.LIT_ARMS:
                    r = local[C.assay_key(start, C.case(layout, arm, lamp))]
                    group[arm] = comparison(r, dark) if mode != 'smoke' else None
                if mode != 'smoke':
                    def delta(pop, control):
                        t, c = (group[k][pop]['lamp']['closure'] for k in ('immutable', control))
                        return None if t is None or c is None else t - c

                    contrasts[f'{start}__{layout}__{lamp}'] = dict(
                        comparisons=group,
                        immutable_minus_controls={arm: {p: delta(p, arm) for p in ('whole', 'blind')}
                                                  for arm in ('full', 'dim', 'fractional')})
    need(receipt.get('payload_sha256') == C.payload_digest(src), 'completion payload digest mismatch')
    consistent = [dict(species=s, layout=layout) for s in selected for layout in C.LAYOUTS
                  if all(contrasts[f'{C.key(s, seed)}__{layout}__{lamp}']['comparisons']['immutable']['intact_signal']
                         for seed in C.MODES[mode]['seeds'] for lamp in C.F.LAMPS)]
    if mode == 'smoke':
        status = 'not_tested_smoke'
    elif not selected:
        status = 'not_tested_no_qualified_host'
    elif consistent:
        status = 'tested_consistent_exploratory_signal'
    elif not any(c['comparisons']['immutable']['evaluable'] for c in contrasts.values()):
        status = 'tested_uninterpretable_controls_or_geometry'
    else:
        status = 'tested_no_consistent_intact_signal'
    return dict(mode=mode, status='smoke_plumbing_pass' if mode == 'smoke' else 'screen_integrity_pass',
                scientific_status=status, screen=screen, screen_expected=len(roster), selected=selected,
                qualified=[s for s in C.SPECIES if mode == 'screen' and all(
                    verdicts[C.key(s, seed)] for seed in C.MODES[mode]['seeds'])],
                assays_expected=assays_expected, consistent=consistent, contrasts=contrasts,
                immutable_evaluable=sum(c['comparisons']['immutable']['evaluable'] for c in contrasts.values()),
                dark_drift=outcomes)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--input', type=Path, required=True)
    ap.add_argument('--out', type=Path, required=True)
    args = ap.parse_args(argv)
    try:
        need(not args.out.exists() or not any(args.out.iterdir()), 'score output must be fresh')
        out = verify(args.input)
        args.out.mkdir(parents=True, exist_ok=True)
        C.write_json(args.out / 'score.json', out)
    except (ValueError, KeyError, TypeError, OSError, IndexError, zipfile.BadZipFile) as e:
        print(f'intact: rejected archive: {e}', file=sys.stderr)
        return 2
    print(f"{out['status']} {out['scientific_status']} screen={out['screen_expected']} "
          f"assay={out['assays_expected']} qualified={len(out['qualified'])}")
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
