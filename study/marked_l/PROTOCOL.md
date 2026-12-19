# Marked-L prediction — precommitted protocol

Source revisions: branch base `ee1702af241014dea401fe236bbe291a33285986`; fitted
rule from the triple-blind results `35e0f398` (`study/triple_response/results/raw.json`).
This file, `run_fixture.py`, `test_marked_l.py` and `frozen/selection.json` are
committed BEFORE any engine call. Only geometry (`--freeze`, no engine import)
ran before this commit. Author: Claude Opus 5.5, scientist role.

## Frozen rule under test
L = number of 16x16-tile placements whose cells {(0,0),(0,1),(0,2),(1,0)}
(row, col; `###/#..`) are all S1. Prior pair: L_X = 66, L_Y = 71,
R(Y) − R(X) = 9.1164844e-05. Fitted rule:
**ΔR = R(Y) − R(X) = 1.823296881914224e-05 × (L_Y − L_X)** (fraction of initial
food; × 100 = percentage points). R = eaten_frac(on) − eaten_frac(off), one step.

## Inputs (geometry only, `frozen/selection.json`)
Same family and admissibility as `triple_response/select_pair` (s_X = Q⊗P,
s_Y = Q⊗rot180(P), Q antiperiodic; Q, P nonsymmetric; X ≇ Y under translations ×
D4 × complement; ≥1 four-site 1111 count differs). Order q = 0..255, p = 0..65535.
Every field must be in a NEW class (translations × D4 × complement) relative to
the prior X, Y and to all earlier selected fields.
- Primary: first admissible pair with L_X = L_Y AND equal 16-bin histograms on
  horizontal 4-line, vertical 4-line and 2x2 square (fallback L only: not needed).
  Selected q = 19, p = 3, L = 70 / 70. **Prediction: ΔR = 0.**
- Panel: next 4 admissible pairs with L_X ≠ L_Y (excluding primary classes):
  (19,4) ΔL = +3, (19,7) −1, (19,11) −3, (19,13) −5; predictions slope × ΔL.
  (All four also match the three line/square motifs; not a selection criterion.)

## Engine, controls, gates (identical to triple_response)
`build_run('SPECIES_001_OSCILLIS', 442, 'treat', True, 'per_channel', 3.0, 10.0)`,
zero light, off arm food_sense = 0, site types and 70/30 food split unchanged,
`nutrient.rollout_logged(..., 1)`. Gates: g1 exact 8-bin triple equality on all
65,536 (d,e) for every pair; g2 68 full-torus spot checks per pair; g3 checker
controls; g4 noncongruence for every pair; gL exact L (tile and 64× torus);
g5 construction; g6 repeat bit-identical; g7 finite; g8 drift < 1e-12;
g9 zero-food no-op; g10 eaten bounds. Noise N = max over translations
{(1,0),(0,1),(1,1),(2,3)} of primary X |ΔR| and repeat residual; M = max(1e-12, 20N).

## Decision rules
- Primary: all gates pass and |ΔR| ≤ M → `prediction_held_null_gap` (a tie does
  not establish a law); |ΔR| > M → `prediction_refuted_gap` (no exact predictor
  of R from all triples + this L count); otherwise `gate_failure`.
- Panel: per pair |obs − slope·ΔL| vs |obs − 0|; signed hit iff |obs| > M and
  sign(obs) = sign(ΔL). `fitted_beats_zero` iff MAE_fit < MAE_zero AND ≥ 3/4
  signed hits; else `fitted_not_better`. All values reported, including nulls.

One invocation, no reruns, no tuning, no substitutions. Raw: `results/raw.json`.
