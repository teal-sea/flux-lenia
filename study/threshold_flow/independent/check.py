"""Independent stdlib checker for the held-out OSCILLIS 12-pair threshold-flow panel.

Re-derives the 12 pairs from scratch (no numpy, no import of any study code),
certifies them exactly, and later scores frozen forecasts against raw outcomes.

    python3 -B study/threshold_flow/independent/check.py geometry [--write]
    python3 -B study/threshold_flow/independent/check.py score \
        --predictions PATH/frozen/predictions.json --raw PATH/results/raw.json \
        (--noise SIGMA | --margin M)

Selection (frozen): rng = random.Random(20261220); each trial draws
q = rng.randrange(256) THEN p = rng.randrange(65536), nothing else. Skip q == 19.
Require Q nonsymmetric and P nonsymmetric (definitions of
study/triple_response/run_fixture.py, re-implemented here). X = Q (x) P,
Y = Q (x) rot180(P), signed +1 -> 1. Reject if X ~ Y, or X or Y ~ any published
or previously accepted layout, ~ meaning same orbit under 16x16 torus translations
x D4 x complement. Stop at 12 accepted; cap 10000 trials. No other screening.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import random
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
EVIDENCE = HERE / "geometry.json"

SEED = 20261220
N_PAIRS = 12
TRIAL_CAP = 10000
SKIP_Q = 19
L = 16                       # tile side
N = 128                      # engine torus side
FULL = (1 << (L * L)) - 1
ROW = (1 << L) - 1
PUBLISHED_Q19_P = (2, 3, 4, 7, 11, 13)
PAIR_RESPONSE_TILE = ((1, 1, 1, 1), (0, 1, 0, 0), (0, 1, 1, 0), (0, 1, 0, 0))
MARGIN_FLOOR = 1e-12
NOISE_MULT = 20.0


# ------------------------------- small grids -------------------------------
def q_grid(q):
    """Q: rows 0-1 from bits 0..7 (row-major, bit 1 -> -1), rows 2-3 = -(rows 0-1)."""
    top = [[1 - 2 * ((q >> (4 * r + c)) & 1) for c in range(4)] for r in range(2)]
    return top + [[-v for v in row] for row in top]


def p_grid(p):
    return [[1 - 2 * ((p >> (4 * r + c)) & 1) for c in range(4)] for r in range(4)]


def rot180(a):
    return [row[::-1] for row in a[::-1]]


def d4(a):
    """All 8 images of a square array; index 0 is the identity."""
    n = len(a)
    out = []
    t = [list(r) for r in a]
    for base in (t, [[t[c][r] for c in range(n)] for r in range(n)]):
        g = base
        for _ in range(4):
            out.append(g)
            g = [[g[n - 1 - c][r] for c in range(n)] for r in range(n)]   # rotate 90
    return out


def roll(a, dy, dx):
    n, m = len(a), len(a[0])
    return [[a[(r - dy) % n][(c - dx) % m] for c in range(m)] for r in range(n)]


def p_nonsymmetric(P):
    imgs = d4(P)
    return all(g != P for g in imgs[1:])


def q_nonsymmetric(Q):
    orbit = set()
    for sg in (1, -1):
        for ty in range(4):
            for tx in range(4):
                orbit.add(tuple(tuple(sg * v for v in r) for r in roll(Q, ty, tx)))
    return all(tuple(tuple(r) for r in g) not in orbit for g in d4(Q)[1:])


def kron_binary(Q, P):
    """Binary 16x16 tile: 1 where Q(b) * P(i) == +1, at (4*by + iy, 4*bx + ix)."""
    return [[1 if Q[y // 4][x // 4] * P[y % 4][x % 4] > 0 else 0 for x in range(L)]
            for y in range(L)]


def lift4(t):
    return [[t[y % 4][x % 4] for x in range(L)] for y in range(L)]


# --------------------------- bitmask representation ---------------------------
def rows_of(tile):
    return [sum(v << x for x, v in enumerate(r)) for r in tile]


def to_int(rows, side=L):
    return sum(r << (side * y) for y, r in enumerate(rows))


def rotr(r, k, side=L, mask=ROW):
    k %= side
    return ((r >> k) | (r << (side - k))) & mask if k else r


def translates(tile):
    """T[16*dy + dx] has bit (16*y + x) = tile(y + dy, x + dx)  (cyclic)."""
    rows = rows_of(tile)
    out = []
    for dy in range(L):
        for dx in range(L):
            out.append(to_int([rotr(rows[(y + dy) % L], dx) for y in range(L)]))
    return out


def canon(tile):
    """Orbit key under translations x D4 x complement: min integer over 4096 images."""
    best = None
    for g in d4(tile):
        for v in translates(g):
            for w in (v, v ^ FULL):
                if best is None or w < best:
                    best = w
    return best


def tile_of_int(v):
    return [[(v >> (L * y + x)) & 1 for x in range(L)] for y in range(L)]


# ------------------------------ triple histograms ------------------------------
def all_triple_mismatches(tx, ty):
    """Exact 8-bin histograms of (B(z), B(z+d), B(z+e)) for ALL 256 x 256 ordered
    tile offsets (d, e), repeated positions included; returns mismatch list and a
    sha256 digest of each field's full table (bins in order k = 4b0 + 2b1 + b2)."""
    TX, TY = translates(tx), translates(ty)
    hx, hy = hashlib.sha256(), hashlib.sha256()
    bad = []
    bc = int.bit_count
    for d in range(L * L):
        ax = (TX[0] ^ FULL, TX[0]); ay = (TY[0] ^ FULL, TY[0])
        bx = (TX[d] ^ FULL, TX[d]); by = (TY[d] ^ FULL, TY[d])
        abx = [ax[i] & bx[j] for i in (0, 1) for j in (0, 1)]
        aby = [ay[i] & by[j] for i in (0, 1) for j in (0, 1)]
        for e in range(L * L):
            cx0, cx1 = TX[e] ^ FULL, TX[e]
            cy0, cy1 = TY[e] ^ FULL, TY[e]
            vx = tuple(bc(m & c) for m in abx for c in (cx0, cx1))
            vy = tuple(bc(m & c) for m in aby for c in (cy0, cy1))
            hx.update(bytes(str(vx), "ascii"))
            hy.update(bytes(str(vy), "ascii"))
            if vx != vy:
                bad.append((d, e))
    return bad, hx.hexdigest(), hy.hexdigest()


def triple_hist_direct(tile, d, e):
    """Plain loop (no bitmasks): reference for one (d, e), any torus side."""
    n = len(tile)
    h = [0] * 8
    for y in range(n):
        for x in range(n):
            k = (4 * tile[y][x] + 2 * tile[(y + d[0]) % n][(x + d[1]) % n]
                 + tile[(y + e[0]) % n][(x + e[1]) % n])
            h[k] += 1
    return h


def triple_hist_mask(tile, d, e):
    T = translates(tile)
    a, b, c = T[0], T[L * d[0] + d[1]], T[L * e[0] + e[1]]
    return [int.bit_count((a if k & 4 else a ^ FULL) & (b if k & 2 else b ^ FULL)
                          & (c if k & 1 else c ^ FULL)) for k in range(8)]


def torus_hist(tile, d, e, flip=None):
    """Exact 8-bin histogram on the full 128x128 torus built by tiling `tile`
    (optionally one site flipped) using 128-bit row masks."""
    m128 = (1 << N) - 1
    rows = []
    for y in range(N):
        r = 0
        for x in range(N):
            v = tile[y % L][x % L]
            if flip == (y, x):
                v ^= 1
            r |= v << x
        rows.append(r)

    def tr(dy, dx):
        return [rotr(rows[(y + dy) % N], dx, N, m128) for y in range(N)]

    A, B, C = rows, tr(*d), tr(*e)
    h = [0] * 8
    for y in range(N):
        for k in range(8):
            a = A[y] if k & 4 else A[y] ^ m128
            b = B[y] if k & 2 else B[y] ^ m128
            c = C[y] if k & 1 else C[y] ^ m128
            h[k] += int.bit_count(a & b & c)
    return h


# --------------------------------- selection ---------------------------------
def published_classes():
    out = {}
    for p in PUBLISHED_Q19_P:
        Q, P = q_grid(SKIP_Q), p_grid(p)
        out[f"q19_p{p}_X"] = canon(kron_binary(Q, P))
        out[f"q19_p{p}_Y"] = canon(kron_binary(Q, rot180(P)))
    t = lift4([list(r) for r in PAIR_RESPONSE_TILE])
    out["pair_response_tile"] = canon(t)
    out["pair_response_complement"] = canon([[1 - v for v in r] for r in t])
    return out


def select():
    rng = random.Random(SEED)
    pub = published_classes()
    seen = set(pub.values())
    accepted, log = [], []
    for trial in range(1, TRIAL_CAP + 1):
        q = rng.randrange(256)
        p = rng.randrange(65536)
        if q == SKIP_Q:
            log.append([trial, q, p, "skip_q19"]); continue
        Q, P = q_grid(q), p_grid(p)
        if not q_nonsymmetric(Q):
            log.append([trial, q, p, "q_symmetric"]); continue
        if not p_nonsymmetric(P):
            log.append([trial, q, p, "p_symmetric"]); continue
        tx, ty = kron_binary(Q, P), kron_binary(Q, rot180(P))
        kx, ky = canon(tx), canon(ty)
        if kx == ky:
            log.append([trial, q, p, "X_congruent_Y"]); continue
        if kx in seen or ky in seen:
            log.append([trial, q, p, "orbit_seen"]); continue
        seen |= {kx, ky}
        accepted.append({"trial": trial, "q": q, "p": p, "Q": Q, "P": P,
                         "X_tile": tx, "Y_tile": ty, "canon_X": f"{kx:064x}",
                         "canon_Y": f"{ky:064x}"})
        log.append([trial, q, p, "accepted"])
        if len(accepted) == N_PAIRS:
            return accepted, log, pub
    raise RuntimeError(f"only {len(accepted)} pairs within {TRIAL_CAP} trials")


# ------------------------------- geometry gates -------------------------------
def geometry_record():
    rows, log, pub = select()
    gates = {}
    # cross-check own construction against published tiles (read as data only)
    xc = {}
    tr = json.loads((ROOT / "study/triple_response/results/raw.json").read_text())
    ts = tr["triple_statistics"]
    xc["triple_response_q19_p2"] = (ts["q_index"], ts["p_index"]) == (19, 2) and \
        ts["X_tile"] == kron_binary(q_grid(19), p_grid(2)) and \
        ts["Y_tile"] == kron_binary(q_grid(19), rot180(p_grid(2)))
    ml = json.loads((ROOT / "study/marked_l/frozen/selection.json").read_text())
    for pr in ml["pairs"]:
        xc[f"marked_l_q{pr['q']}_p{pr['p']}"] = (
            pr["X_tile"] == kron_binary(q_grid(pr["q"]), p_grid(pr["p"])) and
            pr["Y_tile"] == kron_binary(q_grid(pr["q"]), rot180(p_grid(pr["p"]))))
    gates["construction_matches_published_tiles"] = all(xc.values()) and len(xc) == 6

    pub_set = set(pub.values())
    keys = [r["canon_X"] for r in rows] + [r["canon_Y"] for r in rows]
    gates["fresh_and_distinct_24_classes"] = (
        len(set(keys)) == 24 and not ({int(k, 16) for k in keys} & pub_set))

    total_bad = 0
    for r in rows:
        tx, ty = r["X_tile"], r["Y_tile"]
        bad, dx, dy = all_triple_mismatches(tx, ty)
        r["triple_offset_pairs_checked"] = (L * L) ** 2
        r["triple_mismatches"] = len(bad)
        r["triple_digest_X"], r["triple_digest_Y"] = dx, dy
        r["ones_X"] = sum(map(sum, tx)); r["ones_Y"] = sum(map(sum, ty))
        total_bad += len(bad)
    gates["all_ordered_triples_equal_incl_repeats"] = total_bad == 0
    gates["half_filled"] = all(r["ones_X"] == r["ones_Y"] == 128 for r in rows)

    # repeated-site sanity: d=0 forces b0==b1, d=e forces b1==b2 (non-vacuous bins)
    t0 = rows[0]["X_tile"]
    h00 = triple_hist_mask(t0, (0, 0), (3, 5))
    hee = triple_hist_mask(t0, (2, 7), (2, 7))
    gates["repeated_site_structure"] = (
        h00[2] == h00[3] == h00[4] == h00[5] == 0 and hee[1] == hee[2] == hee[5] == hee[6] == 0)

    # bitmask engine vs plain-loop reference on fixed offsets incl. repeats
    probe = [((0, 0), (0, 0)), ((0, 0), (1, 2)), ((5, 9), (5, 9)), ((15, 1), (0, 0)),
             ((3, 4), (11, 13)), ((8, 0), (0, 8))]
    gates["mask_equals_loop_reference"] = all(
        triple_hist_mask(r["X_tile"], d, e) == triple_hist_direct(r["X_tile"], d, e)
        for r in rows[:3] for d, e in probe)

    # periodic lifting: 128-torus histograms == 64 x tile histograms (incl. offsets
    # >= 16 and repeats); negative control: one flipped site on the 128 torus breaks it
    lift_probe = [((0, 0), (0, 0)), ((17, 3), (17, 3)), ((100, 37), (64, 127)),
                  ((0, 16), (16, 0)), ((127, 1), (5, 99))]
    lift_ok = True
    for r in rows[:2]:
        for d, e in lift_probe:
            dt, et = (d[0] % L, d[1] % L), (e[0] % L, e[1] % L)
            hx = torus_hist(r["X_tile"], d, e)
            hy = torus_hist(r["Y_tile"], d, e)
            want = [64 * v for v in triple_hist_mask(r["X_tile"], dt, et)]
            lift_ok &= hx == hy == want
    gates["lift_spot_checks"] = lift_ok
    neg = torus_hist(rows[0]["X_tile"], (0, 0), (0, 0), flip=(70, 33))
    gates["lift_negative_control_detected"] = neg != torus_hist(rows[0]["Y_tile"], (0, 0), (0, 0))

    # structural negative controls: single-bit flip; non-antiperiodic Q
    tb = [row[:] for row in rows[0]["Y_tile"]]; tb[5][9] ^= 1
    nb, _, _ = all_triple_mismatches(rows[0]["X_tile"], tb)
    Q = rows[0]["Q"]
    Q0 = Q[:2] + [Q[0][:], [Q[1][0], Q[1][1], Q[1][2], -Q[1][3]]]
    n0, _, _ = all_triple_mismatches(kron_binary(Q0, rows[0]["P"]),
                                     kron_binary(Q0, rot180(rows[0]["P"])))
    gates["bitflip_control_detected"] = len(nb) > 0
    gates["nonantiperiodic_Q_control_breaks_triples"] = len(n0) > 0
    # canon non-vacuous: translated/rotated/complemented X has the same key; Y differs
    t = rows[0]["X_tile"]
    img = roll(d4(t)[5], 3, 11)
    gates["canon_controls"] = (canon(img) == canon([[1 - v for v in rw] for rw in t]) ==
                               int(rows[0]["canon_X"], 16) != int(rows[0]["canon_Y"], 16))

    rec = {
        "schema": "threshold-flow-independent-geometry/1",
        "rule": {"seed": SEED, "draws_per_trial": ["q=rng.randrange(256)",
                 "p=rng.randrange(65536)"], "skip_q": SKIP_Q, "cap": TRIAL_CAP,
                 "n_pairs": N_PAIRS, "equivalence": "16x16 torus translations x D4 x complement",
                 "published_excluded": sorted(pub)},
        "trials_used": log[-1][0],
        "trial_log": log,
        "gates": gates,
        "construction_crosscheck": xc,
        "controls": {"bitflip_mismatching_offset_pairs": len(nb),
                     "nonantiperiodic_Q0": Q0,
                     "nonantiperiodic_Q0_mismatching_offset_pairs": len(n0),
                     "lift_flip_site": [70, 33], "lift_flip_hist": neg},
        "rows": rows,
    }
    return rec


def strip(rec):
    return json.dumps(rec, sort_keys=True)


# ---------------------------------- scoring ----------------------------------
def _num(v, what):
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
        raise ValueError(f"{what}: not a finite number: {v!r}")
    return float(v)


def _bintile(t, what):
    if not (isinstance(t, list) and len(t) == L and all(
            isinstance(r, list) and len(r) == L and all(
                type(v) is int and v in (0, 1) for v in r) for r in t)):
        raise ValueError(f"{what}: not a nested 16x16 list of binary ints")
    return t


def sign(v, tol=0.0):
    return 0 if abs(v) <= tol else (1 if v > 0 else -1)


def score(pred_doc, raw_doc, selection, noise=None, margin=None):
    """Independent scoring. Returns dict; raises ValueError on any schema/identity fault."""
    if (noise is None) == (margin is None):
        raise ValueError("supply exactly one of noise or margin")
    if noise is not None:
        noise = _num(noise, "noise")
        if noise < 0:
            raise ValueError("noise must be >= 0")
        thr = max(MARGIN_FLOOR, NOISE_MULT * noise)
    else:
        margin = _num(margin, "margin")
        if margin < 0:
            raise ValueError("margin must be >= 0")
        thr = max(MARGIN_FLOOR, margin)
    pr, rw = pred_doc.get("rows"), raw_doc.get("rows")
    if not isinstance(pr, list) or not isinstance(rw, list):
        raise ValueError("top-level 'rows' list missing")
    if not (len(pr) == len(rw) == len(selection) == N_PAIRS):
        raise ValueError(f"need exactly {N_PAIRS} rows in both files")
    out = []
    for i, (a, b, s) in enumerate(zip(pr, rw, selection)):
        for doc, nm in ((a, "prediction"), (b, "raw")):
            if (doc.get("q"), doc.get("p")) != (s["q"], s["p"]) or type(doc.get("q")) is not int \
                    or type(doc.get("p")) is not int:
                raise ValueError(f"row {i}: {nm} q,p {doc.get('q')},{doc.get('p')} != "
                                 f"selection {s['q']},{s['p']}")
        if _bintile(a.get("X_tile"), f"row {i} X_tile") != s["X_tile"]:
            raise ValueError(f"row {i}: X_tile differs from independent selection")
        if _bintile(a.get("Y_tile"), f"row {i} Y_tile") != s["Y_tile"]:
            raise ValueError(f"row {i}: Y_tile differs from independent selection")
        rx, ry = _num(a.get("Rhat_X"), f"row {i} Rhat_X"), _num(a.get("Rhat_Y"), f"row {i} Rhat_Y")
        f = _num(a.get("predicted"), f"row {i} predicted")
        if abs(f - (ry - rx)) > 1e-12 * max(1.0, abs(rx), abs(ry)):
            raise ValueError(f"row {i}: predicted != Rhat_Y - Rhat_X")
        xo, xf = _num(b.get("X_on"), f"row {i} X_on"), _num(b.get("X_off"), f"row {i} X_off")
        yo, yf = _num(b.get("Y_on"), f"row {i} Y_on"), _num(b.get("Y_off"), f"row {i} Y_off")
        g = (yo - yf) - (xo - xf)
        out.append({"q": s["q"], "p": s["p"], "g": g, "forecast": ry - rx,
                    "zero": 0.0, "equal_on": -(yf - xf),
                    "D_on": yo - xo, "D_off": yf - xf})
    n = len(out)
    mae = {k: sum(abs(r["g"] - r[k]) for r in out) / n for k in ("forecast", "zero", "equal_on")}
    sg = [(sign(r["forecast"]), sign(r["g"])) for r in out]
    res = {
        "n": n, "threshold": thr, "threshold_source": "20*noise" if noise is not None else "margin",
        "mae": mae,
        "beats_zero": mae["zero"] - mae["forecast"] > thr,
        "beats_equal_on": mae["equal_on"] - mae["forecast"] > thr,
        "sign_agree": sum(1 for a, b in sg if a == b != 0),
        "sign_reversals": sum(1 for a, b in sg if a * b == -1),
        "zero_signs": sum(1 for a, b in sg if a == 0 or b == 0),
        # mathematical coupling: the equal-on baseline error is exactly |D_on|
        "equal_on_error_identity_max_dev": max(abs(abs(r["g"] - r["equal_on"]) - abs(r["D_on"]))
                                               for r in out),
        "rows": out,
    }
    res["predictive_success_conditional_on_external_controls"] = (
        res["beats_zero"] and res["beats_equal_on"])
    return res


# ------------------------------------ CLI ------------------------------------
def main(argv=None):
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    g = sub.add_parser("geometry")
    g.add_argument("--write", action="store_true")
    s = sub.add_parser("score")
    s.add_argument("--predictions", required=True)
    s.add_argument("--raw", required=True)
    m = s.add_mutually_exclusive_group(required=True)
    m.add_argument("--noise", type=float)
    m.add_argument("--margin", type=float)
    a = ap.parse_args(argv)

    if a.cmd == "geometry":
        rec = geometry_record()
        for r in rec["rows"]:
            print(f"trial {r['trial']:3d}  q={r['q']:3d} p={r['p']:5d}  triple mismatches "
                  f"{r['triple_mismatches']}/{r['triple_offset_pairs_checked']}")
        print("gates:", json.dumps(rec["gates"]))
        print("controls:", json.dumps({k: v for k, v in rec["controls"].items()
                                       if k != "nonantiperiodic_Q0"}))
        ok = all(rec["gates"].values())
        if a.write:
            EVIDENCE.write_text(json.dumps(rec, indent=1, sort_keys=True) + "\n")
            print("wrote", EVIDENCE)
        elif EVIDENCE.exists():
            same = strip(json.loads(EVIDENCE.read_text())) == strip(rec)
            print("matches committed geometry.json:", same)
            ok &= same
        return 0 if ok else 2

    sel_fresh, _, _ = select()
    sel = json.loads(EVIDENCE.read_text())["rows"]
    if [(r["q"], r["p"], r["X_tile"], r["Y_tile"]) for r in sel] != \
            [(r["q"], r["p"], r["X_tile"], r["Y_tile"]) for r in sel_fresh]:
        print("REJECTED: committed geometry.json disagrees with recomputed selection")
        return 3
    sel = sel_fresh
    pred_b = Path(a.predictions).read_bytes()
    raw_b = Path(a.raw).read_bytes()
    print("sha256 predictions:", hashlib.sha256(pred_b).hexdigest())
    print("sha256 raw:        ", hashlib.sha256(raw_b).hexdigest())
    try:
        res = score(json.loads(pred_b), json.loads(raw_b), sel, a.noise, a.margin)
    except ValueError as exc:
        print("REJECTED:", exc)
        return 3
    print(json.dumps({k: v for k, v in res.items() if k != "rows"}, indent=1))
    for r in res["rows"]:
        print(f"q={r['q']:3d} p={r['p']:5d} g={r['g']:+.6e} forecast={r['forecast']:+.6e} "
              f"equal_on={r['equal_on']:+.6e} D_on={r['D_on']:+.6e}")
    print("NOTE: scores only; engine gates / external controls are not assessed here.")
    return 0 if res["predictive_success_conditional_on_external_controls"] else 1


if __name__ == "__main__":
    sys.exit(main())
