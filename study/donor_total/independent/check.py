"""Independent offline checker for the donor-total cue study (recipient profile at the donor's total).

    python -B study/donor_total/independent/check.py --repo CHECKOUT --out NEW.json

Rebuilds every cue of the new cell from the recipient's saved body and food and one factor per pair,
donor total over recipient total. Rebuilds the meals of all four cells from their saved arrival densities
and the recipient's food, checks identities, bindings and commit order, then scores the six-pair rule and
the four-cell comparison. NumPy and the standard library only. It imports no runner, scorer or engine
code and moves no matter. Git, JSON and npy reading, the meal formula and the commit-order checks are
carried over from the earlier scaled_donor checker.

Cells, first letter whose PROFILE and second whose TOTAL (O recipient, D donor):
OO body_mirror hist_*, DD donor_mirror, DO scaled_donor, OD this study.

Exit 0: valid evidence (any answer). Exit 1: invalid evidence, reasons in the output, no score.
Exit 2: usage error or the output path exists.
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
from fractions import Fraction
from pathlib import Path

for _v in ("OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "OMP_NUM_THREADS"):
    os.environ.setdefault(_v, "1")

import numpy as np  # noqa: E402

BASE = "be63c0b2fbcedbbdbdce18224eac1afb586e030d"
STUDY = "study/donor_total"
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
DONORS = {s: tuple(d for d in g["seeds"] if d != s) for g in GROUPS.values() for s in g["seeds"]}
SIDES = ("X", "Y")
SHIFTS = {"N": "north", "E": "east", "S": "south", "W": "west"}
ROLL = {"H": (0, 0), "N": (-32, 0), "E": (0, 32), "S": (32, 0), "W": (0, -32)}
ARMS = ("H", "N", "E", "S", "W", "mean")
BLIND = (None, "blind")
SLOTS = {s: (*((d, m) for d in DONORS[s] for m in ARMS), BLIND) for s in SEEDS}   # file order, one state
ORDER = [(s, x, *slot) for s in SEEDS for x in SIDES for slot in SLOTS[s]]
KEYS = frozenset(ORDER)
SHAPE = (25, 128, 128)
OLD_ARMS = (*(f"mirror_{m}" for m in ARMS), *(f"hist_{m}" for m in ARMS), "direct_H", "direct_mean", "real_H",
            "real_mean", "blind")               # file order of one state in body_mirror
CELLS = ("OO", "OD", "DD", "DO")
TARGETS = ((51, 53), (52, 55), (54, 55), (57, 56), (58, 56), (60, 56))
OUTCOMES = ("fraction", "eaten", "packing", "overlap", "mass_drift", "arrival_sha256")
NUMBERS = ("fraction", "eaten", "food_total", "mass_drift", "packing", "overlap")
NULL_IF_BLIND = ("scale", "unscaled_cue_sha256", "cue_sha256", "features_sha256", "donor_food_sha256")
BOUND = ("state_sha256", "food_sha256", *NULL_IF_BLIND, "displacement_sha256", "gain")
MOTION = ("features_sha256", "displacement_sha256", "arrival_sha256")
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


def read_arrivals(blob: bytes, want=SHAPE):
    """The (rows, 128, 128) stack, only from a plain C-order <f8 .npy of exactly that size."""
    f = io.BytesIO(blob)
    try:
        version = np.lib.format.read_magic(f)
        head = {(1, 0): np.lib.format.read_array_header_1_0,
                (2, 0): np.lib.format.read_array_header_2_0}[version](f)
    except (ValueError, KeyError) as e:
        raise Malformed(f"unreadable npy: {e}") from None
    shape, fortran, dtype = head
    body = blob[f.tell():]
    if shape != want or fortran or dtype.str != "<f8" or len(body) != 8 * math.prod(want):
        raise Malformed(f"npy must be C-order <f8 {want}, got {head}, {len(body)} bytes")
    return np.frombuffer(body, dtype="<f8").reshape(want)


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
def exact_sum(x) -> float:
    """Correctly rounded sum of every value."""
    return math.fsum(x.ravel(order="C").tolist())


def pair_scale(own, donor) -> float:
    """The factor of a directed pair: donor total over recipient total. Nothing else of the donor enters."""
    return exact_sum(donor) / exact_sum(own)


def own_cue(a, values, scale):
    """The unshifted raw map: scale times the sorted food values, least at the densest site of body a."""
    out = np.empty(a.size, dtype=np.float64)
    sites = np.argsort(a.ravel(order="C"), kind="stable")
    out[sites] = scale * np.sort(values.ravel(order="C"), kind="stable")[::-1]
    return out.reshape(a.shape)


def arm_cue(aligned, arm):
    """What the sensor read: a rolled copy, or for the mean arm the unshifted map."""
    return aligned if arm == "mean" else np.roll(aligned, ROLL[arm], (0, 1))


def explain_cue(value, seed, side, donor, states) -> str:
    """Name the likely mistake behind a wrong cue digest. Used in failure text only."""
    st, D = states[seed, side], states[donor, side]["F"]
    a, F, k = st["a"], st["F"], pair_scale(st["F"], D)
    other, right = "Y" if side == "X" else "X", own_cue(a, F, k)
    maps = {"OO, own values at own total": lambda: own_cue(a, F, 1.0),
            "DD, donor values at donor total": lambda: own_cue(a, D, 1.0),
            "DO, donor values at own total": lambda: own_cue(a, D, pair_scale(D, F)),
            "own values scaled by the rounded reciprocal": lambda: own_cue(a, F, 1 / pair_scale(D, F)),
            "own values scaled by a plain array sum": lambda: own_cue(a, F, total(D) / total(F)),
            "own values scaled the wrong way round": lambda: own_cue(a, F, 1 / k),
            "own values scaled the wrong way round, direct ratio": lambda: own_cue(a, F, pair_scale(D, F)),
            "own values scaled twice": lambda: own_cue(a, F, k * k),
            "own values scaled to donor maximum": lambda: own_cue(a, F, D.max() / F.max()),
            "own values scaled then clipped to their old range": lambda: np.clip(right, F.min(), F.max()),
            "own values scaled then clipped to 1": lambda: np.minimum(right, 1.0),
            "own values shifted to donor mean": lambda: own_cue(a, F - F.mean() + D.mean(), 1.0),
            "scaled own values, dense gets most": lambda: -own_cue(a, -F, k),
            "scaled recipient food in place": lambda: k * F, "recipient food in place": lambda: F,
            "scaled own values on the donor's body": lambda: own_cue(states[donor, side]["a"], F, k)}
    if (seed, other) in states:
        G = states[seed, other]
        maps["scaled own values on the recipient's other history"] = lambda: own_cue(G["a"], F, k)
        maps["values of the recipient's other history at the donor total"] = lambda: own_cue(a, G["F"], pair_scale(G["F"], D))
    for d in (seed, *DONORS[seed]):
        for x in SIDES:
            if (d, x) in states and (d, x) not in ((donor, side), (seed, side)):
                maps[f"own values at the total of {d}{x}"] = lambda G=states[d, x]["F"]: own_cue(a, F, pair_scale(F, G))
    for name, make in maps.items():
        m = make()
        for pos in ROLL:
            if digest(arm_cue(m, pos)) == value:
                return f"is {name}, shift {pos}"
    return "matches no known map"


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
    """Rows by (seed, side, donor, arm), or None when the table cannot be used."""
    rows = doc.get("rows")
    if type(rows) is not list:
        bad.add(f"{name}_schema", "rows is not a list")
        return None
    out, broken = {}, False
    for i, r in enumerate(rows):
        ok = type(r) is dict and "donor" in r
        key = tuple(r.get(k) for k in ("seed", "side", "donor", "arm")) if ok else (None,)
        if not ok or type(key[0]) is not int or type(key[2]) not in (int, type(None)) \
                or type(key[1]) is not str or type(key[3]) is not str:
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


def check_tables(frozen, raw, bad):
    """Both row tables, complete and bound to each other, or (None, None)."""
    _gates(frozen, "frozen", bad)
    _gates(raw, "raw", bad)
    f, r = _index(frozen, "frozen", ("pred",), bad), _index(raw, "raw", NUMBERS, bad)
    if f is None or r is None:
        return None, None
    for key in ORDER:
        leak = set(f[key]) & set(OUTCOMES)
        if leak:
            bad.add("forecast_has_outcome", (key, sorted(leak)))
        differ = [n for n in BOUND if f[key].get(n) != r[key].get(n)]
        if differ:
            bad.add("frozen_raw_binding", (key, differ))
        if "pred" in r[key] and r[key]["pred"] != f[key]["pred"]:
            bad.add("frozen_raw_binding", (key, "pred"))
    for n in ("displacement_sha256", "arrival_sha256"):          # bodies differ, so these must too
        first = {}
        for key in ORDER:
            v = r[key].get(n)
            if type(v) is str and first.setdefault(v, key)[:2] != key[:2]:
                bad.add("digest_shared_between_states", (n, first[v], key))
    return f, r

def _identity(rows, name, seed, side, states, food, scales, cues, plain, bad):
    """Labels of one state against the maps rebuilt here."""
    for slot in SLOTS[seed]:
        donor, arm = slot
        key, r = (seed, side, *slot), rows[(seed, side, *slot)]
        if r.get("state_sha256") != states[seed, side]["state"] or r.get("food_sha256") != food[seed]:
            bad.add(f"{name}_identity", key)
        if number(r["gain"]) != (0.0 if arm == "blind" else 10.0):
            bad.add(f"{name}_gain", (key, r["gain"]))
        if arm == "blind":
            if any(k not in r or r[k] is not None for k in NULL_IF_BLIND):
                bad.add(f"{name}_blind_null", key)
        else:
            v = number(r.get("scale"))
            if v is None or not v > 0 or v != scales[donor]:
                bad.add(f"{name}_scale", (key, r.get("scale", "missing"), "expected", scales[donor]))
            if r.get("donor_food_sha256") != food[donor]:
                bad.add(f"{name}_donor_food", key)
            if r.get("unscaled_cue_sha256") != plain[arm]:
                bad.add(f"{name}_unscaled_cue", (key, "must be the digest of the recorded own-value map"))
            if r.get("cue_sha256") != cues[slot]:
                named = [s for s, v in cues.items() if v == r.get("cue_sha256")]
                full = bad.get(f"{name}_cue_digest", {}).get("count", 0) >= 5       # naming is slow
                bad.add(f"{name}_cue_digest", (key, f"is this state's {named}" if named else "" if full else
                                               explain_cue(r.get("cue_sha256"), seed, side, donor, states)))
        for n in ("features_sha256", "displacement_sha256"):
            v = r.get(n)
            if (type(v) is not str or not SHA.fullmatch(v)) and not (v is None and arm == "blind" and n == "features_sha256"):
                bad.add(f"{name}_schema", (key, n, v))


def old_slots(cell, seed):
    """(row key in the earlier file, donor, arm) in file order."""
    if cell == "OO":
        return [(n, None, n) for n in OLD_ARMS]
    return [(slot, *slot) for slot in SLOTS[seed]]


def _earlier(seed, side, base, states, food, plain, ftotal, mass, bad, worst):
    """Rows of OO, DD and DO: right inputs, cues rebuilt, meals rebuilt from their own stored arrivals.

    Returns (cells for scoring, aligned arrivals per cell)."""
    a, F = base["a"], base["F"]
    cells, aligned = {}, {}
    for cell in ("OO", "DD", "DO"):
        rows, stack = base[cell], base["arrivals"][cell]()
        for i, (key, donor, arm) in enumerate(old_slots(cell, seed)):
            q, blind = rows[key], arm == "blind"
            want = {"state_sha256": base["state"], "food_sha256": food[seed], "gain": 0.0 if blind else 10.0,
                    "arrival_sha256": digest(stack[i])}
            if blind:
                want |= {"cue_sha256": None, "features_sha256": None}
            elif cell == "OO":
                if arm.startswith("hist_"):
                    want["cue_sha256"] = plain[arm[5:]]
                elif arm.startswith("real_"):
                    want["cue_sha256"] = food[seed]
            else:
                D = states[donor, side]["F"]
                k = 1.0 if cell == "DD" else pair_scale(D, F)       # DO: recipient total over donor total
                raw_map = arm_cue(own_cue(a, D, 1.0), arm)
                want |= {"donor_food_sha256": food[donor], "cue_sha256": digest(k * raw_map)}
                if cell == "DO":
                    want |= {"scale": k, "unscaled_cue_sha256": digest(raw_map)}
            differ = [n for n, v in want.items() if q.get(n) != v]
            m = meal(stack[i], F, ftotal)
            rebuilt = m["eaten"] / ftotal
            for n, x, y in (("fraction", q["fraction"], rebuilt), ("eaten", q["eaten"] / ftotal, rebuilt),
                            ("packing", q["packing"], m["packing"]), ("overlap", q["overlap"], m["overlap"]),
                            ("mass", total(stack[i]) / mass, 1.0)):
                worst[f"{cell}_{n}"] = max(worst.get(f"{cell}_{n}", 0.0), abs(x - y))
                if not abs(x - y) <= TOL:
                    differ.append(n)
            if differ:
                bad.add("earlier_cells", (cell, (seed, side, key), differ))
            v = {n: q[n] for n in ("fraction", "packing", "overlap")} | {"rebuilt": rebuilt}
            if cell != "OO" or blind:
                cells[cell, seed, side, donor, arm] = v
            elif arm.startswith("hist_"):
                cells |= {(cell, seed, side, d, arm[5:]): v for d in DONORS[seed]}      # one reading, used four times
            elif arm.startswith("real_"):
                cells["TRUE", seed, side, None, arm[5:]] = v
            if arm in ("H", "hist_H"):
                aligned[cell, donor] = stack[i].copy()
    return cells, aligned


def _aliases(seed, side, r, base, bad) -> list:
    """Signals, movements or arrivals recorded under two different sensed inputs.

    One repeat is listed for a look. All five spatial arms of a donor repeating one other source is a
    mislabelled cell, and an average arm equal to its own aligned arm was not averaged: those fail."""
    seen, notes = {n: {} for n in MOTION}, []

    def sensed(q, arm):                         # same map and same treatment: a repeat is expected
        return q.get("cue_sha256"), arm == "mean"
    for cell in ("OO", "DD", "DO"):
        for key, donor, arm in old_slots(cell, seed):
            if arm != "blind":
                family, m = arm.rsplit("_", 1) if cell == "OO" else (donor, arm)
                for n in MOTION:
                    seen[n].setdefault(base[cell][key].get(n), []).append((cell, key, family, m, sensed(base[cell][key], m)))
    for d in DONORS[seed]:
        rows = {m: r[seed, side, d, m] for m in ARMS}
        for n in MOTION:
            sources = {}
            for m, q in rows.items():
                for cell, key, family, m2, s2 in seen[n].get(q.get(n), ()):
                    if s2 != sensed(q, m):
                        notes.append({"digest": n, "row": [d, m], "same_as": [cell, str(key)]})
                        if m == m2 != "mean":
                            sources.setdefault((cell, family), []).append(m)
            for src, arms in sources.items():
                if len(arms) == 5:
                    bad.add("motion_of_another_cell", ((seed, side, d), n, "repeats", src))
            if rows["mean"].get(n) == rows["H"].get(n):
                bad.add("mean_equals_aligned", ((seed, side, d), n))
        for m, q in rows.items():
            for n in MOTION:
                seen[n].setdefault(q.get(n), []).append(("OD", (d, m), d, m, sensed(q, m)))
    return notes


def check_state(seed, side, states, f, r, stack, bad, worst):
    """All evidence of one recipient state. Returns (cells, details)."""
    def limit(name, key, value, field, strict=False):
        worst[field] = max(worst.get(field, 0.0), value)
        if not (value < TOL if strict else value <= TOL):
            bad.add(name, (key, field, value))

    base = states[seed, side]
    a, F = base["a"], base["F"]
    ftotal, mass = total(F), total(a)
    if np.unique(a).size != a.size:
        bad.add("density_ties", (seed, side, a.size - np.unique(a).size))
    food = {s: digest(states[s, side]["F"]) for s in (seed, *DONORS[seed])}
    if len(set(food.values())) != 5:
        bad.add("donor_food_repeated", (seed, side))
    signal, scales, cues, own_total = {}, {}, {}, exact_sum(F)
    unscaled, own_sorted = own_cue(a, F, 1.0), np.sort(F.ravel())
    plain = {m: digest(arm_cue(unscaled, m)) for m in ARMS}
    for d in DONORS[seed]:
        D = states[d, side]["F"]
        donor_total, x = exact_sum(D), np.sort(D.ravel())
        k = scales[d] = donor_total / own_total
        aligned = own_cue(a, F, k)
        limit("scaled_total", (seed, side, d), abs(exact_sum(aligned) - donor_total) / donor_total,
              "cue_total_vs_donor_relative", True)
        limit("scaled_total", (seed, side, d), abs(exact_sum(aligned) - exact_sum(own_cue(a, D, 1.0))) / donor_total,
              "cue_total_vs_DD_relative", True)
        if not (0 < k < math.inf and min(donor_total, own_total) > 0 and aligned.min() >= 0 and np.isfinite(aligned).all()) \
                or not np.array_equal(aligned, k * unscaled) or not np.array_equal(np.sort(aligned, axis=None), k * own_sorted):
            bad.add("scaled_values", (seed, side, d, k))
        for m in ARMS:
            cues[d, m] = digest(arm_cue(aligned, m))
        signal[str(d)] = {"scale": k, "recipient_total": own_total, "donor_total": donor_total,
                          "reciprocal_would_differ": 1 / (own_total / donor_total) != k,
                          "sorted_gap_OD_OO": float(np.abs(k * own_sorted - own_sorted).mean()),
                          "sorted_gap_OD_DD": float(np.abs(k * own_sorted - x).mean()),
                          "with_body": {m: pearson(arm_cue(aligned, m), a) for m in ROLL},
                          "with_recipient_food": {m: pearson(arm_cue(aligned, m), F) for m in ROLL}}
    for t, n in ((f, "frozen"), (r, "raw")):
        _identity(t, n, seed, side, states, food, scales, cues, plain, bad)
    aliases = _aliases(seed, side, r, base, bad)
    cells, old_aligned = _earlier(seed, side, base, states, food, plain, ftotal, mass, bad, worst)

    ceiling, slope = reach(a) * (1 + TOL), F * uptake_slope(a)
    blind2, preds = stack[-1], []
    for i, slot in enumerate(SLOTS[seed]):
        key, a2 = (seed, side, *slot), stack[i]
        row, pred = r[key], number(f[key]["pred"])
        v = {n: number(row[n]) for n in NUMBERS}
        cell = cells["OD", *key] = {**{n: v[n] for n in ("fraction", "packing", "overlap")}, "pred": pred}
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
        q = cell["rebuilt"] = m["eaten"] / ftotal
        limit("meal_reconstruction", key, abs(v["fraction"] - q), "fraction")
        limit("meal_reconstruction", key, abs(v["eaten"] - m["eaten"]) / ftotal, "eaten_as_fraction")
        for n in ("packing", "overlap"):
            limit("meal_reconstruction", key, abs(v[n] - m[n]), n)
        limit("decomposition", key, abs(math.fsum((v["packing"], v["overlap"], -v["fraction"]))), "decomposition")
        # Bilinear transport is linear in the mass, so the frozen first-order forecast is also what the
        # saved arrivals give when weighted by food times slope at the START density. This ties each
        # arrival to the displacement its forecast was frozen from.
        limit("forecast_arrival_identity", key, abs(total(slope * (a2 - blind2)) / ftotal - pred),
              "forecast_arrival_identity")
        preds.append((pred, slot))
        if slot[1] == "H":
            moved = {c: total(np.abs(a2 - old_aligned[c, None if c == "OO" else slot[0]])) / 2 / mass for c in ("OO", "DD", "DO")}
            signal[str(slot[0])]["arrival_moved_from"] = moved

    blind = (seed, side, *BLIND)
    if cells["OD", *blind]["pred"] != 0:
        bad.add("blind_forecast", (seed, side))
    for name, old in (("OO", base["OO"]["blind"]), ("DD", base["DD"][BLIND]), ("DO", base["DO"][BLIND])):
        for n in ("fraction", "packing", "overlap"):
            limit("calibration", (name, *blind), abs(cells["OD", *blind][n] - old[n]), "calibration")
        for n in ("displacement_sha256", "arrival_sha256"):
            if r[blind].get(n) != old[n]:
                bad.add("calibration", (name, blind, n, "differs from the earlier blind row"))
    preds.sort(key=lambda t: t[0])
    gaps = sorted(((y[0] - x[0], [x[1], y[1]]) for x, y in zip(preds, preds[1:])), key=lambda t: t[0])
    close = [[x[1], y[1]] for i, x in enumerate(preds) for y in preds[i + 1:] if y[0] - x[0] <= 2 * TOL]
    return cells, {"group": base["group"], "signal": signal, "body_food_correlation": pearson(a, F),
                   "smallest_forecast_gap": {"gap": gaps[0][0], "rows": gaps[0][1]} if gaps else None,
                   "swaps_the_transport_identity_may_miss": close, "aliases_to_investigate": aliases}


def signal_summary(info) -> dict:
    """What borrowing the total did to the supplied values, by side and group."""
    out = {}
    for x in SIDES:
        for g, d in (*GROUPS.items(), ("all", {"seeds": SEEDS})):
            v = [q for s in d["seeds"] for q in info[f"{s}{x}"]["signal"].values()]
            cols = {n: [q[n] for q in v] for n in ("scale", "sorted_gap_OD_OO", "sorted_gap_OD_DD")}
            cols |= {f"arrival_moved_from_{c}": [q["arrival_moved_from"][c] for q in v] for c in ("OO", "DD", "DO")}
            cols |= {f"H_{n}": [q[n]["H"] for q in v] for n in ("with_body", "with_recipient_food")}
            out.setdefault(x, {})[g] = {
                **{n: {"median": statistics.median(c), "min": min(c), "max": max(c)} for n, c in cols.items()},
                "pairs": len(v), "scaled_up": sum(q["scale"] > 1 for q in v), "scaled_down": sum(q["scale"] < 1 for q in v),
                "reciprocal_would_differ": sum(q["reciprocal_would_differ"] for q in v)}
    return out


def check_records(frozen, raw, arrivals, states):
    """(cells, details, failures). arrivals(seed, side) returns the saved density stack."""
    bad, worst, cells, info = Failures(), {}, {}, {}
    f, r = check_tables(frozen, raw, bad)
    if f is None:
        return None, {}, bad
    for seed, side in ((s, x) for s in SEEDS for x in SIDES):
        got, info[f"{seed}{side}"] = check_state(seed, side, states, f, r, arrivals(seed, side), bad, worst)
        cells.update(got)
    gaps = [(v["smallest_forecast_gap"]["gap"], k) for k, v in info.items() if v["smallest_forecast_gap"]]
    return cells, {"largest_errors": worst, "states": info, "signal_summary": None if bad else signal_summary(info),
                   "smallest_forecast_gap": dict(zip(("gap", "state"), min(gaps))) if gaps else None,
                   "aliases_to_investigate": sum(len(v["aliases_to_investigate"]) for v in info.values()),
                   "swaps_the_transport_identity_may_miss":
                       sum(len(v["swaps_the_transport_identity_may_miss"]) for v in info.values())}, bad


# ------------------------------- readout -------------------------------
RULE = {"beats_shift_average": "H_minus_shift_average", "beats_mean": "H_minus_M", "beats_blind": "H_minus_B",
        "not_below_true": "H_minus_T", "shift_average_not_above_mean": "shift_average_minus_M"}
EFFECTS = ("H", "M", "shift_average", "H_minus_shift_average", "H_minus_M", "H_minus_B", "H_minus_T",
           "shift_average_minus_M", "J", "H_minus_best_shift")


def components(c) -> dict:
    """The five elementary inequalities. The three gains are strict; the two losses may equal the floor."""
    return {"beats_shift_average": c["H_minus_shift_average"] > P, "beats_mean": c["H_minus_M"] > P,
            "beats_blind": c["H_minus_B"] > P, "not_below_true": c["H_minus_T"] >= -P,
            "shift_average_not_above_mean": c["shift_average_minus_M"] <= P}


def margins(c) -> dict:
    """Signed distance to each edge, positive on the passing side. For display; decisions use components()."""
    return {n: P - c[x] if n == "shift_average_not_above_mean" else c[x] + P if n == "not_below_true" else c[x] - P
            for n, x in RULE.items()}


def exact_components(v) -> dict:
    """The same inequalities on the stored binary64 levels in rational arithmetic."""
    q, p = {k: Fraction(v[k]) for k in ("H", *SHIFTS, "M", "B", "T")}, Fraction(P)
    avg = sum(q[m] for m in SHIFTS) / 4
    return {"beats_shift_average": q["H"] - avg > p, "beats_mean": q["H"] - q["M"] > p, "beats_blind": q["H"] - q["B"] > p,
            "not_below_true": q["H"] - q["T"] >= -p, "shift_average_not_above_mean": avg - q["M"] <= p}


def levels(cells, cell, s, x, d, field) -> dict:
    """W is the west copy alone; the average of the four copies is shift_average."""
    v = {"H": cells[cell, s, x, d, "H"][field], **{m: cells[cell, s, x, d, m][field] for m in SHIFTS},
         "M": cells[cell, s, x, d, "mean"][field], "B": cells[cell, s, x, None, "blind"][field],
         "T": cells["TRUE", s, x, None, "H"][field], "R": cells["TRUE", s, x, None, "mean"][field]}
    return {**v, "shift_average": math.fsum(v[m] for m in SHIFTS) / 4}


def contrasts(v) -> dict:
    avg, h = v["shift_average"], v["H"]
    out = {"H_minus_shift_average": h - avg, "H_minus_M": h - v["M"], "H_minus_B": h - v["B"], "H_minus_T": h - v["T"],
           "shift_average_minus_M": avg - v["M"], "shift_average_minus_B": avg - v["B"], "M_minus_B": v["M"] - v["B"],
           "T_minus_R": v["T"] - v["R"], "T_minus_B": v["T"] - v["B"], "H_minus_best_shift": h - max(v[m] for m in SHIFTS),
           **{f"H_minus_shift_{name}": h - v[m] for m, name in SHIFTS.items()}}
    out["J"] = min(out["H_minus_shift_average"], out["H_minus_M"], out["H_minus_B"])
    return out


def reading(cells, cell, s, x, d) -> dict:
    v = levels(cells, cell, s, x, d, "fraction")
    c = contrasts(v)
    ok, edge = components(c), margins(c)
    parts = {}
    for n in ("packing", "overlap"):
        u = levels(cells, cell, s, x, d, n)
        parts[n] = {"levels": u, "contrasts": contrasts(u)}
        del parts[n]["contrasts"]["J"], parts[n]["contrasts"]["H_minus_best_shift"]     # rules on q, not on a part
    gains = ("H_minus_shift_average", "H_minus_M", "H_minus_B")
    return {"levels": v, "contrasts": c, "components": ok, "failed": [n for n, hit in ok.items() if not hit],
            "pass": all(ok.values()), "margins": edge, "nearest_edge": min(edge, key=lambda n: abs(edge[n])),
            "J_set_by": min(gains, key=lambda n: c[n]), "best_shift": max(SHIFTS, key=lambda m: v[m]), **parts,
            "within_1e-12_of_an_edge": [n for n, e in edge.items() if abs(e) <= TOL]}


def effect(q, part, n) -> dict:
    """Returning to the recipient total with the profile held fixed, and the difference of the two changes."""
    def at(c):
        t = q[c] if part == "fraction" else q[c][part]
        return t["levels"][n] if n in t["levels"] else t["contrasts"][n]
    own, donor = at("OO") - at("OD"), at("DO") - at("DD")
    return {"D_own": own, "D_donor": donor, "interaction": own - donor}


def pair_record(cells, s, x, d) -> dict:
    q = {c: reading(cells, c, s, x, d) for c in CELLS}
    won = {c: q[c]["pass"] for c in CELLS}
    od = {part: (lambda c, n, part=part: levels(cells, c, s, x, d, part)[n]) for part in ("fraction", "packing", "overlap")}
    against = {"shift_average": ("OD", "shift_average"), "mean": ("OD", "M"), "true": ("OD", "T"),
               "own_values": ("OO", "H"), "DD_H": ("DD", "H"), "DO_H": ("DO", "H")}
    a, b = set(q["OD"]["failed"]), set(q["DD"]["failed"])
    return {"cells": q, "pattern": "".join("P" if won[c] else "F" for c in CELLS),
            "outcome": {(True, True): "still_passing", (True, False): "lost", (False, True): "gained",
                        (False, False): "still_failing"}[won["OO"], won["OD"]],
            "flip": {"own_profile": won["OO"] - won["OD"], "donor_profile": won["DO"] - won["DD"]},
            "effects": {part: {n: effect(q, part, n) for n in EFFECTS if part == "fraction" or n not in ("J", "H_minus_best_shift")}
                        for part in ("fraction", "packing", "overlap")},
            "OD_H_minus": {n: {part: get("OD", "H") - get(*ref) for part, get in od.items()} for n, ref in against.items()},
            "failure_compared_with_DD": "OD passes" if not a else "DD passes" if not b else "same" if a == b
            else "overlapping" if a & b else "different"}


def agreement(hit: dict) -> dict:
    """At least 12 of 15 recipients and at least 3 of 5 in every group."""
    by = {g: sum(bool(hit[s]) for s in v["seeds"]) for g, v in GROUPS.items()}
    return {"count": sum(by.values()), "n": len(SEEDS), "by_group": by, "seeds": [s for s in SEEDS if hit[s]],
            "pass": sum(by.values()) >= 12 and min(by.values()) >= 3}


def signs(values) -> dict:
    values = list(values)
    return {"up": sum(v > TOL for v in values), "down": sum(v < -TOL for v in values),
            "unresolved": sum(abs(v) <= TOL for v in values)}


def summary(v: dict) -> dict:
    """Median and range over recipients of one donor-averaged number."""
    return {"median": statistics.median(v.values()), "min": min(v.values()), "max": max(v.values()), **signs(v.values()),
            "group_median": {g: statistics.median(v[s] for s in d["seeds"]) for g, d in GROUPS.items()},
            "group_range": {g: [min(v[s] for s in d["seeds"]), max(v[s] for s in d["seeds"])] for g, d in GROUPS.items()}}


def named_sets(pairs) -> dict:
    """Pair sets fixed before the measurement. Membership uses only the three earlier cells."""
    was = {k: {c: p["cells"][c]["pass"] for c in ("OO", "DD", "DO")} for k, p in pairs.items()}
    eligible = [k for k in pairs if was[k]["OO"]]
    others = [k for k in eligible if k not in TARGETS]
    return {"targets": list(TARGETS), "targets_reversal": [k for k in TARGETS if k[0] <= 55],
            "targets_donor_56": [k for k in TARGETS if k[1] == 56], "other_eligible": others,
            "other_eligible_same_recipients": [k for k in others if k[0] in {s for s, _ in TARGETS}],
            "other_eligible_DD_and_DO_pass": [k for k in others if was[k]["DD"] and was[k]["DO"]],
            "other_eligible_DD_and_DO_fail": [k for k in others if not was[k]["DD"] and not was[k]["DO"]],
            "ineligible": [k for k in pairs if not was[k]["OO"]], "59_from_56": [(59, 56)],
            "recipient_56": [k for k in pairs if k[0] == 56], "donor_56": [k for k in pairs if k[1] == 56]}


def tally(pairs, keys) -> dict:
    kind = {k: pairs[k]["outcome"] for k in keys}
    n = {o: sum(v == o for v in kind.values()) for o in ("still_passing", "lost", "gained", "still_failing")}
    return {"pairs": len(kind), "OO_pass": n["still_passing"] + n["lost"], "OD_pass": n["still_passing"] + n["gained"], **n,
            "pairs_lost": [list(k) for k in kind if kind[k] == "lost"], "pairs_gained": [list(k) for k in kind if kind[k] == "gained"]}


def concordance(pairs, keys) -> dict:
    """Do the two profiles move the same way when the recipient total is restored? Signs only, then sizes."""
    out = {}
    for part, names in pairs[keys[0]]["effects"].items():
        for n in names:
            e = [pairs[k]["effects"][part][n] for k in keys]
            sign = [tuple((v[c] > TOL) - (v[c] < -TOL) for c in ("D_own", "D_donor")) for v in e]
            out.setdefault(part, {})[n] = {
                "pairs": len(e), "both_up": sign.count((1, 1)), "both_down": sign.count((-1, -1)),
                "opposite": sum(a * b < 0 for a, b in sign), "unresolved": sum(a * b == 0 for a, b in sign),
                **{c: signs(v[c] for v in e) for c in ("D_own", "D_donor", "interaction")},
                **{f"median_{c}": statistics.median(v[c] for v in e) for c in ("D_own", "D_donor", "interaction")}}
    return out


def flips(pairs, keys) -> dict:
    """Threshold crossings, kept apart from the size and sign of the changes behind them."""
    f = {k: (pairs[k]["flip"]["own_profile"], pairs[k]["flip"]["donor_profile"]) for k in keys}

    def alike(k):
        e = pairs[k]["effects"]["fraction"]["J"]
        return min(abs(e["D_own"]), abs(e["D_donor"])) > TOL and (e["D_own"] > 0) == (e["D_donor"] > 0)
    return {"own_profile_only": sum(bool(a) and not b for a, b in f.values()),
            "donor_profile_only": sum(bool(b) and not a for a, b in f.values()),
            "both": sum(bool(a and b) for a, b in f.values()), "neither": sum(not a and not b for a, b in f.values()),
            "J_moves_alike_but_flips_differ": [list(k) for k in keys if alike(k) and f[k][0] != f[k][1]]}


def donor_means(pairs) -> dict:
    """fsum over the four donors / 4 within each recipient, then medians and ranges over recipients."""
    def walk(trees):
        return {n: walk([t[n] for t in trees]) if type(v) is dict else math.fsum(t[n] for t in trees) / 4
                for n, v in trees[0].items()}

    def spread(by):
        first = by[SEEDS[0]]
        return {n: spread({s: v[n] for s, v in by.items()}) if type(first[n]) is dict else summary({s: v[n] for s, v in by.items()})
                for n in first}
    rec = {}
    for s in SEEDS:
        p = [pairs[s, d] for d in DONORS[s]]
        rec[s] = walk([{"contrasts": q["cells"]["OD"]["contrasts"], "packing": q["cells"]["OD"]["packing"]["contrasts"],
                        "overlap": q["cells"]["OD"]["overlap"]["contrasts"], "OD_H_minus": q["OD_H_minus"],
                        "effects": q["effects"]} for q in p])
    return {"per_recipient": {str(s): v for s, v in rec.items()}, "summary": spread(rec)}


def side_score(cells, x) -> dict:
    pairs = {(s, d): pair_record(cells, s, x, d) for s in SEEDS for d in DONORS[s]}
    count = {c: {s: sum(pairs[s, d]["cells"][c]["pass"] for d in DONORS[s]) for s in SEEDS} for c in CELLS}
    table = {c: {"pairs": sum(n.values()), "by_group": {g: sum(n[s] for s in v["seeds"]) for g, v in GROUPS.items()},
                 "components_failed": {n: sum(n in p["cells"][c]["failed"] for p in pairs.values()) for n in RULE}}
             for c, n in count.items()}
    recipients = {"passes_per_recipient": {str(s): {c: count[c][s] for c in CELLS} for s in SEEDS}}
    for name, least in (("any", 1), ("robust", 3), ("unanimous", 4)):
        hit = {c: {s: count[c][s] >= least for s in SEEDS} for c in CELLS}
        recipients[name] = {**{c: agreement(h) for c, h in hit.items()},
                            "lost": [s for s in SEEDS if hit["OO"][s] and not hit["OD"][s]],
                            "gained": [s for s in SEEDS if hit["OD"][s] and not hit["OO"][s]]}
    cross = {}
    for k, p in pairs.items():
        e = cross.setdefault(p["pattern"], {"count": 0, "pairs": []})
        e["count"] += 1
        e["pairs"].append(list(k))
    out = {"cells": table, "recipients": recipients, "cross_tab_order": list(CELLS), "cross_tab": cross,
           "transitions": {"all": tally(pairs, pairs), "by_group": {g: tally(pairs, [k for k in pairs if k[0] in v["seeds"]])
                                                                    for g, v in GROUPS.items()},
                           "by_donor": {str(n): tally(pairs, [k for k in pairs if k[1] == n]) for n in SEEDS},
                           "by_recipient": {str(n): tally(pairs, [k for k in pairs if k[0] == n]) for n in SEEDS}},
           "donor_mean": donor_means(pairs), "per_pair": {f"{s}<-{d}": p for (s, d), p in pairs.items()}}
    sets = named_sets(pairs) if x == "Y" else {}
    out["transitions"]["named"] = {n: tally(pairs, v) for n, v in sets.items()}
    groups = {**{n: v for n, v in sets.items() if v}, "all": list(pairs)}
    out["concordance"] = {n: concordance(pairs, v) for n, v in groups.items()}
    out["flips"] = {n: flips(pairs, v) for n, v in groups.items()}
    return out


def primary(y) -> tuple:
    """How many of the six rescued pairs, all passing with own values, fail at the donor total. Y only."""
    t = y["transitions"]["named"]
    k, others = t["targets"], t["other_eligible"]
    rows = []
    for s, d in TARGETS:
        p = y["per_pair"][f"{s}<-{d}"]
        rows.append({"pair": [s, d], "outcome": p["outcome"], "passes": {c: p["cells"][c]["pass"] for c in CELLS},
                     "failed": {c: p["cells"][c]["failed"] for c in CELLS}, "failure_compared_with_DD": p["failure_compared_with_DD"],
                     "margins": {c: p["cells"][c]["margins"] for c in CELLS},
                     "J_set_by": {c: p["cells"][c]["J_set_by"] for c in CELLS},
                     "J": {c: p["cells"][c]["contrasts"]["J"] for c in CELLS}, "flip": p["flip"],
                     "changes": {n: p["effects"]["fraction"][n] for n in ("J", "H_minus_M", "H_minus_shift_average")}})
    lost = k["lost"]
    main = {"lost": lost, "of": 6, "all_six": lost == 6, "pairs_lost": k["pairs_lost"], "targets": rows,
            "answer": "all six recur" if lost == 6 else "partial recurrence" if lost else "no recurrence"}
    return main, {"collateral_lost": others["lost"], "of": others["pairs"], "pairs_lost": others["pairs_lost"],
                  "target_rate": lost / 6, "other_rate": others["lost"] / others["pairs"] if others["pairs"] else None,
                  "loss_set_is_exactly_the_six": lost == 6 and others["lost"] == 0}


def forecast_check(cells, x) -> dict:
    """Aligned minus the average moved copy, donor by donor and then averaged over the four donors."""
    def gain(s, field):
        q = lambda d, m: cells["OD", s, x, d, m][field]  # noqa: E731
        return math.fsum(q(d, "H") - math.fsum(q(d, m) for m in SHIFTS) / 4 for d in DONORS[s]) / 4
    act, prd = ({s: gain(s, n) for s in SEEDS} for n in ("fraction", "pred"))
    ok = {s: abs(act[s]) > TOL and abs(prd[s]) > TOL and (act[s] > 0) == (prd[s] > 0) for s in SEEDS}
    mae = math.fsum(abs(act[s] - prd[s]) for s in SEEDS) / 15
    zero = math.fsum(abs(act[s]) for s in SEEDS) / 15
    return {"mae": mae, "mae_of_zero": zero, "signs_correct": sum(ok.values()), "n": 15,
            "pass": mae < zero and sum(ok.values()) >= 12,
            "per_seed": {str(s): {"measured": act[s], "predicted": prd[s], "sign_correct": ok[s]} for s in SEEDS}}


def score(cells) -> dict:
    """cells: {(cell, recipient, side, donor, arm): {fraction, packing, overlap, pred}}, with TRUE for the real map."""
    sides = {x: side_score(cells, x) for x in SIDES}
    main, specificity = primary(sides["Y"])
    odd = [[x, k, c, n] for x in SIDES for k, p in sides[x]["per_pair"].items() for c, q in p["cells"].items()
           for n, hit in exact_components(q["levels"]).items() if hit != q["components"][n]]
    return {"units": "fraction of the food present (times 100 = percentage points)", "practical_floor": P,
            "sign_deadband": TOL, "primary": main, "specificity": specificity,
            "robust_panel_secondary": sides["Y"]["recipients"]["robust"]["OD"], "sides": sides,
            "decisions_that_change_in_exact_arithmetic": odd, "forecast": {x: forecast_check(cells, x) for x in SIDES}}


def reconcile(s, bad):
    """Counts of the three earlier cells and the six targets, recomputed here, must be the ones on record."""
    y, x = s["sides"]["Y"], s["sides"]["X"]
    rob, t = y["recipients"]["robust"], y["transitions"]["named"]
    pairs = {tuple(map(int, k.split("<-"))): p["cells"] for k, p in y["per_pair"].items()}
    got = {"X pairs": [x["cells"][c]["pairs"] for c in ("OO", "DD", "DO")],
           "Y pairs": [y["cells"][c]["pairs"] for c in ("OO", "DD", "DO")],
           "Y by group": [list(y["cells"][c]["by_group"].values()) for c in ("OO", "DD", "DO")],
           "Y robust": [list(rob[c]["by_group"].values()) for c in ("OO", "DD", "DO")],
           "OO failures": [q for q in SEEDS if q not in rob["OO"]["seeds"]],
           "rescued DD to DO": [k for k, c in pairs.items() if c["DO"]["pass"] and not c["DD"]["pass"]],
           "lost DD to DO": [k for k, c in pairs.items() if c["DD"]["pass"] and not c["DO"]["pass"]],
           "targets passing with own values": sum(pairs[k]["OO"]["pass"] for k in TARGETS),
           "sizes": [t[n]["pairs"] for n in ("targets", "other_eligible", "other_eligible_same_recipients",
                                             "other_eligible_DD_and_DO_pass", "other_eligible_DD_and_DO_fail", "ineligible")]}
    want = {"X pairs": [0, 0, 0], "Y pairs": [52, 41, 47], "Y by group": [[12, 20, 20], [5, 16, 20], [8, 19, 20]],
            "Y robust": [[3, 5, 5], [0, 5, 5], [2, 5, 5]], "OO failures": [53, 55], "rescued DD to DO": list(TARGETS),
            "lost DD to DO": [], "targets passing with own values": 6, "sizes": [6, 46, 18, 41, 5, 8]}
    for n, v in want.items():
        if got[n] != v:
            bad.add("earlier_counts", (n, got[n], "on record", v))


def decisions(s) -> dict:
    """Everything that is a yes or no in a score, for comparing two scores."""
    return {"primary": [s["primary"]["pairs_lost"], s["specificity"]["pairs_lost"]],
            **{x: [{k: {c: q["components"] for c, q in p["cells"].items()} for k, p in v["per_pair"].items()},
                   v["recipients"], s["forecast"][x]["pass"]] for x, v in s["sides"].items()}}


def effect_signs(s) -> dict:
    return {(x, k, part, n, c): (e > TOL) - (e < -TOL) for x, v in s["sides"].items() for k, p in v["per_pair"].items()
            for part, t in p["effects"].items() for n, q in t.items() for c, e in q.items()}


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


STORES = {"OO": "study/body_mirror", "DD": "study/donor_mirror", "DO": "study/scaled_donor"}
IDENTITIES = "study/reached_flow/verification/archive-identities.json"
PINS = {
    f"{STORES['OO']}/results/raw.json": "2df321cc16a26bef56f242e1c17a19bcbd49c6784dabd1d47e1e2ad8df21966e",
    f"{STORES['OO']}/frozen/predictions.json": "5c1575f9ad71fcbec52b8fb0c390ac2adceaeb5ed606425f98c760b01c1e057e",
    f"{STORES['DD']}/results/raw.json": "a502e4d8a7c94c70b9a1f25f090705b7725b27b2f420e5d280fafdcff8f0634e",
    f"{STORES['DD']}/frozen/predictions.json": "65caee2ac3e10a6e2048017027fa0965f2e246aab6faabda736b362f237f1e3e",
    f"{STORES['DO']}/results/raw.json": "e35cdb9008d576815a3c1d11a08dca23b71deb2d19efcc0a5c1a6bda4143c544",
    f"{STORES['DO']}/frozen/predictions.json": "e58f1224fb564ecff88852f7fa7f478c6951303f5a63d604e78969486cc47b14",
    "study/cue_accuracy/run_cue.py": "193c49451c9b6d00d41ff5a64f71acdd98a49291869dc0209279967f36a9f172",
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
    """Bodies, food, identities and the earlier rows, all read at the base commit."""
    def need(ok, what):
        if not ok:
            raise Malformed(f"published input check failed: {what}")

    blobs = {p: git.blob(BASE, p) for p in PINS}
    for p, want in PINS.items():
        need(sha256(blobs[p]) == want, p)
    ident = {(r["seed"], r["side"]): r for r in json.loads(blobs[IDENTITIES])}
    rows, listed = {}, {}
    for cell, study in STORES.items():
        doc = strict_json(blobs[f"{study}/results/raw.json"])
        listed[cell], rows[cell] = doc["arrival_files_sha256"], {}
        for r in doc["rows"]:
            rows[cell].setdefault((r["seed"], r["side"]), {})[r["arm"] if cell == "OO" else (r["donor"], r["arm"])] = r
        need(len(doc["rows"]) == (510 if cell == "OO" else 750) and all(
            list(rows[cell][s, x]) == [k for k, _, _ in old_slots(cell, s)] for s in SEEDS for x in SIDES), f"{cell} rows")

    def stack(cell, seed, side):
        blob = git.blob(BASE, f"{STORES[cell]}/results/arrivals/{seed}{side}.npy")
        need(sha256(blob) == listed[cell][f"{seed}{side}.npy"], f"{seed}{side} {cell} arrivals")
        return read_arrivals(blob, (len(OLD_ARMS), 128, 128) if cell == "OO" else SHAPE)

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
                a = np.asarray(A, dtype=np.float64).sum(axis=0)
                got = out[seed, side] = {"state": promised, "group": group, "F": F, "a": a,
                                         **{c: rows[c][seed, side] for c in STORES}, "arrivals": {
                                             c: lambda c=c, s=seed, x=side: stack(c, s, x) for c in STORES}}
                need(all(r["state_sha256"] == promised and r["food_sha256"] == digest(F) for c in STORES
                         for r in got[c].values()), f"{seed}{side} earlier row identity")
                need(digest(own_cue(a, F, 1.0)) == got["OO"]["hist_H"]["cue_sha256"], f"{seed}{side} earlier own-value cue")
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
    if not pred_c or not raw_c:
        return info
    if freeze != pred_c:
        bad.add("freeze_commit", f"must be the full id of the commit that added the forecasts: {freeze!r:.80}")
    if git.has(pred_c, RAW):
        bad.add("commit_order", "outcomes were already present in the forecast commit")

    def parents(c):
        return git.text("rev-list", "--parents", "-n", "1", c).split()[1:]
    if type(protocol) is not str or parents(pred_c) != [protocol]:
        bad.add("protocol_commit", f"must be the full id of the only parent of the forecast commit: {protocol!r:.80}")
        return info
    if not git.ancestor(BASE, protocol) or not git.has(protocol, f"{STUDY}/PROTOCOL.md"):
        bad.add("protocol_commit", "must follow the base and contain PROTOCOL.md")
    if parents(raw_c) != [pred_c]:
        bad.add("commit_order", f"outcomes must be committed directly on the forecasts, not on {parents(raw_c)}")

    with_forecast = git.changed(protocol, pred_c, ".")
    if with_forecast != [FROZEN]:
        bad.add("freeze_commit_alone", f"committed with the forecasts: {with_forecast[:6]}")
    files = sorted(f"{ARRIVALS}/{s}{x}.npy" for s in SEEDS for x in SIDES)
    with_raw = git.changed(f"{raw_c}^", raw_c, ".")
    if sorted(with_raw) != sorted([RAW, *files]):
        odd = sorted(set(with_raw) ^ {RAW, *files})
        bad.add("outcome_commit_alone", f"need raw.json and 30 arrival files, nothing else; differs by {odd[:6]}")
    source = git.names("ls-tree", "-r", "--name-only", protocol, "--", STUDY)
    top = [n[len(STUDY) + 1:] for n in source]
    info["source_before_forecasts"] = source
    if not (any(n.startswith("test_") and n.endswith(".py") for n in top) and "score.py" in top
            and any(n.endswith(".py") and "/" not in n and not n.startswith("test_") and n != "score.py" for n in top)):
        bad.add("source_before_forecasts", f"runner, scorer and tests must come first: {top}")
    fixed = [n for n in source if n.endswith((".py", "/PROTOCOL.md"))
             and not n.startswith((f"{STUDY}/independent/", f"{STUDY}/verification/"))]
    edited = sorted(set(fixed) & set(git.changed(protocol, "HEAD", STUDY)))
    if edited:
        bad.add("registered_source_edited", edited[:6])
    early = [n for n in LATER if git.has(raw_c, n) or any(not git.ancestor(raw_c, c) for c in git.touching(n))]
    if early:
        bad.add("derived_too_early", f"not strictly after the outcomes: {early}")
    trees = [git.text("ls-tree", "-r", c, "--", ARRIVALS) for c in (raw_c, "HEAD")]
    if (sorted(git.names("ls-tree", "-r", "--name-only", "HEAD", "--", ARRIVALS)) != files
            or trees[0] != trees[1] or git.touching(ARRIVALS) != [raw_c]):
        bad.add("arrivals_history", "need exactly 30 arrival files, written once, in the outcome commit")

    outside = [".", f":(exclude){STUDY}"]
    other = git.changed(BASE, raw_c, *outside)
    if other:
        bad.add("published_tree", f"outcome commit changes files outside the study: {other[:5]}")
    later = git.changed(BASE, "HEAD", *outside)
    index = [n for n in later if "/" not in n or n == "study/README.md"]
    if len(index) != len(later):
        bad.add("published_tree", f"HEAD changes files outside the study: {[n for n in later if n not in index][:5]}")
    info["index_pages_changed"] = index
    info["study_files_edited_after_outcomes"] = git.changed(raw_c, "HEAD", STUDY, only="a")
    info["derived_file_commits"] = {n: len(git.touching(n)) for n in LATER}
    info["commit_times"] = {k: git.text("show", "-s", "--format=%cI", c) for k, c in
                            (("protocol", protocol), ("predictions", pred_c), ("raw", raw_c))}
    return info


def check_runtime(git, frozen, raw, bad) -> dict:
    """Versions, host layout and source digests, where the files report them in the earlier format."""
    old, info = strict_json(git.blob(BASE, f"{STORES['DO']}/results/raw.json"))["provenance"], {}
    for name, doc in (("frozen", frozen), ("raw", raw)):
        new = doc.get("provenance")
        new = new if type(new) is dict else {}
        shared = [k for k in old if k in new]

        def same(a, b):                          # a newly reported setting is fine, a changed one is not
            if type(a) is type(b) is dict:
                return all(a[k] == b[k] for k in a if k in b)
            return a == b
        differ = {k: [old[k], new[k]] for k in shared if not same(old[k], new[k])}
        if differ:
            bad.add("runtime_differs", (name, differ))
        info[name] = {"same_as_scaled_donor": not differ if shared else None, "not_reported": [k for k in old if k not in new]}
        listed = doc.get("source_sha256")
        seen = {"matched": 0, "not_a_known_file": []}
        for path, value in (listed.items() if type(listed) is dict else ()):
            at = frozen.get("protocol_commit") if path.startswith(f"{STUDY}/") else BASE
            if type(at) is not str or not git.has(at, path):
                seen["not_a_known_file"].append(path)
            elif sha256(git.blob(at, path)) == value:
                seen["matched"] += 1
            else:
                bad.add("source_digest", (name, path, value))
        info[name]["source_digests"] = seen
    return info


def saved_arrivals(git, raw, bad):
    """Reader for the committed stacks. The file digests listed in raw.json must match all 30."""
    listed = raw.get("arrival_files_sha256")
    names = {f"{s}{x}.npy" for s in SEEDS for x in SIDES}
    if type(listed) is not dict or set(listed) != names:
        bad.add("arrival_files", "arrival_files_sha256 must name exactly the 30 files")
        listed = {}

    def read(seed, side):
        name = f"{seed}{side}.npy"
        blob = git.blob("HEAD", f"{ARRIVALS}/{name}")
        if listed.get(name) != sha256(blob):
            bad.add("arrival_files", f"{name} differs from its listed digest")
        return read_arrivals(blob)
    return read


LIMITS = [
    "This rebuilds meals from arrivals. It does not show that the engine computed those arrivals correctly.",
    "Features and displacements are only digests here, not recomputed. A wrong map sensed under a right label and "
    "carried through features, displacement, forecast and arrival alike passes, unless all five spatial arms repeat "
    "an earlier recorded cell. aliases_to_investigate lists single repeats; they are not failures.",
    "The transport identity separates two arms only when their forecasts differ by more than the tolerance. "
    "smallest_forecast_gap and swaps_the_transport_identity_may_miss say where that is thin.",
    "Runner gates are read as named true values. Their meaning is the runner's. This includes the checks that "
    "feature averages do not change under rolls and that seed 51 spatial cues follow the ordinary sensing path.",
    "Local Git order shows which bytes were committed first, not that nothing was run unrecorded.",
    "OO is one reading per recipient used for all four donors. The six targets were chosen from earlier outcomes, "
    "donors recur and starting margins differ, so counts are not independent trials and not a held-out test.",
    "One factor changes raw size, local features and absolute cue differences together. A change does not show that "
    "the controller senses a total, and an effect under one profile need not carry over to the other.",
]


def audit(repo) -> dict:
    git, bad = Git(repo), Failures()
    out = {"schema": "donor-total-independent/1", "numpy": np.__version__, "python": sys.version.split()[0],
           "limits": LIMITS, "rows": len(KEYS), "cells": {"OO": "own profile, own total", "OD": "own profile, donor total",
                                                          "DD": "donor profile, donor total", "DO": "donor profile, own total"}}
    try:
        states = load_inputs(git)
        fb, rb = (git.repo / FROZEN).read_bytes(), (git.repo / RAW).read_bytes()
        out["predictions_sha256"], out["raw_sha256"] = sha256(fb), sha256(rb)
        frozen, raw = strict_json(fb), strict_json(rb)
        out["provenance"] = check_history(git, frozen, raw, bad)
        out["runtime"] = check_runtime(git, frozen, raw, bad)
        cells, details, row_bad = check_records(frozen, raw, saved_arrivals(git, raw, bad), states)
        bad.update(row_bad)
        out.update(details)
        if not bad:
            out["runner_gate_names"] = {"frozen": sorted(frozen["gates"]), "raw": sorted(raw["gates"])}
            s = out["score"] = score(cells)
            reconcile(s, bad)
            again = score({k: {**c, "fraction": c["rebuilt"]} for k, c in cells.items()})
            out["rebuilt_meals_give_the_same_decisions"] = decisions(s) == decisions(again)
            one, two = effect_signs(s), effect_signs(again)
            out["effect_signs_that_change_with_rebuilt_meals"] = [list(k) for k in one if one[k] != two[k]]
    except (Malformed, OSError, KeyError, IndexError, TypeError, ValueError, AttributeError) as e:
        bad.add("malformed", f"{type(e).__name__}: {e}")
    return {**out, "valid": not bad, "failures": bad}


def main(argv=None) -> int:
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
    out = audit(a.repo)
    if not out["valid"]:
        out.pop("score", None)
    with open(a.out, "x", encoding="utf-8") as f:
        f.write(json.dumps(out, indent=1, sort_keys=True, allow_nan=False) + "\n")
    if out["valid"]:
        s = out["score"]
        p, q, od, fc = s["primary"], s["specificity"], s["sides"]["Y"]["cells"]["OD"]["pairs"], s["forecast"]["Y"]
        print(f"VALID rows={out['rows']} primary={p['lost']}/6 ({p['answer']}) other_losses={q['collateral_lost']}/{q['of']} "
              f"OD_pairs={od}/60 robust={s['robust_panel_secondary']['count']}/15 "
              f"forecast={'PASS' if fc['pass'] else 'MISS'} rebuilt_same={out['rebuilt_meals_give_the_same_decisions']} "
              f"exact_differs={len(s['decisions_that_change_in_exact_arithmetic'])} "
              f"aliases_to_investigate={out['aliases_to_investigate']}")
        return 0
    print("INVALID " + "; ".join(f"{k} x{v['count']}: {v['examples'][0]}" for k, v in out["failures"].items()))
    return 1


if __name__ == "__main__":
    sys.exit(main())
