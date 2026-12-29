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
TY, IY = S["transitions"]["Y"], I["score"]["sides"]["Y"]
old = lambda c, *k: next(r for r in D["rows"][c] if (r["seed"], r["side"], r.get("donor"), r["arm"]) == k)


def put(obj, k, v):
    def go():
        was = obj[k]
        obj[k] = v(was) if callable(v) else v
        return lambda: obj.__setitem__(k, was)
    return go


def text(a, b):
    assert a in D["report"], a
    return put(D, "report", lambda t: t.replace(a, b, 1))


od = lambda *k: old("OD", *k)          # the comparator reads decisions from rows, identity from raw
line = next(t for t in D["report"].splitlines() if t.startswith("| 57 | 56 | 1.2301"))
tight = pair(52, "Y", 55)
F = [
    ("52<-55 aligned lowered by 2e-8, just enough to fail", put(od(52, "Y", 55, "H"), "fraction", lambda v: v - 2e-8), "exact decisions"),
    ("52<-55 mean signal raised by 2e-8", put(od(52, "Y", 55, "mean"), "fraction", lambda v: v + 2e-8), "exact decisions"),
    ("52<-55 called lost in score", put(tight, "transition", "lost"), "exact decisions"),
    ("52<-55 margin rounded to zero", put(tight["cells"]["OD"]["margins"], "mean", 0.0), "margins"),
    ("raw fraction moved by 2e-15", put(od(61, "Y", 62, "S"), "fraction", lambda v: v + 2e-15), "levels, OD"),
    ("own-value raw fraction changed", put(old("OO", 57, "Y", None, "hist_H"), "fraction", lambda v: v - 5e-6), "exact decisions"),
    ("rescued pair no longer rescued in DO", put(old("DO", 54, "Y", 55, "H"), "fraction", lambda v: v - 1e-6), "target identities"),
    ("OO and OD exchanged for one pair", put(pair(54, "Y", 55), "cells", lambda v: {**v, "OO": v["OD"], "OD": v["OO"]}), "exact decisions"),
    ("DD and DO exchanged for one pair", put(pair(58, "Y", 56), "cells", lambda v: {**v, "DD": v["DO"], "DO": v["DD"]}), "exact decisions"),
    ("recipient and donor turned round in the loss list", put(S["primary"]["targets"], "pairs", [[55, 54]]), "partitions"),
    ("two losses among the six", put(S["primary"]["targets"], "count", 2), "partitions"),
    ("verdict says all six", put(S["primary"], "verdict", "all_six_recur"), "primary"),
    ("other losses hidden", put(S["primary"]["other_eligible"], "count", 0), "partitions"),
    ("loss moved into the 41", put(S["primary"]["DD_and_DO_passed"], "count", 1), "partitions"),
    ("checker partition altered", put(IY["transitions"]["named"]["other_eligible_DD_and_DO_fail"], "lost", 1), "partitions"),
    ("failure reason dropped", put(pair(54, "Y", 55)["cells"]["OD"], "failed", ["mean"]), "failure reasons"),
    ("same failure called different", put(pair(54, "Y", 55), "OD_failures_against_DD", "different"), "failure reasons"),
    ("own effect has the wrong sign", put(pair(57, "Y", 56)["effects"]["fraction"]["J"], "own", lambda v: -v), "effects and interactions"),
    ("interaction is a sum", put(pair(57, "Y", 56)["effects"]["fraction"]["J"], "interaction",
                                 pair(57, "Y", 56)["effects"]["fraction"]["J"]["own"] + pair(57, "Y", 56)["effects"]["fraction"]["J"]["donor"]), "effects and interactions"),
    ("checker interaction altered", put(IY["per_pair"]["60<-56"]["effects"]["fraction"]["H"], "interaction", 0.0), "effects and interactions"),
    ("overlap copied over packing", put(pair(57, "Y", 56)["effects"], "packing", pair(57, "Y", 56)["effects"]["overlap"]), "effects and interactions"),
    ("packing reference OO read from DD", put(pair(63, "Y", 61)["OD_H_against"]["packing"], "OO", pair(63, "Y", 61)["OD_H_against"]["packing"]["DD"]), "packing and overlap references"),
    ("opposite signs counted as agreeing", put(S["concordance"]["Y"]["other_eligible"]["fraction"]["J"], "opposite", 11), "concordance"),
    ("factor off by one bit", put(pair(53, "Y", 54), "scale", lambda v: v * (1 + 2.3e-16)), "scales and totals"),
    ("factor turned round in one row", put(od(53, "Y", 54, "N"), "scale", lambda v: 1 / v), "scales and totals"),
    ("own gap replaced by donor gap", put(pair(53, "Y", 54), "own_gap", pair(53, "Y", 54)["sorted_gap"]), "gaps and correlations"),
    ("recipient mean over three donors", put(rec(54, "Y")["OD_values"], "J", lambda v: v * 4 / 3), "donor means"),
    ("robust recipients renamed", put(S["recipient_counts"]["Y"]["OD"]["robust"], "seeds", [51, 54] + list(range(56, 66))), "group rules"),
    ("group median", put(S["summaries"]["Y"]["effects"]["fraction"]["J"]["own"]["group_medians"], "pulse", lambda v: v + 1e-12), "summaries"),
    ("donor tally altered", put(TY["by_donor"]["53"], "lost", 1), "transitions"),
    ("forecast error halved", put(S["forecast"]["Y"], "MAE", lambda v: v / 2), "forecast"),
    ("one forecast changed", put(at(D["frozen"]["rows"], 61, "Y", 62, "E"), "pred", lambda v: v + 1e-9), "forecast"),
    ("closest edge", put(S["closest_OD_edge"], "Y", [1e-7, 52, 53, "mean"]), "decision edges"),
    ("stream row altered", put(D["stream"][400], "fraction", lambda v: v + 1e-18), "identity"),
    ("checker output from another commit", put(I["provenance"], "head", "0" * 40), "identity"),
    ("invalid checker output", put(I, "valid", False), "identity"),
    ("one digit in a pair table row", text(line, line.replace("1.2301", "1.2302")), "report tables"),
    ("table row removed", text(line + "\n", ""), "report tables"),
    ("same digit wrong in report and --tables", lambda: both(line, line.replace("1.2301", "1.2302")), "report tables"),
    ("report claims two of six", text("One of the six fails again; five still pass.", "Two of the six fail again; four still pass."), "report text"),
    ("top table outcome", text("| 52<-55 | 0.781 | pass | pass |", "| 52<-55 | 0.781 | pass | fail |"), "report top tables"),
    ("known wrong sentence silently changed", text("would leave five of the six passing", "would leave six of the six passing"), "report errors"),
]


def both(a, b):
    was = D["report"], D["tables"]
    D["report"], D["tables"] = (t.replace(a, b) for t in was)
    return lambda: D.update(report=was[0], tables=was[1])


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
