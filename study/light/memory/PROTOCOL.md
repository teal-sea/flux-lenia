# Direction from a vanished lamp: four prospective tests on shared starts (`memory-v1`)

Preregistration, frozen before any run of this roster. Private base
`58507f4a49d29dc6c93abff3b29f0cb30e6374c5` (public PR 19 plus an exact private copy of the previous
CPU controller).

Main question: after 100 dark steps, can a spatially uniform flash read the old lamp direction from
the hidden placement of light-sensitive material? The causal intervention preserves or erases
within-channel placement on the very same visible state. Three further proposals are tested on the
rosters below. These are engineering screens, not significance tests. A small forced slip,
persistent label separation or a threshold lag alone does not demonstrate memory, steering, intent
or propagation speed. Previous negative results stand. No retuning, repeat starts, replacement,
early success, training, food, changes to engine, prior studies, genomes or inputs, extension
experiment or publication. Raw output is committed to Git, on a private branch, before any screen
score.

## Substrate, starts and classes

CPU x64, 128 by 128, three channels, y increasing south (positive travel is south). One spawn at the
center and 360 updates of dark settling per species and seed. One split
`intact.common.split_start(native, 'scattered', seed)`: class 0 marked (40% of mass), class 1
unmarked (60%), each mass preserved. Both move on the shared total. Gains (marked, unmarked):
**minority** (1, 0); **dim** (0.4, 0.4) on the same labels (not blind); **dark** zero field and zero
gains. Lamps are the pinned `pN` and `pS` bytes. Light at t acts on t to t+1. Every non-dark arm is
run with both `first=pN` and `first=pS`.

T = `SPECIES_008_TENDRIL`, N = `SPECIES_016_NODULUS`, B = `SPECIES_029_BIFIDA`.

| group | screen starts |
| --- | --- |
| core | N, B seeds 3107..3110 |
| all-three | T, N, B seeds 3107..3110 |
| N-extra | N seeds 3111..3114 |

Smoke: seed 3197 once per species (core N, B; all-three T, N, B; no extras), settle 20.

## Schedules (local record time; smoke in parentheses; observed every 20 including 0 and last)

- `dark` (every start): T 1500 (140), core 2000 (160), N-extra 800. Each analysis uses only its own
  prefix through its last measurement.
- Memory (core): `write_min`, `write_dim`: first lamp 400 (40), dark 100 (20); ends 500 (60). Each
  gives four reads `read_{min|dim}_{keep|mix}_{flash|dark}`, local time reset to 0, 200 (40) long.
  Flash is float64 exactly 1.0 everywhere (`uniform`) with minority gains for both write kinds and
  both layouts; dark is fully dark. Passive bands are reinitialised and travel zeroed at read t=0.
  keep = exact write final state. mix: T = keep[0]+keep[1], r = keep[0].sum(yx)/T.sum(yx),
  marked = r*T, stack(marked, T - marked). Whole state equal by channel and cell to 1e-12; class by
  channel masses to relative 1e-10; exact array match to the recipe. Dark copies evolve
  independently. Absolute time of a read is local + 500 (smoke + 60).
- Recoil (all N): `recoil_on`, `recoil_off`, `recoil_switch`: minority first lamp 400 (40), then
  400 (40) of the same, of nothing, or of the opposite lamp. Exact fork at the switch.
- Sorting (all-three): `sort_switch`, `sort_off`: minority first 500 (60), then 1000 (80) opposite
  or released. `sort_dim`: dim first, then dim opposite, same schedule.
- Delay (core): `delay_min`, `delay_dim`: 1000 (80) first lamp, then 1000 (80) off.

Screen: 16 starts, 328 records (16 dark, 32 write, 128 read, 48 recoil, 72 sort, 32 delay), 144 path
jobs, 258160 physical updates. Smoke: 3 starts, 75 records, 33 path jobs, 6040 updates. The same
species and seed across tests is one block, not replication.

## Common scoring rules

y sign s = +1 for pN, -1 for pS: s times travel is positive **away from the old lamp**. Class travel
is the band travel weighted by that record's initial `tag_mass`; whole travel weights all six.
"Unmarked" and "blind" both mean class 1.

**Health** at every sample through the analysis endpoint: `body_report(samples, True)` empty
(includes adequate circular moments of whole and unmarked), unwrapped y-center increments below 32
in magnitude for both, and, at both ends of every block lit by `pN` or `pS`, both y centers inside
the open interval (38, 90). Dark and `uniform` blocks need no lamp sector. The first failure time
and reason are reported; values are given only before it. Numerical integrity is separate: a broken
body is not an artifact error. An unhealthy required history, including failed darkness, is a miss;
no replacement. No pass is borrowed from another start and different health subsets are not
compared. A missing geometric observable is a miss, not zero. Decisions use unrounded values.

## 1. Primary memory (8 core starts)

Required healthy: dark through 700, all four writes through 500, all 16 reads through local 200.
Required valid: `dark_equivalence` on all four writes (keep and mix dark copies: summed-class density
and cumulative whole travel agree at every sample within 1e-8, both recorded as
`density_max_abs`, `travel_max_abs`, `ok`).

For write kind X and each direction: E(X, layout) = whole travel of flash minus its paired read dark
at local 200; J(X) = E(X, keep) - E(X, mix). J_center is the same contrast of unwrapped total (whole)
circular y read displacements.

Prediction, in **each** direction: s J(min) >= 0.05 cells, s J(min) > |J(dim)|, and
s J_center(min) > 0. Support needs at least 6 of 8 complete starts to pass.

Reported: H = (J_N - J_S)/2 per write kind, the same contrast of flash alone, classes, raw and
adjusted signs, dim controls, dark mismatch counts, no favorable averaging; the number of starts
with both adjusted signs negative (the prediction is not inverted). Status distinguishes
`invalid_dark_twins`, `insufficient_healthy_starts` and `missed_prediction`.

Reporting clarification (pass rules and thresholds unchanged). A write that first failed at or
before t=500, recovered or not, leaves that lamp and write kind with no downstream read metric: E, J,
J_center, classes, flash alone, signs, and every H of that kind are null, not zero. A per-lamp
prediction or erasure flag is never true on an unavailable comparison or on one using invalid dark
twins (prediction uses both write kinds, erasure the min write). Raw read series, failure records,
`dark_equivalence` and unaffected metrics are kept; read health under `paths` is labelled
`local_read`, beside its parent write's health. Both-negative counts only complete matched histories
(healthy as required above, all four twins valid) and is shown with that denominator.

Stronger description "remix erases a readable direction": a primary pass **and**, in each direction,
s E(min, keep) >= 0.05 and |E(min, mix)| < 0.05. Count and whether six meet it are reported. A
primary interaction alone shows neither full erasure nor literal world-frame reversal.

## 2. Recoil (8 N starts)

Required healthy: dark through 800 and all six recoil paths. For each old lamp compare only t400 to
t800. All of: blind s travel(switch) > 0 in the world frame (toward the new lamp);
s (switch - off) >= 0.10 and s (switch - on) >= 0.10 for blind travel; each of the three blind bands
s (switch - off) > 0; and, for joint counterflow, marked s (switch - off) < 0. Both lamps must pass;
support is at least 6 of 8. Reported separately: the blind control alone, marked absolute movement,
marked and blind against both twins, and actual pre (0..400) and post signs. A relative displacement
is not called a literal reversal.

## 3. Sorting (12 all-three starts)

Eligible: dark healthy to 1500; at least 8 eligible required. s is the original side throughout.
U_k(t) = s (travel_k(t) - dark_k(t)); gap = U_marked - U_blind. Recoil of a side: blind U < 0 and
actual s blind travel < 0 at 500; U > 0 at 1500; and s times actual blind travel from 500 to 1500
> 0. A start passes if eligible, its switched, off and dim paths for both sides are healthy through
1500, and both `sort_switch` sides recoil. **Dim mimic**: the same recoil conditions on one healthy
`sort_dim` path; paths are counted, not pairs, full and eligible. Support: at least 6 passes and
fewer than 2 mimicking dim paths among eligible starts.

Stronger **in-place exchange**, on a recoil pass, both sides: marked U > 0 at 500, gap > 0 at 500,
switched gap < 0 at 1500, off gap at 1500 >= 0.8 times the gap at 500, and |whole q50 shift minus
dark| < 0.25 |switched gap| at both 500 and 1500. Support: at least 6 with the same eligibility and
dim veto. q10/50/90 against dark, gap retention, sign change, dim and dark-relative-only recoil are
reported separately. Counterflow after fragmentation is never a hit.

## 4. Delay (core)

Required healthy through 2000: dark and all four delay paths. A departure is class travel minus dark,
raw sign. Reported per lamp and treatment: departures at 200, 1000, 2000; the first 20-step sample
through 1000 with |departure| strictly > 0.05 per class (null if none); increments after release.

N, both lamps: marked crossing strictly before unmarked, both defined; unmarked departures of the
same raw sign under opposite lamps at 1000, each |.| >= 0.2; a further >= 0.1 from 1000 to 2000 in
the direction of the departure at 1000; and |change of (marked - unmarked departure)| < 0.05 over
that interval. Dim is judged by the identical test (a dim mimic needs healthy dark and dim pair).
Support: at least 3 of 4 N pass and fewer than 2 N dim mimics. Fewer than 3 healthy N is
inconclusive.

B, separate prediction: both lamps at 1000, |marked departure| > 0.2 and |unmarked| < 0.05; at least
3 of 4; dim shown. Fewer than 3 healthy B is reported inconclusive.

Also reported: simultaneous crossings, and whether every healthy start keeps the unmarked departure
below 0.05 at both 1000 and 2000 (and never crosses through 1000). Descriptive timing is not proof of
causal lag.

## Archive, smoke and score

`python -m study.light.memory.score --input DIR --out NEW_DIR` runs the strict
`memory.validate.verify` (schedules, roster, starts, samples, bounds, sources, interventions, forks;
controls derived independently), reads the archive only, and writes deterministic `score.json` and
`summary.txt`. Exit 2: invalid archive (including missing, forged or impossible data, never replaced
by zeros). Exit 0: any valid result, including a negative one. There is no bypass for synthetic data.

Archive: `manifest.json` (`schema: memory-v1`), `complete.json` (`records`, `payload_sha256`),
`starts/{species}__{seed}.npz`, `records/{id}.json`, `frames/{id}.npz`, at most 1.2 GB per mode.
Tolerances: physical mass relative 1e-10; tag mass relative 1e-9; tag against state 1e-9 absolute;
tag minimum >= -1e-10; physical minimum >= 0; input error 1e-12; one-step error 1e-10; travel error
1e-9.

Smoke is an integrity rehearsal only: no eligibility requirement, no scientific score, and any
dark-twin equivalence failure fails it. It can never produce a scientific pass.
