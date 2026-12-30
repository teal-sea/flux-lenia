#!/usr/bin/env python3
"""Recount every scored waypoint from saved arrays with integer ranks and enclosed correlations.

Standalone (NumPy and the standard library, no repository imports). Writes nothing.
See MARGINS.md for the derivation and for what this does and does not show.

    python -B study/loop_body_map/verification/check_margins.py [--score FILE]
"""
import argparse
import json
import math
from fractions import Fraction
from pathlib import Path

import numpy as np

RESULTS = Path(__file__).resolve().parent.parent / "results"
SEEDS = range(101, 111)
GROUPS = {"batch_a": range(101, 106), "batch_b": range(106, 111)}
SIZE, LEG, STEPS, TOUR_END, SAMPLES = 128, 32, 80000, 64000, 160
CELLS = SIZE * SIZE
CORNERS = {"H": (0, 0), "N": (-LEG, 0), "NE": (-LEG, LEG), "E": (0, LEG)}
TARGETS = {"cw": ("N", "NE", "E"), "ccw": ("E", "NE", "N")}
TAGS = ("w1", "w2", "w3", "end")
SCALE = 10 ** 50
F = Fraction


def require(ok, what):
    if not ok:
        raise SystemExit(f"FAIL: {what}")


def checked(x, shape, what):
    require(x.dtype == np.float64 and x.shape == shape, f"{what}: dtype or shape")
    require(bool(np.isfinite(x).all()), f"{what}: not finite")
    return x


def doubled_ranks(x):
    """Twice the 1-based average rank of each value, as exact integers."""
    flat = x.ravel()
    order = np.argsort(flat, kind="stable")
    s = flat[order]
    first = np.flatnonzero(np.r_[True, s[1:] != s[:-1]])
    end = np.r_[first[1:], flat.size]
    ranks = np.empty(flat.size, dtype=np.int64)
    ranks[order] = np.repeat(first + end + 1, end - first)
    return ranks.reshape(x.shape)


def correlation(a, b):
    """(low, high) rational bounds on the Pearson correlation of two doubled rank arrays."""
    a, b = a.ravel(), b.ravel()
    n, sa, sb = a.size, int(a.sum()), int(b.sum())
    num = n * int(a @ b) - sa * sb
    da, db = n * int(a @ a) - sa * sa, n * int(b @ b) - sb * sb
    require(da > 0 and db > 0, "zero rank norm")
    s = math.isqrt(da * db * SCALE * SCALE)     # s <= SCALE * sqrt(da * db) < s + 1
    ends = (F(num * SCALE, s), F(num * SCALE, s + 1))
    return min(ends), max(ends)                 # min and max handle either sign of num


def minus(x, y):
    return x[0] - y[1], x[1] - y[0]


def largest(xs):
    return max(x[0] for x in xs), max(x[1] for x in xs)


def passes(margin):
    """Decide margin >= 0, or stop if the bounds do not settle it."""
    if margin[0] >= 0:
        return True
    require(margin[1] < 0, "undetermined margin")
    return False


def margins(body, shifted, stay, target):
    """Margin bounds of each written condition; target is None at the return."""
    m = {k: correlation(body, v) for k, v in shifted.items()}
    half = (stay[0] / 2, stay[1] / 2)
    if target is None:
        other = largest([m[k] for k in ("N", "NE", "E")])
        return {"over_others": minus(minus(m["H"], other), (F(1, 5),) * 2),
                "formed": minus(m["H"], half)}
    other = largest([v for k, v in m.items() if k != target])
    return {"left_home": minus(minus(m[target], m["H"]), (F(1, 5),) * 2),
            "over_others": minus(minus(m[target], other), (F(1, 10),) * 2),
            "formed": minus(m[target], half)}


def load_copy(folder, name):
    with np.load(folder / f"{name}.npz", allow_pickle=False) as z:
        bodies = {t: checked(z[f"B_{t}"], (SIZE, SIZE), f"{name} B_{t}") for t in TAGS[:3]}
        bodies["end"] = checked(z["A_end"], (3, SIZE, SIZE), f"{name} A_end").sum(axis=0)
        t = z["t"]
        food = checked(z["food"], (STEPS // 100 + 1,), f"{name} food")
    require(np.array_equal(t, np.arange(0, STEPS + 1, 100)), f"{name}: sample times")
    late = food[(t > TOUR_END) & (t <= STEPS)]
    require(late.size == SAMPLES, f"{name}: late sample count")
    return {k: doubled_ranks(v) for k, v in bodies.items()}, [float(v) for v in late]


def check_world(folder, seed, saved):
    meta = json.loads((folder / "meta.json").read_text())
    schedule = {"seed": seed, "leg_cells": LEG, "step_interval": 500,
                "hold_steps": STEPS - TOUR_END, "steps": STEPS}
    require(all(meta[k] == v for k, v in schedule.items()), f"{seed}: schedule")
    with np.load(folder / "start.npz", allow_pickle=False) as z:
        start = checked(z["A"], (3, SIZE, SIZE), f"{seed} start").sum(axis=0)
    r0 = doubled_ranks(start)
    shifted = {k: np.roll(r0, v, axis=(0, 1)) for k, v in CORNERS.items()}

    home, home_food = load_copy(folder, "home")
    stay = {t: correlation(home[t], r0) for t in TAGS}
    m = {k: correlation(home["end"], v) for k, v in shifted.items()}
    other = largest([m[k] for k in ("N", "NE", "E")])
    own_ok = passes(minus(m["H"], (F(2, 5),) * 2))
    gap_ok = passes(minus(minus(m["H"], other), (F(1, 5),) * 2))
    anchor = own_ok and gap_ok
    require(anchor == saved["c1_pass"], f"{seed}: anchor differs from score")

    out = {"seed": seed, "anchor": anchor, "loops": {}}
    for name, targets in TARGETS.items():
        ranks, food = load_copy(folder, name)
        scored = saved["loops"][name]
        points = {}
        for tag, target in zip(TAGS, targets + (None,)):
            points[tag] = margins(ranks[tag], shifted, stay[tag], target)
            hit = all([passes(v) for v in points[tag].values()])
            require(hit == scored["waypoints"][tag]["hit"],
                    f"{seed} {name} {tag}: hit differs from score")
        hits = sum(all(passes(v) for v in p.values()) for p in points.values())
        complete = anchor and hits == len(TAGS)
        # Both sides have SAMPLES terms, so sums compare as means. One-sided: less food passes.
        exact = sum(map(F, food)) <= F(21, 20) * sum(map(F, home_food))
        rounded = math.fsum(food) / SAMPLES <= 1.05 * (math.fsum(home_food) / SAMPLES)
        require(exact == rounded, f"{seed} {name}: exact and float food decisions differ")
        require(complete == scored["completes_loop"], f"{seed} {name}: completion differs")
        require(exact == scored["feeds_within_5pct"], f"{seed} {name}: feeding differs")
        out["loops"][name] = {"points": points, "hits": hits, "complete": complete, "fed": exact}
    out["both"] = all(v["complete"] for v in out["loops"].values())
    out["joint"] = out["both"] and all(v["fed"] for v in out["loops"].values())
    require(out["both"] == saved["both_complete_loop"], f"{seed}: primary flag differs")
    require(out["joint"] == saved["both_loop_and_feed"], f"{seed}: joint flag differs")
    return out


def aggregate(worlds, key, saved):
    by_group = {g: sum(w[key] for w in worlds if w["seed"] in s) for g, s in GROUPS.items()}
    count = sum(by_group.values())
    verdict = "pass" if count >= 8 and min(by_group.values()) >= 3 else "fail"
    require(saved["count"] == count and saved["total"] == len(worlds)
            and saved["by_group"] == by_group and saved["verdict"] == verdict
            and saved["needed"] == {"total": 8, "per_group": 3}, f"{key}: aggregate differs")
    groups = ", ".join(f"{g} {c}/5" for g, c in by_group.items())
    return f"{count}/{len(worlds)} ({groups}), {verdict}"


def bounds(x, digits=12):
    """Outward rounded decimal bounds."""
    q = 10 ** digits
    return f"[{math.floor(x[0] * q) / q:+.{digits}f}, {math.ceil(x[1] * q) / q:+.{digits}f}]"


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--score", type=Path, default=RESULTS / "score.json")
    score = json.loads(ap.parse_args().score.read_text())
    saved = {w["seed"]: w for w in score["worlds"]}
    require(len(score["worlds"]) == len(SEEDS) and sorted(saved) == list(SEEDS)
            and not score["invalid_seeds"] and not score["incomplete_seeds"], "world list")

    worlds = [check_world(RESULTS / "runs" / str(s), s, saved[s]) for s in SEEDS]
    loops = [(w["seed"], n, v) for w in worlds for n, v in w["loops"].items()]
    totals = {"completes_loop": sum(v["complete"] for *_, v in loops),
              "feeds_within_5pct": sum(v["fed"] for *_, v in loops),
              "loops_and_feeds": sum(v["complete"] and v["fed"] for *_, v in loops),
              "waypoints_hit": sum(v["hits"] for *_, v in loops),
              "total_loops": len(loops), "total_waypoints": 4 * len(loops)}
    require(totals == score["loop_totals"], "loop totals differ")
    returns = sum(all(passes(m) for m in v["points"]["end"].values()) for *_, v in loops)
    primary = aggregate(worlds, "both", score["primary"])
    joint = aggregate(worlds, "joint", score["loops_and_feeds"])
    anchored = aggregate(worlds, "anchor", score["c1_anchor"])

    near = loops[[(s, n) for s, n, _ in loops].index((103, "ccw"))][2]["points"]["w2"]["formed"]
    # The smallest true margin lies between the smallest lower and smallest upper bound.
    ends = [(m, s, n, c) for s, n, v in loops for c, m in v["points"]["end"].items()]
    tight = (min(e[0][0] for e in ends), min(e[0][1] for e in ends))
    _, seed, name, cond = min(ends, key=lambda e: e[0][0])

    print(f"returns {returns}/20, completed loops {totals['completes_loop']}/20, "
          f"waypoints {totals['waypoints_hit']}/80")
    print(f"anchor: {anchored}")
    print(f"primary (both loops complete): {primary}")
    print(f"both loops complete and feed: {joint}")
    print(f"world 103 ccw w2 formed margin: {bounds(near)}")
    print(f"tightest return margin ({seed} {name} {cond}): {bounds(tight)}")
    print("all recounted flags agree with the score file")


if __name__ == "__main__":
    main()
