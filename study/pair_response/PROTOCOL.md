# Pair-blind one-step fixture — precommitted protocol

Branch `study/pair-blind-response` @ 2d31b541 (worktree `flux-pair-blind-response`).
Companion code: `run_fixture.py` (same directory, same commit). This document is
committed BEFORE any measurement; the decision rule below is frozen.

## Question

Do ALL spatial pair statistics of the full world state — the oriented pair
histograms of complete site states (every A channel, every genome row, the
lineage tag, and the food field) at every offset of the 128-torus — determine
the actual OSCILLIS food-sensor response, measured as one engine step's eaten
fraction with the sensor on minus off?

**H0 (sufficiency):** for any two states with identical full-state oriented pair
histograms at every offset, the sensor response R is identical.

## Construction (fixed before measurement)

- Species/parameters: `build_run('SPECIES_001_OSCILLIS', 442, 'treat', True,
  'per_channel', 3.0, 10.0)` — the documented configuration (per-channel exact
  genome transport, contact repulsion kappa 3, food-sensing gain 10, documented
  `Food()` parameters, W1f from the species' crc32 seed). Constant zero light
  asserted.
- Binary tile T = rows `1111/0100/0110/0100` (density 8/16 = 1/2); Y uses the
  complement. Both tiled 32x32 on the 128-torus.
- Two full site types (binary 0 -> S0, 1 -> S1):
  - S1 "tissue, lineage A": A_c = spawn_peak * channel_mix_c (the species'
    documented spawn amplitudes, seed-deterministic as in
    `scripts/food_selection.py`), genome +u, tag +1,
    food 0.3*(Atot_S0+Atot_S1).
  - S0 "medium, lineage B": A_c = Food.threshold/3 each (Atot = theta = 0.3,
    the documented half-rate density), genome -u, tag -1,
    food 0.7*(Atot_S0+Atot_S1).
  - u is the fixed lineage axis (seed 20261103). Total food = total body mass
    (the documented convention), split 70/30 across the two site types; food is
    nonuniform, body densities nonzero everywhere.
- Why pair statistics match (verified by integers in code): for any periodic
  binary pattern with density 1/2 the complement has identical oriented pair
  histograms at every offset (#00(d) = N-2n1+m(d), #11(d) = m(d),
  #01(d) = #10(d) = n1-m(d)). The fundamental cell (4x4, 16 cyclic offsets) is
  verified exactly; the 128-torus check follows because both fields are exactly
  period-4 (asserted) AND is verified independently by integer brute force over
  all 16,384 offsets. A one-site-flipped broken pair must be flagged (negative
  control); a pure translation must pass (positive control).
- X and Y must differ in higher-order statistics (at least one integer triple
  count differs; asserted and reported).

## Arms and observable

- on: cfg as built (food_sense 10). off: `dataclasses.replace(cfg,
  food_sense=0.0)` — identical weights (including W1f) and everything else;
  the off branch is untraced at 0.0 by the engine's design.
- One actual engine step: `engine.nutrient.rollout_logged(..., n_steps=1)` —
  the same code path `scripts/food_selection.py` uses for its eaten logging.
- obs(Z, arm) = eaten_total(step) / total_initial_food(Z).
- Sensor response R(Z) = obs(Z, on) - obs(Z, off).
- Primary gap D = |R(X) - R(Y)|. Secondary (reported): D_on =
  |obs(X,on) - obs(Y,on)|.

## Controls and gates (all must pass for any verdict)

- g1 fundamental-cell pair equality (16 offsets, exact integer counts).
- g2 full-torus pair equality (16,384 offsets, exact integer brute force).
- g3 negative control flags a one-site-flipped broken pair (cell and torus);
  positive control passes a pure translation.
- g4 X != Y and at least one integer triple statistic differs.
- g5 full-resolution construction: every field equals its tiled 4x4 fundamental
  cell exactly, is exactly period-4, and takes exactly the two site-type values.
- g6 bit-exact determinism of a repeated run (arrays and scalars).
- g7 all engine outputs finite.
- g8 body+food total conserved over the step, relative drift < 1e-12.
- g9 zero-food no-op: eaten exactly 0.0 in both arms.
- g10 0 <= eaten <= total food * (1+1e-12).

## Decision rule (frozen)

- Noise envelope N = max over translation controls {(1,0),(0,1),(1,1),(2,3)} of
  |R(X shifted) - R(X)|, together with the repeated-run residual.
- Margin M = max(1e-12, 20*N).
- VERDICT = COUNTEREXAMPLE iff all gates pass AND D > M.
  Otherwise NULL (if gates pass) — reported as an honest null with D and N.
- Half-gap bound: any deterministic predictor of R from all spatial pair
  statistics alone must miss R(X) or R(Y) by at least B = max(D - 2N, 0)/2
  (numerical, from this fixture only).

## Scope and honesty rules

- Single small 4-way one-step fixture (X, Y x on, off). Not a rollout; no
  claim about long-run selection, other species, or naturally reached states.
- One invocation, thresholds fixed above; no re-tuning after seeing numbers,
  no reruns to improve the verdict.
- If the fixture crashes on a code defect, the fix is committed and disclosed
  under Deviations in REPORT.md; measured values are never adjusted.

## Fixed response shape

Raw machine record: `results/raw.json` (schema `pair-blind-one-step/1`) with
keys: meta (host, CPU affinity, versions, git SHA, dirty flag), config,
site_types, pair_statistics (cell table, torus summary, controls, triples),
measurements (4 primary runs with array digests, translations, repeat, no-op,
conservation), response (R(X), R(Y), D, D_on, N, margin, verdict,
half_gap_bound). REPORT.md quotes these fields verbatim.
