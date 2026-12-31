"""Post-hoc descriptive check of a verified archive. No simulation or rescoring of eligibility.

Run at the extracted root after matching the frozen score. The signed class-center
gap uses the same circular-moment identity as the earlier mirrored-light report.
"""
from pathlib import Path
import cmath, json, math, statistics as stats
root = Path('study/light/results/memory/full')
score = json.loads((root/'scored/score.json').read_bytes())
keys = score['tests']['memory']['matched_healthy_starts']
assert keys == [k for k, v in score['starts'].items() if v.get('memory', {}).get('complete')]
min_mag, max_gap = 1.0, 0.0
def gap(x):
    global min_mag, max_gap
    a, b = map(math.fsum, x['channel_mass'])
    w, u = complex(*x['whole'][0]), complex(*x['blind'][0])
    v = ((a + b) * w - b * u) / a
    min_mag = min(min_mag, abs(v), abs(u))
    dy = cmath.phase(v / u) * 128 / math.tau
    max_gap = max(max_gap, abs(dy))
    return dy


def record(key, arm, lamp):
    return json.loads((root/'screen/records'/f'{key}__{arm}__{lamp}.json').read_bytes())

def series(key, arm, lamp):
    r = record(key, arm, lamp)
    w = sum(r['tag_mass'], [])
    return [math.fsum(a*b for a,b in zip(w, sum(x['travel'], [])))/math.fsum(w)
            for x in r['timeseries']]

print('seed    gap400   dim400    gap500   dim500    readN     readS     dimN      dimS      centerN   centerS')
rows, discrepancies, peaks = [], [], []
first, dark, residual, persisted = 400, range(400,501,20), [], []
for key in keys:
    m = score['starts'][key]['memory']
    d, read, center, remixed = {}, {}, [], 0.
    for lamp, sign in [('pN', 1), ('pS', -1)]:
        center.append(sign*m['directions'][lamp]['min']['J_center'])
        for kind in ['min', 'dim']:
            y = {x['t']:gap(x) for x in record(key,'write_'+kind,lamp)['timeseries']}
            if kind == 'min':
                kept, mixed = [gap(record(key, f'read_min_{l}_dark',lamp)['timeseries'][0])
                               for l in ('keep','mix')]
                assert abs(kept-y[500]) < 1e-10
                remixed += sign*(mixed-y[0])/2
            for t in dark:
                d[t,kind] = d.get((t,kind),0.) + sign*(y[t]-y[0])/2
            a,b,c,e = [series(key, f'read_{kind}_{layout}_{light}',lamp)
                       for layout in ('keep','mix') for light in ('flash','dark')]
            assert all(len(q)==11 for q in (a,b,c,e))
            v = [sign*((f-g)-(h-i)) for f,g,h,i in zip(a,b,c,e)]
            read[kind,lamp] = v[-1]
            discrepancies.append(abs(v[-1]-sign*m['directions'][lamp][kind]['J']))
            if kind=='min':
                peaks.append(max(v[1:]))
                print(key, lamp, 'positive samples', sum(x>0 for x in v[1:]), 'of 10')
    r = [d[t,k] for t in (400,500) for k in ('min','dim')] + [read[k,l] for k in ('min','dim') for l in ('pN','pS')] + center
    held = all(d[t,'min']*d[first,'min']>0 and abs(d[t,'min'])>abs(d[t,'dim']) for t in dark)
    persisted.append(held)
    residual.append(remixed)
    print('through dark:',held,'remixed gap at fork',f'{remixed:+.6f}')
    rows.append(r)
    print(key, *(f'{x:+.6f}' for x in r))
print('medians', *(f'{stats.median(x):+.6f}' for x in zip(*rows)))
print('same sign and larger magnitude than dim at all six dark-boundary samples:',sum(persisted))
print('positive and negative gap at fork:',sum(r[2]>0 for r in rows), sum(r[2]<0 for r in rows))
print('at fork: smallest |gap|, largest |dim|, largest |remixed|',
      *(f'{x:.6f}' for x in (min(abs(r[2]) for r in rows), max(abs(r[3]) for r in rows), max(map(abs,residual)))))
print('best weaker side',round(max(min(r[4:6]) for r in rows),6),'largest sampled', round(max(peaks),6))
print('moment min',round(min_mag,6),'max absolute gap',round(max_gap,6))
print('endpoints checked',len(discrepancies),'all below 1e-12 error',max(discrepancies)<1e-12)
assert max(discrepancies) < 1e-12

# Cross-check at the fork using actual float64 mass, not the display grid.
import numpy as np
from study.light.fable import common as F

phase = np.exp(1j * np.arange(128) * math.tau / 128)
for key, row in zip(keys, rows):
    contrasts = []
    for kind in ('min','dim'):
        sides = []
        for lamp in ('pN','pS'):
            with np.load(root/'screen/frames'/f'{key}__write_{kind}__{lamp}.npz', allow_pickle=False) as archive:
                x = archive['final'].sum(axis=1)
            total = x.sum(axis=0)
            y, j = max(F.components(total > F.BODY_REL_THR * total.max()), key=lambda pair: len(pair[0]))
            assert len(y) >= F.BODY_MIN_AREA
            mask = np.zeros_like(total)
            mask[y,j] = 1
            gaps = []
            for field in (x, x * mask):
                moment = (field.sum(axis=-1)*phase).sum(axis=-1) / field.sum(axis=(-2,-1))
                assert min(abs(moment)) >= F.MIN_MOMENT
                gaps.append(np.angle(moment[0]/moment[1])*128/math.tau)
            sides.append(np.array(gaps))
        contrasts.append((sides[0]-sides[1])/2)  # same initial split within either lamp pair
    assert max(abs(c[0]-v) for c,v in zip(contrasts, row[2:4])) < 1e-10
    print(key,'largest component, minority and dim',*(f'{c[1]:+.6f}' for c in contrasts))