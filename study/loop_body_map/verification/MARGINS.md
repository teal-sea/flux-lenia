# Integer margin recount

`check_margins.py` recounts every scored waypoint from the saved arrays without using the runner, the scorer or the other checker. It was written after the score was known. It is not one of the frozen gates.

## Command (optional)

From the repository root, with Python 3.14.10 and numpy 2.5.5:

    python -B study/loop_body_map/verification/check_margins.py

It writes no files and stops with `FAIL:` and a nonzero exit status on any disagreement, bad input or undecided comparison. `--score FILE` compares against another score file, for example an altered copy as a negative control.

## Inputs

For each of the 10 worlds: the float64 starting body `A` summed over channels; for `home`, `cw` and `ccw`, the float64 bodies `B_w1`, `B_w2`, `B_w3` and `A_end` summed over channels; and the 160 food totals saved from step 64,100 to step 80,000. It checks array shapes, finite values, nonzero rank norms, sample times and the schedule settings in `meta.json`.

## Derivation

1. Each value gets twice its average rank among the 16,384 cells, which is an integer even when values are tied.
2. For doubled ranks x and y over n cells, the rank correlation is `num / sqrt(D)`, where `num = n Σxy - Σx Σy` and `D = (n Σx² - (Σx)²)(n Σy² - (Σy)²)`. Doubling cancels, and `num` and `D` are exact integers.
3. With `S = 10^50` and `s = isqrt(D S²)`, we have `s <= S sqrt(D) < s + 1`. So the correlation lies between `num S / s` and `num S / (s + 1)`, in the order given by the sign of `num`.
4. The bounds are carried through each written condition as fractions. A condition passes if its lower bound is at least 0, fails if its upper bound is below 0, and otherwise the script stops. The thresholds are the protocol's decimals taken as exact fractions.
5. Food: `left(copy) <= 1.05 left(home)` is one-sided, so leaving less food passes. It is decided both with exact fractions over the 160 saved totals and in float64, and the two must agree.

## Results

| Count | Total | `batch_a` | `batch_b` | Verdict |
| --- | ---: | ---: | ---: | --- |
| Anchor | 10/10 | 5/5 | 5/5 | pass |
| Both loops complete (primary) | 7/10 | 2/5 | 5/5 | **fail** |
| Both loops complete and feed within 5% | 6/10 | 1/5 | 5/5 | **fail** |

Over single loop runs: 20/20 returns, 15/20 completed loops and 73/80 waypoints. All recounted flags agree with `results/score.json`.

A passing verdict needs at least 8 of 10 worlds and at least 3 of 5 in each group.

## Margins

A margin is how far a condition is above (positive) or below (negative) its threshold.

| Condition | Margin bounds |
| --- | --- |
| World 103, `ccw`, far corner (step 32,000): match to corner at least half of `home`'s match to start | [-0.001720855182, -0.001720855181] |
| Smallest margin at any of the 20 returns (world 108, `ccw`, half of `home`'s match to start) | [+0.101270448244, +0.101270448245] |

World 103 misses that one waypoint, and it is a miss on the saved arrays, not an artifact of rounding in the correlation. Had it passed, the primary count would have been 8/10 with 3/5 in `batch_a`, which meets both requirements. It did not pass, the threshold was fixed beforehand, and the verdict remains **fail**.

A return is judged at step 80,000, after the 16,000-step hold, and does not by itself mean that a run completed the loop: 5 of the 20 runs returned but missed a waypoint on the way.

## What this does and does not show

- The arithmetic on the ranks is exact or rigorously bounded **given the saved arrays and sums**. The channel sums of the bodies and the saved food totals are rounded float64 values, and their rounding is not bounded here.
- It recounts the decisions from saved states. It does not replay the simulation, verify the trajectory between saved states, or check the saved food totals against full food fields.
- It does not check file digests or source hashes, the center of mass, or any exploratory result.
- It reads the same runs as the scorer, so it is not a replication, and it says nothing about why the bodies moved.
- It is a short program, not a Lean theorem or a proof that the code is correct in general.
