# OSCILLIS: does A need an updated food reading to dominate?

Two lineages, A and B, compete for food. We ran each of five known starting worlds three ways for 300,000 steps. The only thing we changed was what the two lineages could sense about food.

* **blind**: gain 0, so no food reading.
* **live**: gain 10. The input is the current map-wide mean of each food feature channel, recomputed at every step.
* **fixed**: gain 10. The input is the same vector computed once at step zero and applied unchanged at every step for the whole run.

In each world, both lineages received the same input. We averaged each of the 32 channels **after** applying the sensor's filters and nonlinear transformations. The fixed input was present at every step, not just at the start. The food itself continued to change in all 15 runs. These are five matched starts, not a population sample.

## Exact starts, different control trajectories

We loaded the original arrays directly from the [feeding archive](../../../density/results/modal-61-65/README.md). All five matched the [pinned hashes](../../starts.json), including a state check after a round trip through the GPU. An earlier comparison of local and map-wide sensing regenerated the starts instead. Its archive check failed and that result remains rejected.

**None of the five new blind runs exactly followed its archived counterpart.** The curves for A's share of body mass differed by step 1,000, the earliest saved observation after the start. None of the five final state hashes matched. B still won all five in both experiments. The table compares A's mean share over the last 30 observations; pp means percentage points.

| World | Old control closing mean | New blind closing mean | New minus old (pp) | Largest gap on the share curve (pp) | Final states identical | Winner, old / new |
|---|---:|---:|---:|---:|---|---|
| 61 | 4.55% | 1.49% | -3.06 | 4.16 | no | B / B |
| 62 | 8.18% | 9.54% | +1.36 | 5.34 | no | B / B |
| 63 | 0.80% | 2.26% | +1.46 | 4.32 | no | B / B |
| 64 | 7.65% | 7.91% | +0.26 | 2.17 | no | B / B |
| 65 | 25.78% | 32.15% | +6.37 | 7.47 | no | B / B |

Neither set of blind controls reached 90% A. The old controls in worlds 61 and 64 triggered the habitat flag at all 30 closing samples. The new blind runs had 0 and 10 such samples respectively, both below the threshold of 24. We do not know why the trajectories diverged.

The [protocol](../../../docs/OSCILLIS-FIXED.md) requires exact initial states but does not assume identical trajectories across builds. The decision uses only runs made together in this experiment. The audit field `controls_reproduced` refers to the eligibility test below, **not** to trajectory replication.

## A won four times with a fixed reading but dominated only twice

We scored A's mean body-mass share over the 30 samples from step 271,000 through 300,000. A win requires more than half. Dominance requires at least 90%. We used exact arithmetic on the saved values and rounded only for display. We computed each difference within a world before taking the median.

All five worlds qualified: A lost without a reading and dominated with live updates. In each, we asked whether the fixed reading preserved dominance, reversed the winner or left A ahead but below 90%.

| World | Blind (B) | Live (L) | Fixed (F) | L minus F (pp) | F minus B (pp) | Outcome |
|---|---:|---:|---:|---:|---:|---|
| 61 | 1.49% | 96.46% | 99.31% | -2.84 | +97.81 | retained |
| 62 | 9.54% | 99.93% | 35.03% | +64.90 | +25.49 | lost (B wins) |
| 63 | 2.26% | 99.67% | 99.76% | -0.09 | +97.50 | retained |
| 64 | 7.91% | 99.57% | 83.56% | +16.01 | +75.65 | A wins, below 90% |
| 65 | 32.15% | 98.28% | 81.12% | +17.15 | +48.97 | A wins, below 90% |
| Median | 7.91% | 99.57% | 83.56% | +16.01 (paired) | +75.65 (paired) | |
| A wins | 0/5 | 5/5 | 4/5 | | | |
| A dominates | 0/5 | 5/5 | 2/5 | | | |

**Verdict: `mixed`.** Two worlds retained dominance and one lost the A win. The other two kept the A win but fell below 90%. The `fixed_sufficient` outcome needed at least four retained worlds. The `updates_matter` outcome needed at least four lost. Neither threshold was met. This verdict covers these five starts, this genome, gain 10 and the settings in the protocol. It does not say whether updating matters in general.

## When A pulled ahead (exploratory)

![Median A share at each checkpoint. The live curve reaches 90% around step 142,000. The fixed curve stays near half for much longer and ends near 84%. The blind curve ends near 8%.](timeline.svg)

*The plot takes a separate median at each of the 301 samples. It does not follow any single world and is not a paired statistic. The decision uses the closing means in the table above, not this plot.*

Earliest saved step at or above 90% A, sampled every 1,000 steps:

| World | Blind | Live | Fixed |
|---|---|---|---|
| 61 | never | 142,000 | 239,000 |
| 62 | never | 114,000 | never |
| 63 | never | 179,000 | 243,000 |
| 64 | never | 133,000 | never |
| 65 | never | 151,000 | never |

**Live got there faster, but it did not always finish higher.** In worlds 61 and 63, fixed reached 90% later by 97,000 and 64,000 steps respectively. Yet its closing means were 2.84 and 0.09 points higher than live. World 62 went the other way: A held 55.2% with the fixed input at step 100,000, slipped to 47.5% by step 150,000 and averaged 35.03% at the close. Live averaged 99.93% there.

World 64 illustrates why the horizon matters. With the fixed reading, A had just 25.5% at step 100,000 but averaged 83.56% at the close. In world 65, its share rose from 78.9% to 83.4% between steps 271,000 and 300,000. The data stop there.

## What the reading changed

A's closing share was higher with a constant reading than with no reading in every world, by 25.49 to 97.81 points. Four winners changed without any new information about food arriving after step zero. That rules out a need for continual updates to win those four contests. It does not show that food was irrelevant: the constant reading still encoded each world's starting food level.

By the end, the live reading's size (the Euclidean norm of its 32 channel means) was only about 16% to 27% of its initial value. Some channels also changed sign. The [endpoint records](check.json) show that the fixed input still matched its initial vector in each world. Freezing the reading changes its strength and composition as well as when it updates. The difference in dominance does not by itself establish that A tracks food or uses feedback.

Habitat flags at the close (at least 24 of the last 30 samples with body cover of at least 95% of cells, or food spread with a coefficient of variation of at most 5%): none in any arm in any world. Blind, live and fixed were unflagged in all five worlds. The highest count was 10 flagged samples, in blind world 64.

## Next test, not run

Would a **different constant** be enough? Give each world its own saved late reading (`live_end` in [check.json](check.json)) from step zero onward. Compare it with the original fixed reading and live updates in the same batch on the same starts. If A dominates in at least four worlds with live updates and with the late constant, that constant can support dominance without updates on those starts. If only live does, neither tested constant matches it. This would test the choice of constant, not isolate signal strength from channel composition or prove feedback is necessary.

## Records

* [Protocol](../../../docs/OSCILLIS-FIXED.md) and [metric definitions](../../METRICS.md).
* Raw records per world: starting state, the three final states, measurements every 1,000 steps and metadata in [records/](records/).
* Run checks, start digests, probes and endpoint readings: [check.json](check.json).
* Registered score: [audit.json](audit.json), from [audit.py](../../audit.py). Independent recount: [verification/recount.json](verification/recount.json), from [recount.py](../../recount.py).
* Control comparison and plot: [verification/comparison.json](verification/comparison.json) and [timeline.svg](timeline.svg), from [compare.py](../../compare.py), a descriptive tool that reads only saved files.
* Offline return validation: [verification/return.json](verification/return.json).

## Recheck the result

From the repository root with Bash, `sha256sum`, `cmp`, Python and NumPy (checked on Linux with Python 3.13.5 and NumPy 2.5.2):

```bash
set -euo pipefail
D=fixed/results/modal-61-65
O=density/results/modal-61-65
T=$(mktemp -d)
(cd "$D" && sha256sum --quiet -c SHA256SUMS)
(cd "$O" && sha256sum --quiet -c SHA256SUMS)
for i in 61 62 63 64 65; do
  cmp "$D/records/$i/initial.npz" "$O/records/$i/initial.npz"
done
python -B -m fixed.audit "$D/records" > "$T/audit.json"
python -B -m fixed.recount "$D/records" > "$T/recount.json"
python -B -m fixed.compare "$D/records" "$O/records" --svg "$T/timeline.svg" > "$T/comparison.json"
cmp "$T/audit.json" "$D/audit.json"
cmp "$T/recount.json" "$D/verification/recount.json"
cmp "$T/comparison.json" "$D/verification/comparison.json"
cmp "$T/timeline.svg" "$D/timeline.svg"
python -B -c 'import json,sys; v=json.load(open(sys.argv[1])); print(v["verdict"], v["controls"], v["retained"], v["lost"])' "$T/audit.json"
```

Expected: `mixed 5 2 1`. This rechecks the saved data, the historical comparison and the plot. It does not rerun the simulation. See [provenance](provenance.md) for what the original return check established and which parts require trusting the execution record.
