"""Scorer for the gradual body map study. NumPy and the standard library only.

    python score.py --runs DIR --out FILE            # write the score
    python score.py --runs DIR --out FILE --check    # recompute and compare bytes
    python score.py --runs DIR --tables              # markdown tables

The rule is fixed in PROTOCOL.md. Controls are reported before the primary.
"""
from __future__ import annotations

import hashlib
import json
import math
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
SCHEMA = "gradual-body-map-score/1"
JUMP_SCORE = "study/moved_body_map/results/score.json"
COPIES = ("home", "north", "east", "south", "west", "twin")
UNIT_OFFSETS = {"home": (0, 0), "north": (-1, 0), "east": (0, 1), "south": (1, 0), "west": (0, -1),
                "twin": (0, 0)}
SLIDE_PERIOD, MAX_SHIFT = 500, 32
OFFSETS = {c: (MAX_SHIFT * y, MAX_SHIFT * x) for c, (y, x) in UNIT_OFFSETS.items()}
PLACES = ("home", "north", "east", "south", "west")
DIRS = ("north", "east", "south", "west")
GROUPS = ("pulse", "density")
TEST_SEEDS = tuple(range(56, 66))
NEED, NEED_GROUP, GROUP_SIZE = 8, 3, 5
LEFT_HOME, RIGHT_WAY, FORMED = 0.20, 0.10, 0.5
MORE = 1.05
C1_MATCH, C1_GAP = 0.40, 0.20
C2_LEFT, C2_MATCH, C2_DRIFT = 0.05, 0.15, 0.20
TIMES = (1000, 5000, 10000, 15500, 20000, 50000)
GATES = ("archive_and_settings", "manifest", "map_digests", "first_meal", "schedule",
         "same_machine", "finite", "no_negative_density", "mass_conserved",
         "decayed_equals_rate_times_arrived", "books_balanced")
PRACTICE_NA = ("manifest", "map_digests", "first_meal")
NA = "not applicable"


def group_of(seed) -> str:
    return "pulse" if 56 <= seed <= 60 else "density" if 61 <= seed <= 65 else "outside"


# ------------------------------- quantities -------------------------------
def average_ranks(x) -> np.ndarray:
    _, inverse, counts = np.unique(np.asarray(x).ravel(), return_inverse=True, return_counts=True)
    return (np.cumsum(counts) - (counts - 1) / 2.0)[inverse.ravel()]


def rank_corr(x, y) -> float:
    """Pearson correlation of the ranks, ties given their average rank."""
    rx, ry = average_ranks(x), average_ranks(y)
    rx, ry = rx - rx.mean(), ry - ry.mean()
    den = math.sqrt(float(np.dot(rx, rx)) * float(np.dot(ry, ry)))
    return float(np.dot(rx, ry)) / den if den > 0 else float("nan")


def left_uneaten(t, food, steps) -> float:
    """Mean food at the recorded times after 0.8 T."""
    late = [float(f) for s, f in zip(t, food) if 5 * int(s) > 4 * int(steps)]
    return math.fsum(late) / len(late)


def first20(first_eaten, first_food) -> float:
    m = min(20, len(first_eaten))
    return math.fsum(float(x) for x in first_eaten[:m]) / float(first_food[0]) / m


def copy_values(z, B0, steps) -> dict:
    """The reported quantities of one copy, from its arrays and the starting body."""
    end = z["A_end"].sum(axis=0)
    t, food = z["t"], z["food"]
    held = {k: z[k] for k in ("held_home", "held_target", "held_current")}
    course = {}
    for s in TIMES:
        if s <= steps:
            course[str(s)] = {**{k: float(v[t == s][0]) for k, v in held.items()},
                              "food": float(food[t == s][0])}
    return {"left": left_uneaten(t, food, steps), "peak_food": float(np.max(food)),
            "food0": float(food[0]),
            "matches": {p: rank_corr(end, np.roll(B0, OFFSETS[p], axis=(0, 1))) for p in PLACES},
            "first20": first20(z["first_eaten"], z["first_food"]), "course": course}


# ------------------------------- rule -------------------------------
def jump_values() -> dict:
    """seed -> copies of the earlier study with the sudden 32 cell jump."""
    got = json.loads((ROOT / JUMP_SCORE).read_text())
    return {int(e["seed"]): e["copies"] for e in got["values"] if int(e["seed"]) in TEST_SEEDS}


def judge(world, jump=None) -> dict:
    seed = int(world["seed"])
    out = {"seed": seed, "group": world["group"], "valid": bool(world["valid"])}
    if not world["valid"]:
        return out
    paired = seed in TEST_SEEDS
    if paired and jump is None:
        jump = jump_values()
    c = world["copies"]
    home, twin = c["home"], c["twin"]
    home_match, home_left = home["matches"]["home"], home["left"]
    directions = {}
    for d in DIRS:
        m = c[d]["matches"]
        q = {"left_home": bool(m[d] - m["home"] >= LEFT_HOME),
             "right_way": bool(m[d] - max(m[o] for o in DIRS if o != d) >= RIGHT_WAY),
             "formed": bool(m[d] >= FORMED * home_match)}
        q["follows"] = bool(q["left_home"] and q["right_way"] and q["formed"])
        q["fed"] = bool(c[d]["left"] <= MORE * home_left)
        q["steers_and_feeds"] = bool(q["follows"] and q["fed"])
        q["food_ratio"] = float(c[d]["left"] / home_left)
        q["peak_over_start"] = float(c[d]["peak_food"] / home["food0"])
        if paired:
            before = jump[seed]
            ratio = before[d]["left"] / before["home"]["left"]
            q["jump_ratio"] = float(ratio)
            q["jump_match"] = float(before[d]["matches"][d])
            q["beats_jump_food"] = bool(q["follows"] and c[d]["left"] / home_left < ratio)
            q["beats_jump_match"] = bool(q["follows"] and m[d] > q["jump_match"])
        else:
            q.update(jump_ratio=None, jump_match=None, beats_jump_food=None, beats_jump_match=None)
        directions[d] = q
    out["c1"] = bool(home_match >= C1_MATCH
                     and (home_match - max(home["matches"][d] for d in DIRS)) >= C1_GAP)
    tm = twin["matches"]
    out["c2"] = bool(abs(twin["left"] - home_left) <= C2_LEFT * home_left
                     and abs(tm["home"] - home_match) <= C2_MATCH
                     and not any(tm[d] - tm["home"] >= C2_DRIFT for d in DIRS))

    def n(key):
        return int(sum(bool(directions[d][key]) for d in DIRS))

    out["n_follows"], out["n_fed"] = n("follows"), n("fed")
    out["n_steers_and_feeds"] = n("steers_and_feeds")
    out["world_follows"] = bool(out["n_follows"] >= 3)
    out["all_four_follow"] = bool(out["n_follows"] == 4)
    out["world_steers_and_feeds"] = bool(out["n_steers_and_feeds"] >= 3)
    out["all_four_steer_and_feed"] = bool(out["n_steers_and_feeds"] == 4)
    for key in ("food", "match"):
        count = n(f"beats_jump_{key}") if paired else None
        out[f"n_beats_jump_{key}"] = count
        out[f"world_beats_jump_{key}"] = bool(count >= 3) if paired else None
    out["directions"] = directions
    return out


def tally(rows, flag) -> dict:
    """Test worlds where flag(row) holds: >= 8 of 10 and >= 3 of 5 in each group. A missing or
    invalid world is an open slot: met is None if it could still change the answer."""
    test = [w for w in rows if w["seed"] in TEST_SEEDS]
    got = {g: 0 for g in GROUPS}
    seen = {g: 0 for g in GROUPS}
    for w in test:
        if w["valid"]:
            seen[w["group"]] += 1
            got[w["group"]] += bool(flag(w))
    out = {"count": sum(got.values()), "valid": sum(seen.values()), "by_group": got, "met": None}
    if not test:
        return out

    def ok(d):
        return sum(d.values()) >= NEED and all(d[g] >= NEED_GROUP for g in GROUPS)

    if ok(got):
        out["met"] = True
    elif not ok({g: got[g] + (GROUP_SIZE - seen[g]) for g in GROUPS}):
        out["met"] = False
    return out


def count8(rows, flag):
    """The controls: >= 8 of 10 test worlds, no group condition. None if not decidable."""
    test = [w for w in rows if w["seed"] in TEST_SEEDS]
    if not test:
        return None
    valid = [w for w in test if w["valid"]]
    good = sum(bool(flag(w)) for w in valid)
    if good >= NEED:
        return True
    return False if good + (len(TEST_SEEDS) - len(valid)) < NEED else None


def verdict_of(t, c1, c2) -> dict:
    if c1 is False:
        verdict = "not testable"
    elif c2 is False:
        verdict = "unresolved, copies diverge too much"
    elif c1 is None or c2 is None or t["met"] is None:
        verdict = "undetermined"
    else:
        verdict = "pass" if t["met"] else "fail"
    return {"verdict": verdict, **t}


def reading_of(follows, primary, totals):
    if follows == "pass" and primary == "pass":
        return "steers and stays fed"
    if follows == "pass" and primary == "fail":
        return "steers at a feeding cost"
    if follows == "fail" and primary in ("pass", "fail"):
        return ("stays near home" if 2 * totals["home_preferred"] > totals["of"]
                else "loses lock during slide")
    return None


def evaluate(worlds, jump=None) -> dict:
    """worlds: [{seed, group, valid, copies: {name: {left, peak_food, food0, matches, first20,
    course}}}]. jump: the earlier study's values, read from the repository when not given."""
    worlds = sorted(worlds, key=lambda w: int(w["seed"]))
    if jump is None and any(w["valid"] and w["seed"] in TEST_SEEDS for w in worlds):
        jump = jump_values()
    rows = [judge(w, jump) for w in worlds]
    test = [(w, r) for w, r in zip(worlds, rows) if r["valid"] and r["seed"] in TEST_SEEDS]
    present = {r["seed"] for r in rows if r["seed"] in TEST_SEEDS}
    c1 = count8(rows, lambda w: w["c1"])
    c2 = count8(rows, lambda w: w["c2"])

    def verdict(key):
        return verdict_of(tally(rows, lambda w: w[key]), c1, c2)

    primary = verdict("world_steers_and_feeds")
    follows = verdict("world_follows")
    totals = {k: int(sum(bool(r["directions"][d][k]) for _, r in test for d in DIRS))
              for k in ("follows", "steers_and_feeds", "beats_jump_food", "beats_jump_match")}
    totals["home_preferred"] = int(sum(
        bool(w["copies"][d]["matches"]["home"] > w["copies"][d]["matches"][d])
        for w, _ in test for d in DIRS))
    totals["of"] = len(DIRS) * len(test)

    def count(control):
        return int(sum(r[control] for _, r in test))

    return {
        "schema": SCHEMA,
        "unscored": sorted(set(TEST_SEEDS) - present) if present else [],
        "controls": {"c1_home_anchor": {"met": c1, "count": count("c1")},
                     "c2_noise": {"met": c2, "count": count("c2")}},
        "primary": primary,
        "follows": follows,
        "beats_jump_food": verdict("world_beats_jump_food"),
        "beats_jump_match": verdict("world_beats_jump_match"),
        "all_four_follow": tally(rows, lambda w: w["all_four_follow"]),
        "all_four_steer_and_feed": tally(rows, lambda w: w["all_four_steer_and_feed"]),
        "by_direction": {d: {k: tally(rows, lambda w, d=d, k=k: w["directions"][d][k])
                             for k in ("follows", "steers_and_feeds", "beats_jump_food")}
                         for d in DIRS},
        "direction_totals": totals,
        "reading": reading_of(follows["verdict"], primary["verdict"], totals),
        "worlds": rows,
        "values": [{"seed": int(w["seed"]), "copies": w["copies"] if w["valid"] else None}
                   for w in worlds],
    }


# ------------------------------- records -------------------------------
def start_body(meta) -> np.ndarray:
    """Total density of the starting state, checked against the digest in meta."""
    seed = meta["seed"]
    if meta["practice"]:
        path = Path(meta["start_file"])
    else:
        ident = json.loads((ROOT / "study/reached_flow/verification/archive-identities.json").read_text())
        want, = [r for r in ident if r["seed"] == seed and r["side"] == "Y"]
        base, arm = ((ROOT / "study/reached_flow/inputs/pulse/results/modal-56-60", "always")
                     if group_of(seed) == "pulse" else (ROOT / "density/results/modal-61-65", "normal_on"))
        path = base / "records" / str(seed) / f"{arm}.npz"
        if hashlib.sha256(path.read_bytes()).hexdigest() != want["file_sha256"]:
            raise ValueError(f"starting archive of seed {seed} does not match")
    with np.load(path, allow_pickle=False) as z:
        A, G, F = (np.asarray(z[k], dtype="<f8") for k in ("A", "G", "F"))
    d = hashlib.sha256()
    for a in (A, G, F):
        d.update(a.tobytes(order="C"))
    if d.hexdigest() != meta["start_state_sha256"]:
        raise ValueError(f"starting state of seed {seed} does not match meta.json")
    return A.sum(axis=0)


def gates_pass(meta) -> bool:
    gates, practice = meta["gates"], meta["practice"]
    if practice and meta["seed"] in TEST_SEEDS:
        return False
    return all(name in gates for name in GATES) and all(
        v is True or (practice and name in PRACTICE_NA and v == NA) for name, v in gates.items())


def is_complete(folder: Path, meta: dict) -> bool:
    return bool(meta["complete"]) and all((folder / f"{c}.npz").exists() for c in COPIES)


def load_world(folder: Path, meta: dict) -> dict:
    """A world whose six copies are all there. Arrays of an invalid world are not read."""
    seed = meta["seed"]
    out = {"seed": seed, "group": group_of(seed), "valid": gates_pass(meta), "copies": None}
    if out["valid"]:
        B0 = start_body(meta)
        out["copies"] = {}
        for copy in COPIES:
            with np.load(folder / f"{copy}.npz", allow_pickle=False) as z:
                out["copies"][copy] = copy_values(z, B0, meta["steps"])
    return out


def score_dir(runs: Path) -> dict:
    worlds = []
    for folder in sorted(p for p in runs.iterdir() if (p / "meta.json").exists()):
        meta = json.loads((folder / "meta.json").read_text())
        if str(meta["seed"]) != folder.name:
            raise ValueError(f"folder {folder.name} holds seed {meta['seed']}")
        if is_complete(folder, meta):
            worlds.append(load_world(folder, meta))
    return evaluate(worlds)


def finite_only(x):
    """A non-finite number is written as null."""
    if isinstance(x, dict):
        return {k: finite_only(v) for k, v in x.items()}
    if isinstance(x, list):
        return [finite_only(v) for v in x]
    return None if isinstance(x, float) and not math.isfinite(x) else x


def text_of(result) -> str:
    return json.dumps(finite_only(result), indent=1, sort_keys=True, allow_nan=False) + "\n"


# ------------------------------- tables -------------------------------
def tables(r) -> str:
    out = []

    def table(title, head, rows):
        out.extend([f"## {title}", "", "| " + " | ".join(head) + " |",
                    "|" + " --- |" * len(head)])
        out.extend("| " + " | ".join(str(x) for x in row) + " |" for row in rows)
        out.append("")

    c = r["controls"]
    table("Controls", ["control", "worlds", "met"],
          [["C1 home anchor", c["c1_home_anchor"]["count"], c["c1_home_anchor"]["met"]],
           ["C2 noise", c["c2_noise"]["count"], c["c2_noise"]["met"]]])
    table("Verdicts", ["question", "verdict", "worlds", "valid", "by group"],
          [[n, r[k]["verdict"], r[k]["count"], r[k]["valid"], r[k]["by_group"]] for n, k in (
              ("steers and feeds (primary)", "primary"), ("follows", "follows"),
              ("beats jump on food", "beats_jump_food"),
              ("beats jump on match", "beats_jump_match"))])
    out.extend([f"Reading: {r['reading']}. Unscored seeds: {r['unscored']}.", ""])
    counts = [("all four follow", r["all_four_follow"]),
              ("all four steer and feed", r["all_four_steer_and_feed"])]
    counts += [(f"{d}: {k}", r["by_direction"][d][k]) for d in DIRS for k in r["by_direction"][d]]
    table("Counts", ["condition", "worlds", "valid", "met"],
          [[n, q["count"], q["valid"], q["met"]] for n, q in counts])
    table("Direction totals", list(r["direction_totals"]), [list(r["direction_totals"].values())])
    valid = [v for v in r["values"] if v["copies"] is not None]
    table("Per world and copy",
          ["seed", "copy", "left uneaten", "peak food"] + [f"match {p}" for p in PLACES],
          [[v["seed"], n, f"{v['copies'][n]['left']:.6g}", f"{v['copies'][n]['peak_food']:.6g}"]
           + [f"{v['copies'][n]['matches'][p]:.4f}" for p in PLACES] for v in valid for n in COPIES])
    table("Against the sudden jump",
          ["seed", "direction", "food ratio", "jump ratio", "jump match", "peak over start"],
          [[w["seed"], d] + [w["directions"][d][k] for k in
                             ("food_ratio", "jump_ratio", "jump_match", "peak_over_start")]
           for w in r["worlds"] if w["valid"] for d in DIRS])
    times = sorted({int(t) for v in valid for t in v["copies"]["home"]["course"]})
    keys = ("held_home", "held_target", "held_current", "food")
    table("Time course (median over worlds)",
          ["step", "copy", "held home", "held target", "held current", "food"],
          [[t, n] + [f"{np.median([v['copies'][n]['course'][str(t)][k] for v in valid]):.6g}"
                     for k in keys] for t in times for n in COPIES])
    return "\n".join(out)


def main(argv) -> int:
    args = dict(zip(argv, argv[1:] + [None]))
    if "--runs" not in argv:
        raise SystemExit(__doc__)
    result = score_dir(Path(args["--runs"]))
    if "--tables" in argv:
        print(tables(result))
        return 0
    out = Path(args["--out"])
    if "--check" in argv:
        same = out.read_bytes() == text_of(result).encode()
        print("score matches" if same else "score DIFFERS")
        return 0 if same else 2
    with open(out, "x") as f:
        f.write(text_of(result))
    print("wrote", out.name)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
