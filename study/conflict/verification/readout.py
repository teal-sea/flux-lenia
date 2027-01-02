"""Descriptive readout of the host rescoring of world 102. Reads one score JSON, runs nothing.

    python3 -IB readout.py host-score-102-replay.json readout.json

Everything here is exploratory and changes no decision: the frozen verdict is in the score JSON.
"""
import collections
import json
import sys

src, out_json = sys.argv[1:3]
d = json.load(open(src))
tc, ft = d["time_course"], d["food_trace"]
CONDS = ("fixed", "frozen", "live", "food_one", "food_two", "food_both")
BODIES = [h + "_" + a for h in ("cw", "ccw") for a in ("self", "one", "two", "both")]
REGIONS = ("R1", "R2")


def role(cond, reg):
    if cond == "food_one":
        return "target" if reg == "R1" else "bystander"
    if cond == "food_two":
        return "target" if reg == "R2" else "bystander"
    return "target" if cond == "food_both" else "native"


def cells(cond, want):
    return [(b, r) for b in BODIES for r in REGIONS if role(cond, r) == want]


times = [row["t"] for row in tc["live"]["cw_self"]["R1"]["mix"]]
food_times = [row["t"] for row in ft["live"]["cw_self"]["R1"]]
res = {"verdict": d["verdict"], "source_score_valid": d["valid"], "replayed": d["replayed"],
       "times": times, "food_times": food_times, "kept": {}, "results": {}, "food_nearer_body": {},
       "pull_toward_donor": {}}

for c in CONDS:
    for want in ("native", "target", "bystander"):
        rows = cells(c, want)
        if not rows:
            continue
        key = f"{c}:{want}"
        res["kept"][key], res["results"][key] = {"n": len(rows)}, {}
        for m in ("shape", "mix"):
            counts = [collections.Counter(tc[c][b][r][m][i]["result"] for b, r in rows)
                      for i in range(len(times))]
            res["kept"][key][m] = [k["kept"] for k in counts]
            res["results"][key][m] = [[k["kept"], k["flipped"], k["between"], k["unreadable"]]
                                      for k in counts]
        res["food_nearer_body"][key] = {
            "n": len(rows),
            "count": [sum(ft[c][b][r][i]["nearer"] == "keep" for b, r in rows)
                      for i in range(len(food_times))]}

# Paired difference, crossed-food run minus the same body's live run, of d(X, T_flip)/d(T_keep, T_flip).
# Negative = the region sits closer to the donor's setting than it does with its own food.
for c in ("food_one", "food_two", "food_both"):
    for want in ("target", "bystander"):
        rows = cells(c, want)
        if not rows:
            continue
        key = f"{c}:{want}"
        res["pull_toward_donor"][key] = {"n": len(rows)}
        for m in ("shape", "mix"):
            per_time = []
            for i in range(len(times)):
                diffs = [tc[c][b][r][m][i]["d_flip"] / tc[c][b][r][m][i]["d_ref"]
                         - tc["live"][b][r][m][i]["d_flip"] / tc["live"][b][r][m][i]["d_ref"]
                         for b, r in rows]
                per_time.append({"mean": sum(diffs) / len(diffs),
                                 "toward_donor": sum(x < 0 for x in diffs)})
            res["pull_toward_donor"][key][m] = per_time

json.dump(res, open(out_json, "x"), indent=1, sort_keys=True)
