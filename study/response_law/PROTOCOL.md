# Protocol: exact counterexample/refinement loop for the pair-response law

Pre-registered before any measured enumeration. Branch `study/pair-response-law`,
owned path `study/response_law/` only. Exact finite mathematics; stdlib only;
single core; the exact checker must complete in < 30 CPU s and < 512 MiB with a
wall-clock guard; no simulation sweeps, no external services, no new spend.
Evidence is committed as machine-readable JSON. No novelty or universality
claims: insufficiency claims are explicit witnesses, sufficiency claims are
proved identities.

## Model (exact, integers only)

- Ring Z_n with n >= 4. Binary state x: Z_n -> {0,1}, sites x_0..x_{n-1}.
- Nearest-neighbor mixing strength lam in {0,1}:
  inflow u_0(x)_i = x_i (feed locally), inflow u_1(x)_i = x_{i+1}
  (transport one site before feeding). This is the intervention: lam 0 -> 1.
- Summed nonlinear (quartic) gain:
  G_lam(x) = sum_i u_lam(x)_i * x_{i+1} * x_{i+2} * x_{i+3}.
- Intervention response (treatment minus matched control on the SAME state):
  R(x) = G_1(x) - G_0(x).
  Stencil {i, i+1, i+2, i+3}: 4 distinct sites; polynomial degree 4.

## Statistic families (feature classes)

Width-k window counts ck[v] = #{i : (x_i, ..., x_{i+k-1}) has little-endian
value v}. These span exactly the statistics sum_i f(x_i, ..., x_{i+k-1}).

- `pairs` (k=2): all directed cyclic pair statistics (sums over positions).
- `all_triples` (k=3): all three-site statistics.
- `quads` (k=4): all four-site statistics.
- `pairs+chosen`: pairs plus one width-3 count selected from failure (below).

## Stages (decision rules fixed in advance)

- Stage 1: group all 2^n states by `pairs`. A collision class has
  max_R - min_R > 0. Worst-case error lower bound for ANY deterministic
  predictor based on the features = max class spread s (any such predictor
  misses some state in the class by >= s/2). Report the max-spread witness.
- Motif selection (measured, not assumed; base size n=8): among all 8 width-3
  counts, choose the one separating the most Stage-1 collision pairs — pairs
  (A,B) with equal pair features and R(A) != R(B). Tie-break: more ones in the
  pattern, then smaller little-endian value. All 8 separation counts recorded.
- Stage 2: features = pairs + chosen count; same grouping and witness rule.
- Stage 2b: features = all_triples (beats every three-site statistic at once).
- Stage 3: features = quads. Sufficiency requires spread 0 at EVERY size.
- Sizes swept exhaustively: n in {4,5,6,7,8,9,10,11,12,13,14,16} (98,288
  states total, all enumerated exactly).

## Identities to verify exhaustively (not assume)

1. R(x) = c4[14] = #{i : (x_i,x_{i+1},x_{i+2},x_{i+3}) = (0,1,1,1)} at every
   swept size, every state (R computed from the mixing definition).
2. R(x) >= 0 at every state: one-step transport before feeding never decreases
   the summed gain.
3. R(x) = #{maximal 1-runs of length >= 3} for states with both symbols,
   verified for all states at n <= 10.
4. Fast bitwise evaluator == per-site reference loop, all states n <= 6 plus
   fixed samples; marginalization c3, c2 derived from c4 == direct counts.

## Negative controls (must pass before measurement is accepted)

- Valid pair collision accepted: ("11100100","11001100") at n=8 share pair
  features, R = 1 vs 0.
- Deliberately invalid pair REJECTED: ("11100100","11001011") at n=8 differ in
  pair features.
- Pair-level-only collision REJECTED at triple level: ("111010","110110") at
  n=6.
- Triple collision REJECTED at quad level: ("11101110","11011110") at n=8.
- Every reported witness re-verified: equal features, R inequality equals the
  claimed spread (guards against a buggy collision finder).

## Outputs

- `evidence.json`: model, motif selection with all 8 separation counts, per
  stage x size {states, classes, collision classes, collision states,
  collision pairs, max spread, witness {A, B, features, R_A, R_B, spread}},
  identity flags, controls, CPU seconds.
- `pair_response_law.py`: exact checker + stage driver + self-tests (the run
  aborts if any control or identity check fails).
- `test_pair_response_law.py`: standalone fast regression tests.
- `WRITEUP.md`: definitions, 3-line identity proof, stage table with witnesses,
  thresholds, known-by-construction vs measured, limitations.

## Claims discipline

Insufficiency = explicit witnesses at swept sizes, with run-length padding
families noted as the generalization mechanism. Sufficiency = the proved
identity (R is a linear functional of the width-4 window counts, hence
determined for every ring size). Feature family is consecutive-window
statistics on a binary ring only; no claims about other alphabets,
longer-range pair families, or the full transport engine.
