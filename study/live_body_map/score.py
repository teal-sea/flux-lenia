"""Scorer for the live body map study. NumPy and the standard library only.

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
COPIES = ("food", "live", "frozen", "flat", "blind", "twin")
GROUPS = ("reversal", "pulse", "density")
TEST_SEEDS = tuple(range(51, 66))
NEED, NEED_GROUP, GROUP_SIZE = 12, 3, 5
MORE = 1.05
C1_GAP = 0.2
MEAL = 1e-6
TIMES = (1000, 5000, 10000, 20000, 50000)
ANY_STEADY = "any steady signal of that strength does it"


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
    late = [float(f) for s, f in zip(t, food) if 5 * int(s) > 4 * steps]
    return math.fsum(late) / len(late)


def first20(first_eaten, first_food) -> float:
    return math.fsum(float(x) for x in first_eaten[:20]) / float(first_food[0]) / 20


# ------------------------------- rule -------------------------------
def tally(worlds, flag) -> dict:
    """Count of worlds where flag(world) holds, with the study rule: >= 12 of 15 and >= 3 of 5 in
    every group. None when the 15 test worlds are not there to judge. A missing or invalid world
    is neither a success nor a miss: met is None if it could still change the answer."""
    test = [w for w in worlds if w["group"] in GROUPS]
    got = {g: 0 for g in GROUPS}
    seen = {g: 0 for g in GROUPS}
    for w in test:
        if w["valid"]:
            seen[w["group"]] += 1
            got[w["group"]] += bool(flag(w))
    count = sum(bool(flag(w)) for w in worlds if w["valid"])
    out = {"count": count, "valid": sum(w["valid"] for w in worlds), "by_group": got, "met": None}
    if not test:
        return out
    open_ = {g: GROUP_SIZE - seen[g] for g in GROUPS}
    ok = lambda extra: (sum(got.values()) + sum(extra.values()) >= NEED
                        and all(got[g] + extra[g] >= NEED_GROUP for g in GROUPS))
    if ok({g: 0 for g in GROUPS}):
        out["met"] = True
    elif not ok(open_):
        out["met"] = False
    return out


def count12(worlds, flag):
    """The controls: >= 12 of 15 worlds, no group condition. None if not decidable."""
    test = [w for w in worlds if w["group"] in GROUPS]
    if not test:
        return None
    good = sum(bool(flag(w)) for w in test if w["valid"])
    if good >= NEED:
        return True
    return None if good + len(TEST_SEEDS) - sum(w["valid"] for w in test) >= NEED else False


def judge(world) -> dict:
    c = world["copies"]
    food, blind, twin = c["food"], c["blind"], c["twin"]
    line = (food["held_end"] + blind["held_end"]) / 2
    out = {"seed": world["seed"], "group": world["group"], "valid": world["valid"]}
    for name, q in c.items():
        fed = bool(q["left"] <= MORE * food["left"])
        stays = bool(q["held_end"] >= line)
        out[name] = {"fed": fed, "stays": stays, "stands_in": fed and stays}
    gap = food["held_end"] - blind["held_end"]
    out["c1"] = bool(gap >= C1_GAP)
    out["c2"] = bool(abs(twin["left"] - food["left"]) <= 0.05 * food["left"]
                     and abs(twin["held_end"] - food["held_end"]) <= 0.5 * gap)
    live, frozen = c["live"]["left"], c["frozen"]["left"]
    out["live_better"] = bool(frozen >= MORE * live)
    out["frozen_better"] = bool(live >= MORE * frozen)
    out["only_live_stays"] = out["live"]["stays"] and not out["frozen"]["stays"]
    out["only_frozen_stays"] = out["frozen"]["stays"] and not out["live"]["stays"]
    out["blind_worse_than_live"] = bool(blind["left"] >= MORE * live)
    d = {k: c["live"]["first20"] - c[k]["first20"] for k in ("food", "frozen", "blind")}
    out["first20"] = {**{f"live_minus_{k}_1e6": v / MEAL for k, v in d.items()},
                      "live_minus_food_ok": bool(d["food"] >= -MEAL),
                      "live_minus_frozen_ok": bool(d["frozen"] > MEAL),
                      "live_minus_blind_ok": bool(d["blind"] > MEAL),
                      "live_frozen_within_1e6": bool(abs(d["frozen"]) < MEAL)}
    return out


def evaluate(worlds) -> dict:
    """worlds: [{seed, group, valid, copies: {name: {left, held_end, first20, course}}}]."""
    worlds = sorted(worlds, key=lambda w: str(w["seed"]))
    rows = [judge(w) for w in worlds]
    c1 = count12(rows, lambda w: w["c1"])
    c2 = count12(rows, lambda w: w["c2"])
    studies = {n: tally(rows, lambda w, n=n: w[n]["stands_in"]) for n in ("live", "frozen", "flat")}
    fed = {n: tally(rows, lambda w, n=n: w[n]["fed"]) for n in ("live", "frozen", "flat")}

    def verdict(name):
        for bad, text in ((c1, "not testable"), (c2, "unresolved, copies diverge too much")):
            if bad is False:
                return text
        if c1 is None or c2 is None or studies[name]["met"] is None:
            return "undetermined"
        return "pass" if studies[name]["met"] else "fail"

    result = {n: {"verdict": verdict(n), "count": studies[n]["count"], "by_group": studies[n]["by_group"],
                  "fed": fed[n]} for n in studies}
    flat_stands = studies["flat"]["met"]
    primary = dict(result["live"])
    primary["wording"] = (ANY_STEADY if primary["verdict"] == "pass" and flat_stands else
                          None)
    reading = None
    two = (result["live"]["verdict"], result["frozen"]["verdict"])
    if all(v in ("pass", "fail") for v in two):
        reading = {("pass", "pass"): "both", ("fail", "pass"): "only frozen",
                   ("pass", "fail"): "only live", ("fail", "fail"): "neither"}[two]
    f20 = lambda key: tally(rows, lambda w: w["first20"][key])
    return {
        "controls": {"c1_pinning_visible": {"met": c1, "count": sum(w["c1"] for w in rows if w["valid"])},
                     "c2_noise": {"met": c2, "count": sum(w["c2"] for w in rows if w["valid"])},
                     "c3_flat_also_stands": flat_stands},
        "primary": primary,
        "frozen": result["frozen"],
        "flat": result["flat"],
        "updating": {k: tally(rows, lambda w, k=k: w[k]) for k in (
            "live_better", "frozen_better", "only_live_stays", "only_frozen_stays")},
        "blindness": tally(rows, lambda w: w["blind_worse_than_live"]),
        "reading": reading,
        "first20": {k: f20(k) for k in ("live_minus_food_ok", "live_minus_frozen_ok",
                                        "live_minus_blind_ok", "live_frozen_within_1e6")},
        "worlds": rows,
        "values": [{"seed": w["seed"], "copies": w["copies"]} for w in worlds],
    }


# ------------------------------- records -------------------------------
def start_body(meta) -> np.ndarray:
    """Total density of the starting state, checked against the digest in meta."""
    if meta["practice"]:
        path = Path(meta["start_file"])
    else:
        ident = ROOT / "study/reached_flow/verification/archive-identities.json"
        seed = meta["seed"]
        kind = [r for r in json.loads(ident.read_text()) if r["seed"] == seed and r["side"] == "Y"]
        base, arm = ((ROOT / "study/reached_flow/inputs/reversal/results/modal-51-55", "switch")
                     if seed <= 55 else
                     (ROOT / "study/reached_flow/inputs/pulse/results/modal-56-60", "always")
                     if seed <= 60 else (ROOT / "density/results/modal-61-65", "normal_on"))
        path = base / "records" / str(seed) / f"{arm}.npz"
        if hashlib.sha256(path.read_bytes()).hexdigest() != kind[0]["file_sha256"]:
            raise ValueError(f"starting archive of seed {seed} does not match")
    with np.load(path, allow_pickle=False) as z:
        A, G, F = (np.asarray(z[k], dtype="<f8") for k in ("A", "G", "F"))
    d = hashlib.sha256()
    for a in (A, G, F):
        d.update(a.tobytes(order="C"))
    if d.hexdigest() != meta["start_state_sha256"]:
        raise ValueError(f"starting state of seed {meta['seed']} does not match meta.json")
    return A.sum(axis=0)


def load_world(folder: Path) -> dict:
    meta = json.loads((folder / "meta.json").read_text())
    steps = meta["steps"]
    valid = bool(meta["complete"]) and all(v is True or v == "not applicable"
                                           for v in meta["gates"].values())
    out = {"seed": meta["seed"], "group": meta["group"], "valid": valid, "copies": {}}
    if not all((folder / f"{c}.npz").exists() for c in COPIES):
        return dict(out, valid=False, copies=None)
    a0 = start_body(meta)
    for copy in COPIES:
        with np.load(folder / f"{copy}.npz", allow_pickle=False) as z:
            t, food, held = z["t"], z["food"], z["held"]
            course = {str(s): {"held": float(held[t == s][0]), "food": float(food[t == s][0])}
                      for s in TIMES if s <= steps}
            out["copies"][copy] = {"left": left_uneaten(t, food, steps),
                                   "held_end": rank_corr(z["A_end"].sum(axis=0), a0),
                                   "first20": first20(z["first_eaten"], z["first_food"]),
                                   "course": course}
    return out


def score_dir(runs: Path) -> dict:
    worlds, unscored = [], []
    for folder in sorted(p for p in runs.iterdir() if (p / "meta.json").exists()):
        w = load_world(folder)
        if w["copies"] is None:
            unscored.append(w["seed"])
        else:
            worlds.append(w)
    if not worlds:
        raise ValueError("no scorable world")
    return dict(evaluate(worlds), schema="live-body-map-score/1", unscored=unscored)


def finite_only(x):
    """A non-finite number (only possible in an invalid world) is written as null."""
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
          [["C1 pinning is visible", c["c1_pinning_visible"]["count"], c["c1_pinning_visible"]["met"]],
           ["C2 noise", c["c2_noise"]["count"], c["c2_noise"]["met"]],
           ["C3 flat also stands in", r["flat"]["count"], c["c3_flat_also_stands"]]])
    table("Stands in", ["copy", "verdict", "worlds", "by group", "fed in"],
          [[n, q["verdict"], q["count"], q["by_group"], q["fed"]["count"]] for n, q in (
              ("live (primary)", r["primary"]), ("frozen", r["frozen"]), ("flat", r["flat"]))])
    out.extend([f"Reading of the two maps: {r['reading']}. {r['primary']['wording'] or ''}", ""])
    table("Updating and blindness", ["question", "worlds", "met"],
          [[k, q["count"], q["met"]] for k, q in
           list(r["updating"].items()) + [("blind_worse_than_live", r["blindness"])]])
    table("Per world", ["seed", "copy", "left uneaten", "held at end", "fed", "stays"],
          [[w["seed"], n, f"{v['copies'][n]['left']:.6g}", f"{v['copies'][n]['held_end']:.4f}",
            w[n]["fed"], w[n]["stays"]] for w, v in zip(r["worlds"], r["values"]) for n in COPIES])
    times = sorted({int(t) for v in r["values"] for t in v["copies"]["food"]["course"]})
    table("Time course (median over worlds)", ["step", "copy", "held", "food"],
          [[t, n] + [f"{np.median([v['copies'][n]['course'][str(t)][k] for v in r['values']]):.6g}"
                     for k in ("held", "food")] for t in times for n in COPIES])
    table("First 20 meals (differences in millionths per meal)",
          ["seed", "live - food", "live - frozen", "live - blind"],
          [[w["seed"]] + [f"{w['first20'][f'live_minus_{k}_1e6']:.4f}" for k in
                          ("food", "frozen", "blind")] for w in r["worlds"]])
    table("First 20 meals, counts", ["condition", "worlds", "met"],
          [[k, q["count"], q["met"]] for k, q in r["first20"].items()])
    return "\n".join(out)


def main(argv) -> int:
    args = dict(zip(argv[::1], argv[1:] + [None]))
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
