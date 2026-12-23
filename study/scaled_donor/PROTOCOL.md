# Does matching the donor cue total to the recipient rescue failed swaps? Protocol

Written and committed with the runner, scorer, table generator and tests, before any forecast or
measurement with these cues. Local commit order is the only time evidence; this is not a public
preregistration. Base: local commit `e0ba1817c2611ab9bfafdb0241edaeb575241f69`, which contains the
[unscaled donor study](../donor_mirror/README.md).

## Question
In the unscaled study a recipient's food signal was built from another seed's food values, laid out in the
recipient's body order. With sensing on, 41 of 60 swaps passed a joint rule and 10 of 15 recipients passed
with at least 3 of 4 donors. Donor and recipient food had different totals. Here every donor value is
multiplied by one number, so that the signal adds up to the recipient's total. Nothing else changes. Does
that rescue the failed swaps, and does it cost any that passed?

This is a fixed-state, one-meal readout on 30 states used before. No world is evolved, nothing is fitted,
nothing is searched. All earlier outcomes were known, including that every pulse failure used the values of
seed 56. This is a new intervention on known endpoints, not a held-out sample. No language model is part of
the dynamics. A miss is a valid result.

## Inputs
The 30 published OSCILLIS checkpoints at step 300000: body A (3, 128, 128), genome G (9, 128, 128),
food F (128, 128), float64. World seed 442, zero light, per_channel transport, kappa 3, uptake 0.05,
threshold 0.3. Each is checked against its archive checksums, metadata and published identity.

| Seeds | Group | X (sensing off at the end) | Y (sensing on at the end) |
| --- | --- | --- | --- |
| 51..55 | reversal | control | switch (sensing off for the first 150000 steps) |
| 56..60 | pulse | never | always |
| 61..65 | density | normal_off | normal_on |

## Donors and scale
Donors are fixed by number: for recipient i, **all four other seeds of its group, same side**, as before.
Each gives a separate reading; values are never mixed. They test sensitivity to an unlucky pairing and are
not four independent replicates.

total(X) = `math.fsum` over the original float64 values. For each directed pair

    scale = total(recipient F) / total(donor F)

in binary64. It multiplies every donor value once, before the sensor computes anything. No clipping,
centering, offset or change of sensing gain. Every pair is kept whatever its scale. The recipient's food
reaches the signal only through this one total, never through its places.

## Cue
a = A summed over channels; any tie among its 16384 values stops the study. `order` is the stable argsort of
a in C order. The cue is `cue.ravel()[order] = scale * sort(donor F)[::-1]`, so the densest cell gets the
least. The donor's coordinates and body are not used.

Per donor, six arms in this order: `H` (aligned), `N` (-32, 0), `E` (0, 32), `S` (32, 0), `W` (0, -32),
`mean`. A shift is a periodic roll of the raw cue over axes (0, 1), before the food sensor computes its
features. In `mean`, each feature of the unshifted cue is replaced by its spatial average before the
controller. Gain is 10 in all six. After the four donors (ascending) comes one `blind` row: no features,
gain 0. 25 rows per state, seeds ascending, X before Y, 750 rows.

Matching the total also matches the average of the raw map. It does **not** match the size, spread or shape
of the sensor's features, which are nonlinear in the map.

## Meal
One arrival by the engine's `reintegrate` and one `react_stats` meal per row, on the recipient's unmodified
food. No diffusion, no second step. q = food eaten / food present; the scale never enters q. Tables use
percentage points (pp), 100 q. From the unrounded arrived total density z,
h = (1 - exp(-0.05 z)) z^2 / (z^2 + 0.3^2): packing U = mean(h), overlap V = sum((F - mean F) h) / sum(F),
each computed directly; U + V must equal q.

## Rule, unchanged
For one recipient and donor: A0 = q(H), Sbar = fsum(q(N), q(E), q(S), q(W)) / 4, M = q(mean), B = q(new
blind). From the pinned body mirror record of the same state: T = real food map, R = its mean signal, O = own
values in body order. p = 1e-6 as a fraction (0.0001 pp).

A donor **passes** if all three hold together, on unrounded fractions with no tolerance at the edges:

1. J = min(A0 - Sbar, A0 - M, A0 - B) > p
2. A0 - T >= -p
3. Sbar - M <= p

**Primary, Y only.** A recipient is a robust success if at least 3 of its 4 donors pass. Supported if at
least 12 of 15 recipients are robust successes **and** at least 3 of 5 in every group. Donor averages, a
best donor, counts of pairs, X, a subset, or the paired answer below cannot replace this. The counts describe
a finite panel with shared members, not independent trials. This is not an equivalence test.

**Paired answer, required beside the primary.** The unscaled decisions are rebuilt from that study's raw
fractions, with its own blind and the same T, by the same scoring function. They must give 41/60 pairs (5, 16,
20 by group) and 10/15 recipients (0, 5, 5) in Y, 0/60 in X, and 13/15 for own values, or the scorer stops.
Each of the 60 Y pairs is still passing, lost, rescued or still failing. Two descriptive summaries are fixed
now: a **gross majority rescue** is at least 10 of the 19 earlier failures; a **net majority improvement** is
rescues minus losses of at least 10 among the 60. Losses among the 41 passes are shown beside the rescues.
The same counts are given by group, donor and recipient; for recipients that passed or failed with their own
values (11 of 52 and 8 of 8 pairs failed unscaled); for recipients 51, 52, 54 and 53, 55; for donor 56 with
recipients 57 to 60; and for recipient 56. Per recipient: 0 to 4 donors, any, at least 3, all 4, before and
after. A change in these counts does not by itself show what the controller senses.

**Secondary, movement forecast.** The threshold-flow formula (`TF.forecast`), unfitted: each arm's
displacements against blind, weighted with the recipient's food and starting density. For Y, H minus the
average shift, computed per donor and then fsum/4, predicted against measured: passes if the mean absolute
error is strictly below that of predicting zero and at least 12 of 15 signs are right, both beyond 1e-12. The
displacements are already known; this does not forecast how the controller chooses them.

**Reported, none replaces the primary:** for every pair, all contrasts, which comparisons failed before and
after, and scaled minus unscaled for each level and contrast, in particular H, M and H - M; H against own
values and against each shift, west alone and the best shift; the same in X, separately; packing and overlap
of H against the average shift, mean signal, real map, own values and the unscaled H of the same pair; donor
means per recipient (fsum/4), then medians and ranges; scales, totals and the mean absolute gap between
sorted donor and recipient values before and after; Pearson correlation of each raw cue with the recipient's
food and body; distance of the nearest reading to an edge of the rule.

## What a result could mean
A pass: for these readings another seed's values at the recipient's total can stand in for its own. It would
not show that controllers read a body representation, ignore food statistics, never gain from their own scale,
navigate, or do better over time. These cues can still look like the recipient's food. A miss would not show
that own values are necessary. Matching the total neither excludes other kinds of signal strength nor
identifies shape as a cause. New and unscaled readings, pairs and histories are interdependent, and the
groups differ in more than one way.

## Validity
A failed check makes the readout **invalid**, not negative. Tolerance 1e-12, never widened.

Before any arrival: everything outside this folder equal to the base commit; pinned hashes of the two earlier
raw files, their forecasts, the operator and the identity list; settings, inputs, food values, package
versions, backend and core equal to the unscaled study; clean tree at the exact freeze commit, which adds
only the forecast file; sources equal to the frozen hashes. Every cue equal to a second recipe and to the
unscaled map times the scale, bit for bit, with the scaled donor values preserved and its fsum equal to the
recipient's to a relative error below 1e-12. Every unscaled map, state, food, donor and gain equal to the
matched row of the unscaled record. Every hash and forecast recomputed bit for bit; feature averages unchanged
by shifting; blind displacements equal to both earlier records; for both seed 51 states, the 20 spatial cues
give the engine's ordinary sensing displacements and blind ignores the cue. While forecasting, every arrival,
meal, step, rollout and diffusion function raises.

After: 750 rows in order, hashes equal to the freeze, finite, food total positive, q in [0, 1], no negative
density, relative mass error of arrival and of body plus food < 1e-12, U + V = q, all 30 blind arrivals
identical to and blind meals within 1e-12 of the earlier records, stored densities equal to row hashes. No
unscaled arm is measured again and no extra arrivals are made on the real states.

Hashes are SHA256 of C-order little-endian float64 bytes. `cue_sha256` is the scaled map, unshifted for
`mean`; `unscaled_cue_sha256` the same map before multiplication; `features_sha256` for `mean` the averaged
features; `donor_food_sha256` the original donor field. For blind all four, and `scale`, are null.

## Order and failure
1. This file, code, tests. 2. `frozen/predictions.json` alone. 3. `results/raw.json` and
`results/arrivals/{seed}{side}.npy` (arrived total density, `<f8`, (25, 128, 128), row order), unscored.
4. `results/score.json` and `REPORT.md`. Later fixes are added separately.

As before, forecast and meals do not fit safely in one process under the 145 s CPU limit. `--prepare` first
repeats the forecast at the freeze commit, checks it bit for bit and stores the displacements outside the
repository. No outcome exists at that point. `--measure` repeats the source, input, scale, cue and
displacement checks for all 750 rows and runs all arrivals in one process. Feature hashes are taken when
sensing in `--prepare` and carried over. It refuses to start after 70 s. A capture that fails after its first
arrival is kept and reported with its stage, not repeated.

Development used made-up fields only. `rehearse.py` runs both stages on 30 made-up states.

## Commands
From the repository root, one process on one CPU. `$PY` stands for

```sh
env -u PYTHONPATH OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1 JAX_PLATFORMS=cpu \
  JAX_ENABLE_X64=1 timeout -k 3s 150s taskset -c 0 prlimit --as=3000000000 --cpu=145 \
  uv run --offline --no-project --python 3.14.10 --with 'jax==0.12.1' --with 'numpy==2.5.5' python -B
```

```sh
$PY -m unittest discover -s study/scaled_donor -p 'test_*.py' -v
$PY study/scaled_donor/run_scaled.py --freeze
$PY study/scaled_donor/run_scaled.py --prepare FREEZE_SHA --cache /new/dir/outside/repo
$PY study/scaled_donor/run_scaled.py --measure FREEZE_SHA --cache /same/dir --stream /outside/repo/stream.jsonl
python3 -B study/scaled_donor/score.py            # standard library only; --check, --tables
```
