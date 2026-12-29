"""Blind check of gradual body map runs: stored arrays, replays, then the decision rules.

    python -B study/gradual_body_map/independent/check.py --repo . --runs DIR --out NEW.json
        [--score SCORE.json] [--seeds 56-60] [--outside DIR]
    python -B study/gradual_body_map/independent/check.py --merge PART1.json PART2.json --out NEW.json
        [--score SCORE.json]

Exit status is 0 only if every complete world is valid and any supplied score agrees.
"""
import argparse
import hashlib
import json
import math
import os
import sys
from pathlib import Path

import numpy as np

import replay as R
import rules

SCHEMA = "gradual-body-map-check/1"
MOVED_SCORE = "study/moved_body_map/results/score.json"
MANIFEST = "study/gradual_body_map/frozen/manifest.json"
MAP_ARM = {"home": "mirror_H", "north": "mirror_N", "east": "mirror_E", "south": "mirror_S",
           "west": "mirror_W", "twin": "mirror_H"}
GATES = ("archive_and_settings", "manifest", "map_digests", "first_meal", "schedule", "same_machine",
         "finite", "no_negative_density", "mass_conserved", "decayed_equals_rate_times_arrived",
         "books_balanced")
PRACTICE_NA = ("manifest", "map_digests", "first_meal")
STATE = (("A", (3, 128, 128)), ("G", (9, 128, 128)), ("F", (128, 128)))
TOL = 1e-9


def layout(T, extra):
    """Name -> (dtype, shape) of every array one copy file must hold."""
    n, short, f8 = T // 100 + 1, min(100, T), "float64"
    frame_t = frame_times(T)
    out = {k: (f8, (short,)) for k in ("first_eaten", "first_decayed", "first_food")}
    out.update({k: (f8, (n,)) for k in ("body", "food", "eaten", "decayed") + rules.HELD})
    out.update({"a20": (f8, (128, 128)), "F20": (f8, (128, 128)), "t": ("int64", (n,)),
                "frame_t": ("int64", (len(frame_t),)), "frames": ("float32", (len(frame_t), 128, 128))})
    ends = ["end"]
    if extra:
        ends.append("late")
        if R.turn_step(T) is not None:
            out["turn_t"] = ("int64", ())
            ends += ["turn_pre", "turn_post"]
    for end in ends:
        out.update({f"{name}_{end}": (f8, shape) for name, shape in STATE})
    return out


def frame_times(T):
    return np.array(sorted({t for t in (0, 100, 300, 1000, 3000, 5000) if t <= T}
                           | set(range(5000, T + 1, 5000))), dtype=np.int64)


def seed_dirs(path):
    return {int(p.name): p for p in Path(path).iterdir() if p.is_dir() and p.name.isdigit()}


def read_meta(path):
    """(complete, meta). Unreadable metadata is a complete but broken world, not a missing one."""
    if not (path / "meta.json").is_file() or not all((path / f"{c}.npz").is_file() for c in R.COPIES):
        return False, None
    try:
        meta = json.loads((path / "meta.json").read_text())
        return meta.get("complete") is True, meta
    except (ValueError, AttributeError):
        return True, None


class Checker:
    def __init__(self, root):
        self.root = Path(root).resolve()
        self.engine = R.Engine(R.load_constants(self.root))
        self.published = R.published_rows(self.root)

    def world(self, path, seed):
        """Report for one complete world, or None for an incomplete one."""
        complete, meta = read_meta(path)
        if not complete:
            return None
        report = {"seed": seed, "group": R.group_of(seed), "valid": False, "faults": [], "notes": [],
                  "copies": None, "replay": {}}
        try:
            self._world(path, seed, meta, report)
        except Exception as error:                       # a broken record invalidates its world only
            report["faults"].append(f"could not be checked: {type(error).__name__}: {error}")
        report["valid"] = not report["faults"]
        return report

    def _world(self, path, seed, meta, report):
        fault = lambda ok, text: ok or report["faults"].append(text)
        test = seed in R.TEST_SEEDS
        T, practice = meta["steps"], meta["practice"]
        fault(type(T) is int and T >= 100 and T % 100 == 0, "steps is not a positive multiple of 100")
        fault(meta["seed"] == seed and meta["group"] == R.group_of(seed), "seed or group differs")
        fault(practice is (not test), "practice flag does not fit the seed")
        fault((meta["slide_period"], meta["max_shift"]) == (R.SLIDE_PERIOD, R.MAX_SHIFT),
              "schedule constants differ")
        fault(meta["copies"] == list(R.COPIES), "copy list differs")
        if report["faults"]:
            return
        A0, G0, F0 = self._start(seed, meta, fault)
        fault(R.state_digest(A0, G0, F0) == meta["start_state_sha256"], "start state digest differs")
        M0 = R.body_map(A0)
        B0 = A0.sum(axis=0)
        self._meta(seed, meta, T, M0, report, fault)

        extra = seed in (56, 61) or practice
        copies, late_maps = {}, {}
        for c in R.COPIES:
            with np.load(path / f"{c}.npz", allow_pickle=False) as z:
                d = {k: z[k] for k in z.files}
            want = layout(T, extra)
            bad = [k for k, (dtype, shape) in want.items()
                   if k not in d or d[k].dtype != np.dtype(dtype) or d[k].shape != shape]
            fault(not bad, f"{c}: missing or misshapen arrays {bad}")
            if bad:
                continue
            if set(d) - set(want):
                report["notes"].append(f"{c}: unexpected arrays {sorted(set(d) - set(want))}")
            fault(all(np.isfinite(v).all() for v in d.values()), f"{c}: non-finite values")
            fault(np.array_equal(d["t"], np.arange(0, T + 1, 100)), f"{c}: t differs")
            fault(np.array_equal(d["frame_t"], frame_times(T)), f"{c}: frame_t differs")
            if report["faults"] and not np.array_equal(d["t"], np.arange(0, T + 1, 100)):
                continue
            A = R.start_body(c, A0)
            start_sha = meta["start_sha256"].get(c)
            if start_sha not in (R.state_digest(A, G0, F0), R.digest(A)):
                report["notes"].append(f"{c}: start_sha256 matches neither the state nor the body digest")
            self._books(c, d, T, A, F0, B0, fault)
            self._replay(c, d, T, M0, A, G0, F0, extra, report, fault)
            copies[c] = rules.copy_record(d["t"], d["food"], d["first_eaten"], d["first_food"],
                                          d["A_end"], B0, {k: d[k] for k in rules.HELD})
            if c == "home" and test:
                got = float(d["first_eaten"][0] / d["first_food"][0])
                off = abs(got - self.published[(seed, "mirror_H")]["fraction"])
                report["replay"]["first_meal_abs"] = off
                fault(off <= 1e-12, f"home: first meal differs from the published one by {off:.3g}")
        if len(copies) == len(R.COPIES) and all(
                math.isfinite(x) for v in copies.values() for x in v["matches"].values()):
            report["copies"] = copies
        else:
            fault(False, "copy values could not all be computed")

    def _start(self, seed, meta, fault):
        if seed in R.TEST_SEEDS:
            fault(meta["start_file"] is None, "test world names a start file")
            return R.archive_state(self.root, seed)
        path = Path(meta["start_file"])
        return R.load_state((path if path.is_absolute() else self.root / path).read_bytes())

    def _meta(self, seed, meta, T, M0, report, fault):
        test = seed in R.TEST_SEEDS
        gates = meta["gates"]
        fault(set(gates) == set(GATES), "gate names differ")
        for k in GATES:
            want = "not applicable" if not test and k in PRACTICE_NA else True
            got = gates.get(k)
            fault(type(got) is type(want) and got == want, f"recorded gate {k} is {got!r}")
        for c in R.COPIES:
            step1 = R.digest(R.sensor_map_at(c, M0, 1))
            final = R.digest(np.roll(M0, R.OFFSETS[c], axis=(0, 1)))
            fault(meta["step1_map_sha256"][c] == step1, f"{c}: step 1 map digest differs")
            fault(meta["final_map_sha256"][c] == final, f"{c}: final map digest differs")
            if test:
                fault(final == self.published[(seed, MAP_ARM[c])]["cue_sha256"],
                      f"{c}: final map is not the published map")
                if c in ("home", "twin"):
                    fault(step1 == self.published[(seed, "mirror_H")]["cue_sha256"],
                          f"{c}: step 1 map is not the published map")
            if T >= 15501:
                fault(R.digest(R.sensor_map_at(c, M0, T)) == final, f"{c}: map at step T is not final")
            fault(0.0 <= meta["max_rel_drift"][c] <= 1e-10, f"{c}: recorded mass drift too large")
            fault(c in meta["wall_seconds"], f"{c}: no wall time")
            meal = meta["first_meal"][c]
            if test and c == "home":
                fault(isinstance(meal, dict) and meal.get("arm") == "mirror_H"
                      and meal.get("published") == self.published[(seed, "mirror_H")]["fraction"]
                      and abs(meal.get("got", math.inf) - meal["published"]) <= 1e-12,
                      "recorded first meal differs")
            else:
                fault(meal == "not applicable", f"{c}: first_meal should be not applicable")
        fault({"cpu", "python", "numpy", "jax", "jaxlib"} <= set(meta["machine"]), "machine record incomplete")
        self._sources(seed, meta, report, fault)

    def _sources(self, seed, meta, report, fault):
        recorded = meta["source_sha256"]
        fault(isinstance(recorded, dict) and recorded, "no source checksums")
        absent = []
        for rel, sha in recorded.items():
            f = self.root / rel
            if not f.is_file():
                absent.append(rel)
            elif hashlib.sha256(f.read_bytes()).hexdigest() != sha:
                if seed in R.TEST_SEEDS:
                    fault(False, f"source differs from this checkout: {rel}")
                else:
                    report["notes"].append(f"source differs from this checkout: {rel}")
        if absent:
            report["notes"].append(f"sources not in this checkout, not verified: {sorted(absent)}")
        if seed not in R.TEST_SEEDS:
            return
        path = self.root / MANIFEST
        if not path.is_file():
            report["notes"].append("frozen manifest not in this checkout, not verified")
            return

        def listing(node):
            if isinstance(node, dict):
                if "study/gradual_body_map/run_gradual.py" in node:
                    return node
                for child in node.values():
                    if (found := listing(child)) is not None:
                        return found
            return None

        frozen = listing(json.loads(path.read_text()))
        if frozen is None:
            report["notes"].append("frozen manifest layout not recognised, not verified")
        else:
            fault(frozen == recorded, "source checksums differ from the frozen manifest")

    def _books(self, c, d, T, A, F0, B0, fault):
        """Consistency of the stored series with each other and with the stored states."""
        body, food, eaten, decayed = (d[k] for k in ("body", "food", "eaten", "decayed"))
        total = A.sum() + F0.sum()
        ends = [body + food, d["a20"].sum() + d["F20"].sum()]
        ends += [d["A" + k[1:]].sum() + d[k].sum() for k in d if k.startswith("F_")]
        fault(all(np.all(np.abs(x - total) <= 1e-10 * total) for x in ends), f"{c}: mass not conserved")
        fault(min(float(d[k].min()) for k in d if k == "a20" or k[:2] in ("A_", "F_") or k == "F20") >= 0.0,
              f"{c}: negative density")
        fault(np.all(np.abs(np.diff(body) - (eaten - decayed)[1:]) <= TOL * body[:-1])
              and np.all(np.abs(np.diff(food) - (decayed - eaten)[1:]) <= TOL * food[:-1])
              and eaten[0] == 0.0 and decayed[0] == 0.0, f"{c}: books do not balance")
        for got, want in ((body[0], A.sum()), (food[0], F0.sum()), (body[-1], d["A_end"].sum()),
                          (food[-1], d["F_end"].sum())):
            fault(abs(got - want) <= 1e-12 * want, f"{c}: body or food total differs from the state")
        for k in ("eaten", "decayed"):
            fault(abs(math.fsum(d["first_" + k]) - d[k][1]) <= TOL * total,
                  f"{c}: first 100 {k} do not add up to the block")

        def held(total_body, t):
            offset = (0, 0) if t == 0 else R.step_offset(c, t)
            return [R.rank_corr(total_body, np.roll(B0, o, axis=(0, 1)))
                    for o in ((0, 0), R.OFFSETS[c], offset)]

        def agrees(t, total_body):
            i = t // 100
            fault(all(abs(d[k][i] - v) <= TOL for k, v in zip(rules.HELD, held(total_body, t))),
                  f"{c}: held correlations differ at t={t}")

        agrees(0, A.sum(axis=0))
        agrees(T, d["A_end"].sum(axis=0))
        for t, frame in zip(d["frame_t"].tolist(), d["frames"]):
            exact = A if t == 0 else d["A_end"] if t == T else None
            if exact is not None:
                fault(np.max(np.abs(frame - exact.sum(axis=0))) <= 1e-5, f"{c}: frame at t={t} differs")
        # Correlations at other times are not recomputed: the stored frames are single precision, where
        # the near-empty cells underflow to zero and their ranks are lost.

    def _replay(self, c, d, T, M0, A, G0, F0, extra, report, fault):
        def record(name, value):
            report["replay"][name] = max(value, report["replay"].get(name, 0.0))

        def state(stage_name, got, end):
            A_want, G_want, F_want = (d[f"{n}_{end}"] for n in "AGF")
            diffs = (float(np.max(np.abs(got["A"] - A_want))), float(np.max(np.abs(got["F"] - F_want))),
                     R.g_diff_where_channel_body(got["G"], G_want, A_want))
            record(stage_name, max(diffs))
            record(stage_name + "_G_full_grid_info", float(np.max(np.abs(got["G"] - G_want))))
            fault(all(x <= TOL for x in diffs), f"{c}: {stage_name} replay differs (A, F, G) {diffs}")

        def differs(got, end):
            return float(np.max(np.abs(got["A"] - d[f"A_{end}"])))

        n = min(20, T)
        out = self.engine.run(c, M0, A, G0, F0, 1, n)
        diffs = [float(np.max(np.abs(x - y))) for x, y in (
            (out["A"].sum(axis=0), d["a20"]), (out["F"], d["F20"]),
            *((out[k], d[k][:n]) for k in ("first_eaten", "first_decayed", "first_food")))]
        record("early", max(diffs))
        fault(all(x <= TOL for x in diffs), f"{c}: early replay differs {diffs}")
        if not extra:
            return

        turn = R.turn_step(T)
        if turn is not None:
            fault(int(d["turn_t"]) == turn, f"{c}: turn_t differs")
            pre = d["A_turn_pre"], d["G_turn_pre"], d["F_turn_pre"]
            state("straddle", self.engine.run(c, M0, *pre, turn - 9, turn + 10), "turn_post")
            if c in R.DIRS:
                for name, stage in (("stuck", R.stage_at(turn)), ("early", R.stage_at(turn + 1))):
                    gap = differs(self.engine.run(c, M0, *pre, turn - 9, turn + 10, stage=stage), "turn_post")
                    key = f"straddle_{name}_min_difference"
                    report["replay"][key] = min(gap, report["replay"].get(key, math.inf))
                    fault(gap > 1e-4, f"{c}: a {name} schedule also explains the straddle ({gap:.3g})")

        late = d["A_late"], d["G_late"], d["F_late"]
        state("late", self.engine.run(c, M0, *late, T - 19, T), "end")
        wrong = {"north": "south", "east": "west"}.get(c)
        if wrong:
            other = np.roll(M0, R.step_offset(wrong, T), axis=(0, 1))
            gap = differs(self.engine.run("home", other, *late, T - 19, T), "end")
            report["replay"][f"{c}_wrong_map_difference"] = gap
            fault(gap > 1e-4, f"{c}: the {wrong} map also explains the end state ({gap:.3g})")


def write_new(path, obj):
    with open(path, "x") as f:
        json.dump(obj, f, indent=1, sort_keys=True, allow_nan=False)
        f.write("\n")
        f.flush()
        os.fsync(f.fileno())


def finish(worlds, root, score_path, out, extra):
    raw = (Path(root) / MOVED_SCORE).read_bytes()
    moved_sha = hashlib.sha256(raw).hexdigest()
    if extra.setdefault("moved_score_sha256", moved_sha) != moved_sha:
        raise SystemExit("the parts were scored against a different sudden-jump score")
    worlds.sort(key=lambda w: w["seed"])
    score = rules.evaluate(worlds, json.loads(raw))
    comparison = None
    if score_path:
        theirs = Path(score_path).read_bytes()
        comparison = {**rules.compare(score, json.loads(theirs)),
                      "score_sha256": hashlib.sha256(theirs).hexdigest()}
    write_new(out, {"schema": SCHEMA, **extra, "worlds": worlds, "recomputed_score": score,
                    "score_comparison": comparison})
    invalid = [w["seed"] for w in worlds if not w["valid"]]
    print(f"worlds {len(worlds)} invalid {invalid} unscored {score['unscored']} "
          f"score match {None if comparison is None else comparison['match']}")
    return 0 if not invalid and (comparison is None or comparison["match"]) else 1


def main(argv):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--repo", default=str(R.ROOT))
    p.add_argument("--runs")
    p.add_argument("--outside")
    p.add_argument("--seeds")
    p.add_argument("--merge", nargs="+")
    p.add_argument("--score")
    p.add_argument("--out", required=True)
    a = p.parse_args(argv)
    if bool(a.runs) == bool(a.merge):
        p.error("give exactly one of --runs or --merge")
    if Path(a.out).exists():
        p.error("--out already exists")

    if a.merge:
        parts = [json.loads(Path(f).read_text()) for f in a.merge]
        if any(x["schema"] != SCHEMA for x in parts):
            raise SystemExit("not a checker part")
        if len({(x["moved_score_sha256"], x["constants_sha256"]) for x in parts}) != 1:
            raise SystemExit("parts used different inputs")
        worlds = [w for x in parts for w in x["worlds"]]
        if len({w["seed"] for w in worlds}) != len(worlds):
            raise SystemExit("a seed appears in more than one part")
        done = {w["seed"] for w in worlds}
        extra = {"moved_score_sha256": parts[0]["moved_score_sha256"],
                 "constants_sha256": parts[0]["constants_sha256"],
                 "incomplete": sorted({s for x in parts for s in x["incomplete"]} - done)}
        return finish(worlds, a.repo, a.score, a.out, extra)

    found = seed_dirs(a.runs)
    if a.outside:
        more = seed_dirs(a.outside)
        if set(more) & (set(found) | set(R.TEST_SEEDS)):
            raise SystemExit("--outside may only add new seeds that are not test seeds")
        found.update(more)
    if a.seeds:
        lo, _, hi = a.seeds.partition("-")
        found = {s: f for s, f in found.items() if int(lo) <= s <= int(hi or lo)}
    checker = Checker(a.repo)
    worlds, incomplete = [], []
    for seed in sorted(found):
        report = checker.world(found[seed], seed)
        if report is None:
            incomplete.append(seed)
        else:
            worlds.append(report)
            print(f"seed {seed} valid {report['valid']} {report['faults'][:4]}", flush=True)
    return finish(worlds, a.repo, a.score, a.out,
                  {"constants_sha256": R.CONSTANTS_SHA256, "incomplete": incomplete})


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
