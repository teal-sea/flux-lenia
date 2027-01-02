"""Controls for run.py: hand fixtures, archived inputs and a numpy stand-in for the engine.
JAX is never imported and no world is advanced.

    python -B study/turn/test_run.py

Inputs are read from the repository, or from the trees named by TURN_PRACTICE_ROOT (seed 99) and
TURN_ARCHIVE_ROOT (seeds 101..110). Seeds without inputs are skipped.
"""
from __future__ import annotations

import contextlib
import importlib.util
import inspect
import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("turn_run", HERE / "run.py")
R = importlib.util.module_from_spec(spec)
spec.loader.exec_module(R)
OLD = R.load_old()
PRACTICE = Path(os.environ.get("TURN_PRACTICE_ROOT", R.ROOT))
ARCHIVE = Path(os.environ.get("TURN_ARCHIVE_ROOT", R.ROOT))
HAVE = {s: ((PRACTICE if s == 99 else ARCHIVE) / f"study/theseus/results/runs/{s}/cw.npz").is_file()
        for s in (99,) + R.SEEDS}
SHAPE = (3, 128, 128)


def pair(seed=0):
    """Two patchy bodies with empty cells, tiny channels and single-channel cells."""
    rng = np.random.default_rng(seed)
    A, B = rng.random(SHAPE), rng.random(SHAPE)
    A[:, :40], B[:, 20:60] = 0.0, 0.0
    A[0, 70:80] *= 1e-200
    B[1:, 90:100] = 0.0
    return A, B


def copy_proportions(host, donor):
    """The discarded rule, for comparison only: all host mass takes the donor's proportions."""
    total = host.sum(axis=0)
    keep = (donor.sum(axis=0) == 0.0) | (total == 0.0) | (host == donor).all(axis=0)
    return np.where(keep, host, R.recompose(donor, total))


def drift_block(calls):
    """Conserving stand-in for the engine block: one roll per update."""
    def block(live, A, G, F, smap, n):
        calls.append((live, OLD.SC.digest(smap), n))
        A = np.roll(A, n, axis=2)
        return A, G, F, min(A.min(), F.min())
    return block


class Plan(unittest.TestCase):
    def test_arms(self):
        ids = [R.arm_id(a) for a in R.ARMS]
        self.assertEqual(ids[:16], [
            "cw_self_fork", "cw_self_hold", "cw_self_ramp", "cw_self_cross", "cw_self_release",
            "cw_swap_fork", "cw_swap_hold", "cw_swap_ramp", "cw_swap_cross", "cw_swap_release",
            "cw_flat_fork", "cw_flat_hold", "cw_tiny_self_fork", "cw_tiny_swap_fork",
            "cw_self_plus", "cw_self_minus"])
        self.assertEqual(ids[16:], ["c" + i for i in ids[:16]])
        lanes = [a for k in range(8) for a in R.lane_arms(k)]
        self.assertEqual((len(set(ids)), sorted(lanes)), (32, sorted(R.ARMS)))
        self.assertTrue(all(R.ARMS.index(a) % 8 == k for k in range(8) for a in R.lane_arms(k)))

    def test_sensor_schedule(self):
        for interval in (500, 10):
            for step in range(1, 24 * interval + 1):
                k = min(12, 1 + (step - 1) // interval)
                self.assertEqual(R.offsets("ramp", step, interval), ((k, k), (-k, -k)))
        for probe in ("fork", "hold", "cross", "plus", "minus", "release"):
            self.assertEqual(len({R.offsets(probe, s, 500) for s in (1, 500, 501, 12000)}), 1)
        M = np.zeros((128, 128))
        M[5, 6] = 1.0
        spots = {p: {tuple(map(int, i)): M2[tuple(i)] for M2 in [R.cue(M, R.offsets(p, 1, 500))]
                     for i in np.argwhere(M2)} for p in ("plus", "minus", "fork", "cross", "hold")}
        self.assertEqual(spots["plus"], {(17, 18): 1.0})
        self.assertEqual(spots["minus"], {(121, 122): 1.0})
        self.assertEqual(spots["fork"], {(17, 18): 0.5, (121, 122): 0.5})
        self.assertEqual(spots["cross"], {(121, 18): 0.5, (17, 122): 0.5})
        self.assertEqual(spots["hold"], {(5, 6): 1.0})

    def test_cli(self):
        for argv in (["--seed", "99"], ["--seed", "101", "--practice"], ["--seed", "111"],
                     ["--seed", "101", "--lane", "8"], ["--seed", "101", "--lane", "-1"]):
            with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                R.parse(argv + ["--out", "x"] + ([] if "--lane" in argv else ["--lane", "0"]))

    def test_old_runner_interface(self):
        self.assertEqual(list(inspect.signature(OLD.make_block).parameters), ["r", "live"])
        self.assertEqual(list(inspect.signature(OLD.build_world).parameters), ["seed"])
        R.check_sources()


class Transplant(unittest.TestCase):
    def check(self, mix, A, B, side="cw"):
        out = R.transplant(mix, A, B, 101, side)
        return out, R.check_transplant(mix, out, A, B)

    def test_single_cells(self):
        """Columns: both full, donor empty, host empty, both empty, donor with one channel."""
        A, B = np.zeros((3, 1, 5)), np.zeros((3, 1, 5))
        A[:, 0, 0], B[:, 0, 0] = (1, 2, 5), (3, 0, 1)
        A[:, 0, 1] = (0.1, 0.2, 0.3)
        B[:, 0, 2] = (1, 1, 1)
        A[:, 0, 4], B[:, 0, 4] = (1, 1, 2), (0, 7, 0)
        out, facts = self.check("swap", A, B)
        np.testing.assert_array_equal(out[:, 0, 0], (3.5, 1, 3.5))
        self.assertEqual(out[:, 0, 1].tobytes(), A[:, 0, 1].tobytes())
        self.assertFalse(out[:, 0, 2:4].any())
        np.testing.assert_array_equal(out[:, 0, 4], (0, 4, 0))
        self.assertEqual((facts["empty_donor_cells"], facts["empty_donor_mass"]), (1, 0.1 + 0.2 + 0.3))

    def test_one_occupied_cell(self):
        """With one cell the flat control cannot differ from the swap."""
        A, B = np.zeros((3, 4, 4)), np.zeros((3, 4, 4))
        A[:, 1, 2], B[:, 1, 2] = (1, 2, 5), (3, 0, 1)
        np.testing.assert_array_equal(self.check("flat", A, B)[0], self.check("swap", A, B)[0])

    def test_self_is_exact(self):
        A, B = pair()
        self.assertEqual(self.check("self", A, B)[0].tobytes(), A.tobytes())
        self.assertEqual(R.exchange(A, A).tobytes(), A.tobytes())
        np.testing.assert_allclose(R.exchange(A, A * 2.0), A, rtol=1e-15)

    def test_swap_proportions(self):
        """Donor proportions where the host is thinner; elsewhere its excess keeps its own."""
        A, B = pair()
        for host, donor in ((A, B), (B, A)):
            out, facts = self.check("swap", host, donor)
            h, d = host.sum(axis=0), donor.sum(axis=0)
            m, thin = (h > 0) & (d > 0), (h > 0) & (h <= d)
            self.assertTrue(thin.any() and (m & ~thin).any())
            np.testing.assert_allclose((out / h.clip(1e-300))[:, thin],
                                       (donor / d.clip(1e-300))[:, thin], rtol=1e-12)
            thick = m & ~thin
            np.testing.assert_allclose(out[:, thick], (host * (1 - d / h.clip(1e-300)) + donor)[:, thick],
                                       rtol=1e-12)
            self.assertEqual(facts["lost_channel_cells"], 0)
            self.assertEqual(out[:, ~m].tobytes(), host[:, ~m].tobytes())

    def test_pair_only_trades(self):
        A, B = pair()
        facts = R.check_pair({"cw": A, "ccw": B})
        self.assertLess(facts["max_site_residual"], 1e-15)
        X, Y = R.exchange(A, B), R.exchange(B, A)
        for out, host in ((X, A), (Y, B)):
            self.assertTrue((out <= (A + B) * (1 + 1e-15)).all())
        real = R.exchange
        for wrong in (copy_proportions, lambda a, b: real(a, b) * (1 + 1e-9)):
            with mock.patch.object(R, "exchange", wrong), self.assertRaises(R.RunError):
                R.check_pair({"cw": A, "ccw": B})

    def test_trace_donor_is_not_amplified(self):
        """A donor cell of 1e-20, all in the third channel, against a full cell without it."""
        A, B = np.zeros((3, 1, 1)), np.zeros((3, 1, 1))
        A[:, 0, 0], B[2, 0, 0] = (0.25, 0.75, 0.0), 1e-20
        self.assertEqual(copy_proportions(A, B)[2, 0, 0], 1.0)
        out, _ = self.check("swap", A, B)
        np.testing.assert_array_equal(out[:, 0, 0], (0.25, 0.75, 1e-20))
        back, _ = self.check("swap", B, A)
        np.testing.assert_allclose(back[:, 0, 0], (0.25e-20, 0.75e-20, 0), rtol=1e-15)
        for mix in ("flat", "tiny_swap"):
            self.assertLess(self.check(mix, A, B)[0][2, 0, 0], 1.1e-20)

    def test_flat_budget(self):
        A, B = pair()
        out, _ = self.check("flat", A, B)
        np.testing.assert_allclose(out.sum(axis=(1, 2)), R.exchange(A, B).sum(axis=(1, 2)), rtol=1e-13)
        m = A.sum(axis=0) > 0
        share = (out / out.sum(axis=0).clip(1e-300))[:, m]
        self.assertLess(np.ptp(share, axis=1).max(), 1e-14)
        self.assertGreater(np.abs(out - R.exchange(A, B)).max(), 0.1)

    def test_tiny(self):
        A, B = pair()
        for side in R.HOSTS:
            z = np.random.default_rng(101000 + (side == "ccw")).standard_normal(SHAPE)
            for mix, base in (("tiny_self", A), ("tiny_swap", R.exchange(A, B))):
                out, _ = self.check(mix, A, B, side)
                w = base * (1 + 1e-9 * z)
                want = w * (A.sum(axis=0) / np.where(w.sum(axis=0) > 0, w.sum(axis=0), 1))
                np.testing.assert_allclose(out, want, rtol=1e-14)
                self.assertTrue(0 < np.abs(out - base).max() < 1e-8)
                np.testing.assert_array_equal(out > 0, base > 0)

    def test_smallest_numbers(self):
        A, B = np.zeros((3, 1, 2)), np.zeros((3, 1, 2))
        A[0, 0, 0], B[:, 0, 0] = 5e-324, 1.0            # the cell total cannot be divided
        A[:, 0, 1], B[:, 0, 1] = 1e-200, (1.0, 1e-300, 1.0)
        out, facts = self.check("swap", A, B)
        np.testing.assert_array_equal(out.sum(axis=0), A.sum(axis=0))
        self.assertEqual(facts["lost_channel_cells"], 3)   # reported, not hidden

    def test_damage_is_caught(self):
        A, B = pair()
        for mix in ("self", "swap", "flat", "tiny_swap"):
            for factor in (1.0 + 1e-6, -1.0, np.nan):
                bad = R.transplant(mix, A, B, 101, "cw")
                bad[2, 100, 100] *= factor
                with self.assertRaises(R.RunError):
                    R.check_transplant(mix, bad, A, B)
        with self.assertRaises(R.RunError):
            R.check_transplant("flat", R.exchange(A, B)[[1, 0, 2]], A, B)


class Capture(unittest.TestCase):
    def go(self, probe, block=None, interval=10, put=lambda x: x):
        A, F, calls = pair()[0], np.full((128, 128), 0.02), []
        M = OLD.fixed_body_mirror(A)
        state = (A, np.zeros((9, 128, 128)), F)
        got = R.capture(block or drift_block(calls), put, OLD.SC.digest, state, M, probe, interval)
        return got + (calls, state, M)

    def test_schema_and_times(self):
        for interval in (10, 500):
            x, facts, calls, (A, G, F), _ = self.go("fork", interval=interval)
            self.assertEqual({k: (v.shape, v.dtype.str) for k, v in x.items()}, {
                "t": ((25,), "<i8"), "body": ((25, 128, 128), "<f8"), "A0": (SHAPE, "<f8"),
                "A1": (SHAPE, "<f8"), "food": ((25,), "<f8"), "low": ((24,), "<f8")})
            self.assertEqual([c[2] for c in calls], [1, interval - 1] + [interval] * 23)
            np.testing.assert_array_equal(x["t"], np.arange(25) * interval)
            np.testing.assert_array_equal(x["A1"], np.roll(A, 1, axis=2))
            for t, b in zip(x["t"], x["body"]):
                np.testing.assert_array_equal(b, np.roll(A, t, axis=2).sum(axis=0))
            self.assertEqual(facts["end_sha256"], OLD.SC.digest(np.roll(A, 24 * interval, axis=2), G, F))
            self.assertTrue(facts["valid"] and facts["finite"] and facts["steady_seconds"] > 0)

    def test_block_receives_the_recorded_cue(self):
        for probe in R.PROBES + ("plus", "minus"):
            _, facts, calls, _, M = self.go(probe)
            self.assertEqual({c[0] for c in calls}, {probe == "release"})
            self.assertEqual(len(facts["cue_sha256"]), 24)
            if probe == "release":
                self.assertEqual(facts["cue_sha256"], ["live"] * 24)
                continue
            self.assertEqual([c[1] for c in calls[1:]], facts["cue_sha256"])
            self.assertEqual(calls[0][1], calls[1][1])
            self.assertEqual(facts["cue_sha256"], [
                OLD.SC.digest(R.cue(M, R.offsets(probe, 10 * b + 1, 10))) for b in range(24)])
            self.assertEqual(len(set(facts["cue_sha256"])), 12 if probe == "ramp" else 1)

    def test_bad_physics_is_recorded(self):
        def spoil(at, field, value):
            calls = []

            def block(live, A, G, F, smap, n):
                calls.append(n)
                A, G, F = A.copy(), G.copy(), F.copy()
                if len(calls) == at:
                    {"A": A, "G": G, "F": F}[field][(..., 3, 3)] = value
                return A, G, F, min(A.min(), F.min())
            return block

        for at in (1, 2, 25):
            for field in "AGF":
                facts = self.go("hold", spoil(at, field, np.nan))[1]
                self.assertFalse(facts["finite"] or facts["valid"])
                json.dumps(facts, allow_nan=False)
        self.assertFalse(self.go("hold", spoil(4, "F", 0.03))[1]["valid"])      # mass drift
        self.assertFalse(self.go("hold", spoil(4, "F", -1e-9))[1]["valid"])     # negative

    def test_changed_transfer_is_refused(self):
        with self.assertRaises(R.RunError):
            self.go("fork", put=lambda x: x.astype(np.float32))
        with self.assertRaises(R.RunError):          # only the map is changed
            self.go("fork", put=lambda x: x * (1 + 1e-15) if x.shape == (128, 128) and
                    x.max() != 0.02 else x)


class Archived(unittest.TestCase):
    """Transforms at time zero on saved returns. Nothing is advanced."""

    def test_pairs(self):
        files = R.check_sources()
        for seed in HAVE:
            with self.subTest(seed=seed):
                if not HAVE[seed]:
                    self.skipTest(f"no inputs for seed {seed}")
                x = R.load_inputs(seed, seed == 99, OLD, files, PRACTICE if seed == 99 else ARCHIVE)
                bodies = {h: x.hosts[h][0] for h in R.HOSTS}
                pair = R.check_pair(bodies)
                self.assertLess(pair["max_site_residual"], 1e-15)
                row = {"seed": seed, "pair_site": pair["max_site_residual"],
                       "pair_channel": pair["channel_residual"]}
                third = [float(A[2].sum()) for A in bodies.values()]
                for h, d in (R.HOSTS, R.HOSTS[::-1]):
                    A, D = bodies[h], bodies[d]
                    T, S = A.sum(axis=0), D.sum(axis=0)
                    out, copy = R.exchange(A, D), copy_proportions(A, D)
                    self.assertTrue((out <= (A + D) * (1 + 1e-15)).all())
                    self.assertLessEqual(float(out[2].sum()), sum(third) * (1 + 1e-12))
                    row[h] = {"third": [float(v[2].sum()) for v in (A, copy, out)],
                              "reassigned": pair[h]["reassigned_fraction"]}
                    if seed in (103, 106, 108):        # traces become a band only by copying
                        self.assertGreater(float(copy[2].sum()), 5.0)
                        self.assertLess(float(out[2].sum()), 0.003)
                    for mix in ("self", "swap", "flat", "tiny_self", "tiny_swap"):
                        A0 = R.transplant(mix, A, D, seed, h)
                        facts = R.check_transplant(mix, A0, A, D)
                        self.assertLess(facts["max_site_residual"], 1e-15)
                        row[h][mix] = [facts["max_site_residual"], facts["lost_channel_cells"]]
                        if mix in ("swap", "tiny_swap"):     # only amounts no float64 can hold
                            hold = np.where(T > S, A, 0) + D
                            gone = (A0 == 0) & (hold > 0)
                            self.assertEqual(facts["lost_channel_cells"], int(gone.sum()))
                            with np.errstate(divide="ignore", invalid="ignore"):
                                size = np.log2(np.minimum(T, S)) + np.log2(D) - np.log2(S)
                            self.assertTrue((size[gone] < -1073.9).all())
                        else:
                            self.assertEqual(facts["lost_channel_cells"], 0)
                print(json.dumps(row))

    def tree(self, tmp, seed=99):
        """The practice tree again, by links, so that single files can be replaced."""
        for part in (f"study/theseus/results/runs/{seed}", f"study/loop_body_map/results/runs/{seed}"):
            (tmp / part).mkdir(parents=True)
            for f in (PRACTICE / part).iterdir():
                (tmp / part / f.name).symlink_to(f.resolve())
        return tmp

    @unittest.skipUnless(HAVE[99], "no practice inputs")
    def test_changed_inputs_are_refused(self):
        files = R.check_sources()
        side = "study/theseus/results/runs/99/ccw.json"
        for key, value in (("npz_sha256", "0" * 64), ("arm", "cw"), ("practice", False),
                           ("map_sha256", "0" * 64), ("interval", 500), ("manifest_sha256", "x")):
            with tempfile.TemporaryDirectory() as t:
                root = self.tree(Path(t))
                doc = json.loads((root / side).read_text())
                doc[key] = value
                (root / side).unlink()
                (root / side).write_text(json.dumps(doc))
                with self.assertRaisesRegex(R.RunError, key):
                    R.load_inputs(99, True, OLD, files, root)
        with tempfile.TemporaryDirectory() as t:
            root = self.tree(Path(t))
            (root / side).unlink()
            with self.assertRaisesRegex(R.RunError, "file not found: study/theseus"):
                R.load_inputs(99, True, OLD, files, root)
        with self.assertRaises(R.RunError):
            R.load_inputs(99, False, OLD, files, PRACTICE)

    @unittest.skipUnless(HAVE[106], "no archived pair")
    def test_study_record_is_pinned(self):
        files = R.check_sources()
        real = R.read

        def altered(root, name):
            data = real(root, name)
            return data[:-1] + b"x" if name.endswith(target) else data

        for target in ("106/cw.npz", "106/ccw.json", "106/start.npz", "106/start.meta.json", "SHA256SUMS"):
            with mock.patch.object(R, "read", altered), self.assertRaises(R.RunError):
                R.load_inputs(106, False, OLD, files, ARCHIVE)
        for target in ("manifest.json", "engine/nutrient.py", "loop_body_map/run_loop.py"):
            with mock.patch.object(R, "read", altered), self.assertRaises(R.RunError):
                R.check_sources()

    @unittest.skipUnless(HAVE[99], "no practice inputs")
    def test_lane_files(self):
        """The whole lane with the stand-in engine: files, names, digests, refusal to overwrite."""
        files = R.check_sources()
        x = R.load_inputs(99, True, OLD, files, PRACTICE)
        for lane in (2, 4):
            with tempfile.TemporaryDirectory() as t, \
                    mock.patch.object(R, "check_imports"), \
                    mock.patch.object(R, "engine", lambda old, seed: (drift_block([]), lambda v: v)):
                a = R.parse(["--seed", "99", "--practice", "--lane", str(lane), "--out", t])
                log = io.StringIO()
                with contextlib.redirect_stdout(log):
                    self.assertTrue(R.run(a, PRACTICE))
                ids = [R.arm_id(v) for v in R.lane_arms(lane)]
                self.assertEqual(sorted(p.name for p in (Path(t) / "99").iterdir()),
                                 sorted(i + e for i in ids for e in (".npz", ".json")))
                self.assertEqual(log.getvalue().count("DONE "), 4)
                for host, mix, probe in R.lane_arms(lane):
                    base = Path(t) / "99" / f"{host}_{mix}_{probe}"
                    text = base.with_suffix(".json").read_text()
                    m = json.loads(text)
                    donor = R.HOSTS[1 - R.HOSTS.index(host)]
                    with np.load(base.with_suffix(".npz"), allow_pickle=False) as z:
                        A0 = z["A0"]
                        self.assertEqual(A0.sum(axis=0).tobytes(), z["body"][0].tobytes())
                    want = {"schema": 1, "seed": 99, "host": host, "mix": mix, "probe": probe,
                            "practice": True, "exchange_rule": "shared-mass-v1",
                            "interval": 10, "steps": 240, "finite": True,
                            "npz_sha256": R.sha(base.with_suffix(".npz").read_bytes()),
                            "host_sha256": x.npz_sha[host], "donor_sha256": x.npz_sha[donor],
                            "start_sha256": x.start_sha, "map_sha256": x.map_sha,
                            "state_sha256": OLD.SC.digest(A0, *x.hosts[host][1:])}
                    self.assertEqual({k: m[k] for k in want}, want)
                    self.assertIs(m["valid"], True)
                    self.assertEqual(m["pair_exchange"]["ccw"]["budget_before"],
                                     x.hosts["ccw"][0].sum(axis=(1, 2)).tolist())
                    self.assertTrue(m["seconds"] > m["steady_seconds"] > 0)
                    self.assertNotIn(str(Path.home()), text)
                    self.assertNotIn(str(R.ROOT), text)
                with self.assertRaisesRegex(R.RunError, "already exists"):
                    R.run(a, PRACTICE)


class Imports(unittest.TestCase):
    def test_unlisted_module_is_refused(self):
        with self.assertRaisesRegex(R.RunError, "unchecked import: test_run.py"):
            R.check_imports()

    def test_zz_never_imported(self):
        self.assertNotIn("jax", sys.modules)


if __name__ == "__main__":
    unittest.main()
