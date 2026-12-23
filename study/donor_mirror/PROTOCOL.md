# Does the body-ordered food cue need this seed's own food values? Protocol

Written and committed with the runner, scorer, table generator and tests, before any forecast or
measurement with these cues. Local commit order is the only time evidence; this is not a public
preregistration. Base: local commit `fe95bd504e6b7857ad97c48f8140fac8547885c4`, which contains the
[body mirror study](../body_mirror/README.md).

## Question
In the body mirror study a cue made by laying out a state's **own** sorted food values in its body's
density order (densest cell gets the least) met a joint rule in 13 of 15 sensing-on states. A cue with
the same order but a **fixed** ladder of values met it in 10. Seeds 51, 52 and 54 made the difference;
53 and 55 failed both. So do the values have to come from this seed? Here the order still comes from
this body, but the values come from other seeds.

This is a fixed-state, one-meal readout on 30 states used before. No world is evolved, nothing is
fitted, no donor is chosen by outcome. The earlier results motivated the question and were known when
this was designed, so this is a new intervention on known endpoints, not a held-out sample. No language
model is part of the dynamics. A miss is a valid result.

## Inputs
The 30 published OSCILLIS checkpoints at step 300000: body A (3, 128, 128), genome G (9, 128, 128),
food F (128, 128), float64. World seed 442, zero light, per_channel transport, kappa 3, uptake 0.05,
threshold 0.3. Each is checked against its archive checksums, metadata and published identity.

| Seeds | Group | X (sensing off at the end) | Y (sensing on at the end) |
| --- | --- | --- | --- |
| 51..55 | reversal | control | switch (sensing off for the first 150000 steps) |
| 56..60 | pulse | never | always |
| 61..65 | density | normal_off | normal_on |

## Donors
The recipient supplies the body, genome, controller and the food that is eaten. For recipient seed i the
donors are **all four other seeds of its own group, same side**, fixed by number alone. Each donor gives
a separate reading; values are never mixed. The four readings share one recipient, and every state is
also a donor for four others. They test sensitivity to an unlucky pairing. They are not four independent
replicates. ("Foreign" food in the cue accuracy study was something else: the other side of the same
seed, rescaled.)

## Cue
a = A summed over channels; any tie among its 16384 values stops the study. Sort cells by a (stable, C
order). Assign the donor's sorted food values in reverse, so the densest cell gets the least. The donor's
coordinates and body are not used, and its values are not scaled, centered, matched or clipped. The
recipient's own food and genome are not used in making the cue.

Per donor, six arms in this order: `H` (aligned), `N` (-32, 0), `E` (0, 32), `S` (32, 0), `W` (0, -32),
`mean`. A shift is a periodic roll of the raw cue over axes (0, 1), before the ordinary food sensor
computes its features. In `mean`, each feature of the unshifted cue is replaced by its spatial average
before the controller. Sensing gain is 10 in all six. After the four donors (ascending seed) comes one
`blind` row: no features, gain 0. 25 rows per state, seeds ascending, X before Y, 750 rows.

## Meal
One arrival by the engine's `reintegrate` and one `react_stats` meal per row, on the recipient's
unmodified food. No diffusion, no second step. q = food eaten / food present. Tables use percentage
points (pp), 100 q. From the unrounded arrived total density z, h = (1 - exp(-0.05 z)) z^2 / (z^2 + 0.3^2):
packing U = mean(h), overlap V = sum((F - mean F) h) / sum(F), each computed directly; U + V must equal q.

## Rule
For one recipient and one donor: A0 = q(H), Sbar = fsum(q(N), q(E), q(S), q(W)) / 4, M = q(mean),
B = q(new blind). From the pinned earlier record of the same state: T = real food map, R = its mean
signal, O = own values in body order. p = 1e-6 as a fraction (0.0001 pp).

A donor **passes** if all three hold together, on unrounded fractions with no tolerance at the edges:

1. J = min(A0 - Sbar, A0 - M, A0 - B) > p
2. A0 - T >= -p
3. Sbar - M <= p

**Primary, Y only.** A recipient is a robust success if at least 3 of its 4 donors pass. Supported if at
least 12 of 15 recipients are robust successes **and** at least 3 of 5 in every group. Donor averages, a
best donor, counts of donor pairs, X, or a subset cannot replace this. The counts describe a finite panel
with shared members, not independent trials, and this is not an equivalence test.

**Secondary, movement forecast.** The earlier threshold-flow formula (`TF.forecast`), unfitted: each
arm's displacements against blind, weighted with the recipient's food and starting density. For Y, the
donor average of H minus average shift, predicted against measured: passes if the mean absolute error is
strictly below that of predicting zero and at least 12 of 15 signs are right, both beyond 1e-12. It uses
displacements that are already known; it does not forecast how the controller chooses them.

**Reported, none replaces the primary:** every donor's parts and contrasts; counts 0 to 4, all four, any;
the same rule in X; aligned minus each shift (`shift_west` is west alone, `average_shift` the average of
four) and minus the best shift; T - R, T - B, M - B, Sbar - B; robust successes where the real map itself
helps (T - R > p and T - B > p); changes from the earlier own-value and fixed-value decisions, rebuilt from
the earlier raw file with its own blind, with seeds 51 to 55 shown; A0 - O and (A0 - M) minus the same
quantity with own values, how often A0 - O >= -p, and how many recipients have at least 3 donors that
both pass and meet that; packing and overlap for four contrasts; Pearson correlation of each raw cue with
the recipient's food and body; means of donor and recipient food and the mean absolute gap between their
sorted values. Recipient values are fsum/4 over donors, then medians and ranges over recipients. Food
values of different seeds may be very similar, which would make this an easy substitution.

## What a result could mean
A pass: for these readings another seed's values, in this body's order, can stand in for the seed's own.
It would not show that controllers read a body representation, ignore food statistics, never gain from
their own scale, navigate, or do better over time. These cues can still look like the recipient's food. A
miss would not show that own values are necessary. The groups differ in more than one way.

## Validity
A failed check makes the readout **invalid**, not negative. Tolerance 1e-12, never widened.

Before any arrival: everything outside this folder equal to the base commit; pinned hashes of the earlier
raw file, its forecasts, the runner and the identity list; settings; clean tree at the exact freeze commit,
which adds only the forecast file; sources equal to the frozen hashes; every cue equal to a second recipe
and holding exactly the donor's values; every food, cue, feature and displacement hash and every forecast
recomputed bit for bit; feature averages unchanged by shifting; blind displacements equal to the earlier
record; for both seed 51 states, the 20 spatial cues give the engine's ordinary sensing displacements and
blind ignores the cue. While forecasting, every arrival, meal, step, rollout and diffusion function raises.

After: 750 rows in order, hashes equal to the freeze, finite, food total positive, q in [0, 1], no negative
density, relative mass error of arrival and of body plus food < 1e-12, U + V = q, all 30 blind arrivals
identical to and blind meals within 1e-12 of the earlier record, stored densities equal to row hashes.
No extra arrivals are made on the real states; translation and similar checks use made-up fields.

Hashes are SHA256 of C-order little-endian float64 bytes. `cue_sha256` for `mean` is the unshifted map,
`features_sha256` the averaged features. For blind, cue, features and donor food are null.

## Order and failure
1. This file, code, tests. 2. `frozen/predictions.json` alone. 3. `results/raw.json` and
`results/arrivals/{seed}{side}.npy` (arrived total density, `<f8`, (25, 128, 128), row order), unscored.
4. `results/score.json` and `REPORT.md`. Later fixes are added separately.

The full forecast plus 750 meals do not fit safely under the 145 s CPU limit used here. So `--prepare`
first repeats the forecast at the freeze commit, checks it bit for bit and stores the displacements
outside the repository. No outcome exists at that point. `--measure` then repeats the source, input, cue
and displacement checks for all 750 rows and runs all arrivals in one process. Feature hashes are taken when
sensing in `--prepare` and carried over. It refuses to start after 70 s. A capture that fails after its
first arrival is kept and reported with its stage, not repeated.

Development used made-up fields only. `rehearse.py` runs both stages on 30 made-up states.

## Commands
From the repository root, one process on one CPU. `$PY` stands for

```sh
env -u PYTHONPATH OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1 JAX_PLATFORMS=cpu \
  JAX_ENABLE_X64=1 timeout -k 3s 150s taskset -c 0 prlimit --as=3000000000 --cpu=145 \
  uv run --offline --no-project --python 3.14.10 --with 'jax==0.12.1' --with 'numpy==2.5.5' python -B
```

```sh
$PY -m unittest discover -s study/donor_mirror -p 'test_*.py' -v
$PY study/donor_mirror/run_donor.py --freeze
$PY study/donor_mirror/run_donor.py --prepare FREEZE_SHA --cache /new/dir/outside/repo
$PY study/donor_mirror/run_donor.py --measure FREEZE_SHA --cache /same/dir --stream /outside/repo/stream.jsonl
python3 -B study/donor_mirror/score.py            # standard library only; --check, --tables
```
