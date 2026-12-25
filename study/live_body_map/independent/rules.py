"""The decision rule, controls and reported comparisons, as plain functions on per-world numbers.

A world is {"seed", "group", "valid", "copies": {copy: {"left", "held_end", "s20",
"course": {step: {"held", "food"}}}}}. A world that failed a validity check is neither a hit
nor a miss: a study-level count is decided only if it comes out the same whichever way the
invalid worlds would have gone.
"""
from __future__ import annotations

import math
import statistics

COPIES = ("food", "live", "frozen", "flat", "blind", "twin")
GROUPS = {"reversal": range(51, 56), "pulse": range(56, 61), "density": range(61, 66)}
JUDGED = ("live", "frozen", "flat")
COURSE = (1000, 5000, 10000, 20000, 50000)
NEED, NEED_GROUP, N_WORLDS = 12, 3, 15
FAIR, BETTER, PINNING, TINY = 1.05, 1.05, 0.2, 1e-6


def left(t, food, steps) -> float:
    """Mean food at the recorded steps t > 0.8 T."""
    tail = [float(f) for s, f in zip(t, food) if 5 * int(s) > 4 * int(steps)]
    return math.fsum(tail) / len(tail)


def meal20(first_eaten, first_food) -> float:
    return math.fsum(float(x) for x in first_eaten[:20]) / float(first_food[0]) / 20


def judge(world) -> dict:
    """fed, stays and stands_in of every judged copy in one world."""
    c = world["copies"]
    middle = (c["food"]["held_end"] + c["blind"]["held_end"]) / 2
    out = {}
    for name in JUDGED:
        fed = c[name]["left"] <= FAIR * c["food"]["left"]
        stays = c[name]["held_end"] >= middle
        out[name] = {"fed": fed, "stays": stays, "stands_in": fed and stays}
    return out


def controls_world(world) -> dict:
    c = world["copies"]
    food, blind, twin = c["food"], c["blind"], c["twin"]
    gap = food["held_end"] - blind["held_end"]
    fed_alike = abs(twin["left"] - food["left"]) <= 0.05 * food["left"]
    held_alike = abs(twin["held_end"] - food["held_end"]) <= 0.5 * gap
    return {"C1_pinning_visible": gap >= PINNING, "C2_noise_small": fed_alike and held_alike,
            "C2_food_alike": fed_alike, "C2_held_alike": held_alike, "pinning_gap": gap}


def world_flags(world) -> dict:
    """Every per-world yes/no reported by the contract."""
    c = world["copies"]
    j = judge(world)
    ctl = controls_world(world)
    live, frozen = c["live"], c["frozen"]
    d = {k: world["copies"]["live"]["s20"] - c[k]["s20"] for k in ("food", "frozen", "blind")}
    return {
        "C1": ctl["C1_pinning_visible"], "C2": ctl["C2_noise_small"],
        **{f"{n}_{k}": v for n, r in j.items() for k, v in r.items()},
        "live_better_than_frozen": frozen["left"] >= BETTER * live["left"],
        "frozen_better_than_live": live["left"] >= BETTER * frozen["left"],
        "only_live_stays": j["live"]["stays"] and not j["frozen"]["stays"],
        "only_frozen_stays": j["frozen"]["stays"] and not j["live"]["stays"],
        "only_one_stays": j["live"]["stays"] != j["frozen"]["stays"],
        "blind_worse_than_live": c["blind"]["left"] >= BETTER * live["left"],
        "first20_live_food": d["food"] >= -TINY,
        "first20_live_frozen": d["frozen"] > TINY,
        "first20_live_blind": d["blind"] > TINY,
    }


def first20(world) -> dict:
    """Differences of the first 20 meals in units of 1e-6."""
    c = world["copies"]
    return {f"live_minus_{k}": (c["live"]["s20"] - c[k]["s20"]) / 1e-6
            for k in ("food", "frozen", "blind")}


def count(flags, seeds_by_group, key) -> dict:
    """flags: {seed: flags dict, or None for an invalid world}."""
    total = sum(1 for f in flags.values() if f and f[key])
    unknown = sum(1 for f in flags.values() if f is None)
    groups = {g: {"count": sum(1 for s in seeds if flags.get(s) and flags[s][key]),
                  "invalid": sum(1 for s in seeds if s in flags and flags[s] is None),
                  "worlds": sum(1 for s in seeds if s in flags)}
              for g, seeds in seeds_by_group.items()}
    complete = len(flags) == N_WORLDS and all(g["worlds"] == 5 for g in groups.values())
    meets = None
    if complete:
        low = total >= NEED and all(g["count"] >= NEED_GROUP for g in groups.values())
        high = total + unknown >= NEED and all(
            g["count"] + g["invalid"] >= NEED_GROUP for g in groups.values())
        meets = True if low else (False if not high else None)
    return {"count": total, "invalid_worlds": unknown, "of": len(flags), "groups": groups,
            "meets": meets, "complete_set": complete}


def overall(flags, key) -> object:
    """>= 12 of 15 with no group requirement (controls C1 and C2)."""
    if len(flags) != N_WORLDS:
        return None
    n = sum(1 for f in flags.values() if f and f[key])
    unknown = sum(1 for f in flags.values() if f is None)
    return True if n >= NEED else (False if n + unknown < NEED else None)


def reading(live, frozen) -> str:
    if live is None or frozen is None:
        return "not decided"
    if live and frozen:
        return "a body map does the job and it need not be refreshed"
    if frozen:
        return "the creature needs an outside record that stays put, which the food provides"
    if live:
        return "it needs a current map"
    return "real food carries something a body-shaped map does not"


def summarize(worlds) -> dict:
    """worlds: list of world records. Study verdicts exist only for the 15 test worlds."""
    ids = [w["seed"] for w in worlds]
    if len(set(ids)) != len(ids):
        raise ValueError("a world is listed twice")
    worlds = sorted(worlds, key=lambda w: w["seed"])
    test = all(51 <= w["seed"] <= 65 for w in worlds)
    groups = GROUPS if test else {g: [w["seed"] for w in worlds if w["group"] == g]
                                  for g in sorted({w["group"] for w in worlds})}
    flags = {w["seed"]: (world_flags(w) if w["valid"] and w.get("copies") else None) for w in worlds}
    keys = next((list(f) for f in flags.values() if f), [])
    counts = {k: count(flags, groups, k) for k in keys}
    if not test:
        for c in counts.values():
            c["meets"], c["complete_set"] = None, False
    complete = test and len(flags) == N_WORLDS
    c1 = overall(flags, "C1") if complete and keys else None
    c2 = overall(flags, "C2") if complete and keys else None

    def verdict(name):
        if not complete:
            return "not applicable"
        if not keys:
            return "undetermined, invalid worlds"
        if c1 is False:
            return "not testable"
        if c2 is False:
            return "unresolved, copies diverge too much"
        meets = counts[f"{name}_stands_in"]["meets"]
        if c1 is None or c2 is None or meets is None:
            return "undetermined, invalid worlds"
        return "stands in" if meets else "does not stand in"

    verdicts = {n: verdict(n) for n in JUDGED}
    decided = {n: {"stands in": True, "does not stand in": False}.get(v) for n, v in verdicts.items()}
    c3 = None if decided["live"] is None else bool(decided["flat"] and decided["live"])
    course = {}
    for step in COURSE:
        for copy in COPIES:
            vals = [w["copies"][copy]["course"][str(step)] for w in worlds
                    if w["valid"] and w.get("copies") and str(step) in w["copies"][copy]["course"]]
            if vals:
                course.setdefault(str(step), {})[copy] = {
                    "worlds": len(vals),
                    "median_held": statistics.median(v["held"] for v in vals),
                    "median_food": statistics.median(v["food"] for v in vals)}
    return {
        "controls": {"C1": c1, "C2": c2, "C3_any_steady_signal_does_it": c3},
        "primary": verdicts["live"],
        "verdicts": verdicts,
        "wording": ("any steady signal of that strength does it" if c3 else None),
        "reading": reading(decided["live"], decided["frozen"]),
        "counts": counts,
        "time_course": course,
    }
