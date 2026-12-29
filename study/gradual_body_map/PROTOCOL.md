# Does sliding the frozen body map gradually remove the feeding cost of steering?

Everything below was fixed before the test run. A creature here is the OSCILLIS body in a simulated
dish: a density of matter on a 128 by 128 grid that wraps at its edges. The body moves, eats food
where it sits and slowly breaks back down into food. Its controller has a food sensor. This study
changes only what that sensor is given.

The question: if the frozen starting body map given to the food sensor slides 1 cell every 500 steps
until it is 32 cells (a quarter of the dish) from where it started, instead of jumping there at step
0, does keeping the map just ahead of the body remove the late feeding cost, so that steering passes
within a 5% food bar?

## What was known before the run

- 50,000 steps with an unshifted frozen map (study/live_body_map): in the 10 lifelong sensing worlds
  (seeds 56 to 65, sensing on at step 300,000) the frozen starting body map stood in for real food
  sensing in 9 of 10 worlds (within 5% on late food) and held the body at its starting place in all
  10.
- 50,000 steps with an immediate 32 cell jump (study/moved_body_map, commit
  1baada17797ebba6c139353f9e3cf062d4c79251): jumping the frozen map 32 cells north, east, south or
  west moved the body to the shifted spot in 10 of 10 worlds (36 of 40 direction runs; 39 of 40 within
  5 cells of target), while keeping late uneaten food within 5% of the unmoved map succeeded in only
  2 of 10 worlds (14 of 40 runs; median late food left 5.9% above home, after a transit peak of 1.26
  times the starting food around steps 3,000 to 5,000 while crossing the 32 cell gap).
- Seeds 56 to 65 were already used in those earlier studies. They are reused here, and this is
  disclosed, so that gradual sliding is paired world for world and direction for direction against
  study/moved_body_map.
- A check before freezing on an outside world (seed 66, not in the test set): over 1,500 steps at 1
  cell per 500 steps the body tracked stages 1, 2 and 3 smoothly while food stayed slightly below its
  starting level (255.36 to 253.68), and a 20 step replay across a 1 cell stage advance differed by
  0.065 to 0.138 in A from a stuck or premature schedule. Outside runs are plumbing only and never
  evidence.

## Worlds, copies and the sliding schedule

10 test worlds: the states with sensing on at step 300,000 of seeds 56 to 65, in two groups of 5:
pulse (56 to 60) and density (61 to 65). They are loaded and checked (archive checksums, metadata,
state digests) by the existing study/cue_accuracy code. The world settings are those of
study/moved_body_map: OSCILLIS, world construction seed 442, no light, per channel genome transport,
repulsion 3, uptake 0.05, threshold 0.3, decay 5e-4, food diffusion 0.1, sensor gain 10, 64 bit
floats.

Each world is run six times, in the order home, north, east, south, west, twin. Every copy has its own
body, genome and food field and eats its own real food. One step is the engine's own order: perceive,
food features of the sensor input, sensorimotor, flow field, transport, eat and decay, diffuse.

A_0, G_0 and F_0 are the published starting state, B_0 = A_0.sum(axis=0) its total body density and
M_0 its fixed range body map. Shifts are numpy.roll(x, offset, axis=(0, 1)).

| copy | starting body | unit step | final offset |
| --- | --- | --- | --- |
| home | A_0 | (0, 0) | (0, 0) |
| north | A_0 | (-1, 0) | (-32, 0) |
| east | A_0 | (0, 1) | (0, 32) |
| south | A_0 | (1, 0) | (32, 0) |
| west | A_0 | (0, -1) | (0, -32) |
| twin | A_0 (1 + 1e-9 z) | (0, 0) | (0, 0) |

Here z is numpy default_rng(7).standard_normal((3, 128, 128)). G_0 and F_0 are not perturbed. The
twin's sensor map is the unperturbed M_0.

SLIDE_PERIOD = 500, MAX_SHIFT = 32, T = 50,000. For the step s counted from 1 (s takes the state from
s - 1 to s):

- stage_at(s) = min(32, (s - 1) // 500 + 1). Steps 1 to 500 are at stage 1, steps 501 to 1,000 at
  stage 2, steps 15,001 to 15,500 at stage 31, and steps 15,501 to 50,000 at stage 32. The final spot
  is reached at step 15,501 and held for the remaining 34,500 steps.
- step_offset(copy, s) is stage_at(s) times the copy's unit step.
- the sensor input during step s is numpy.roll(M_0, step_offset(copy, s), axis=(0, 1)).

The offset is constant within every block of 100 steps (100 k + 1) to (100 (k + 1)). For home and twin
the input is M_0 at every step.

The fixed range body map: let L = numpy.linspace(0.012, 0.021, 16384) reversed, so that L[0] is 0.021
and the last entry is 0.012. For a cell with total density a, let lo be the number of cells strictly
less dense and hi the number of cells with density at most a. Then M = (L[lo] + L[hi - 1]) / 2.

## Checkpoints around a stage advance

turn_step(T) is 15,500 if T >= 15,510 (the last advance, stage 31 to 32), else 500 if T >= 510 (the
first advance, used by practice runs), else none.

The checkpoint worlds are seeds 56 and 61 and every practice world. They store the state after step
T - 20, and, when turn_step(T) exists, the states after steps turn_step(T) - 10 and
turn_step(T) + 10. The first 100 steps, the last 100 steps and, on checkpoint worlds, the two blocks
of 100 next to the turn step are stepped one at a time. All other steps are compiled scans of 100.
On seeds 57, 58, 59, 60, 62, 63, 64 and 65 the home and twin copies therefore use the same blocks as
study/moved_body_map.

## Quantities

All numbers are computed in 64 bit floats and compared unrounded. The rank correlation flattens both
fields, gives tied values their average rank and takes the Pearson correlation of the ranks.

PLACES are home, north, east, south and west. DIRS are the four shifted ones. The target of place p is
B_0 shifted by the final offset of p. For each valid world and copy:

- left: the mean food total (math.fsum divided by the count) at the recorded times t with 5 t > 4 T
  (t = 40,100 to 50,000). Food not eaten. Lower means better fed.
- peak_food: the largest recorded food total at t = 0, 100, ..., T. food0: the food total at t = 0.
- matches[p]: the rank correlation of the total body density after step T with the target of p.
- first20: math.fsum of the food eaten in steps 1 to m divided by the starting food total and by m,
  with m = 20.
- course: held_home (rank correlation with B_0), held_target (rank correlation with the copy's final
  target), held_current (rank correlation with B_0 shifted by the offset of the step just finished,
  no shift at t = 0) and food, at steps 1,000, 5,000, 10,000, 15,500, 20,000 and 50,000.

home_match is matches[home] of the home copy and home_left is left of the home copy. For each
direction d, using the copy d and m = its matches:

- left_home: m[d] - m[home] >= 0.20.
- right_way: m[d] - (the largest m[o] over the other three directions o) >= 0.10.
- formed: m[d] >= 0.5 home_match.
- follows: left_home, right_way and formed.
- fed: left(d) <= 1.05 home_left.
- steers_and_feeds: follows and fed.
- food_ratio: left(d) / home_left. peak_over_start: peak_food(d) / food0 of the home copy.

The paired sudden jump values come from study/moved_body_map/results/score.json, same seed:

- jump_ratio: left of d divided by left of home in that study. jump_match: matches[d] of copy d there.
- beats_jump_food: follows and food_ratio < jump_ratio.
- beats_jump_match: follows and m[d] > jump_match.

Outside worlds have no paired values; these four fields are null there.

For each world: n_follows, n_fed and n_steers_and_feeds count directions out of 4. world_follows means
n_follows >= 3 and all_four_follow means n_follows = 4. world_steers_and_feeds means
n_steers_and_feeds >= 3 and all_four_steer_and_feed means it is 4. world_beats_jump_food and
world_beats_jump_match mean at least 3 of 4 directions.

## Controls, reported before the primary

- C1, the home anchor holds: home_match >= 0.40 and home_match minus the largest matches[d] of the
  home copy over the four directions >= 0.20.
- C2, noise under the frozen map: |left(twin) - home_left| <= 0.05 home_left, the twin's
  matches[home] is within 0.15 of home_match, and for no direction d does the twin's matches[d] exceed
  its matches[home] by 0.20 or more.

Each control is met when it holds in at least 8 of the 10 test worlds. It is failed when it can no
longer reach 8 even if every missing or invalid world held it, and undecided otherwise.

## The rule

A study level count is met when it holds in at least 8 of 10 worlds and in at least 3 of 5 in each
group. It is failed when even adding every missing and invalid world, group by group, could not reach
both. Otherwise it is undecided. Outside worlds are excluded from every study level count.

A verdict is, in this order: "not testable" if C1 is failed; "unresolved, copies diverge too much" if
C2 is failed; "undetermined" if a control or the count is undecided; otherwise "pass" or "fail".

The PRIMARY question is world_steers_and_feeds: does the body follow the sliding map and stay within
5% of home on late food in at least 3 of the 4 directions?

Reported alongside, never replacing the primary:

- the same verdict for world_follows, world_beats_jump_food and world_beats_jump_match;
- the counts for all_four_follow and all_four_steer_and_feed;
- for each direction, the counts for follows, steers_and_feeds and beats_jump_food;
- direction totals over valid test worlds: follows, steers_and_feeds, beats_jump_food,
  beats_jump_match, the number of shifted copies whose body matches home better than its target
  (home_preferred), and the number of shifted copies.

Reading:

| follows | primary | reading |
| --- | --- | --- |
| pass | pass | steers and stays fed |
| pass | fail | steers at a feeding cost |
| fail | pass or fail | "stays near home" if more than half of the shifted copies are home_preferred, else "loses lock during slide" |

Any other combination has no reading.

## Bets written before any run

- primary (world_steers_and_feeds, relocating and staying within 5% of home on late food) passes
  (60%).
- follows (world_follows, relocating to the 32 cell target) passes (85%).
- beats_jump_match (arriving with a higher target rank correlation than the sudden 32 cell jump in at
  least 3 of 4 directions) passes (75%).
- Across valid test worlds, the median peak_over_start over shifted copies is lower under gradual
  sliding than under the sudden 32 cell jump (1.26 in study/moved_body_map) (85%).

## Validity

A failed check makes that world invalid. An invalid world is neither a hit nor a miss. Tolerances are
never widened.

Before and during stepping a test world:

- archive_and_settings: the archive file checksum, state digest and settings checks pass.
- manifest: the source files (this protocol, the runner, the scorer, the earlier study's score file,
  the engine and the archive and body mirror files they use) equal those of the frozen manifest.
- map_digests: the digest of each copy's final 32 cell map equals the published body mirror digest
  (mirror_H for home and twin, mirror_N, mirror_E, mirror_S and mirror_W for the directions); the
  step 1 map of home and twin equals mirror_H, and that of each direction equals a fresh 1 cell shift
  of M_0.
- first_meal: first_eaten[0] / first_food[0] of home equals the published mirror_H fraction within
  1e-12. The step 1 maps of the shifted copies have no published meal.
- schedule: SLIDE_PERIOD is 500, MAX_SHIFT is 32, for T >= 15,501 the sensor map of step T is the 32
  cell map, and every recorded held_current uses the offset of the step just finished.
- finite, no_negative_density: all stored values are finite, and no body or food density is negative
  at any step.
- mass_conserved: body plus food is conserved to 1e-10 relative to step 0.
- decayed_equals_rate_times_arrived: at every step taken singly the food returned by decay equals 5e-4
  times the body that arrived, to 1e-12 relative.
- books_balanced: over every block of 100 steps the change of body and of food equals eaten minus
  decayed and decayed minus eaten, to 1e-9 relative to that pool at the start of the block.
- same_machine: all six copies of a world ran on the same machine with the same source files.

Practice runs record manifest, map_digests and first_meal as "not applicable".

## Independent checker

An independent checker, written separately in NumPy without the engine, recomputes the rules and
replays parts of the run. It uses study/live_body_map/independent/engine_constants.npz, verified by
SHA-256. The genome difference is measured component by component g = 0 to 8 over the cells where
A_ref[g // 3] > 1e-6, taking the largest value (0 if every mask is empty); the full grid difference is
noted only.

- Early replay, all six copies of every world, steps 1 to min(20, T) from the starting state: the
  largest absolute difference of a20, F20 and the first 20 values of first_eaten, first_decayed and
  first_food is at most 1e-9 each.
- Schedule straddle replay, checkpoint worlds with a turn step: turn_t equals turn_step(T); replaying
  steps turn_t - 9 to turn_t + 10 from the stored state reproduces A, F and G (masked) at turn_t + 10
  to 1e-9. On each direction, replaying all 20 steps at stage_at(turn_t) and all 20 at
  stage_at(turn_t + 1) must both differ from the stored A by more than 1e-4.
- Late replay, checkpoint worlds: steps T - 19 to T from the stored state reproduce A_end, F_end and
  G_end (masked) to 1e-9. Replaying north with the south map of step T, and east with the west map,
  must differ from the stored A_end by more than 1e-4.

Small differences can grow under a shifted map, which is why every replay is 20 steps long and all six
copies of a world run on one machine. If a machine fails, unfinished copies are started again from step
0 with the same frozen code and this is disclosed. A world whose copies span two machines fails its
check, so it is rerun whole in a new folder. Results that exist are never replaced.

## Limits

The unit is the world. Ten selected worlds, one species, one run length, one shift distance, one
sliding speed, and states that were used in earlier studies. A body that settles where a map points
does not show that the creature represents its body, navigates or chooses.

## File format

`{out}/{seed}/{copy}.npz`, uncompressed, no pickle, written to a temporary name, synced and renamed
when complete:

- first_eaten, first_decayed, first_food: float64 (min(100, T),). Entry i belongs to step i + 1.
  first_food is the food total at the start of that step, before the meal.
- a20, F20: float64 (128, 128). Total body density and food field after step min(20, T).
- t: int64, 0, 100, ..., T. body, food: float64 totals at those steps. eaten, decayed: float64 sums
  over the 100 steps ending there (0 at t = 0). held_home, held_target, held_current: float64.
- frame_t: int64, and frames: float32 (n, 128, 128), total body density at 0, 100, 300, 1,000, 3,000,
  5,000 and then every 5,000 steps up to T.
- A_end (3, 128, 128), G_end (9, 128, 128), F_end (128, 128): float64 state after step T.
- Checkpoint worlds: A_late, G_late, F_late (state after step T - 20) and, when the turn step exists,
  turn_t (int64), A_turn_pre, G_turn_pre, F_turn_pre, A_turn_post, G_turn_post, F_turn_post.

`{out}/{seed}/meta.json` holds the seed, group, practice flag, start file (practice only), steps,
slide period, maximum shift, copies, completeness, start state digests, step 1 and final map digests,
source hashes, machine, wall seconds per copy, the first meal calibration, the largest drift of body
plus food per copy and the named checks. `{copy}.run.json` files beside the arrays record what the
runner needs to resume; checkers and scorers ignore them.

A score lists a world only when all six of its copies are complete. When any test seed is listed, the
other test seeds are reported as unscored and stay open slots in every count.

## Commands

From the repository root, with Python 3.14, jax 0.12.1 and numpy 2.5.5:

    python -B study/gradual_body_map/run_gradual.py --freeze
    python -B study/gradual_body_map/run_gradual.py --batch 56,57,58 --out DIR --workers 3
    python -B study/gradual_body_map/run_gradual.py --outside FILE.npz --seed 66 --steps 600 --out DIR
    python -B study/gradual_body_map/score.py --runs DIR --out FILE
    python -B study/gradual_body_map/score.py --runs DIR --out FILE --check
    python -B study/gradual_body_map/score.py --runs DIR --tables

--freeze advances no world. --batch and --outside need no git. Each copy runs in its own process
pinned to one core. Practice runs use worlds outside the test set.

Tests (OUTSIDE_WORLDS names a folder holding 66/spatial.npz and 67/spatial.npz):

    python -B -m unittest discover -s study/gradual_body_map
