"""One-step food cue accuracy: sense one food map, eat from another (OSCILLIS, 30 saved states).

Every registered cell takes a saved state (A, G), a cue that drives sensing, movement and one
arrival, and an edible map that is only used for the meal. Nothing is evolved: one arrival, one
meal, no diffusion, no second step. Design, gates and rules: PROTOCOL.md.

    python -B study/cue_accuracy/run_cue.py --inventory               # input identities only
    python -B study/cue_accuracy/run_cue.py --freeze                  # frozen/predictions.json
    python -B study/cue_accuracy/run_cue.py --measure SHA --stream F  # results/raw.json

--freeze computes displacements and forecasts only; arrival, meal, step, rollout and diffusion
raise. --measure needs HEAD == SHA with a clean tree, unchanged forecasts and no earlier output.
F is a new file outside the repository that receives every measured row as it is produced.
"""
from __future__ import annotations

import contextlib
import dataclasses
import hashlib
import importlib.util
import json
import os
import subprocess
import sys
import time
from pathlib import Path
from types import SimpleNamespace

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


SC = _load("cue_accuracy_score", HERE / "score.py")
RR = _load("reached_flow_runner", ROOT / "study/reached_flow/run_reached.py")
TF, TR = RR.TF, RR.TR

BASE = "d0d1a801bfa5ccb84c63fa1d1a3b6e28a55d7a78"
FROZEN_REL = "study/cue_accuracy/frozen/predictions.json"
OUT = HERE / "results" / "raw.json"
REACHED_RAW = "study/reached_flow/results/raw.json"
REACHED_RAW_SHA256 = "6cbec5f9eda49eed33516c2c51099d57356166c8e855d68c274dcef2a752250e"
IDENTITIES = "study/reached_flow/verification/archive-identities.json"
BASE_PATHS = ("engine", "scripts", "outputs/species", "study/reached_flow", "study/threshold_flow",
              "study/triple_response", "study/marked_l", "density/results/modal-61-65")
SOURCES = ("study/cue_accuracy/PROTOCOL.md", "study/cue_accuracy/run_cue.py",
           "study/cue_accuracy/score.py", "study/cue_accuracy/test_run_cue.py",
           "study/cue_accuracy/test_score.py", "study/reached_flow/run_reached.py",
           "study/threshold_flow/run_fixture.py", IDENTITIES, REACHED_RAW) + TF.ENGINE_FILES
OFFSETS = {"H": (0, 0), "N": (-32, 0), "E": (0, 32), "S": (32, 0), "W": (0, -32)}
MOTIONS = ([("own", c) for c in ("H",) + SC.DIRS + ("mean",)]
           + [("foreign", c) for c in SC.DIRS + ("mean",)] + [("none", "blind")])
TOL = 1e-12
CHECK_SHIFT = (2, 3)
log = TF.log


class GateError(RuntimeError):
    """A precondition failed; nothing was measured after it."""


class OutcomeBlocked(RuntimeError):
    """An arrival, meal, step, rollout or diffusion was called during the forecast phase."""


# ------------------------------- maps -------------------------------
def shift(F, name):
    return np.roll(F, OFFSETS[name], (0, 1))


def normalize(F_other, F_recipient):
    return F_other * (np.sum(F_recipient) / np.sum(F_other))


def source_maps(F_own, F_other) -> dict:
    return {"home": F_own, "own": F_own, "foreign": normalize(F_other, F_own)}


def digest(a) -> str:
    return hashlib.sha256(np.ascontiguousarray(a, dtype="<f8").tobytes()).hexdigest()


def motion_key(source, cue):
    return ("none", "blind") if cue == "blind" else ("own" if source == "home" else source, cue)


# ------------------------------- inputs -------------------------------
def inventory(with_arrays=True, read=Path.read_bytes):
    """The 30 published states in seed order, X then Y. Any mismatch raises GateError."""
    ident = {(r["seed"], r["side"]): r for r in json.loads(read(ROOT / IDENTITIES))}
    rows, arrays = [], []
    for grp in RR.ARCHIVE:
        base = ROOT if grp["kind"] == "density" else ROOT / "study/reached_flow/inputs"
        sums = RR.parse_sums(read(base / grp["root"] / "SHA256SUMS").decode())
        for seed in grp["seeds"]:
            mrel = f"records/{seed}/meta.json"
            mraw = read(base / grp["root"] / mrel)
            for side in SC.SIDES:
                rel = f"records/{seed}/{grp[side]}.npz"
                path = base / grp["root"] / rel
                raw = read(path)
                want = ident[(seed, side)]
                fsha = hashlib.sha256(raw).hexdigest()
                exp, ok = RR.meta_check(json.loads(mraw), grp, seed, side)
                ok["file_hash"] = fsha == sums.get(rel) == want["file_sha256"]
                ok["meta_hash"] = hashlib.sha256(mraw).hexdigest() == sums.get(mrel)
                ok["bytes"] = len(raw) == want["bytes"]
                if not all(ok.values()):
                    raise GateError(f"archive mismatch at {seed}{side}: {ok}")
                A, G, F = RR.load_npz_bytes(raw)
                ssha = RR.state_digest(A, G, F)
                if not ssha == exp == want["state_sha256"]:
                    raise GateError(f"state digest mismatch at {seed}{side}")
                if not (float(F.sum()) > 0 and float(A.sum()) > 0 and F.min() >= 0 and A.min() >= 0):
                    raise GateError(f"negative or empty field at {seed}{side}")
                rows.append({"seed": seed, "side": side, "group": grp["kind"], "arm": grp[side],
                             "path": str(path.relative_to(ROOT)), "file_sha256": fsha,
                             "state_sha256": ssha, "food_total": float(np.sum(F))})
                if with_arrays:
                    arrays.append((A, G, F))
    if len(rows) != 30 or len({r["state_sha256"] for r in rows}) != 30:
        raise GateError("expected 30 distinct states")
    return rows, arrays


# ------------------------------- operator -------------------------------
def build_operator():
    """Split engine step: features(cue) -> drive (sensor, controller, flow) | arrive | meal.
    Same construction and settings as study/threshold_flow (TF.setup_engine)."""
    import jax
    import jax.numpy as jnp
    from scripts import food_selection as fs

    runs, build = [], fs.build_run
    fs.build_run = lambda *a, **k: runs.append(build(*a, **k)) or runs[-1]
    try:
        env = TF.setup_engine()             # keep the brain and kernels this very call builds
    finally:
        fs.build_run = build
    nf, nu, cfg, off_cfg, food = (env[k] for k in ("nf", "nu", "cfg", "off_cfg", "food"))
    run, = runs
    p, bank, light = run.p, run.w.bank, jnp.zeros((cfg.size, cfg.size))
    op = SimpleNamespace(env=env, nf=nf, nu=nu, cfg=cfg, off_cfg=off_cfg, food=food, blocked=False)

    def drive_with(cfg_):
        def f(A, G, Ff, p_, bank_, light_):
            U = nf.perceive(A, *bank_)
            E, gain, theta = nf.sensorimotor(U, A, G, light_, p_, cfg_, Ff)
            return nf.flow_field(E, gain, theta, A, cfg_, G)
        return jax.jit(f)

    features_ = jax.jit(lambda F, p_, bank_: nf.food_features(F, p_, bank_, cfg))
    drive_, blind_ = drive_with(cfg), drive_with(off_cfg)
    arrive_ = jax.jit(lambda A, G, dy, dx: nf.reintegrate(A, G, dy, dx, cfg))
    meal_ = jax.jit(lambda A, F: nu.react_stats(A, F, food))
    host = lambda t: tuple(np.asarray(x) for x in t)

    def outcome(fn):
        def call(*a):
            if op.blocked:
                raise OutcomeBlocked("arrival or meal requested during the forecast phase")
            return host(fn(*map(jnp.asarray, a)))
        return call

    op.features = lambda F: np.asarray(features_(jnp.asarray(F), p, bank))
    op.drive = lambda A, G, Ff: host(drive_(jnp.asarray(A), jnp.asarray(G), jnp.asarray(Ff), p,
                                            bank, light))
    op.blind = lambda A, G: host(blind_(jnp.asarray(A), jnp.asarray(G), None, p, bank, light))
    op.arrive, op.meal = outcome(arrive_), outcome(meal_)
    return op


@contextlib.contextmanager
def forecast_only(op):
    """Every engine path to an arrival or a meal raises inside this block."""
    saved = []

    def boom(*a, **k):
        raise OutcomeBlocked("engine outcome function called during the forecast phase")
    for mod, names in ((op.nf, TF.BLOCKED["nf"]), (op.nu, TF.BLOCKED["nu"])):
        for n in names:
            saved.append((mod, n, getattr(mod, n)))
            setattr(mod, n, boom)
    op.blocked = True
    try:
        yield
    finally:
        op.blocked = False
        for mod, n, fn in saved:
            setattr(mod, n, fn)


def uniform(features):
    """Location-free cue: each sensor feature replaced by its own spatial mean."""
    return np.broadcast_to(features.mean(axis=(1, 2))[:, None, None], features.shape)


def cue_features(op, maps) -> dict:
    """Sensor features of every cue map, each evaluated once. (source, "H") is unshifted."""
    return {(s, c): op.features(shift(maps[s], c)) for s in ("own", "foreign") for c in OFFSETS}


def state_flows(op, A, G, maps, feats=None) -> dict:
    """The 12 distinct displacement fields behind the 55 cells of one recipient."""
    feats = feats or cue_features(op, maps)
    out = {}
    for key in MOTIONS:
        src, cue = key
        d = (op.blind(A, G) if cue == "blind" else
             op.drive(A, G, uniform(feats[(src, "H")]) if cue == "mean" else feats[key]))
        if not all(np.isfinite(x).all() for x in d) or np.max(np.hypot(*d)) >= op.cfg.max_step:
            raise GateError(f"non-finite or out-of-window displacement for {key}")
        out[key] = d
    return out


# ------------------------------- forecast -------------------------------
def bilinear_plan(d):
    """Corner sites and weights of TF.bilinear_sample for one displacement field."""
    n, m = d[0].shape[-2:]
    yy, xx = np.meshgrid(np.arange(n), np.arange(m), indexing="ij")
    y, x = yy[None] + d[0], xx[None] + d[1]
    y0, x0 = np.floor(y), np.floor(x)
    fy, fx = y - y0, x - x0
    i0, j0 = y0.astype(np.int64) % n, x0.astype(np.int64) % m
    i1, j1 = (i0 + 1) % n, (j0 + 1) % m
    return ((i0 * m + j0, (1 - fy) * (1 - fx)), (i0 * m + j1, (1 - fy) * fx),
            (i1 * m + j0, fy * (1 - fx)), (i1 * m + j1, fy * fx))


def pull(w, A, plan) -> float:
    """TF.pull_back with a reused plan: same terms in the same order, so the same bits."""
    (a, wa), (b, wb), (c, wc), (e, we) = plan
    w = w.ravel()
    return float(np.sum(A * (wa * w[a] + wb * w[b] + wc * w[c] + we * w[e])))


def forecast_state(op, A, maps, flows) -> list[dict]:
    """TF.forecast for every cell: weights from the edible map, displacements from the cue. The
    bilinear plans and the blind pull are reused across cells (the tests require bit equality
    with TF.forecast in every cell)."""
    k, theta = op.food.uptake, op.food.threshold
    plans = {key: bilinear_plan(d) for key, d in flows.items()}
    a = np.asarray(A, np.float64).sum(0)
    edible = {(s, f): shift(maps[s], f) for s, f, _ in SC.cells()}
    sha = {key: digest(m) for key, m in edible.items()}
    weight = {key: m * TF.dh(a, k, theta) for key, m in edible.items()}
    pull_off = {key: pull(w, A, plans[("none", "blind")]) for key, w in weight.items()}
    out = []
    for src, food, cue in SC.cells():
        F = edible[(src, food)]
        on = (pull_off[(src, food)] if cue == "blind" else
              pull(weight[(src, food)], A, plans[motion_key(src, cue)]))
        pred = (on - pull_off[(src, food)]) / float(F.sum())
        corr = (None if cue in ("mean", "blind") else
                float(np.corrcoef(shift(maps[src], cue).ravel(), F.ravel())[0, 1]))
        out.append({"source": src, "food": food, "cue": cue, "food_sha256": sha[(src, food)],
                    "pred": pred, "cue_food_correlation": corr})
    return out


def forecast_all(op, inv, arrays, keep=None):
    """Rows, motion identities and pre-transport checks. No arrival, no meal. keep, if given,
    collects the displacement fields so the measurement uses the very fields just checked."""
    rows, motions, checks = [], [], []
    with forecast_only(op):
        for i, (r, (A, G, F)) in enumerate(zip(inv, arrays)):
            maps = source_maps(F, arrays[i ^ 1][2])
            feats = cue_features(op, maps)
            flows = state_flows(op, A, G, maps, feats)
            if keep is not None:
                keep.append(flows)
            ident = {"seed": r["seed"], "side": r["side"], "state_sha256": r["state_sha256"]}
            rows += [dict(ident, **c) for c in forecast_state(op, A, maps, flows)]
            for key in MOTIONS:
                motions.append({"seed": r["seed"], "side": r["side"], "source": key[0], "cue": key[1],
                                "gain": (op.off_cfg if key[1] == "blind" else op.cfg).food_sense,
                                "displacement_sha256": digest(np.stack(flows[key])),
                                "max_displacement": float(np.max(np.hypot(*flows[key])))})
            fmean = {key: f.mean(axis=(1, 2)) for key, f in feats.items()}
            fm = {s: max(float(np.abs(fmean[(s, c)] - fmean[(s, "H")]).max()) for c in SC.DIRS)
                  for s in ("own", "foreign")}
            chk = {"seed": r["seed"], "side": r["side"], "feature_mean_shift_abs": fm,
                   "foreign_total_relative": abs(float(np.sum(maps["foreign"]) / np.sum(F)) - 1),
                   "foreign_scale": float(np.sum(F) / np.sum(arrays[i ^ 1][2])),
                   "inputs_unchanged": RR.state_digest(A, G, F) == r["state_sha256"]}
            if r["seed"] == 51:       # native sensing path: gain 10 on wrong cues, blind on any cue
                d = lambda key, cue, c: max(float(np.abs(x - y).max()) for x, y in zip(
                    op.env["flows"](A, G, cue, c), flows[key]))
                chk["native_gain_10_abs"] = max(d((s, c), shift(maps[s], c), op.cfg)
                                                for s in ("own", "foreign") for c in SC.DIRS)
                chk["blind_any_cue_abs"] = max(d(("none", "blind"), shift(maps[s], c), op.off_cfg)
                                               for s in ("own", "foreign") for c in SC.DIRS)
            checks.append(chk)
    return rows, motions, checks


def forecast_gates(op, motions, checks) -> dict:
    return {"feature_means_shift_invariant": all(max(c["feature_mean_shift_abs"].values()) <= TOL
                                                 for c in checks),
            "foreign_total_matches_recipient": all(c["foreign_total_relative"] <= TOL for c in checks),
            "inputs_unchanged_by_forecast": all(c["inputs_unchanged"] for c in checks),
            "wrong_cue_native_gain_10": all(c["native_gain_10_abs"] <= TOL for c in checks
                                            if c["seed"] == 51),
            "blind_motion_ignores_cue": all(c["blind_any_cue_abs"] <= TOL for c in checks
                                            if c["seed"] == 51),
            "gain_10_all_cues_0_blind": all(m["gain"] == (0.0 if m["cue"] == "blind" else 10.0)
                                            for m in motions)}


# ------------------------------- measurement -------------------------------
def uptake_share(op, A2):
    return TF.h(A2.sum(0), op.food.uptake, op.food.threshold)


def meal_record(op, A0, A2, F, hh=None) -> dict:
    """One meal of the arrived body A2 from the edible map F. packing and overlap are computed
    from the uptake law directly, not by subtraction from the engine's total."""
    A3, F3, eaten, decayed = op.meal(A2, F)
    total, start = float(np.sum(F)), float(A0.sum() + F.sum())
    hh = uptake_share(op, A2) if hh is None else hh
    return {"fraction": float(eaten) / total, "eaten": float(eaten), "food_total": total,
            "packing": float(np.mean(hh)),
            "overlap": float(np.sum((F - np.mean(F)) * hh) / np.sum(F)),
            "mass_drift": abs(float(A3.sum() + F3.sum()) - start) / start,
            "decayed": float(decayed), "min_after": float(min(A3.min(), F3.min()))}


def measure_state(op, A, G, maps, flows, emit=lambda r: None):
    """55 cells: one arrival per distinct motion, one meal per (motion, edible map)."""
    edible = {(s, f): shift(maps[s], f) for s, f, _ in SC.cells()}
    sha = {key: digest(m) for key, m in edible.items()}
    out, arrivals = {}, {}
    for key in MOTIONS:
        A2 = op.arrive(A, G, *flows[key])[0]
        hh = uptake_share(op, A2)
        arrivals[key] = {"source": key[0], "cue": key[1], "arrived_sha256": digest(A2),
                         "arrival_drift": abs(float(A2.sum() / A.sum()) - 1)}
        for c in SC.cells():
            if motion_key(c[0], c[2]) == key:
                out[c] = {"source": c[0], "food": c[1], "cue": c[2],
                          "food_sha256": sha[(c[0], c[1])],
                          **meal_record(op, A, A2, edible[(c[0], c[1])], hh)}
                emit(out[c])
    return [out[c] for c in SC.cells()], list(arrivals.values())


def technical_controls(op, A, G, maps, flows, rows) -> dict:
    """Extra checks on one recipient, kept outside the registered rows."""
    def cell(A_, G_, cue, F_):
        A2 = op.arrive(A_, G_, *op.drive(A_, G_, op.features(cue)))[0]
        return meal_record(op, A_, A2, F_)["fraction"]
    N, E, H = shift(maps["foreign"], "N"), shift(maps["foreign"], "E"), maps["home"]
    roll = lambda x: np.roll(x, CHECK_SHIFT, (-2, -1))
    base, native = rows[("foreign", "E", "N")]["fraction"], rows[("home", "H", "H")]["fraction"]
    A_n, A_b = (op.arrive(A, G, *flows[k])[0] for k in (("foreign", "N"), ("none", "blind")))
    zero = np.zeros_like(H)
    return {"shift": list(CHECK_SHIFT),
            "translation_crossed_abs": abs(cell(roll(A), roll(G), roll(N), roll(E)) - base),
            "translation_native_abs": abs(cell(roll(A), roll(G), roll(H), roll(H)) - native),
            "repeat_crossed_abs": abs(cell(A, G, N, E) - base),
            "empty_food_eaten_crossed": float(op.meal(A_n, zero)[2]),
            "empty_food_eaten_blind": float(op.meal(A_b, zero)[2])}


def native_step_check(op, A, G, maps, flows, rows) -> dict:
    """The published one-step engine call against the split operator at home, sensing and blind."""
    out = {}
    for cue, key, cfg in (("H", ("own", "H"), op.cfg), ("blind", ("none", "blind"), op.off_cfg)):
        e, dec, A_n, _, F_n = op.env["step"](A, G, maps["home"], cfg)
        A3, F3, _, _ = op.meal(op.arrive(A, G, *flows[key])[0], maps["home"])
        F4 = np.asarray(op.nu.diffuse(F3, op.food.diffusion))
        r = rows[("home", "H", cue)]
        out[cue] = {"fraction_abs": abs(e / float(np.sum(maps["home"])) - r["fraction"]),
                    "body_abs": float(np.abs(A_n - A3).max()), "food_abs": float(np.abs(F_n - F4).max())}
    return out


# ------------------------------- release guards -------------------------------
def git(root, *args, raw=False):
    cmd = ["git", "-c", "core.packedGitWindowSize=16m", "-c", "core.packedGitLimit=64m", *args]
    p = subprocess.run(cmd, cwd=root, capture_output=True)
    if p.returncode != 0:
        raise GateError(f"git {args[0]} failed: {p.stderr.decode()[:200]}")
    return p.stdout if raw else p.stdout.decode().strip()


def release_guard(root, sha, frozen_rel, out, stream) -> bytes:
    """Frozen bytes, only if HEAD is the given full SHA, the tree is clean and no output exists."""
    if out.exists() or stream.exists():
        raise GateError("an output of an earlier capture exists; refusing to overwrite")
    if git(root, "rev-parse", "HEAD") != sha:
        raise GateError("HEAD is not the supplied freeze commit")
    if git(root, "status", "--porcelain", "--untracked-files=all"):
        raise GateError("the working tree is not clean")
    blob = git(root, "show", f"{sha}:{frozen_rel}", raw=True)
    if blob != (root / frozen_rel).read_bytes():
        raise GateError("forecasts differ from the freeze commit")
    return blob


def write_new(path, obj) -> None:
    text = json.dumps(obj, indent=1, sort_keys=True, allow_nan=False) + "\n"
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "x") as f:
        f.write(text)
        f.flush()
        os.fsync(f.fileno())


def source_hashes() -> dict:
    return {f: hashlib.sha256((ROOT / f).read_bytes()).hexdigest() for f in SOURCES}


def base_gates() -> dict:
    changed = git(ROOT, "diff", "--name-only", BASE, "--", *BASE_PATHS)
    return {"engine_and_inputs_equal_public_base": changed == "",
            "published_record_pinned":
                hashlib.sha256((ROOT / REACHED_RAW).read_bytes()).hexdigest() == REACHED_RAW_SHA256}


def config_gates(op) -> dict:
    tf = json.loads((ROOT / RR.TF_FROZEN_REL).read_text())
    return {"cfg_equals_published": dataclasses.asdict(op.cfg) == tf["config"]["cfg"],
            "food_equals_published": dataclasses.asdict(op.food) == tf["config"]["food_params"],
            "readout_settings": (op.food.uptake, op.food.threshold, op.cfg.food_sense,
                                 op.off_cfg.food_sense, op.cfg.repulsion_kappa,
                                 op.cfg.genome_transport) == (0.05, 0.3, 10.0, 0.0, 3.0, "per_channel"),
            "engine_files_equal_published": all(TF.sha256_file(f) == v for f, v in
                                                tf["engine_file_sha256"].items())}


def require(gates) -> None:
    bad = [k for k, v in gates.items() if v is not True]
    if bad:
        raise GateError(f"gates failed: {bad}")


def design_record(op) -> dict:
    return {"offsets": {k: list(v) for k, v in OFFSETS.items()}, "cells": [list(c) for c in SC.cells()],
            "motions": [list(m) for m in MOTIONS], "practical_floor": SC.P, "deadband": SC.EPS,
            "agreement": [SC.NEED, SC.NEED_GROUP], "tolerance": TOL, "check_shift": list(CHECK_SHIFT),
            "species": TR.SPECIES, "readout_seed": TR.SEED, "cfg": dataclasses.asdict(op.cfg),
            "food": dataclasses.asdict(op.food), "blind_gain": op.off_cfg.food_sense}


# ------------------------------- modes -------------------------------
def freeze() -> int:
    path = ROOT / FROZEN_REL
    if path.exists() or OUT.exists():
        raise GateError("forecasts or outcomes already exist")
    if git(ROOT, "status", "--porcelain", "--untracked-files=all"):
        raise GateError("the working tree is not clean")
    gates = base_gates()
    require(gates)
    inv, arrays = inventory()
    op = build_operator()
    gates.update(config_gates(op))
    require(gates)
    rows, motions, checks = forecast_all(op, inv, arrays)
    gates.update(forecast_gates(op, motions, checks))
    require(gates)
    write_new(path, {"schema": "cue-accuracy-frozen/1", "rows": rows, "motions": motions,
                     "checks": checks, "inputs": inv, "design": design_record(op), "gates": gates,
                     "source_sha256": source_hashes(), "protocol_commit": git(ROOT, "rev-parse", "HEAD"),
                     "base_commit": BASE, "provenance": TF.jax_provenance(op.env["jax"]),
                     "units": "fractions of the food present before the meal"})
    log("frozen rows", len(rows), "motions", len(motions), "gates", gates)
    return 0


def measure(sha, stream) -> int:
    t0 = time.time()
    if stream.resolve().is_relative_to(ROOT):
        raise GateError("the stream file must be outside the repository")
    blob = release_guard(ROOT, sha, FROZEN_REL, OUT, stream)
    frozen = json.loads(blob)
    gates = {"clean_tree_at_freeze_commit": True, **base_gates(),
             "sources_equal_frozen": source_hashes() == frozen["source_sha256"]}
    require(gates)
    inv, arrays = inventory()
    op = build_operator()
    gates.update(config_gates(op))
    kept = []
    rows, motions, checks = forecast_all(op, inv, arrays, kept)
    gates.update(forecast_gates(op, motions, checks))
    gates.update({"inputs_equal_frozen": inv == frozen["inputs"],
                  "design_equals_frozen": json.loads(json.dumps(design_record(op))) == frozen["design"],
                  "forecasts_recomputed_bit_identical": rows == frozen["rows"],
                  "motions_recomputed_bit_identical": motions == frozen["motions"]})
    require(gates)
    log("pre-measurement gates passed", round(time.time() - t0, 1), "s; first arrival follows")

    fz = {tuple(r[k] for k in SC.IDENT): r for r in frozen["rows"]}
    mz = {(m["seed"], m["side"], m["source"], m["cue"]): m["displacement_sha256"]
          for m in frozen["motions"]}
    raw_rows, arrivals, native, controls, phase = [], [], [], None, "first arrival"
    with open(stream, "x") as sf:
        def emit(rec):
            sf.write(json.dumps(rec, sort_keys=True) + "\n")
            sf.flush()
        try:
            for i, (r, (A, G, F)) in enumerate(zip(inv, arrays)):
                phase = f"state {r['seed']}{r['side']}"
                ident = {"seed": r["seed"], "side": r["side"], "state_sha256": r["state_sha256"]}
                maps = source_maps(F, arrays[i ^ 1][2])
                flows, kept[i] = kept[i], None
                if any(digest(np.stack(flows[k])) != mz[(r["seed"], r["side"], *k)] for k in MOTIONS):
                    raise GateError("displacement differs from the frozen one")
                got, arr = measure_state(op, A, G, maps, flows, lambda c: emit(dict(ident, **c)))
                raw_rows += [dict(ident, **c) for c in got]
                arrivals += [{"seed": r["seed"], "side": r["side"], **a} for a in arr]
                by = {(c["source"], c["food"], c["cue"]): c for c in got}
                if r["seed"] == 51:
                    native.append({"seed": 51, "side": r["side"],
                                   **native_step_check(op, A, G, maps, flows, by)})
                    if r["side"] == "X":
                        controls = technical_controls(op, A, G, maps, flows, by)
                    emit({"controls": controls, "native": native[-1]})
                if RR.state_digest(A, G, F) != r["state_sha256"]:
                    raise GateError("inputs changed during measurement")
            phase = "assembling the record"
            pub = {(q["seed"], q["side"]): q for q in
                   json.loads((ROOT / REACHED_RAW).read_text())["rows"]}
            home = {(q["seed"], q["side"], q["cue"]): q for q in raw_rows
                    if q["source"] == "home" and q["cue"] in ("H", "blind")}
            published = [{"seed": s, "side": x, "cue": c, "abs": abs(q["fraction"] - pub[(s, x)][
                "on" if c == "H" else "off"])} for (s, x, c), q in home.items()]
            pack = {}
            for q in raw_rows:
                if q["source"] != "home" and q["cue"] in SC.DIRS:
                    pack.setdefault((q["seed"], q["side"], q["source"]), {True: [], False: []})[
                        q["food"] == q["cue"]].append(q["packing"])
            pack_abs = max(abs(np.mean(v[True]) - np.mean(v[False])) for v in pack.values())
            finite = all(np.isfinite(q[n]) for q in raw_rows for n in SC.NUMBERS)
            gates.update({
                "rows_complete": len(raw_rows) == 1650 and {tuple(q[k] for k in SC.IDENT)
                                                            for q in raw_rows} == set(fz),
                "edible_maps_equal_frozen": all(q["food_sha256"] == fz[tuple(
                    q[k] for k in SC.IDENT)]["food_sha256"] for q in raw_rows),
                "finite": bool(finite),
                "fractions_in_unit_interval": all(0 <= q["fraction"] <= 1 for q in raw_rows),
                "no_negative_field_after_meal": all(q["min_after"] >= 0 for q in raw_rows),
                "combined_mass_conserved": all(q["mass_drift"] < TOL for q in raw_rows),
                "packing_plus_overlap_equals_meal": all(
                    abs(q["packing"] + q["overlap"] - q["fraction"]) <= TOL for q in raw_rows),
                "packing_cancels_in_displaced_accuracy": bool(pack_abs <= TOL),
                "native_home_equals_published": len(published) == 60 and all(
                    q["abs"] <= TOL for q in published),
                "native_engine_step_equivalent": len(native) == 2 and all(
                    v <= TOL for q in native for c in ("H", "blind") for v in q[c].values()),
                "joint_translation": max(controls["translation_crossed_abs"],
                                         controls["translation_native_abs"]) <= TOL,
                "crossed_repeat": controls["repeat_crossed_abs"] <= TOL,
                "empty_food_feeds_nobody": controls["empty_food_eaten_crossed"] == 0.0
                and controls["empty_food_eaten_blind"] == 0.0})
            phase = "writing raw.json"
            write_new(OUT, {"schema": "cue-accuracy-raw/1", "rows": raw_rows, "gates": gates,
                            "freeze_commit": sha, "predictions_sha256": hashlib.sha256(blob).hexdigest(),
                            "controls": {"seed_51_X": controls, "native_engine_step": native,
                                         "published_home": published,
                                         "packing_contrast_max_abs": float(pack_abs)},
                            "arrivals": arrivals, "provenance": TF.jax_provenance(op.env["jax"]),
                            "units": "fractions of the food present before the meal",
                            "wall_seconds": time.time() - t0})
        except BaseException as e:
            emit({"failed_phase": phase, "error": f"{type(e).__name__}: {e}", "rows": len(raw_rows)})
            raise
    log("rows", len(raw_rows), "failed gates", [k for k, v in gates.items() if not v],
        "wall", round(time.time() - t0, 1))
    return 0 if all(gates.values()) else 2


def main(argv) -> int:
    if argv == ["--inventory"]:
        log("states verified", len(inventory(with_arrays=False)[0]), base_gates())
        return 0
    if argv == ["--freeze"]:
        return freeze()
    if len(argv) == 4 and argv[0] == "--measure" and argv[2] == "--stream":
        return measure(argv[1], Path(argv[3]))
    raise SystemExit(__doc__)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
