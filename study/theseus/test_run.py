"""Controls for run.py. Toy transfers on synthetic fields; short engine controls on the outside
practice start when THESEUS_PRACTICE_START names its directory. No test seed is ever advanced.

    python -B study/theseus/test_run.py
"""
from __future__ import annotations

import contextlib
import importlib.util
import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

import numpy as np

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("theseus_run", HERE / "run.py")
R = importlib.util.module_from_spec(spec)
spec.loader.exec_module(R)
OLD = R.load_old()

import jax
import jax.numpy as jnp

jax.config.update("jax_enable_x64", True)
from engine import nutrient as nu

PRACTICE = os.environ.get("THESEUS_PRACTICE_START")
CFG = SimpleNamespace(window=1)
CENTER, SHAPE = (60, 70), (128, 128)


def masks(k):
    return tuple(R.disk(SHAPE, CENTER, R.TARGETS[d][k]) for d in ("cw", "ccw"))


def labels(P, Q):
    """Body-only labels on one channel, both counters starting as copies."""
    DA = np.stack([P, Q, P, Q, P, Q])[:, None]
    return DA, np.zeros((6,) + SHAPE)


@jax.jit
def rigid(DA, dy, dx):
    zero = jnp.zeros(DA.shape[1:])

    def body(_, d):
        return R.transport_labels(d, zero + dy, zero + dx, CFG)

    return jax.lax.fori_loop(0, 32, body, DA)


# Clockwise guide: up, right, down, left, then stay (unit displacement, 32 updates a leg).
TRIP = ((-1, 0), (0, 1), (1, 0), (0, -1), (0, 0))


def itinerary(DA, DF, moves=TRIP):
    """Carry and background fraction per order after each of the five inspections."""
    P0, Q0 = DA[0].sum() + DF[0].sum(), DA[1].sum() + DF[1].sum()
    rows = []
    for k, (dy, dx) in enumerate(moves):
        DA = np.asarray(rigid(jnp.asarray(DA), float(dy), float(dx)))
        DA, DF = R.filter_counters(DA, DF, masks(k))
        rows.append({d: ((DA[i].sum() + DF[i].sum()) / P0, (DA[i + 1].sum() + DF[i + 1].sum()) / Q0)
                     for d, i in (("cw", 2), ("ccw", 4))})
    return rows, DA


class Toys(unittest.TestCase):
    def test_disk_closed_and_wrapped(self):
        m = R.disk(SHAPE, (0, 0))
        self.assertTrue(m[8, 0] and m[-8, 0] and m[0, -8])
        self.assertFalse(m[9, 0] or m[8, 1])
        self.assertEqual(R.disk(SHAPE, (5, 5), (-32, 0))[101, 5], True)
        self.assertEqual(R.body_center(np.ones((3, 4, 4))), (0, 0))

    def test_targets_follow_the_clock(self):
        for N in (1, 500):
            cfg = {"leg_cells": 32, "step_interval": N}
            for arm in ("cw", "ccw"):
                got = tuple(tuple(OLD.sched_offset(arm, 32 * N * k, cfg)) for k in range(1, 6))
                self.assertEqual(got, R.TARGETS[arm])
            self.assertEqual(tuple(OLD.sched_offset("home", 32 * N, cfg)), (0, 0))

    def test_initial_split(self):
        rng = np.random.default_rng(0)
        A, F = rng.random((3,) + SHAPE), rng.random(SHAPE)
        DA, DF = R.initial_labels(A, F, CENTER)
        np.testing.assert_array_equal(DA[0] + DA[1], A)
        np.testing.assert_array_equal(DF[1], F)
        self.assertEqual(DF[0].sum(), 0.0)
        for i in (2, 4):
            np.testing.assert_array_equal(DA[i:i + 2], DA[:2])
            np.testing.assert_array_equal(DF[i:i + 2], DF[:2])

    def test_rigid_trip_and_wrong_order(self):
        P = R.disk(SHAPE, CENTER).astype(float)
        rows, _ = itinerary(*labels(P, 1.0 - P))
        for row in rows:
            self.assertEqual(row["cw"][0], 1.0)
        self.assertEqual([row["ccw"][0] for row in rows], [0.0] * 5)

    def test_immobile(self):
        P = R.disk(SHAPE, CENTER).astype(float)
        rows, _ = itinerary(*labels(P, 1.0 - P), moves=((0, 0),) * 5)
        for row in rows:
            self.assertEqual((row["cw"][0], row["ccw"][0]), (0.0, 0.0))

    def test_uniform_color_has_no_source_advantage(self):
        rng = np.random.default_rng(1)
        body = rng.random(SHAPE)
        rows, DA = itinerary(*labels(0.25 * body, 0.75 * body))
        self.assertGreater(rows[-1]["cw"][0], 0.0)
        for row in rows:
            for c, b in row.values():
                self.assertAlmostEqual(c, b, places=13)
        self.assertLess(0.5 * np.abs(DA[0] / DA[0].sum() - DA[1] / DA[1].sum()).sum(), 1e-13)

    def test_disjoint_crowds_pass_visits_but_not_the_tour(self):
        # A different crowd stands in each disk: every single visit is occupied, no mass tours.
        P = sum(R.disk(SHAPE, CENTER, o) for o in ((-32, 0), (-32, 32), (0, 32))).astype(float)
        DA, DF = labels(P, 1.0 - P)
        for k in range(3):
            self.assertGreater(DA[0][0][masks(k)[0]].sum(), 0.0)
        rows, _ = itinerary(DA, DF, moves=((0, 0),) * 5)
        self.assertGreater(rows[0]["cw"][0], 0.0)
        self.assertEqual([r["cw"][0] for r in rows[1:]], [0.0] * 4)

    def test_recycling_uses_gross_exchange(self):
        food = nu.Food()
        A, F = np.zeros((3, 8, 8)), np.ones((8, 8))
        A[0, 2, 2], A[0, 2, 3], A[1, 2, 3] = 2.0, 1.0, 1.0
        DA, DF = np.zeros((6, 3, 8, 8)), np.zeros((6, 8, 8))
        DA[0, 0, 2, 2] = 2.0                        # only the first cell is marked
        DA[1] = A - DA[0]
        DF[1] = F

        def step(A, F, DA, DF):
            a, f, _, _ = nu.react_stats(A, F, food)
            f = nu.diffuse(f, food.diffusion)
            da, df = R.react_labels(DA, DF, A, F, food)
            return tuple(np.asarray(x) for x in (a, f, da, df))

        A1, F1, DA1, DF1 = step(A, F, DA, DF)
        self.assertAlmostEqual(DF1[0].sum(), 2.0 * food.decay, places=15)   # decayed into food
        self.assertAlmostEqual(DF1[0][2, 2], 0.6 * 2.0 * food.decay, places=15)
        self.assertEqual(DA1[0, :, 2, 3].sum(), 0.0)
        A2, F2, DA2, DF2 = step(A1, F1, DA1, DF1)
        U = float(nu.uptake(A1[:, 2, 3].sum(), F1[2, 3], food))
        want = DF1[0][2, 3] / F1[2, 3] * U * A1[0, 2, 3] / A1[:, 2, 3].sum()
        self.assertGreater(want, 0.0)
        self.assertAlmostEqual(DA2[0, 0, 2, 3], want, places=17)            # eaten by another cell
        self.assertGreater(DA2[0, 1, 2, 3], 0.0)
        for a, f, da, df in ((A1, F1, DA1, DF1), (A2, F2, DA2, DF2)):
            np.testing.assert_allclose(da[0] + da[1], a, rtol=0, atol=1e-15)
            np.testing.assert_allclose(df[0] + df[1], f, rtol=0, atol=1e-15)

    def test_filter_leaves_unfiltered_and_erases_counter_food(self):
        DA, DF = np.ones((6, 3) + SHAPE), np.ones((6,) + SHAPE)
        a, f = R.filter_counters(DA, DF, masks(0))
        np.testing.assert_array_equal(a[:2], DA[:2])
        np.testing.assert_array_equal(f[:2], DF[:2])
        self.assertEqual(f[2:].sum(), 0.0)
        self.assertEqual(a[2].sum(), 3 * masks(0)[0].sum())
        self.assertEqual(a[5].sum(), 3 * masks(0)[1].sum())

    def test_diagnostics_catch_broken_filter_and_nan_genome(self):
        DA, DF = R.initial_labels(np.ones((3,) + SHAPE), np.ones(SHAPE), CENTER)
        A, G, F = np.ones((3,) + SHAPE), np.zeros((9,) + SHAPE), np.ones(SHAPE)
        start = (A.sum() + F.sum(), DA[0].sum(), DA[1].sum() + DF[1].sum())
        good = R.diagnostics(A, G, F, DA, DF, start)
        self.assertEqual((good["drift"], good["residual"], good["subset"]), (0.0, 0.0, 0.0))
        self.assertTrue(good["finite"])
        bad = DA.copy()
        bad[2] += 0.5
        self.assertEqual(R.diagnostics(A, G, F, bad, DF, start)["subset"], 0.5)
        G[0, 0, 0] = np.nan
        self.assertFalse(R.diagnostics(A, G, F, DA, DF, start)["finite"])


class Capture(unittest.TestCase):
    """The whole capture loop with a toy world that moves rigidly with the guide."""

    def test_rigid_trip_through_capture(self):
        A0 = 0.1 * np.ones((3,) + SHAPE)
        A0[:, R.disk(SHAPE, CENTER)] = 1.0
        A0[0, CENTER[0], CENTER[1]] = 2.0
        G0, F0 = np.zeros((9,) + SHAPE), np.ones(SHAPE)
        here = [np.array((0, 0))]

        def block(state, off, n):
            self.assertEqual(n, 1)
            a, g, f, da, df = state
            move, here[0] = tuple(off - here[0]), off
            return (jnp.roll(a, move, axis=(1, 2)), g, f, jnp.roll(da, move, axis=(2, 3)), df)

        cfg = {"leg_cells": 32, "step_interval": 1}
        z, center, _, _, finite = R.capture(
            block, lambda t: tuple(OLD.sched_offset("cw", t, cfg)), np.array, A0, G0, F0, 1)
        self.assertTrue(finite)
        self.assertEqual(center, CENTER)
        self.assertEqual(z["gate_t"].tolist(), [32, 64, 96, 128, 160])
        self.assertEqual(z["probe_t"].tolist(), [1, 33, 65, 97, 129])
        self.assertEqual((z["sample_t"].size, z["frame_t"].size, z["body"].shape[0]), (161, 41, 41))
        self.assertEqual(z["offsets"][z["gate_t"]].tolist(), [list(x) for x in R.TARGETS["cw"]])
        P0 = z["probe_DA"][0, 0].sum()
        for k in range(5):
            self.assertEqual(z["gate_DA"][k, 2].sum(), P0)             # commanded order keeps all
            self.assertEqual(z["gate_DA"][k, 0].sum(), P0)
        self.assertEqual(z["gate_DA"][0, 4].sum(), P0)                 # stored before the filter
        self.assertEqual(z["gate_DA"][1:, 4].sum(), 0.0)               # other order fails
        self.assertEqual(z["probe_DA"][1:, 4].sum(), 0.0)              # probe follows the filter
        np.testing.assert_array_equal(z["gate_DF"][0, 3], F0)
        np.testing.assert_array_equal(z["probe_DF"][0, 3], F0)
        self.assertEqual(z["gate_DF"][1:, 2:].sum() + z["probe_DF"][1:, 2:].sum(), 0.0)
        self.assertEqual(z["subset"].max(), 0.0)


class Files(unittest.TestCase):
    def test_cli_modes_are_exclusive(self):
        base = ["--arm", "cw", "--out", "x"]
        bad = (["--seed", "101"], ["--seed", "99", "--manifest", "m"],
               ["--seed", "101", "--practice-start", "p", "--interval", "1"],
               ["--seed", "99", "--practice-start", "p"],
               ["--seed", "99", "--practice-start", "p", "--interval", "0"],
               ["--seed", "101", "--manifest", "m", "--interval", "1"])
        for extra in bad:
            with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                R.parse(base + extra)

    def test_no_overwrite(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "x"
            R.atomic_new(p, lambda f: f.write(b"one"))
            with self.assertRaises(FileExistsError):
                R.atomic_new(p, lambda f: f.write(b"two"))
            self.assertEqual((p.read_bytes(), os.listdir(d)), (b"one", ["x"]))

    def test_archived_starts_verify_without_evolving(self):
        for seed in R.TEST_SEEDS:
            R.load_start(R.OLD / "results" / "runs" / str(seed), seed, OLD)

    def test_manifest_rejects_change_and_omission(self):
        need = list(R.SOURCES) + [f"study/loop_body_map/results/runs/{s}/{n}" for s in R.TEST_SEEDS
                                  for n in ("start.npz", "start.meta.json")]
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            for name in need:
                (root / name).parent.mkdir(parents=True, exist_ok=True)
                (root / name).write_text(name)
            doc = {"schema": 1, "base": R.BASE, "files": {n: R.file_sha(root / n) for n in need}}
            m = root / "manifest.json"
            m.write_text(json.dumps(doc))
            self.assertEqual(len(R.check_manifest(m, root)), len(need))
            (root / need[0]).write_text("changed")
            with self.assertRaisesRegex(R.RunError, "differs"):
                R.check_manifest(m, root)
            del doc["files"]["study/theseus/run.py"]
            m.write_text(json.dumps(doc))
            with self.assertRaisesRegex(R.RunError, "does not list"):
                R.check_manifest(m, root)


@unittest.skipUnless(PRACTICE, "THESEUS_PRACTICE_START is not set")
class Engine(unittest.TestCase):
    """A few updates of the outside practice world, including a turn and a filter."""

    @classmethod
    def setUpClass(cls):
        cls.A, cls.G, cls.F, _ = R.load_start(Path(PRACTICE), 99, OLD)
        r = OLD.build_world(99)
        cls.block = staticmethod(R.make_block(r))
        cls.original = staticmethod(OLD.make_block(r, live=False))
        M0 = OLD.fixed_body_mirror(cls.A)
        cls.maps = [jnp.asarray(np.roll(M0, o, axis=(0, 1)))
                    for o in ((-31, 0), (-32, 0), (-32, 1))]
        cls.DA, cls.DF = R.initial_labels(cls.A, cls.F, R.body_center(cls.A))

    def path(self, DA, DF):
        state = tuple(jnp.asarray(x) for x in (self.A, self.G, self.F, DA, DF))
        out = []
        center = R.body_center(self.A)
        cut = tuple(R.disk(SHAPE, center, R.TARGETS[d][0]) for d in ("cw", "ccw"))
        for i, (smap, n) in enumerate(zip(self.maps, (2, 2, 2))):
            state = self.block(state, smap, n)
            out.append(tuple(np.asarray(x) for x in state))
            if i == 1:
                a, f = R.filter_counters(state[3], state[4], cut)
                state = state[:3] + (jnp.asarray(a), jnp.asarray(f))
        return out

    def test_physics_matches_the_original_engine_and_labels_add_up(self):
        mine = self.path(self.DA, self.DF)
        state = tuple(jnp.asarray(x) for x in (self.A, self.G, self.F))
        worst = 0.0
        for smap, got in zip(self.maps, mine):
            state = self.original(*state, smap, 2)[:3]
            A, G, F = (np.asarray(x) for x in state)
            live = A.sum(axis=0) > 1e-4
            worst = max(worst, np.abs(got[0] - A).max(), np.abs(got[2] - F).max(),
                        np.abs(got[1] - G)[:, live].max())
            np.testing.assert_allclose(got[3][0] + got[3][1], got[0], rtol=0, atol=1e-12)
            np.testing.assert_allclose(got[4][0] + got[4][1], got[2], rtol=0, atol=1e-12)
            self.assertGreaterEqual(min(got[3].min(), got[4].min()), -1e-10)
            for i in (2, 4):
                self.assertLessEqual((got[3][i:i + 2] - got[3][:2]).max(), 1e-12)
        print(f"\nlargest difference from the original engine: {worst:.3e}", flush=True)
        self.assertLessEqual(worst, 1e-8)
        self.assertGreater(mine[-1][4][0].sum(), 0.0)     # marked body decayed into food

    def test_swapped_labels_leave_physics_bitwise_identical(self):
        order = [1, 0, 3, 2, 5, 4]
        base = self.path(self.DA, self.DF)
        swapped = self.path(self.DA[order], self.DF[order])
        other = self.path(np.zeros_like(self.DA), np.zeros_like(self.DF))
        for a, b, c in zip(base, swapped, other):
            for i in range(3):
                self.assertEqual(a[i].tobytes(), b[i].tobytes())
                self.assertEqual(a[i].tobytes(), c[i].tobytes())
            self.assertEqual(a[3][order].tobytes(), b[3].tobytes())
            self.assertEqual(a[4][order].tobytes(), b[4].tobytes())


if __name__ == "__main__":
    unittest.main(verbosity=2)
