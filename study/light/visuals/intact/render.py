#!/usr/bin/env python3
"""Offline rendering of saved observations only. No engine imports."""
import argparse
import hashlib
import io
import json
from pathlib import Path
import tarfile
import numpy as np
import PIL
from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
BG = (12, 16, 20)
FG = (239, 234, 219)
MUTED = (167, 177, 181)
GOLD = (232, 183, 103)
LINE = (49, 58, 64)
STEPS = [0, 100, 200, 300, 400]

def sha(b):
    return hashlib.sha256(b).hexdigest()

def text(im, xy, s, size=20, color=FG):
    ImageDraw.Draw(im).text(xy, s, font=ImageFont.load_default(size=size), fill=color)

def line(im, xy, color=LINE, width=1):
    ImageDraw.Draw(im).line(xy, fill=color, width=width)

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--root', type=Path, default=ROOT)
    p.add_argument('--out', type=Path, default=HERE)
    a = p.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    archive_rel = 'study/light/results/intact/raw/collect.tar.gz'
    score_rel = 'study/light/results/intact/scored/score.json'
    archive = (a.root / archive_rel).read_bytes()
    score_bytes = (a.root / score_rel).read_bytes()
    s = json.loads(score_bytes)
    assert s['status'] == 'screen_integrity_pass'
    assert s['scientific_status'] == 'tested_no_consistent_intact_signal'
    with tarfile.open(fileobj=io.BytesIO(archive)) as outer:
        inner_bytes = outer.extractfile('results.tar.gz').read()
    inner = tarfile.open(fileobj=io.BytesIO(inner_bytes))
    sources = {}
    def read(name):
        data = inner.extractfile(name).read()
        sources[name] = sha(data)
        return data
    selected = s['selected']
    assert selected == ['SPECIES_008_TENDRIL', 'SPECIES_016_NODULUS', 'SPECIES_029_BIFIDA']
    records, grids, metrics = {}, {}, {}
    for species in selected:
        key = species + '__3101__scattered__pS'
        metrics[species] = s['contrasts'][key]['comparisons']['immutable']
        assert not metrics[species]['body_failures'] and not metrics[species]['dark_body_failures']
        for arm, lamp in [('immutable', 'pS'), ('dark', 'off')]:
            rid = species + '__3101__scattered__' + arm + '__' + lamp
            rec = json.loads(read('screen/records/' + rid + '.json'))
            assert rec['arm'] == arm and rec['lamp'] == (None if arm == 'dark' else lamp)
            b = read('screen/frames/' + rid + '.npz')
            with np.load(io.BytesIO(b), allow_pickle=False) as z:
                assert z['steps'].tolist() == STEPS
                g = z['grids'].copy()
            assert g.shape == (5, 2, 128, 128) and g.dtype == np.uint8
            # Restore BOTH fields with their own JSON peak at each observation.
            peak = np.array([next(t for t in rec['timeseries'] if t['t'] == step)['peak'] for step in STEPS])
            restored = g.astype(np.float64) / 255.0 * peak[:, :, None, None]
            records[(species, arm)] = rec
            grids[(species, arm)] = restored
        assert records[(species, 'immutable')]['initial_sha256'] == records[(species, 'dark')]['initial_sha256']
        assert np.array_equal(grids[(species, 'immutable')][0], grids[(species, 'dark')][0])
    # One fixed absolute-density scale per species across both arms and all times.
    scales = {sp: max(float(grids[(sp, arm)][:, 0].max()) for arm in ['immutable', 'dark']) for sp in selected}
    def field(sp, arm, frame, size):
        q = grids[(sp, arm)][frame, 0] / scales[sp]
        # Linear luminance, no threshold, blur, recentering or temporal interpolation.
        rgb = np.rint(np.array(BG) + q[:, :, None] * (np.array(FG) - np.array(BG))).astype(np.uint8)
        return Image.fromarray(rgb).resize((size, size), Image.Resampling.NEAREST)
    frames = []
    for fi, step in enumerate(STEPS):
        im = Image.new('RGB', (760, 1130), BG)
        text(im, (30, 22), 'FLUX LENIA / INTACT-HOST FOLLOW-UP', 16, MUTED)
        text(im, (30, 52), 'Same body. Different light.', 34)
        text(im, (30, 99), 'Three matched pairs / saved observations only', 20, MUTED)
        text(im, (30, 141), 'Permanent 40%', 25, GOLD)
        text(im, (402, 141), 'Split dark', 25)
        text(im, (30, 175), 'Sighted: pS / blind: zero', 17, MUTED)
        text(im, (402, 175), 'Both labels: zero', 17, MUTED)
        for row, sp in enumerate(selected):
            y = 216 + row * 276
            line(im, (30, y, 730, y))
            text(im, (30, y + 10), sp.split('_')[-1].title(), 23)
            text(im, (550, y + 13), 't = ' + str(step).zfill(3), 20, GOLD)
            for col, arm in enumerate(['immutable', 'dark']):
                x = 70 + col * 372
                im.paste(field(sp, arm, fi, 216), (x, y + 43))
                closure = metrics[sp]['whole']['lamp' if arm == 'immutable' else 'dark']['closure'] * 100
                text(im, (30 + col * 372, y + 251), f'Endpoint closure {closure:+.3f}%', 17, MUTED)
        text(im, (30, 1059), 'Post hoc display: seed 3101 / scattered / pS', 19)
        text(im, (30, 1087), 'Fixed 128 x 128 view. No in-between frames. Loop resets.', 17, MUTED)
        frames.append(im)
    # Fixed shared palette: no per-frame color drift or dithering.
    palette = frames[0].quantize(colors=256, method=Image.Quantize.MEDIANCUT)
    indexed = [f.quantize(palette=palette, dither=Image.Dither.NONE) for f in frames]
    indexed[0].save(a.out / 'hosts.gif', save_all=True, append_images=indexed[1:], duration=[1200]*4+[2400], loop=0, disposal=2, optimize=False)
    contrasts = s['contrasts']
    def intact(c):
        return not c['body_failures'] and not c['dark_body_failures']
    n = len(contrasts)
    kept = sum(intact(c['comparisons']['immutable']) for c in contrasts.values())
    signals = sum(c['comparisons']['immutable']['intact_signal'] for c in contrasts.values())
    best = {}
    for arm in ['immutable', 'full']:
        value, key = max((c['comparisons'][arm]['whole']['lamp']['closure'] * 100, k) for k, c in contrasts.items() if intact(c['comparisons'][arm]))
        best[arm] = {'closure_percent': value, 'contrast': key}
    assert (kept, n, signals) == (30, 36, 0)
    im = Image.new('RGB', (760, 890), BG)
    text(im, (30, 24), 'FLUX LENIA / EXPLORATORY RESULT', 16, MUTED)
    text(im, (30, 58), 'Intact is not steering.', 39)
    text(im, (30, 111), 'No consistent intact signal in the tested conditions.', 21, MUTED)
    for i, sp in enumerate(selected):
        x = 30 + 244*i
        im.paste(field(sp, 'immutable', 0, 208), (x+2, 152))
        text(im, (x, 367), sp.split('_')[-1].title(), 25)
    text(im, (30, 407), 'Cue-on whole density / seed 3101 / same fixed field of view', 17, MUTED)
    line(im, (30, 449, 730, 449))
    text(im, (30, 471), f'{kept}/{n}', 49, GOLD)
    text(im, (207, 477), 'immutable trials passed body checks', 24)
    text(im, (207, 510), 'at every sampled time; 0 met the signal rule', 19, MUTED)
    text(im, (30, 563), 'Best intact whole-body approach', 25)
    text(im, (30, 598), 'Post hoc maxima across different trials, not a matched pair', 17, MUTED)
    # Common zero to five-percent axis: honest visual distance to the criterion.
    x0, x1 = 254, 698
    for y, arm, label in [(650, 'immutable', 'Permanent 40%'), (700, 'full', 'Full light')]:
        v = best[arm]['closure_percent']
        text(im, (30, y-11), label, 22)
        line(im, (x0, y, x1, y), LINE, 3)
        line(im, (x0, y, x0 + (x1-x0)*v/5, y), GOLD if arm == 'immutable' else FG, 12)
        text(im, (x0 + (x1-x0)*v/5 + 13, y-13), f'{v:.4f}%', 22)
    line(im, (x1, 630, x1, 720), MUTED, 2)
    text(im, (254, 738), '0%', 18, MUTED)
    text(im, (630, 738), '>5% rule', 20, GOLD)
    text(im, (30, 785), 'Approach alone is insufficient: both whole and blind must pass', 18)
    text(im, (30, 812), 'closure, dark-gain and projected-travel gates while intact.', 18, MUTED)
    text(im, (30, 850), 'Discovery miss, not proof that steering is impossible.', 18, MUTED)
    im.save(a.out / 'overview.png', optimize=False)
    provenance = {
        'schema': 'intact-visuals-v1',
        'inputs': {archive_rel: sha(archive), score_rel: sha(score_bytes)},
        'nested_archive': {'member': 'results.tar.gz', 'sha256': sha(inner_bytes)},
        'members_sha256': sources,
        'selection': {'species': selected, 'seed': 3101, 'layout': 'scattered', 'lamp': 'pS', 'status': 'post hoc illustration, not preregistered or best-ranked', 'rule': 'All three admitted hosts, first registered seed, same scattered layout and pS direction. No separate per-species choice.'},
        'rendering': {'size_gif': [760,1130], 'size_overview': [760,890], 'steps': STEPS, 'duration_ms': [1200,1200,1200,1200,2400], 'field': 'whole density only', 'restoration': 'uint8 / 255 * JSON timeseries peak for each field and frame', 'scale_max_by_species': scales, 'spatial_mapping': 'full 128x128 grid, x right/y down, nearest neighbor; fixed coordinates; no cropping, centering or motion interpolation', 'color': 'linear BG to FG per species, fixed over arms and times', 'font': 'Pillow bundled default scalable font'},
        'measurements': {'source': score_rel, 'immutable_body_pass': kept, 'immutable_total': n, 'immutable_intact_signal': signals, 'best_intact_whole': best, 'displayed_comparisons': metrics},
        'software': {'numpy': np.__version__, 'pillow': PIL.__version__},
        'outputs_sha256': {name: sha((a.out/name).read_bytes()) for name in ['hosts.gif','overview.png']}
    }
    (a.out / 'provenance.json').write_text(json.dumps(provenance, indent=2, sort_keys=True) + '\n')
    print(json.dumps({'outputs': provenance['outputs_sha256'], 'body_pass': kept, 'trials': n, 'signals': signals, 'best': best}, indent=2))

if __name__ == '__main__':
    main()
