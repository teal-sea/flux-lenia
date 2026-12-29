# Independent check of the loop body map study

A second implementation written from the study contract, sharing no code with the runner or its
scorer. NumPy and the standard library only, float64.

## Files

- `replay.py`: one world step, the fixed body map and the two loop schedules.
- `rules.py`: rank correlations, waypoint and study rules, the score schema and score comparison.
- `check.py`: reads run directories, checks them, replays them and recomputes the score.
- `calibrate.py`: compares the replay with published records.
- `engine_constants.npz`: a byte copy of `study/live_body_map/independent/engine_constants.npz`
  (SHA-256 pinned in `replay.py`).
- `test_replay.py`, `test_rules.py`, `test_check.py`: unit tests.

## Use

From the repository root:

    python -B study/loop_body_map/independent/calibrate.py --repo . --out NEW.json
    python -B study/loop_body_map/independent/check.py --runs DIR --seeds 101-103 --out P1.json
    python -B study/loop_body_map/independent/check.py --merge P1.json P2.json P3.json P4.json \
        --score SCORE.json --out NEW.json
    python -B -m pytest study/loop_body_map/independent

`--practice` selects the short plan and seed 99. Output files must not exist yet. The exit status is
0 only if every requested world is complete and valid and a supplied score agrees. One world takes
about a minute on one core, so check the ten worlds in parts and merge them. A part run compares only
its own world entries with a supplied score; the merge compares the whole score.

Each entry of `worlds` in the output has `status` (`valid`, `invalid` or `incomplete`), `failures`,
replay errors, control differences and the recomputed world score. `score` is the recomputed study
score. Invalid and incomplete worlds are listed separately and are left out of the score.

## What is replayed

Twenty steps at a time: the end of maturation, the start of every copy, the first turn and the step
onto home of both loops, and the end of every copy. Each has controls with the wrong map or schedule
that must not reproduce the saved state. `A` and `F` must agree to 1e-9. The genome field is compared
where some channel holds more than 1e-4 of body, to 5e-8. In practice runs, where creatures are
barely matured, a control only has to differ by more than 1e-9; the output records whether it also
met the real threshold.

## Calibration and limits

- The fixed body map reproduces all 30 published map digests bit for bit, and one step reproduces
  their published first meals.
- No saved pair of states a few steps apart exists for checking genome carry directly. A 1000 step
  live sensing run is compared with a published series of body, food and lineage share. Long runs
  amplify rounding, so that comparison uses loose tolerances (1e-4 relative, 1e-3 for the share).
- Steps between replay windows are not recomputed. Saved series are checked for conservation, and
  recomputed at the steps where a full body map is saved.
- The initial state digest before maturation cannot be recomputed here.
- The final position error is implemented from its definition (circular centre of mass on the
  torus) and compared with a tolerance of 1e-9. Other floats use 1e-12.
- In a practice score the study rules count only seeds 101 to 110, so they read `incomplete` with a
  total of 0, while loop totals and aggregates cover the practice world.
