# Triple-blind 0111 law — precommitted protocol

Committed BEFORE any measured search. Base: branch `study/triple-law` @ 9c8b758e.
Model under test: the exact law of `04dcd7a2:study/response_law/WRITEUP.md`, lifted
to a binary torus G = Z_m x Z_n (m, n divide 128), horizontal step e = (0,1):

    R(x) = sum_{p in G} (1 - x_p) x_{p+e} x_{p+2e} x_{p+3e} = #cyclic horizontal 0111 windows.

## Statistic ("full triples")

For every ordered offset pair (a, b) in G x G (all |G|^2 pairs, repeats a=0, b=0,
a=b included) and every bin s in {0,1}^3:
N_{a,b}(s) = #{p : x_p = s0, x_{p+a} = s1, x_{p+b} = s2}. X ~3 Y iff all agree.

## Targets

- T1 (strong): X, Y on one torus with m, n | 128, X ~3 Y, R(X) != R(Y), and X not
  equal to any translate of any dihedral image of Y (D4 on square tori, the 4-element
  axis group otherwise), also not of its complement.
- T2 (fallback, honest): if T1 is not found within budget, report the obstruction
  found and exhibit a four-site motif whose count separates a ~3 pair.
- Identity (proved, then checked): for any summed local polynomial with multilinear
  coefficients c_A, X ~3 Y implies F(X) - F(Y) = sum_{|A|>=4} c_A (M_A(X) - M_A(Y)).
  For the 0111 law: R(X) - R(Y) = C1111(Y) - C1111(X) (horizontal 4-line).

## Search plan and budget (fixed now)

One core (`taskset -c 1`), every script under `timeout 40s`, stdlib only, no network.

- S1: exhaustive antiperiodic rings sigma_{t+L/2} = -sigma_t, L in {8, 16, 32}; group by
  pair autocorrelation (odd correlations vanish by the antiperiodic lemma, so this
  grouping is ~3 grouping); record classes with differing line-4 counts.
- S2: lift ring witnesses to 2D via a surjective homomorphism phi(i,j) = j + c*i mod L
  on a torus m x L (non-axis c), plus product/sheared-product constructions on N x N,
  N in {4, 8, 16}.
- S3 (only if S1-S2 fail): exhaustive 4x4 torus grouping by full triple signature.
- Witness selection rule: smallest |G|, then largest |R(X) - R(Y)|, then lexicographic
  order of the row-major bit strings of (X, Y).
- Every reported witness re-verified by the standalone verifier (`verify_tiles.py`),
  which counts the eight bins directly (no moment shortcut) for all (a, b).

## Controls (must pass)

- Broken pair: flip one cell of Y; verifier must report triple mismatch.
- Translation control: Y shifted by (1,2) must be reported ~3 and translation-related.
- Dihedral control: a reflection of X must be reported dihedral-congruent.
- Identity check: R = C[111 horizontal] - C1111 on every enumerated pattern.

No re-tuning of targets after results. Deviations will be listed in WRITEUP.md.
