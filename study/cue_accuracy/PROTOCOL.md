# Does an accurate food map help one meal? Protocol

Written and committed, with the runner, scorer and tests, before any forecast or measurement on
the saved states. Local commit order is the only time evidence; this is not a public
preregistration. Base: public commit `d0d1a801bfa5ccb84c63fa1d1a3b6e28a55d7a78`.

## Question
Sensing stays on. If the sensed food map shows where the food really is, does the body eat more in
the next meal than with a map that puts it somewhere else? Is any benefit specific to the original
alignment between body and food?

In the engine one food field does two jobs: it is what the body senses and what it eats. Moving it
changes both. Here the two jobs are separated: a **cue** map drives sensing, movement and one
arrival; an **edible** map is used only for the meal.

This is a fixed-state, one-step readout. No world is evolved, no history is generated, nothing is
fitted or selected. It cannot show a lasting benefit, learning, or behavior in new seeds.

## What is already known
The home cells with the true cue and with sensing off were measured and published in
[reached_flow](../reached_flow/REPORT.md) (sensing hurt all 15 X states and helped all 15 Y states
at home). They are calibration checks here, not predictions. All other cells are new.

## Inputs
The 30 published checkpoints at step 300000, 15 seeds, two histories per seed, read from the files
in this repository and checked against `SHA256SUMS`, `meta.json`, the published identity list and
the base commit. Fields: body A (3, 128, 128), genome G (9, 128, 128), food F (128, 128), float64.

| Seeds | Group | X (sensing off at the end) | Y (sensing on at the end) | Shared past |
| --- | --- | --- | --- | --- |
| 51..55 | reversal | control | switch | 150000 steps with sensing off |
| 56..60 | pulse | never | always | spawn only |
| 61..65 | density | normal_off | normal_on | spawn only |

Readout settings are those of reached_flow: OSCILLIS, seed 442 world with zero light, per_channel
transport, kappa 3, uptake k = 0.05, threshold 0.3, sensing gain 10, or 0 for blind.

## Cells
A and G of the recipient never change. Food patterns:

- **own**: the recipient's F, untouched, then displaced;
- **foreign**: F of the other history of the same seed, times sum(recipient F) / sum(donor F),
  then displaced. No other scaling;
- **home**: the recipient's F in its original place.

Displacements are periodic `np.roll` over axes (0, 1): N = (-32, 0), E = (0, 32), S = (32, 0),
W = (0, -32), H = (0, 0).

Cues: a map of the same pattern at a position; **mean**, the sensor features of that pattern each
replaced by their own spatial mean (gain stays 10; this is not the feature of mean food); or
**blind**, gain 0.

- own and foreign: edible at N, E, S, W crossed with cues N, E, S, W, mean, blind (24 cells each);
- home: edible at H with cues H, N, E, S, W, mean, blind (7 cells).

55 cells per recipient, 1650 in total, 12 distinct movements per recipient. Every spatial cue has
gain 10, right or wrong. In the displaced tables every cue and every food position appears equally
often among the matches and among the mismatches, so effects of a cue alone or of a food position
alone cancel. That is not true of the home comparison. Displaced maps can still correlate with the
edible map; each cell's correlation is recorded in the frozen file.

## Meal
Fraction = food eaten / food present. One arrival by the engine's `reintegrate`, one
`react_stats` meal on the edible map. No diffusion and no second step. The fraction is also computed
as two separate terms, with h(a) = (1 - exp(-k a)) a^2 / (a^2 + 0.3^2) and a the arrived density:

- packing = mean(h(a)), the meal from perfectly even food;
- overlap = sum((F - mean F) h(a)) / sum(F), the part due to where the food is.

## Forecast, frozen before any arrival
For each cell the published threshold-flow formula (`TF.forecast`), unfitted: displacements of the
cue against blind displacements, weights F h'(a) from the **edible** map and the density before
movement. Blind is zero by definition. During the forecast phase every arrival, meal, step,
rollout and diffusion function raises.

## Contrasts, per state and food pattern
T = mean of the 4 matched cells, W = mean of the 12 mismatched, M = mean cue (4), B = blind (4).
Home: 1, 4, 1, 1.

- accuracy **D = T - W**; against a location-free cue **T - M**; against no sensing **T - B**;
- useful accuracy **J = min(D, T - M, T - B)**.

Practical floor p = 0.000001 as a fraction (0.0001 percentage points), about 5% of the published
median home sensing gain in Y. It is a decision threshold, not a biological constant. Comparisons
are strict. Signs are called resolved outside +/-1e-12.

**Agreement rule**: more than p in at least 12 of 15 seeds and at least 3 of 5 in every group.

**Primary**: J in **Y** on the **foreign** pattern meets the agreement rule. Only then: "useful
sensing transfers immediately to a new food map on this panel". Otherwise: not supported, which is
not evidence of equality.

**Also reported under the same rule, none replaces the primary**: D > p and D < -p; J, T - M, T - B
and W - B (does a wrong map still beat no map?) for X and Y on all three patterns, including whether
sensing with the true map still hurts X at home (T - B < -p).

**Secondary, descriptive**: Y - X in D per pattern; the same with the donor shape held fixed,
((D_Y,own - D_X,foreign) + (D_Y,foreign - D_X,own)) / 2; home minus displaced own pattern for each
contrast. Directional wager: in Y the gain over blind is larger at home than on the displaced own
pattern (agreement rule on that difference). A home advantage would indicate dependence on
alignment, not that learning, evolution or the body's activity created it.

**Movement forecast**: predicted D (same matched minus mismatched average of the frozen values)
against measured D, Y foreign. Success if the mean absolute error is strictly below that of
predicting zero and at least 12 of 15 signs are resolved and right; unresolved counts as wrong.
Other states and patterns, groups, and per-cell residuals are secondary.

The unit is the seed (15). Cells, positions and histories are not independent samples. Medians,
per-seed values, counts and group means are reported, including failures.

## Validity checks
A failed check makes the readout **invalid**, which is different from negative. Tolerance 1e-12 in
fraction, never widened later.

Before the first arrival: input identities; engine, inputs and earlier studies equal to the base
commit; settings equal to the published ones; clean tree at the supplied freeze commit; sources
equal to the frozen hashes; forecasts, displacements and design recomputed bit for bit; feature
means unchanged by displacement; foreign total equal to the recipient's; gain 10 on every cue but
blind; seed 51 displacements for all wrong cues equal to the native sensing path at gain 10; blind
displacements identical whatever the cue.

After: 1650 distinct registered rows; edible maps equal to the frozen digests; finite; fraction in
[0, 1]; no negative field; body plus food conserved to < 1e-12 relative per cell; packing + overlap
equal to the meal; packing cancels in the displaced D; home true and blind equal to the unrounded
published values for all 30 states; both seed 51 states equal to the native engine step (meal, body,
food after diffusion). On 51 X, foreign cue N, edible E: rolling body, genome, cue and food together
by (2, 3) leaves the meal unchanged (also for the home true cell); a repeat agrees; empty food feeds
nobody (also blind).

## Order and failure
1. This file, runner, scorer, tests. 2. `frozen/predictions.json`. 3. One capture,
`results/raw.json`, committed unscored. 4. `results/score.json` and `REPORT.md`. The runner refuses
to overwrite. A failed capture is kept and reported with its phase, not repeated. Only after the raw
commit may one verification replay run in a disposable copy; it is never scored.

## Commands
From the repository root, one process on one CPU. `$PY` stands for

```sh
env -u PYTHONPATH OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1 JAX_PLATFORMS=cpu \
  JAX_ENABLE_X64=1 taskset -c 0 uv run --offline --no-project --python 3.14.10 \
  --with 'jax==0.12.1' --with 'numpy==2.5.5' python -B
```

```sh
$PY -m unittest discover -s study/cue_accuracy -p 'test_*.py' -v
$PY study/cue_accuracy/run_cue.py --freeze
$PY study/cue_accuracy/run_cue.py --measure FREEZE_SHA --stream /path/outside/repo/stream.jsonl
python3 -B study/cue_accuracy/score.py          # standard library only
```
