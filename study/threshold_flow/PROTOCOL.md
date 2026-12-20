# Threshold-flow forecast — precommitted protocol

Branch `study/threshold-flow`, base `8747b22a76a6f30a3ad10326e0ec151c7a2ef9b9`. This file,
`run_fixture.py` and `test_threshold_flow.py` (selector, forecast, scorer, gates) are
committed BEFORE any prediction is frozen and before any new outcome is computed. Before
this commit only geometry ran (`--select`, the tests), plus a guarded pre-transport
forecast smoke test on the PRIOR q19 p2 pair whose values were neither printed nor used.
Author: Claude Opus 5.5, scientist role. One CPU (taskset -c 0), JAX CPU float64.

## Fixed design (unchanged from marked_l)
`build_run('SPECIES_001_OSCILLIS', 442, 'treat', True, 'per_channel', 3.0, 10.0)`, zero
light, 128x128 torus tiled from a 16x16 tile, site types S0/S1 and the 70/30 food split
exactly as `study/marked_l/run_fixture.py` (helpers imported unchanged). On arm
food_sense = 10, off arm food_sense = 0, same initial arrays, one step of
`nutrient.rollout_logged`.

## Geometry (frozen selector `select()`)
`random.Random(20261220)`; each trial draws `q = randrange(256)` then
`p = randrange(65536)`, no other draws. Skip q = 19; reject unless
`TR.q_nonsymmetric(Q)` and `TR.p_nonsymmetric(P)`; X = Q⊗P, Y = Q⊗rot180(P). Reject if
X ≅ Y, or if either class (torus translations × D4 × complement) equals a class of the
14 prior layouts (pair_response 4x4 tile and its complement tiled to 16x16; q19 with
p = 2, 3, 4, 7, 11, 13, X and Y) or of any field already accepted. First 12 accepted
pairs, max 10000 trials, no other selection, no replacement. Gates (fail closed):
exact equality of all ordered 8-bin triple histograms for all 65,536 (d,e) per tile
including repeated positions, 68 full-torus lift spot checks per pair, noncongruence,
24 new classes disjoint from the 13 prior classes, density 1/2, checker controls
(translation 0 mismatches, one flipped site > 0).

## Forecast (parameter free, starting state only)
For each layout and channel, evaluate ONLY the pre-transport displacements d_on, d_off of
the starting state (`perceive → food_features → sensorimotor → flow_field`, fixed engine
weights). With a_i = Σ_c A_ci, k = food.uptake = 0.05, θ = food.threshold = 0.3,
h(a) = (1 − e^{−ka}) a²/(a² + θ²), w_i = F_i h′(a_i):

  **R̂ = Σ_{s,c} A_sc [bil(w, s + d_on,sc) − bil(w, s + d_off,sc)] / Σ_i F_i**

(bil = periodic bilinear sample). This pulls a fixed marginal map back onto the sources;
it does not construct the next density and uses no reintegration, reaction, step,
rollout or outcome. During `--freeze` all of `nf.reintegrate/step/rollout` and
`nu.react/react_stats/diffuse/_step_core/step/rollout/rollout_logged` are replaced by
functions that raise. No fitted scale, no refit. Prediction for a pair:
**predicted = R̂_Y − R̂_X**. Cost disclosure: the forecast uses the fixed engine's brain
weights and two full sensorimotor forward passes per layout; it is not a cheap geometric
statistic. Same-data decomposition (two-valued inputs, exact): w = w0 + (w1 − w0)·B so
R̂ = [(w1 − w0)/ΣF] × Σ A [bil(B, s+d_on) − bil(B, s+d_off)] (fixed factor × change in
mass moved onto S1 sites).

## Commits
1. This protocol + code + tests. 2. `frozen/predictions.json` (top-level `rows`: q, p,
X_tile, Y_tile, Rhat_X, Rhat_Y, predicted, plus input/flow digests, selection log,
geometry gates, engine file hashes, JAX provenance), before ANY outcome incl. off arms.
3. `results/raw.json` + `REPORT.md`, measured by `--measure <frozen SHA>` which refuses
unless HEAD = frozen SHA, tree clean, frozen file byte-identical to that commit, outputs
absent. Corrections after unsealing go in separate files/sections, never edits to the
rule or to the frozen/raw files.

## Measurement gates (fail closed)
Selection reproduced; geometry gates; engine files unchanged; forecast replay
bit-identical and input/flow digests equal to frozen, both before any step; on and off
arms from the same input digests; inputs unchanged by the step; finite; conservation
drift < 1e-12; repeat of pair01 X_on bit-identical; translations (1,0),(0,1),(1,1),(2,3)
of pair01 X; zero-food no-op eats exactly 0; eaten bounds.
Noise N = max(|ΔR| translations, repeat residual); margin M = max(1e-12, 20N).

## Scoring (frozen `score()`)
Target per pair: **g = (Y_on − Y_off) − (X_on − X_off)** (fractions of initial food).
Baselines: zero-gap prediction 0; equal-treated-feeding prediction −(Y_off − X_off)
(uses the OFF measurements; the rule is frozen here but is not available to the
starting-state forecast). **Pass iff all gates hold for all 12 pairs AND
MAE_forecast < MAE_baseline − M for EACH baseline.** Otherwise fail (or gate_failure).
Reported: MAEs in pp, sign hits (|g| ≤ M excluded from hits, kept in the denominator 12),
per-pair contrasts, counts of negative g and negative R = on − off over 24 layouts,
"leader takes the bigger hit" (leader = higher off), rank reversals between off and on;
unresolved controls count as non-wins. Historical 14/14 negative R, 7/7 leader bigger
loss and 3/7 rank flips are retrospective only and not part of the test.

One freeze, one measurement invocation, no reruns, no tuning, no substitutions.
