"""Compare the independent checker's output with the donor-total study's raw rows, score, stream and report.

    python3 -B compare.py --repo /absolute/root --independent /path.json --stream /path.jsonl --out /new/path.json

Standard library and Git only. Reads files and runs the study's own score.py twice; writes only --out.
Three sources meet here: the independent JSON, the study's score.json, and decisions recomputed from the four
raw files in exact rational arithmetic. Every row of the generated tables is built again from the independent
numbers. Meal numbers may differ by 1e-15, map correlations and food gaps by 1e-12 (different formulas).
Exit 0: no mismatch. 1: some, listed. 2: usage. A known wrong sentence of the report is printed as REPORT ERROR
and does not count as a mismatch; the comparison fails if that sentence or its correction is not as described.
"""
import argparse, collections, hashlib, json, math, re, statistics, subprocess, sys
from fractions import Fraction as Fr
from pathlib import Path

P, EPS, SEEDS, CELLS = 1e-6, 1e-12, list(range(51, 66)), ("OO", "OD", "DD", "DO")
GROUP = {"reversal": SEEDS[:5], "pulse": SEEDS[5:10], "density": SEEDS[10:]}
MATES = {s: [d for g in GROUP.values() if s in g for d in g if d != s] for s in SEEDS}
SIX = [(51, 53), (52, 55), (54, 55), (57, 56), (58, 56), (60, 56)]
KINDS = ("still_passing", "lost", "gained", "still_failing")
PARTS = ("fraction", "packing", "overlap")
STORE = {"OO": ("body_mirror", "2df321cc16a26bef56f242e1c17a19bcbd49c6784dabd1d47e1e2ad8df21966e"), "OD": ("donor_total", None),
         "DD": ("donor_mirror", "a502e4d8a7c94c70b9a1f25f090705b7725b27b2f420e5d280fafdcff8f0634e"),
         "DO": ("scaled_donor", "e35cdb9008d576815a3c1d11a08dca23b71deb2d19efcc0a5c1a6bda4143c544")}
# study name -> checker name
LEVEL = {**{k: k for k in "HNESW"}, "mean": "M", "blind": "B", "average_shift": "shift_average"}
CON = {"A0_minus_average_shift": "H_minus_shift_average", "A0_minus_M": "H_minus_M", "A0_minus_B": "H_minus_B",
       "A0_minus_T": "H_minus_T", "average_shift_minus_M": "shift_average_minus_M", "average_shift_minus_B": "shift_average_minus_B",
       "M_minus_B": "M_minus_B", "J": "J", "A0_minus_best_shift": "H_minus_best_shift",
       **{f"A0_minus_shift_{w}": f"H_minus_shift_{w}" for w in ("north", "east", "south", "west")}}
RULE = {"average shift": "beats_shift_average", "mean": "beats_mean", "blind": "beats_blind", "real": "not_below_true",
        "shift over mean": "shift_average_not_above_mean"}
WAY = {"own": "D_own", "donor": "D_donor", "interaction": "interaction"}
AGAINST = {"average_shift": "shift_average", "mean": "mean", "real": "true", "OO": "own_values", "DD": "DD_H", "DO": "DO_H"}
LABEL = {"H": "aligned", "mean": "its mean signal", "average_shift": "average shift", "A0_minus_average_shift": "aligned - average shift",
         "A0_minus_M": "aligned - mean signal", "A0_minus_B": "aligned - blind", "A0_minus_T": "aligned - real map",
         "average_shift_minus_M": "average shift - mean signal", "J": "J", "A0_minus_best_shift": "aligned - best shift",
         "A0_minus_shift_west": "aligned - west shift"}
THREE = ("H", "A0_minus_average_shift", "A0_minus_M")
sha = lambda b: hashlib.sha256(b).hexdigest()
pp = lambda v: f"{100 * v:+.6f}"
line = lambda *c: "| " + " | ".join(map(str, c)) + " |"
arrow = lambda ks: ", ".join(f"{s}<-{d}" for s, d in ks) or "none"


def load(repo, independent, stream) -> dict:
    """Everything as parsed objects or text, so that tests can alter a copy in memory."""
    D = repo / "study/donor_total"
    git = lambda *c: subprocess.run(["git", "-c", "core.packedGitWindowSize=16m", "-c", "core.packedGitLimit=64m", *c],
                                    cwd=repo, capture_output=True, text=True, check=True).stdout.strip()
    raw = {c: (repo / f"study/{n}/results/raw.json").read_bytes() for c, (n, _) in STORE.items()}
    frozen, score = (D / "frozen/predictions.json").read_bytes(), (D / "results/score.json").read_bytes()
    runs = {f: subprocess.run([sys.executable, "-B", str(D / "score.py"), f], capture_output=True, text=True) for f in ("--check", "--tables")}
    return {"head": git("rev-parse", "HEAD"), "dirty": git("status", "--porcelain", "--untracked-files=all"),
            "sha": {**{c: sha(b) for c, b in raw.items()}, "frozen": sha(frozen)}, "raw": json.loads(raw["OD"]),
            "rows": {c: json.loads(b)["rows"] for c, b in raw.items()}, "frozen": json.loads(frozen), "score": json.loads(score),
            "independent": json.loads(independent.read_bytes()), "stream": [json.loads(t) for t in stream.read_text().splitlines()],
            "report": (D / "REPORT.md").read_text(), "check_exit": runs["--check"].returncode,
            "tables_exit": runs["--tables"].returncode, "tables": runs["--tables"].stdout}


def compare(D) -> dict:
    stat, bad = {}, []

    def same(area, where, x, y, tol=1e-15):
        s = stat.setdefault(area, {"checked": 0, "equal": 0, "largest_abs_difference": 0.0, "mismatches": 0})
        s["checked"] += 1
        num = lambda v: type(v) in (int, float)
        if num(x) and num(y) and float in (type(x), type(y)):
            s["largest_abs_difference"], ok = max(s["largest_abs_difference"], abs(x - y)), abs(x - y) <= tol
        else:
            ok = x == y
        s["equal"] += x == y
        if not ok:
            s["mismatches"] += 1
            bad.append([area, str(where), x, y])

    raw, S, I = D["raw"], D["score"], D["independent"]
    Q = I["score"]
    pairs = {(q["seed"], q["side"], q["donor"]): q for q in S["pairs"]}
    recips = {(q["seed"], q["side"]): q for q in S["recipients"]}
    W = [(s, x, d) for s in SEEDS for x in "XY" for d in MATES[s]]
    at = {c: {(r["seed"], r["side"], r.get("donor"), r["arm"]): r for r in t} for c, t in D["rows"].items()}
    preds = {(r["seed"], r["side"], r["donor"], r["arm"]): r for r in D["frozen"]["rows"]}

    def cellrow(c, s, x, d, a):
        if c == "OO":
            return at["OO"][s, x, None, a if a == "blind" else f"hist_{a}"]
        return at[c][s, x, None if a == "blind" else d, a]
    real = lambda s, x: at["OO"][s, x, None, "real_H"]

    # identity
    for n, x, y in (("head", D["head"], I["provenance"]["head"]), ("clean", D["dirty"], ""), ("raw", D["sha"]["OD"], I["raw_sha256"]),
                    ("raw in score", D["sha"]["OD"], S["raw_sha256"]), ("frozen", D["sha"]["frozen"], I["predictions_sha256"]),
                    ("frozen in raw", D["sha"]["frozen"], raw["predictions_sha256"]), ("frozen in score", D["sha"]["frozen"], S["predictions_sha256"]),
                    ("freeze commit", raw["freeze_commit"], I["provenance"]["freeze_commit"]), ("freeze in score", S["freeze_commit"], raw["freeze_commit"]),
                    ("protocol commit", D["frozen"]["protocol_commit"], I["provenance"]["protocol_commit"]),
                    *((f"{c} raw", D["sha"][c], v) for c, (_, v) in STORE.items() if v), ("independent valid", [I["valid"], I["failures"]], [True, {}]),
                    ("score valid", [S["valid"], S["failed_gates"]], [True, []]), ("stream equals raw rows in order", D["stream"] == raw["rows"], True),
                    ("coverage", [len(raw["rows"]), len(preds), len(recips), sorted(pairs)], [750, 750, 30, sorted(W)]),
                    ("study reconciliation", sorted(set(S["reconciliation"].values())), [True])):
        same("identity", n, x, y)
    ind = lambda s, x, d: Q["sides"][x]["per_pair"][f"{s}<-{d}"]

    def num(c, w, part, k):
        """One study quantity for one pair and cell, from the checker's levels or contrasts."""
        t = ind(*w)["cells"][c] if part == "fraction" else ind(*w)["cells"][c][part]
        if k in LEVEL:
            return t["levels"][LEVEL[k]]
        if k == "A0_minus_best_shift":
            return t["levels"]["H"] - max(t["levels"][m] for m in "NESW")
        return t["contrasts"][CON[k]]

    def eff(w, part, k, e):
        own, donor = num("OO", w, part, k) - num("OD", w, part, k), num("DO", w, part, k) - num("DD", w, part, k)
        return {"own": own, "donor": donor, "interaction": own - donor}[e]

    # decisions from the four raw files, exact rational arithmetic
    won, why, edge = {}, {}, {}
    for w in W:
        for c in CELLS:
            q = {a: Fr(cellrow(c, *w, a)["fraction"]) for a in ("H", "N", "E", "S", "W", "mean", "blind")}
            avg, p, t = sum(q[m] for m in "NESW") / 4, Fr(P), Fr(real(w[0], w[1])["fraction"])
            m = edge[c, w] = {"average shift": q["H"] - avg - p, "mean": q["H"] - q["mean"] - p, "blind": q["H"] - q["blind"] - p,
                              "real": q["H"] - t + p, "shift over mean": p - (avg - q["mean"])}
            why[c, w] = [k for k in ("average shift", "mean", "blind") if not m[k] > 0] + [k for k in ("real", "shift over mean") if not m[k] >= 0]
            won[c, w] = not why[c, w]
            a, b = pairs[w]["cells"][c], ind(*w)["cells"][c]
            same("exact decisions", (w, c), [a["joint"], b["pass"]], [won[c, w]] * 2)
            same("failure reasons", (w, c), [a["failed"], [k for k, y in RULE.items() if y in b["failed"]]], [why[c, w]] * 2)
            for k, y in RULE.items():
                same("margins", (w, c, k), a["margins"][k], b["margins"][y])
                same("margins", (w, c, k, "exact"), a["margins"][k], float(m[k]))
    kind = {w: KINDS[(0 if won["OD", w] else 1) if won["OO", w] else (2 if won["OD", w] else 3)] for w in W}

    def related(w):
        a, b = set(why["OD", w]), set(why["DD", w])
        return None if not a else "same" if a == b else "overlapping" if a & b else "different"

    # every pair
    for w in W:
        q, v, sig = pairs[w], ind(*w), I["states"][f"{w[0]}{w[1]}"]["signal"][str(w[2])]
        same("exact decisions", (w, "transition"), [q["transition"], v["outcome"]], [kind[w]] * 2)
        same("failure reasons", (w, "OD against DD"), q["OD_failures_against_DD"], related(w))
        if related(w) and why["DD", w]:
            same("failure reasons", (w, "OD against DD, checker"), v["failure_compared_with_DD"], related(w))
        same("exact decisions", (w, "target"), q["target"], w[1] == "Y" and (w[0], w[2]) in SIX)
        for part in PARTS:
            for c in CELLS:
                for k, y in (q["cells"][c]["values"] if part == "fraction" else q["split"][part][c]).items():
                    area = f"{'levels' if k in LEVEL else 'contrasts'}, {c}"
                    same(area, (w, part, k), y, num(c, w, part, k))
                    if k in LEVEL and k != "average_shift":
                        same(area, (w, part, k, "raw"), y, cellrow(c, *w, k)[part])
            for k, z in q["effects"][part].items():
                for e, y in z.items():
                    same("effects and interactions", (w, part, k, e), y, eff(w, part, k, e))
                    n = LEVEL.get(k, CON.get(k))
                    if n in v["effects"][part]:
                        same("effects and interactions", (w, part, k, e, "checker"), y, v["effects"][part][n][WAY[e]])
            for k, y in q["OD_H_against"][part].items():
                same("packing and overlap references", (w, part, k), y, v["OD_H_minus"][AGAINST[k]][part])
        f = lambda m: preds[(*w, m)]["pred"]  # noqa: B023
        same("forecast", w, q["predicted_A0_minus_average_shift"], f("H") - math.fsum(f(m) for m in "NESW") / 4)
        for k in ("scale", "donor_total", "recipient_total"):
            same("scales and totals", (w, k), q[k], sig[k], 0.0)
        same("scales and totals", (w, "DO scale"), q["DO_scale"], cellrow("DO", *w, "H")["scale"], 0.0)
        for m in ("H", "N", "E", "S", "W", "mean"):
            same("scales and totals", (w, m, "rows"), [cellrow("OD", *w, m)["scale"], preds[(*w, m)]["scale"]], [sig["scale"]] * 2)
        same("gaps and correlations", (w, "own gap"), q["own_gap"], sig["sorted_gap_OD_OO"], EPS)
        for k, y in (("cue_body_correlation", "with_body"), ("cue_food_correlation", "with_recipient_food")):
            for m in "HNESW":
                same("gaps and correlations", (w, k, m), q[k][m], sig[y][m], EPS)

    # donor means, then recipients
    mean4 = lambda get, s, x: math.fsum(get((s, x, d)) for d in MATES[s]) / 4
    gets = {("OD_values", k): (lambda w, k=k: num("OD", w, "fraction", k)) for k in (*LEVEL, *CON)}
    gets |= {("effects", n, k, e): (lambda w, n=n, k=k, e=e: eff(w, n, k, e)) for n in PARTS for k in (*LEVEL, *CON) for e in WAY
             if n == "fraction" or k != "J"}
    gets |= {("OD_H_against", n, k): (lambda w, n=n, k=k: ind(*w)["OD_H_minus"][AGAINST[k]][n]) for n in PARTS for k in AGAINST}

    def leaf(t, path):
        for k in path:
            t = t[k]
        return t
    by, sums = {}, {}
    for path, get in gets.items():
        for x in "XY":
            v = by[x, path] = {s: mean4(get, s, x) for s in SEEDS}
            for s in SEEDS:
                same("donor means", (s, x, path), leaf(recips[s, x], path), v[s])
            u = list(v.values())
            want = sums[x, path] = {
                "median": statistics.median(u), "min": min(u), "max": max(u), "mean": math.fsum(u) / 15,
                "group_medians": {g: statistics.median(v[s] for s in m) for g, m in GROUP.items()}, "positive": sum(t > EPS for t in u),
                "negative": sum(t < -EPS for t in u), "unresolved": sum(abs(t) <= EPS for t in u), "above_p": sum(t > P for t in u),
                "below_minus_p": sum(t < -P for t in u)}
            for n, y in leaf(S["summaries"][x], path).items():
                for g in (y if type(y) is dict else [None]):
                    same("summaries", (x, path, n, g), y if g is None else y[g], want[n] if g is None else want[n][g])
    count = {(c, s, x): sum(won[c, (s, x, d)] for d in MATES[s]) for c in CELLS for s in SEEDS for x in "XY"}
    panel = {}
    for x in "XY":
        side = Q["sides"][x]
        for s in SEEDS:
            n = {c: count[c, s, x] for c in CELLS}
            same("recipient counts", (s, x), [recips[s, x]["passes"], side["recipients"]["passes_per_recipient"][str(s)]], [n, n])
            same("recipient counts", (s, x, "donors"), recips[s, x]["OD_donors_passing"], [d for d in MATES[s] if won["OD", (s, x, d)]])
        for k, least in (("any", 1), ("robust", 3), ("unanimous", 4)):
            for c in CELLS:
                hit = [s for s in SEEDS if count[c, s, x] >= least]
                g = {n: len(set(hit) & set(m)) for n, m in GROUP.items()}
                want = panel[x, k, c] = [len(hit), g, hit, len(hit) >= 12 and min(g.values()) >= 3]
                a, b = S["recipient_counts"][x][c][k], side["recipients"][k][c]
                same("group rules", (x, k, c), [a[n] for n in ("count", "groups", "seeds", "pass")], want)
                same("group rules", (x, k, c, "checker"), [b[n] for n in ("count", "by_group", "seeds", "pass")], want)

    # OO to OD, by every partition
    Y = [w for w in W if w[1] == "Y"]
    short = lambda ws: [[w[0], w[2]] for w in ws]
    ok = [w for w in Y if won["OO", w]]
    six = [w for w in Y if (w[0], w[2]) in SIX]
    other = [w for w in ok if w not in six]
    cut = {"targets": six, "target_reversal": [w for w in six if w[0] <= 55], "target_pulse": [w for w in six if w[2] == 56],
           "other_eligible": other, "same_recipients_other_donors": [w for w in other if w[0] in {k[0] for k in SIX}],
           "DD_and_DO_passed": [w for w in other if won["DD", w] and won["DO", w]],
           "DD_and_DO_failed": [w for w in other if not won["DD", w] and not won["DO", w]],
           "recipient_59_donor_56": [w for w in other if (w[0], w[2]) == (59, 56)], "recipient_56": [w for w in other if w[0] == 56],
           "gained_ineligible": [w for w in Y if not won["OO", w]]}
    checker_cut = dict(zip(cut, ("targets", "targets_reversal", "targets_donor_56", "other_eligible", "other_eligible_same_recipients",
                                 "other_eligible_DD_and_DO_pass", "other_eligible_DD_and_DO_fail", "59_from_56", "recipient_56", "ineligible")))
    same("target identities", "DD fail to DO pass, all pass OO", [[(w[0], w[2]) for w in Y if won["DO", w] and not won["DD", w]], all(won["OO", w] for w in six)],
         [SIX, True])
    p, named = S["primary"], Q["sides"]["Y"]["transitions"]["named"]
    found = {}
    for n, ws in cut.items():
        want = "gained" if n == "gained_ineligible" else "lost"
        hit = found[n] = [w for w in ws if kind[w] == want]
        same("partitions", n, [p[n]["count"], p[n]["of"], p[n]["pairs"]], [len(hit), len(ws), short(hit)])
        c = named[checker_cut[n]]
        same("partitions", (n, "checker"), [c[want], c["pairs"], c[f"pairs_{want}"]], [len(hit), len(ws), short(hit)])
    k6, k46 = len(found["targets"]), len(found["other_eligible"])
    word = "all_six_recur" if k6 == 6 else "partial_recurrence" if k6 else "no_recurrence"
    same("primary", "verdict", [p["verdict"], p["all_six_supported"], p["loss_set_equals_the_six"]], [word, k6 == 6, k6 == 6 and not k46])
    same("primary", "checker", [Q["primary"]["lost"], Q["primary"]["all_six"], Q["primary"]["pairs_lost"], Q["specificity"]["collateral_lost"],
                                Q["specificity"]["pairs_lost"]], [k6, k6 == 6, short(found["targets"]), k46, short(found["other_eligible"])])
    same("primary", "exact arithmetic changes nothing", Q["decisions_that_change_in_exact_arithmetic"], [])
    same("primary", "rebuilt meals change nothing", [I["rebuilt_meals_give_the_same_decisions"], I["effect_signs_that_change_with_rebuilt_meals"]], [True, []])
    r = S["secondary_robustness"]
    same("primary", "secondary robustness", [r["count"], r["groups"], r["seeds"], r["pass"]], panel["Y", "robust", "OD"])
    same("primary", "secondary forecast", S["secondary_forecast"], S["forecast"]["Y"])

    def tally(ws):
        n = {k: sum(kind[w] == k for w in ws) for k in KINDS}
        return n | {"OO": n["still_passing"] + n["lost"], "OD": n["still_passing"] + n["gained"], "of": len(ws)}
    tallies, cross = {}, {}
    for x in "XY":
        X = [w for w in W if w[1] == x]
        a, b = S["transitions"][x], Q["sides"][x]["transitions"]
        every = [("all", X, a["all"], b["all"])] + [(g, [w for w in X if w[0] in m], a["by_group"][g], b["by_group"][g]) for g, m in GROUP.items()]
        for s in SEEDS:
            every += [(f"recipient {s}", [w for w in X if w[0] == s], a["by_recipient"][str(s)], b["by_recipient"][str(s)]),
                      (f"donor {s}", [w for w in X if w[2] == s], a["by_donor"][str(s)], b["by_donor"][str(s)])]
        for n, ws, t, u in every:
            want = tallies[x, n] = tally(ws)
            same("transitions", (x, n), [t, {k: u[k] for k in KINDS} | {"OO": u["OO_pass"], "OD": u["OD_pass"], "of": u["pairs"]}], [want] * 2)
        for k in ("lost", "gained"):
            same("transitions", (x, k), [a[f"{k}_pairs"], b["all"][f"pairs_{k}"]], [short(w for w in X if kind[w] == k)] * 2)
        for w in X:
            cross.setdefault(x, {}).setdefault(" ".join(f"{c}:{'pass' if won[c, w] else 'fail'}" for c in CELLS), []).append([w[0], w[2]])
        same("transitions", (x, "cross table"), S["cross_table"][x], cross[x])
        same("transitions", (x, "cross table, checker"), {k: v["pairs"] for k, v in Q["sides"][x]["cross_tab"].items()},
             {"".join(t.split(":")[1][0].upper() for t in k.split()): v for k, v in cross[x].items()})

    # signs and sizes of the two effects
    sets = {"Y": {"targets": six, "other_eligible": other, "ineligible": cut["gained_ineligible"], "all": Y}, "X": {"all": [w for w in W if w[1] == "X"]}}
    sign, agree = lambda v: (v > EPS) - (v < -EPS), {}
    for x, z in sets.items():
        same("concordance", (x, "sets"), sorted(S["concordance"][x]), sorted(z))
        for name, ws in z.items():
            for n in PARTS:
                for k, got in S["concordance"][x][name][n].items():
                    v = {e: [eff(w, n, k, e) for w in ws] for e in WAY}
                    t = [(sign(a), sign(b)) for a, b in zip(v["own"], v["donor"])]
                    want = agree[x, name, n, k] = {
                        "both_positive": t.count((1, 1)), "both_negative": t.count((-1, -1)), "opposite": sum(a * b < 0 for a, b in t),
                        "unresolved": sum(a * b == 0 for a, b in t), "of": len(ws),
                        **{e: {"median": statistics.median(u), "min": min(u), "max": max(u)} for e, u in v.items()}}
                    for i, y in want.items():
                        for j in (y if type(y) is dict else [None]):
                            same("concordance", (x, name, n, k, i, j), got[i] if j is None else got[i][j], y if j is None else y[j])
                    c = Q["sides"][x]["concordance"][name][n].get(LEVEL.get(k, CON.get(k)))
                    if c:
                        same("concordance", (x, name, n, k, "checker"), [c["both_up"], c["both_down"], c["opposite"], c["unresolved"]],
                             [want[i] for i in ("both_positive", "both_negative", "opposite", "unresolved")])
    for x in "XY":
        f, g = S["forecast"][x], Q["forecast"][x]
        act = by[x, ("OD_values", "A0_minus_average_shift")]
        pred = {s: mean4(lambda w: pairs[w]["predicted_A0_minus_average_shift"], s, x) for s in SEEDS}
        hit = sum(sign(act[s]) * sign(pred[s]) == 1 for s in SEEDS)
        err, zero = math.fsum(abs(act[s] - pred[s]) for s in SEEDS) / 15, math.fsum(abs(act[s]) for s in SEEDS) / 15
        for n, a, b, c in (("error", f["MAE"], g["mae"], err), ("zero", f["MAE_zero"], g["mae_of_zero"], zero)):
            same("forecast", (x, n), a, b)
            same("forecast", (x, n, "again"), a, c)
        same("forecast", (x, "signs"), [[f["sign_hits"], f["pass"]], [g["signs_correct"], g["pass"]]], [[hit, err < zero and hit >= 12]] * 2)
        for s in SEEDS:
            same("forecast", (s, x), recips[s, x]["predicted_A0_minus_average_shift"], g["per_seed"][str(s)]["predicted"])
        m, w, k = min((abs(m), w, k) for w in W if w[1] == x for k, m in edge["OD", w].items())
        e = S["closest_OD_edge"][x]
        same("decision edges", (x, "which"), e[1:], [w[0], w[2], k])
        same("decision edges", (x, "distance"), e[0], float(m))
    tight = (52, "Y", 55)
    same("decision edges", "52<-55 against its mean signal, exact and rebuilt", [edge["OD", tight]["mean"] > 0, ind(*tight)["cells"]["OD"]["nearest_edge"]],
         [True, "beats_mean"])
    seen = {}
    for q in raw["rows"]:
        for h in ("cue_sha256", "features_sha256", "displacement_sha256", "arrival_sha256"):
            if q[h] is not None and (h != "cue_sha256" or q["arm"] != "mean"):
                seen.setdefault((h, q["seed"], q["side"], q[h]), []).append(q["arm"])
    same("identity", "equal hashes within a state", [any(S["aliases"].values()), I["aliases_to_investigate"]], [any(len(v) > 1 for v in seen.values()), 0])

    # generated tables: against --tables, then every row built again from the independent numbers
    have, want = D["report"].rstrip("\n").splitlines(), D["tables"].rstrip("\n").splitlines()
    same("report tables", "score.py exits", [D["check_exit"], D["tables_exit"]], [0, 0])
    same("report tables", "generated block ends the report", bool(want) and have[-len(want):] == want, True)
    text = lambda c, w: "pass" if won[c, w] else "fail: " + ", ".join(why[c, w])
    lab, T = lambda w: f"{w[0]}<-{w[2]}", []
    scale = lambda w: f"{I['states'][f'{w[0]}{w[1]}']['signal'][str(w[2])]['scale']:.6f}"
    T += [line(w[0], w[2], scale(w), *(text(c, w) for c in CELLS), related(w) or "OD passes") for w in six]
    T += [line(lab(w), c, *(pp(ind(*w)["cells"][c]["margins"][y]) for y in RULE.values()), pp(num(c, w, "fraction", "J"))) for w in six for c in CELLS]
    T += [line(lab(w), c, *(f"{100 * num(c, w, 'fraction', k):.6f}" for k in ("H", "N", "E", "S", "W", "average_shift", "mean", "blind"))) for w in six for c in CELLS]
    T += [line(lab(w), LABEL[k], *(pp(eff(w, "fraction", k, e)) for e in WAY)) for w in six for k in LABEL]
    T += [line(lab(w), n, LABEL[k], *(pp(eff(w, n, k, e)) for e in WAY)) for w in six for n in PARTS[1:] for k in THREE]
    names = ("**The six fixed pairs**", "- three reversal pairs", "- three pulse pairs, donor 56", "**The other pairs that passed OO**",
             "- the six recipients with their other donors", "- DD and DO both passed", "- DD and DO both failed", "- 59 with donor 56",
             "- recipient 56, all donors", "Pairs that failed OO (53, 55)")
    T += [line(t, f"{len(found[n])} {'gained' if n == 'gained_ineligible' else 'lost'}", len(cut[n]), arrow(short(found[n]))) for t, n in zip(names, cut)]
    row = lambda t, n: line(t, *(n[k] for k in ("of", "OO", "OD", *KINDS)))
    T += [row(f"{x}, {n}", tallies[x, n]) for x in "YX" for n in ("all", *GROUP)]
    T += [row(f"Y, recipient {s}", tallies["Y", f"recipient {s}"]) for s in SEEDS] + [row(f"Y, total from {s}", tallies["Y", f"donor {s}"]) for s in SEEDS]
    T += [line(x, k, len(v), arrow(v) if len(v) <= 20 else "see below") for x in "YX" for k, v in cross[x].items()]
    T += [line(x, t, *(f"{panel[x, k, c][0]}/15 ({'/'.join(map(str, panel[x, k, c][1].values()))})" for c in CELLS)) for x in "YX"
          for k, t in (("any", "at least 1"), ("robust", "at least 3"), ("unanimous", "all 4"))]
    for s in SEEDS:
        four = {x: " / ".join(str(count[c, s, x]) for c in CELLS) for x in "XY"}
        j = {x: pp(by[x, ("OD_values", "J")][s]) for x in "XY"}
        T.append(line(s, four["Y"], ", ".join(str(d) for d in MATES[s] if won["OD", (s, "Y", d)]) or "none", j["Y"], four["X"], j["X"]))
    order = ("A0_minus_average_shift", "A0_minus_M", "A0_minus_B", "A0_minus_T", "average_shift_minus_M", "A0_minus_best_shift",
             "A0_minus_shift_north", "A0_minus_shift_east", "A0_minus_shift_south", "A0_minus_shift_west")
    for w in W:
        T.append(line(w[0], w[2], scale(w), *(text(c, w) for c in CELLS), kind[w].replace("_", " "), *(pp(num(c, w, "fraction", "J")) for c in CELLS)))
        T.append(line(w[0], w[2], f"{100 * num('OD', w, 'fraction', 'H'):.6f}", *(pp(num("OD", w, "fraction", k)) for k in order)))
        T.append(line(w[0], w[2], *(f"{pp(eff(w, 'fraction', k, 'own'))} / {pp(eff(w, 'fraction', k, 'donor'))}" for k in
                                    ("H", "mean", "A0_minus_average_shift", "A0_minus_M", "J")), pp(eff(w, "fraction", "J", "interaction"))))
    title = {"targets": "the six", "other_eligible": "other 46", "ineligible": "8 with failed OO", "all": "all 60"}
    for x, z in sets.items():
        for n in z:
            for k in LABEL:
                a = agree[x, n, "fraction", k]
                T.append(line(x, title[n], LABEL[k], *(a[i] for i in ("both_positive", "both_negative", "opposite", "unresolved")), *(pp(a[e]["median"]) for e in WAY)))
    spread = lambda u: (pp(u["median"]), f"{pp(u['min'])} to {pp(u['max'])}", f"{u['positive']}/{u['negative']}", " / ".join(pp(v) for v in u["group_medians"].values()))
    ways = {"own": "own values", "donor": "donor values", "interaction": "own minus donor"}
    T += [line(x, n, LABEL[k], t, *spread(sums[x, ("effects", n, k, e)])) for x in "YX" for n in PARTS for k in (LABEL if n == "fraction" else THREE) for e, t in ways.items()]
    T += [line(x, LABEL[k], *spread(sums[x, ("OD_values", k)])) for x in "YX" for k in LABEL]
    for x in "YX":
        for k, t in zip(AGAINST, ("average shift", "mean signal", "real map", "OO aligned", "DD aligned", "DO aligned")):
            u = [sums[x, ("OD_H_against", n, k)] for n in PARTS[1:]]
            T.append(line(x, t, *(v for a in u for v in (pp(a["median"]), f"{a['positive']}/{a['negative']}"))))
        g = Q["forecast"][x]
        T.append(line(x, f"{100 * g['mae']:.6f}", f"{100 * g['mae_of_zero']:.6f}", f"{g['signs_correct']}/15"))
    for s in SEEDS:
        for d in MATES[s]:
            v = [I["states"][f"{s}{x}"]["signal"][str(d)] for x in "YX"]
            T.append(line(s, d, *(t for u in v for t in (f"{u['recipient_total']:.4f}", f"{u['donor_total']:.4f}", f"{u['scale']:.6f}", f"{u['sorted_gap_OD_OO']:.6f}",
                                                         f"{u['with_body']['H']:+.3f}", f"{u['with_recipient_food']['H']:+.3f}"))))
    lines = have[have.index("## Tables"):] if "## Tables" in have else []
    rule = re.compile(r"\|( -+:? \|)+$")                       # the line under a table head
    body = [t for i, t in enumerate(lines) if t.startswith("|") and not rule.match(t) and not (i + 1 < len(lines) and rule.match(lines[i + 1]))]
    mine, theirs = collections.Counter(T), collections.Counter(body)
    for t in mine | theirs:
        same("report tables", "row " + t[:60], theirs[t], mine[t])

    # hand-written tables and statements above the generated block
    top = "\n".join(have[:have.index("## Tables")]) if "## Tables" in have else ""
    flat = " ".join(top.split())
    J = lambda c, w: num(c, w, "fraction", "J")
    m = lambda c, w: {k: float(v) for k, v in edge[c, w].items()}
    for w in six:
        cells = [text(c, w).replace("real", "real map") for c in CELLS]
        cells[1] = cells[1] if won["OD", w] else f"**{cells[1]}**"
        same("report top tables", (w, "outcomes"), line(lab(w), f"{float(scale(w)):.3f}", *cells, *(f"{100 * J(c, w):.6f}" for c in CELLS)) in top, True)
        same("report top tables", (w, "J"), line(lab(w), *(pp(eff(w, "fraction", "J", e)) for e in WAY)) in top, True)
    up = [w for w in six if w[0] <= 55]
    low = [w for w in Y if won["OO", w] and w[0] <= 55 and I["states"][f"{w[0]}Y"]["signal"][str(w[2])]["scale"] < .8]
    sc = lambda w: I["states"][f"{w[0]}{w[1]}"]["signal"][str(w[2])]["scale"]
    # OO moved down by the change seen with the donor's values: every inequality, exact
    room = {}
    for w in six:
        v = {k: edge["OO", w][k] - (edge["DO", w][k] - edge["DD", w][k]) for k in RULE}
        room[lab(w)] = {"passes": all(v[k] > 0 for k in ("average shift", "mean", "blind")) and v["real"] >= 0 and v["shift over mean"] >= 0,
                        "smallest_margin_pp": 100 * float(min(v.values())), "set_by": min(v, key=v.get), "margins_pp": {k: 100 * float(t) for k, t in v.items()}}
    left = sorted(v["smallest_margin_pp"] for v in room.values() if v["passes"])
    ratio = {lab(w): eff(w, "fraction", "J", "own") / eff(w, "fraction", "J", "donor") for w in six}
    pack = lambda w, n, e: eff(w, n, "H", e)
    pos = lambda n, k: sums["Y", ("OD_H_against", n, k)]["positive"]
    drift = max(max(q["mass_drift"], q["arrival_drift"]) for q in raw["rows"])
    claims = [
        ("One of the six fails again; five still pass.", k6 == 1),
        ("Two of the other 46 pairs also broke.", k46 == 2 and len(other) == 46),
        ("**54<-55 fails the same two comparisons as with the donor's own values**", why["OD", six[2]] == why["DD", six[2]] == ["average shift", "mean"]),
        ("**52<-55 passes by 0.000002 pp**, the closest sensing-on reading to an edge.",
         f"{100 * m('OD', tight)['mean']:.6f}" == "0.000002" and S["closest_OD_edge"]["Y"][1:3] == [52, 55]),
        ("A slightly larger floor would make it two of six, still not all.",
         sum(not (min(J("OD", w), 1) > 1.02e-6 and num("OD", w, "fraction", "A0_minus_T") >= -1.02e-6
                  and num("OD", w, "fraction", "average_shift_minus_M") <= 1.02e-6) for w in six) == 2),
        ("Each clears all five conditions by at least 0.00016 pp.", all(100 * min(m("OD", w).values()) >= .00016 for w in six[3:])),
        ("advantage over the average shift in **all six pairs, with either set of values**",
         all(eff(w, "fraction", k, e) > EPS for w in six for k in THREE for e in ("own", "donor"))),
        ("moving the total mattered a third as much or less", all(ratio[lab(w)] < 1 / 3 for w in six[3:])),
        ("agreed in sign in 34 and disagreed in 12, with medians of +0.000003 (own) and +0.000010 pp (donor)",
         (lambda a: [a["both_positive"] + a["both_negative"], a["opposite"], pp(a["own"]["median"]), pp(a["donor"]["median"])])(
             agree["Y", "other_eligible", "fraction", "J"]) == [34, 12, "+0.000003", "+0.000010"]),
        ("Own values began further from the edges than the donor's did.",
         all(min(edge["OO", w].values()) > min(edge["DO", w].values()) for w in six)),
        *((t, sum(won[c, w] for w in Y) == n) for c, n, t in (("OO", 52, "| OO | own | own | 52/60 (13 readings, each used four times)"),
          ("OD", 49, "| **OD** | **own** | **donor** | **49/60**"), ("DD", 41, "| DD | donor | donor | 41/60"), ("DO", 47, "| DO | donor | own | 47/60"))),
        ("52<-53 fails only against the mean signal, by 0.000005 pp.", why["OD", (52, "Y", 53)] == ["mean"] and f"{-100 * m('OD', (52, 'Y', 53))['mean']:.6f}" == "0.000005"),
        ("54<-53 fails against the mean signal and the average shift.", set(why["OD", (54, "Y", 53)]) == {"mean", "average shift"}),
        ("None of the 41 pairs that passed in both donor-value cells was lost.", [len(cut["DD_and_DO_passed"]), len(found["DD_and_DO_passed"])] == [41, 0]),
        ("59<-56 and all four pairs of recipient 56 pass.", all(won["OD", w] for w in Y if w[0] == 56 or (w[0], w[2]) == (59, 56))),
        ("no gains among those 8", len(cut["gained_ineligible"]) == 8 and not found["gained_ineligible"]),
        ("all three losses are in recipients 52 and 54 with a donor total 23 to 26% below their own",
         (lambda v: {w[0] for w in v} == {52, 54} and [round(100 * (1 - f(map(sc, v)))) for f in (max, min)] == [23, 26])([w for w in Y if kind[w] == "lost"])),
        ("Six reversal pairs that passed OO had donor totals 21 to 26% lower; three were lost and three were not.",
         len(low) == 6 and sum(kind[w] == "lost" for w in low) == 3 and [round(100 * (1 - f(map(sc, low)))) for f in (max, min)] == [21, 26]),
        ("51 and 52 here, 51 and 54 there", [[s for s in panel["Y", "robust", c][2] if s <= 55] for c in ("OD", "DO")] == [[51, 52], [51, 54]]),
        ("All four donors pass for 11 recipients (OO 13, DD 6, DO 9).", [panel["Y", "unanimous", c][0] for c in ("OD", "OO", "DD", "DO")] == [11, 13, 6, 9]),
        ("15/15 signs, mean error 0.000007 pp against 0.000382 for predicting zero",
         [Q["forecast"]["Y"]["signs_correct"], f"{100 * Q['forecast']['Y']['mae']:.6f}", f"{100 * Q['forecast']['Y']['mae_of_zero']:.6f}"] == [15, "0.000007", "0.000382"]),
        ("No pair passes in any cell. The aligned OD cue lost to blind in all 60.",
         not any(won[c, w] for c in CELLS for w in W if w[1] == "X") and all(num("OD", w, "fraction", "A0_minus_B") < 0 for w in W if w[1] == "X")),
        ("raised the aligned meal's packing and lowered its overlap with food in the three reversal pairs, and did the opposite in the three pulse pairs, with either set of values",
         all(t * pack(w, "packing", e) > EPS and -t * pack(w, "overlap", e) > EPS for w in six for t in [1 if w in up else -1] for e in ("own", "donor"))),
        ("packs better than its average shift in 15 of 15 recipients, with lower overlap in 14",
         [pos("packing", "average_shift"), sums["Y", ("OD_H_against", "overlap", "average_shift")]["negative"]] == [15, 14]),
        ("overlap favors OD in 13 of 15 and packing splits 8 to 7", [pos("overlap", "real"), pos("packing", "real")] == [13, 8]),
        ("Against the OO cue, packing is higher in 6 and overlap in 9.", [pos("packing", "OO"), pos("overlap", "OO")] == [6, 9]),
        ("the largest change in J among the six is 0.00006 pp", f"{100 * max(abs(eff(w, 'fraction', 'J', 'own')) for w in six):.5f}" == "0.00006"),
        ("median correlation +0.863 over Y pairs", f"{statistics.median(I['states'][f'{w[0]}Y']['signal'][str(w[2])]['with_recipient_food']['H'] for w in Y):+.3f}" == "+0.863"),
        ("Scaled totals equal the donor's within 2.3e-16 relative.", max(f["scaled_total_error"] for f in D["frozen"]["foods"]) <= 2.3e-16),
        ("Largest relative mass error 4.1e-16; packing + overlap = meal within 3.5e-18.",
         [f"{drift:.1e}", f"{max(abs(q['packing'] + q['overlap'] - q['fraction']) for q in raw['rows']):.1e}"] == ["4.1e-16", "3.5e-18"]),
        ("No two arms of a state shared a cue, feature, displacement or arrival hash", not any(len(v) > 1 for v in seen.values()))]
    for t, true in claims:
        same("report text", t, [t in flat, bool(true)], [True, True])
    # One statement in the committed report is wrong. It is kept apart: its text, what it needs, and what the numbers give.
    wrong = "would leave five of the six passing, two of them by only 0.000004 to 0.000006 pp"
    fails = {n: [v["set_by"], f"{v['smallest_margin_pp']:.6f}"] for n, v in room.items() if not v["passes"]}
    same("report errors", "starting-room arithmetic: text present, four pass, 52<-55 and 54<-55 fail on the mean signal",
         [wrong in flat, len(left), f"{left[0]:.6f}" if left else None, fails],
         [True, 4, "0.000006", {"52<-55": ["mean", "-0.000016"], "54<-55": ["mean", "-0.000015"]}])
    errors = [{"report_says": wrong, "numbers_give": "four of the six pass, the closest (51<-53) by 0.000006 pp; 52<-55 and 54<-55 fail against the "
               "mean signal by 0.000016 and 0.000015 pp", "likely_reason": "only the average-shift inequality was looked at: there five of six stay positive, two by "
               "0.000004 and 0.000006 pp", "average_shift_margins_pp": {n: v["margins_pp"]["average shift"] for n, v in room.items()}}]
    dots = sorted((abs(float(v)), lab(w), k) for w in Y for k, v in edge["OD", w].items())
    facts = {"tight_52_from_55": {"H_minus_mean_minus_p_exact": float(edge["OD", tight]["mean"]), "pp": 100 * float(edge["OD", tight]["mean"]),
                                  "as_share_of_p": float(edge["OD", tight]["mean"]) / P}, "closest_edges_OD_Y": dots[:6],
             "OO_minus_donor_value_change": room, "J_own_over_donor": ratio,
             "packing_and_overlap_of_six": {lab(w): {n: {e: 100 * pack(w, n, e) for e in WAY} for n in PARTS[1:]} for w in six},
             "lost": [[lab(w), sc(w), why["OD", w], why["DD", w], why["DO", w]] for w in Y if kind[w] == "lost"]}
    return {"schema": "donor-total-comparison/1", "commit": D["head"], "mismatches": bad, "areas": stat, "table_rows_rebuilt": len(T),
            "statements_checked": len(claims) + 1, "report_errors": errors, "checked": sum(v["checked"] for v in stat.values()), "facts": facts}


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
    print("total", out["checked"], "table rows", out["table_rows_rebuilt"], "statements", out["statements_checked"], "mismatches", len(out["mismatches"]),
          "report errors", len(out["report_errors"]))
    for t in out["report_errors"]:
        print("REPORT ERROR", t["report_says"], "->", t["numbers_give"])
    for t in out["mismatches"][:40]:
        print("MISMATCH", str(t)[:400])
    print(json.dumps(out["facts"]))
    return int(bool(out["mismatches"]))


if __name__ == "__main__":
    sys.exit(main())
