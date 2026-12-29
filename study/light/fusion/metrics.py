"""Pure-NumPy measurement primitives for the fusion lane.

Used online by the JAX runner (on host copies of the fields) and again by the
JAX-free scorer, so both sides compute every number with the same code.

All positions are (y, x) on a periodic SIZE x SIZE torus unless stated.
Centroids use the same per-axis circular mean as engine.novelty_oracle.
"""
from __future__ import annotations

import hashlib

import numpy as np


def wrap_delta(a, b, n):
    """Shortest signed difference a - b on a periodic axis of length n."""
    a = np.asarray(a, dtype=float)
    b = np.asarray(b, dtype=float)
    return ((a - b + n / 2.0) % n) - n / 2.0


def torus_dist(p, q, n):
    return float(np.hypot(wrap_delta(p[0], q[0], n), wrap_delta(p[1], q[1], n)))


def circular_centroid(weight):
    """(cy, cx) by per-axis circular mean of the weight map; (nan, nan) if
    the weight is all zero."""
    w = np.asarray(weight, dtype=float)
    n = w.shape[0]
    m = w.sum()
    if m <= 0:
        return (float("nan"), float("nan"))
    ang = 2.0 * np.pi * np.arange(n) / n
    wy = w.sum(axis=1)
    wx = w.sum(axis=0)
    def circ(profile):
        a = float(np.sum(profile * np.cos(ang)) / m)
        b = float(np.sum(profile * np.sin(ang)) / m)
        return float((np.arctan2(b, a) % (2.0 * np.pi)) * n / (2.0 * np.pi))
    return (circ(wy), circ(wx))


def fractions(tag):
    """Local origin fractions from the neutral tag map: fA = (tag+1)/2."""
    tag = np.asarray(tag, dtype=float)
    fA = np.clip(0.5 * (tag + 1.0), 0.0, 1.0)
    return fA, 1.0 - fA


def mixed_frac(Atot, tag):
    """Dyadic mixed mass: the mass-weighted probability that two mass quanta
    in the same cell come from different origins. 0 for separated supports,
    0.25 for a perfectly blended pair. This is a direct dye-overlap measure
    of actual mixing, not a centroid-distance proxy."""
    Atot = np.asarray(Atot, dtype=float)
    fA, fB = fractions(tag)
    m = Atot.sum()
    if m <= 0:
        return 0.0
    return float(np.sum(Atot * fA * fB) / m)


def inter_frac(Atot, Gfunc, vA, vB, lo=0.15, hi=0.85):
    """Mass fraction whose functional genome lies strictly between the two
    parental vectors, projected on the (vA -> vB) axis. None if the parents
    are the same vector (pure arms)."""
    vA = np.asarray(vA, dtype=float)
    vB = np.asarray(vB, dtype=float)
    d = vB - vA
    L2 = float(d @ d)
    if L2 <= 1e-18:
        return None
    # projection of G onto the (vA -> vB) axis, rescaled so vA is 0 and vB is 1
    s = (np.tensordot(d, np.asarray(Gfunc, dtype=float), axes=(0, 0))
         - float(d @ vA)) / L2
    m = Atot.sum()
    if m <= 0:
        return 0.0
    inside = (s > lo) & (s < hi)
    return float(np.sum(Atot * inside) / m)


def origin_stats(Atot, tag):
    """Per-origin mass, circular centroid and radius of gyration."""
    Atot = np.asarray(Atot, dtype=float)
    n = Atot.shape[0]
    fA, _ = fractions(tag)
    wA = Atot * fA
    wB = Atot - wA
    out = {}
    for name, w in (("A", wA), ("B", wB)):
        m = float(w.sum())
        if m <= 0:
            out[f"mass{name}"] = 0.0
            out[f"cent{name}"] = None
            out[f"rg{name}"] = None
            continue
        cy, cx = circular_centroid(w)
        yy, xx = np.mgrid[0:n, 0:n]
        dy = wrap_delta(yy, cy, n)
        dx = wrap_delta(xx, cx, n)
        rg = float(np.sqrt(np.sum(w * (dy * dy + dx * dx)) / m))
        out[f"mass{name}"] = m
        out[f"cent{name}"] = (cy, cx)
        out[f"rg{name}"] = rg
    out["sep"] = (torus_dist(out["centA"], out["centB"], n)
                  if out["centA"] is not None and out["centB"] is not None else None)
    return out


def dye_sums(A, tag):
    """Per-channel dye: sum over cells of A_c * tag. Informative under the
    per-channel genome transport, but NOT an exact invariant: the arriving
    genome at a cell is blended by TOTAL arriving mass across channels.
    Use dye_total for the exact conservation check."""
    A = np.asarray(A, dtype=float)
    tag = np.asarray(tag, dtype=float)
    return [float(np.sum(A[c] * tag)) for c in range(A.shape[0])]


def dye_total(A, tag):
    """Total dye sum_x A_tot * tag: conserved EXACTLY by per-channel genome
    transport (the blend is by total arriving mass, so the total-mass-weighted
    dye round-trips to float rounding)."""
    A = np.asarray(A, dtype=float)
    tag = np.asarray(tag, dtype=float)
    return float(np.tensordot(A.sum(axis=0), tag))


def tag_range_violation(Atot, tag, tol=1e-6, floor=1e-9):
    """max(|tag| - 1) over cells that carry mass; <= tol expected."""
    Atot = np.asarray(Atot, dtype=float)
    tag = np.asarray(tag, dtype=float)
    m = Atot > floor * max(float(Atot.max()), 1e-12)
    if not np.any(m):
        return 0.0
    return float(np.max(np.abs(tag[m])) - 1.0)


def digest_state(A, Gf):
    A = np.ascontiguousarray(np.asarray(A, dtype=np.float64))
    Gf = np.ascontiguousarray(np.asarray(Gf, dtype=np.float64))
    h = hashlib.sha256()
    h.update(str(A.shape).encode())
    h.update(str(Gf.shape).encode())
    h.update(A.tobytes())
    h.update(Gf.tobytes())
    return h.hexdigest()


def uniform_replace(Gf, Atot, n_func=8):
    """Return a copy of Gf whose functional rows are everywhere the global
    mass-weighted mean functional genome; the tag row (and any rows beyond
    n_func) is left untouched so origin tracking survives."""
    Gf = np.asarray(Gf, dtype=float).copy()
    Atot = np.asarray(Atot, dtype=float)
    m = Atot.sum()
    if m <= 0:
        return Gf
    gbar = np.tensordot(Atot, Gf[:n_func], axes=([0, 1], [1, 2])) / m
    Gf[:n_func] = gbar[:, None, None]
    return Gf


def path_stats(path, n):
    """(net displacement, path length, mean speed) of a centroid path."""
    if path is None or len(path) < 2:
        return (0.0, 0.0, 0.0)
    pts = [(p[0], p[1]) for p in path]
    steps = [torus_dist(b, a, n) for a, b in zip(pts[:-1], pts[1:])]
    length = float(np.sum(steps))
    net = torus_dist(pts[-1], pts[0], n)
    return (net, length, length / max(len(steps), 1))


def approach(path, lamp, n):
    """Established fractional distance reduction of a centroid path toward a
    fixed lamp point: (d_first - d_last)/d_first. None if degenerate."""
    if path is None or len(path) < 2:
        return None
    d0 = torus_dist(path[0], lamp, n)
    d1 = torus_dist(path[-1], lamp, n)
    if d0 <= 1e-9:
        return None
    return float((d0 - d1) / d0)


def paths_from_ts(ts, mode="total"):
    """Extract a centroid path list [(cy, cx), ...] from a record time
    series dict. mode: 'total' | 'A' | 'B'."""
    if mode == "total":
        ys, xs = ts["cy"], ts["cx"]
    else:
        ys, xs = ts[f"c{mode}y"], ts[f"c{mode}x"]
    return [None if (y is None or x is None) else (y, x) for y, x in zip(ys, xs)]


def approach_series_valid(path):
    return path is not None and len(path) >= 2 and path[0] is not None and path[-1] is not None


def centroid_from_frame(Atot):
    return circular_centroid(np.asarray(Atot, dtype=float))
