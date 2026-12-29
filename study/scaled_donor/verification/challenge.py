"""Alter one thing in memory, rerun the comparison, and require a mismatch in the expected area.

    python3 -B challenge.py --repo /absolute/root --independent /path.json --stream /path.jsonl --out /new/path.json
"""
import argparse, json, re, sys
from pathlib import Path

import compare as C

ap = argparse.ArgumentParser()
for n in ("repo", "independent", "stream", "out"):
    ap.add_argument("--" + n, required=True, type=Path)
a = ap.parse_args()
D = C.load(a.repo.resolve(), a.independent, a.stream)
raw, S, I = D["raw"], D["score"], D["independent"]
at = lambda rows, *k: next(r for r in rows if (r["seed"], r["side"], r["donor"], r["arm"]) == k)
pair = lambda *k: next(q for q in S["pairs"] if (q["seed"], q["side"], q["donor"]) == k)
rec = lambda *k: next(q for q in S["recipients"] if (q["seed"], q["side"]) == k)
Y, YI = S["paired"]["Y"], I["score"]["paired"]["Y"]


def swap(x, y, *ks):
    def go():
        for k in ks:
            x[k], y[k] = y[k], x[k]
        return go
    return go


def put(obj, k, v):
    def go():
        was = obj[k]
        obj[k] = v(was) if callable(v) else v
        return lambda: obj.__setitem__(k, was)
    return go


row = at(raw["rows"], 52, "Y", 54, "H")
line = next(t for t in D["report"].splitlines() if t.startswith("| 57 | 56 | 0.8129"))
F = [
    ("raw fraction moved across the J edge", put(at(raw["rows"], 51, "Y", 52, "H"), "fraction", lambda v: v - 1e-7), "exact decisions"),
    ("raw fraction moved by 2e-15", put(row, "fraction", lambda v: v + 2e-15), "levels, scaled"),
    ("unscaled raw fraction changed", put(at(D["unscaled"], 57, "Y", 56, "H"), "fraction", lambda v: v + 2e-6), "exact decisions"),
    ("two donors' levels exchanged in score", swap(pair(58, "Y", 56), pair(58, "Y", 57), "levels"), "levels, scaled"),
    ("a rescue labelled a loss", put(pair(57, "Y", 56), "transition", "lost"), "exact decisions"),
    ("rescue and loss offset each other", put(Y["all"], "lost", 1), "paired counts"),
    ("one rescued pair renamed", put(Y["rescued_pairs"], 0, [51, 54]), "paired counts"),
    ("checker tally altered for one donor", put(YI["by_donor"]["56"], "rescued", 4), "paired counts"),
    ("gross majority flag", put(Y["answer"], "gross_majority_rescue", True), "paired counts"),
    ("own-value split", put(Y["subsets"]["own_values_passed"], "rescued", 5), "paired counts"),
    ("failure reason dropped", put(pair(55, "Y", 51), "failed", ["mean", "real"]), "failure reasons"),
    ("change has the wrong sign", put(pair(60, "Y", 56)["change"], "A0_minus_M", lambda v: -v), "changes"),
    ("west and average shift confused", put(pair(63, "Y", 61)["contrasts"], "A0_minus_shift_west",
                                         pair(63, "Y", 61)["contrasts"]["A0_minus_average_shift"]), "contrasts, scaled"),
    ("overlap copied over packing", put(pair(57, "Y", 56), "packing", pair(57, "Y", 56)["overlap"]), "packing and overlap"),
    ("factor off by one bit", put(pair(53, "Y", 54), "scale", lambda v: v * (1 + 2.3e-16)), "scales and totals"),
    ("one row keeps factor 1", put(at(raw["rows"], 53, "Y", 54, "N"), "scale", 1.0), "scales and totals"),
    ("gap before and after exchanged", put(pair(53, "Y", 54), "scaled_gap", pair(53, "Y", 54)["sorted_gap"]), "gaps and correlations"),
    ("recipient mean taken over three donors", put(rec(54, "Y")["donor_means"], "J", lambda v: v * 4 / 3), "donor means"),
    ("group count moved", put(S["rules"]["Y"]["joint"], "groups", {"reversal": 3, "pulse": 5, "density": 4}), "group rules"),
    ("verdict word", put(S["primary"], "verdict", "supported"), "primary"),
    ("group median", put(S["change_summaries"]["Y"]["J"]["group_medians"], "pulse", lambda v: v + 1e-12), "summaries"),
    ("forecast error", put(S["forecast"]["Y"], "MAE", lambda v: v / 2), "forecast"),
    ("one forecast changed", put(at(D["frozen"]["rows"], 61, "Y", 62, "E"), "pred", lambda v: v + 1e-9), "forecast"),
    ("closest edge", put(S["closest_edge"], "Y", 1e-6), "decision edges"),
    ("stream row altered", put(D["stream"][400], "fraction", lambda v: v + 1e-18), "identity"),
    ("checker output from another commit", put(I["provenance"], "head", "0" * 40), "identity"),
    ("invalid checker output", put(I, "valid", False), "identity"),
    ("one digit in a pair table row", put(D, "report", lambda t: t.replace(line, line.replace("0.8129", "0.8128"))), "report tables"),
    ("table row removed", put(D, "report", lambda t: t.replace(line + "\n", "")), "report tables"),
    ("report claims seven rescues", put(D, "report", lambda t: t.replace("rescued 6 of the 19", "rescued 7 of the 19")), "report text"),
]
base = C.compare(D)
out, missed = [["unaltered", len(base["mismatches"]), []]], int(bool(base["mismatches"]))
for name, do, area in F:
    undo = do()
    got = C.compare(D)["mismatches"]
    undo()
    areas = sorted({m[0] for m in got})
    ok = area in areas
    missed += not ok
    out.append([name, len(got), areas])
    print("caught" if ok else "MISSED", "|", name, "|", len(got), "|", ", ".join(areas), flush=True)
again = len(C.compare(D)["mismatches"])
missed += bool(again)
print("faults", len(F), "missed or not restored", missed, "unaltered before/after", len(base["mismatches"]), again)
with open(a.out, "x") as f:
    f.write(json.dumps({"faults": out, "missed": missed}, indent=1) + "\n")
sys.exit(bool(missed))
