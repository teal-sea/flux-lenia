"""Compare the independent checker's output with the scaled-donor study's raw rows, score, stream and report.

    python3 -B compare.py --repo /absolute/root --independent /path.json --stream /path.jsonl --out /new/path.json

Standard library and Git only. Reads files and runs the study's own score.py twice; writes only --out.
Three sources are compared: the independent JSON, the study's score.json, and decisions recomputed here from
the two raw files in exact rational arithmetic. No expected verdict is built in. Meal numbers may differ by
1e-15, map correlations and food gaps by 1e-12 (different formulas). Every mismatch is kept.
Exit 0: no mismatch. 1: some. 2: usage.
"""
import argparse, collections, hashlib, json, math, statistics, subprocess, sys
from fractions import Fraction as Fr
from pathlib import Path

P, EPS, SEEDS = 1e-6, 1e-12, list(range(51, 66))
GROUP = {"reversal": SEEDS[:5], "pulse": SEEDS[5:10], "density": SEEDS[10:]}
MATES = {s: [d for g in GROUP.values() if s in g for d in g if d != s] for s in SEEDS}
WHERE = {"N": "north", "E": "east", "S": "south", "W": "west"}
STATES = ("still_passing", "lost", "rescued", "still_failing")
# study name -> checker name
NAME = {"A0_minus_average_shift": "A0_minus_shift_average", "average_shift_minus_M": "shift_average_minus_M",
        "average_shift_minus_B": "shift_average_minus_B", "alignment_gain_minus_own": "spatial_gain_minus_own"}
CHANGE = {"H": "A0", "mean": "M", "blind": "B", "average_shift": "shift_average", **{k: f"shift_{v}" for k, v in WHERE.items()}}
PART = {"J_above_p": "J_above_p", "no_worse_than_real": "within_p_of_native",
        "shift_no_better_than_mean": "shift_average_not_above_mean"}
LEVEL = {"joint": "joint", **PART, "aligned_above_real": "above_native_by_p", "near_own": "not_more_than_p_below_own",
         "beats_best_shift": "above_best_shift", "joint_and_near_own": "joint_and_not_more_than_p_below_own"}
SUBSET = {"own_values_passed": "own_values_passed", "own_values_failed": "own_values_failed",
          "reversal_51_52_54": "recipients_51_52_54", "reversal_53_55": "recipients_53_55",
          "donor_56_to_57_60": "donor_56_to_57_58_59_60", "recipient_56": "recipient_56"}
sha = lambda b: hashlib.sha256(b).hexdigest()


def load(repo, independent, stream) -> dict:
    """Everything as bytes or parsed objects, so that tests can alter a copy in memory."""
    D = repo / "study/scaled_donor"
    git = lambda *c: subprocess.run(["git", "-c", "core.packedGitWindowSize=16m", "-c", "core.packedGitLimit=64m", *c],
                                    cwd=repo, capture_output=True, text=True, check=True).stdout.strip()
    raw, frozen, score, unscaled, body = ((repo / "study" / p).read_bytes() for p in (
        "scaled_donor/results/raw.json", "scaled_donor/frozen/predictions.json", "scaled_donor/results/score.json",
        "donor_mirror/results/raw.json", "body_mirror/results/raw.json"))
    runs = {f: subprocess.run([sys.executable, "-B", str(D / "score.py"), f], capture_output=True, text=True)
            for f in ("--check", "--tables")}
    return {"head": git("rev-parse", "HEAD"), "dirty": git("status", "--porcelain", "--untracked-files=all"),
            "sha": {"raw": sha(raw), "frozen": sha(frozen), "unscaled": sha(unscaled), "body": sha(body)},
            "raw": json.loads(raw), "frozen": json.loads(frozen), "score": json.loads(score),
            "unscaled": json.loads(unscaled)["rows"], "body": json.loads(body)["rows"],
            "independent": json.loads(independent.read_bytes()),
            "stream": [json.loads(t) for t in stream.read_text().splitlines()],
            "report": (D / "REPORT.md").read_text(), "check_exit": runs["--check"].returncode,
            "tables_exit": runs["--tables"].returncode, "tables": runs["--tables"].stdout}


def compare(D) -> dict:
    stat, bad = {}, []

    def same(area, where, x, y, tol=1e-15):
        s = stat.setdefault(area, {"checked": 0, "equal": 0, "largest_abs_difference": 0.0, "mismatches": 0})
        s["checked"] += 1
        num = lambda v: type(v) in (int, float)
        if num(x) and num(y) and float in (type(x), type(y)):
            d = abs(x - y)
            s["largest_abs_difference"], ok = max(s["largest_abs_difference"], d), d <= tol
        else:
            ok = x == y
        s["equal"] += x == y
        if not ok:
            s["mismatches"] += 1
            bad.append([area, str(where), x, y])

    raw, S, I = D["raw"], D["score"], D["independent"]
    Q = I["score"]
    key = lambda r: (r["seed"], r["side"], r["donor"], r["arm"])
    rows, preds = {key(r): r for r in raw["rows"]}, {key(r): r for r in D["frozen"]["rows"]}
    old, body = {key(r): r for r in D["unscaled"]}, {(r["seed"], r["side"], r["arm"]): r for r in D["body"]}

    # identity
    for n, x, y in (("head", D["head"], I["provenance"]["head"]), ("clean", D["dirty"], ""),
                    ("raw", D["sha"]["raw"], I["raw_sha256"]), ("raw in score", D["sha"]["raw"], S["raw_sha256"]),
                    ("frozen", D["sha"]["frozen"], I["predictions_sha256"]),
                    ("frozen in raw", D["sha"]["frozen"], raw["predictions_sha256"]),
                    ("frozen in score", D["sha"]["frozen"], S["predictions_sha256"]),
                    ("freeze commit", raw["freeze_commit"], I["provenance"]["freeze_commit"]),
                    ("protocol commit", D["frozen"]["protocol_commit"], I["provenance"]["protocol_commit"]),
                    ("unscaled raw", D["sha"]["unscaled"], "a502e4d8a7c94c70b9a1f25f090705b7725b27b2f420e5d280fafdcff8f0634e"),
                    ("body mirror raw", D["sha"]["body"], "2df321cc16a26bef56f242e1c17a19bcbd49c6784dabd1d47e1e2ad8df21966e"),
                    ("independent valid", [I["valid"], I["failures"]], [True, {}]),
                    ("score valid", [S["valid"], S["failed_gates"]], [True, []]),
                    ("stream equals raw rows in order", D["stream"] == raw["rows"], True)):
        same("identity", n, x, y)
    pairs = {(q["seed"], q["side"], q["donor"]): q for q in S["pairs"]}
    recips = {(q["seed"], q["side"]): q for q in S["recipients"]}
    same("identity", "coverage", [len(rows), len(preds), len(old), len(pairs), len(recips)], [750, 750, 750, 120, 30])
    ind = lambda s, x, d: Q["sides"][x]["per_recipient"][str(s)]["donors"][str(d)]
    two = lambda s, x, d: Q["paired"][x]["per_pair"][f"{s}<-{d}"]

    def con(v, k):
        """A contrast by its study name out of a checker reading."""
        if k == "best_shift_minus_M":
            return max(v["levels"][m] for m in "NESW") - v["levels"]["M"]
        return v["contrasts"][NAME.get(k, k)]

    # exact decisions from the two raw files
    def exact(table, s, x, d):
        q = lambda e, m: Fr(table[s, x, e, m]["fraction"])
        h, m, b, t = q(d, "H"), q(d, "mean"), q(None, "blind"), Fr(body[s, x, "real_H"]["fraction"])
        avg, p = sum(q(d, k) for k in "NESW") / 4, Fr(P)
        edge = {"J": min(h - avg, h - m, h - b) - p, "real map": h - t + p, "average shift over mean": p - (avg - m)}
        failed = [n for n, v in (("average shift", h - avg), ("mean", h - m), ("blind", h - b)) if not v > p]
        failed += ["real"] * (not edge["real map"] >= 0) + ["shift over mean"] * (not edge["average shift over mean"] >= 0)
        return not failed, failed, edge

    now, then, edges = {}, {}, []
    for w in pairs:
        (now[w], fail, edge), (then[w], fail_old, _) = exact(rows, *w), exact(old, *w)
        q, v = pairs[w], two(*w)
        kind = STATES[(0 if now[w] else 1) if then[w] else (2 if now[w] else 3)]
        edges += [(float(abs(e)), n, *w) for n, e in edge.items()]
        same("exact decisions", (w, "scaled"), [q["parts"]["joint"], ind(*w)["pass"]], [now[w]] * 2)
        same("exact decisions", (w, "unscaled"), [q["unscaled"]["parts"]["joint"], v["before"]["pass"]], [then[w]] * 2)
        same("exact decisions", (w, "transition"), [q["transition"], v["outcome"]], [kind] * 2)
        same("failure reasons", (w, "scaled"), q["failed"], fail)
        same("failure reasons", (w, "unscaled"), q["unscaled_failed"], fail_old)

    # every pair
    def quarter(table, s, x, d, f):
        return table[s, x, d, "H"][f] - math.fsum(table[s, x, d, m][f] for m in "NESW") / 4

    for w, q in pairs.items():
        s, x, d = w
        v, z, sig = ind(*w), two(*w), I["states"][f"{s}{x}"]["signal"][str(d)]
        for name, mine, theirs, table in (("scaled", v, q, rows), ("unscaled", z["before"], q["unscaled"], old)):
            for k, y in theirs["levels"].items():
                same(f"levels, {name}", (w, k), y, mine["levels"][{"H": "A0", "mean": "M", "blind": "B"}.get(k, k)])
                same(f"levels, {name}", (w, k, "raw"), y, table[s, x, None if k == "blind" else d, k]["fraction"])
            for k, y in theirs["contrasts"].items():
                same(f"contrasts, {name}", (w, k), y, con(mine, k))
            for k, y in PART.items():
                ok = v["conditions"][y] if name == "scaled" else y not in z["before"]["failed"]
                same("rule parts", (w, name, k), theirs["parts"][k], ok)
        for k, y in q["change"].items():
            c = z["change"]["fraction"]
            same("changes", (w, k), y, con(v, k) - con(z["before"], k) if k == "best_shift_minus_M"
                 else c[CHANGE.get(k, NAME.get(k, k))])
        for n in ("packing", "overlap"):
            for k, y in q[n].items():
                same("packing and overlap", (w, n, k), y, z["change"][n]["A0"] if k == "A0_minus_unscaled" else v[n][NAME.get(k, k)])
        same("forecast", w, q["predicted_A0_minus_average_shift"], quarter(preds, s, x, d, "pred"))
        for k, y in (("scale", "scale"), ("donor_total", "donor_total"), ("recipient_total", "recipient_total")):
            same("scales and totals", (w, k), q[k], sig[y], 0.0)
        for m in ("H", "N", "E", "S", "W", "mean"):
            same("scales and totals", (w, m, "rows"), [rows[(*w, m)]["scale"], preds[(*w, m)]["scale"]], [sig["scale"]] * 2)
        for k, y in (("sorted_gap", "sorted_gap_before"), ("scaled_gap", "sorted_gap_after")):
            same("gaps and correlations", (w, k), q[k], sig[y], 1e-12)
        for k, y in (("cue_body_correlation", "with_body"), ("cue_food_correlation", "with_recipient_food")):
            for m in "HNESW":
                same("gaps and correlations", (w, k, m), q[k][m], sig[y][m], 1e-12)

    # recipients
    avg4 = lambda get, s, x: math.fsum(get(s, x, d) for d in MATES[s]) / 4
    change = lambda k: lambda s, x, d: con(ind(s, x, d), k) - con(two(s, x, d)["before"], k) if k == "best_shift_minus_M" \
        else two(s, x, d)["change"]["fraction"][CHANGE.get(k, NAME.get(k, k))]
    part = lambda n, k: lambda s, x, d: two(s, x, d)["change"][n]["A0"] if k == "A0_minus_unscaled" else ind(s, x, d)[n][NAME.get(k, k)]
    for (s, x), r in recips.items():
        side, pr = Q["sides"][x], Q["paired"][x]
        for k, y in LEVEL.items():
            n = len(side["donor_level"][y]["donors"][str(s)])
            same("recipient counts", (s, x, k), [r["passes"][k], r["robust"][k]], [n, n >= 3])
        same("recipient counts", (s, x, "donors"), r["joint_donors"], [d for d in MATES[s] if now[s, x, d]])
        same("recipient counts", (s, x, "before"), [r["unscaled_passes"], r["passes"]["joint"]],
             [pr["recipients"]["passes_per_recipient"][str(s)][n] for n in ("before", "after")])
        same("recipient counts", (s, x, "before robust"), r["unscaled_robust"], sum(then[s, x, d] for d in MATES[s]) >= 3)
        for k, y in r["donor_means"].items():
            v = [con(ind(s, x, d), k) for d in MATES[s]]
            same("donor means", (s, x, k), y, math.fsum(v) / 4)
            same("donor ranges", (s, x, k), r["donor_range"][k], [min(v), max(v)])
        for k, y in r["change"].items():
            same("donor means", (s, x, "change", k), y, avg4(change(k), s, x))
        for n in ("packing", "overlap"):
            for k, y in r[n].items():
                same("donor means", (s, x, n, k), y, avg4(part(n, k), s, x))
        f = Q["forecast"][x]["per_seed"][str(s)]
        same("forecast", (s, x), r["predicted_A0_minus_average_shift"], f["predicted"])
        same("forecast", (s, x, "measured"), r["donor_means"]["A0_minus_average_shift"], f["measured"])
        c = ind(s, x, MATES[s][0])["contrasts"]
        same("recipient counts", (s, x, "real map helps"), r["real_map_helps"], c["T_minus_R"] > P and c["T_minus_B"] > P)
        for n, y in (("own_values", "own_values"), ("fixed_values", "fixed_ladder")):
            e = side["earlier"][y]["per_seed"][str(s)]
            same("earlier decisions", (s, x, n), r["earlier"][n]["joint"], e["pass"])
            for k, z in PART.items():
                same("earlier decisions", (s, x, n, k), r["earlier"][n][k], e["conditions"][z])
            for k, z in r["earlier"][n]["contrasts"].items():
                same("earlier decisions", (s, x, n, k), z, e["contrasts"][NAME.get(k, k)])

    # aggregates
    def summary(z, get, where, x):
        v = {s: avg4(get, s, x) for s in SEEDS}
        u = list(v.values())
        want = {"median": statistics.median(u), "min": min(u), "max": max(u), "mean": math.fsum(u) / 15,
                "group_medians": {g: statistics.median(v[s] for s in m) for g, m in GROUP.items()},
                "positive": sum(t > EPS for t in u), "negative": sum(t < -EPS for t in u),
                "unresolved": sum(abs(t) <= EPS for t in u), "above_p": sum(t > P for t in u), "below_minus_p": sum(t < -P for t in u)}
        for n, y in z.items():
            for g in (y if type(y) is dict else [None]):
                same("summaries", (where, n, g), y if g is None else y[g], want[n] if g is None else want[n][g])

    def group(z, y):
        return [z["count"], z["groups"], z["seeds"], z["pass"]], [y["count"], y["by_group"], y["seeds"], y["pass"]]

    trim = lambda t: {k: t[k] for k in STATES + ("before", "after")} | {"of": t.get("of", t.get("pairs"))}
    for x in "XY":
        side, pr, mine = Q["sides"][x], Q["paired"][x], S["paired"][x]
        agree = {k: side["donor_level"][y]["at_least_3_of_4"] for k, y in LEVEL.items()} | {"all_four": side["all_four"], "any_donor": side["any"]}
        for k, y in agree.items():
            same("group rules", (x, k), *group(S["rules"][x][k], y))
        same("group rules", (x, "real map helps"), S["rules"][x]["joint_and_real_map_helps"]["seeds"], side["robust"]["with_native_gain_seeds"])
        for n, y in (("unscaled", "before"), ("scaled", "after")):
            for k in ("any", "robust", "unanimous"):
                same("group rules", (x, n, k), *group(S["recipient_counts"][x][n][k], pr["recipients"][k][y]))
        tallies = [("all", mine["all"], pr["all"], lambda s, d: True)]
        tallies += [(g, mine["by_group"][g], pr["by_group"][g], lambda s, d, m=m: s in m) for g, m in GROUP.items()]
        for s0 in SEEDS:
            tallies += [(f"recipient {s0}", mine["by_recipient"][str(s0)], pr["by_recipient"][str(s0)], lambda s, d, z=s0: s == z),
                        (f"donor {s0}", mine["by_donor"][str(s0)], pr["by_donor"][str(s0)], lambda s, d, z=s0: d == z)]
        own = {s: side["earlier"]["own_values"]["per_seed"][str(s)]["pass"] for s in SEEDS}
        test = {"own_values_passed": lambda s, d: own[s], "own_values_failed": lambda s, d: not own[s],
                "reversal_51_52_54": lambda s, d: s in (51, 52, 54), "reversal_53_55": lambda s, d: s in (53, 55),
                "donor_56_to_57_60": lambda s, d: d == 56, "recipient_56": lambda s, d: s == 56}
        tallies += [(k, mine["subsets"][k], (pr | pr["named"])[y], test[k]) for k, y in SUBSET.items()]
        for name, a, b, keep in tallies:
            got = [(then[w], now[w]) for w in pairs if w[1] == x and keep(w[0], w[2])]
            n = dict(zip(STATES, (got.count(t) for t in ((True, True), (True, False), (False, True), (False, False)))))
            want = n | {"before": sum(t[0] for t in got), "after": sum(t[1] for t in got), "of": len(got)}
            same("paired counts", (x, name), [trim(a), trim(b)], [want, want])
        for k in ("rescued", "lost"):
            want = [[w[0], w[2]] for w in pairs if w[1] == x and (then[w], now[w]) == (k == "lost", k == "rescued")]
            same("paired counts", (x, k), [mine[f"{k}_pairs"], pr["lists"][k]], [want] * 2)
        t = mine["all"]
        same("paired counts", (x, "answer"), mine["answer"], {
            "rescued": t["rescued"], "of_failed": 60 - t["before"], "lost": t["lost"], "of_passed": t["before"], "net": t["rescued"] - t["lost"],
            "gross_majority_rescue": t["rescued"] >= 10, "net_majority_improvement": t["rescued"] - t["lost"] >= 10})
        if x == "Y":
            m = pr["majority"]
            same("paired counts", "majority", [mine["answer"][k] for k in ("rescued", "of_failed", "net", "gross_majority_rescue", "net_majority_improvement")],
                 [m[k] for k in ("rescued", "prior_failures", "net", "gross_rescue_at_least_10", "net_gain_at_least_10")])
        move = {"unscaled": {"retained": "kept", "gained": "gained", "lost": "lost", "still_missed": "neither"}}
        for k, z in S["recipient_transitions"][x].items():
            src = pr["recipients"]["robust"] if k == "unscaled" else side["transitions"][{"own_values": "own_values", "fixed_values": "fixed_ladder"}[k]]
            for n, y in z.items():
                same("recipient transitions", (x, k, n), y, src[move["unscaled"][n] if k == "unscaled" else {"still_missed": "neither"}.get(n, n)])
        for k, z in S["summaries"][x].items():
            if k in ("packing", "overlap"):
                for j, y in z.items():
                    summary(y, part(k, j), (x, k, j), x)
            else:
                summary(z, lambda s, x, d, k=k: con(ind(s, x, d), k), (x, k), x)
        for k, z in S["change_summaries"][x].items():
            summary(z, change(k), (x, "change", k), x)
        for k, z in S["pair_signs"][x].items():
            v = [con(ind(s, x, d), k) for s in SEEDS for d in MATES[s]]
            same("reading counts", (x, k), z, {"positive": sum(t > EPS for t in v), "negative": sum(t < -EPS for t in v),
                 "above_p": sum(t > P for t in v), "at_least_minus_p": sum(t >= -P for t in v), "of": 60})
        for g, z in S["food_gaps"][x].items():
            for k, y in (("scale", "scale"), ("sorted_gap", "sorted_gap_before"), ("scaled_gap", "sorted_gap_after")):
                for n in ("median", "min", "max"):
                    same("gaps and correlations", (x, g, k, n), z[k][n], I["signal_summary"][x][g][y][n], 1e-12)
        f, g = S["forecast"][x], Q["forecast"][x]
        same("forecast", (x, "error"), f["MAE"], g["mae"])
        same("forecast", (x, "zero"), f["MAE_zero"], g["mae_of_zero"])
        same("forecast", (x, "signs"), [f["sign_hits"], f["pass"]], [g["signs_correct"], g["pass"]])
        same("decision edges", (x, "closest"), S["closest_edge"][x], min(e[0] for e in edges if e[3] == x))
    p, q = S["primary"], Q["primary"]
    same("primary", "rule", *group(p, q))
    same("primary", "verdict", p["verdict"], "supported" if q["pass"] else "not_supported")
    same("primary", "secondary", S["secondary_forecast"]["pass"], Q["forecast"]["Y"]["pass"])
    same("primary", "exact arithmetic changes nothing", Q["decisions_that_change_in_exact_arithmetic"], [])
    same("primary", "rebuilt meals change nothing", I["rebuilt_meals_give_the_same_decisions"], True)

    # report tables: against --tables, and the pair tables again from the independent numbers
    level = lambda text: [t.lstrip("#") if t.startswith("#") else t for t in text.strip().splitlines()]
    want, have = level(D["tables"]), level(D["report"])
    same("report tables", "score.py exits", [D["check_exit"], D["tables_exit"]], [0, 0])
    same("report tables", "generated block ends the report", bool(want) and have[-len(want):] == want, True)
    count = collections.Counter(have)
    pp = lambda v: f"{100 * v:+.6f}"
    short = lambda v: ", ".join(v) or "none"
    word = {"still_passing": "still passing", "lost": "**lost**", "rescued": "**rescued**", "still_failing": "still failing"}
    for (s, x, d) in pairs:
        v, z = ind(s, x, d), two(s, x, d)
        c, b, a = v["contrasts"], z["before"], z["change"]["fraction"]
        line = [s, d, f"{I['states'][f'{s}{x}']['signal'][str(d)]['scale']:.6f}", short(exact(old, s, x, d)[1]), short(exact(rows, s, x, d)[1]),
                word[z["outcome"]], pp(b["contrasts"]["J"]), pp(c["J"]), *(pp(a[k]) for k in ("A0", "M", "A0_minus_M", "shift_average"))]
        other = [s, d, f"{100 * v['levels']['A0']:.6f}", *(pp(c[k]) for k in (
            "A0_minus_shift_average", "A0_minus_M", "A0_minus_B", "A0_minus_T", "A0_minus_O", "shift_average_minus_M", "A0_minus_best_shift",
            "A0_minus_shift_north", "A0_minus_shift_east", "A0_minus_shift_south", "A0_minus_shift_west"))]
        for n, t in (("transition row", line), ("contrast row", other)):
            t = "| " + " | ".join(map(str, t)) + " |"
            same("report tables", (s, x, d, n, t), count[t] >= 1, True)

    # numbers in the report's text
    Y = [w for w in pairs if w[1] == "Y"]
    C = lambda w, k: two(*w)["change"]["fraction"][k]
    res = [w for w in Y if now[w] and not then[w]]
    fails = [w for w in Y if not now[w]]
    gap = lambda w, k: I["states"][f"{w[0]}{w[1]}"]["signal"][str(w[2])][k]
    near = lambda v: v["contrasts"]["A0_minus_O"] >= -P
    mean_of = lambda n, k: [avg4(part(n, k), s, "Y") for s in SEEDS]
    J = lambda w: ind(*w)["contrasts"]["J"]
    rev, pul = [w for w in res if w[0] <= 55], [w for w in res if w[0] > 55]
    med = lambda g, k: statistics.median(gap(w, k) for w in Y if w[0] in GROUP[g])
    claims = [
        ("It rescued 6 of the 19 failed swaps and broke none of the 41 that worked.",
         [len(res), 60 - sum(then[w] for w in Y), sum(then[w] and not now[w] for w in Y), sum(then[w] for w in Y)] == [6, 19, 0, 41]),
        ("12 of 15 recipients now pass with at least 3 of 4 donors", q["count"] == 12 and q["by_group"] == {"reversal": 2, "pulse": 5, "density": 5}),
        ("They clear the floor by 0.000010 to 0.000036 pp.", [f"{100 * (f(J(w) for w in rev) - P):.6f}" for f in (min, max)] == ["0.000010", "0.000036"]),
        ("In these the aligned cue gained and its mean signal fell.", all(C(w, "A0") > 0 > C(w, "M") for w in rev)),
        ("In 59 they still trail the real map, by 0.000124 pp, less than the 0.000202 before.",
         [pp(ind(59, "Y", 56)["contrasts"]["A0_minus_T"]), pp(two(59, "Y", 56)["before"]["contrasts"]["A0_minus_T"])] == ["-0.000124", "-0.000202"]),
        ("Every one still misses both the mean signal and the real map comparison.",
         all({"mean", "real"} <= set(exact(rows, *w)[1]) & set(exact(old, *w)[1]) for w in fails if w[0] in (53, 55))),
        ("In 55, two pairs now also miss the comparison with the average shift.",
         sum("average shift" in exact(rows, *w)[1] and "average shift" not in exact(old, *w)[1] for w in fails if w[0] == 55) == 2),
        ("51 with 54, 52 with 53, 52 with 54, 54 with 53, and 59 with 56",
         [(w[0], w[2]) for w in fails if w[0] not in (53, 55)] == [(51, 54), (52, 53), (52, 54), (54, 53), (59, 56)]),
        ("donor 54's total was already within 3% of the recipient's", all(abs(gap((s, "Y", 54), "scale") - 1) < .03 for s in (51, 52))),
        ("The number with at least one passing donor stayed at 13 of 15; those with all four rose from 6 to 9.",
         [Q["paired"]["Y"]["recipients"][k][n]["count"] for k in ("any", "unanimous") for n in ("before", "after")] == [13, 13, 6, 9]),
        ("The aligned result rose in 46 of 60 pairs, and aligned minus mean signal in 50 of 60.",
         [sum(C(w, k) > EPS for w in Y) for k in ("A0", "A0_minus_M")] == [46, 50]),
        ("On donor averages the latter rose in 15 of 15 recipients, by a median of only 0.000025 pp.",
         (lambda v: min(v) > 0 and pp(statistics.median(v)) == "+0.000025")([avg4(change("A0_minus_M"), s, "Y") for s in SEEDS])),
        ("in 49 of 60 pairs, up from 43.", [sum(near(ind(*w)) for w in Y), sum(near(two(*w)["before"]) for w in Y)] == [49, 43]),
        ("with at least 3 donors in 9 of 15 recipients, up from 6.",
         [sum(sum(t[s, "Y", d] and near(v(s, "Y", d)) for d in MATES[s]) >= 3 for s in SEEDS)
          for t, v in ((now, ind), (then, lambda *w: two(*w)["before"]))] == [9, 6]),
        ("fell from 0.0052 to 0.0018 in reversal, 0.0011 to 0.0005 in pulse and 0.0007 to 0.0005 in density.",
         [f"{med(g, k):.4f}" for g in GROUP for k in ("sorted_gap_before", "sorted_gap_after")] == ["0.0052", "0.0018", "0.0011", "0.0005", "0.0007", "0.0005"]),
        ("It rose slightly in 4 of 60 pairs, including 52 with 54.",
         (lambda v: len(v) == 4 and (52, "Y", 54) in v)([w for w in Y if gap(w, "sorted_gap_after") > gap(w, "sorted_gap_before")])),
        ("In the three reversal rescues packing rose and overlap with food fell; in the three pulse rescues it was the other way round.",
         len(rev) == len(pul) == 3 and all(k * two(*w)["change"][n]["A0"] > 0 for v, a, b in ((rev, 1, -1), (pul, -1, 1)) for w in v
                                          for k, n in ((a, "packing"), (b, "overlap")))),
        ("On donor averages packing rose in 9 of 15 recipients, overlap with food in 8.",
         [sum(v > EPS for v in mean_of(n, "A0_minus_unscaled")) for n in ("packing", "overlap")] == [9, 8]),
        ("overlap favors the aligned cue in 15 of 15 and packing splits 7 to 8.",
         [sum(v > EPS for v in mean_of(n, "A0_minus_T")) for n in ("overlap", "packing")] == [15, 7]),
        ("The aligned cue lost to blind in all 60. Scaling lowered the aligned result on the donor average in 10 of 15.",
         all(ind(*w)["contrasts"]["A0_minus_B"] < 0 for w in pairs if w[1] == "X") and sum(avg4(change("H"), s, "X") < 0 for s in SEEDS) == 10),
        ("median correlation +0.827 over Y pairs", f"{statistics.median(gap(w, 'with_recipient_food')['H'] for w in Y):+.3f}" == "+0.827"),
        ("Largest relative mass error 4.1e-16; packing + overlap = meal within 3.5e-18.",
         [f"{max(max(r['mass_drift'], r['arrival_drift']) for r in raw['rows']):.1e}",
          f"{max(abs(r['packing'] + r['overlap'] - r['fraction']) for r in raw['rows']):.1e}"] == ["4.1e-16", "3.5e-18"]),
        ("No Y reading was closer than 5.4e-6 pp to an edge of the rule.", 5.4e-6 <= 100 * min(e[0] for e in edges if e[3] == "Y") < 5.5e-6)]
    flat = " ".join(D["report"].split())
    for text, true in claims:
        same("report text", text, [text in flat, bool(true)], [True, True])

    edges.sort()
    worse = [w for w in Y if C(w, "J") < -EPS]
    facts = {"closest_edges_Y": [e for e in edges if e[3] == "Y"][:6], "closest_edges_X": [e for e in edges if e[3] == "X"][:2],
             "pairs_where_J_fell_Y": [[w[0], w[2], C(w, "J")] for w in worse],
             "recipients_where_mean_aligned_minus_average_shift_fell_Y": [[s, avg4(change("A0_minus_average_shift"), s, "Y")] for s in SEEDS
                                                                       if avg4(change("A0_minus_average_shift"), s, "Y") < -EPS],
             "J_minus_p_still_failing_Y": sorted([[J(w) - P, w[0], w[2]] for w in fails], reverse=True),
             "real_map_margin_still_failing_Y": sorted([[ind(*w)["contrasts"]["A0_minus_T"] + P, w[0], w[2]] for w in fails], reverse=True),
             "rescued_gap_before_after": [[w[0], w[2], gap(w, "sorted_gap_before"), gap(w, "sorted_gap_after")] for w in res],
             "matrix_Y": {str(s): {str(d): f"{int(then[s, 'Y', d])}{int(now[s, 'Y', d])}" for d in MATES[s]} for s in SEEDS}}
    return {"schema": "scaled-donor-comparison/1", "commit": D["head"], "mismatches": bad, "areas": stat,
            "checked": sum(v["checked"] for v in stat.values()), "facts": facts}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    for n in ("repo", "independent", "stream", "out"):
        ap.add_argument("--" + n, required=True, type=Path)
    a = ap.parse_args()
    if a.out.exists() or a.out.resolve().is_relative_to(a.repo.resolve()):
        print("the output must be a new file outside the repository", file=sys.stderr)
        return 2
    out = compare(load(a.repo.resolve(), a.independent, a.stream))
    with open(a.out, "x") as f:
        f.write(json.dumps(out, indent=1, sort_keys=True) + "\n")
    for k, v in out["areas"].items():
        print(f"{k}: checked {v['checked']}, equal {v['equal']}, largest difference {v['largest_abs_difference']:.3g}, mismatches {v['mismatches']}")
    print("total", out["checked"], "mismatches", len(out["mismatches"]))
    for t in out["mismatches"][:40]:
        print("MISMATCH", str(t)[:400])
    print(json.dumps(out["facts"]))
    return int(bool(out["mismatches"]))


if __name__ == "__main__":
    sys.exit(main())
