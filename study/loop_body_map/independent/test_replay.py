import unittest
from pathlib import Path

import numpy as np

import replay as R

STATE = Path(__file__).resolve().parents[3] / "density/results/modal-61-65/records/61/normal_on.npz"


class Schedule(unittest.TestCase):
    def test_real_leg_boundaries(self):
        cw = {1: (-1, 0), 500: (-1, 0), 501: (-2, 0), 15500: (-31, 0), 16000: (-32, 0),
              16001: (-32, 1), 32000: (-32, 32), 32001: (-31, 32), 48000: (0, 32), 48001: (0, 31),
              63500: (0, 1), 63501: (0, 0), 64000: (0, 0), 64001: (0, 0), 80000: (0, 0)}
        ccw = {1: (0, 1), 500: (0, 1), 501: (0, 2), 15500: (0, 31), 16000: (0, 32), 16001: (-1, 32),
               32000: (-32, 32), 32001: (-32, 31), 48000: (-32, 0), 48001: (-31, 0),
               63500: (-1, 0), 63501: (0, 0), 64000: (0, 0), 80000: (0, 0)}
        for copy, table in (("cw", cw), ("ccw", ccw)):
            for s, want in table.items():
                self.assertEqual(R.offset(copy, s, R.REAL), want, (copy, s))

    def test_every_step_moves_at_most_one_cell(self):
        for copy in R.LOOPS:
            path = [R.offset(copy, s, R.PRACTICE) for s in range(R.PRACTICE.steps + 1)]
            steps = {abs(a[0] - b[0]) + abs(a[1] - b[1]) for a, b in zip(path, path[1:])}
            self.assertEqual(steps, {0, 1})
            self.assertEqual(path[-1], (0, 0))

    def test_still_copies_and_plans(self):
        for copy in ("home", "food", "twin"):
            self.assertEqual(R.offset(copy, 16001, R.REAL), (0, 0))
        self.assertEqual((R.REAL.steps, R.PRACTICE.steps), (80000, 1000))
        self.assertEqual(R.senses("food", 1, 2, R.REAL), [None, None])
        self.assertRaises(ValueError, R.offset, "north", 1, R.REAL)


class BodyMap(unittest.TestCase):
    def test_ties_average_the_levels(self):
        A = np.zeros((3, 2, 2))
        A[0] = [[0.0, 0.0], [1.0, 2.0]]
        M = R.fixed_body_mirror(A)
        ladder = np.linspace(0.012, 0.021, 4)[::-1]
        self.assertEqual(M[0, 0], M[0, 1])
        self.assertAlmostEqual(M[0, 0], ladder[:2].mean(), delta=1e-16)
        self.assertEqual((M[1, 0], M[1, 1]), (ladder[2], ladder[3]))

    def test_twin_is_tiny_and_seeded(self):
        A = np.ones((3, 4, 4))
        B = R.start_body("twin", A)
        self.assertTrue(0 < np.abs(B - A).max() < 1e-8)
        np.testing.assert_array_equal(B, R.start_body("twin", A))
        self.assertIs(R.start_body("home", A), A)


class RealStep(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.engine = R.Engine()
        with np.load(STATE, allow_pickle=False) as z:
            cls.state = (z["A"], z["G"], z["F"])

    def test_conserves_body_plus_food_and_stays_non_negative(self):
        A, G, F, eaten, decayed = self.engine.step(*self.state, self.engine.cue(self.state[2]))
        total = self.state[0].sum() + self.state[2].sum()
        self.assertLess(abs(A.sum() + F.sum() - total) / total, 1e-12)
        self.assertGreaterEqual(min(A.min(), F.min()), 0.0)
        self.assertGreater(min(eaten, decayed), 0.0)

    def test_run_uses_live_food_or_the_shifted_map(self):
        M = R.fixed_body_mirror(self.state[0])
        live = self.engine.run(self.state, M, [None])
        np.testing.assert_array_equal(live[0], self.engine.step(*self.state, self.engine.cue(self.state[2]))[0])
        moved = self.engine.run(self.state, M, [(-1, 0)])
        np.testing.assert_array_equal(
            moved[0], self.engine.step(*self.state, self.engine.cue(np.roll(M, -1, 0)))[0])
        self.assertGreater(np.abs(moved[0] - live[0]).max(), 0.0)


if __name__ == "__main__":
    unittest.main()
