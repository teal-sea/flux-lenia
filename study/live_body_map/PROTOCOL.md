# Can a map of its own body do the job of food sensing over a long run?

Everything below was fixed before the long run. A creature here is the OSCILLIS body in a simulated
dish: a density of matter on a 128 by 128 grid that moves, eats food where it sits and slowly breaks
back down into food. Its controller has a food sensor. This study changes only what that sensor is
given.

The question: if the food sensor is given a map built from the creature's own body instead of the
food, does the creature behave, over a long run, as it does with real food sensing?

## The length, and why it changed

The first plan was 20 steps. A check on worlds outside the test set showed that 20 steps cannot
separate a map that follows the body from a map frozen at the start: after 200 steps the body pattern
still matched itself at 1.00. So the run is 50,000 steps. The first 20 steps are still reported,
separately, because they were promised.

## What was already known

- One meal (study/body_mirror, public numbers in its results/raw.json): with bodies adapted to
  sensing, a body map with a fixed range of values stayed within 1e-6 of real sensing and beat
  blindness in 13 of 15 worlds. Worlds 53 and 55 did not.
- Saved footage of worlds 51 to 55, one frame every 5,000 steps: with sensing on, the body pattern
  stays put. The median rank correlation with an earlier body is 0.98, 0.97, 0.94 and 0.84 after
  5,000, 10,000, 20,000 and 50,000 steps. With sensing off it is 0.82, 0.70, 0.49 and 0.24. There is
  no such footage for the other ten worlds.
- Saved worlds run for 300,000 steps: a flat, patternless signal left 6% to 48% more food uneaten
  than real sensing in 10 of 10 pairs. Sensing against blindness is mixed. Real sensing does not
  reliably beat blindness on food left, so "beats blindness" is reported as promised but cannot be
  the bar.
- No body map, live, frozen or flattened, had driven a creature for more than one meal.

## Worlds and copies

15 worlds: the states with sensing on at step 300,000 of seeds 51 to 65, in three groups: reversal
(51 to 55), pulse (56 to 60) and density (61 to 65). They are loaded and checked (archive checksums,
metadata, state digests) by the existing study/cue_accuracy code. The world settings are those of
study/body_mirror: OSCILLIS, world construction seed 442, no light, per channel genome transport,
repulsion 3, uptake 0.05, threshold 0.3, decay 5e-4, food diffusion 0.1, 64 bit floats.

Each world is run six times. Every copy has its own body, genome and food field and eats its own real
food. One step is the engine's own order: perceive, food features, sensorimotor, flow field,
transport, eat and decay, diffuse. The only difference between copies is the food sensor input.

| copy | food sensor input at each step |
| --- | --- |
| food | the copy's own current food field (ordinary sensing) |
| live | M(total body density at the start of this step) |
| frozen | M(total body density of the saved starting state), the same array every step |
| flat | the features of the live map, each then replaced by its own spatial mean, every step |
| blind | nothing, sensor gain 0 |
| twin | ordinary sensing, from a start where the body is multiplied by 1 + 1e-9 z |

Here z is numpy default_rng(7).standard_normal((3, 128, 128)). The sensor gain is 10 in every copy
except blind.

M is the fixed range body map. Let L = numpy.linspace(0.012, 0.021, 16384) reversed, so that L[0] is
0.021 and the last entry is 0.012. For a cell with total density a, let lo be the number of cells
strictly less dense and hi the number of cells with density at most a. Then
M = (L[lo] + L[hi - 1]) / 2. The emptiest cell gets 0.021 and the densest 0.012. Cells of equal
density get equal values, so position is never used. Without ties M is bit identical to the map of
study/body_mirror. M never sees food.

The run is T = 50,000 steps.

## Quantities

For each world and copy:

- left: the mean food total at the recorded times t > 0.8 T (t = 40,100 to 50,000, 100 values). Food
  not eaten. Lower means better fed.
- held: the rank correlation (ties given their average rank, then Pearson) of the total body density
  with the saved starting body of that world. held_end is its value after step T.
- fed: left(copy) <= 1.05 left(food).
- stays: held_end(copy) >= (held_end(food) + held_end(blind)) / 2, that is, closer to ordinary
  sensing than to blindness.
- stands in: fed and stays in the same world.

All comparisons use unrounded numbers.

## The rule

A copy stands in for food sensing in this study if it does so in at least 12 of 15 worlds and in at
least 3 of 5 in every group.

The primary question is whether live stands in. The same rule is reported for frozen and flat. No
world is dropped.

Controls, reported before the primary:

- C1, pinning is visible: held_end(food) - held_end(blind) >= 0.2 in at least 12 of 15 worlds. If
  not, staying put cannot be judged, the primary is "not testable" and only feeding is reported.
- C2, noise: |left(twin) - left(food)| <= 0.05 left(food), and |held_end(twin) - held_end(food)| <=
  half of (held_end(food) - held_end(blind)), in at least 12 of 15 worlds. If not, the primary is
  "unresolved, copies diverge too much".
- C3: if flat also stands in at study level, a pass by live means "any steady signal of that
  strength does it" and is worded that way.

Reported alongside, never replacing the primary, with the same counts of 12 of 15 and 3 per group:

- Updating: worlds with left(frozen) >= 1.05 left(live) (live better), worlds with left(live) >=
  1.05 left(frozen) (frozen better), and worlds where only one of the two stays.
- Blindness, as promised: worlds with left(blind) >= 1.05 left(live).
- Time course of held and food at 1,000, 5,000, 10,000, 20,000 and 50,000 steps.
- First 20 meals: s = (sum of food eaten in steps 1 to 20) / (food at the start) / 20 for each copy.
  The differences live minus food, live minus frozen and live minus blind are given in units of
  1e-6, with counts of the promised rule: live - food >= -1e-6, live - frozen > 1e-6 and
  live - blind > 1e-6.

How the two maps read together: if live and frozen both stand in, a body map does the job and need
not be refreshed. If only frozen does, the creature needs an outside record that stays put, which
the food provides. If only live does, it needs a current map. If neither does, real food carries
something that a body shaped map does not.

## Bets written before any run

frozen stands in (80%). live stands in (60%). flat does not (75%). In the first 20 meals live and
frozen differ by less than 1e-6 per meal in all 15 worlds (95%).

## Validity

A failed check makes that world invalid, which is not a miss: it counts neither for nor against, and
if the remaining worlds cannot settle a count the verdict is "undetermined".

Before stepping: the archive and settings checks pass, the source files equal those of the frozen
manifest, the map at step 0 equals the published mirror_H map digest, and the first meal of food,
live, frozen, flat and blind equals the published real_H, mirror_H, mirror_H, mirror_mean and blind
fraction within 1e-12.

During and after: all values are finite; no density is negative; body plus food is conserved to 1e-10
relative over the whole run; at every single step the food returned by decay equals 5e-4 times the
body that arrived, to 1e-12 relative; over every block of 100 steps the change of body and of food
equals eaten minus decayed and decayed minus eaten, to 1e-9 relative to that pool at the start of the
block. Tolerances are not widened later.

All six copies of a world run on the same machine with the same software. The run is deterministic
given the machine. If a machine fails, unfinished copies are started again from step 0 with the same
frozen code and this is disclosed; a world whose copies then span two machines fails its check, so
such a world is rerun whole in a new folder. Results that exist are never replaced.

## Limits

The unit is the world. Fifteen worlds, one species, one run length, and states that were used in
earlier studies. Holding still and being fed do not show that the creature represents its body,
navigates or chooses.

## File format

`{out}/{seed}/{copy}.npz`, uncompressed, no pickle, written to a temporary name and renamed when
complete:

- first_eaten, first_decayed, first_food: float64 (100,). Entry i belongs to step i + 1. first_food
  is the food total at the start of that step, before the meal.
- a20, F20: float64 (128, 128). Total body density and food field after step 20.
- t: int64, 0, 100, ..., T. body, food: float64 totals at those steps. eaten, decayed: float64 sums
  over the 100 steps ending there (0 at t = 0). held: float64.
- frame_t: int64, and frames: float32 (n, 128, 128), total body density at 0, 100, 300, 1,000,
  3,000, 5,000 and then every 5,000 steps up to T.
- A_end (3, 128, 128), G_end (9, 128, 128), F_end (128, 128): float64 state after step T.
- A_late, G_late, F_late: float64 state after step T - 20, for seeds 51, 56, 61 and every practice
  world.

`{out}/{seed}/meta.json` holds the seed, group, steps, copies, start state digests, source hashes,
software versions, processor, wall seconds per copy, the first meal calibration, the named checks,
the largest drift of body plus food per copy and whether the world is complete. `{copy}.run.json`
files beside the arrays record what the runner needs to resume.

## Commands

From the repository root, with Python 3.14, jax 0.12.1 and numpy 2.5.5:

    python -B study/live_body_map/run_long.py --freeze
    python -B study/live_body_map/run_long.py --batch 51,52,53 --out DIR --workers 3
    python -B study/live_body_map/run_long.py --outside FILE.npz --seed 66 --steps 300 --out DIR
    python -B study/live_body_map/score.py --runs DIR --out FILE
    python -B study/live_body_map/score.py --runs DIR --out FILE --check
    python -B study/live_body_map/score.py --runs DIR --tables

--freeze advances no world. --batch and --outside need no git. Each copy runs in its own process
pinned to one core. Practice runs use worlds outside the test set and are never evidence.

Tests (OUTSIDE_WORLDS names a folder holding 66/spatial.npz and 67/spatial.npz):

    python -B -m unittest discover -s study/live_body_map
