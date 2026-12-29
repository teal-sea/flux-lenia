# Independent check of the gradual body map study

A second implementation, written from the study contract and the engine sources, that shares no code
with the runner or its scorer. NumPy and the standard library only, float64, no JAX.

## Files

- `replay.py`: one world step, the fixed-range body map, the sliding schedule and the genome mask.
- `rules.py`: the decision rules, the `gradual-body-map-score/1` schema, the paired comparison with
  the sudden 32-cell jump, and score comparison.
- `check.py`: reads run directories, checks them, replays them and recomputes the score.
- `calibrate.py`: compares the replay with published map checksums and first meals.
- `test_replay.py`, `test_rules.py`, `test_check.py`: unit tests.

## Use

    python -B study/gradual_body_map/independent/calibrate.py --repo . --out NEW.json
    python -B study/gradual_body_map/independent/check.py --repo . --runs DIR --out NEW.json \
        [--score SCORE.json] [--seeds 56-60] [--outside DIR]
    python -B study/gradual_body_map/independent/check.py --merge PART1.json PART2.json --out NEW.json \
        [--score SCORE.json]
    python -B -m unittest discover -s study/gradual_body_map/independent

Output files must not exist yet. The exit status is 0 only if every complete world is valid and a
supplied score agrees. Scores are compared exactly, except floats, which may differ by 1e-12
(relative above 1) because the two sides compute rank correlations separately.

## What is replayed

- Steps 1 to 20 of all six copies of every world.
- On seeds 56, 61 and practice worlds: the 20 steps around the stage advance, with proof that a stuck
  or early schedule does not explain them, and the last 20 steps, with proof that the opposite
  direction's map does not explain them.

## Limits

- Steps between the replay windows are not recomputed. They are covered by the stored totals
  (conservation and food bookkeeping) only.
- `held_home`, `held_target` and `held_current` are recomputed at step 0 and at the last step.
  Intermediate values are taken from the run: the stored frames are single precision and lose the
  ranks of near-empty cells.
- The smallest density over all steps and the single-step decay law are the runner's recorded gates.
  The checker sees stored states and replayed steps.
- Source checksums are compared with the files and frozen manifest present in the checkout. Missing
  ones are listed in the world's notes as not verified.
- Genome differences are judged per component `g` where channel `g // 3` has body (more than 1e-6).
  The largest difference over the whole grid is reported for information.
- The rank correlations use the starting total body density, with average ranks for ties.
