#!/usr/bin/env python3
"""Standalone exact verifier for two same-size binary torus tiles (stdlib only).

Usage:
    python3 verify_tiles.py X Y [--json] [--stencil-cap N]
X, Y: row strings joined by '/' (e.g. 0110/1001) or @path to a file of 0/1 rows.

Reports, all by direct integer counting (no moment shortcuts):
  * density, R = #horizontal cyclic 0111 windows, C111 / C1111 horizontal counts;
  * pair matching: 4 bins at every offset a in G;
  * full triple matching: all 8 bins N_{a,b}(s) for every ordered (a, b) in G x G
    (repeats a=0, b=0, a=b included);
  * translations t with Y(p) = X(p + t), and dihedral (+complement) congruences;
  * the first four-cell stencil {0,a,b,c} (distinct cells, increasing bounding box)
    whose summed product count differs, plus the horizontal 4-line explicitly.
Cost: triples are O(|G|^2 * 8 * m) row operations; fine up to ~16x16.
"""
import json
import sys


def parse(s):
    if s.startswith('@'):
        with open(s[1:]) as fh:
            s = '/'.join(ln.strip() for ln in fh if ln.strip())
    rows = [r for r in s.replace('\n', '/').split('/') if r]
    n = len(rows[0])
    if not rows or any(len(r) != n for r in rows) or any(c not in '01' for r in rows for c in r):
        raise ValueError('tile must be equal-length rows of 0/1')
    return [[int(c) for c in r] for r in rows]


def to_str(t):
    return '/'.join(''.join(map(str, r)) for r in t)


def row_int(r):
    v = 0
    for j, b in enumerate(r):
        v |= b << j
    return v


class Tile:
    """Rows as ints; rot[i][k] has bit j = x[i][(j + k) % n]."""

    def __init__(self, t):
        self.t = t
        self.m, self.n = len(t), len(t[0])
        self.full = (1 << self.n) - 1
        rows = [row_int(r) for r in t]
        self.rot = [[self._rot(rows[i], k) for k in range(self.n)] for i in range(self.m)]
        self.crot = [[self.full ^ v for v in rr] for rr in self.rot]

    def _rot(self, v, k):
        k %= self.n
        return ((v >> k) | (v << (self.n - k))) & self.full

    def r(self, s, i, k):
        return (self.rot if s else self.crot)[i % self.m][k % self.n]

    def count(self, stencil, bins=None):
        """#{p : x_{p+d} = bins[d] for d in stencil}; bins default all ones."""
        bins = bins or [1] * len(stencil)
        tot = 0
        for i in range(self.m):
            acc = self.full
            for (d0, d1), s in zip(stencil, bins):
                acc &= self.r(s, i + d0, d1)
            tot += bin(acc).count('1')
        return tot


def offsets(m, n):
    return [(a, b) for a in range(m) for b in range(n)]


def triple_table(T):
    G = offsets(T.m, T.n)
    bins = [(s0, s1, s2) for s0 in (0, 1) for s1 in (0, 1) for s2 in (0, 1)]
    return {(a, b): tuple(T.count([(0, 0), a, b], list(s)) for s in bins) for a in G for b in G}


def pair_table(T):
    bins = [(s0, s1) for s0 in (0, 1) for s1 in (0, 1)]
    return {a: tuple(T.count([(0, 0), a], list(s)) for s in bins) for a in offsets(T.m, T.n)}


def horiz(T):
    e = [(0, k) for k in range(4)]
    return {'R_0111': T.count(e, [0, 1, 1, 1]), 'C111': T.count(e[:3]), 'C1111': T.count(e),
            'ones': T.count([(0, 0)])}


def translate(t, d0, d1):
    m, n = len(t), len(t[0])
    return [[t[(i + d0) % m][(j + d1) % n] for j in range(n)] for i in range(m)]


def dihedral(t):
    """(name, image) for the symmetry group of the torus rectangle."""
    m, n = len(t), len(t[0])
    out = [('id', t),
           ('flip_rows', [[t[(-i) % m][j] for j in range(n)] for i in range(m)]),
           ('flip_cols', [[t[i][(-j) % n] for j in range(n)] for i in range(m)]),
           ('rot180', [[t[(-i) % m][(-j) % n] for j in range(n)] for i in range(m)])]
    if m == n:
        tr = [[t[j][i] for j in range(m)] for i in range(n)]
        out += [('transpose', tr),
                ('antitranspose', [[t[(-j) % m][(-i) % n] for j in range(m)] for i in range(n)]),
                ('rot90', [[t[(-j) % m][i] for j in range(m)] for i in range(n)]),
                ('rot270', [[t[j][(-i) % n] for j in range(m)] for i in range(n)])]
    return out


def translations(x, y):
    """All t with y(p) = x(p + t)."""
    m, n = len(x), len(x[0])
    return [(a, b) for a in range(m) for b in range(n) if translate(x, a, b) == y]


def congruences(x, y):
    found = []
    for comp in (0, 1):
        yy = [[c ^ comp for c in r] for r in y]
        for name, g in dihedral(yy):
            ts = translations(x, g)
            if ts:
                found.append({'complement': bool(comp), 'dihedral': name, 'translations': ts[:4]})
    return found


def four_stencil(TX, TY, cap):
    """First stencil {0,a,b,c} (distinct, in bounding-box order) with differing counts."""
    m, n = TX.m, TX.n
    tried = 0
    boxes = sorted({(h, w) for h in range(1, m + 1) for w in range(1, n + 1) if h * w >= 4},
                   key=lambda hw: (hw[0] * hw[1], hw))
    seen = set()
    for h, w in boxes:
        cells = [(i, j) for i in range(h) for j in range(w) if (i, j) != (0, 0)]
        L = len(cells)
        for u in range(L):
            for v in range(u + 1, L):
                for z in range(v + 1, L):
                    st = ((0, 0), cells[u], cells[v], cells[z])
                    if st in seen:
                        continue
                    seen.add(st)
                    tried += 1
                    cx, cy = TX.count(list(st)), TY.count(list(st))
                    if cx != cy:
                        return {'stencil': [list(c) for c in st], 'count_X': cx, 'count_Y': cy,
                                'tried': tried}
                    if tried >= cap:
                        return {'stencil': None, 'tried': tried, 'capped': True}
    return {'stencil': None, 'tried': tried, 'capped': False}


def verify(xs, ys, cap=20000):
    x, y = parse(xs), parse(ys)
    if (len(x), len(x[0])) != (len(y), len(y[0])):
        raise ValueError('tiles differ in size')
    TX, TY = Tile(x), Tile(y)
    px, py = pair_table(TX), pair_table(TY)
    pm = [a for a in px if px[a] != py[a]]
    tx, ty = triple_table(TX), triple_table(TY)
    tm = [k for k in tx if tx[k] != ty[k]]
    hx, hy = horiz(TX), horiz(TY)
    line = [(0, k) for k in range(4)]
    rep = {
        'size': [TX.m, TX.n], 'X': to_str(x), 'Y': to_str(y),
        'horizontal_X': hx, 'horizontal_Y': hy,
        'pair_offsets_checked': len(px), 'pair_mismatches': len(pm),
        'first_pair_mismatch': (list(pm[0]), px[pm[0]], py[pm[0]]) if pm else None,
        'triple_offset_pairs_checked': len(tx), 'triple_bins_checked': 8 * len(tx),
        'triple_mismatches': len(tm),
        'first_triple_mismatch': ([list(tm[0][0]), list(tm[0][1])], tx[tm[0]], ty[tm[0]]) if tm else None,
        'triples_equal': not tm, 'pairs_equal': not pm,
        'translations_X_to_Y': [list(t) for t in translations(x, y)],
        'congruences': congruences(x, y),
        'horizontal_4line': {'stencil': [list(c) for c in line],
                             'count_X': TX.count(line), 'count_Y': TY.count(line)},
        'identity_R_eq_C111_minus_C1111': all(h['R_0111'] == h['C111'] - h['C1111'] for h in (hx, hy)),
    }
    rep['four_cell_stencil'] = four_stencil(TX, TY, cap) if x != y else None
    rep['triple_blind_R_separation'] = rep['triples_equal'] and hx['R_0111'] != hy['R_0111']
    rep['noncongruent'] = not rep['congruences']
    return rep


def main(argv):
    args = [a for a in argv if not a.startswith('--')]
    cap = 20000
    for a in argv:
        if a.startswith('--stencil-cap='):
            cap = int(a.split('=', 1)[1])
    if len(args) != 2:
        print(__doc__)
        return 2
    rep = verify(args[0], args[1], cap)
    if '--json' in argv:
        print(json.dumps(rep, indent=1))
    else:
        for k, v in rep.items():
            print(f'{k}: {v}')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
