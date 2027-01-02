# Body against food: results

## The question

A formed OSCILLIS body in world 102 carries two region settings, and its leftover food carries a readable trace of them. We gave each body the food of a body with the opposite setting in one region, in the other region, or in both, and asked which side wins. The [rules, thresholds, and verdict order](PROTOCOL.md) were fixed in a local commit before any run, which is not a public preregistration.

## What ran

- World 102: 48 runs of 24,000 updates (8 formed bodies x 6 conditions). All 48 valid. The first and last update of every run replay in the independent NumPy reader to 1e-9.
- World 106: 8 forming runs of 12,000 updates, all valid, then the gate.
- The runs used one rented CPU machine with no network access, for about 63 minutes, and the machine was deleted after a verified return. The raw archive was committed privately before the host rescoring. Guest and host give the same verdicts.

## Verdicts under the frozen rules

- World 102: **live_reference_not_stable**. In the 22,000 to 24,000 update decision window, none of the 16 region settings on the bodies' own live food met the rule for staying as formed (0 kept, 16 mixed). The rule then gives no verdict on body against food: neither a hit nor a miss. The secondary window fixed in advance (updates 4,000 to 6,000) does not rescue it: 5 of 16 kept on live food.
- World 106: **gate stop after 8 runs**. None of the 16 region cells met the forming rule (0 kept, 6 mixed, 10 unreadable). The forming runs did not establish the matching region settings required by the gate, so no food-swap runs were made in world 106. Nothing further ran on it.

## Descriptive findings from the 48 runs

The protocol fixed the time course and food-trace readouts; the summaries below do not change the verdict.

Counts are region settings still read as formed, out of 16, at 500 / 1,000 / 2,000 / 4,000 / 8,000 / 12,000 / 24,000 updates after the fork.

| What the body senses | Hidden channel mix | Visible shape |
|---|---|---|
| Original fixed map | 16 / 16 / 16 / 16 / 16 / 16 / 16 | 16 / 16 / 16 / 16 / 16 / 15 / 11 |
| Frozen picture of its own food | 16 / 16 / 14 / 13 / 12 / 12 / 5 | 16 / 14 / 11 / 10 / 7 / 12 / 1 |
| Its own live food | 16 / 16 / 13 / 10 / 8 / 5 / 2 | 16 / 14 / 9 / 8 / 2 / 1 / 0 |

1. **The fixed map preserved the clearest separation.** With the original map the hidden mix was classified as kept in 16 of 16 regions at every sample through 24,000 further updates (36,000 since the write), except for 15 of 16 from 17,500 through 19,000. Visible shape holds at 16 of 16 to 8,500, dips as low as 9 of 16 near 19,000 and ends at 11. As soon as the body senses real food, live or frozen, the settings start to blur after about 1,000 updates. Separation weakened with a frozen picture of food and generally weakened faster when sensing the evolving food. The readings are not monotonic: with the held picture the hidden mix reads 16 of 16 again at 13,000 to 13,500 before falling to 5, because every reading depends on reference bodies that are drifting as well.
2. **The swapped food soon resembled the recipient's own.** At the swap, and again one update later, the food in all 32 targeted regions reads as the donor's setting (0 of 32 nearer the body's own). At update 500, the next saved sample after that, it reads as the body's own setting in 32 of 32, and it stays there through 1,500. At those early samples the targeted body regions generally still read as formed: hidden mix was kept in 32 of 32 at both 500 and 1,000, and shape in 32 of 32 and 30 of 32, respectively. The food of the 16 bystander regions keeps reading as the body's own through 1,500 updates (16 of 16).
3. **The early mix difference was larger in targeted regions than in bystanders.** Relative to the same body on its own food, the mean shift toward the opposite-setting reference was about 3% of the mix gap at both 500 and 1,000 updates (31 of 32 and 26 of 32 targets shifted in that direction). The corresponding bystander averages were about 0.1% and 0.3% (10 of 16 and 9 of 16 shifted in that direction). Regions of one body are not independent, so these counts describe and do not test.
4. Late in the run, fewer regions in both groups were classified as kept, and some were classified as flipped even on the body's own food. These readings cannot distinguish donor-driven change from degradation of the references.

## Second check, added after the first readout

The table above reads each body against bodies from the other trip, so a reading can fail because the two trips drift apart and not because a setting is lost. Within each trip, the check divides the mean distance between bodies with the same region setting by the mean distance between bodies with different settings, then averages those ratios. A ratio of 0 means the mean same-setting distance is zero, and 1 means the two mean distances are equal.

| Updates after the fork | 0 | 2,000 | 4,000 | 8,000 | 12,000 | 16,000 | 24,000 |
|---|---|---|---|---|---|---|---|
| Fixed map, hidden mix | 0.05 | 0.04 | 0.05 | 0.07 | 0.09 | 0.05 | 0.10 |
| Frozen food picture, hidden mix | 0.05 | 0.11 | 0.16 | 0.37 | 0.21 | 0.33 | 0.59 |
| Live food, hidden mix | 0.05 | 0.17 | 0.37 | 0.43 | 0.61 | 0.87 | 0.82 |

- On live food, all four trip-by-region groups still met the strict within-trip separation check at 2,000 updates, three met it at 4,000, none at 16,000, and one at 24,000. The within-trip result confirms weaker separation without relying on the other trip, and shows that the early readout can fail before within-trip separation does.
- Settings generally remained more distinct when the sensed food picture was frozen than when the sensed food evolved.
- Read the same way, the 32 regions that got swapped food are nearer a same-setting body than any opposite-setting body in 32 of 32 cases through 2,000 updates, in both hidden mix and shape, and 28 or 29 of 32 at 4,000. At 4,000 updates, 14 or 15 of 16 untouched or bystander regions met the same-setting comparison, depending on the measure and group. These counts do not establish equal decay rates or settle what the donor food did.
- The median target food-pattern distance from the own-food condition was 0.0083 at the swap, matching the median starting gap between opposite settings. At update 500 it was 0.00075, about 9% of the initial median difference, versus 0.00047 in bystanders.
- At 500 updates the swapped-food body differs from the same body on its own food by 0.0016 in hidden mix in targeted regions (4% of the gap between settings) and 0.0007 in bystanders. The median shape disturbances were 0.013 in targeted regions and 0.010 in bystanders. This is a descriptive comparison, not a test of specificity.

## What this does and does not say

- In this world, all targeted food patterns were nearer the recipient-setting reference by update 500, and early body readings usually still matched the formed setting. The live-reference control did not stay readable, so the study does not decide whether a stable setting could be rewritten by outside food.
- The small pull toward the donor has no matched tiny-disturbance control, its regions are not independent, and it comes from one world: it is a lead, not a result.
- Only the first and last update of each run were replayed independently; the updates between rest on the unchanged engine.
- It does not say whether a sustained outside signal could rewrite a setting, because no condition here both keeps the settings stable and lets the body sense food. World 102 was chosen after inspection and 106 by a screen of the same ten worlds, so nothing here speaks to how common any of this is.

## Files

- The [protocol](PROTOCOL.md) records the frozen rules at study commit `2cbb5126`.
- The [returned files](results/returned/) include the [checksum list](results/returned/SHA256SUMS). The original tar archive was 1,880,463,360 bytes and was preserved privately.
- The [world 102 score](results/host-score-102-replay.json) and the [world 106 gate](results/host-gate-106.json) record the host rescoring.
- The [readout script](verification/readout.py) makes the [descriptive readout](results/readout.json), and the [chart script](verification/chart.py) draws the [chart](results/World-102-conflict.html). The chart shows the first readout. The [within-trip table](results/within.txt), made by the [within-trip script](verification/within.py), is the more careful reading of how fast the settings fade. The last block reports targeted and bystander regions from the food-swap runs, followed by regions from the untouched live-food runs. In every row, the numerator counts regions nearer a same-setting body than either opposite-setting body from the same trip on live food. The caption mentions a separate nearer-flipped count, but none is reported.

## Reproduce offline

From the repository root, use Python 3.14.10 and NumPy 2.5.5. Set `PY` to that Python executable and `out` to a new output directory outside the repository. These commands read the saved captures and do not start a simulation. The untracked link supplies the original echo input location and is removed when the shell exits.

```sh
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
mkdir -p "$out"
mkdir inputs
ln -s ../study/echo/results/returned inputs/echo-000685
trap 'unlink inputs/echo-000685; rmdir inputs' EXIT
runs=study/conflict/results/returned/runs
"$PY" -B -u study/conflict/score.py --world 102 --runs "$runs" --out "$out/host-score-102-replay.json" --replay
"$PY" -B -u study/conflict/score.py --gate --world 106 --form-dir "$runs/106/form" --out "$out/host-gate-106.json"
"$PY" -IB study/conflict/verification/readout.py "$out/host-score-102-replay.json" "$out/readout.json"
"$PY" -IB study/conflict/verification/chart.py "$out/readout.json" "$out/World-102-conflict.html"
"$PY" -IB study/conflict/verification/within.py "$runs" . > "$out/within.txt"
for file in host-score-102-replay.json host-gate-106.json readout.json World-102-conflict.html within.txt; do
    cmp "$out/$file" "study/conflict/results/$file"
done
```
