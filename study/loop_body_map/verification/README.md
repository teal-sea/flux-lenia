# Verification of the closed loop body map study

## Result

The independent checker agrees with the frozen scorer on the confirmed results: all 10 worlds valid, no invalid and no incomplete worlds, and exact equality for all 881 score leaves. The frozen primary verdict is **fail** (7 of 10 worlds, 8 needed).

- Replay: 150 short windows of 20 steps (15 per world), zero mismatches. Body and food agree within 1e-9, the genome field within 5e-8. Body and food are compared on the whole grid. The genome comparison covers all nine entries at cells where at least one saved body channel exceeds 1e-4.
- Negative controls (wrong map or schedule): 140 of 140 told apart.
- Committed output: [independent-check.json](independent-check.json), SHA-256 `ceada548bfab8c0d1fc885941dc8d61b4935409f69958cff726cbe7d9ef730b2`.

The replay ran in five parts of two worlds, and all five exited 0. The outer shell then returned status 1 after reporting success, for reasons not established. Only the merge was repeated: it exited 0 and its output was byte identical.

The checker is a separate NumPy implementation ([../independent/](../independent/README.md)) that shares no code with the runner or scorer.

## Independent check of the closest miss

The [integer margin recount](MARGINS.md) was added after scoring. It starts from the saved checkpoint arrays and bounds the rank correlations without importing the scorer. For world 103 at the far corner the entire margin interval lies below zero. This checks the arithmetic given the saved values, not the numerical history that produced them.

## Runs

Five guests each ran two worlds. All five exited 0 with Python 3.14.10, jax 0.12.1 and numpy 2.5.5, and each reported that its sources matched the frozen manifest. Logs: `guest-b1.txt` to `guest-b5.txt`. Calibration output: `calibration-b1.json` to `calibration-b5.json`, identical to each other with every check passed. The environments and the nine source files in the manifest were cross-checked afterwards.

Two launch attempts failed before any scientific run. In the first, the command line was rejected. The second hit a typo in an expected version string and a file transfer failure. The faulty version comparison was replaced by logging the versions, with the archive digest still enforced.

## Order of events

Times are local commit and log clocks. No public timestamp from before the runs is claimed.

| Step | Commit |
| --- | --- |
| Previous study merged to main (PR 13), before the runs | `6fe4a90c` |
| Protocol, runner, scorer and tests | `275f16ef` |
| Manifest freeze | `83534ec9` |
| Independent checker | `2d0448ee` |
| Checker merged | `c2319fe7` |
| Raw results, unscored | `323d4bd9` |
| Scoring | `c03b8e9f` |

The protocol opens by asking about a creature that has never been used before. Taken literally that is not so for seed 101: its initialization alone (no evolution) was inspected before the freeze and again before the long runs. A shortened practice run on seed 99 followed the freeze.

## Recheck

From the repository root, with Python 3.14.10 and numpy 2.5.5. `OUT` is a new empty directory; the checker refuses to overwrite a file.

The stated numbers (standard library only):

    python -B study/loop_body_map/verification/check_report.py

The frozen score:

    python -B study/loop_body_map/score.py --runs study/loop_body_map/results/runs --out study/loop_body_map/results/score.json --check

The independent replay and merge:

    OUT=$(mktemp -d)
    for p in 101-102 103-104 105-106 107-108 109-110; do
      python -B study/loop_body_map/independent/check.py --runs study/loop_body_map/results/runs --seeds $p --out "$OUT/$p.json" || break
    done
    python -B study/loop_body_map/independent/check.py --merge "$OUT"/1*.json --score study/loop_body_map/results/score.json --out "$OUT/independent-check.json"
    cmp "$OUT/independent-check.json" study/loop_body_map/verification/independent-check.json

On another machine the replay rounding errors, and so the bytes, may differ; `status`, `score` and `score_comparison` should not.

The calibration, and the exploratory numbers (the `diff` should print nothing):

    python -B study/loop_body_map/independent/calibrate.py --repo . --out "$OUT/calibration.json"
    python -B study/loop_body_map/explore.py --runs study/loop_body_map/results/runs | diff - study/loop_body_map/results/explore.txt

## Limits

- Only the 20-step windows are replayed. That includes the last 20 of the 300,000 maturation steps, not the full maturation or the steps between windows. Saved series are checked for conservation, and recomputed only where a full body map is saved.
- The initial state digest before maturation cannot be recomputed by the checker.
- The checker reads the same saved runs as the scorer. It is not a second set of runs.
- `check_report.py` checks recorded outputs and the wording of the listed claims. It does not replay, and it takes the exploratory numbers from `results/explore.txt`; the `diff` above ties that file to the raw arrays.
- The wrapper history, the launch failures and the seed 101 inspection are a record of what happened. No committed file proves them.
