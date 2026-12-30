"""Can the scorer recognize a body that simply moved? Secondary diagnostic. Never advances a world.

    python -B study/turn/verification/translation.py static --out NEW_FILE
    python -B study/turn/verification/translation.py read --runs DIR --out NEW_FILE [--practice]
    python -B study/turn/verification/translation.py fixture

static:  moves, blends and tears the archived final bodies, and reads them against two references:
         the original home body (as in the score) and that body's own archived final picture.
read:    the same two references on a finished cohort, main fork and its controls only.
fixture: a small in-memory check of read.

Limits and exit rule are those of score.py. The own-body reading has no candidate rule. It cannot turn
a miss into a hit or repair an unreadable world.
"""
import argparse
import importlib.util
import json
import sys
from pathlib import Path

import numpy as np

SCORER = Path(__file__).resolve().parents[1] / "score.py"
SCORER_SHA = "77faffe36d18307febe75960d213ddeb258d0d2234759008175ab54a552262f2"
spec = importlib.util.spec_from_file_location("turn_score_frozen", SCORER)
S = importlib.util.module_from_spec(spec)
spec.loader.exec_module(S)

AXES = {"main": S.MAIN, "cross": S.CROSS}
REFS = ("home", "own")
ARMS = ("self_fork", "swap_fork", "self_hold", "swap_hold", "flat_fork", "flat_hold",
        "tiny_self_fork", "tiny_swap_fork", "self_plus", "self_minus")
NOTE = "secondary diagnostic; cannot change a miss or restore a failed primary"


def archive(seed, practice=False):
    """Original home density and both archived final states, hashes checked."""
    src, final = S.load_source(seed, practice, S.ROOT), {}
    for h in S.HOSTS:
        path = S.ROOT / f"study/theseus/results/runs/{seed}/{h}.npz"
        S.require(path.is_file(), f"seed {seed}: archived {h}.npz is absent")
        S.require(S.file_sha(path) == src["npz"][h], f"seed {seed}: archived {h}.npz differs")
        with np.load(path, allow_pickle=False) as z:
            S.require(int(z["gate_t"][-1]) == (1600 if practice else 80000), "wrong final time")
            final[h] = np.array(z["gate_A"][-1])
    return src["home"], final


# ------------------------------- static -------------------------------
def pictures(base, by):
    there, opposite = S.roll(base, by), S.roll(base, (-by[0], -by[1]))
    left = np.arange(128)[None, :] < 64
    return {"moved": there, "blend_opposite": 0.5 * there + 0.5 * opposite,
            "blend_home": 0.5 * there + 0.5 * base, "tear_home": np.where(left, there, base)}


def static():
    rows, holds = [], []
    for seed in S.SEEDS:
        home, final = archive(seed)
        for h in S.HOSTS:
            base = final[h].sum(axis=0)
            z0 = S.ranked(base)
            for axis, by in AXES.items():
                rulers = {"home": S.Ruler(home, by), "own": S.Ruler(base, by)}
                still = {r: rulers[r].read(z0, base) for r in REFS}
                holds.append({"seed": seed, "host": h, "axis": axis, **{
                    r: {"call": S.exit_of([still[r]] * 25)["call"], "reading": still[r]}
                    for r in REFS}})
                for sign in (1, -1):
                    for kind, b in pictures(base, (sign * by[0], sign * by[1])).items():
                        z, row = S.ranked(b), {"seed": seed, "host": h, "axis": axis,
                                               "sign": sign, "picture": kind}
                        for r in REFS:
                            one = rulers[r].read(z, b)
                            got = S.exit_of([still[r]] + [one] * 24, [still[r]] * 25)
                            row[r] = {"call": got["call"], "failed": got["failed"],
                                      "beyond_hold": got["beyond_hold"], "reading": one}
                        rows.append(row)
    summary = {}
    for r in REFS:
        moved = [x for x in rows if x["picture"] == "moved"]
        bad = [x for x in rows if x["picture"] != "moved"]
        summary[r] = {
            "moved_recognized": {a: [sum(x[r]["call"] == x["sign"] for x in moved if x["axis"] == a),
                                     sum(x["axis"] == a for x in moved)] for a in AXES},
            "moved_wrong_exit": sum(x[r]["call"] == -x["sign"] for x in moved),
            "worlds_with_all_four": {a: [s for s in S.SEEDS if all(
                x[r]["call"] == x["sign"] for x in moved if (x["axis"], x["seed"]) == (a, s))]
                for a in AXES},
            "false_exits": {k: [sum(x[r]["call"] != 0 for x in bad if x["picture"] == k),
                                sum(x["picture"] == k for x in bad)]
                            for k in ("blend_opposite", "blend_home", "tear_home")},
            "false_exits_in_holds": [sum(x[r]["call"] != 0 for x in holds), len(holds)]}
    return {"summary": summary, "holds": holds, "rows": rows}


# ------------------------------- read -------------------------------
def read_world(recs, home, final):
    """Both references for the main fork and its controls. Only home feeds the primary rule."""
    arms, call, beyond = {}, {}, {}
    ruler = {"home": S.Ruler(home, S.MAIN)}
    for h in S.HOSTS:
        S.require(np.array_equal(recs[h]["self_fork"]["A0"], final[h]),
                  f"{h}: the unedited arm does not start from the archived body")
        ruler["own"] = S.Ruler(final[h].sum(axis=0), S.MAIN)
        reads = {r: {} for r in REFS}
        for name in ARMS:
            for b in recs[h][name]["body"]:
                z = S.ranked(b)
                for r in REFS:
                    reads[r].setdefault(name, []).append(ruler[r].read(z, b))
        arms[h] = {n: {r: S.exit_of(reads[r][n], None if n.endswith("_hold") else
                                    reads[r][S.HOLD[n.rsplit("_", 1)[0]]]) for r in REFS}
                   for n in ARMS}
        call[h] = {n: a["home"]["call"] for n, a in arms[h].items()}
        beyond[h] = {n: a["home"]["beyond_hold"] for n, a in arms[h].items()}
    primary = S.judge(call, beyond)
    return {"primary_status": S.status(primary), "primary": primary, "arms": arms,
            "calls_that_differ": [f"{h}_{n}" for h in S.HOSTS for n in ARMS
                                  if len({arms[h][n][r]["call"] for r in REFS}) > 1]}


def read(runs, practice):
    seeds = (99,) if practice else S.SEEDS
    S.require(runs.is_dir() and {p.name for p in runs.iterdir() if p.is_dir()}
              == {str(s) for s in seeds}, f"--runs must hold exactly the seeds {list(seeds)}")
    worlds = []
    for seed in seeds:
        recs, home, _ = S.load_world(runs / str(seed), seed, practice, S.ROOT)
        worlds.append({"seed": seed, **read_world(recs, home, archive(seed, practice)[1])})
    return {"practice": practice, "worlds": worlds}


def fixture():
    """World 106 moved exactly as a perfect trade would. The home reference misses one control."""
    home, final = archive(106)
    recs, go = {}, {"plus": 1, "minus": -1}
    for h, own in (("cw", 1), ("ccw", -1)):
        base, recs[h] = final[h].sum(axis=0), {}
        for m, p in S.ARMS:
            sign = go.get(p, 0 if p != "fork" or m == "flat" else own * (-1) ** m.endswith("swap"))
            recs[h][f"{m}_{p}"] = {"A0": final[h], "body": np.stack(
                [base] + [S.roll(base, (12 * sign, 12 * sign))] * 24)}
    got = read_world(recs, home, final)
    calls = {h: {n: a["own"]["call"] for n, a in got["arms"][h].items()} for h in S.HOSTS}
    want = {"cw": (1, -1, 0, 0, 0, 0, 1, -1, 1, -1), "ccw": (-1, 1, 0, 0, 0, 0, -1, 1, 1, -1)}
    S.require(all(tuple(calls[h][n] for n in ARMS) == want[h] for h in S.HOSTS), "own calls")
    S.require(got["primary_status"] == "unreadable", "own calls must not repair the primary")
    S.require("cw_self_minus" in got["calls_that_differ"], "the known home miss is not shown")
    full = S.score_world(recs, home)
    S.require(full["primary"] == got["primary"], "primary differs from score.py")
    S.require(all(full["arms"][h][n] == got["arms"][h][n]["home"] for h in S.HOSTS for n in ARMS),
              "home readings differ from score.py")
    recs["cw"]["self_fork"]["A0"] = final["ccw"]
    try:
        read_world(recs, home, final)
    except S.Invalid:
        return got["calls_that_differ"]
    raise S.Invalid("a wrong starting body was accepted")


def main(argv):
    ap = argparse.ArgumentParser(allow_abbrev=False)
    sub = ap.add_subparsers(dest="mode", required=True)
    sub.add_parser("static").add_argument("--out", type=Path, required=True)
    r = sub.add_parser("read")
    r.add_argument("--runs", type=Path, required=True)
    r.add_argument("--out", type=Path, required=True)
    r.add_argument("--practice", action="store_true")
    sub.add_parser("fixture")
    a = ap.parse_args(argv)
    try:
        S.require(S.file_sha(SCORER) == SCORER_SHA, "score.py is not the frozen version")
        if a.mode == "fixture":
            print("fixture ok; primary stays unreadable; calls that differ:", *fixture())
            return 0
        S.require(not a.out.exists(), "--out must be new")
        body = static() if a.mode == "static" else read(a.runs, a.practice)
        out = {"study": "turn", "diagnostic": a.mode, "note": NOTE, "scorer_sha256": SCORER_SHA,
               "references": {"home": "original start body, as in the score",
                              "own": "archived final body of the same host, for every mix"}, **body}
        text = json.dumps(out, indent=1, sort_keys=True, allow_nan=False) + "\n"
        with open(a.out, "x") as f:
            f.write(text)
    except (ValueError, OSError) as e:
        print(f"INVALID, nothing written: {e}", file=sys.stderr)
        return 1
    if a.mode == "static":
        print(json.dumps(out["summary"], indent=1))
    else:
        for w in out["worlds"]:
            print(w["seed"], "primary:", w["primary_status"], "| calls that differ:",
                  *(w["calls_that_differ"] or ["none"]))
    print(NOTE)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
