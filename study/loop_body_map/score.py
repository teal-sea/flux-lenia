"""Scorer for the closed loop body map study. NumPy and the standard library only.

    python score.py --runs DIR --out FILE              # write the score
    python score.py --runs DIR --out FILE --check      # recompute and compare bytes
    python score.py --runs DIR --out FILE --practice   # score plumbing runs on outside seeds

The rules are fixed in PROTOCOL.md.
"""
from __future__ import annotations

import hashlib
import json
import math
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
MANIFEST = HERE / "frozen" / "manifest.json"
STUDY = "loop_body_map"
COPIES = ("home", "cw", "ccw", "food", "twin")
LOOPS = ("cw", "ccw")
GROUPS = ("batch_a", "batch_b")
TEST_SEEDS = tuple(range(101, 111))
CORNER_NAMES = ("H", "N", "NE", "E")
TARGETS = {"cw": ("N", "NE", "E"), "ccw": ("E", "NE", "N")}
NEED_TOTAL, NEED_GROUP = 8, 3
C1_MATCH, C1_GAP = 0.40, 0.20
LEFT_HOME, RIGHT_CORNER, RETURN_CORNER, FORMED, MORE = 0.20, 0.10, 0.20, 0.50, 1.05
MASS_TOL, MAP_SUM, MAP_SUM_TOL = 1e-10, 270.336, 1e-9
REAL = {"mature_steps": 300000, "leg_cells": 32, "step_interval": 500, "hold_steps": 16000,
        "steps": 80000, "frame_every": 4000}
PRACTICE = {"mature_steps": 300, "leg_cells": 2, "step_interval": 100, "hold_steps": 200,
            "steps": 1000, "frame_every": 200}
SAMPLE_EVERY = 100
PROFILE_KEYS = ("mature_steps", "leg_cells", "step_interval", "hold_steps", "steps")


def group_of(seed) -> str:
    return "batch_a" if 101 <= seed <= 105 else "batch_b" if 106 <= seed <= 110 else "outside"


def corners(leg_cells: int) -> dict:
    L = leg_cells
    return {"H": (0, 0), "N": (-L, 0), "NE": (-L, L), "E": (0, L)}


def digest(*arrays) -> str:
    """SHA-256 of the little endian float64 bytes of the arrays, in order."""
    d = hashlib.sha256()
    for a in arrays:
        d.update(np.asarray(a, dtype="<f8").tobytes(order="C"))
    return d.hexdigest()


def file_sha(path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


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


def circular_com(B) -> tuple:
    """Center of mass (row, column) of a density on a periodic grid: along each axis, the
    argument of the mass weighted mean of exp(2 pi i k / n), converted back to cells."""
    B = np.asarray(B, dtype=np.float64)
    out = []
    for axis in (0, 1):
        n = B.shape[axis]
        marg = B.sum(axis=1 - axis)
        angle = 2.0 * np.pi * np.arange(n) / n
        out.append(math.atan2(float(np.dot(marg, np.sin(angle))),
                              float(np.dot(marg, np.cos(angle)))) * n / (2.0 * math.pi))
    return tuple(out)


def circular_shift_error(B_end, B_0, offset) -> float:
    """Distance in cells, on the periodic grid, between the center of mass of B_end and that of
    B_0 shifted by offset."""
    end, start = circular_com(B_end), circular_com(B_0)
    d = []
    for axis in (0, 1):
        n = np.shape(B_0)[axis]
        d.append((end[axis] - start[axis] - offset[axis] + n / 2.0) % n - n / 2.0)
    return math.hypot(*d)


def corner_matches(B, B0, leg_cells) -> dict:
    return {k: rank_corr(B, np.roll(B0, off, axis=(0, 1))) for k, off in corners(leg_cells).items()}


def late_left(t, food, t_w4, steps) -> float:
    t = np.asarray(t)
    keep = (t > t_w4) & (t <= steps)
    return math.fsum(float(v) for v in np.asarray(food)[keep]) / int(keep.sum())


# ------------------------------- rules -------------------------------
def anchor(home_end: dict) -> tuple:
    """home_end: corner matches of the home body at the last step."""
    own = home_end["H"]
    other = max(home_end[k] for k in ("N", "NE", "E"))
    return own, other, bool(own >= C1_MATCH and (own - other) >= C1_GAP)


def away_waypoint(m: dict, home_stay: float, target: str, step: int) -> dict:
    target_match, home_match = m[target], m["H"]
    other = max(m[k] for k in CORNER_NAMES if k != target)
    hit = ((target_match - home_match) >= LEFT_HOME and (target_match - other) >= RIGHT_CORNER
           and target_match >= FORMED * home_stay)
    return {"target": target, "step": int(step), "target_match": target_match,
            "home_match": home_match, "other_max": other, "hit": bool(hit)}


def return_waypoint(m: dict, home_stay: float, step: int) -> dict:
    target_match = m["H"]
    other = max(m[k] for k in ("N", "NE", "E"))
    hit = (target_match - other) >= RETURN_CORNER and target_match >= FORMED * home_stay
    return {"target": "H", "step": int(step), "target_match": target_match,
            "home_match": target_match, "other_max": other, "hit": bool(hit)}


def feeds(left: float, home_left: float) -> bool:
    return bool(left <= MORE * home_left)


def judge(world: dict) -> dict:
    """world: {seed, group, leg_cells, step_interval, steps, B0, copies: {name: {t, food,
    corr_sched, B_w1, B_w2, B_w3, B_end}}}."""
    L, I, steps = world["leg_cells"], world["step_interval"], world["steps"]
    B0, c = world["B0"], world["copies"]
    times = {"w1": L * I, "w2": 2 * L * I, "w3": 3 * L * I, "end": steps}
    t_w4 = 4 * L * I
    home = c["home"]
    stay = {tag: rank_corr(home[f"B_{tag}"], B0) for tag in times}
    home_end_H, home_other_max, c1 = anchor(corner_matches(home["B_end"], B0, L))
    left = {n: late_left(c[n]["t"], c[n]["food"], t_w4, steps) for n in COPIES}
    loops = {}
    for name in LOOPS:
        d = c[name]
        wps = {}
        for tag, target in zip(("w1", "w2", "w3"), TARGETS[name]):
            wps[tag] = away_waypoint(corner_matches(d[f"B_{tag}"], B0, L), stay[tag], target,
                                     times[tag])
        wps["end"] = return_waypoint(corner_matches(d["B_end"], B0, L), stay["end"], steps)
        hits = sum(int(w["hit"]) for w in wps.values())
        completes = bool(c1 and hits == 4)
        fed = feeds(left[name], left["home"])
        loops[name] = {
            "copy": name, "waypoints": wps, "waypoints_hit": hits, "completes_loop": completes,
            "left": left[name], "food_ratio_vs_home": left[name] / left["home"],
            "feeds_within_5pct": fed, "loops_and_feeds": bool(completes and fed),
            "peak_food_ratio": float(np.max(d["food"])) / float(d["food"][0]),
            "min_sched_corr": float(np.min(d["corr_sched"])),
            "final_pos_error_cells": circular_shift_error(d["B_end"], B0, (0, 0))}
    near = feeds(left["home"], left["food"])
    return {
        "seed": int(world["seed"]), "group": world["group"], "c1_pass": c1,
        "home_end_H": home_end_H, "home_other_max": home_other_max,
        "left_home": left["home"], "left_food": left["food"], "left_twin": left["twin"],
        "twin_end_H": rank_corr(c["twin"]["B_end"], B0),
        "home_vs_food_ratio": left["home"] / left["food"], "home_within_5pct_of_food": near,
        "home_stands_in": bool(c1 and near),
        "both_complete_loop": bool(all(loops[n]["completes_loop"] for n in LOOPS)),
        "either_completes_loop": bool(any(loops[n]["completes_loop"] for n in LOOPS)),
        "both_loop_and_feed": bool(all(loops[n]["loops_and_feeds"] for n in LOOPS)),
        "loops": loops}


def study_rule(worlds: list, flag: str, invalid_seeds: list) -> dict:
    """worlds: judged valid worlds. Only test seeds are counted."""
    test = [w for w in worlds if w["seed"] in TEST_SEEDS]
    by_group = {g: sum(1 for w in test if w["group"] == g and w[flag] is True) for g in GROUPS}
    count = sum(by_group.values())
    complete = len(test) == len(TEST_SEEDS) and not invalid_seeds
    if not complete:
        verdict = "incomplete"
    elif count >= NEED_TOTAL and all(by_group[g] >= NEED_GROUP for g in GROUPS):
        verdict = "pass"
    else:
        verdict = "fail"
    return {"count": count, "total": len(test), "by_group": by_group,
            "needed": {"total": NEED_TOTAL, "per_group": NEED_GROUP},
            "complete": complete, "verdict": verdict}


def median(values) -> float | None:
    v = [float(x) for x in values]
    if not v or not all(math.isfinite(x) for x in v):
        return None
    return float(np.median(v))


def evaluate(judged: list, invalid_seeds=(), incomplete_seeds=(), practice=False) -> dict:
    worlds = sorted(judged, key=lambda w: w["seed"])
    invalid = sorted(int(s) for s in invalid_seeds)
    loops = [w["loops"][n] for w in worlds for n in LOOPS]

    def rule(flag):
        return study_rule(worlds, flag, invalid)

    def match(tag):
        return median(q["waypoints"][tag]["target_match"] for q in loops)

    primary = rule("both_complete_loop")
    return {
        "study": STUDY, "practice": bool(practice), "complete": primary["complete"],
        "world_count": len(worlds), "invalid_seeds": invalid,
        "incomplete_seeds": sorted(int(s) for s in incomplete_seeds),
        "primary": primary, "loops_and_feeds": rule("both_loop_and_feed"),
        "home_stands_in": rule("home_stands_in"), "c1_anchor": rule("c1_pass"),
        "loop_totals": {
            "total_loops": len(loops),
            "completes_loop": sum(int(q["completes_loop"]) for q in loops),
            "feeds_within_5pct": sum(int(q["feeds_within_5pct"]) for q in loops),
            "loops_and_feeds": sum(int(q["loops_and_feeds"]) for q in loops),
            "waypoints_hit": sum(q["waypoints_hit"] for q in loops),
            "total_waypoints": 4 * len(loops)},
        "aggregates": {
            "median_w1_match": match("w1"), "median_w2_match": match("w2"),
            "median_w3_match": match("w3"), "median_return_match": match("end"),
            "median_min_sched_corr": median(q["min_sched_corr"] for q in loops),
            "median_final_pos_error_cells": median(q["final_pos_error_cells"] for q in loops),
            "median_food_ratio_vs_home": median(q["food_ratio_vs_home"] for q in loops),
            "median_peak_food_ratio": median(q["peak_food_ratio"] for q in loops),
            "median_home_vs_food_ratio": median(w["home_vs_food_ratio"] for w in worlds)},
        "worlds": worlds}


# ------------------------------- records -------------------------------
def has_records(folder: Path) -> bool:
    names = ["meta.json", "start.npz", "start.meta.json"]
    names += [f"{c}{ext}" for c in COPIES for ext in (".npz", ".run.json")]
    return all((folder / n).is_file() for n in names)


def require(ok, what):
    if not ok:
        raise ValueError(what)


def load_world(folder: Path, seed: int, practice: bool, frozen=None) -> dict:
    """The arrays of one complete world. Raises ValueError when a validity gate fails."""
    meta = json.loads((folder / "meta.json").read_text())
    start = json.loads((folder / "start.meta.json").read_text())
    want = PRACTICE if practice else REAL
    require(meta["seed"] == seed and start["seed"] == seed, "seed")
    require(all(meta[k] == want[k] for k in PROFILE_KEYS), "run settings")
    require(start["mature_steps"] == want["mature_steps"], "maturation length")
    steps, L, I = want["steps"], want["leg_cells"], want["step_interval"]
    with np.load(folder / "start.npz", allow_pickle=False) as z:
        A0, G0, F0 = (np.array(z[k], dtype=np.float64) for k in ("A", "G", "F"))
    state = digest(A0, G0, F0)
    require(state == start["start_state_sha256"] == meta["start_state_sha256"], "start digest")
    require(all(np.isfinite(x).all() for x in (A0, G0, F0)), "start not finite")
    require(A0.sum() > 1.0 and F0.sum() > 0.0 and A0.min() >= 0.0 and F0.min() >= 0.0,
            "maturation gate")
    require(start["max_rel_drift"] <= MASS_TOL, "maturation drift")
    machine = start["machine"]
    if not practice:
        require(frozen is not None, "no frozen manifest")
        require(start["source_sha256"] == frozen, "maturation sources")
    times = np.arange(0, steps + 1, SAMPLE_EVERY)
    copies = {}
    for name in COPIES:
        run = json.loads((folder / f"{name}.run.json").read_text())
        npz = folder / f"{name}.npz"
        require(run["seed"] == seed and run["copy"] == name, "copy identity")
        require(all(run[k] == want[k] for k in ("steps", "leg_cells", "step_interval",
                                                "hold_steps")), "copy settings")
        require(run["machine"] == machine, "machine differs")
        require(run["start_state_sha256"] == state, "copy start")
        require(run["npz_sha256"] == file_sha(npz), "array file changed")
        require(run["max_rel_drift"] <= MASS_TOL, "drift")
        require(run["min_density"] >= 0.0, "negative density")
        if not practice:
            require(run["source_sha256"] == frozen, "copy sources")
        with np.load(npz, allow_pickle=False) as z:
            rec = {k: np.array(z[k]) for k in z.files}
        require(all(np.isfinite(v).all() for v in rec.values()), "not finite")
        require(np.array_equal(rec["t"], times), "sample times")
        require(digest(rec["A_end"], rec["G_end"], rec["F_end"]) == run["end_state_sha256"],
                "end digest")
        rec["B_end"] = rec["A_end"].sum(axis=0)
        copies[name] = rec
    return {"seed": seed, "group": group_of(seed), "leg_cells": L, "step_interval": I,
            "steps": steps, "B0": A0.sum(axis=0), "copies": copies}


def score_dir(runs: Path, practice: bool = False) -> dict:
    found = sorted(int(p.name) for p in runs.iterdir() if p.is_dir() and p.name.isdigit())
    if practice:
        require(not set(found) & set(TEST_SEEDS), "practice folder holds test seeds")
        seeds, frozen = found, None
    else:
        seeds = list(TEST_SEEDS)
        frozen = (json.loads(MANIFEST.read_text())["source_sha256"] if MANIFEST.is_file()
                  else None)
    judged, invalid, incomplete = [], [], []
    for seed in seeds:
        folder = runs / str(seed)
        if not has_records(folder):
            incomplete.append(seed)
            continue
        try:
            judged.append(judge(load_world(folder, seed, practice, frozen)))
        except (ValueError, KeyError, OSError) as error:
            print(f"seed {seed} invalid: {error}", file=sys.stderr)
            invalid.append(seed)
    return evaluate(judged, invalid, incomplete, practice)


def finite_only(x):
    """A non-finite number is written as null."""
    if isinstance(x, dict):
        return {k: finite_only(v) for k, v in x.items()}
    if isinstance(x, list):
        return [finite_only(v) for v in x]
    return None if isinstance(x, float) and not math.isfinite(x) else x


def text_of(result) -> str:
    return json.dumps(finite_only(result), indent=1, sort_keys=True, allow_nan=False) + "\n"


def main(argv) -> int:
    flags = {a for a in argv if a in ("--practice", "--check")}
    rest = [a for a in argv if a not in flags]
    opts = dict(zip(rest[::2], rest[1::2]))
    if len(rest) != 4 or set(opts) != {"--runs", "--out"}:
        raise SystemExit(__doc__)
    result = score_dir(Path(opts["--runs"]), "--practice" in flags)
    out = Path(opts["--out"])
    if "--check" in flags:
        same = out.read_bytes() == text_of(result).encode()
        print("score matches" if same else "score DIFFERS")
        return 0 if same else 2
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "x") as f:
        f.write(text_of(result))
    print("wrote", out.name)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
