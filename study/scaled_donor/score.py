"""Offline scorer and table generator for the scaled donor study (Python standard library, no Git).

    python3 -B study/scaled_donor/score.py            # write results/score.json (new file only)
    python3 -B study/scaled_donor/score.py --check    # recompute, compare byte for byte
    python3 -B study/scaled_donor/score.py --tables   # print the generated tables of REPORT.md

Reads this folder's frozen/predictions.json, results/raw.json and results/arrivals/*.npy, and three pinned
earlier files: study/donor_mirror/{results/raw,frozen/predictions}.json (the same donors, unscaled) and
study/body_mirror/results/raw.json. The unscaled readings go through the same scoring function as the new
ones. Rules: PROTOCOL.md. Values are fractions of the food present before the meal; tables show
percentage points (pp), 100 times the fraction.
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import math
import statistics
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location("donor_mirror_score_base", HERE.parent / "donor_mirror/score.py")
DS = importlib.util.module_from_spec(_spec)          # the preceding study's rule, unchanged
_spec.loader.exec_module(DS)

FROZEN, RAW, SCORE, ARRIVALS = (HERE / p for p in (
    "frozen/predictions.json", "results/raw.json", "results/score.json", "results/arrivals"))
UNSCALED = {"raw": (HERE.parent / "donor_mirror/results/raw.json",
                    "a502e4d8a7c94c70b9a1f25f090705b7725b27b2f420e5d280fafdcff8f0634e"),
            "frozen": (HERE.parent / "donor_mirror/frozen/predictions.json",
                       "65caee2ac3e10a6e2048017027fa0965f2e246aab6faabda736b362f237f1e3e")}
BS, P, EPS, GROUPS, SEEDS, SIDES, DIRS = DS.BS, DS.P, DS.EPS, DS.GROUPS, DS.SEEDS, DS.SIDES, DS.DIRS
ARMS, IDENT, KEYS, PARTS, NEED_DONORS = DS.ARMS, DS.IDENT, DS.KEYS, DS.PARTS, DS.NEED_DONORS
donors_of, state_arms, arrival_digests, check_arrivals = (
    DS.donors_of, DS.state_arms, DS.arrival_digests, DS.check_arrivals)
NUMBERS, PRIOR_SHA256, load_prior = DS.NUMBERS, DS.PRIOR_SHA256, DS.load_prior
_need, _hex, _number = DS._need, DS._hex, DS._number
SHARED = DS.SHARED + ("scale", "unscaled_cue_sha256")
MATCHED = ("state_sha256", "food_sha256", "donor_food_sha256", "gain")
STATES = ("still_passing", "lost", "rescued", "still_failing")
GROSS_NEED, NET_NEED = 10, 10          # of the 19 earlier failures; rescues minus losses among the 60
SHORT = {"J_above_p": "J", "no_worse_than_real": "real", "shift_no_better_than_mean": "shift"}


# ------------------------------- validation -------------------------------
def validate_scaled(raw, frozen, foods, prior, before) -> None:
    """The preceding study's checks, then scale, totals and the pairing with the unscaled rows."""
    fz, rw, _ = DS.validate(raw, frozen, foods, prior)
    old = {tuple(r[k] for k in IDENT): r for r in before["raw"]}
    _need(list(old) == KEYS and len(before["raw"]) == len(KEYS), "unscaled record: rows")
    table = {(f["seed"], f["side"], f["donor"]): f for f in foods}
    then = {(f["seed"], f["side"], f["donor"]): f for f in before["foods"]}
    for k, f in table.items():
        _need(all(_number(f.get(n)) and f[n] > 0 for n in ("scale", "donor_total", "recipient_total")),
              f"scale or total at {k}")
        _need(f["scale"] == f["recipient_total"] / f["donor_total"], f"scale is not the ratio of totals at {k}")
        _need(_number(f.get("scaled_gap")) and f["scaled_gap"] >= 0, f"scaled gap at {k}")
        _need(_number(f.get("scaled_total_error")) and 0 <= f["scaled_total_error"] < EPS, f"scaled total at {k}")
        _need(all(f[n] == then[k][n] for n in ("donor_mean", "recipient_mean", "sorted_gap")),
              f"food values differ from the unscaled record at {k}")
    for k in KEYS:
        s, x, d, a = k
        for t, what in ((fz, "frozen"), (rw, "raw")):
            r = t[k]
            _need(all(r[h] == old[k][h] for h in MATCHED), f"{what}: not matched to the unscaled row at {k}")
            if a == "blind":
                _need(r.get("scale", 0) is None and r.get("unscaled_cue_sha256", 0) is None, f"{what}: blind scale at {k}")
                continue
            _need(_number(r.get("scale")) and r["scale"] == table[(s, x, d)]["scale"], f"{what}: scale at {k}")
            _need(r.get("unscaled_cue_sha256") == old[k]["cue_sha256"], f"{what}: unscaled map at {k}")
            _need((r["cue_sha256"] == old[k]["cue_sha256"]) == (r["scale"] == 1), f"{what}: scaled map at {k}")
        if a == "blind":
            _need(rw[k]["displacement_sha256"] == old[k]["displacement_sha256"]
                  and rw[k]["arrival_sha256"] == old[k]["arrival_sha256"]
                  and abs(rw[k]["fraction"] - old[k]["fraction"]) <= EPS, f"raw: blind differs from the unscaled record at {k}")


# ------------------------------- pairing -------------------------------
def transition(was: bool, now: bool) -> str:
    return STATES[(0 if now else 1) if was else (2 if now else 3)]


def tally(pairs) -> dict:
    """Counts of the four outcomes for a set of pairs."""
    n = {k: sum(q["transition"] == k for q in pairs) for k in STATES}
    return dict(n, before=n["still_passing"] + n["lost"], after=n["still_passing"] + n["rescued"], of=len(pairs))


def failure_reasons(c: dict) -> list:
    """Names of the comparisons that failed; the three terms of J are named separately."""
    out = [name for name, k in (("average shift", "A0_minus_average_shift"), ("mean", "A0_minus_M"),
                                ("blind", "A0_minus_B")) if not c[k] > P]
    return out + (["real"] if not c["A0_minus_T"] >= -P else []) + (
        ["shift over mean"] if not c["average_shift_minus_M"] <= P else [])


def pair_changes(new: dict, old: dict) -> dict:
    """Scaled minus unscaled for one directed pair: levels and every contrast."""
    out = {a: new["levels"][a] - old["levels"][a] for a in ARMS + ("blind",)}
    out["average_shift"] = (math.fsum(new["levels"][d] for d in DIRS) - math.fsum(old["levels"][d] for d in DIRS)) / 4
    return dict(out, **{k: new["contrasts"][k] - old["contrasts"][k] for k in new["contrasts"]})


def answer(t: dict) -> dict:
    """Descriptive summaries fixed in advance. Neither can replace the primary."""
    failed, net = t["rescued"] + t["still_failing"], t["rescued"] - t["lost"]
    return {"rescued": t["rescued"], "of_failed": failed, "lost": t["lost"], "of_passed": t["still_passing"] + t["lost"],
            "net": net, "gross_majority_rescue": t["rescued"] >= GROSS_NEED, "net_majority_improvement": net >= NET_NEED}


def subsets(pairs) -> dict:
    pick = lambda fn: tally([q for q in pairs if fn(q)])
    return {"own_values_passed": pick(lambda q: q["own_values_passed"]),
            "own_values_failed": pick(lambda q: not q["own_values_passed"]),
            "reversal_51_52_54": pick(lambda q: q["seed"] in (51, 52, 54)),
            "reversal_53_55": pick(lambda q: q["seed"] in (53, 55)),
            "donor_56_to_57_60": pick(lambda q: q["donor"] == 56),
            "recipient_56": pick(lambda q: q["seed"] == 56)}


def by_seed(values) -> dict:
    """Four-way seed lists for a before/after pair of recipient decisions."""
    out = {"retained": [], "gained": [], "lost": [], "still_missed": []}
    for s in SEEDS:
        was, now = values[s]
        out["retained" if was and now else "gained" if now else "lost" if was else "still_missed"].append(s)
    return out


def closest_edge(pairs) -> float:
    """Smallest distance of any decision quantity from its boundary."""
    return min(min(abs(q["contrasts"]["J"] - P), abs(q["contrasts"]["A0_minus_T"] + P),
                   abs(q["contrasts"]["average_shift_minus_M"] - P)) for q in pairs)


def reconcile(old: dict) -> dict:
    """The unscaled study's known counts, compared with decisions rebuilt from its raw fractions."""
    joint = lambda x, g=SEEDS: sum(q["parts"]["joint"] for q in old["pairs"] if q["side"] == x and q["seed"] in g)
    own = {r["seed"]: r["earlier"]["own_values"]["joint"] for r in old["recipients"] if r["side"] == "Y"}
    robust = old["rules"]["Y"]["joint"]
    miss = [own[q["seed"]] for q in old["pairs"] if q["side"] == "Y" and not q["parts"]["joint"]]
    return {"Y_pairs_41": joint("Y") == 41, "Y_pairs_by_group_5_16_20": [joint("Y", g) for g in GROUPS.values()] == [5, 16, 20],
            "Y_robust_10": robust["count"] == 10, "Y_robust_by_group_0_5_5": list(robust["groups"].values()) == [0, 5, 5],
            "X_pairs_0": joint("X") == 0, "Y_own_values_13": sum(own.values()) == 13,
            "Y_failures_11_own_passed_8_own_failed": (sum(miss), len(miss) - sum(miss)) == (11, 8)}


# ------------------------------- score -------------------------------
def score(raw, frozen, foods, prior, before, gates_ok) -> dict:
    validate_scaled(raw, frozen, foods, prior, before)
    out = DS.score(raw, frozen, foods, prior, gates_ok)
    old = DS.score(before["raw"], before["frozen"], before["foods"], prior, True)
    food = {(f["seed"], f["side"], f["donor"]): f for f in foods}
    now = {tuple(r[k] for k in IDENT): r for r in raw}
    then = {tuple(r[k] for k in IDENT): r for r in before["raw"]}
    own = {(r["seed"], r["side"]): r["earlier"]["own_values"]["joint"] for r in out["recipients"]}
    for q, o in zip(out["pairs"], old["pairs"]):
        k = (q["seed"], q["side"], q["donor"])
        _need(k == (o["seed"], o["side"], o["donor"]), "pairs out of order")
        q.update({n: food[k][n] for n in ("scale", "donor_total", "recipient_total", "scaled_gap")})
        q.update(unscaled={n: o[n] for n in ("levels", "contrasts", "parts")}, change=pair_changes(q, o),
                 own_values_passed=own[k[:2]], transition=transition(o["parts"]["joint"], q["parts"]["joint"]),
                 failed=failure_reasons(q["contrasts"]), unscaled_failed=failure_reasons(o["contrasts"]))
        for n in ("packing", "overlap"):
            q[n]["A0_minus_unscaled"] = now[k + ("H",)][n] - then[k + ("H",)][n]
    was = {(r["seed"], r["side"]): r for r in old["recipients"]}
    for r in out["recipients"]:
        four = [q for q in out["pairs"] if (q["seed"], q["side"]) == (r["seed"], r["side"])]
        o = was[(r["seed"], r["side"])]
        r.update(unscaled_passes=o["passes"]["joint"], unscaled_robust=o["robust"]["joint"],
                 change={k: math.fsum(q["change"][k] for q in four) / 4 for k in four[0]["change"]})
        for n in ("packing", "overlap"):
            r[n]["A0_minus_unscaled"] = math.fsum(q[n]["A0_minus_unscaled"] for q in four) / 4
    paired, counts, moves, change, gaps = {}, {}, {}, {}, {}
    for x in SIDES:
        Q = [q for q in out["pairs"] if q["side"] == x]
        R = {r["seed"]: r for r in out["recipients"] if r["side"] == x}
        t, names = tally(Q), lambda k: [[q["seed"], q["donor"]] for q in Q if q["transition"] == k]
        paired[x] = {"all": t, "answer": answer(t), "subsets": subsets(Q), "rescued_pairs": names("rescued"), "lost_pairs": names("lost"),
                     "by_group": {g: tally([q for q in Q if q["seed"] in m]) for g, m in GROUPS.items()},
                     "by_recipient": {str(s): tally([q for q in Q if q["seed"] == s]) for s in SEEDS},
                     "by_donor": {str(s): tally([q for q in Q if q["donor"] == s]) for s in SEEDS}}
        n = lambda key, need: BS.agreement({s: key(R[s]) >= need for s in SEEDS})
        counts[x] = {name: {k: n(key, need) for k, need in (("any", 1), ("robust", NEED_DONORS), ("unanimous", 4))}
                     for name, key in (("unscaled", lambda r: r["unscaled_passes"]), ("scaled", lambda r: r["passes"]["joint"]))}
        moves[x] = {"unscaled": by_seed({s: (R[s]["unscaled_robust"], R[s]["robust"]["joint"]) for s in SEEDS}),
                    **{k: by_seed({s: (R[s]["earlier"][k]["joint"], R[s]["robust"]["joint"]) for s in SEEDS})
                       for k in ("own_values", "fixed_values")}}
        change[x] = {k: BS.summary({s: R[s]["change"][k] for s in SEEDS}) for k in R[51]["change"]}
        for k in ("packing", "overlap"):
            out["summaries"][x][k]["A0_minus_unscaled"] = BS.summary({s: R[s][k]["A0_minus_unscaled"] for s in SEEDS})
        gaps[x] = {g: {k: {"median": statistics.median(v), "min": min(v), "max": max(v)} for k, v in (
            (k, [q[k] for q in Q if q["seed"] in m]) for k in ("sorted_gap", "scaled_gap", "scale"))} for g, m in GROUPS.items()}
    del out["transitions"]
    return dict(out, schema="scaled-donor-score/1", paired=paired, recipient_counts=counts, recipient_transitions=moves,
                change_summaries=change, food_gaps=gaps, closest_edge={x: closest_edge([q for q in out["pairs"] if q["side"] == x]) for x in SIDES},
                unscaled_rebuilt={"rules": {x: old["rules"][x]["joint"] for x in SIDES}, "reconciliation": reconcile(old)})


# ------------------------------- files -------------------------------
def load_pinned(name) -> dict:
    path, sha = UNSCALED[name]
    b = path.read_bytes()
    _need(hashlib.sha256(b).hexdigest() == sha, f"the unscaled {name} file is not the pinned one")
    return json.loads(b)


def load_unscaled() -> dict:
    fz = load_pinned("frozen")
    return {"raw": load_pinned("raw")["rows"], "frozen": fz["rows"], "foods": fz["foods"]}


def load() -> dict:
    blob, rawb = FROZEN.read_bytes(), RAW.read_bytes()
    frozen, raw = json.loads(blob), json.loads(rawb)
    _need(raw["predictions_sha256"] == hashlib.sha256(blob).hexdigest(), "raw.json used different forecasts")
    for d in (frozen, raw):
        _need(d["gates"] and all(type(v) is bool for v in d["gates"].values()), "gates are missing")
    check_arrivals(raw["rows"], ARRIVALS, raw["arrival_files_sha256"])
    gates = {**{f"frozen: {k}": v for k, v in frozen["gates"].items()}, **raw["gates"]}
    sc = score(raw["rows"], frozen["rows"], frozen["foods"], load_prior(), load_unscaled(), all(gates.values()))
    _need(all(sc["unscaled_rebuilt"]["reconciliation"].values()), "the unscaled record does not give its known counts")
    return dict(sc, failed_gates=sorted(k for k, v in gates.items() if not v),
                protocol_commit=frozen["protocol_commit"], freeze_commit=raw["freeze_commit"],
                predictions_sha256=raw["predictions_sha256"], raw_sha256=hashlib.sha256(rawb).hexdigest())


# ------------------------------- tables -------------------------------
WORD = {"still_passing": "still passing", "lost": "**lost**", "rescued": "**rescued**", "still_failing": "still failing"}
CHANGE_LABEL = {"H": "aligned", "mean": "its mean signal", "average_shift": "average shift", "A0_minus_M": "aligned - mean signal",
                "A0_minus_average_shift": "aligned - average shift", "average_shift_minus_M": "average shift - mean signal",
                "A0_minus_best_shift": "aligned - best shift", "A0_minus_shift_west": "aligned - west shift",
                "J": "J", "A0_minus_T": "aligned - real map (same as aligned)"}


def tables(sc: dict) -> str:
    pp = lambda v: f"{100 * v:+.6f}"
    row = lambda *c: "| " + " | ".join(map(str, c)) + " |"
    line = lambda name, t: row(name, t["of"], t["before"], t["after"], *(t[k] for k in STATES))
    names = lambda v: ", ".join(map(str, v)) or "none"
    mark = lambda a: f"{a['count']}/15 ({'/'.join(str(v) for v in a['groups'].values())})"
    head = ["| Pairs | Of | Passed unscaled | Pass scaled | Still passing | Lost | Rescued | Still failing |",
            "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |"]
    label = {"own_values_passed": "Recipient passed with own values", "own_values_failed": "Recipient failed with own values",
             "reversal_51_52_54": "Recipients 51, 52, 54", "reversal_53_55": "Recipients 53, 55",
             "donor_56_to_57_60": "Donor 56 to recipients 57 to 60", "recipient_56": "Recipient 56"}
    out = ["#### Paired outcomes"]
    for x in ("Y", "X"):
        p = sc["paired"][x]
        out += ["", f"{x}, scaled against unscaled, same recipient and donor:", "", *head, line("All", p["all"])]
        out += [line(g, t) for g, t in p["by_group"].items()] + [line(label[k], t) for k, t in p["subsets"].items()]
        if x == "Y":
            out += [line(f"Recipient {s}", t) for s, t in p["by_recipient"].items()]
            out += [line(f"Values from {s}", t) for s, t in p["by_donor"].items()]
    out += ["", "Recipients, total (reversal/pulse/density):", "", "| State | Donors passing | Unscaled | Scaled |", "| --- | --- | --- | --- |"]
    out += [row(x, v, mark(sc["recipient_counts"][x]["unscaled"][k]), mark(sc["recipient_counts"][x]["scaled"][k]))
            for x in ("Y", "X") for k, v in (("any", "at least 1"), ("robust", "at least 3"), ("unanimous", "all 4"))]
    out += ["", "Recipients with at least 3 passing donors now, against earlier decisions:", "",
            "| State | Compared with | Retained | Gained | Lost | Still missed |", "| --- | --- | --- | --- | --- | --- |"]
    out += [row(x, v, *(names(sc["recipient_transitions"][x][k][n]) for n in ("retained", "gained", "lost", "still_missed")))
            for x in ("Y", "X") for k, v in (("unscaled", "unscaled donors, 3 of 4"), ("own_values", "own values"), ("fixed_values", "fixed values"))]
    for x in ("Y", "X"):
        Q = [q for q in sc["pairs"] if q["side"] == x]
        out += ["", f"#### Every pair, {x}", "", "Failed: comparisons not met. d is scaled minus unscaled. pp.", "",
                "| Recipient | Donor | Scale | Unscaled failed | Scaled failed | Outcome | J unscaled | J scaled | d aligned | d mean signal | "
                "d (aligned - mean) | d average shift |", "| ---: | ---: | ---: | --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |"]
        out += [row(q["seed"], q["donor"], f"{q['scale']:.6f}", names(q["unscaled_failed"]), names(q["failed"]), WORD[q["transition"]],
                    pp(q["unscaled"]["contrasts"]["J"]), pp(q["contrasts"]["J"]),
                    *(pp(q["change"][k]) for k in ("H", "mean", "A0_minus_M", "average_shift"))) for q in Q]
        ks = ("A0_minus_average_shift", "A0_minus_M", "A0_minus_B", "A0_minus_T", "A0_minus_O", "average_shift_minus_M",
              "A0_minus_best_shift", "A0_minus_shift_north", "A0_minus_shift_east", "A0_minus_shift_south", "A0_minus_shift_west")
        out += ["", f"Scaled contrasts for every pair, {x}, pp (H is aligned):", "",
                "| Recipient | Donor | H, % eaten | H - avg shift | H - mean | H - blind | H - real | H - own | avg shift - mean | H - best shift | "
                "H - north | H - east | H - south | H - west |", "| ---: | ---: |" + " ---: |" * 12]
        out += [row(q["seed"], q["donor"], f"{100 * q['levels']['H']:.6f}", *(pp(q["contrasts"][k]) for k in ks)) for q in Q]
    out += ["", "#### Changes from unscaled to scaled", "", "Averaged over donors first, then over 15 recipients, pp.", "",
            "| State | Change in | Median | Range | + / - | Group medians |", "| --- | --- | ---: | --- | --- | --- |"]
    for x in ("Y", "X"):
        for k, v in CHANGE_LABEL.items():
            s = sc["change_summaries"][x][k]
            out.append(row(x, v, pp(s["median"]), f"{pp(s['min'])} to {pp(s['max'])}", f"{s['positive']}/{s['negative']}",
                           " / ".join(pp(m) for m in s["group_medians"].values())))
    out += ["", "Packing and overlap, aligned scaled minus aligned unscaled:", "",
            "| State | Packing median, pp | + / - | Overlap median, pp | + / - |", "| --- | ---: | --- | ---: | --- |"]
    for x in ("Y", "X"):
        u, v = (sc["summaries"][x][n]["A0_minus_unscaled"] for n in ("packing", "overlap"))
        out.append(row(x, pp(u["median"]), f"{u['positive']}/{u['negative']}", pp(v["median"]), f"{v['positive']}/{v['negative']}"))
    out += ["", "Mean absolute gap between sorted donor and sorted recipient values, before and after scaling, over 20 pairs:", "",
            "| State | Group | Scale, median (range) | Gap before | Gap after |", "| --- | --- | --- | --- | --- |"]
    cell = lambda v: f"{v['median']:.6f} ({v['min']:.6f} to {v['max']:.6f})"
    out += [row(x, g, *(cell(m[k]) for k in ("scale", "sorted_gap", "scaled_gap"))) for x in ("Y", "X") for g, m in sc["food_gaps"][x].items()]
    out += ["", "| Recipient | Donor | Y: donor total | Y: recipient total | Y: scale | Y: gap before | Y: gap after | X: donor total | "
            "X: recipient total | X: scale | X: gap before | X: gap after |", "| ---: | ---: |" + " ---: |" * 10]
    at = {(q["seed"], q["side"], q["donor"]): q for q in sc["pairs"]}
    for s in SEEDS:
        for d in donors_of(s):
            c = []
            for x in ("Y", "X"):
                q = at[(s, x, d)]
                c += [f"{q['donor_total']:.4f}", f"{q['recipient_total']:.4f}", f"{q['scale']:.6f}", f"{q['sorted_gap']:.6f}", f"{q['scaled_gap']:.6f}"]
            out.append(row(s, d, *c))
    base = DS.tables(dict(sc, transitions={x: {k: sc["recipient_transitions"][x][k] for k in ("own_values", "fixed_values")} for x in SIDES}))
    base = base.split("\n\nFood values, before any cue.")[0]          # replaced by the table above
    return "\n".join(out) + "\n\n#### The registered rule and scaled readings alone\n\n" + base


def main(argv) -> int:
    if argv not in ([], ["--check"], ["--tables"]):
        raise SystemExit(__doc__)
    sc = load()
    text = json.dumps(sc, indent=1, sort_keys=True, allow_nan=False) + "\n"
    if argv == ["--tables"]:
        print(tables(sc))
    elif argv == ["--check"]:
        if SCORE.read_bytes() != text.encode():
            raise SystemExit("score.json differs from the recomputed score")
        print("score.json reproduced byte for byte")
    else:
        with open(SCORE, "x") as f:
            f.write(text)
        p = sc["primary"]
        print("verdict", p["verdict"], "count", p["count"], "groups", p["groups"], "failed gates", sc["failed_gates"])
        print("paired Y", sc["paired"]["Y"]["all"], sc["paired"]["Y"]["answer"])
    return 0 if sc["valid"] else 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
