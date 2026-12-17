# OSCILLIS: local readings reached 90% sooner, map averages finished higher

**This run did not pass its return check.** The frozen return verifier required each of the five starting worlds to exactly match the starting state stored in the earlier [density archive](../../../density/results/modal-61-65/README.md). It failed at seed 61, and all five starts differ. The largest absolute difference in any entry of the body and genome arrays (`A` and `G`) was 2.220446049250313e-16. The food arrays (`F`) matched exactly. The starts were regenerated from their seeds instead of loading the archived arrays, and the cause of the low-bit differences is unknown. [verification/return.json](verification/return.json) records `accepted: false` and `return_status: invalid`. This is not a replication of the earlier study.

**Within the new batch, the three runs from each start began from bit-identical states**, so comparisons inside a start are matched. As a descriptive result only: A closed with at least 90% of body mass in all five starts with local food readings, and also in all five with the map-wide average of those readings. The average closed higher in every start. The two standalone scorers print `mean_sufficient`. That is their descriptive output, not a valid full return.

![Three median lines of A's share. Local readings and map average both rise toward the top; no signal falls toward the bottom.](timeline.svg)

*Median share of body mass belonging to A across the five starts at each saved checkpoint (every 1,000 steps). The curves are checkpoint medians, not the closing means used for scoring.*

## The question

Under the original feeding rule in the earlier study, B won all five starts when neither lineage could sense food, and A won all five when both could. Does A need food readings that vary across the map, or is the map-wide average of the same readings enough?

## What changed and what stayed fixed

Each start (seeds 61 to 65) ran three ways for 300,000 steps. In all three, real food was present and fed both lineages under the original rule (threshold 0.3). Only the food input to both lineages differed:

* **No signal** (gain 0): no food input.
* **Local readings** (gain 10): the usual food features at each cell.
* **Map average** (gain 10): each food feature channel averaged over that world's map at each step, after feature extraction, then given to every cell.

Fixed throughout: species, genome, founders, W1f seed 610146212, repulsion 3, `per_channel` transport, 128 by 128 periodic grid, no mutation, diffusion 0.1, loss 0.0005 and uptake 0.05. The rules were set before any observation, in [protocol.md](protocol.md). The unit is a matched start: five known seed numbers, not 15 independent worlds and not a sample of a population.

## Within-batch scores (descriptive)

Each value is A's mean share of body mass over the 30 samples from step 271,000 to 300,000. Above 50% A wins. Dominance means at least 90%. Differences are in percentage points, computed per start before rounding.

| Start | No signal | Local readings | Map average | Local minus average | Average minus no signal |
|---|---:|---:|---:|---:|---:|
| 61 | 7.89% | 97.74% | 99.02% | -1.28 | +91.13 |
| 62 | 12.45% | 94.05% | 99.97% | -5.92 | +87.52 |
| 63 | 2.68% | 97.15% | 99.44% | -2.30 | +96.76 |
| 64 | 11.22% | 97.73% | 97.97% | -0.23 | +86.75 |
| 65 | 30.83% | 94.12% | 97.91% | -3.78 | +67.08 |
| Median | 11.22% | 97.15% | 99.02% | -2.30 | +87.52 |
| A wins | 0/5 | 5/5 | 5/5 | | |

The median row uses paired differences, not differences of medians. A dominated in all five starts with either signal. There were no smaller A wins or ties, and A lost all five starts with no signal.

## Decision order and outcome

The protocol sets the order below. The return verifier enforced an exact start check against the archive before a score could be accepted:

1. Missing or invalid data, including unmatched starts: `invalid`. **This is where the run stops.** The scorers found no errors in the records, but the starts did not match the archive, so the full return is `invalid`.
2. Fewer than four eligible starts (no signal below 50% and local readings at least 90%): `baseline_missing`. All five were eligible.
3. At least four eligible starts with dominance retained under the map average: `mean_sufficient`. Five did.
4. At least four eligible starts where A lost under the map average: `local_variation_matters`. None did.
5. Otherwise `mixed`.

Steps 2 to 5 describe the batch only. They do not override step 1, and no tolerance was added after the fact to let the starts pass.

## Habitat flags

A run is flagged if at least 24 of its closing 30 samples have body density of at least 0.05 in at least 95% of cells, or food variation (standard deviation divided by mean, CV) of at most 5%. Here the flags are secondary diagnostics, not a veto. One start was flagged, in one arm: no signal in world 61, where food CV was at most 5% in all 30 closing samples (mean 4.15%). Body cover there never reached 95%. No local-readings or map-average run was flagged. At the close, food was patchier with the map average than with local readings in each pair. The five closing mean CVs ranged from 18.4% to 28.4% with the map average and 11.4% to 13.5% with local readings. The corresponding ranges of mean body cover were 35.7% to 41.0% and 33.0% to 40.5%.

## Over time (exploratory)

Checked after scoring, at the 1,000-step sampling resolution. In every start, A reached a sampled share of at least 90% earlier with local readings. These are the earliest such checkpoints, in steps:

| Start | Local readings | Map average | Local minus average |
|---|---:|---:|---:|
| 61 | 79,000 | 129,000 | -50,000 |
| 62 | 71,000 | 159,000 | -88,000 |
| 63 | 147,000 | 171,000 | -24,000 |
| 64 | 69,000 | 173,000 | -104,000 |
| 65 | 117,000 | 177,000 | -60,000 |
| Median | 79,000 | 171,000 | -60,000 |

All ten stayed at or above 90% at every later sample. A never reached 90% with no signal. The median head start was 60,000 steps, but A closed higher with the map average in all five pairs. Under the map average A was ahead from step 0 or 1,000 onward and never fell behind. With local readings A was behind at step 4,000 in all five and only took a lasting lead between steps 12,000 and 25,000.

## Comparing the controls with the earlier archive

None of the ten control endpoints matched the earlier state hashes. The share series already differed at step 1,000 in all ten comparisons. The largest gap at any checkpoint was 13.67 percentage points (local readings, seed 65, step 95,000). The fresh no-signal runs closed 1.88 to 5.05 points higher for A than the earlier sensing-off runs. Local readings closed within 2.07 points of the earlier sensing-on runs. Winners matched in all ten pairs. The earlier flags on worlds 61 and 64 without sensing appeared only in world 61 here.

## What this does and does not show

In these five matched comparisons A still dominated when every cell got the same readings. That weakens the idea that A had to locate food to win. It does not show that a simple food-present switch is enough. The input was a vector of averages that could change at every step and could still reflect how patchy the food was. Averaging also changes the range of signals experienced by occupied cells. The timing and habitat comparisons are exploratory, and these five starts cannot establish a population effect.

## Proposed next test (not run)

Load and hash-verify the archived starting arrays rather than regenerating them, then run three arms from each start, all with the original rule: the live map average used here; a fixed feature vector, meaning each channel's map average computed once from that world's starting state and held constant for all 300,000 steps; and no signal. If A dominates with both signals and loses without one, that constant input suffices on those starts. If only the live average works, the starting value alone is not enough. That would not rule out a different constant or an input that changes on a fixed schedule.

## Recheck the comparison from the repository root

This package contains the records, both scoring programs and the timeline code. It does not rerun the simulation. The [device and probe record](check.json) shows one A100-SXM4-40GB, JAX 0.11.1 and float64. The measured app ran for 709 seconds, plus 15 seconds for the earlier empty provision. The maximum relative drift of total body plus food mass was below 1.4e-14.

On Linux with Python 3.13, NumPy 2.5.2, `sha256sum`, `cmp` and `mktemp`, run:

```sh
(
  set -eu
  d=locality/results/modal-61-65
  old=density/results/modal-61-65
  out=$(mktemp -d)
  (cd "$d" && sha256sum --quiet -c SHA256SUMS)
  (cd "$old" && sha256sum --quiet -c SHA256SUMS)
  python -B -m locality.audit "$d/records" > "$out/audit.json"
  python -B -m locality.recount "$d/records" > "$out/recount.json"
  python -B -m locality.timeline "$d/records" "$old/records" --svg "$out/timeline.svg" > "$out/timeline.json"
  cmp "$out/audit.json" "$d/audit.json"
  cmp "$out/recount.json" "$d/verification/recount.json"
  cmp "$out/timeline.json" "$d/verification/timeline.json"
  cmp "$out/timeline.svg" "$d/timeline.svg"
  python -B - "$out/timeline.json" "$d/verification/return.json" <<'PY'
import json, sys
from pathlib import Path
timeline, status = (json.loads(Path(p).read_bytes()) for p in sys.argv[1:])
failed = [s['seed'] for s in timeline['starts'] if not s['start']['equal']]
if (failed != [61, 62, 63, 64, 65] or failed != status['mismatched_seeds']
        or status['accepted'] is not False or status['return_status'] != 'invalid'):
    raise SystemExit('archive mismatch or rejection record not reproduced')
print('Reproduced rejection: start hashes differ for', failed)
PY
)
```

A successful replay reproduces the rejection. Each scorer reads only the new batch. The [timeline comparison](verification/timeline.json) also checks the previous archive, and reports mismatches as data. The [return summary](verification/return.json) records the failed acceptance check separately from the scorers. The offline commands do not verify cloud accounting, hardware or the original execution environment.
