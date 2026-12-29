"""End to end checker tests on a short practice run of a made-up outside world (600 steps)."""
import contextlib
import io
import json
import shutil
import tempfile
import unittest
from pathlib import Path

import numpy as np

import check
import replay as R
import rules

T, SEED = 600, 66
TMP = None
CHECKER = None
REAL_ENGINE = R.Engine


class ToyEngine(REAL_ENGINE):
    """Cheap stand-in for the physics: conserves mass and food and reacts to the sensed map.

    These tests exercise the checker's bookkeeping and replay windows. The real step arithmetic is
    tested in test_replay.py.
    """

    def cue(self, sensed):
        return sensed

    def step(self, A, G, F, cue):
        moved = A * (20.0 * cue)
        A = A - moved + np.roll(moved, 1, axis=2)
        arrived = float(A.sum())
        total = A.sum(axis=0)
        got = F * 0.05 * total / (1.0 + total) * np.where(total > 0, A / np.where(total > 0, total, 1.0), 0.0)
        loss = 5e-4 * A
        return (A - loss + got, G, F + loss.sum(axis=0) - got.sum(axis=0),
                float(got.sum()), float(loss.sum()), arrived)


def make_start(path):
    rng = np.random.default_rng(3)
    yy, xx = np.meshgrid(np.arange(128), np.arange(128), indexing="ij")
    A = np.zeros((3, 128, 128))
    for c, (y, x) in enumerate(((60, 60), (68, 64), (62, 72))):
        A[c] = 3.0 * np.exp(-((yy - y) ** 2 + (xx - x) ** 2) / (2 * 9.0 ** 2))
    G = np.broadcast_to(rng.normal(0, 1, 9)[:, None, None], (9, 128, 128)).copy()
    F = 0.02 * rng.uniform(0.5, 1.5, (128, 128))
    np.savez(path, A=A, G=G, F=F)
    return A, G, F


def make_copy(engine, copy, M0, A, G, F, B0):
    d, series = {}, {k: [] for k in ("body", "food", "eaten", "decayed")}
    states, frames, eaten, decayed, first = {}, {}, 0.0, 0.0, []
    for s in range(T + 1):
        if s:
            start_food = float(F.sum())
            A, G, F, e, x, _ = engine.step(A, G, F, engine.cue(R.sensor_map_at(copy, M0, s)))
            eaten, decayed = eaten + e, decayed + x
            if s <= 100:
                first.append((e, x, start_food))
        if s % 100 == 0:
            for k, v in zip(series, (A.sum(), F.sum(), eaten, decayed)):
                series[k].append(v)
            eaten = decayed = 0.0
            total = A.sum(axis=0)
            offsets = ((0, 0), R.OFFSETS[copy], (0, 0) if s == 0 else R.step_offset(copy, s))
            for k, o in zip(rules.HELD, offsets):
                d.setdefault(k, []).append(R.rank_corr(total, np.roll(B0, o, axis=(0, 1))))
        if s == 20:
            d["a20"], d["F20"] = A.sum(axis=0), F
        if s in (T - 20, T, 490, 510):
            states[{T - 20: "late", T: "end", 490: "turn_pre", 510: "turn_post"}[s]] = (A, G, F)
        if s in check.frame_times(T):
            frames[s] = A.sum(axis=0).astype(np.float32)
    d.update({k: np.array(v) for k, v in series.items()})
    d.update({k: np.array(d[k]) for k in rules.HELD})
    for name, state in states.items():
        d.update({f"{n}_{name}": v for n, v in zip("AGF", state)})
    d["first_eaten"], d["first_decayed"], d["first_food"] = (np.array(v) for v in zip(*first))
    d["t"] = np.arange(0, T + 1, 100, dtype=np.int64)
    d["turn_t"] = np.int64(500)
    d["frame_t"] = check.frame_times(T)
    d["frames"] = np.stack([frames[s] for s in d["frame_t"].tolist()])
    return d


def setUpModule():
    global TMP, CHECKER
    TMP = Path(tempfile.mkdtemp())
    R.Engine = ToyEngine
    CHECKER = check.Checker(R.ROOT)
    A, G, F = make_start(TMP / "start.npz")
    M0 = R.body_map(A)
    world = TMP / "runs" / str(SEED)
    world.mkdir(parents=True)
    for c in R.COPIES:
        np.savez(world / f"{c}.npz", **make_copy(CHECKER.engine, c, M0, R.start_body(c, A), G, F, A.sum(axis=0)))
    (world / "home.run.json").write_text("ignored")
    meta = {
        "seed": SEED, "group": "outside", "practice": True, "start_file": str(TMP / "start.npz"),
        "steps": T, "slide_period": 500, "max_shift": 32, "copies": list(R.COPIES), "complete": True,
        "start_state_sha256": R.state_digest(A, G, F),
        "start_sha256": {c: R.state_digest(R.start_body(c, A), G, F) for c in R.COPIES},
        "step1_map_sha256": {c: R.digest(R.sensor_map_at(c, M0, 1)) for c in R.COPIES},
        "final_map_sha256": {c: R.digest(np.roll(M0, R.OFFSETS[c], axis=(0, 1))) for c in R.COPIES},
        "source_sha256": {"made/up.py": "0"},
        "machine": dict.fromkeys(("cpu", "python", "numpy", "jax", "jaxlib"), "x"),
        "wall_seconds": dict.fromkeys(R.COPIES, 1.0), "first_meal": dict.fromkeys(R.COPIES, "not applicable"),
        "max_rel_drift": dict.fromkeys(R.COPIES, 0.0),
        "gates": {k: "not applicable" if k in check.PRACTICE_NA else True for k in check.GATES}}
    (world / "meta.json").write_text(json.dumps(meta))


def tearDownModule():
    R.Engine = REAL_ENGINE
    shutil.rmtree(TMP)


def run(*args):
    out = Path(tempfile.mkdtemp(dir=TMP)) / "out.json"
    with contextlib.redirect_stdout(io.StringIO()):
        code = check.main([*map(str, args), "--out", str(out)])
    return code, json.loads(out.read_text()), out


@contextlib.contextmanager
def tampered(copy, change):
    path = TMP / "runs" / str(SEED) / f"{copy}.npz"
    saved = path.read_bytes()
    with np.load(path) as z:
        d = {k: z[k] for k in z.files}
    change(d)
    np.savez(path, **d)
    try:
        yield
    finally:
        path.write_bytes(saved)


def faults():
    return CHECKER.world(TMP / "runs" / str(SEED), SEED)["faults"]


class Practice(unittest.TestCase):
    def test_faithful_run_passes_and_has_no_study_counts(self):
        code, out, _ = run("--runs", TMP / "runs")
        world = out["worlds"][0]
        self.assertEqual((code, world["valid"], world["faults"]), (0, True, []))
        self.assertLessEqual(world["replay"]["straddle"], 1e-9)
        self.assertGreater(world["replay"]["straddle_stuck_min_difference"], 1e-4)
        self.assertGreater(world["replay"]["straddle_early_min_difference"], 1e-4)
        score = out["recomputed_score"]
        self.assertEqual(score["unscored"], [])
        self.assertEqual(score["worlds"][0]["valid"], True)

    def test_stuck_and_early_schedules_are_rejected(self):
        with np.load(TMP / "start.npz") as z:
            M0 = R.body_map(z["A"])
        for stage in (1, 2):
            def change(d):
                got = CHECKER.engine.run("north", M0, d["A_turn_pre"], d["G_turn_pre"], d["F_turn_pre"],
                                         491, 510, stage=stage)
                d["A_turn_post"], d["G_turn_post"], d["F_turn_post"] = got["A"], got["G"], got["F"]

            with tampered("north", change):
                self.assertTrue(any("straddle replay differs" in f for f in faults()))
                self.assertTrue(any("schedule also explains" in f for f in faults()))

    def test_end_state_made_with_the_wrong_map_is_rejected(self):
        with np.load(TMP / "start.npz") as z:
            M0 = R.body_map(z["A"])

        def change(d):
            south = np.roll(M0, R.step_offset("south", T), axis=(0, 1))
            got = CHECKER.engine.run("home", south, d["A_late"], d["G_late"], d["F_late"], T - 19, T)
            d["A_end"], d["F_end"] = got["A"], got["F"]

        with tampered("north", change):
            found = faults()
        self.assertTrue(any("late replay differs" in f for f in found))
        self.assertTrue(any("south map also explains" in f for f in found))

    def test_end_correlation_at_the_wrong_map_position_is_rejected(self):
        with np.load(TMP / "start.npz") as z:
            B0 = z["A"].sum(axis=0)

        def change(d):
            earlier = np.roll(B0, R.offset_at_stage("east", R.stage_at(T) - 1), axis=(0, 1))
            d["held_current"][-1] = R.rank_corr(d["A_end"].sum(axis=0), earlier)

        with tampered("east", change):
            self.assertEqual(faults(), [f"east: held correlations differ at t={T}"])

    def test_incomplete_is_left_out_and_broken_is_invalid(self):
        runs = Path(tempfile.mkdtemp(dir=TMP))
        shutil.copytree(TMP / "runs" / str(SEED), runs / "57")
        shutil.copytree(TMP / "runs" / str(SEED), runs / "58")
        (runs / "58" / "west.npz").unlink()
        meta = json.loads((runs / "57" / "meta.json").read_text())
        meta.update(seed=57, group="pulse")
        (runs / "57" / "meta.json").write_text(json.dumps(meta))
        code, out, part = run("--runs", runs)
        score = out["recomputed_score"]
        self.assertEqual((code, out["incomplete"]), (1, [58]))
        self.assertEqual(score["worlds"], [{"seed": 57, "group": "pulse", "valid": False}])
        self.assertEqual(score["values"], [{"seed": 57, "copies": None}])
        self.assertEqual(score["unscored"], [56, *range(58, 66)])

        _, _, other = run("--runs", TMP / "runs")
        _, merged, _ = run("--merge", part, other)
        theirs = TMP / "theirs.json"
        theirs.write_text(json.dumps(merged["recomputed_score"]))
        code, again, _ = run("--merge", other, part, "--score", theirs)
        self.assertEqual([w["seed"] for w in again["worlds"]], [57, 66])
        self.assertTrue(again["score_comparison"]["match"])
        wrong = json.loads(theirs.read_text())
        wrong["values"][1]["copies"]["home"]["left"] += 1.0
        theirs.write_text(json.dumps(wrong))
        code, bad, _ = run("--merge", other, part, "--score", theirs)
        self.assertEqual((code, bad["score_comparison"]["differences"]), (1, 1))

    def test_outside_directory_and_seed_filter(self):
        empty = Path(tempfile.mkdtemp(dir=TMP))
        code, out, _ = run("--runs", empty, "--outside", TMP / "runs", "--seeds", "56-60")
        self.assertEqual((code, out["worlds"]), (0, []))


if __name__ == "__main__":
    unittest.main()