"""Scorer for the moved body map study. NumPy and the standard library only.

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
SCHEMA = "moved-body-map-score/1"
OFFSETS = {"home": (0, 0), "north": (-32, 0), "east": (0, 32), "south": (32, 0), "west": (0, -32),
           "twin": (0, 0)}
COPIES = ("home", "north", "east", "south", "west", "twin")
PLACES = ("home", "north", "east", "south", "west")
DIRS = ("north", "east", "south", "west")
GROUPS = ("pulse", "density")
TEST_SEEDS = tuple(range(56, 66))
NEED, NEED_GROUP, GROUP_SIZE = 8, 3, 5
LEFT_HOME, RIGHT_WAY, FORMED = 0.20, 0.10, 0.5
MORE = 1.05
C1_MATCH, C1_GAP = 0.40, 0.20
C2_LEFT, C2_MATCH, C2_DRIFT = 0.05, 0.15, 0.20
MEAL = 1e-6
TIMES = (1000, 5000, 10000, 20000, 50000)
GATES = ("archive_and_settings", "manifest", "step0_map", "first_meal", "same_machine", "finite",
         "no_negative_density", "mass_conserved", "decayed_equals_rate_times_arrived",
         "books_balanced")
PRACTICE_NA = ("manifest", "step0_map", "first_meal")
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
    t, food, home, target = z["t"], z["food"], z["held_home"], z["held_target"]
    course = {str(s): {"held_home": float(home[t == s][0]), "held_target": float(target[t == s][0]),
                       "food": float(food[t == s][0])} for s in TIMES if s <= steps}
    return {"left": left_uneaten(t, food, steps),
            "matches": {p: rank_corr(end, np.roll(B0, OFFSETS[p], axis=(0, 1))) for p in PLACES},
            "first20": first20(z["first_eaten"], z["first_food"]), "course": course}


# ------------------------------- rule -------------------------------
def judge(world) -> dict:
    out = {"seed": world["seed"], "group": world["group"], "valid": bool(world["valid"])}
    if not world["valid"]:
        return out
    c = world["copies"]
    home, twin = c["home"], c["twin"]
    home_match, home_left = home["matches"]["home"], home["left"]
    directions = {}
    for d in DIRS:
        m = c[d]["matches"]
        q = {"left_home": bool(m[d] - m["home"] >= LEFT_HOME),
             "right_way": bool(m[d] - max(m[o] for o in DIRS if o != d) >= RIGHT_WAY),
             "formed": bool(m[d] >= FORMED * home_match)}
        q["follows"] = q["left_home"] and q["right_way"] and q["formed"]
        q["fed"] = bool(c[d]["left"] <= MORE * home_left)
        q["steers_and_feeds"] = q["follows"] and q["fed"]
        q["first20_home_minus_dir_1e6"] = float((home["first20"] - c[d]["first20"]) / MEAL)
        directions[d] = q
    out["c1"] = bool(home_match >= C1_MATCH
                     and home_match - max(home["matches"][d] for d in DIRS) >= C1_GAP)
    tm = twin["matches"]
    out["c2"] = bool(abs(twin["left"] - home_left) <= C2_LEFT * home_left
                     and abs(tm["home"] - home_match) <= C2_MATCH
                     and not any(tm[d] - tm["home"] >= C2_DRIFT for d in DIRS))
    n = lambda key: sum(directions[d][key] for d in DIRS)
    out["n_follows"], out["n_fed"] = n("follows"), n("fed")
    out["n_steers_and_feeds"] = n("steers_and_feeds")
    out["world_follows"] = out["n_follows"] >= 3
    out["all_four_follow"] = out["n_follows"] == 4
    out["world_steers_and_feeds"] = out["n_steers_and_feeds"] >= 3
    out["first20_home_beats_all_shifts"] = all(home["first20"] - c[d]["first20"] > MEAL for d in DIRS)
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
    ok = lambda g: sum(g.values()) >= NEED and all(g[k] >= NEED_GROUP for k in GROUPS)
    if ok(got):
        out["met"] = True
    elif not ok({g: got[g] + GROUP_SIZE - seen[g] for g in GROUPS}):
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
    return False if good + len(TEST_SEEDS) - len(valid) < NEED else None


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


def reading_of(primary, feeds, totals):
    if primary == "pass" and feeds == "pass":
        return "steers and stays fed"
    if primary == "pass" and feeds == "fail":
        return "steers at a feeding cost"
    if primary == "fail" and feeds in ("pass", "fail"):
        return ("stays near home" if 2 * totals["home_preferred"] > totals["of"]
                else "breaks anchor without relocating")
    return None


def evaluate(worlds, unscored=()) -> dict:
    """worlds: [{seed, group, valid, copies: {name: {left, matches, first20, course}}}]."""
    worlds = sorted(worlds, key=lambda w: int(w["seed"]))
    rows = [judge(w) for w in worlds]
    test = [(w, r) for w, r in zip(worlds, rows) if r["valid"] and r["seed"] in TEST_SEEDS]
    c1 = count8(rows, lambda w: w["c1"])
    c2 = count8(rows, lambda w: w["c2"])
    primary = verdict_of(tally(rows, lambda w: w["world_follows"]), c1, c2)
    feeds = verdict_of(tally(rows, lambda w: w["world_steers_and_feeds"]), c1, c2)
    totals = {
        "follows": sum(r["n_follows"] for _, r in test),
        "steers_and_feeds": sum(r["n_steers_and_feeds"] for _, r in test),
        "home_preferred": sum(bool(w["copies"][d]["matches"]["home"] > w["copies"][d]["matches"][d])
                              for w, _ in test for d in DIRS),
        "of": len(DIRS) * len(test)}
    count = lambda control: sum(r[control] for _, r in test)
    return {
        "schema": SCHEMA,
        "unscored": sorted(unscored),
        "controls": {"c1_home_anchor": {"met": c1, "count": count("c1")},
                     "c2_noise": {"met": c2, "count": count("c2")}},
        "primary": primary,
        "steers_and_feeds": feeds,
        "all_four_follow": tally(rows, lambda w: w["all_four_follow"]),
        "by_direction": {d: {k: tally(rows, lambda w, d=d, k=k: w["directions"][d][k])
                             for k in ("follows", "steers_and_feeds")} for d in DIRS},
        "direction_totals": totals,
        "first20": {"home_beats_all_shifts": tally(rows, lambda w: w["first20_home_beats_all_shifts"])},
        "reading": reading_of(primary["verdict"], feeds["verdict"], totals),
        "worlds": rows,
        "values": [{"seed": w["seed"], "copies": w["copies"] if w["valid"] else None} for w in worlds],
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
    found = []
    for folder in sorted(p for p in runs.iterdir() if (p / "meta.json").exists()):
        meta = json.loads((folder / "meta.json").read_text())
        if str(meta["seed"]) != folder.name:
            raise ValueError(f"folder {folder.name} holds seed {meta['seed']}")
        found.append((folder, meta))
    if not found:
        raise ValueError("no world in the run folder")
    complete = [(f, m) for f, m in found if is_complete(f, m)]
    seen = {m["seed"] for _, m in complete}
    only_practice = all(m["practice"] for _, m in found)
    unscored = [] if only_practice else [s for s in TEST_SEEDS if s not in seen]
    return evaluate([load_world(f, m) for f, m in complete], unscored)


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
          [[n, q["verdict"], q["count"], q["valid"], q["by_group"]] for n, q in (
              ("follows (primary)", r["primary"]), ("steers and feeds", r["steers_and_feeds"]))])
    out.extend([f"Reading: {r['reading']}. Unscored seeds: {r['unscored']}.", ""])
    counts = [("all four follow", r["all_four_follow"]),
              ("home beats all shifts, first 20 meals", r["first20"]["home_beats_all_shifts"])]
    counts += [(f"{d}: {k}", r["by_direction"][d][k]) for d in DIRS for k in r["by_direction"][d]]
    table("Counts", ["condition", "worlds", "valid", "met"],
          [[n, q["count"], q["valid"], q["met"]] for n, q in counts])
    table("Direction totals", list(r["direction_totals"]), [list(r["direction_totals"].values())])
    valid = [v for v in r["values"] if v["copies"] is not None]
    table("Per world and copy", ["seed", "copy", "left uneaten"] + [f"match {p}" for p in PLACES],
          [[v["seed"], n, f"{v['copies'][n]['left']:.6g}"]
           + [f"{v['copies'][n]['matches'][p]:.4f}" for p in PLACES] for v in valid for n in COPIES])
    times = sorted({int(t) for v in valid for t in v["copies"]["home"]["course"]})
    table("Time course (median over worlds)", ["step", "copy", "held home", "held target", "food"],
          [[t, n] + [f"{np.median([v['copies'][n]['course'][str(t)][k] for v in valid]):.6g}"
                     for k in ("held_home", "held_target", "food")] for t in times for n in COPIES])
    table("First 20 meals, home minus shifted (millionths per meal)", ["seed", *DIRS],
          [[w["seed"]] + [f"{w['directions'][d]['first20_home_minus_dir_1e6']:.4f}" for d in DIRS]
           for w in r["worlds"] if w["valid"]])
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
