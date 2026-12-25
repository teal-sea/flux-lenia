# Independent check of the long body-map run

A second implementation that reads the run files, replays parts of them and scores them again.
It uses NumPy and the standard library only. It does not import the engine or the runner, and it
was written without reading the runner.

## What it checks

For every world (seeds 51 to 65, or outside worlds) and every one of the six copies
(`food`, `live`, `frozen`, `flat`, `blind`, `twin`):

- **Files.** All arrays present, with the stated types and shapes, finite, uncompressed, no
  pickle, on the recorded step grid. No negative density. The meta fields, the start digests
  including the twin's perturbed start), every gate true and the run marked complete. One
  exception: with `--outside`, on a seed outside 51 to 65, when the meta says `practice` is
  true, the gates `first_meal`, `step0_map` and `sources_equal_manifest` may instead hold the
  exact string "not applicable". Source
  hashes are compared for the listed files that exist in the checkout.
- **Start.** For test worlds, the published archive checksums and state digest, then the one
  published meal: `food`, `live`, `frozen`, `flat` and `blind` must give the published fractions
  within 1e-12 and the first body map must have the published digest.
- **Books.** Body and food totals balance with eaten and decayed over every 100 steps (1e-9
  relative), their sum is conserved (1e-10), and at each of the first 100 steps the decayed
  amount is 5e-4 of the arrived body (1e-12).
- **First 20 steps.** Replayed from the start with the copy's own rule and compared with
  `first_eaten`, `first_decayed`, `first_food`, `a20` and `F20` (1e-9).
- **Last 20 steps,** where the late state is stored: replayed and compared with the end state.
  `A_end` and `F_end` must agree within 1e-9 in every cell. `G_end` must agree within 1e-9 in
  cells with body: those where the replayed end density, summed over the three channels, is
  above 1e-6. In nearly empty cells the genome is a ratio of two tiny numbers, so a harmless
  rounding difference can grow past 1e-9 over a long run. The difference over all cells is
  still reported (`G_end`, with a note when above 1e-9) and is not a fault. `live` is also replayed with the frozen rule and `frozen` with the live rule, and the
  report says how much larger that error is, so you can see whether the test can tell them apart.
- **Scores.** `left`, `held`, fed, stays, stands in, the three controls, all reported counts,
  the time course and the first 20 meals are recomputed from the raw arrays. With `--score`,
  values are matched by field name (key order and words such as "worlds" or "copies" are
  ignored). Fields that cannot be matched are listed and were not checked.

A failed check makes the result invalid and the exit code 1. Whether the primary question
passes or misses does not change the exit code.

## What it cannot check

- The constants (controller weights, ring kernels, repulsion kernel, settings) were exported from
  the published engine into `engine_constants.npz`. A wrong export would not be caught by itself,
  although the published meals would then be unlikely to agree.
- Between the recorded points the middle of the run is checked only through conservation and
  bookkeeping. The first and last 20 steps are replayed; the rest is not.
- Worlds other than 51, 56, 61 and the outside worlds store no late state, so their end state is
  checked for books and summaries but not replayed.
- The NumPy step was compared with published engine results for one step only (60 meal fractions,
  and 75 stored bodies after transport that agree to within 5e-15). Over 20 steps it has only been
  compared with itself on the machine it was written on. A small arithmetic difference between the engine and NumPy that
  grew past 1e-9 would show up as a replay fault, not as a silent pass.
- `held` at intermediate times is read from the record. Only the first and last values are
  recomputed, because stored frames are rounded to float32.

## Readings of the rules where the wording left room

- A study verdict needs all 15 test worlds. Partial and outside sets report counts only.
- An invalid world is neither a hit nor a miss. A count is decided only if it comes out the same
  whichever way the invalid worlds would have gone, otherwise it is "undetermined".
- If control C1 fails the verdicts are "not testable", and C1 is applied before C2.
- "Relative" in the books means relative to the total that the book is about.
- The field tolerance is absolute.
- Late states stored for other seeds are noted and replayed, not counted as a fault.

## Changes made after the first version

The "not applicable" gates and the body mask for `G_end` were added after short practice runs
only. Both were committed before the checker's author opened any long-run result. No rule,
count, threshold or tolerance value changed.

## Commands

From the repository root, with NumPy 2.5.5.

```
# one-step calibration on the 15 published states
python -B study/live_body_map/independent/calibrate.py --repo . --out calibration.json

# full check; NEW.json must not exist
python -B study/live_body_map/independent/check.py --repo . --runs RUNS --out NEW.json --score SCORE.json

# the same in two parts. Use this under a time limit of 280 seconds: a full run is estimated at
# 240 to 270 seconds on one core, and each part at about 120 to 150
python -B study/live_body_map/independent/check.py --repo . --runs RUNS --seeds 51-57 --out part1.json
python -B study/live_body_map/independent/check.py --repo . --runs RUNS --seeds 58-65 --out part2.json
python -B study/live_body_map/independent/check.py --merge part1.json part2.json --out NEW.json --score SCORE.json

# outside worlds (starts in STARTS/SEED/spatial.npz), and a short practice run of one
python -B study/live_body_map/independent/practice.py --outside STARTS --seeds 66 --steps 300 --out PRACTICE
python -B study/live_body_map/independent/check.py --repo . --runs PRACTICE --outside STARTS --out NEW.json

# tests
python -B -m unittest discover -s study/live_body_map/independent
```

`test_check.py` uses the folders in `LIVE_BODY_PRACTICE` and `LIVE_BODY_OUTSIDE` if both are
set; otherwise it makes a 100-step run from a synthetic start, which takes longer. Practice runs
are refused on seeds 51 to 65. Practice numbers test the plumbing and are never evidence.
