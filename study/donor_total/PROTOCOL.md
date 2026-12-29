# Do borrowed totals alone break the six previously rescued swaps? Protocol

Written and committed with the runner, scorer, table generator and tests, before any forecast or
measurement with these cues. Local commit order is the only time evidence; this is not a public
preregistration. Base: local commit `be63c0b2fbcedbbdbdce18224eac1afb586e030d`, which contains the
[scaled donor study](../scaled_donor/README.md).

## Question
Two earlier studies gave a recipient's food sensor another seed's food values, laid out in the recipient's
body order. Multiplying them by one number, so that they add up to the recipient's own food total, turned six
failing swaps into passing ones and broke none. This study does the inverse. It keeps the recipient's **own**
values, which passed for all six, and multiplies them by one number so that they add up to the **donor's**
total. Does that alone make the same six fail?

This is a fixed-state, one-meal readout on 30 states used before. No world is evolved, nothing is fitted or
searched, and no earlier reading is taken again. The other three cells and the six cases were known when this
was written, and the six were picked because of their outcomes. This is a new intervention on known endpoints,
not a held-out sample. No language model is part of the dynamics. A miss is a valid result.

## Four cells
First letter: whose sorted values (the profile). Second letter: whose total. O recipient, D donor.

| Cell | Cue values | Source |
| --- | --- | --- |
| OO | own, at the own total | [body mirror](../body_mirror/README.md), `hist_*` |
| **OD** | **own, at the donor's total** | **this study, the only new cell** |
| DD | donor's, at the donor's total | [donor mirror](../donor_mirror/README.md) |
| DO | donor's, at the own total | [scaled donor](../scaled_donor/README.md) |

All four use the recipient's body order. OO does not depend on the donor: its one reading is compared with four
OD readings, and is not four experiments. All decisions are rebuilt from pinned raw fractions.

## Inputs
The 30 published OSCILLIS checkpoints at step 300000: body A (3, 128, 128), genome G (9, 128, 128), food F
(128, 128), float64. World seed 442, zero light, per_channel transport, kappa 3, uptake 0.05, threshold 0.3.
Each is checked against its archive checksums, metadata and published identity.

| Seeds | Group | X (sensing off at the end) | Y (sensing on at the end) |
| --- | --- | --- | --- |
| 51..55 | reversal | control | switch (sensing off for the first 150000 steps) |
| 56..60 | pulse | never | always |
| 61..65 | density | normal_off | normal_on |

Donors are fixed by number: for recipient i, **all four other seeds of its group, same side**, never mixed.
They test sensitivity to an unlucky pairing and are not four independent replicates.

## Scale and cue
total(X) = `math.fsum` over the original float64 values. For each directed pair

    scale = total(donor F) / total(recipient F)

divided once in binary64, not the reciprocal of the ratio used in the scaled donor study. The donor enters
only through this number; its identity and food hash are kept for audit.

a = A summed over channels; any tie among its 16384 values stops the study. `order` is the stable argsort of a
in C order. `own.ravel()[order] = sort(recipient F)[::-1]`, so the densest cell gets the least, and the cue is
`scale * own`. No clipping, centering, offset or change of sensing gain, even for values above 1. This keeps the
relative shape of the map up to rounding. It does not keep its size, its spread, or the sensor's features,
which are nonlinear in the map.

Per donor, six arms in this order: `H` (aligned), `N` (-32, 0), `E` (0, 32), `S` (32, 0), `W` (0, -32), `mean`.
A shift is a periodic roll of the raw cue over axes (0, 1), before the features are computed. In `mean`, each
feature of the unshifted cue is replaced by its spatial average before the controller. Gain is 10 in all six.
After the four donors (ascending) comes one `blind` row: no features, gain 0. 25 rows per state, seeds
ascending, X before Y, 750 rows.

## Meal
One arrival by the engine's `reintegrate` and one `react_stats` meal per row, on the recipient's unmodified
food. No diffusion, no second step. q = food eaten / recipient food present; the scale never enters q. Tables
use percentage points (pp), 100 q. From the unrounded arrived total density z,
h = (1 - exp(-0.05 z)) z^2 / (z^2 + 0.3^2): packing U = mean(h), overlap V = sum((F - mean F) h) / sum(F), each
computed directly; U + V must equal q.

## Rule, unchanged
In each cell, with its own aligned A0 = q(H), Sbar = fsum(q(N), q(E), q(S), q(W)) / 4, M = q(mean) and B = its
blind, and T = q(real food map) from the body mirror record. p = 1e-6 as a fraction (0.0001 pp). A pair
**passes** if all hold together, on unrounded fractions with no tolerance at the edges:

1. J = min(A0 - Sbar, A0 - M, A0 - B) > p
2. A0 - T >= -p
3. Sbar - M <= p

Written out, these are five elementary inequalities; every failed one is named.

**Primary, Y only.** The six fixed pairs, recipient<-donor: 51<-53, 52<-55, 54<-55, 57<-56, 58<-56, 60<-56. The
scorer first derives them again as exactly the pairs that failed in DD and passed in DO, and checks that all
passed in OO. k = how many of the six **fail** in OD. The claim that borrowed totals alone break the six is
supported only if **k = 6**. 1 to 5 is partial recurrence and misses the claim; 0 is no recurrence. No other
count, group, average or secondary can replace this. A lost joint pass is not the same as a smaller aligned
meal, and whether OD fails the same inequalities as DD is reported apart.

**Reported beside the primary, always.** Losses among the other 46 Y pairs that passed OO. The loss set equals
the six only at 6 of 6 **and** 0 of 46. Those 46 are also shown as the 18 other pairs of the six recipients,
as the 41 that passed and the 5 that failed in both DD and DO, for 59<-56, and for 56 as recipient. Gains among
the 8 pairs whose recipients (53, 55) failed OO are apart. The six are shown as three reversal pairs and three
pulse pairs, which all share donor 56. Starting margins differ and donors recur, so these are not independent
trials, not an equivalence test, and do not show that a history caused anything.

**Known counts that must be reproduced, or the scorer stops.** Y passes: OO 52 of 60 pairs (13 of 15
recipients); DD 41 (5, 16, 20 by group), with at least 3 of 4 donors in 10 recipients (0, 5, 5); DO 47
(8, 19, 20), recipients 12 (2, 5, 5); DD to DO six recovered, none lost. X: none in all three.

**Secondary, robustness of OD.** At least 3 of 4 donors pass in at least 12 of 15 recipients and at least 3 of
5 in every group, as in the earlier studies.

**Secondary, movement forecast.** The threshold-flow formula (`TF.forecast`), unfitted: each arm's
displacements against blind, weighted with the recipient's food and starting density. For Y, H minus the
average shift, per donor and then fsum/4, predicted against measured: passes if the mean absolute error is
strictly below that of predicting zero and at least 12 of 15 signs are right, both beyond 1e-12. The
displacements are already known; this does not forecast how the controller chooses them.

**Continuous effects, descriptive.** Returning to the recipient's total with the profile held:
own values OO - OD, donor values DO - DD, and own minus donor. For H, M, Sbar, H - Sbar, H - M, H - B, H - T,
Sbar - M, J, H against each shift and the best, and in packing and overlap. Signs use a deadband of 1e-12,
separate from p. For the six, the other 46 and the 8, the signs of the two effects are counted as same or
opposite and their sizes shown. Averages are over a recipient's donors first (fsum/4), then medians and ranges
over recipients. Also: packing and overlap of OD H against its average shift, mean signal, the real map, and
the aligned OO, DD and DO; totals, scales, the mean absolute gap between sorted OD and OO cue values; Pearson
correlation of the cue with the recipient's body and food; the nearest reading to an edge; any equal hashes
among different arms of a state; X, separately. Anything noticed after scoring is marked as such.

## What a result could mean
A changed scale also changes every local feature and absolute difference in the cue. Whatever the outcome, it
does not show that the controller computes a sum, senses a particular statistic or uses a representation. An
effect with one profile need not carry over to the other. Passes show that, for these readings, a rescaled own
map can stand in. They do not show that controllers read a body representation, ignore food statistics, never
gain from their own scale, navigate, or do better over time; the cue can still look like the recipient's food.
Failures would not show that the own total is necessary. Nothing here extends to other states or later meals.
The groups differ in more than one way.

## Validity
A failed check makes the readout **invalid**, not negative. Tolerance 1e-12, never widened.

Before any arrival: everything outside this folder equal to the base commit; pinned hashes of the raw files and
forecasts of all three earlier studies, the operator and the identity list; settings, inputs, totals, package
versions, backend and core equal to the scaled donor study; clean tree at the exact freeze commit, which adds
only the forecast file; sources equal to the frozen hashes. Every cue equal to a second recipe and to the own
map times the scale, bit for bit, nonnegative, its scaled own values preserved, its fsum equal to the donor's
total to a relative error below 1e-12. Every own map equal by hash to the recorded `hist_*` cue. State, food,
donor food and gain equal to the matched rows of the other cells. Every hash and forecast recomputed bit for
bit; feature averages unchanged by shifting; blind displacements equal to all three records; for both seed 51
states, the 20 spatial cues give the engine's ordinary sensing displacements and blind ignores the cue. While
forecasting, every arrival, meal, step, rollout and diffusion function raises.

After: 750 rows in order, hashes equal to the freeze, finite, food total positive and equal in all four cells,
q in [0, 1], no negative density, relative mass error of arrival and of body plus food < 1e-12, U + V = q, all
30 blind arrivals identical to and blind meals within 1e-12 of the earlier records, stored densities equal to
row hashes. No extra arrivals are made on the real states.

Hashes are SHA256 of C-order little-endian float64 bytes. `cue_sha256` is the scaled map, unshifted for `mean`;
`unscaled_cue_sha256` the same map before multiplication; `features_sha256` for `mean` the averaged features;
`donor_food_sha256` the original donor field. For blind all four, and `scale`, are null.

## Order and failure
1. This file, code, tests. 2. `frozen/predictions.json` alone. 3. `results/raw.json` and
`results/arrivals/{seed}{side}.npy` (arrived total density, `<f8`, (25, 128, 128), row order), unscored.
4. `results/score.json` and `REPORT.md`. Later fixes are added separately.

Forecast and meals do not fit safely in one process under the 145 s CPU limit. `--prepare` first repeats the
forecast at the freeze commit, checks it bit for bit and stores the displacements outside the repository. No
outcome exists at that point. `--measure` repeats the source, input, scale, cue and displacement checks for all
750 rows and runs all arrivals in one process. Feature hashes are taken when sensing in `--prepare` and carried
over. It refuses to start after 70 s. A capture that fails after its first arrival is kept and reported with its
stage, not repeated.

Development used made-up fields only. `rehearse.py` runs both stages on 30 made-up states.

## Commands
From the repository root, one process on one CPU. `$PY` stands for

```sh
env -u PYTHONPATH OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1 JAX_PLATFORMS=cpu \
  JAX_ENABLE_X64=1 timeout -k 3s 150s taskset -c 0 prlimit --as=3000000000 --cpu=145 \
  uv run --offline --no-project --python 3.14.10 --with 'jax==0.12.1' --with 'numpy==2.5.5' python -B
```

```sh
$PY -m unittest discover -s study/donor_total -p 'test_*.py' -v
$PY study/donor_total/run_total.py --freeze
$PY study/donor_total/run_total.py --prepare FREEZE_SHA --cache /new/dir/outside/repo
$PY study/donor_total/run_total.py --measure FREEZE_SHA --cache /same/dir --stream /outside/repo/stream.jsonl
python3 -B study/donor_total/score.py            # standard library only; --check, --tables
```
