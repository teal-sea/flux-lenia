"""Controls for run.py with a numpy stand-in for the engine. No world is advanced, no JAX.

    python -B study/echo/test_run.py

Needs the archived 102 returns, the 102 fixed-map films in study/turn/results and, for the
calibration control, the practice archive (ECHO_PRACTICE_ROOT, default the repository).
"""
from __future__ import annotations

import contextlib
import importlib.util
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
spec = importlib.util.spec_from_file_location("echo_run", HERE / "run.py")
E = importlib.util.module_from_spec(spec)
spec.loader.exec_module(E)
R = E.R
CHECK_IMPORTS = E.check_imports
E.check_imports = lambda: None          # this test file is itself a module inside the checkout
PRACTICE = Path(os.environ.get("ECHO_PRACTICE_ROOT", E.ROOT))
OLD, _, _, X = E.prepare(E.SEED, False)
BODIES = {h: X.hosts[h][0] for h in R.HOSTS}
MASKS = E.masks(BODIES["cw"], BODIES["ccw"])


def film(host, arm):
    with np.load(E.ROOT / f"study/turn/results/runs/102/{host}_{arm}_hold.npz") as z:
        return z["A0"], z["body"][-1]


def proxy(host):
    """Real saved 12000 densities of the old fixed-map runs. The channel proportions are FAKE
    (those of the old start, uniform where it was empty)."""
    A0, end = film(host, "self")
    p = np.where(A0.sum(0) > 0, R.shares(A0), 1 / 3)
    return R.recompose(p, end), film(host, "swap")[1]


def fake_engine(calls):
    """Conserving stand-in: one column roll per update."""
    def engine(old, seed):
        def block(live, A, G, F, smap, n):
            calls.append((live, OLD.SC.digest(smap), n))
            A, G, F = (np.roll(v, n, axis=-1) for v in (A, G, F))
            return A, G, F, min(A.min(), F.min())
        return block, np.array
    return engine


def quiet(*args, **kw):
    with contextlib.redirect_stdout(io.StringIO()):
        return E.run(*args, **kw)


class Masks(unittest.TestCase):
    def test_masks_and_disks(self):
        self.assertEqual([int(m.sum()) for m in MASKS], [844, 645, 670, 1273, 773, 765, 849])
        upper, lower = E.disks()
        self.assertEqual((int(upper.sum()), int(lower.sum())), (317, 317))
        for m in MASKS:
            if not any(m[p] for p in E.CENTERS):
                self.assertFalse((m & (upper | lower)).any())

    def test_wrong_states_are_refused(self):
        with self.assertRaises(R.RunError):
            E.masks(np.roll(BODIES["cw"], 1, axis=1), BODIES["ccw"])


class Stage1(unittest.TestCase):
    def test_edits(self):
        A, _ = E.stage1_edits(BODIES)
        upper, lower = E.disks()
        for i, h in enumerate(R.HOSTS):
            host, donor = BODIES[h], BODIES[R.HOSTS[1 - i]]
            full = R.exchange(host, donor)
            self.assertEqual(A[h, "self"].tobytes(), host.tobytes())
            self.assertEqual(A[h, "full"].tobytes(), full.tobytes())
            for arm, where in (("upper", upper), ("lower", lower), ("both", upper | lower)):
                self.assertEqual(A[h, arm].tobytes(), np.where(where, full, host).tobytes())
        np.testing.assert_array_equal(E.reduced_exchange(*BODIES.values(), 1.0),
                                      R.exchange(*BODIES.values()))


class Stage2(unittest.TestCase):
    def test_old_endpoints(self):
        for j, h in enumerate(R.HOSTS):
            base, both = proxy(h)
            A, facts = E.stage2_edits(base, both, MASKS, j)
            total = base.sum(0)
            for i in E.NEIGHBORS:
                m = MASKS[i]
                d = {n: A[n].sum(0)[m] - total[m] for n in A}
                np.testing.assert_allclose(d["reverse"], -d["echo"], rtol=0, atol=1e-12)
                np.testing.assert_allclose(d["tiny"], E.SHRINK * d["echo"], rtol=0, atol=1e-12)
                np.testing.assert_allclose(np.sort(d["shuffle"]), np.sort(d["echo"]),
                                           rtol=0, atol=1e-12)
                want = both[m] * (total[m].sum() / both[m].sum())
                np.testing.assert_allclose(A["echo"].sum(0)[m], want, rtol=0, atol=1e-12)
            print(f"\n{h}: shuffle cosines",
                  [round(r["shuffle_cosine"], 3) for r in facts["shuffle"]["regions"]],
                  "min target",
                  {n: float(min(A[n].sum(0)[MASKS[i]].min() for i in E.NEIGHBORS)) for n in A})

    def test_refusals(self):
        base, both = proxy("cw")
        holed = base.copy()
        holed[:, MASKS[0]] = 0.0
        with self.assertRaisesRegex(R.RunError, "empty site"):
            E.stage2_edits(holed, both, MASKS, 0)
        with self.assertRaisesRegex(R.RunError, "edit is empty"):
            E.stage2_edits(base, base.sum(0), MASKS, 0)


class Capture(unittest.TestCase):
    def test_both_stages_serialize_and_keep_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            out, calls = Path(tmp), []
            for lane in (0, 4):
                self.assertTrue(quiet(1, lane, out, engine=fake_engine(calls)))
            self.assertEqual(calls[:27][0][2], 1)
            self.assertEqual([c[2] for c in calls[:26]], np.diff(E.TIMES).tolist())
            self.assertTrue(all(not c[0] and c[1] == X.map_sha for c in calls))
            A1, _ = E.stage1_edits(BODIES)
            for arm in ("self", "both"):
                for h in R.HOSTS:
                    meta = json.loads((out / f"s1/{h}_{arm}.json").read_text())
                    with np.load(out / f"s1/{h}_{arm}.npz") as z:
                        self.assertEqual(sorted(z.files), ["A", "F", "G", "low", "t"])
                        self.assertEqual(z["t"].dtype, np.int64)
                        self.assertEqual(z["A"].shape, (27, 3, 128, 128))
                        self.assertEqual(z["G"].shape, (27, 9, 128, 128))
                        self.assertEqual(z["F"].shape, (27, 128, 128))
                        self.assertEqual(z["low"].shape, (26,))
                        self.assertEqual(z["A"][0].tobytes(), A1[h, arm].tobytes())
                        self.assertEqual(z["G"][0].tobytes(), X.hosts[h][1].tobytes())
                        self.assertEqual(meta["end_sha256"],
                                         OLD.SC.digest(z["A"][-1], z["G"][-1], z["F"][-1]))
                    self.assertEqual(meta["start_sha256"],
                                     OLD.SC.digest(A1[h, arm], *X.hosts[h][1:]))
                    self.assertEqual(meta["npz_sha256"],
                                     R.sha((out / f"s1/{h}_{arm}.npz").read_bytes()))
            before = (out / "s1/cw_self.npz").read_bytes()
            with self.assertRaisesRegex(R.RunError, "already exists"):
                quiet(1, 0, out, engine=fake_engine([]))
            self.assertEqual(before, (out / "s1/cw_self.npz").read_bytes())

            with self.assertRaises(OSError):                       # no gate yet
                quiet(2, 0, out, engine=fake_engine([]))
            (out / "gate.json").write_text('{"proceed": false, "reason": "test"}')
            with self.assertRaisesRegex(R.RunError, "proceed"):
                quiet(2, 0, out, engine=fake_engine([]))
            self.assertFalse((out / "s2").exists())

    def test_stage2_starts(self):
        """Stage 2 reads parents from files. Parents here are labeled FAKE endpoints built from
        the old films: real densities, fake channel proportions and fake G, F."""
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            (out / "s1").mkdir()
            (out / "gate.json").write_text('{"proceed": true, "reason": "FAKE"}')
            A1, _ = E.stage1_edits(BODIES)
            ends = {}
            for h in R.HOSTS:
                base, both = proxy(h)
                G, F = X.hosts[h][1] * 0.5, X.hosts[h][2] * 0.5                  # FAKE
                for arm, A in (("self", base), ("both", R.recompose(base, both))):
                    ends[h, arm] = A, G, F
                    arrays = {"t": E.TIMES}
                    for k, v in zip("AGF", (A, G, F)):
                        arrays[k] = np.broadcast_to(v, (27,) + v.shape)
                    buf = io.BytesIO()
                    np.savez(buf, **arrays)
                    (out / f"s1/{h}_{arm}.npz").write_bytes(buf.getvalue())
                    meta = {"schema": "echo-v1", "seed": 102, "stage": 1, "host": h, "arm": arm,
                            "steps": 12000, "valid": True, "map_sha256": X.map_sha,
                            "npz_sha256": R.sha(buf.getvalue()),
                            "start_sha256": OLD.SC.digest(A1[h, arm], *X.hosts[h][1:]),
                            "end_sha256": OLD.SC.digest(A, G, F)}
                    (out / f"s1/{h}_{arm}.json").write_text(json.dumps(meta))
            ready = E.starts(2, X, out, OLD.SC.digest)
            self.assertEqual(len(ready), 12)
            for h in R.HOSTS:
                for arm, parent in (("self", "self"), ("retained", "both")):
                    self.assertEqual(OLD.SC.digest(*ready[h, arm][0]),
                                     OLD.SC.digest(*ends[h, parent]))
                for arm in ("echo", "reverse", "shuffle", "tiny"):
                    state = ready[h, arm][0]
                    self.assertEqual(OLD.SC.digest(*state[1:]),
                                     OLD.SC.digest(*ends[h, "self"][1:]))
            meta = json.loads((out / "s1/cw_both.json").read_text())
            meta["end_sha256"] = "0" * 64
            (out / "s1/cw_both.json").write_text(json.dumps(meta))
            with self.assertRaisesRegex(R.RunError, "does not verify"):
                E.starts(2, X, out, OLD.SC.digest)

    def test_bad_values_are_invalid(self):
        def block(live, A, G, F, smap, n):
            return A * 1.001, G, F, 0.0
        _, facts = E.capture(block, np.array, X.hosts["cw"], X.M)
        self.assertFalse(facts["valid"])

        def nan(live, A, G, F, smap, n):
            return A, G, F, float("nan")
        _, facts = E.capture(nan, np.array, X.hosts["cw"], X.M)
        self.assertFalse(facts["valid"])
        self.assertIsNone(facts["min_density"])

    @unittest.skipUnless((PRACTICE / "study/theseus/results/runs/99/cw.npz").is_file(),
                         "no practice archive")
    def test_calibrate(self):
        calls = []
        out = E.calibrate(PRACTICE, engine=fake_engine(calls))
        self.assertEqual((out["updates"], out["valid"], [c[2] for c in calls]),
                         (200, True, [200, 200]))


class Imports(unittest.TestCase):
    def test_guard_refuses_only_unlisted_modules(self):
        with self.assertRaisesRegex(R.RunError, "unchecked import"):
            CHECK_IMPORTS()
        with mock.patch.dict(sys.modules):
            sys.modules.pop("__main__", None)
            sys.modules.pop(__name__, None)
            CHECK_IMPORTS()


class Arguments(unittest.TestCase):
    def test_parse(self):
        self.assertTrue(E.parse(["--calibrate"]).calibrate)
        self.assertEqual(E.parse(["--stage", "2", "--lane", "5", "--out", "d"]).lane, 5)
        for bad in (["--stage", "1"], ["--calibrate", "--lane", "0"], []):
            with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                E.parse(bad)


if __name__ == "__main__":
    unittest.main()
