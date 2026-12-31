"""Offline figures for the light-memory screen. Reads only; decides nothing new.

    python -m study.light.visuals.memory.render --input SCREEN --score SCORED/score.json --out NEW_DIR

The archive passes the strict `memory.validate.verify`, the frozen `memory.score.score` is rerun,
and SCORED/score.json must equal it byte for byte. Every verdict and count drawn here comes from
that result. Pictures use the saved float64 read states, never the display frames.
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import sys
import zipfile
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from study.light.memory import score as S

LAMPS = S.LAMPS
CORE = [(s, d) for s in (S.N, S.B) for d in range(3107, 3111)]
EXAMPLE_SEED = 3107
BRANCHES = ('keep_flash', 'keep_dark', 'mix_flash', 'mix_dark')
SHORT = {S.N: 'Nodulus', S.B: 'Bifida'}
AWAY = dict(pN='south', pS='north')
INK, MUTED, RED, GREEN, GREY, WHITE = (20, 20, 20), (95, 95, 95), (176, 0, 32), (0, 110, 60), (200, 200, 200), (255, 255, 255)
BLUE, ORANGE = (30, 80, 170), (200, 110, 0)
NA = 'unavailable'


# ------------------------------------------------------------------ facts from the score

def failed(entry, arm, first, through=None):
    """(first failure time, reasons) if that history failed (up to `through`), else None."""
    p = entry['paths'][f'{arm}__{first or "off"}']
    t = p['first_failure_t']
    if t is None or (through is not None and t > through):
        return None
    return t, p['reasons']


def history(entry, kind, first):
    """Why one write history cannot be shown, as a list of plain flags (empty if it can)."""
    flags = []
    if bad := failed(entry, 'dark', None, 700):
        flags.append(f'dark control failed at t={bad[0]} ({", ".join(bad[1])})')
    if bad := failed(entry, 'write_' + kind, first):
        flags.append(f'write_{kind} {first} failed at t={bad[0]} ({", ".join(bad[1])})')
    twin = entry['memory']['dark_equivalence'][f'write_{kind}__{first}']
    if not twin['ok']:
        flags.append(f'write_{kind} {first} dark twins differ (density {twin["density_max_abs"]:.2g}, '
                     f'travel {twin["travel_max_abs"]:.2g})')
    for b in BRANCHES:
        if bad := failed(entry, f'read_{kind}_{b}', first):
            flags.append(f'read_{kind}_{b} {first} failed at read t={bad[0]}')
    return flags


def parent_flags(flags):
    return [f for f in flags if not f.startswith('read_')]


def outcome_rows(score):
    """One row per core start and old lamp. None means unavailable, never zero."""
    rows = []
    for species, seed in CORE:
        key = f'{species}__{seed}'
        entry = score['starts'][key]
        m = entry['memory']
        word = []
        if not m['healthy']:
            word.append('UNHEALTHY')
        if not m['twins_ok']:
            word.append('INVALID TWINS')
        result = 'PASS' if m['passed'] else 'MISS' if m['complete'] else ', '.join(word)
        for f in LAMPS:
            s = S.SIGN[f]
            flags = {k: history(entry, k, f) for k in S.TREAT}
            lo, hi = ({} if parent_flags(flags[k]) else m['directions'][f][k] for k in S.TREAT)

            def times(v):
                return None if v is None else s * v

            j, dim = lo.get('J'), hi.get('J')
            rows.append(dict(
                key=key, species=species, seed=seed, lamp=f, result=result,
                flags=flags['min'] + flags['dim'],
                raw_J_min=j, adj_J_min=times(j), abs_J_dim=None if dim is None else abs(dim), adj_J_dim=times(dim),
                adj_J_center=times(lo.get('J_center')), adj_E_keep=times(lo.get('E_keep')),
                abs_E_mix=None if lo.get('E_mix') is None else abs(lo['E_mix']),
                met=m['prediction'][f] if m['complete'] else None,
                erasure=m['erasure'][f] if m['complete'] else None))
    return rows


def secondary_lines(score):
    t = score['tests']
    r, s = t['recoil'], t['sorting']
    lines = [
        f"Recoil (all Nodulus): joint pass {r['passed']} of {r['of']} (need {r['required']}); healthy "
        f"{r['healthy']} of {r['of']}; blind control alone {r['blind_control_passed']} of {r['of']}. {r['status']}",
        f"Sorting: eligible {s['eligible']} of {s['of']} (need {s['required_eligible']}); healthy {s['healthy']}; "
        f"pass {s['passed']} of {s['of']} (need {s['required']}); dim mimic paths {s['dim_mimic_paths_eligible']} "
        f"eligible, {s['dim_mimic_paths_full']} all. {s['status']}",
        f"Sorting, stronger in-place exchange: {s['in_place_passed']} of {s['of']}. {s['in_place_status']}",
    ]
    for name, label in (('delay_N', 'Delay N'), ('delay_B', 'Delay B')):
        d = t[name]
        lines.append(f"{label}: pass {d['passed']} of {d['of']} (need {d['required']}); healthy {d['healthy']} of "
                     f"{d['of']}; dim mimics {d['dim_mimics']}. {d['status']}")
    return lines


def branch(score, key, name, first, kind='min'):
    """Signed read travel (south positive) and health text of one example panel."""
    entry = score['starts'][key]
    arm = f'read_{kind}_{name}'
    path = entry['paths'][f'{arm}__{first}']
    bad = failed(entry, arm, first)
    health = f'broke at read t={bad[0]}' if bad else 'healthy to t=200'
    travel = None
    if not bad and not parent_flags(history(entry, kind, first)):
        travel = path['series'][-1]['whole']
    return dict(travel=travel, health=health, broken=bad is not None)


# ------------------------------------------------------------------ pixels

def font(size):
    return ImageFont.load_default(size=size)


class Canvas:
    def __init__(self, width, height, banner):
        self.im = Image.new('RGB', (width, height), WHITE)
        self.d = ImageDraw.Draw(self.im)
        if banner:
            self.d.rectangle((0, 0, width, 34), fill=(255, 225, 90))
            self.text(20, 5, banner, 22, RED)

    def text(self, x, y, s, size=18, fill=INK, width=None):
        f = font(size)
        while width and size > 10 and self.d.textlength(s, font=f) > width:
            size -= 1
            f = font(size)
        self.d.text((x, y), s, font=f, fill=fill)

    def png(self):
        out = io.BytesIO()
        self.im.save(out, 'PNG')
        return out.getvalue()


def num(v, sign=True):
    if v is None:
        return NA
    v = 0. if round(v, 3) == 0 else v  # no "-0.000"
    return f'{v:+.3f}' if sign else f'{v:.3f}'


def yes(v):
    return 'not judged' if v is None else 'met' if v else 'not met'


def outcome_figure(score, banner):
    rows = outcome_rows(score)
    flags = []
    for r in rows:
        for f in r['flags']:
            line = f"{SHORT[r['species']]} {r['seed']}: {f}"
            if line not in flags:
                flags.append(line)
    m = score['tests']['memory']
    top, rh = 250, 44
    foot = top + rh * len(rows) + 16
    c = Canvas(1900, foot + 330 + 24 * max(1, len(flags)), banner)
    c.text(24, 46, 'Can a uniform flash read the old lamp from hidden placement? All 8 core starts', 32)
    c.text(24, 92, 'E = travel(flash) minus travel(dark) at read t=200. J = E(keep) minus E(remix): same visible body, '
           'placement kept or remixed. Units: grid cells.', 19)
    c.text(24, 118, 'y increases south; positive raw travel is south. s = +1 for old lamp pN (away = south), '
           's = -1 for pS (away = north). Positive s·value = away from the old lamp.', 19)
    c.text(24, 144, 'Met needs, for minority write: s·J >= 0.05, s·J > |J dim-write|, s·J of body centre > 0. '
           'A start needs both lamps. Erasure is a separate test: s·E keep >= 0.05 and |E remix| < 0.05.', 19)
    shown = [abs(v) for r in rows for v in (r['adj_J_min'], r['abs_J_dim']) if v is not None]
    span = 1.15 * max([.1, *shown])
    x0, x1 = 300, 880

    def px(v):
        return (x0 + x1) / 2 + v / span * (x1 - x0) / 2

    heads = [(24, 'start'), (200, 'old lamp'), (900, 'raw J min'), (1020, 'J dim (s·)'), (1140, 's·J centre'),
             (1260, 'prediction'), (1390, 's·E keep'), (1500, '|E remix|'), (1610, 'erasure'), (1710, 'start result')]
    for x, h in heads:
        c.text(x, top - 30, h, 18, MUTED)
    c.text(x0, top - 76, 'dot: s·J minority write (filled = met; hollow = not met or not judged)', 18, BLUE)
    c.text(x0, top - 54, 'orange bar: ±|J dim write|    dashed: +0.05', 18, ORANGE)
    for v, label in ((-span, f'{-span:.2f}'), (0, '0'), (span, f'+{span:.2f}')):
        c.text(px(v) - (0 if v < 0 else 14 if v == 0 else 48), top - 28, label, 16, MUTED)
    for i, r in enumerate(rows):
        y = top + i * rh
        if i % 2 == 0:
            c.d.line((24, y - 2, 1876, y - 2), fill=INK if i == 8 * 1 else GREY, width=3 if i == 8 else 1)
            c.text(24, y + 10, f"{SHORT[r['species']]} {r['seed']}", 19)
            colour = GREEN if r['result'] == 'PASS' else RED
            for k, word in enumerate(r['result'].split(', ')):
                c.text(1710, y + 10 + 28 * k, word, 19, colour, width=180)
        c.text(200, y + 10, f"{r['lamp']}", 19)
        c.d.line((px(0), y, px(0), y + rh), fill=MUTED)
        for k in range(4, rh - 2, 10):
            c.d.line((px(.05), y + k, px(.05), y + k + 5), fill=ORANGE)
        mid = y + rh // 2
        if r['abs_J_dim'] is not None:
            c.d.rectangle((px(-r['abs_J_dim']), mid + 8, px(r['abs_J_dim']), mid + 13), fill=ORANGE)
        if r['adj_J_min'] is None:
            c.text(x0 + 20, y + 10, 'unavailable (see flags below)', 18, RED)
        else:
            x = px(r['adj_J_min'])
            c.d.line((px(0), mid, x, mid), fill=BLUE, width=3)
            c.d.ellipse((x - 8, mid - 8, x + 8, mid + 8), fill=BLUE if r['met'] else WHITE, outline=BLUE, width=3)
        for x, v, sign in ((900, r['raw_J_min'], True), (1020, r['adj_J_dim'], True), (1140, r['adj_J_center'], True),
                           (1390, r['adj_E_keep'], True), (1500, r['abs_E_mix'], False)):
            c.text(x, y + 10, num(v, sign), 18, INK if v is not None else RED, width=108)
        for x, v in ((1260, r['met']), (1610, r['erasure'])):
            c.text(x, y + 10, yes(v), 18, MUTED if v is None else GREEN if v else RED)
    y = foot
    c.d.line((24, y - 10, 1876, y - 10), fill=INK, width=2)
    c.text(24, y, f"Primary: {m['passed']} of {m['of']} starts pass (need {m['required']}). Status: {m['status']}. "
           f"Healthy {m['healthy']}, complete {m['complete']} of {m['of']}. Dark-twin mismatched writes: "
           f"{m['dark_mismatch_writes']}.", 22, width=1850)
    c.text(24, y + 32, f"Stronger 'remix erases a readable direction' (primary pass plus erasure on both lamps): "
           f"{m['erasure_passed']} of {m['of']}; six met: {'yes' if m['erasure_six_met'] else 'no'}. "
           f"Both s·J negative: {m['both_negative']} of {m['both_negative_of']} complete.", 20, width=1850)
    c.text(24, y + 72, 'Secondary tests, counts only (engineering screens, not significance tests)', 21)
    for i, line in enumerate(secondary_lines(score)):
        c.text(24, y + 104 + 26 * i, line, 18, width=1850)
    y += 104 + 26 * 5 + 20
    c.text(24, y, 'Flags (failed histories and invalid twins, even where later reads look healthy)', 21)
    for i, line in enumerate(flags or ['none among core memory histories']):
        c.text(24, y + 32 + 24 * i, line, 18, RED if flags else INK, width=1850)
    return c.png()


def totals(a):
    """(visible total, marked class) per cell from a split (2,3,128,128) state."""
    return a.sum(axis=(0, 1)), a[0].sum(axis=0)


def scales(data):
    """One maximum per quantity over every panel of both examples."""
    pairs = [totals(a) for lamps in data.values() for branches in lamps.values()
             for states in branches.values() for a in states]
    return tuple(float(max(p[i].max() for p in pairs)) for i in (0, 1))


RAMP = np.array([(0, 0, 0), (50, 20, 100), (150, 40, 110), (230, 100, 40), (250, 190, 60), (255, 255, 225)], float)


def shade(field, top):
    x = np.clip(field / top, 0, 1) * (len(RAMP) - 1)
    stops = np.arange(len(RAMP))
    return np.rint(np.stack([np.interp(x, stops, RAMP[:, k]) for k in range(3)], axis=-1)).astype(np.uint8)


def panel(c, x, y, field, top):
    c.im.paste(Image.fromarray(shade(field, top)).resize((256, 256), Image.Resampling.NEAREST), (x, y))


def example_figure(score, species, data, top, banner):
    key = f'{species}__{EXAMPLE_SEED}'
    entry = score['starts'][key]
    block = 730
    c = Canvas(1900, 250 + 2 * block + 40, banner)
    c.text(24, 46, f'{SHORT[species]} seed {EXAMPLE_SEED} (fixed before data): minority write, then the same '
           'visible body with placement kept or remixed', 30, width=1850)
    c.text(24, 90, 'North up, south down. Read travel: whole body, t=0 to 200, grid cells, + south, - north. '
           'Do not judge direction from the pictures; use the numbers.', 19)
    c.text(24, 116, 'Saved float64 states. One linear scale per row type, shared by all panels of both species. '
           'Units: mass density per cell, summed over 3 channels.', 19)
    for i, (label, t) in enumerate(zip(('visible total (both classes)', 'marked class only (class 0)'), top)):
        x = 24 + i * 900
        c.text(x, 148, label, 19)
        ramp = np.tile(np.linspace(0, 1, 500), (20, 1))
        c.im.paste(Image.fromarray(shade(ramp, 1.)), (x, 176))
        for frac in (0, .5, 1):
            c.text(x + frac * 500 - (0 if frac == 0 else 30), 200, f'{frac * t:.3g}', 18)
    columns = [('keep, read t=0', 'keep_flash', 0), ('remix, read t=0', 'mix_flash', 0),
               ('keep + uniform flash', 'keep_flash', 1), ('keep + dark', 'keep_dark', 1),
               ('remix + uniform flash', 'mix_flash', 1), ('remix + dark', 'mix_dark', 1)]
    xs = [196 + i * 280 + (20 if i >= 2 else 0) for i in range(6)]
    for n, f in enumerate(LAMPS):
        y = 250 + n * block
        c.d.line((24, y - 8, 1876, y - 8), fill=INK, width=2)
        flags = history(entry, 'min', f)
        blocked = parent_flags(flags)
        c.text(24, y, f'Old lamp {f} (s = {S.SIGN[f]:+d}, away = {AWAY[f]})', 24)
        if blocked:
            c.text(520, y + 3, 'NOT COUNTED: ' + '; '.join(blocked), 20, RED, width=1350)
        states = data[f]
        keep, mix = states['keep_flash'][0], states['mix_flash'][0]
        (tk, mk), (tm, mm) = totals(keep), totals(mix)
        c.text(24, y + 34, f'At read t=0: largest visible-total difference keep vs remix {np.abs(tk - tm).max():.2g}; '
               f'marked mass sitting elsewhere {np.abs(mk - mm).sum() / 2 / mk.sum():.1%}.', 19)
        for x, (title, b, at) in zip(xs, columns):
            c.text(x, y + 68, title, 19, width=256)
            a = states[b][at]
            for row, field in enumerate(totals(a)):
                panel(c, x, y + 96 + row * 264, field, top[row])
            if at:
                info = branch(score, key, b, f)
                if info['broken']:
                    c.d.rectangle((x - 4, y + 92, x + 259, y + 619), outline=RED, width=4)
                travel = NA if info['travel'] is None else f'{info["travel"]:+.3f} cells'
                c.text(x, y + 624, f'travel {travel}', 19, INK if info['travel'] is not None else RED, width=256)
                health = info['health'] + ('; write not counted' if blocked else '')
                c.text(x, y + 648, health, 17, RED if info['broken'] or blocked else MUTED, width=256)
        c.text(24, y + 200, 'visible', 19)
        c.text(24, y + 224, 'total', 19)
        c.text(24, y + 464, 'marked', 19)
        c.text(24, y + 488, 'class', 19)
        row = next(r for r in outcome_rows(score) if r['key'] == key and r['lamp'] == f)
        c.text(24, y + 672, f"s·J = {num(row['adj_J_min'])}{'' if row['adj_J_min'] is None else ' cells'}; prediction {yes(row['met'])}; "
               f"erasure {yes(row['erasure'])}; start result {row['result']}.", 19, width=1850)
    return c.png()


def render(score, load, banner=None):
    """{file name: PNG bytes}. `load(species, seed, arm, first)` returns (initial, final)."""
    data = {s: {f: {b: load(s, EXAMPLE_SEED, 'read_min_' + b, f) for b in BRANCHES} for f in LAMPS}
            for s in (S.N, S.B)}
    top = scales(data)
    out = {'outcome.png': outcome_figure(score, banner)}
    for species in (S.N, S.B):
        name = f'example_{SHORT[species].lower()}_{EXAMPLE_SEED}.png'
        out[name] = example_figure(score, species, data[species], top, banner)
    return out


# ------------------------------------------------------------------ command

def loader(src, records):
    def load(species, seed, arm, first):
        r = records[species, seed, arm, first]
        data = (src / 'frames' / f'{species}__{seed}__{arm}__{first or "off"}.npz').read_bytes()
        S.need(hashlib.sha256(data).hexdigest() == r['frame_sha256'], 'archive array changed since verification')
        with np.load(io.BytesIO(data), allow_pickle=False) as z:
            out = z['initial'], z['final']
        for a in out:
            S.need(a.dtype == np.float64 and a.shape == (2, 3, 128, 128) and np.isfinite(a).all()
                   and (a >= 0).all() and a.max() > 0, 'bad read state')
        return out
    return load


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--input', type=Path, required=True)
    ap.add_argument('--score', type=Path, required=True)
    ap.add_argument('--out', type=Path, required=True)
    args = ap.parse_args(argv)
    try:
        src, dst = args.input.resolve(), args.out.resolve()
        S.need(dst != src and src not in dst.parents, 'output must be outside the input archive')
        S.need(not args.out.is_symlink() and not dst.exists(), 'output already exists')
        from study.light.memory.validate import verify
        mode, records = verify(src)
        S.need(mode == 'screen' and not any('synthetic_fixture' in r for r in records.values()),
               'only a genuine screen archive can be drawn')
        score = S.score(mode, records)
        want = (json.dumps(score, sort_keys=True, indent=1, allow_nan=False) + '\n').encode()
        S.need(args.score.read_bytes() == want, 'score.json does not match the frozen scorer on this archive')
        images = render(score, loader(src, records))
        dst.mkdir(parents=True)  # fails on a collision; nothing is written before this
        for name, data in images.items():
            with (dst / name).open('xb') as f:
                f.write(data)
    except (ValueError, KeyError, TypeError, AttributeError, OSError, IndexError, ImportError,
            zipfile.BadZipFile) as e:
        print(f'memory figures: rejected: {e}', file=sys.stderr)
        return 2
    print('\n'.join(str(dst / name) for name in images))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
