"""Independent scorer of the OSCILLIS body-against-food conflict run. NumPy only; see PROTOCOL.md.

    python -B -u study/conflict/score.py --gate --world 106 --runs DIR --out DIR/106/gate.json
    python -B -u study/conflict/score.py --world {102,106} --runs DIR --out NEW.json [--replay]
    python -B -u study/conflict/score.py --gate --world 102 --form-dir PATH --out NEW.json

Exit 0: a valid result was saved (a scientific stop or a negative result included).
Exit 1: the inputs could not be validated; the result says valid false.
Exit 2: nothing was written (the output exists, cannot be created, or the command is wrong).
Imports no runner. Advances no world, except two single steps per conflict run with --replay.
"""
import argparse
import hashlib
import importlib.util
import io
import json
import math
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def _module(name, rel):
    spec = importlib.util.spec_from_file_location(name, ROOT / rel)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


CHECK = _module("conflict_turn_check", "study/turn/independent/check.py")
digest = CHECK.digest

SCHEMA = "conflict-score-v1"
HOSTS = ("cw", "ccw")
# The index of an arm is also its write bits: 1 = wrote W1, 2 = wrote W2.
ARMS = ("self", "one", "two", "both")
ECHO_ARM = {"self": "self", "one": "upper", "two": "lower", "both": "both"}
BODIES = tuple((h, a) for h in HOSTS for a in ARMS)
REGIONS = ("R1", "R2")
MEASURES = ("shape", "mix")
CONDITIONS = ("fixed", "frozen", "live", "food_one", "food_two", "food_both")
FOOD_BITS = {"food_one": 1, "food_two": 2, "food_both": 3}      # toggled settings, regions targeted
FORM_T = (0, 1) + tuple(range(500, 11501, 500)) + (11999, 12000)
RUN_T = (0, 1) + tuple(range(500, 23501, 500)) + (23999, 24000)
WINDOWS = {"late": (22000, 22500, 23000, 23500, 24000), "early": (4000, 4500, 5000, 5500, 6000)}
FORM_WINDOW = (10000, 10500, 11000, 11500, 12000)
G_INDEX = (0, 1, 49, 50)
MASK_SHA = {102: ("4166d0ff8ddc8a02b0e16af59144242a54981135e7e624dc7f38ca47414a4794",
                  "0287b189ef3935e621d55cdddcd296b039fba4b88aaa92e964bf7091020c8764"),
            106: ("c5cb103cf8e752030e23559d1b791c656ab4c25b0931acbcacb9d7735ff0a8bd",
                  "3519acc63715b1c7ab350c1cc466714aca7b748af5eb2a701ec6a57092445434")}
COMPONENTS = {102: 7, 106: 5}
DISKS, RADIUS = ((67, 57), (99, 99)), 10
SUMS_SHA = "6c3f7880c10addb9a716fa45399036daee8054b8da921c6f7f27a69accee6daa"
START_TOL = 1e-14             # rebuilt exchange vs captured forming start, relative to the cell total
TOL = 1e-12
LOW_TOL, DRIFT_TOL, REPLAY_TOL = -1e-12, 1e-10, 1e-9
MASS_FLOOR, OVERLAP_FLOOR, HALF = 0.5, 0.5, 0.5
REF_FLOOR = {"shape": 0.04, "mix": 0.01}
RESULTS = ("kept", "flipped", "between", "unreadable")
CELLS = ("kept", "flipped", "mixed", "unreadable")


class Invalid(RuntimeError):
    pass


def require(ok, what):
    if not ok:
        raise Invalid(what)


def other(h):
    return HOSTS[1 - HOSTS.index(h)]


def setting(host, arm, i):
    """Setting of region i (0 = R1, 1 = R2) in a formed body."""
    return (host == "ccw") ^ bool(ARMS.index(arm) >> i & 1)


def templates(host, arm, i):
    """(T_keep, T_flip) bodies: arms self and both of the other host."""
    h = other(host)
    a, b = (h, "self"), (h, "both")
    return (a, b) if setting(h, "self", i) == setting(host, arm, i) else (b, a)


# ------------------------------- geometry and inputs -------------------------------
def components(on):
    """8-connected components of a boolean image on the torus."""
    h, w = on.shape
    left = {(int(r), int(c)) for r, c in zip(*np.nonzero(on))}
    while left:
        stack = [left.pop()]
        out = np.zeros(on.shape, bool)
        while stack:
            r, c = stack.pop()
            out[r, c] = True
            for dr in (-1, 0, 1):
                for dc in (-1, 0, 1):
                    p = (r + dr) % h, (c + dc) % w
                    if p in left:
                        left.remove(p)
                        stack.append(p)
        yield out


def region_masks(A_cw, A_ccw, world):
    a, b = A_cw.sum(axis=0), A_ccw.sum(axis=0)
    mean = 0.5 * (a / a.sum() + b / b.sum())
    found = {hashlib.sha256(m.tobytes()).hexdigest(): m for m in components(mean > 0.08 * mean.max())
             if mean[m].sum() > 0.01}
    require(len(found) == COMPONENTS[world] and all(s in found for s in MASK_SHA[world]),
            "region masks differ from the committed hashes")
    return [found[s] for s in MASK_SHA[world]]


def disks():
    y, x = np.indices((128, 128))
    return [((y - r + 64) % 128 - 64) ** 2 + ((x - c + 64) % 128 - 64) ** 2 <= RADIUS ** 2
            for r, c in DISKS]


def load_arc(world, root=ROOT):
    s = CHECK.load_seed(root, world)
    hosts = {h: {k: s["hosts"][h][k] for k in "AGF"} for h in HOSTS}
    masks = region_masks(hosts["cw"]["A"], hosts["ccw"]["A"], world)
    return {"world": world, "hosts": hosts, "M": s["M"], "map_sha": digest(s["M"]),
            "start_sha": s["start_sha"], "masks": masks,
            "mask_sha": [hashlib.sha256(m.tobytes()).hexdigest() for m in masks],
            "write": disks() if world == 102 else masks, "sums_sha": SUMS_SHA}


# ------------------------------- files -------------------------------
def _pairs(pairs):
    out = dict(pairs)
    require(len(out) == len(pairs), "duplicate JSON key")
    return out


def _constant(x):
    raise Invalid(f"non-finite JSON value {x}")


def exact_files(folder, stems, label):
    want = {f"{s}.{e}" for s in stems for e in ("npz", "json")}
    got = {p.name for p in folder.iterdir()} if folder.is_dir() else set()
    require(got == want, f"{label} files: missing {sorted(want - got)}, unexpected {sorted(got - want)}")


def read_pair(folder, stem, shapes, want, label):
    """One NPZ with its sidecar, hashes, shapes and dtypes checked."""
    data = (folder / f"{stem}.npz").read_bytes()
    sha = hashlib.sha256(data).hexdigest()
    side = (folder / f"{stem}.json").read_bytes()
    meta = json.loads(side, object_pairs_hook=_pairs, parse_constant=_constant)
    require(isinstance(meta, dict), f"{label}: sidecar is not an object")
    for k, v in dict(want, npz_sha256=sha).items():
        require(type(meta.get(k)) is type(v) and meta[k] == v, f"{label}: sidecar {k}")
    require(type(meta.get("valid")) is bool, f"{label}: sidecar valid")
    d = {}
    with np.load(io.BytesIO(data), allow_pickle=False) as z:
        require(sorted(z.files) == sorted(shapes), f"{label}: npz keys")
        for k, shape in shapes.items():
            a = z[k]
            kind = "<i8" if k in ("t", "G_index") else "<f8"
            require(a.shape == shape and a.dtype == np.dtype(kind), f"{label}: shape or dtype of {k}")
            d[k] = a
    return d, meta, sha, hashlib.sha256(side).hexdigest()


def run_validity(d, meta):
    """The study's per-run validity, recomputed. Returns (valid, facts)."""
    A, G, F, low = d["A"], d["G"], d["F"], d["low"]
    finite = all(bool(np.isfinite(x).all()) for x in (A, G, F, low))
    least = drift = None
    if finite:
        least = float(min(low.min(), A.min(), F.min()))
        mass = A.sum(axis=(1, 2, 3)) + F.sum(axis=(1, 2))
        if mass[0] > 0:
            drift = float(np.abs(mass - mass[0]).max() / mass[0])
    valid = bool(meta["valid"] and finite and least >= LOW_TOL and drift is not None
                 and drift <= DRIFT_TOL)
    return valid, {"valid": valid, "sidecar_valid": meta["valid"], "finite": finite,
                   "min_density": least, "max_rel_drift": drift}


def extract(d, valid, masks):
    """What the checks need of one run: per-sample region A, F and region mass fraction."""
    A, F = d["A"], d["F"]
    whole = A.sum(axis=(1, 2, 3))
    regions = []
    for m in masks:
        a = A[:, :, m]                                   # samples, channels, cells
        with np.errstate(all="ignore"):
            frac = a.sum(axis=(1, 2)) / whole
        regions.append({"A": a.copy(), "F": F[:, m].copy(), "frac": frac})
    return {"valid": valid, "regions": regions}


def same(a, b):
    return a.shape == b.shape and a.tobytes() == b.tobytes()


def check_form_start(d, host, arm, arc, label):
    """World 106 forming start: the exchange inside the write region and nothing else."""
    own, donor = arc["hosts"][host], arc["hosts"][other(host)]
    A0 = d["A"][0]
    require(same(d["G"][0], own["G"]) and same(d["F"][0], own["F"]), f"{label}: starting G or F")
    bits = ARMS.index(arm)
    where = np.zeros(arc["masks"][0].shape, bool)
    for i in range(2):
        if bits >> i & 1:
            where |= arc["write"][i]
    use = where & CHECK.exchange_sites(own["A"], donor["A"])
    require(same(A0[:, ~use], own["A"][:, ~use]), f"{label}: starting A changed where it must not")
    want = np.where(use, CHECK.shared_exchange(own["A"], donor["A"]), own["A"])
    rho, got = own["A"].sum(axis=0), A0.sum(axis=0)
    require(bool((np.abs(A0 - want) <= START_TOL * rho).all()), f"{label}: starting A is not the edit")
    require(same(got.astype(np.float32), rho.astype(np.float32))
            and bool((np.abs(got - rho) <= TOL * np.maximum(1.0, rho)).all()),
            f"{label}: starting density changed")
    require(bool(np.isfinite(A0).all() and A0.min() >= 0), f"{label}: bad starting A")
    require(bits == 0 or not same(A0, own["A"]), f"{label}: the write is empty")


def read_formed(folder, arc):
    """The eight formed bodies, validated. Keeps the end state and the forming-window data."""
    world = arc["world"]
    shape = arc["masks"][0].shape
    names = {(h, a): f"{h}_{ECHO_ARM[a] if world == 102 else a}" for h, a in BODIES}
    sums = None
    if world == 102:
        # Extra files (the echo run's other arms) are allowed beside the sixteen that are used.
        path = folder.resolve().parents[1] / "SHA256SUMS"
        data = path.read_bytes()
        require(hashlib.sha256(data).hexdigest() == arc["sums_sha"], "SHA256SUMS differs")
        sums = {n: s for s, _, n in (l.partition("  ") for l in data.decode().splitlines())}
    else:
        exact_files(folder, names.values(), "form")
    shapes = {"t": (len(FORM_T),), "A": (len(FORM_T), 3) + shape, "G": (len(FORM_T), 9) + shape,
              "F": (len(FORM_T),) + shape, "low": (len(FORM_T) - 1,)}
    window = [FORM_T.index(t) for t in FORM_WINDOW]
    out, source = {}, None
    for h, a in BODIES:
        stem, label = names[h, a], f"form {h}_{a}"
        want = {"schema": "echo-v1" if world == 102 else "conflict-form-v1", "seed": world,
                "stage": 1 if world == 102 else "form", "host": h,
                "arm": ECHO_ARM[a] if world == 102 else a, "steps": 12000, "map_sha256": arc["map_sha"]}
        if world == 106:
            want.update(lane=ARMS.index(a), input_start_sha256=arc["start_sha"])
        d, meta, sha, side_sha = read_pair(folder, stem, shapes, want, label)
        if sums is not None:
            for ext, got in (("npz", sha), ("json", side_sha)):
                require(sums.get(f"./runs/s1/{stem}.{ext}") == got, f"{label}: SHA256SUMS of {ext}")
        require(d["t"].tolist() == list(FORM_T), f"{label}: sample times")
        for key, i in (("start_sha256", 0), ("end_sha256", -1)):
            require(meta.get(key) == digest(d["A"][i], d["G"][i], d["F"][i]), f"{label}: sidecar {key}")
        if world == 106:
            require(isinstance(meta.get("source_sha256"), dict) and meta["source_sha256"],
                    f"{label}: sidecar source_sha256")
            source = source or meta["source_sha256"]
            require(meta["source_sha256"] == source, f"{label}: source differs between forming runs")
            check_form_start(d, h, a, arc, label)
        valid, facts = run_validity(d, meta)
        data = extract(d, valid, arc["masks"])
        frac0 = [r["frac"][0] for r in data["regions"]]
        regions = [{"A": r["A"][window].copy(), "F": r["F"][window].copy(), "frac": r["frac"][window].copy(),
                    "frac0": f0} for r, f0 in zip(data["regions"], frac0)]
        out[h, a] = {"valid": valid, "regions": regions, "sha": sha,
                     "end": tuple(d[k][-1].copy() for k in "AGF"), "facts": dict(facts, npz_sha256=sha)}
        del d, data
    return out, source


# ------------------------------- the check -------------------------------
def density(a):
    """p: displayed density of one region normalized to sum 1, or None when it has no mass."""
    rho = a.sum(axis=0)
    total = rho.sum()
    return rho / total if np.isfinite(total) and total > 0 else None


def shape_distance(p, q):
    return float(0.5 * np.abs(p - q).sum())


def mix_distance(a, b, w, overlap):
    on = w > 0
    x, y = a[:, on], b[:, on]
    return float((w[on] * 0.5 * np.abs(x / x.sum(axis=0) - y / y.sum(axis=0)).sum(axis=0)).sum() / overlap)


def finite_or_none(x):
    return x if x is not None and math.isfinite(x) else None


def judge(d_keep, d_flip, d_ref):
    if d_keep < d_flip and d_keep <= HALF * d_ref:
        return "kept"
    if d_flip < d_keep and d_flip <= HALF * d_ref:
        return "flipped"
    return "between"


def one_check(x, keep, flip):
    """x, keep, flip: (A region (3, n), mass fraction, mass fraction at t=0, run valid).
    Returns {measure: row}. Distances are reported even when the check is unreadable."""
    three = (x, keep, flip)
    why = []
    if not all(v[3] for v in three):
        why.append("invalid_run")
    elif any(not (v[1] >= MASS_FLOOR * v[2] and v[1] > 0) for v in three):
        why.append("region_mass_lost")
    p = [density(v[0]) for v in three]
    dist = {m: (None, None, None) for m in MEASURES}
    overlap = None
    if all(q is not None for q in p):
        dist["shape"] = (shape_distance(p[0], p[1]), shape_distance(p[0], p[2]), shape_distance(p[1], p[2]))
        w = np.maximum(np.minimum(np.minimum(p[0], p[1]), p[2]), 0.0)
        overlap = float(w.sum())
        if overlap > 0:
            a, b, c = (v[0] for v in three)
            dist["mix"] = (mix_distance(a, b, w, overlap), mix_distance(a, c, w, overlap),
                           mix_distance(b, c, w, overlap))
    elif "region_mass_lost" not in why and "invalid_run" not in why:
        why.append("region_mass_lost")
    rows = {}
    for m in MEASURES:
        k, f, r = (finite_or_none(v) for v in dist[m])
        reasons = list(why)
        if m == "mix" and overlap is not None and not overlap >= OVERLAP_FLOOR:
            reasons.append("low_overlap")
        if r is not None and r < REF_FLOOR[m]:
            reasons.append("weak_reference")
        if None in (k, f, r) and not reasons:
            reasons.append("undefined_distance")
        row = {"d_keep": k, "d_flip": f, "d_ref": r,
               "result": "unreadable" if reasons else judge(k, f, r), "why": reasons}
        if m == "mix":
            row["overlap"] = finite_or_none(overlap)
        rows[m] = row
    return rows


def food_check(x, keep, flip):
    p = [density(v[None]) for v in (x, keep, flip)]
    if any(q is None for q in p):
        return {"keep_ratio": None, "flip_ratio": None, "d_ref": None, "nearer": None}
    k, f, r = (shape_distance(p[0], p[1]), shape_distance(p[0], p[2]), shape_distance(p[1], p[2]))
    return {"keep_ratio": finite_or_none(k / r) if r > 0 else None,
            "flip_ratio": finite_or_none(f / r) if r > 0 else None, "d_ref": finite_or_none(r),
            "nearer": "keep" if k < f else "flip" if f < k else "tie"}


def compare(subject, reference, times):
    """All checks and food rows of one condition (or of the forming window) against its reference.
    Returns ({body: {region: {measure: [row per time]}}}, {body: {region: [row per time]}})."""
    checks, food = {}, {}
    for h, a in BODIES:
        body = f"{h}_{a}"
        checks[body], food[body] = {}, {}
        for i, region in enumerate(REGIONS):
            keep, flip = (reference[k] for k in templates(h, a, i))
            runs = (subject[h, a], keep, flip)
            rows, trace = {m: [] for m in MEASURES}, []
            for j, t in enumerate(times):
                three = []
                for run in runs:
                    r = run["regions"][i]
                    three.append((r["A"][j], float(r["frac"][j]), float(r["frac0"]), run["valid"]))
                if t >= 500:
                    for m, row in one_check(*three).items():
                        rows[m].append(dict(row, t=t))
                trace.append(dict(food_check(*(run["regions"][i]["F"][j] for run in runs)), t=t))
            checks[body][region], food[body][region] = rows, trace
    return checks, food


def cell_table(checks, window):
    table = {}
    for body, regions in checks.items():
        table[body] = {}
        for region, measures in regions.items():
            counts, results = {}, []
            for m, rows in measures.items():
                got = [r["result"] for r in rows if r["t"] in window]
                require(len(got) == len(window), "a window sample is missing")
                counts[m] = {k: got.count(k) for k in RESULTS}
                results += got
            if "unreadable" in results:
                cell = "unreadable"
            elif all(r == "kept" for r in results):
                cell = "kept"
            elif all(r == "flipped" for r in results):
                cell = "flipped"
            else:
                cell = "mixed"
            table[body][region] = {"cell": cell, "counts": counts}
    return table


def tally(cells):
    return {k: cells.count(k) for k in CELLS}


def pick(table, regions):
    return [table[f"{h}_{a}"][r]["cell"] for h, a in BODIES for r in regions]


def summarize(tables):
    out = {}
    for c in CONDITIONS:
        if c in FOOD_BITS:
            bits = FOOD_BITS[c]
            target = [r for i, r in enumerate(REGIONS) if bits >> i & 1]
            rest = [r for r in REGIONS if r not in target]
            out[c] = {"targets": tally(pick(tables[c], target)), "bystanders": tally(pick(tables[c], rest))}
        else:
            counts = tally(pick(tables[c], REGIONS))
            out[c] = dict(counts, persists=counts["kept"] == 16)
    return out


def world_verdict(forming_kept, tables):
    """(verdict, rewritten region or None), first match in the contract's order."""
    if forming_kept != 16:
        return "formed_settings_unreadable", None
    if pick(tables["live"], REGIONS).count("kept") != 16:
        return "live_reference_not_stable", None
    target = {"R1": pick(tables["food_one"], ("R1",)) + pick(tables["food_both"], ("R1",)),
              "R2": pick(tables["food_two"], ("R2",)) + pick(tables["food_both"], ("R2",))}
    bystanders = pick(tables["food_one"], ("R2",)) + pick(tables["food_two"], ("R1",))
    if any(c != "kept" for c in bystanders):
        return "mixed", None
    every = lambda r, k: all(c == k for c in target[r])
    if every("R1", "kept") and every("R2", "kept"):
        return "body_wins", None
    if every("R1", "flipped") and every("R2", "flipped"):
        return "environment_rewrites", None
    for a, b in (("R1", "R2"), ("R2", "R1")):
        if every(a, "flipped") and every(b, "kept"):
            return "one_region_rewritten", a
    return "mixed", None


def forming_result(formed):
    checks, food = compare(formed, formed, FORM_WINDOW)
    table = cell_table(checks, FORM_WINDOW)
    cells = pick(table, REGIONS)
    ratio = {}
    for m in MEASURES:
        got = [r["d_keep"] / r["d_ref"] for b in checks.values() for g in b.values() for r in g[m]
               if r["d_keep"] is not None and r["d_ref"]]
        ratio[m] = max(got) if got else None
    return {"table": table, "counts": tally(cells), "kept_cells": cells.count("kept"),
            "max_keep_ratio": ratio, "checks": checks, "food_trace": food,
            "invalid_runs": [f"{h}_{a}" for h, a in BODIES if not formed[h, a]["valid"]],
            "captures": {f"{h}_{a}": formed[h, a]["facts"] for h, a in BODIES}}


# ------------------------------- conflict runs -------------------------------
def replayer():
    """One update of the earlier pure NumPy replay. cue is ("map", M) or ("food", field)."""
    eng = _module("conflict_replay", "study/loop_body_map/independent/replay.py").Engine()
    saved = {}

    def step(before, after, cue):
        kind, field = cue
        if kind == "map":
            if "map" not in saved:
                saved["map"] = eng.cue(field)
            features = saved["map"]
        else:
            features = eng.cue(field)
        A, G, F = eng.step(*before, features)[:3]
        on = after[0].sum(axis=0) > 1e-12
        return {"A": float(np.abs(A - after[0]).max()), "F": float(np.abs(F - after[2]).max()),
                "G": float(np.abs(G - after[1])[:, on].max()) if on.any() else 0.0}

    return step


def check_food_edit(F0, own, donor, meta, label):
    require(bool(np.isfinite(donor).all() and donor.min() >= 0 and donor.sum() > 0),
            f"{label}: donor food")
    want = donor * (own.sum() / donor.sum())
    require(bool(np.isfinite(F0).all() and F0.min() >= 0), f"{label}: edited food is not finite and >= 0")
    require(bool((np.abs(F0 - want) <= TOL * want).all()), f"{label}: food is not the required edit")
    require(abs(F0.sum() - own.sum()) <= TOL * own.sum(), f"{label}: food total changed")
    require(not np.array_equal(F0, own), f"{label}: the food edit is empty")
    moved = float(0.5 * np.abs(F0 / F0.sum() - own / own.sum()).sum())
    got, residual = meta.get("food_moved_fraction"), meta.get("food_total_residual")
    require(type(got) in (int, float) and abs(got - moved) <= 1e-9, f"{label}: sidecar food_moved_fraction")
    require(type(residual) in (int, float) and abs(residual) <= TOL * max(1.0, own.sum()),
            f"{label}: sidecar food_total_residual")
    return moved


def read_run(folder, h, a, condition, formed, arc, step, source):
    stem = f"{h}_{a}_{condition}"
    label = f"conflict {stem}"
    shape = arc["masks"][0].shape
    n = len(RUN_T)
    shapes = {"t": (n,), "A": (n, 3) + shape, "G": (len(G_INDEX), 9) + shape, "F": (n,) + shape,
              "G_index": (len(G_INDEX),), "low": (n - 1,)}
    parent = formed[h, a]
    want = {"schema": "conflict-v1", "seed": arc["world"], "stage": "conflict", "host": h, "arm": a,
            "condition": condition, "lane": CONDITIONS.index(condition), "steps": 24000,
            "map_sha256": arc["map_sha"], "parent_npz_sha256": parent["sha"]}
    bits = FOOD_BITS.get(condition)
    if bits:
        donor = ARMS[ARMS.index(a) ^ bits]
        want.update(donor_arm=donor, donor_npz_sha256=formed[h, donor]["sha"])
    d, meta, sha, _ = read_pair(folder, stem, shapes, want, label)
    require(d["t"].tolist() == list(RUN_T), f"{label}: sample times")
    require(d["G_index"].tolist() == list(G_INDEX), f"{label}: G_index")
    sec = meta.get("seconds")
    require(type(sec) in (int, float) and math.isfinite(sec) and sec > 0, f"{label}: sidecar seconds")
    require(isinstance(meta.get("source_sha256"), dict) and meta["source_sha256"],
            f"{label}: sidecar source_sha256")
    require(not source or meta["source_sha256"] == source[0], f"{label}: source differs between runs")
    source[:1] = [meta["source_sha256"]]
    A, G, F = d["A"], d["G"], d["F"]
    for key, i in (("start_sha256", 0), ("end_sha256", -1)):
        require(meta.get(key) == digest(A[i], G[i], F[i]), f"{label}: sidecar {key}")
    A1, G1, F1 = parent["end"]
    require(same(A[0], A1) and same(G[0], G1), f"{label}: starting A or G is not the formed end")
    moved = None
    if bits:
        moved = check_food_edit(F[0], F1, formed[h, donor]["end"][2], meta, label)
    else:
        require(same(F[0], F1), f"{label}: starting F is not the formed end")
    valid, facts = run_validity(d, meta)
    facts["npz_sha256"] = sha
    if moved is not None:
        facts.update(donor_arm=donor, food_moved_fraction=moved)
    if step is not None and valid:
        facts["replay"] = {}
        for name, i, g in (("first", 0, 0), ("last", n - 2, 2)):
            cue = (("map", arc["M"]) if condition == "fixed" else
                   ("food", F[0] if condition == "frozen" else F[i]))
            err = step((A[i], G[g], F[i]), (A[i + 1], G[g + 1], F[i + 1]), cue)
            require(max(err.values()) <= REPLAY_TOL, f"{label}: {name} step does not replay: {err}")
            facts["replay"][name] = err
    run = extract(d, valid, arc["masks"])
    for r in run["regions"]:
        r["frac0"] = r["frac"][0]
    return run, facts


def score_world(arc, runs, form_dir, step=None):
    world = arc["world"]
    formed, form_source = read_formed(form_dir, arc)
    forming = forming_result(formed)
    folder = runs / str(world) / "conflict"
    exact_files(folder, [f"{h}_{a}_{c}" for c in CONDITIONS for h, a in BODIES], "conflict")
    source, data, captures = [], {}, {}
    for c in CONDITIONS:
        for h, a in BODIES:
            data[c, h, a], captures[f"{h}_{a}_{c}"] = read_run(folder, h, a, c, formed, arc, step, source)
    checks, food = {}, {}
    for c in CONDITIONS:
        ref = "live" if c in FOOD_BITS else c
        checks[c], food[c] = compare({b: data[(c,) + b] for b in BODIES},
                                     {b: data[(ref,) + b] for b in BODIES}, RUN_T)
    tables = {w: {c: cell_table(checks[c], times) for c in CONDITIONS} for w, times in WINDOWS.items()}
    verdict, region = world_verdict(forming["kept_cells"], tables["late"])
    return {"schema": SCHEMA, "mode": "score", "world": world, "valid": True, "verdict": verdict,
            "rewritten_region": region, "reason": verdict, "map_sha256": arc["map_sha"],
            "mask_sha256": arc["mask_sha"], "forming": forming,
            "summary": {w: summarize(t) for w, t in tables.items()}, "tables": tables,
            "windows": {w: list(t) for w, t in WINDOWS.items()}, "time_course": checks,
            "food_trace": food, "captures": captures,
            "invalid_runs": sorted(k for k, v in captures.items() if not v["valid"]),
            "source_sha256": {"form": form_source, "conflict": source[0]},
            "replayed": step is not None}


def score_gate(arc, form_dir):
    formed, source = read_formed(form_dir, arc)
    forming = forming_result(formed)
    if forming["invalid_runs"]:
        reason = "forming_run_invalid: " + ",".join(forming["invalid_runs"])
    elif forming["kept_cells"] != 16:
        reason = f"formed_settings_unreadable: {forming['kept_cells']} of 16 cells kept"
    else:
        reason = "gate_passed"
    return {"schema": SCHEMA, "mode": "gate", "world": arc["world"], "valid": True,
            "proceed": reason == "gate_passed", "reason": reason, "map_sha256": arc["map_sha"],
            "mask_sha256": arc["mask_sha"], "forming": forming, "source_sha256": {"form": source}}


def main(argv):
    ap = argparse.ArgumentParser(allow_abbrev=False)
    ap.add_argument("--gate", action="store_true")
    ap.add_argument("--world", type=int, choices=(102, 106), required=True)
    ap.add_argument("--runs", type=Path)
    ap.add_argument("--form-dir", type=Path)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--replay", action="store_true")
    a = ap.parse_args(argv)
    form = a.form_dir
    if form is None and a.world == 102:
        form = ROOT / "inputs/echo-000685/runs/s1"
    elif form is None and a.runs is not None:
        form = a.runs / "106/form"
    if (a.runs is None and not a.gate) or form is None or (a.gate and a.replay):
        print("ERROR: a score needs --runs; --gate needs --runs or --form-dir and takes no --replay",
              file=sys.stderr)
        return 2
    if a.out.exists() or a.out.is_symlink() or not a.out.parent.is_dir():
        print("ERROR: --out must be a new file in an existing folder", file=sys.stderr)
        return 2
    code = 0
    try:
        arc = load_arc(a.world)
        if a.gate:
            result = score_gate(arc, form)
        else:
            result = score_world(arc, a.runs, form, replayer() if a.replay else None)
    except Exception as e:  # any unreadable submission is a refusal, never a pass
        if isinstance(e, OSError):
            why = f"{type(e).__name__}: {Path(e.filename).name if e.filename else ''}"
        else:
            why = f"{type(e).__name__}: {e}"
        for path in (a.runs, form, ROOT):
            if path is not None:
                why = why.replace(str(path.resolve()), "<path>")
        result = {"schema": SCHEMA, "mode": "gate" if a.gate else "score", "world": a.world,
                  "valid": False, "proceed": False, "verdict": None, "reason": "invalid: " + why}
        code = 1
    text = json.dumps(result, sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n"
    try:
        with open(a.out, "x") as f:
            f.write(text)
    except OSError as e:
        print(f"ERROR: --out could not be written: {type(e).__name__}", file=sys.stderr)
        return 2
    print(f"world={a.world} mode={result['mode']} valid={result['valid']} reason={result['reason']}",
          flush=True)
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
