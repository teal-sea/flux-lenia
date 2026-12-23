"""Scaled donor study: does matching the donor cue total to the recipient rescue failed swaps?
(OSCILLIS, 30 saved states, one arrival and one meal each for 4 donors x 6 arms and blind.)

The same readings as study/donor_mirror, with every donor food value multiplied by one number, the
recipient's food total over the donor's. Body, genome, edible food and controller are the recipient's
own; only the map given to the food sensor changes. Design, gates and rules: PROTOCOL.md.

    python -B study/scaled_donor/run_scaled.py --freeze                              # frozen/predictions.json
    python -B study/scaled_donor/run_scaled.py --prepare SHA --cache DIR             # no outcomes
    python -B study/scaled_donor/run_scaled.py --measure SHA --cache DIR --stream F  # results/

--freeze and --prepare compute displacements and forecasts only; arrival, meal, step, rollout and
diffusion raise. --prepare repeats the whole forecast at the freeze commit, requires bit equality and
stores the displacements in DIR, a new directory outside the repository. --measure repeats the identity,
source and cue checks, compares every stored displacement with its frozen hash, and only then moves
bodies, once. F is a new .jsonl file outside the repository, one line per row as it is obtained; the
completion or failure record goes to F with the suffix .controls.jsonl.
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import math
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


SC = _load("scaled_donor_score", HERE / "score.py")
DM = _load("donor_mirror_runner", ROOT / "study/donor_mirror/run_donor.py")     # preceding study, unchanged
BM, RC, RR, TF, GateError, log = DM.BM, DM.RC, DM.RR, DM.TF, DM.GateError, DM.log

BASE = "e0ba1817c2611ab9bfafdb0241edaeb575241f69"
FROZEN_REL = "study/scaled_donor/frozen/predictions.json"
OUT, ARRIVALS = HERE / "results/raw.json", HERE / "results/arrivals"
UNSCALED_RAW, UNSCALED_FROZEN = (str(SC.UNSCALED[k][0].relative_to(ROOT)) for k in ("raw", "frozen"))
PINS = {**DM.PINS, UNSCALED_RAW: SC.UNSCALED["raw"][1], UNSCALED_FROZEN: SC.UNSCALED["frozen"][1]}
SOURCES = tuple(sorted({"study/scaled_donor/" + f for f in (
    "PROTOCOL.md", "run_scaled.py", "score.py", "test_run_scaled.py", "test_score.py", "rehearse.py")}
    | set(PINS) | set(DM.SOURCES)))
TOL, START_BY = 1e-12, DM.START_BY
HASHES = DM.HASHES + ("unscaled_cue_sha256",)
STATE = DM.IDENT
place = DM.place


# ------------------------------- cues -------------------------------
def total(X) -> float:
    """Correctly rounded sum of the original binary64 values; their order cannot matter."""
    return math.fsum(X.ravel(order="C").tolist())


def scale_of(recipient_food, donor_food) -> float:
    s = total(recipient_food) / total(donor_food)
    if not (math.isfinite(s) and s > 0):
        raise GateError("the food totals give no positive finite scale")
    return s


def rank_cue(A, donor_food, scale):
    """The donor's sorted values times one number, in this body's density order, densest gets least.
    The recipient's food is not an argument: it can enter only through scale."""
    a = np.asarray(A, dtype=np.float64).sum(axis=0)
    if a.size != DM.N or np.unique(a).size != DM.N:
        raise GateError("body densities are not all distinct")
    order = np.argsort(a.ravel(order="C"), kind="stable")
    cue = np.empty(a.shape, dtype=np.float64)
    cue.ravel()[order] = scale * np.sort(donor_food.ravel(order="C"), kind="stable")[::-1]
    return cue


def second_recipe(arm, A, donor_food, scale):
    """The same map from ranks and index arithmetic, multiplied before the values are sorted."""
    return DM.second_recipe(arm, A, donor_food * scale)


def scaled_donors(inv, arrays, i):
    """Original food maps of the four donors, ascending, and one scale for each."""
    foods = DM.donor_foods(inv, arrays, i)
    return foods, {d: scale_of(arrays[i][2], D) for d, D in foods.items()}


# ------------------------------- sensing and forecast -------------------------------
def sense_state(op, A, G, foods, scales) -> list[dict]:
    """25 records in file order. The recipient's food is not an argument."""
    recs = []
    for d, food in foods.items():
        base, plain, sha = rank_cue(A, food, scales[d]), DM.rank_cue(A, food), RC.digest(food)
        for arm in SC.ARMS:
            recs.append(dict(BM.sense(op, A, G, f"donor_{arm}", place(base, arm)), donor=d, arm=arm, scale=scales[d],
                             donor_food_sha256=sha, unscaled_cue_sha256=RC.digest(place(plain, arm))))
    recs.append(dict(BM.sense(op, A, G, "blind", None), donor=None, donor_food_sha256=None, scale=None,
                     unscaled_cue_sha256=None))
    return recs


def forecast_state(op, A, F, recs) -> list[dict]:
    """The preceding study's forecast; weights from the recipient's food and starting body."""
    return [dict(row, scale=r["scale"], unscaled_cue_sha256=r["unscaled_cue_sha256"])
            for row, r in zip(DM.forecast_state(op, A, F, recs), recs)]


def check_state(op, r, A, G, F, foods, scales, recs) -> dict:
    by = {(q["donor"], q["arm"]): q for q in recs}
    cues = recs[:-1]
    same = lambda q, m: q["cue_sha256"] == RC.digest(m) and np.array_equal(q["cue"], m)
    ok = lambda fn: all(bool(fn(q, foods[q["donor"]], scales[q["donor"]])) for q in cues)
    chk = {"seed": r["seed"], "side": r["side"],
           "feature_mean_shift_abs": max(float(np.abs(by[(d, c)]["feature_mean"] - by[(d, "H")]["feature_mean"]).max())
                                         for d in foods for c in SC.DIRS),
           "cues_match_second_recipe": ok(lambda q, D, s: same(q, second_recipe(q["arm"], A, D, s))),
           "cue_is_unscaled_map_times_scale": ok(lambda q, D, s: same(q, s * place(DM.rank_cue(A, D), q["arm"]))),
           "donor_values_preserved": ok(lambda q, D, s: np.array_equal(np.sort(q["cue"], axis=None), s * np.sort(D, axis=None))),
           "scales_positive_and_finite": all(math.isfinite(s) and s > 0 for s in scales.values()),
           "scaled_total_relative": max(abs(total(q["cue"]) / total(F) - 1) for q in cues),
           "inputs_unchanged": RR.state_digest(A, G, F) == r["state_sha256"]}
    if r["seed"] == 51:          # ordinary sensing path, food argument replaced by the cue
        gap = lambda q, cue, cfg: max(float(np.abs(x - y).max()) for x, y in zip(
            op.env["flows"](A, G, cue, cfg), q["displacement"]))
        chk["native_path_abs"] = {f"{d}_{c}": gap(q, q["cue"], op.cfg) for (d, c), q in by.items() if c in RC.OFFSETS}
        chk["blind_any_cue_abs"] = max(gap(recs[-1], by[(d, c)]["cue"], op.off_cfg) for d in foods for c in ("H", "N"))
    return chk


def food_table(r, F, foods, scales) -> list[dict]:
    own, out = np.sort(F, axis=None), []
    for d, D in foods.items():
        v, s = np.sort(D, axis=None), scales[d]
        out.append({"seed": r["seed"], "side": r["side"], "donor": d, "donor_mean": float(np.mean(D)),
                    "recipient_mean": float(np.mean(F)), "sorted_gap": float(np.mean(np.abs(v - own))),
                    "donor_total": total(D), "recipient_total": total(F), "scale": s,
                    "scaled_gap": float(np.mean(np.abs(s * v - own))), "scaled_total_error": abs(total(s * v) / total(F) - 1)})
    return out


def prepare(op, inv, arrays, cache=None, only=None):
    """Forecast rows, food comparison and checks before any arrival. With cache, each state's displacements
    are written there as {seed}{side}.npy, shape (25, 2, 3, 128, 128)."""
    rows, foods_out, checks = [], [], []
    with RC.forecast_only(op):
        for i in (range(len(inv)) if only is None else only):
            r, (A, G, F) = inv[i], arrays[i]
            foods, scales = scaled_donors(inv, arrays, i)
            recs = sense_state(op, A, G, foods, scales)
            rows += [dict({k: r[k] for k in STATE}, **c) for c in forecast_state(op, A, F, recs)]
            checks.append(check_state(op, r, A, G, F, foods, scales, recs))
            foods_out += food_table(r, F, foods, scales)
            if cache is not None:
                with open(cache / f"{r['seed']}{r['side']}.npy", "xb") as f:
                    np.save(f, np.stack([np.stack(q["displacement"]) for q in recs]), allow_pickle=False)
    return rows, foods_out, checks


def forecast_gates(rows, checks) -> dict:
    return {**DM.forecast_gates(rows, checks),
            "cue_is_unscaled_map_times_scale": all(c["cue_is_unscaled_map_times_scale"] for c in checks),
            "scales_positive_and_finite": all(c["scales_positive_and_finite"] for c in checks),
            "scaled_total_equals_recipient_total": all(c["scaled_total_relative"] < TOL for c in checks)}


def unscaled_gates(rows, before) -> dict:
    """Every row against the unscaled reading of the same recipient, donor and arm."""
    at = lambda r: before[tuple(r[k] for k in SC.IDENT)]
    return {"matched_unscaled_identities": all(r[h] == at(r)[h] for r in rows for h in SC.MATCHED),
            "matched_unscaled_cues_before_scaling": all(r["unscaled_cue_sha256"] == at(r)["cue_sha256"] for r in rows),
            "blind_motion_equals_unscaled_record": all(
                r["displacement_sha256"] == at(r)["displacement_sha256"] for r in rows if r["arm"] == "blind")}


# ------------------------------- measurement -------------------------------
def load_cache(inv, arrays, frozen_rows, cache, full=None):
    """Everything the arrivals will use, held in memory and compared with the freeze: scales and cues
    rebuilt from the inputs, displacements read back. Raises before anything is moved."""
    fz = {tuple(r[k] for k in SC.IDENT): r for r in frozen_rows}
    kept = []
    for i, r in enumerate(inv):
        A, G, F = arrays[i]
        if RR.state_digest(A, G, F) != r["state_sha256"]:
            raise GateError("inputs differ from the checked ones")
        foods, scales = scaled_donors(full or inv, arrays, i)
        base = {d: rank_cue(A, D, scales[d]) for d, D in foods.items()}
        plain = {d: DM.rank_cue(A, D) for d, D in foods.items()}
        disp = np.load(cache / f"{r['seed']}{r['side']}.npy", allow_pickle=False)
        arms = SC.state_arms(r["seed"])
        if disp.shape != (len(arms), 2, 3, 128, 128) or disp.dtype.str != "<f8":
            raise GateError("stored displacements have the wrong layout")
        cues = [None if a == "blind" else place(base[d], a) for d, a in arms]
        for (d, a), cue, z in zip(arms, cues, disp):
            want, on = fz[(r["seed"], r["side"], d, a)], d is not None
            now = {"cue_sha256": RC.digest(cue) if on else None, "displacement_sha256": RC.digest(z),
                   "donor_food_sha256": RC.digest(foods[d]) if on else None, "food_sha256": RC.digest(F),
                   "scale": scales[d] if on else None,
                   "unscaled_cue_sha256": RC.digest(place(plain[d], a)) if on else None}
            if any(want[h] != v for h, v in now.items()):
                raise GateError(f"{r['seed']}{r['side']} {d} {a}: cue, scale, food or displacement differs from the freeze")
        kept.append({"cues": cues, "displacement": disp})
    return kept


def capture(op, inv, arrays, kept, frozen_rows, prior, stream, folder):
    """750 arrivals and meals, once. Every row is flushed to stream as it is obtained; each state's
    densities are written once. A mismatch stops before that arrival."""
    fz = {tuple(r[k] for k in SC.IDENT): r for r in frozen_rows}
    side_file = stream.with_suffix(".controls.jsonl")
    if stream.exists() or side_file.exists() or folder.exists():
        raise GateError("an output of an earlier capture exists; refusing to overwrite")
    rows, files, phase = [], {}, "opening outputs"
    with open(stream, "x") as sf, open(side_file, "x") as cf:
        def put(f, rec):
            f.write(json.dumps(rec, sort_keys=True) + "\n")
            f.flush()
        try:
            folder.mkdir(parents=True)
            for i, (r, (A, G, F)) in enumerate(zip(inv, arrays)):
                name = f"{r['seed']}{r['side']}"
                k, kept[i] = kept[i], None
                food, stack = RC.digest(F), np.empty((25, 128, 128), dtype="<f8")
                for j, (d, a) in enumerate(SC.state_arms(r["seed"])):
                    phase = f"check before arrival, {name} {d} {a}"
                    want, cue, z = fz[(r["seed"], r["side"], d, a)], k["cues"][j], k["displacement"][j]
                    row = {**{h: r[h] for h in STATE}, "donor": d, "arm": a, "food_sha256": food,
                           **{h: want[h] for h in ("gain", "scale", "donor_food_sha256", "features_sha256", "unscaled_cue_sha256")},
                           "cue_sha256": None if cue is None else RC.digest(cue), "displacement_sha256": RC.digest(z)}
                    if any(row[h] != want[h] for h in SC.SHARED):
                        raise GateError(f"{name} {d} {a}: differs from the freeze")
                    phase = f"arrival and meal, {name} {d} {a}"
                    meal, stack[j] = BM.eat(op, A, op.arrive(A, G, z[0], z[1])[0], F)
                    rows.append({**row, **meal})
                    put(sf, rows[-1])
                phase = f"saving densities, {name}"
                with open(folder / f"{name}.npy", "xb") as f:
                    np.save(f, stack, allow_pickle=False)
                    f.flush()
                    os.fsync(f.fileno())
                os.fsync(sf.fileno())
                files[f"{name}.npy"] = hashlib.sha256((folder / f"{name}.npy").read_bytes()).hexdigest()
                if RR.state_digest(A, G, F) != r["state_sha256"]:
                    raise GateError("inputs changed during measurement")
            phase = "gates"
            known = [{"seed": q["seed"], "side": q["side"],
                      "fraction_abs": abs(q["fraction"] - prior[(q["seed"], q["side"])]["fraction"]),
                      "arrival_identical": q["arrival_sha256"] == prior[(q["seed"], q["side"])]["arrival_sha256"]}
                     for q in rows if q["arm"] == "blind"]
            stored = {n: SC.arrival_digests(folder / n) for n in files}
            gates = {
                "rows_complete": [tuple(q[n] for n in SC.IDENT) for q in rows] == SC.KEYS,
                "rows_equal_frozen_identities": all(q[h] == fz[tuple(q[n] for n in SC.IDENT)][h] for q in rows for h in SC.SHARED),
                "finite": all(bool(np.isfinite(q[n])) for q in rows for n in SC.NUMBERS),
                "positive_denominator": all(q["food_total"] > 0 for q in rows),
                "fractions_in_unit_interval": all(0 <= q["fraction"] <= 1 for q in rows),
                "no_negative_density": all(q["min_density"] >= 0 for q in rows),
                "combined_mass_conserved": all(q["mass_drift"] < TOL for q in rows),
                "arrival_mass_conserved": all(q["arrival_drift"] < TOL for q in rows),
                "packing_plus_overlap_equals_meal": all(abs(q["packing"] + q["overlap"] - q["fraction"]) <= TOL for q in rows),
                "known_blind_reproduced": len(known) == len(prior) > 0 and all(
                    c["fraction_abs"] <= TOL and c["arrival_identical"] for c in known),
                "stored_densities_equal_rows": len(stored) == len(inv) and all(
                    stored[f"{r['seed']}{r['side']}.npy"] == [q["arrival_sha256"] for q in rows if (
                        q["seed"], q["side"]) == (r["seed"], r["side"])] for r in inv)}
            put(cf, {"complete": True, "rows": len(rows), "known_blind": known, "failed": [n for n, v in gates.items() if not v]})
        except BaseException as e:
            put(cf, {"failed_phase": phase, "error": f"{type(e).__name__}: {e}", "rows": len(rows)})
            raise
    return rows, gates, {"known_blind": known, "arrival_files_sha256": files}


# ------------------------------- release guards -------------------------------
def source_hashes() -> dict:
    return {f: hashlib.sha256((ROOT / f).read_bytes()).hexdigest() for f in SOURCES}


def base_gates() -> dict:
    changed = RC.git(ROOT, "diff", "--name-only", BASE, "--", ".", ":(exclude)study/scaled_donor")
    pins = {f"pinned {f}": hashlib.sha256((ROOT / f).read_bytes()).hexdigest() == v for f, v in PINS.items()}
    then = SC.load_pinned("frozen")["source_sha256"]
    return {"everything_else_equals_base": changed == "", **pins, **RC.base_gates(),
            "unscaled_study_sources_unchanged": all(
                hashlib.sha256((ROOT / f).read_bytes()).hexdigest() == v for f, v in then.items())}


def unscaled_rows() -> dict:
    return {tuple(r[k] for k in SC.IDENT): r for r in SC.load_pinned("raw")["rows"]}


def design_record(op) -> dict:
    return {**DM.design_record(op), "scale": "fsum(recipient food) / fsum(donor food), one per directed pair",
            "gross_need": SC.GROSS_NEED, "net_need": SC.NET_NEED}


def setting_gates(op, inv, foods) -> dict:
    """Same settings, inputs, food values, package versions, backend and core as the unscaled study."""
    fz, raw = SC.load_pinned("frozen"), SC.load_pinned("raw")
    now = TF.jax_provenance(op.env["jax"])
    return {"settings_equal_unscaled": json.loads(json.dumps(DM.design_record(op))) == fz["design"],
            "inputs_equal_unscaled": inv == fz["inputs"],
            "software_and_core_equal_unscaled": now == fz["provenance"] == raw["provenance"],
            "food_values_equal_unscaled": [{k: f[k] for k in g} for f, g in zip(foods, fz["foods"])] == fz["foods"]}


def at_freeze(sha, stream):
    """Frozen record and gates, only at the exact freeze commit with a clean tree and no outcome."""
    DM.no_outputs([OUT, ARRIVALS, SC.SCORE, HERE / "REPORT.md", stream, stream.with_suffix(".controls.jsonl")])
    blob = RC.release_guard(ROOT, sha, FROZEN_REL, OUT, stream)
    frozen = json.loads(blob)
    gates = {"clean_tree_at_freeze_commit": True, **base_gates(),
             "freeze_commit_adds_only_forecasts":
                 RC.git(ROOT, "diff", "--name-only", frozen["protocol_commit"], sha) == FROZEN_REL
                 and RC.git(ROOT, "rev-parse", f"{sha}^") == frozen["protocol_commit"],
             "sources_equal_frozen": source_hashes() == frozen["source_sha256"]}
    RC.require(gates)
    return blob, frozen, gates


def row_gates(rows) -> dict:
    return {**DM.prior_gates(rows, DM.prior_blind()), **unscaled_gates(rows, unscaled_rows())}


# ------------------------------- modes -------------------------------
def freeze() -> int:
    t0, path = time.time(), ROOT / FROZEN_REL
    DM.no_outputs([path, OUT, ARRIVALS, SC.SCORE])
    DM.clean()
    gates = base_gates()
    RC.require(gates)
    inv, arrays = RC.inventory()
    op = RC.build_operator()
    gates.update(RC.config_gates(op))
    RC.require(gates)
    rows, foods, checks = prepare(op, inv, arrays)
    gates.update({**forecast_gates(rows, checks), **row_gates(rows), **setting_gates(op, inv, foods)})
    gates["rows_complete"] = [tuple(r[k] for k in SC.IDENT) for r in rows] == SC.KEYS
    RC.require(gates)
    RC.write_new(path, {"schema": "scaled-donor-frozen/1", "rows": rows, "foods": foods, "checks": checks,
                        "inputs": inv, "design": design_record(op), "gates": gates,
                        "source_sha256": source_hashes(), "protocol_commit": RC.git(ROOT, "rev-parse", "HEAD"),
                        "base_commit": BASE, "provenance": TF.jax_provenance(op.env["jax"]),
                        "units": "fractions of the food present before the meal"})
    log("frozen rows", len(rows), "gates", len(gates), "wall", round(time.time() - t0, 1), "cpu", round(time.process_time(), 1))
    return 0


def prepare_cache(sha, cache) -> int:
    t0 = time.time()
    DM.outside(cache, suffix="")
    DM.no_outputs([cache])
    blob, frozen, gates = at_freeze(sha, cache.with_suffix(".jsonl"))
    inv, arrays = RC.inventory()
    op = RC.build_operator()
    gates.update(RC.config_gates(op))
    cache.mkdir(parents=True)
    rows, foods, checks = prepare(op, inv, arrays, cache)
    gates.update({**forecast_gates(rows, checks), **row_gates(rows), **setting_gates(op, inv, foods),
                  "inputs_equal_frozen": inv == frozen["inputs"],
                  "design_equals_frozen": json.loads(json.dumps(design_record(op))) == frozen["design"],
                  "forecasts_recomputed_bit_identical": rows == frozen["rows"],
                  "food_comparison_recomputed_bit_identical": foods == frozen["foods"],
                  "checks_recomputed_bit_identical": checks == frozen["checks"]})
    RC.require(gates)
    RC.write_new(cache / "manifest.json", {
        "freeze_commit": sha, "predictions_sha256": hashlib.sha256(blob).hexdigest(), "gates": gates,
        "features_sha256": [r["features_sha256"] for r in rows], "source_sha256": source_hashes(),
        "provenance": TF.jax_provenance(op.env["jax"])})
    log("prepared rows", len(rows), "gates", len(gates), "wall", round(time.time() - t0, 1), "cpu", round(time.process_time(), 1))
    return 0


def measure(sha, cache, stream) -> int:
    t0 = time.time()
    DM.outside(stream)
    DM.outside(cache, suffix="")
    blob, frozen, gates = at_freeze(sha, stream)
    man, psha = json.loads((cache / "manifest.json").read_text()), hashlib.sha256(blob).hexdigest()
    gates.update({f"prepared: {k}": v for k, v in man["gates"].items()})
    gates.update({"prepared_for_this_freeze": (man["freeze_commit"], man["predictions_sha256"]) == (sha, psha),
                  "prepared_with_these_sources": man["source_sha256"] == frozen["source_sha256"],
                  "prepared_features_equal_frozen": man["features_sha256"] == [r["features_sha256"] for r in frozen["rows"]]})
    RC.require(gates)
    inv, arrays = RC.inventory()
    op = RC.build_operator()
    gates.update(RC.config_gates(op))
    gates.update({"inputs_equal_frozen": inv == frozen["inputs"],
                  "design_equals_frozen": json.loads(json.dumps(design_record(op))) == frozen["design"],
                  "same_software_as_prepared": TF.jax_provenance(op.env["jax"]) == man["provenance"],
                  **row_gates(frozen["rows"]), **setting_gates(op, inv, frozen["foods"])})
    RC.require(gates)
    kept = load_cache(inv, arrays, frozen["rows"], cache)
    gates["stored_displacements_and_cues_equal_frozen"] = len(kept) == 30
    DM.time_budget(time.time() - t0, time.process_time())
    log("gates before the first arrival passed", round(time.time() - t0, 1), "s")
    rows, more, extra = capture(op, inv, arrays, kept, frozen["rows"], DM.prior_blind(), stream, ARRIVALS)
    gates.update(more)
    RC.write_new(OUT, {"schema": "scaled-donor-raw/1", "rows": rows, "gates": gates, **extra,
                       "freeze_commit": sha, "predictions_sha256": psha, "provenance": TF.jax_provenance(op.env["jax"]),
                       "units": "fractions of the food present before the meal", "wall_seconds": time.time() - t0})
    log("rows", len(rows), "failed gates", [k for k, v in gates.items() if not v], "wall",
        round(time.time() - t0, 1), "cpu", round(time.process_time(), 1))
    return 0 if all(gates.values()) else 2


def main(argv) -> int:
    if argv == ["--freeze"]:
        return freeze()
    if len(argv) == 4 and argv[0] == "--prepare" and argv[2] == "--cache":
        return prepare_cache(argv[1], Path(argv[3]))
    if len(argv) == 6 and argv[0] == "--measure" and argv[2] == "--cache" and argv[4] == "--stream":
        return measure(argv[1], Path(argv[3]), Path(argv[5]))
    raise SystemExit(__doc__)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
