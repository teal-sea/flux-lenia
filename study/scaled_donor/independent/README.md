# Independent evidence check

`check.py` was written from the registered rules and the archive, before its author had seen the new
runner, its records or its results. It uses NumPy and the standard library. It does not import the
runner, its scorer, the engine or JAX, and it moves no matter. The Git, JSON and npy readers, the meal
formula and the single-pair rule are carried over from the earlier `donor_mirror` checker. The total
matching, the ties to the earlier unscaled rows and the paired answer are new.

## Run

From the repository root:

```sh
env -u PYTHONPATH OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1 \
  uv run --offline --no-project --python 3.14.10 --with 'numpy==2.5.5' \
  python -B study/scaled_donor/independent/check.py --repo /absolute/CHECKOUT --out /new/NEW.json
```

`CHECKOUT` is a clean checkout with full history back to `e0ba1817`, at the commit with the
measurements or any later one. `NEW.json` must be a new file outside it.

| Exit | Meaning |
| --- | --- |
| 0 | Valid evidence. The primary can be PASS or MISS; a miss is a result. |
| 1 | Invalid evidence. `failures` gives counts and examples, and there is no score. |
| 2 | Usage error, or the output path is not allowed. |

Tests, with the same `python -B`, one file at a time (about four minutes together):

```sh
python -B -m unittest discover -s study/scaled_donor/independent -p 'test_records.py' -v
python -B -m unittest discover -s study/scaled_donor/independent -p 'test_history.py' -v
python -B -m unittest discover -s study/scaled_donor/independent -p 'test_cli.py' -v
```

`test_cli.py` starts the real command as a separate process on a throwaway repository. It uses the
recorded bodies, food and earlier rows, because the command reads them at the pinned base. All new
movements and meals are invented. Its printed counts are not results. It needs about 350 MB of
temporary space.

## What must hold

- **Inputs.** Pinned files, checksums, labels and the 30 state digests are read at the base commit.
  Each recipient's own values, unscaled, must give its recorded `hist_H` cue digest.
- **Factor.** For each directed pair, `scale` must equal `fsum(recipient F) / fsum(donor F)` to the last
  bit. A plain array sum often differs in the last bits and is rejected.
- **Cues.** Factor times the donor's sorted values, least at the recipient's densest site. All 16384
  densities must differ. The cue total matches the recipient's to under 1e-12 relative, and every
  value is the unscaled map times the factor. A wrong digest is compared with likely mistakes (not
  scaled, inverted, scaled twice, clipped, matched spread or maximum, own values, another donor or
  history) and the match is named.
- **Earlier unscaled rows.** The recorded row of the same recipient, side, donor and arm must have the same
  state, foods and gain and the digest of the unscaled cue. Its meal is rebuilt from its own arrival.
- **Reuse.** A new H, N, E, S or W arm may not repeat a feature, movement or arrival digest recorded
  earlier for that state. This catches a scaled label on unscaled or own-value motion. Repeats in a
  mean arm are only listed. No movement or arrival may be shared by two states.
- **Rows.** 750 rows in the registered order in both files, bound to each other field by field.
- **Meals.** Eaten fraction, packing and overlap are rebuilt from the saved arrival densities and the
  recipient's food, to 1e-12. Mass is kept to under 1e-12 relative. No site receives more than its 3 by 3
  neighborhood held.
- **Transport identity.** Bilinear transport is linear in the mass. So each frozen forecast must
  equal the arrived densities, minus the blind ones, weighted by recipient food times the uptake
  slope at the starting density, over total food, to 1e-12.
- **Blind.** Movement digest, arrival digest and meal repeat both earlier blind rows in all 30 states.
- **Order.** Source, then forecasts alone, then `raw.json` with 30 arrival files and nothing else,
  each committed directly on the one before; score and report only later. Records are written once.
  The protocol and Python files present before the forecast stay unchanged up to HEAD. Nothing outside
  the study changes, except top-level files and `study/README.md`, which are listed.
- **Runtime.** `provenance` and `source_sha256`, where given in the earlier study's format, must agree with
  it and with Git. If absent, `runtime` says so; it is not a failure.
- **Known counts.** The unscaled and own-value decisions, recomputed from raw fractions, must come to the
  recorded 41/60, 10/15, 0/60 in X and 13/15, with the same group and own-value splits.

## Output

`score.primary` is the registered decision: in Y, recipients where at least 3 of 4 donors each pass
the whole rule, at least 12 of 15 and at least 3 of 5 in every group. `score.sides.{X,Y}` has the counts,
components, signs, donor-averaged medians and ranges, packing and overlap parts, and the comparison with
the own-value and fixed-ladder decisions.

`score.paired.{X,Y}` compares each pair before (unscaled) and after (scaled). It cannot change the primary.

- `all`, `by_group`, `by_donor`, `by_recipient`, `own_values_passed`, `own_values_failed`, `named`: still
  passing, lost, rescued, still failing, and net. `lists` names the pairs as `[recipient, donor]`.
- `majority` (Y only): rescues of at least 10, and rescues minus losses of at least 10.
- `recipients`: any, robust (3 of 4) and unanimous, before and after, with who was kept, lost or gained.
- `per_pair["57<-60"]`: levels, contrasts, failed conditions and what set J, before and after, and the
  `change` in each for the meal, `packing` and `overlap`. `change.packing.A0` is scaled H minus unscaled H.
- `donor_mean_change`: change averaged over four donors, then median and range over recipients.

`A0` is the aligned donor cue, `M` its mean, `B` blind, `T` the true map, `R` its mean, `O` the recipient's
own values in body order. In `levels`, `W` is the **west** copy and `shift_average` the average of four.
All differences are fractions; times 100 gives percentage points.

`score.forecast` is the secondary prediction check. `states` and `signal_summary` give per pair the factor,
both totals, the gap between sorted values before and after, cue correlations, and how much of the body
arrived elsewhere than in the unscaled reading. `largest_errors` shows how close each numerical check came
to its limit. `rebuilt_meals_give_the_same_decisions` and `decisions_that_change_in_exact_arithmetic` are
reported and do not by themselves make evidence invalid.

## Limits

This checks meals given arrivals, not that the engine computed those movements correctly. Features and
displacements are digests here, not recomputed. A wrong map sensed under a right label and carried through
features, movement, forecast and arrival alike passes, unless it repeats an earlier recorded digest. That
needs code review or the engine. An exchange of whole outcomes after the freeze is caught only where the two
forecasts differ by more than the tolerance: see `smallest_forecast_gap` and
`swaps_the_transport_identity_may_miss`. With matched totals, two donors' mean arms can be especially close.
Runner gates are read as named true values. Local commit order does not show that nothing was run
unrecorded. The 60 pairs reuse five states per group and are not independent trials. Matching the total
matches the mean of the raw cue, not the size, spread or shape of the sensed features.
