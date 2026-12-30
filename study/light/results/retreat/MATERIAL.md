# Does the difference in travel also show up in the saved positions?

**Yes, descriptively.** The median signed position contrast at step 1,000 was +0.750 cells with a fixed sensing minority and effectively zero (−0.000315) under uniform dimming. The contrast was positive for the minority setup in 10/12 starts. The minority setup beat its dim twin on this measure in 10/12 starts. The travel gap also did so in 10/12, but the two sets of starts differ: the minority setup beat its dim twin on both measures at step 1,000 in the same 9/12 starts, and in only 2/3 when we require all five relevant paths (darkness and both lamps in both treatments) to stay healthy. The two treatments have matched nominal average sensitivity: full strength for a fixed 40% of the mass, or 40% strength for everyone. This is a post-hoc check of [the original result](FINDINGS.md), not a new verdict.

Travel integrates mean displacement before each transport step. A class center instead locates a density distribution on the periodic grid. The center is sensitive to shape and is not the path of a particular particle. To recover the marked center, subtract the **mass-weighted complex vectors** of the whole and unmarked classes before taking phase. Subtract the starting marked-minus-unmarked separation within each path. Half the difference of these changes between opposite lamps is the signed position contrast. It uses no `travel` values or display pixels. The two time points for these two treatments had a minimum class moment magnitude of 0.318 and maximum absolute gap of 4.367 cells, far from half the 128-cell grid. That check does not establish health throughout a trajectory.

For each row below, the first number is the full-run health indicator for darkness and both lamps in both treatments. The next four numbers are marked response, unmarked response, their difference, and the position contrast, all in cells. Those four columns repeat for the uniformly dim treatment. Positive differences favor the marked class in the away direction. Values are rounded for display only. The two summary blocks cover all starts and then the matched healthy subset.

```text
SPECIES_008_TENDRIL__3103 0 -0.484668 -0.527170 +0.042502 +0.433991 -0.069344 -0.129107 +0.059763 +0.078921
SPECIES_008_TENDRIL__3104 0 +0.156329 -0.153257 +0.309587 +0.415452 -0.314389 -0.310891 -0.003498 -0.024491
SPECIES_008_TENDRIL__3105 0 +1.298658 +0.614060 +0.684598 +0.667801 -0.065498 -0.134329 +0.068831 +0.078998
SPECIES_008_TENDRIL__3106 0 +0.311560 -0.293086 +0.604646 +0.831879 +0.446952 +0.506262 -0.059310 -0.082230
SPECIES_016_NODULUS__3103 0 +0.176714 -0.213314 +0.390028 +1.055070 -0.047537 -0.073482 +0.025945 +0.026374
SPECIES_016_NODULUS__3104 0 +0.876626 +0.315372 +0.561254 +1.316593 +0.196851 +0.256432 -0.059581 -0.040687
SPECIES_016_NODULUS__3105 1 +0.787833 -0.331150 +1.118983 +2.236540 +0.532137 +0.606714 -0.074577 -0.117162
SPECIES_016_NODULUS__3106 0 +0.979615 -0.012353 +0.991968 +2.329819 -0.003725 +0.058780 -0.062505 -0.172710
SPECIES_029_BIFIDA__3103 0 +0.465424 -0.003174 +0.468598 +1.030747 +0.216316 +0.210681 +0.005635 -0.004061
SPECIES_029_BIFIDA__3104 1 +0.249038 -0.021898 +0.270937 +0.187770 +0.367248 +0.336101 +0.031148 +0.023476
SPECIES_029_BIFIDA__3105 1 +0.060095 +0.082574 -0.022479 -0.411439 +0.065536 +0.054884 +0.010653 +0.018855
SPECIES_029_BIFIDA__3106 0 +0.211362 +0.057865 +0.153497 -0.170993 +0.160238 +0.164810 -0.004572 +0.003431
starts 12
marked positive and other negative 7 opposite order 0
marked positive and other negative 0 opposite order 1
travel minority positive 11 median +0.429313
travel dim positive 6 median +0.001068
travel paired difference positive 10 median +0.413523
centers minority positive 10 median +0.749840
centers dim positive 6 median -0.000315
centers paired difference positive 10 median +0.751456
both travel and centers paired difference positive 9
starts 3
marked positive and other negative 2 opposite order 0
marked positive and other negative 0 opposite order 0
travel minority positive 2 median +0.270937
travel dim positive 2 median +0.010653
travel paired difference positive 2 median +0.239789
centers minority positive 2 median +0.187770
centers dim positive 2 median +0.018855
centers paired difference positive 2 median +0.164294
both travel and centers paired difference positive 2
minimum class moment 0.31768 max absolute center gap 4.366547
```

## Recount from the included measurements

Run this Python block from the root of a clone after the [offline score and readout](FINDINGS.md) match. It only reads records and the derived travel contrasts. Strict signs use the unrounded values.

```python
from pathlib import Path
import cmath, json, math, statistics as stats
root = Path('study/light/results/retreat/full')
starts = json.loads((root / 'diagnostic/readout.json').read_bytes())['starts']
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

def centers(key, arm):
    shifts = []
    for lamp in ('pN', 'pS'):
        f = root / 'screen/records' / f'{key}__{arm}__{lamp}.json'
        samples = json.loads(f.read_bytes())['timeseries']
        y = {x['t']: gap(x) for x in samples if x['t'] in (0, 1000)}
        shifts.append(y[1000] - y[0])
    return (shifts[0] - shifts[1]) / 2

rows = []
for key, s in sorted(starts.items()):
    ok = all(s['matched_healthy'][a] for a in ('immutable', 'dim'))
    row = [key, ok]
    for arm in ('immutable', 'dim'):
        r = s['R'][arm]['1000']
        row.extend([r['marked'], r['unmarked'], r['marked_minus_unmarked_R'], centers(key, arm)])
    rows.append(row)
    print(key, int(ok), *(f'{x:+.6f}' for x in row[2:]))
for sample in (rows, [r for r in rows if r[1]]):
    print('starts', len(sample))
    for i in (2, 6):
        print('marked positive and other negative', sum(r[i] > 0 > r[i+1] for r in sample),
              'opposite order', sum(r[i] < 0 < r[i+1] for r in sample))
    for j in (4, 5):
        a, b = zip(*[(r[j], r[j+4]) for r in sample])
        diff = [u - v for u,v in zip(a,b)]
        for name, vec in [('minority', a), ('dim', b), ('paired difference', diff)]:
            print(('travel' if j == 4 else 'centers'), name, 'positive', sum(x > 0 for x in vec),
                  'median', f'{stats.median(vec):+.6f}')
    print('both travel and centers paired difference positive',
          sum(r[4] > r[8] and r[5] > r[9] for r in sample))
print('minimum class moment', round(min_mag, 6), 'max absolute center gap', round(max_gap, 6))
```
