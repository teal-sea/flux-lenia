"""Body mirror study: can a cue built from the body's own density stand in for the home food map?
(OSCILLIS, 30 saved states, one arrival and one meal each for 17 arms.)

In every arm the body, genome, edible food and controller are the same. Only the map given to the
food sensor changes. Design, gates and rules: PROTOCOL.md.

    python -B study/body_mirror/run_mirror.py --freeze                  # frozen/predictions.json
    python -B study/body_mirror/run_mirror.py --measure SHA --stream F  # results/raw.json, arrivals

--freeze computes displacements and forecasts only; arrival, meal, step, rollout and diffusion
raise. --measure needs HEAD == SHA (full), a clean tree, unchanged forecasts and no earlier output.
F is a new .jsonl file outside the repository: one line per measured row, written as it is obtained.
Controls and any failure go to F with the suffix .controls.jsonl.
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import sys
import time
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


SC = _load("body_mirror_score", HERE / "score.py")
RC = _load("cue_accuracy_runner", ROOT / "study/cue_accuracy/run_cue.py")   # earlier operator, unchanged
RR, TF, GateError, log = RC.RR, RC.TF, RC.GateError, RC.log

BASE = "8328106223d088dbf112f51c981f8bb4b4794139"
FROZEN_REL = "study/body_mirror/frozen/predictions.json"
OUT, ARRIVALS = HERE / "results/raw.json", HERE / "results/arrivals"
PRIOR = "study/cue_accuracy/results/raw.json"
PINS = {PRIOR: "0c0c044b49c4222f1e018cb3cc4abe4372ced5986f412258ae95a2a14ff74e97",
        "study/cue_accuracy/run_cue.py":
            "193c49451c9b6d00d41ff5a64f71acdd98a49291869dc0209279967f36a9f172",
        RC.IDENTITIES: "66740c5ebb2563c10f9dc11e36c3248f8f9ebe258bde84a3d059cf2382c6e2c8"}
SOURCES = tuple(sorted({"study/body_mirror/" + f for f in (
    "PROTOCOL.md", "run_mirror.py", "score.py", "test_run_mirror.py", "test_score.py", "rehearse.py")}
    | set(PINS) | (set(RC.SOURCES))))
LOW, HIGH = 0.012, 0.021
N = 128 * 128
TOL = 1e-12
CHECK_SHIFT = (2, 3)
START_BY = 100          # seconds
HASHES = ("cue_sha256", "features_sha256", "displacement_sha256")
CONTROL_ARMS = {"real_H": "H", "real_mean": "mean", "blind": "blind"}


# ------------------------------- cues -------------------------------
def family_maps(A, F) -> dict:
    """Unshifted cue map of each family. mirror and direct read the body density only; hist also
    reads the sorted food values, never their places."""
    a = np.asarray(A, dtype=np.float64).sum(axis=0)
    if a.size != N or np.unique(a).size != N:
        raise GateError("body densities are not all distinct")
    idx = np.argsort(a.ravel(order="C"), kind="stable")
    levels = np.linspace(LOW, HIGH, N, dtype=np.float64)
    ladders = {"mirror": levels[::-1], "hist": np.sort(F.ravel(), kind="stable")[::-1], "direct": levels}
    out = {}
    for name, values in ladders.items():
        m = np.empty(a.shape, dtype=np.float64)
        m.ravel()[idx] = values                     # densest cell takes the last value
        out[name] = m
    return dict(out, real=F)


def raw_cue(maps, arm):
    """The map handed to the food sensor. The mean arms use the unshifted map; blind has none."""
    if arm == "blind":
        return None
    family, pos = arm.split("_")
    return RC.shift(maps[family], "H" if pos == "mean" else pos)


def recipe(arm, A, F):
    """The same cue written a second way, from ranks and index arithmetic."""
    if arm == "blind":
        return None
    family, pos = arm.split("_")
    if family == "real":
        m = np.asarray(F)
    else:
        a = (A[0] + A[1]) + A[2]
        rank = np.searchsorted(np.sort(a, axis=None), a)
        ladder = np.sort(F, axis=None) if family == "hist" else np.linspace(LOW, HIGH, N)
        m = ladder[rank if family == "direct" else N - 1 - rank]
    dy, dx = {"N": (-32, 0), "E": (0, 32), "S": (32, 0), "W": (0, -32)}.get(pos, (0, 0))
    return m[np.ix_((np.arange(128) - dy) % 128, (np.arange(128) - dx) % 128)]


# ------------------------------- sensing -------------------------------
def sense(op, A, G, arm, cue) -> dict:
    """Cue -> features -> displacement for one arm. Every hash is taken from the array used here."""
    rec = {"arm": arm, "cue": cue, "cue_sha256": None, "features_sha256": None, "feature_mean": None}
    if arm == "blind":
        d, rec["gain"] = op.blind(A, G), op.off_cfg.food_sense
    else:
        f = op.features(cue)
        rec["feature_mean"] = f.mean(axis=(1, 2))
        if arm.endswith("_mean"):
            f = RC.uniform(f)
        rec.update(cue_sha256=RC.digest(cue), features_sha256=RC.digest(f), gain=op.cfg.food_sense)
        d = op.drive(A, G, f)
    if not all(np.isfinite(x).all() for x in d) or np.max(np.hypot(*d)) >= op.cfg.max_step:
        raise GateError(f"non-finite or out-of-window displacement for {arm}")
    return dict(rec, displacement=d, displacement_sha256=RC.digest(np.stack(d)))


def sense_state(op, A, G, maps) -> dict:
    return {arm: sense(op, A, G, arm, raw_cue(maps, arm)) for arm in SC.ARMS}


# ------------------------------- forecast -------------------------------
def forecast_state(op, A, F, recs) -> list[dict]:
    """TF.forecast for each arm against blind: weights from the edible food and the starting body,
    displacements from the cue. No arrival and no meal."""
    a = np.asarray(A, np.float64).sum(0)
    w, food = F * TF.dh(a, op.food.uptake, op.food.threshold), RC.digest(F)
    pull = {arm: RC.pull(w, A, RC.bilinear_plan(r["displacement"])) for arm, r in recs.items()}
    corr = lambda x, y: float(np.corrcoef(x.ravel(), y.ravel())[0, 1])
    out = []
    for arm, r in recs.items():
        spatial = arm != "blind" and not arm.endswith("_mean")
        out.append({"arm": arm, "gain": r["gain"], "food_sha256": food, **{h: r[h] for h in HASHES},
                    "pred": (pull[arm] - pull["blind"]) / float(F.sum()),
                    "cue_body_correlation": corr(r["cue"], a) if spatial else None,
                    "cue_food_correlation": corr(r["cue"], F) if spatial else None,
                    "max_displacement": float(np.max(np.hypot(*r["displacement"])))})
    return out


def prepare(op, inv, arrays, keep=None):
    """Forecast rows and pre-arrival checks for every state. keep, if given, receives the cues and
    displacements so that the arrivals use the very arrays checked here."""
    rows, checks = [], []
    with RC.forecast_only(op):
        for r, (A, G, F) in zip(inv, arrays):
            recs = sense_state(op, A, G, family_maps(A, F))
            ident = {k: r[k] for k in ("seed", "side", "state_sha256")}
            rows += [dict(ident, **c) for c in forecast_state(op, A, F, recs)]
            means = [np.abs(recs[f"{f}_{d}"]["feature_mean"] - recs[f"{f}_H"]["feature_mean"]).max()
                     for f in SC.FAMILIES for d in SC.DIRS]
            second = {arm: recipe(arm, A, F) for arm in SC.ARMS}
            chk = {"seed": r["seed"], "side": r["side"], "feature_mean_shift_abs": float(max(means)),
                   "cues_match_second_recipe": all(
                       q["cue_sha256"] == (None if second[arm] is None else RC.digest(second[arm]))
                       for arm, q in recs.items()),
                   "inputs_unchanged": RR.state_digest(A, G, F) == r["state_sha256"]}
            if r["seed"] == 51:          # ordinary sensing path, food argument replaced by the cue
                gap = lambda arm, cue, cfg: max(float(np.abs(x - y).max()) for x, y in zip(
                    op.env["flows"](A, G, cue, cfg), recs[arm]["displacement"]))
                spatial = [m for m in SC.ARMS[:-1] if not m.endswith("_mean")]
                chk["native_path_abs"] = {m: gap(m, recs[m]["cue"], op.cfg) for m in spatial}
                chk["blind_any_cue_abs"] = max(gap("blind", recs[m]["cue"], op.off_cfg) for m in
                                               ("real_H", "mirror_H", "mirror_N", "direct_H"))
            checks.append(chk)
            if keep is not None:
                keep.append(recs)
    return rows, checks


def forecast_gates(rows, checks) -> dict:
    seen = [c for c in checks if c["seed"] == 51]
    return {"feature_means_ignore_position": all(c["feature_mean_shift_abs"] <= TOL for c in checks),
            "cues_match_second_recipe": all(c["cues_match_second_recipe"] for c in checks),
            "inputs_unchanged_by_forecast": all(c["inputs_unchanged"] for c in checks),
            "native_path_equals_split_path": len(seen) == 2 and all(
                v <= TOL for c in seen for v in c["native_path_abs"].values()),
            "blind_motion_ignores_cue": len(seen) == 2 and all(
                c["blind_any_cue_abs"] <= TOL for c in seen),
            "gain_10_or_0_blind": all(r["gain"] == (0.0 if r["arm"] == "blind" else 10.0) for r in rows)}


# ------------------------------- measurement -------------------------------
def eat(op, A, A2, F) -> tuple[dict, np.ndarray]:
    """One meal of the arrived body from the edible food, with the arrived total density."""
    total = np.ascontiguousarray(A2.sum(axis=0), dtype="<f8")
    rec = RC.meal_record(op, A, A2, F, TF.h(total, op.food.uptake, op.food.threshold))
    rec.update(arrival_drift=abs(float(A2.sum() / A.sum()) - 1), arrival_sha256=RC.digest(total),
               min_density=min(float(A2.min()), float(total.min()), rec["min_after"]))
    return rec, total


def measure_state(op, A, G, F, recs, emit=lambda r: None):
    """17 arms: one arrival and one meal each. Hashes describe the arrays used in this call."""
    rows, stack = [], np.empty((len(SC.ARMS), 128, 128), dtype="<f8")
    for i, arm in enumerate(SC.ARMS):
        r = recs[arm]
        meal, stack[i] = eat(op, A, op.arrive(A, G, *r["displacement"])[0], F)
        cue = None if r["cue"] is None else RC.digest(r["cue"])
        rows.append({"arm": arm, "gain": r["gain"], "cue_sha256": cue,
                     "features_sha256": r["features_sha256"],
                     "displacement_sha256": RC.digest(np.stack(r["displacement"])),
                     "food_sha256": RC.digest(F), **meal})
        emit(rows[-1])
    return rows, stack


def technical_controls(op, A, G, F, recs, by) -> dict:
    """Extra arrivals on one state (mirror_N), kept outside the registered rows."""
    def fraction(A_, G_, F_):
        cue = raw_cue(family_maps(A_, F_), "mirror_N")
        A2 = op.arrive(A_, G_, *sense(op, A_, G_, "mirror_N", cue)["displacement"])[0]
        return eat(op, A_, A2, F_)[0]["fraction"], cue
    roll = lambda x: np.roll(x, CHECK_SHIFT, (-2, -1))
    moved, cue = fraction(roll(A), roll(G), roll(F))
    again, _ = fraction(A, G, F)
    empty = {a: float(op.meal(op.arrive(A, G, *recs[a]["displacement"])[0], np.zeros_like(F))[2])
             for a in ("mirror_N", "blind")}
    return {"shift": list(CHECK_SHIFT),
            "rolled_body_gives_rolled_cue": bool(np.array_equal(cue, roll(recs["mirror_N"]["cue"]))),
            "translation_abs": abs(moved - by["mirror_N"]["fraction"]),
            "repeat_abs": abs(again - by["mirror_N"]["fraction"]),
            "empty_food_eaten_mirror_N": empty["mirror_N"], "empty_food_eaten_blind": empty["blind"]}


def native_step(op, A, G, F, recs, by) -> dict:
    """The ordinary one-step engine call against the split operator: real map and blind."""
    return RC.native_step_check(
        op, A, G, {"home": F}, {("own", "H"): recs["real_H"]["displacement"],
                                ("none", "blind"): recs["blind"]["displacement"]},
        {("home", "H", "H"): by["real_H"], ("home", "H", "blind"): by["blind"]})


def capture(op, inv, arrays, kept, frozen_rows, prior, stream, folder):
    """The arrivals. Returns rows, gates and side records. Every row is flushed to stream as it is
    obtained; each state's densities are written once. Any mismatch stops before that arrival."""
    fz = {(r["seed"], r["side"], r["arm"]): r for r in frozen_rows}
    if stream.exists() or folder.exists():
        raise GateError("an output of an earlier capture exists; refusing to overwrite")
    side_file = stream.with_suffix(".controls.jsonl")
    rows, native, controls, files, phase = [], [], None, {}, "opening outputs"
    with open(stream, "x") as sf, open(side_file, "x") as cf:
        def put(f, rec):
            f.write(json.dumps(rec, sort_keys=True) + "\n")
            f.flush()
        try:
            folder.mkdir(parents=True)
            for i, (r, (A, G, F)) in enumerate(zip(inv, arrays)):
                name = f"{r['seed']}{r['side']}"
                phase = f"checks before arrival, state {name}"
                recs, kept[i] = kept[i], None
                if RR.state_digest(A, G, F) != r["state_sha256"]:
                    raise GateError("inputs differ from the checked ones")
                for arm in SC.ARMS:
                    q, want = recs[arm], fz[(r["seed"], r["side"], arm)]
                    now = {"cue_sha256": None if q["cue"] is None else RC.digest(q["cue"]),
                           "features_sha256": q["features_sha256"],
                           "displacement_sha256": RC.digest(np.stack(q["displacement"]))}
                    if q["arm"] != arm or any(now[h] != want[h] for h in HASHES):
                        raise GateError(f"{arm}: cue, features or displacement differ from the freeze")
                phase = f"arrivals, state {name}"
                ident = {k: r[k] for k in ("seed", "side", "state_sha256")}
                got, stack = measure_state(op, A, G, F, recs, lambda c: put(sf, dict(ident, **c)))
                rows += [dict(ident, **c) for c in got]
                with open(folder / f"{name}.npy", "xb") as f:
                    np.save(f, stack, allow_pickle=False)
                    f.flush()
                    os.fsync(f.fileno())
                os.fsync(sf.fileno())
                files[f"{name}.npy"] = hashlib.sha256((folder / f"{name}.npy").read_bytes()).hexdigest()
                if r["seed"] == 51:
                    phase = f"controls, state {name}"
                    by = {c["arm"]: c for c in got}
                    native.append({"seed": 51, "side": r["side"], **native_step(op, A, G, F, recs, by)})
                    put(cf, {"native_step": native[-1]})
                    if r["side"] == "X":
                        controls = technical_controls(op, A, G, F, recs, by)
                        put(cf, {"controls": controls})
                if RR.state_digest(A, G, F) != r["state_sha256"]:
                    raise GateError("inputs changed during measurement")
            phase = "gates"
            calibration = [{"seed": q["seed"], "side": q["side"], "arm": q["arm"],
                            "abs": abs(q["fraction"] - prior[(q["seed"], q["side"], q["arm"])])}
                           for q in rows if q["arm"] in CONTROL_ARMS]
            stored = {n: SC.arrival_digests(folder / n) for n in files}
            gates = {
                "rows_complete": [(q["seed"], q["side"], q["arm"]) for q in rows] == SC.KEYS,
                "rows_equal_frozen_identities": all(
                    q[h] == fz[(q["seed"], q["side"], q["arm"])][h] for q in rows for h in SC.SHARED),
                "finite": all(bool(np.isfinite(q[n])) for q in rows for n in SC.NUMBERS),
                "positive_denominator": all(q["food_total"] > 0 for q in rows),
                "fractions_in_unit_interval": all(0 <= q["fraction"] <= 1 for q in rows),
                "no_negative_density": all(q["min_density"] >= 0 for q in rows),
                "combined_mass_conserved": all(q["mass_drift"] < TOL for q in rows),
                "arrival_mass_conserved": all(q["arrival_drift"] < TOL for q in rows),
                "packing_plus_overlap_equals_meal": all(
                    abs(q["packing"] + q["overlap"] - q["fraction"]) <= TOL for q in rows),
                "known_home_records_reproduced": len(calibration) == len(prior) > 0 and all(
                    c["abs"] <= TOL for c in calibration),
                "stored_densities_equal_rows": all(
                    stored[f"{r['seed']}{r['side']}.npy"] == [q["arrival_sha256"] for q in rows if (
                        q["seed"], q["side"]) == (r["seed"], r["side"])] for r in inv),
                "native_engine_step_equivalent": len(native) == 2 and all(
                    v <= TOL for q in native for c in ("H", "blind") for v in q[c].values()),
                "joint_translation": controls["rolled_body_gives_rolled_cue"]
                and controls["translation_abs"] <= TOL,
                "repeat": controls["repeat_abs"] <= TOL,
                "empty_food_feeds_nobody": controls["empty_food_eaten_mirror_N"] == 0.0
                and controls["empty_food_eaten_blind"] == 0.0}
            put(cf, {"complete": True, "rows": len(rows), "failed": [k for k, v in gates.items() if not v]})
        except BaseException as e:
            put(cf, {"failed_phase": phase, "error": f"{type(e).__name__}: {e}", "rows": len(rows)})
            raise
    return rows, gates, {"controls": {"seed_51_X": controls, "native_engine_step": native,
                                      "known_home_records": calibration}, "arrival_files_sha256": files}


# ------------------------------- release guards -------------------------------
def pin_gates() -> dict:
    return {f"pinned {Path(f).parent.name}/{Path(f).name}":
            hashlib.sha256((ROOT / f).read_bytes()).hexdigest() == v for f, v in PINS.items()}


def base_gates() -> dict:
    changed = RC.git(ROOT, "diff", "--name-only", BASE, "--", ".", ":(exclude)study/body_mirror")
    return {"everything_else_equals_base": changed == "", **pin_gates(), **RC.base_gates()}


def prior_home() -> dict:
    """The 90 known native home fractions of the earlier study: real map, its mean signal, blind."""
    want = {v: k for k, v in CONTROL_ARMS.items()}
    return {(q["seed"], q["side"], want[q["cue"]]): q["fraction"] for q in
            json.loads((ROOT / PRIOR).read_text())["rows"] if q["source"] == "home" and q["cue"] in want}


def source_hashes() -> dict:
    return {f: hashlib.sha256((ROOT / f).read_bytes()).hexdigest() for f in SOURCES}


def design_record(op) -> dict:
    return {**{k: v for k, v in RC.design_record(op).items() if k in (
                "cfg", "food", "blind_gain", "species", "readout_seed", "offsets")},
            "arms": list(SC.ARMS), "levels": [LOW, HIGH, N], "practical_floor": SC.P,
            "deadband": SC.EPS, "agreement": [SC.NEED, SC.NEED_GROUP], "tolerance": TOL,
            "check_shift": list(CHECK_SHIFT)}


def no_outputs(paths) -> None:
    found = [p.name for p in paths if p.exists()]
    if found:
        raise GateError(f"earlier output exists, refusing to overwrite: {found}")


def outside(stream) -> None:
    if stream.resolve().is_relative_to(ROOT) or stream.suffix != ".jsonl":
        raise GateError("the stream must be a .jsonl file outside the repository")


def time_budget(wall, cpu) -> None:
    """The capture needs about 35 s and the process may be stopped at 145 CPU or 150 wall seconds.
    Refuse to start it late, so that a time limit cannot cut it short."""
    if max(wall, cpu) > START_BY:
        raise GateError(f"too late to start the arrivals safely: wall {wall:.0f} s, cpu {cpu:.0f} s")


# ------------------------------- modes -------------------------------
def freeze() -> int:
    t0, path = time.time(), ROOT / FROZEN_REL
    no_outputs([path, OUT, ARRIVALS, SC.SCORE])
    if RC.git(ROOT, "status", "--porcelain", "--untracked-files=all"):
        raise GateError("the working tree is not clean")
    gates = base_gates()
    RC.require(gates)
    inv, arrays = RC.inventory()
    op = RC.build_operator()
    gates.update(RC.config_gates(op))
    RC.require(gates)
    rows, checks = prepare(op, inv, arrays)
    gates.update(forecast_gates(rows, checks))
    gates["rows_complete"] = [(r["seed"], r["side"], r["arm"]) for r in rows] == SC.KEYS
    RC.require(gates)
    RC.write_new(path, {"schema": "body-mirror-frozen/1", "rows": rows, "checks": checks, "inputs": inv,
                        "design": design_record(op), "gates": gates, "source_sha256": source_hashes(),
                        "protocol_commit": RC.git(ROOT, "rev-parse", "HEAD"), "base_commit": BASE,
                        "provenance": TF.jax_provenance(op.env["jax"]),
                        "units": "fractions of the food present before the meal"})
    log("frozen rows", len(rows), "gates", len(gates), "wall", round(time.time() - t0, 1))
    return 0


def measure(sha, stream) -> int:
    t0 = time.time()
    outside(stream)
    no_outputs([OUT, ARRIVALS, SC.SCORE, HERE / "REPORT.md", stream, stream.with_suffix(".controls.jsonl")])
    blob = RC.release_guard(ROOT, sha, FROZEN_REL, OUT, stream)
    frozen = json.loads(blob)
    added = RC.git(ROOT, "diff", "--name-only", frozen["protocol_commit"], sha)
    parent = RC.git(ROOT, "rev-parse", f"{sha}^")
    gates = {"clean_tree_at_freeze_commit": True, **base_gates(),
             "freeze_commit_adds_only_forecasts": added == FROZEN_REL and
             parent == frozen["protocol_commit"],
             "sources_equal_frozen": source_hashes() == frozen["source_sha256"]}
    RC.require(gates)
    inv, arrays = RC.inventory()
    op = RC.build_operator()
    gates.update(RC.config_gates(op))
    kept, prior = [], prior_home()
    rows, checks = prepare(op, inv, arrays, kept)
    gates.update(forecast_gates(rows, checks))
    gates.update({"inputs_equal_frozen": inv == frozen["inputs"],
                  "design_equals_frozen": json.loads(json.dumps(design_record(op))) == frozen["design"],
                  "forecasts_recomputed_bit_identical": rows == frozen["rows"],
                  "checks_recomputed_bit_identical": checks == frozen["checks"],
                  "ninety_known_home_records": len(prior) == 90})
    RC.require(gates)
    time_budget(time.time() - t0, time.process_time())
    log("gates before the first arrival passed", round(time.time() - t0, 1), "s")
    got, more, extra = capture(op, inv, arrays, kept, frozen["rows"], prior, stream, ARRIVALS)
    gates.update(more)
    RC.write_new(OUT, {"schema": "body-mirror-raw/1", "rows": got, "gates": gates, **extra,
                       "freeze_commit": sha, "predictions_sha256": hashlib.sha256(blob).hexdigest(),
                       "provenance": TF.jax_provenance(op.env["jax"]),
                       "units": "fractions of the food present before the meal",
                       "wall_seconds": time.time() - t0})
    log("rows", len(got), "failed gates", [k for k, v in gates.items() if not v],
        "wall", round(time.time() - t0, 1))
    return 0 if all(gates.values()) else 2


def main(argv) -> int:
    if argv == ["--freeze"]:
        return freeze()
    if len(argv) == 4 and argv[0] == "--measure" and argv[2] == "--stream":
        return measure(argv[1], Path(argv[3]))
    raise SystemExit(__doc__)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
