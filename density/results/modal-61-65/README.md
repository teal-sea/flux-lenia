# OSCILLIS: two landslides became close contests

Two lineages, A and B, compete for food. Under the original feeding rule, B won all five worlds when neither lineage could sense food. When both could sense it, A won all five. Removing a penalty on feeding in thin patches helped A in every world with sensing off and hurt it in every world with sensing on. All ten contests became close.

![With the original rule the lines separate toward opposite winners. Without the penalty both stay near half.](timeline.svg)

*Median share of body mass belonging to A across five starts at each saved step. The curves show individual checkpoints, not the closing averages used to decide the winners.*

## The question

The original rule multiplies food uptake by d²/(d² + 0.3²), where d is the local density of simulated body material. Thin patches of either lineage get less food than they would without that multiplier. Does sensing still change the winner if we remove it (threshold 0)?

Each starting world (seeds 61 to 65) ran four ways: both feeding rules with sensing off (gain 0) or on (gain 10) for both lineages. These are five shared starts, not 20 independent worlds. See the [earlier 300,000-step result](../../../docs/HORIZON-300K-SUMMARY-2026-11-18.md).

## Registered score

We averaged A's share of total body mass over 30 samples from steps 271,000 to 300,000. Above 50% A wins, below 50% B wins. An exact tie counts for neither.

| World | Original, off | Original, on | No penalty, off | No penalty, on | Difference in differences |
|---|---:|---:|---:|---:|---:|
| 61 | 4.55% | 97.59% | 49.61% | 47.13% | +95.52 |
| 62 | 8.18% | 94.27% | 49.01% | 48.31% | +86.79 |
| 63 | 0.80% | 98.51% | 49.86% | 46.97% | +100.61 |
| 64 | 7.65% | 98.18% | 48.95% | 46.92% | +92.56 |
| 65 | 25.78% | 96.19% | 49.70% | 51.39% | +68.73 |
| Median | 7.65% | 97.59% | 49.61% | 47.13% | +92.56 |
| A wins | 0/5 | 5/5 | 0/5 | 1/5 | |

The last column compares the two sensing effects: (on minus off) with the penalty minus (on minus off) without it, in percentage points. The median effect of sensing across paired starts fell from +90.54 to -2.03 points. In world 65 sensing still changed the winner, but A won with just 51.39%.

## Verdict: `habitat_changed`

Any arm can trip this check, not just the ones where feeding changed. A sample triggers the habitat check if body density reaches 0.05 in at least 95% of cells, or food is nearly uniform (standard deviation divided by mean across cells, or CV, at most 5%). At least 24 of the last 30 samples must qualify to flag a run. Twelve runs qualified across five worlds: all ten without the penalty, plus the original-rule runs without sensing in worlds 61 and 64.

The [predefined scoring order](../../audit.py) rejects invalid data, then requires at least four original B-to-A flips. All five reproduced. Any habitat flag takes priority over counting four retained flips or four lost A wins. Four worlds did lose A's win (B won with sensing and the last column was positive). The verdict remains `habitat_changed`.

## Over time (exploratory)

We checked this after scoring. Food started uniform, then became patchy. Step 4,000 was the earliest checkpoint from which food CV stayed at or below 5% in every remaining sample of all ten no-penalty runs. In each, the leader then stayed ahead at every later sample. A's highest and lowest shares from that point differed by less than 0.23 percentage points within each run.

Under the original rule, **the eventual winner was behind in all ten runs at step 4,000**. This timing alone cannot tell us why.

## Limits

No claim about intelligence, general sensor usefulness or body shape. Removing the penalty changed both who eats well and where food remains; these runs cannot separate the two. The two original-rule flags alone would have produced this verdict even without any no-penalty flag. That screen is not itself a test of causation.

## Proposed next test (not run)

From the same starts, keep the original feeding rule and the food dynamics unchanged. Give both competitors one of three inputs: their usual food sensors; the map-wide average of each food sensor channel, broadcast to every cell at each step; or no food sensing. The average is taken after feature extraction, not on the raw food map, because that transformation is nonlinear. If only real readings give A dominance, spatial variation in the input matters. If averaged readings also do, that result did not need local food readings. Neither outcome would show navigation or say anything about shape.

## Verify from the repository root

The archive contains starting and final states and measurements every 1,000 steps (A100, float64, JAX 0.11.1). Fixed settings: same founders, no mutation, `per_channel` transport, W1f seed 610146212, repulsion 3, periodic 128 by 128 grid, diffusion 0.1, loss 0.0005, uptake 0.05. These commands check the records, rescore them offline and compare the results byte for byte with the committed files. They do not regenerate the simulations. Requirements: Linux with Python 3.13, NumPy 2.5.2, `sha256sum`, `mktemp` and `cmp`. The byte-for-byte checks hold on the tested environment; other environments may format floats differently. The timeline diagnostic JSON is printed to stdout.

```sh
(
  set -e
  d=density/results/modal-61-65
  out=$(mktemp -d)
  (cd "$d" && sha256sum --quiet -c SHA256SUMS)
  python -B -m density.audit "$d/records" > "$out/audit.json"
  cmp "$out/audit.json" "$d/audit.json"
  python -B -m density.recount "$d/records" > "$out/recount.json"
  cmp "$out/recount.json" "$d/verification/recount.json"
  python -B -m density.timeline "$d/records" --svg "$out/timeline.svg"
  cmp "$out/timeline.svg" "$d/timeline.svg"
)
```
