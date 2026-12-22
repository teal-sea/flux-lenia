# Independent evidence check

`check.py` was written from the registered rules and the published archive, before its author had
seen the new runner, its records or its results. It uses NumPy and the standard library. It does
not import the runner, its scorer, the engine or JAX, and it moves no matter. The Git and JSON
reading helpers follow the earlier `cue_accuracy` checker.

## Run

From the repository root:

```sh
env -u PYTHONPATH OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1 \
  uv run --offline --no-project --python 3.14.10 --with 'numpy==2.5.5' \
  python -B study/body_mirror/independent/check.py --repo CHECKOUT --out NEW.json
```

`CHECKOUT` is a clean checkout with full history back to `83281062`. `NEW.json` must be a new file
outside it.

| Exit | Meaning |
| --- | --- |
| 0 | Valid evidence. The primary can be PASS or MISS; a miss is a result. |
| 1 | Invalid evidence. `failures` gives counts and examples, and there is no score. |
| 2 | Usage error, or the output path is not allowed. |

Tests, on invented bodies, food, movements and throwaway repositories (about 1.5 minutes):

```sh
python -B -m unittest discover -s study/body_mirror/independent -p 'test_records.py' -v
python -B -m unittest discover -s study/body_mirror/independent -p 'test_history.py' -v
```

## What must hold

- **Inputs.** Pinned files, checksums, labels and the 30 state digests are read at the base commit.
- **Cues.** Each arm's raw cue is rebuilt from the body density: `mirror` and `direct` never see
  food, `hist` sees only the sorted food values. All 16384 densities must differ. Every
  `cue_sha256` must match; a mean arm carries its unshifted map, blind carries none.
- **Rows.** 510 rows in the registered order in both files. State, food, gain, cue, feature and
  displacement entries agree between them. No two arms of a state share a feature or movement digest.
- **Meals.** Eaten fraction, packing and overlap are rebuilt from the saved arrival densities and
  the untouched food, to 1e-12. Body mass is kept to 1e-12 relative. No site receives more than
  its 3 by 3 neighborhood held, since every displacement is below one cell.
- **Transport identity.** Bilinear transport is linear in the mass. So the frozen forecast must
  equal the arrived densities, minus the blind ones, weighted by food times the uptake slope at the
  starting density. This is checked to 1e-12 for every arm. It exposes a swap of whole outcomes
  between two arms, which the digests and the meals alone would accept.
- **Known values.** The 90 native cells (true map, its mean, no sensing) equal the pinned earlier
  measurement to 1e-12.
- **Order.** Source, then forecasts alone, then outcomes with 30 arrival files, then score and
  report. Outcomes are written once. Source is unchanged from the protocol commit to the outcome
  commit, and nothing outside the study changes (top-level files are listed, not rejected).

## Output

`score.primary` is the registered decision. `score.families.{mirror,hist}.{X,Y}` holds the joint
rule, each of its parts, and every contrast per seed with medians, group medians and counts above
`p`, below `-p`, positive, negative and unresolved. `packing` and `overlap` split the same
contrasts. `A0` is the aligned cue, `W` the average moved copy, `M` its own mean, `B` no sensing,
`T` the true map, `R` its mean. `score.forecast` is the secondary prediction check. `states` lists
cue correlations with the body and with real food. `largest_errors` shows how close each numerical
check came to its limit. All differences are fractions; times 100 gives percentage points.

## Limits

Features and displacements are digests here, not recomputed. A label swap made before the freeze
and carried through movement, forecast and arrival alike would pass; that needs code review or the
engine. Runner gates are read as named true values. Local commit order does not show that nothing
was run unrecorded. A pass concerns one meal on these 30 states, not a learned body map or a
necessary mechanism.

## Change after the first run

The first committed version (`23114df6`) was written blind and needed no interface change: it
accepted the measured record as it stood. Comparing its output with the study's own score then
showed a naming fault in the checker. The aligned minus west contrast was stored as `A0_minus_W`,
over the aligned minus average-shift value of the same name. Decisions, components, `J`, the
packing and overlap parts and the forecast were computed separately and were not affected. The four
single-shift contrasts are now named `A0_minus_shift_N`, `_E`, `_S` and `_W`, with a test. No check,
tolerance or rule changed.
