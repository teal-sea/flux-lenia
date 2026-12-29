"""Scale, cue, operator, forecast, cache, capture and refusal tests. Made-up 128x128 fields only: no saved
state is given to a cue, a flow, a forecast, an arrival or a meal here. Archive tests read records only."""
import importlib.util
import json
import math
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


R = _load("run_total", HERE / "run_total.py")
M = _load("scaled_donor_tests", HERE.parent / "scaled_donor/test_run_scaled.py")      # made-up archive helpers
T, TOL = M.T, 1e-12
synthetic, world, pretend_prior = M.synthetic, M.world, M.pretend_prior


def pretend_records(inv, arrays, prior):
    """Identity fields that the three earlier cells would have recorded for the same made-up states."""
    own, cells = {}, {}
    for i, (r, (A, G, F)) in enumerate(zip(inv, arrays)):
        k, old = (r["seed"], r["side"]), prior[(r["seed"], r["side"])]
        same = {h: old[h] for h in ("state_sha256", "food_sha256")}
        blind = dict(old, gain=0.0, cue_sha256=None, donor_food_sha256=None, food_total=float(F.sum()))
        own[k + ("blind",)] = blind
        for a in R.SC.ARMS:
            own[k + (f"hist_{a}",)] = dict(same, gain=10.0, cue_sha256=R.RC.digest(R.place(R.DM.rank_cue(A, F), a)))
        foods = R.DM.donor_foods(inv, arrays, i)
        for d, a in R.SC.state_arms(r["seed"]):
            cells[k + (d, a)] = blind if d is None else dict(same, gain=10.0, donor_food_sha256=R.RC.digest(foods[d]))
    return own, cells


class Cues(unittest.TestCase):
    def setUp(self):
        (self.A, self.G, self.F), (_, _, self.D) = synthetic(1), synthetic(2)
        self.D = self.D * 1.7
        self.s = R.scale_of(self.D, self.F)
        self.a = self.A.sum(0)

    def test_scale_is_donor_over_recipient_with_exact_sums(self):
        self.assertEqual(self.s, math.fsum(map(float, self.D.ravel())) / math.fsum(map(float, self.F.ravel())))
        self.assertGreater(self.s, 1.2)
        self.assertEqual(R.total(np.array([[1e16, 1.0], [-1e16, 1.0]])), 2.0)

    def test_scale_is_not_a_rounded_reciprocal(self):
        one = lambda v: np.full((1, 1), float(v))
        differ = [(a, b) for a in range(101, 140) for b in range(101, 140) if R.scale_of(one(a), one(b)) != 1 / R.SR.scale_of(one(a), one(b))]
        self.assertGreater(len(differ), 10)
        self.assertTrue(all(R.scale_of(one(a), one(b)) == a / b for a, b in differ))

    def test_cue_total_order_and_ratio(self):
        c = R.total_cue(self.A, self.F, self.s)
        self.assertLess(abs(R.total(c) / R.total(self.D) - 1), TOL)
        self.assertEqual((c.dtype, c.flags["C_CONTIGUOUS"]), (np.float64, True))
        self.assertTrue(np.array_equal(c.ravel()[np.argsort(self.a.ravel())], self.s * np.sort(self.F.ravel())[::-1]))
        self.assertEqual(c.ravel()[self.a.argmax()], self.s * self.F.min())

    def test_scale_one_is_the_own_value_map(self):
        own = R.BM.family_maps(self.A, self.F)["hist"]
        self.assertTrue(np.array_equal(R.total_cue(self.A, self.F, R.scale_of(self.F[::-1], self.F)), own))

    def test_donor_enters_only_as_a_total(self):
        rng = np.random.default_rng(4)
        mixed = rng.permutation(self.D.ravel()).reshape(128, 128)
        self.assertEqual(R.scale_of(mixed, self.F), self.s)
        other = np.zeros_like(self.D)                    # a very different profile with exactly the same total
        half = R.total(self.D) / 2
        other[3, 4], other[90, 7] = half, half
        self.assertEqual(R.total(other), R.total(self.D))
        self.assertTrue(np.array_equal(R.total_cue(self.A, self.F, R.scale_of(other, self.F)), R.total_cue(self.A, self.F, self.s)))
        self.assertTrue(np.array_equal(R.total_cue(self.A, self.F, R.scale_of(2 * self.D, self.F)), 2 * R.total_cue(self.A, self.F, self.s)))

    def test_recipient_places_do_not_leak(self):
        mixed = np.random.default_rng(3).permutation(self.F.ravel()).reshape(128, 128)
        self.assertEqual(R.scale_of(self.D, mixed), self.s)
        self.assertTrue(np.array_equal(R.total_cue(self.A, mixed, self.s), R.total_cue(self.A, self.F, self.s)))

    def test_no_clipping_or_recentering(self):
        for k in (1e6, 1e-6):
            s = R.scale_of(k * self.D, self.F)
            c = R.total_cue(self.A, self.F, s)
            self.assertEqual((c.max(), c.min()), (s * self.F.max(), s * self.F.min()))
            self.assertAlmostEqual(c.std() / c.mean(), self.F.std() / self.F.mean(), delta=1e-10)
        self.assertGreater(R.total_cue(self.A, self.F, 1e6).max(), 1e3)

    def test_second_recipe_and_shifts(self):
        c = R.total_cue(self.A, self.F, self.s)
        for arm, at in (("H", (0, 0)), ("N", (-32, 0)), ("E", (0, 32)), ("S", (32, 0)), ("W", (0, -32)), ("mean", (0, 0))):
            self.assertTrue(np.array_equal(R.place(c, arm), np.roll(c, at, (0, 1))), arm)
            self.assertTrue(np.array_equal(R.second_recipe(arm, self.A, self.F, self.s), R.place(c, arm)), arm)

    def test_bad_totals_and_ties_are_refused(self):
        for bad in (0 * self.D, -self.D, np.full_like(self.D, np.inf)):
            with self.assertRaises(R.GateError):
                R.scale_of(bad, self.F)
        A = self.A.copy()
        A[:, 3, 4] = A[:, 90, 7]
        with self.assertRaises(R.GateError):
            R.total_cue(A, self.F, self.s)


class Archive(unittest.TestCase):
    def test_pins_and_records(self):
        g = R.base_gates()
        self.assertTrue(all(v is True for v in g.values()), g)
        dd, do = R.SC.load_cells()
        self.assertEqual([[tuple(r[k] for k in R.IDENT) for r in t["raw"]] == R.SC.KEYS for t in (dd, do)], [True, True])

    def test_row_gates_on_the_recorded_identities(self):
        own = {(r["seed"], r["side"], r["arm"]): r for r in R.SC.load_prior()}
        rows = [dict(r, unscaled_cue_sha256=None if r["arm"] == "blind" else own[(r["seed"], r["side"], f"hist_{r['arm']}")]["cue_sha256"])
                for r in R.SC.load_cells()[1]["frozen"]]          # recorded identities, no new cue
        g = R.row_gates(rows)
        self.assertTrue(all(v is True for v in g.values()), g)
        rows[3]["unscaled_cue_sha256"] = rows[2]["unscaled_cue_sha256"]
        self.assertFalse(all(R.row_gates(rows).values()))


class Engine(unittest.TestCase):
    """One made-up group of five seeds through forecast, cache and capture."""
    @classmethod
    def setUpClass(cls):
        cls.op = R.RC.build_operator()
        cls.inv, cls.arrays = world(range(51, 56), 11)
        cls.prior = pretend_prior(cls.op, cls.inv, cls.arrays)
        cls.own, cls.cells = pretend_records(cls.inv, cls.arrays, cls.prior)
        cls.tmp = tempfile.TemporaryDirectory()
        cls.cache = Path(cls.tmp.name) / "cache"
        cls.cache.mkdir()
        cls.rows, cls.foods, cls.checks = R.prepare(cls.op, cls.inv, cls.arrays, cls.cache)
        cls.kept = R.load_cache(cls.inv, cls.arrays, cls.rows, cls.cache)
        cls.got, cls.gates, cls.extra = R.capture(cls.op, cls.inv, cls.arrays, list(cls.kept), cls.rows, cls.prior,
                                                  Path(cls.tmp.name) / "s.jsonl", Path(cls.tmp.name) / "arrivals")

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_gates(self):
        g = {**R.forecast_gates(self.rows, self.checks), **R.DM.prior_gates(self.rows, self.prior),
             **R.earlier_gates(self.rows, self.own, self.cells, self.cells)}
        self.assertTrue(all(g.values()), g)
        self.assertEqual([k for k, v in self.gates.items() if v is not True], ["rows_complete"])       # 250 rows, not 750
        self.assertGreater(max(f["scale"] for f in self.foods), 1.3)
        self.assertLess(min(f["scale"] for f in self.foods), .8)

    def test_gates_catch_wrong_pairing(self):
        for t, k, h, v in ((0, (51, "X", "hist_N"), "cue_sha256", "0"), (0, (51, "X", "hist_N"), "gain", 9.0), (0, (51, "X", "blind"), "displacement_sha256", "0"),
                           (1, (51, "X", 52, "N"), "donor_food_sha256", "0"), (2, (51, "X", 52, "N"), "food_sha256", "0"), (2, (51, "X", None, "blind"), "fraction", 0.0)):
            bad = [dict(self.own), dict(self.cells), dict(self.cells)]
            bad[t][k] = dict(bad[t][k], **{h: v})
            self.assertFalse(all(R.earlier_gates(self.rows, *bad).values()), (t, k, h))

    def test_every_row_against_a_separate_calculation(self):
        by_state = {(r["seed"], r["side"]): a for r, a in zip(self.inv, self.arrays)}
        A, G, F = by_state[(52, "Y")]
        rows = [r for r in self.got if (r["seed"], r["side"]) == (52, "Y")]
        self.assertEqual([(r["donor"], r["arm"]) for r in rows],
                         [(d, a) for d in (51, 53, 54, 55) for a in ("H", "N", "E", "S", "W", "mean")] + [(None, "blind")])
        stack = np.load(Path(self.tmp.name) / "arrivals/52Y.npy")
        self.assertEqual((stack.shape, stack.dtype.str), ((25, 128, 128), "<f8"))
        for i, r in enumerate(rows):
            self.assertEqual((r["arrival_sha256"], r["food_sha256"]), (R.RC.digest(stack[i]), R.RC.digest(F)))
            if r["arm"] == "blind":
                self.assertEqual([r[k] for k in ("gain", "cue_sha256", "features_sha256", "donor_food_sha256", "scale", "unscaled_cue_sha256")], [0.0] + [None] * 5)
                d = self.op.env["flows"](A, G, F, self.op.off_cfg)
            else:
                X = by_state[(r["donor"], "Y")][2]
                s = math.fsum(X.ravel().tolist()) / math.fsum(F.ravel().tolist())
                self.assertEqual((r["gain"], r["donor_food_sha256"], r["scale"]), (10.0, R.RC.digest(X), s))
                cue = R.BM.recipe(f"hist_{r['arm']}", A, F) * s
                self.assertEqual(r["cue_sha256"], R.RC.digest(cue))
                f = self.op.features(cue)
                if r["arm"] == "mean":
                    f = np.broadcast_to(f.mean((1, 2))[:, None, None], f.shape)
                self.assertEqual(r["features_sha256"], R.RC.digest(f))
                d = self.op.drive(A, G, f) if r["arm"] == "mean" else self.op.env["flows"](A, G, cue, self.op.cfg)
            self.assertLess(abs(r["fraction"] - T.eaten_fraction(T.scatter(A, *d), F)), TOL)
            want = R.TF.forecast(A, F, d, self.op.blind(A, G), .05, .3)["Rhat"]
            fz = next(q for q in self.rows if all(q[k] == r[k] for k in ("seed", "side", "donor", "arm")))
            self.assertLess(abs(fz["pred"] - want), 1e-15)

    def test_mean_signal_is_not_a_flat_map_nor_a_scaled_earlier_feature(self):
        A, G, F = self.arrays[0]
        c = R.total_cue(A, F, 1.5)
        f = self.op.features(c).mean((1, 2))
        self.assertGreater(np.abs(f - self.op.features(np.full_like(c, c.mean())).mean((1, 2))).max(), 1e-6)
        self.assertGreater(np.abs(f - 1.5 * self.op.features(R.own_map(A, F)).mean((1, 2))).max(), 1e-6)

    def test_payoff_geometry_change_leaves_cue_and_motion(self):
        A, G, F = self.arrays[0]
        F2 = np.roll(F, (9, 5), (0, 1))
        arrays = [(A, G, F2)] + self.arrays[1:]
        for i, r in enumerate(R.sense_state(self.op, A, G, F2, R.donor_totals(self.inv, arrays, 0))):
            self.assertEqual((r["cue_sha256"], r["displacement_sha256"], r["scale"]),
                             tuple(self.rows[i][k] for k in ("cue_sha256", "displacement_sha256", "scale")))
        meal = R.BM.eat(self.op, A, self.op.arrive(A, G, *self.kept[0]["displacement"][7])[0], F2)[0]
        self.assertEqual(meal["arrival_sha256"], self.got[7]["arrival_sha256"])
        self.assertNotEqual(meal["fraction"], self.got[7]["fraction"])

    def test_changed_donor_total_changes_the_signal(self):
        A, G, F = self.arrays[0]
        a, g, X = self.arrays[2]
        donors = R.donor_totals(self.inv, self.arrays[:2] + [(a, g, 1.5 * X)] + self.arrays[3:], 0)
        self.assertAlmostEqual(donors[52][0] / self.rows[0]["scale"], 1.5, delta=1e-12)
        r = R.sense_state(self.op, A, G, F, {52: donors[52]})[0]
        self.assertNotEqual(r["displacement_sha256"], self.rows[0]["displacement_sha256"])

    def test_joint_translation(self):
        roll = lambda x: np.roll(x, (2, 3), (-2, -1))
        A, G, F = self.arrays[0]
        r = R.sense_state(self.op, roll(A), roll(G), roll(F), {52: (self.rows[0]["scale"], "x")})[1]
        self.assertTrue(np.array_equal(r["cue"], roll(self.kept[0]["cues"][1])))
        got = R.BM.eat(self.op, roll(A), self.op.arrive(roll(A), roll(G), *r["displacement"])[0], roll(F))[0]
        self.assertLess(abs(got["fraction"] - self.got[1]["fraction"]), TOL)

    def test_forecast_phase_blocks_outcomes(self):
        A, G, F = self.arrays[0]
        d = self.kept[0]["displacement"][0]
        with R.RC.forecast_only(self.op):
            for call in (lambda: self.op.arrive(A, G, *d), lambda: self.op.meal(A, F),
                         lambda: self.op.env["step"](A, G, F, self.op.cfg), lambda: self.op.nu.react_stats(A, F, self.op.food),
                         lambda: self.op.nu.diffuse(F, .1), lambda: self.op.nf.rollout(),
                         lambda: self.op.nf.reintegrate(A, G, *d, self.op.cfg)):
                with self.assertRaises(R.RC.OutcomeBlocked):
                    call()

    def test_stream_equals_rows_and_no_second_capture(self):
        t = Path(self.tmp.name)
        self.assertEqual([json.loads(x) for x in (t / "s.jsonl").read_text().splitlines()], self.got)
        self.assertIn('"complete": true', (t / "s.controls.jsonl").read_text())
        for stream, folder in ((t / "s.jsonl", t / "other"), (t / "new.jsonl", t / "arrivals")):
            with self.assertRaises(R.GateError):
                R.capture(self.op, self.inv, self.arrays, list(self.kept), self.rows, self.prior, stream, folder)

    def test_swapped_motion_or_wrong_scale_is_refused_before_an_arrival(self):
        good = np.load(self.cache / "51X.npy")
        for bad in (good[[0, 2, 1] + list(range(3, 25))], good[[6] + list(range(1, 6)) + [0] + list(range(7, 25))], good[:24]):
            with tempfile.TemporaryDirectory() as t:
                np.save(Path(t) / "51X.npy", bad)
                with self.assertRaises(R.GateError):
                    R.load_cache(self.inv[:1], self.arrays, self.rows[:25], Path(t), full=self.inv)
        with tempfile.TemporaryDirectory() as t, self.assertRaises(FileNotFoundError):
            R.load_cache(self.inv[:1], self.arrays, self.rows[:25], Path(t), full=self.inv)
        for h, v in (("scale", math.nextafter(self.rows[3]["scale"], 9)), ("unscaled_cue_sha256", "0"), ("donor_food_sha256", "0")):
            wrong = [dict(r) for r in self.rows[:25]]
            wrong[3][h] = v
            with self.assertRaises(R.GateError):
                R.load_cache(self.inv[:1], self.arrays, wrong, self.cache, full=self.inv)
        kept = dict(self.kept[0], displacement=self.kept[0]["displacement"][::-1])
        with tempfile.TemporaryDirectory() as t:
            with self.assertRaises(R.GateError):
                R.capture(self.op, self.inv[:1], self.arrays, [kept], self.rows, self.prior, Path(t) / "s.jsonl", Path(t) / "arrivals")
            self.assertEqual((Path(t) / "s.jsonl").read_text(), "")
            self.assertIn("failed_phase", (Path(t) / "s.controls.jsonl").read_text())

    def test_wrong_normalization_fails_the_cue_checks(self):
        saved = R.total_cue
        for fault in (lambda A, F, s: saved(A, F, 1 / s), lambda A, F, s: saved(A, F, 1.0),
                      lambda A, F, s: np.minimum(saved(A, F, s), .9 * s * F.max())):
            try:
                R.total_cue = fault
                c = R.prepare(self.op, self.inv, self.arrays, only=(2,))[2][0]
            finally:
                R.total_cue = saved
            self.assertFalse(c["cues_match_second_recipe"] or c["cue_is_own_map_times_scale"] or c["scaled_total_relative"] < TOL)


class Refusals(unittest.TestCase):
    def test_locations_and_time(self):
        for bad in (HERE / "x.jsonl", Path("/tmp/x.json")):
            with self.assertRaises(R.GateError):
                R.DM.outside(bad)
        with self.assertRaises(R.GateError):
            R.DM.outside(HERE / "cache", suffix="")
        for late in ((R.DM.START_BY + 1, 5), (5, R.DM.START_BY + 1)):
            with self.assertRaises(R.GateError):
                R.DM.time_budget(*late)

    def test_wrong_commit_is_refused(self):
        with self.assertRaises(R.GateError):
            R.at_freeze("0" * 40, Path("/nonexistent/s.jsonl"))


if __name__ == "__main__":
    unittest.main()
