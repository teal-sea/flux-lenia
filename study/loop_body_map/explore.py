"""Closer look at the committed closed-loop results: why the rank-pattern return and the center of
mass tell different stories. Written AFTER the score was known, so nothing here is a test and nothing
here changes a score.

    python -B study/loop_body_map/explore.py --runs study/loop_body_map/results/runs

NumPy and the standard library only. Reads the raw arrays and results/score.json, writes nothing.
Output is saved as study/loop_body_map/results/explore.txt. The frozen scorer is imported for its
rank, correlation and center of mass functions, and the recomputed waypoint hits, center of mass
distances and food ratios are asserted equal to the committed score.
"""
from __future__ import annotations

import json
import math
import sys
from collections import deque
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import score as S  # noqa: E402

SEEDS = S.TEST_SEEDS
LOOPS = S.LOOPS
COPIES = ("home", "cw", "ccw", "twin")
TAGS = ("w1", "w2", "w3", "end")
N = 128
FAR = 8          # cells: a "second peak" must be farther than this from the best shift
NEAR = 0.02      # correlation: shifts this close to the best are counted as near ties
PIECE = 0.1      # density above which a starting cell belongs to a separate piece


def wrap(v):
    return (v + N // 2) % N - N // 2


def torus(a, b) -> float:
    """Distance in cells on the wrapping grid between two (row, column) points."""
    return math.hypot(wrap(a[0] - b[0]), wrap(a[1] - b[1]))


def moment(B) -> tuple:
    """Length of the mass weighted mean of exp(2 pi i k / 128) along rows and columns. 1 means all
    mass at one coordinate; near 0 means the center of mass direction is weakly defined."""
    phase = np.exp(2j * np.pi * np.arange(N) / N)
    return tuple(float(abs(np.dot(B.sum(axis=1 - ax), phase)) / B.sum()) for ax in (0, 1))


def standard(x) -> np.ndarray:
    x = x - x.mean()
    return x / math.sqrt(float((x * x).sum()))


def shift_map(B, B0, ranks=True) -> np.ndarray:
    """c[dy, dx] = correlation of B with numpy.roll(B0, (dy, dx)), for all 16,384 integer shifts.
    Rolling a field rolls its ranks, so with ranks=True every entry is an exact rank correlation
    (up to FFT rounding)."""
    f = (lambda x: S.average_ranks(x).reshape(x.shape)) if ranks else (lambda x: x)
    a, b = standard(f(B)), standard(f(B0))
    return np.fft.irfft2(np.fft.rfft2(a) * np.conj(np.fft.rfft2(b)), s=a.shape)


def registration(B, B0, ranks=True) -> dict:
    c = shift_map(B, B0, ranks)
    y, x = (int(v) for v in np.unravel_index(int(np.argmax(c)), c.shape))
    k = np.arange(N)
    dist = np.hypot(wrap(k[:, None] - y), wrap(k[None, :] - x))
    near = c >= c[y, x] - NEAR
    return {"shift": (wrap(y), wrap(x)), "best": float(c[y, x]), "zero": float(c[0, 0]),
            "far": float(c[dist > FAR].max()), "near_n": int(near.sum()),
            "near_radius": float(dist[near].max())}


def pieces(B0) -> tuple:
    """Separate starting pieces (4-connected on the wrapping grid, density above PIECE), then every
    other cell given to the nearest piece by grid steps. Returns (label per cell, piece count)."""
    lab = np.full(B0.shape, -1)
    dense = B0 > PIECE

    def around(y, x):
        return ((y + 1) % N, x), ((y - 1) % N, x), (y, (x + 1) % N), (y, (x - 1) % N)

    n = 0
    for y0, x0 in zip(*np.nonzero(dense)):
        if lab[y0, x0] >= 0:
            continue
        lab[y0, x0] = n
        todo = [(y0, x0)]
        while todo:
            for p in around(*todo.pop()):
                if dense[p] and lab[p] < 0:
                    lab[p] = n
                    todo.append(p)
        n += 1
    queue = deque(zip(*np.nonzero(dense)))
    while queue:
        y, x = queue.popleft()
        for p in around(y, x):
            if lab[p] < 0:
                lab[p] = lab[y, x]
                queue.append(p)
    return lab, n


def split_com(B, B0, lab, n) -> dict:
    """Two counterfactual bodies. 'share': the starting body with each region rescaled to the
    region's share of mass in B. 'inside': B with each region rescaled back to the starting mass.
    Returns the center of mass distance of each from the start, and the mass share that changed
    region (half the summed absolute change)."""
    m0 = np.bincount(lab.ravel(), B0.ravel(), n)
    m = np.bincount(lab.ravel(), B.ravel(), n)
    w, w0 = m / m.sum(), m0 / m0.sum()
    share = B0 * (w / w0)[lab]
    inside = B * (w0 / w)[lab]
    return {"share": S.circular_shift_error(share, B0, (0, 0)),
            "inside": S.circular_shift_error(inside, B0, (0, 0)),
            "moved": float(0.5 * np.abs(w - w0).sum())}


def load(runs: Path) -> dict:
    worlds = {}
    for s in SEEDS:
        folder = runs / str(s)
        with np.load(folder / "start.npz", allow_pickle=False) as z:
            w = {"B0": z["A"].sum(axis=0)}
        for c in S.COPIES:
            with np.load(folder / f"{c}.npz", allow_pickle=False) as z:
                d = {k: z[k] for k in ("t", "food", "corr_H", "B_w1", "B_w2", "B_w3", "B_w4")}
                d["B_end"] = z["A_end"].sum(axis=0)
            w[c] = d
        worlds[s] = w
    return worlds


def waypoint_margins(w: dict, copy: str, tag: str, i: int) -> dict:
    """Signed margin of each condition of the written rule (>= 0 passes)."""
    B0 = w["B0"]
    m = S.corner_matches(w[copy]["B_end" if tag == "end" else f"B_{tag}"], B0, 32)
    stay = S.rank_corr(w["home"]["B_end" if tag == "end" else f"B_{tag}"], B0)
    if tag == "end":
        other = max(m[k] for k in ("N", "NE", "E"))
        return {"over_others": m["H"] - other - S.RETURN_CORNER,
                "formed": m["H"] - S.FORMED * stay}
    t = S.TARGETS[copy][i]
    other = max(m[k] for k in S.CORNER_NAMES if k != t)
    return {"left_home": m[t] - m["H"] - S.LEFT_HOME,
            "over_others": m[t] - other - S.RIGHT_CORNER,
            "formed": m[t] - S.FORMED * stay}


def ratio_at(w, copy, step) -> float:
    i = step // S.SAMPLE_EVERY
    assert w[copy]["t"][i] == step
    return float(w[copy]["food"][i] / w["home"]["food"][i])


def late(w, copy, lo=64000, hi=80000) -> float:
    return S.late_left(w[copy]["t"], w[copy]["food"], lo, hi)


def analyse(runs: Path) -> dict:
    score = json.loads((HERE / "results" / "score.json").read_text())
    scored = {v["seed"]: v for v in score["worlds"]}
    worlds = load(runs)
    out = {"score": score, "worlds": worlds, "margins": {}, "loop": {}, "split": {}}
    for s, w in worlds.items():
        B0 = w["B0"]
        lab, n = pieces(B0)
        for c in LOOPS:
            for i, tag in enumerate(TAGS):
                m = waypoint_margins(w, c, tag, i)
                assert (min(m.values()) >= 0) == scored[s]["loops"][c]["waypoints"][tag]["hit"]
                out["margins"][s, c, tag] = m
        for c in COPIES:
            B = w[c]["B_end"]
            r = {"com": S.circular_shift_error(B, B0, (0, 0)), "R": moment(B), "R0": moment(B0),
                 "com_vs_home": torus(S.circular_com(B), S.circular_com(w["home"]["B_end"])),
                 "reg": registration(B, B0), "raw": registration(B, B0, ranks=False),
                 "split": split_com(B, B0, lab, n), "pieces": n,
                 "H64": float(w[c]["corr_H"][640]), "H80": float(w[c]["corr_H"][800]),
                 "com64": S.circular_shift_error(w[c]["B_w4"], B0, (0, 0)),
                 "com_move": torus(S.circular_com(w[c]["B_w4"]), S.circular_com(B)),
                 "reg64": registration(w[c]["B_w4"], B0),
                 "same": S.rank_corr(w[c]["B_w4"], B)}
            if c in LOOPS:
                sc = scored[s]["loops"][c]
                r["food_late"] = late(w, c) / late(w, "home")
                assert math.isclose(r["com"], sc["final_pos_error_cells"], abs_tol=1e-9)
                assert math.isclose(r["food_late"], sc["food_ratio_vs_home"], rel_tol=1e-12)
            out["loop"][s, c] = r
    return out


def med(v) -> float:
    return float(np.median(list(v)))


def span(v, p=3) -> str:
    v = list(v)
    return f"median {med(v):.{p}f}, range {min(v):.{p}f} to {max(v):.{p}f}"


def report(a: dict) -> list:
    score, L, M, W = a["score"], a["loop"], a["margins"], a["worlds"]
    keys = [(s, c) for s in SEEDS for c in LOOPS]
    sc = {v["seed"]: v for v in score["worlds"]}
    out = ["Exploratory numbers, computed after the score was known. Nothing here is a rescore.", ""]

    p, t = score["primary"], score["loop_totals"]
    out.append("1. The frozen scorer's counts")
    out.append(f"   primary (both loops complete): {p['count']}/10 worlds, batch_a {p['by_group']['batch_a']}/5, "
               f"batch_b {p['by_group']['batch_b']}/5, needed 8 and 3 per group: {p['verdict']}")
    for k in ("loops_and_feeds", "home_stands_in", "c1_anchor"):
        r = score[k]
        out.append(f"   {k}: {r['count']}/10 ({r['by_group']['batch_a']} + {r['by_group']['batch_b']}) {r['verdict']}")
    out.append(f"   loops complete {t['completes_loop']}/20, feed within 5% {t['feeds_within_5pct']}/20, "
               f"both {t['loops_and_feeds']}/20, waypoints {t['waypoints_hit']}/80")
    out.append(f"   invalid worlds {len(score['invalid_seeds'])}, incomplete {len(score['incomplete_seeds'])}")

    hit = {k: min(v.values()) >= 0 for k, v in M.items()}
    out += ["", "2. Hits by waypoint and direction"]
    for i, tag in enumerate(TAGS):
        parts = []
        for c in LOOPS:
            corner = S.TARGETS[c][i] if tag != "end" else "H"
            parts.append(f"{c} ({corner}) {sum(hit[s, c, tag] for s in SEEDS)}/10")
        out.append(f"   {tag:3s}: {'  '.join(parts)}  total {sum(hit[s, c, tag] for s, c in keys)}/20")
    out.append(f"   cw total {sum(hit[s, 'cw', g] for s in SEEDS for g in TAGS)}/40, "
               f"ccw total {sum(hit[s, 'ccw', g] for s in SEEDS for g in TAGS)}/40")
    out.append(f"   misses in transit (w1 to w3): {sum(not hit[s, c, g] for s, c in keys for g in TAGS[:3])}/60, "
               f"at return (end): {sum(not hit[s, c, 'end'] for s, c in keys)}/20")
    out.append("   by world (w1 w2 w3 end; 1 = hit)   cw     ccw")
    for s in SEEDS:
        out.append(f"   {s}                              " +
                   "   ".join("".join(str(int(hit[s, c, g])) for g in TAGS) for c in LOOPS))

    out += ["", "3. Missed waypoints: signed margin of every condition (negative fails)",
            "   left_home: target - H - 0.20; over_others: target - best other - 0.10 (end: H - best other - 0.20);",
            "   formed: target - 0.50 x unmoved copy's match to start at the same step"]
    for k, m in M.items():
        if not hit[k]:
            out.append(f"   {k[0]} {k[1]:3s} {k[2]}: " + "  ".join(f"{n} {v:+.4f}" for n, v in m.items()))
    out.append("   failed worlds, lowest margin over both loops (nearest to 0 = closest to passing):")
    low = {}
    for s in SEEDS:
        if not sc[s]["both_complete_loop"]:
            low[s] = min((v, n, c, g) for (q, c, g), m in M.items() if q == s for n, v in m.items())
    for s, (v, n, c, g) in sorted(low.items(), key=lambda kv: -kv[1][0]):
        misses = sum(not hit[s, c2, g2] for c2 in LOOPS for g2 in TAGS)
        out.append(f"   world {s}: {v:+.4f} ({c} {g} {n}), {misses} missed waypoints")
    out.append("   tightest passed waypoint condition: " +
               "{:+.4f} (world {} {} {} {})".format(*min(
                   (v, k[0], k[1], k[2], n) for k, m in M.items() if hit[k] for n, v in m.items())))
    out.append("   smallest margin at the 20 returns: " +
               "{:+.4f} (world {} {} {})".format(*min(
                   (v, s, c, n) for s, c in keys for n, v in M[s, c, "end"].items())))

    out += ["", "4. Food left: loop copy / unmoved copy"]
    out.append("   seed  cw mean  ccw mean | cw t=80000  ccw t=80000 | twin mean  twin t=80000 | home/live food")
    tw = {s: late(W[s], "twin") / late(W[s], "home") for s in SEEDS}
    for s in SEEDS:
        out.append(f"   {s}   {L[s, 'cw']['food_late']:.3f}    {L[s, 'ccw']['food_late']:.3f}   |   "
                   f"{ratio_at(W[s], 'cw', 80000):.3f}       {ratio_at(W[s], 'ccw', 80000):.3f}    |   "
                   f"{tw[s]:.3f}       {ratio_at(W[s], 'twin', 80000):.3f}     |   {sc[s]['home_vs_food_ratio']:.3f}")
    for label, v in (("mean over steps 64,100 to 80,000 (scored)", [L[k]["food_late"] for k in keys]),
                     ("value at step 80,000 only", [ratio_at(W[s], c, 80000) for s, c in keys]),
                     ("value at step 64,000 only", [ratio_at(W[s], c, 64000) for s, c in keys])):
        out.append(f"   loops, {label}: {span(v)}; <=1.05 in {sum(x <= 1.05 for x in v)}/20, below 1 in {sum(x < 1 for x in v)}/20")
    for lo, hi in ((64000, 72000), (72000, 80000)):
        v = [late(W[s], c, lo, hi) / late(W[s], "home", lo, hi) for s, c in keys]
        out.append(f"   loops, mean over ({lo}, {hi}]: median ratio {med(v):.3f}; <=1.05 in {sum(x <= 1.05 for x in v)}/20")
    out.append(f"   twin / home, scored window: {span(tw.values())}; within 0.5% in "
               f"{sum(abs(x - 1) <= 0.005 for x in tw.values())}/10 worlds")
    out.append(f"   unmoved / live food sensing: {span(sc[s]['home_vs_food_ratio'] for s in SEEDS)}; <=1.05 in {score['home_stands_in']['count']}/10")

    out += ["", "5. Final center of mass (COM) against best periodic rank registration with the start (t=80000)",
            "   COM: frozen circular COM distance from the start, cells. vs_home: distance from the unmoved copy's COM.",
            "   R: circular moment lengths (rows, columns). shift: best of all 16,384 integer shifts of the start.",
            f"   best/zero: rank correlation at that shift / at no shift. far: best correlation more than {FAR} cells from it.",
            "   seed copy    COM  vs_home    R            shift      |shift|  best   zero   far    near ties (radius)"]
    for s in SEEDS:
        for c in COPIES:
            r = L[s, c]
            g = r["reg"]
            out.append(f"   {s} {c:4s}  {r['com']:5.1f}  {r['com_vs_home']:5.1f}   {r['R'][0]:.3f} {r['R'][1]:.3f}  "
                       f"({g['shift'][0]:+3d},{g['shift'][1]:+3d})   {math.hypot(*g['shift']):5.2f}   {g['best']:.3f}  {g['zero']:.3f}  "
                       f"{g['far']:.3f}  {g['near_n']:3d} ({g['near_radius']:.1f})")
    out.append(f"   start R over 10 worlds, smaller axis: {span(min(L[s, 'home']['R0']) for s in SEEDS)}; "
               f"larger axis: {span(max(L[s, 'home']['R0']) for s in SEEDS)}")
    for name, sel in (("loops", keys), ("unmoved", [(s, "home") for s in SEEDS]),
                      ("twin", [(s, "twin") for s in SEEDS])):
        rs = [L[k] for k in sel]
        sh = [math.hypot(*r["reg"]["shift"]) for r in rs]
        out.append(f"   {name} ({len(rs)}): COM {span((r['com'] for r in rs), 1)}")
        out.append(f"      |best shift| {span(sh, 2)}; <=2 cells in {sum(x <= 2 for x in sh)}/{len(rs)}")
        out.append(f"      best correlation {span(r['reg']['best'] for r in rs)}; gain over zero shift {span(r['reg']['best'] - r['reg']['zero'] for r in rs)}")
        out.append(f"      best minus far peak {span(r['reg']['best'] - r['reg']['far'] for r in rs)}; near-tie radius max {max(r['reg']['near_radius'] for r in rs):.1f}")
    v = [L[k]["com_vs_home"] for k in keys]
    out.append(f"   loop COM to unmoved COM, same world and step: {span(v, 1)}")
    out.append(f"   loop COM farther from start than unmoved COM: {sum(L[s, c]['com'] > L[s, 'home']['com'] for s, c in keys)}/20")
    low_r = sorted(keys, key=lambda k: min(L[k]["R"]))
    out.append(f"   loops with COM > 10 cells: {sum(L[k]['com'] > 10 for k in keys)}/20; of those, both R >= 0.2: "
               f"{sum(L[k]['com'] > 10 and min(L[k]['R']) >= 0.2 for k in keys)}")
    out.append(f"   COM of the 10 loops with the smallest R: median {med(L[k]['com'] for k in low_r[:10]):.1f}; "
               f"of the 10 with the largest: {med(L[k]['com'] for k in low_r[10:]):.1f}")

    out += ["", "6. Same search on the raw densities (ordinary correlation, weighted toward dense cells)"]
    for name, sel in (("loops", keys), ("unmoved", [(s, "home") for s in SEEDS])):
        sh = [math.hypot(*L[k]["raw"]["shift"]) for k in sel]
        out.append(f"   {name}: best correlation {span(L[k]['raw']['best'] for k in sel)}")
        out.append(f"      |best shift| {span(sh, 2)}; <=2 cells in {sum(x <= 2 for x in sh)}/{len(sel)}")
    low = [float((W[s]["B0"] < 1e-3).mean()) for s in SEEDS]
    dense = [float((W[s]["B0"] > PIECE).mean()) for s in SEEDS]
    held = [float(W[s]["B0"][W[s]["B0"] > PIECE].sum() / W[s]["B0"].sum()) for s in SEEDS]
    out.append(f"   starting bodies: share of cells below density 0.001: {span(low)}")
    out.append(f"      share of cells above {PIECE}: {span(dense)}; share of mass in them: {span(held)}")
    out.append("   loops with |raw shift| > 2 cells: " + "; ".join(
        f"{s} {c} {L[s, c]['raw']['shift']} best {L[s, c]['raw']['best']:.3f}"
        for s, c in keys if math.hypot(*L[s, c]["raw"]["shift"]) > 2))

    out += ["", f"7. COM split by starting piece (pieces: 4-connected cells above {PIECE}, other cells to the nearest piece)",
            "   share: start body with only the mass per region changed to the final shares.",
            "   inside: final body with the mass per region put back to the starting shares.",
            "   The two do not add up. Matter that crossed a region border counts as a share change.",
            "   These rescaled bodies are a description, not a cause.",
            "   seed copy  pieces  mass share changed   COM   share only   inside only"]
    for s in SEEDS:
        for c in ("home", "cw", "ccw"):
            r, q = L[s, c], L[s, c]["split"]
            out.append(f"   {s} {c:4s}    {r['pieces']:2d}        {q['moved']:.3f}         {r['com']:5.1f}     {q['share']:5.1f}       {q['inside']:5.1f}")
    for name, sel in (("loops", keys), ("unmoved", [(s, "home") for s in SEEDS])):
        out.append(f"   {name}: share only {span((L[k]['split']['share'] for k in sel), 1)}")
        out.append(f"      inside only {span((L[k]['split']['inside'] for k in sel), 1)}")
        out.append(f"      share only farther than inside only in {sum(L[k]['split']['share'] > L[k]['split']['inside'] for k in sel)}/{len(sel)}")
        out.append(f"      mass share changed {span(L[k]['split']['moved'] for k in sel)}")

    out += ["", "8. How settled: step 64,000 (tour over) against step 80,000",
            "   64,000 bodies are the saved 64 bit B_w4 arrays; H (match to start) is the saved 64 bit series."]
    for name, sel in (("loops", keys), ("unmoved", [(s, "home") for s in SEEDS])):
        rs = [L[k] for k in sel]
        out.append(f"   {name}: H at 64,000 {span(r['H64'] for r in rs)}")
        out.append(f"      H at 80,000 {span(r['H80'] for r in rs)}; rose in {sum(r['H80'] > r['H64'] for r in rs)}/{len(rs)}")
        out.append(f"      |best shift| at 64,000 {span((math.hypot(*r['reg64']['shift']) for r in rs), 2)}")
        out.append(f"      COM distance from start at 64,000 {span((r['com64'] for r in rs), 1)}")
        out.append(f"      COM movement 64,000 to 80,000 {span((r['com_move'] for r in rs), 1)}")
        out.append(f"      rank correlation of body at 64,000 with body at 80,000 {span(r['same'] for r in rs)}")
    out.append("   median H over the 20 loops by step: " + "  ".join(
        f"{t // 1000}k {med(W[s][c]['corr_H'][t // 100] for s, c in keys):.3f}"
        for t in (64000, 68000, 72000, 76000, 80000)))
    out.append("   median H over the 10 unmoved by step: " + "  ".join(
        f"{t // 1000}k {med(W[s]['home']['corr_H'][t // 100] for s in SEEDS):.3f}"
        for t in (64000, 68000, 72000, 76000, 80000)))

    out += ["", "9. World 108, where the 1e-9 twin did not stay with the unmoved copy"]
    out.append(f"   match to start at 80,000: unmoved {sc[108]['home_end_H']:.3f}, twin {sc[108]['twin_end_H']:.3f}; "
               f"mean food twin/unmoved over steps 64,100 to 80,000 {tw[108]:.3f}, at step 80,000 only "
               f"{ratio_at(W[108], 'twin', 80000):.3f}; COM twin to unmoved {L[108, 'twin']['com_vs_home']:.1f} cells")
    out.append(f"   other 9 worlds, largest twin to unmoved COM distance: "
               f"{max(L[s, 'twin']['com_vs_home'] for s in SEEDS if s != 108):.1f} cells "
               f"(world {max((s for s in SEEDS if s != 108), key=lambda s: L[s, 'twin']['com_vs_home'])})")
    return out


def main(argv) -> int:
    if len(argv) != 2 or argv[0] != "--runs":
        raise SystemExit(__doc__)
    print("\n".join(report(analyse(Path(argv[1])))))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
