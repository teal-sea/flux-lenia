"""Offline scorer and table generator for the donor mirror study (Python standard library, no Git).

    python3 -B study/donor_mirror/score.py            # write results/score.json (new file only)
    python3 -B study/donor_mirror/score.py --check    # recompute, compare byte for byte
    python3 -B study/donor_mirror/score.py --tables   # print the generated tables of REPORT.md

Reads frozen/predictions.json, results/raw.json, results/arrivals/*.npy and the pinned earlier record
study/body_mirror/results/raw.json. Rules: PROTOCOL.md. Values are fractions of the food present
before the meal; tables show percentage points (pp), 100 times the fraction.
"""
from __future__ import annotations

import ast
import hashlib
import importlib.util
import json
import math
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location("body_mirror_score_base", HERE.parent / "body_mirror/score.py")
BS = importlib.util.module_from_spec(_spec)          # earlier counting helpers, unchanged
_spec.loader.exec_module(BS)

FROZEN, RAW, SCORE, ARRIVALS = (HERE / p for p in (
    "frozen/predictions.json", "results/raw.json", "results/score.json", "results/arrivals"))
PRIOR = HERE.parent / "body_mirror/results/raw.json"
PRIOR_SHA256 = "2df321cc16a26bef56f242e1c17a19bcbd49c6784dabd1d47e1e2ad8df21966e"
P, EPS, GROUPS, SEEDS, SIDES, DIRS = BS.P, BS.EPS, BS.GROUPS, BS.SEEDS, BS.SIDES, BS.DIRS
NEED_DONORS = 3
ARMS = ("H",) + DIRS + ("mean",)
WHERE = dict(zip(DIRS, ("north", "east", "south", "west")))
PRIOR_ARMS = tuple(f"{f}_{a}" for f in ("mirror", "hist") for a in ARMS) + ("real_H", "real_mean", "blind")
IDENT = ("seed", "side", "donor", "arm")
SHARED = ("state_sha256", "food_sha256", "donor_food_sha256", "cue_sha256", "features_sha256",
          "displacement_sha256", "gain")
NUMBERS = BS.NUMBERS
PARTS = ("J_above_p", "no_worse_than_real", "shift_no_better_than_mean")
SPLIT = ("A0_minus_average_shift", "A0_minus_M", "A0_minus_T", "A0_minus_O")
_need, _hex, _number, _mean = BS._need, BS._hex, BS._number, BS._mean


def donors_of(seed) -> tuple:
    """The four other seeds of the recipient's own group, ascending."""
    return tuple(d for g in GROUPS.values() if seed in g for d in g if d != seed)


def state_arms(seed) -> list:
    return [(d, a) for d in donors_of(seed) for a in ARMS] + [(None, "blind")]


KEYS = [(s, x, d, a) for s in SEEDS for x in SIDES for d, a in state_arms(s)]


# ------------------------------- validation -------------------------------
def _table(rows, what, old) -> dict:
    keys = [tuple(r.get(k) for k in IDENT) for r in rows]
    _need(keys == KEYS and all(type(k[0]) is int for k in keys), f"{what}: not the 750 registered rows in order")
    out = dict(zip(keys, rows))
    for (s, x, d, a), r in out.items():
        k, blind = (s, x, d, a), a == "blind"
        for h in ("state_sha256", "food_sha256"):
            _need(_hex(r.get(h)) and r[h] == old[(s, x, "blind")][h], f"{what}: {h} at {k}")
        _need(_hex(r.get("displacement_sha256")), f"{what}: displacement at {k}")
        for h in ("cue_sha256", "features_sha256", "donor_food_sha256"):
            _need(r.get(h, 0) is None if blind else _hex(r.get(h)), f"{what}: malformed {h} at {k}")
        _need(_number(r.get("gain")) and r["gain"] == (0 if blind else 10), f"{what}: gain at {k}")
        if blind:
            _need(r["displacement_sha256"] == old[(s, x, a)]["displacement_sha256"],
                  f"{what}: blind motion differs from the earlier record at {k}")
        else:
            _need(r["donor_food_sha256"] == old[(d, x, "blind")]["food_sha256"], f"{what}: donor food at {k}")
            if a == "mean":
                _need(r["cue_sha256"] == out[(s, x, d, "H")]["cue_sha256"], f"{what}: mean map at {k}")
    for s in SEEDS:
        for x in SIDES:
            _need(len({out[(s, x, d, a)]["cue_sha256"] for d, a in state_arms(s)}) == 21,
                  f"{what}: repeated cue at {s}{x}")
    return out


def index_prior(rows) -> dict:
    return {(r["seed"], r["side"], r["arm"]): r for r in rows if r["arm"] in PRIOR_ARMS}


def validate(raw, frozen, foods, prior):
    """Raise ValueError unless every table is complete, ordered, bound and finite."""
    old = index_prior(prior)
    _need(len(old) == 30 * len(PRIOR_ARMS), "earlier record: missing rows")
    fz, rw = _table(frozen, "frozen", old), _table(raw, "raw", old)
    for k, r in fz.items():
        _need(_number(r.get("pred")) and (k[3] != "blind" or r["pred"] == 0), f"frozen: pred at {k}")
        for c in ("cue_body_correlation", "cue_food_correlation"):
            v = r.get(c, 0)
            _need(v is None if k[3] in ("mean", "blind") else _number(v), f"frozen: {c} at {k}")
    for k, r in rw.items():
        _need(all(_number(r.get(n)) for n in NUMBERS), f"raw: missing or non-finite number at {k}")
        _need(all(r[h] == fz[k][h] for h in SHARED), f"raw: differs from the freeze at {k}")
        _need(_hex(r.get("arrival_sha256")), f"raw: malformed arrival digest at {k}")
        _need(r["food_total"] > 0 and 0 <= r["fraction"] <= 1, f"raw: out of range at {k}")
        _need(abs(r["eaten"] / r["food_total"] - r["fraction"]) <= EPS, f"raw: fraction at {k}")
        _need(0 <= r["mass_drift"] < EPS and 0 <= r["arrival_drift"] < EPS, f"raw: mass drift at {k}")
        _need(r["min_density"] >= 0, f"raw: negative density at {k}")
        _need(abs(r["packing"] + r["overlap"] - r["fraction"]) <= EPS, f"raw: split at {k}")
        if k[3] == "blind":
            b = old[(k[0], k[1], "blind")]
            _need(r["arrival_sha256"] == b["arrival_sha256"] and abs(r["fraction"] - b["fraction"]) <= EPS,
                  f"raw: known blind result not reproduced at {k}")
    _need([(f.get("seed"), f.get("side"), f.get("donor")) for f in foods]
          == [(s, x, d) for s in SEEDS for x in SIDES for d in donors_of(s)]
          and all(_number(f.get(n)) for f in foods for n in ("donor_mean", "recipient_mean", "sorted_gap")),
          "frozen: food comparison table")
    return fz, rw, old


def arrival_digests(path) -> list[str]:
    """SHA256 of each of the 25 stored density maps, read without NumPy."""
    b, size = path.read_bytes(), 128 * 128 * 8
    _need(b[:8] == b"\x93NUMPY\x01\x00", f"{path.name}: not a version 1 npy file")
    start = 10 + int.from_bytes(b[8:10], "little")
    head = ast.literal_eval(b[10:start].decode("latin1").strip())
    _need(head == {"descr": "<f8", "fortran_order": False, "shape": (25, 128, 128)}, f"{path.name}: header")
    _need(len(b) == start + 25 * size, f"{path.name}: size")
    return [hashlib.sha256(b[start + i * size:start + (i + 1) * size]).hexdigest() for i in range(25)]


def check_arrivals(raw, folder, files=None) -> None:
    want = {}
    for r in raw:
        want.setdefault(f"{r['seed']}{r['side']}.npy", []).append(r["arrival_sha256"])
    _need({p.name for p in folder.iterdir()} == set(want), "arrival files: wrong set")
    for name, digests in want.items():
        _need(arrival_digests(folder / name) == digests, f"arrival file {name} differs from raw.json")
        _need(files is None or hashlib.sha256((folder / name).read_bytes()).hexdigest() == files[name],
              f"arrival file {name}: file digest")


# ------------------------------- contrasts -------------------------------
def rule_contrasts(A0, four, M, B, T) -> dict:
    """The quantities of the joint rule. The average of the four shifts is math.fsum(four) / 4."""
    S = math.fsum(four) / 4
    out = {"A0_minus_average_shift": A0 - S, "A0_minus_M": A0 - M, "A0_minus_B": A0 - B,
           "A0_minus_T": A0 - T, "average_shift_minus_M": S - M, "average_shift_minus_B": S - B,
           "M_minus_B": M - B}
    out["J"] = min(out["A0_minus_average_shift"], out["A0_minus_M"], out["A0_minus_B"])
    return out


def parts(c: dict) -> dict:
    out = {"J_above_p": c["J"] > P, "no_worse_than_real": c["A0_minus_T"] >= -P,
           "shift_no_better_than_mean": c["average_shift_minus_M"] <= P}
    return dict(out, joint=all(out.values()))


def pair_contrasts(q: dict, o: dict) -> dict:
    """q: arm to number for one donor plus blind. o: earlier arm to number, same state."""
    four = [q[d] for d in DIRS]
    out = rule_contrasts(q["H"], four, q["mean"], q["blind"], o["real_H"])
    out.update({"A0_minus_best_shift": q["H"] - max(four), "best_shift_minus_M": max(four) - q["mean"],
                "T_minus_R": o["real_H"] - o["real_mean"], "T_minus_B": o["real_H"] - q["blind"],
                "A0_minus_O": q["H"] - o["hist_H"],
                "alignment_gain_minus_own": (q["H"] - q["mean"]) - (o["hist_H"] - o["hist_mean"])})
    out.update({f"A0_minus_shift_{WHERE[d]}": q["H"] - q[d] for d in DIRS})
    return out


def prior_decisions(prior) -> dict:
    """The joint rule of the preceding study, rebuilt from its raw fractions and its own blind."""
    old, out = index_prior(prior), {}
    for s in SEEDS:
        for x in SIDES:
            for f in ("hist", "mirror"):
                q = lambda a: old[(s, x, a)]["fraction"]
                c = rule_contrasts(q(f"{f}_H"), [q(f"{f}_{d}") for d in DIRS], q(f"{f}_mean"), q("blind"),
                                   q("real_H"))
                out[(s, x, f)] = {"contrasts": c, **parts(c)}
    return out


# ------------------------------- score -------------------------------
def score(raw, frozen, foods, prior, gates_ok) -> dict:
    fz, rw, old = validate(raw, frozen, foods, prior)
    food = {(f["seed"], f["side"], f["donor"]): f for f in foods}
    before = prior_decisions(prior)
    pairs, recipients = [], []
    for s in SEEDS:
        for x in SIDES:
            four = []
            for d in donors_of(s):
                new = lambda t, n: dict({a: t[(s, x, d, a)][n] for a in ARMS}, blind=t[(s, x, None, "blind")][n])
                then = lambda n: {a: old[(s, x, a)][n] for a in PRIOR_ARMS}
                q = new(rw, "fraction")
                c = pair_contrasts(q, then("fraction"))
                t = parts(c)
                t.update(aligned_above_real=c["A0_minus_T"] > P, near_own=c["A0_minus_O"] >= -P,
                         beats_best_shift=c["A0_minus_best_shift"] > P)
                t["joint_and_near_own"] = t["joint"] and t["near_own"]
                pr = new(fz, "pred")
                corr = {k: {a: fz[(s, x, d, a)][k] for a in ("H",) + DIRS}
                        for k in ("cue_body_correlation", "cue_food_correlation")}
                four.append({"seed": s, "side": x, "donor": d, "levels": q, "contrasts": c, "parts": t,
                             **{n: {k: v for k, v in pair_contrasts(new(rw, n), then(n)).items() if k in SPLIT}
                                for n in ("packing", "overlap")},
                             "predicted_A0_minus_average_shift": pr["H"] - math.fsum(pr[a] for a in DIRS) / 4,
                             **corr, **{k: food[(s, x, d)][k] for k in ("donor_mean", "recipient_mean", "sorted_gap")}})
            pairs += four
            avg = lambda get: math.fsum(get(q) for q in four) / 4
            passes = {k: sum(q["parts"][k] for q in four) for k in four[0]["parts"]}
            c = four[0]["contrasts"]
            helps = c["T_minus_R"] > P and c["T_minus_B"] > P
            recipients.append({
                "seed": s, "side": x, "passes": passes, "robust": {k: n >= NEED_DONORS for k, n in passes.items()},
                "joint_donors": [q["donor"] for q in four if q["parts"]["joint"]], "real_map_helps": helps,
                "donor_means": {k: avg(lambda q: q["contrasts"][k]) for k in c},
                "donor_range": {k: [min(q["contrasts"][k] for q in four), max(q["contrasts"][k] for q in four)]
                                for k in c},
                "packing": {k: avg(lambda q: q["packing"][k]) for k in SPLIT},
                "overlap": {k: avg(lambda q: q["overlap"][k]) for k in SPLIT},
                "predicted_A0_minus_average_shift": avg(lambda q: q["predicted_A0_minus_average_shift"]),
                "earlier": {name: before[(s, x, f)] for name, f in (("own_values", "hist"), ("fixed_values", "mirror"))}})
    rules, summaries, transitions, forecast, pair_signs = {}, {}, {}, {}, {}
    for x in SIDES:
        R = {r["seed"]: r for r in recipients if r["side"] == x}
        Q = [q for q in pairs if q["side"] == x]
        of = lambda fn: {s: fn(R[s]) for s in SEEDS}
        rules[x] = {k: BS.agreement(of(lambda r: r["robust"][k])) for k in R[51]["robust"]}
        rules[x].update(all_four=BS.agreement(of(lambda r: r["passes"]["joint"] == 4)),
                        any_donor=BS.agreement(of(lambda r: r["passes"]["joint"] > 0)),
                        joint_and_real_map_helps=BS.agreement(of(lambda r: r["robust"]["joint"] and r["real_map_helps"])))
        summaries[x] = {k: BS.summary(of(lambda r: r["donor_means"][k])) for k in R[51]["donor_means"]}
        for n in ("packing", "overlap"):
            summaries[x][n] = {k: BS.summary(of(lambda r: r[n][k])) for k in SPLIT}
        pair_signs[x] = {k: {"positive": sum(q["contrasts"][k] > EPS for q in Q),
                             "negative": sum(q["contrasts"][k] < -EPS for q in Q),
                             "above_p": sum(q["contrasts"][k] > P for q in Q),
                             "at_least_minus_p": sum(q["contrasts"][k] >= -P for q in Q), "of": len(Q)}
                         for k in R[51]["donor_means"]}
        transitions[x] = {}
        for name in ("own_values", "fixed_values"):
            t = {"retained": [], "gained": [], "lost": [], "still_missed": []}
            for s in SEEDS:
                was, now = R[s]["earlier"][name]["joint"], R[s]["robust"]["joint"]
                t["retained" if was and now else "gained" if now else "lost" if was else "still_missed"].append(s)
            transitions[x][name] = t
        forecast[x] = BS.forecast_test(of(lambda r: r["donor_means"]["A0_minus_average_shift"]),
                                       of(lambda r: r["predicted_A0_minus_average_shift"]))
    valid, main_rule = gates_ok is True, rules["Y"]["joint"]
    return {"schema": "donor-mirror-score/1", "valid": valid, "practical_floor_fraction": P,
            "deadband_fraction": EPS,
            "primary": {"question": "Y: at least 3 of 4 donors each meet J > p, A0-T >= -p and average "
                                    "shift - M <= p; 12/15 recipients and 3/5 in every group",
                        "verdict": "invalid" if not valid else "supported" if main_rule["pass"] else "not_supported",
                        **main_rule},
            "secondary_forecast": dict(forecast["Y"], **{"pass": bool(valid and forecast["Y"]["pass"])}),
            "forecast": forecast, "rules": rules, "transitions": transitions, "summaries": summaries,
            "pair_signs": pair_signs, "recipients": recipients, "pairs": pairs}


# ------------------------------- files -------------------------------
def load_prior() -> list:
    b = PRIOR.read_bytes()
    _need(hashlib.sha256(b).hexdigest() == PRIOR_SHA256, "the earlier record is not the pinned file")
    return json.loads(b)["rows"]


def load() -> dict:
    blob, rawb = FROZEN.read_bytes(), RAW.read_bytes()
    frozen, raw = json.loads(blob), json.loads(rawb)
    _need(raw["predictions_sha256"] == hashlib.sha256(blob).hexdigest(), "raw.json used different forecasts")
    for d in (frozen, raw):
        _need(d["gates"] and all(type(v) is bool for v in d["gates"].values()), "gates are missing")
    check_arrivals(raw["rows"], ARRIVALS, raw["arrival_files_sha256"])
    gates = {**{f"frozen: {k}": v for k, v in frozen["gates"].items()}, **raw["gates"]}
    return dict(score(raw["rows"], frozen["rows"], frozen["foods"], load_prior(), all(gates.values())),
                failed_gates=sorted(k for k, v in gates.items() if not v),
                protocol_commit=frozen["protocol_commit"], freeze_commit=raw["freeze_commit"],
                predictions_sha256=raw["predictions_sha256"], raw_sha256=hashlib.sha256(rawb).hexdigest())


LABEL = {"J": "J, smallest of the next three", "A0_minus_average_shift": "aligned - average shift",
         "A0_minus_M": "aligned - its mean signal", "A0_minus_B": "aligned - blind",
         "A0_minus_T": "aligned - real map", "A0_minus_O": "aligned - own values in body order",
         "alignment_gain_minus_own": "(aligned - mean signal) - the same with own values",
         "average_shift_minus_M": "average shift - mean signal", "average_shift_minus_B": "average shift - blind",
         "M_minus_B": "mean signal - blind", "A0_minus_best_shift": "aligned - best shift",
         "best_shift_minus_M": "best shift - mean signal", "A0_minus_shift_north": "aligned - north shift",
         "A0_minus_shift_east": "aligned - east shift", "A0_minus_shift_south": "aligned - south shift",
         "A0_minus_shift_west": "aligned - west shift", "T_minus_R": "real map - its mean signal",
         "T_minus_B": "real map - blind"}
RULE_LABEL = {"joint": "**All three parts, same donor**", "J_above_p": "Part 1: J > p",
              "no_worse_than_real": "Part 2: aligned - real map >= -p",
              "shift_no_better_than_mean": "Part 3: average shift - mean signal <= p",
              "aligned_above_real": "Aligned beats the real map by more than p",
              "beats_best_shift": "Aligned beats its best shift by more than p",
              "near_own": "Aligned - own values >= -p",
              "joint_and_near_own": "All three parts and near own values, same donors"}


def tables(sc: dict) -> str:
    pp = lambda v: f"{100 * v:+.6f}"
    mark = lambda a: f"{a['count']}/15 ({'/'.join(str(a['groups'][g]) for g in GROUPS)})"
    names = lambda v: ", ".join(map(str, v)) or "none"
    med = lambda v: sorted(v)[len(v) // 2] if len(v) % 2 else sum(sorted(v)[len(v) // 2 - 1:len(v) // 2 + 1]) / 2
    out = ["Recipients with at least 3 of 4 donors meeting each condition, total (reversal/pulse/density):", "",
           "| Condition | Y | X |", "| --- | ---: | ---: |"]
    out += [f"| {v} | {mark(sc['rules']['Y'][k])} | {mark(sc['rules']['X'][k])} |" for k, v in RULE_LABEL.items()]
    out += [f"| {v} | {mark(sc['rules']['Y'][k])} | {mark(sc['rules']['X'][k])} |" for k, v in (
        ("all_four", "All three parts with all 4 donors"), ("any_donor", "All three parts with any donor"),
        ("joint_and_real_map_helps", "Robust, and the real map helps beyond p"))]
    st = {(r["seed"], r["side"]): r for r in sc["recipients"]}
    pr = {(q["seed"], q["side"], q["donor"]): q for q in sc["pairs"]}
    for x in ("Y", "X"):
        out += ["", f"Per recipient, {x}. Each donor cell: parts 1, 2, 3 met (1) or not (0). Contrasts are "
                "donor means, pp.", "",
                "| Seed | Donor cells | Passing | Own values before | Fixed values before | J, donor mean | "
                "J, donor range | aligned - real | aligned - own | Real map helps |",
                "| ---: | --- | ---: | --- | --- | ---: | --- | ---: | ---: | --- |"]
        yes = lambda b: "pass" if b else "miss"
        for s in SEEDS:
            r = st[(s, x)]
            cells = " ".join(f"{d}:" + "".join(str(int(pr[(s, x, d)]["parts"][k])) for k in PARTS)
                             for d in donors_of(s))
            m, (lo, hi) = r["donor_means"], r["donor_range"]["J"]
            out.append(f"| {s} | {cells} | {r['passes']['joint']}/4 | {yes(r['earlier']['own_values']['joint'])} | "
                       f"{yes(r['earlier']['fixed_values']['joint'])} | {pp(m['J'])} | {pp(lo)} to {pp(hi)} | "
                       f"{pp(m['A0_minus_T'])} | {pp(m['A0_minus_O'])} | {'yes' if r['real_map_helps'] else 'no'} |")
    out += ["", "| State | Compared with | Retained | Gained | Lost | Still missed |",
            "| --- | --- | --- | --- | --- | --- |"]
    for x in ("Y", "X"):
        for k, v in (("own_values", "own values"), ("fixed_values", "fixed values")):
            t = sc["transitions"][x][k]
            out.append(f"| {x} | {v} | " + " | ".join(names(t[n]) for n in (
                "retained", "gained", "lost", "still_missed")) + " |")
    out += ["", "Donor means per recipient, then median and range over 15 recipients. Last columns count the 60 "
            "recipient-donor readings.", "",
            "| State | Contrast | Median, pp | Range, pp | + / - / unresolved | Beyond p + / - | "
            "Group medians, pp | Readings + / - | Readings >= -p |",
            "| --- | --- | ---: | --- | --- | --- | --- | --- | ---: |"]
    for x in ("Y", "X"):
        for k, v in LABEL.items():
            s, n = sc["summaries"][x][k], sc["pair_signs"][x][k]
            out.append(f"| {x} | {v} | {pp(s['median'])} | {pp(s['min'])} to {pp(s['max'])} | {s['positive']}/"
                       f"{s['negative']}/{s['unresolved']} | {s['above_p']}/{s['below_minus_p']} | "
                       + " / ".join(pp(s["group_medians"][g]) for g in GROUPS)
                       + f" | {n['positive']}/{n['negative']} | {n['at_least_minus_p']}/60 |")
    out += ["", "| State | Contrast | Packing median, pp | + / - | Overlap median, pp | + / - |",
            "| --- | --- | ---: | --- | ---: | --- |"]
    for x in ("Y", "X"):
        for k in SPLIT:
            u, v = (sc["summaries"][x][n][k] for n in ("packing", "overlap"))
            out.append(f"| {x} | {LABEL[k]} | {pp(u['median'])} | {u['positive']}/{u['negative']} | "
                       f"{pp(v['median'])} | {v['positive']}/{v['negative']} |")
    out += ["", "| State | Movement forecast error, pp | Predicting zero, pp | Signs right |",
            "| --- | ---: | ---: | ---: |"]
    out += [f"| {x} | {100 * f['MAE']:.6f} | {100 * f['MAE_zero']:.6f} | {f['sign_hits']}/15 |"
            for x, f in ((x, sc["forecast"][x]) for x in ("Y", "X"))]
    out += ["", "Pearson correlation of the raw cue map, median (range) over 60 readings:", "",
            "| State | With | aligned | north | east | south | west |", "| --- | --- | --- | --- | --- | --- | --- |"]
    for x in ("Y", "X"):
        for k, v in (("cue_body_correlation", "body density"), ("cue_food_correlation", "recipient food")):
            cells = []
            for a in ("H",) + DIRS:
                z = [q[k][a] for q in sc["pairs"] if q["side"] == x]
                cells.append(f"{med(z):+.3f} ({min(z):+.3f} to {max(z):+.3f})")
            out.append(f"| {x} | {v} | " + " | ".join(cells) + " |")
    out += ["", "Food values, before any cue. Gap: mean absolute difference between sorted donor and sorted "
            "recipient values.", "", "| Seed | Y: own mean | Y: donor means | Y: gaps | X: own mean | "
            "X: donor means | X: gaps |", "| ---: | ---: | --- | --- | ---: | --- | --- |"]
    for s in SEEDS:
        c = []
        for x in ("Y", "X"):
            q = [pr[(s, x, d)] for d in donors_of(s)]
            c += [f"{q[0]['recipient_mean']:.6f}", " ".join(f"{v['donor_mean']:.6f}" for v in q),
                  " ".join(f"{v['sorted_gap']:.6f}" for v in q)]
        out.append(f"| {s} | " + " | ".join(c) + " |")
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
        print("verdict", p["verdict"], "count", p["count"], "groups", p["groups"], "failed gates", sc["failed_gates"])
    return 0 if sc["valid"] else 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
