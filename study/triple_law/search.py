#!/usr/bin/env python3
"""S1/S2 of PROTOCOL.md: antiperiodic homometric rings -> triple-blind 0111 witnesses.

S1: every antiperiodic ring sigma (x_{t+L/2} = 1 - x_t), L in {8,16,32}; group by the
    cyclic pair autocorrelation; within a class all <=3-point statistics agree
    (antiperiodic lemma + homometry), so record classes whose 4-line count differs.
S2: lift the selected ring pair to the 2D torus m x L by x(i,j) = r((j + c*i) mod L),
    a surjective homomorphism when m*c = 0 mod L; re-verify with verify_tiles.
Writes evidence_search.json.
"""
import json
import time

import verify_tiles as vt


def ring_bits(code, L):
    h = L // 2
    first = [(code >> k) & 1 for k in range(h)]
    return first + [1 - b for b in first]


def ring_stats(r):
    L = len(r)
    auto = tuple(sum(r[t] & r[(t + d) % L] for t in range(L)) for d in range(L))
    line = sum(r[t] & r[(t + 1) % L] & r[(t + 2) % L] & r[(t + 3) % L] for t in range(L))
    R = sum((1 - r[t]) & r[(t + 1) % L] & r[(t + 2) % L] & r[(t + 3) % L] for t in range(L))
    c111 = sum(r[t] & r[(t + 1) % L] & r[(t + 2) % L] for t in range(L))
    assert R == c111 - line  # 0111 identity, every pattern
    return auto, line, R


def ring_triples(r):
    L = len(r)
    return {(a, b): sum(r[t] & r[(t + a) % L] & r[(t + b) % L] for t in range(L))
            for a in range(L) for b in range(L)}


def canon_ring(r):
    """Dihedral+rotation canonical form of a ring."""
    L = len(r)
    imgs = []
    for s in (r, r[::-1]):
        for k in range(L):
            imgs.append(tuple(s[k:] + s[:k]))
    return min(imgs)


def s1(L):
    t0 = time.process_time()
    classes = {}
    for code in range(1 << (L // 2)):
        r = ring_bits(code, L)
        auto, line, R = ring_stats(r)
        classes.setdefault(auto, []).append((line, R, r))
    sep = []
    for auto, mem in classes.items():
        Rs = {R for _, R, _ in mem}
        if len(Rs) > 1:
            sep.append((max(Rs) - min(Rs), auto, mem))
    out = {'L': L, 'patterns': 1 << (L // 2), 'classes': len(classes), 'separating_classes': len(sep),
           'cpu_s': round(time.process_time() - t0, 3)}
    if sep:
        # PROTOCOL.md selection: (|G| fixed by L) max |dR|, then lexicographic row-major (X, Y)
        # over EVERY ordered pair, both orientations, in EVERY class attaining the max gap.
        gap = max(z[0] for z in sep)
        tied = [mem for g, _, mem in sep if g == gap]
        lo = hi = None
        npairs = 0
        for mem in tied:
            for u in mem:
                for v in mem:
                    if abs(u[1] - v[1]) == gap:
                        npairs += 1
                        if lo is None or (u[2], v[2]) < (lo[2], hi[2]):
                            lo, hi = u, v
        assert lo is not None and hi is not None
        out['max_gap'] = gap
        out['tied_classes'] = len(tied)
        out['tied_ordered_pairs'] = npairs
        rx, ry = lo[2], hi[2]
        # direct, independent triple check on the ring (all L^2 offset pairs)
        out['witness'] = {'X': ''.join(map(str, rx)), 'Y': ''.join(map(str, ry)),
                          'R_X': lo[1], 'R_Y': hi[1], 'C1111_X': lo[0], 'C1111_Y': hi[0],
                          'ring_triples_equal': ring_triples(rx) == ring_triples(ry),
                          'ring_dihedral_distinct': canon_ring(rx) != canon_ring(ry)}
    return out


def lift(r, m, c):
    L = len(r)
    assert (m * c) % L == 0
    return [[r[(j + c * i) % L] for j in range(L)] for i in range(m)]


def main():
    ev = {'S1': [], 'S2': []}
    for L in (8, 16, 32):
        res = s1(L)
        ev['S1'].append(res)
        print('S1', {k: v for k, v in res.items() if k != 'witness'})
        if 'witness' in res:
            print('   witness', res['witness'])
    wit = next((z['witness'] for z in ev['S1'] if 'witness' in z), None)
    if wit:
        rx, ry = [int(c) for c in wit['X']], [int(c) for c in wit['Y']]
        L = len(rx)
        for m, c in ((2, L // 2), (4, L // 4)):
            X, Y = lift(rx, m, c), lift(ry, m, c)
            t0 = time.process_time()
            rep = vt.verify(vt.to_str(X), vt.to_str(Y), cap=5000)
            rep['lift'] = {'m': m, 'c': c}
            rep['cpu_s'] = round(time.process_time() - t0, 3)
            ev['S2'].append(rep)
            print('S2', m, 'x', L, 'c=', c, 'triples_equal', rep['triples_equal'],
                  'R', rep['horizontal_X']['R_0111'], rep['horizontal_Y']['R_0111'],
                  'noncongruent', rep['noncongruent'], 'stencil', rep['four_cell_stencil'],
                  'cpu', rep['cpu_s'])
    with open('evidence_search.json', 'w') as fh:
        json.dump(ev, fh, indent=1)


if __name__ == '__main__':
    main()
