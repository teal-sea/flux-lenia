"""Cue, operator, forecast, capture and refusal tests. Made-up 128x128 fields only: no saved state is
given to a cue, a flow, a forecast, an arrival or a meal here. One archive test reads identities."""
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


R = _load("run_mirror", HERE / "run_mirror.py")
T = _load("cue_accuracy_tests", HERE.parent / "cue_accuracy/test_run_cue.py")
TOL = 1e-12


def synthetic(seed):
    A, G, F = T.synthetic(seed)
    return A + 1e-4 * np.random.default_rng(900 + seed).random(A.shape), G, F     # no equal densities


def native_fraction(op, A, G, cue, F, on=True):
    """Ordinary sensing path, then a separate NumPy arrival and meal."""
    d = op.env["flows"](A, G, cue, op.cfg if on else op.off_cfg)
    return T.eaten_fraction(T.scatter(A, *d), F)


class Cues(unittest.TestCase):
    def setUp(self):
        self.A, self.G, self.F = synthetic(1)
        self.a = self.A.sum(0)
        self.m = R.family_maps(self.A, self.F)

    def test_mirror_ranks_and_levels(self):
        for name, sign, lev in (("mirror", -1, np.linspace(.012, .021, 16384)),
                                ("direct", 1, np.linspace(.012, .021, 16384)),
                                ("hist", -1, np.sort(self.F.ravel()))):
            by_density = self.m[name].ravel()[np.argsort(self.a.ravel())]
            self.assertTrue(np.array_equal(by_density[::sign], lev), name)
            self.assertEqual(self.m[name].dtype, np.float64)
            self.assertTrue(self.m[name].flags["C_CONTIGUOUS"])
        self.assertTrue(np.array_equal(self.m["real"], self.F))

    def test_mirror_never_uses_food_and_hist_uses_only_its_histogram(self):
        other = np.random.default_rng(3).permutation(self.F.ravel()).reshape(128, 128)
        n = R.family_maps(self.A, other)
        self.assertTrue(np.array_equal(n["mirror"], self.m["mirror"]))
        self.assertTrue(np.array_equal(n["hist"], self.m["hist"]))
        n = R.family_maps(self.A, 5 * self.F)
        self.assertTrue(np.array_equal(n["mirror"], self.m["mirror"]))
        self.assertFalse(np.array_equal(n["hist"], self.m["hist"]))

    def test_ties_are_refused(self):
        A = self.A.copy()
        A[:, 3, 4] = A[:, 90, 7]
        with self.assertRaises(R.GateError):
            R.family_maps(A, self.F)

    def test_raw_cue_moves_only_the_cue(self):
        y, x = np.unravel_index(self.a.argmax(), self.a.shape)
        for pos, (dy, dx) in {"H": (0, 0), "N": (-32, 0), "E": (0, 32), "S": (32, 0), "W": (0, -32)}.items():
            c = R.raw_cue(self.m, f"mirror_{pos}")
            self.assertEqual(c[(y + dy) % 128, (x + dx) % 128], 0.012)
        self.assertTrue(np.array_equal(R.raw_cue(self.m, "hist_mean"), self.m["hist"]))
        self.assertIsNone(R.raw_cue(self.m, "blind"))

    def test_second_recipe_agrees_for_every_arm(self):
        for arm in R.SC.ARMS[:-1]:
            self.assertTrue(np.array_equal(R.recipe(arm, self.A, self.F), R.raw_cue(self.m, arm)), arm)
        self.assertIsNone(R.recipe("blind", self.A, self.F))


class Archive(unittest.TestCase):
    def test_pins_and_identities(self):
        self.assertTrue(all(v is True for v in R.base_gates().values()), R.base_gates())
        inv = R.RC.inventory(with_arrays=False)[0]
        self.assertEqual([(r["seed"], r["side"]) for r in inv],
                         [(s, x) for s in range(51, 66) for x in "XY"])
        home = R.prior_home()
        self.assertEqual(len(home), 90)
        self.assertEqual(home[(51, "X", "real_H")], 0.005290225072331221)


class Operator(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.op = R.RC.build_operator()
        cls.A, cls.G, cls.F = synthetic(11)
        cls.maps = R.family_maps(cls.A, cls.F)
        cls.recs = R.sense_state(cls.op, cls.A, cls.G, cls.maps)
        cls.rows, cls.stack = R.measure_state(cls.op, cls.A, cls.G, cls.F, cls.recs)
        cls.by = {r["arm"]: r for r in cls.rows}

    def test_order_gain_and_hashes_come_from_the_arrays_used(self):
        self.assertEqual([r["arm"] for r in self.rows], list(R.SC.ARMS))
        self.assertEqual((self.stack.shape, self.stack.dtype.str), ((17, 128, 128), "<f8"))
        d = R.RC.digest
        for i, (arm, r) in enumerate(self.by.items()):
            self.assertEqual(r["gain"], 0.0 if arm == "blind" else 10.0)
            self.assertEqual(r["arrival_sha256"], d(self.stack[i]))
            self.assertEqual(r["food_sha256"], d(self.F))
            self.assertEqual(r["displacement_sha256"], d(np.stack(self.recs[arm]["displacement"])))
            if arm != "blind":
                self.assertEqual(r["cue_sha256"], d(R.recipe(arm, self.A, self.F)))
                f = self.op.features(self.recs[arm]["cue"])
                if arm.endswith("mean"):
                    f = np.broadcast_to(f.mean((1, 2))[:, None, None], f.shape)
                self.assertEqual(r["features_sha256"], d(f))
        self.assertIsNone(self.by["blind"]["cue_sha256"])
        self.assertIsNone(self.by["blind"]["features_sha256"])

    def test_every_spatial_arm_senses_the_cue_and_eats_the_real_food(self):
        for arm in R.SC.ARMS:
            if arm.endswith("mean"):
                continue
            cue = self.F if arm == "blind" else R.recipe(arm, self.A, self.F)
            want = native_fraction(self.op, self.A, self.G, cue, self.F, arm != "blind")
            self.assertLess(abs(self.by[arm]["fraction"] - want), TOL, arm)
        m = self.by["mirror_N"]
        eaten_from_cue = native_fraction(self.op, self.A, self.G, self.recs["mirror_N"]["cue"],
                                         self.recs["mirror_N"]["cue"])
        self.assertGreater(abs(m["fraction"] - eaten_from_cue), 1e-8)

    def test_payoff_change_leaves_motion_and_cue_change_alters_it(self):
        F2 = np.roll(self.F, (9, 5), (0, 1)) * 1.3
        rows, stack = R.measure_state(self.op, self.A, self.G, F2, self.recs)
        self.assertTrue(np.array_equal(stack, self.stack))
        for r in rows:
            self.assertEqual(r["displacement_sha256"], self.by[r["arm"]]["displacement_sha256"])
            self.assertNotEqual(r["fraction"], self.by[r["arm"]]["fraction"])
            i = R.SC.ARMS.index(r["arm"])
            self.assertLess(abs(r["fraction"] - T.eaten_fraction(stack[i][None], F2)), TOL)
        base = self.recs["mirror_H"]["displacement"][0]
        for arm in R.SC.ARMS[1:]:
            self.assertGreater(np.abs(self.recs[arm]["displacement"][0] - base).max(), 1e-8, arm)

    def test_mean_arm_is_mean_of_features_and_ignores_position(self):
        f0 = self.op.features(self.maps["mirror"])
        for pos in "NESW":
            f1 = self.op.features(R.raw_cue(self.maps, f"mirror_{pos}"))
            self.assertLess(np.abs(f0.mean((1, 2)) - f1.mean((1, 2))).max(), TOL)
        flat = np.broadcast_to(f0.mean((1, 2))[:, None, None], f0.shape)
        for a, b in zip(self.op.drive(self.A, self.G, flat), self.recs["mirror_mean"]["displacement"]):
            self.assertTrue(np.array_equal(a, b))

    def test_split_and_conservation(self):
        for r in self.rows:
            self.assertLess(abs(r["packing"] + r["overlap"] - r["fraction"]), TOL)
            self.assertLess(max(r["mass_drift"], r["arrival_drift"]), TOL)
            self.assertGreaterEqual(r["min_density"], 0)

    def test_forecast_uses_real_food_weights_and_cue_motion(self):
        rows = {r["arm"]: r for r in R.forecast_state(self.op, self.A, self.F, self.recs)}
        off = self.recs["blind"]["displacement"]
        for arm, r in rows.items():
            want = R.TF.forecast(self.A, self.F, self.recs[arm]["displacement"], off, .05, .3)["Rhat"]
            self.assertEqual(r["pred"], want)
        self.assertEqual(rows["blind"]["pred"], 0.0)
        self.assertAlmostEqual(rows["real_H"]["cue_food_correlation"], 1.0, delta=1e-12)
        self.assertIsNone(rows["mirror_mean"]["cue_body_correlation"])

    def test_controls(self):
        c = R.technical_controls(self.op, self.A, self.G, self.F, self.recs, self.by)
        self.assertTrue(c["rolled_body_gives_rolled_cue"])
        self.assertLess(max(c["translation_abs"], c["repeat_abs"]), TOL)
        self.assertEqual((c["empty_food_eaten_mirror_N"], c["empty_food_eaten_blind"]), (0.0, 0.0))


class Refusals(unittest.TestCase):
    """Two made-up states through the forecast and capture code, in a temporary directory."""
    @classmethod
    def setUpClass(cls):
        cls.op = R.RC.build_operator()
        cls.arrays = [synthetic(21), synthetic(22)]
        cls.inv = [{"seed": 51, "side": x, "state_sha256": R.RR.state_digest(*a)}
                   for x, a in zip("XY", cls.arrays)]
        cls.kept = []
        cls.rows, cls.checks = R.prepare(cls.op, cls.inv, cls.arrays, cls.kept)
        cls.prior = {(51, i["side"], a): native_or_mean(cls.op, s, a) for i, s in
                     zip(cls.inv, cls.arrays) for a in ("real_H", "real_mean", "blind")}

    def run_capture(self, kept, t, rows=None):
        t = Path(t)
        return R.capture(self.op, self.inv, self.arrays, kept, rows or self.rows, self.prior,
                         t / "s.jsonl", t / "arrivals")

    def test_forecast_gates(self):
        g = R.forecast_gates(self.rows, self.checks)
        self.assertTrue(g and all(g.values()), g)

    def test_forecast_phase_blocks_outcomes(self):
        A, G, F = self.arrays[0]
        d = self.kept[0]["mirror_H"]["displacement"]
        with R.RC.forecast_only(self.op):
            for call in (lambda: R.measure_state(self.op, A, G, F, self.kept[0]),
                         lambda: self.op.arrive(A, G, *d), lambda: self.op.meal(A, F),
                         lambda: self.op.env["step"](A, G, F, self.op.cfg),
                         lambda: self.op.nu.react(A, F, self.op.food),
                         lambda: self.op.nu.diffuse(F, .1), lambda: self.op.nf.rollout(),
                         lambda: self.op.nf.reintegrate(A, G, *d, self.op.cfg)):
                with self.assertRaises(R.RC.OutcomeBlocked):
                    call()

    def test_capture_writes_stream_and_arrays_once(self):
        with tempfile.TemporaryDirectory() as t:
            rows, gates, extra = self.run_capture(list(self.kept), t)
            bad = [k for k, v in gates.items() if v is not True and k != "rows_complete"]
            self.assertEqual(bad, [])
            self.assertFalse(gates["rows_complete"])          # 34 made-up rows are not 510
            lines = [json.loads(x) for x in (Path(t) / "s.jsonl").read_text().splitlines()]
            self.assertEqual(lines, rows)
            for x in "XY":
                p = Path(t) / "arrivals" / f"51{x}.npy"
                self.assertEqual(R.SC.arrival_digests(p),
                                 [r["arrival_sha256"] for r in rows if r["side"] == x])
            with self.assertRaises((R.GateError, FileExistsError)):
                self.run_capture(list(self.kept), t)

    def test_swapped_arms_are_refused_before_an_arrival(self):
        k = dict(self.kept[0])
        k["mirror_N"], k["mirror_E"] = k["mirror_E"], k["mirror_N"]
        relabeled = dict(self.kept[0])
        relabeled["mirror_N"] = dict(self.kept[0]["mirror_E"], arm="mirror_N",
                                     **{h: self.kept[0]["mirror_N"][h] for h in R.HASHES})
        for bad in (k, relabeled):
            with tempfile.TemporaryDirectory() as t:
                with self.assertRaises(R.GateError):
                    self.run_capture([bad, self.kept[1]], t)
                self.assertEqual((Path(t) / "s.jsonl").read_text(), "")
                self.assertIn("failed_phase", (Path(t) / "s.controls.jsonl").read_text())

    def test_consistently_wrong_cues_fail_the_second_recipe(self):
        saved = R.raw_cue
        try:
            R.raw_cue = lambda m, arm: saved(m, {"mirror_N": "mirror_E", "mirror_E": "mirror_N"}.get(arm, arm))
            rows, checks = R.prepare(self.op, self.inv, self.arrays)
        finally:
            R.raw_cue = saved
        self.assertFalse(R.forecast_gates(rows, checks)["cues_match_second_recipe"])

    def test_outputs_and_stream_location(self):
        with tempfile.TemporaryDirectory() as t:
            root = Path(t)
            (root / "s.jsonl").write_text("")
            with self.assertRaises(R.GateError):
                R.no_outputs([root / "s.jsonl"])
            R.no_outputs([root / "other"])
        with self.assertRaises(R.GateError):
            R.outside(HERE / "stream.jsonl")
        R.time_budget(99, 99)
        for late in ((101, 5), (5, 101)):
            with self.assertRaises(R.GateError):
                R.time_budget(*late)


def native_or_mean(op, state, arm):
    A, G, F = state
    if arm != "real_mean":
        return native_fraction(op, A, G, F, F, arm == "real_H")
    f = op.features(F)
    d = op.drive(A, G, np.broadcast_to(f.mean((1, 2))[:, None, None], f.shape))
    return T.eaten_fraction(T.scatter(A, *d), F)


if __name__ == "__main__":
    unittest.main()
