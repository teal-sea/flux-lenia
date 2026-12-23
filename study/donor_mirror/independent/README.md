# Independent evidence check

`check.py` was written from the registered rules and the published archive, before its author had
seen the new runner, its records or its results. It uses NumPy and the standard library. It does
not import the runner, its scorer, the engine or JAX, and it moves no matter. The Git, JSON and npy
readers, the meal formula and the neighborhood bound are carried over from the earlier `body_mirror`
checker. The donor recipe, the nested rule and the row design are new.

## Run

From the repository root:

```sh
env -u PYTHONPATH OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1 \
  uv run --offline --no-project --python 3.14.10 --with 'numpy==2.5.5' \
  python -B study/donor_mirror/independent/check.py --repo /absolute/CHECKOUT --out /new/NEW.json
```

`CHECKOUT` is a clean checkout with full history back to `fe95bd50`, at the commit with the
measurements or any later one. `NEW.json` must be a new file outside it.

| Exit | Meaning |
| --- | --- |
| 0 | Valid evidence. The primary can be PASS or MISS; a miss is a result. |
| 1 | Invalid evidence. `failures` gives counts and examples, and there is no score. |
| 2 | Usage error, or the output path is not allowed. |

Tests, with the same `python -B`, run one file at a time (about two minutes together):

```sh
python -B -m unittest discover -s study/donor_mirror/independent -p 'test_records.py' -v
python -B -m unittest discover -s study/donor_mirror/independent -p 'test_history.py' -v
python -B -m unittest discover -s study/donor_mirror/independent -p 'test_cli.py' -v
```

`test_cli.py` starts the real command as a separate process on a throwaway repository. It uses the
published bodies, food and earlier blind row, because the command reads them at the pinned base. All
other movements and meals are invented. Its printed counts are not results. It needs about 250 MB of
temporary space.

## What must hold

- **Inputs.** Pinned files, checksums, labels and the 30 state digests are read at the base commit.
  As a calibration, the donor recipe applied to each recipient's own food values must give the
  published `hist_H` cue digest in all 30 states.
- **Cues.** For each of the four other seeds in the group, same side, the donor's raw sorted food
  values go to the recipient's sites, least at the densest. Nothing is scaled. The recipient's food
  is not an input. All 16384 densities must differ. A mean arm carries its unshifted map, blind none.
  A wrong digest is compared with likely mistakes (scaled values, own values, other history, another
  donor, donor's places, reversed order) and the match is named in the failure text.
- **Rows.** 750 rows in the registered order in both files, 25 per state. Identity, donor, gain,
  cue, feature and displacement entries agree between them. No two arms of a state share a feature
  or movement digest, except two donors' mean arms, which may be nearly equal; that is listed.
- **Meals.** Eaten fraction, packing and overlap are rebuilt from the saved arrival densities and
  the recipient's food, to 1e-12. Body mass is kept to 1e-12 relative. No site receives more than
  its 3 by 3 neighborhood held.
- **Transport identity.** Bilinear transport is linear in the mass. So each frozen forecast must
  equal the arrived densities, minus the blind ones, weighted by recipient food times the uptake
  slope at the starting density, over total food, to 1e-12.
- **Earlier blind row.** Displacement digest, arrival digest and meal repeat in all 30 states.
- **Order.** Source, then forecasts alone, then `raw.json` with 30 arrival files and nothing else,
  each committed directly on the one before; score and report only later. Records are written once.
  Nothing outside the study changes, except top-level files and `study/README.md`, which are listed.

## Output

`score.primary` is the registered decision: in Y, recipients where at least 3 of 4 donors each pass
the whole rule, at least 12 of 15 and at least 3 of 5 in every group. `score.sides.{X,Y}` holds:

- `counts`, `recipients_by_count`, `all_four`, `any`: how many donors passed per recipient.
- `donor_level`: each yes or no question over the 60 pairs, and recipients where at least 3 of 4
  donors say yes. Joint questions are asked of the same donor. Beating the true map, being within
  `p` of it, and passing the rule are separate entries.
- `donor_level_signs`, `donor_mean_summary`: signs over pairs; medians and ranges over recipients of
  four-donor means, for the meal, `packing` and `overlap`.
- `transitions`, `earlier`, `watched_seeds`: comparison with the own-value and fixed-ladder
  decisions, rebuilt from the earlier raw rows with the earlier blind.
- `per_recipient`: all levels, contrasts, conditions and near-threshold flags per donor.

`A0` is the aligned donor cue, `M` its mean, `B` new blind, `T` the true map, `R` its mean, `O` the
recipient's own values in body order. In `levels`, `W` is the **west** copy and `shift_average` the
average of the four copies. Contrasts are spelled out: `A0_minus_shift_west`,
`A0_minus_shift_average`. All differences are fractions; times 100 gives percentage points.

`score.forecast` is the secondary prediction check. `states` lists cue correlations with body and
recipient food and the gap between sorted food values. `largest_errors` shows how close each
numerical check came to its limit. `rebuilt_meals_give_the_same_decisions` repeats all decisions with
the rebuilt meals. It is reported and does not by itself make evidence invalid.

## Limits

This checks meals given arrivals, not that the engine computed those movements correctly. Features
and displacements are digests here, not recomputed. A label swap made before the freeze and carried
through features, movement, forecast and arrival alike would pass; that needs code review or the
engine. An exchange of whole outcomes after the freeze is caught only where the two forecasts differ
by more than the tolerance: see `smallest_forecast_gap` and `swaps_the_transport_identity_may_miss`.
Donors with similar food values, their mean arms above all, can come close. Runner gates are read as
named true values. Local commit order does not show that nothing was run unrecorded. The 60 pairs
reuse five states per group and are not independent trials.
