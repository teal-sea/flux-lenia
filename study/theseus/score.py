"""Primary offline scorer of the material itinerary study. Rules: PROTOCOL.md.

    python -B study/theseus/score.py --runs DIR --out SCORE
    python -B study/theseus/score.py --runs DIR --check SCORE
    ... [--practice-start DIR_99 --interval N]   # outside world 99 only, no panel verdict

It reads saved records only and never advances a world. Any failed check in any arm
prints every failure and writes nothing.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import math
import os
import re
import sys
import tempfile
import zipfile
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
OLD = HERE.parent / "loop_body_map"
MANIFEST = HERE / "frozen" / "manifest.json"


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


RL = _load("theseus_old_run_loop", OLD / "run_loop.py")   # clock and body map only
SC = RL.SC                                                # original shape rules

SEEDS = tuple(range(101, 111))
ARMS = ("home", "cw", "ccw")
DIRECTIONS = ("cw", "ccw")
BASE = "16492de41621817a85e1a9ba1ce5ca59f54622dd"
VERSIONS = {"python": "3.14.10", "numpy": "2.5.5", "jax": "0.12.1"}
CELLS, RADIUS, SIDE, REAL_INTERVAL = 128, 8, 32, 500
MASKS = {"cw": ((-32, 0), (-32, 32), (0, 32), (0, 0), (0, 0)),
         "ccw": ((0, 32), (-32, 32), (-32, 0), (0, 0), (0, 0))}
FIELDS = ("P", "Q", "cw_P", "cw_Q", "ccw_P", "ccw_Q")
COUNTER = {"cw": (2, 3), "ccw": (4, 5)}
TOL, NEGATIVE, AGREE, LARGE = 1e-8, -1e-10, 1e-10, 0.01
MAX_BYTES = 70 * 2 ** 20
SIDECAR_KEYS = frozenset((
    "schema", "seed", "arm", "practice", "interval", "steps", "center", "start_sha256",
    "state_sha256", "map_sha256", "manifest_sha256", "npz_sha256", "python", "numpy", "jax",
    "cpu", "seconds", "steady_seconds"))
STATE_SHAPES = {"A": (5, 3, CELLS, CELLS), "G": (5, 9, CELLS, CELLS), "F": (5, CELLS, CELLS),
                "DA": (5, 6, 3, CELLS, CELLS), "DF": (5, 6, CELLS, CELLS)}
SERIES = ("tv", "drift", "residual", "minimum", "subset")
VISUALS = ("body", "mark_body", "mark_food")
REQUIRED_SOURCES = (
    "study/theseus/PROTOCOL.md", "study/theseus/run.py", "study/theseus/score.py",
    "study/loop_body_map/run_loop.py", "study/loop_body_map/score.py",
    "engine/neural_field.py", "engine/nutrient.py", "scripts/food_selection.py",
    "outputs/species/SPECIES_001_OSCILLIS_genome.json")


class Invalid(ValueError):
    pass


def require(ok, what):
    if not ok:
        raise Invalid(what)


def file_sha(path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def is_sha(x) -> bool:
    return type(x) is str and re.fullmatch("[0-9a-f]{64}", x) is not None


def read_json(path) -> dict:
    def pairs(items):
        require(len({k for k, _ in items}) == len(items), f"duplicate JSON key in {path.name}")
        return dict(items)

    def constant(x):
        raise Invalid(f"non-finite number in {path.name}")

    out = json.loads(path.read_text(), object_pairs_hook=pairs, parse_constant=constant)
    require(type(out) is dict, f"{path.name} is not an object")
    return out


# ------------------------------- quantities -------------------------------
def disk(center, offset) -> np.ndarray:
    """Closed wrapped Euclidean disk of radius 8 about center + offset."""
    y, x = (np.arange(CELLS) - (c + o) for c, o in zip(center, offset))
    y, x = ((d + CELLS // 2) % CELLS - CELLS // 2 for d in (y, x))
    return y[:, None] ** 2 + x[None, :] ** 2 <= RADIUS ** 2


def first_center(A0) -> list:
    body = A0.sum(axis=0)
    return [int(i) for i in np.unravel_index(int(np.argmax(body)), body.shape)]


def offsets_for(arm: str, interval: int) -> np.ndarray:
    cfg = {"leg_cells": SIDE, "step_interval": interval}
    return np.array([RL.sched_offset(arm, k * interval, cfg) for k in range(161)], dtype=np.int64)


def tv_of(PA, PF, QA, QF, P0, Q0) -> float:
    return 0.5 * float(np.abs(PA / P0 - QA / Q0).sum() + np.abs(PF / P0 - QF / Q0).sum())


def excess_of(carry, background, opposite, stationary) -> list:
    return [c - max(b, o, s) for c, b, o, s in zip(carry, background, opposite, stationary)]


def is_large(value: float) -> bool:
    return bool(value > LARGE)


def first_not_above(values, bar):
    """First prefix (1..5) at which the advantage is at or below bar, else None."""
    return next((i + 1 for i, v in enumerate(values) if not v > bar), None)


def diagnostics_of(A, F, DA, DF, start_total, P0, Q0) -> dict:
    """The four recorded error measures, recomputed from one full state."""
    totals = ((A.sum() + F.sum(), start_total), (DA[0].sum() + DF[0].sum(), P0),
              (DA[1].sum() + DF[1].sum(), Q0))
    subset = 0.0
    for p, q in COUNTER.values():
        for over, under in ((p, 0), (q, 1)):
            subset = max(subset, float((DA[over] - DA[under]).max()),
                         float((DF[over] - DF[under]).max()))
    return {"drift": max(float(abs(t - s) / s) for t, s in totals),
            "residual": max(float(np.abs(DA[0] + DA[1] - A).max()),
                            float(np.abs(DF[0] + DF[1] - F).max())),
            "minimum": float(min(A.min(), F.min(), DA.min(), DF.min())),
            "subset": max(0.0, subset)}


def check_gates(d: dict, where: str):
    """d holds scalars or arrays of the four error measures."""
    for key in ("drift", "residual", "subset"):
        v = np.asarray(d[key])
        require(bool(np.isfinite(v).all() and (v >= 0).all() and (v <= TOL).all()),
                f"{where}: {key} fails the 1e-8 gate (max {np.max(v):.6g})")
    v = np.asarray(d["minimum"])
    require(bool(np.isfinite(v).all() and (v >= NEGATIVE).all()),
            f"{where}: amount below -1e-10 (min {np.min(v):.6g})")


def check_nonincreasing(values, where: str):
    v = np.asarray(values, dtype=np.float64)
    require(bool(np.isfinite(v).all() and (np.diff(v) <= TOL).all()), f"{where} increases")


# ------------------------------- inputs -------------------------------
def load_manifest(path: Path = None, root: Path = None):
    path, root = path or MANIFEST, root or ROOT
    require(path.is_file(), "no frozen manifest at study/theseus/frozen/manifest.json")
    m = read_json(path)
    require(set(m) == {"schema", "base", "files"} and type(m["schema"]) is int
            and m["schema"] == 1 and m["base"] == BASE and type(m["files"]) is dict,
            "manifest header differs from the interface")
    want = list(REQUIRED_SOURCES) + [f"study/loop_body_map/results/runs/{s}/{n}" for s in SEEDS
                                     for n in ("start.npz", "start.meta.json")]
    missing = sorted(set(want) - set(m["files"]))
    require(not missing, f"manifest lacks required files: {missing}")
    for name, sha in m["files"].items():
        p = Path(name)
        require(not p.is_absolute() and ".." not in p.parts and is_sha(sha),
                f"bad manifest entry {name!r}")
        require((root / p).is_file() and file_sha(root / p) == sha,
                f"file differs from the manifest: {name}")
    return file_sha(path)


def load_start(folder: Path, seed: int) -> dict:
    npz, side = folder / "start.npz", folder / "start.meta.json"
    require(npz.is_file() and side.is_file(), f"seed {seed}: start files missing")
    meta = read_json(side)
    with np.load(npz, allow_pickle=False) as z:
        A, G, F = (np.array(z[k]) for k in ("A", "G", "F"))
    for name, x, shape in (("A", A, (3, CELLS, CELLS)), ("G", G, (9, CELLS, CELLS)),
                           ("F", F, (CELLS, CELLS))):
        require(x.dtype == np.float64 and x.shape == shape and bool(np.isfinite(x).all()),
                f"seed {seed}: start {name} has wrong type, shape or values")
    require(A.min() >= 0 and F.min() >= 0, f"seed {seed}: negative start amount")
    state, raw = SC.digest(A, G, F), file_sha(npz)
    require(meta.get("seed") == seed and meta.get("start_state_sha256") == state
            and meta.get("npz_sha256") == raw, f"seed {seed}: start does not match its sidecar")
    center = first_center(A)
    home = disk(center, (0, 0))
    P = A * home
    P0, Q0 = float(P.sum()), float((A * ~home).sum() + F.sum())
    require(P0 > 0 and Q0 > 0, f"seed {seed}: empty denominator")
    return {"A": A, "F": F, "B0": A.sum(axis=0), "center": center, "P0": P0, "Q0": Q0,
            "total": float(A.sum() + F.sum()), "start_sha256": raw, "state_sha256": state,
            "map_sha256": SC.digest(RL.fixed_body_mirror(A))}


def check_sidecar(side: dict, npz: Path, start: dict, seed: int, arm: str, interval: int,
                  practice: bool, manifest_sha):
    where = f"seed {seed} {arm}"
    require(set(side) == SIDECAR_KEYS, f"{where}: sidecar keys differ: "
            f"{sorted(set(side) ^ SIDECAR_KEYS)}")
    want = {"schema": 1, "seed": seed, "arm": arm, "practice": practice, "interval": interval,
            "steps": 160 * interval, "center": start["center"],
            "start_sha256": start["start_sha256"], "state_sha256": start["state_sha256"],
            "map_sha256": start["map_sha256"], "manifest_sha256": manifest_sha, **VERSIONS}
    for key, value in want.items():
        got = side[key]
        same = type(got) is type(value) and got == value
        if key == "center":
            same = same and all(type(i) is int for i in got)
        require(same, f"{where}: sidecar {key} is {got!r}, expected {value!r}")
    require(type(side["cpu"]) is str and side["cpu"].strip() != "", f"{where}: empty cpu")
    for key in ("seconds", "steady_seconds"):
        v = side[key]
        require(type(v) in (int, float) and math.isfinite(v) and v > 0,
                f"{where}: {key} must be finite and positive")
    require(side["steady_seconds"] <= side["seconds"], f"{where}: steady exceeds total time")
    require(npz.stat().st_size < MAX_BYTES, f"{where}: array file is 70 MiB or more")
    require(side["npz_sha256"] == file_sha(npz), f"{where}: array file changed")


def load_arrays(npz: Path, arm: str, interval: int, where: str) -> dict:
    N = interval
    with zipfile.ZipFile(npz) as z:
        names = z.namelist()
    with np.load(npz, allow_pickle=False) as z:
        rec = {k: np.array(z[k]) for k in z.files}
    clocks = {"gate_t": np.arange(1, 6) * SIDE * N,
              "probe_t": np.array([0] + [k * SIDE * N for k in range(1, 5)]) + 1,
              "frame_t": np.arange(41) * 4 * N, "sample_t": np.arange(161) * N,
              "offsets": offsets_for(arm, N)}
    spec = {k: (np.int64, v.shape) for k, v in clocks.items()}
    for prefix in ("gate", "probe"):
        spec.update({f"{prefix}_{k}": (np.float64, s) for k, s in STATE_SHAPES.items()})
    spec.update({k: (np.float32, (41, CELLS, CELLS)) for k in VISUALS})
    spec.update({k: (np.float64, (161,)) for k in SERIES})
    require(set(rec) == set(spec) and len(names) == len(spec),
            f"{where}: array keys differ: {sorted(set(rec) ^ set(spec))}")
    for key, (dtype, shape) in spec.items():
        x = rec[key]
        require(x.dtype == np.dtype(dtype) and x.shape == shape,
                f"{where}: {key} is {x.dtype}{x.shape}, expected {np.dtype(dtype)}{shape}")
        require(bool(np.isfinite(x).all()), f"{where}: {key} not finite")
    for key, value in clocks.items():
        require(np.array_equal(rec[key], value), f"{where}: {key} does not follow the clock")
    return rec


# ------------------------------- one arm -------------------------------
def analyse_arm(rec: dict, start: dict, where: str) -> dict:
    """Check gate and probe records of one arm and count both inspection orders."""
    P0, Q0, total = start["P0"], start["Q0"], start["total"]
    center, N = start["center"], int(rec["sample_t"][1])
    check_gates(rec, f"{where} recorded series")
    tv = rec["tv"]
    require(bool((tv >= 0).all() and (tv <= 1 + TOL).all()), f"{where}: tv out of range")
    require(abs(float(tv[0]) - 1.0) <= TOL, f"{where}: tv at time zero is not 1")
    check_nonincreasing(tv, f"{where}: tv")

    full = {"drift": 0.0, "residual": 0.0, "minimum": math.inf, "subset": 0.0}
    for prefix in ("gate", "probe"):
        for k in range(5):
            here = f"{where} {prefix} {k}"
            d = diagnostics_of(*(rec[f"{prefix}_{n}"][k] for n in ("A", "F", "DA", "DF")),
                               total, P0, Q0)
            check_gates(d, here)
            for key in ("drift", "residual", "subset"):
                full[key] = max(full[key], d[key])
            full["minimum"] = min(full["minimum"], d["minimum"])
            if prefix == "gate":
                s = SIDE * (k + 1)
                for key, value in d.items():
                    require(abs(float(rec[key][s]) - value) <= AGREE,
                            f"{here}: recorded {key} differs from the saved state")
                DA, DF = rec["gate_DA"][k], rec["gate_DF"][k]
                again = tv_of(DA[0], DF[0], DA[1], DF[1], P0, Q0)
                require(abs(float(tv[s]) - again) <= TOL,
                        f"{here}: recorded tv differs from the saved state")

    masks = {o: [disk(center, off) for off in MASKS[o]] for o in DIRECTIONS}
    orders, carried_error = {}, 0.0
    for order, (p, q) in COUNTER.items():
        kept = [P0, Q0]
        out = {k: [] for k in ("carry", "background", "single", "single_background",
                               "capacity", "pooled")}
        smallest = math.inf
        for k in range(5):
            # Counters only move and mix between inspections, so their totals are the retained
            # amounts: at this gate and one step after the previous one.
            for prefix in ("probe", "gate"):
                for j, field, scale in ((0, p, P0), (1, q, Q0)):
                    now = float(rec[f"{prefix}_DA"][k, field].sum()
                                + rec[f"{prefix}_DF"][k, field].sum())
                    error = abs(now - kept[j]) / scale
                    carried_error = max(carried_error, error)
                    require(error <= TOL, f"{where} {prefix} {k}: {FIELDS[field]} total does not "
                            f"equal what the previous filter retained ({error:.3g})")
            if k == 0:
                for prefix in ("probe", "gate"):
                    for field, plain in ((p, 0), (q, 1)):
                        for n in ("DA", "DF"):
                            x = rec[f"{prefix}_{n}"][0]
                            require(float(np.abs(x[field] - x[plain]).max()) <= TOL,
                                    f"{where} {prefix} 0: counter filtered before any inspection")
            m = masks[order][k]
            DA = rec["gate_DA"][k]
            kept = [float(DA[p][:, m].sum()), float(DA[q][:, m].sum())]
            C, B = kept[0] / P0, kept[1] / Q0
            smallest = min(smallest, float(rec["gate_A"][k][:, m].sum()))
            out["carry"].append(C)
            out["background"].append(B)
            out["single"].append(float(DA[0][:, m].sum()) / P0)
            out["single_background"].append(float(DA[1][:, m].sum()) / Q0)
            out["capacity"].append(min(1.0, smallest / P0))
            out["pooled"].append((P0 * C + Q0 * B) / (P0 + Q0))
        for key in ("carry", "background", "pooled", "capacity"):
            check_nonincreasing(out[key], f"{where} {order}: {key}")
        for k in range(5):
            C, B = out["carry"][k], out["background"][k]
            require(C <= out["capacity"][k] + TOL, f"{where} {order} {k}: capacity bound broken")
            require(C <= out["single"][k] + TOL and B <= out["single_background"][k] + TOL,
                    f"{where} {order} {k}: single visit bound broken")
            require(abs(C - B) <= float(tv[SIDE]) + TOL,
                    f"{where} {order} {k}: tv bound before the first filter broken")
        orders[order] = out

    body_error = 0.0
    for k in range(6):   # frame 0 is the start, frame 8k is gate k
        f = 8 * k
        if k == 0:
            want = {"body": start["B0"], "mark_body": (start["A"] * disk(center, (0, 0))).sum(0),
                    "mark_food": np.zeros((CELLS, CELLS))}
        else:
            want = {"body": rec["gate_A"][k - 1].sum(0),
                    "mark_body": rec["gate_DA"][k - 1, 0].sum(0),
                    "mark_food": rec["gate_DF"][k - 1, 0]}
        for key, value in want.items():
            error = float(np.abs(rec[key][f] - value).max())
            body_error = max(body_error, error)
            require(error <= 1e-6 * max(1.0, float(np.abs(value).max())),
                    f"{where}: display field {key} disagrees with the saved state at frame {f}")

    series = {"drift": float(rec["drift"].max()), "residual": float(rec["residual"].max()),
              "minimum": float(rec["minimum"].min()), "subset": float(rec["subset"].max())}
    return {
        "orders": orders,
        "tv": [float(tv[SIDE * k]) for k in range(1, 6)],
        "max_tv_increase": float(np.diff(tv).max()),
        "marked_body_fraction": [float(rec["gate_DA"][k, 0].sum()) / P0 for k in range(5)],
        "marked_food_fraction": [float(rec["gate_DF"][k, 0].sum()) / P0 for k in range(5)],
        "max_errors": {"sampled": series, "full_states": full,
                       "counter_total_carried": carried_error, "display": body_error},
        "offsets_at_gates": rec["offsets"][SIDE::SIDE].tolist(),
        "bodies": [rec["gate_A"][k].sum(axis=0) for k in range(5)],
    }


# ------------------------------- shape -------------------------------
def shape_of(direction, matches, home_stay, anchored) -> dict:
    """Original rank rules. matches: corner matches of the driven body at the five gates."""
    way = [SC.away_waypoint(matches[k], home_stay[k], SC.TARGETS[direction][k], k)
           for k in range(3)]
    way += [SC.return_waypoint(matches[k], home_stay[k], k) for k in (3, 4)]
    hits = [bool(w["hit"]) for w in way]
    return {"hits": hits, "tour": bool(anchored and all(hits[i] for i in (0, 1, 2, 4))),
            "unheld_tour": bool(anchored and all(hits[:4])),
            "waypoints": [{k: w[k] for k in ("target", "target_match", "home_match",
                                             "other_max")} for w in way]}


# ------------------------------- one world -------------------------------
def score_world(folder: Path, seed: int, start: dict, interval: int, practice: bool,
                manifest_sha) -> dict:
    errors, arms, sides = [], {}, {}
    want = {f"{a}{e}" for a in ARMS for e in (".npz", ".json")}
    have = {p.name for p in folder.iterdir()}
    require(have == want, f"seed {seed}: files missing {sorted(want - have)}, "
            f"unexpected {sorted(have - want)}")
    for arm in ARMS:
        try:
            side = read_json(folder / f"{arm}.json")
            npz = folder / f"{arm}.npz"
            check_sidecar(side, npz, start, seed, arm, interval, practice, manifest_sha)
            rec = load_arrays(npz, arm, interval, f"seed {seed} {arm}")
            arms[arm] = analyse_arm(rec, start, f"seed {seed} {arm}")
            sides[arm] = side
        except Exception as error:   # every failure of an arm is reported, none is skipped
            errors.append(f"seed {seed} {arm}: {type(error).__name__}: {error}")
    require(not errors, "\n".join(errors))
    require(len({s["cpu"] for s in sides.values()}) == 1, f"seed {seed}: cpu differs across arms")

    B0 = start["B0"]
    stay = [SC.rank_corr(arms["home"]["bodies"][k], B0) for k in range(5)]
    own, other, anchored = SC.anchor(SC.corner_matches(arms["home"]["bodies"][4], B0, SIDE))
    shapes, rows, contrasts = {}, [], []
    for arm in ARMS:
        matches = [SC.corner_matches(b, B0, SIDE) for b in arms[arm].pop("bodies")]
        shapes[arm] = {"corner_matches": matches}
        if arm in DIRECTIONS:
            shapes[arm].update(shape_of(arm, matches, stay, anchored))
    for d, o in (("cw", "ccw"), ("ccw", "cw")):
        mine = arms[d]["orders"][d]
        opposite, stationary = arms[d]["orders"][o]["carry"], arms["home"]["orders"][d]["carry"]
        excess = excess_of(mine["carry"], mine["background"], opposite, stationary)
        rows.append({
            "seed": seed, "direction": d, "anchor": anchored, "hits": shapes[d]["hits"],
            "tour": shapes[d]["tour"], "carry": mine["carry"], "background": mine["background"],
            "opposite": opposite, "stationary": stationary, "single": mine["single"],
            "capacity": mine["capacity"], "pooled": mine["pooled"], "excess": excess,
            "tv": arms[d]["tv"], "large": is_large(excess[3])})
        contrasts.append({
            "seed": seed, "direction": d,
            "against_background": [c - b for c, b in zip(mine["carry"], mine["background"])],
            "against_opposite_order": [c - v for c, v in zip(mine["carry"], opposite)],
            "against_stationary_drive": [c - v for c, v in zip(mine["carry"], stationary)],
            "first_prefix_not_above_0.01": first_not_above(excess, LARGE),
            "first_prefix_not_above_0": first_not_above(excess, 0.0)})
    detail = {
        "seed": seed, "center": start["center"], "P0": start["P0"], "Q0": start["Q0"],
        "anchor": {"home_match": own, "other_max": other, "pass": anchored},
        "home_stay": stay, "shape": shapes, "arms": arms,
        "matched_execution": {
            "start_sha256": start["start_sha256"], "state_sha256": start["state_sha256"],
            "map_sha256": start["map_sha256"], "cpu": sides["home"]["cpu"],
            "npz_sha256": {a: sides[a]["npz_sha256"] for a in ARMS},
            "seconds": {a: sides[a]["seconds"] for a in ARMS},
            "steady_seconds": {a: sides[a]["steady_seconds"] for a in ARMS}}}
    return {"rows": rows, "contrasts": contrasts, "world": detail}


# ------------------------------- panel -------------------------------
def spread(values) -> dict:
    v = [float(x) for x in values]
    return {"min": min(v), "median": float(np.median(v)), "max": max(v)}


def verdict_of(minima: dict) -> dict:
    """minima: seed -> lesser of the two primary advantages. All ten worlds are required."""
    require(sorted(minima) == list(SEEDS), "no panel verdict without all ten worlds")
    above = sum(is_large(v) for v in minima.values())
    at_or_below = len(SEEDS) - above
    call = ("contradicted" if above >= 6 else "supported" if at_or_below >= 6 else "mixed")
    return {"prediction": call, "worlds_above": above, "worlds_at_or_below": at_or_below,
            "world_minima": {str(s): minima[s] for s in SEEDS}, "minima": spread(minima.values())}


def panel_of(rows) -> dict:
    by = {d: [r for r in rows if r["direction"] == d] for d in DIRECTIONS}
    minima = {s: min(r["excess"][3] for r in rows if r["seed"] == s) for s in SEEDS}
    return {**verdict_of(minima),
            "carry_at_four": {**spread(r["carry"][3] for r in rows),
                              "values": [[r["seed"], r["direction"], r["carry"][3]] for r in rows]},
            "large_directions": {d: sum(r["large"] for r in by[d]) for d in DIRECTIONS},
            "tours": {d: sum(r["tour"] for r in by[d]) for d in DIRECTIONS},
            "worlds_with_both_tours": sum(all(r["tour"] for r in rows if r["seed"] == s)
                                          for s in SEEDS),
            "after_hold_world_minima": {str(s): min(r["excess"][4] for r in rows if r["seed"] == s)
                                        for s in SEEDS}}


NOT_CHECKED = [
    "transport, recycling and filtering dynamics between saved states (independent replay)",
    "labels at time zero and the first update (independent replay)",
    "the sensor map and offsets actually applied; only the map digest and recorded offsets",
    "error series and tv at sampled times other than the five gates are taken as recorded",
    "old pattern decisions are not read; old versus new comparison belongs to the report",
]


def score(runs: Path, practice_start: Path = None, interval: int = None) -> dict:
    practice = practice_start is not None
    require(practice == (interval is not None), "--practice-start and --interval go together")
    seeds = (99,) if practice else SEEDS
    N = interval if practice else REAL_INTERVAL
    require(N >= 1, "interval must be at least 1")
    require(runs.is_dir(), "--runs is not a folder")
    have = sorted(p.name for p in runs.iterdir())
    want = sorted(str(s) for s in seeds)
    require(have == want and all((runs / s).is_dir() for s in want),
            f"--runs must hold exactly the seed folders {want}; missing "
            f"{sorted(set(want) - set(have))}, unexpected {sorted(set(have) - set(want))}")
    manifest_sha = None if practice else load_manifest()
    rows, contrasts, worlds, errors = [], [], [], []
    for seed in seeds:
        try:
            folder = practice_start if practice else OLD / "results" / "runs" / str(seed)
            start = load_start(folder, seed)
            got = score_world(runs / str(seed), seed, start, N, practice, manifest_sha)
            rows += got["rows"]
            contrasts += got["contrasts"]
            worlds.append(got["world"])
        except Exception as error:
            errors.append(f"seed {seed}: {type(error).__name__}: {error}")
    require(not errors, "\n".join(errors))
    return {"study": "theseus", "practice": practice, "interval": N,
            "manifest_sha256": manifest_sha, "rows": rows, "contrasts": contrasts,
            "panel": None if practice else panel_of(rows), "worlds": worlds,
            "not_checked_here": NOT_CHECKED}


def text_of(result) -> str:
    return json.dumps(SC.finite_only(result), indent=1, sort_keys=True, allow_nan=False) + "\n"


def write_fresh(out: Path, text: str):
    """Atomic and never over an existing file."""
    out.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=out.parent, prefix=".score-")
    try:
        with os.fdopen(fd, "w") as f:
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
        os.link(tmp, out)
    finally:
        os.unlink(tmp)


def main(argv) -> int:
    ap = argparse.ArgumentParser(allow_abbrev=False)
    ap.add_argument("--runs", type=Path, required=True)
    group = ap.add_mutually_exclusive_group(required=True)
    group.add_argument("--out", type=Path)
    group.add_argument("--check", type=Path)
    ap.add_argument("--practice-start", type=Path)
    ap.add_argument("--interval", type=int)
    a = ap.parse_args(argv)
    try:
        if a.out is not None:
            require(not a.out.exists(), "--out already exists")
            require(not a.out.resolve().is_relative_to(a.runs.resolve()),
                    "--out must be outside --runs")
        text = text_of(score(a.runs, a.practice_start, a.interval))
        if a.check is not None:
            same = a.check.read_bytes() == text.encode()
            print("score matches" if same else "score DIFFERS")
            return 0 if same else 2
        write_fresh(a.out, text)
    except (ValueError, OSError) as error:
        print(f"INVALID, nothing written:\n{error}", file=sys.stderr)
        return 1
    print("wrote", a.out.name)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
