"""Operator, forecast and release-guard tests. Synthetic 128x128 fields only: no archived state is
ever given to a flow, a forecast, a step or a meal here. The archive tests read identities only."""
import importlib.util
import subprocess
import tempfile
import unittest
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location("run_cue", HERE / "run_cue.py")
R = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(R)
TOL = 1e-12


def smooth(rng, n, sigma):
    k = np.fft.fftfreq(128)
    g = np.exp(-2 * (np.pi * sigma) ** 2 * (k[:, None] ** 2 + k[None] ** 2))
    x = np.fft.ifft2(np.fft.fft2(rng.normal(size=(n, 128, 128))) * g).real
    return x / x.std(axis=(1, 2), keepdims=True)


def synthetic(seed):
    rng = np.random.default_rng(seed)
    A = np.maximum(smooth(rng, 3, 4.0), 0.0) * 0.6 + 0.002
    G = 0.4 * smooth(rng, 9, 6.0)
    F = 0.02 * np.exp(0.5 * smooth(rng, 1, 5.0)[0])
    return A, G, F


def scatter(A, dy, dx):
    """Independent NumPy arrival: move every unit of mass and split it bilinearly."""
    out = np.zeros_like(A)
    yy, xx = np.meshgrid(np.arange(128), np.arange(128), indexing="ij")
    for c in range(A.shape[0]):
        y, x = yy + dy[c], xx + dx[c]
        i, j = np.floor(y).astype(int), np.floor(x).astype(int)
        fy, fx = y - i, x - j
        for a, wy in ((0, 1 - fy), (1, fy)):
            for b, wx in ((0, 1 - fx), (1, fx)):
                np.add.at(out[c], ((i + a) % 128, (j + b) % 128), A[c] * wy * wx)
    return out


def eaten_fraction(A2, F):
    a = A2.sum(0)
    return float((F * (1 - np.exp(-0.05 * a)) * a * a / (a * a + 0.09)).sum() / F.sum())


class Maps(unittest.TestCase):
    def test_offsets(self):
        F = np.zeros((128, 128))
        F[64, 64] = 1.0
        want = {"H": (64, 64), "N": (32, 64), "E": (64, 96), "S": (96, 64), "W": (64, 32)}
        for k, v in want.items():
            self.assertEqual(tuple(int(i) for i in np.argwhere(R.shift(F, k))[0]), v)

    def test_foreign_is_only_rescaled(self):
        _, _, F = synthetic(1)
        _, _, O = synthetic(2)
        O = 3.7 * O
        N = R.normalize(O, F)
        self.assertTrue(np.array_equal(N, O * (np.sum(F) / np.sum(O))))
        self.assertLess(abs(N.sum() / F.sum() - 1), 1e-14)
        maps = R.source_maps(F, O)
        self.assertTrue(np.array_equal(maps["own"], F) and np.array_equal(maps["home"], F))
        self.assertTrue(np.array_equal(maps["foreign"], N))


class Archive(unittest.TestCase):
    def test_identities(self):
        inv = R.inventory(with_arrays=False)[0]
        self.assertEqual([(r["seed"], r["side"]) for r in inv],
                         [(s, x) for s in range(51, 66) for x in "XY"])

    def test_one_flipped_byte_is_rejected(self):
        def read(path):
            b = bytearray(path.read_bytes())
            if path.name == "always.npz" and path.parent.name == "58":
                b[900000] ^= 1
            return bytes(b)
        with self.assertRaises(R.GateError):
            R.inventory(with_arrays=False, read=read)


class Operator(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.op = R.build_operator()
        cls.A, cls.G, cls.F = synthetic(11)
        cls.O = 2.0 * synthetic(12)[2]
        cls.maps = R.source_maps(cls.F, cls.O)
        cls.flows = R.state_flows(cls.op, cls.A, cls.G, cls.maps)
        cls.rows = {(r["source"], r["food"], r["cue"]): r for r in R.measure_state(
            cls.op, cls.A, cls.G, cls.maps, cls.flows)[0]}

    def native_flow(self, cue, on=True):
        return self.op.env["flows"](self.A, self.G, cue, self.op.cfg if on else self.op.off_cfg)

    def test_crossed_cell_uses_cue_for_motion_and_food_for_meal(self):
        for src, food, cue in (("foreign", "E", "N"), ("own", "N", "S"), ("home", "H", "W")):
            m = self.maps[src]
            d = self.native_flow(R.shift(m, cue))
            want = eaten_fraction(scatter(self.A, *d), R.shift(m, food))
            got = self.rows[(src, food, cue)]["fraction"]
            self.assertLess(abs(got - want), TOL)
            # the ordinary engine step would let the edible map drive the motion too
            coupled = self.op.env["step"](self.A, self.G, R.shift(m, food), self.op.cfg)[0]
            self.assertGreater(abs(got - coupled / m.sum()), 1e-8)

    def test_native_home_matches_engine_step(self):
        for cue, cfg in (("H", self.op.cfg), ("blind", self.op.off_cfg)):
            e = self.op.env["step"](self.A, self.G, self.F, cfg)[0] / self.F.sum()
            self.assertLess(abs(self.rows[("home", "H", cue)]["fraction"] - e), TOL)

    def test_native_step_check_covers_whole_state(self):
        c = R.native_step_check(self.op, self.A, self.G, self.maps, self.flows, self.rows)
        self.assertEqual(set(c), {"H", "blind"})
        self.assertLess(max(v for q in c.values() for v in q.values()), TOL)

    def test_all_cells_and_decomposition(self):
        self.assertEqual(set(self.rows), set(R.SC.cells()))
        for r in self.rows.values():
            self.assertLess(abs(r["packing"] + r["overlap"] - r["fraction"]), TOL)
            self.assertLess(r["mass_drift"], TOL)

    def test_uniform_food_has_no_overlap_term(self):
        u = np.full((128, 128), 0.02)
        dy, dx = self.flows[("own", "N")]
        A2 = self.op.arrive(self.A, self.G, dy, dx)[0]
        got = R.meal_record(self.op, self.A, A2, u)
        self.assertLess(abs(got["overlap"]), 1e-15)
        self.assertLess(abs(got["packing"] - got["fraction"]), TOL)
        a = A2.sum(0)
        h = (1 - np.exp(-0.05 * a)) * a * a / (a * a + 0.09)
        self.assertLess(abs(got["packing"] - h.mean()), 1e-15)

    def test_mean_cue_is_mean_of_features_not_feature_of_mean_food(self):
        m = self.maps["foreign"]
        f0, f1 = self.op.features(m), self.op.features(R.shift(m, "S"))
        self.assertLess(np.abs(f0.mean((1, 2)) - f1.mean((1, 2))).max(), TOL)
        flat = np.broadcast_to(f0.mean((1, 2))[:, None, None], f0.shape)
        want = self.op.drive(self.A, self.G, flat)
        got = self.flows[("foreign", "mean")]
        self.assertLess(max(np.abs(a - b).max() for a, b in zip(want, got)), TOL)
        naive = self.native_flow(np.full((128, 128), m.mean()))
        self.assertGreater(np.abs(naive[0] - got[0]).max(), 1e-8)
        self.assertGreater(np.abs(self.flows[("none", "blind")][0] - got[0]).max(), 1e-6)

    def test_spatial_motions_equal_native_gain_ten(self):
        self.assertEqual((self.op.cfg.food_sense, self.op.off_cfg.food_sense), (10.0, 0.0))
        for key in (("own", "H"), ("own", "W"), ("foreign", "N")):
            n = self.native_flow(R.shift(self.maps[key[0]], key[1]))
            self.assertLess(max(np.abs(a - b).max() for a, b in zip(n, self.flows[key])), TOL)

    def test_blind_ignores_cue(self):
        b = self.flows[("none", "blind")]
        for m in (self.F, R.shift(self.maps["foreign"], "E")):
            n = self.native_flow(m, on=False)
            self.assertLess(max(np.abs(x - y).max() for x, y in zip(n, b)), TOL)

    def test_forecast_crosses_cue_flow_with_edible_weight(self):
        rows = {(r["source"], r["food"], r["cue"]): r["pred"] for r in
                R.forecast_state(self.op, self.A, self.maps, self.flows)}
        self.assertEqual(set(rows), set(R.SC.cells()))
        E = R.shift(self.maps["foreign"], "E")
        on, off = self.flows[("foreign", "N")], self.flows[("none", "blind")]
        want = R.TF.forecast(self.A, E, on, off, 0.05, 0.3)["Rhat"]
        self.assertEqual(rows[("foreign", "E", "N")], want)
        self.assertNotEqual(want, R.TF.forecast(self.A, R.shift(E, "N"), on, off, .05, .3)["Rhat"])
        self.assertTrue(all(v == 0.0 for k, v in rows.items() if k[2] == "blind"))
        for (src, food, cue), v in rows.items():
            ref = R.TF.forecast(self.A, R.shift(self.maps[src], food),
                                self.flows[R.motion_key(src, cue)], off, .05, .3)["Rhat"]
            self.assertEqual(v, ref)

    def test_forecast_phase_blocks_arrival_and_intake(self):
        op, (dy, dx) = self.op, self.flows[("own", "N")]
        with R.forecast_only(op):
            for call in (lambda: op.arrive(self.A, self.G, dy, dx),
                         lambda: op.meal(self.A, self.F),
                         lambda: op.env["step"](self.A, self.G, self.F, op.cfg),
                         lambda: op.nf.reintegrate(self.A, self.G, dy, dx, op.cfg),
                         lambda: op.nu.react(self.A, self.F, op.food),
                         lambda: op.nu.diffuse(self.F, 0.1),
                         lambda: op.nu.rollout()):
                with self.assertRaises(R.OutcomeBlocked):
                    call()
            R.state_flows(op, self.A, self.G, self.maps)          # sensing still allowed
        self.assertTrue(np.isfinite(op.arrive(self.A, self.G, dy, dx)[0]).all())

    def test_joint_translation_repeat_and_empty_food(self):
        c = R.technical_controls(self.op, self.A, self.G, self.maps, self.flows, self.rows)
        self.assertLess(max(c["translation_crossed_abs"], c["translation_native_abs"]), TOL)
        self.assertLess(c["repeat_crossed_abs"], TOL)
        self.assertEqual((c["empty_food_eaten_crossed"], c["empty_food_eaten_blind"]), (0.0, 0.0))


class Release(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory()
        self.root = Path(self.t.name)
        self.git("init", "-q")
        (self.root / "frozen.json").write_text("{}")
        (self.root / "code.py").write_text("x = 1\n")
        self.git("add", ".")
        self.git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "f")
        self.sha = self.git("rev-parse", "HEAD")
        self.out = self.root / "raw.json"
        self.stream = Path(self.t.name + "-stream.jsonl")

    def tearDown(self):
        self.stream.unlink(missing_ok=True)
        self.t.cleanup()

    def git(self, *a):
        return subprocess.run(["git", *a], cwd=self.root, check=True, capture_output=True,
                              text=True).stdout.strip()

    def check(self, sha=None):
        return R.release_guard(self.root, sha or self.sha, "frozen.json", self.out, self.stream)

    def test_clean_release_passes(self):
        self.assertEqual(self.check(), b"{}")

    def test_refusals(self):
        def later_commit():
            (self.root / "z").write_text("1")
            self.git("add", "z")
            self.git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "g")
        cases = {"output exists": lambda: self.out.write_text("{}"),
                 "stream exists": lambda: self.stream.write_text(""),
                 "code edited": lambda: (self.root / "code.py").write_text("x = 2\n"),
                 "forecast edited": lambda: (self.root / "frozen.json").write_text("{ }"),
                 "untracked file": lambda: (self.root / "new.py").write_text(""),
                 "HEAD moved": later_commit}
        for name, act in cases.items():
            with self.subTest(name):
                self.tearDown()
                self.setUp()
                act()
                with self.assertRaises(R.GateError):
                    self.check()
        with self.assertRaises(R.GateError):
            self.check("HEAD")

    def test_dump_rejects_nonfinite_and_overwrite(self):
        p = self.root / "o.json"
        with self.assertRaises(ValueError):
            R.write_new(p, {"a": float("nan")})
        self.assertFalse(p.exists())
        R.write_new(p, {"a": 1.0})
        with self.assertRaises(FileExistsError):
            R.write_new(p, {"a": 2.0})


if __name__ == "__main__":
    unittest.main()
