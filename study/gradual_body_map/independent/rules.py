"""The fixed decision rules and the gradual-body-map-score/1 schema."""
import math

import numpy as np

import replay as R

GROUPS = ("pulse", "density")
TIMES = (1000, 5000, 10000, 15500, 20000, 50000)
HELD = ("held_home", "held_target", "held_current")


def copy_record(t, food, first_eaten, first_food, A_end, B0, held):
    """The per-copy value entry, from the stored series and end state."""
    steps = int(t[-1])
    late = [float(f) for s, f in zip(t, food) if 5 * int(s) > 4 * steps]
    m = min(20, len(first_eaten))
    total = A_end.sum(axis=0)
    course = {}
    for s in TIMES:
        if s <= steps:
            i = int(np.flatnonzero(t == s)[0])
            course[str(s)] = {**{k: float(held[k][i]) for k in HELD}, "food": float(food[i])}
    return {"left": math.fsum(late) / len(late), "peak_food": float(np.max(food)),
            "food0": float(food[0]),
            "matches": {p: R.rank_corr(total, np.roll(B0, R.OFFSETS[p], axis=(0, 1))) for p in R.PLACES},
            "first20": math.fsum(float(x) for x in first_eaten[:m]) / float(first_food[0]) / m,
            "course": course}


def judge(world, jumps):
    seed, group = int(world["seed"]), world["group"]
    if not world["valid"]:
        return {"seed": seed, "group": group, "valid": False}
    copies, test = world["copies"], seed in R.TEST_SEEDS
    home, twin = copies["home"], copies["twin"]
    home_match, home_left = home["matches"]["home"], home["left"]
    directions = {}
    for d in R.DIRS:
        m = copies[d]["matches"]
        left_home = bool(m[d] - m["home"] >= 0.20)
        right_way = bool(m[d] - max(m[o] for o in R.DIRS if o != d) >= 0.10)
        formed = bool(m[d] >= 0.5 * home_match)
        follows = bool(left_home and right_way and formed)
        fed = bool(copies[d]["left"] <= 1.05 * home_left)
        row = {"left_home": left_home, "right_way": right_way, "formed": formed, "follows": follows,
               "fed": fed, "steers_and_feeds": bool(follows and fed),
               "food_ratio": float(copies[d]["left"] / home_left),
               "peak_over_start": float(copies[d]["peak_food"] / home["food0"]),
               "jump_ratio": None, "jump_match": None, "beats_jump_food": None, "beats_jump_match": None}
        if test:
            jump = jumps[seed]
            row["jump_ratio"] = float(jump[d]["left"] / jump["home"]["left"])
            row["jump_match"] = float(jump[d]["matches"][d])
            row["beats_jump_food"] = bool(follows and copies[d]["left"] / home_left < row["jump_ratio"])
            row["beats_jump_match"] = bool(follows and m[d] > row["jump_match"])
        directions[d] = row
    count = lambda key: sum(bool(directions[d][key]) for d in R.DIRS)
    n_follows, n_both = count("follows"), count("steers_and_feeds")
    n_food = count("beats_jump_food") if test else None
    n_match = count("beats_jump_match") if test else None
    return {
        "seed": seed, "group": group, "valid": True,
        "c1": bool(home_match >= 0.40
                   and home_match - max(home["matches"][d] for d in R.DIRS) >= 0.20),
        "c2": bool(abs(twin["left"] - home_left) <= 0.05 * home_left
                   and abs(twin["matches"]["home"] - home_match) <= 0.15
                   and not any(twin["matches"][d] - twin["matches"]["home"] >= 0.20 for d in R.DIRS)),
        "n_follows": n_follows, "n_fed": count("fed"), "n_steers_and_feeds": n_both,
        "world_follows": bool(n_follows >= 3), "all_four_follow": bool(n_follows == 4),
        "world_steers_and_feeds": bool(n_both >= 3), "all_four_steer_and_feed": bool(n_both == 4),
        "n_beats_jump_food": n_food, "n_beats_jump_match": n_match,
        "world_beats_jump_food": bool(n_food >= 3) if test else None,
        "world_beats_jump_match": bool(n_match >= 3) if test else None,
        "directions": directions}


def tally(rows, flag):
    test = [w for w in rows if w["seed"] in R.TEST_SEEDS]
    got, seen = {g: 0 for g in GROUPS}, {g: 0 for g in GROUPS}
    for w in test:
        if w["valid"]:
            seen[w["group"]] += 1
            got[w["group"]] += bool(flag(w))

    def ok(d):
        return sum(d.values()) >= 8 and d["pulse"] >= 3 and d["density"] >= 3

    if not test:
        met = None
    elif ok(got):
        met = True
    else:
        met = None if ok({g: got[g] + (5 - seen[g]) for g in GROUPS}) else False
    return {"count": sum(got.values()), "valid": sum(seen.values()), "by_group": got, "met": met}


def count8(rows, flag):
    test = [w for w in rows if w["seed"] in R.TEST_SEEDS]
    valid = [w for w in test if w["valid"]]
    good = sum(bool(flag(w)) for w in valid)
    met = None if not test else True if good >= 8 else False if good + (10 - len(valid)) < 8 else None
    return {"met": met, "count": good}


def verdict_of(t, c1, c2):
    if c1 is False:
        verdict = "not testable"
    elif c2 is False:
        verdict = "unresolved, copies diverge too much"
    elif c1 is None or c2 is None or t["met"] is None:
        verdict = "undetermined"
    else:
        verdict = "pass" if t["met"] else "fail"
    return {"verdict": verdict, **t}


def evaluate(worlds, moved_score):
    """worlds: {seed, group, valid, copies} for every complete world."""
    worlds = sorted(worlds, key=lambda w: w["seed"])
    jumps = {int(e["seed"]): e["copies"] for e in moved_score["values"]}
    rows = [judge(w, jumps) for w in worlds]
    present = {w["seed"] for w in rows if w["seed"] in R.TEST_SEEDS}
    c1, c2 = count8(rows, lambda w: w["c1"]), count8(rows, lambda w: w["c2"])
    verdict = lambda key: verdict_of(tally(rows, lambda w: w[key]), c1["met"], c2["met"])
    primary, follows = verdict("world_steers_and_feeds"), verdict("world_follows")
    valid = [(r, w["copies"]) for r, w in zip(rows, worlds) if r["valid"] and r["seed"] in R.TEST_SEEDS]
    totals = {k: sum(bool(r["directions"][d][k]) for r, _ in valid for d in R.DIRS)
              for k in ("follows", "steers_and_feeds", "beats_jump_food", "beats_jump_match")}
    totals["home_preferred"] = sum(c[d]["matches"]["home"] > c[d]["matches"][d]
                                   for _, c in valid for d in R.DIRS)
    totals["of"] = 4 * len(valid)
    fv, pv = follows["verdict"], primary["verdict"]
    reading = None
    if fv == "pass" and pv == "pass":
        reading = "steers and stays fed"
    elif fv == "pass" and pv == "fail":
        reading = "steers at a feeding cost"
    elif fv == "fail" and pv in ("pass", "fail"):
        reading = ("stays near home" if 2 * totals["home_preferred"] > totals["of"]
                   else "loses lock during slide")
    return {
        "schema": "gradual-body-map-score/1",
        "unscored": sorted(set(R.TEST_SEEDS) - present) if present else [],
        "controls": {"c1_home_anchor": c1, "c2_noise": c2},
        "primary": primary, "follows": follows,
        "beats_jump_food": verdict("world_beats_jump_food"),
        "beats_jump_match": verdict("world_beats_jump_match"),
        "all_four_follow": tally(rows, lambda w: w["all_four_follow"]),
        "all_four_steer_and_feed": tally(rows, lambda w: w["all_four_steer_and_feed"]),
        "by_direction": {d: {k: tally(rows, lambda w: w["directions"][d][k])
                             for k in ("follows", "steers_and_feeds", "beats_jump_food")}
                         for d in R.DIRS},
        "direction_totals": totals, "reading": reading, "worlds": rows,
        "values": [{"seed": int(w["seed"]), "copies": w["copies"] if w["valid"] else None}
                   for w in worlds]}


def compare(mine, theirs, tol=1e-12):
    """Exact on structure, types, strings, integers and booleans; floats within tol (relative above 1)."""
    bad, largest = [], [0.0]

    def walk(a, b, path):
        if type(a) is dict and type(b) is dict:
            for k in sorted(set(a) | set(b)):
                if k in a and k in b:
                    walk(a[k], b[k], f"{path}.{k}")
                else:
                    bad.append(f"{path}.{k}: present on one side only")
        elif type(a) is list and type(b) is list and len(a) == len(b):
            for i, (x, y) in enumerate(zip(a, b)):
                walk(x, y, f"{path}[{i}]")
        elif isinstance(a, float) and isinstance(b, float):
            d = abs(a - b) / max(1.0, abs(a))
            largest[0] = max(largest[0], d)
            if not d <= tol:
                bad.append(f"{path}: {a!r} != {b!r}")
        elif type(a) is not type(b) or a != b:
            bad.append(f"{path}: {a!r:.80} != {b!r:.80}")

    walk(mine, theirs, "score")
    return {"match": not bad, "differences": len(bad), "first": bad[:20],
            "max_float_difference": largest[0], "tolerance": tol}
