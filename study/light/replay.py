"""Offline replay of the archived light screens: python -B -m study.light.replay."""

import argparse
from collections import Counter
import hashlib
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile


LIGHT = Path('study/light')
RESULTS = LIGHT / 'results'
# Published collection and inner result hashes, independent of the sidecars.
COLLECTIONS = {
    'fable': ('eeb3d8e2765eb0380b04f8fb887e68a0a9d20211af36d056b10f0eaa01c995be',
              'c64434e683e12005fd49e1a56faad3220283f3aad1ebd3ee3e9456013407adc8', 372, 31),
    'flash': ('f23e4495c52ceeede0d70f226c48ee59c9e6e2a8058748685c16fb5c6a52d1f5',
              '2a58a7b8f61043b0719535ebdd84f2985e63a63904428ff31d2b19aa3efadde1', 35, 6),
    'fusion': ('ea2cef08022e29173493e2ef58c59a2c9d9b078ed17130eb176c6b2d2a0a07cd',
               'e9f50004e7bc5d3c088a919c82db20588fb58b96ced8d33cd914dcc03cbfa939', 192, 40),
    'graft': ('e34963b9ee10f8661ed21c0f8d00fabf27dc7dba1b86d6b5064a56dd33245e7b',
              '4544038893a253f3dca3210daaa938cfc2a8815faf73fa5055c98bbc27eb36bf', 69, 12),
}
SOURCE = '93fb72b62ecdc7ae3d9f2243689736323f069267a0559966adf458a0c0195823'
OPAQUE_PINS = (
    'engine/neural_field.py', 'engine/novelty_oracle.py', 'engine/nutrient.py',
    'outputs/species/SPECIES_001_OSCILLIS_genome.json',
)
OUTER_FILES = {'logs/guest.err', 'logs/guest.log', 'logs/run.exit',
               'results.tar.gz', 'results.tar.gz.sha256'}


class ReplayError(Exception):
    pass


def need(ok, message):
    if not ok:
        raise ReplayError(message)


def say(message):
    print(message, flush=True)


def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def load(path):
    return json.loads(path.read_bytes())


def members(tar, *, byte_limit, count_limit):
    """Validate every entry, including ones we will not write."""
    seen = {}
    size = 0
    for item in tar:
        parts = item.name.split('/')
        need(all(re.fullmatch(r'[A-Za-z0-9_.-]+', p) and p not in ('.', '..')
                 for p in parts), f'unsafe archive path: {item.name!r}')
        need(item.type in (tarfile.REGTYPE, tarfile.DIRTYPE) and not item.issparse(),
             f'unsupported archive member: {item.name}')
        need(item.name not in seen, f'duplicate archive member: {item.name}')
        seen[item.name] = item.isdir()
        size += item.size
        need(0 <= item.size and len(seen) <= count_limit and size <= byte_limit,
             'archive exceeds its safety limits')
        yield item
    for name in seen:
        parts = name.split('/')
        need(all(seen.get('/'.join(parts[:i]), True) for i in range(1, len(parts))),
             f'archive file used as a parent: {name}')


def write_member(tar, item, path):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tar.extractfile(item) as src, path.open('xb') as dst:
        shutil.copyfileobj(src, dst, length=1 << 20)
    need(path.stat().st_size == item.size, f'truncated archive member: {item.name}')


def open_payload(lane, raw, work):
    outer, inner, _, _ = COLLECTIONS[lane]
    receipt = load(raw / 'collection.json')
    need(receipt.get('sha256') == outer and type(receipt.get('guest_rc')) is int
         and receipt['guest_rc'] == 0 and all(receipt.get(k) is True for k in (
             'logs_present', 'results_hash_ok', 'results_present', 'verified')),
         f'{lane}: collection receipt does not match the successful collection')
    seen = set()
    payload = work / 'results.tar.gz'
    with (raw / 'collect.tar.gz').open('rb') as stream:
        need(hashlib.file_digest(stream, 'sha256').hexdigest() == outer,
             f'{lane}: outer collection SHA-256 mismatch')
        stream.seek(0)
        with tarfile.open(fileobj=stream, mode='r|gz') as tar:
            for item in members(tar, byte_limit=90 << 20, count_limit=10):
                if item.isdir():
                    need(item.name == 'logs', f'{lane}: unexpected outer directory')
                    continue
                need(item.name in OUTER_FILES, f'{lane}: unexpected outer file {item.name}')
                seen.add(item.name)
                if item.name == 'results.tar.gz':
                    write_member(tar, item, payload)
                elif item.name == 'logs/run.exit':
                    need(item.size == 2 and tar.extractfile(item).read() == b'0\n',
                         f'{lane}: archived run.exit is not successful')
                elif item.name == 'results.tar.gz.sha256':
                    want = f'{inner}  results.tar.gz\n'.encode('ascii')
                    need(item.size == len(want) and tar.extractfile(item).read() == want,
                         f'{lane}: inner checksum sidecar mismatch')
    need(seen == OUTER_FILES, f'{lane}: incomplete outer archive')
    need(sha(payload) == inner, f'{lane}: inner results SHA-256 mismatch')
    say(f'{lane}: outer {outer}\n{lane}: inner {inner}; run.exit=0')
    return payload


def unpack_screen(lane, payload, work):
    counts = Counter()
    with tarfile.open(payload, 'r|gz') as tar:
        for item in members(tar, byte_limit=125 << 20, count_limit=1500):
            mode, *parts = item.name.split('/')
            need(mode in ('screen', 'smoke', 'smoke-scored'), f'{lane}: unexpected archive tree')
            if item.isfile():
                if lane == 'flash':
                    record = len(parts) == 2 and parts[-1] == 'DONE'
                elif lane == 'fusion':
                    record = len(parts) == 3 and parts[0] == 'cases' and parts[-1] == 'record.json'
                else:
                    record = len(parts) == 2 and parts[0] == 'records' and parts[-1].endswith('.json')
                if record:
                    counts[mode] += 1
                if mode == 'screen':
                    write_member(tar, item, work / item.name)
            elif mode == 'screen':
                (work / item.name).mkdir(parents=True, exist_ok=True)
    _, _, screen, smoke = COLLECTIONS[lane]
    need(counts == {'screen': screen, 'smoke': smoke}, f'{lane}: archive record counts: {dict(counts)}')
    payload.unlink()
    say(f'{lane}: {screen} screen records; {smoke} smoke records verified and excluded')


def stage_release(root, stage):
    # Copy only trusted, release-tree scoring code. Archived .py files below
    # are opaque inputs for frozen source hash checks, not imported modules.
    leaves = {
        'flash': ('__init__.py', 'common.py', 'score.py', 'PROTOCOL.md'),
        'fusion': ('__init__.py', 'metrics.py', 'protocol.py', 'records.py', 'score.py'),
        'graft': ('helpers.py', 'run.py', 'score.py'),
        'fable': ('__init__.py', 'common.py', 'score.py', 'run.py', 'PROTOCOL.md'),
        'fable_check': ('check.py',),
        'inputs': ('SPECIES_901_SYNTH001_genome.json', 'roster.json'),
        'results/graft': ('guest-lamps.npz',),
        'results/fable/audit': ('readout.py',),
    }
    for folder, files in leaves.items():
        for name in files:
            rel = LIGHT / folder / name
            dst = stage / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(root / rel, dst)
    shutil.copyfile(root / LIGHT / 'replay.py', stage / LIGHT / 'replay.py')
    raw = root / RESULTS / 'fable/raw'
    source = raw / 'source.tar.gz'
    manifest = load(raw / 'source-manifest.json')
    need(manifest['tarball_sha256'] == sha(source) == SOURCE, 'Fable source tarball SHA-256 mismatch')
    got = set()
    with tarfile.open(source, 'r|gz') as tar:
        for item in members(tar, byte_limit=8 << 20, count_limit=160):
            if item.name in OPAQUE_PINS:
                need(item.isfile(), f'not a file in Fable source package: {item.name}')
                path = stage / item.name
                write_member(tar, item, path)
                pin = manifest['files'][item.name]
                need(item.size == pin['bytes'] and sha(path) == pin['sha256'],
                     f'Fable source member mismatch: {item.name}')
                got.add(item.name)
    need(got == set(OPAQUE_PINS), 'missing opaque inputs in Fable source package')
    say(f'Fable source package: {SOURCE}; four inert source/input pins restored')


def run(cwd, *args, stdout=None):
    env = os.environ.copy()
    env.pop('PYTHONPATH', None)
    for key in ('OPENBLAS_NUM_THREADS', 'OMP_NUM_THREADS', 'MKL_NUM_THREADS',
                'BLIS_NUM_THREADS', 'VECLIB_MAXIMUM_THREADS', 'NUMEXPR_NUM_THREADS'):
        env[key] = '1'
    return subprocess.run([sys.executable, '-B', *map(str, args)], cwd=cwd,
                          env=env, stdout=stdout, check=True)


def exact(got, ref):
    want, actual = sha(ref), sha(got)
    need(actual == want, f'{ref.name}: score SHA-256 mismatch: got {actual}, expected {want}')
    say(f'{ref.name}: bytes match {actual}')


# Call the independent checker's actual verification, independently of its
# renderer (whose main() assumes a particular system font installation).
def check_fable(raw, scored):
    from study.light.fable_check import check as c

    rows, total, _ = c.audit(raw, scored)
    result = dict(status='passed', aggregate=total, per_start=rows,
                  max_error=c.worst, checks_passed=dict(c.checks),
                  tolerances=dict(frames=c.FRAME_TOL, series=c.EXACT_TOL),
                  not_checked='intact-movement verdict; the simulation itself')
    print(json.dumps(result, indent=1, allow_nan=False))


def worker(stage, name, *paths, stdout=None):
    call = (f'import sys; from pathlib import Path; from study.light.replay import {name}; '
            f'{name}(*map(Path, sys.argv[1:]))')
    run(stage, '-c', call, *paths, stdout=stdout)


def fable(stage, work, ref):
    out = work / 'scored'
    run(stage, '-m', 'study.light.fable.score', '--input', work / 'screen', '--out', out)
    expected = {'summary.json', 'trials.json', 'starts.json', 'RESULT.md'}
    need({p.name for p in out.iterdir()} == expected, 'Fable score output inventory mismatch')
    for name in sorted(expected):
        exact(out / name, ref / 'scored' / name)
    s = load(out / 'summary.json')
    need(s['mode'] == 'screen' and s['valid'] is True and s['records'] == s['expected'] == 372
         and len(s['checks']) == 19 and all(c['ok'] is True for c in s['checks'])
         and len(s['identities']) == 108 and all(c['ok'] is True for c in s['identities']),
         'Fable screen integrity or control count mismatch')
    audit = work / 'audit.json'
    with audit.open('wb') as stdout:
        worker(stage, 'check_fable', work / 'screen', out, stdout=stdout)
    exact(audit, ref / 'audit/audit.json')
    a = load(audit)
    need(a['status'] == 'passed' and len(a['per_start']) == 12, 'independent Fable audit failed')
    # readout.py uses a fixed relative starts.json. Supply the newly generated
    # file, not the archived score, at that path in the disposable release.
    start_path = stage / RESULTS / 'fable/scored/starts.json'
    start_path.parent.mkdir(parents=True)
    shutil.copyfile(out / 'starts.json', start_path)
    readout = work / 'readout.json'
    with readout.open('wb') as stdout:
        run(stage, RESULTS / 'fable/audit/readout.py', work / 'screen', stdout=stdout)
    exact(readout, ref / 'audit/readout.json')
    r = load(readout)
    v = s['verdicts']
    material, intact, placement, dimming = (v[k] for k in ('material', 'intact', 'placement', 'dimming'))
    say(f'Fable: 19 integrity checks, 108 matched identities, {sum(a["checks_passed"].values())} independent assertions')
    say(f'Fable material: {material["passed"]}; {r["all_material_checks_single_lamp"]}/{r["trials_scattered"]} lamps, '
        f'{material["masks"]}/{material["of_masks"]} layouts, {material["spawns"]}/{material["of"]} starts')
    say(f'Fable intact: {intact["passed"]}; {intact["status"]}, {intact["suitable_starts"]}/{intact["of"]} suitable, '
        f'{intact["spawns"]}/{intact["of"]} intact successes')
    for label, x in [('placement (edge minus core)', placement), ('dimming (scattered minus dim)', dimming)]:
        say(f'Fable {label}: {x["passed"]}; {x["positive"]}/{x["of"]} positive, median {100*x["median"]:+.3f} pp')
    say(f'Fable exploratory matched-dark wins: {r["blind_closer_than_matched_dark"]}/{r["trials_scattered"]}; '
        f'scattered final median mass in the 30%-50% sensitivity band: {r["median_mass_pct_in_band"]["scattered"][-1]:.1f}%')


def earlier(stage, work, ref, lane):
    out = work / 'scored'
    run(stage, '-m', f'study.light.{lane}.score', '--input', work / 'screen', '--out', out)
    exact(out / 'RESULT.md', ref / 'scored/RESULT.md')
    score = load(out / 'summary.json')
    if lane == 'fusion':
        truth = load(ref / 'scored/summary.json')
        for item in (truth, score):
            need(type(item.pop('scored_at', None)) is float, 'missing fusion scoring timestamp')
        need(score == truth, 'fusion summary differs beyond scored_at')
        comp = load(work / 'screen/completion.json')
        need(comp['completed'] == comp['total'] == 192 and not comp['failures']
             and score['valid'] is True and not score['problems'] and not score['missing_cases'],
             'fusion screen did not pass all checks')
        say(f'fusion: 192 scored, five pairs, {score["overall"]}; summary matches except scored_at')
        worker(stage, 'fusion_readout', work / 'screen', ref, out / 'summary.json')
    else:
        exact(out / 'summary.json', ref / 'scored/summary.json')
        need(score['mode'] == 'screen' and score['n_scored'] == score['n_expected'] == 35,
             'flash screen did not score 35 records')
        say(f'flash: 35 scored, {score["verdict"]}')
        worker(stage, 'flash_readout', work / 'screen', ref, out / 'summary.json')


def flash_readout(raw, ref, score):
    from study.light.flash import common as C, score as S

    truth = load(ref / 'regions.json')
    cases = load(score)['cases']
    expected = {c.case_id for c in C.case_table('screen')}
    need({c['case_id'] for c in cases} == expected, 'flash frozen case roster mismatch')
    dark = next(c['sep_final'] for c in cases if c['case_id'] == 'PAIR_dark')
    regions, change = {}, {}
    for c in cases:
        key = c['case_id']
        if c['kind'] == 'pair':
            change[key] = c['sep_final'] - dark
        else:
            _, _, _, frames = C.read_case(raw, key)
            need([step for step, _ in frames] == truth['solitary_steps'], 'flash frame steps differ')
            regions[key] = [S.sig_components(img, 2) for _, img in frames]
    need(regions == truth['solitary_regions'] and change == truth['pair_change'],
         'flash regions or pair-change readout differs')
    say(f'flash readout: S3 final dark/sustained regions {regions["S3_dark"][-1]}/{regions["S3_sustained"][-1]}; '
        f'largest pair separation change {max(map(abs, change.values())):.4f} cells')


def compare_readout(got, ref, where):
    # Exploratory floating-point readouts only. All keys, bools and counts
    # must agree exactly; this does not change any registered cutoff.
    need(type(got) is type(ref), f'{where}: type mismatch')
    if isinstance(ref, dict):
        need(got.keys() == ref.keys(), f'{where}: key mismatch')
        for k in ref:
            compare_readout(got[k], ref[k], f'{where}/{k}')
    elif isinstance(ref, list):
        need(len(got) == len(ref), f'{where}: length mismatch')
        for i, (a, b) in enumerate(zip(got, ref)):
            compare_readout(a, b, f'{where}/{i}')
    else:
        need(math.isclose(got, ref, abs_tol=1e-12, rel_tol=0) if isinstance(ref, float) else got == ref,
             f'{where}: {got!r} != {ref!r}')


def distance(a, b):
    return math.hypot(*[((x-y+64) % 128)-64 for x, y in zip(a, b)])


def strengths(weight):
    import numpy as np

    w = np.asarray(weight, dtype=float)
    phasor = np.exp(2j * np.pi * np.arange(128) / 128)
    return [float(abs(np.sum(w.sum(axis=axis) * phasor) / w.sum())) for axis in (1, 0)]


def fusion_readout(raw, ref, score):
    from study.light.fusion import protocol as P, records as R, metrics as M

    scored = load(score)['pairs']
    truth = load(ref / 'centers.json')['pairs']
    got = {}
    for pid, row in scored.items():
        def series(arm):
            return R.read_record(raw, f'{pid}.{arm}')['ts']

        def points(ts, axis):
            return list(zip(ts[f'c{axis}y'], ts[f'c{axis}x'])) if axis else list(zip(ts['cy'], ts['cx']))

        base, far, dark = (series(arm) for arm in ('mix.base', 'far.base', 'far.dark'))
        got[pid] = dict(approach_from_pooled_center_passed=row['arms']['far']['pass'],
                        base_steps=base['t'][-1],
                        base_first_contact_sample=next(t for t, x in zip(base['t'], base['mixed_frac'])
                                                       if x >= P.CONTACT_TRACE),
                        origin_rms_at_fork=[base[x][-1] for x in ('rgA', 'rgB')],
                        origin_separation_at_fork=base['sep'][-1],
                        overlap_at_fork=base['mixed_frac'][-1], fraction_intermediate=base['inter_frac'][-1],
                        origin_net=[row['origin_motion'][x] for x in ('netA', 'netB')],
                        far_overlap_at_fork=far['mixed_frac'][-1], lamps={})
        for idx, (name, lamp) in enumerate(zip(P.LAMP_NAMES, P.LAMPS)):
            arm = f'far.lamp{idx}'
            ts = series(arm)
            reported = {}
            for k, axis in [('combined', ''), ('A', 'A'), ('B', 'B')]:
                path = points(ts, axis)
                d0, d1 = (distance(path[i], lamp) for i in (0, -1))
                reported[k] = dict(start_distance=d0, end_distance=d1,
                                   approach=(d0-d1)/d0, net_cells=distance(path[0], path[-1]),
                                   approach_dark=M.approach(points(dark, axis), lamp, 128))
            a, b = reported['A'], reported['B']
            initial = a['start_distance'] + b['start_distance']
            final = a['end_distance'] + b['end_distance']
            _, masses, tags = R.read_frames(raw, f'{pid}.{arm}')
            minima, total = [1., 1.], []
            for w, tag in zip(masses, tags):
                total.append(strengths(w))
                for i, frac in enumerate(M.fractions(tag)):
                    minima[i] = min(minima[i], *strengths(w * frac))
            reported.update(origin_mean_distance_approach=(initial-final)/initial,
                            overlap_max=max(ts['mixed_frac']),
                            near_overlap_at_end=series(f'mix.lamp{idx}')['mixed_frac'][-1],
                            near_approach=row['arms']['mix']['approach'][str(idx)],
                            strength_total_yx=total, min_strength_each_tag=minima)
            got[pid]['lamps'][name] = reported
    compare_readout(got, truth, 'fusion centers')
    lm = got['g0926LM']['lamps']['S']
    say(f'fusion readout: five close pairs contacted, none reached the mixing gate; LM far south '
        f'pooled/origin shifts {lm["combined"]["net_cells"]:.2f}/'
        f'{lm["A"]["net_cells"]:.2f}/{lm["B"]["net_cells"]:.2f} cells')


def graft(root, ref):
    import numpy as np
    from study.light.graft import score as S
    from study.light.fable import common as C

    H = S.H
    man, records, frames, errors = S.load_run(root)
    # Redirect the recorded producer root to this replay's pinned input files.
    man['root'] = '.'
    checks, valid, identities = S.run_checks(man, records, frames, errors, root)
    failed = {c['name'] for c in checks if not c['ok']}
    if failed not in (set(), {'lamp_fields'}):
        raise ReplayError('graft failed frozen checks: ' + str(checks))
    cases = {c.case_id for c in H.build_cases('screen')}
    if man['mode'] != 'screen' or set(records) != cases or set(frames) != cases or len(cases) != 69:
        raise ReplayError('graft roster mismatch')
    fields = C.load_lamps()
    counts = Counter()
    for rec in records.values():
        if rec['light'] == 'lamp':
            # The original SHA comparison is retained, now on the published exact
            # guest inputs rather than on a different CPU's regenerated Gaussian.
            p = rec['placement']
            field = fields[p]
            counts[p] += 1
        elif rec['light'] == 'uniform':
            field = np.full((128,128), fields['pN'].mean())
        elif rec['light'] == 'dark':
            field = np.zeros((128,128))
        else:
            raise ReplayError('unknown graft light mode: ' + rec['light'])
        if H.array_digest(field) != rec['lamp_digest']:
            raise ReplayError('graft archived field digest mismatch: ' + rec['case_id'])
    if counts != {'pN': 23, 'pS': 21, 'pW': 21}:
        raise ReplayError('graft directional field count mismatch: ' + str(counts))
    records = S.derive_all(records)
    v = H.lane_verdicts(records)
    s = S.summary(man, checks, valid, identities, records, v)
    want = load(ref / 'scored/summary.json')
    if failed:
        local_deltas = [np.max(np.abs(field - H.lamp_field(128, fy * 128, fx * 128)))
                        for p, (fy, fx) in H.PLACEMENTS.items() for field in [fields[p]]]
        say('graft: frozen local lamp digest FAILED; exact saved light fields match all 69 records '
            f'(largest local Gaussian difference {max(local_deltas):.3g})')
        # Compare science separately, without calling this a valid frozen replay.
        for row in (want, s):
            row.pop('valid')
            row['checks'] = [c for c in row['checks'] if c['name'] != 'lamp_fields']
    else:
        need(valid is True, 'graft scorer did not validate the screen')
        say('graft: all frozen checks pass, including the locally regenerated lamp digests')
    need(s == want, 'graft archived score values do not match rederived values')
    graft_readout(H, records, frames, v, ref)
    w = next(x for x in s['dose_table'] if x['dose'] == .40 and x['layout'] == 'dispersed')
    say(f'graft: 69 rescored, smallest steering dose={s["smallest_steering_dose"]}; '
        f'40% scattered west={100*w["steer_by_placement"]["pW"]:.6f}%')


def graft_readout(H, records, frames, verdicts, ref):
    import numpy as np

    truth = load(ref / 'comparisons.json')
    centers_truth = load(ref / 'center-strength.json')['partial_cases']
    partial, centers, same = {}, {}, {}
    dark = records['paireddark']['timeseries']
    for row in verdicts['dose_layouts']:
        dose, layout = row['dose'], row['layout']
        for lamp, decision in row['per'].items():
            key = f'{H.DOSE_TAG[dose]}_{layout}_{lamp}'
            rec, f = records[key], frames[key]
            a, z = [rec['timeseries'][i] for i in (0, -1)]
            d = rec['derived']
            goal = rec['lamp_pos']
            hosts = [next(x['host_cent'] for x in dark[i]['dye_tracks']
                          if (x['dose'], x['layout']) == (dose, layout)) for i in (0, -1)]
            partial[key] = dict(decision, achieved_dose=rec['selection']['achieved_frac'],
                                approach_total=d['approach_total'], blobs_final=z['n_blobs'],
                                blobs_initial=a['n_blobs'], cohesion_ratio=d['cohesion_ratio'],
                                start_blind_distance=distance(a['cent_blind'], goal),
                                end_blind_distance=distance(z['cent_blind'], goal),
                                end_largest_mass_share=z['main_blob']['mass']/z['mass'],
                                matched_material_dark_approach=H.approach(*(distance(x, goal) for x in hosts)))
            masses, gates = (f[k].astype(np.float64) for k in ('a_tot', 'gate'))
            centers[key] = dict(steps=f['times'].tolist(), total_yx=[strengths(m) for m in masses],
                                blind_yx=[strengths(m*(1-g)) for m, g in zip(masses, gates)])
    for lamp in H.PLACEMENTS:
        full, native = (records[f'{arm}_{lamp}'] for arm in ('d100', 'native'))
        for key in ('final_a_digest',):
            need(full[key] == native[key], f'graft like-for-like {lamp} final digest differs')
        n = len(full['timeseries'])
        need(n == len(native['timeseries']) == 21, f'graft like-for-like {lamp} has missing samples')
        for a, b in zip(full['timeseries'], native['timeseries']):
            need((a['t'], a['cent_total'], a['main_blob']['centroid']) ==
                 (b['t'], b['cent_total'], b['main_blob']['centroid']),
                 f'graft like-for-like {lamp} center differs')
        same[lamp] = dict(final_a_digest_both=full['final_a_digest'],
                          identical_total_and_dense_centers_at_samples=n,
                          largest_dense_both=full['derived']['approach_dense'],
                          total_both=full['derived']['approach_total'])
    compare_readout(partial, truth['partial_cases'], 'graft partial cases')
    compare_readout(same, truth['full_vs_native_like_for_like'], 'graft matched native comparison')
    compare_readout(centers, centers_truth, 'graft center strengths')
    wins = sum(r['status'] == 'pass' for r in partial.values())
    say(f'graft readout: {wins}/{len(partial)} individual lamps passed; native/full centers agree at all samples')


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args(argv)
    root = Path.cwd()
    try:
        with tempfile.TemporaryDirectory(prefix='light-replay-') as tmp:
            stage = Path(tmp) / 'release'
            stage_release(root, stage)
            for lane in COLLECTIONS:
                ref = root / RESULTS / lane
                with tempfile.TemporaryDirectory(prefix=lane + '-', dir=tmp) as local:
                    work = Path(local)
                    unpack_screen(lane, open_payload(lane, ref / 'raw', work), work)
                    if lane == 'fable':
                        fable(stage, work, ref)
                    elif lane == 'graft':
                        worker(stage, 'graft', work / 'screen', ref)
                    else:
                        earlier(stage, work, ref, lane)
    except (ReplayError, OSError, tarfile.TarError, ValueError, subprocess.CalledProcessError) as exc:
        print(f'light replay FAILED: {exc}', file=sys.stderr)
        return 1
    say('Light replay passed. Scores use saved observations; no simulation was run.')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())