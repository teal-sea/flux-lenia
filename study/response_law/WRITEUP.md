# Pair-response law on binary rings: an exact counterexample/refinement loop

Study: `study/response_law/`, branch `study/pair-response-law`. Everything below is
exact integer arithmetic, exhaustively checked (98,288 states over n = 4..16) in
0.94 CPU s, stdlib only, one core. Protocol pre-registered in `PROTOCOL.md`
(commit bbdba06b) before any measured enumeration. Reproduce:
`python3 test_pair_response_law.py && python3 pair_response_law.py`.

## Model

Ring Z_n (n >= 4), binary state x. Nearest-neighbor mixing strength lam in {0,1}:
inflow u_0(x)_i = x_i (feed locally), u_1(x)_i = x_{i+1} (transport one site before
feeding). Summed quartic gain G_lam(x) = sum_i u_lam(x)_i * x_{i+1} * x_{i+2} * x_{i+3}.
The intervention response — treatment minus matched control on the same state — is

    R(x) = G_1(x) - G_0(x).

Stencil {i, i+1, i+2, i+3}: four distinct sites, polynomial degree 4.

## The law (identity, proved and exhaustively verified)

Since x_i in {0,1}, term-wise:

    R(x) = sum_i (1 - x_i) x_{i+1} x_{i+2} x_{i+3} = c4[0111](x) = #{i : window (0,1,1,1)}

and c4[0111] counts exactly the maximal 1-runs of length >= 3 (each is preceded by
a unique 0; all-ones ring gives 0). Two consequences, verified on every enumerated
state at every swept size:

- **R(x) >= 0: one-step transport before feeding never decreases the summed gain.**
- R is a linear functional of the width-4 window counts, so width-4 statistics
  determine R for every ring size (sufficiency by construction). The response
  provably needs order 4: witnesses below share ALL width-3 statistics yet differ in R.

> **Scope correction (editorial, added after the results).** "All width-3 statistics",
> "all triples" and "all pair statistics" in this writeup mean the counts of *consecutive*
> windows on the ring (pairs at distance 1, triples of three adjacent cells). Read "needs
> order 4" as "needs width 4 within consecutive-window families". The witnesses are not
> equal on arbitrary-offset statistics: `11110110` vs `11101110` differ on 45 of the 64
> offset pairs (a,b) of the triple histogram (x_i, x_{i+a}, x_{i+b}). The arbitrary-offset
> result is the separate [triple_law](../triple_law/WRITEUP.md) study.

## Stages (grouping all 2^n states by feature vector; spread = max R - min R in class)

Any deterministic predictor seeing only the features is constant on a class, so the
class spread s is a worst-case error lower bound (it misses some state by >= s/2).
Max spreads measured:

    n              :  4  5  6  7  8  9 10 11 12 13 14 16
    pairs          :  0  0  1  1  1  1  1  1  2  2  2  3
    pairs + c111   :  0  0  0  0  1  1  1  1  2  2  2  3
    all triples    :  0  0  0  0  1  1  1  1  2  2  2  3
    quads          :  0  0  0  0  0  0  0  0  0  0  0  0   (sufficiency)

**Stage 1 (pairs = all directed cyclic pair statistics, sums over positions).**
Pairs determine R through n=5 and fail from n=6. First witness: `110110` vs
`111010` (n=6), identical pair features, R = 0 vs 1. At n=8 there are 18 pair
classes, 3 collision classes, 940 collision pairs [editorial: unordered pairs of states inside
collision classes, including pairs with equal R; this is `stages.pairs["n=8"].collision_pairs`
in `evidence.json`]; at n=16, 56,768 of 65,536 states
(87%) sit in a collision class, worst spread 3: `1111111110101010` (1-runs
{9,1,1,1}, R=1) vs `1110111011101110` (1-runs {3,3,3,3}, R=4). Any pair-based
predictor misses one of these by >= 3/2.

**Motif selection (measured, from the stage-1 failure mass at n=8).** Of the 416
stage-1 collision pairs [editorial: the 416 of those 940 pairs with R(A) ≠ R(B), the
definition in PROTOCOL.md and `motif_selection.collision_pairs` in `evidence.json`; each
motif count below is how many of the 416 it separates], separation counts by width-3 motif: `111` 384, `011` 384,
`110` 384, `010` 384, `000`/`100`/`001`/`101` 128 each. Pre-registered tie-break
(more ones) selects the interpretable **`111` pile-up count**. This is a greedy
choice from failures, not a claim that `111` is uniquely natural.

**Stage 2 (pairs + chosen `111` count).** Adding it kills every collision through
n=7 — a real refinement — but new collisions appear from n=8. Witness:
`11110110` (1-runs {4,2}, R=1) vs `11101110` (1-runs {3,3}, R=2); both have
c111 = 2, identical pair features.

**Stage 2b (all three-site statistics).** The same witness defeats every
width-3 statistic simultaneously (their full count vectors coincide). At n=16,
`1111110110110110` ({6,2,2,2}, R=1) vs `1110111011101110` ({3,3,3,3}, R=4):
identical width-3 counts, spread 3. At every swept size the max spread equals the
pairs+`111` stage: the extra seven motifs did not shrink the worst class here,
though the family is strictly stronger in principle.

**Stage 3 (quads = all four-site statistics).** Spread 0 at every swept size, as
the identity forces: no predictor error is possible once width-4 window counts are
known, at any ring size.

## Necessity generalizes (constructed, checked at sampled sizes)

Inserting extra (1-run, 0-run) pairs into a witness preserves feature equality
while keeping R different, so collisions exist for all n >= 6 (pairs; {3,1} vs
{2,2} padded) and all n >= 8 (triples; {3,3} vs {2,4} padded). The sweep confirms
collisions at every measured size above each threshold, with spreads growing
(1 -> 2 at n=12 -> 3 at n=16).

## Constructed vs discovered

- Known by construction/proof: the model and response; the identity R = c4[0111]
  (3-line argument, verified on all 98,288 states); sufficiency of width-4 counts
  for all n; non-negativity of the transport gain; the padding families.
- Discovered by measurement: the collision witnesses, the thresholds (pairs fail
  from n=6, all triples from n=8), the motif separation ranking, the collision
  mass (87% of states at n=16), and the spread-growth table.

## Controls (all pass, run before and within the measurement)

- Deliberately invalid pair REJECTED: `11100100` vs `11001011` differ in pair
  features; the checker refuses it as a collision.
- Valid collision accepted: `11100100` vs `11001100`, R 1 vs 0.
- A pairs-only collision (`111010` vs `110110`, n=6) is rejected as a
  triples-level collision; a triple collision (`11101110` vs `11011110`, n=8) is
  rejected at quad level.
- Every reported witness is re-verified (features equal, R values, spread) before
  being written to evidence.

## Scope and limitations

Feature families are consecutive-window statistics on a binary ring: not
all-distance pair correlations, not larger alphabets, not the full transport
engine. The conceptual tie is transport-before-feeding: the exact model isolates
the same question (does a pairwise summary predict the gain change from moving
food before feeding?) in a setting where every claim is an integer. No novelty
or universality claims are made; the sufficiency statement is proved, the
insufficiency statements are witnessed.

Raw machine-readable evidence: `evidence.json` (model, motif ranking, per
stage x size class statistics and witnesses, identity flags, controls, timings).
