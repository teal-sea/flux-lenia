"""Offline scorer and table generator for the donor total study (Python standard library, no Git).

    python3 -B study/donor_total/score.py            # write results/score.json (new file only)
    python3 -B study/donor_total/score.py --check    # recompute, compare byte for byte
    python3 -B study/donor_total/score.py --tables   # print the generated tables of REPORT.md

Cells, first letter whose sorted food values (profile), second whose total (O own, D donor):
OO body_mirror hist_*, OD this study, DD donor_mirror, DO scaled_donor. The three earlier records are
pinned by SHA256 and every decision is rebuilt from raw fractions by one function. Rules: PROTOCOL.md.
Values are fractions of the food present before the meal; tables show percentage points (pp), 100 times that.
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
_spec = importlib.util.spec_from_file_location("scaled_donor_score_base", HERE.parent / "scaled_donor/score.py")
SD = importlib.util.module_from_spec(_spec)          # the preceding study's loaders and rule, unchanged
_spec.loader.exec_module(SD)
DS, BS = SD.DS, SD.BS

FROZEN, RAW, SCORE, ARRIVALS = (HERE / p for p in (
    "frozen/predictions.json", "results/raw.json", "results/score.json", "results/arrivals"))
SCALED = {"raw": (HERE.parent / "scaled_donor/results/raw.json",
                  "e35cdb9008d576815a3c1d11a08dca23b71deb2d19efcc0a5c1a6bda4143c544"),
          "frozen": (HERE.parent / "scaled_donor/frozen/predictions.json",
                     "e58f1224fb564ecff88852f7fa7f478c6951303f5a63d604e78969486cc47b14")}
P, EPS, GROUPS, SEEDS, SIDES, DIRS = SD.P, SD.EPS, SD.GROUPS, SD.SEEDS, SD.SIDES, SD.DIRS
ARMS, IDENT, KEYS, NUMBERS, SHARED = SD.ARMS, SD.IDENT, SD.KEYS, SD.NUMBERS, SD.SHARED
donors_of, state_arms, arrival_digests, check_arrivals, load_prior = (
    SD.donors_of, SD.state_arms, SD.arrival_digests, SD.check_arrivals, SD.load_prior)
_need, _number, NEED_DONORS = SD._need, SD._number, SD.NEED_DONORS
CELLS = ("OO", "OD", "DD", "DO")
TARGETS = ((51, 53), (52, 55), (54, 55), (57, 56), (58, 56), (60, 56))
PAIRS = [(s, x, d) for s in SEEDS for x in SIDES for d in donors_of(s)]
STATES = ("still_passing", "lost", "gained", "still_failing")
REASONS = ("average shift", "mean", "blind", "real", "shift over mean")          # the five inequalities
SPLIT = ("packing", "overlap")


# ------------------------------- validation -------------------------------
def validate_total(raw, frozen, foods, prior, dd, do) -> None:
    """The earlier row checks, then the direct scale, the own-value maps and the match with all three cells."""
    fz, rw, _ = DS.validate(raw, frozen, foods, prior)
    own = {(r["seed"], r["side"], r["arm"]): r for r in prior}
    cells = {n: {tuple(r[k] for k in IDENT): r for r in t["raw"]} for n, t in (("DD", dd), ("DO", do))}
    for n, t in (("DD", dd), ("DO", do)):
        _need(list(cells[n]) == KEYS and len(t["raw"]) == len(KEYS), f"{n} record: rows")
    table = {(f["seed"], f["side"], f["donor"]): f for f in foods}
    then = {(f["seed"], f["side"], f["donor"]): f for f in do["foods"]}
    for (s, x, d), f in table.items():
        k = (s, x, d)
        _need(all(_number(f.get(n)) and f[n] > 0 for n in ("scale", "donor_total", "recipient_total")), f"scale or total at {k}")
        _need(f["scale"] == f["donor_total"] / f["recipient_total"], f"scale is not donor total over own total at {k}")
        _need(all(f["donor_total"] == table[(d, x, e)]["recipient_total"] for e in donors_of(d)), f"donor total at {k}")
        _need(all(f[n] == then[k].get(n) for n in ("donor_total", "recipient_total", "donor_mean", "recipient_mean", "sorted_gap")),
              f"food values differ from the scaled donor record at {k}")
        _need(_number(f.get("own_gap")) and f["own_gap"] >= 0, f"own gap at {k}")
        _need(_number(f.get("scaled_total_error")) and 0 <= f["scaled_total_error"] < EPS, f"scaled total at {k}")
    for k in KEYS:
        s, x, d, a = k
        for t, what in ((fz, "frozen"), (rw, "raw")):
            r = t[k]
            for n in cells:
                _need(all(r[h] == cells[n][k][h] for h in SD.MATCHED), f"{what}: not matched to the {n} row at {k}")
            if a == "blind":
                _need(r.get("scale", 0) is None and r.get("unscaled_cue_sha256", 0) is None, f"{what}: blind scale at {k}")
                continue
            o = own[(s, x, f"hist_{a}")]
            _need(all(r[h] == o[h] for h in ("state_sha256", "food_sha256", "gain")), f"{what}: not matched to the OO row at {k}")
            _need(_number(r.get("scale")) and r["scale"] == table[(s, x, d)]["scale"], f"{what}: scale at {k}")
            _need(r.get("unscaled_cue_sha256") == o["cue_sha256"], f"{what}: own-value map at {k}")
            _need((r["cue_sha256"] == o["cue_sha256"]) == (r["scale"] == 1), f"{what}: scaled map at {k}")
        same = [own[(s, x, "blind")]] + [c[k] for c in cells.values()] if a == "blind" else []
        for r in same:
            _need(all(rw[k][h] == r[h] for h in ("displacement_sha256", "arrival_sha256"))
                  and abs(rw[k]["fraction"] - r["fraction"]) <= EPS, f"raw: blind differs from an earlier record at {k}")
        others = [c[k] for c in cells.values()] + [own[(s, x, "blind" if a == "blind" else f"hist_{a}")]]
        _need(all(rw[k]["food_total"] == r["food_total"] for r in others), f"raw: food denominator differs at {k}")


# ------------------------------- four cells -------------------------------
def reading(q: dict, T: float) -> dict:
    """Levels and contrasts of one pair in one cell. q: arm to number, with its own blind. T: real map."""
    four = [q[d] for d in DIRS]
    out = dict(q, average_shift=math.fsum(four) / 4, **DS.rule_contrasts(q["H"], four, q["mean"], q["blind"], T))
    out["A0_minus_best_shift"] = q["H"] - max(four)
    out.update({f"A0_minus_shift_{DS.WHERE[d]}": q["H"] - q[d] for d in DIRS})
    return out


def margins(c: dict) -> dict:
    """Distance to each of the five inequalities, positive when met. Decisions never use these differences."""
    return dict(zip(REASONS, (c["A0_minus_average_shift"] - P, c["A0_minus_M"] - P, c["A0_minus_B"] - P,
                              c["A0_minus_T"] + P, P - c["average_shift_minus_M"])))


def effects(v: dict) -> dict:
    """Return to the recipient's total with the profile held: own profile OO - OD, donor profile DO - DD,
    and their difference. v: cell to {quantity: number}."""
    own = {k: v["OO"][k] - v["OD"][k] for k in v["OO"]}
    donor = {k: v["DO"][k] - v["DD"][k] for k in own}
    return {k: {"own": own[k], "donor": donor[k], "interaction": own[k] - donor[k]} for k in own}


def transition(was: bool, now: bool) -> str:
    return STATES[(0 if now else 1) if was else (2 if now else 3)]


def tally(pairs) -> dict:
    n = {k: sum(q["transition"] == k for q in pairs) for k in STATES}
    return dict(n, OO=n["still_passing"] + n["lost"], OD=n["still_passing"] + n["gained"], of=len(pairs))


def compare_reasons(now: list, then: list):
    """How the failed inequalities of OD relate to those of DD; None when OD passes."""
    if not now:
        return None
    return "same" if set(now) == set(then) else "overlapping" if set(now) & set(then) else "different"


def recurrence(pairs) -> dict:
    """The registered count and the counts that must accompany it. pairs: the 60 sensing-on pairs."""
    j = lambda q, c: q["cells"][c]["joint"]
    six = tuple((q["seed"], q["donor"]) for q in pairs if j(q, "DO") and not j(q, "DD"))
    _need(six == TARGETS, f"the recovered pairs are not the six fixed ones: {six}")
    at = {(q["seed"], q["donor"]): q for q in pairs}
    _need(len(at) == len(pairs) == 60 and all(j(at[k], "OO") for k in TARGETS), "a fixed pair did not pass OO")
    target = [at[k] for k in TARGETS]
    other = [q for q in pairs if j(q, "OO") and q not in target]
    lost = lambda m: {"count": sum(not j(q, "OD") for q in m), "of": len(m), "pairs": [[q["seed"], q["donor"]] for q in m if not j(q, "OD")]}
    part = lambda fn, m=other: lost([q for q in m if fn(q)])
    out_of = [q for q in pairs if not j(q, "OO")]
    main, side = lost(target), lost(other)
    k = main["count"]
    return {"question": "Y: how many of the six fixed pairs that passed OO fail the same joint rule in OD; all six needed",
            "verdict": "all_six_recur" if k == 6 else "partial_recurrence" if k else "no_recurrence", "all_six_supported": k == 6,
            "targets": main, "other_eligible": side, "loss_set_equals_the_six": k == 6 and side["count"] == 0,
            "target_reversal": part(lambda q: q["seed"] in GROUPS["reversal"], target),
            "target_pulse": part(lambda q: q["donor"] == 56, target),
            "same_recipients_other_donors": part(lambda q: q["seed"] in {s for s, _ in TARGETS}),
            "DD_and_DO_passed": part(lambda q: j(q, "DD") and j(q, "DO")),
            "DD_and_DO_failed": part(lambda q: not j(q, "DD") and not j(q, "DO")),
            "recipient_59_donor_56": part(lambda q: (q["seed"], q["donor"]) == (59, 56)), "recipient_56": part(lambda q: q["seed"] == 56),
            "gained_ineligible": {"count": sum(j(q, "OD") for q in out_of), "of": len(out_of),
                                  "pairs": [[q["seed"], q["donor"]] for q in out_of if j(q, "OD")]}}


def concordance(pairs, get) -> dict:
    """Signs of the two effects, deadband EPS, and their sizes. get: pair to {own, donor, interaction}."""
    sign = lambda v: (v > EPS) - (v < -EPS)
    rows = [get(q) for q in pairs]
    s = [(sign(r["own"]), sign(r["donor"])) for r in rows]
    size = lambda v: {"median": statistics.median(v), "min": min(v), "max": max(v)}
    return {"both_positive": s.count((1, 1)), "both_negative": s.count((-1, -1)), "opposite": sum(a * b < 0 for a, b in s),
            "unresolved": sum(a * b == 0 for a, b in s), "of": len(rows), **{k: size([r[k] for r in rows]) for k in ("own", "donor", "interaction")}}


def reconcile(pairs) -> dict:
    """Known counts of the three earlier cells, compared with decisions rebuilt from raw fractions."""
    count = lambda c, x="Y", g=SEEDS: sum(q["cells"][c]["joint"] for q in pairs if q["side"] == x and q["seed"] in g)
    robust = lambda c: [sum(count(c, g=(s,)) >= NEED_DONORS for s in g) for g in GROUPS.values()]
    groups = lambda c: [count(c, g=g) for g in GROUPS.values()]
    Y = [q for q in pairs if q["side"] == "Y"]
    j = lambda q, c: q["cells"][c]["joint"]
    return {"OO_Y_52_pairs_13_recipients": (count("OO"), sum(robust("OO"))) == (52, 13),
            "OO_Y_misses_are_53_55": sorted({q["seed"] for q in Y if not j(q, "OO")}) == [53, 55],
            "DD_Y_41_by_group_5_16_20": groups("DD") == [5, 16, 20], "DD_Y_robust_0_5_5": robust("DD") == [0, 5, 5],
            "DO_Y_47_by_group_8_19_20": groups("DO") == [8, 19, 20], "DO_Y_robust_2_5_5": robust("DO") == [2, 5, 5],
            "DD_to_DO_six_recovered_none_lost": (sum(j(q, "DO") and not j(q, "DD") for q in Y),
                                                 sum(j(q, "DD") and not j(q, "DO") for q in Y)) == (6, 0),
            "recovered_pairs_are_the_six": tuple((q["seed"], q["donor"]) for q in Y if j(q, "DO") and not j(q, "DD")) == TARGETS,
            "all_six_passed_OO": all(j(q, "OO") for q in Y if (q["seed"], q["donor"]) in TARGETS),
            "X_0_in_all_three": [count(c, "X") for c in ("OO", "DD", "DO")] == [0, 0, 0]}


def aliases(raw) -> dict:
    """Equal hashes among different rows of one state. The mean arm shares its raw map with H by design."""
    out = {}
    for h in ("cue_sha256", "features_sha256", "displacement_sha256", "arrival_sha256"):
        seen = {}
        for r in raw:
            if r[h] is not None and not (h == "cue_sha256" and r["arm"] == "mean"):
                seen.setdefault((r["seed"], r["side"], r[h]), []).append([r["donor"], r["arm"]])
        out[h] = [[k[0], k[1], v] for k, v in seen.items() if len(v) > 1]
    return out


# ------------------------------- score -------------------------------
def score(raw, frozen, foods, prior, dd, do, gates_ok) -> dict:
    validate_total(raw, frozen, foods, prior, dd, do)
    base = DS.score(raw, frozen, foods, prior, gates_ok)
    DS.validate(dd["raw"], dd["frozen"], dd["foods"], prior)
    DS.validate(do["raw"], do["frozen"], do["foods"], prior)
    own = {(r["seed"], r["side"], r["arm"]): r for r in prior}
    new = {n: {tuple(r[k] for k in IDENT): r for r in t} for n, t in (("OD", raw), ("DD", dd["raw"]), ("DO", do["raw"]))}
    food = {(f["seed"], f["side"], f["donor"]): f for f in foods}
    do_scale = {(f["seed"], f["side"], f["donor"]): f["scale"] for f in do["foods"]}

    def row(cell, s, x, d, a):
        if cell == "OO":
            return own[(s, x, "blind" if a == "blind" else f"hist_{a}")]
        return new[cell][(s, x, None if a == "blind" else d, a)]

    pairs = []
    for (s, x, d), b in zip(PAIRS, base["pairs"]):
        _need((s, x, d) == (b["seed"], b["side"], b["donor"]), "pairs out of order")
        real = {n: own[(s, x, "real_H")][n] for n in ("fraction",) + SPLIT}
        v = {n: {c: reading({a: row(c, s, x, d, a)[n] for a in ARMS + ("blind",)}, real[n]) for c in CELLS} for n in real}
        for n in SPLIT:                       # J has no meaning for a component
            for c in CELLS:
                del v[n][c]["J"]
        cells = {}
        for c in CELLS:
            z = v["fraction"][c]
            cells[c] = {"values": z, "parts": DS.parts(z), "failed": SD.failure_reasons(z), "margins": margins(z)}
            cells[c]["joint"] = cells[c]["parts"]["joint"]
            _need(cells[c]["joint"] == (not cells[c]["failed"]), "decision and reasons disagree")
        _need(cells["OD"]["joint"] == b["parts"]["joint"], "two scoring paths disagree")
        h = {n: v[n]["OD"]["H"] for n in v}
        pairs.append({
            "seed": s, "side": x, "donor": d, "target": x == "Y" and (s, d) in TARGETS,
            **{k: food[(s, x, d)][k] for k in ("scale", "donor_total", "recipient_total", "own_gap", "sorted_gap", "scaled_total_error")},
            "DO_scale": do_scale[(s, x, d)], "cells": cells, "split": {n: v[n] for n in SPLIT},
            "transition": transition(cells["OO"]["joint"], cells["OD"]["joint"]),
            "OD_failures_against_DD": compare_reasons(cells["OD"]["failed"], cells["DD"]["failed"]),
            "effects": {n: effects(v[n]) for n in v},
            "OD_H_against": {n: {"average_shift": h[n] - v[n]["OD"]["average_shift"], "mean": h[n] - v[n]["OD"]["mean"], "real": h[n] - real[n],
                                 **{c: h[n] - v[n][c]["H"] for c in ("OO", "DD", "DO")}} for n in v},
            "predicted_A0_minus_average_shift": b["predicted_A0_minus_average_shift"],
            "cue_body_correlation": b["cue_body_correlation"], "cue_food_correlation": b["cue_food_correlation"]})
    recipients = []
    avg = lambda four, get: math.fsum(get(q) for q in four) / 4
    for i in range(0, len(pairs), 4):
        four, r = pairs[i:i + 4], base["recipients"][i // 4]
        recipients.append({
            "seed": four[0]["seed"], "side": four[0]["side"], "passes": {c: sum(q["cells"][c]["joint"] for q in four) for c in CELLS},
            "OD_donors_passing": [q["donor"] for q in four if q["cells"]["OD"]["joint"]],
            "OD_values": {k: avg(four, lambda q: q["cells"]["OD"]["values"][k]) for k in four[0]["cells"]["OD"]["values"]},
            "effects": {n: {k: {e: avg(four, lambda q: q["effects"][n][k][e]) for e in ("own", "donor", "interaction")}
                            for k in four[0]["effects"][n]} for n in four[0]["effects"]},
            "OD_H_against": {n: {k: avg(four, lambda q: q["OD_H_against"][n][k]) for k in four[0]["OD_H_against"][n]}
                             for n in four[0]["OD_H_against"]},
            "predicted_A0_minus_average_shift": r["predicted_A0_minus_average_shift"]})
    cross, moves, counts, sums, agree = {}, {}, {}, {}, {}
    for x in SIDES:
        Q = [q for q in pairs if q["side"] == x]
        R = {r["seed"]: r for r in recipients if r["side"] == x}
        cross[x] = {}
        for q in Q:
            k = " ".join(f"{c}:{'pass' if q['cells'][c]['joint'] else 'fail'}" for c in CELLS)
            cross[x].setdefault(k, []).append([q["seed"], q["donor"]])
        moves[x] = {"all": tally(Q), "by_group": {g: tally([q for q in Q if q["seed"] in m]) for g, m in GROUPS.items()},
                    "by_recipient": {str(s): tally([q for q in Q if q["seed"] == s]) for s in SEEDS},
                    "by_donor": {str(s): tally([q for q in Q if q["donor"] == s]) for s in SEEDS},
                    **{f"{t}_pairs": [[q["seed"], q["donor"]] for q in Q if q["transition"] == t] for t in ("lost", "gained")}}
        counts[x] = {c: {k: BS.agreement({s: R[s]["passes"][c] >= need for s in SEEDS})
                         for k, need in (("any", 1), ("robust", NEED_DONORS), ("unanimous", 4))} for c in CELLS}
        of = lambda fn: BS.summary({s: fn(R[s]) for s in SEEDS})
        sums[x] = {"OD_values": {k: of(lambda r: r["OD_values"][k]) for k in R[51]["OD_values"]},
                   "effects": {n: {k: {e: of(lambda r: r["effects"][n][k][e]) for e in v} for k, v in w.items()}
                               for n, w in R[51]["effects"].items()},
                   "OD_H_against": {n: {k: of(lambda r: r["OD_H_against"][n][k]) for k in w} for n, w in R[51]["OD_H_against"].items()}}
        sets = {"all": Q} if x == "X" else {
            "targets": [q for q in Q if q["target"]], "other_eligible": [q for q in Q if q["cells"]["OO"]["joint"] and not q["target"]],
            "ineligible": [q for q in Q if not q["cells"]["OO"]["joint"]], "all": Q}
        agree[x] = {name: {n: {k: concordance(m, lambda q: q["effects"][n][k]) for k in Q[0]["effects"][n]} for n in Q[0]["effects"]}
                    for name, m in sets.items() if m}
    main = recurrence([q for q in pairs if q["side"] == "Y"])
    valid = gates_ok is True
    if not valid:
        main.update(verdict="invalid", all_six_supported=False)
    robust = counts["Y"]["OD"]["robust"]
    return {"schema": "donor-total-score/1", "valid": valid, "practical_floor_fraction": P, "deadband_fraction": EPS,
            "primary": main, "secondary_robustness": dict(robust, **{"pass": bool(valid and robust["pass"])}),
            "secondary_forecast": dict(base["forecast"]["Y"], **{"pass": bool(valid and base["forecast"]["Y"]["pass"])}),
            "forecast": base["forecast"], "cross_table": cross, "transitions": moves, "recipient_counts": counts,
            "summaries": sums, "concordance": agree, "recipients": recipients, "pairs": pairs, "aliases": aliases(raw),
            "closest_OD_edge": {x: min(([abs(m), q["seed"], q["donor"], k] for q in pairs if q["side"] == x
                                        for k, m in q["cells"]["OD"]["margins"].items()), key=lambda v: v[0]) for x in SIDES},
            "reconciliation": reconcile(pairs)}


# ------------------------------- files -------------------------------
def load_scaled(name) -> dict:
    path, sha = SCALED[name]
    b = path.read_bytes()
    _need(hashlib.sha256(b).hexdigest() == sha, f"the scaled donor {name} file is not the pinned one")
    return json.loads(b)


def load_cells() -> tuple:
    """Pinned DD and DO records."""
    fz = load_scaled("frozen")
    return SD.load_unscaled(), {"raw": load_scaled("raw")["rows"], "frozen": fz["rows"], "foods": fz["foods"]}


def load() -> dict:
    blob, rawb = FROZEN.read_bytes(), RAW.read_bytes()
    frozen, raw = json.loads(blob), json.loads(rawb)
    _need(raw["predictions_sha256"] == hashlib.sha256(blob).hexdigest(), "raw.json used different forecasts")
    for d in (frozen, raw):
        _need(d["gates"] and all(type(v) is bool for v in d["gates"].values()), "gates are missing")
    check_arrivals(raw["rows"], ARRIVALS, raw["arrival_files_sha256"])
    gates = {**{f"frozen: {k}": v for k, v in frozen["gates"].items()}, **raw["gates"]}
    sc = score(raw["rows"], frozen["rows"], frozen["foods"], load_prior(), *load_cells(), all(gates.values()))
    _need(all(sc["reconciliation"].values()), "the earlier records do not give their known counts")
    return dict(sc, failed_gates=sorted(k for k, v in gates.items() if not v),
                protocol_commit=frozen["protocol_commit"], freeze_commit=raw["freeze_commit"],
                predictions_sha256=raw["predictions_sha256"], raw_sha256=hashlib.sha256(rawb).hexdigest())


# ------------------------------- tables -------------------------------
LABEL = {"H": "aligned", "mean": "its mean signal", "average_shift": "average shift", "A0_minus_average_shift": "aligned - average shift",
         "A0_minus_M": "aligned - mean signal", "A0_minus_B": "aligned - blind", "A0_minus_T": "aligned - real map",
         "average_shift_minus_M": "average shift - mean signal", "J": "J", "A0_minus_best_shift": "aligned - best shift",
         "A0_minus_shift_west": "aligned - west shift"}
SETS = {"targets": "the six", "other_eligible": "other 46", "ineligible": "8 with failed OO", "all": "all 60"}
AGAINST = {"average_shift": "average shift", "mean": "mean signal", "real": "real map", "OO": "OO aligned", "DD": "DD aligned", "DO": "DO aligned"}


def tables(sc: dict) -> str:
    pp = lambda v: f"{100 * v:+.6f}"
    row = lambda *c: "| " + " | ".join(map(str, c)) + " |"
    names = lambda v: ", ".join(map(str, v)) or "none"
    arrows = lambda v: ", ".join(f"{s}<-{d}" for s, d in v) or "none"
    mark = lambda a: f"{a['count']}/15 ({'/'.join(str(v) for v in a['groups'].values())})"
    verdict = lambda c: "pass" if c["joint"] else "fail: " + names(c["failed"])
    p, Q = sc["primary"], {x: [q for q in sc["pairs"] if q["side"] == x] for x in SIDES}
    six = [q for q in Q["Y"] if q["target"]]
    out = ["### The six fixed pairs", "", "First letter: whose values. Second: whose total. O recipient, D donor.", "",
           "| Recipient | Donor | Donor total / own | OO | OD | DD | DO | OD failures against DD |", "| ---: | ---: | ---: | --- | --- | --- | --- | --- |"]
    out += [row(q["seed"], q["donor"], f"{q['scale']:.6f}", *(verdict(q["cells"][c]) for c in CELLS), q["OD_failures_against_DD"] or "OD passes") for q in six]
    out += ["", "Margins to the five inequalities, pp; negative means not met:", "",
            "| Pair | Cell | " + " | ".join(f"beats {k}" for k in REASONS[:3]) + " | keeps up with real | shift not over mean | J |",
            "| --- | --- |" + " ---: |" * 6]
    out += [row(f"{q['seed']}<-{q['donor']}", c, *(pp(q["cells"][c]["margins"][k]) for k in REASONS), pp(q["cells"][c]["values"]["J"]))
            for q in six for c in CELLS]
    out += ["", "Levels, % of the food eaten:", "", "| Pair | Cell | aligned | north | east | south | west | average shift | mean signal | blind |",
            "| --- | --- |" + " ---: |" * 8]
    out += [row(f"{q['seed']}<-{q['donor']}", c, *(f"{100 * q['cells'][c]['values'][k]:.6f}" for k in ("H",) + DIRS + ("average_shift", "mean", "blind")))
            for q in six for c in CELLS]
    out += ["", "Return to the recipient's total: own values OO - OD, donor values DO - DD, and own minus donor. pp.", "",
            "| Pair | Quantity | Own values | Donor values | Own minus donor |", "| --- | --- | ---: | ---: | ---: |"]
    out += [row(f"{q['seed']}<-{q['donor']}", LABEL[k], *(pp(q["effects"]["fraction"][k][e]) for e in ("own", "donor", "interaction")))
            for q in six for k in LABEL]
    out += ["", "The same for packing and overlap:", "", "| Pair | Part | Quantity | Own values | Donor values | Own minus donor |",
            "| --- | --- | --- | ---: | ---: | ---: |"]
    out += [row(f"{q['seed']}<-{q['donor']}", n, LABEL[k], *(pp(q["effects"][n][k][e]) for e in ("own", "donor", "interaction")))
            for q in six for n in SPLIT for k in ("H", "A0_minus_average_shift", "A0_minus_M")]
    out += ["", "### Losses elsewhere", "", "| Sensing-on pairs | Lost or gained | Of | Which |", "| --- | --- | ---: | --- |"]
    out += [row(name, f"{p[k]['count']} {'gained' if k == 'gained_ineligible' else 'lost'}", p[k]["of"], arrows(p[k]["pairs"])) for k, name in (
        ("targets", "**The six fixed pairs**"), ("target_reversal", "- three reversal pairs"), ("target_pulse", "- three pulse pairs, donor 56"),
        ("other_eligible", "**The other pairs that passed OO**"), ("same_recipients_other_donors", "- the six recipients with their other donors"),
        ("DD_and_DO_passed", "- DD and DO both passed"), ("DD_and_DO_failed", "- DD and DO both failed"),
        ("recipient_59_donor_56", "- 59 with donor 56"), ("recipient_56", "- recipient 56, all donors"), ("gained_ineligible", "Pairs that failed OO (53, 55)"))]
    out += ["", "### All pairs, OO to OD", ""]
    head = ["| Pairs | Of | OO passed | OD passes | Still passing | Lost | Gained | Still failing |", "| --- |" + " ---: |" * 7]
    line = lambda name, t: row(name, *(t[k] for k in ("of", "OO", "OD") + STATES))
    out += head
    for x in ("Y", "X"):
        t = sc["transitions"][x]
        out += [line(f"{x}, all", t["all"])] + [line(f"{x}, {g}", v) for g, v in t["by_group"].items()]
    t = sc["transitions"]["Y"]
    out += [line(f"Y, recipient {s}", v) for s, v in t["by_recipient"].items()] + [line(f"Y, total from {s}", v) for s, v in t["by_donor"].items()]
    out += ["", "| State | Outcome in the four cells | Pairs | Which |", "| --- | --- | ---: | --- |"]
    out += [row(x, k, len(v), arrows(v) if len(v) <= 20 else "see below") for x in ("Y", "X") for k, v in sorted(sc["cross_table"][x].items())]
    out += ["", "Recipients by number of passing donors, total (reversal/pulse/density):", "", "| State | Donors | OO | OD | DD | DO |", "| --- | --- | --- | --- | --- | --- |"]
    out += [row(x, v, *(mark(sc["recipient_counts"][x][c][k]) for c in CELLS)) for x in ("Y", "X")
            for k, v in (("any", "at least 1"), ("robust", "at least 3"), ("unanimous", "all 4"))]
    st = {(r["seed"], r["side"]): r for r in sc["recipients"]}
    out += ["", "| Recipient | Y: passing donors OO / OD / DD / DO | Y: OD passes with | Y: J, OD donor mean, pp | X: passing OO / OD / DD / DO | X: J, OD donor mean, pp |",
            "| ---: | --- | --- | ---: | --- | ---: |"]
    four = lambda r: " / ".join(str(r["passes"][c]) for c in CELLS)
    out += [row(s, four(st[(s, "Y")]), names(st[(s, "Y")]["OD_donors_passing"]), pp(st[(s, "Y")]["OD_values"]["J"]),
                four(st[(s, "X")]), pp(st[(s, "X")]["OD_values"]["J"])) for s in SEEDS]
    for x in ("Y", "X"):
        out += ["", f"### Every pair, {x}", "", "Failed inequalities in each cell; J in pp.", "",
                "| Recipient | Donor | Donor total / own | OO | OD | DD | DO | OO to OD | J OO | J OD | J DD | J DO |", "| ---: | ---: | ---: | --- | --- | --- | --- | --- |" + " ---: |" * 4]
        out += [row(q["seed"], q["donor"], f"{q['scale']:.6f}", *(verdict(q["cells"][c]) for c in CELLS), q["transition"].replace("_", " "),
                    *(pp(q["cells"][c]["values"]["J"]) for c in CELLS)) for q in Q[x]]
        ks = ("A0_minus_average_shift", "A0_minus_M", "A0_minus_B", "A0_minus_T", "average_shift_minus_M", "A0_minus_best_shift",
              "A0_minus_shift_north", "A0_minus_shift_east", "A0_minus_shift_south", "A0_minus_shift_west")
        out += ["", f"OD contrasts for every pair, {x}, pp (H is aligned):", "",
                "| Recipient | Donor | H, % eaten | H - avg shift | H - mean | H - blind | H - real | avg shift - mean | H - best shift | H - north | H - east | H - south | H - west |",
                "| ---: | ---: |" + " ---: |" * 11]
        out += [row(q["seed"], q["donor"], f"{100 * q['cells']['OD']['values']['H']:.6f}", *(pp(q["cells"]["OD"]["values"][k]) for k in ks)) for q in Q[x]]
        out += ["", f"Return to the recipient's total, {x}, own values (OO - OD) / donor values (DO - DD), pp:", "",
                "| Recipient | Donor | aligned | mean signal | aligned - average shift | aligned - mean signal | J | J, own minus donor |", "| ---: | ---: | --- | --- | --- | --- | --- | ---: |"]
        e = lambda q, k: "{} / {}".format(*(pp(q["effects"]["fraction"][k][n]) for n in ("own", "donor")))
        out += [row(q["seed"], q["donor"], *(e(q, k) for k in ("H", "mean", "A0_minus_average_shift", "A0_minus_M", "J")),
                    pp(q["effects"]["fraction"]["J"]["interaction"])) for q in Q[x]]
    out += ["", "### Direction and size of the return to the recipient's total", "",
            "Pairs whose two effects have the same or opposite sign (beyond 1e-12), and medians in pp.", "",
            "| State | Pairs | Quantity | Both up | Both down | Opposite | Unresolved | Median own | Median donor | Median difference |", "| --- | --- | --- |" + " ---: |" * 7]
    for x in ("Y", "X"):
        for name, m in sc["concordance"][x].items():
            out += [row(x, SETS[name], LABEL[k], *(m["fraction"][k][n] for n in ("both_positive", "both_negative", "opposite", "unresolved")),
                        *(pp(m["fraction"][k][n]["median"]) for n in ("own", "donor", "interaction"))) for k in LABEL]
    out += ["", "Averaged over donors first, then over 15 recipients, pp:", "", "| State | Part | Quantity | Effect | Median | Range | + / - | Group medians |",
            "| --- | --- | --- | --- | ---: | --- | --- | --- |"]
    cells = lambda s: (pp(s["median"]), f"{pp(s['min'])} to {pp(s['max'])}", f"{s['positive']}/{s['negative']}", " / ".join(pp(v) for v in s["group_medians"].values()))
    word = {"own": "own values", "donor": "donor values", "interaction": "own minus donor"}
    out += [row(x, n, LABEL[k], word[e], *cells(sc["summaries"][x]["effects"][n][k][e])) for x in ("Y", "X") for n in ("fraction",) + SPLIT
            for k in (LABEL if n == "fraction" else ("H", "A0_minus_average_shift", "A0_minus_M")) for e in word]
    out += ["", "### OD levels, contrasts and components", "", "Donor averages, then 15 recipients, pp.", "",
            "| State | Quantity | Median | Range | + / - | Group medians |", "| --- | --- | ---: | --- | --- | --- |"]
    out += [row(x, LABEL[k], *cells(sc["summaries"][x]["OD_values"][k])) for x in ("Y", "X") for k in LABEL]
    out += ["", "OD aligned reading against six references, packing and overlap:", "", "| State | Against | Packing median, pp | + / - | Overlap median, pp | + / - |",
            "| --- | --- | ---: | --- | ---: | --- |"]
    for x in ("Y", "X"):
        for k, v in AGAINST.items():
            u, w = (sc["summaries"][x]["OD_H_against"][n][k] for n in SPLIT)
            out.append(row(x, v, pp(u["median"]), f"{u['positive']}/{u['negative']}", pp(w["median"]), f"{w['positive']}/{w['negative']}"))
    out += ["", "| State | Movement forecast error, pp | Predicting zero, pp | Signs right |", "| --- | ---: | ---: | ---: |"]
    out += [row(x, f"{100 * f['MAE']:.6f}", f"{100 * f['MAE_zero']:.6f}", f"{f['sign_hits']}/15") for x, f in ((x, sc["forecast"][x]) for x in ("Y", "X"))]
    out += ["", "### Totals and similarity", "", "Gap: mean absolute difference between sorted OD and sorted OO cue values. Correlations: aligned OD cue.", "",
            "| Recipient | Donor | " + " | ".join(f"{x}: own total | {x}: donor total | {x}: scale | {x}: gap | {x}: r body | {x}: r food" for x in ("Y", "X")) + " |",
            "| ---: | ---: |" + " ---: |" * 12]
    at = {(q["seed"], q["side"], q["donor"]): q for q in sc["pairs"]}
    for s in SEEDS:
        for d in donors_of(s):
            c = []
            for x in ("Y", "X"):
                q = at[(s, x, d)]
                c += [f"{q['recipient_total']:.4f}", f"{q['donor_total']:.4f}", f"{q['scale']:.6f}", f"{q['own_gap']:.6f}",
                      f"{q['cue_body_correlation']['H']:+.3f}", f"{q['cue_food_correlation']['H']:+.3f}"]
            out.append(row(s, d, *c))
    return "\n".join(out)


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
        print("verdict", p["verdict"], "| six lost", p["targets"], "| others lost", p["other_eligible"], "| failed gates", sc["failed_gates"])
        print("Y", sc["transitions"]["Y"]["all"], "| robust", sc["secondary_robustness"], "| forecast", sc["secondary_forecast"])
    return 0 if sc["valid"] else 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
