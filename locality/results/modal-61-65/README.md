# OSCILLIS local readings: return rejected at the archived start check

**Descriptive, within this batch only: A dominated with local food readings and with their map-wide average, and lost without a signal, in all five starts. The map average closed higher; local readings reached 90% sooner.**

**Rejection.** The frozen return verifier required each regenerated start to equal the start stored in the earlier [density archive](../../../density/results/modal-61-65/README.md). It failed at seed 61 and stopped there, so it ran no later checks. [verification/return.json](verification/return.json) is a summary written after the run, not output of the frozen gate; it records `accepted: false` and `return_status: invalid`. A separate offline diagnostic, which does not admit the batch, enumerated every mismatch and completed the remaining checks. All five starts differ from the archive. The largest absolute difference in any entry of the body and genome arrays (`A` and `G`) is 2.220446049250313e-16; the food arrays (`F`) are identical. The starts were regenerated from their seeds rather than loaded from the archive, and the cause of the differences is not known. No validated replication is claimed. Verifier and protocol source hashes and the failure record are in [provenance.md](provenance.md).

**Within the batch, the three runs from each start began from bit-identical states** (one start digest per record), so comparisons inside a start are matched.

![Three median lines of A's share. Local readings and map average both rise toward the top; no signal falls toward the bottom.](timeline.svg)

*Median share of body mass belonging to A across the five starts at each saved checkpoint (every 1,000 steps). The curves are checkpoint medians, not the closing means used for scoring.*

## The question

Under the original feeding rule in the earlier study, B won all five starts when neither lineage could sense food, and A won all five when both could. Does A need food readings that vary across the map, or is the map-wide average of the same readings enough?

## Design

Each start (seeds 61 to 65) ran three ways for 300,000 steps. In all three, real food was present and fed both lineages under the original rule (threshold 0.3). Only the food input to both lineages differed:

* **No signal** (gain 0): no food input.
* **Local readings** (gain 10): the usual food features at each cell.
* **Map average** (gain 10): each food feature channel averaged over that world's map at each step, after feature extraction, then given to every cell.

Held fixed: species, genome, W1f seed 610146212, repulsion 3, `per_channel` transport, 128 by 128 periodic grid, no mutation, diffusion 0.1, loss 0.0005 and uptake 0.05. Founders were built by the same construction source as in the earlier study, but the code was not identical overall (a sensor option was added for the map-average arm) and the runtime was not fully pinned. The rules were set before any observation, in [protocol.md](protocol.md). The unit is a matched start: five known seed numbers, not 15 independent worlds and not a sample of a population.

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

The median row uses paired differences, not differences of medians. A lost all five starts with no signal, dominated all five with local readings and all five with the map average, and closed higher with the map average in all five.

## Decision order and outcome

The protocol's design says of the shared start: "Check its digest against the earlier archived start as well." It requires the check; it does not itself state that a mismatch invalidates the return. The frozen verifier enforced exact digest equality as a condition of acceptance. The execution amendment designates only the comparison of control trajectories and endpoints as a reproducibility diagnostic, so it does not reclassify the start check. No tolerance was added after the fact.

1. Missing or invalid data: `invalid`. **The return stops here**, on the failed start check.
2. Fewer than four eligible starts (no signal below 50% and local readings at least 90%): `baseline_missing`.
3. At least four eligible starts with dominance retained under the map average: `mean_sufficient`.
4. At least four eligible starts where A lost under the map average: `local_variation_matters`.
5. Otherwise `mixed`.

Applied to the batch alone, steps 2 to 5 give `mean_sufficient`: all five starts are eligible, all five retained dominance under the map average, none lost. The two standalone scorers ([audit](audit.json) and [recount](verification/recount.json)) read only the new batch, report no record errors and print this. It is descriptive and does not override step 1.

## Habitat flags

A run is flagged if at least 24 of its closing 30 samples have body density of at least 0.05 in at least 95% of cells, or food variation (standard deviation divided by mean, CV) of at most 5%. Here the flags are secondary diagnostics, not a veto. One run was flagged: no signal in world 61, where food CV was at most 5% in all 30 closing samples (mean 4.15%) and body cover reached 95% in none of them. No local-readings or map-average run was flagged. In each pair, closing food CV was higher with the map average than with local readings: closing mean CVs ranged from 18.4% to 28.4% with the map average and 11.4% to 13.5% with local readings. Closing mean body cover ranged from 35.7% to 41.0% and 33.0% to 40.5%, respectively.

## Over time (exploratory)

Checked after scoring, at the 1,000-step sampling resolution. In every start, A reached a sampled share of at least 90% earlier with local readings. Earliest such checkpoints, in steps:

| Start | Local readings | Map average | Local minus average |
|---|---:|---:|---:|
| 61 | 79,000 | 129,000 | -50,000 |
| 62 | 71,000 | 159,000 | -88,000 |
| 63 | 147,000 | 171,000 | -24,000 |
| 64 | 69,000 | 173,000 | -104,000 |
| 65 | 117,000 | 177,000 | -60,000 |
| Median | 79,000 | 171,000 | -60,000 |

All ten stayed at or above 90% at every later sample. A never reached 90% with no signal. At step 0, A held just over 50% in starts 61, 63 and 64 in all three arms, because the arms share the initial composition; that is not an effect of any signal. From step 1,000 on, A led at every sample under the map average in all five starts. With local readings A trailed at step 4,000 in all five and held a lasting lead only from steps 12,000 to 25,000 onward.

## Comparing the controls with the earlier archive

Both batches ran on an A100 SXM4 40 GB with JAX 0.11.1 in float64 (see [provenance.md](provenance.md)). The starts and some code differed. The complete runtime environments may also have differed. We cannot isolate the cause of the trajectory divergence. None of the ten control endpoints matched the earlier state hashes. The share series already differed at step 1,000 in all ten comparisons. The largest gap at any checkpoint was 13.67 percentage points (local readings, seed 65, step 95,000). The fresh no-signal runs closed 1.88 to 5.05 points higher for A than the earlier sensing-off runs. Local readings closed within 2.07 points of the earlier sensing-on runs. Winners matched in all ten pairs. The earlier flags on worlds 61 and 64 without sensing appeared only in world 61 here.

## What this does and does not show

In this batch, A dominated all five starts when every cell received the same map-wide readings. That does not show a simple food-present switch is enough: the map-average input could change every step and could still carry information about how patchy the food was. The timing and habitat comparisons are exploratory. Five matched starts cannot establish a population effect, and with the return rejected these results do not replicate the earlier study.

## Proposed next experiment (not run)

Start from the archived worlds, loaded from saved files and verified byte for byte against their recorded digests, not regenerated. From each, run three arms under the original rule: the live map average used here; a fixed vector, each channel's map average computed once from that world's starting state and held for all 300,000 steps; and no signal. Before any inference, compare the rerun no-signal control against the archived trajectory and endpoint for the same start, and report deviations separately. If A dominates with both signals and loses without one, that fixed vector sufficed on those starts. If only the live average works, this one fixed value was not enough; that does not rule out other fixed values.

## Recheck the comparison from the repository root

This package contains the records and diagnostics; the scoring programs and timeline code are in `locality/`. It does not rerun the simulation. The [device and probe record](check.json) shows one A100-SXM4-40GB, JAX 0.11.1 and float64. The measured app ran for 709 seconds, plus 15 seconds for the earlier empty provision. The maximum relative drift of total body plus food mass was below 1.4e-14. `SHA256SUMS` covers every file in this directory, including this README, except itself.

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
  python -B "$d/verification/crosscheck.py" "$d/records" "$old/records" > "$out/crosscheck.json"
  cmp "$out/crosscheck.json" "$d/verification/crosscheck.json"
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

A successful replay reproduces the rejection. Each scorer reads only the new batch. The [timeline comparison](verification/timeline.json) also checks the previous archive and reports mismatches as data. The [crosscheck](verification/crosscheck.json) recomputes the timing, field and control comparisons from the saved arrays. The final step checks that the post-run [return summary](verification/return.json) agrees with the timeline comparison; it does not show that the frozen gate produced that file. The offline commands do not verify cloud accounting, hardware or the original execution environment.
