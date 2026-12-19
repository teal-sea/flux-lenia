# Triple-blind 0111 law: equal full triples, different response

Branch `study/triple-law`. Protocol precommitted at `58b3d1e8` (before any search).
Stdlib only, one core, every script < 40 s (`taskset -c 1 timeout 40s`).

## Result (T1, strong target: met)

Two binary tiles on the 2 x 32 torus (dimensions divide 128):

    X = 00000010101011001111110101010011      Y = 00001010001000101111010111011101
        11111101010100110000001010101100          11110101110111010000101000100010

(row 1 = complement of row 0; files `witness_{X,Y}_2x32.txt`).

- All eight joint bins N_{a,b}(s) agree for **every** ordered offset pair (a,b) in G x G,
  repeats included: 4,096 offset pairs, 32,768 bin counts, counted directly. Hence all
  pair (4-bin, every 2D offset) and density statistics agree too.
- The original law R = #horizontal cyclic 0111 windows differs: **R(X) = 2, R(Y) = 6**.
- Not congruent: no translation composed with any rectangle symmetry (id, row flip,
  column flip, rot180) and optional complement maps Y to X (checked exhaustively).
- Separating four-cell motif: the horizontal line {(0,0),(0,1),(0,2),(0,3)} (1111):
  6 vs 2. It is the first stencil the verifier tries, and the identity below says it is
  the *only* term of R that can differ.
- Underlying ring (1 x 32 torus, smallest |G| found): same strings as row 0, all 1,024
  offset pairs equal, R = 1 vs 3, C1111 = 3 vs 1, not rotation/reflection/complement related.
  The 2 x 32 and 4 x 32 tiles are the homomorphic lifts x(i,j) = r(j + c i), c = 16, 8.

## Exact identities (proved; checked by machine)

**(I) 0111 decomposition.** On {0,1}: (1-x0)x1x2x3 = x1x2x3 - x0x1x2x3, and summing over
the torus (translation invariance) gives

    R(x) = C111(x) - C1111(x),   C111 = M_{0,e,2e},  C1111 = M_{0,e,2e,3e}.

Checked on all 65,536 4x4 tiles and on every enumerated ring.

**(II) Triple-blind response theorem (reusable).** Let F(x) = sum_p f(x_{p+S}) for a
finite stencil S and any f: {0,1}^S -> Z, with unique multilinear expansion
f = sum_{A subset S} c_A prod_{d in A} x_d. Put M_A(x) = sum_p prod_{d in A} x_{p+d}.
If X ~3 Y (all eight bins equal for all (a,b), repeats included), then

    F(X) - F(Y) = sum_{|A| >= 4} c_A (M_A(X) - M_A(Y)).

Proof: for |A| <= 3, translate A to contain 0, A = {0,a,b} (repeats allowed), so
M_A = N_{a,b}(111), equal by hypothesis; the rest is linearity. Conversely the 111 bins
for all (a,b) recover all 8 bins by inclusion-exclusion, so ~3 is exactly "all M_A with
|A| <= 3 agree". For the 0111 law: **R(X) - R(Y) = C1111(Y) - C1111(X)**; a pair of ~3
tiles separates R iff it separates the single surviving fourth-order term, the
horizontal 4-line. Checked on the witness for 25 random degree<=3 polynomials (dF = 0)
and 25 random polynomials with degree-4/5 terms (dF = degree>=4 part exactly).

**(III) Antiperiodic lemma.** With sigma = 2x - 1, if sigma_{p+h} = -sigma_p for all p,
then every odd-order correlation sum_p sigma_{p+d1}...sigma_{p+dk} (k odd) is 0
(substitute p -> p+h). Since x = (1+sigma)/2, all <=3-point bins of an antiperiodic x
are determined by density 1/2 and the pair autocorrelation. So two antiperiodic
homometric patterns are automatically ~3; separation must come from 4-point terms.
Expanding C1111 = (1/16) sum_p prod_k (1 + sigma_{p+ke}), all terms of order <= 3 cancel
between ~3 tiles, so dR = -(1/16) d[sum_p sigma_p sigma_{p+e} sigma_{p+2e} sigma_{p+3e}].

**(IV) Obstruction for the reversed-factor product (honest negative).** Products
sigma(p) = u(L1 p) v(L2 p) with (L1,L2) a torus automorphism, u antiperiodic, and
v -> v reversed are ~3 (all correlations factor; odd ones vanish via u; reversal keeps
autocorrelation). But the 4-line stencil is an arithmetic progression, hence centrally
symmetric, so its 4-point correlation is reversal-invariant: this family **can never**
separate R. That is why the witness came from enumeration, not that construction.

## Search (as precommitted, S1 then S2; S3 not needed)

S1, exhaustive antiperiodic rings (x_{t+L/2} = 1 - x_t), grouped by autocorrelation:

| L | patterns | autocorrelation classes | classes with differing R |
| --- | --- | --- | --- |
| 8 | 16 | 2 | 0 |
| 16 | 256 | 12 | 0 |
| 32 | 65,536 | 1,040 | 22 |

Witness by the precommitted rule (max |dR| = 2, then lexicographic). The L = 8 null is
also proved by hand: sigma = (a,b,c,d,-a,-b,-c,-d) gives line 4-point sum
2(abcd - abcd + abcd - abcd) = 0. L <= 16 is a measured null within the antiperiodic
family only, not a lower bound over all ~3 pairs.

## Controls (all pass; `evidence_tests.json`)

Broken pair (one cell flipped in Y): rejected, 4,096/4,096 offset pairs mismatch.
Density-preserving swap: rejected (3,915 mismatches). Translation by (1,2): reported ~3
and translation-related (also (0,18), since the lift has period (1,16)). Column flip of
X: reported as dihedral congruence. Antiperiodic lemma: max |3-point sigma sum| = 0.

## Verifier (independent of any engine)

`verify_tiles.py X Y [--json] [--stencil-cap=N]`, X/Y = `rows/joined/by/slashes` or
`@file`. Same-size arbitrary binary tiles. Counts every pair bin at every offset and
every triple bin at every (a,b) directly with row bit-ops; reports mismatch counts and
the first mismatch, density, R, C111, C1111, all translations X->Y, all
dihedral/complement congruences, and the first differing four-cell stencil {0,a,b,c}
(bounding-box order, capped). Cost O(|G|^2 * 8 * m): 2x32 in ~0.3 s, 4x32 ~1.7 s; past
~16x16 it slows (minutes at 32x32).

## Replay

```bash
cd study/triple_law
taskset -c 1 timeout 40s python3 search.py          # S1/S2, writes evidence_search.json (~13 s)
taskset -c 1 timeout 40s python3 test_triple_law.py # 16 checks, exit 0 (~2 s)
taskset -c 1 timeout 40s python3 verify_tiles.py @witness_X_2x32.txt @witness_Y_2x32.txt --json
```

## Limits

- The 2D witnesses are homomorphic lifts of a 1D ring witness (period (1,16)); no
  intrinsically 2D (non-lifted) witness was searched for (no 8x8 / 4x8 enumeration).
- Statement concerns the exact binary 0111 law only; nothing about OSCILLIS dynamics.
- Smallest-size claims are within the antiperiodic family; non-antiperiodic ~3 pairs
  with |G| < 32 were not enumerated.

## Deviations

One test assertion was corrected after first run: the translation control expected the
translation list to equal [[1,2]] exactly, but the lifted tile has a period, so (0,18)
is also valid; the check now requires [1,2] to be present. No target or rule changed.
