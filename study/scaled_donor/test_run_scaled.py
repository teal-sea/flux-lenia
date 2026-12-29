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


R = _load("run_scaled", HERE / "run_scaled.py")
D = _load("donor_mirror_tests", HERE.parent / "donor_mirror/test_run_donor.py")
T, TOL = D.T, 1e-12
synthetic, pretend_prior = D.synthetic, D.pretend_prior


def world(seeds, first=0):
    """Made-up archive whose food totals differ clearly between seeds."""
    inv, arrays = D.world(seeds, first)
    arrays = [(A, G, F * (1 + .15 * (i % 7))) for i, (A, G, F) in enumerate(arrays)]
    return [dict(r, state_sha256=R.RR.state_digest(*a)) for r, a in zip(inv, arrays)], arrays


def pretend_unscaled(inv, arrays, prior):
    """Identity fields that an unscaled study of the same made-up states would have recorded."""
    out = {}
    for i, (r, (A, G, F)) in enumerate(zip(inv, arrays)):
        old = prior[(r["seed"], r["side"])]
        same = {k: old[k] for k in ("state_sha256", "food_sha256")}
        foods = R.DM.donor_foods(inv, arrays, i)
        for d, a in R.SC.state_arms(r["seed"]):
            blind = a == "blind"
            out[(r["seed"], r["side"], d, a)] = dict(
                old, gain=0.0, donor_food_sha256=None, cue_sha256=None) if blind else dict(
                same, gain=10.0, donor_food_sha256=R.RC.digest(foods[d]),
                cue_sha256=R.RC.digest(R.place(R.DM.rank_cue(A, foods[d]), a)))
    return out


class Cues(unittest.TestCase):
    def setUp(self):
        (self.A, self.G, self.F), (_, _, self.D) = synthetic(1), synthetic(2)
        self.F = self.F * 1.7
        self.s = R.scale_of(self.F, self.D)
        self.a = self.A.sum(0)

    def test_scale_is_recipient_over_donor_with_exact_sums(self):
        self.assertEqual(self.s, math.fsum(map(float, self.F.ravel())) / math.fsum(map(float, self.D.ravel())))
        self.assertGreater(self.s, 1.2)
        self.assertEqual(R.total(np.array([[1e16, 1.0], [-1e16, 1.0]])), 2.0)

    def test_scaled_cue_total_order_and_ratio(self):
        c = R.rank_cue(self.A, self.D, self.s)
        self.assertLess(abs(R.total(c) / R.total(self.F) - 1), TOL)
        self.assertEqual((c.dtype, c.flags["C_CONTIGUOUS"]), (np.float64, True))
        self.assertTrue(np.array_equal(c.ravel()[np.argsort(self.a.ravel())], self.s * np.sort(self.D.ravel())[::-1]))
        self.assertTrue(np.array_equal(c, self.s * R.DM.rank_cue(self.A, self.D)))
        self.assertEqual(c.ravel()[self.a.argmax()], self.s * self.D.min())

    def test_scale_one_is_the_unscaled_map(self):
        self.assertTrue(np.array_equal(R.rank_cue(self.A, self.D, 1.0), R.DM.rank_cue(self.A, self.D)))
        self.assertEqual(R.scale_of(self.F, self.F[::-1]), 1.0)

    def test_recipient_food_enters_only_as_a_total(self):
        c = R.rank_cue(self.A, self.D, self.s)
        mixed = np.random.default_rng(3).permutation(self.F.ravel()).reshape(128, 128)
        self.assertEqual(R.scale_of(mixed, self.D), self.s)
        twice = R.rank_cue(self.A, self.D, R.scale_of(2 * mixed, self.D))
        self.assertTrue(np.array_equal(twice, 2 * c))

    def test_donor_places_do_not_matter(self):
        mixed = np.random.default_rng(4).permutation(self.D.ravel()).reshape(128, 128)
        self.assertEqual(R.scale_of(self.F, mixed), self.s)
        self.assertTrue(np.array_equal(R.rank_cue(self.A, mixed, self.s), R.rank_cue(self.A, self.D, self.s)))

    def test_no_clipping_or_recentering(self):
        for k in (1e6, 1e-6):
            s = R.scale_of(k * self.F, self.D)
            c = R.rank_cue(self.A, self.D, s)
            self.assertEqual((c.max(), c.min()), (s * self.D.max(), s * self.D.min()))
            self.assertAlmostEqual(c.std() / c.mean(), self.D.std() / self.D.mean(), delta=1e-10)
        self.assertGreater(R.rank_cue(self.A, self.D, 1e6).max(), 1e3)

    def test_second_recipe_and_shifts(self):
        c = R.rank_cue(self.A, self.D, self.s)
        for arm, at in (("H", (0, 0)), ("N", (-32, 0)), ("E", (0, 32)), ("S", (32, 0)), ("W", (0, -32)), ("mean", (0, 0))):
            self.assertTrue(np.array_equal(R.place(c, arm), np.roll(c, at, (0, 1))), arm)
            self.assertTrue(np.array_equal(R.second_recipe(arm, self.A, self.D, self.s), R.place(c, arm)), arm)

    def test_bad_totals_and_ties_are_refused(self):
        for bad in (0 * self.D, -self.D, np.full_like(self.D, np.inf)):
            with self.assertRaises((R.GateError, ZeroDivisionError)):
                R.scale_of(self.F, bad)
        A = self.A.copy()
        A[:, 3, 4] = A[:, 90, 7]
        with self.assertRaises(R.GateError):
            R.rank_cue(A, self.D, self.s)


class Archive(unittest.TestCase):
    def test_pins_and_records(self):
        g = R.base_gates()
        self.assertTrue(all(v is True for v in g.values()), g)
        u = R.unscaled_rows()
        self.assertEqual((list(u), u[(51, "X", None, "blind")]["fraction"]), (R.SC.KEYS, 0.005504711927389566))


class Engine(unittest.TestCase):
    """One made-up group of five seeds through forecast, cache and capture."""
    @classmethod
    def setUpClass(cls):
        cls.op = R.RC.build_operator()
        cls.inv, cls.arrays = world(range(51, 56), 11)
        cls.prior = pretend_prior(cls.op, cls.inv, cls.arrays)
        cls.unscaled = pretend_unscaled(cls.inv, cls.arrays, cls.prior)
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
             **R.unscaled_gates(self.rows, self.unscaled)}
        self.assertTrue(all(g.values()), g)
        self.assertEqual([k for k, v in self.gates.items() if v is not True], ["rows_complete"])
        self.assertGreater(max(f["scale"] for f in self.foods), 1.3)
        self.assertLess(min(f["scale"] for f in self.foods), .8)

    def test_unscaled_gates_catch_wrong_pairing(self):
        for h, v in (("cue_sha256", "0"), ("donor_food_sha256", "0"), ("gain", 9.0), ("food_sha256", "0")):
            bad = dict(self.unscaled)
            bad[(51, "X", 52, "N")] = dict(bad[(51, "X", 52, "N")], **{h: v})
            self.assertFalse(all(R.unscaled_gates(self.rows, bad).values()), h)

    def test_every_row_against_a_separate_calculation(self):
        by_state = {(r["seed"], r["side"]): a for r, a in zip(self.inv, self.arrays)}
        A, G, F = by_state[(52, "Y")]
        rows = [r for r in self.got if (r["seed"], r["side"]) == (52, "Y")]
        self.assertEqual([(r["donor"], r["arm"]) for r in rows],
                         [(d, a) for d in (51, 53, 54, 55) for a in ("H", "N", "E", "S", "W", "mean")] + [(None, "blind")])
        stack = np.load(Path(self.tmp.name) / "arrivals/52Y.npy")
        self.assertEqual((stack.shape, stack.dtype.str), ((25, 128, 128), "<f8"))
        for i, r in enumerate(rows):
            self.assertEqual(r["arrival_sha256"], R.RC.digest(stack[i]))
            self.assertEqual(r["food_sha256"], R.RC.digest(F))
            if r["arm"] == "blind":
                self.assertEqual([r[k] for k in ("gain", "cue_sha256", "features_sha256", "donor_food_sha256", "scale",
                                                 "unscaled_cue_sha256")], [0.0] + [None] * 5)
                d = self.op.env["flows"](A, G, F, self.op.off_cfg)
            else:
                X = by_state[(r["donor"], "Y")][2]
                s = math.fsum(F.ravel().tolist()) / math.fsum(X.ravel().tolist())
                self.assertEqual((r["gain"], r["donor_food_sha256"], r["scale"]), (10.0, R.RC.digest(X), s))
                cue = R.DM.second_recipe(r["arm"], A, X) * s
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

    def test_matched_total_does_not_match_the_mean_signal(self):
        # the sensor is nonlinear: equal map totals need not give equal feature averages
        A, G, F = self.arrays[0]
        X = self.arrays[2][2] ** 2
        c = R.rank_cue(A, X, R.scale_of(F, X))
        own = R.DM.rank_cue(A, F)
        self.assertLess(abs(c.mean() / own.mean() - 1), TOL)
        self.assertGreater(np.abs(self.op.features(c).mean((1, 2)) - self.op.features(own).mean((1, 2))).max(), 1e-6)

    def test_mean_signal_is_not_a_flat_map(self):
        A, G, F = self.arrays[0]
        c = R.rank_cue(A, self.arrays[2][2], R.scale_of(F, self.arrays[2][2]))
        f, flat = self.op.features(c), self.op.features(np.full_like(c, c.mean()))
        self.assertGreater(np.abs(f.mean((1, 2)) - flat.mean((1, 2))).max(), 1e-6)

    def test_payoff_geometry_change_leaves_cue_and_motion(self):
        A, G, F = self.arrays[0]
        arrays = [(A, G, np.roll(F, (9, 5), (0, 1)))] + self.arrays[1:]
        recs = R.sense_state(self.op, A, G, *R.scaled_donors(self.inv, arrays, 0))
        for i, r in enumerate(recs):
            self.assertEqual((r["cue_sha256"], r["displacement_sha256"], r["scale"]),
                             tuple(self.rows[i][k] for k in ("cue_sha256", "displacement_sha256", "scale")))
        meal = R.BM.eat(self.op, A, self.op.arrive(A, G, *self.kept[0]["displacement"][7])[0], arrays[0][2])[0]
        self.assertEqual(meal["arrival_sha256"], self.got[7]["arrival_sha256"])
        self.assertNotEqual(meal["fraction"], self.got[7]["fraction"])

    def test_changed_total_changes_the_signal(self):
        A, G, F = self.arrays[0]
        foods, scales = R.scaled_donors(self.inv, [(A, G, 1.5 * F)] + self.arrays[1:], 0)
        self.assertAlmostEqual(scales[52] / self.rows[0]["scale"], 1.5, delta=1e-12)
        r = R.sense_state(self.op, A, G, {52: foods[52]}, {52: scales[52]})[0]
        self.assertNotEqual(r["displacement_sha256"], self.rows[0]["displacement_sha256"])

    def test_joint_translation(self):
        roll = lambda x: np.roll(x, (2, 3), (-2, -1))
        A, G, F = self.arrays[0]
        r = R.sense_state(self.op, roll(A), roll(G), {52: self.arrays[2][2]}, {52: self.rows[0]["scale"]})[1]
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
        with self.assertRaises(R.GateError):
            R.capture(self.op, self.inv, self.arrays, list(self.kept), self.rows, self.prior, t / "s.jsonl", t / "other")

    def test_swapped_motion_or_wrong_scale_is_refused_before_an_arrival(self):
        good = np.load(self.cache / "51X.npy")
        for i, j in ((1, 2), (0, 6)):
            with tempfile.TemporaryDirectory() as t:
                bad = good.copy()
                bad[[i, j]] = good[[j, i]]
                np.save(Path(t) / "51X.npy", bad)
                with self.assertRaises(R.GateError):
                    R.load_cache(self.inv[:1], self.arrays, self.rows[:25], Path(t), full=self.inv)
        wrong = [dict(r) for r in self.rows[:25]]
        wrong[3]["scale"] *= 1 + 1e-15
        with self.assertRaises(R.GateError):
            R.load_cache(self.inv[:1], self.arrays, wrong, self.cache, full=self.inv)
        kept = dict(self.kept[0], displacement=self.kept[0]["displacement"][::-1])
        with tempfile.TemporaryDirectory() as t:
            with self.assertRaises(R.GateError):
                R.capture(self.op, self.inv[:1], self.arrays, [kept], self.rows, self.prior, Path(t) / "s.jsonl", Path(t) / "arrivals")
            self.assertEqual((Path(t) / "s.jsonl").read_text(), "")
            self.assertIn("failed_phase", (Path(t) / "s.controls.jsonl").read_text())

    def test_wrong_normalization_fails_the_cue_checks(self):
        saved = R.rank_cue
        for fault in (lambda A, X, s: saved(A, X, 1 / s), lambda A, X, s: saved(A, X, 1.0),
                      lambda A, X, s: np.minimum(saved(A, X, s), .9 * s * X.max())):
            try:
                R.rank_cue = fault
                c = R.prepare(self.op, self.inv, self.arrays, only=(2,))[2][0]
            finally:
                R.rank_cue = saved
            self.assertFalse(c["cues_match_second_recipe"])
            self.assertFalse(c["cue_is_unscaled_map_times_scale"])
            self.assertFalse(c["scaled_total_relative"] < TOL)


class Refusals(unittest.TestCase):
    def test_locations_and_time(self):
        for bad in (HERE / "x.jsonl", Path("/tmp/x.json")):
            with self.assertRaises(R.GateError):
                R.DM.outside(bad)
        with self.assertRaises(R.GateError):
            R.DM.outside(HERE / "cache", suffix="")
        for late in ((R.START_BY + 1, 5), (5, R.START_BY + 1)):
            with self.assertRaises(R.GateError):
                R.DM.time_budget(*late)


if __name__ == "__main__":
    unittest.main()
