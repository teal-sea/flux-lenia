# Independent evidence check

`check.py` was written from the registered rules and the archive, before its author had seen the new runner,
its records or its results. It uses NumPy and the standard library. It does not import the runner, its scorer,
the engine or JAX, and it moves no matter. The Git, JSON and npy readers, the meal formula and the
commit-order checks are carried over from the earlier `scaled_donor` checker. The cue recipe, the ties to all
three earlier cells, the six-pair rule and the four-cell comparison are new.

## Run

From the repository root:

```sh
env -u PYTHONPATH OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1 \
  uv run --offline --no-project --python 3.14.10 --with 'numpy==2.5.5' \
  python -B study/donor_total/independent/check.py --repo /absolute/CHECKOUT --out /new/NEW.json
```

`CHECKOUT` is a clean checkout with full history back to `be63c0b2`, at the commit with the measurements or any
later one. `NEW.json` must be a new file outside it.

| Exit | Meaning |
| --- | --- |
| 0 | Valid evidence, whatever the answer. Read `aliases_to_investigate` too. |
| 1 | Invalid evidence. `failures` gives counts and examples, and there is no score. |
| 2 | Usage error, or the output path is not allowed. |

Tests, with the same `python -B`, one at a time:

```sh
python -B -m unittest discover -s study/donor_total/independent -p 'test_score.py' -v
python -B -m unittest discover -s study/donor_total/independent -p 'test_records.py' -v
python -B -m unittest discover -s study/donor_total/independent -p 'test_history.py' -v
python -B -m unittest study.donor_total.independent.test_cli.Valid study.donor_total.independent.test_cli.Inputs -v
python -B -m unittest study.donor_total.independent.test_cli.TamperedCues -v
python -B -m unittest study.donor_total.independent.test_cli.TamperedOutcomes -v
```

`test_cli.py` starts the real command on a throwaway repository. It uses the recorded bodies, food and
earlier rows, because the command reads them at the pinned base. All new movements and meals are invented, so
its printed counts are not results. It needs about 350 MB of temporary space.

## Cells

The first letter says whose sorted food values shape the cue, the second whose food total it has.

| | Recipient total | Donor total |
| --- | --- | --- |
| Recipient profile | `OO`, body_mirror `hist_*` | `OD`, this study |
| Donor profile | `DO`, scaled_donor | `DD`, donor_mirror |

`OO` is one reading per recipient, used for its four donors. The real map and its mean come from body_mirror.

## What must hold

- **Factor.** `scale` equals `fsum(donor F) / fsum(recipient F)` to the last bit. The reciprocal of the earlier
  rounded factor and a plain array sum are rejected where their bits differ.
- **Cue.** Factor times the recipient's own sorted values, least at its densest site. `unscaled_cue_sha256` is the
  recorded own-value map before the factor. The total matches the donor's and the `DD` cue's to under 1e-12.
  A wrong digest is compared with likely mistakes (another cell, wrong direction, scaled twice, clipped, another
  donor, history or body) and the match is named.
- **Earlier cells.** All `OO`, `DD` and `DO` rows have the same state and food, the right donor, factor, cue digest
  and gain, and meals that rebuild from their own stored arrivals to 1e-12.
- **Repeated digests.** A signal, movement or arrival recorded under two different sensed inputs is listed in
  `aliases_to_investigate` and does not fail. Two patterns do fail: all five spatial arms of a pair repeating one
  other source, and a mean arm equal to its own aligned arm.
- **Rows and meals.** 750 rows in order in both files, bound field by field. Fraction, packing and overlap rebuild
  from the arrivals and the recipient's food to 1e-12. Mass is kept, and no site gets more than its neighborhood held.
- **Transport identity.** Each frozen forecast equals the arrivals minus the blind ones, weighted by food times the
  starting uptake slope, over total food, to 1e-12.
- **Blind.** Movement, arrival and meal repeat all three earlier blind rows in all 30 states.
- **Order.** Source, forecasts alone, outcomes with 30 arrival files, then score and report. Records are written
  once, registered source is unchanged, and nothing outside the study changes except index pages.
- **Known counts.** The three earlier cells give 52, 41 and 47 passing Y pairs, none in X, the recorded group splits,
  and exactly the six registered targets as `DD` fail to `DO` pass.

## Output

- `score.primary`: how many of the six targets are lost, the answer in words, and per target the outcomes, failed
  inequalities, margins and changes in every cell. `failure_compared_with_DD` is same, overlapping or different.
- `score.specificity`: losses among the 46 other eligible pairs, and whether the losses are exactly the six.
- `score.robust_panel_secondary` and `score.forecast`: the two secondary checks.
- `score.sides.{X,Y}`: `cells`, `cross_tab` (letters in the order OO OD DD DO), `transitions` from `OO` to `OD` by
  group, donor, recipient and named set, `recipients`, `donor_mean` and `per_pair`.
- `per_pair[...].effects`: `D_own = OO - OD`, `D_donor = DO - DD` and their difference `interaction`, for the meal,
  packing and overlap. Positive means that returning to the recipient's total raises the number.
- `concordance` compares the signs of those changes. `flips` counts threshold crossings separately, because equal
  changes can cross in one profile and not in the other.
- `OD_H_minus`: meal, packing and overlap of the aligned arm against each reference.

`W` is the west copy, `shift_average` the average of four. Numbers are fractions; times 100 gives percentage
points. Changes within 1e-12 count as unresolved.

## Limits

This checks meals given arrivals, not that the engine computed those movements correctly. Features and
displacements are digests here. A wrong map sensed under a right label and carried through every file alike passes
unless it repeats an earlier cell. An exchange of outcomes after the freeze is caught only where the forecasts
differ by more than the tolerance: see `smallest_forecast_gap` and `swaps_the_transport_identity_may_miss`. Runner
gates are read as named true values, including roll invariance of feature averages and the seed 51 comparison with
ordinary sensing. Local commit order does not show that nothing was run unrecorded. The six targets were chosen
from earlier outcomes and donors recur, so the counts are not independent trials.
