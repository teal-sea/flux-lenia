"""Independent offline checker for the scaled-donor cue study.

    python -B study/scaled_donor/independent/check.py --repo CHECKOUT --out NEW.json

Rebuilds every scaled donor cue from the saved bodies, the donors' food values and one total-matching
factor per pair, rebuilds all 750 meals from the saved arrival densities and the recipient's own food,
ties each row to the earlier unscaled row of the same pair, checks identities, bindings and commit
order, then scores the registered rule and the paired answer. NumPy and the standard library only. It
imports no runner, scorer or engine code and moves no matter. Git, JSON and npy reading, the meal
formula and the single-pair rule are taken from the earlier donor_mirror checker.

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
from fractions import Fraction
from pathlib import Path

for _v in ("OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "OMP_NUM_THREADS"):
    os.environ.setdefault(_v, "1")

import numpy as np  # noqa: E402

BASE = "e0ba1817c2611ab9bfafdb0241edaeb575241f69"
STUDY = "study/scaled_donor"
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
OUTCOMES = ("fraction", "eaten", "packing", "overlap", "mass_drift", "arrival_sha256")
NUMBERS = ("fraction", "eaten", "food_total", "mass_drift", "packing", "overlap")
BOUND = ("state_sha256", "food_sha256", "donor_food_sha256", "cue_sha256", "features_sha256",
         "displacement_sha256", "scale", "gain")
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


def read_arrivals(blob: bytes):
    """The (25, 128, 128) stack, only from a plain C-order <f8 .npy of exactly that size."""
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
def exact_sum(x) -> float:
    """Correctly rounded sum of every value."""
    return math.fsum(x.ravel(order="C").tolist())


def pair_scale(own, donor) -> float:
    """The one factor of a directed pair. Only the recipient's total enters."""
    return exact_sum(own) / exact_sum(donor)


def donor_cue(a, donor_food, scale):
    """The unshifted raw map: scale times the donor's sorted food values, least at the densest site.

    a is the recipient's total density. The recipient's food is not an argument."""
    out = np.empty(a.size, dtype=np.float64)
    sites = np.argsort(a.ravel(order="C"), kind="stable")
    out[sites] = scale * np.sort(donor_food.ravel(order="C"), kind="stable")[::-1]
    return out.reshape(a.shape)


def arm_cue(aligned, arm):
    """What the sensor read: a rolled copy, or for the mean arm the unshifted map."""
    return aligned if arm == "mean" else np.roll(aligned, ROLL[arm], (0, 1))


def explain_cue(value, seed, side, donor, states) -> str:
    """Name the likely mistake behind a wrong cue digest. Used in failure text only."""
    st, F = states[seed, side], states[donor, side]["F"]
    a, own, k = st["a"], st["F"], pair_scale(st["F"], F)
    other = "Y" if side == "X" else "X"
    right = donor_cue(a, F, k)
    maps = {"donor values not scaled": lambda: donor_cue(a, F, 1.0),
            "donor scaled by a plain array sum": lambda: donor_cue(a, F, total(own) / total(F)),
            "donor scaled the wrong way round": lambda: donor_cue(a, F, 1 / k),
            "donor scaled twice": lambda: donor_cue(a, F, k * k),
            "donor scaled to recipient maximum": lambda: donor_cue(a, F, own.max() / F.max()),
            "donor scaled then clipped to its old range": lambda: np.clip(right, F.min(), F.max()),
            "donor shifted to recipient mean": lambda: donor_cue(a, F - F.mean() + own.mean(), 1.0),
            "donor matched to recipient mean and spread":
                lambda: donor_cue(a, (F - F.mean()) / F.std() * own.std() + own.mean(), 1.0),
            "the recipient's own values": lambda: donor_cue(a, own, 1.0),
            "dense gets most": lambda: -donor_cue(a, -F, k),
            "scaled donor food in place": lambda: k * F, "recipient food in place": lambda: own,
            "values on the donor's body": lambda: donor_cue(states[donor, side]["a"], F, k)}
    if (seed, other) in states:
        maps["values on the recipient's other history"] = lambda: donor_cue(states[seed, other]["a"], F, k)
        maps["donor scaled to the recipient's other history's total"] = \
            lambda: donor_cue(a, F, pair_scale(states[seed, other]["F"], F))
    for d in (seed, *DONORS[seed]):
        for x in SIDES:
            if (d, x) in states and (d, x) not in ((donor, side), (seed, side)):
                G = states[d, x]["F"]
                maps[f"scaled donor {d}{x}"] = lambda G=G: donor_cue(a, G, pair_scale(own, G))
                maps[f"unscaled donor {d}{x}"] = lambda G=G: donor_cue(a, G, 1.0)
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


def _identity(rows, name, seed, side, states, food, scales, cues, bad):
    """Labels of one state against the maps rebuilt here. Returns repeated mean-arm digests."""
    seen, notes = {"features_sha256": {}, "displacement_sha256": {}}, []
    for slot in SLOTS[seed]:
        donor, arm = slot
        key, r = (seed, side, *slot), rows[(seed, side, *slot)]
        if r.get("state_sha256") != states[seed, side]["state"] or r.get("food_sha256") != food[seed]:
            bad.add(f"{name}_identity", key)
        if number(r["gain"]) != (0.0 if arm == "blind" else 10.0):
            bad.add(f"{name}_gain", (key, r["gain"]))
        if arm == "blind":
            if any(k not in r or r[k] is not None for k in ("scale", "cue_sha256", "features_sha256", "donor_food_sha256")):
                bad.add(f"{name}_blind_null", key)
        else:
            v = number(r.get("scale"))
            if v is None or not v > 0 or v != scales[donor]:
                bad.add(f"{name}_scale", (key, r.get("scale", "missing"), "expected", scales[donor]))
            if r.get("donor_food_sha256") != food[donor]:
                bad.add(f"{name}_donor_food", key)
            if r.get("cue_sha256") != cues[slot]:
                named = [s for s, v in cues.items() if v == r.get("cue_sha256")]
                full = bad.get(f"{name}_cue_digest", {}).get("count", 0) >= 5       # naming is slow
                bad.add(f"{name}_cue_digest", (key, f"is this state's {named}" if named else "" if full else
                                               explain_cue(r.get("cue_sha256"), seed, side, donor, states)))
        for n, first in seen.items():
            v = r.get(n)
            if v is None and arm == "blind" and n == "features_sha256":
                continue
            if type(v) is not str or not SHA.fullmatch(v):
                bad.add(f"{name}_schema", (key, n, v))
                continue
            was = first.setdefault(v, slot)
            if was != slot:
                # Two donors can have nearly the same average signal. Only that pair may coincide.
                if arm == was[1] == "mean":
                    notes.append([n, was[0], donor])
                else:
                    bad.add("motion_collision", (name, key, n, "same as", was))
    return notes


def _earlier(seed, side, base, F, ftotal, food, plain, bad):
    """The unscaled rows of the same pairs: same inputs, unscaled cue, and meals that rebuild.

    Returns their arrival stack."""
    rows, stack = base["unscaled"], base["unscaled_arrivals"]()
    for i, slot in enumerate(SLOTS[seed]):
        q, (donor, arm) = rows[slot], slot
        want = {"state_sha256": base["state"], "food_sha256": food[seed], "gain": 0.0 if arm == "blind" else 10.0,
                "donor_food_sha256": food.get(donor), "cue_sha256": plain.get(slot), "arrival_sha256": digest(stack[i])}
        differ = [n for n, v in want.items() if q.get(n) != v]
        m = meal(stack[i], F, ftotal)
        differ += [n for n, v in (("fraction", m["eaten"] / ftotal), ("packing", m["packing"]), ("overlap", m["overlap"]))
                   if not abs(q[n] - v) <= TOL]
        if differ:
            bad.add("earlier_unscaled_rows", ((seed, side, *slot), differ))
    return stack


def _reused(seed, side, r, base, bad) -> list:
    """A new sensed arm whose signal, movement or arrival is one already recorded for this state."""
    old = {n: {} for n in MOTION}
    for name, rows in (("unscaled", base["unscaled"]), ("earlier", base["prior"])):
        for k, q in rows.items():
            for n in MOTION:
                if q.get(n) is not None:
                    old[n].setdefault(q[n], (name, k))
    notes = []
    for slot in SLOTS[seed][:-1]:
        q = r[(seed, side, *slot)]
        for n in MOTION:
            hit = old[n].get(q.get(n)) if type(q.get(n)) is str else None
            if hit is None or (q.get("scale") == 1.0 and hit == ("unscaled", slot)):
                continue
            # Average signals of matched totals can be nearly equal, so a mean arm is only noted.
            if slot[1] == "mean":
                notes.append([n, slot[0], *map(str, hit)])
            else:
                bad.add("earlier_motion_reused", ((seed, side, *slot), n, hit))
    return notes


def check_state(seed, side, states, f, r, stack, bad, worst):
    """All evidence of one recipient state. Returns (cells, details)."""
    def limit(name, key, value, field, strict=False):
        worst[field] = max(worst.get(field, 0.0), value)
        if not (value < TOL if strict else value <= TOL):
            bad.add(name, (key, field, value))

    base = states[seed, side]
    a, F, prior = base["a"], base["F"], base["prior"]
    ftotal, mass = total(F), total(a)
    if np.unique(a).size != a.size:
        bad.add("density_ties", (seed, side, a.size - np.unique(a).size))
    food = {s: digest(states[s, side]["F"]) for s in (seed, *DONORS[seed])}
    signal, scales, cues, plain, own_total = {}, {}, {}, {}, exact_sum(F)
    y = np.sort(F.ravel())
    for d in DONORS[seed]:
        donor_food = states[d, side]["F"]
        donor_total = exact_sum(donor_food)
        k = scales[d] = own_total / donor_total
        aligned, unscaled, x = donor_cue(a, donor_food, k), donor_cue(a, donor_food, 1.0), np.sort(donor_food.ravel())
        error = abs(exact_sum(aligned) - own_total) / own_total
        limit("scaled_total", (seed, side, d), error, "scaled_cue_total_relative", True)
        if not (0 < k < math.inf and donor_total > 0) or not np.array_equal(aligned, k * unscaled) \
                or not np.array_equal(np.sort(aligned, axis=None), k * x):
            bad.add("scaled_values", (seed, side, d, k))
        signal[str(d)] = {"scale": k, "recipient_total": own_total, "donor_total": donor_total,
                          "sorted_gap_before": float(np.abs(x - y).mean()),
                          "sorted_gap_after": float(np.abs(k * x - y).mean()),
                          "std_ratio_before": float(x.std() / y.std()), "std_ratio_after": float(k * x.std() / y.std()),
                          "with_body": {}, "with_recipient_food": {}}
        for m in ARMS:
            cue = arm_cue(aligned, m)
            cues[d, m], plain[d, m] = digest(cue), digest(arm_cue(unscaled, m))
            if m != "mean":
                signal[str(d)]["with_body"][m] = pearson(cue, a)
                signal[str(d)]["with_recipient_food"][m] = pearson(cue, F)
    if len(set(food.values())) != 5:
        bad.add("donor_food_repeated", (seed, side))
    notes = [_identity(t, n, seed, side, states, food, scales, cues, bad) for t, n in ((f, "frozen"), (r, "raw"))]
    reused = _reused(seed, side, r, base, bad)
    before = _earlier(seed, side, base, F, ftotal, food, plain, bad)

    ceiling, slope = reach(a) * (1 + TOL), F * uptake_slope(a)
    blind2, cells, preds = stack[-1], {}, []
    for i, slot in enumerate(SLOTS[seed]):
        key, a2 = (seed, side, *slot), stack[i]
        row, pred = r[key], number(f[key]["pred"])
        v = {n: number(row[n]) for n in NUMBERS}
        cells[key] = {**{n: v[n] for n in ("fraction", "packing", "overlap")}, "pred": pred}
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
        limit("decomposition", key, abs(math.fsum((v["packing"], v["overlap"], -v["fraction"]))), "decomposition")
        # Bilinear transport is linear in the mass, so the frozen first-order forecast is also what the
        # saved arrivals give when weighted by food times slope at the START density. This ties each
        # arrival to the displacement its forecast was frozen from.
        limit("forecast_arrival_identity", key, abs(total(slope * (a2 - blind2)) / ftotal - pred),
              "forecast_arrival_identity")
        preds.append((pred, slot))
        if slot[1] == "H":
            signal[str(slot[0])]["arrival_moved_vs_unscaled"] = total(np.abs(a2 - before[i])) / 2 / mass

    blind = (seed, side, *BLIND)
    if cells[blind]["pred"] != 0:
        bad.add("blind_forecast", (seed, side))
    for name, old in (("body_mirror", prior["blind"]), ("donor_mirror", base["unscaled"][BLIND])):
        for n in ("fraction", "packing", "overlap"):
            limit("calibration", (*blind, name), abs(cells[blind][n] - old[n]), "calibration")
        for n in ("displacement_sha256", "arrival_sha256"):
            if r[blind].get(n) != old[n]:
                bad.add("calibration", (blind, n, f"differs from the {name} blind row"))
    preds.sort(key=lambda t: t[0])
    gaps = sorted(((y[0] - x[0], [x[1], y[1]]) for x, y in zip(preds, preds[1:])), key=lambda t: t[0])
    close = [[x[1], y[1]] for i, x in enumerate(preds) for y in preds[i + 1:] if y[0] - x[0] <= 2 * TOL]
    return cells, {"group": base["group"], "signal": signal, "body_food_correlation": pearson(a, F),
                   "smallest_forecast_gap": {"gap": gaps[0][0], "rows": gaps[0][1]} if gaps else None,
                   "swaps_the_transport_identity_may_miss": close, "repeated_mean_arm_digests": notes,
                   "mean_arm_digests_seen_in_earlier_rows": reused}


def signal_summary(info) -> dict:
    """What matching the totals did to the supplied values, by side and group."""
    out = {}
    for x in SIDES:
        for g, d in (*GROUPS.items(), ("all", {"seeds": SEEDS})):
            v = [q for s in d["seeds"] for q in info[f"{s}{x}"]["signal"].values()]
            cols = {n: [q[n] for q in v] for n in ("scale", "sorted_gap_before", "sorted_gap_after", "std_ratio_before",
                                                   "std_ratio_after", "arrival_moved_vs_unscaled") if n in v[0]}
            cols |= {f"H_{n}": [q[n]["H"] for q in v] for n in ("with_body", "with_recipient_food")}
            out.setdefault(x, {})[g] = {
                **{n: {"median": statistics.median(c), "min": min(c), "max": max(c)} for n, c in cols.items()},
                "pairs": len(v), "gap_smaller_after": sum(q["sorted_gap_after"] < q["sorted_gap_before"] for q in v)}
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
                   "swaps_the_transport_identity_may_miss":
                       sum(len(v["swaps_the_transport_identity_may_miss"]) for v in info.values())}, bad


# ------------------------------- readout -------------------------------
def conditions(c) -> dict:
    """The three parts of the rule. The gain is strict; the two losses may equal the floor."""
    return {"J_above_p": c["J"] > P, "within_p_of_native": c["A0_minus_T"] >= -P,
            "shift_average_not_above_mean": c["shift_average_minus_M"] <= P}


def contrasts(v) -> dict:
    """Named differences of one reading. v holds the levels; O and O_mean are the earlier own values."""
    avg = math.fsum(v[m] for m in SHIFTS) / 4
    out = {"A0_minus_shift_average": v["A0"] - avg, "A0_minus_M": v["A0"] - v["M"], "A0_minus_B": v["A0"] - v["B"],
           "A0_minus_T": v["A0"] - v["T"], "shift_average_minus_M": avg - v["M"],
           "shift_average_minus_B": avg - v["B"], "M_minus_B": v["M"] - v["B"], "T_minus_R": v["T"] - v["R"],
           "T_minus_B": v["T"] - v["B"], "A0_minus_best_shift": v["A0"] - max(v[m] for m in SHIFTS),
           **{f"A0_minus_shift_{name}": v["A0"] - v[m] for m, name in SHIFTS.items()}}
    out["J"] = min(out["A0_minus_shift_average"], out["A0_minus_M"], out["A0_minus_B"])
    if "O" in v:
        out["A0_minus_O"] = v["A0"] - v["O"]
        out["spatial_gain_minus_own"] = (v["A0"] - v["M"]) - (v["O"] - v["O_mean"])
    return out


def levels(cells, prior, seed, side, donor, field) -> dict:
    """Levels of one donor's reading. W is the west copy alone; the average is never stored as a letter."""
    get = lambda d, m: cells[seed, side, d, m][field]  # noqa: E731
    old = lambda m: prior[seed, side, m][field]  # noqa: E731
    return {"A0": get(donor, "H"), **{m: get(donor, m) for m in SHIFTS}, "M": get(donor, "mean"), "B": get(*BLIND),
            "T": old("real_H"), "R": old("real_mean"), "O": old("hist_H"), "O_mean": old("hist_mean")}


def reading(cells, prior, seed, side, donor) -> dict:
    v = levels(cells, prior, seed, side, donor, "fraction")
    c = contrasts(v)
    cond = conditions(c)
    edge = {"J": c["J"] - P, "A0_minus_T": c["A0_minus_T"] + P, "shift_average_minus_M": c["shift_average_minus_M"] - P}
    parts, raw_parts = {}, {}
    for n in ("packing", "overlap"):
        u = raw_parts[n] = levels(cells, prior, seed, side, donor, n)
        u["shift_average"] = math.fsum(u[m] for m in SHIFTS) / 4
        parts[n] = contrasts(u)
        del parts[n]["J"], parts[n]["A0_minus_best_shift"]
    return {"levels": {**v, "shift_average": math.fsum(v[m] for m in SHIFTS) / 4}, "contrasts": c,
            "best_shift": max(SHIFTS, key=lambda m: v[m]), "conditions": cond, "pass": all(cond.values()), **parts,
            "part_levels": raw_parts,
            "within_1e-12_of_a_threshold": [k for k, x in edge.items() if abs(x) <= TOL]}


def earlier_passes(prior, side, family) -> dict:
    """The same rule on the earlier raw fractions of one family, with the earlier blind."""
    out = {}
    for s in SEEDS:
        q = lambda m: prior[s, side, m]["fraction"]  # noqa: B023, E731
        c = contrasts({"A0": q(f"{family}_H"), **{m: q(f"{family}_{m}") for m in SHIFTS}, "M": q(f"{family}_mean"),
                       "B": q("blind"), "T": q("real_H"), "R": q("real_mean")})
        out[s] = {"contrasts": c, "conditions": conditions(c), "pass": all(conditions(c).values())}
    return out


def agreement(hit: dict) -> dict:
    """At least 12 of 15 recipients and at least 3 of 5 in every group."""
    by = {g: sum(bool(hit[s]) for s in v["seeds"]) for g, v in GROUPS.items()}
    return {"count": sum(by.values()), "n": len(SEEDS), "by_group": by, "seeds": [s for s in SEEDS if hit[s]],
            "pass": sum(by.values()) >= 12 and min(by.values()) >= 3}


def summary(v: dict) -> dict:
    """Medians and range over recipients of one donor-averaged contrast."""
    return {"median": statistics.median(v.values()), "min": min(v.values()), "max": max(v.values()),
            "group_median": {g: statistics.median(v[s] for s in d["seeds"]) for g, d in GROUPS.items()},
            "group_range": {g: [min(v[s] for s in d["seeds"]), max(v[s] for s in d["seeds"])] for g, d in GROUPS.items()},
            "above_p": sum(x > P for x in v.values()), "below_minus_p": sum(x < -P for x in v.values()),
            "positive": sum(x > TOL for x in v.values()), "negative": sum(x < -TOL for x in v.values()),
            "unresolved": sum(abs(x) <= TOL for x in v.values())}


def per_donor(test) -> dict:
    """A yes or no asked of every donor: pairs, and recipients where at least 3 of 4 say yes."""
    hit = {s: [d for d in DONORS[s] if test(s, d)] for s in SEEDS}
    return {"pairs": sum(map(len, hit.values())), "of_pairs": 60, "donors": {str(s): v for s, v in hit.items()},
            "at_least_3_of_4": agreement({s: len(v) >= 3 for s, v in hit.items()})}


def side_score(cells, prior, side) -> dict:
    rec = {s: {d: reading(cells, prior, s, side, d) for d in DONORS[s]} for s in SEEDS}
    val = lambda s, d, n: rec[s][d]["contrasts"][n]  # noqa: E731
    won = lambda s, d: rec[s][d]["pass"]  # noqa: E731
    count = {s: sum(won(s, d) for d in DONORS[s]) for s in SEEDS}
    robust = {s: count[s] >= 3 for s in SEEDS}
    native = lambda s, d: val(s, d, "T_minus_R") > P and val(s, d, "T_minus_B") > P  # noqa: E731
    means = {s: {part: {n: math.fsum(rec[s][d][part][n] for d in DONORS[s]) / 4 for n in rec[s][DONORS[s][0]][part]}
                 for part in ("contrasts", "packing", "overlap")} for s in SEEDS}
    moves, tables = {}, {}
    for name, family in (("own_values", "hist"), ("fixed_ladder", "mirror")):
        old = earlier_passes(prior, side, family)
        tables[name] = {**agreement({s: old[s]["pass"] for s in SEEDS}), "per_seed": {str(s): old[s] for s in SEEDS}}
        kind = {(True, True): "retained", (False, True): "gained", (True, False): "lost", (False, False): "neither"}
        moves[name] = {k: [s for s in SEEDS if kind[old[s]["pass"], robust[s]] == k] for k in kind.values()}
        moves[name]["donor_passes_among_earlier_passes"] = sum(count[s] for s in SEEDS if old[s]["pass"])
        moves[name]["donor_passes_among_earlier_misses"] = sum(count[s] for s in SEEDS if not old[s]["pass"])
    watch = {str(s): {"fixed_ladder": tables["fixed_ladder"]["per_seed"][str(s)]["pass"],
                      "own_values": tables["own_values"]["per_seed"][str(s)]["pass"], "donors_passing":
                      [d for d in DONORS[s] if won(s, d)], "count": count[s], "robust": robust[s]}
             for s in (51, 52, 54, 53, 55)}
    names = rec[51][52]["contrasts"]
    return {
        "robust": {**agreement(robust), "with_native_gain_seeds":
                   [s for s in SEEDS if robust[s] and all(native(s, d) for d in DONORS[s])]},
        "counts": {str(s): count[s] for s in SEEDS},
        "recipients_by_count": {str(n): [s for s in SEEDS if count[s] == n] for n in range(5)},
        "all_four": agreement({s: count[s] == 4 for s in SEEDS}), "any": agreement({s: count[s] > 0 for s in SEEDS}),
        "donor_level": {
            "joint": per_donor(won),
            **{n: per_donor(lambda s, d: rec[s][d]["conditions"][n]) for n in rec[51][52]["conditions"]},
            "above_native_sign": per_donor(lambda s, d: val(s, d, "A0_minus_T") > TOL),
            "above_native_by_p": per_donor(lambda s, d: val(s, d, "A0_minus_T") > P),
            "within_p_of_native_both_ways": per_donor(lambda s, d: abs(val(s, d, "A0_minus_T")) <= P),
            "not_more_than_p_below_own": per_donor(lambda s, d: val(s, d, "A0_minus_O") >= -P),
            "joint_and_not_more_than_p_below_own": per_donor(lambda s, d: won(s, d) and val(s, d, "A0_minus_O") >= -P),
            "joint_and_native_gain": per_donor(lambda s, d: won(s, d) and native(s, d)),
            "above_best_shift": per_donor(lambda s, d: val(s, d, "A0_minus_best_shift") > P)},
        "donor_level_signs": {n: {"positive": sum(val(s, d, n) > TOL for s in SEEDS for d in DONORS[s]),
                                  "negative": sum(val(s, d, n) < -TOL for s in SEEDS for d in DONORS[s]),
                                  "unresolved": sum(abs(val(s, d, n)) <= TOL for s in SEEDS for d in DONORS[s])}
                              for n in names},
        "donor_mean_summary": {part: {n: summary({s: means[s][part][n] for s in SEEDS}) for n in means[51][part]}
                               for part in ("contrasts", "packing", "overlap")},
        "transitions": moves, "earlier": tables, "watched_seeds": watch,
        "per_recipient": {str(s): {"donors": {str(d): v for d, v in rec[s].items()}, "count": count[s],
                                   "robust": robust[s], "donor_mean": means[s]} for s in SEEDS}}


def forecast_check(cells, side) -> dict:
    """Aligned minus the average moved copy, donor by donor and then averaged over the four donors."""
    def gain(s, field):
        q = lambda d, m: cells[s, side, d, m][field]  # noqa: E731
        return math.fsum(q(d, "H") - math.fsum(q(d, m) for m in SHIFTS) / 4 for d in DONORS[s]) / 4
    act, prd = ({s: gain(s, n) for s in SEEDS} for n in ("fraction", "pred"))
    ok = {s: abs(act[s]) > TOL and abs(prd[s]) > TOL and (act[s] > 0) == (prd[s] > 0) for s in SEEDS}
    mae = math.fsum(abs(act[s] - prd[s]) for s in SEEDS) / 15
    zero = math.fsum(abs(act[s]) for s in SEEDS) / 15
    return {"mae": mae, "mae_of_zero": zero, "signs_correct": sum(ok.values()), "n": 15,
            "pass": mae < zero and sum(ok.values()) >= 12,
            "per_seed": {str(s): {"measured": act[s], "predicted": prd[s], "sign_correct": ok[s]} for s in SEEDS}}


def exact_pass(v) -> bool:
    """The rule on the stored binary64 levels in exact rational arithmetic."""
    q = {k: Fraction(v[k]) for k in ("A0", *SHIFTS, "M", "B", "T")}
    p, avg = Fraction(P), sum(q[m] for m in SHIFTS) / 4
    return min(q["A0"] - avg, q["A0"] - q["M"], q["A0"] - q["B"]) > p and q["A0"] - q["T"] >= -p and avg - q["M"] <= p


OUTCOME = {(True, True): "still_passing", (True, False): "lost", (False, True): "rescued", (False, False): "still_failing"}
NAMED = {"recipients_51_52_54": lambda s, d: s in (51, 52, 54), "recipients_53_55": lambda s, d: s in (53, 55),
         "donor_56_to_57_58_59_60": lambda s, d: d == 56,
         "recipients_57_58_59_60_other_donors": lambda s, d: 57 <= s <= 60 and d != 56,
         "recipient_56": lambda s, d: s == 56}


def paired_score(new, old, own) -> dict:
    """Each pair before (unscaled) and after (scaled). new and old: {(recipient, donor): reading}.

    Descriptive. Nothing here enters the primary decision."""
    kind = {k: OUTCOME[old[k]["pass"], new[k]["pass"]] for k in new}

    def tally(keep):
        got = [kind[k] for k in kind if keep(*k)]
        n = {o: got.count(o) for o in OUTCOME.values()}
        return {"pairs": len(got), "before": n["still_passing"] + n["lost"], "after": n["still_passing"] + n["rescued"],
                **n, "net": n["rescued"] - n["lost"]}

    def short(q):
        c = q["contrasts"]
        parts = {n: c[n] for n in ("A0_minus_shift_average", "A0_minus_M", "A0_minus_B")}
        return {**{n: q[n] for n in ("levels", "contrasts", "best_shift", "pass", "packing", "overlap")},
                "failed": [n for n, ok in q["conditions"].items() if not ok], "J_set_by": min(parts, key=parts.get)}

    def change(k):
        a, b = new[k], old[k]
        lv = ("A0", "M", "B", "shift_average", *SHIFTS)
        out = {"fraction": {**{(f"shift_{SHIFTS[n]}" if n in SHIFTS else n): a["levels"][n] - b["levels"][n] for n in lv},
                            **{n: a["contrasts"][n] - b["contrasts"][n] for n in a["contrasts"]}}}
        for part in ("packing", "overlap"):
            out[part] = {**{n: a["part_levels"][part][n] - b["part_levels"][part][n] for n in ("A0", "M", "shift_average")},
                         **{n: a[part][n] - b[part][n] for n in a[part]}}
        return out

    delta = {k: change(k) for k in new}
    means = {s: {part: {n: math.fsum(delta[s, d][part][n] for d in DONORS[s]) / 4 for n in v}
                 for part, v in delta[s, DONORS[s][0]].items()} for s in SEEDS}
    count = {n: {s: sum(t[s, d]["pass"] for d in DONORS[s]) for s in SEEDS} for n, t in (("before", old), ("after", new))}
    recipients = {}
    for name, least in (("any", 1), ("robust", 3), ("unanimous", 4)):
        hit = {n: {s: c[s] >= least for s in SEEDS} for n, c in count.items()}
        recipients[name] = {**{n: agreement(h) for n, h in hit.items()},
                            "kept": [s for s in SEEDS if hit["before"][s] and hit["after"][s]],
                            "lost": [s for s in SEEDS if hit["before"][s] and not hit["after"][s]],
                            "gained": [s for s in SEEDS if hit["after"][s] and not hit["before"][s]],
                            "neither": [s for s in SEEDS if not hit["before"][s] and not hit["after"][s]]}
    recipients["passes_per_recipient"] = {str(s): {n: c[s] for n, c in count.items()} for s in SEEDS}
    everything = tally(lambda s, d: True)
    return {"all": everything, "by_group": {g: tally(lambda s, d: s in v["seeds"]) for g, v in GROUPS.items()},
            "by_donor": {str(x): tally(lambda s, d: d == x) for x in SEEDS},
            "by_recipient": {str(x): tally(lambda s, d: s == x) for x in SEEDS},
            "own_values_passed": tally(lambda s, d: own[s]), "own_values_failed": tally(lambda s, d: not own[s]),
            "named": {n: tally(test) for n, test in NAMED.items()},
            "lists": {o: [list(k) for k in kind if kind[k] == o] for o in OUTCOME.values()},
            "majority": {"prior_failures": 60 - everything["before"], "prior_passes": everything["before"],
                         **{n: everything[n] for n in ("rescued", "lost", "net")},
                         "gross_rescue_at_least_10": everything["rescued"] >= 10,
                         "net_gain_at_least_10": everything["net"] >= 10},
            "recipients": recipients,
            "per_pair": {f"{s}<-{d}": {"outcome": kind[s, d], "own_values_passed": own[s], "before": short(old[s, d]),
                                       "after": short(new[s, d]), "change": delta[s, d]} for s, d in new},
            "donor_mean_change_per_recipient": {str(s): v for s, v in means.items()},
            "donor_mean_change": {part: {n: summary({s: means[s][part][n] for s in SEEDS}) for n in v}
                                  for part, v in means[51].items()}}


def score(cells, prior, unscaled) -> dict:
    sides, paired, odd = {}, {}, []
    for x in SIDES:
        sides[x] = side_score(cells, prior, x)
        new, old = ({(s, d): reading(c, prior, s, x, d) for s in SEEDS for d in DONORS[s]} for c in (cells, unscaled))
        own = {s: sides[x]["earlier"]["own_values"]["per_seed"][str(s)]["pass"] for s in SEEDS}
        paired[x] = paired_score(new, old, own)
        odd += [[layer, x, *k] for layer, t in (("scaled", new), ("unscaled", old)) for k, v in t.items()
                if exact_pass(v["levels"]) != v["pass"]]
    paired["X"]["majority"] = None               # fixed for Y only
    return {"units": "fraction of the food present (times 100 = percentage points)", "practical_floor": P,
            "sign_deadband": TOL, "primary": sides["Y"]["robust"], "sides": sides, "paired": paired,
            "decisions_that_change_in_exact_arithmetic": odd,
            "forecast": {x: forecast_check(cells, x) for x in SIDES}}


def reconcile(s, bad):
    """The unscaled and own-value decisions, recomputed here, must be the ones already on record."""
    y, x = s["paired"]["Y"], s["paired"]["X"]
    old = y["recipients"]["robust"]["before"]
    got = {"Y pairs": y["all"]["before"], "Y by group": [v["before"] for v in y["by_group"].values()],
           "Y robust": old["count"], "Y robust by group": list(old["by_group"].values()), "X pairs": x["all"]["before"],
           "Y own": s["sides"]["Y"]["earlier"]["own_values"]["count"],
           "Y failures where own passed": [y["own_values_passed"]["pairs"], y["own_values_passed"]["pairs"] - y["own_values_passed"]["before"]],
           "Y failures where own failed": [y["own_values_failed"]["pairs"], y["own_values_failed"]["pairs"] - y["own_values_failed"]["before"]]}
    want = {"Y pairs": 41, "Y by group": [5, 16, 20], "Y robust": 10, "Y robust by group": [0, 5, 5], "X pairs": 0,
            "Y own": 13, "Y failures where own passed": [52, 11], "Y failures where own failed": [8, 8]}
    for n, v in want.items():
        if got[n] != v:
            bad.add("earlier_counts", (n, got[n], "on record", v))


def decisions(s) -> dict:
    """Everything that is a yes or no in a score, for comparing two scores."""
    return {x: [v["robust"], v["counts"], v["donor_level"], v["all_four"], v["any"], v["transitions"],
                s["paired"][x]["lists"], s["paired"][x]["recipients"], s["forecast"][x]["pass"]]
            for x, v in s["sides"].items()}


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


PRIOR = "study/body_mirror"
UNSCALED = "study/donor_mirror"
IDENTITIES = "study/reached_flow/verification/archive-identities.json"
PINS = {
    f"{PRIOR}/results/raw.json": "2df321cc16a26bef56f242e1c17a19bcbd49c6784dabd1d47e1e2ad8df21966e",
    f"{PRIOR}/frozen/predictions.json": "5c1575f9ad71fcbec52b8fb0c390ac2adceaeb5ed606425f98c760b01c1e057e",
    f"{UNSCALED}/results/raw.json": "a502e4d8a7c94c70b9a1f25f090705b7725b27b2f420e5d280fafdcff8f0634e",
    f"{UNSCALED}/frozen/predictions.json": "65caee2ac3e10a6e2048017027fa0965f2e246aab6faabda736b362f237f1e3e",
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
    before = {}
    for r in strict_json(blobs[f"{PRIOR}/results/raw.json"])["rows"]:
        before.setdefault((r["seed"], r["side"]), {})[r["arm"]] = r
    need(len(before) == 30 and all(len(v) == 17 for v in before.values()), "earlier rows")
    pairs = strict_json(blobs[f"{UNSCALED}/results/raw.json"])
    listed, unscaled = pairs["arrival_files_sha256"], {}
    for r in pairs["rows"]:
        unscaled.setdefault((r["seed"], r["side"]), {})[r["donor"], r["arm"]] = r
    need(len(pairs["rows"]) == 750 and all(tuple(unscaled[s, x]) == SLOTS[s] for s in SEEDS for x in SIDES),
         "unscaled donor rows")

    def stack(seed, side):
        blob = git.blob(BASE, f"{UNSCALED}/results/arrivals/{seed}{side}.npy")
        need(sha256(blob) == listed[f"{seed}{side}.npy"], f"{seed}{side} unscaled arrivals")
        return read_arrivals(blob)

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
                a, rows = np.asarray(A, dtype=np.float64).sum(axis=0), before[seed, side]
                need(all(r["state_sha256"] == promised and r["food_sha256"] == digest(F) for r in rows.values()),
                     f"{seed}{side} earlier row identity")
                # The donor recipe applied to the recipient's own values must give the earlier cue.
                need(digest(donor_cue(a, F, 1.0)) == rows["hist_H"]["cue_sha256"], f"{seed}{side} earlier own-value cue")
                out[seed, side] = {"state": promised, "group": group, "F": F, "a": a, "prior": rows,
                                   "unscaled": unscaled[seed, side],
                                   "unscaled_arrivals": lambda s=seed, x=side: stack(s, x)}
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
    old, info = strict_json(git.blob(BASE, f"{UNSCALED}/results/raw.json"))["provenance"], {}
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
        info[name] = {"same_as_unscaled": not differ if shared else None, "not_reported": [k for k in old if k not in new]}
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
    "Features and displacements are only digests here. They are matched between the frozen and measured "
    "files and against earlier rows, not recomputed. A wrong map sensed under a right label, carried through "
    "features, displacement, forecast and arrival alike, passes unless it repeats an earlier recorded digest.",
    "The transport identity separates two arms only when their forecasts differ by more than the tolerance. "
    "smallest_forecast_gap and swaps_the_transport_identity_may_miss say where that is thin. With matched "
    "totals the mean arms of two donors can be especially close.",
    "Runner gates are read as named true values. Their meaning is the runner's.",
    "Local Git order shows which bytes were committed first, not that nothing was run unrecorded.",
    "Four donors per recipient reuse the same five states of a group. The 60 pairs and 15 recipients are not "
    "independent trials. One arrival and one meal on known states; no claim about mechanism, need or benefit over time.",
    "Matching the total matches the mean of the raw cue, not the size, spread or shape of the sensed features. "
    "A change in how many pairs pass does not say what the controller senses.",
]


def audit(repo) -> dict:
    git, bad = Git(repo), Failures()
    out = {"schema": "scaled-donor-independent/1", "numpy": np.__version__,
           "python": sys.version.split()[0], "limits": LIMITS, "rows": len(KEYS)}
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
            prior = {(*k, m): r for k, st in states.items() for m, r in st["prior"].items()}
            unscaled = {(*k, *slot): r for k, st in states.items() for slot, r in st["unscaled"].items()}
            out["runner_gate_names"] = {"frozen": sorted(frozen["gates"]), "raw": sorted(raw["gates"])}
            out["score"] = score(cells, prior, unscaled)
            reconcile(out["score"], bad)
            rebuilt = score({k: {**c, "fraction": c["rebuilt"]} for k, c in cells.items()}, prior, unscaled)
            out["rebuilt_meals_give_the_same_decisions"] = decisions(out["score"]) == decisions(rebuilt)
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
        p, fc = out["score"]["primary"], out["score"]["forecast"]["Y"]
        n = out["score"]["paired"]["Y"]["all"]
        print(f"VALID rows={out['rows']} primary={'PASS' if p['pass'] else 'MISS'} recipients={p['count']}/15 "
              f"groups={p['by_group']} pairs={n['before']}->{n['after']}/60 rescued={n['rescued']} lost={n['lost']} "
              f"forecast={'PASS' if fc['pass'] else 'MISS'} "
              f"rebuilt_same={out['rebuilt_meals_give_the_same_decisions']}")
        return 0
    print("INVALID " + "; ".join(f"{k} x{v['count']}: {v['examples'][0]}" for k, v in out["failures"].items()))
    return 1


if __name__ == "__main__":
    sys.exit(main())
