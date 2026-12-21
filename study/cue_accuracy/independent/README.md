# Independent evidence check

`check.py` decides whether the study's records are usable and recomputes every readout from
them. It uses the published inputs, Git and the two record files. It does not import the
runner, the engine or JAX, and it measures nothing.

## Run

From the repository root, with NumPy only:

```sh
env -u PYTHONPATH OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1 \
  uv run --offline --no-project --python 3.14.10 --with 'numpy==2.5.5' \
  python -B study/cue_accuracy/independent/check.py --repo CHECKOUT --out NEW.json
```

`CHECKOUT` is the finished checkout with `frozen/predictions.json` and `results/raw.json`
committed and full history back to the published base `d0d1a801`. `NEW.json` must not exist.

| Exit | Meaning |
| --- | --- |
| 0 | Valid evidence. The primary answer can be PASS or MISS; a miss is a result. |
| 1 | Invalid evidence. `failures` gives counts and examples, and there is no score. |
| 2 | Usage error, or the output path already exists. |

Tests (invented records in throwaway repositories, about two minutes):

```sh
python -B -m unittest discover -s study/cue_accuracy/independent -p 'test_*.py' -v
```

## What must hold

- **Inputs.** Published raw file, genome, engine files, readout settings, checksums, labels and
  30 distinct state digests are rebuilt from the published commit.
- **Records.** Exactly 1650 rows in each file, 55 per state. No duplicate JSON keys, booleans or
  floats as seeds, missing fields or non-finite numbers. State digest and digest of the shifted,
  normalized edible map are recomputed per row.
- **Physics limits.** Mass drift below 1e-12, fraction in [0, 1], eaten / total = fraction,
  packing + overlap = fraction, native home values equal to the published unrounded ones, all
  to 1e-12. The native forecast must equal the published one and blind forecasts must be zero.
- **Record mix-ups.** Packing depends only on motion, and motion only on the cue. So packing
  must agree over edible positions, between home and own cues, and over all blind cells.
  Different spatial cues may not have bit-identical packing.
- **Order.** Source is committed before the forecasts, forecasts before the outcome, each file
  exactly once. Tracked source is unchanged from forecast to outcome, and nothing outside the
  study differs from the published base at those commits. Later changes are listed.

## Reading the score

- `D` is truthful minus wrong cues. `J` is the smallest of `D`, truthful minus mean cue and
  truthful minus blind. The primary asks for `J` > 1e-6 in Y with the foreign map, in at least
  12 of 15 seeds and 3 of 5 in every group.
- Each contrast has `_packing` and `_overlap` parts. Packing cancels in `D` for shifted sources.
  It does **not** cancel against the mean cue or blind, or anywhere at home. A gain over blind
  that is all packing is not a gain from knowing where food is.
- `history.within_donor` compares Y and X on the same food pattern. Its mean equals the average
  of the own and foreign Y minus X differences by algebra, so it adds no separate support. Look
  at whether `Y_pattern` and `X_pattern` agree. `pattern_effect` and `own_map_advantage` split
  the rest into an easier map and a body/map match.
- `map_correlations` shows how similar the shifted maps are. They are not independent maps.

## Limits

Forecasts, arrivals and new outcomes are not recomputed, since that needs the engine. Swapping
two cue labels consistently across all foreign cells cannot be seen from the required fields;
if rows carry `cue_sha256`, `cue_digest_advisory` compares it. Runner gates are only checked as
named true values. Git shows commit order, not that nothing was run without being recorded.
