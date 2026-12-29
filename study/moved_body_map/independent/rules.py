"""The fixed decision rule, controls and reported counts, as plain functions on per-world numbers.

A world is {"seed", "group", "valid", "copies": {copy: {"left", "matches", "first20",
"course"}}}. An invalid world is neither a hit nor a miss: a study count is decided only if it
comes out the same whichever way the invalid or missing worlds would have gone.
"""
from __future__ import annotations

import math

import numpy as np

COPIES = ("home", "north", "east", "south", "west", "twin")
PLACES = ("home", "north", "east", "south", "west")
DIRS = ("north", "east", "south", "west")
OFFSETS = {"home": (0, 0), "north": (-32, 0), "east": (0, 32), "south": (32, 0), "west": (0, -32),
           "twin": (0, 0)}
GROUPS = ("pulse", "density")
TEST_SEEDS = tuple(range(56, 66))
NEED, NEED_GROUP, GROUP_SIZE, CONTROL_NEED = 8, 3, 5, 8
LEFT_HOME, RIGHT_WAY, FORMED, FED = 0.20, 0.10, 0.5, 1.05
C1_MATCH, C1_GAP = 0.40, 0.20
C2_FOOD, C2_MATCH, C2_GAIN = 0.05, 0.15, 0.20
MEAL = 1e-6
TIMES = (1000, 5000, 10000, 20000, 50000)
SCHEMA = "moved-body-map-score/1"


def group_of(seed) -> str:
    return "pulse" if 56 <= seed <= 60 else "density" if 61 <= seed <= 65 else "outside"


# ------------------------------- quantities -------------------------------
def average_ranks(x) -> np.ndarray:
    _, inverse, counts = np.unique(np.ravel(x), return_inverse=True, return_counts=True)
    return (np.cumsum(counts) - (counts - 1) / 2.0)[inverse.ravel()]


def rank_corr(x, y) -> float:
    """Pearson correlation of the ranks, ties given their average rank."""
    a, b = average_ranks(x), average_ranks(y)
    a, b = a - a.mean(), b - b.mean()
    den = math.sqrt(float(a @ a) * float(b @ b))
    return float(a @ b) / den if den > 0 else float("nan")


def left(t, food, steps) -> float:
    """Mean food at the recorded steps after 0.8 T. Lower means better fed."""
    tail = [float(f) for s, f in zip(t, food) if 5 * int(s) > 4 * int(steps)]
    return math.fsum(tail) / len(tail)


def first20(first_eaten, first_food) -> float:
    m = min(20, len(first_eaten))
    return math.fsum(float(x) for x in first_eaten[:m]) / float(first_food[0]) / m


def matches(body_end, start_body) -> dict:
    return {p: rank_corr(body_end, np.roll(start_body, OFFSETS[p], axis=(0, 1))) for p in PLACES}


def copy_values(data, start_body, steps) -> dict:
    """left, matches, first20 and course of one copy, from the arrays of its run file."""
    t = [int(s) for s in data["t"]]
    return {"left": left(t, data["food"], steps),
            "matches": matches(data["A_end"].sum(axis=0), start_body),
            "first20": first20(data["first_eaten"], data["first_food"]),
            "course": {str(s): {k: float(data[k][t.index(s)])
                                for k in ("held_home", "held_target", "food")}
                       for s in TIMES if s <= steps}}


# ------------------------------- per world -------------------------------
def direction_flags(copies, d) -> dict:
    home, mine = copies["home"], copies[d]
    m = mine["matches"]
    other_max = max(m[o] for o in DIRS if o != d)
    left_home = bool(m[d] - m["home"] >= LEFT_HOME)
    right_way = bool(m[d] - other_max >= RIGHT_WAY)
    formed = bool(m[d] >= FORMED * home["matches"]["home"])
    follows = left_home and right_way and formed
    fed = bool(mine["left"] <= FED * home["left"])
    return {"left_home": left_home, "right_way": right_way, "formed": formed, "follows": follows,
            "fed": fed, "steers_and_feeds": follows and fed,
            "first20_home_minus_dir_1e6": (home["first20"] - mine["first20"]) / MEAL}


def c1_holds(copies) -> bool:
    m = copies["home"]["matches"]
    return bool(m["home"] >= C1_MATCH and m["home"] - max(m[d] for d in DIRS) >= C1_GAP)


def c2_holds(copies) -> bool:
    home, twin = copies["home"], copies["twin"]
    fed = abs(twin["left"] - home["left"]) <= C2_FOOD * home["left"]
    held = abs(twin["matches"]["home"] - home["matches"]["home"]) <= C2_MATCH
    moved = any(twin["matches"][d] - twin["matches"]["home"] >= C2_GAIN for d in DIRS)
    return bool(fed and held and not moved)


def judge(world) -> dict:
    """The entry of one world in the score."""
    out = {"seed": world["seed"], "group": world["group"], "valid": bool(world["valid"])}
    if not world["valid"]:
        return out
    copies = world["copies"]
    dirs = {d: direction_flags(copies, d) for d in DIRS}
    out["directions"] = dirs
    n_follows = sum(f["follows"] for f in dirs.values())
    n_both = sum(f["steers_and_feeds"] for f in dirs.values())
    out.update(n_follows=n_follows, n_fed=sum(f["fed"] for f in dirs.values()),
               n_steers_and_feeds=n_both, world_follows=n_follows >= 3,
               all_four_follow=n_follows == 4, world_steers_and_feeds=n_both >= 3,
               first20_home_beats_all_shifts=all(
                   copies["home"]["first20"] - copies[d]["first20"] > MEAL for d in DIRS),
               c1=c1_holds(copies), c2=c2_holds(copies))
    return out


# ------------------------------- study -------------------------------
def tally(rows, flag) -> dict:
    test = [w for w in rows if w["group"] in GROUPS]
    got = {g: 0 for g in GROUPS}
    seen = {g: 0 for g in GROUPS}
    for w in test:
        if w["valid"]:
            seen[w["group"]] += 1
            got[w["group"]] += bool(flag(w))
    out = {"count": sum(got.values()), "valid": sum(seen.values()), "by_group": got, "met": None}
    if not test:
        return out

    def enough(extra):
        return (sum(got.values()) + sum(extra.values()) >= NEED
                and all(got[g] + extra[g] >= NEED_GROUP for g in GROUPS))

    if enough({g: 0 for g in GROUPS}):
        out["met"] = True
    elif not enough({g: GROUP_SIZE - seen[g] for g in GROUPS}):
        out["met"] = False
    return out


def count8(rows, flag):
    test = [w for w in rows if w["group"] in GROUPS]
    if not test:
        return None
    good = sum(bool(flag(w)) for w in test if w["valid"])
    if good >= CONTROL_NEED:
        return True
    unknown = len(TEST_SEEDS) - sum(bool(w["valid"]) for w in test)
    return False if good + unknown < CONTROL_NEED else None


def verdict_of(tally_obj, c1_met, c2_met) -> str:
    if c1_met is False:
        return "not testable"
    if c2_met is False:
        return "unresolved, copies diverge too much"
    if c1_met is None or c2_met is None or tally_obj["met"] is None:
        return "undetermined"
    return "pass" if tally_obj["met"] else "fail"


def reading(primary, both, totals):
    if primary == "pass" and both == "pass":
        return "steers and stays fed"
    if primary == "pass" and both == "fail":
        return "steers at a feeding cost"
    if primary == "fail" and both in ("pass", "fail"):
        if 2 * totals["home_preferred"] > totals["of"]:
            return "stays near home"
        return "breaks anchor without relocating"
    return None


def evaluate(worlds, outside=None) -> dict:
    """The complete score of a list of worlds. outside says whether this is a practice run, which
    lists no unscored test seeds; by default it is read from the groups."""
    seeds = [w["seed"] for w in worlds]
    if len(set(seeds)) != len(seeds):
        raise ValueError("a world is listed twice")
    worlds = sorted(worlds, key=lambda w: w["seed"])
    rows = [judge(w) for w in worlds]
    c1 = count8(rows, lambda w: w["c1"])
    c2 = count8(rows, lambda w: w["c2"])
    with_verdict = {}
    for name, key in (("primary", "world_follows"), ("steers_and_feeds", "world_steers_and_feeds")):
        t = tally(rows, lambda w: w[key])
        with_verdict[name] = {"verdict": verdict_of(t, c1, c2), **t}
    scored = [(w, r) for w, r in zip(worlds, rows) if r["valid"] and r["group"] in GROUPS]
    held = {k: sum(bool(r[k]) for r in rows if r["valid"] and r["group"] in GROUPS) for k in ("c1", "c2")}
    totals = {"follows": sum(r["n_follows"] for _, r in scored),
              "steers_and_feeds": sum(r["n_steers_and_feeds"] for _, r in scored),
              "home_preferred": sum(w["copies"][d]["matches"]["home"] > w["copies"][d]["matches"][d]
                                    for w, _ in scored for d in DIRS),
              "of": 4 * len(scored)}
    totals = {k: int(v) for k, v in totals.items()}
    if outside is None:
        outside = bool(worlds) and all(w["group"] == "outside" for w in worlds)
    return {
        "schema": SCHEMA,
        "unscored": [] if outside else sorted(set(TEST_SEEDS) - set(seeds)),
        "controls": {
            "c1_home_anchor": {"met": c1, "count": held["c1"]},
            "c2_noise": {"met": c2, "count": held["c2"]}},
        **with_verdict,
        "all_four_follow": tally(rows, lambda w: w["all_four_follow"]),
        "by_direction": {d: {k: tally(rows, lambda w, d=d, k=k: w["directions"][d][k])
                             for k in ("follows", "steers_and_feeds")} for d in DIRS},
        "direction_totals": totals,
        "first20": {"home_beats_all_shifts": tally(rows, lambda w: w["first20_home_beats_all_shifts"])},
        "reading": reading(with_verdict["primary"]["verdict"],
                           with_verdict["steers_and_feeds"]["verdict"], totals),
        "worlds": rows,
        "values": [{"seed": w["seed"], "copies": w["copies"] if w["valid"] else None} for w in worlds],
    }
