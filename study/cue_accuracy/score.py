"""Offline scorer for the food cue accuracy study (Python standard library only).

    python3 -B study/cue_accuracy/score.py            # write results/score.json (new file only)
    python3 -B study/cue_accuracy/score.py --check    # recompute, compare byte for byte
    python3 -B study/cue_accuracy/score.py --tables   # print the REPORT.md tables

Reads frozen/predictions.json and results/raw.json, nothing else. Rules: PROTOCOL.md.
All values are fractions of the food present before the meal; tables show percentage points.
"""
from __future__ import annotations

import hashlib
import json
import math
import re
import statistics
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
FROZEN, RAW, SCORE = (HERE / p for p in
                      ("frozen/predictions.json", "results/raw.json", "results/score.json"))
P = 1e-6            # practical floor, fraction (0.0001 percentage points), strict
EPS = 1e-12         # contrast sign deadband and numerical tolerance, fraction
NEED, NEED_GROUP = 12, 3
GROUPS = {"reversal": (51, 52, 53, 54, 55), "pulse": (56, 57, 58, 59, 60),
          "density": (61, 62, 63, 64, 65)}
SEEDS = tuple(s for g in GROUPS.values() for s in g)
SIDES = ("X", "Y")
SOURCES = ("home", "own", "foreign")
DIRS = ("N", "E", "S", "W")
CONTRASTS = ("D", "T_minus_M", "T_minus_B", "W_minus_B")
IDENT = ("seed", "side", "source", "food", "cue")
NUMBERS = ("fraction", "packing", "overlap", "mass_drift", "food_total", "eaten")


def cells() -> list[tuple[str, str, str]]:
    """The 55 registered (source, food, cue) cells of one recipient, in file order."""
    out = [("home", "H", c) for c in ("H",) + DIRS + ("mean", "blind")]
    for src in ("own", "foreign"):
        out += [(src, f, c) for f in DIRS for c in DIRS + ("mean", "blind")]
    return out


# ------------------------------- validation -------------------------------
def _number(v) -> bool:
    return type(v) in (int, float) and math.isfinite(v)


def _keyed(rows, what) -> dict:
    want = {(s, side, *c) for s in SEEDS for side in SIDES for c in cells()}
    out = {}
    for r in rows:
        if type(r.get("seed")) is not int:
            raise ValueError(f"{what}: seed is not an integer")
        k = tuple(r.get(i) for i in IDENT)
        if k not in want:
            raise ValueError(f"{what}: unregistered cell {k}")
        if k in out:
            raise ValueError(f"{what}: duplicate cell {k}")
        for d in ("state_sha256", "food_sha256"):
            if not (isinstance(r.get(d), str) and re.fullmatch("[0-9a-f]{64}", r[d])):
                raise ValueError(f"{what}: malformed {d} at {k}")
        out[k] = r
    if len(out) != len(want):
        raise ValueError(f"{what}: {len(want) - len(out)} registered cells missing")
    return out


def validate(raw, frozen) -> None:
    """Raise ValueError unless both tables are complete, finite, consistent and normalized."""
    fz, rw = _keyed(frozen, "frozen"), _keyed(raw, "raw")
    for k, r in fz.items():
        if not _number(r.get("pred")):
            raise ValueError(f"frozen: bad pred at {k}")
        if k[4] == "blind" and r["pred"] != 0:
            raise ValueError(f"frozen: blind forecast is not zero at {k}")
    for k, r in rw.items():
        for n in NUMBERS:
            if not _number(r.get(n)):
                raise ValueError(f"raw: bad {n} at {k}")
        if any(r[d] != fz[k][d] for d in ("state_sha256", "food_sha256")):
            raise ValueError(f"raw: digest differs from the forecast at {k}")
        if not r["food_total"] > 0 or not 0 <= r["fraction"] <= 1:
            raise ValueError(f"raw: out of range at {k}")
        if abs(r["eaten"] / r["food_total"] - r["fraction"]) > EPS:
            raise ValueError(f"raw: fraction is not eaten/food_total at {k}")
        if not 0 <= r["mass_drift"] < EPS:
            raise ValueError(f"raw: mass drift at {k}")
        if abs(r["packing"] + r["overlap"] - r["fraction"]) > EPS:
            raise ValueError(f"raw: packing + overlap differs from the meal at {k}")


# ------------------------------- contrasts -------------------------------
def _mean(v) -> float:
    v = list(v)
    return math.fsum(v) / len(v)


def _means(rows, field) -> dict:
    """T truthful map, W wrong map, M location-free mean cue, B blind; one recipient, one source."""
    spatial = [r for r in rows if r["cue"] not in ("mean", "blind")]
    out = {"T": _mean(r[field] for r in spatial if r["cue"] == r["food"]),
           "W": _mean(r[field] for r in spatial if r["cue"] != r["food"]),
           "M": _mean(r[field] for r in rows if r["cue"] == "mean"),
           "B": _mean(r[field] for r in rows if r["cue"] == "blind")}
    return dict(out, D=out["T"] - out["W"], T_minus_M=out["T"] - out["M"],
                T_minus_B=out["T"] - out["B"], W_minus_B=out["W"] - out["B"])


def state_contrasts(rows, source) -> dict:
    rows = [r for r in rows if r["source"] == source]
    out = _means(rows, "fraction")
    out["J"] = min(out["D"], out["T_minus_M"], out["T_minus_B"])
    for part in ("packing", "overlap"):
        out[part] = {k: v for k, v in _means(rows, part).items() if k in CONTRASTS}
    return out


def agreement(values: dict, sign: int) -> dict:
    """Strict: sign * value > P in at least 12 of 15 seeds and at least 3 of 5 in every group."""
    if set(values) != set(SEEDS):
        raise ValueError("agreement needs all 15 seeds")
    hit = {s: sign * values[s] > P for s in SEEDS}
    groups = {g: sum(hit[s] for s in m) for g, m in GROUPS.items()}
    n = sum(hit.values())
    return {"count": n, "of": len(SEEDS), "groups": groups,
            "pass": n >= NEED and min(groups.values()) >= NEED_GROUP}


def summary(values: dict) -> dict:
    v = [values[s] for s in SEEDS]
    return {"median": statistics.median(v), "min": min(v), "max": max(v), "mean": _mean(v),
            "group_means": {g: _mean(values[s] for s in m) for g, m in GROUPS.items()},
            "positive": sum(x > EPS for x in v), "negative": sum(x < -EPS for x in v),
            "unresolved": sum(abs(x) <= EPS for x in v)}


def forecast_test(obs: dict, pred: dict) -> dict:
    """Success only if MAE is strictly below predicting zero and 12 of 15 signs are resolved and
    right. A value inside the deadband counts as a miss, never as a dropped seed."""
    err = {s: abs(obs[s] - pred[s]) for s in SEEDS}
    hit = {s: abs(obs[s]) > EPS and abs(pred[s]) > EPS and (obs[s] > 0) == (pred[s] > 0)
           for s in SEEDS}
    mae, zero = _mean(err.values()), _mean(abs(obs[s]) for s in SEEDS)
    return {"MAE": mae, "MAE_zero": zero, "sign_hits": sum(hit.values()),
            "denominator": len(SEEDS), "resolved": sum(abs(obs[s]) > EPS for s in SEEDS),
            "groups": {g: {"MAE": _mean(err[s] for s in m), "MAE_zero": _mean(abs(obs[s]) for s in m),
                           "sign_hits": sum(hit[s] for s in m)} for g, m in GROUPS.items()},
            "pass": mae < zero and sum(hit.values()) >= NEED}


def movement_residuals(raw, pred) -> dict:
    """One recipient, one source: (meal minus blind meal at the same food) against pred."""
    blind = {r["food"]: r["fraction"] for r in raw if r["cue"] == "blind"}
    act = {(r["food"], r["cue"]): r["fraction"] - blind[r["food"]] for r in raw
           if r["cue"] != "blind"}
    fc = {(r["food"], r["cue"]): r["pred"] for r in pred if r["cue"] != "blind"}
    return {"mean_abs_change": _mean(abs(v) for v in act.values()),
            "mean_abs_residual": _mean(abs(v - fc[k]) for k, v in act.items()),
            "mean_residual": _mean(v - fc[k] for k, v in act.items())}


# ------------------------------- verdicts -------------------------------
def score(raw, frozen, gates_ok: bool) -> dict:
    validate(raw, frozen)
    by_raw, by_fz = {}, {}
    for table, rows in ((by_raw, raw), (by_fz, frozen)):
        for r in rows:
            table.setdefault((r["seed"], r["side"], r["source"]), []).append(r)
    states, pred_D, val = [], {}, {}
    for seed in SEEDS:
        for side in SIDES:
            for src in SOURCES:
                k = (seed, side, src)
                c = state_contrasts(by_raw[k], src)
                pD = _means(by_fz[k], "pred")["D"]
                states.append(dict(c, seed=seed, side=side, source=src, predicted_D=pD,
                                   movement=movement_residuals(by_raw[k], by_fz[k])))
                pred_D[k], val[k] = pD, c
    packing_ok = all(abs(r["packing"]["D"]) <= EPS for r in states if r["source"] != "home")
    valid = gates_ok is True and packing_ok

    def col(side, src, q):
        return {s: val[(s, side, src)][q] for s in SEEDS}

    rules, summaries, forecasts, residuals = {}, {}, {}, {}
    for side in SIDES:
        for src in SOURCES:
            name = f"{side}_{src}"
            rules[name], summaries[name] = {}, {}
            for q in ("J",) + CONTRASTS:
                v = col(side, src, q)
                rules[name][f"{q}_above_p"] = agreement(v, +1)
                rules[name][f"{q}_below_minus_p"] = agreement(v, -1)
                summaries[name][q] = summary(v)
            for part in ("packing", "overlap"):
                summaries[name][part] = {q: summary({s: val[(s, side, src)][part][q] for s in SEEDS})
                                         for q in CONTRASTS}
            forecasts[name] = forecast_test(col(side, src, "D"),
                                            {s: pred_D[(s, side, src)] for s in SEEDS})
            sub = [r["movement"] for r in states if (r["side"], r["source"]) == (side, src)]
            residuals[name] = {k: _mean(m[k] for m in sub) for k in sub[0]}

    hist, home = [], []
    for s in SEEDS:
        D = {(side, src): val[(s, side, src)]["D"] for side in SIDES for src in SOURCES}
        hist.append({"seed": s, "Y_minus_X": {src: D["Y", src] - D["X", src] for src in SOURCES},
                     "within_donor": ((D["Y", "own"] - D["X", "foreign"])
                                      + (D["Y", "foreign"] - D["X", "own"])) / 2})
        for side in SIDES:
            h, o = val[(s, side, "home")], val[(s, side, "own")]
            home.append({"seed": s, "side": side, **{f"{q}_home_minus_own_displaced": h[q] - o[q]
                                                     for q in ("T", "J") + CONTRASTS}})
    hsum = {src: summary({r["seed"]: r["Y_minus_X"][src] for r in hist}) for src in SOURCES}
    hsum["within_donor"] = summary({r["seed"]: r["within_donor"] for r in hist})
    psum = {side: {k: summary({r["seed"]: r[k] for r in home if r["side"] == side})
                   for k in home[0] if k not in ("seed", "side")} for side in SIDES}
    wager = agreement({r["seed"]: r["T_minus_B_home_minus_own_displaced"] for r in home
                       if r["side"] == "Y"}, +1)
    ok = rules["Y_foreign"]["J_above_p"]["pass"]
    fprim = dict(forecasts["Y_foreign"])
    fprim["pass"] = bool(valid and fprim["pass"])
    return {"schema": "cue-accuracy-score/1", "valid": valid,
            "practical_floor_fraction": P, "deadband_fraction": EPS,
            "packing_cancels_in_displaced_accuracy": packing_ok,
            "primary": {"question": "J > p in Y on the foreign pattern, 12/15 and 3/5 per group",
                        "verdict": "invalid" if not valid else "supported" if ok
                        else "not_supported", **rules["Y_foreign"]["J_above_p"]},
            "forecast": {"primary": fprim, "all": forecasts, "movement_residuals": residuals},
            "rules": rules, "summaries": summaries, "states": states,
            "history": {"rows": hist, "summaries": hsum},
            "home_minus_displaced": {"rows": home, "summaries": psum,
                                     "wager_Y_sensing_gain_larger_at_home": wager}}


# ------------------------------- files -------------------------------
def load() -> dict:
    blob = FROZEN.read_bytes()
    frozen, raw = json.loads(blob), json.loads(RAW.read_bytes())
    if raw["predictions_sha256"] != hashlib.sha256(blob).hexdigest():
        raise SystemExit("raw.json was measured against different forecasts")
    gates = raw["gates"]
    if not gates or any(type(v) is not bool for v in gates.values()):
        raise SystemExit("raw.json gates are missing or not boolean")
    out = score(raw["rows"], frozen["rows"], all(gates.values()))
    return dict(out, failed_gates=sorted(k for k, v in gates.items() if not v),
                predictions_sha256=raw["predictions_sha256"], freeze_commit=raw["freeze_commit"],
                raw_sha256=hashlib.sha256(RAW.read_bytes()).hexdigest())


def tables(sc: dict) -> str:
    pp = lambda v: f"{100 * v:+.6f}"
    mark = lambda a: f"{a['count']}/15 ({'/'.join(str(a['groups'][g]) for g in GROUPS)})"
    out = ["| State | Food pattern | Quantity | Median, pp | Range, pp | Above floor | Below minus floor |",
           "| --- | --- | --- | ---: | --- | ---: | ---: |"]
    for name, q in ((n, q) for n in sc["rules"] for q in ("J",) + CONTRASTS):
        s, r = sc["summaries"][name][q], sc["rules"][name]
        out.append(f"| {name[0]} | {name[2:]} | {q} | {pp(s['median'])} | {pp(s['min'])} to "
                   f"{pp(s['max'])} | {mark(r[q + '_above_p'])} | {mark(r[q + '_below_minus_p'])} |")
    st = {(r["seed"], r["side"], r["source"]): r for r in sc["states"]}
    for side in SIDES:
        out += ["", f"Per seed, {side}, pp:", "",
                "| Seed | D foreign | T-M foreign | T-B foreign | J foreign | forecast D foreign "
                "| D own | J own | D home | T-B home | J home |", "| ---: |" + " ---: |" * 10]
        for s in SEEDS:
            f, o, h = (st[(s, side, src)] for src in ("foreign", "own", "home"))
            vals = (f["D"], f["T_minus_M"], f["T_minus_B"], f["J"], f["predicted_D"], o["D"],
                    o["J"], h["D"], h["T_minus_B"], h["J"])
            out.append(f"| {s} | " + " | ".join(pp(v) for v in vals) + " |")
    out += ["", "Group means, pp:", "", "| State | Food pattern | Quantity | reversal | pulse | density |",
            "| --- | --- | --- | ---: | ---: | ---: |"]
    for name, q in ((n, q) for n in sc["rules"] for q in ("J", "D", "T_minus_B")):
        g = sc["summaries"][name][q]["group_means"]
        out.append(f"| {name[0]} | {name[2:]} | {q} | " + " | ".join(pp(g[k]) for k in GROUPS) + " |")
    out += ["", "| State | Food pattern | Contrast | Packing median, pp | Overlap median, pp |",
            "| --- | --- | --- | ---: | ---: |"]
    for name, q in ((n, q) for n in sc["rules"] for q in CONTRASTS):
        s = sc["summaries"][name]
        out.append(f"| {name[0]} | {name[2:]} | {q} | {pp(s['packing'][q]['median'])} | "
                   f"{pp(s['overlap'][q]['median'])} |")
    out += ["", "| State | Food pattern | Forecast MAE of D, pp | Predict zero, pp | Signs right |",
            "| --- | --- | ---: | ---: | ---: |"]
    for name, f in sc["forecast"]["all"].items():
        out.append(f"| {name[0]} | {name[2:]} | {100 * f['MAE']:.6f} | {100 * f['MAE_zero']:.6f} | "
                   f"{f['sign_hits']}/15 |")
    out += ["", "| Seed | Y-X, home | Y-X, own | Y-X, foreign | Within donor |",
            "| ---: | ---: | ---: | ---: | ---: |"]
    for r in sc["history"]["rows"]:
        d = r["Y_minus_X"]
        out.append(f"| {r['seed']} | {pp(d['home'])} | {pp(d['own'])} | {pp(d['foreign'])} | "
                   f"{pp(r['within_donor'])} |")
    return "\n".join(out)


def main(argv) -> int:
    sc = load()
    text = json.dumps(sc, indent=1, sort_keys=True, allow_nan=False) + "\n"
    if "--tables" in argv:
        print(tables(sc))
    elif "--check" in argv:
        if SCORE.read_text() != text:
            raise SystemExit("score.json differs from the recomputed score")
        print("score.json reproduced byte for byte")
    else:
        with open(SCORE, "x") as f:
            f.write(text)
        print("verdict", sc["primary"]["verdict"], "count", sc["primary"]["count"],
              "groups", sc["primary"]["groups"], "failed gates", sc["failed_gates"])
    return 0 if sc["valid"] else 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
