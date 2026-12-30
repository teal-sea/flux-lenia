# Can a slid body map take an unseen creature round a closed loop and back?

Everything below was fixed before any test world was built. A creature here is the OSCILLIS body in a
simulated dish: a density of matter on a 128 by 128 grid that wraps at its edges. The body moves, eats
food where it sits and slowly breaks back down into food. Its controller has a food sensor. This
study changes only what that sensor is given.

The question: if the frozen starting body map given to the food sensor slides round a square with
sides of 32 cells (three right angle turns, 128 cells in all) and back to where it started, does a
creature that has never been used before follow it round, clockwise and counterclockwise, arrive home
intact and go back to normal feeding?

## What is new

Earlier studies of steering reused saved states of seeds 56 to 65. This study builds 10 new worlds,
seeds 101 to 110, that were not used in any earlier experiment or pilot, in two groups of 5:
batch_a (101 to 105) and batch_b (106 to 110). Seed 99 is used before the freeze for plumbing tests
only and is never evidence.

## Phase A: maturation

For each seed the world is built with scripts.food_selection.build_run for SPECIES_001_OSCILLIS, arm
treat, food on, per channel genome transport, repulsion 3 and food sensing gain 10, and advanced for
300,000 steps with the sensor reading the real current food and no light. The state after step 300,000
is the start (A_0, G_0, F_0). The state after step 299,980 is stored beside it.

A world passes the maturation gate when all values are finite, the body total is above 1, the food
total is above 0, no body or food density is negative and body plus food drifts by at most 1e-10
relative to the built world, measured at the end of every chunk of steps.

## Phase B: the tour

B_0 = A_0.sum(axis=0) is the starting total body density. M_0 is the fixed range body map of A_0: let
the levels be numpy.linspace(0.012, 0.021, 16384) reversed; cells sorted by ascending B_0 take the
levels in order, and cells of exactly equal density share the mean of the levels they span. M_0 lies
in 0.012 to 0.021 and sums to 270.336.

Five copies of every world run for 80,000 steps. Each has its own body, genome and food field, and
eats its own real food by the unchanged uptake, decay and diffusion law.

| copy | starting body | food sensor during step s |
| --- | --- | --- |
| home | A_0 | M_0 |
| cw | A_0 | M_0 shifted along the clockwise loop |
| ccw | A_0 | M_0 shifted along the counterclockwise loop |
| food | A_0 | the current real food field |
| twin | A_0 (1 + 1e-9 z) | M_0 |

z is numpy default_rng(7).standard_normal((3, 128, 128)). A shift (dy, dx) is
numpy.roll(M_0, (dy, dx), axis=(0, 1)). North is negative dy and east is positive dx.

L = 32 cells per leg and I = 500 steps per cell. Leg j (j = 1 to 4) covers steps (j - 1) L I + 1 to
j L I, and k = (s - (j - 1) L I - 1) // I + 1 runs from 1 to L inside it.

| leg | steps | cw offset | ccw offset |
| --- | --- | --- | --- |
| 1 | 1 to 16,000 | (-k, 0) | (0, k) |
| 2 | 16,001 to 32,000 | (-L, k) | (-k, L) |
| 3 | 32,001 to 48,000 | (-L + k, L) | (-L, L - k) |
| 4 | 48,001 to 64,000 | (0, L - k) | (-L + k, 0) |
| hold | 64,001 to 80,000 | (0, 0) | (0, 0) |

So clockwise goes north, east, south, west, and counterclockwise goes east, north, west, south. Both
step onto (0, 0) at step 63,501.

## Quantities

All numbers are 64 bit floats compared unrounded. The rank correlation flattens both fields, gives
tied values their average rank and takes the Pearson correlation of the ranks.

The four corners are H = (0, 0), N = (-L, 0), NE = (-L, L) and E = (0, L). For a total body density B,
m[K] is the rank correlation of B with B_0 shifted to corner K. The waypoints are the states after
steps 16,000 (w1), 32,000 (w2), 48,000 (w3) and 80,000 (end). At each, home_stay is the rank
correlation of the home copy's body at the same step with B_0.

- Anchor (C1), on the home copy at the end: m[H] >= 0.40 and m[H] minus the largest of m[N], m[NE] and
  m[E] is at least 0.20. A loop can only be completed on a world that passes it. Every valid world
  stays in the denominator.
- Away waypoint hit (w1, w2, w3). The targets are N, NE, E for cw and E, NE, N for ccw. With t the
  target: m[t] - m[H] >= 0.20, m[t] minus the largest m of the other three corners (H included) is at
  least 0.10, and m[t] >= 0.50 home_stay.
- Return hit (end): m[H] minus the largest of m[N], m[NE] and m[E] is at least 0.20, and
  m[H] >= 0.50 home_stay.
- A copy completes its loop when the world passes C1 and all four waypoints are hit.
- left: the mean food total (math.fsum divided by the count) over the sample times after step 64,000
  up to step 80,000 (64,100 to 80,000, 160 samples). Food not eaten, so lower means better fed. A loop
  copy feeds within 5% when left <= 1.05 left of home. It loops and feeds when it completes its loop
  and feeds within 5%.
- home_stands_in: the world passes C1 and left of home <= 1.05 left of the live food copy.
- Also reported: the largest food total over the food total at step 0; the smallest rank correlation
  of the body with B_0 at the scheduled offset (sample times); and the final position error. The
  position error is the distance on the wrapping grid, in cells, between the circular center of mass
  of the final body and that of B_0. Along each axis the circular center of mass is the argument of
  the mass weighted mean of exp(2 pi i k / 128), converted to cells.

## The rules

A study level count passes when it holds in at least 8 of the 10 test worlds and in at least 3 of 5 in
each group. It is evaluated only when all 10 worlds are complete and valid; otherwise the verdict is
"incomplete".

- primary: both the cw and the ccw copy complete their loops.
- loops_and_feeds: both loops complete and both copies feed within 5% of home. Reported beside the
  primary.
- home_stands_in: the frozen unmoved map stands in for real food sensing on unseen worlds.
- c1_anchor: the anchor holds.

The primary is not replaced by any other count. Totals over all loop runs and the medians of the
waypoint matches, return match, smallest scheduled match, position error and food ratios are reported
for reading only.

## Validity

A failed check makes the world invalid, listed by seed; tolerances are never widened.

- all five copies and the start are present, with the settings of this protocol;
- the start matches its recorded digest and passes the maturation gate;
- every stored value is finite, and no body or food density is negative at any step;
- body plus food of every copy is conserved to 1e-10 relative to its step 0 (measured at least every
  100 steps);
- the array files and end states match their recorded digests;
- the start and all five copies were run on the same machine description (processor, Python, jax and
  NumPy versions);
- the source files recorded with the start and with every copy equal those of the frozen manifest.

Results that exist are never replaced. A world that must be run again is run whole in a new folder,
and that is disclosed.

## Stored files

`{out}/{seed}/start.npz` and `start.meta.json` hold the matured start. `{out}/{seed}/{copy}.npz`
holds, every 100 steps, the body, food, largest density and the rank correlations with the four
corners and the scheduled offset; total body frames every 4,000 steps; the total body density at the
four waypoints; and the full state after step 20, around the first turn (15,990 and 16,010), around
the arrival home (63,490 and 63,510) and at the end (79,980 and 80,000).

## Limits

The unit is the world. Ten worlds of one species, one path size, one sliding speed and one run length.
The path is imposed by sliding the map; a body that goes where the map points does not show that the
creature represents its body, navigates or chooses. The two directions on one world share a start and
are not independent. The twin copy is reported and has no gate.

## Commands

From the repository root, with Python 3.14, jax 0.12.1 and numpy 2.5.5:

    python -B study/loop_body_map/run_loop.py --freeze
    python -B study/loop_body_map/run_loop.py --check-manifest
    python -B study/loop_body_map/run_loop.py --prepare --seeds 101..110 --out DIR --workers N
    python -B study/loop_body_map/run_loop.py --seeds 101..110 --out DIR --workers N
    python -B study/loop_body_map/run_loop.py --practice --practice-seed 99 --out DIR
    python -B study/loop_body_map/score.py --runs DIR --out FILE
    python -B study/loop_body_map/score.py --runs DIR --out FILE --check
    python -B -m pytest study/loop_body_map

Practice uses 300 maturation steps, legs of 2 cells at 100 steps per cell, a hold of 200 and 1,000
steps in all, with frames every 200 steps.
