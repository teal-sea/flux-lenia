"""Offline scorer for the body mirror study (Python standard library only, no Git needed).

    python3 -B study/body_mirror/score.py            # write results/score.json (new file only)
    python3 -B study/body_mirror/score.py --check    # recompute, compare byte for byte
    python3 -B study/body_mirror/score.py --tables   # print the REPORT.md tables

Reads frozen/predictions.json, results/raw.json and results/arrivals/*.npy. Rules: PROTOCOL.md.
Values are fractions of the food present before the meal; tables show percentage points.
"""
from __future__ import annotations

import ast
import hashlib
import json
import math
import re
import statistics
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
FROZEN, RAW, SCORE, ARRIVALS = (HERE / p for p in (
    "frozen/predictions.json", "results/raw.json", "results/score.json", "results/arrivals"))
P = 1e-6            # practical floor, fraction (0.0001 percentage points)
EPS = 1e-12         # sign deadband and numerical tolerance, fraction
NEED, NEED_GROUP = 12, 3
GROUPS = {"reversal": (51, 52, 53, 54, 55), "pulse": (56, 57, 58, 59, 60),
          "density": (61, 62, 63, 64, 65)}
SEEDS = tuple(s for g in GROUPS.values() for s in g)
SIDES = ("X", "Y")
DIRS = ("N", "E", "S", "W")
FAMILIES = ("mirror", "hist")
ARMS = tuple(f"{f}_{c}" for f in FAMILIES for c in ("H",) + DIRS + ("mean",)) + (
    "direct_H", "direct_mean", "real_H", "real_mean", "blind")
KEYS = [(s, x, a) for s in SEEDS for x in SIDES for a in ARMS]
SHARED = ("state_sha256", "food_sha256", "cue_sha256", "features_sha256", "displacement_sha256", "gain")
NUMBERS = ("fraction", "eaten", "food_total", "mass_drift", "arrival_drift", "min_density",
           "packing", "overlap")
PARTS = ("J_above_p", "no_worse_than_real", "shift_no_better_than_mean")
LINEAR = ("A0_minus_W", "A0_minus_M", "A0_minus_B", "A0_minus_T", "W_minus_M", "W_minus_B",
          "T_minus_R", "T_minus_B", "A0_minus_direct_H", "direct_H_minus_direct_mean",
          "polarity_difference")
MAXIMA = ("A0_minus_best_shift", "best_shift_minus_M", "best_shift_minus_W")


# ------------------------------- validation -------------------------------
def _number(v) -> bool:
    return type(v) in (int, float) and math.isfinite(v)


def _hex(v) -> bool:
    return isinstance(v, str) and re.fullmatch("[0-9a-f]{64}", v) is not None


def _need(ok, what) -> None:
    if not ok:
        raise ValueError(what)


def _table(rows, what) -> dict:
    keys = [(r.get("seed"), r.get("side"), r.get("arm")) for r in rows]
    _need(keys == KEYS and all(type(k[0]) is int for k in keys),
          f"{what}: rows are not the 510 registered rows in order")
    out = dict(zip(keys, rows))
    for k, r in out.items():
        blind = k[2] == "blind"
        for d in ("state_sha256", "food_sha256", "displacement_sha256"):
            _need(_hex(r.get(d)), f"{what}: malformed {d} at {k}")
        for d in ("cue_sha256", "features_sha256"):
            _need(r.get(d, 0) is None if blind else _hex(r.get(d)), f"{what}: malformed {d} at {k}")
        _need(_number(r.get("gain")) and r["gain"] == (0 if blind else 10), f"{what}: gain at {k}")
    for s in SEEDS:
        for x in SIDES:
            q = {a: out[(s, x, a)] for a in ARMS}
            for d in ("state_sha256", "food_sha256"):
                _need(len({r[d] for r in q.values()}) == 1, f"{what}: {d} varies within {s}{x}")
            for f in ("mirror", "hist", "direct", "real"):
                _need(q[f"{f}_mean"]["cue_sha256"] == q[f"{f}_H"]["cue_sha256"],
                      f"{what}: {f}_mean is not built from the unshifted map at {s}{x}")
            _need(q["real_H"]["cue_sha256"] == q["real_H"]["food_sha256"],
                  f"{what}: the real cue is not the edible map at {s}{x}")
            _need(len({r["cue_sha256"] for r in q.values()}) == 13, f"{what}: repeated cue at {s}{x}")
    return out


def validate(raw, frozen):
    """Raise ValueError unless both tables are complete, ordered, bound to each other and finite."""
    fz, rw = _table(frozen, "frozen"), _table(raw, "raw")
    for k, r in fz.items():
        _need(_number(r.get("pred")), f"frozen: bad pred at {k}")
        _need(k[2] != "blind" or r["pred"] == 0, f"frozen: blind forecast is not zero at {k}")
    for k, r in rw.items():
        _need(all(_number(r.get(n)) for n in NUMBERS), f"raw: missing or non-finite number at {k}")
        _need(all(r[d] == fz[k][d] for d in SHARED), f"raw: differs from the freeze at {k}")
        _need(_hex(r.get("arrival_sha256")), f"raw: malformed arrival digest at {k}")
        _need(r["food_total"] > 0 and 0 <= r["fraction"] <= 1, f"raw: out of range at {k}")
        _need(abs(r["eaten"] / r["food_total"] - r["fraction"]) <= EPS, f"raw: fraction at {k}")
        _need(0 <= r["mass_drift"] < EPS and 0 <= r["arrival_drift"] < EPS, f"raw: mass drift at {k}")
        _need(r["min_density"] >= 0, f"raw: negative density at {k}")
        _need(abs(r["packing"] + r["overlap"] - r["fraction"]) <= EPS, f"raw: split at {k}")
    return fz, rw


def arrival_digests(path) -> list[str]:
    """SHA256 of each of the 17 stored density maps, read without NumPy."""
    b = path.read_bytes()
    _need(b[:8] == b"\x93NUMPY\x01\x00", f"{path.name}: not a version 1 npy file")
    start = 10 + int.from_bytes(b[8:10], "little")
    head = ast.literal_eval(b[10:start].decode("latin1").strip())
    _need(head == {"descr": "<f8", "fortran_order": False, "shape": (17, 128, 128)},
          f"{path.name}: header")
    size = 128 * 128 * 8
    _need(len(b) == start + 17 * size, f"{path.name}: size")
    return [hashlib.sha256(b[start + i * size:start + (i + 1) * size]).hexdigest() for i in range(17)]


def check_arrivals(raw, folder) -> None:
    want = {}
    for r in raw:
        want.setdefault(f"{r['seed']}{r['side']}.npy", []).append(r["arrival_sha256"])
    _need({p.name for p in folder.iterdir()} == set(want), "arrival files: wrong set")
    for name, digests in want.items():
        _need(arrival_digests(folder / name) == digests, f"arrival file {name} differs from raw.json")


# ------------------------------- contrasts -------------------------------
def _mean(v) -> float:
    v = list(v)
    return math.fsum(v) / len(v)


def contrasts(q: dict, family: str) -> dict:
    """q maps arm to one number for one state. A0 aligned, W mean of four shifts, M mean signal,
    B blind, T real map, R real mean signal."""
    A0, M, B, T, Rm = q[f"{family}_H"], q[f"{family}_mean"], q["blind"], q["real_H"], q["real_mean"]
    four = [q[f"{family}_{d}"] for d in DIRS]
    W = math.fsum(four) / 4
    dH, dM = q["direct_H"], q["direct_mean"]
    out = {"A0_minus_W": A0 - W, "A0_minus_M": A0 - M, "A0_minus_B": A0 - B, "A0_minus_T": A0 - T,
           "W_minus_M": W - M, "W_minus_B": W - B, "T_minus_R": T - Rm, "T_minus_B": T - B,
           "A0_minus_direct_H": A0 - dH, "direct_H_minus_direct_mean": dH - dM,
           "polarity_difference": (A0 - M) - (dH - dM),
           "A0_minus_best_shift": A0 - max(four), "best_shift_minus_M": max(four) - M,
           "best_shift_minus_W": max(four) - W}
    out.update({f"A0_minus_shift_{d}": A0 - v for d, v in zip(DIRS, four)})
    out["J"] = min(out["A0_minus_W"], out["A0_minus_M"], out["A0_minus_B"])
    return out


def parts(c: dict) -> dict:
    """The three registered conditions for one state, and all of them together."""
    out = {"J_above_p": c["J"] > P, "no_worse_than_real": c["A0_minus_T"] >= -P,
           "shift_no_better_than_mean": c["W_minus_M"] <= P}
    return dict(out, joint=all(out.values()))


def agreement(hit: dict) -> dict:
    """At least 12 of 15 seeds and at least 3 of 5 in every group."""
    _need(set(hit) == set(SEEDS), "agreement needs all 15 seeds")
    groups = {g: sum(hit[s] for s in m) for g, m in GROUPS.items()}
    n = sum(hit.values())
    return {"count": n, "of": len(SEEDS), "groups": groups, "seeds": [s for s in SEEDS if hit[s]],
            "pass": n >= NEED and min(groups.values()) >= NEED_GROUP}


def summary(values: dict) -> dict:
    v = [values[s] for s in SEEDS]
    return {"median": statistics.median(v), "min": min(v), "max": max(v), "mean": _mean(v),
            "group_medians": {g: statistics.median(values[s] for s in m) for g, m in GROUPS.items()},
            "positive": sum(x > EPS for x in v), "negative": sum(x < -EPS for x in v),
            "unresolved": sum(abs(x) <= EPS for x in v),
            "above_p": sum(x > P for x in v), "below_minus_p": sum(x < -P for x in v)}


def forecast_test(obs: dict, pred: dict) -> dict:
    """Pass only if the mean absolute error is strictly below predicting zero and at least 12 of 15
    signs are resolved and right. An unresolved sign is a miss, never a dropped seed."""
    hit = {s: abs(obs[s]) > EPS and abs(pred[s]) > EPS and (obs[s] > 0) == (pred[s] > 0)
           for s in SEEDS}
    mae, zero = _mean(abs(obs[s] - pred[s]) for s in SEEDS), _mean(abs(obs[s]) for s in SEEDS)
    return {"MAE": mae, "MAE_zero": zero, "sign_hits": sum(hit.values()), "of": len(SEEDS),
            "groups": {g: sum(hit[s] for s in m) for g, m in GROUPS.items()},
            "pass": mae < zero and sum(hit.values()) >= NEED}


# ------------------------------- verdicts -------------------------------
def score(raw, frozen, gates_ok: bool) -> dict:
    fz, rw = validate(raw, frozen)
    states, val, pred = [], {}, {}
    for s in SEEDS:
        for x in SIDES:
            for f in FAMILIES:
                col = lambda t, n: {a: t[(s, x, a)][n] for a in ARMS}
                c = contrasts(col(rw, "fraction"), f)
                split = {n: {k: v for k, v in contrasts(col(rw, n), f).items() if k in LINEAR}
                         for n in ("packing", "overlap")}
                pD = contrasts(col(fz, "pred"), f)["A0_minus_W"]
                corr = {k: {p: fz[(s, x, f"{f}_{p}")][k] for p in ("H",) + DIRS}
                        for k in ("cue_body_correlation", "cue_food_correlation")}
                val[(s, x, f)] = dict(c, **split)
                pred[(s, x, f)] = pD
                states.append({"seed": s, "side": x, "family": f, "contrasts": c, "parts": parts(c),
                               **split, "predicted_A0_minus_W": pD, **corr})
    rules, summaries, forecasts = {}, {}, {}
    names = tuple(k for k in val[(51, "Y", "mirror")] if k not in ("packing", "overlap"))
    for x in SIDES:
        for f in FAMILIES:
            of = lambda fn: {s: fn(val[(s, x, f)]) for s in SEEDS}
            name = f"{x}_{f}"
            helps = lambda c: parts(c)["joint"] and c["T_minus_R"] > P and c["T_minus_B"] > P
            rules[name] = {k: agreement(of(lambda c: parts(c)[k])) for k in PARTS + ("joint",)}
            rules[name]["joint_and_real_map_helps"] = agreement(of(helps))
            summaries[name] = {k: summary(of(lambda c: c[k])) for k in names}
            for n in ("packing", "overlap"):
                summaries[name][n] = {k: summary(of(lambda c: c[n][k])) for k in LINEAR}
            forecasts[name] = forecast_test(of(lambda c: c["A0_minus_W"]),
                                            {s: pred[(s, x, f)] for s in SEEDS})
    r = rules["Y_mirror"]
    valid = gates_ok is True
    first = dict(forecasts["Y_mirror"])
    first["pass"] = bool(valid and first["pass"])
    return {"schema": "body-mirror-score/1", "valid": valid, "practical_floor_fraction": P,
            "deadband_fraction": EPS,
            "primary": {"question": "Y, fixed mirror: J > p, A0-T >= -p and W-M <= p in the same "
                                    "seed, 12/15 and 3/5 per group",
                        "verdict": "invalid" if not valid else
                        "supported" if r["joint"]["pass"] else "not_supported",
                        **r["joint"], "parts": {k: r[k] for k in PARTS},
                        "subset_real_map_also_helps": r["joint_and_real_map_helps"]},
            "forecast": {"primary": first, "all": forecasts},
            "rules": rules, "summaries": summaries, "states": states}


# ------------------------------- files -------------------------------
def load() -> dict:
    blob = FROZEN.read_bytes()
    frozen, raw = json.loads(blob), json.loads(RAW.read_bytes())
    _need(raw["predictions_sha256"] == hashlib.sha256(blob).hexdigest(),
          "raw.json was measured against different forecasts")
    for d in (frozen, raw):
        _need(d["gates"] and all(type(v) is bool for v in d["gates"].values()), "gates are missing")
    check_arrivals(raw["rows"], ARRIVALS)
    gates = {**{f"frozen: {k}": v for k, v in frozen["gates"].items()}, **raw["gates"]}
    return dict(score(raw["rows"], frozen["rows"], all(gates.values())),
                failed_gates=sorted(k for k, v in gates.items() if not v),
                protocol_commit=frozen["protocol_commit"], freeze_commit=raw["freeze_commit"],
                predictions_sha256=raw["predictions_sha256"],
                raw_sha256=hashlib.sha256(RAW.read_bytes()).hexdigest())


LABEL = {"J": "J, smallest of the next three", "A0_minus_W": "aligned - average shifted",
         "A0_minus_M": "aligned - its mean signal", "A0_minus_B": "aligned - blind",
         "A0_minus_T": "aligned - real map", "W_minus_M": "average shifted - mean signal",
         "W_minus_B": "average shifted - blind", "T_minus_R": "real map - its mean signal",
         "T_minus_B": "real map - blind", "A0_minus_direct_H": "aligned - same-direction map",
         "direct_H_minus_direct_mean": "same-direction map - its mean signal",
         "polarity_difference": "polarity difference", "A0_minus_best_shift": "aligned - best shift",
         "best_shift_minus_M": "best shift - mean signal",
         "best_shift_minus_W": "best shift - average shifted"}


def tables(sc: dict) -> str:
    pp = lambda v: f"{100 * v:+.6f}"
    grp = lambda d: "/".join(str(d[g]) for g in GROUPS)
    mark = lambda a: f"{a['count']}/15 ({grp(a['groups'])})"
    out = ["| State | Cue family | J > floor | No worse than real map | Shifts no better than mean "
           "| All three | and real map helps |", "| --- | --- | ---: | ---: | ---: | ---: | ---: |"]
    for n, r in sc["rules"].items():
        out.append(f"| {n[0]} | {n[2:]} | " + " | ".join(
            mark(r[k]) for k in PARTS + ("joint", "joint_and_real_map_helps")) + " |")
    out += ["", "| State | Cue family | Contrast | Median, pp | Range, pp | + / - / unresolved "
            "| Beyond floor + / - | Group medians, pp |", "| --- | --- | --- | ---: | --- | --- | --- | --- |"]
    for n, k in ((n, k) for n in sc["rules"] for k in LABEL):
        s = sc["summaries"][n][k]
        out.append(f"| {n[0]} | {n[2:]} | {LABEL[k]} | {pp(s['median'])} | {pp(s['min'])} to "
                   f"{pp(s['max'])} | {s['positive']}/{s['negative']}/{s['unresolved']} | "
                   f"{s['above_p']}/{s['below_minus_p']} | "
                   + " / ".join(pp(s["group_medians"][g]) for g in GROUPS) + " |")
    st = {(r["seed"], r["side"], r["family"]): r for r in sc["states"]}
    cols = ("A0_minus_W", "A0_minus_M", "A0_minus_B", "J", "A0_minus_T", "W_minus_M", "T_minus_R",
            "T_minus_B")
    for x, f in ((x, f) for x in ("Y", "X") for f in FAMILIES):
        out += ["", f"Per seed, {x}, {f}, pp:", "",
                "| Seed | " + " | ".join(k.replace("_minus_", "-") for k in cols)
                + " | forecast A0-W | Parts met | N | E | S | W |", "| ---: |" + " ---: |" * 14]
        for s in SEEDS:
            r = st[(s, x, f)]
            met = "".join("1" if r["parts"][k] else "0" for k in PARTS)
            out.append(f"| {s} | " + " | ".join(pp(r["contrasts"][k]) for k in cols)
                       + f" | {pp(r['predicted_A0_minus_W'])} | {met} | "
                       + " | ".join(pp(r["contrasts"][f"A0_minus_shift_{d}"]) for d in DIRS) + " |")
    out += ["", "Columns N, E, S, W: aligned minus that shifted copy.", "",
            "| State | Cue family | Contrast | Packing median, pp | + / - | Overlap median, pp | + / - |",
            "| --- | --- | --- | ---: | --- | ---: | --- |"]
    for n, k in ((n, k) for n in sc["rules"] for k in LINEAR):
        u, v = (sc["summaries"][n][t][k] for t in ("packing", "overlap"))
        out.append(f"| {n[0]} | {n[2:]} | {LABEL[k]} | {pp(u['median'])} | {u['positive']}/"
                   f"{u['negative']} | {pp(v['median'])} | {v['positive']}/{v['negative']} |")
    out += ["", "| State | Cue family | Forecast error, pp | Predicting zero, pp | Signs right |",
            "| --- | --- | ---: | ---: | ---: |"]
    for n, f in sc["forecast"]["all"].items():
        out.append(f"| {n[0]} | {n[2:]} | {100 * f['MAE']:.6f} | {100 * f['MAE_zero']:.6f} | "
                   f"{f['sign_hits']}/15 |")
    out += ["", "| State | Cue family | Correlation with | aligned | N | E | S | W |",
            "| --- | --- | --- | --- | --- | --- | --- | --- |"]
    for n in sc["rules"]:
        for k, name in (("cue_body_correlation", "body density"), ("cue_food_correlation", "real food")):
            cells = []
            for p in ("H",) + DIRS:
                v = [st[(s, n[0], n[2:])][k][p] for s in SEEDS]
                cells.append(f"{statistics.median(v):+.3f} ({min(v):+.3f} to {max(v):+.3f})")
            out.append(f"| {n[0]} | {n[2:]} | {name} | " + " | ".join(cells) + " |")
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
        print("verdict", p["verdict"], "count", p["count"], "groups", p["groups"],
              "failed gates", sc["failed_gates"])
    return 0 if sc["valid"] else 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
