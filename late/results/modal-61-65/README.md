# OSCILLIS: can a late food reading, held constant, support dominance?

Two lineages, A and B, compete for food on a 128 by 128 grid. Both sense food through a 32-channel reading: the map-wide mean of each food feature after the sensor's filters. In an [earlier study](../../../fixed/results/modal-61-65/README.md), A dominated all five test worlds when that reading updated every step, but only two when the reading taken at step zero was held constant. This study asks whether a different constant would do better.

We reran the same five starting worlds three ways for 300,000 steps each, at gain 10. Only the supplied reading changed.

* **live**: the current reading, recomputed at every step.
* **fixed**: the reading at step zero, held constant for the whole run.
* **late**: each world's reading of the final food field from the earlier live run (`live_end`). This is a measurement made after that run ended, not the last input used to reach that state. We saved it in [inputs.json](../../inputs.json) before the new runs and supplied it unchanged for all 300,000 steps. It comes from a known previous outcome, not a forecast.

Food, movement and all controller weights kept working as normal in all 15 runs. These are five matched starts, not a population sample. Each condition ran once per world, so each world has one trajectory per condition. The results are matched observations, not a measured stable effect, and they cannot show what caused a difference in any one world. Repeating identical starts moved the fixed closing mean in world 63 by 40.63 pp, and the exact cause of the historical differences is unknown.

## The earlier trajectories did not repeat

All five starting files matched the [pinned hashes](../../starts.json) and were byte-identical to the earlier study's starts. Even so, **none of the ten live and fixed trajectories repeated exactly**. Every A-share curve differed at step 1,000, the earliest saved observation after the start. All ten final state digests differed. The winners stayed the same in all ten comparisons: B won the fixed condition in world 62, and A won the other nine. Live dominance (at least 90% A) matched in 5 of 5 worlds. Fixed dominance changed in 3 of 5.

| World | Live, old / new | New minus old (pp) | Largest curve gap (pp) | Fixed, old / new | New minus old (pp) | Largest curve gap (pp) |
|---|---|---:|---:|---|---:|---:|
| 61 | 96.46% / 99.62% | +3.16 | 8.83 | 99.31% / 69.86% | -29.45 | 33.72 |
| 62 | 99.93% / 99.96% | +0.03 | 33.68 | 35.03% / 33.72% | -1.32 | 5.03 |
| 63 | 99.67% / 95.62% | -4.05 | 6.48 | 99.76% / 59.12% | -40.63 | 42.10 |
| 64 | 99.57% / 96.52% | -3.05 | 10.78 | 83.56% / 96.15% | +12.59 | 29.45 |
| 65 | 98.28% / 97.53% | -0.74 | 8.92 | 81.12% / 66.86% | -14.26 | 14.96 |

Values are A's closing mean share (defined below); pp means percentage points. Fixed lost dominance in 61 and 63 and gained it in 64. World 64 stands out. Its recorded 32-value initial reading was bit-for-bit identical in both studies, as was its start state, yet its fixed closing score moved from 83.56% to 96.15%. World 62 also had identical initial readings. In 61, 63 and 65 only the sixth value differed, by less than 3 × 10⁻¹⁷ in absolute terms. Those differences cannot explain world 64. The cause of the divergence is unknown.

We therefore compare only the 15 runs made together in this study, as specified in advance. The earlier comparison of local and map-wide sensing, which regenerated starts instead of loading them, failed its archive check and remains rejected.

## Result: the late constant reached the threshold

**Frozen decision.** For each run, take A's mean share of body mass over the 30 saved samples from step 271,000 through step 300,000 (the closing mean). A wins above 50%. A dominates at 90% or more. Means use exact arithmetic on the saved values and are rounded only for display. Count dominant worlds under live (L), fixed (F) and late (T). The [protocol](../../../docs/OSCILLIS-LATE.md) fixed these outcomes in order before the run (the timing is recorded privately; see [provenance](provenance.md)): `invalid`, `baseline_missing` (L below 4), `both_constants` (T and F at least 4), `late_sufficient` (T at least 4, F below 4), `initial_only`, `live_only`.

**Verdict: `late_sufficient`.** The continuously updated reading supported dominance in five worlds, the late constant in four and the initial constant in one. The late constant beat the initial constant in all five, with a median gain of 32.26 percentage points.

Each world and condition is a single run. From the same starts, fixed-condition closing means moved by up to 40.63 points from the earlier study, and fixed dominance changed in three worlds, so individual differences and threshold outcomes may not repeat. These counts describe matched observations, not a stable effect.

| World | Live | Fixed | Late | Late minus fixed (pp) | Live minus late (pp) | First at 90%: live / fixed / late | Dominant in |
|---|---:|---:|---:|---:|---:|---|---|
| 61 | 99.62% | 69.86% | 95.05% | +25.19 | +4.57 | 166,000 / never / 125,000 | L, T |
| 62 | 99.96% | 33.72% | 79.91% | +46.20 | +20.05 | 209,000 / never / never | L |
| 63 | 95.62% | 59.12% | 98.95% | +39.83 | -3.33 | 153,000 / never / 160,000 | L, T |
| 64 | 96.52% | 96.15% | 98.63% | +2.49 | -2.11 | 153,000 / 253,000 / 128,000 | L, F, T |
| 65 | 97.53% | 66.86% | 99.12% | +32.26 | -1.59 | 141,000 / never / 124,000 | L, T |
| Median | 97.53% | 66.86% | 98.63% | +32.26 (paired) | -1.59 (paired) | | |
| A wins | 5/5 | 4/5 | 5/5 | | | | |
| A dominates | 5/5 | 1/5 | 4/5 | | | | |

"First at 90%" is the earliest saved step (every 1,000 steps) at which A's share was at least 90%. Paired differences are computed within each world before taking the median.

**Overlaps.** Live and late both dominated in 61, 63, 64 and 65. All three dominated only in 64. Worlds 61, 63 and 65 are rescues (as defined by the protocol; fixed was dominant in 61 and 63 in the earlier study): live and late dominated but fixed did not. There were no regressions (live and fixed dominant without late). The late constant scored above the fixed one in every world, by 2.49 to 46.20 points.

**The exception is world 62.** The late-minus-fixed gap was largest here, yet this was the only world where late did not dominate. A lost with fixed (33.72%) and won with late (79.91%). Live reached 99.96%.

**What "sufficient" means here.** The late constant met the four-of-five threshold without updates. A's closing share was higher with late than with live in 63, 64 and 65, but live alone reached 90% in 62. These data do not establish equivalence, explain how the controller uses feedback or show that timing is irrelevant. The result covers these five starts, this genome and the protocol's settings.

## How the two constants differ

The late vector is much smaller than the initial one and points in a different direction: its length (Euclidean norm) is 16% to 27% of the initial vector's, cosine similarity 0.67 to 0.88, with one channel changing sign in worlds 61 to 64 and two in 65. The new live runs ended with readings very close in direction to the late inputs (cosine at least 0.9997, no sign changes) at 0.83 to 1.28 times their length. The [check record](check.json) gives the initial and final held readings. Only the late input was selected from prior outcomes.

**Habitat flags** (`lawns`): a sample counts if body covers at least 95% of cells or the coefficient of variation of food is at most 0.05. No run reached the flag threshold of 24 out of 30 closing samples. The highest count was 13 low-variation food samples in late world 61.

## Chart (exploratory)

![Median A share at each saved step for live, fixed and late. Late reaches 90% at step 128,000, live at 153,000; fixed never does and ends near 68%.](timeline.svg)

Each line is the median across the five worlds, taken separately at each of the 301 saved steps. It does not follow any single world and is not used in the decision. The shaded band marks the closing 30 samples that are scored. The footer repeats the paired per-world differences from the table.

In all five worlds, A's share was higher with late than with fixed at every saved step from 16,000 through 300,000. At 15,000 that was not yet true. This timing check was made after scoring. Repeated observations do not count as additional worlds.

## Does each world need its own reading?

All ten pairs of late inputs have cosine similarity above 0.999. Their directions are nearly identical, but their lengths range from 0.359 to 0.580. The contrast with the initial reading changes both size and direction, so it cannot tell us which matters.

The next test should use the same preselected constant in every world and compare it with each world's own late constant and live updates. Use the same execution layout and duplicate identical inputs to measure variation before interpreting small differences. If the common constant reaches the same threshold in the same worlds, the per-world choice was unnecessary for those finishes. This test has not been run.

## Records

* [Protocol](../../../docs/OSCILLIS-LATE.md), [metric definitions](../../METRICS.md), [pinned starts](../../starts.json), [late inputs](../../inputs.json).
* Per-world records (start, three final states, measurements every 1,000 steps, metadata): [records/](records/). Run checks, probes and the 32-channel readings: [check.json](check.json).
* Scores: [audit.json](audit.json) from [audit.py](../../audit.py); independent [recount](verification/recount.json) from [recount.py](../../recount.py).
* Historical comparison, vector diagnostics and chart: [comparison.json](verification/comparison.json) and [timeline.svg](timeline.svg) from [compare.py](../../compare.py), which reads only saved files.
* Earlier study: [fixed archive](../../../fixed/results/modal-61-65/README.md). Return validation: [return.json](verification/return.json). What was verified and what must be trusted: [provenance](provenance.md).

## Recheck the result

Run from the repository root with Bash, `sha256sum`, `cmp`, Python 3 and NumPy (checked on Linux with Python 3.13.5 and NumPy 2.5.2). This needs the `late` and `fixed` folders, not the simulator, a GPU or the feeding archive.

```bash
(
set -euo pipefail
D=late/results/modal-61-65
O=fixed/results/modal-61-65
T=$(mktemp -d)
readonly T
trap 'rm -f -- "$T/audit.json" "$T/recount.json" "$T/comparison.json" "$T/timeline.svg"; rmdir -- "$T"' EXIT
unset PYTHONOPTIMIZE
(cd "$D" && sha256sum --quiet -c SHA256SUMS)
(cd "$O" && sha256sum --quiet -c SHA256SUMS)
printf '%s\n' '8e86539c6fe74df8dd8a49025c767601af8a5e3af1d6b6041e8b0bd832e0a85b  late/inputs.json' | sha256sum --quiet -c -
python3 -B - "$D" "$O" <<'PY'
import itertools, json, math, struct, sys
from pathlib import Path
import numpy as np

new_dir, old_dir = map(Path, sys.argv[1:])
v = json.loads(Path('late/inputs.json').read_bytes())
new, old = [json.loads((d/'check.json').read_bytes())['signals'] for d in (new_dir, old_dir)]
def pack(x):
    return struct.pack('>32d', *x)

assert set(v) == set(new) == set(old) == set(map(str, range(61, 66)))
same = set()
ahead = []
for k in sorted(v):
    assert pack(v[k]) == pack(old[k]['live_end']) == pack(new[k]['late_start']) == pack(new[k]['late_end'])
    assert pack(new[k]['initial']) == pack(new[k]['fixed_end'])
    a, b = new[k]['initial'], old[k]['initial']
    if pack(a) == pack(b):
        same.add(k)
    else:
        assert [i for i in range(32) if a[i] != b[i]] == [5] and abs(a[5]-b[5]) < 3e-17
    with np.load(new_dir/'records'/k/'series.npz', allow_pickle=False) as rec:
        live, fixed, late = rec['share']
        ahead.append(late > fixed)
        steps = rec['t']
assert same == {'62', '64'}
assert np.array_equal(steps[np.all(ahead, axis=0)], np.arange(16000, 300001, 1000))
norms = [math.hypot(*x) for x in v.values()]
assert [round(f(norms), 3) for f in (min, max)] == [0.359, 0.580]
for x, y in itertools.combinations(v.values(), 2):
    assert math.fsum(a*b for a,b in zip(x,y)) / (math.hypot(*x)*math.hypot(*y)) > 0.999
PY
for i in 61 62 63 64 65; do
  cmp "$D/records/$i/initial.npz" "$O/records/$i/initial.npz"
done
python3 -B -m late.audit "$D/records" > "$T/audit.json"
python3 -B -m late.recount "$D/records" > "$T/recount.json"
python3 -B -m late.compare "$D/records" "$O/records" --svg "$T/timeline.svg" > "$T/comparison.json"
cmp "$T/audit.json" "$D/audit.json"
cmp "$T/recount.json" "$D/verification/recount.json"
cmp "$T/comparison.json" "$D/verification/comparison.json"
cmp "$T/timeline.svg" "$D/timeline.svg"
python3 -B - "$T/audit.json" "$T/comparison.json" <<'PY'
import json, sys
a = json.load(open(sys.argv[1]))
h = json.load(open(sys.argv[2]))['summary']['historical']
print(a['verdict'], a['live_count'], a['fixed_count'], a['late_count'],
      a['paired'], a['rescues'], a['regressions'], a['lawns'],
      h['live']['final_match'] + h['fixed']['final_match'], h['fixed']['dominance_equal'])
PY
)
```

Expected output: `late_sufficient 5 1 4 4 3 0 0 0 2`. In order, these are the verdict, dominant counts for live, fixed and late, live and late together, rescues, regressions, flagged worlds, matching final states against the earlier study (0 of 10), and fixed worlds whose dominance status repeated (2 of 5). This rechecks the saved data, both scores, the historical comparison and the chart. It does not rerun the simulation.
