# Can a cue made from the body stand in for the home food map? Protocol

Written and committed, with the runner, scorer and tests, before any forecast or measurement on the
saved states with these cues. Local commit order is the only time evidence; this is not a public
preregistration. Base: local commit `8328106223d088dbf112f51c981f8bb4b4794139`, the
[food cue accuracy study](../cue_accuracy/REPORT.md) on top of public commit
`d0d1a801bfa5ccb84c63fa1d1a3b6e28a55d7a78`.

## Question
At home, the true food map gave bodies that had lived with sensing a small advantage over moved
copies of that map. The advantage came from how the body packed itself, not from reaching food. At
home the food map is also, roughly, a negative print of the body: dense places have been eaten down.
So: if the food sensor is given a map made **only from the body's own density**, dense places marked
as poor in food, does the body eat as well as with the real map? And does that depend on the map
being lined up with the body?

The food that is eaten never moves and never changes. Only the signal given to the food sensor
differs between arms.

This is a fixed-state, one-meal readout on states already used before. No world is evolved, no history
is generated, nothing is fitted. It tests whether one specified extra input is **sufficient** for one
meal. It cannot show a learned body representation, a necessary mechanism, self-knowledge,
navigation, how the state arose, a lasting benefit, or behavior in new seeds. Bodies already receive
their own density through other inputs; this cue is an addition to those.

## What is already known
- The three native home arms (`real_H`, `real_mean`, `blind`) were measured in the earlier study. Here
  they are calibration: all 90 fractions must match the pinned record within 1e-12. They are not an
  independent confirmation. The earlier moved copies of the real map are context and are not run again.
- The home advantage and a negative body-food correlation were known when this was designed. Eating
  alone can cause a negative correlation.
- The fixed cue range 0.012 to 0.021 was picked after looking at the scale of the saved food values
  and at ties in density. It was not fitted to any outcome. This is not a new independent panel.

## Inputs
The 30 published checkpoints at step 300000: 15 seeds, two histories per seed. Body A (3, 128, 128),
genome G (9, 128, 128), food F (128, 128), float64. Each is checked against its archive checksums,
metadata, published identity list and the base commit.

| Seeds | Group | X (sensing off at the end) | Y (sensing on at the end) | Shared past |
| --- | --- | --- | --- | --- |
| 51..55 | reversal | control | switch | 150000 steps with sensing off |
| 56..60 | pulse | never | always | spawn only |
| 61..65 | density | normal_off | normal_on | spawn only |

Settings are those of the earlier studies: OSCILLIS, seed 442 world, zero light, per_channel transport,
kappa 3, uptake k = 0.05, threshold 0.3, sensing gain 10 in every sensed arm and 0 for blind.

## The 17 arms, in file order
A shift is a periodic roll of the **raw cue map only**, over axes (0, 1): H = (0, 0), N = (-32, 0),
E = (0, 32), S = (32, 0), W = (0, -32). Features are then computed by the ordinary food sensor.

1. `mirror_H`, `mirror_N`, `mirror_E`, `mirror_S`, `mirror_W`, `mirror_mean`. **Primary family.** Total
   density a = A summed over channels. All 16384 values must differ; a tie stops the study. The cells
   are sorted by density, and the evenly spaced values from 0.012 to 0.021 are assigned in reverse, so
   the densest cell looks poorest. Food, genome, group and history are not used, and the same values
   are used for every body.
2. `hist_H` ... `hist_mean`. The same, but the assigned values are the sorted values of the real food
   map. This uses the full histogram of the real food and nothing about where it is. It is a
   sensitivity check, not a second primary.
3. `direct_H`, `direct_mean`. The fixed values assigned the other way, dense looks rich. A polarity
   control, not a shifted null. Equal raw histograms do not guarantee equal feature averages, so
   signal strength can still differ.
4. `real_H`, `real_mean`, `blind`. The real map, its mean signal, and no sensing.

In a **mean** arm each sensor feature of the unshifted map is replaced by its own spatial average
after extraction and before the controller, with the gain still at 10. It keeps the average signal and
removes its pattern. 510 rows: 30 states times 17 arms.

## The meal
One arrival by the engine's `reintegrate`, one `react_stats` meal on the real food. No diffusion, no
second step. q = food eaten / food present. Tables use percentage points (pp), 100 times the fraction.
From the arrived total density a, with h(a) = (1 - exp(-0.05 a)) a^2 / (a^2 + 0.3^2):

- packing U = mean(h(a)), what the body would eat from perfectly even food;
- overlap V = sum((F - mean F) h(a)) / sum(F), the part due to where the food is.

U + V must equal q; V is not computed as a remainder. U ignores where the edible food is but still
depends on the cue. A gain can be packing, overlap, both, or neither.

## Rules
Per state and family (mirror, hist): A0 = q(aligned, H), W = average of q(N, E, S, W), M = q(mean),
B = q(blind), T = q(real_H), R = q(real_mean), **J = min(A0 - W, A0 - M, A0 - B)**.
Practical floor p = 0.000001 as a fraction (0.0001 pp), carried over from the earlier study. It is a
decision threshold, not a biological constant. Signs are called resolved outside +/-1e-12; that does
not change p.

**Primary.** In **Y**, for the **fixed mirror**, all three in the **same seed**:

1. J > p: the aligned cue beats its shifted copies on average, its own mean signal, and blind;
2. A0 - T >= -p: it is no more than p below the real map;
3. W - M <= p: the shifted copies on average do not beat the mean signal by more than p.

Supported if this holds in at least 12 of 15 seeds **and** at least 3 of 5 in every group. No seed is
dropped. In words: a useful substitute whose spatial benefit is lost, on average, when it is shifted.
Shifted copies may still beat blind. This is not a formal equivalence test, and missing the bar does
not show that two arms are equal or that a substitute is impossible.

**Reported alongside, none replaces the primary:** each part separately; the same rule for X and for
hist; the primary successes that also have T - R > p and T - B > p; T - R, T - B, W - B; aligned minus
each shifted copy and minus the best of the four; best minus M and minus the average; A0 - direct_H,
direct_H - direct_mean and (A0 - M) - (direct_H - direct_mean); medians, ranges, per-seed values and
group values; the packing and overlap parts of each averaged contrast; and correlations of every
spatial cue, shifted ones included, with the body density and with the real food. Shifted copies can
resemble the original or the real food. In the hist rows, the direct contrasts compare maps with
different values.

**Directional wager:** the aligned mirror helps Y more than its shifted copies do.

**Movement forecast.** For each arm, the earlier threshold-flow formula (`TF.forecast`), unfitted: the
cue's displacements against blind displacements, weighted with the real food and the density before
movement. For A0 - W in Y, mirror: pass if the mean absolute error is strictly below that of predicting
zero and at least 12 of 15 signs are resolved and right. This predicts from displacements that are
already known. It does not identify a behavioral mechanism.

The unit is the seed. Cells, positions and histories are not independent samples.

## Validity
A failed check makes the readout **invalid**, which is different from negative. The tolerance is 1e-12
and is not widened later.

Before the first arrival: everything outside this folder equal to the base commit; pinned hashes of the
earlier record, runner and identity list; settings; clean tree at the supplied freeze commit, which adds
only the forecast file to the protocol commit; sources equal to the frozen hashes; every cue, feature
and displacement hash and every forecast recomputed bit for bit; every cue equal to a second, separately
written recipe; feature averages unchanged by shifting; for both seed 51 states, every spatial arm's
displacements equal to the engine's ordinary sensing path and blind unaffected by the cue. During the
forecast phase every arrival, meal, step, rollout and diffusion function raises.

After: exactly the 510 rows in order; identities, gain, cue, feature and displacement hashes equal to
the freeze; finite; positive food total; q in [0, 1]; no negative density; arrival and body plus food
conserved to < 1e-12 relative; U + V = q; 90 known home values reproduced; stored densities equal to
their row hashes; both seed 51 states equal to the native engine step. On 51 X, `mirror_N`: rolling body,
genome, food and cue together by (2, 3) leaves the meal unchanged, a repeat agrees, and empty food feeds
nobody. These controls are recorded apart from the registered rows.

Row hashes are SHA256 of C-order little-endian float64 bytes, taken from the arrays handed to the
sensor, the arrival and the meal. For mean arms the cue hash is that of the unshifted map and the feature
hash that of the averaged features. For blind both are null.

## Order and failure
1. This file, runner, scorer, tests. 2. `frozen/predictions.json` alone. 3. One capture:
`results/raw.json` and `results/arrivals/{seed}{side}.npy` (arrived total density, `<f8`, shape
(17, 128, 128), arm order above), committed unscored. 4. `results/score.json` and `REPORT.md`. The runner
refuses to overwrite and refuses to start the arrivals after 100 seconds, so that a time limit cannot cut
them short. A capture that fails after its first arrival is kept and reported with its stage, not
repeated. Later fixes are added separately.

Development used made-up fields only. `rehearse.py` runs the whole capture on 30 made-up states to
measure time and memory; its numbers are not results.

## Commands
From the repository root, one process on one CPU. `$PY` stands for

```sh
env -u PYTHONPATH OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1 JAX_PLATFORMS=cpu \
  JAX_ENABLE_X64=1 timeout -k 3s 150s taskset -c 0 prlimit --as=3000000000 --cpu=145 \
  uv run --offline --no-project --python 3.14.10 --with 'jax==0.12.1' --with 'numpy==2.5.5' python -B
```

```sh
$PY -m unittest discover -s study/body_mirror -p 'test_*.py' -v
$PY study/body_mirror/run_mirror.py --freeze
$PY study/body_mirror/run_mirror.py --measure FREEZE_SHA --stream /path/outside/repo/stream.jsonl
python3 -B study/body_mirror/score.py            # standard library only; --check, --tables
```
