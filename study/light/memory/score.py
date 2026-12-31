"""Offline scoring of a `memory-v1` archive. No JAX, no simulation; PROTOCOL.md is the rule.

    python -m study.light.memory.score --input DIR --out NEW_DIR

`score(mode, records)` takes what `validate.verify` returns: records keyed by
(species, seed, arm, first). Exit 2 means an invalid archive; a miss exits 0.
"""
from __future__ import annotations

import argparse
import json
import sys
import zipfile
from pathlib import Path

import numpy as np

from study.light.intact import common as C

SCHEMA = 'memory-v1'
T, N, B = 'SPECIES_008_TENDRIL', 'SPECIES_016_NODULUS', 'SPECIES_029_BIFIDA'
LAMPS = ('pN', 'pS')
SIGN = dict(pN=1, pS=-1)  # s * y travel > 0 is away from the old lamp
TREAT = ('min', 'dim')
READS = tuple(f'read_{x}_{y}_{z}' for x in TREAT for y in ('keep', 'mix') for z in ('flash', 'dark'))
RECOIL = ('recoil_on', 'recoil_off', 'recoil_switch')
SORT = ('sort_switch', 'sort_off', 'sort_dim')
SECTOR = (38., 90.)
MAX_CENTER_STEP = 32.


def need(ok, what):
    if not ok:
        raise ValueError(what)


# ------------------------------------------------------------------ roster

def starts(mode):
    need(mode in ('screen', 'smoke'), f'unknown mode: {mode}')
    if mode == 'smoke':
        return [(s, 3197) for s in (T, N, B)]
    return [(T, d) for d in range(3107, 3111)] + [(N, d) for d in range(3107, 3115)] + \
        [(B, d) for d in range(3107, 3111)]


def roles(species, seed):
    extra = seed in range(3111, 3115)
    return dict(core=species in (N, B) and not extra, n=species == N, three=not extra)


def paths(species, seed):
    r = roles(species, seed)
    arms = []
    if r['core']:
        arms += ['write_min', 'write_dim', *READS, 'delay_min', 'delay_dim']
    if r['n']:
        arms += RECOIL
    if r['three']:
        arms += SORT
    return [('dark', None), *((a, f) for a in arms for f in LAMPS)]


def roster(mode):
    return [(s, d, a, f) for s, d in starts(mode) for a, f in paths(s, d)]


def end_time(mode, species, seed, arm):
    """Last local sample time of one record."""
    smoke = mode == 'smoke'
    if arm == 'dark':
        if species == T:
            return 140 if smoke else 1500
        return (160 if smoke else 2000) if roles(species, seed)['core'] else 800
    kind = arm.split('_')[0]
    screen, short = dict(write=(500, 60), read=(200, 40), recoil=(800, 80), sort=(1500, 140),
                         delay=(2000, 160))[kind]
    return short if smoke else screen


# ------------------------------------------------------------------ health

def centre(sample, pop):
    """y of the circular center in [0, 128), or None if the moment is too weak."""
    m = sample[pop]
    if m is None or np.linalg.norm(m[0]) < C.F.MIN_MOMENT:
        return None
    return float(np.arctan2(m[0][1], m[0][0]) * C.SIZE / (2 * np.pi) % C.SIZE)


def step(a, b):
    return (b - a + C.SIZE / 2) % C.SIZE - C.SIZE / 2


def health(rec):
    """(first failure time or None, reasons then, unwrapped whole center displacement)."""
    samples = rec['timeseries']
    lit = {t for g in rec['segments'] if g['lamp'] in LAMPS for t in (g['t'], g['t'] + 20)}
    bad, moved, total = {}, [], 0.
    previous = dict(whole=None, blind=None)
    for x in samples:
        t = x['t']
        reasons = list(C.body_failures(x, True))
        for pop in ('whole', 'blind'):
            y = centre(x, pop)
            if y is None:
                if pop + '_moment' not in reasons:
                    reasons.append(pop + '_moment')
            else:
                if previous[pop] is not None:
                    d = step(previous[pop], y)
                    if abs(d) >= MAX_CENTER_STEP:
                        reasons.append(pop + '_center_jump')
                    if pop == 'whole':
                        total += d
                if t in lit and not SECTOR[0] < y < SECTOR[1]:
                    reasons.append(pop + '_lamp_sector')
            previous[pop] = y
        moved.append(total)
        if reasons:
            bad[t] = reasons
    first = min(bad) if bad else None
    return first, bad.get(first, []), moved


class Trace:
    """One record's observations; values past its first failure are unavailable."""

    def __init__(self, rec, end, where):
        times = list(range(0, end + 1, 20))
        samples = rec['timeseries']
        need([x['t'] for x in samples] == times, f'{where}: samples do not cover 0..{end} every 20')
        need([g['t'] for g in rec['segments']] == times[:-1], f'{where}: segment roster')
        self.times, self.end = times, end
        w = np.asarray(rec['tag_mass'], dtype=np.float64)
        travel = np.asarray([x['travel'] for x in samples], dtype=np.float64)
        q = np.asarray([x['q_y'] for x in samples], dtype=np.float64)
        need(w.shape == (2, 3) and travel.shape == (len(times), 2, 3) and q.shape == (len(times), 3)
             and np.isfinite(travel).all() and np.isfinite(q).all() and np.isfinite(w).all()
             and (w.sum(axis=0) > 0).all() and (w.sum(axis=1) > 0).all(), f'{where}: travel/tags')
        self.whole = (travel * w).sum(axis=(1, 2)) / w.sum()
        self.classes = (travel * w).sum(axis=2) / w.sum(axis=1)  # marked, unmarked
        self.blind_bands = travel[:, 1]
        self.q = q - q[0]
        self.first, self.reasons, self.centre = health(rec)

    def ok(self, t):
        return self.first is None or self.first > t

    def at(self, name, t):
        """Value at local time t, or None where the body had already failed."""
        if not self.ok(t):
            return None
        need(t in self.times, f'no sample at t={t}')
        v = getattr(self, name)[self.times.index(t)]
        return float(v) if np.ndim(v) == 0 else np.asarray(v, dtype=np.float64).tolist()

    def report(self, offset):
        series = [dict(t=t, whole=self.at('whole', t), classes=self.at('classes', t),
                       q10_q50_q90_motion=self.at('q', t), whole_center=self.at('centre', t))
                  for t in self.times if self.ok(t)]
        return dict(healthy=self.first is None, through_t=self.end, first_failure_t=self.first,
                    first_failure_absolute_t=None if self.first is None else self.first + offset,
                    reasons=self.reasons, series=series)


def pm(fn, *values):
    """fn(*values), or None when any observable is missing."""
    return None if any(v is None for v in values) else fn(*values)


def sub(a, b):
    return pm(lambda x, y: (np.asarray(x) - np.asarray(y)).tolist(), a, b)


def sign(v):
    return None if v is None else int(np.sign(v))


def true(fn, *values):
    """A missing observable is a miss."""
    return bool(pm(fn, *values))


# ------------------------------------------------------------------ 1. memory

def twin_check(rec, where):
    d = rec.get('dark_equivalence')
    need(isinstance(d, dict) and {'density_max_abs', 'travel_max_abs', 'ok'} <= set(d),
         f'{where}: missing dark_equivalence')
    a, b = d['density_max_abs'], d['travel_max_abs']
    need(np.isfinite([a, b]).all() and a >= 0 and b >= 0 and isinstance(d['ok'], bool)
         and d['ok'] == (a <= 1e-8 and b <= 1e-8), f'{where}: impossible dark_equivalence')
    return dict(density_max_abs=float(a), travel_max_abs=float(b), ok=d['ok'])


def memory_start(p, twins):
    required = [('dark', None), *((a, f) for a in ('write_min', 'write_dim', *READS) for f in LAMPS)]
    healthy = p['dark', None].ok(700) and all(
        p[k].ok(500 if k[0].startswith('write') else 200) for k in required[1:])
    twins_ok = all(t['ok'] for t in twins.values())
    directions = {}
    for f in LAMPS:
        s, directions[f] = SIGN[f], {}
        for x in TREAT:
            # Reads descend from this write: once it has failed they are not measurements, even if
            # the body recovered. Raw series stay under paths with their local read health.
            parent = p['write_' + x, f].ok(500)

            def at(q, name):
                return q.at(name, 200) if parent else None

            e, flash, center, classes = {}, {}, {}, {}
            for layout in ('keep', 'mix'):
                lit, dim = (p[f'read_{x}_{layout}_{z}', f] for z in ('flash', 'dark'))
                flash[layout] = at(lit, 'whole')
                e[layout] = sub(flash[layout], at(dim, 'whole'))
                center[layout] = sub(at(lit, 'centre'), at(dim, 'centre'))
                classes[layout] = sub(at(lit, 'classes'), at(dim, 'classes'))
            j = sub(e['keep'], e['mix'])
            directions[f][x] = dict(
                parent_write_healthy=parent,
                E_keep=e['keep'], E_mix=e['mix'], J=j, J_center=sub(center['keep'], center['mix']),
                J_marked_unmarked=sub(classes['keep'], classes['mix']),
                E_keep_marked_unmarked=classes['keep'], E_mix_marked_unmarked=classes['mix'],
                flash_alone_keep=flash['keep'], flash_alone_mix=flash['mix'],
                flash_alone_contrast=sub(flash['keep'], flash['mix']),
                raw_sign=sign(j), adjusted_sign=sign(pm(lambda v: s * v, j)))
    H = {}
    for x in TREAT:
        H[x] = {k: pm(lambda n, m: ((np.asarray(n) - np.asarray(m)) / 2).tolist(),
                      directions['pN'][x][k], directions['pS'][x][k])
                for k in ('J', 'J_center', 'J_marked_unmarked', 'flash_alone_contrast')}
    predicted, erased = {}, {}
    for f in LAMPS:
        s, lo, hi = SIGN[f], directions[f]['min'], directions[f]['dim']
        valid = {x: twins[f'write_{x}__{f}']['ok'] for x in TREAT}  # invalid twins: never true
        predicted[f] = all(valid.values()) and true(lambda j, d, c: s * j >= .05 and s * j > abs(d) and s * c > 0,
                            lo['J'], hi['J'], lo['J_center'])
        erased[f] = valid['min'] and true(lambda keep, mix: s * keep >= .05 and abs(mix) < .05, lo['E_keep'], lo['E_mix'])
    passed = healthy and twins_ok and all(predicted.values())
    return dict(healthy=healthy, twins_ok=twins_ok, complete=healthy and twins_ok,
                dark_equivalence=twins, directions=directions, H=H, prediction=predicted,
                erasure=erased, passed=passed, erasure_passed=passed and all(erased.values()),
                both_negative=healthy and twins_ok
                and all(directions[f]['min']['adjusted_sign'] == -1 for f in LAMPS))


# ------------------------------------------------------------------ 2. recoil

def recoil_start(p):
    healthy = p['dark', None].ok(800) and all(p[a, f].ok(800) for a in RECOIL for f in LAMPS)
    directions, control, joint = {}, {}, {}
    for f in LAMPS:
        s, d, raw = SIGN[f], {}, {}
        for arm in RECOIL:
            q = p[arm, f]
            raw[arm] = {k: dict(pre=q.at(k, 400), post=sub(q.at(k, 800), q.at(k, 400)))
                        for k in ('whole', 'classes', 'blind_bands')}
        post = {a: raw[a]['classes']['post'] for a in RECOIL}
        bands = {a: raw[a]['blind_bands']['post'] for a in RECOIL}
        d['raw'] = raw
        d['blind_switch'] = pm(lambda v: v[1], post['recoil_switch'])
        d['marked_switch'] = pm(lambda v: v[0], post['recoil_switch'])
        for twin in ('off', 'on'):
            diff = sub(post['recoil_switch'], post['recoil_' + twin])
            d[f'marked_switch_minus_{twin}'] = pm(lambda v: v[0], diff)
            d[f'blind_switch_minus_{twin}'] = pm(lambda v: v[1], diff)
        d['blind_band_switch_minus_off'] = sub(bands['recoil_switch'], bands['recoil_off'])
        d['signs_pre_post_marked_unmarked'] = {
            a: {k: pm(lambda v: [sign(x) for x in v], raw[a]['classes'][k]) for k in ('pre', 'post')}
            for a in RECOIL}
        control[f] = true(lambda v, off, on, b: s * v > 0 and s * off >= .10 and s * on >= .10
                          and all(s * x > 0 for x in b), d['blind_switch'], d['blind_switch_minus_off'],
                          d['blind_switch_minus_on'], d['blind_band_switch_minus_off'])
        joint[f] = control[f] and true(lambda m: s * m < 0, d['marked_switch_minus_off'])
        directions[f] = d
    return dict(healthy=healthy, directions=directions, blind_control=control, joint=joint,
                blind_control_passed=healthy and all(control.values()),
                passed=healthy and all(joint.values()))


# ------------------------------------------------------------------ 3. sorting

def sort_path(p, arm, f):
    """One switched path against darkness, on the original side's sign."""
    s, q, dark = SIGN[f], p[arm, f], p['dark', None]
    at = {}
    for t in (500, 1500):
        u = pm(lambda v: (s * np.asarray(v)).tolist(), sub(q.at('classes', t), dark.at('classes', t)))
        motion = q.at('q', t)
        shift = sub(motion, dark.at('q', t))
        at[str(t)] = dict(U_marked_unmarked=u, gap=pm(lambda v: v[0] - v[1], u),
                          world_classes=q.at('classes', t), q10_q50_q90_motion=motion,
                          q10_q50_q90_minus_dark=shift)
    w, x = at['500'], at['1500']
    increment = sub(x['world_classes'], w['world_classes'])
    relative = true(lambda a, b: a[1] < 0 and b[1] > 0, w['U_marked_unmarked'], x['U_marked_unmarked'])
    recoil = relative and true(lambda v, d: s * v[1] < 0 and s * d[1] > 0, w['world_classes'], increment)
    healthy = q.ok(1500)
    return dict(healthy=healthy, at=at, increment_500_1500=increment, dark_relative_recoil=healthy and relative,
                recoil=healthy and recoil)


def in_place(sw, off):
    w, x, o = sw['at']['500'], sw['at']['1500'], off['at']['1500']
    return true(lambda u0, g0, g1, go, s0, s1: u0[0] > 0 and g0 > 0 and g1 < 0
                and go >= .8 * g0 and abs(s0[1]) < .25 * abs(g0) and abs(s1[1]) < .25 * abs(g1),
                w['U_marked_unmarked'], w['gap'], x['gap'], o['gap'],
                w['q10_q50_q90_minus_dark'], x['q10_q50_q90_minus_dark'])


def sorting_start(p):
    eligible = p['dark', None].ok(1500)
    directions = {}
    for f in LAMPS:
        d = {a: sort_path(p, a, f) for a in SORT}
        g0, go = d['sort_switch']['at']['500']['gap'], d['sort_off']['at']['1500']['gap']
        d['off_gap_retention'] = pm(lambda a, b: b / a if a else None, g0, go)
        d['gap_changed_sign'] = pm(lambda a, b: bool(a > 0 > b), g0, d['sort_switch']['at']['1500']['gap'])
        d['in_place'] = in_place(d['sort_switch'], d['sort_off'])
        directions[f] = d
    healthy = eligible and all(directions[f][a]['healthy'] for f in LAMPS for a in SORT)
    passed = healthy and all(directions[f]['sort_switch']['recoil'] for f in LAMPS)
    return dict(eligible=eligible, healthy=healthy, directions=directions, passed=passed,
                in_place_passed=passed and all(directions[f]['in_place'] for f in LAMPS),
                dim_mimic_paths=sum(directions[f]['sort_dim']['recoil'] for f in LAMPS),
                dark_relative_only_recoil=healthy and all(
                    directions[f]['sort_switch']['dark_relative_recoil'] for f in LAMPS))


# ------------------------------------------------------------------ 4. delay

def delay_treatment(p, species, x):
    dark, out = p['dark', None], {}
    for f in LAMPS:
        q = p['delay_' + x, f]
        dep = {t: sub(q.at('classes', t), dark.at('classes', t)) for t in (200, 1000, 2000)}
        crossing = []
        for k in (0, 1):
            hit = None
            for t in range(0, 1001, 20):
                v = sub(q.at('classes', t), dark.at('classes', t))
                if v is None:
                    break
                if abs(v[k]) > .05:
                    hit = t
                    break
            crossing.append(hit)
        out[f] = dict(departure_marked_unmarked={str(t): v for t, v in dep.items()},
                      first_crossing_marked_unmarked=crossing,
                      simultaneous_crossing=crossing[0] is not None and crossing[0] == crossing[1],
                      after_release=sub(dep[2000], dep[1000]))
    # A start needs dark and all four delay paths; a dim mimic needs dark and its own dim pair.
    needed = TREAT if x == 'min' else ('dim',)
    healthy = dark.ok(2000) and all(p['delay_' + y, f].ok(2000) for y in needed for f in LAMPS)
    at = {f: {t: out[f]['departure_marked_unmarked'][t] for t in ('1000', '2000')} for f in LAMPS}
    if species == N:
        ok = healthy
        for f in LAMPS:
            marked, unmarked = out[f]['first_crossing_marked_unmarked']
            ok = ok and true(lambda a, b: a < b, marked, unmarked)
            ok = ok and true(lambda a, b: abs(a[1]) >= .2 and np.sign(a[1]) * (b[1] - a[1]) >= .1
                             and abs((b[0] - b[1]) - (a[0] - a[1])) < .05, at[f]['1000'], at[f]['2000'])
        ok = ok and true(lambda a, b: a[1] * b[1] > 0, at['pN']['1000'], at['pS']['1000'])
    else:
        ok = healthy and all(true(lambda a: abs(a[0]) > .2 and abs(a[1]) < .05, at[f]['1000']) for f in LAMPS)
    return dict(healthy=healthy, directions=out, passed=bool(ok))


# ------------------------------------------------------------------ cohorts

def verdict(supported, *reasons):
    """'supported', else the first applicable (status, condition), else a missed prediction."""
    return 'supported' if supported else next((name for name, ok in reasons if ok), 'missed_prediction')


def cohorts(entries):
    def pick(test):
        return {k: e[test] for k, e in entries.items() if test in e}

    def keys(d, field):
        return [k for k, v in d.items() if v[field]]

    out = {}
    m = pick('memory')
    passed, stronger = keys(m, 'passed'), keys(m, 'erasure_passed')
    out['memory'] = dict(
        of=len(m), required=6, passed=len(passed), passed_starts=passed,
        matched_healthy_starts=keys(m, 'complete'),
        healthy=len(keys(m, 'healthy')), complete=len(keys(m, 'complete')),
        erasure_passed=len(stronger), erasure_six_met=len(stronger) >= 6,
        both_negative=len(keys(m, 'both_negative')), both_negative_of=len(keys(m, 'complete')),
        dark_mismatch_writes=sum(not t['ok'] for v in m.values() for t in v['dark_equivalence'].values()),
        dark_mismatch_starts=[k for k, v in m.items() if not v['twins_ok']],
        status=verdict(len(passed) >= 6,
                       ('insufficient_healthy_starts', len(keys(m, 'healthy')) < 6),
                       ('invalid_dark_twins', len(keys(m, 'complete')) < 6)))
    r = pick('recoil')
    passed, healthy = keys(r, 'passed'), keys(r, 'healthy')
    out['recoil'] = dict(
        of=len(r), required=6, passed=len(passed), passed_starts=passed, healthy=len(healthy),
        matched_healthy_starts=healthy, blind_control_passed=len(keys(r, 'blind_control_passed')),
        status=verdict(len(passed) >= 6, ('insufficient_healthy_starts', len(healthy) < 6)))
    s = pick('sorting')
    eligible, passed, strong = keys(s, 'eligible'), keys(s, 'passed'), keys(s, 'in_place_passed')
    mimics = sum(s[k]['dim_mimic_paths'] for k in eligible)
    healthy = keys(s, 'healthy')

    def sorting_status(n):
        if len(eligible) < 8:
            return 'insufficient_eligible_dark'
        return verdict(n >= 6 and mimics < 2, ('dim_mimicked', mimics >= 2),
                       ('insufficient_healthy_starts', len(healthy) < 6))

    out['sorting'] = dict(
        of=len(s), required=6, eligible=len(eligible), required_eligible=8, passed=len(passed),
        passed_starts=passed, healthy=len(healthy), matched_healthy_starts=healthy,
        dim_mimic_paths_full=sum(v['dim_mimic_paths'] for v in s.values()),
        dim_mimic_paths_eligible=mimics, in_place_passed=len(strong), in_place_starts=strong,
        dark_relative_only_recoil=len(keys(s, 'dark_relative_only_recoil')),
        status=sorting_status(len(passed)), in_place_status=sorting_status(len(strong)))
    d = pick('delay')
    for name, species in (('delay_N', N), ('delay_B', B)):
        group = {k: v for k, v in d.items() if k.startswith(species + '__')}
        lo = {k: v['min'] for k, v in group.items()}
        dim = {k: v['dim'] for k, v in group.items()}
        passed, healthy, mimics = keys(lo, 'passed'), keys(lo, 'healthy'), len(keys(dim, 'passed'))
        veto = species == N and mimics >= 2  # the dim veto is frozen for N only
        status = 'inconclusive' if len(healthy) < 3 else verdict(
            len(passed) >= 3 and not veto, ('dim_mimicked', veto))
        unmarked = [[v['directions'][f]['departure_marked_unmarked'][t][1] for f in LAMPS
                     for t in ('1000', '2000')] for v in lo.values() if v['healthy']]
        crossings = [v['directions'][f]['first_crossing_marked_unmarked'][1] for v in lo.values()
                     if v['healthy'] for f in LAMPS]
        out[name] = dict(
            of=len(group), required=3, passed=len(passed), passed_starts=passed, healthy=len(healthy),
            matched_healthy_starts=healthy, dim_mimics=mimics, status=status,
            simultaneous_crossings=sum(v['directions'][f]['simultaneous_crossing']
                                       for v in lo.values() for f in LAMPS),
            unmarked_below_005_at_1000_and_2000=all(abs(x) < .05 for r_ in unmarked for x in r_)
            if unmarked else None,
            unmarked_never_crossed_through_1000=all(c is None for c in crossings) if crossings else None)
    return out


def score(mode, records):
    want = roster(mode)
    need(set(records) == set(want), f'record roster: {len(set(want) - set(records))} missing, '
         f'{len(set(records) - set(want))} extra')
    out = dict(schema=SCHEMA, mode=mode, integrity='verified_by_validate', records=len(want), starts={})
    for species, seed in starts(mode):
        key, role = f'{species}__{seed}', roles(species, seed)
        twins = {}
        if role['core']:
            for x in TREAT:
                for f in LAMPS:
                    where = f'{key} write_{x} {f}'
                    twins[f'write_{x}__{f}'] = twin_check(records[species, seed, 'write_' + x, f], where)
        entry = out['starts'][key] = dict(species=species, seed=seed)
        if mode == 'smoke':
            need(all(t['ok'] for t in twins.values()), f'{key}: smoke dark-twin equivalence failed')
            entry['dark_equivalence'] = twins
            continue
        p = {(a, f): Trace(records[species, seed, a, f], end_time(mode, species, seed, a),
                           f'{key} {a} {f}') for a, f in paths(species, seed)}
        entry['paths'] = {f'{a}__{f or "off"}': q.report(500 if a.startswith('read') else 0)
                          for (a, f), q in p.items()}
        if role['core']:
            for a in READS:
                for f in LAMPS:
                    write = 'write_' + a.split('_')[1]
                    entry['paths'][f'{a}__{f}'].update(
                        health_scope='local_read', parent_write=f'{write}__{f}',
                        parent_write_healthy=p[write, f].ok(500))
            entry['memory'] = memory_start(p, twins)
            entry['delay'] = {x: delay_treatment(p, species, x) for x in TREAT}
        if role['n']:
            entry['recoil'] = recoil_start(p)
        if role['three']:
            entry['sorting'] = sorting_start(p)
    if mode == 'smoke':
        out['scientific_status'] = 'not_tested_smoke'
        return out
    out['scientific_status'] = 'scored_engineering_screen'
    out['tests'] = cohorts(out['starts'])
    return out


def summary(out):
    lines = [f"Flux Lenia light memory ({out['schema']}, {out['mode']})",
             f"Archive integrity: verified; records: {out['records']}"]
    if out['mode'] == 'smoke':
        lines.append('Smoke is an integrity rehearsal only. No scientific result.')
        return '\n'.join(lines) + '\n'
    t = out['tests']
    for name, d in t.items():
        lines.append(f"{name}: {d['passed']} of {d['of']} starts (need {d['required']}), "
                     f"healthy {d['healthy']}: {d['status']}")
    m, s = t['memory'], t['sorting']
    lines += [f"memory: erasure description {m['erasure_passed']} of {m['of']} (six met: "
              f"{m['erasure_six_met']}); both signs negative {m['both_negative']} of "
              f"{m['both_negative_of']} complete; "
              f"dark-twin mismatched writes {m['dark_mismatch_writes']}",
              f"recoil: blind control alone {t['recoil']['blind_control_passed']} of {t['recoil']['of']}",
              f"sorting: eligible {s['eligible']}, dim mimic paths {s['dim_mimic_paths_eligible']} eligible / "
              f"{s['dim_mimic_paths_full']} full, in place {s['in_place_passed']}: {s['in_place_status']}",
              f"delay: dim mimics N {t['delay_N']['dim_mimics']}, B {t['delay_B']['dim_mimics']}",
              '', 'Engineering screen only. Not significance tests, not evidence of intent, steering '
              'or propagation speed.']
    return '\n'.join(lines) + '\n'


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--input', type=Path, required=True)
    ap.add_argument('--out', type=Path, required=True)
    args = ap.parse_args(argv)
    try:
        src, dst = args.input.resolve(), args.out.resolve()
        need(dst != src and src not in dst.parents, 'score output must be outside the archive')
        need(not dst.exists() or (dst.is_dir() and not any(dst.iterdir())), 'score output must be fresh')
        from study.light.memory.validate import verify
        out = score(*verify(args.input))
        text = summary(out)
        data = json.dumps(out, sort_keys=True, indent=1, allow_nan=False) + '\n'
        dst.mkdir(parents=True, exist_ok=True)
        (dst / 'score.json').write_text(data)
        (dst / 'summary.txt').write_text(text)
    except (ValueError, KeyError, TypeError, AttributeError, OSError, IndexError, ImportError,
            zipfile.BadZipFile) as e:
        print(f'memory: rejected: {e}', file=sys.stderr)
        return 2
    print(text, end='')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
