"""Runner tests. Stepping uses outside worlds only, except the single published first meal of the
home copy."""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import run_gradual as R  # noqa: E402
import score as S  # noqa: E402

OUTSIDE = Path(os.environ.get("OUTSIDE_WORLDS", ""))


def outside(seed):
    with np.load(OUTSIDE / str(seed) / "spatial.npz", allow_pickle=False) as z:
        return tuple(np.array(z[k]) for k in ("A", "G", "F"))


def reference_map(A):
    """NumPy reference of the body map: ties share the mean of the levels they span."""
    a = A.sum(axis=0).ravel()
    s = np.sort(a)
    lo = np.searchsorted(s, a, "left")
    hi = np.searchsorted(s, a, "right")
    levels = np.linspace(0.012, 0.021, a.size)[::-1]
    return (0.5 * (levels[lo] + levels[hi - 1])).reshape(128, 128)


class Schedule(unittest.TestCase):
    def test_stages_offsets_and_turn_step(self):
        for step, stage in ((1, 1), (500, 1), (501, 2), (1000, 2), (15001, 31), (15500, 31),
                            (15501, 32), (50000, 32)):
            self.assertEqual(R.stage_at(step), stage, step)
        self.assertEqual(R.step_offset("north", 501), (-2, 0))
        self.assertEqual(R.step_offset("west", 15501), R.OFFSETS["west"])
        self.assertEqual(R.step_offset("twin", 40000), (0, 0))
        for block in range(500):
            self.assertEqual(R.step_offset("east", 100 * block + 1),
                             R.step_offset("east", 100 * block + 100))
        self.assertEqual([R.turn_step(t) for t in (100, 500, 600, 15500, 15600, 50000)],
                         [None, None, 500, 500, 15500, 15500])

    def test_maps(self):
        M0 = np.arange(128 * 128.0).reshape(128, 128)
        a = M0[5, 7]
        want = {"home": (5, 7), "north": (4, 7), "east": (5, 8), "south": (6, 7), "west": (5, 6),
                "twin": (5, 7)}
        for copy, place in want.items():
            self.assertEqual(R.sensor_map_at(copy, M0, 1)[place], a, copy)
        self.assertEqual(R.final_map("north", M0)[101, 7], a)
        self.assertTrue(np.array_equal(R.sensor_map_at("south", M0, 15501), R.final_map("south", M0)))


class Engine(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.env = R.world_env()
        cls.A, cls.G, cls.F = outside(66)

    def test_step_with_food_as_input_equals_engine_rollout(self):
        import jax.numpy as jnp
        e = self.env
        step = R.compiled_step(e)
        s = (self.A, self.G, self.F)
        for _ in range(30):
            s = step(*s, s[2])[:3]
        want = e.nu.rollout_logged(*map(jnp.asarray, (self.A, self.G, self.F)), e.light, e.p, e.bank,
                                   e.cfg, e.food, 30)[:3]
        for got, ref in zip(s, want):
            ref = np.asarray(ref)
            self.assertLessEqual(np.abs(np.asarray(got) - ref).max(), 1e-12 * np.abs(ref).max())
        self.assertTrue(np.array_equal(R.body_map(e, self.A), reference_map(self.A)))

    def test_slide_straddle_and_late_replay(self):
        """One shifted copy for 600 steps: the stored checkpoints replay exactly with the sliding
        schedule and not with a stuck or an early one."""
        e = self.env
        rec, checks = R.run_copy(e, "east", self.A, self.G, self.F, 600, extra=True)
        self.assertTrue(all(checks["gates"].values()), checks["gates"])
        self.assertEqual((rec["turn_t"].dtype, int(rec["turn_t"])), (np.int64, 500))
        M0 = R.body_map(e, self.A)
        step = R.compiled_step(e)

        def replay(tag, first, stage=None):
            s = tuple(rec[f"{k}_{tag}"] for k in ("A", "G", "F"))
            for i in range(first, first + 20):
                at = i if stage is None else stage
                s = step(*s, R.sensor_map_at("east", M0, at))[:3]
            return [np.asarray(x) for x in s]

        for tag, end, first in (("turn_pre", "turn_post", 491), ("late", "end", 581)):
            got = replay(tag, first)
            body = rec[f"A_{end}"].sum(axis=0) > 1e-6
            self.assertLessEqual(np.abs(got[0] - rec[f"A_{end}"]).max(), 1e-9)
            self.assertLessEqual(np.abs(got[2] - rec[f"F_{end}"]).max(), 1e-9)
            self.assertLessEqual(np.abs(got[1] - rec[f"G_{end}"])[:, body].max(), 1e-9)
        for stage in (500, 501):                       # steps at stage 1 only, at stage 2 only
            alt = replay("turn_pre", 491, stage)[0]
            self.assertGreater(np.abs(alt - rec["A_turn_post"]).max(), 1e-4)

        home, end = self.A.sum(axis=0), rec["A_end"].sum(axis=0)
        self.assertEqual(rec["t"].tolist(), list(range(0, 601, 100)))
        self.assertEqual(rec["held_current"][0], rec["held_home"][0])
        state = tuple(rec[f"{k}_turn_pre"] for k in ("A", "G", "F"))
        for _ in range(10):                             # to step 500, still at 1 cell
            state = step(*state, R.sensor_map_at("east", M0, 500))[:3]
        self.assertEqual(rec["held_current"][5], S.rank_corr(np.asarray(state[0]).sum(axis=0),
                                                             np.roll(home, (0, 1), (0, 1))))
        self.assertEqual(rec["held_current"][-1], S.rank_corr(end, np.roll(home, (0, 2), (0, 1))))
        self.assertEqual(rec["held_target"][-1], S.rank_corr(end, np.roll(home, (0, 32), (0, 1))))

    def test_home_equals_the_sudden_jump_runner(self):
        """Without extra checkpoints home takes the same blocks as the earlier study."""
        import importlib.util
        path = R.ROOT / "study/moved_body_map/run_moved.py"
        if not path.exists():
            self.skipTest("earlier runner not checked out")
        spec = importlib.util.spec_from_file_location("earlier_runner", path)
        old = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(old)
        e = self.env
        rec, _ = R.run_copy(e, "home", self.A, self.G, self.F, 300)
        ref, _ = old.run_copy(e, "home", self.A, self.G, self.F, 300)
        self.assertEqual(set(rec), set(ref) | {"held_current"})
        for k in ref:
            self.assertTrue(np.array_equal(rec[k], ref[k]), k)

    def test_twin_start(self):
        A, G, F = R.start_state("twin", self.A, self.G, self.F)
        z = np.random.default_rng(7).standard_normal((3, 128, 128))
        self.assertTrue(np.array_equal(A, self.A * (1 + 1e-9 * z)))
        self.assertTrue(np.array_equal(G, self.G) and np.array_equal(F, self.F))
        self.assertTrue(np.array_equal(R.start_state("north", self.A, self.G, self.F)[0], self.A))


class Published(unittest.TestCase):
    def test_published_home_meal_and_maps(self):
        """Exactly one meal, of home, per test world. Only failing names are printed."""
        env = R.world_env()
        inv, pub, step = R.load_inventory(), R.published(), R.compiled_step(env)
        bad = []
        for seed, w in sorted(inv.items()):
            A, G, F = w["arrays"]
            M0 = R.body_map(env, A)
            for copy in R.COPIES:
                checks = {"final_map_sha256": R.digest(R.final_map(copy, M0)),
                          "step1_map_sha256": R.digest(R.sensor_map_at(copy, M0, 1))}
                if not R.maps_match(copy, checks, M0, pub[seed]["map_sha256"]):
                    bad.append((seed, copy, "map"))
            eaten = float(step(A, G, F, R.sensor_map_at("home", M0, 1))[3])
            if not abs(eaten / float(np.sum(F)) - pub[seed]["fraction"]) <= 1e-12:
                bad.append((seed, "home", "meal"))
            meta = {"practice": False, "seed": seed, "start_state_sha256": w["state_sha256"]}
            if not np.array_equal(S.start_body(meta), A.sum(axis=0)):
                bad.append((seed, "scorer start body"))
        self.assertEqual(sorted(inv), list(range(56, 66)))
        self.assertTrue(not bad, f"mismatch at {bad}")


class Batch(unittest.TestCase):
    def test_batch_worker_path_on_an_outside_world(self):
        """The calibration and map checks, with an outside world standing in for a test one."""
        A, G, F = outside(67)
        env = R.world_env()
        M0 = R.body_map(env, A)
        meal = float(R.compiled_step(env)(A, G, F, R.sensor_map_at("home", M0, 1))[3]) / float(np.sum(F))
        maps = {c: R.digest(R.final_map(c, M0)) for c in R.COPIES}
        old = R.load_inventory
        R.load_inventory = lambda: {56: {"arrays": (A, G, F)}}
        got = {}
        try:
            with tempfile.TemporaryDirectory() as d:
                (Path(d) / "56").mkdir()
                for copy in ("home", "west"):
                    job = {"seed": 56, "copy": copy, "practice": False, "steps": 100, "extra": True,
                           "out": d, "core": min(os.sched_getaffinity(0)),
                           "start_state_sha256": R.state_digest(A, G, F),
                           "published_map_sha256": maps, "published_fraction": meal}
                    self.assertEqual(R.main(["--worker", json.dumps(job)]), 0)
                    got[copy] = json.loads((Path(d) / "56" / f"{copy}.run.json").read_text())
        finally:
            R.load_inventory = old
        for copy in got:
            self.assertTrue(all(v is True for v in got[copy]["gates"].values()), got[copy]["gates"])
        self.assertEqual(got["home"]["first_meal"]["arm"], "mirror_H")
        self.assertLessEqual(got["home"]["first_meal"]["abs"], 1e-12)
        self.assertEqual(got["west"]["first_meal"], "not applicable")


class Files(unittest.TestCase):
    def test_format_resume_and_atomic_writes(self):
        with tempfile.TemporaryDirectory() as d:
            out = Path(d)
            args = ["--outside", str(OUTSIDE / "67" / "spatial.npz"), "--seed", "67", "--steps", "200",
                    "--out", str(out)]
            self.assertEqual(R.main(args), 0)
            world = out / "67"
            want = {f"{c}{x}" for c in R.COPIES for x in (".npz", ".run.json")} | {"meta.json"}
            self.assertEqual({p.name for p in world.iterdir()}, want)     # no temporaries left
            self.check_format(world)
            before = {p.name: p.stat().st_mtime_ns for p in world.iterdir()}
            with np.load(world / "south.npz") as z:
                saved = {k: z[k] for k in z.files}
            (world / "south.run.json").unlink()             # interrupted copy
            (world / "south.npz").write_bytes(b"partial")
            self.assertEqual(R.main(args), 0)
            after = {p.name: p.stat().st_mtime_ns for p in world.iterdir()}
            self.assertEqual({k for k in after if after[k] != before[k]},
                             {"south.npz", "south.run.json", "meta.json"})
            with np.load(world / "south.npz") as z:
                self.assertTrue(all(np.array_equal(z[k], saved[k]) for k in saved))
            self.assertTrue(S.score_dir(out)["worlds"][0]["valid"])

    def check_format(self, world):
        f64 = {"first_eaten": (100,), "first_decayed": (100,), "first_food": (100,),
               "a20": (128, 128), "F20": (128, 128), "body": (3,), "food": (3,), "eaten": (3,),
               "decayed": (3,), "held_home": (3,), "held_target": (3,), "held_current": (3,),
               "A_end": (3, 128, 128), "G_end": (9, 128, 128), "F_end": (128, 128),
               "A_late": (3, 128, 128), "G_late": (9, 128, 128), "F_late": (128, 128)}
        with np.load(world / "home.npz", allow_pickle=False) as z:
            self.assertEqual(set(z.files), set(f64) | {"t", "frame_t", "frames"})   # no turn yet
            for k, shape in f64.items():
                self.assertEqual((z[k].dtype, z[k].shape), (np.float64, shape), k)
            self.assertEqual(z["t"].dtype, np.int64)
            self.assertEqual(z["frame_t"].tolist(), [0, 100])
            self.assertEqual((z["frames"].dtype, z["frames"].shape), (np.float32, (2, 128, 128)))
            self.assertEqual((z["eaten"][0], z["decayed"][0]), (0.0, 0.0))
        meta = json.loads((world / "meta.json").read_text())
        self.assertEqual(set(meta), {
            "seed", "group", "practice", "start_file", "steps", "slide_period", "max_shift", "copies",
            "complete", "start_state_sha256", "start_sha256", "step1_map_sha256",
            "final_map_sha256", "source_sha256", "machine", "wall_seconds", "first_meal",
            "max_rel_drift", "gates"})
        self.assertEqual(set(meta["gates"]), set(S.GATES))
        for name, value in meta["gates"].items():
            self.assertEqual(value, "not applicable" if name in S.PRACTICE_NA else True, name)
        self.assertEqual(set(meta["machine"]), {"cpu", "python", "numpy", "jax", "jaxlib"})
        self.assertTrue(meta["complete"] and meta["practice"])
        self.assertEqual((meta["steps"], meta["group"], meta["slide_period"], meta["max_shift"]),
                         (200, "outside", 500, 32))
        self.assertEqual(meta["copies"], list(R.COPIES))
        self.assertEqual(meta["first_meal"], {c: "not applicable" for c in R.COPIES})
        self.assertNotEqual(meta["start_sha256"]["twin"], meta["start_sha256"]["home"])
        for key in ("step1_map_sha256", "final_map_sha256"):
            self.assertEqual(meta[key]["twin"], meta[key]["home"])
            self.assertEqual(len(set(meta[key].values())), 5)
        self.assertEqual(meta["step1_map_sha256"]["home"], meta["final_map_sha256"]["home"])


class Refusals(unittest.TestCase):
    def test_batch_refuses_on_source_mismatch_or_missing_manifest(self):
        old = R.MANIFEST
        try:
            with tempfile.TemporaryDirectory() as d:
                R.MANIFEST = Path(d) / "manifest.json"
                with self.assertRaises(R.GateError):
                    R.main(["--batch", "56", "--out", d, "--workers", "1"])
                sources = R.source_hashes()
                sources["engine/nutrient.py"] = "0" * 64
                R.MANIFEST.write_text(json.dumps({"source_sha256": sources}))
                with self.assertRaisesRegex(R.GateError, "engine/nutrient.py"):
                    R.main(["--batch", "56", "--out", d, "--workers", "1"])
                self.assertEqual([p.name for p in Path(d).iterdir()], ["manifest.json"])
        finally:
            R.MANIFEST = old

    def test_outside_refuses_test_seeds_states_and_bad_lengths(self):
        with tempfile.TemporaryDirectory() as d:
            file = str(OUTSIDE / "67" / "spatial.npz")
            for seed, steps in (("56", "200"), ("65", "200"), ("67", "150"), ("67", "0")):
                with self.assertRaises(R.GateError):
                    R.main(["--outside", file, "--seed", seed, "--steps", steps, "--out", d])
            A, G, F = R.load_inventory()[58]["arrays"]
            disguised = Path(d) / "x.npz"
            np.savez(disguised, A=A, G=G, F=F)
            with self.assertRaisesRegex(R.GateError, "test world"):
                R.main(["--outside", str(disguised), "--seed", "67", "--steps", "200", "--out", d])


class Gates(unittest.TestCase):
    def test_world_gates(self):
        src = {"a": "1"}
        world = {"practice": False, "source_sha256": src, "frozen_sha256": src}
        ok = {c: {"gates": {g: True for g in R.COPY_GATES}, "machine": {"cpu": "x"},
                  "source_sha256": src, "first_meal": {"arm": "mirror_H", "published": 1.0, "got": 1.0,
                  "abs": 0.0} if c == "home" else "not applicable"} for c in R.COPIES}
        got = R.world_gates(ok, world)
        self.assertEqual(set(got), set(S.GATES))
        self.assertTrue(all(v is True for v in got.values()))
        ok["home"]["first_meal"]["abs"] = 2e-12
        ok["twin"]["machine"] = {"cpu": "y"}
        ok["east"]["gates"]["schedule"] = False
        got = R.world_gates(ok, world)
        self.assertEqual((got["first_meal"], got["same_machine"], got["schedule"]),
                         (False, False, False))
        ok["twin"]["source_sha256"] = {"a": "2"}
        self.assertFalse(R.world_gates(ok, world)["manifest"])
        del ok["south"]
        self.assertFalse(R.world_gates(ok, world)["finite"])
        practice = R.world_gates(ok, {**world, "practice": True, "frozen_sha256": None})
        self.assertEqual([practice[g] for g in S.PRACTICE_NA], ["not applicable"] * 3)


if __name__ == "__main__":
    unittest.main()
