#!/usr/bin/env python3
"""Tests/controls for the triple-blind 0111 law (stdlib; run: python3 test_triple_law.py)."""
import itertools
import json
import random
import sys

import verify_tiles as vt

# Corrected witness (lex-min over the full tied family). The previous witness
# 00000010101011001111110101010011 / 00001010001000101111010111011101 (8270ea0b) came from
# a non-protocol class sort; it is still a valid ~3 pair, see WRITEUP.md Deviations.
RX = '00000000101011001111111101010011'
RY = '00000100010000101111101110111101'


def lift(r, m):
    L = len(r)
    c = L // m
    return '/'.join(''.join(r[(j + c * i) % L] for j in range(L)) for i in range(m))


X2, Y2 = lift(RX, 2), lift(RY, 2)
results = {}


def check(name, cond, detail=None):
    results[name] = {'pass': bool(cond), 'detail': detail}
    print(('PASS ' if cond else 'FAIL ') + name, '' if detail is None else detail)


def summed_poly(t, terms):
    """F(x) = sum_p sum_(coef, A) coef * prod_{d in A} x_{p+d} on the torus."""
    m, n = len(t), len(t[0])
    return sum(c * all(t[(i + a) % m][(j + b) % n] for a, b in A)
               for i in range(m) for j in range(n) for c, A in terms)


def tied_family_L32():
    """Independent of search.py: every antiperiodic L=32 ring, grouped by autocorrelation
    (= ~3 class within the family); return all ordered (X, Y, R_X, R_Y) at the maximal gap,
    both orientations, over every class attaining it."""
    L, F = 32, (1 << 32) - 1
    rot = lambda v, k: ((v >> k) | (v << (L - k))) & F
    cls = {}
    for code in range(1 << 16):
        v = code | ((~code & 0xFFFF) << 16)  # bit t = x_t, x_{t+16} = 1 - x_t
        auto = tuple(bin(v & rot(v, d)).count('1') for d in range(L))
        R = bin(~v & rot(v, 1) & rot(v, 2) & rot(v, 3) & F).count('1')
        cls.setdefault(auto, []).append((''.join(str((v >> t) & 1) for t in range(L)), R))
    gap = {a: max(R for _, R in m) - min(R for _, R in m) for a, m in cls.items()}
    G = max(gap.values())
    tied = [a for a in cls if gap[a] == G]
    pairs = [(x, y, rx, ry) for a in tied for x, rx in cls[a] for y, ry in cls[a] if abs(rx - ry) == G]
    return G, len(tied), pairs


def regression_selection():
    """PROTOCOL.md:37-38: smallest |G|, then max |dR|, then lexicographic row-major (X, Y),
    taken over the FULL tied family (all maximal-gap classes, both orientations)."""
    import search
    G, ntied, pairs = tied_family_L32()
    best = min(pairs)
    w = search.s1(32)['witness']
    check('selection: S1 L=32 witness is lex-min (X,Y) over the full tied family',
          (w['X'], w['Y']) == best[:2] == (RX, RY),
          {'got': (w['X'], w['Y']), 'want': best[:2], 'gap': G, 'tied_classes': ntied,
           'tied_ordered_pairs': len(pairs)})
    check('selection: R orientation of selected pair', (w['R_X'], w['R_Y']) == best[2:], best[2:])
    # equivalent representatives: the m x 32 lifts (row-major) order pairs exactly as the ring does
    same = all(min(pairs, key=lambda p: (lift(p[0], m), lift(p[1], m)))[:2] == best[:2] for m in (2, 4))
    check('selection: lex-min invariant under the 2x32 / 4x32 lifts', same)


def main():
    regression_selection()
    # 1. main witnesses, 1x32 ring and 2x32 torus
    for name, (x, y) in {'ring_1x32': (RX, RY), 'torus_2x32': (X2, Y2)}.items():
        rep = vt.verify(x, y, cap=2000)
        check(f'{name}: all 8-bin triples equal', rep['triples_equal'],
              f"{rep['triple_offset_pairs_checked']} offset pairs")
        check(f'{name}: R differs', rep['horizontal_X']['R_0111'] != rep['horizontal_Y']['R_0111'],
              (rep['horizontal_X'], rep['horizontal_Y']))
        check(f'{name}: noncongruent (translation x dihedral x complement)', rep['noncongruent'])
        hx, hy = rep['horizontal_X'], rep['horizontal_Y']
        check(f'{name}: dR = -dC1111 (identity)',
              hx['R_0111'] - hy['R_0111'] == -(hx['C1111'] - hy['C1111']))
    # 2. broken-pair control: flip one cell of Y -> triples must mismatch
    yb = list(Y2)
    yb[5] = '1' if yb[5] == '0' else '0'
    rep = vt.verify(X2, ''.join(yb), cap=10)
    check('broken pair rejected', not rep['triples_equal'] and not rep['pairs_equal'],
          (rep['triple_mismatches'], rep['first_triple_mismatch']))
    # 2b. broken but density-preserving swap (harder control)
    yb2 = list(Y2)
    i1, i0 = yb2.index('1'), yb2.index('0')
    yb2[i1], yb2[i0] = '0', '1'
    rep = vt.verify(X2, ''.join(yb2), cap=10)
    check('density-preserving swap rejected', not rep['triples_equal'], rep['triple_mismatches'])
    # 3. translation control
    ty = vt.to_str(vt.translate(vt.parse(Y2), 1, 2))
    rep = vt.verify(Y2, ty, cap=10)
    check('translation control: equal and translation-related',
          rep['triples_equal'] and [1, 2] in rep['translations_X_to_Y'], rep['translations_X_to_Y'])
    # (the lifted tile has period (1,16), so (0,18) = (1,2) + (1,16) is also reported)
    # 3b. literal control: Y'(p) = Y(p + (1,2)) (positive source offset) is still ~3 to X with the
    #     same R gap, and the opposite shift Y(p - (1,2)) is reported at translation (1,30).
    rep = vt.verify(X2, ty, cap=10)
    check('translated Y still ~3 to X, R differs, noncongruent',
          rep['triple_blind_R_separation'] and rep['noncongruent'],
          (rep['horizontal_X']['R_0111'], rep['horizontal_Y']['R_0111']))
    tn = vt.to_str(vt.translate(vt.parse(Y2), -1, -2))
    rep = vt.verify(Y2, tn, cap=10)
    check('translation control, opposite direction: (1,30) reported',
          rep['triples_equal'] and [1, 30] in rep['translations_X_to_Y'], rep['translations_X_to_Y'])
    # 3c. previous (8270ea0b) witness remains a valid ~3, R-separating, noncongruent ring pair
    rep = vt.verify('00000010101011001111110101010011', '00001010001000101111010111011101', cap=10)
    check('previous 8270ea0b ring witness still valid (not selected)',
          rep['triple_blind_R_separation'] and rep['noncongruent'])
    # 4. dihedral control
    fx = vt.to_str(vt.dihedral(vt.parse(X2))[2][1])
    rep = vt.verify(X2, fx, cap=10)
    check('dihedral control: reflection detected', not rep['noncongruent'] and rep['triples_equal'],
          rep['congruences'][:1])
    # 5. 0111 identity on every 4x4 torus tile
    bad = 0
    for code in range(1 << 16):
        t = [[(code >> (4 * i + j)) & 1 for j in range(4)] for i in range(4)]
        R = sum((1 - t[i][j]) * t[i][(j + 1) % 4] * t[i][(j + 2) % 4] * t[i][(j + 3) % 4]
                for i in range(4) for j in range(4))
        c111 = sum(t[i][j] * t[i][(j + 1) % 4] * t[i][(j + 2) % 4] for i in range(4) for j in range(4))
        c1111 = sum(all(t[i]) for i in range(4)) * 4
        bad += R != c111 - c1111
    check('R = C111 - C1111 on all 65536 4x4 tiles', bad == 0, bad)
    # 6. general identity: random local polynomials (box 3x5) on the 2x32 witness
    x, y = vt.parse(X2), vt.parse(Y2)
    box = [(a, b) for a in range(3) for b in range(5)]
    rng = random.Random(20261219)
    ok3 = ok4 = True
    for _ in range(25):
        low = [(rng.randint(-5, 5), rng.sample(box, rng.randint(1, 3))) for _ in range(6)]
        ok3 &= summed_poly(x, low) == summed_poly(y, low)
        high = [(rng.randint(-5, 5), rng.sample(box, rng.randint(4, 5))) for _ in range(3)]
        pred = sum(c * (summed_poly(x, [(1, A)]) - summed_poly(y, [(1, A)])) for c, A in high)
        ok4 &= summed_poly(x, low + high) - summed_poly(y, low + high) == pred
    check('degree<=3 summed polynomials agree on witness (25 random)', ok3)
    check('dF equals degree>=4 part only (25 random)', ok4)
    # 7. antiperiodic lemma: odd sigma-correlations vanish on X (sigma = 2x-1), sampled exhaustively for k=3
    r = [2 * int(c) - 1 for c in RX]
    L = len(r)
    odd = max(abs(sum(r[t] * r[(t + a) % L] * r[(t + b) % L] for t in range(L)))
              for a, b in itertools.product(range(L), repeat=2))
    check('antiperiodic lemma: all 3-point sigma correlations are 0', odd == 0, odd)
    with open('evidence_tests.json', 'w') as fh:
        json.dump(results, fh, indent=1)
    return 0 if all(v['pass'] for v in results.values()) else 1


if __name__ == '__main__':
    sys.exit(main())
