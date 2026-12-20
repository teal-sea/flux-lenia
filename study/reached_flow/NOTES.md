# Reached-state transfer: corrections and same-data history check

Public readers: start at [FLOW_REPLAY.md](../FLOW_REPLAY.md), which gives the result with its
limits, separates the first scored measurement, the one verification replay, the public
replay and this post hoc check, and gives commands that work without Git. Commit IDs here are
from the original local repository and are not public preregistration. The independent
[archive certificate](independent/archive_certificate.json) says the pulse pairs "share the
first 1000" steps; that is wrong for the pairs used here, and the table under
[What "history" means here](#what-history-means-here) is correct.

**The forecast distinguished seeds even when they followed the same sensing schedule.**
It correctly predicted which of two seeds would respond more to sensing in 57 of 60
comparisons. These comparisons reuse the same 30 states, not 60 independent trials.

This check is descriptive and was chosen after the outcomes were known.
[diagnostics.py](diagnostics.py) computes the numbers from the [frozen forecasts](frozen/predictions.json)
and the [measurement record](results/raw.json) using only the standard library, without
running the engine or adjusting the forecast.
Output: [diagnostics.json](diagnostics.json). The [report](REPORT.md), [protocol](PROTOCOL.md),
frozen inputs, runner, raw record and [independent checker](independent/README.md) are unchanged.
No new outcome was measured and the registered verdict stands as written.

```sh
python3 study/reached_flow/diagnostics.py           # print and rewrite diagnostics.json
python3 study/reached_flow/diagnostics.py --check   # recompute and compare byte for byte
```

## Units, for a lay reader
Each archived checkpoint is a full world state after 300000 steps. From that state the engine
ran one step with food sensing on and one with it off. R is the food eaten with sensing on minus
the food eaten with sensing off, divided by the food present at the checkpoint. Example, seed 51
X: checkpoint food 270.3149 units, eaten 1.430026 on vs 1.488005 off, so R = -0.000214 as a
fraction, which is -0.0214 percentage points (pp). A pair gap g is R of the Y state minus R of the
X state. Values here are in pp; 0.001 pp is one hundred-thousandth of the checkpoint food.

## What "history" means here
X and Y in a pair share a seed, but not a common past in the same way in every group, and the
three groups come from three different historical runs with different settings. The pairs are
not triple matched.

| Seeds | Archive | X | Y | Shared past |
| --- | --- | --- | --- | --- |
| 51..55 | `39e9cbdc` reversal | control (off throughout) | switch | sensing off for 150000 steps, then Y switched to sensing on |
| 56..60 | `da3a140e` pulse | never (gain 0) | always (gain 10) | spawn only; at step 1000 the unused pulse arm branched from the on history, not from X |
| 61..65 | `288df9ec` density | normal_off (gain 0) | normal_on (gain 10) | spawn only |

The source for the fork schedules is `39e9cbdc:reversal/batch.py` lines 112 to 143 and
`da3a140e:pulse/batch.py` lines 108 to 138. In particular, the `never` and `always`
states did not share the first 1000 steps.

So "same history" below means same group and same side (for example all five pulse X states):
same historical configuration and same sensing setting at the end, differing only by seed.

## Corrections to report lines 76 to 87
1. **Best constant.** The report calls the mean gap the best constant. For mean absolute error
   the best constant is the median gap, 0.021584 pp, with MAE **0.003213 pp**. The mean gap,
   0.020551 pp, has MAE 0.003628 pp. Both are post hoc (they use the outcomes). The frozen
   forecast's MAE is 0.001724 pp, 46.3% lower than the median constant's.
2. **Food-only vs smooth.** Only the food weight k·F is independent of density. The smooth
   weight k·e^{-ka}·F already depends on density a. The sentence "beats weights set by food
   alone" applies to the food weight only.
3. **Shape of h'.** With h(a) = (1 - e^{-ka}) a²/(a² + θ²), h' starts at zero,
   rises, then falls toward zero at high density. It is not generally increasing.

Every gap had the same sign and the forecast overshot every gap. The comparison with
smooth saturation does not rule out other density weights or identify a unique threshold.

## Overshoot
The forecast exceeds the observed gap in **15 of 15** pairs, by 0.000645 to 0.003626 pp
(mean 0.001724 pp, equal to its MAE). Forecast over observed ranges from 1.030 to 1.217.

## Every pair, against the best post hoc constant
Constant = median gap 0.021584 pp. Errors are absolute, in pp. Each column is rounded
directly from the original values, not from the rounded numbers in `diagnostics.json`.

| Seed | Group | g | Forecast | Forecast error | Constant error | Forecast closer |
| ---: | --- | ---: | ---: | ---: | ---: | --- |
| 51 | reversal | 0.022138 | 0.023492 | 0.001354 | 0.000554 | no |
| 52 | reversal | 0.021584 | 0.023020 | 0.001436 | 0.000000 | no |
| 53 | reversal | 0.021180 | 0.022733 | 0.001554 | 0.000404 | no |
| 54 | reversal | 0.015101 | 0.016059 | 0.000958 | 0.006483 | yes |
| 55 | reversal | 0.021511 | 0.022156 | 0.000645 | 0.000073 | no |
| 56 | pulse | 0.013270 | 0.014451 | 0.001181 | 0.008314 | yes |
| 57 | pulse | 0.024963 | 0.026685 | 0.001721 | 0.003379 | yes |
| 58 | pulse | 0.016738 | 0.020365 | 0.003626 | 0.004846 | yes |
| 59 | pulse | 0.023524 | 0.025504 | 0.001980 | 0.001940 | no |
| 60 | pulse | 0.023939 | 0.025365 | 0.001426 | 0.002355 | yes |
| 61 | density | 0.021560 | 0.023505 | 0.001945 | 0.000024 | no |
| 62 | density | 0.024704 | 0.026750 | 0.002047 | 0.003120 | yes |
| 63 | density | 0.025176 | 0.027645 | 0.002469 | 0.003592 | yes |
| 64 | density | 0.022989 | 0.024554 | 0.001566 | 0.001405 | no |
| 65 | density | 0.009886 | 0.011845 | 0.001959 | 0.011698 | yes |

Forecast closer in 8 of 15 pairs. It wins on average because it tracks the small gaps (54, 56,
58, 65) that a constant misses badly, while its steady overshoot loses to the constant on pairs
near the median. Pearson of forecast and g over 15 pairs: 0.989; Spearman 0.979.

## Same-data check for history confounding
Question: is the forecast only reproducing "X history gives negative R, Y history gives R near
zero", or does it also track variation between seeds that share a history?

**Within side, across 15 seeds** (three historical configurations mixed inside each side):
X Pearson 0.994, Spearman 0.993 (observed R -0.0228 to -0.0090 pp); Y Pearson 0.977, Spearman
0.986 (observed 0.00018 to 0.00441 pp).

**Within history cell** (same group and side, 5 seeds each):

| Cell | Forecast level MAE | Cell median MAE | Leave-one-out median MAE | Pearson | Correct rankings |
| --- | ---: | ---: | ---: | ---: | ---: |
| reversal X | 0.001176 | 0.001896 | 0.002542 | 0.993 | 9 / 10 |
| reversal Y | 0.000013 | 0.000816 | 0.001393 | 1.000 | 10 / 10 |
| pulse X | 0.001494 | 0.003732 | 0.006064 | 0.992 | 9 / 10 |
| pulse Y | 0.000513 | 0.001117 | 0.001464 | 0.997 | 10 / 10 |
| density X | 0.001364 | 0.003000 | 0.003349 | 1.000 | 10 / 10 |
| density Y | 0.000634 | 0.000703 | 0.001020 | 0.967 | 9 / 10 |
| all 30 states | 0.000866 | 0.001877 | 0.002639 | | 57 / 60 |

The cell median uses the five outcomes it is scored on, so it is a generous post hoc baseline;
the leave-one-out median is less generous. The forecast uses no outcomes. Its level MAE is below
the cell median in every cell, but it is closer than the cell median for only 17 of 30 individual
states. Pooled over the six cells after subtracting each cell's mean, Pearson of forecast and
observed R is 0.992. Ordering: all 60 distinct same-cell seed pairs, no ties in observed or
predicted R, 57 concordant and 3 discordant.

Knowing the sensing schedule would get every sign right, but it would give no way to
rank seeds on the same schedule. The forecast got at least nine of ten comparisons right
in each group of five. Each state appears in four comparisons. A new set of seeds is
needed to test whether that ranking holds up.

## Replay coverage
`study/replay.py` does not cover this study. The registered measurement replay is in the
[report](REPORT.md#replay); the archive certificate and offline scorer are in the
[independent checker](independent/README.md); this file's numbers replay with the commands above.
The [verification record](verification/README.md) documents one post-commit engine replay,
identical except for timings. It also checks that the current non-state inputs (including
controller, kernels and light) matched for seeds 51 through 65 and 442. The replay did not
generate any new histories or add a sample.

## Next discriminating test (proposed, not run)
Fix one history, for example the density configuration (gain 10, threshold 0.3, its own
config), and freeze the forecast for new same-history checkpoints from fresh seeds before any
of them is stepped. Register a within-history rule: the forecast must beat the median of the
existing five same-cell states and order the new seeds by R. If it does, the within-history
signal seen here is prospective rather than post hoc.
