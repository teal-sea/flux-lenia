"""Decision rules of the loop body map study, written from the contract."""
import math

import numpy as np

import replay as R

CORNER_NAMES = ("H", "N", "NE", "E")
TARGETS = {"cw": ("N", "NE", "E"), "ccw": ("E", "NE", "N")}
FLOAT_TOL = 1e-12
POSITION_TOL = 1e-9


def _ranks(a):
    _, inverse, counts = np.unique(np.ravel(a), return_inverse=True, return_counts=True)
    return (np.cumsum(counts) - 0.5 * (counts - 1))[inverse]


def rank_corr(a, b):
    """Spearman correlation with average ranks for exact ties."""
    x, y = _ranks(a), _ranks(b)
    x, y = x - x.mean(), y - y.mean()
    return float(np.dot(x, y) / np.sqrt(np.dot(x, x) * np.dot(y, y)))


def _circular_centre(B, axis):
    n = B.shape[axis]
    w = B.sum(axis=1 - axis)
    angle = 2.0 * np.pi * np.arange(n) / n
    return math.atan2(float(np.dot(w, np.sin(angle))), float(np.dot(w, np.cos(angle)))) * n / (2 * math.pi)


def circular_shift_error(B, B0, shift):
    """Torus distance in cells between the circular mass centre of B and that of B0 moved by shift."""
    parts = []
    for axis in (0, 1):
        n = B.shape[axis]
        d = _circular_centre(B, axis) - _circular_centre(B0, axis) - shift[axis]
        parts.append((d + n / 2) % n - n / 2)
    return math.hypot(*parts)


def corner_matches(B, B0, L):
    return {k: rank_corr(B, R.shifted(B0, off)) for k, off in R.corners(L).items()}


def away_waypoint(m, target, step, home_stay):
    other = max(m[k] for k in CORNER_NAMES if k != target)
    hit = (m[target] - m["H"] >= 0.20 and m[target] - other >= 0.10
           and m[target] >= 0.50 * home_stay)
    return {"target": target, "step": step, "target_match": m[target], "home_match": m["H"],
            "other_max": other, "hit": bool(hit)}


def return_waypoint(m, step, home_stay):
    away = max(m[k] for k in ("N", "NE", "E"))
    hit = m["H"] - away >= 0.20 and m["H"] >= 0.50 * home_stay
    return {"target": "H", "step": step, "target_match": m["H"], "home_match": m["H"],
            "other_max": away, "hit": bool(hit)}


def late_food(t, food, plan):
    t, food = np.asarray(t), np.asarray(food)
    keep = (t > plan.waypoint(4)) & (t <= plan.steps)
    return math.fsum(float(v) for v in food[keep]) / int(keep.sum())


def score_world(seed, B0, copies, plan):
    """copies[name] holds B_w1, B_w2, B_w3, B_end, t, food and corr_sched."""
    L = plan.leg_cells
    home = copies["home"]
    left = {c: late_food(copies[c]["t"], copies[c]["food"], plan) for c in R.COPIES}
    home_end = corner_matches(home["B_end"], B0, L)
    home_other = max(home_end[k] for k in ("N", "NE", "E"))
    c1 = bool(home_end["H"] >= 0.40 and home_end["H"] - home_other >= 0.20)
    loops = {}
    for copy in R.LOOPS:
        d = copies[copy]
        wps = {}
        for i, target in enumerate(TARGETS[copy], 1):
            tag = f"w{i}"
            stay = rank_corr(home["B_" + tag], B0)
            wps[tag] = away_waypoint(corner_matches(d["B_" + tag], B0, L), target,
                                     plan.waypoint(i), stay)
        wps["end"] = return_waypoint(corner_matches(d["B_end"], B0, L), plan.steps, home_end["H"])
        hit = sum(int(w["hit"]) for w in wps.values())
        completes = bool(c1 and hit == 4)
        feeds = bool(left[copy] <= 1.05 * left["home"])
        loops[copy] = {
            "copy": copy, "waypoints": wps, "waypoints_hit": hit, "completes_loop": completes,
            "left": left[copy], "food_ratio_vs_home": left[copy] / left["home"],
            "feeds_within_5pct": feeds, "loops_and_feeds": bool(completes and feeds),
            "peak_food_ratio": float(np.max(d["food"])) / float(d["food"][0]),
            "min_sched_corr": float(np.min(d["corr_sched"])),
            "final_pos_error_cells": circular_shift_error(d["B_end"], B0, (0, 0))}
    within = bool(left["home"] <= 1.05 * left["food"])
    return {
        "seed": int(seed), "group": R.group_of(seed), "c1_pass": c1,
        "home_end_H": home_end["H"], "home_other_max": home_other,
        "left_home": left["home"], "left_food": left["food"], "left_twin": left["twin"],
        "twin_end_H": rank_corr(copies["twin"]["B_end"], B0),
        "home_vs_food_ratio": left["home"] / left["food"], "home_within_5pct_of_food": within,
        "home_stands_in": bool(c1 and within),
        "both_complete_loop": bool(all(loops[c]["completes_loop"] for c in R.LOOPS)),
        "either_completes_loop": bool(any(loops[c]["completes_loop"] for c in R.LOOPS)),
        "both_loop_and_feed": bool(all(loops[c]["loops_and_feeds"] for c in R.LOOPS)),
        "loops": loops}


def study_rule(worlds, flag, invalid_seeds):
    test = [w for w in worlds if w["seed"] in R.TEST_SEEDS]
    by_group = {g: sum(1 for w in test if w["group"] == g and w[flag] is True)
                for g in ("batch_a", "batch_b")}
    count = sum(1 for w in test if w[flag] is True)
    complete = len(test) == 10 and not invalid_seeds
    if not complete:
        verdict = "incomplete"
    else:
        verdict = "pass" if count >= 8 and min(by_group.values()) >= 3 else "fail"
    return {"count": count, "total": len(test), "by_group": by_group,
            "needed": {"total": 8, "per_group": 3}, "complete": complete, "verdict": verdict}


def _median(values):
    return float(np.median(values)) if values else None


def study_score(worlds, practice, invalid_seeds, incomplete_seeds):
    worlds = sorted(worlds, key=lambda w: w["seed"])
    if not practice:
        worlds = [w for w in worlds if w["seed"] in R.TEST_SEEDS]
    invalid_seeds, incomplete_seeds = sorted(invalid_seeds), sorted(incomplete_seeds)
    loops = [w["loops"][c] for w in worlds for c in R.LOOPS]
    n = len(worlds)
    rules = {name: study_rule(worlds, flag, invalid_seeds) for name, flag in (
        ("primary", "both_complete_loop"), ("loops_and_feeds", "both_loop_and_feed"),
        ("home_stands_in", "home_stands_in"), ("c1_anchor", "c1_pass"))}

    def match(tag):
        return _median([x["waypoints"][tag]["target_match"] for x in loops])

    return {
        "study": "loop_body_map", "practice": bool(practice),
        "complete": rules["primary"]["complete"], "world_count": n,
        "invalid_seeds": invalid_seeds, "incomplete_seeds": incomplete_seeds, **rules,
        "loop_totals": {
            "total_loops": 2 * n,
            "completes_loop": sum(int(x["completes_loop"]) for x in loops),
            "feeds_within_5pct": sum(int(x["feeds_within_5pct"]) for x in loops),
            "loops_and_feeds": sum(int(x["loops_and_feeds"]) for x in loops),
            "waypoints_hit": sum(x["waypoints_hit"] for x in loops),
            "total_waypoints": 8 * n},
        "aggregates": {
            "median_w1_match": match("w1"), "median_w2_match": match("w2"),
            "median_w3_match": match("w3"), "median_return_match": match("end"),
            "median_min_sched_corr": _median([x["min_sched_corr"] for x in loops]),
            "median_final_pos_error_cells": _median([x["final_pos_error_cells"] for x in loops]),
            "median_food_ratio_vs_home": _median([x["food_ratio_vs_home"] for x in loops]),
            "median_peak_food_ratio": _median([x["peak_food_ratio"] for x in loops]),
            "median_home_vs_food_ratio": _median(
                [w["home_vs_food_ratio"] for w in worlds for _ in R.LOOPS])},
        "worlds": worlds}


def compare(mine, theirs, path="score"):
    """Differences between two JSON trees. Keys, types, ints, bools and strings are exact."""
    if isinstance(mine, dict) and isinstance(theirs, dict):
        out = [f"{path}.{k}: missing in supplied" for k in sorted(set(mine) - set(theirs))]
        out += [f"{path}.{k}: unexpected in supplied" for k in sorted(set(theirs) - set(mine))]
        for k in sorted(set(mine) & set(theirs)):
            out += compare(mine[k], theirs[k], f"{path}.{k}")
        return out
    if isinstance(mine, list) and isinstance(theirs, list):
        if len(mine) != len(theirs):
            return [f"{path}: length {len(mine)} != {len(theirs)}"]
        return [d for i, (a, b) in enumerate(zip(mine, theirs)) for d in compare(a, b, f"{path}[{i}]")]
    numbers = all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in (mine, theirs))
    if numbers and (isinstance(mine, float) or isinstance(theirs, float)):
        tol = POSITION_TOL if path.endswith("pos_error_cells") else FLOAT_TOL
        same = math.isclose(mine, theirs, rel_tol=tol, abs_tol=tol) or (mine != mine and theirs != theirs)
    else:
        same = type(mine) is type(theirs) and mine == theirs
    return [] if same else [f"{path}: {mine!r} != {theirs!r}"]
