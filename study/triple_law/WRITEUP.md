# Triple-blind 0111 law: equal full triples, different response

Branch `study/triple-law`. Protocol precommitted at `58b3d1e8` (before any search).
Stdlib only, one core, every script < 40 s (`taskset -c 1 timeout 40s`).
Witness re-selected after `8270ea0b` (tie-break repair, see Deviations); the previous
witness and its evidence remain readable via `git show 290ea9dc:study/triple_law/<file>`
[editorial: `290ea9dc` is the public commit carrying private source revision `8270ea0b`;
see [PROVENANCE.md](../PROVENANCE.md)].

## Result (T1, strong target: met)

> **Editorial note (added after the results).** The precommitted rule selects the smallest
> |G|, which is the 1x32 ring (1D witness, `0111` counts 1 vs 3). The 2x32 tile below is
> one of its 2D lifts, shown as the 2D representative; the 4x32 lift gives 4 vs 12. All three
> were checked. None of them is a simulator layout.

Two binary tiles on the 2 x 32 torus (dimensions divide 128):

    X = 00000000101011001111111101010011      Y = 00000100010000101111101110111101
        11111111010100110000000010101100          11111011101111010000010001000010

(row 1 = complement of row 0; files `witness_{X,Y}_2x32.txt`).

- All eight joint bins N_{a,b}(s) agree for **every** ordered offset pair (a,b) in G x G,
  repeats included: 4,096 offset pairs, 32,768 bin counts, counted directly. Hence all
  pair (4-bin, every 2D offset) and density statistics agree too.
- The original law R = #horizontal cyclic 0111 windows differs: **R(X) = 2, R(Y) = 6**.
- Not congruent: no translation composed with any rectangle symmetry (id, row flip,
  column flip, rot180) and optional complement maps Y to X (checked exhaustively).
- Separating four-cell motif: the horizontal line {(0,0),(0,1),(0,2),(0,3)} (1111):
  10 vs 6. It is the first stencil the verifier tries, and the identity below says it is
  the *only* term of R that can differ.
- Underlying ring (1 x 32 torus, smallest |G| found): same strings as row 0, all 1,024
  offset pairs equal, R = 1 vs 3, C111 = 6 vs 6, C1111 = 5 vs 3, not
  rotation/reflection/complement related. The 2 x 32 and 4 x 32 tiles are the homomorphic
  lifts x(i,j) = r(j + c i), c = 16, 8 (4 x 32: R = 4 vs 12, triples equal).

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

Proof: for A empty the sum is |G| on both tiles. For 1 <= |A| <= 3, translate A
to contain 0 and write it as {0,a,b} (repeats allowed), so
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
Scope: this is only for factors on *independent* coordinates, (L1,L2): G -> G1 x G2 a
group isomorphism, so every correlation sum factors exactly. It is **not** a claim about
block products in general (e.g. Kronecker/substitution blocks x(qi+k) = u(i) v(k) along
one axis, or non-bijective coordinate maps), where correlations need not factor; those
were neither analysed nor searched here.

## Search (S1 complete, S2 partial, S3 not triggered)

S1, exhaustive antiperiodic rings (x_{t+L/2} = 1 - x_t), grouped by autocorrelation:

| L | patterns | autocorrelation classes | classes with differing R |
| --- | --- | --- | --- |
| 8 | 16 | 2 | 0 |
| 16 | 256 | 12 | 0 |
| 32 | 65,536 | 1,040 | 22 |

Witness by the precommitted rule: |G| = 32 (L = 32 is the first L with any separation),
then max |dR| = 2, attained by **2** of the 22 separating classes (128 members each,
R in {1, 3}); then the lexicographic minimum of the row-major pair (X, Y) over the full
tied family, i.e. all 16,384 ordered pairs at gap 2 in both classes, **both orientations**
(R_X < R_Y and R_X > R_Y). The minimum is X = 00000000101011001111111101010011 (R = 1),
Y = 00000100010000101111101110111101 (R = 3). Equivalent representatives agree: every
antiperiodic rotation is in the enumeration, and the m x 32 lifts order pairs identically
(row 0 decides), checked for m = 2, 4. The L = 8 null is
also proved by hand: sigma = (a,b,c,d,-a,-b,-c,-d) gives line 4-point sum
2(abcd - abcd + abcd - abcd) = 0. The null results at L = 8 and 16 apply only to
the enumerated antiperiodic rings, not to all ~3 pairs.

S2 as run: only the homomorphic lifts phi(i,j) = j + c i mod 32 with (m, c) = (2, 16)
and (4, 8) (m c = 0 mod 32, c != 0), each re-verified by `verify_tiles.verify`: 2 x 32
R = 2 vs 6, 4 x 32 R = 4 vs 12, all triples equal, noncongruent. **Not executed:** the
product / sheared-product constructions on N x N, N in {4, 8, 16} (the reversed-factor
case is covered only by argument (IV); other block products untested), and S3 (not
triggered, S1 succeeded).

## Controls (all pass; `evidence_tests.json`)

Broken pair (one cell flipped in Y): rejected, 4,096/4,096 offset pairs mismatch.
Density-preserving swap: rejected (3,459 mismatches). Translation by (1,2), literally
Y'(p) = Y(p + (1,2)) (positive source offset): verify(Y, Y') reports ~3 and translations
[(0,18), (1,2)] ((0,18) since the lift has period (1,16)); verify(X, Y') is still ~3 with
R = 2 vs 6 and noncongruent; the opposite shift Y(p - (1,2)) reports (1,30). Column flip
of X: reported as dihedral congruence. Antiperiodic lemma: max |3-point sigma sum| = 0.
Identity R = C111 - C1111: asserted on every enumerated ring in `search.py` and on all
65,536 4x4 tiles. Selection regression: `search.s1(32)` must return the lex-min (X, Y) of
the full tied family computed independently in the test (fails on `8270ea0b`, passes now).
The previous ring witness is also re-checked and remains a valid ~3, R-separating pair.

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
taskset -c 1 timeout 40s python3 search.py          # S1/S2, writes evidence_search.json (~14 s)
taskset -c 1 timeout 40s python3 test_triple_law.py # 22 checks, exit 0 (~17 s)
taskset -c 1 timeout 40s python3 verify_tiles.py @witness_X_2x32.txt @witness_Y_2x32.txt --json \
    > evidence_verifier_2x32.json
```

## Limits

- The 2D witnesses are homomorphic lifts of a 1D ring witness (period (1,16) for
  two rows and (1,24) for four rows); no
  intrinsically 2D (non-lifted) witness was searched for (no 8x8 / 4x8 enumeration).
- Statement concerns the exact binary 0111 law only; nothing about OSCILLIS dynamics.
- Length 32 was the first success among the antiperiodic rings tested (8, 16, 32).
  This does not establish a minimum for arbitrary rings or two-dimensional tiles.

## Deviations

One test assertion was corrected after first run: the translation control expected the
translation list to equal [[1,2]] exactly, but the lifted tile has a period, so (0,18)
is also valid; the check now requires [1,2] to be present. No target or rule changed.

**Witness selection (repaired after `8270ea0b`).** At `8270ea0b`, `search.py` ordered the
maximal-gap classes by their pair-autocorrelation tuple and then picked lowest-R /
highest-R members inside the first class only. That is not the precommitted rule
(PROTOCOL.md: lexicographic row-major (X, Y) after max |dR|). With two classes tied at
gap 2 it selected X = 00000010101011001111110101010011, Y = 00001010001000101111010111011101
(ring R 1 vs 3, C1111 3 vs 1; 2 x 32 R 2 vs 6) — index 256 (0-based) of the 16,384 sorted tied pairs.
That pair is still a valid T1 witness (re-checked), so the conclusion (T1 met at |G| = 32
ring / 2 x 32 torus, max gap 2) is unchanged; only the selected representative and the
evidence files changed. The selection now scans every ordered pair, both orientations, in
every maximal-gap class. The rule and targets were not changed. Original evidence:
`git show 290ea9dc:study/triple_law/evidence_search.json` (and `evidence_tests.json`,
`evidence_verifier_2x32.json`, `witness_{X,Y}_2x32.txt`) [editorial: public commit for
source revision `8270ea0b`].
