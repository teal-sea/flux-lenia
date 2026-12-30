"""Offline figures for a scored `retreat-v1` screen. No simulation, engine or network.

    python -EsB -m study.light.visuals.retreat.render --input SCREEN --score score.json --out DIR

The displayed case is fixed in code, whatever the outcome: seed 3103, first lamp north, all
three species, `full` (release) against `reverse` (switch to the south lamp at step 1000).
The archive is verified and rescored by score.py before anything is drawn.
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import math
import sys
import zipfile
from pathlib import Path

import numpy as np
import PIL
from PIL import Image, ImageDraw, ImageFont

from study.light.retreat import score as S

SEED, FIRST = 3103, 'pN'
ARMS = ('full', 'reverse')
STEPS = tuple(range(0, 2001, 100))
SAMPLES = tuple(range(0, 2001, 20))
NAMES = {s: s.split('_')[-1].title() for s in S.SPECIES}

BG, PANEL, FIELD = (15, 19, 30), (22, 28, 42), (7, 10, 18)
INK, MUTED, GRID = (238, 232, 214), (148, 157, 176), (48, 57, 78)
LAMP, RELEASE, SWITCH, BAD = (255, 209, 102), (108, 196, 214), (242, 140, 80), (255, 92, 108)
DARK = (150, 150, 162)
COLOR = dict(full=RELEASE, reverse=SWITCH)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def need(ok, what):
    if not ok:
        raise ValueError(what)


# ------------------------------------------------------------------ inputs

def restore(grids, peaks):
    """Whole density of saved uint8 frames: grids[k, 0] * that sample's whole peak / 255."""
    return grids[:, 0].astype(np.float64) * np.asarray(peaks, dtype=np.float64)[:, None, None] / 255.


def same(a, b):
    """JSON equality with rounding slack on floats only."""
    if type(a) is float or type(b) is float:
        return type(a) in (int, float) and type(b) in (int, float) and math.isclose(a, b, rel_tol=1e-9, abs_tol=1e-9)
    if type(a) is not type(b):
        return False
    if isinstance(a, dict):
        return a.keys() == b.keys() and all(same(a[k], b[k]) for k in a)
    if isinstance(a, list):
        return len(a) == len(b) and all(map(same, a, b))
    return a == b


def reject_unreal(mode, records):
    need(mode == 'screen', f'only a real screen is rendered, not mode {mode!r}')
    need(not any('synthetic_fixture' in r for r in records), 'synthetic fixture rejected')


def case(records, grids):
    """One species' fixed display from its records and uint8 frame stacks, keyed (arm, first)."""
    out = {}
    for path in (*((arm, FIRST) for arm in ARMS), ('dark', None)):
        rec = records[path]
        samples = rec['timeseries']
        need(tuple(s['t'] for s in samples) == SAMPLES, 'unexpected sample times')
        m = S.measure(rec)
        fails = sorted(m['body'])
        item = dict(travel=np.asarray(m['whole'], dtype=np.float64), fail_t=fails[0] if fails else None,
                    fail_n=len(fails), geometry=[f'{k} {v}' for k, v in m['geometry'].items() if v != 'ok'])
        if path[0] != 'dark':
            g = grids[path]
            need(g.dtype == np.uint8 and g.shape == (len(STEPS), 2, 128, 128), 'unexpected frame stack')
            item['density'] = restore(g, [samples[t // 20]['peak'][0] for t in STEPS])
        out[path[0]] = item
    out['scale'] = float(max(out[arm]['density'].max() for arm in ARMS))
    need(out['scale'] > 0., 'empty display density')
    return out


def load(src, score_path):
    """Verify the archive, require score.json to be its score, and read the fixed case."""
    src = Path(src)
    manifest_bytes = (src / 'manifest.json').read_bytes()
    need(json.loads(manifest_bytes).get('mode') == 'screen', 'only a real screen is rendered')
    mode, data = S.verify(src)
    reject_unreal(mode, (r for recs in data.values() for r in recs.values()))
    score_bytes = Path(score_path).read_bytes()
    score = json.loads(score_bytes)
    need(score.get('mode') == 'screen' and score.get('integrity') == 'pass'
         and score.get('scientific_status') == 'scored_exploratory', 'score is not a scored screen')
    need(same(score, json.loads(json.dumps(S.score(mode, data)))), 'score.json does not match this archive')
    cases, used = {}, {}
    for species in S.SPECIES:
        grids = {}
        for arm in ARMS:
            ident = S.rid(species, SEED, arm, FIRST)
            raw = (src / 'frames' / f'{ident}.npz').read_bytes()
            need(sha(raw) == data[species, SEED][arm, FIRST]['frame_sha256'], 'frame digest changed')
            with np.load(io.BytesIO(raw), allow_pickle=False) as z:
                need(tuple(z['steps'].tolist()) == STEPS, 'unexpected frame steps')
                grids[arm, FIRST] = z['grids']
            used[f'frames/{ident}.npz'] = sha(raw)
        for ident in (S.rid(species, SEED, *p) for p in (('full', FIRST), ('reverse', FIRST), ('dark', None))):
            used[f'records/{ident}.json'] = sha((src / 'records' / f'{ident}.json').read_bytes())
        cases[species] = case(data[species, SEED], grids)
    digests = dict(manifest_sha256=sha(manifest_bytes), score_sha256=sha(score_bytes),
                   payload_sha256=json.loads((src / 'complete.json').read_bytes())['payload_sha256'],
                   members_sha256=used)
    return cases, score, digests


# ------------------------------------------------------------------ drawing

def font(size, bold=False, mono=False):
    name = 'DejaVuSans' + ('Mono' if mono else '') + ('-Bold' if bold else '')
    return ImageFont.truetype(name + '.ttf', size)


def write(d, xy, s, size=15, color=INK, bold=False, mono=False, anchor='la'):
    d.text(xy, s, font=font(size, bold, mono), fill=color, anchor=anchor)


def field(density, scale, size):
    """Linear ramp on one fixed scale; nearest neighbor, full grid, fixed coordinates."""
    q = np.clip(density / scale, 0., 1.)[:, :, None]
    rgb = np.rint(np.array(FIELD) + q * (np.array((244, 250, 255)) - np.array(FIELD))).astype(np.uint8)
    return Image.fromarray(rgb).resize((size, size), Image.Resampling.NEAREST)


def lamp_state(arm, t):
    """(north on, south on, words) for the update acting at t; t=2000 reports the last one."""
    name = S.lamp_at(arm, FIRST, min(t, 1999), 1000)
    words = {'pN': 'NORTH LAMP ON', 'pS': 'SOUTH LAMP ON', None: 'BOTH LAMPS OFF'}[name]
    return name == 'pN', name == 'pS', words


def lamp_bar(d, x, y, w, on, label):
    d.rectangle((x, y, x + w - 1, y + 13), fill=LAMP if on else PANEL, outline=LAMP if on else GRID)
    write(d, (x + w // 2, y + 7), f'{label} {"ON" if on else "off"}', 10,
          BG if on else MUTED, True, anchor='mm')


def health(item):
    if item['fail_t'] is None and not item['geometry']:
        return 'body checks passed, 101 of 101', MUTED
    parts = []
    if item['fail_t'] is not None:
        parts.append(f"BODY FAILED t={item['fail_t']} ({item['fail_n']}/101)")
    if item['geometry']:
        parts.append('CENTER INVALID')
    return ' · '.join(parts), BAD


def limits(cases):
    """One travel axis for every species and both paths, in cells."""
    v = np.concatenate([c[a]['travel'] for c in cases.values() for a in (*ARMS, 'dark')])
    lo, hi = min(float(v.min()), -1.), max(float(v.max()), 1.)
    step = next(s for s in (.5, 1, 2, 5, 10, 20, 50, 100, 200, 500, 1000, 1e4) if (hi - lo) / s <= 5)
    return math.floor(lo / step) * step, math.ceil(hi / step) * step, step


def chart(d, box, c, axis, until):
    """Raw world-frame material travel; south is down, matching the density panels."""
    x0, y0, x1, y1 = box
    lo, hi, step = axis
    px = lambda t: x0 + (x1 - x0) * t / 2000
    py = lambda v: y0 + (y1 - y0) * (v - lo) / (hi - lo)
    for k in range(round((hi - lo) / step) + 1):
        v = lo + k * step
        d.line((x0, py(v), x1, py(v)), fill=MUTED if abs(v) < 1e-9 else GRID)
        write(d, (x0 - 6, py(v)), f'{v:+g}' if abs(v) > 1e-9 else '0', 10, MUTED, mono=True, anchor='rm')
    for t in (0, 500, 1000, 1500, 2000):
        write(d, (px(t), y1 + 4), str(t), 10, MUTED, mono=True, anchor='ma')
    for y in range(int(y0), int(y1), 8):
        d.line((px(1000), y, px(1000), y + 3), fill=LAMP)
    write(d, (x0 + 4, y0 + 2), '↑ north', 10, MUTED)
    write(d, (x0 + 4, y1 - 2), '↓ south (+)', 10, MUTED, anchor='ld')
    n = until // 20 + 1
    for arm in ('dark', 'full', 'reverse'):
        pts = [(px(t), py(v)) for t, v in zip(SAMPLES[:n], c[arm]['travel'][:n])]
        if arm == 'dark':
            for i in range(0, len(pts) - 1, 2):
                d.line(pts[i:i + 2], fill=DARK, width=2)
            continue
        if len(pts) > 1:
            # the shared prefix stays visible as release color on top of the wider switch line
            d.line(pts, fill=COLOR[arm], width=3 if arm == 'full' else 2, joint='curve')
        x, y = pts[-1]
        d.ellipse((x - 4, y - 4, x + 4, y + 4), fill=COLOR[arm])
    if until <= 1000:
        shared = [(px(t), py(v)) for t, v in zip(SAMPLES[:n], c['full']['travel'][:n])]
        if len(shared) > 1:
            d.line(shared, fill=INK, width=2)
    else:
        d.line([(px(t), py(v)) for t, v in zip(SAMPLES[:51], c['full']['travel'][:51])], fill=INK, width=2)


def legend(d, x, y):
    for label, color in (('shared prefix', INK), ('release', RELEASE), ('switch', SWITCH),
                         ('dark control (dashed)', DARK)):
        d.line((x, y + 7, x + 20, y + 7), fill=color, width=3)
        write(d, (x + 26, y), label, 11, MUTED)
        x += 46 + int(d.textlength(label, font=font(11)))


def frame(cases, k, axis, banner):
    t = STEPS[k]
    im = Image.new('RGB', (1100, 1000), BG)
    d = ImageDraw.Draw(im)
    write(d, (28, 20), 'Release or countersteer?', 30, bold=True)
    write(d, (28, 60), f'Seed {SEED} · first lamp north · all three species · case fixed before scoring',
          14, MUTED)
    write(d, (1072, 18), f't = {t:04d}', 30, LAMP, True, True, 'ra')
    write(d, (1072, 60), 'saved frame, simulation updates', 12, MUTED, anchor='ra')
    if banner:
        write(d, (550, 4), banner, 13, BAD, True, anchor='ma')
    for x, arm, title in ((28, 'full', 'RELEASE: north, then dark'), (318, 'reverse', 'SWITCH: north, then south')):
        write(d, (x, 90), title, 15, COLOR[arm], True)
        write(d, (x, 111), lamp_state(arm, t)[2] + (' (last update)' if t == 2000 else ''), 12, INK, mono=True)
    write(d, (608, 90), 'Whole material y travel', 15, bold=True)
    write(d, (608, 111), 'cells since t=0 · raw, NOT minus dark · one shared axis', 12, MUTED)
    for row, species in enumerate(S.SPECIES):
        c, y = cases[species], 138 + row * 272
        d.line((28, y - 4, 1072, y - 4), fill=GRID)
        write(d, (28, y + 2), NAMES[species], 16, bold=True)
        for x, arm in ((28, 'full'), (318, 'reverse')):
            item, (north, south, _) = c[arm], lamp_state(arm, t)
            lamp_bar(d, x, y + 25, 192, north, 'N lamp')
            im.paste(field(item['density'][k], c['scale'], 192), (x, y + 41))
            lamp_bar(d, x, y + 235, 192, south, 'S lamp')
            text, color = health(item)
            write(d, (x, y + 252), text, 11, color, color == BAD)
            if item['fail_t'] is not None and t >= item['fail_t']:
                d.rectangle((x - 2, y + 39, x + 193, y + 234), outline=BAD, width=2)
        write(d, (222, y + 41), 'N', 11, MUTED)
        write(d, (222, y + 220), 'S', 11, MUTED)
        chart(d, (652, y + 25, 1060, y + 222), c, axis, t)
        text, color = health(c['dark'])
        if color == BAD:
            write(d, (652, y + 252), 'dark: ' + text, 11, BAD, True)
        else:
            write(d, (652, y + 252), f"density scale 0 to {c['scale']:.3g}, both paths", 11, MUTED)
    legend(d, 28, 954)
    write(d, (28, 976), 'Full 128×128 periodic grid, fixed coordinates, no recentering or in-between frames. '
          'Lamp bars are schematic. One illustrative seed, not a cohort result.', 12, MUTED)
    return im


def rows(score):
    """The twelve starts in protocol order, numbers taken from score.json."""
    out = []
    for species in S.SPECIES:
        for seed in S.MODES['screen']['seeds']:
            s = score['starts'][f'{species}__{seed}']
            r = [s['signed'][t]['contrast']['full']['whole']['R'] for t in ('1000', '2000')]
            a = s['after_switch_2000_minus_1000']
            extra = [a[f]['new_away_sign'] * (a[f]['reverse_change'] - a[f]['released_change']) for f in S.LAMPS]
            broken = [p.replace('__', ' ').replace(' off', '') for p, h in s['health'].items()
                      if not h[-1]['healthy_full_run']]
            out.append(dict(name=f'{NAMES[species]} {seed}', shown=seed == SEED, R=r, extra=extra,
                            broken=broken, levels=[s['levels'][lv] for lv in S.LEVELS]))
    need(len(out) == 12, 'expected twelve starts')
    return out


def overview(cases, score, axis, banner):
    im = Image.new('RGB', (1200, 1570), BG)
    d = ImageDraw.Draw(im)
    write(d, (32, 24), 'Release or countersteer?', 34, bold=True)
    write(d, (32, 70), 'Flux Lenia mirrored-lamp screen · all 12 starts · local exploratory engineering criteria, '
          'not significance tests', 15, MUTED)
    if banner:
        write(d, (600, 4), banner, 14, BAD, True, anchor='ma')
    titles = dict(bias='Directional bias', sustained='Sustained push', transfer='Minority transfer',
                  countersteer='Countersteer')
    for i, level in enumerate(S.LEVELS):
        x, v = 32 + i * 286, score['decisions'][level]
        d.rectangle((x, 104, x + 270, 196), fill=PANEL)
        write(d, (x + 14, 114), titles[level], 15, bold=True)
        write(d, (x + 14, 138), f"{v['passed']} / {v['of']}", 30, LAMP, True, True)
        status = {'cohort_support': 'cohort support', 'not_established': 'not established',
                  'not_established_insufficient_intact_controls': 'not established: too few dark controls'}
        write(d, (x + 14, 176), status[v['status']] + (' (need 10)' if len(status[v['status']]) < 20 else ''),
              11, MUTED)
    write(d, (32, 214), f'Fixed display: seed {SEED}, first lamp north. Raw world-frame whole travel in cells '
          '(positive south), not minus dark; shared axis.', 14)
    for i, species in enumerate(S.SPECIES):
        c, x = cases[species], 32 + i * 388
        write(d, (x, 244), NAMES[species], 16, bold=True)
        chart(d, (x + 40, 270, x + 362, 454), c, axis, 2000)
        for j, arm in enumerate(ARMS):
            px = x + 40 + j * 164
            write(d, (px, 478), ('release' if arm == 'full' else 'switch') + ' · t=2000', 12, COLOR[arm], True)
            im.paste(field(c[arm]['density'][-1], c['scale'], 156), (px, 498))
            bad = health(c[arm])[1] == BAD
            write(d, (px, 660), 'BODY/CENTER FAILED' if bad else 'body checks passed', 11,
                  BAD if bad else MUTED, bad)
        if health(c['dark'])[1] == BAD:
            write(d, (x + 40, 678), 'DARK CONTROL FAILED CHECKS', 11, BAD, True)
    legend(d, 32, 696)
    write(d, (32, 718), 'Density: whole, t=2000, north up; one linear scale per species across both paths.',
          12, MUTED)
    write(d, (32, 752), f"All starts · healthy dark controls {score['dark_healthy_starts']} of 12", 20, bold=True)
    write(d, (32, 782), 'R = mirrored whole travel away from lamp MINUS DARK, full arm (cells). Extra = switch minus '
          'release change, t=1000 to 2000,', 13, MUTED)
    write(d, (32, 801), 'toward the new away direction (cells; positive favors countersteer; N/S = first lamp). '
          'Failed starts stay in the denominator.', 13, MUTED)
    heads = ((32, 'start'), (250, 'R t=1000'), (355, 'R t=2000'), (470, 'extra N'), (565, 'extra S'),
             (670, 'bias'), (740, 'push'), (810, 'transfer'), (895, 'counter'), (985, 'health, nine paths'))
    for x, label in heads:
        write(d, (x, 830), label, 12, MUTED, True)
    for i, r in enumerate(rows(score)):
        y = 852 + i * 54
        d.rectangle((24, y, 1176, y + 50), fill=PANEL if i // 4 % 2 == 0 else BG)
        write(d, (32, y + 7), r['name'] + (' *' if r['shown'] else ''), 14, bold=r['shown'])
        for x, v in zip((250, 355, 470, 565), (*r['R'], *r['extra'])):
            write(d, (x, y + 7), f'{v:+.2f}', 14, mono=True)
        for x, v in zip((670, 740, 810, 895), r['levels']):
            write(d, (x, y + 7), 'pass' if v['passed'] else 'FAIL', 13, INK if v['passed'] else BAD, True)
        if r['broken']:
            write(d, (985, y + 7), f"{len(r['broken'])} FAILED", 13, BAD, True)
        else:
            write(d, (985, y + 7), 'all healthy', 13, MUTED)
        notes = [f"{n}: {v['first_failure']}" for n, v in zip(('bias', 'push', 'transfer', 'counter'), r['levels'])
                 if not v['passed']]
        note = 'first failed checks · ' + ' | '.join(notes) if notes else ''
        if r['broken']:
            note = 'broken: ' + ', '.join(r['broken']) + ('  ·  ' + note if note else '')
        size = 10
        while size > 6 and d.textlength(note, font=font(size)) > 1136:
            size -= 1
        write(d, (32, y + 32), note, size, MUTED)
    write(d, (32, 1512), '* start shown above. Twelve blocks reuse four seeds across three species; they are not '
          'independent replicates.', 13, MUTED)
    write(d, (32, 1534), 'Externally directed lamps. No claim of intent, navigation or rigid-body motion.', 13, MUTED)
    return im


def draw(cases, score, out, banner=None):
    axis = limits(cases)
    frames = [frame(cases, k, axis, banner) for k in range(len(STEPS))]
    # One palette for the whole loop so colors cannot drift between frames.
    sheet = Image.new('RGB', (1100, 3000))
    for i, k in enumerate((0, 10, 20)):
        sheet.paste(frames[k], (0, 1000 * i))
    palette = sheet.quantize(colors=256, method=Image.Quantize.MEDIANCUT)
    indexed = [f.quantize(palette=palette, dither=Image.Dither.NONE) for f in frames]
    durations = [1600 if t == 1000 else 2800 if t == 2000 else 1200 if t == 0 else 450 for t in STEPS]
    indexed[0].save(out / 'switch.gif', save_all=True, append_images=indexed[1:], duration=durations,
                    loop=0, optimize=False, disposal=1)
    overview(cases, score, axis, banner).save(out / 'overview.png', optimize=False)
    return axis, durations


def render(src, score_path, out):
    src, out = Path(src), Path(out)
    a, b = src.resolve(), out.resolve()
    need(a != b and a not in b.parents, 'output must be outside the archive')
    need(not out.exists() or (out.is_dir() and not any(out.iterdir())), 'output directory must be new')
    cases, score, digests = load(src, score_path)
    out.mkdir(parents=True, exist_ok=True)
    axis, durations = draw(cases, score, out)
    provenance = dict(
        schema='retreat-visuals-v1', inputs=digests,
        selection=dict(seed=SEED, first_lamp=FIRST, species=list(S.SPECIES), arms=list(ARMS),
                       rule='fixed in renderer code, independent of outcome'),
        rendering=dict(frame_steps=list(STEPS), duration_ms=durations, field='whole density',
                       restoration='grids[:, 0] * timeseries peak[0] / 255',
                       density_scale_max_by_species={s: c['scale'] for s, c in cases.items()},
                       travel_axis_cells=list(axis[:2]), travel='tag-mass weighted whole travel, positive south',
                       spatial='full 128x128 grid, nearest neighbor, fixed coordinates, no interpolation in time'),
        renderer_sha256=sha(Path(__file__).read_bytes()),
        software=dict(numpy=np.__version__, pillow=PIL.__version__),
        outputs_sha256={n: sha((out / n).read_bytes()) for n in ('switch.gif', 'overview.png')})
    (out / 'provenance.json').write_text(json.dumps(provenance, indent=2, sort_keys=True) + '\n')


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    for name in ('--input', '--score', '--out'):
        ap.add_argument(name, type=Path, required=True)
    args = ap.parse_args(argv)
    try:
        render(args.input, args.score, args.out)
    except (ValueError, KeyError, TypeError, AttributeError, OSError, IndexError, ImportError,
            zipfile.BadZipFile) as e:
        print(f'retreat visuals: rejected: {e}', file=sys.stderr)
        return 2
    print('wrote switch.gif, overview.png, provenance.json')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
