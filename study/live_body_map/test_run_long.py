"""Runner tests. Stepping uses outside worlds only, except the single published first meal."""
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
import run_long as R  # noqa: E402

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

    def test_food_and_blind_equal_engine_rollout(self):
        e, nu = self.env, self.env.nu
        import jax.numpy as jnp
        for copy, cfg in (("food", e.cfg), ("blind", e.off_cfg)):
            step = R.compiled_step(e, copy)
            s = (self.A, self.G, self.F)
            for _ in range(30):
                s = step(*s, self.F)[:3]
            want = nu.rollout_logged(*map(jnp.asarray, (self.A, self.G, self.F)), e.light, e.p, e.bank,
                                     cfg, e.food, 30)[:3]
            for got, ref in zip(s, want):
                ref = np.asarray(ref)
                self.assertLessEqual(np.abs(np.asarray(got) - ref).max(), 1e-12 * np.abs(ref).max())

    def test_live_map_equals_reference_with_ties(self):
        a = self.A.sum(axis=0)
        self.assertLess(np.unique(a).size, a.size, "outside seed 66 must have ties")
        for A in (self.A, outside(67)[0]):
            got = np.asarray(R.sensor_map(self.env, "live", A, self.F, None))
            self.assertTrue(np.array_equal(got, reference_map(A)))
        m = reference_map(self.A).ravel()
        self.assertEqual(m[np.argmin(a)] > m[np.argmax(a)], True)

    def test_frozen_live_flat_inputs(self):
        e = self.env
        frozen = R.body_map(e, self.A)
        moved = np.roll(self.A, (5, 9), (1, 2))             # a made-up body that moved
        fz = np.asarray(R.sensor_map(e, "frozen", moved, self.F, frozen))
        live = np.asarray(R.sensor_map(e, "live", moved, self.F, frozen))
        self.assertTrue(np.array_equal(fz, reference_map(self.A)))
        self.assertTrue(np.array_equal(live, reference_map(moved)))
        self.assertGreater(np.abs(fz - live).max(), 1e-3)
        fl = np.asarray(R.sensor_features(e, "live", moved, self.F, frozen))
        ff = np.asarray(R.sensor_features(e, "flat", moved, self.F, frozen))
        self.assertTrue(np.all(ff == ff[:, :1, :1]))
        self.assertLessEqual(np.abs(ff[:, 0, 0] - fl.mean(axis=(1, 2))).max(), 1e-15)

    def test_single_steps_plus_chunks_equal_continuous_stepping(self):
        e = self.env
        rec, _ = R.run_copy(e, "live", self.A, self.G, self.F, 300, late=True)
        step = R.compiled_step(e, "live")
        s, eaten = (self.A, self.G, self.F), []
        for i in range(1, 301):
            out = step(*s, self.F)
            s = out[:3]
            eaten.append(float(out[3]))
            if i == 280:
                late = [np.asarray(x) for x in s]
        for name, got, ref in zip(("A", "G", "F"), s, late):
            self.assertLessEqual(np.abs(rec[f"{name}_end"] - np.asarray(got)).max(), 1e-12)
            self.assertLessEqual(np.abs(rec[f"{name}_late"] - ref).max(), 1e-12)
        self.assertLessEqual(abs(rec["eaten"][2] - math.fsum(eaten[100:200])), 1e-9)
        self.assertEqual(rec["t"].tolist(), [0, 100, 200, 300])

    def test_twin_start(self):
        A, G, F = R.start_state("twin", self.A, self.G, self.F)
        z = np.random.default_rng(7).standard_normal((3, 128, 128))
        self.assertTrue(np.array_equal(A, self.A * (1 + 1e-9 * z)))
        self.assertTrue(np.array_equal(G, self.G) and np.array_equal(F, self.F))
        self.assertTrue(np.array_equal(R.start_state("live", self.A, self.G, self.F)[0], self.A))

    def test_published_first_meal_and_step0_map(self):
        """Exactly one meal per test world and copy. Nothing is printed but failing names."""
        inv = R.load_inventory()
        pub = R.published()
        steps = {c: R.compiled_step(self.env, c) for c in ("food", "live", "frozen", "flat", "blind")}
        bad = []
        for seed, w in sorted(inv.items()):
            A, G, F = w["arrays"]
            m = R.body_map(self.env, A)
            if R.digest(m) != pub[seed]["map_sha256"]:
                bad.append((seed, "map"))
            for copy, step in steps.items():
                eaten = float(step(A, G, F, m)[3])
                if not abs(eaten / float(np.sum(F)) - pub[seed]["fraction"][copy]) <= 1e-12:
                    bad.append((seed, copy))
        self.assertEqual(len(inv), 15)
        self.assertTrue(not bad, f"mismatch at {bad}")


class Batch(unittest.TestCase):
    def test_batch_worker_path_on_an_outside_world(self):
        """The calibration and step-0 map checks, with an outside world standing in for a test one."""
        A, G, F = outside(67)
        env = R.world_env()
        meal = float(R.compiled_step(env, "live")(A, G, F, R.body_map(env, A))[3]) / float(np.sum(F))
        old = R.load_inventory
        R.load_inventory = lambda: {51: {"arrays": (A, G, F)}}
        try:
            with tempfile.TemporaryDirectory() as d:
                (Path(d) / "51").mkdir()
                job = {"seed": 51, "copy": "live", "practice": False, "steps": 200, "late": True,
                       "out": d, "core": min(os.sched_getaffinity(0)), "source_sha256": {},
                       "start_state_sha256": R.state_digest(A, G, F),
                       "published_map_sha256": R.digest(R.body_map(env, A)),
                       "published_fraction_by_copy": {"live": meal}}
                self.assertEqual(R.main(["--worker", json.dumps(job)]), 0)
                got = json.loads((Path(d) / "51" / "live.run.json").read_text())
        finally:
            R.load_inventory = old
        self.assertTrue(all(got["gates"].values()))
        self.assertLessEqual(got["first_meal"]["abs"], 1e-12)

    def test_scorer_finds_the_published_starting_bodies(self):
        import score as S
        for seed, w in R.load_inventory().items():
            meta = {"practice": False, "seed": seed, "start_state_sha256": w["state_sha256"]}
            self.assertTrue(np.array_equal(S.start_body(meta), w["arrays"][0].sum(axis=0)), seed)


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
            f64 = {"first_eaten": (100,), "first_decayed": (100,), "first_food": (100,),
                   "a20": (128, 128), "F20": (128, 128), "body": (3,), "food": (3,), "eaten": (3,),
                   "decayed": (3,), "held": (3,), "A_end": (3, 128, 128), "G_end": (9, 128, 128),
                   "F_end": (128, 128), "A_late": (3, 128, 128), "G_late": (9, 128, 128),
                   "F_late": (128, 128)}
            with np.load(world / "food.npz", allow_pickle=False) as z:
                self.assertEqual(set(z.files), set(f64) | {"t", "frame_t", "frames"})
                for k, shape in f64.items():
                    self.assertEqual((z[k].dtype, z[k].shape), (np.float64, shape), k)
                self.assertEqual(z["t"].dtype, np.int64)
                self.assertEqual(z["frame_t"].tolist(), [0, 100])
                self.assertEqual((z["frames"].dtype, z["frames"].shape), (np.float32, (2, 128, 128)))
                self.assertEqual((z["eaten"][0], z["decayed"][0]), (0.0, 0.0))
                self.assertEqual(z["held"][0], 1.0)
            meta = json.loads((world / "meta.json").read_text())
            self.assertTrue(meta["complete"] and meta["practice"])
            self.assertEqual(meta["steps"], 200)
            self.assertEqual(meta["copies"], list(R.COPIES))
            self.assertEqual(meta["gates"]["first_meal"], "not applicable")
            self.assertNotEqual(meta["start_sha256"]["twin"], meta["start_sha256"]["food"])

            before = {p.name: p.stat().st_mtime_ns for p in world.iterdir()}
            saved = (world / "blind.npz").read_bytes()
            (world / "blind.run.json").unlink()             # interrupted copy
            (world / "blind.npz").write_bytes(b"partial")
            self.assertEqual(R.main(args), 0)
            after = {p.name: p.stat().st_mtime_ns for p in world.iterdir()}
            self.assertEqual({k for k in after if after[k] != before[k]},
                             {"blind.npz", "blind.run.json", "meta.json"})
            with np.load(world / "blind.npz") as z, np.load(__import__("io").BytesIO(saved)) as y:
                self.assertTrue(all(np.array_equal(z[k], y[k]) for k in y.files))


class Manifest(unittest.TestCase):
    def test_batch_refuses_on_source_mismatch_or_missing_manifest(self):
        old = R.MANIFEST
        try:
            with tempfile.TemporaryDirectory() as d:
                R.MANIFEST = Path(d) / "manifest.json"
                with self.assertRaises(R.GateError):
                    R.main(["--batch", "51", "--out", d, "--workers", "1"])
                sources = R.source_hashes()
                sources["engine/nutrient.py"] = "0" * 64
                R.MANIFEST.write_text(json.dumps({"source_sha256": sources}))
                with self.assertRaisesRegex(R.GateError, "engine/nutrient.py"):
                    R.main(["--batch", "51", "--out", d, "--workers", "1"])
                self.assertEqual([p.name for p in Path(d).iterdir()], ["manifest.json"])
        finally:
            R.MANIFEST = old


class Gates(unittest.TestCase):
    def test_world_gates(self):
        ok = {c: {"gates": {g: True for g in R.COPY_GATES}, "machine": {"cpu": "x"},
                  "first_meal": {"published": 1.0, "got": 1.0, "abs": 0.0}} for c in R.COPIES}
        for c in ok:
            if c == "twin":
                ok[c]["first_meal"] = None
        self.assertTrue(all(v is True for v in R.world_gates(ok, batch=True).values()))
        ok["live"]["first_meal"]["abs"] = 2e-12
        ok["twin"]["machine"] = {"cpu": "y"}
        got = R.world_gates(ok, batch=True)
        self.assertEqual((got["first_meal"], got["same_machine_and_software"]), (False, False))
        del ok["blind"]
        self.assertFalse(R.world_gates(ok, batch=True)["all_copies_complete"])


if __name__ == "__main__":
    unittest.main()
