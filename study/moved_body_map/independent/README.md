# Independent check of the moved body map study

A second implementation that reads the run files, replays parts of them and scores them again.
It uses NumPy and the standard library only. It does not import the engine or the runner, and it
was written from the study contract without reading the runner.

## What it checks

For every world (seeds 56 to 65, or outside practice worlds) and every one of the six copies
(`home`, `north`, `east`, `south`, `west`, `twin`):

- **Start.** Published archive checksums and state digest, start digests of all copies (the twin's
  perturbed start included), the six sensor map digests, and on test worlds the published
  `mirror_H/N/E/S/W` cues and first meals (1e-12).
- **Meta.** Required fields and gates. On practice runs only `manifest`, `step0_map` and
  `first_meal` may be "not applicable".
- **Sources.** Listed source hashes are compared with files in the checkout. If
  `study/moved_body_map/frozen/manifest.json` is present, test worlds must match its
  `source_sha256` table. If it is absent this is only noted, so read the note on a real run.
- **Files.** All arrays with the stated types and shapes, finite, non-negative, uncompressed, no
  pickle, on the recorded step grid.
- **Books.** Body plus food conserved (1e-10), 100-step balances (1e-9), decay of each of the first
  100 steps equal to 5e-4 of the arrived body (1e-12).
- **First 20 steps,** replayed and compared in `a20`, `F20`, `first_eaten`, `first_decayed`,
  `first_food` (largest absolute difference 1e-9).
- **Last 20 steps,** where the late state is stored (56, 61 and practice runs): `A_end`, `F_end`,
  and `G_end` in cells with body (1e-9). The difference in `G_end` over all cells is noted only.
  `north` with the south map and `east` with the west map must move `A_end` by more than 1e-4.
- **Score.** The whole score is computed again. With `--score` every leaf is compared: same keys,
  floats within 1e-9 relative or 1e-12 absolute, everything else equal in type and value.

A failed check makes the world invalid and the exit code 1. Whether the study question passes or
misses does not change the exit code.

## What it cannot check

- The engine constants were exported from the published engine for the long body-map check and are
  pinned by hash. A wrong export would show only as disagreement with published meals.
- The middle of a run is checked only through books and conservation.
- Test worlds other than 56 and 61 store no late state, so their end state is not replayed.
- The NumPy step has been compared with the published engine for one step only. A difference that
  grew past 1e-9 over 20 steps would show as a replay fault.
- `held_home` and `held_target` are recomputed at the first and last step only. Values in between
  are read from the record. A large gap from the float32 frames is noted, not judged.

## Readings of the contract where the wording left room

The contract does not fix the layout of every score entry. This checker uses:

- `primary` and `steers_and_feeds`: the tally fields plus `verdict`.
- A valid entry of `worlds`: `seed`, `group`, `valid`, `directions` with one object per direction (`left_home`,
  `right_way`, `formed`, `follows`, `fed`, `steers_and_feeds`, `first20_home_minus_dir_1e6`), then
  the counts, the world flags and `c1`, `c2`. `other_max` is not stored.
- `values`: `{"seed", "copies": {copy: {"left", "matches", "first20", "course"}}}`, with course keys
  as strings holding `held_home`, `held_target`, `food`.
- `worlds` and `values` are lists ordered by seed. A complete record (marked complete, all six
  copy files) that fails a check is listed as invalid. A missing or incomplete record is left out
  of both, its fault is still reported, and on test runs its seed is listed in `unscored`.
  `unscored` is empty for practice runs.
- Tally `count` and `valid`, and the control counts, include valid test worlds only, so practice
  runs report zero.

## Commands

From the repository root, with NumPy 2.5.5. `NEW.json` must not exist.

```
python -B study/moved_body_map/independent/calibrate.py --repo . --out NEW.json

# one test world takes about 30 seconds on one core, so split the ten under a time limit
python -B study/moved_body_map/independent/check.py --repo . --runs RUNS --seeds 56-60 --out part1.json
python -B study/moved_body_map/independent/check.py --repo . --runs RUNS --seeds 61-65 --out part2.json
python -B study/moved_body_map/independent/check.py --merge part1.json part2.json --out NEW.json --score SCORE.json

# practice run of an outside world (refused on test seeds) and its check
python -B study/moved_body_map/independent/replay.py --outside RECORDS --seed 68 --steps 200 --out PRACTICE
python -B study/moved_body_map/independent/check.py --repo . --runs PRACTICE --outside RECORDS --out NEW.json

python -B -m unittest discover -s study/moved_body_map/independent
```

`test_check.py` reuses the folders in `MOVED_BODY_FIXTURE` and `MOVED_BODY_OUTSIDE` if both are
set. Practice numbers test the plumbing and are never evidence.
