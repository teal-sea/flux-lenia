# Does moving the frozen body map steer the creature across the dish?

Everything below was fixed before the test run. A creature here is the OSCILLIS body in a simulated
dish: a density of matter on a 128 by 128 grid that wraps at its edges. The body moves, eats food
where it sits and slowly breaks back down into food. Its controller has a food sensor. This study
changes only what that sensor is given.

The question: if the food sensor is given the creature's frozen starting body map, shifted a quarter
of the way across the dish (32 of 128 cells), does the body leave its old position and settle where
the shifted map says, or does it stay put?

## What was known before the run

- One meal (study/body_mirror, public numbers in its results/raw.json): shifting the fixed range body
  map 32 cells north, east, south or west reduced the food eaten in step 1 compared with the unshifted
  map in all 10 lifelong worlds (seeds 56 to 65, sensing on). At step 1 the body is still at its
  starting place while the map is 32 cells away.
- 50,000 steps with an unshifted map (study/live_body_map): in the 10 lifelong sensing worlds (56 to
  65) the frozen starting body map stood in for real food sensing in 9 of 10 worlds (world 58 left
  5.3% more food against a 5% bar) and held the body pattern at its starting place in all 10 (rank
  correlation 0.55 to 0.94, best grid translation within 1 cell in all 10). In the 5 switched worlds
  (51 to 55) it stood in for 1 of 5.
- Seeds 56 to 65 were selected after seeing that result. This study tests whether the anchor in those
  10 lifelong worlds moves when the map is moved. It says nothing about other worlds.
- A practice check on outside worlds 66 to 69, none of them in the test set: after 5,000 steps under a
  frozen map shifted by 32 cells, one practice world had already settled at the shifted place while
  others were partway across. The full 50,000 step run is therefore kept. Practice runs are plumbing
  only and never evidence.

## Worlds and copies

10 test worlds: the states with sensing on at step 300,000 of seeds 56 to 65, in two groups of 5:
pulse (56 to 60) and density (61 to 65). They are loaded and checked (archive checksums, metadata,
state digests) by the existing study/cue_accuracy code. The world settings are those of
study/body_mirror and study/live_body_map: OSCILLIS, world construction seed 442, no light, per
channel genome transport, repulsion 3, uptake 0.05, threshold 0.3, decay 5e-4, food diffusion 0.1,
sensor gain 10, 64 bit floats.

Each world is run six times. Every copy has its own body, genome and food field and eats its own real
food. One step is the engine's own order: perceive, food features of the sensor input, sensorimotor,
flow field, transport, eat and decay, diffuse. The sensor gain is 10 in all six copies. The sensor
input is a constant map, the same array at every step.

A_0, G_0 and F_0 are the published starting state, B_0 = A_0.sum(axis=0) its total body density and
M_0 its fixed range body map. Shifts are numpy.roll(x, offset, axis=(0, 1)).

| copy | starting body | constant food sensor input | offset |
| --- | --- | --- | --- |
| home | A_0 | M_0 | (0, 0) |
| north | A_0 | M_0 shifted | (-32, 0) |
| east | A_0 | M_0 shifted | (0, 32) |
| south | A_0 | M_0 shifted | (32, 0) |
| west | A_0 | M_0 shifted | (0, -32) |
| twin | A_0 (1 + 1e-9 z) | M_0, the same unperturbed array as home | (0, 0) |

Here z is numpy default_rng(7).standard_normal((3, 128, 128)). G_0 and F_0 are not perturbed.

The fixed range body map: let L = numpy.linspace(0.012, 0.021, 16384) reversed, so that L[0] is 0.021
and the last entry is 0.012. For a cell with total density a, let lo be the number of cells strictly
less dense and hi the number of cells with density at most a. Then M = (L[lo] + L[hi - 1]) / 2. The
emptiest cell gets 0.021 and the densest 0.012. Cells of equal density get equal values.

The run is T = 50,000 steps.

## Quantities

All numbers are computed in 64 bit floats and compared unrounded. The rank correlation flattens both
fields, gives tied values their average rank and takes the Pearson correlation of the ranks.

PLACES are home, north, east, south and west. DIRS are the four shifted ones. The target of place p is
T_p, which is B_0 shifted by the offset of p. For each world and copy c:

- matches[p]: the rank correlation of the total body density after step T with T_p, for all five
  places.
- left: the mean food total (math.fsum divided by the count) at the recorded times t with 5 t > 4 T
  (t = 40,100 to 50,000, 100 values). Food not eaten. Lower means better fed.
- first20: math.fsum of the food eaten in steps 1 to 20, divided by the food total at the start,
  divided by 20. In a shorter run, the steps available.
- course: held_home (rank correlation with B_0), held_target (rank correlation with the copy's own
  target) and the food total at steps 1,000, 5,000, 10,000, 20,000 and 50,000.

home_match is matches[home] of the home copy and home_left is left of the home copy. For each
direction d, using the copy d:

- left_home: matches[d] - matches[home] >= 0.20.
- right_way: matches[d] - (the largest matches[o] over the other three directions o) >= 0.10.
- formed: matches[d] >= 0.5 home_match.
- follows: left_home, right_way and formed.
- fed: left(d) <= 1.05 home_left.
- steers_and_feeds: follows and fed.

For each world: n_follows, n_fed and n_steers_and_feeds count the directions out of 4.
world_follows means n_follows >= 3, all_four_follow means n_follows = 4 and world_steers_and_feeds
means n_steers_and_feeds >= 3. In the first 20 meals, home beats all shifts when
first20(home) - first20(d) > 1e-6 for every direction d.

## Controls, reported before the primary

- C1, the home anchor holds on this machine: home_match >= 0.40 and home_match minus the largest
  matches[d] of the home copy over the four directions >= 0.20.
- C2, noise under the frozen map: |left(twin) - home_left| <= 0.05 home_left, and the twin's
  matches[home] is within 0.15 of home_match, and for no direction d does the twin's matches[d] exceed
  its matches[home] by 0.20 or more.

Each control is met when it holds in at least 8 of the 10 test worlds. It is failed when it can no
longer reach 8 even if every missing or invalid world held it, and undecided otherwise.

## The rule

A study level count is met when it holds in at least 8 of 10 worlds and in at least 3 of 5 in each
group. It is failed when even adding every missing and invalid world, group by group, could not reach
both. Otherwise it is undecided.

A verdict is, in this order: "not testable" if C1 is failed; "unresolved, copies diverge too much" if
C2 is failed; "undetermined" if a control or the count is undecided; otherwise "pass" or "fail".

The PRIMARY question is world_follows: does the body relocate and reform under at least 3 of the 4
shifted maps?

Reported alongside, never replacing the primary:

- the same verdict for world_steers_and_feeds;
- the count for all_four_follow;
- for each direction, the counts for follows and for steers_and_feeds;
- direction totals over valid test worlds: follows, steers_and_feeds, the number of shifted copies
  whose body matches home better than its target (home_preferred), and the number of shifted copies;
- the count of worlds where home beats all shifts in the first 20 meals.

Reading:

| primary | steers and feeds | reading |
| --- | --- | --- |
| pass | pass | steers and stays fed |
| pass | fail | steers at a feeding cost |
| fail | pass or fail | "stays near home" if more than half of the shifted copies are home_preferred, else "breaks anchor without relocating" |

Any other combination has no reading.

## Bets written before any run

- world_follows passes (75%).
- world_steers_and_feeds passes (65%).
- all_four_follow reaches at least 6 of 10 worlds (60%).
- In the first 20 meals, home beats all four shifted maps by more than 1e-6 per meal in at least 8 of
  10 worlds (80%).

## Validity

A failed check makes that world invalid. An invalid world is neither a hit nor a miss. Tolerances are
never widened.

Before stepping a test world: the archive file checksum, state digest and settings checks pass; the
source files (this protocol, the runner, the scorer, the engine and the archive and body mirror files
they use) equal those of the frozen manifest; the digest of each copy's sensor map equals the
published body mirror digest (mirror_H for home and twin, mirror_N, mirror_E, mirror_S and mirror_W
for the shifted copies); and the first meal, first_eaten[0] / first_food[0], of home, north, east,
south and west equals the published fraction of the same arm within 1e-12.

During and after: all stored values are finite; no body or food density is negative at any step; body
plus food is conserved to 1e-10 relative to step 0; at every step taken singly the food returned by
decay equals 5e-4 times the body that arrived, to 1e-12 relative; over every block of 100 steps the
change of body and of food equals eaten minus decayed and decayed minus eaten, to 1e-9 relative to
that pool at the start of the block. All six copies of a world run on the same machine with the same
source files.

An independent checker, written separately in NumPy without the engine, recomputes the rules and
replays parts of the run:

- steps 1 to 20 from the starting state: the largest absolute difference of a20, F20 and the first 20
  values of first_eaten, first_decayed and first_food is at most 1e-9 each;
- the last 20 steps from the stored state at T - 20 (seeds 56, 61 and practice worlds): the largest
  absolute difference of A_end and F_end is at most 1e-9, and of G_end at most 1e-9 over cells where
  A_end.sum(axis=0) > 1e-6 (the full grid difference of G_end is noted only, because nearly empty
  cells divide tiny numbers);
- wrong map sensitivity: on every world with a stored late state, replaying north for 20 steps with
  the south map (and east with the west map) must differ from the stored A_end by more than 1e-4.

Under a shifted map small differences can grow: in a practice world, two starts one rounding step
apart were still within 1e-10 after 100 steps but further apart later. A long run is repeatable only
with the same code on the same machine, which is why every replay above is 20 steps long and all six
copies of a world run on one machine.

If a machine fails, unfinished copies are started again from step 0 with the same frozen code and this
is disclosed. A world whose copies span two machines fails its check, so it is rerun whole in a new
folder. Results that exist are never replaced.

## Limits

The unit is the world. Ten selected worlds, one species, one run length, one shift distance, and
states that were used in earlier studies. A body that settles where a map points does not show that
the creature represents its body, navigates or chooses.

## File format

`{out}/{seed}/{copy}.npz`, uncompressed, no pickle, written to a temporary name, synced and renamed
when complete:

- first_eaten, first_decayed, first_food: float64 (min(100, T),). Entry i belongs to step i + 1.
  first_food is the food total at the start of that step, before the meal.
- a20, F20: float64 (128, 128). Total body density and food field after step min(20, T).
- t: int64, 0, 100, ..., T. body, food: float64 totals at those steps. eaten, decayed: float64 sums
  over the 100 steps ending there (0 at t = 0). held_home, held_target: float64.
- frame_t: int64, and frames: float32 (n, 128, 128), total body density at 0, 100, 300, 1,000,
  3,000, 5,000 and then every 5,000 steps up to T.
- A_end (3, 128, 128), G_end (9, 128, 128), F_end (128, 128): float64 state after step T.
- A_late, G_late, F_late: float64 state after step T - 20, for seeds 56 and 61 and every practice
  world.

`{out}/{seed}/meta.json` holds the seed, group, practice flag, start file (practice only), steps,
copies, completeness, start state digests, sensor map digests, source hashes, machine, wall seconds
per copy, the first meal calibration, the largest drift of body plus food per copy and the named
checks. `{copy}.run.json` files beside the arrays record what the runner needs to resume.

A score lists a world only when all six of its copies are complete. A test seed without such a world
is listed as unscored and stays an open slot in every count.

## Commands

From the repository root, with Python 3.14, jax 0.12.1 and numpy 2.5.5:

    python -B study/moved_body_map/run_moved.py --freeze
    python -B study/moved_body_map/run_moved.py --batch 56,57,58 --out DIR --workers 3
    python -B study/moved_body_map/run_moved.py --outside FILE.npz --seed 66 --steps 200 --out DIR
    python -B study/moved_body_map/score.py --runs DIR --out FILE
    python -B study/moved_body_map/score.py --runs DIR --out FILE --check
    python -B study/moved_body_map/score.py --runs DIR --tables

--freeze advances no world. --batch and --outside need no git. Each copy runs in its own process
pinned to one core. Practice runs use worlds outside the test set.

Tests (OUTSIDE_WORLDS names a folder holding 66/spatial.npz and 67/spatial.npz):

    python -B -m unittest discover -s study/moved_body_map
