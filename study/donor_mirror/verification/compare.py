"""Reconcile the independent score with the runner's saved score, the raw rows, the stream and the report.

    python -B compare.py --repo RUNNER_CHECKOUT --independent independent.json --stream first-stream.jsonl --out NEW.json

Standard library only. Reads files; writes only --out. Every mismatch is kept. Exit 0: none, 1: some.
Signal correlations and food gaps come from different formulas and get 1e-12; meal numbers get 1e-15.
"""
import argparse, collections, hashlib, json, math, statistics, subprocess, sys
from fractions import Fraction
from pathlib import Path

ap = argparse.ArgumentParser()
for n in ("repo", "independent", "stream", "out"):
    ap.add_argument("--" + n, required=True, type=Path)
a = ap.parse_args()
if a.out.exists():
    sys.exit(f"exists: {a.out}")
D = a.repo / "study/donor_mirror"
rb, fb, sb = ((D / p).read_bytes() for p in ("results/raw.json", "frozen/predictions.json", "results/score.json"))
raw, frozen, S, I = json.loads(rb), json.loads(fb), json.loads(sb), json.loads(a.independent.read_bytes())
prior = {(r["seed"], r["side"], r["arm"]): r for r in
         json.loads((a.repo / "study/body_mirror/results/raw.json").read_bytes())["rows"]}
stat, bad = {}, []


def same(area, where, x, y, tol=1e-15):
    s = stat.setdefault(area, {"checked": 0, "bitwise_equal": 0, "largest_abs_difference": 0.0, "mismatches": 0})
    s["checked"] += 1
    if type(x) is float or type(y) is float:
        d = abs(x - y)
        s["largest_abs_difference"] = max(s["largest_abs_difference"], d)
        s["bitwise_equal"] += x == y
        ok = d <= tol
    else:
        ok = x == y
        s["bitwise_equal"] += ok
    if not ok:
        s["mismatches"] += 1
        bad.append([area, str(where), x, y])


sha = lambda b: hashlib.sha256(b).hexdigest()
git = lambda *c: subprocess.run(["git", "-c", "core.packedGitWindowSize=16m", "-c", "core.packedGitLimit=64m", *c],
                                cwd=a.repo, capture_output=True, text=True, check=True).stdout.strip()
same("identity", "head", git("rev-parse", "HEAD"), I["provenance"]["head"])
same("identity", "clean", git("status", "--porcelain", "--untracked-files=all"), "")
same("identity", "raw", sha(rb), I["raw_sha256"]); same("identity", "raw in score", sha(rb), S["raw_sha256"])
same("identity", "frozen", sha(fb), I["predictions_sha256"]); same("identity", "frozen in raw", sha(fb), raw["predictions_sha256"])
same("identity", "independent valid", (I["valid"], I["failures"]), (True, {}))
same("identity", "score valid", (S["valid"], S["failed_gates"]), (True, []))

SEEDS, P, EPS = list(range(51, 66)), 1e-6, 1e-12
GROUP = {"reversal": SEEDS[:5], "pulse": SEEDS[5:10], "density": SEEDS[10:]}
mates = {s: [d for g in GROUP.values() if s in g for d in g if d != s] for s in SEEDS}
NAME = {"A0_minus_average_shift": "A0_minus_shift_average", "average_shift_minus_M": "shift_average_minus_M",
        "average_shift_minus_B": "shift_average_minus_B", "alignment_gain_minus_own": "spatial_gain_minus_own"}
PART = {"J_above_p": "J_above_p", "no_worse_than_real": "within_p_of_native",
        "shift_no_better_than_mean": "shift_average_not_above_mean"}
LEVEL = {"joint": "joint", **PART, "aligned_above_real": "above_native_by_p", "near_own": "not_more_than_p_below_own",
         "beats_best_shift": "above_best_shift", "joint_and_near_own": "joint_and_not_more_than_p_below_own"}
rows = {(r["seed"], r["side"], r["donor"], r["arm"]): r for r in raw["rows"]}
preds = {(r["seed"], r["side"], r["donor"], r["arm"]): r["pred"] for r in frozen["rows"]}
pairs = {(q["seed"], q["side"], q["donor"]): q for q in S["pairs"]}
recips = {(q["seed"], q["side"]): q for q in S["recipients"]}
same("coverage", "rows pairs recipients", (len(rows), len(pairs), len(recips)), (750, 120, 30))
ind = lambda s, x, d: I["score"]["sides"][x]["per_recipient"][str(s)]["donors"][str(d)]


def contrast(s, x, d, k):
    v = ind(s, x, d)
    return (max(v["levels"][m] for m in "NESW") - v["levels"]["M"] if k == "best_shift_minus_M"
            else v["contrasts"][NAME.get(k, k)])


def fourth(s, x, field):
    q = lambda d, m: field[s, x, d, m]
    return {d: q(d, "H") - math.fsum(q(d, m) for m in "NESW") / 4 for d in mates[s]}


for (s, x, d), q in pairs.items():
    w, v = (s, x, d), ind(s, x, d)
    for k, y in q["contrasts"].items():
        same("pair contrasts", (*w, k), y, contrast(s, x, d, k))
    for k, y in q["levels"].items():
        same("pair levels", (*w, k), y, v["levels"][{"H": "A0", "mean": "M", "blind": "B"}.get(k, k)])
        same("levels against raw rows", (*w, k), y, rows[s, x, None if k == "blind" else d, k]["fraction"])
    for k, y in PART.items():
        same("pair parts", (*w, k), q["parts"][k], v["conditions"][y])
    same("pair parts", (*w, "joint"), q["parts"]["joint"], v["pass"])
    for n in ("packing", "overlap"):
        for k, y in q[n].items():
            same("pair packing and overlap", (*w, n, k), y, v[n][NAME.get(k, k)])
    same("pair forecasts", w, q["predicted_A0_minus_average_shift"], fourth(s, x, preds)[d])
    sig = I["states"][f"{s}{x}"]["signal"][str(d)]
    for k, y in (("cue_body_correlation", "with_body"), ("cue_food_correlation", "with_recipient_food")):
        for m in "HNESW":
            same("correlations and food values", (*w, k, m), q[k][m], sig[y][m], 1e-12)
    for k, y in (("donor_mean", "donor_mean"), ("recipient_mean", "recipient_mean"), ("sorted_gap", "mean_abs_gap_of_sorted_values")):
        same("correlations and food values", (*w, k), q[k], sig[y], 1e-12)

for (s, x), r in recips.items():
    side = I["score"]["sides"][x]
    me = side["per_recipient"][str(s)]
    for k, y in LEVEL.items():
        n = len(side["donor_level"][y]["donors"][str(s)])
        same("recipient counts", (s, x, k), r["passes"][k], n)
        same("recipient counts", (s, x, k, "robust"), r["robust"][k], n >= 3)
    same("recipient counts", (s, x, "donors"), r["joint_donors"], side["donor_level"]["joint"]["donors"][str(s)])
    for k, y in r["donor_means"].items():
        four = [contrast(s, x, d, k) for d in mates[s]]
        same("donor means", (s, x, k), y, math.fsum(four) / 4)
        if NAME.get(k, k) in me["donor_mean"]["contrasts"]:
            same("donor means", (s, x, k, "stored"), y, me["donor_mean"]["contrasts"][NAME.get(k, k)])
        same("donor ranges", (s, x, k), r["donor_range"][k], [min(four), max(four)])
    for n in ("packing", "overlap"):
        for k, y in r[n].items():
            same("donor means", (s, x, n, k), y, me["donor_mean"][n][NAME.get(k, k)])
    f = I["score"]["forecast"][x]["per_seed"][str(s)]
    same("recipient forecasts", (s, x), r["predicted_A0_minus_average_shift"], f["predicted"])
    same("recipient forecasts", (s, x, "measured"), r["donor_means"]["A0_minus_average_shift"], f["measured"])
    c = ind(s, x, mates[s][0])["contrasts"]
    same("recipient counts", (s, x, "real map helps"), r["real_map_helps"], c["T_minus_R"] > P and c["T_minus_B"] > P)
    for n, y in (("own_values", "own_values"), ("fixed_values", "fixed_ladder")):
        old = side["earlier"][y]["per_seed"][str(s)]
        same("earlier decisions", (s, x, n), r["earlier"][n]["joint"], old["pass"])
        for k, z in PART.items():
            same("earlier decisions", (s, x, n, k), r["earlier"][n][k], old["conditions"][z])
        for k, z in r["earlier"][n]["contrasts"].items():
            same("earlier contrasts", (s, x, n, k), z, old["contrasts"][NAME.get(k, k)])

for x in "XY":
    side = I["score"]["sides"][x]
    agree = {k: side["donor_level"][y]["at_least_3_of_4"] for k, y in LEVEL.items()}
    agree.update(all_four=side["all_four"], any_donor=side["any"])
    for k, y in agree.items():
        z = S["rules"][x][k]
        same("group rules", (x, k), (z["count"], z["groups"], z["seeds"], z["pass"]),
             (y["count"], y["by_group"], y["seeds"], y["pass"]))
    same("group rules", (x, "helps"), S["rules"][x]["joint_and_real_map_helps"]["seeds"], side["robust"]["with_native_gain_seeds"])
    for area, block in ((None, S["summaries"][x]), ("packing", S["summaries"][x]["packing"]), ("overlap", S["summaries"][x]["overlap"])):
        for k, z in block.items():
            if k in ("packing", "overlap"):
                continue
            v = {s: (recips[s, x][area] if area else recips[s, x]["donor_means"])[k] for s in SEEDS}
            y = side["donor_mean_summary"][area or "contrasts"].get(NAME.get(k, k))
            if y is None:                       # best shift minus mean: not in the checker's summary, rebuilt here
                v = {s: math.fsum(contrast(s, x, d, k) for d in mates[s]) / 4 for s in SEEDS}
                y = {"median": statistics.median(v.values()), "min": min(v.values()), "max": max(v.values()),
                     "group_median": {g: statistics.median(v[s] for s in q) for g, q in GROUP.items()},
                     "above_p": sum(t > P for t in v.values()), "below_minus_p": sum(t < -P for t in v.values()),
                     "positive": sum(t > EPS for t in v.values()), "negative": sum(t < -EPS for t in v.values()),
                     "unresolved": sum(abs(t) <= EPS for t in v.values())}
            for n in ("median", "min", "max", "above_p", "below_minus_p", "positive", "negative", "unresolved"):
                same("summaries", (x, area, k, n), z[n], y[n])
            for g in GROUP:
                same("summaries", (x, area, k, g), z["group_medians"][g], y["group_median"][g])
            if "mean" in z:
                same("summaries", (x, area, k, "mean"), z["mean"], math.fsum(v.values()) / 15)
    for k, z in S["pair_signs"][x].items():
        v = [contrast(s, x, d, k) for s in SEEDS for d in mates[s]]
        same("reading counts", (x, k), z, {"positive": sum(t > EPS for t in v), "negative": sum(t < -EPS for t in v),
             "above_p": sum(t > P for t in v), "at_least_minus_p": sum(t >= -P for t in v), "of": 60})
    for n, y in (("own_values", "own_values"), ("fixed_values", "fixed_ladder")):
        for k, z in (("retained", "retained"), ("gained", "gained"), ("lost", "lost"), ("still_missed", "neither")):
            same("transitions", (x, n, k), S["transitions"][x][n][k], side["transitions"][y][z])
    f, g = S["forecast"][x], I["score"]["forecast"][x]
    same("forecast", (x, "MAE"), f["MAE"], g["mae"]); same("forecast", (x, "zero"), f["MAE_zero"], g["mae_of_zero"])
    same("forecast", (x, "signs"), (f["sign_hits"], f["pass"]), (g["signs_correct"], g["pass"]))
p, q = S["primary"], I["score"]["primary"]
same("primary", "Y", (p["count"], p["groups"], p["seeds"], p["pass"], p["verdict"]),
     (q["count"], q["by_group"], q["seeds"], q["pass"], "not_supported"))
same("primary", "secondary", S["secondary_forecast"]["pass"], I["score"]["forecast"]["Y"]["pass"])

# stream and report
stream = [json.loads(t) for t in a.stream.read_text().splitlines()]
same("stream", "750 rows equal raw.json in order", stream == raw["rows"], True)
for flag, want in (("--check", None), ("--tables", None)):
    r = subprocess.run([sys.executable, "-B", str(D / "score.py"), flag], capture_output=True, text=True)
    same("runner scorer", flag, r.returncode, 0)
    if flag == "--tables":
        lines = [t for t in r.stdout.splitlines() if t.strip()]
        have = collections.Counter((D / "REPORT.md").read_text().splitlines())
        lost = [t for t in lines if not have[t]]
        same("report tables", f"{len(lines)} generated lines present", lost, [])
        same("report tables", "one block", r.stdout.strip() in (D / "REPORT.md").read_text(), True)

# decisions in exact rational arithmetic, straight from the raw rows
F, edge, exact = Fraction, [], {}
for s in SEEDS:
    for x in "XY":
        for d in mates[s]:
            h, m, b = (F(rows[s, x, e, k]["fraction"]) for e, k in ((d, "H"), (d, "mean"), (None, "blind")))
            avg, t = sum(F(rows[s, x, d, k]["fraction"]) for k in "NESW") / 4, F(prior[s, x, "real_H"]["fraction"])
            gaps = {"J": min(h - avg, h - m, h - b) - F(P), "native": h - t + F(P), "mean": F(P) - (avg - m)}
            ok = gaps["J"] > 0 and gaps["native"] >= 0 and gaps["mean"] >= 0
            exact[s, x, d] = ok
            same("exact arithmetic decisions", (s, x, d), ok, pairs[s, x, d]["parts"]["joint"])
            edge += [(float(abs(g)), k, s, x, d) for k, g in gaps.items()]
edge.sort()

# statements in the report text, recomputed
Y = {k[0::2]: v for k, v in pairs.items() if k[1] == "Y"}
win = {k: v["parts"]["joint"] for k, v in Y.items()}
c = lambda s, d, k: Y[s, d]["contrasts"][k]
fails = [k for k in Y if not win[k]]
alike = (51, 52, 54)
facts = {
    "passes_by_group": {g: sum(win[s, d] for s in v for d in mates[s]) for g, v in GROUP.items()},
    "reversal_failures": sum(k[0] <= 55 for k in fails),
    "reversal_failures_missing_part_1": sum(k[0] <= 55 and not Y[k]["parts"]["J_above_p"] for k in fails),
    "reversal_failures_missing_part_2": sum(k[0] <= 55 and not Y[k]["parts"]["no_worse_than_real"] for k in fails),
    "J_set_by_mean_signal": sum(c(*k, "J") == c(*k, "A0_minus_M") for k in Y),
    "J_set_by_average_shift": [k for k in Y if c(*k, "J") == c(*k, "A0_minus_average_shift")],
    "J_set_by_blind": [k for k in Y if c(*k, "J") == c(*k, "A0_minus_B")],
    "53_55_A0_minus_M": {f"{s}<-{d}": c(s, d, "A0_minus_M") for s in (53, 55) for d in mates[s]},
    "53_55_A0_minus_average_shift": {f"{s}<-{d}": c(s, d, "A0_minus_average_shift") for s in (53, 55) for d in mates[s]},
    "average_shift_beats_aligned": [k for k in Y if c(*k, "A0_minus_average_shift") < 0],
    "pulse_failures": {f"{s}<-{d}": [int(Y[s, d]["parts"][k]) for k in PART] for s, d in fails if 56 <= s <= 60},
    "pulse_donor_means": {d: Y[56 if d != 56 else 57, d]["donor_mean"] for d in GROUP["pulse"]},
    "among_51_52_54": [sum(win[s, d] for s in alike for d in alike if s != d), sum(win[s, d] for s in alike for d in (53, 55))],
    "near_own_readings": sum(c(*k, "A0_minus_O") >= -P for k in Y),
    "X_readings_passing": sum(v["parts"]["joint"] for k, v in pairs.items() if k[1] == "X"),
    "X_sensed_rows_not_below_blind": sum(r["fraction"] >= rows[k[0], "X", None, "blind"]["fraction"]
                                         for k, r in rows.items() if k[1] == "X" and k[3] != "blind"),
    "Y_median_gap": statistics.median(v["sorted_gap"] for v in Y.values()),
    "Y_recipient_food_correlation": statistics.median(v["cue_food_correlation"]["H"] for v in Y.values()),
    "largest_mass_error": max(max(r["mass_drift"], r["arrival_drift"]) for r in raw["rows"]),
    "largest_split_error": max(abs(r["packing"] + r["overlap"] - r["fraction"]) for r in raw["rows"]),
    "blind_equal_to_earlier": sum(r["fraction"] == prior[k[0], k[1], "blind"]["fraction"] and
                                  r["arrival_sha256"] == prior[k[0], k[1], "blind"]["arrival_sha256"]
                                  for k, r in rows.items() if k[3] == "blind"),
    "closest_rule_edges_all": edge[:4], "closest_rule_edges_Y": [e for e in edge if e[3] == "Y"][:4],
}
# donor by recipient: is the count driven by some donors, and would an average have hidden it?
mean_rule = {}
for s in SEEDS:
    m = recips[s, "Y"]["donor_means"]
    mean_rule[s] = {"J_from_mean_contrasts": min(m[k] for k in ("A0_minus_average_shift", "A0_minus_M", "A0_minus_B")),
                    "mean_of_J": m["J"], "count": recips[s, "Y"]["passes"]["joint"]}
    mean_rule[s]["pass"] = (mean_rule[s]["J_from_mean_contrasts"] > P and m["A0_minus_T"] >= -P and m["average_shift_minus_M"] <= P)
short = {s: 3 - sum(win[s, d] for d in mates[s]) for s in GROUP["reversal"]}
interaction = {
    "matrix_Y_recipient_rows": {str(s): {str(d): int(win[s, d]) for d in mates[s]} for s in SEEDS},
    "passes_as_donor_of_4": {d: sum(win[s, d] for s in mates[d]) for d in SEEDS},
    "passes_as_recipient_of_4": {s: sum(win[s, d] for d in mates[s]) for s in SEEDS},
    "one_way_pairs": [[s, d] for s in SEEDS for d in mates[s] if win[s, d] and not win[d, s]],
    "donor_average_rule_not_registered": mean_rule,
    "donor_average_would_pass": [s for s in SEEDS if mean_rule[s]["pass"]],
    "reading_flips_needed_for_reversal_3_of_5": sum(sorted(max(0, v) for v in short.values())[:3]),
    "reversal_failures_margin_to_J_threshold": {f"{s}<-{d}": c(s, d, "J") - P for s, d in fails if s <= 55},
}
out = {"mismatches": bad, "areas": stat, "checked": sum(v["checked"] for v in stat.values()),
       "report_statements": facts, "donor_by_recipient": interaction}
with open(a.out, "x") as f:
    json.dump(out, f, indent=1, default=str)
    f.write("\n")
for k, v in stat.items():
    print(f"{k}: checked {v['checked']}, equal {v['bitwise_equal']}, largest difference {v['largest_abs_difference']:.3g}, mismatches {v['mismatches']}")
print("total", out["checked"], "mismatches", len(bad))
for t in bad[:40]:
    print("MISMATCH", t)
print(json.dumps({**facts, **interaction}, default=str))
sys.exit(bool(bad))
