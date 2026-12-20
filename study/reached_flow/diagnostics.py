#!/usr/bin/env python3
"""Post hoc descriptive diagnostics for the reached-state transfer study.

Stdlib only. Reads the tracked frozen forecasts and the tracked measurement record,
runs no engine and fits nothing to the forecast. Every number here is computed from
values that were already measured; nothing is a new outcome.

    python3 study/reached_flow/diagnostics.py           # print and write diagnostics.json
    python3 study/reached_flow/diagnostics.py --check   # recompute, compare with tracked file

All values are in percentage points (pp) of the checkpoint food unless named *_frac.
"""
import hashlib
import json
import math
import statistics
import sys
from itertools import combinations
from pathlib import Path

HERE = Path(__file__).resolve().parent
FROZEN = HERE / "frozen" / "predictions.json"
RAW = HERE / "results" / "raw.json"
OUT = HERE / "diagnostics.json"
PP = 100.0
GROUPS = {"reversal": range(51, 56), "pulse": range(56, 61), "density": range(61, 66)}
HISTORY = {
    "reversal": "archive 39e9cbdc, X control, Y switch; one run forked at step 150000 "
                "(gain order 0 then 10), so X and Y share steps 0..150000",
    "pulse": "archive da3a140e, X never (gain 0), Y always (gain 10); separate arms from "
             "the same spawn; the fork at step 1000 belongs to the unused pulse arm, so "
             "X and Y share no steps after spawn",
    "density": "archive 288df9ec, X normal_off (gain 0), Y normal_on (gain 10), "
               "threshold 0.3 in both; separate arms from the same spawn",
}


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def group_of(seed):
    return next(g for g, r in GROUPS.items() if seed in r)


def mae(xs):
    return sum(abs(x) for x in xs) / len(xs)


def pearson(x, y):
    mx, my = sum(x) / len(x), sum(y) / len(y)
    sxy = sum((a - mx) * (b - my) for a, b in zip(x, y))
    sxx = sum((a - mx) ** 2 for a in x)
    syy = sum((b - my) ** 2 for b in y)
    return sxy / math.sqrt(sxx * syy)


def ranks(v):
    order = sorted(range(len(v)), key=lambda i: v[i])
    r = [0.0] * len(v)
    i = 0
    while i < len(v):
        j = i
        while j + 1 < len(v) and v[order[j + 1]] == v[order[i]]:
            j += 1
        for t in range(i, j + 1):
            r[order[t]] = (i + j) / 2 + 1
        i = j + 1
    return r


def spearman(x, y):
    return pearson(ranks(x), ranks(y))


def sign(x):
    return (x > 0) - (x < 0)


def ordering(items):
    """items: list of (seed, observed, predicted). All distinct pairs, overlapping."""
    hit = miss = tie_obs = tie_pred = 0
    for (s1, o1, p1), (s2, o2, p2) in combinations(items, 2):
        so, sp = sign(o1 - o2), sign(p1 - p2)
        if so == 0:
            tie_obs += 1
        elif sp == 0:
            tie_pred += 1
        elif so == sp:
            hit += 1
        else:
            miss += 1
    return {"pairs": hit + miss + tie_obs + tie_pred, "concordant": hit,
            "discordant": miss, "ties_observed": tie_obs, "ties_predicted": tie_pred}


def r6(x):
    return float(f"{x:.6g}")


def compute():
    fz = json.loads(FROZEN.read_text())
    raw = json.loads(RAW.read_text())
    pred = {(r["seed"], r["side"]): r["threshold"] * PP for r in fz["rows"]}
    obs = {(r["seed"], r["side"]): (r["on"] - r["off"]) * PP for r in raw["rows"]}
    food = {(r["seed"], r["side"]): r["food_total"] for r in raw["rows"]}
    assert set(pred) == set(obs) and len(obs) == 30
    # cross-check R against the scorer's own rows
    for row in raw["score"]["rows"]:
        assert abs(row["R_X"] * PP - obs[(row["seed"], "X")]) < 1e-12
        assert abs(row["R_Y"] * PP - obs[(row["seed"], "Y")]) < 1e-12
    seeds = sorted({s for s, _ in obs})

    g = {s: obs[(s, "Y")] - obs[(s, "X")] for s in seeds}
    gh = {s: pred[(s, "Y")] - pred[(s, "X")] for s in seeds}
    gl = [g[s] for s in seeds]
    c_mean, c_median = statistics.fmean(gl), statistics.median(gl)
    pairs = []
    for s in seeds:
        pairs.append({
            "seed": s, "group": group_of(s), "g": r6(g[s]), "threshold": r6(gh[s]),
            "threshold_err": r6(abs(gh[s] - g[s])), "overshoot": r6(gh[s] - g[s]),
            "ratio_forecast_over_g": r6(gh[s] / g[s]),
            "median_const_err": r6(abs(c_median - g[s])),
            "threshold_closer_than_median_const": abs(gh[s] - g[s]) < abs(c_median - g[s]),
        })
    over = [gh[s] - g[s] for s in seeds]
    ratios = [gh[s] / g[s] for s in seeds]
    pair_summary = {
        "n_pairs": len(seeds),
        "threshold_mae": r6(mae(over)),
        "const_mean_g": r6(c_mean), "const_mean_mae": r6(mae([c_mean - x for x in gl])),
        "const_median_g": r6(c_median),
        "const_median_mae": r6(mae([c_median - x for x in gl])),
        "threshold_closer_than_median_const": sum(p["threshold_closer_than_median_const"]
                                                  for p in pairs),
        "overshoot_pairs": sum(o > 0 for o in over),
        "overshoot_mean": r6(statistics.fmean(over)),
        "overshoot_min_max": [r6(min(over)), r6(max(over))],
        "ratio_min_max": [r6(min(ratios)), r6(max(ratios))],
        "pearson_forecast_g": r6(pearson([gh[s] for s in seeds], gl)),
        "spearman_forecast_g": r6(spearman([gh[s] for s in seeds], gl)),
    }

    # Within side, across 15 seeds (three histories mixed within each side)
    within_side = {}
    for side in "XY":
        o = [obs[(s, side)] for s in seeds]
        p = [pred[(s, side)] for s in seeds]
        within_side[side] = {"n": 15, "pearson": r6(pearson(p, o)),
                             "spearman": r6(spearman(p, o)),
                             "observed_min_max": [r6(min(o)), r6(max(o))],
                             "predicted_min_max": [r6(min(p)), r6(max(p))]}

    # Within history cell (group x side, 5 states each)
    cells, all_levels = [], []
    cen_o, cen_p = [], []
    tot = {k: 0 for k in ("pairs", "concordant", "discordant", "ties_observed",
                          "ties_predicted")}
    for gname, rng in GROUPS.items():
        for side in "XY":
            ss = list(rng)
            o = [obs[(s, side)] for s in ss]
            p = [pred[(s, side)] for s in ss]
            med = statistics.median(o)
            loo = [abs(o[i] - statistics.median(o[:i] + o[i + 1:])) for i in range(5)]
            mo, mp = statistics.fmean(o), statistics.fmean(p)
            cen_o += [x - mo for x in o]
            cen_p += [x - mp for x in p]
            ordr = ordering(list(zip(ss, o, p)))
            for k in tot:
                tot[k] += ordr[k]
            cells.append({
                "group": gname, "side": side, "seeds": ss,
                "threshold_level_mae": r6(mae([a - b for a, b in zip(p, o)])),
                "cell_median_R": r6(med),
                "cell_median_mae": r6(mae([med - x for x in o])),
                "cell_median_leave_one_out_mae": r6(statistics.fmean(loo)),
                "observed_sd": r6(statistics.pstdev(o)),
                "pearson": r6(pearson(p, o)), "spearman": r6(spearman(p, o)),
                "ordering": ordr,
            })
            all_levels += [(abs(a - b), abs(med - b), l) for a, b, l in zip(p, o, loo)]
    within_history = {
        "cells": cells,
        "levels_n": 30,
        "threshold_level_mae": r6(statistics.fmean(a for a, _, _ in all_levels)),
        "cell_median_mae": r6(statistics.fmean(b for _, b, _ in all_levels)),
        "cell_median_leave_one_out_mae": r6(statistics.fmean(c for _, _, c in all_levels)),
        "states_threshold_closer_than_cell_median":
            sum(a < b for a, b, _ in all_levels),
        "centered_pearson_pooled": r6(pearson(cen_p, cen_o)),
        "ordering_total": tot,
    }

    units = {
        "R_definition": "R = (food eaten in one step with sensing on minus with sensing "
                        "off) / food present at the checkpoint",
        "pp": "percentage points of checkpoint food; 0.01 pp = 1e-4 as a fraction",
        "example_51X": {
            "food_total": food[(51, "X")],
            "eaten_on": raw["rows"][0]["eaten_on"], "eaten_off": raw["rows"][0]["eaten_off"],
            "R_pp": r6(obs[(51, "X")]),
        },
    }
    return {
        "schema": "reached-flow-diagnostics/1",
        "inputs_sha256": {"frozen/predictions.json": sha(FROZEN),
                          "results/raw.json": sha(RAW)},
        "status": "post hoc, descriptive; same data as the report; no new outcomes; "
                  "constants and cell medians use outcomes and are not registered baselines",
        "history_definition": HISTORY,
        "units": units,
        "pairs": pairs, "pair_summary": pair_summary,
        "within_side": within_side, "within_history": within_history,
    }


def main():
    res = compute()
    text = json.dumps(res, indent=1, sort_keys=True) + "\n"
    if "--check" in sys.argv:
        same = OUT.exists() and OUT.read_text() == text
        print("diagnostics.json matches recomputation:", same)
        sys.exit(0 if same else 1)
    OUT.write_text(text)
    ps, wh = res["pair_summary"], res["within_history"]
    print(json.dumps({"pair_summary": ps, "within_side": res["within_side"],
                      "within_history": {k: v for k, v in wh.items() if k != "cells"}},
                     indent=1, sort_keys=True))
    for c in wh["cells"]:
        print(c["group"], c["side"], c["threshold_level_mae"], c["cell_median_mae"],
              c["cell_median_leave_one_out_mae"], c["pearson"], c["spearman"],
              c["ordering"])


if __name__ == "__main__":
    main()
