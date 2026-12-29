"""Independent check of loop body map run directories.

    python -B check.py --runs DIR [--seeds 101-103] [--practice] [--score score.json] --out out.json
    python -B check.py --merge part1.json part2.json [--score score.json] --out out.json

The exit status is 0 only if every requested world is complete and valid and a supplied score agrees.
"""
import argparse
import json
import math
import sys
from pathlib import Path

import numpy as np

import replay as R
import rules

SCHEMA = "loop-body-map-check/1"
STATE_TOL, GENOME_TOL, BODY_FLOOR = 1e-9, 5e-8, 1e-4
SAVED_TOL, DRIFT_TOL = 1e-10, 1e-10
CONTROL = {"maturation": 1e-4, "early": 1e-3, "straddle": 1e-3, "late": 1e-2}
STATE_PAIRS = ("early20", "t1_pre", "t1_post", "arr_pre", "arr_post", "pre20", "end")
SERIES = ("body", "food", "max_a", "corr_H", "corr_N", "corr_NE", "corr_E", "corr_sched")


class Missing(Exception):
    pass


def state_keys(tag):
    return (f"A_{tag}", f"G_{tag}", f"F_{tag}")


def copy_keys():
    keys = {"t", "frame_t", "frames", "B_w1", "B_w2", "B_w3", "B_w4", *SERIES}
    for tag in STATE_PAIRS:
        keys.update(("A_end", "G_end", "F_end") if tag == "end" else state_keys(tag))
    return keys


def read_npz(path):
    if not path.is_file():
        raise Missing(path.name)
    with np.load(path, allow_pickle=False) as z:
        return {k: z[k] for k in z.files}


def read_json(path):
    if not path.is_file():
        raise Missing(path.name)
    return json.loads(path.read_text())


def close(a, b, tol=SAVED_TOL):
    return math.isclose(float(a), float(b), rel_tol=tol, abs_tol=tol)


class World:
    def __init__(self, engine, plan, practice):
        self.engine, self.plan, self.practice = engine, plan, practice
        self.failures, self.replays, self.controls, self.notes = [], {}, {}, []

    def need(self, ok, message):
        if not ok:
            self.failures.append(message)

    def state(self, data, tag, size, label):
        out = tuple(data[k] for k in state_keys(tag))
        for a, shape in zip(out, ((3, size, size), (9, size, size), (size, size))):
            self.need(a.dtype == np.float64 and a.shape == shape, f"{label} {tag}: bad array")
            self.need(bool(np.isfinite(a).all()), f"{label} {tag}: not finite")
        self.need(out[0].min() >= 0.0 and out[2].min() >= 0.0, f"{label} {tag}: negative density")
        return out

    def match(self, name, got, want):
        dA = float(np.max(np.abs(got[0] - want[0])))
        dF = float(np.max(np.abs(got[2] - want[2])))
        body = (want[0] > BODY_FLOOR).any(axis=0)
        dG = float(np.max(np.abs(got[1] - want[1])[:, body])) if body.any() else 0.0
        self.replays[name] = {"A": dA, "G": dG, "F": dF}
        self.need(dA <= STATE_TOL and dF <= STATE_TOL and dG <= GENOME_TOL,
                  f"replay {name} differs: A {dA:.3g} G {dG:.3g} F {dF:.3g}")

    def control(self, name, kind, got, want):
        diff = float(np.max(np.abs(got[0] - want[0])))
        met = diff >= CONTROL[kind]
        self.controls[name] = {"diff": diff, "threshold": CONTROL[kind], "met": bool(met)}
        # Practice creatures are barely matured: there a control only has to be told apart.
        self.need(met or (self.practice and diff > STATE_TOL),
                  f"control {name} is not told apart: {diff:.3g}")

    def run(self, state, M0, senses):
        return self.engine.run(state, M0, senses)


def check_start(w, seed, root, size):
    start = read_npz(root / "start.npz")
    meta = read_json(root / "start.meta.json")
    w.need(set(start) == {"A", "G", "F", *state_keys("pre20")}, "start.npz keys")
    state = tuple(start[k] for k in ("A", "G", "F"))
    A, G, F = state
    for a, shape in zip(state, ((3, size, size), (9, size, size), (size, size))):
        w.need(a.dtype == np.float64 and a.shape == shape, "start: bad array")
        w.need(bool(np.isfinite(a).all()), "start: not finite")
    pre = w.state(start, "pre20", size, "start")
    w.need(A.sum() > 1.0 and F.sum() > 0.0 and A.min() >= 0.0 and F.min() >= 0.0, "maturation gate")
    w.need(meta["seed"] == seed and meta["group"] == R.group_of(seed), "start.meta seed or group")
    w.need(meta["mature_steps"] == w.plan.mature_steps, "start.meta mature_steps")
    w.need(meta["start_state_sha256"] == R.digest(A, G, F), "start state digest")
    w.need(len(str(meta["initial_state_sha256"])) == 64, "initial state digest format")
    w.need(close(meta["body_0"], A.sum()) and close(meta["food_0"], F.sum()), "start totals")
    w.need(0.0 <= meta["max_rel_drift"] <= DRIFT_TOL, "maturation drift")
    total = A.sum() + F.sum()
    w.need(abs(pre[0].sum() + pre[2].sum() - total) <= DRIFT_TOL * total, "maturation conservation")
    return state, pre, meta


def check_copy_record(w, copy, data, run, seed, B0, A_start, F0, size):
    plan = w.plan
    missing = sorted(copy_keys() - set(data))
    extra = sorted(set(data) - copy_keys())
    if missing or extra:
        raise ValueError(f"{copy}.npz keys: missing {missing} extra {extra}")
    t = np.arange(0, plan.steps + 1, plan.sample_every)
    frame_t = np.arange(0, plan.steps + 1, plan.frame_every)
    w.need(data["t"].dtype == np.int64 and np.array_equal(data["t"], t), f"{copy}: t")
    w.need(data["frame_t"].dtype == np.int64 and np.array_equal(data["frame_t"], frame_t),
           f"{copy}: frame_t")
    for k in SERIES:
        w.need(data[k].dtype == np.float64 and data[k].shape == t.shape
               and bool(np.isfinite(data[k]).all()), f"{copy}: series {k}")
    w.need(data["frames"].dtype == np.float32 and data["frames"].shape == (len(frame_t), size, size),
           f"{copy}: frames")
    for i in range(1, 5):
        B = data[f"B_w{i}"]
        w.need(B.dtype == np.float64 and B.shape == (size, size) and bool(np.isfinite(B).all())
               and B.min() >= 0.0, f"{copy}: B_w{i}")
    if w.failures:
        raise ValueError("saved arrays are malformed")
    states = {tag: w.state(data, tag, size, copy) for tag in STATE_PAIRS}

    total = A_start.sum() + F0.sum()
    drift = float(np.max(np.abs(data["body"] + data["food"] - total))) / total
    w.need(drift <= DRIFT_TOL, f"{copy}: series drift {drift:.3g}")
    for tag, st in states.items():
        w.need(abs(st[0].sum() + st[2].sum() - total) <= DRIFT_TOL * total, f"{copy}: {tag} drift")
    w.need(data["body"].min() >= 0.0 and data["food"].min() >= 0.0 and data["max_a"].min() >= 0.0,
           f"{copy}: negative series")

    end = states["end"]
    bodies = {0: A_start.sum(axis=0), plan.steps: end[0].sum(axis=0)}
    bodies.update({plan.waypoint(i): data[f"B_w{i}"] for i in range(1, 5)})
    corners = R.corners(plan.leg_cells)
    for step, B in bodies.items():
        if step % plan.frame_every == 0:
            w.need(np.array_equal(data["frames"][step // plan.frame_every], B.astype(np.float32)),
                   f"{copy}: frame at {step}")
        if step % plan.sample_every:
            continue
        k = step // plan.sample_every
        w.need(close(data["body"][k], B.sum()), f"{copy}: body at {step}")
        for name, off in corners.items():
            w.need(close(data["corr_" + name][k], rules.rank_corr(B, R.shifted(B0, off))),
                   f"{copy}: corr_{name} at {step}")
        sched = R.shifted(B0, R.offset(copy, step, plan))
        w.need(close(data["corr_sched"][k], rules.rank_corr(B, sched)), f"{copy}: corr_sched at {step}")
    for step, A, F in ((0, A_start, F0), (plan.steps, end[0], end[2])):
        k = step // plan.sample_every
        w.need(close(data["food"][k], F.sum()), f"{copy}: food at {step}")
        w.need(close(data["max_a"][k], A.max()) or close(data["max_a"][k], A.sum(axis=0).max()),
               f"{copy}: max_a at {step}")

    w.need((run["seed"], run["copy"]) == (seed, copy), f"{copy}.run.json identity")
    for key in ("steps", "leg_cells", "step_interval", "hold_steps"):
        w.need(run[key] == getattr(plan, key), f"{copy}.run.json {key}")
    w.need(0.0 <= run["max_rel_drift"] <= DRIFT_TOL, f"{copy}: reported drift")
    w.need(math.isfinite(run["wall_s"]) and run["wall_s"] >= 0.0, f"{copy}: wall_s")
    w.need(run["end_state_sha256"] == R.digest(*end), f"{copy}: end state digest")
    return states


def replay_copy(w, copy, data, states, state0, M0):
    plan = w.plan
    T1, arrive = plan.waypoint(1), plan.waypoint(4) - plan.step_interval
    early = w.run(state0, M0, R.senses(copy, 1, 20, plan))
    w.match(f"{copy}.early", early, states["early20"])
    if copy == "cw":
        for name, off in (("home_map", (0, 0)), ("east_map", (0, 1))):
            w.control(f"cw.early_{name}", "early", w.run(state0, M0, [off] * 20), states["early20"])
    if copy == "food":
        w.control("food.early_frozen_map", "early", w.run(state0, M0, [(0, 0)] * 20),
                  states["early20"])
    if copy in R.LOOPS:
        for name, pre, post, turn in (("turn1", "t1_pre", "t1_post", T1),
                                      ("arrival", "arr_pre", "arr_post", arrive)):
            sched = R.senses(copy, turn - 9, turn + 10, plan)
            half = w.run(states[pre], M0, sched[:10])
            w.match(f"{copy}.{name}", w.run(half, M0, sched[10:]), states[post])
            if name == "turn1":
                diff = float(np.max(np.abs(half[0].sum(axis=0) - data["B_w1"])))
                w.need(diff <= STATE_TOL, f"{copy}: B_w1 differs from replay {diff:.3g}")
            for label, off in (("stuck", sched[0]), ("early", sched[-1])):
                w.control(f"{copy}.{name}_{label}", "straddle",
                          w.run(states[pre], M0, [off] * 20), states[post])
    late = w.run(states["pre20"], M0, R.senses(copy, plan.steps - 19, plan.steps, plan))
    w.match(f"{copy}.late", late, states["end"])
    if copy in R.LOOPS:
        w.control(f"{copy}.late_wrong_map", "late",
                  w.run(states["pre20"], M0, [(0, plan.leg_cells)] * 20), states["end"])


def check_world(seed, runs, engine, plan, practice, size=128):
    """One world: {seed, status, failures, replays, controls, notes, score}."""
    w = World(engine, plan, practice)
    root = Path(runs) / str(seed)
    out = {"seed": seed, "status": "invalid", "failures": w.failures, "replays": w.replays,
           "controls": w.controls, "notes": w.notes, "score": None}
    try:
        names = ["start.npz", "start.meta.json", "meta.json"]
        names += [f"{c}{ext}" for c in R.COPIES for ext in (".npz", ".run.json")]
        absent = [n for n in names if not (root / n).is_file()]
        if absent:
            raise Missing(", ".join(absent))
        state0, pre, smeta = check_start(w, seed, root, size)
        A0, G0, F0 = state0
        B0 = A0.sum(axis=0)
        M0 = R.fixed_body_mirror(A0)
        w.need(M0.min() >= 0.012 and M0.max() <= 0.021, "map range")
        w.need(abs(M0.sum() - 0.0165 * size * size) <= 1e-9, "map sum")

        matured = w.run(pre, M0, [None] * 20)
        w.match("maturation", matured, state0)
        w.control("maturation_frozen_map", "maturation", w.run(pre, M0, [(0, 0)] * 20), state0)

        meta = read_json(root / "meta.json")
        machine = smeta["machine"]
        w.need(all(isinstance(machine.get(k), str) for k in ("cpu", "python", "jax", "numpy")),
               "machine record")
        w.need(meta["machine"] == machine, "meta.json machine")
        w.need(meta["seed"] == seed and meta["group"] == R.group_of(seed), "meta.json seed or group")
        for key in ("mature_steps", "steps", "leg_cells", "step_interval", "hold_steps"):
            w.need(meta[key] == getattr(plan, key), f"meta.json {key}")
        w.need(meta["start_state_sha256"] == R.digest(*state0), "meta.json start digest")
        w.need(meta["m0_sha256"] == R.digest(M0), "meta.json map digest")
        w.need(len(meta["copies"]) == 5, "meta.json copies")

        kept = {}
        for copy in R.COPIES:
            data = read_npz(root / f"{copy}.npz")
            run = read_json(root / f"{copy}.run.json")
            w.need(run["machine"] == machine, f"{copy}: machine differs")
            A_start = R.start_body(copy, A0)
            states = check_copy_record(w, copy, data, run, seed, B0, A_start, F0, size)
            replay_copy(w, copy, data, states, (A_start, G0, F0), M0)
            kept[copy] = {"B_w1": data["B_w1"], "B_w2": data["B_w2"], "B_w3": data["B_w3"],
                          "B_end": states["end"][0].sum(axis=0), "t": data["t"],
                          "food": data["food"], "corr_sched": data["corr_sched"]}
        if not w.failures:
            out["score"] = rules.score_world(seed, B0, kept, plan)
            out["status"] = "valid"
    except Missing as e:
        out["status"] = "incomplete"
        w.failures.append(f"missing files: {e}")
    except Exception as e:  # a malformed record makes the world invalid, never silently skipped
        w.failures.append(f"{type(e).__name__}: {e}")
    return out


def parse_seeds(spec):
    seeds = set()
    for part in spec.split(","):
        lo, _, hi = part.partition("-")
        seeds.update(range(int(lo), int(hi or lo) + 1))
    return sorted(seeds)


def assemble(entries, practice, expected, supplied=None):
    entries = sorted(entries, key=lambda e: e["seed"])
    invalid = [e["seed"] for e in entries if e["status"] == "invalid"]
    valid = [e["score"] for e in entries if e["status"] == "valid"]
    done = {e["seed"] for e in entries if e["status"] != "incomplete"}
    incomplete = sorted(set(expected) - done)
    score = rules.study_score(valid, practice, invalid, incomplete)
    comparison = {"supplied": supplied is not None, "agrees": None, "scope": None, "differences": []}
    if supplied is not None:
        seen = {e["seed"] for e in entries}
        if set(expected) <= seen:
            diffs, comparison["scope"] = rules.compare(score, supplied), "full"
        else:
            # A part run can only speak for its own worlds; --merge compares the whole score.
            theirs = {x["seed"]: x for x in supplied.get("worlds", [])}
            diffs, comparison["scope"] = [], "worlds"
            for x in score["worlds"]:
                if x["seed"] in theirs:
                    diffs += rules.compare(x, theirs[x["seed"]], f"score.worlds[{x['seed']}]")
                else:
                    diffs.append(f"score.worlds: seed {x['seed']} missing in supplied")
        comparison.update(agrees=not diffs, differences=diffs[:200], difference_count=len(diffs))
    return {"schema": SCHEMA, "practice": practice, "expected_seeds": sorted(expected),
            "invalid_seeds": sorted(invalid), "incomplete_seeds": incomplete,
            "worlds": entries, "score": score, "score_comparison": comparison,
            "numpy": np.__version__}


def merge(parts, supplied=None):
    if any(p.get("schema") != SCHEMA for p in parts):
        raise ValueError("not a check output")
    if len({p["practice"] for p in parts}) != 1:
        raise ValueError("parts mix practice and real runs")
    entries = [e for p in parts for e in p["worlds"]]
    if len({e["seed"] for e in entries}) != len(entries):
        raise ValueError("parts overlap")
    practice = parts[0]["practice"]
    expected = ({s for p in parts for s in p["expected_seeds"]} if practice else set(R.TEST_SEEDS))
    return assemble(entries, practice, expected, supplied)


def main(argv):
    p = argparse.ArgumentParser(description=__doc__)
    source = p.add_mutually_exclusive_group(required=True)
    source.add_argument("--runs")
    source.add_argument("--merge", nargs="+")
    p.add_argument("--seeds")
    p.add_argument("--practice", action="store_true")
    p.add_argument("--score")
    p.add_argument("--out", required=True)
    a = p.parse_args(argv)
    if Path(a.out).exists():
        p.error("--out already exists")
    supplied = json.loads(Path(a.score).read_text()) if a.score else None
    if a.merge:
        if a.seeds or a.practice:
            p.error("--merge takes its seeds and mode from the parts")
        result = merge([json.loads(Path(f).read_text()) for f in a.merge], supplied)
    else:
        plan = R.PRACTICE if a.practice else R.REAL
        expected = [R.PRACTICE_SEED] if a.practice else list(R.TEST_SEEDS)
        seeds = parse_seeds(a.seeds) if a.seeds else expected
        if not a.practice and not set(seeds) <= set(R.TEST_SEEDS):
            p.error("real runs cover seeds 101..110 only")
        if a.practice:
            expected = seeds
        engine, entries = R.Engine(), []
        for seed in seeds:
            entries.append(check_world(seed, a.runs, engine, plan, a.practice))
            print(seed, entries[-1]["status"], entries[-1]["failures"][:5], flush=True)
        result = assemble(entries, a.practice, expected, supplied)
    with open(a.out, "x") as f:
        json.dump(result, f, indent=1)
        f.write("\n")
    checked = [e for e in result["worlds"] if e["status"] != "valid"]
    agrees = result["score_comparison"]["agrees"] is not False
    # A part run is judged on the seeds it was asked for.
    unfinished = result["incomplete_seeds"]
    if not a.merge and a.seeds:
        unfinished = [s for s in unfinished if s in parse_seeds(a.seeds)]
    ok = not checked and not unfinished and agrees
    print(f"invalid {result['invalid_seeds']} incomplete {result['incomplete_seeds']} "
          f"score agrees {result['score_comparison']['agrees']}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
