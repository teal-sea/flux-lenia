"""Donor total study: do borrowed totals alone break the six previously rescued swaps?
(OSCILLIS, 30 saved states, one arrival and one meal each for 4 donors x 6 arms and blind.)

The food sensor is given the recipient's own sorted food values in its body's density order, all multiplied
by one number: the donor's food total over the recipient's. Body, genome, edible food and controller are the
recipient's own. A donor enters only through that number. Design, gates and rules: PROTOCOL.md.

    python -B study/donor_total/run_total.py --freeze                              # frozen/predictions.json
    python -B study/donor_total/run_total.py --prepare SHA --cache DIR             # no outcomes
    python -B study/donor_total/run_total.py --measure SHA --cache DIR --stream F  # results/

--freeze and --prepare compute displacements and forecasts only; arrival, meal, step, rollout and diffusion
raise. --prepare repeats the whole forecast at the freeze commit, requires bit equality and stores the
displacements in DIR, a new directory outside the repository. --measure repeats the identity, source, scale
and cue checks, compares every stored displacement with its frozen hash, and only then moves bodies, once.
F is a new .jsonl file outside the repository, one line per row as it is obtained; the completion or failure
record goes to F with the suffix .controls.jsonl.
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import math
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


SC = _load("donor_total_score", HERE / "score.py")
SR = _load("scaled_donor_runner", ROOT / "study/scaled_donor/run_scaled.py")     # preceding study, unchanged
DM, BM, RC, RR, TF, GateError, log = SR.DM, SR.BM, SR.RC, SR.RR, SR.TF, SR.GateError, SR.log

BASE = "be63c0b2fbcedbbdbdce18224eac1afb586e030d"
FROZEN_REL = "study/donor_total/frozen/predictions.json"
OUT, ARRIVALS = HERE / "results/raw.json", HERE / "results/arrivals"
PINS = {**SR.PINS, **{str(p.relative_to(ROOT)): sha for p, sha in SC.SCALED.values()}}
SOURCES = tuple(sorted({"study/donor_total/" + f for f in (
    "PROTOCOL.md", "run_total.py", "score.py", "test_run_total.py", "test_score.py", "rehearse.py")}
    | set(PINS) | set(SR.SOURCES)))
TOL, STATE, IDENT = 1e-12, SR.STATE, SC.IDENT
place, total, capture = SR.place, SR.total, SR.capture       # roll, exact sum, one-time arrival loop


# ------------------------------- cues -------------------------------
def scale_of(donor_food, recipient_food) -> float:
    """Donor total over recipient total, divided once. Not the reciprocal of an earlier rounded ratio."""
    s = total(donor_food) / total(recipient_food)
    if not (math.isfinite(s) and s > 0):
        raise GateError("the food totals give no positive finite scale")
    return s


def own_map(A, F):
    """The recipient's own sorted food values in its body's density order, densest gets least; ties refused."""
    return DM.rank_cue(A, F)


def total_cue(A, F, scale):
    """The own map times one number. The donor's food is not an argument."""
    return scale * own_map(A, F)


def second_recipe(arm, A, F, scale):
    """The same map from ranks and index arithmetic, multiplied before the values are sorted."""
    return DM.second_recipe(arm, A, F * scale)


def donor_totals(inv, arrays, i) -> dict:
    """For each of the four donors, ascending: (scale, hash of its original food map). Nothing else is kept."""
    return {d: (scale_of(D, arrays[i][2]), RC.digest(D)) for d, D in DM.donor_foods(inv, arrays, i).items()}


# ------------------------------- sensing and forecast -------------------------------
def sense_state(op, A, G, F, donors) -> list[dict]:
    """25 records in file order. F is the recipient's food; only its sorted values are used here."""
    plain, recs = own_map(A, F), []
    for d, (s, sha) in donors.items():
        base = total_cue(A, F, s)
        for arm in SC.ARMS:
            recs.append(dict(BM.sense(op, A, G, f"total_{arm}", place(base, arm)), donor=d, arm=arm, scale=s,
                             donor_food_sha256=sha, unscaled_cue_sha256=RC.digest(place(plain, arm))))
    recs.append(dict(BM.sense(op, A, G, "blind", None), donor=None, donor_food_sha256=None, scale=None,
                     unscaled_cue_sha256=None))
    return recs


def check_state(op, r, A, G, F, donors, food_totals, recs) -> dict:
    by = {(q["donor"], q["arm"]): q for q in recs}
    cues = recs[:-1]
    same = lambda q, m: q["cue_sha256"] == RC.digest(m) and np.array_equal(q["cue"], m)
    ok = lambda fn: all(bool(fn(q, q["scale"])) for q in cues)
    chk = {"seed": r["seed"], "side": r["side"],
           "feature_mean_shift_abs": max(float(np.abs(by[(d, c)]["feature_mean"] - by[(d, "H")]["feature_mean"]).max())
                                         for d in donors for c in SC.DIRS),
           "cues_match_second_recipe": ok(lambda q, s: same(q, second_recipe(q["arm"], A, F, s))),
           "cue_is_own_map_times_scale": ok(lambda q, s: same(q, s * place(own_map(A, F), q["arm"]))),
           "donor_values_preserved": ok(lambda q, s: np.array_equal(np.sort(q["cue"], axis=None), s * np.sort(F, axis=None))),
           "scales_positive_and_finite": all(math.isfinite(s) and s > 0 for s, _ in donors.values()),
           "cues_nonnegative": ok(lambda q, s: q["cue"].min() >= 0),
           "scaled_total_relative": max(abs(total(q["cue"]) / food_totals[q["donor"]] - 1) for q in cues),
           "inputs_unchanged": RR.state_digest(A, G, F) == r["state_sha256"]}
    if r["seed"] == 51:          # ordinary sensing path, food argument replaced by the cue
        gap = lambda q, cue, cfg: max(float(np.abs(x - y).max()) for x, y in zip(
            op.env["flows"](A, G, cue, cfg), q["displacement"]))
        chk["native_path_abs"] = {f"{d}_{c}": gap(q, q["cue"], op.cfg) for (d, c), q in by.items() if c in RC.OFFSETS}
        chk["blind_any_cue_abs"] = max(gap(recs[-1], by[(d, c)]["cue"], op.off_cfg) for d in donors for c in ("H", "N"))
    return chk


def food_table(r, F, foods, donors) -> list[dict]:
    own, out = np.sort(F, axis=None), []
    for d, D in foods.items():
        s = donors[d][0]
        out.append({"seed": r["seed"], "side": r["side"], "donor": d, "donor_mean": float(np.mean(D)),
                    "recipient_mean": float(np.mean(F)), "sorted_gap": float(np.mean(np.abs(np.sort(D, axis=None) - own))),
                    "donor_total": total(D), "recipient_total": total(F), "scale": s,
                    "own_gap": float(np.mean(np.abs(s * own - own))), "scaled_total_error": abs(total(s * own) / total(D) - 1)})
    return out


def prepare(op, inv, arrays, cache=None, only=None):
    """Forecast rows, food comparison and checks before any arrival. With cache, each state's displacements
    are written there as {seed}{side}.npy, shape (25, 2, 3, 128, 128)."""
    rows, foods_out, checks = [], [], []
    with RC.forecast_only(op):
        for i in (range(len(inv)) if only is None else only):
            r, (A, G, F) = inv[i], arrays[i]
            foods, donors = DM.donor_foods(inv, arrays, i), donor_totals(inv, arrays, i)
            recs = sense_state(op, A, G, F, donors)
            rows += [dict({k: r[k] for k in STATE}, **c) for c in SR.forecast_state(op, A, F, recs)]
            checks.append(check_state(op, r, A, G, F, donors, {d: total(D) for d, D in foods.items()}, recs))
            foods_out += food_table(r, F, foods, donors)
            if cache is not None:
                with open(cache / f"{r['seed']}{r['side']}.npy", "xb") as f:
                    np.save(f, np.stack([np.stack(q["displacement"]) for q in recs]), allow_pickle=False)
    return rows, foods_out, checks


def forecast_gates(rows, checks) -> dict:
    g = DM.forecast_gates(rows, checks)
    g["own_values_preserved"] = g.pop("donor_values_preserved")
    return {**g, **{k: all(c[k] for c in checks) for k in ("cue_is_own_map_times_scale", "scales_positive_and_finite", "cues_nonnegative")},
            "scaled_total_equals_donor_total": all(c["scaled_total_relative"] < TOL for c in checks)}


def earlier_gates(rows, own, dd, do) -> dict:
    """Every row against the matched rows of the three earlier cells. own: (seed, side, arm) of body_mirror;
    dd, do: (seed, side, donor, arm)."""
    key = lambda r: tuple(r[k] for k in IDENT)
    oo = lambda r: own[(r["seed"], r["side"], "blind" if r["arm"] == "blind" else f"hist_{r['arm']}")]
    three = lambda r: (oo(r), dd[key(r)], do[key(r)])
    return {"matched_own_value_identities": all(r[h] == oo(r)[h] for r in rows for h in ("state_sha256", "food_sha256", "gain")),
            "own_maps_before_scaling_equal_record": all(r["unscaled_cue_sha256"] == oo(r)["cue_sha256"] for r in rows),
            "matched_donor_cells_identities": all(r[h] == t[key(r)][h] for r in rows for t in (dd, do) for h in SC.SD.MATCHED),
            "blind_motion_equals_three_records": all(r["displacement_sha256"] == q["displacement_sha256"]
                                                     for r in rows if r["arm"] == "blind" for q in three(r)),
            "three_blind_records_agree": all(q[h] == oo(r)[h] for r in rows if r["arm"] == "blind"
                                             for q in three(r) for h in ("arrival_sha256", "fraction", "food_total"))}


# ------------------------------- stored motion -------------------------------
def load_cache(inv, arrays, frozen_rows, cache, full=None):
    """Everything the arrivals will use, held in memory and compared with the freeze: scales and cues
    rebuilt from the inputs, displacements read back. Raises before anything is moved."""
    fz = {tuple(r[k] for k in IDENT): r for r in frozen_rows}
    kept = []
    for i, r in enumerate(inv):
        A, G, F = arrays[i]
        if RR.state_digest(A, G, F) != r["state_sha256"]:
            raise GateError("inputs differ from the checked ones")
        donors, plain, food = donor_totals(full or inv, arrays, i), own_map(A, F), RC.digest(F)
        base = {d: total_cue(A, F, s) for d, (s, _) in donors.items()}
        disp = np.load(cache / f"{r['seed']}{r['side']}.npy", allow_pickle=False)
        arms = SC.state_arms(r["seed"])
        if disp.shape != (len(arms), 2, 3, 128, 128) or disp.dtype.str != "<f8":
            raise GateError("stored displacements have the wrong layout")
        cues = [None if a == "blind" else place(base[d], a) for d, a in arms]
        for (d, a), cue, z in zip(arms, cues, disp):
            want, on = fz[(r["seed"], r["side"], d, a)], d is not None
            now = {"cue_sha256": RC.digest(cue) if on else None, "displacement_sha256": RC.digest(z), "food_sha256": food,
                   "donor_food_sha256": donors[d][1] if on else None, "scale": donors[d][0] if on else None,
                   "unscaled_cue_sha256": RC.digest(place(plain, a)) if on else None, "state_sha256": r["state_sha256"]}
            if any(want[h] != v for h, v in now.items()):
                raise GateError(f"{r['seed']}{r['side']} {d} {a}: cue, scale, food or displacement differs from the freeze")
        kept.append({"cues": cues, "displacement": disp})
    return kept


# ------------------------------- release guards -------------------------------
def source_hashes() -> dict:
    return {f: hashlib.sha256((ROOT / f).read_bytes()).hexdigest() for f in SOURCES}


def base_gates() -> dict:
    changed = RC.git(ROOT, "diff", "--name-only", BASE, "--", ".", ":(exclude)study/donor_total")
    sha = lambda f: hashlib.sha256((ROOT / f).read_bytes()).hexdigest()
    records = {"unscaled": SC.SD.load_pinned("frozen"), "scaled": SC.load_scaled("frozen")}
    return {"everything_else_equals_base": changed == "", **{f"pinned {f}": sha(f) == v for f, v in PINS.items()}, **RC.base_gates(),
            **{f"{n}_study_sources_unchanged": all(sha(f) == v for f, v in d["source_sha256"].items()) for n, d in records.items()}}


def design_record(op) -> dict:
    return {**DM.design_record(op), "scale": "fsum(donor food) / fsum(recipient food), one per directed pair",
            "profile": "sorted recipient food, densest cell gets least", "targets": [list(t) for t in SC.TARGETS]}


def setting_gates(op, inv, foods) -> dict:
    """Same settings, inputs, totals, package versions, backend and core as the scaled donor study."""
    fz, raw = SC.load_scaled("frozen"), SC.load_scaled("raw")
    now = TF.jax_provenance(op.env["jax"])
    ks = ("seed", "side", "donor", "donor_mean", "recipient_mean", "sorted_gap", "donor_total", "recipient_total")
    return {"settings_equal_scaled": json.loads(json.dumps(SR.design_record(op))) == fz["design"],
            "inputs_equal_scaled": inv == fz["inputs"],
            "software_and_core_equal_scaled": now == fz["provenance"] == raw["provenance"],
            "food_values_equal_scaled": [[f[k] for k in ks] for f in foods] == [[f[k] for k in ks] for f in fz["foods"]]}


def row_gates(rows) -> dict:
    own = {(r["seed"], r["side"], r["arm"]): r for r in SC.load_prior()}
    dd, do = ({tuple(r[k] for k in IDENT): r for r in t["raw"]} for t in SC.load_cells())
    return {**DM.prior_gates(rows, DM.prior_blind()), **earlier_gates(rows, own, dd, do)}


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


# ------------------------------- modes -------------------------------
def done(what, rows, gates, t0) -> None:
    log(what, len(rows), "gates", len(gates), "failed", [k for k, v in gates.items() if not v],
        "wall", round(time.time() - t0, 1), "cpu", round(time.process_time(), 1))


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
    gates["rows_complete"] = [tuple(r[k] for k in IDENT) for r in rows] == SC.KEYS
    RC.require(gates)
    RC.write_new(path, {"schema": "donor-total-frozen/1", "rows": rows, "foods": foods, "checks": checks,
                        "inputs": inv, "design": design_record(op), "gates": gates,
                        "source_sha256": source_hashes(), "protocol_commit": RC.git(ROOT, "rev-parse", "HEAD"),
                        "base_commit": BASE, "provenance": TF.jax_provenance(op.env["jax"]),
                        "units": "fractions of the food present before the meal"})
    done("frozen rows", rows, gates, t0)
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
        "features_sha256": [r["features_sha256"] for r in rows], "displacement_sha256": [r["displacement_sha256"] for r in rows],
        "source_sha256": source_hashes(), "provenance": TF.jax_provenance(op.env["jax"])})
    done("prepared rows", rows, gates, t0)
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
                  **{f"prepared_{h}_equal_frozen": man[h] == [r[h] for r in frozen["rows"]] for h in ("features_sha256", "displacement_sha256")}})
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
    RC.write_new(OUT, {"schema": "donor-total-raw/1", "rows": rows, "gates": gates, **extra,
                       "freeze_commit": sha, "predictions_sha256": psha, "provenance": TF.jax_provenance(op.env["jax"]),
                       "units": "fractions of the food present before the meal", "wall_seconds": time.time() - t0})
    done("rows", rows, gates, t0)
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
