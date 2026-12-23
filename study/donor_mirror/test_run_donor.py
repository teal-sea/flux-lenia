"""Cue, operator, forecast, cache, capture and refusal tests. Made-up 128x128 fields only: no saved state
is given to a cue, a flow, a forecast, an arrival or a meal here. One archive test reads identities."""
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


R = _load("run_donor", HERE / "run_donor.py")
T = _load("cue_accuracy_tests", HERE.parent / "cue_accuracy/test_run_cue.py")
TOL = 1e-12


def synthetic(seed):
    A, G, F = T.synthetic(seed)
    return A + 1e-4 * np.random.default_rng(900 + seed).random(A.shape), G, F     # no equal densities


def world(seeds, first=0):
    """Made-up archive: inventory, arrays and the blind record of a pretend earlier study."""
    inv, arrays = [], []
    for i, (s, x) in enumerate((s, x) for s in seeds for x in "XY"):
        arrays.append(synthetic(first + i))
        inv.append({"seed": s, "side": x, "state_sha256": R.RR.state_digest(*arrays[-1])})
    return inv, arrays


def pretend_prior(op, inv, arrays):
    out = {}
    for r, (A, G, F) in zip(inv, arrays):
        d = op.blind(A, G)
        meal, _ = R.BM.eat(op, A, op.arrive(A, G, *d)[0], F)
        out[(r["seed"], r["side"])] = {"fraction": meal["fraction"], "arrival_sha256": meal["arrival_sha256"],
                                       "displacement_sha256": R.RC.digest(np.stack(d)),
                                       "food_sha256": R.RC.digest(F), "state_sha256": r["state_sha256"]}
    return out


class Cues(unittest.TestCase):
    def setUp(self):
        (self.A, self.G, self.F), (_, _, self.D) = synthetic(1), synthetic(2)
        self.a = self.A.sum(0)

    def test_order_values_and_type(self):
        c = R.rank_cue(self.A, self.D)
        self.assertTrue(np.array_equal(c.ravel()[np.argsort(self.a.ravel())], np.sort(self.D.ravel())[::-1]))
        self.assertEqual((c.dtype, c.flags["C_CONTIGUOUS"]), (np.float64, True))
        self.assertEqual(c.ravel()[self.a.argmax()], self.D.min())
        self.assertTrue(np.array_equal(R.rank_cue(self.A, self.F), R.BM.family_maps(self.A, self.F)["hist"]))

    def test_only_the_donor_histogram_matters(self):
        c = R.rank_cue(self.A, self.D)
        mixed = np.random.default_rng(3).permutation(self.D.ravel()).reshape(128, 128)
        self.assertTrue(np.array_equal(R.rank_cue(self.A, mixed), c))
        self.assertFalse(np.array_equal(R.rank_cue(self.A, 1.5 * self.D), c))      # raw scale is kept

    def test_ties_are_refused(self):
        A = self.A.copy()
        A[:, 3, 4] = A[:, 90, 7]
        with self.assertRaises(R.GateError):
            R.rank_cue(A, self.D)

    def test_second_recipe(self):
        c = R.rank_cue(self.A, self.D)
        for arm in R.SC.ARMS:
            self.assertTrue(np.array_equal(R.second_recipe(arm, self.A, self.D), R.place(c, arm)), arm)

    def test_donor_foods_same_side_same_group(self):
        inv = [{"seed": s, "side": x} for s in range(51, 66) for x in "XY"]
        arrays = [(None, None, (r["seed"], r["side"])) for r in inv]
        for i, r in enumerate(inv):
            got = R.donor_foods(inv, arrays, i)
            want = [s for s in range(51, 66) if (s - 51) // 5 == (r["seed"] - 51) // 5 and s != r["seed"]]
            self.assertEqual(got, {d: (d, r["side"]) for d in want})


class Archive(unittest.TestCase):
    def test_pins_and_known_blind(self):
        self.assertTrue(all(v is True for v in R.base_gates().values()), R.base_gates())
        p = R.prior_blind()
        self.assertEqual((len(p), p[(51, "X")]["fraction"]), (30, 0.005504711927389566))


class Engine(unittest.TestCase):
    """One made-up group of five seeds through forecast, cache and capture."""
    @classmethod
    def setUpClass(cls):
        cls.op = R.RC.build_operator()
        cls.inv, cls.arrays = world(range(51, 56), 11)
        cls.prior = pretend_prior(cls.op, cls.inv, cls.arrays)
        cls.tmp = tempfile.TemporaryDirectory()
        cls.cache = Path(cls.tmp.name) / "cache"
        cls.cache.mkdir()
        cls.rows, cls.foods, cls.checks = R.prepare(cls.op, cls.inv, cls.arrays, cls.cache)
        cls.kept = R.load_cache(cls.inv, cls.arrays, cls.rows, cls.cache)
        cls.got, cls.gates, cls.extra = R.capture(cls.op, cls.inv, cls.arrays, list(cls.kept), cls.rows,
                                                  cls.prior, Path(cls.tmp.name) / "s.jsonl",
                                                  Path(cls.tmp.name) / "arrivals")

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_gates(self):
        g = {**R.forecast_gates(self.rows, self.checks), **R.prior_gates(self.rows, self.prior)}
        self.assertTrue(all(g.values()), g)
        self.assertEqual([k for k, v in self.gates.items() if v is not True], ["rows_complete"])

    def test_every_row_against_a_separate_calculation(self):
        by_state = {(r["seed"], r["side"]): a for r, a in zip(self.inv, self.arrays)}
        A, G, F = by_state[(52, "Y")]
        rows = [r for r in self.got if (r["seed"], r["side"]) == (52, "Y")]
        self.assertEqual([(r["donor"], r["arm"]) for r in rows],
                         [(d, a) for d in (51, 53, 54, 55) for a in ("H", "N", "E", "S", "W", "mean")]
                         + [(None, "blind")])
        stack = np.load(Path(self.tmp.name) / "arrivals/52Y.npy")
        self.assertEqual((stack.shape, stack.dtype.str), ((25, 128, 128), "<f8"))
        for i, r in enumerate(rows):
            self.assertEqual(r["arrival_sha256"], R.RC.digest(stack[i]))
            self.assertEqual(r["food_sha256"], R.RC.digest(F))
            if r["arm"] == "blind":
                self.assertEqual((r["gain"], r["cue_sha256"], r["features_sha256"], r["donor_food_sha256"]),
                                 (0.0, None, None, None))
                d = self.op.env["flows"](A, G, F, self.op.off_cfg)
            else:
                D = by_state[(r["donor"], "Y")][2]
                self.assertEqual((r["gain"], r["donor_food_sha256"]), (10.0, R.RC.digest(D)))
                cue = R.second_recipe(r["arm"], A, D)
                self.assertEqual(r["cue_sha256"], R.RC.digest(cue))
                f = self.op.features(cue)
                if r["arm"] == "mean":
                    f = np.broadcast_to(f.mean((1, 2))[:, None, None], f.shape)
                self.assertEqual(r["features_sha256"], R.RC.digest(f))
                d = (self.op.drive(A, G, f) if r["arm"] == "mean" else
                     self.op.env["flows"](A, G, cue, self.op.cfg))
            self.assertLess(abs(r["fraction"] - T.eaten_fraction(T.scatter(A, *d), F)), TOL)
            want = R.TF.forecast(A, F, d, self.op.blind(A, G), .05, .3)["Rhat"]
            fz = next(q for q in self.rows if all(q[k] == r[k] for k in ("seed", "side", "donor", "arm")))
            self.assertLess(abs(fz["pred"] - want), 1e-15)

    def test_mean_signal_is_not_a_flat_map(self):
        A, G, F = self.arrays[0]
        c = R.rank_cue(A, self.arrays[2][2])
        f, flat = self.op.features(c), self.op.features(np.full_like(c, c.mean()))
        self.assertGreater(np.abs(f.mean((1, 2)) - flat.mean((1, 2))).max(), 1e-6)

    def test_payoff_change_leaves_cue_and_motion(self):
        A, G, F = self.arrays[0]
        arrays = [(A, G, np.roll(F, (9, 5), (0, 1)) * 1.3)] + self.arrays[1:]
        recs = R.sense_state(self.op, A, G, R.donor_foods(self.inv, arrays, 0))
        d2, meal = self.kept[0]["displacement"], []
        for i, r in enumerate(recs):
            self.assertEqual(r["cue_sha256"], self.rows[i]["cue_sha256"])
            self.assertEqual(r["displacement_sha256"], self.rows[i]["displacement_sha256"])
            if i in (0, 7):
                meal = R.BM.eat(self.op, A, self.op.arrive(A, G, *d2[i])[0], arrays[0][2])[0]
                self.assertEqual(meal["arrival_sha256"], self.got[i]["arrival_sha256"])
                self.assertNotEqual(meal["fraction"], self.got[i]["fraction"])

    def test_joint_translation(self):
        roll = lambda x: np.roll(x, (2, 3), (-2, -1))
        A, G, F = self.arrays[0]
        r = R.sense_state(self.op, roll(A), roll(G), {52: self.arrays[2][2]})[1]
        self.assertTrue(np.array_equal(r["cue"], roll(self.kept[0]["cues"][1])))
        got = R.BM.eat(self.op, roll(A), self.op.arrive(roll(A), roll(G), *r["displacement"])[0], roll(F))[0]
        self.assertLess(abs(got["fraction"] - self.got[1]["fraction"]), TOL)

    def test_forecast_phase_blocks_outcomes(self):
        A, G, F = self.arrays[0]
        d = self.kept[0]["displacement"][0]
        with R.RC.forecast_only(self.op):
            for call in (lambda: self.op.arrive(A, G, *d), lambda: self.op.meal(A, F),
                         lambda: self.op.env["step"](A, G, F, self.op.cfg),
                         lambda: self.op.nu.react_stats(A, F, self.op.food),
                         lambda: self.op.nu.diffuse(F, .1), lambda: self.op.nf.rollout(),
                         lambda: self.op.nf.reintegrate(A, G, *d, self.op.cfg)):
                with self.assertRaises(R.RC.OutcomeBlocked):
                    call()

    def test_stream_equals_rows_and_no_second_capture(self):
        t = Path(self.tmp.name)
        self.assertEqual([json.loads(x) for x in (t / "s.jsonl").read_text().splitlines()], self.got)
        self.assertIn('"complete": true', (t / "s.controls.jsonl").read_text())
        with self.assertRaises(R.GateError):
            R.capture(self.op, self.inv, self.arrays, list(self.kept), self.rows, self.prior,
                      t / "s.jsonl", t / "other")

    def test_swapped_motion_or_donor_is_refused_before_an_arrival(self):
        good = np.load(self.cache / "51X.npy")
        for i, j in ((1, 2), (0, 6)):
            with tempfile.TemporaryDirectory() as t:
                bad = good.copy()
                bad[[i, j]] = good[[j, i]]
                np.save(Path(t) / "51X.npy", bad)
                with self.assertRaises(R.GateError):
                    R.load_cache(self.inv[:1], self.arrays, self.rows[:25], Path(t), full=self.inv)
        kept = dict(self.kept[0], displacement=self.kept[0]["displacement"][::-1])
        with tempfile.TemporaryDirectory() as t:
            with self.assertRaises(R.GateError):
                R.capture(self.op, self.inv[:1], self.arrays, [kept], self.rows, self.prior,
                          Path(t) / "s.jsonl", Path(t) / "arrivals")
            self.assertEqual((Path(t) / "s.jsonl").read_text(), "")
            self.assertIn("failed_phase", (Path(t) / "s.controls.jsonl").read_text())

    def test_wrong_donor_cues_fail_the_second_recipe(self):
        saved = R.rank_cue
        try:
            R.rank_cue = lambda A, D: saved(A, D * (1 + 1e-15))
            rows, _, checks = R.prepare(self.op, self.inv, self.arrays, only=(0,))
        finally:
            R.rank_cue = saved
        self.assertFalse(checks[0]["cues_match_second_recipe"])


class Refusals(unittest.TestCase):
    def test_locations_and_time(self):
        for bad in (HERE / "x.jsonl", Path("/tmp/x.json")):
            with self.assertRaises(R.GateError):
                R.outside(bad)
        with self.assertRaises(R.GateError):
            R.outside(HERE / "cache", suffix="")
        R.time_budget(R.START_BY - 1, 5)
        for late in ((R.START_BY + 1, 5), (5, R.START_BY + 1)):
            with self.assertRaises(R.GateError):
                R.time_budget(*late)


if __name__ == "__main__":
    unittest.main()
