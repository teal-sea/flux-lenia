# Triple-blind one-step fixture — precommitted protocol

Branch `study/triple-response` from `9c8b758e9264e1ccfcf6cd4be1bf3eb7ec86a49e`
(pair fixture results; pair protocol precommit `5eeaeadbaef5c1c78ef6df8f33d85d9ddb879abc`;
upstream merge `2d31b5413c8f0ad16f8a0cef00dd5a065cbbe436`). Companion code:
`run_fixture.py` (same directory, same commit). This document and the runner are
committed BEFORE any engine response measurement. Only `--geometry-only` (no
engine import) was executed before this commit. Author: Claude Opus 5.5
(Claude subscription), scientist role — not an evaluator.

## Question

The pair fixture (`study/pair_response/`) showed that all oriented PAIR histograms
do not determine the OSCILLIS sensor response. Stronger question: do ALL ordered
THREE-site histograms of the full world state — the 8-bin histogram of
(site type at z, at z+d, at z+e) for EVERY ordered pair of offsets (d, e) on the
128-torus, repeated positions included — determine the one-step sensor response?

**H0 (sufficiency):** two states with identical full-state three-site histograms
at every (d, e) have identical sensor response R.

## Construction (frozen; chosen by geometry only)

Signed fields s = ±1 (1 → site type S1, −1 → S0), factorised:
`s_X(4b + i) = Q(b) P(i)`, `s_Y(4b + i) = Q(b) P(3 − i)` (P rotated 180° inside
each 4x4 block, Q unchanged). Q is a 4x4 grid of blocks with `Q(b + (2,0)) = −Q(b)`.
Tile 16x16, tiled 8x8 on the 128-torus (16 | 128).

Why it works: s(z + (8,0)) = −s(z), so every odd correlation (mean and all
three-point products) is zero for both fields; in the group ring of Z_16²,
the autocorrelation is Q(x⁴)Q(x⁻⁴)·P(x)P(x⁻¹), invariant under reversing P
alone. The 8-bin triple counts are (1/8)[N + Σ±(pair correlations) ± triple
correlation], so they match exactly. Reversing BOTH factors is a global
180° rotation (congruent); reversing one is generically not.

**Selection rule (frozen, in `select_pair`)**: enumerate q = 0..255 (outer; bits
→ top two rows of Q, bit 1 → −1), p = 0..65535 (bits → P row-major); take the
first pair with Q having no nontrivial D4 symmetry up to ±translation, P having
no nontrivial D4 symmetry, X and Y NOT congruent under all torus translations ×
D4 × global complement, and at least one four-site 1111 count (3 offsets from
the 4x4 window, 455 shapes) differing. Geometry-only dry run selected
q = 19, p = 2 (Q rows `--++/-+++`, P = all +1 except −1 at (0,1)); the engine
was not run.

Site types, food split (70/30 on S0/S1, total food = total body mass) and
engine configuration are identical to the pair fixture:
`build_run('SPECIES_001_OSCILLIS', 442, 'treat', True, 'per_channel', 3.0, 10.0)`,
zero light asserted, off arm `dataclasses.replace(cfg, food_sense=0.0)`.

## Gates (all must pass for any verdict)

- g1 exact integer 8-bin equality for all 65,536 (d, e) on the 16x16 tile.
- g2 lifting: both 128 fields equal their tiled tile and are exactly 16-periodic
  (so torus counts = 64 × tile counts); plus 68 seeded full-torus brute-force
  (d, e) checks (incl. repeated positions) equal to each other and to 64 × tile.
- g3 checker controls: translated X passes; Y with one flipped tile site flagged.
  Reported only: non-antiperiodic Q0 control.
- g4 X, Y noncongruent (translations × D4 × complement); congruence checker
  detects global 180° (both factors reversed), complement and translation of X;
  ≥1 four-site count differs.
- g5 full-resolution construction (fields tile exactly; exactly two site values).
- g6 bit-exact determinism (repeat X_on). g7 finite. g8 body+food drift < 1e-12.
  g9 zero-food no-op eaten exactly 0 in both arms. g10 0 ≤ eaten ≤ food.

## Observable and decision rule (thresholds identical to the pair fixture)

obs(Z, arm) = eaten in one `engine.nutrient.rollout_logged(..., 1)` step / total
initial food. R(Z) = obs(Z,on) − obs(Z,off). D = |R(X) − R(Y)|.
N = max over translations {(1,0),(0,1),(1,1),(2,3)} of |ΔR| and the repeat
residual; margin M = max(1e-12, 20 N). VERDICT = COUNTEREXAMPLE iff all gates
pass and D > M; NULL if gates pass and D ≤ M (reported as an honest null, not
retried); otherwise GATE_FAILURE. Half-gap bound B = max(D − 2N, 0)/2.

## Scope

One step, one species, one gain, one pre-selected pair. No sweep, no reruns to
improve a verdict, no re-tuning. A crash from a code defect is fixed, committed
and disclosed under Deviations; measured values are never adjusted. Raw record:
`results/raw.json` (schema `triple-blind-one-step/1`).
