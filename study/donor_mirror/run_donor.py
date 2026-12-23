"""Donor mirror study: does the body-ordered food cue need this seed's own food values?
(OSCILLIS, 30 saved states, one arrival and one meal each for 4 donors x 6 arms and blind.)

In every arm the body, genome, edible food and controller are the recipient's own. Only the map given to
the food sensor changes. Design, gates and rules: PROTOCOL.md.

    python -B study/donor_mirror/run_donor.py --freeze                              # frozen/predictions.json
    python -B study/donor_mirror/run_donor.py --prepare SHA --cache DIR             # no outcomes
    python -B study/donor_mirror/run_donor.py --measure SHA --cache DIR --stream F  # results/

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


SC = _load("donor_mirror_score", HERE / "score.py")
BM = _load("body_mirror_runner", ROOT / "study/body_mirror/run_mirror.py")     # earlier machinery, unchanged
RC, RR, TF, GateError, log = BM.RC, BM.RR, BM.TF, BM.GateError, BM.log

BASE = "fe95bd504e6b7857ad97c48f8140fac8547885c4"
FROZEN_REL = "study/donor_mirror/frozen/predictions.json"
OUT, ARRIVALS = HERE / "results/raw.json", HERE / "results/arrivals"
PRIOR = "study/body_mirror/results/raw.json"
PINS = {PRIOR: SC.PRIOR_SHA256,
        "study/body_mirror/frozen/predictions.json":
            "5c1575f9ad71fcbec52b8fb0c390ac2adceaeb5ed606425f98c760b01c1e057e",
        "study/cue_accuracy/run_cue.py":
            "193c49451c9b6d00d41ff5a64f71acdd98a49291869dc0209279967f36a9f172",
        RC.IDENTITIES: "66740c5ebb2563c10f9dc11e36c3248f8f9ebe258bde84a3d059cf2382c6e2c8"}
SOURCES = tuple(sorted({"study/donor_mirror/" + f for f in (
    "PROTOCOL.md", "run_donor.py", "score.py", "test_run_donor.py", "test_score.py", "rehearse.py")}
    | set(PINS) | set(BM.SOURCES)))
N, TOL = 128 * 128, 1e-12
START_BY = 70          # seconds of wall or CPU time after which --measure refuses the first arrival
HASHES = ("donor_food_sha256", "cue_sha256", "features_sha256", "displacement_sha256")
IDENT = ("seed", "side", "state_sha256")


# ------------------------------- cues -------------------------------
def rank_cue(A, donor_food):
    """The donor's sorted food values laid out in this body's density order, densest gets least."""
    a = np.asarray(A, dtype=np.float64).sum(axis=0)
    if a.size != N or np.unique(a).size != N:
        raise GateError("body densities are not all distinct")
    order = np.argsort(a.ravel(order="C"), kind="stable")
    cue = np.empty(a.shape, dtype=np.float64)
    cue.ravel()[order] = np.sort(donor_food.ravel(order="C"), kind="stable")[::-1]
    return cue


def place(cue, arm):
    return RC.shift(cue, "H" if arm == "mean" else arm)


def second_recipe(arm, A, donor_food):
    """The same map from ranks and index arithmetic (the earlier study's separate recipe)."""
    return BM.recipe(f"hist_{arm}", A, donor_food)


def donor_foods(inv, arrays, i) -> dict:
    """Food maps of the four other seeds of this group at the same side, ascending seed."""
    at = {(r["seed"], r["side"]): j for j, r in enumerate(inv)}
    return {d: arrays[at[(d, inv[i]["side"])]][2] for d in SC.donors_of(inv[i]["seed"])}


# ------------------------------- sensing and forecast -------------------------------
def sense_state(op, A, G, foods) -> list[dict]:
    """25 records in file order. The recipient's food is not an argument."""
    recs = []
    for d, food in foods.items():
        base, sha = rank_cue(A, food), RC.digest(food)
        for arm in SC.ARMS:
            recs.append(dict(BM.sense(op, A, G, f"donor_{arm}", place(base, arm)), donor=d, arm=arm,
                             donor_food_sha256=sha))
    recs.append(dict(BM.sense(op, A, G, "blind", None), donor=None, donor_food_sha256=None))
    return recs


def forecast_state(op, A, F, recs) -> list[dict]:
    """TF.forecast against blind: weights from the recipient's food and starting body."""
    a = np.asarray(A, np.float64).sum(0)
    w, food, total = F * TF.dh(a, op.food.uptake, op.food.threshold), RC.digest(F), float(F.sum())
    pull = [RC.pull(w, A, RC.bilinear_plan(r["displacement"])) for r in recs]
    corr = lambda x, y: float(np.corrcoef(x.ravel(), y.ravel())[0, 1])
    out = []
    for r, on in zip(recs, pull):
        spatial = r["arm"] in RC.OFFSETS
        out.append({"donor": r["donor"], "arm": r["arm"], "gain": r["gain"], "food_sha256": food,
                    **{h: r[h] for h in HASHES}, "pred": (on - pull[-1]) / total,
                    "cue_body_correlation": corr(r["cue"], a) if spatial else None,
                    "cue_food_correlation": corr(r["cue"], F) if spatial else None,
                    "max_displacement": float(np.max(np.hypot(*r["displacement"])))})
    return out


def check_state(op, r, A, G, F, foods, recs) -> dict:
    by = {(q["donor"], q["arm"]): q for q in recs}
    same = lambda q, m: q["cue_sha256"] == RC.digest(m) and np.array_equal(q["cue"], m)
    chk = {"seed": r["seed"], "side": r["side"],
           "feature_mean_shift_abs": max(float(np.abs(by[(d, c)]["feature_mean"] - by[(d, "H")]["feature_mean"]).max())
                                         for d in foods for c in SC.DIRS),
           "cues_match_second_recipe": all(same(q, second_recipe(q["arm"], A, foods[q["donor"]])) for q in recs[:-1]),
           "donor_values_preserved": all(np.array_equal(np.sort(q["cue"], axis=None), np.sort(foods[q["donor"]], axis=None))
                                         for q in recs[:-1]),
           "inputs_unchanged": RR.state_digest(A, G, F) == r["state_sha256"]}
    if r["seed"] == 51:          # ordinary sensing path, food argument replaced by the cue
        gap = lambda q, cue, cfg: max(float(np.abs(x - y).max()) for x, y in zip(
            op.env["flows"](A, G, cue, cfg), q["displacement"]))
        chk["native_path_abs"] = {f"{d}_{c}": gap(q, q["cue"], op.cfg) for (d, c), q in by.items() if c in RC.OFFSETS}
        chk["blind_any_cue_abs"] = max(gap(recs[-1], by[(d, c)]["cue"], op.off_cfg) for d in foods for c in ("H", "N"))
    return chk


def prepare(op, inv, arrays, cache=None, only=None):
    """Forecast rows, donor food comparison and checks before any arrival. With cache, each state's
    displacements are written there as {seed}{side}.npy, shape (25, 2, 3, 128, 128)."""
    rows, foods_out, checks = [], [], []
    with RC.forecast_only(op):
        for i in (range(len(inv)) if only is None else only):
            r, (A, G, F) = inv[i], arrays[i]
            foods = donor_foods(inv, arrays, i)
            recs = sense_state(op, A, G, foods)
            rows += [dict({k: r[k] for k in IDENT}, **c) for c in forecast_state(op, A, F, recs)]
            checks.append(check_state(op, r, A, G, F, foods, recs))
            own = np.sort(F, axis=None)
            foods_out += [{"seed": r["seed"], "side": r["side"], "donor": d, "donor_mean": float(np.mean(D)),
                           "recipient_mean": float(np.mean(F)),
                           "sorted_gap": float(np.mean(np.abs(np.sort(D, axis=None) - own)))} for d, D in foods.items()]
            if cache is not None:
                with open(cache / f"{r['seed']}{r['side']}.npy", "xb") as f:
                    np.save(f, np.stack([np.stack(q["displacement"]) for q in recs]), allow_pickle=False)
    return rows, foods_out, checks


def forecast_gates(rows, checks) -> dict:
    seen = [c for c in checks if c["seed"] == 51]
    return {"feature_means_ignore_position": all(c["feature_mean_shift_abs"] <= TOL for c in checks),
            "cues_match_second_recipe": all(c["cues_match_second_recipe"] for c in checks),
            "donor_values_preserved": all(c["donor_values_preserved"] for c in checks),
            "inputs_unchanged_by_forecast": all(c["inputs_unchanged"] for c in checks),
            "native_path_equals_split_path": len(seen) == 2 and all(
                len(c["native_path_abs"]) == 20 and max(c["native_path_abs"].values()) <= TOL for c in seen),
            "blind_motion_ignores_cue": len(seen) == 2 and all(c["blind_any_cue_abs"] <= TOL for c in seen),
            "gain_10_or_0_blind": all(r["gain"] == (0.0 if r["arm"] == "blind" else 10.0) for r in rows)}


def prior_gates(rows, prior) -> dict:
    """Identities against the earlier record of the same states."""
    at = lambda r: prior[(r["seed"], r["side"])]
    return {"states_and_food_equal_earlier_record": all(
                r[h] == at(r)[h] for r in rows for h in ("state_sha256", "food_sha256")),
            "donor_food_is_the_assigned_original": all(
                r["donor_food_sha256"] == prior[(r["donor"], r["side"])]["food_sha256"]
                for r in rows if r["arm"] != "blind"),
            "blind_motion_equals_earlier_record": all(
                r["displacement_sha256"] == at(r)["displacement_sha256"] for r in rows if r["arm"] == "blind")}


# ------------------------------- measurement -------------------------------
def load_cache(inv, arrays, frozen_rows, cache, full=None):
    """Everything the arrivals will use, held in memory and compared with the freeze: cues rebuilt from
    the inputs, displacements read back. Raises before anything is moved."""
    fz = {(r["seed"], r["side"], r["donor"], r["arm"]): r for r in frozen_rows}
    kept = []
    for i, r in enumerate(inv):
        A, G, F = arrays[i]
        if RR.state_digest(A, G, F) != r["state_sha256"]:
            raise GateError("inputs differ from the checked ones")
        foods = donor_foods(full or inv, arrays, i)
        base = {d: rank_cue(A, D) for d, D in foods.items()}
        disp = np.load(cache / f"{r['seed']}{r['side']}.npy", allow_pickle=False)
        arms = SC.state_arms(r["seed"])
        if disp.shape != (len(arms), 2, 3, 128, 128) or disp.dtype.str != "<f8":
            raise GateError("stored displacements have the wrong layout")
        cues = [None if a == "blind" else place(base[d], a) for d, a in arms]
        for (d, a), cue, z in zip(arms, cues, disp):
            want = fz[(r["seed"], r["side"], d, a)]
            now = {"cue_sha256": None if cue is None else RC.digest(cue), "displacement_sha256": RC.digest(z),
                   "donor_food_sha256": None if d is None else RC.digest(foods[d]), "food_sha256": RC.digest(F)}
            if any(want[h] != v for h, v in now.items()):
                raise GateError(f"{r['seed']}{r['side']} {d} {a}: cue, food or displacement differs from the freeze")
        kept.append({"cues": cues, "displacement": disp})
    return kept


def capture(op, inv, arrays, kept, frozen_rows, prior, stream, folder):
    """750 arrivals and meals, once. Every row is flushed to stream as it is obtained; each state's
    densities are written once. A mismatch stops before that arrival."""
    fz = {(r["seed"], r["side"], r["donor"], r["arm"]): r for r in frozen_rows}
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
                    row = {**{h: r[h] for h in IDENT}, "donor": d, "arm": a, "gain": want["gain"], "food_sha256": food,
                           "donor_food_sha256": want["donor_food_sha256"],
                           "cue_sha256": None if cue is None else RC.digest(cue),
                           "features_sha256": want["features_sha256"], "displacement_sha256": RC.digest(z)}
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
                "rows_equal_frozen_identities": all(q[h] == fz[tuple(q[n] for n in SC.IDENT)][h]
                                                    for q in rows for h in SC.SHARED),
                "finite": all(bool(np.isfinite(q[n])) for q in rows for n in SC.NUMBERS),
                "positive_denominator": all(q["food_total"] > 0 for q in rows),
                "fractions_in_unit_interval": all(0 <= q["fraction"] <= 1 for q in rows),
                "no_negative_density": all(q["min_density"] >= 0 for q in rows),
                "combined_mass_conserved": all(q["mass_drift"] < TOL for q in rows),
                "arrival_mass_conserved": all(q["arrival_drift"] < TOL for q in rows),
                "packing_plus_overlap_equals_meal": all(
                    abs(q["packing"] + q["overlap"] - q["fraction"]) <= TOL for q in rows),
                "known_blind_reproduced": len(known) == len(prior) > 0 and all(
                    c["fraction_abs"] <= TOL and c["arrival_identical"] for c in known),
                "stored_densities_equal_rows": len(stored) == len(inv) and all(
                    stored[f"{r['seed']}{r['side']}.npy"] == [q["arrival_sha256"] for q in rows if (
                        q["seed"], q["side"]) == (r["seed"], r["side"])] for r in inv)}
            put(cf, {"complete": True, "rows": len(rows), "known_blind": known,
                     "failed": [n for n, v in gates.items() if not v]})
        except BaseException as e:
            put(cf, {"failed_phase": phase, "error": f"{type(e).__name__}: {e}", "rows": len(rows)})
            raise
    return rows, gates, {"known_blind": known, "arrival_files_sha256": files}


# ------------------------------- release guards -------------------------------
def base_gates() -> dict:
    changed = RC.git(ROOT, "diff", "--name-only", BASE, "--", ".", ":(exclude)study/donor_mirror")
    pins = {f"pinned {f}": hashlib.sha256((ROOT / f).read_bytes()).hexdigest() == v for f, v in PINS.items()}
    return {"everything_else_equals_base": changed == "", **pins, **RC.base_gates()}


def prior_blind() -> dict:
    return {(q["seed"], q["side"]): q for q in SC.load_prior() if q["arm"] == "blind"}


def source_hashes() -> dict:
    return {f: hashlib.sha256((ROOT / f).read_bytes()).hexdigest() for f in SOURCES}


def design_record(op) -> dict:
    return {**{k: v for k, v in RC.design_record(op).items() if k in (
                "cfg", "food", "blind_gain", "species", "readout_seed", "offsets")},
            "arms": list(SC.ARMS), "donors": {str(s): list(SC.donors_of(s)) for s in SC.SEEDS},
            "practical_floor": SC.P, "deadband": SC.EPS, "need_donors": SC.NEED_DONORS,
            "agreement": [SC.BS.NEED, SC.BS.NEED_GROUP], "tolerance": TOL}


def no_outputs(paths) -> None:
    found = [p.name for p in paths if p.exists()]
    if found:
        raise GateError(f"earlier output exists, refusing to overwrite: {found}")


def outside(path, suffix=".jsonl") -> None:
    if path.resolve().is_relative_to(ROOT) or path.suffix != suffix:
        raise GateError(f"{path.name}: must be outside the repository, suffix {suffix!r}")


def time_budget(wall, cpu) -> None:
    """The process may be stopped at 145 CPU or 150 wall seconds. Refuse to start the arrivals late."""
    if max(wall, cpu) > START_BY:
        raise GateError(f"too late to start the arrivals safely: wall {wall:.0f} s, cpu {cpu:.0f} s")


def clean() -> None:
    if RC.git(ROOT, "status", "--porcelain", "--untracked-files=all"):
        raise GateError("the working tree is not clean")


def at_freeze(sha, stream):
    """Frozen record and gates, only at the exact freeze commit with a clean tree and no outcome."""
    no_outputs([OUT, ARRIVALS, SC.SCORE, HERE / "REPORT.md", stream, stream.with_suffix(".controls.jsonl")])
    blob = RC.release_guard(ROOT, sha, FROZEN_REL, OUT, stream)
    frozen = json.loads(blob)
    gates = {"clean_tree_at_freeze_commit": True, **base_gates(),
             "freeze_commit_adds_only_forecasts":
                 RC.git(ROOT, "diff", "--name-only", frozen["protocol_commit"], sha) == FROZEN_REL
                 and RC.git(ROOT, "rev-parse", f"{sha}^") == frozen["protocol_commit"],
             "sources_equal_frozen": source_hashes() == frozen["source_sha256"]}
    RC.require(gates)
    return blob, frozen, gates


# ------------------------------- modes -------------------------------
def freeze() -> int:
    t0, path = time.time(), ROOT / FROZEN_REL
    no_outputs([path, OUT, ARRIVALS, SC.SCORE])
    clean()
    gates = base_gates()
    RC.require(gates)
    inv, arrays = RC.inventory()
    op = RC.build_operator()
    gates.update(RC.config_gates(op))
    RC.require(gates)
    rows, foods, checks = prepare(op, inv, arrays)
    gates.update({**forecast_gates(rows, checks), **prior_gates(rows, prior_blind())})
    gates["rows_complete"] = [tuple(r[k] for k in SC.IDENT) for r in rows] == SC.KEYS
    RC.require(gates)
    RC.write_new(path, {"schema": "donor-mirror-frozen/1", "rows": rows, "foods": foods, "checks": checks,
                        "inputs": inv, "design": design_record(op), "gates": gates,
                        "source_sha256": source_hashes(), "protocol_commit": RC.git(ROOT, "rev-parse", "HEAD"),
                        "base_commit": BASE, "provenance": TF.jax_provenance(op.env["jax"]),
                        "units": "fractions of the food present before the meal"})
    log("frozen rows", len(rows), "gates", len(gates), "wall", round(time.time() - t0, 1),
        "cpu", round(time.process_time(), 1))
    return 0


def prepare_cache(sha, cache) -> int:
    t0 = time.time()
    outside(cache, suffix="")
    no_outputs([cache])
    blob, frozen, gates = at_freeze(sha, cache.with_suffix(".jsonl"))
    inv, arrays = RC.inventory()
    op = RC.build_operator()
    gates.update(RC.config_gates(op))
    cache.mkdir(parents=True)
    rows, foods, checks = prepare(op, inv, arrays, cache)
    gates.update({**forecast_gates(rows, checks), **prior_gates(rows, prior_blind())})
    gates.update({"inputs_equal_frozen": inv == frozen["inputs"],
                  "design_equals_frozen": json.loads(json.dumps(design_record(op))) == frozen["design"],
                  "forecasts_recomputed_bit_identical": rows == frozen["rows"],
                  "food_comparison_recomputed_bit_identical": foods == frozen["foods"],
                  "checks_recomputed_bit_identical": checks == frozen["checks"]})
    RC.require(gates)
    RC.write_new(cache / "manifest.json", {
        "freeze_commit": sha, "predictions_sha256": hashlib.sha256(blob).hexdigest(), "gates": gates,
        "features_sha256": [r["features_sha256"] for r in rows], "source_sha256": source_hashes(),
        "provenance": TF.jax_provenance(op.env["jax"])})
    log("prepared rows", len(rows), "gates", len(gates), "wall", round(time.time() - t0, 1),
        "cpu", round(time.process_time(), 1))
    return 0


def measure(sha, cache, stream) -> int:
    t0 = time.time()
    outside(stream)
    outside(cache, suffix="")
    blob, frozen, gates = at_freeze(sha, stream)
    man, psha = json.loads((cache / "manifest.json").read_text()), hashlib.sha256(blob).hexdigest()
    gates.update({f"prepared: {k}": v for k, v in man["gates"].items()})
    gates.update({"prepared_for_this_freeze": (man["freeze_commit"], man["predictions_sha256"]) == (sha, psha),
                  "prepared_with_these_sources": man["source_sha256"] == frozen["source_sha256"],
                  "prepared_features_equal_frozen":
                      man["features_sha256"] == [r["features_sha256"] for r in frozen["rows"]]})
    RC.require(gates)
    inv, arrays = RC.inventory()
    op = RC.build_operator()
    prior = prior_blind()
    gates.update(RC.config_gates(op))
    gates.update({"inputs_equal_frozen": inv == frozen["inputs"],
                  "design_equals_frozen": json.loads(json.dumps(design_record(op))) == frozen["design"],
                  "same_software_as_prepared": TF.jax_provenance(op.env["jax"]) == man["provenance"],
                  **prior_gates(frozen["rows"], prior)})
    RC.require(gates)
    kept = load_cache(inv, arrays, frozen["rows"], cache)
    gates["stored_displacements_and_cues_equal_frozen"] = len(kept) == 30
    time_budget(time.time() - t0, time.process_time())
    log("gates before the first arrival passed", round(time.time() - t0, 1), "s")
    rows, more, extra = capture(op, inv, arrays, kept, frozen["rows"], prior, stream, ARRIVALS)
    gates.update(more)
    RC.write_new(OUT, {"schema": "donor-mirror-raw/1", "rows": rows, "gates": gates, **extra,
                       "freeze_commit": sha, "predictions_sha256": psha,
                       "provenance": TF.jax_provenance(op.env["jax"]),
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
