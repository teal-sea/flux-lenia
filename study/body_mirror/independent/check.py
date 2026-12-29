"""Independent offline checker for the body-mirror cue study.

    python -B study/body_mirror/independent/check.py --repo CHECKOUT --out NEW.json

Rebuilds the cues from the saved bodies, rebuilds all 510 meals from the saved arrival densities
and the untouched food, checks identities, bindings and commit order, then scores the registered
rule. NumPy and the standard library only. It imports no runner, scorer or engine code and moves
no matter. The Git and JSON reading helpers follow the earlier cue_accuracy checker.

Exit 0: valid evidence (the answer may be yes or no). Exit 1: invalid evidence, reasons in the
output, no score. Exit 2: usage error or the output path exists.
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import math
import os
import re
import statistics
import subprocess
import sys
from pathlib import Path

for _v in ("OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "OMP_NUM_THREADS"):
    os.environ.setdefault(_v, "1")

import numpy as np  # noqa: E402

BASE = "8328106223d088dbf112f51c981f8bb4b4794139"
STUDY = "study/body_mirror"
FROZEN = f"{STUDY}/frozen/predictions.json"
RAW = f"{STUDY}/results/raw.json"
ARRIVALS = f"{STUDY}/results/arrivals"
LATER = (f"{STUDY}/results/score.json", f"{STUDY}/REPORT.md")
GROUPS = {
    "reversal": {"seeds": (51, 52, 53, 54, 55), "X": "control", "Y": "switch",
                 "root": "study/reached_flow/inputs/reversal/results/modal-51-55"},
    "pulse": {"seeds": (56, 57, 58, 59, 60), "X": "never", "Y": "always",
              "root": "study/reached_flow/inputs/pulse/results/modal-56-60"},
    "density": {"seeds": (61, 62, 63, 64, 65), "X": "normal_off", "Y": "normal_on",
                "root": "density/results/modal-61-65"},
}
SEEDS = tuple(s for g in GROUPS.values() for s in g["seeds"])
SIDES = ("X", "Y")
SHIFTS = ("N", "E", "S", "W")
ROLL = {"H": (0, 0), "N": (-32, 0), "E": (0, 32), "S": (32, 0), "W": (0, -32)}
ARMS = (*(f"{f}_{p}" for f in ("mirror", "hist") for p in ("H", *SHIFTS, "mean")),
        "direct_H", "direct_mean", "real_H", "real_mean", "blind")
ORDER = [(s, x, m) for s in SEEDS for x in SIDES for m in ARMS]
KEYS = frozenset(ORDER)
SHAPE = (17, 128, 128)
OUTCOMES = ("fraction", "eaten", "packing", "overlap", "mass_drift", "arrival_sha256")
NUMBERS = ("fraction", "eaten", "food_total", "mass_drift", "packing", "overlap")
BOUND = ("cue_sha256", "features_sha256", "displacement_sha256", "gain")
TOL = 1e-12          # identities and sign deadband, in fraction units
P = 1e-6             # practical floor
K, THETA = 0.05, 0.3
SHA = re.compile(r"[0-9a-f]{64}\Z")


class Malformed(ValueError):
    """The evidence cannot be read as the agreed record."""


class Failures(dict):
    """check name -> count and first examples. Empty means nothing failed."""

    def add(self, name, detail):
        e = self.setdefault(name, {"count": 0, "examples": []})
        e["count"] += 1
        if len(e["examples"]) < 5:
            e["examples"].append(str(detail)[:300])


# ------------------------------- reading -------------------------------
def strict_json(raw: bytes) -> dict:
    """One JSON object. Duplicate keys, NaN, infinities and overflow are errors."""
    def pairs(items):
        d = dict(items)
        if len(d) != len(items):
            raise Malformed("duplicate JSON key")
        return d

    def constant(name):
        raise Malformed(f"non-finite JSON number {name}")

    def real(text):
        v = float(text)
        if not math.isfinite(v):
            raise Malformed(f"non-finite JSON number {text[:40]}")
        return v
    try:
        obj = json.loads(raw.decode("utf-8"), object_pairs_hook=pairs, parse_constant=constant,
                         parse_float=real)
    except Malformed:
        raise
    except (ValueError, RecursionError) as e:
        raise Malformed(f"unreadable JSON: {e}") from None
    if type(obj) is not dict:
        raise Malformed("top level is not an object")
    return obj


def read_arrivals(blob: bytes):
    """The (17, 128, 128) stack, only from a plain C-order <f8 .npy of exactly that size."""
    f = io.BytesIO(blob)
    try:
        version = np.lib.format.read_magic(f)
        head = {(1, 0): np.lib.format.read_array_header_1_0,
                (2, 0): np.lib.format.read_array_header_2_0}[version](f)
    except (ValueError, KeyError) as e:
        raise Malformed(f"unreadable npy: {e}") from None
    shape, fortran, dtype = head
    body = blob[f.tell():]
    if shape != SHAPE or fortran or dtype.str != "<f8" or len(body) != 8 * math.prod(SHAPE):
        raise Malformed(f"npy must be C-order <f8 {SHAPE}, got {head}, {len(body)} bytes")
    return np.frombuffer(body, dtype="<f8").reshape(SHAPE)


def sha256(b) -> str:
    return hashlib.sha256(b).hexdigest()


def digest(a) -> str:
    return sha256(np.asarray(a, dtype="<f8").tobytes(order="C"))


def number(v):
    """float for a finite int or float that is not a bool, else None."""
    if type(v) not in (int, float):
        return None
    try:
        v = float(v)
    except OverflowError:
        return None
    return v if math.isfinite(v) else None


# ------------------------------- cues and meals -------------------------------
def rank_map(a, values):
    """values[i] goes to the site with the i-th smallest density."""
    out = np.empty(a.size, dtype=np.float64)
    out[np.argsort(a.ravel(order="C"), kind="stable")] = values
    return out.reshape(a.shape)


def raw_cues(a, F) -> dict:
    """The raw map each arm must have sensed. Mean arms carry their unshifted map; blind none.

    mirror and direct see only the density order. hist also sees the sorted food values, never
    where they were. Only the real family uses the food map itself."""
    levels = np.linspace(0.012, 0.021, a.size, dtype=np.float64)
    maps = {"mirror": rank_map(a, levels[::-1]), "direct": rank_map(a, levels),
            "hist": rank_map(a, np.sort(F.ravel(), kind="stable")[::-1]), "real": F}
    out = {}
    for arm in ARMS:
        family, _, pos = arm.partition("_")
        out[arm] = (None if arm == "blind" else maps[family] if pos == "mean"
                    else np.roll(maps[family], ROLL[pos], (0, 1)))
    return out


def uptake(a):
    return (1.0 - np.exp(-K * a)) * a ** 2 / (a ** 2 + THETA ** 2)


def uptake_slope(a):
    """Derivative of uptake with respect to density."""
    s = a ** 2 + THETA ** 2
    return K * np.exp(-K * a) * a ** 2 / s + (1.0 - np.exp(-K * a)) * 2.0 * a * THETA ** 2 / s ** 2


def total(x) -> float:
    return float(np.sum(x, dtype=np.float64))


def meal(a2, F, food_total) -> dict:
    """The meal, and its two parts, each from the arrived density and the untouched food."""
    b = uptake(a2)
    return {"eaten": total(F * b), "packing": total(b) / b.size,
            "overlap": total((F - food_total / F.size) * b) / food_total}


def reach(a):
    """Largest density that can arrive: every displacement is under one cell on each axis."""
    return sum(np.roll(a, (i, j), (0, 1)) for i in (-1, 0, 1) for j in (-1, 0, 1))


def pearson(x, y) -> float:
    x, y = x - x.mean(), y - y.mean()
    return float(np.sum(x * y) / math.sqrt(float(np.sum(x * x)) * float(np.sum(y * y))))


# ------------------------------- records -------------------------------
def _gates(doc, name, bad):
    g = doc.get("gates")
    if type(g) is not dict or not g or any(not k.strip() or v is not True for k, v in g.items()):
        bad.add("runner_gates", f"{name}: need a nonempty map of names to true, got {g!r:.200}")


def _index(doc, name, numbers, bad):
    """Rows by (seed, side, arm), or None when the table cannot be used."""
    rows = doc.get("rows")
    if type(rows) is not list:
        bad.add(f"{name}_schema", "rows is not a list")
        return None
    out, broken = {}, False
    for i, r in enumerate(rows):
        key = tuple(r.get(k) for k in ("seed", "side", "arm")) if type(r) is dict else (None,)
        if type(key[0]) is not int or any(type(k) is not str for k in key[1:]):
            bad.add(f"{name}_schema", f"row {i} identity {key!r:.100}")
            broken = True
        elif key not in KEYS or key in out:
            bad.add(f"{name}_coverage", f"row {i} {'repeated' if key in out else 'unregistered'} {key}")
            broken = True
        else:
            out[key] = r
            for n in (*numbers, "gain"):
                if number(r.get(n)) is None:
                    bad.add(f"{name}_schema", f"{key} {n}={r.get(n, 'missing')!r:.60}")
                    broken = True
    if len(out) != len(KEYS):
        bad.add(f"{name}_coverage", f"{len(KEYS) - len(out)} registered rows missing")
        broken = True
    if not broken and list(out) != ORDER:
        bad.add(f"{name}_order", "rows are not in the registered order")
    return None if broken else out


def _identity(rows, name, seed, side, want, bad):
    """Labels of one state against the maps rebuilt here."""
    st, cue_digest = want
    seen = {"features_sha256": {}, "displacement_sha256": {}}
    for arm in ARMS:
        key, r = (seed, side, arm), rows[seed, side, arm]
        if r.get("state_sha256") != st["state"] or r.get("food_sha256") != st["food"]:
            bad.add(f"{name}_identity", key)
        if number(r["gain"]) != (0.0 if arm == "blind" else 10.0):
            bad.add(f"{name}_gain", (key, r["gain"]))
        if arm == "blind":
            if any(k not in r or r[k] is not None for k in ("cue_sha256", "features_sha256")):
                bad.add(f"{name}_blind_null", key)
        elif r.get("cue_sha256") != cue_digest[arm]:
            other = [m for m, d in cue_digest.items() if d == r.get("cue_sha256")]
            bad.add(f"{name}_cue_digest", (key, "matches", other or "no registered cue"))
        for n, first in seen.items():
            v = r.get(n)
            if v is None and arm == "blind" and n == "features_sha256":
                continue
            if type(v) is not str or not SHA.fullmatch(v):
                bad.add(f"{name}_schema", (key, n, v))
            elif first.setdefault(v, arm) != arm:
                bad.add("motion_collision", (name, key, n, "same as", first[v]))


def check_records(frozen, raw, arrivals, states):
    """(cells, details, failures). arrivals(seed, side) returns the saved density stack."""
    bad = Failures()
    _gates(frozen, "frozen", bad)
    _gates(raw, "raw", bad)
    f = _index(frozen, "frozen", ("pred",), bad)
    r = _index(raw, "raw", NUMBERS, bad)
    if f is None or r is None:
        return None, {}, bad
    for key in ORDER:
        leak = set(f[key]) & set(OUTCOMES)
        if leak:
            bad.add("forecast_has_outcome", (key, sorted(leak)))
        differ = [n for n in BOUND if f[key].get(n) != r[key].get(n)]
        if differ:
            bad.add("frozen_raw_binding", (key, differ))
        if "pred" in r[key] and r[key]["pred"] != f[key]["pred"]:
            bad.add("frozen_raw_binding", (key, "pred"))

    worst = dict.fromkeys(("fraction", "eaten_as_fraction", "packing", "overlap", "decomposition",
                           "arrival_mass_relative", "reported_mass_drift", "calibration",
                           "forecast_arrival_identity"), 0.0)
    cells, per_state = {}, {}

    def limit(name, key, value, field, strict=False):
        worst[field] = max(worst[field], value)
        if not (value < TOL if strict else value <= TOL):
            bad.add(name, (key, field, value))

    for (seed, side), base in states.items():
        a, F = base["a"], base["F"]
        st = {**base, "food": digest(F)}
        ftotal, mass = total(F), total(a)
        if np.unique(a).size != a.size:
            bad.add("density_ties", (seed, side, a.size - np.unique(a).size))
        cues = raw_cues(a, F)
        cue_digest = {m: digest(c) for m, c in cues.items() if c is not None}
        _identity(f, "frozen", seed, side, (st, cue_digest), bad)
        _identity(r, "raw", seed, side, (st, cue_digest), bad)
        stack = arrivals(seed, side)
        ceiling, slope = reach(a) * (1 + TOL), F * uptake_slope(a)
        blind2 = stack[ARMS.index("blind")]
        preds, corr = [], {}
        for i, arm in enumerate(ARMS):
            key, row, a2 = (seed, side, arm), r[seed, side, arm], stack[i]
            v = {n: number(row[n]) for n in NUMBERS}
            pred = number(f[key]["pred"])
            cells[key] = {**{n: v[n] for n in ("fraction", "packing", "overlap")}, "pred": pred}
            if arm.partition("_")[2] in ROLL:
                corr[arm] = {"with_body": pearson(cues[arm], a), "with_food": pearson(cues[arm], F)}
            if row.get("arrival_sha256") != digest(a2):
                bad.add("arrival_digest", key)
            if not np.isfinite(a2).all() or a2.min() < 0:
                bad.add("arrival_values", key)
                continue
            if (a2 > ceiling).any():
                bad.add("arrival_reach", (key, int((a2 > ceiling).sum()), "cells above the local supply"))
            limit("arrival_mass", key, abs(total(a2) - mass) / mass, "arrival_mass_relative", True)
            if v["mass_drift"] < 0:
                bad.add("mass_drift", (key, v["mass_drift"]))
            limit("mass_drift", key, v["mass_drift"], "reported_mass_drift", True)
            if not (0 <= v["fraction"] <= 1 and 0 <= v["packing"] <= 1 and v["eaten"] >= 0):
                bad.add("fraction_range", key)
            if v["food_total"] <= 0 or abs(v["food_total"] - ftotal) > TOL * ftotal:
                bad.add("food_total", (key, v["food_total"], ftotal))
            m = meal(a2, F, ftotal)
            q = cells[key]["rebuilt"] = m["eaten"] / ftotal
            limit("meal_reconstruction", key, abs(v["fraction"] - q), "fraction")
            limit("meal_reconstruction", key, abs(v["eaten"] - m["eaten"]) / ftotal, "eaten_as_fraction")
            for n in ("packing", "overlap"):
                limit("meal_reconstruction", key, abs(v[n] - m[n]), n)
            limit("decomposition", key, abs(math.fsum((v["packing"], v["overlap"], -v["fraction"]))),
                  "decomposition")
            # Bilinear transport is linear in the mass, so the frozen first-order forecast is also
            # what the saved arrivals give when weighted by food times slope at the START density.
            # This ties each arrival to the displacement its forecast was frozen from.
            again = total(slope * (a2 - blind2)) / ftotal
            limit("forecast_arrival_identity", key, abs(again - pred), "forecast_arrival_identity")
            preds.append(pred)
        if cells[seed, side, "blind"]["pred"] != 0:
            bad.add("blind_forecast", (seed, side))
        for cue, arm in (("H", "real_H"), ("mean", "real_mean"), ("blind", "blind")):
            limit("calibration", (seed, side, arm),
                  abs(cells[seed, side, arm]["fraction"] - base["prior"][cue]), "calibration")
        preds.sort()
        moved = {c: r[seed, side, m].get("displacement_sha256") == base["prior_motion"][c]
                 for c, m in (("H", "real_H"), ("mean", "real_mean"), ("blind", "blind"))
                 if c in base["prior_motion"]}
        per_state[f"{seed}{side}"] = {
            "group": base["group"], "cue_correlations": corr, "body_food_correlation": pearson(a, F),
            "smallest_forecast_gap_between_arms": min((y - x for x, y in zip(preds, preds[1:])), default=None),
            "prior_native_forecast_abs": {
                c: abs(cells[seed, side, m]["pred"] - base["prior_pred"][c])
                for c, m in (("H", "real_H"), ("mean", "real_mean"))},
            "prior_native_motion_digest_equal": moved}
    return cells, {"largest_errors": worst, "states": per_state}, bad


# ------------------------------- readout -------------------------------
def conditions(c) -> dict:
    """The three parts of the rule. The gain is strict; the two losses may equal the floor."""
    return {"J_above_p": c["J"] > P, "within_p_of_native": c["A0_minus_T"] >= -P,
            "shifted_not_above_mean": c["W_minus_M"] <= P}


LINEAR = {  # contrast -> (plus, minus); each side is averaged over its arms
    "A0_minus_W": ("H", "NESW"), "A0_minus_M": ("H", ["mean"]), "A0_minus_B": ("H", ["blind"]),
    "A0_minus_T": ("H", ["real_H"]), "W_minus_M": ("NESW", ["mean"]), "W_minus_B": ("NESW", ["blind"]),
    "M_minus_B": (["mean"], ["blind"]), "T_minus_R": (["real_H"], ["real_mean"]),
    "T_minus_B": (["real_H"], ["blind"]), "A0_minus_direct": ("H", ["direct_H"]),
    "direct_minus_direct_mean": (["direct_H"], ["direct_mean"]),
    "direct_minus_B": (["direct_H"], ["blind"]),
}


def levels_of(cells, seed, side, family, field) -> dict:
    get = lambda m: cells[seed, side, m if "_" in m or m == "blind" else f"{family}_{m}"][field]  # noqa: E731
    out = {}
    for name, (plus, minus) in LINEAR.items():
        x, y = (math.fsum(get(m) for m in side_) / len(side_) for side_ in (plus, minus))
        out[name] = x - y
    out["spatial_gain_minus_direct"] = out["A0_minus_M"] - out["direct_minus_direct_mean"]
    return out


def state_record(cells, seed, side, family) -> dict:
    q = {m: cells[seed, side, m]["fraction"] for m in ARMS}
    shifts = {p: q[f"{family}_{p}"] for p in SHIFTS}
    best = max(SHIFTS, key=lambda p: shifts[p])
    c = levels_of(cells, seed, side, family, "fraction")
    c["J"] = min(c["A0_minus_W"], c["A0_minus_M"], c["A0_minus_B"])
    c["A0_minus_max_shift"] = q[f"{family}_H"] - shifts[best]
    c["max_shift_minus_M"] = shifts[best] - q[f"{family}_mean"]
    for p in SHIFTS:
        c[f"A0_minus_shift_{p}"] = q[f"{family}_H"] - shifts[p]
    cond = conditions(c)
    edge = {"J": c["J"] - P, "A0_minus_T": c["A0_minus_T"] + P, "W_minus_M": c["W_minus_M"] - P}
    return {"contrasts": c, "best_shift": best, "conditions": cond, "success": all(cond.values()),
            "packing": levels_of(cells, seed, side, family, "packing"),
            "overlap": levels_of(cells, seed, side, family, "overlap"),
            "within_1e-12_of_a_threshold": [k for k, v in edge.items() if abs(v) <= TOL],
            "levels": {"A0": q[f"{family}_H"], **shifts, "W": math.fsum(shifts.values()) / 4,
                       "M": q[f"{family}_mean"], "B": q["blind"], "T": q["real_H"], "R": q["real_mean"],
                       "D": q["direct_H"], "D_mean": q["direct_mean"]}}


def agreement(hit: dict) -> dict:
    """At least 12 of 15 seeds and at least 3 of 5 in every group."""
    by = {g: sum(bool(hit[s]) for s in v["seeds"]) for g, v in GROUPS.items()}
    return {"count": sum(by.values()), "n": len(SEEDS), "by_group": by,
            "seeds": [s for s in SEEDS if hit[s]],
            "pass": sum(by.values()) >= 12 and min(by.values()) >= 3}


def summary(v: dict) -> dict:
    return {"median": statistics.median(v.values()), "min": min(v.values()), "max": max(v.values()),
            "group_median": {g: statistics.median(v[s] for s in d["seeds"]) for g, d in GROUPS.items()},
            "above_p": agreement({s: x > P for s, x in v.items()}),
            "below_minus_p": agreement({s: x < -P for s, x in v.items()}),
            "positive": agreement({s: x > TOL for s, x in v.items()}),
            "negative": agreement({s: x < -TOL for s, x in v.items()}),
            "unresolved": [s for s, x in v.items() if abs(x) <= TOL]}


def forecast_check(cells, side, family) -> dict:
    """Aligned minus the average moved copy: frozen forecast against the measurement."""
    act, prd = ({s: levels_of(cells, s, side, family, n)["A0_minus_W"] for s in SEEDS}
                for n in ("fraction", "pred"))
    ok = {s: abs(act[s]) > TOL and abs(prd[s]) > TOL and (act[s] > 0) == (prd[s] > 0) for s in SEEDS}
    mae = math.fsum(abs(act[s] - prd[s]) for s in SEEDS) / 15
    zero = math.fsum(abs(act[s]) for s in SEEDS) / 15
    return {"mae": mae, "mae_of_zero": zero, "signs_correct": sum(ok.values()), "n": 15,
            "pass": mae < zero and sum(ok.values()) >= 12,
            "per_seed": {str(s): {"measured": act[s], "predicted": prd[s], "sign_correct": ok[s]}
                         for s in SEEDS}}


def score(cells) -> dict:
    families, forecast = {}, {}
    for family in ("mirror", "hist"):
        families[family], forecast[family] = {}, {}
        for side in SIDES:
            rec = {s: state_record(cells, s, side, family) for s in SEEDS}
            pick = lambda part, n: {s: rec[s][part][n] for s in SEEDS}  # noqa: E731
            wins = {s: rec[s]["success"] for s in SEEDS}
            native = [s for s in SEEDS if wins[s] and rec[s]["contrasts"]["T_minus_R"] > P
                      and rec[s]["contrasts"]["T_minus_B"] > P]
            families[family][side] = {
                "joint": {**agreement(wins), "with_native_gain_seeds": native},
                "components": {n: agreement(pick("conditions", n)) for n in rec[51]["conditions"]},
                "contrasts": {n: summary(pick("contrasts", n)) for n in rec[51]["contrasts"]},
                "packing": {n: summary(pick("packing", n)) for n in rec[51]["packing"]},
                "overlap": {n: summary(pick("overlap", n)) for n in rec[51]["overlap"]},
                "per_seed": {str(s): rec[s] for s in SEEDS}}
            forecast[family][side] = forecast_check(cells, side, family)
    moved = [k for k in ORDER if k[2] != "blind"]
    delta = {k: cells[k]["fraction"] - cells[(*k[:2], "blind")]["fraction"] for k in moved}
    return {"units": "fraction of the food present (times 100 = percentage points)",
            "practical_floor": P, "sign_deadband": TOL,
            "primary": families["mirror"]["Y"]["joint"], "families": families, "forecast": forecast,
            "forecast_all_arms": {
                "mae": math.fsum(abs(delta[k] - cells[k]["pred"]) for k in moved) / len(moved),
                "mae_of_zero": math.fsum(map(abs, delta.values())) / len(moved)}}



# ------------------------------- Git and published inputs -------------------------------
class Git:
    """Read-only Git access with small pack windows, no replacement objects, no inherited GIT_*."""

    def __init__(self, repo):
        self.repo = Path(repo)
        self.env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        self.env.update(GIT_NO_REPLACE_OBJECTS="1", GIT_OPTIONAL_LOCKS="0", GIT_NO_LAZY_FETCH="1",
                        GIT_TERMINAL_PROMPT="0", LC_ALL="C")

    def run(self, *args):
        return subprocess.run(["git", "-c", "core.packedGitWindowSize=16m", "-c",
                               "core.packedGitLimit=64m", "-c", "core.fsmonitor=false", *args],
                              cwd=self.repo, env=self.env, capture_output=True)

    def bytes(self, *args):
        p = self.run(*args)
        if p.returncode:
            raise Malformed(f"git {' '.join(args)[:200]}: {p.stderr.decode(errors='replace')[:200]}")
        return p.stdout

    def text(self, *args):
        return self.bytes(*args).decode("utf-8", "surrogateescape").strip()

    def blob(self, commit, path):
        return self.bytes("cat-file", "blob", f"{commit}:{path}")

    def has(self, commit, path):
        return self.run("cat-file", "-e", f"{commit}:{path}").returncode == 0

    def ancestor(self, a, b):
        return self.run("merge-base", "--is-ancestor", a, b).returncode == 0

    def names(self, *args):
        out = self.bytes(args[0], "-z", *args[1:]).decode("utf-8", "surrogateescape")
        return [n for n in out.split("\0") if n]

    def changed(self, a, b, *paths, only=None):
        return self.names("diff", "--no-renames", "--name-only",
                          *([f"--diff-filter={only}"] if only else []), a, b, "--", *paths)

    def touching(self, *paths):
        return self.text("log", "--no-merges", "--full-history", "--format=%H", "HEAD", "--", *paths).split()


PRIOR = "study/cue_accuracy"
IDENTITIES = "study/reached_flow/verification/archive-identities.json"
PINS = {
    f"{PRIOR}/results/raw.json": "0c0c044b49c4222f1e018cb3cc4abe4372ced5986f412258ae95a2a14ff74e97",
    f"{PRIOR}/run_cue.py": "193c49451c9b6d00d41ff5a64f71acdd98a49291869dc0209279967f36a9f172",
    IDENTITIES: "66740c5ebb2563c10f9dc11e36c3248f8f9ebe258bde84a3d059cf2382c6e2c8",
    "outputs/species/SPECIES_001_OSCILLIS_genome.json":
        "c5f81ab67ae9b646e0d21f51684a42d94e1bbe8c73a97fbdc7b68e9acaa2f3cb"}


def _labels(meta, group, side):
    """(labels are right, state digest promised by the archive) for one arm."""
    arm = GROUPS[group][side]
    ok = (meta["species"] == "SPECIES_001_OSCILLIS" and meta["steps"] == 300000 and
          meta["genome_sha256"] == PINS["outputs/species/SPECIES_001_OSCILLIS_genome.json"])
    if group == "reversal":
        return (ok and meta["gain"] == [0, 10] and meta["fork_step"] == 150000,
                meta["end_sha256"][SIDES.index(side)])
    i = meta["arms"].index(arm)
    if group == "pulse":
        ok = ok and meta["gains"][i] == ([0, 0] if side == "X" else [10, 10])
    else:
        ok = ok and meta["gains"][i] == (0 if side == "X" else 10) and meta["thresholds"][i] == 0.3
    return ok, meta["sha256"][arm]


def load_inputs(git) -> dict:
    """Bodies, food, identities and earlier native values, all read at the base commit."""
    def need(ok, what):
        if not ok:
            raise Malformed(f"published input check failed: {what}")

    blobs = {p: git.blob(BASE, p) for p in PINS}
    for p, want in PINS.items():
        need(sha256(blobs[p]) == want, p)
    ident = {(r["seed"], r["side"]): r for r in json.loads(blobs[IDENTITIES])}
    home = {(r["seed"], r["side"], r["cue"]): r["fraction"]
            for r in strict_json(blobs[f"{PRIOR}/results/raw.json"])["rows"] if r["source"] == "home"}
    old = strict_json(git.blob(BASE, f"{PRIOR}/frozen/predictions.json"))
    pred = {(r["seed"], r["side"], r["cue"]): r["pred"] for r in old["rows"] if r["source"] == "home"}
    motion = {(m["seed"], m["side"], m["cue"]): m["displacement_sha256"] for m in old["motions"]
              if m["source"] in ("own", "none")}
    out = {}
    for group, g in GROUPS.items():
        sums = dict(reversed(line.split(None, 1)) for line in
                    git.blob(BASE, f"{g['root']}/SHA256SUMS").decode().splitlines() if line.strip())
        for seed in g["seeds"]:
            mrel = f"records/{seed}/meta.json"
            mraw = git.blob(BASE, f"{g['root']}/{mrel}")
            need(sums.get(mrel) == sha256(mraw), f"{seed} meta checksum")
            meta = strict_json(mraw)
            need(meta["seed"] == seed, f"{seed} meta seed")
            for side in SIDES:
                rel = f"records/{seed}/{g[side]}.npz"
                blob, want = git.blob(BASE, f"{g['root']}/{rel}"), ident[seed, side]
                need(sums.get(rel) == sha256(blob) == want["file_sha256"], f"{seed}{side} file checksum")
                with np.load(io.BytesIO(blob), allow_pickle=False) as z:
                    need(sorted(z.files) == ["A", "F", "G"], f"{seed}{side} fields")
                    A, G, F = z["A"], z["G"], np.ascontiguousarray(z["F"])
                need([x.shape for x in (A, G, F)] == [(3, 128, 128), (9, 128, 128), (128, 128)]
                     and all(x.dtype == np.float64 and np.isfinite(x).all() for x in (A, G, F))
                     and A.min() >= 0 and F.min() >= 0 and F.sum() > 0, f"{seed}{side} arrays")
                d = hashlib.sha256()
                for x in (A, G, F):
                    d.update(np.asarray(x, dtype="<f8").tobytes(order="C"))
                ok, promised = _labels(meta, group, side)
                need(ok, f"{seed}{side} labels")
                need(d.hexdigest() == promised == want["state_sha256"], f"{seed}{side} state digest")
                out[seed, side] = {
                    "state": promised, "group": group, "F": F,
                    "a": np.asarray(A, dtype=np.float64).sum(axis=0),
                    "prior": {c: home[seed, side, c] for c in ("H", "mean", "blind")},
                    "prior_pred": {c: pred[seed, side, c] for c in ("H", "mean")},
                    "prior_motion": {c: motion[seed, side, c] for c in ("H", "mean", "blind")}}
    need(len({s["state"] for s in out.values()}) == 30, "30 distinct states")
    return out


# ------------------------------- commit order -------------------------------
def check_history(git, frozen, raw, bad) -> dict:
    """Base, source, forecasts alone, outcomes with arrivals, then score and report."""
    info = {"base": BASE, "head": git.text("rev-parse", "--verify", "HEAD^{commit}")}
    if git.run("cat-file", "-e", f"{BASE}^{{commit}}").returncode or not git.ancestor(BASE, "HEAD"):
        bad.add("published_base", f"{BASE} is not an ancestor of HEAD")
        return info
    dirty = git.names("status", "--porcelain=v1", "--untracked-files=all")
    if dirty:
        bad.add("worktree", f"not clean: {dirty[:5]}")
    if raw.get("predictions_sha256") != sha256((git.repo / FROZEN).read_bytes()):
        bad.add("predictions_digest", raw.get("predictions_sha256"))

    commits = {}
    for name, path in (("predictions", FROZEN), ("raw", RAW)):
        touched = git.touching(path)
        if len(touched) != 1:
            bad.add(f"{name}_history", f"{len(touched)} commits touch {path}; exactly one is allowed")
        elif not (git.has(touched[0], path) and git.has("HEAD", path)):
            bad.add(f"{name}_history", f"{path} is not kept in history")
        elif not git.blob(touched[0], path) == git.blob("HEAD", path) == (git.repo / path).read_bytes():
            bad.add(f"{name}_history", f"{path} differs between its commit, HEAD and disk")
        else:
            commits[name] = touched[0]
    pred_c, raw_c = commits.get("predictions"), commits.get("raw")
    freeze, protocol = raw.get("freeze_commit"), frozen.get("protocol_commit")
    info.update(predictions_commit=pred_c, raw_commit=raw_c, freeze_commit=freeze, protocol_commit=protocol)

    def commit(c):
        return (type(c) is str and re.fullmatch(r"[0-9a-f]{40}", c) is not None
                and git.run("cat-file", "-e", f"{c}^{{commit}}").returncode == 0)
    if not commit(freeze) or not git.has(freeze, FROZEN) or git.has(freeze, RAW):
        bad.add("freeze_commit", f"need a full commit id with forecasts and no outcome: {freeze!r:.80}")
        return info
    if not commit(protocol) or not git.has(protocol, f"{STUDY}/PROTOCOL.md") or git.has(protocol, FROZEN):
        bad.add("protocol_commit", f"need a full commit id with PROTOCOL.md and no forecasts: {protocol!r:.80}")
        return info
    if not pred_c or not raw_c:
        return info
    chain = (BASE, protocol, pred_c, freeze, raw_c)
    if not all(map(git.ancestor, chain, chain[1:])) or protocol == pred_c or freeze == raw_c:
        bad.add("commit_order", f"want base, protocol, forecasts, freeze, outcomes: {chain}")
        return info

    with_forecast = git.changed(f"{pred_c}^", pred_c, ".")
    if with_forecast != [FROZEN]:
        bad.add("freeze_commit_alone", f"committed with the forecasts: {with_forecast[:6]}")
    source = git.names("ls-tree", "-r", "--name-only", protocol, "--", STUDY)
    top = [n[len(STUDY) + 1:] for n in source]
    info["source_before_forecasts"] = source
    if not (any(n.startswith("test_") and n.endswith(".py") for n in top) and "score.py" in top
            and any(n.endswith(".py") and not n.startswith("test_") and n != "score.py" for n in top)):
        bad.add("source_before_forecasts", f"runner, scorer and tests must come first: {top}")
    skip = [f":(exclude){STUDY}/{d}" for d in ("frozen", "results", "independent")]
    edited = set(git.changed(protocol, raw_c, STUDY, *skip, only="a"))
    edited |= {n for n in git.changed(protocol, raw_c, STUDY, only="A")
               if n.endswith((".py", ".pth", ".so")) and "/independent/" not in n}
    if edited:
        bad.add("source_frozen", f"changed between protocol and outcomes: {sorted(edited)[:8]}")

    info["added_with_raw"] = [n for n in git.changed(freeze, raw_c, ".") if not n.startswith(ARRIVALS)]
    early = [n for n in LATER if git.has(raw_c, n)
             or any(not git.ancestor(raw_c, c) for c in git.touching(n))]
    if early:
        bad.add("outcome_commit_alone", f"derived files not strictly after the outcomes: {early}")
    want = sorted(f"{ARRIVALS}/{s}{x}.npy" for s in SEEDS for x in SIDES)
    trees = [git.text("ls-tree", "-r", c, "--", ARRIVALS) for c in (raw_c, "HEAD")]
    if (sorted(git.names("ls-tree", "-r", "--name-only", "HEAD", "--", ARRIVALS)) != want
            or trees[0] != trees[1] or git.touching(ARRIVALS) != [raw_c]):
        bad.add("arrivals_history", "need exactly 30 arrival files, written once, in the outcome commit")

    outside = [".", f":(exclude){STUDY}"]
    for label, c in (("freeze", freeze), ("raw", raw_c)):
        other = git.changed(BASE, c, *outside)
        if other:
            bad.add("published_tree", f"{label} commit changes files outside the study: {other[:5]}")
    later = git.changed(BASE, "HEAD", *outside)
    pinned = [n for n in later if "/" in n]
    if pinned:
        bad.add("published_tree", f"HEAD changes files outside the study: {pinned[:5]}")
    info["top_level_files_changed"] = [n for n in later if "/" not in n]
    info["study_files_edited_after_outcomes"] = git.changed(raw_c, "HEAD", STUDY, only="a")
    info["raw_commit_directly_after_freeze"] = git.text("rev-parse", f"{raw_c}^") == freeze
    info["commit_times"] = {k: git.text("show", "-s", "--format=%cI", c) for k, c in
                            (("protocol", protocol), ("predictions", pred_c), ("raw", raw_c))}
    return info


LIMITS = [
    "Food features and displacements are only digests here. They are matched between the frozen and "
    "measured files, not recomputed: that needs the engine.",
    "The transport identity ties each arrival to the forecast frozen for the same arm. A label swap made "
    "before the freeze and carried through displacement, forecast and arrival alike would pass.",
    "Runner gates are read as named true values. Their meaning is the runner's.",
    "Local Git order shows which bytes were committed first, not that nothing was run unrecorded.",
    "One arrival and one meal from 30 reused states in 15 seeds. No claim about a learned body map, "
    "a necessary mechanism, lasting benefit or new seeds.",
    "Moved cues are roll copies of one map. They are correlated with it and with food, not independent.",
]


def audit(repo, load) -> dict:
    git, bad = Git(repo), Failures()
    out = {"schema": "body-mirror-independent/1", "numpy": np.__version__,
           "python": sys.version.split()[0], "limits": LIMITS, "rows": len(KEYS)}
    try:
        states = load(git)
        fb, rb = (git.repo / FROZEN).read_bytes(), (git.repo / RAW).read_bytes()
        out["predictions_sha256"], out["raw_sha256"] = sha256(fb), sha256(rb)
        frozen, raw = strict_json(fb), strict_json(rb)
        out["provenance"] = check_history(git, frozen, raw, bad)
        cells, details, row_bad = check_records(
            frozen, raw, lambda s, x: read_arrivals(git.blob("HEAD", f"{ARRIVALS}/{s}{x}.npy")), states)
        bad.update(row_bad)
        out.update(details)
        if not bad:
            out["runner_gate_names"] = {"frozen": sorted(frozen["gates"]), "raw": sorted(raw["gates"])}
            out["score"] = score(cells)
            rebuilt = score({k: {**c, "fraction": c["rebuilt"]} for k, c in cells.items()})
            same = lambda a, b: all(a["families"][f][x][part] == b["families"][f][x][part]  # noqa: E731
                                    for f in ("mirror", "hist") for x in SIDES for part in ("joint", "components"))
            out["rebuilt_meals_give_the_same_decisions"] = same(out["score"], rebuilt)
    except (Malformed, OSError, KeyError, IndexError, TypeError, ValueError, AttributeError) as e:
        bad.add("malformed", f"{type(e).__name__}: {e}")
    return {**out, "valid": not bad, "failures": bad}


def main(argv=None, load=load_inputs) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--repo", required=True, type=Path, help="finished checkout, clean")
    ap.add_argument("--out", required=True, type=Path, help="new JSON file outside the checkout")
    a = ap.parse_args(argv)
    if a.out.exists() or a.out.is_symlink() or not a.out.absolute().parent.is_dir():
        print(f"refusing output path {a.out}", file=sys.stderr)
        return 2
    if not a.repo.is_dir() or a.out.resolve().is_relative_to(a.repo.resolve()):
        print("no such checkout, or the output lies inside it", file=sys.stderr)
        return 2
    out = audit(a.repo, load)
    if not out["valid"]:
        out.pop("score", None)
    with open(a.out, "x", encoding="utf-8") as f:
        f.write(json.dumps(out, indent=1, sort_keys=True, allow_nan=False) + "\n")
    if out["valid"]:
        p, fc = out["score"]["primary"], out["score"]["forecast"]["mirror"]["Y"]
        print(f"VALID rows={out['rows']} primary={'PASS' if p['pass'] else 'MISS'} count={p['count']}/15 "
              f"groups={p['by_group']} forecast={'PASS' if fc['pass'] else 'MISS'}")
        return 0
    print("INVALID " + "; ".join(f"{k} x{v['count']}: {v['examples'][0]}" for k, v in out["failures"].items()))
    return 1


if __name__ == "__main__":
    sys.exit(main())
