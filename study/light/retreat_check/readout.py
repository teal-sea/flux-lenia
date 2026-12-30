"""Describe the already-scored retreat-v1 screen without rerunning or regrading it."""
from __future__ import annotations

import argparse
import io
import json
import math
import re
import sys
import zipfile
from hashlib import file_digest, sha256
from pathlib import Path
from statistics import median

import numpy as np

from study.light.intact import common as I
from study.light.retreat import common as K

CHECKPOINTS = (400, 1000, 2000)
HALF = 1000
SAMPLE_TIMES = range(0, 2001, 20)
ARMS = ('full', 'dim', 'immutable')
AWAY = {'pN': 1, 'pS': -1}
SECTOR = (38, 90)  # pS - 64, pN + 64, in absolute y coordinates
POPS = ('whole', 'blind')
MATERIAL = ('whole', 'bands', 'marked', 'unmarked', 'class_bands')
HEX = re.compile(r'[0-9a-f]{64}')


def need(ok, what):
    if not ok:
        raise ValueError(what)


def number(value, where):
    need(type(value) in (int, float) and math.isfinite(value), where + ': expected finite number')
    return float(value)


def array(value, shape, where):
    a = np.asarray(value)
    need(a.shape == shape and a.dtype.kind in 'iuf' and np.isfinite(a).all(), where + ': invalid array')
    return a.astype(np.float64, copy=False)


def parse_json(data):
    def unique(items):
        out = dict(items)
        need(len(out) == len(items), 'duplicate JSON key')
        return out

    def invalid(name):
        raise ValueError(f'nonfinite JSON constant {name}')

    return json.loads(data, object_pairs_hook=unique, parse_constant=invalid)


def identity(obj, expected, where):
    for key, value in expected.items():
        actual = obj[key]
        need(type(actual) is type(value) and actual == value, f'{where}: wrong {key}')


def archive_index(root, roster):
    """Check the exact screen roster and bind the raw archive to its receipt."""
    groups = {
        'starts': {K.start_key(s, seed) + '.npz' for s, seed in roster},
        'records': {K.record_id(s, seed, *path) + '.json' for s, seed in roster for path in K.paths()},
        'frames': {K.record_id(s, seed, *path) + '.npz' for s, seed in roster for path in K.paths()},
    }
    need(root.is_dir() and not root.is_symlink() and {p.name for p in root.iterdir()} ==
         {'manifest.json', 'complete.json', *groups}, 'wrong archive root roster')
    paths = ['manifest.json']
    for folder, wanted in groups.items():
        d = root / folder
        need(not d.is_symlink() and d.is_dir() and {p.name for p in d.iterdir()} == wanted,
             f'wrong {folder} roster')
        paths.extend(f'{folder}/{name}' for name in wanted)
    files = [root / p for p in [*paths, 'complete.json']]
    need(all(not p.is_symlink() and p.is_file() for p in files), 'archive contains non-regular file')
    need(sum(p.stat().st_size for p in files) <= K.RAW_LIMIT, 'archive exceeds frozen size limit')
    hashes = {}
    for rel in sorted(paths):
        with (root / rel).open('rb') as f:
            hashes[rel] = file_digest(f, 'sha256').hexdigest()
    payload = sha256(''.join(f'{rel} {h}\n' for rel, h in hashes.items()).encode()).hexdigest()
    receipt_data = (root / 'complete.json').read_bytes()
    receipt = parse_json(receipt_data)
    need(set(receipt) == {'records', 'payload_sha256'}, 'wrong completion receipt fields')
    identity(receipt, dict(records=len(groups['records']), payload_sha256=payload), 'completion receipt')
    return hashes, dict(payload_sha256=payload, manifest_sha256=hashes['manifest.json'],
                        complete_sha256=sha256(receipt_data).hexdigest())


def indexed_bytes(root, rel, hashes):
    data = (root / rel).read_bytes()
    need(sha256(data).hexdigest() == hashes[rel], f'{rel}: changed since payload check')
    return data


def start_weights(data, seed, where):
    buf = io.BytesIO(data)
    with zipfile.ZipFile(buf) as z:
        members = z.infolist()
        need(len(members) == 1 and members[0].filename == 'a.npy' and
             members[0].file_size <= 3 * I.SIZE**2 * 8 + 512, where + ': bad settled NPZ')
    buf.seek(0)
    with np.load(buf, allow_pickle=False) as z:
        a = z['a']
    need(a.shape == (3, I.SIZE, I.SIZE) and a.dtype == np.float64 and
         np.isfinite(a).all() and (a >= 0.).all() and a.sum() > 0., where + ': invalid settled start')
    split = I.split_start(a, 'scattered', seed)
    tags = K.origin_bands(split).sum(axis=(2, 3, 4))
    return I.H.array_digest(split), tags


def center_report(pairs):
    """Use absolute angles, not the primary score's t=0-relative displacement."""
    m = np.asarray(pairs, dtype=np.float64)
    magnitudes = np.linalg.norm(m, axis=1)
    angles = np.arctan2(m[:, 1], m[:, 0]) * I.SIZE / math.tau
    defined = magnitudes > 0
    absolute = (angles[defined] % I.SIZE) % I.SIZE
    inside = (absolute > SECTOR[0]) & (absolute < SECTOR[1])
    jumps = (np.diff(angles) + I.SIZE / 2) % I.SIZE - I.SIZE / 2
    return dict(samples=len(m), y_min=float(absolute.min()) if absolute.size else None,
                y_max=float(absolute.max()) if absolute.size else None,
                minimum_moment=float(magnitudes.min()),
                low_moment_samples=int(np.count_nonzero(magnitudes < I.F.MIN_MOMENT)),
                undefined_samples=int(len(m) - absolute.size),
                inside_sector_samples=int(np.count_nonzero(inside)),
                outside_sector_samples=int(np.count_nonzero(~inside)),
                center_jump_samples=int(np.count_nonzero(defined[:-1] & defined[1:] & (np.abs(jumps) >= 32))))


def material(travel, weights):
    """Weighted reductions of the six passive tags, with explicit groups."""
    cells = range(2)
    bands = range(3)

    def weighted(group):
        group = tuple(group)
        return (math.fsum(travel[c][b] * weights[c][b] for c, b in group) /
                math.fsum(weights[c][b] for c, b in group))

    return dict(whole=weighted((c, b) for c in cells for b in bands),
                marked=weighted((0, b) for b in bands), unmarked=weighted((1, b) for b in bands),
                bands=[weighted((c, b) for c in cells) for b in bands],
                class_bands=travel)


def contrast(north, south, dark):
    out = {}
    for k in MATERIAL:
        n, s, d = (np.asarray(x[k], dtype=np.float64) for x in (north, south, dark))
        dn, ds = n - d, d - s
        out[k] = dict(D_N=dn.tolist(), D_S=ds.tolist(), R=((dn + ds) / 2).tolist())
    return out


def lamp_motion(first, dark_pre, full_pre, reverse_pre, full_end, reverse_end):
    """Half-window signed net travel, not a velocity test or a shape test."""
    old, new = AWAY[first], -AWAY[first]
    released, switched = full_end - full_pre, reverse_end - reverse_pre

    def flipped(a, b):
        return a > 0 > b or a < 0 < b

    return dict(released_first_y=full_pre, switched_first_y=reverse_pre,
                released_second_y=released, switched_second_y=switched,
                dark_first_y=dark_pre, dark_first_away=old * dark_pre,
                first_world_away=old * full_pre, first_vs_dark_away=old * (full_pre - dark_pre),
                new_world_away=new * switched, released_in_new_away_direction=new * released,
                new_extra_vs_released_away=new * (switched - released),
                reverse_literal_reversal=flipped(reverse_pre, switched),
                released_literal_reversal=flipped(full_pre, released))


class ScoreCheck:
    """Exact identity/health; allow roundoff only in independent numeric reductions."""
    def __init__(self):
        self.count = 0
        self.max_abs_difference = 0.

    def numeric(self, actual, scored, where):
        if isinstance(actual, dict):
            for k, v in actual.items():
                self.numeric(v, scored[k], f'{where}.{k}')
        elif isinstance(actual, list):
            need(isinstance(scored, list) and len(scored) == len(actual), where + ': score shape mismatch')
            for j, (a, b) in enumerate(zip(actual, scored)):
                self.numeric(a, b, f'{where}[{j}]')
        else:
            expected = number(scored, where)
            need(math.isclose(actual, expected, abs_tol=2e-12, rel_tol=1e-13), where + ': score disagrees')
            self.count += 1
            self.max_abs_difference = max(self.max_abs_difference, abs(actual - expected))


def read_record(rec, series_id, a_sha, expected_tags, frame_sha, spec):
    species, seed, arm, first = spec
    identity(rec, dict(id=series_id, species=species, seed=seed, arm=arm, first=first, mode='screen',
                       initial_sha256=a_sha, frame_sha256=frame_sha), series_id)
    need(not rec.keys() & {'synthetic_fixture', 'switch_verified', 'switch', 'native_block_error'},
         series_id + ': synthetic or smoke record')
    tags = array(rec['tag_mass'], (2, 3), series_id + ' tag_mass')
    need((tags > 0.).all() and np.allclose(tags, expected_tags, atol=0., rtol=K.TOLERANCE['tag_mass']),
         series_id + ': per-class band mass differs from settled start')
    samples = rec['timeseries']
    segments = rec['segments']
    need(len(samples) == len(SAMPLE_TIMES) and len(segments) == len(SAMPLE_TIMES) - 1,
         series_id + ': sample/segment count')
    pairs = {p: [] for p in POPS}
    travel = []
    for j, (t, sample) in enumerate(zip(SAMPLE_TIMES, samples)):
        identity(sample, dict(t=t), series_id + ' sample')
        travel.append(array(sample['travel'], (2, 3), series_id + ' travel'))
        for p in POPS:
            m = array(sample[p], (2, 2), series_id + ' moment')
            need(np.all(np.linalg.norm(m, axis=1) <= 1 + 1e-12), series_id + ': moment exceeds unit norm')
            pairs[p].append(m[0].tolist())
        if j < len(segments):
            g = segments[j]
            lamp, gains = K.applied(arm, first, t, HALF)
            identity(g, dict(t=t, lamp=lamp, effective_sha256=K.fields_digest(lamp, gains)),
                     f'{series_id} segment t={t}')
            need(isinstance(g['state_sha256'], str) and HEX.fullmatch(g['state_sha256']),
                 series_id + ': bad segment state digest')
    need(not np.any(travel[0]) and np.all(np.abs(np.diff(travel, axis=0)) <= SAMPLE_TIMES.step),
         series_id + ': invalid cumulative travel')
    stats = {p: center_report(pairs[p]) for p in POPS}
    geometry = {p: 'low_moment' if s['low_moment_samples'] else
                'center_jump' if s['center_jump_samples'] else 'ok' for p, s in stats.items()}
    body = I.body_report(samples, split=True)
    healthy = not body and all(v == 'ok' for v in geometry.values())
    health = []
    for t in CHECKPOINTS:
        failed = min((int(k) for k in body if int(k) <= t), default=None)
        health.append(dict(through_t=t, body_ok=failed is None, first_body_failure_t=failed,
                           body_failures=[] if failed is None else body[str(failed)],
                           geometry_full_run=geometry, healthy_full_run=healthy))
    values = {t: material(travel[t // SAMPLE_TIMES.step].tolist(), tags.tolist()) for t in CHECKPOINTS}
    error = float(np.max(np.abs(tags / expected_tags - 1)))
    return values, stats, health, error


def same_sample(a, b):
    return (a['t'] == b['t'] and len(a['components']) == len(b['components']) and
            all(np.allclose(a[k], b[k], atol=1e-12, rtol=1e-12) for k in
                ('whole', 'blind', 'channel_mass', 'peak', 'components', 'travel', 'q_y')))


def check_prefix(full, rev, where):
    n = HALF // SAMPLE_TIMES.step
    need(all(a[k] == b[k] for a, b in zip(full['segments'][:n], rev['segments'][:n])
             for k in ('effective_sha256', 'state_sha256')) and
         all(same_sample(a, b) for a, b in zip(full['timeseries'][:n + 1], rev['timeseries'][:n + 1])),
         where + ': switch and release prefixes differ')


def same_json(a, b):
    """Compared score metadata must also have the expected JSON types."""
    return json.dumps(a, sort_keys=True) == json.dumps(b, sort_keys=True)


def describe_start(records, measured, scored, check, key):
    dark = ('dark', None)
    values = {p: m[0] for p, m in measured.items()}
    centers = {f'{a}__{f or "off"}': m[1] for (a, f), m in measured.items()}
    health = {f'{a}__{f or "off"}': m[2] for (a, f), m in measured.items()}
    need(same_json(health, scored['health']), key + ': score health disagrees')
    healthy = {p: m[2][-1]['healthy_full_run'] for p, m in measured.items()}
    need(scored['dark_healthy'] is healthy[dark], key + ': wrong score dark health')
    paired = {a: healthy[dark] and all(healthy[a, f] for f in AWAY) for a in (*ARMS, 'reverse')}
    arms_ok = dict(paired, switch=paired['full'] and paired['reverse'],
                   full_dim_immutable=all(paired[a] for a in ARMS))
    signed = scored['signed']
    responses = {a: {} for a in ARMS}
    for t in CHECKPOINTS:
        ref = signed[str(t)]
        d = values[dark][t]
        check.numeric(d, ref['raw']['dark'], f'{key}.{t}.dark.raw')
        for a in (*ARMS, 'reverse'):
            n, s = (values[a, f][t] for f in AWAY)
            c = contrast(n, s, d)
            check.numeric(c, ref['contrast'][a], f'{key}.{t}.{a}')
            for f, v in zip(AWAY, (n, s)):
                check.numeric(v, ref['raw'][a][f], f'{key}.{t}.{a}.{f}.raw')
            if a in ARMS:
                responses[a][str(t)] = {k: c[k]['R'] for k in ('whole', 'marked', 'unmarked', 'bands')}
                responses[a][str(t)]['marked_minus_unmarked_R'] = c['marked']['R'] - c['unmarked']['R']
            if a == 'full' and t != 400:
                b = c['bands']['R']
                check.numeric(b, scored['full_band_R'][str(t)], f'{key}.{t}.full_band_R')
                check.numeric(max(b) - min(b), scored['full_band_R_spread'][str(t)], f'{key}.{t}.band_spread')
        for a, b in (('full', 'dim'), ('full', 'immutable'), ('dim', 'immutable')):
            for k in ('whole', 'bands', 'unmarked'):
                got = np.subtract(responses[a][str(t)][k], responses[b][str(t)][k]).tolist()
                check.numeric(got, ref['R_gaps'][f'{a}_minus_{b}'][k], f'{key}.{t}.{a}-{b}.{k}')
    motion = {}
    p = scored['after_switch_2000_minus_1000']
    # The published rule and its status are not replaced. Check its reported inputs.
    counter = scored['levels']['countersteer']
    components = dict(dark_healthy=healthy[dark],
                      full_directional_bias=paired['full'] and all(
                          signed[str(HALF)]['contrast']['full']['whole'][k] > 0 for k in ('D_N', 'D_S')))
    for first, old in AWAY.items():
        check_prefix(records['full', first], records['reverse', first], f'{key}.{first}')
        f, r = (values[a, first] for a in ('full', 'reverse'))
        d = values[dark]
        f0, r0, f1, r1 = (v[t] for t in (HALF, 2 * HALF) for v in (f, r))
        m = lamp_motion(first, d[HALF]['whole'], f0['whole'], r0['whole'], f1['whole'], r1['whole'])
        released = np.subtract(f1['bands'], f0['bands'])
        switched = np.subtract(r1['bands'], r0['bands'])
        extra = switched - released
        m.update(released_band_second_y=released.tolist(), switched_band_second_y=switched.tolist(),
                 switched_band_second_away=(-old * switched).tolist(),
                 new_extra_band_vs_released_away=(-old * extra).tolist())
        motion[first] = m
        ref = p[first]
        identity(ref, dict(new_away_sign=-old), f'{key}.{first}.switch')
        check.numeric(dict(reverse_change=m['switched_second_y'], released_change=m['released_second_y'],
                           band_change_minus_released=extra.tolist(), reverse_band_change=switched.tolist()),
                      ref, f'{key}.{first}.switch')
        components[f'full_{first}_healthy'] = healthy['full', first]
        components[f'reverse_{first}_healthy'] = healthy['reverse', first]
        # Use the checked primary binary64 operands for its strict sign predicates.
        components[f'first_{first}_reverse_moves_new_away'] = -old * ref['reverse_change'] > 0
        components[f'first_{first}_reverse_beats_released_twin'] = -old * (
            ref['reverse_change'] - ref['released_change']) > 0
        for name, x in zip(K.BANDS, ref['band_change_minus_released']):
            components[f'first_{first}_band_{name}_relative_to_twin'] = -old * x > 0
    need(same_json(components, counter['components']) and counter['passed'] is all(components.values()),
         key + ': inconsistent published countersteer components or status')
    gaps = {t: {k: responses['immutable'][t][k] - responses['dim'][t][k]
                for k in ('whole', 'marked', 'unmarked', 'marked_minus_unmarked_R')}
            for t in map(str, CHECKPOINTS)}
    return dict(centers=centers, health={p: v[-1] for p, v in health.items()}, matched_healthy=arms_ok,
                max_relative_tag_mass_error=max(m[3] for m in measured.values()),
                motion=motion, R=responses, immutable_minus_dim_R=gaps,
                published_countersteer=counter['passed'])


def summarize(rows):
    """Use starts (never paths or samples) as the unit for behavioral tallies."""
    planned = len(rows)

    def cohort(*filters):
        return [s for s in rows.values() if all(s['matched_healthy'][f] for f in filters)]

    def stats(values):
        return dict(n=len(values), median=median(values) if values else None,
                    positive=sum(x > 0 for x in values), zero=sum(x == 0 for x in values),
                    negative=sum(x < 0 for x in values))

    def behavior(group):
        def both(s, field):
            return all(s['motion'][f][field] > 0 for f in AWAY)

        n = len(group)
        return dict(n=n, of_planned=planned,
                    both_first_world_away=sum(both(s, 'first_world_away') for s in group),
                    both_first_vs_dark_away=sum(both(s, 'first_vs_dark_away') for s in group),
                    by_first_lamp={f: {k: stats([s['motion'][f][k] for s in group]) for k in
                                       ('dark_first_away', 'first_world_away', 'first_vs_dark_away')}
                                   for f in AWAY})

    def switches(group):
        n = len(group)
        counts = {}
        for field in ('reverse_literal_reversal', 'released_literal_reversal'):
            counts[field] = {f: sum(s['motion'][f][field] for s in group) for f in AWAY}
            counts[field]['both'] = sum(all(s['motion'][f][field] for f in AWAY) for s in group)
        counts['both_post_switch_world_away'] = sum(all(s['motion'][f]['new_world_away'] > 0 for f in AWAY)
                                                  for s in group)
        counts['both_post_switch_extra_away'] = sum(all(s['motion'][f]['new_extra_vs_released_away'] > 0
                                                       for f in AWAY) for s in group)
        counts['published_countersteer'] = sum(s['published_countersteer'] for s in group)
        counts['published_countersteer_without_both_reversals'] = sum(
            s['published_countersteer'] and not all(s['motion'][f]['reverse_literal_reversal'] for f in AWAY)
            for s in group)
        fields = ('released_first_y', 'released_second_y', 'switched_first_y', 'switched_second_y',
                  'new_world_away', 'new_extra_vs_released_away')
        medians = {f: {k: stats([s['motion'][f][k] for s in group]) for k in fields} for f in AWAY}
        for f in AWAY:
            for k in ('switched_band_second_away', 'new_extra_band_vs_released_away'):
                medians[f][k] = {band: stats([s['motion'][f][k][i] for s in group])
                                 for i, band in enumerate(K.BANDS)}
        return dict(n=n, of_planned=planned, counts=counts, by_first_lamp=medians)

    def response(group, arm):
        by_t = {}
        for t in map(str, CHECKPOINTS):
            fields = ('whole', 'marked', 'unmarked', 'marked_minus_unmarked_R')
            data = [s['R'][arm][t] if arm else s['immutable_minus_dim_R'][t] for s in group]
            by_t[t] = {k: stats([v[k] for v in data]) for k in fields}
        return dict(n=len(group), of_planned=planned, by_t=by_t)

    def sector(pop):
        series = [p[pop] for s in rows.values() for p in s['centers'].values()]
        lo = [(k, path, p[pop]['y_min']) for k, s in rows.items() for path, p in s['centers'].items()
              if p[pop]['y_min'] is not None]
        hi = [(k, path, p[pop]['y_max']) for k, s in rows.items() for path, p in s['centers'].items()
              if p[pop]['y_max'] is not None]

        def point(item):
            return None if item is None else dict(zip(('start', 'path', 'y'), item))

        counts = {k: sum(p[k] for p in series) for k in ('samples', 'low_moment_samples',
                  'undefined_samples', 'inside_sector_samples', 'outside_sector_samples', 'center_jump_samples')}
        return dict(paths=len(series), **counts, y_min=point(min(lo, key=lambda a: a[2], default=None)),
                    y_max=point(max(hi, key=lambda a: a[2], default=None)),
                    minimum_moment=min(p['minimum_moment'] for p in series))

    all_rows = cohort()
    r = {a: dict(all=response(all_rows, a), healthy_arm_pair=response(cohort(a), a),
                 common_healthy=response(cohort('full_dim_immutable'), a)) for a in ARMS}
    attrition = {p: [k for k, s in rows.items() if not s['health'][p]['healthy_full_run']]
                 for p in next(iter(rows.values()))['health']}
    untestable = attrition['dark__off']
    return dict(first=dict(all=behavior(all_rows), matched_healthy=behavior(cohort('full'))),
                switch=dict(all=switches(all_rows), matched_healthy=switches(cohort('switch'))),
                R=r,
                immutable_minus_dim_R=dict(all=response(all_rows, None),
                    matched_healthy=response(cohort('dim', 'immutable'), None)),
                sector=dict(y_open_interval=list(SECTOR), **{p: sector(p) for p in POPS}),
                attrition=dict(planned_starts=planned, untestable_dark_starts=untestable,
                               dark_healthy_starts=planned - len(untestable),
                               unhealthy_starts_by_path=attrition))


def readout(root, score_file):
    roster = K.starts('screen')
    # Reject smoke before loading anything other than the manifest.
    need(root.is_dir() and not root.is_symlink() and (root / 'manifest.json').is_file() and
         not (root / 'manifest.json').is_symlink() and (root / 'manifest.json').stat().st_size <= K.RAW_LIMIT,
         'missing or invalid archive manifest')
    identity(parse_json((root / 'manifest.json').read_bytes()),
             dict(schema=K.SCHEMA, mode='screen'), 'manifest')
    hashes, provenance = archive_index(root, roster)
    manifest = parse_json(indexed_bytes(root, 'manifest.json', hashes))
    need(same_json(manifest, K.manifest('screen')), 'manifest differs from frozen screen')
    need(score_file.is_file() and score_file.stat().st_size <= K.RAW_LIMIT, 'missing or oversized score')
    score_data = score_file.read_bytes()
    primary = parse_json(score_data)
    identity(primary, dict(schema=K.SCHEMA, mode='screen', integrity='pass', starts_expected=len(roster),
                           scientific_status='scored_exploratory'), 'score')
    need(set(primary['starts']) == {K.start_key(*s) for s in roster}, 'wrong score start roster')
    provenance['score_sha256'] = sha256(score_data).hexdigest()
    provenance['reader_sha256'] = sha256(Path(__file__).read_bytes()).hexdigest()
    rows = {}
    check = ScoreCheck()
    for species, seed in roster:
        key = K.start_key(species, seed)
        score = primary['starts'][key]
        identity(score, dict(species=species, seed=seed), 'score ' + key)
        start = indexed_bytes(root, f'starts/{key}.npz', hashes)
        initial_sha, tags = start_weights(start, seed, key)
        records, measured = {}, {}
        for arm, first in K.paths():
            ident = K.record_id(species, seed, arm, first)
            path = arm, first
            rec = parse_json(indexed_bytes(root, f'records/{ident}.json', hashes))
            records[path] = rec
            measured[path] = read_record(rec, ident, initial_sha, tags, hashes[f'frames/{ident}.npz'],
                                         (species, seed, arm, first))
            dark = records['dark', None]
            need(np.allclose(rec['tag_mass'], dark['tag_mass'], atol=0., rtol=K.TOLERANCE['tag_mass']) and
                 same_sample(rec['timeseries'][0], dark['timeseries'][0]), key + ': mismatched start pair')
        rows[key] = describe_start(records, measured, score, check, key)
        rows[key]['initial_class_band_mass'] = tags.tolist()
    summary = summarize(rows)
    attrition = summary['attrition']
    # Primary JSON preserves roster order for this list; report identity, not its ordering.
    need(sorted(primary['untestable_dark_starts']) == sorted(attrition['untestable_dark_starts']),
         'score dark attrition list disagrees')
    identity(primary, dict(dark_healthy_starts=attrition['dark_healthy_starts']), 'score')
    identity(primary['decisions']['countersteer'], dict(of=len(roster),
             passed=summary['switch']['all']['counts']['published_countersteer']), 'score countersteer tally')
    return dict(schema='retreat-descriptive-check-v1', mode='screen', source=provenance,
                crosscheck=dict(compared_numeric_score_values=check.count,
                                max_abs_score_difference=check.max_abs_difference),
                summary=summary, starts=rows)


def text_summary(result):
    s = result['summary']
    a = s['attrition']
    lines = ['Mirrored-light screen: descriptive check, not a new verdict',
             f"Healthy dark controls: {a['dark_healthy_starts']}/{a['planned_starts']}"]
    for group, first in s['first'].items():
        n = first['n']
        lines.append(f"First half ({group}): both lamps world-frame away {first['both_first_world_away']}/{n}; "
                     f"both away relative to dark {first['both_first_vs_dark_away']}/{n}.")
    for group, sw in s['switch'].items():
        n, c = sw['n'], sw['counts']
        lines.append(f"Switch ({group}): literal reversal for both lamps "
                     f"{c['reverse_literal_reversal']['both']}/{n}; released twins "
                     f"{c['released_literal_reversal']['both']}/{n}; published countersteer "
                     f"{c['published_countersteer']}/{n} (without both reversals "
                     f"{c['published_countersteer_without_both_reversals']}/{n}).")
    lines.append('Sector check (38, 90), absolute center positions:')
    for p, label in (('whole', 'whole'), ('blind', 'unmarked')):
        c = s['sector'][p]
        extrema = ('undefined' if c['y_min'] is None else f"{c['y_min']['y']:.4f} to {c['y_max']['y']:.4f}")
        lines.append(f"  {label}: {extrema}; {c['outside_sector_samples']}/{c['samples']} outside, "
                     f"{c['low_moment_samples']} low moments ({c['undefined_samples']} undefined), "
                     f"min moment {c['minimum_moment']:.5g}.")
    lines.append('Median whole R and marked-minus-unmarked R gap (cells) on the same healthy starts:')
    lines.append('  Each triplet is t=400 / 1000 / 2000.')
    for arm, groups in s['R'].items():
        g = groups['common_healthy']
        def triplet(field):
            vals = [g['by_t'][str(t)][field]['median'] for t in CHECKPOINTS]
            return ' / '.join('n/a' if v is None else f'{v:+.4f}' for v in vals)

        lines.append(f"  {arm} ({g['n']}/{g['of_planned']}): {triplet('whole')}; "
                     f"gap {triplet('marked_minus_unmarked_R')}")
    lines.extend([f"Checked {result['crosscheck']['compared_numeric_score_values']} numeric score values.",
                  f"Archive payload SHA-256: {result['source']['payload_sha256']}",
                  'Per-start motion, health, sector, and class gaps: readout.json.'])
    return '\n'.join(lines) + '\n'


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--input', type=Path, required=True)
    ap.add_argument('--score', type=Path, required=True)
    ap.add_argument('--out', type=Path, required=True)
    args = ap.parse_args(argv)
    try:
        root, dst = args.input.resolve(), args.out.resolve()
        need(dst != root and root not in dst.parents, 'output must be outside archive')
        need(not args.out.is_symlink() and not dst.exists(), 'output directory must be new')
        result = readout(args.input, args.score)
        payload = json.dumps(result, indent=2, sort_keys=True, allow_nan=False) + '\n'
        text = text_summary(result)
        dst.mkdir(parents=True, exist_ok=False)
        (dst / 'readout.json').write_text(payload, encoding='utf-8')
        (dst / 'summary.txt').write_text(text, encoding='utf-8')
    except (ValueError, KeyError, TypeError, AttributeError, IndexError, OSError,
            OverflowError, zipfile.BadZipFile) as e:
        print(f'retreat_check: {e}', file=sys.stderr)
        return 2
    print(text, end='')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
