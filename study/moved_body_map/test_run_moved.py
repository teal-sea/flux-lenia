"""Runner tests. Stepping uses outside worlds only, except the single published first meal of the
five copies that have one."""
import json
import math
import os
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import run_moved as R  # noqa: E402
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

    def test_maps_and_offsets(self):
        M0 = R.body_map(self.env, self.A)
        self.assertTrue(np.array_equal(M0, reference_map(self.A)))
        a = M0[5, 7]
        want = {"home": (5, 7), "north": (101, 7), "east": (5, 39), "south": (37, 7),
                "west": (5, 103), "twin": (5, 7)}
        for copy, place in want.items():
            self.assertEqual(R.sensor_map(copy, M0)[place], a, copy)

    def test_single_steps_plus_chunks_equal_continuous_stepping(self):
        """On the home copy. Shifted copies amplify rounding, so scans and single steps drift
        apart there, as two starts one unit of rounding apart do."""
        e = self.env
        rec, _ = R.run_copy(e, "home", self.A, self.G, self.F, 300, late=True)
        step, smap = R.compiled_step(e), R.sensor_map("home", R.body_map(e, self.A))
        s, eaten = (self.A, self.G, self.F), []
        for i in range(1, 301):
            out = step(*s, smap)
            s = out[:3]
            eaten.append(float(out[3]))
            if i == 280:
                late = [np.asarray(x) for x in s]
        for tag, ref in (("end", [np.asarray(x) for x in s]), ("late", late)):
            body = ref[0].sum(axis=0) > 1e-6
            self.assertLessEqual(np.abs(rec[f"A_{tag}"] - ref[0]).max(), 1e-9)
            self.assertLessEqual(np.abs(rec[f"F_{tag}"] - ref[2]).max(), 1e-9)
            self.assertLessEqual(np.abs(rec[f"G_{tag}"] - ref[1])[:, body].max(), 1e-9)
        self.assertLessEqual(abs(rec["eaten"][2] - math.fsum(eaten[100:200])), 1e-9)
        self.assertEqual(rec["t"].tolist(), [0, 100, 200, 300])

    def test_shifted_copy_map_and_targets(self):
        rec, checks = R.run_copy(self.env, "east", self.A, self.G, self.F, 100)
        self.assertEqual(checks["map_sha256"],
                         R.digest(R.sensor_map("east", R.body_map(self.env, self.A))))
        home, end = self.A.sum(axis=0), rec["A_end"].sum(axis=0)
        self.assertEqual(rec["held_home"][0], 1.0)
        self.assertEqual(rec["held_home"][-1], S.rank_corr(end, home))
        self.assertEqual(rec["held_target"][-1], S.rank_corr(end, np.roll(home, (0, 32), (0, 1))))
        self.assertNotIn("A_late", rec)

    def test_twin_start(self):
        A, G, F = R.start_state("twin", self.A, self.G, self.F)
        z = np.random.default_rng(7).standard_normal((3, 128, 128))
        self.assertTrue(np.array_equal(A, self.A * (1 + 1e-9 * z)))
        self.assertTrue(np.array_equal(G, self.G) and np.array_equal(F, self.F))
        self.assertTrue(np.array_equal(R.start_state("north", self.A, self.G, self.F)[0], self.A))


class Published(unittest.TestCase):
    def test_published_first_meal_and_maps(self):
        """Exactly one meal per test world and published copy. Only failing names are printed."""
        env = R.world_env()
        inv, pub, step = R.load_inventory(), R.published(), R.compiled_step(env)
        bad = []
        for seed, w in sorted(inv.items()):
            A, G, F = w["arrays"]
            M0 = R.body_map(env, A)
            for copy in R.COPIES:
                if R.digest(R.sensor_map(copy, M0)) != pub[seed]["map_sha256"][copy]:
                    bad.append((seed, copy, "map"))
            for copy in R.MEAL_ARM:
                eaten = float(step(A, G, F, R.sensor_map(copy, M0))[3])
                if not abs(eaten / float(np.sum(F)) - pub[seed]["fraction"][copy]) <= 1e-12:
                    bad.append((seed, copy, "meal"))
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
        smap = R.sensor_map("west", R.body_map(env, A))
        meal = float(R.compiled_step(env)(A, G, F, smap)[3]) / float(np.sum(F))
        old = R.load_inventory
        R.load_inventory = lambda: {56: {"arrays": (A, G, F)}}
        try:
            with tempfile.TemporaryDirectory() as d:
                (Path(d) / "56").mkdir()
                job = {"seed": 56, "copy": "west", "practice": False, "steps": 100, "late": True,
                       "out": d, "core": min(os.sched_getaffinity(0)),
                       "start_state_sha256": R.state_digest(A, G, F),
                       "published_map_sha256": {"west": R.digest(smap)},
                       "published_fraction": {"west": meal}}
                self.assertEqual(R.main(["--worker", json.dumps(job)]), 0)
                got = json.loads((Path(d) / "56" / "west.run.json").read_text())
        finally:
            R.load_inventory = old
        self.assertTrue(all(v is True for v in got["gates"].values()))
        self.assertEqual(got["first_meal"]["arm"], "mirror_W")
        self.assertLessEqual(got["first_meal"]["abs"], 1e-12)


class Files(unittest.TestCase):
    def test_format_resume_and_atomic_writes(self):
        with tempfile.TemporaryDirectory() as d:
            out = Path(d)
            args = ["--outside", str(OUTSIDE / "67" / "spatial.npz"), "--seed", "67", "--steps", "100",
                    "--out", str(out)]
            old = R.MANIFEST
            R.MANIFEST = out / "none.json"              # as if nothing were frozen yet
            try:
                self.assertEqual(R.main(args), 0)
                world = out / "67"
                want = {f"{c}{x}" for c in R.COPIES for x in (".npz", ".run.json")} | {"meta.json"}
                self.assertEqual({p.name for p in world.iterdir()}, want)     # no temporaries left
                self.check_format(world)
                before = {p.name: p.stat().st_mtime_ns for p in world.iterdir()}
                saved = dict(np.load(world / "south.npz"))
                (world / "south.run.json").unlink()             # interrupted copy
                (world / "south.npz").write_bytes(b"partial")
                self.assertEqual(R.main(args), 0)
            finally:
                R.MANIFEST = old
            after = {p.name: p.stat().st_mtime_ns for p in world.iterdir()}
            self.assertEqual({k for k in after if after[k] != before[k]},
                             {"south.npz", "south.run.json", "meta.json"})
            with np.load(world / "south.npz") as z:
                self.assertTrue(all(np.array_equal(z[k], saved[k]) for k in saved))
            score = S.score_dir(out)
            self.assertTrue(score["worlds"][0]["valid"])

    def check_format(self, world):
        f64 = {"first_eaten": (100,), "first_decayed": (100,), "first_food": (100,),
               "a20": (128, 128), "F20": (128, 128), "body": (2,), "food": (2,), "eaten": (2,),
               "decayed": (2,), "held_home": (2,), "held_target": (2,), "A_end": (3, 128, 128),
               "G_end": (9, 128, 128), "F_end": (128, 128), "A_late": (3, 128, 128),
               "G_late": (9, 128, 128), "F_late": (128, 128)}
        with np.load(world / "home.npz", allow_pickle=False) as z:
            self.assertEqual(set(z.files), set(f64) | {"t", "frame_t", "frames"})
            for k, shape in f64.items():
                self.assertEqual((z[k].dtype, z[k].shape), (np.float64, shape), k)
            self.assertEqual(z["t"].dtype, np.int64)
            self.assertEqual(z["frame_t"].tolist(), [0, 100])
            self.assertEqual((z["frames"].dtype, z["frames"].shape), (np.float32, (2, 128, 128)))
            self.assertEqual((z["eaten"][0], z["decayed"][0]), (0.0, 0.0))
        meta = json.loads((world / "meta.json").read_text())
        self.assertEqual(set(meta), {
            "seed", "group", "practice", "start_file", "steps", "copies", "complete",
            "start_state_sha256", "start_sha256", "map_sha256", "source_sha256", "machine",
            "wall_seconds", "first_meal", "max_rel_drift", "gates"})
        self.assertEqual(set(meta["gates"]), set(S.GATES))
        self.assertEqual(set(meta["machine"]), {"cpu", "python", "numpy", "jax", "jaxlib"})
        self.assertTrue(meta["complete"] and meta["practice"])
        self.assertEqual((meta["steps"], meta["group"]), (100, "outside"))
        self.assertEqual(meta["copies"], list(R.COPIES))
        self.assertEqual(meta["first_meal"], {c: "not applicable" for c in R.COPIES})
        self.assertNotEqual(meta["start_sha256"]["twin"], meta["start_sha256"]["home"])
        self.assertEqual(meta["map_sha256"]["twin"], meta["map_sha256"]["home"])
        self.assertEqual(len(set(meta["map_sha256"].values())), 5)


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
                  "source_sha256": src, "first_meal": "not applicable" if c == "twin" else
                  {"arm": "a", "published": 1.0, "got": 1.0, "abs": 0.0}} for c in R.COPIES}
        got = R.world_gates(ok, world)
        self.assertEqual(set(got), set(S.GATES))
        self.assertTrue(all(v is True for v in got.values()))
        ok["north"]["first_meal"]["abs"] = 2e-12
        ok["twin"]["machine"] = {"cpu": "y"}
        got = R.world_gates(ok, world)
        self.assertEqual((got["first_meal"], got["same_machine"]), (False, False))
        ok["twin"]["source_sha256"] = {"a": "2"}
        self.assertFalse(R.world_gates(ok, world)["manifest"])
        del ok["south"]
        self.assertFalse(R.world_gates(ok, world)["finite"])


if __name__ == "__main__":
    unittest.main()
