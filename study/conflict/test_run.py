"""Controls for run.py with a numpy stand-in for the engine. No world is advanced, no JAX.

    python -B study/conflict/test_run.py

Needs the 102 and 106 returns of this checkout, the archived 102 formed files (CONFLICT_ECHO_ROOT,
default inputs/echo-000685) and, for the calibration control, the practice archive
(CONFLICT_PRACTICE_ROOT, default the repository).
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
spec = importlib.util.spec_from_file_location("conflict_run", HERE / "run.py")
C = importlib.util.module_from_spec(spec)
spec.loader.exec_module(C)
R, E = C.R, C.E
CHECK_IMPORTS = C.check_imports
C.check_imports = lambda: None          # this test file is itself a module inside the checkout
ECHO = Path(os.environ.get("CONFLICT_ECHO_ROOT", C.ROOT / C.ECHO_INPUTS))
PRACTICE = Path(os.environ.get("CONFLICT_PRACTICE_ROOT", C.ROOT))
OLD, _, _, X102 = E.prepare(102, False)
X106 = E.prepare(106, False)[3]
DIGEST = OLD.SC.digest


def fake_engine(calls):
    """Conserving stand-in: one column roll per update."""
    def engine(old, seed):
        def block(live, A, G, F, smap, n):
            calls.append((live, DIGEST(smap), n))
            A, G, F = (np.roll(v, n, axis=-1) for v in (A, G, F))
            return A, G, F, min(A.min(), F.min())
        return block, np.array
    return engine


def leaky_engine(calls):
    """The roll, plus a conserving body-to-food leak, so each arm ends with its own food."""
    def engine(old, seed):
        roll, put = fake_engine(calls)(old, seed)

        def block(live, A, G, F, smap, n):
            A, G, F, low = roll(live, A, G, F, smap, n)
            loss = 1e-5 * A
            return A - loss, G, F + loss.sum(axis=0), low
        return block, put
    return engine


def quiet(fn, *args, **kw):
    text = io.StringIO()
    with contextlib.redirect_stdout(text):
        good = fn(*args, **kw)
    return good, text.getvalue()


def load(path):
    with np.load(path) as z:
        return {k: z[k] for k in z.files}


class Masks106(unittest.TestCase):
    def test_masks_and_forming_edits(self):
        bodies = {h: X106.hosts[h][0] for h in R.HOSTS}
        regions = C.masks(bodies["cw"], bodies["ccw"])
        self.assertEqual([int(m.sum()) for m in regions], [3941, 806])
        self.assertEqual([R.sha(m.tobytes()) for m in regions], list(C.MASK_SHA))
        self.assertFalse((regions[0] & regions[1]).any())
        A, _ = C.form_edits(bodies, regions)
        where = {"one": regions[0], "two": regions[1], "both": regions[0] | regions[1]}
        for i, h in enumerate(R.HOSTS):
            self.assertEqual(A[h, "self"].tobytes(), bodies[h].tobytes())
            full = R.exchange(bodies[h], bodies[R.HOSTS[1 - i]])
            for arm, m in where.items():
                self.assertEqual(A[h, arm][:, ~m].tobytes(), bodies[h][:, ~m].tobytes())
                self.assertEqual(A[h, arm][:, m].tobytes(), full[:, m].tobytes())
        with self.assertRaisesRegex(R.RunError, "masks differ"):
            C.masks(np.roll(bodies["cw"], 1, axis=1), bodies["ccw"])


class Starts102(unittest.TestCase):
    def test_all_48(self):
        ends = C.formed_102(X102, DIGEST, ECHO)
        raw = {}
        for h, arm in C.BODIES:
            z = load(ECHO / f"runs/s1/{h}_{C.ECHO_NAME[arm]}.npz")
            raw[h, arm] = tuple(z[k][-1] for k in "AGF")
        donors = {"food_one": {"self": "one", "one": "self", "two": "both", "both": "two"},
                  "food_two": {"self": "two", "two": "self", "one": "both", "both": "one"},
                  "food_both": {"self": "both", "both": "self", "one": "two", "two": "one"}}
        count = 0
        for condition in C.CONDITIONS:
            ready = C.conflict_starts(condition, ends)
            self.assertEqual(list(ready), list(C.BODIES))
            for (h, arm), ((A, G, F), facts) in ready.items():
                count += 1
                own = raw[h, arm]
                self.assertEqual((A.tobytes(), G.tobytes()), (own[0].tobytes(), own[1].tobytes()))
                if condition in donors:
                    donor = donors[condition][arm]
                    self.assertEqual(facts["donor_arm"], donor)
                    self.assertEqual(facts["donor_npz_sha256"], ends[h, donor][1])
                    want = raw[h, donor][2] * (own[2].sum() / raw[h, donor][2].sum())
                    self.assertEqual(F.tobytes(), want.tobytes())
                    self.assertLessEqual(abs(F.sum() - own[2].sum()), 1e-12 * own[2].sum())
                    self.assertNotEqual(F.tobytes(), own[2].tobytes())
                    self.assertGreater(facts["food_moved_fraction"], 0.0)
                else:
                    self.assertEqual(F.tobytes(), own[2].tobytes())
                    self.assertNotIn("donor_arm", facts)
        self.assertEqual(count, 48)

    def test_food_refusals(self):
        F = X102.hosts["cw"][2]
        with self.assertRaisesRegex(R.RunError, "empty"):
            C.food_edit(F, F.copy())
        with self.assertRaisesRegex(R.RunError, "bad donor"):
            C.food_edit(F, -F)


class Capture(unittest.TestCase):
    def check_lane(self, out, seed, lane, calls, ends):
        condition = C.CONDITIONS[lane]
        live = condition not in ("fixed", "frozen")
        M = (X102 if seed == 102 else X106).M
        self.assertEqual(len(calls), 8 * 50)
        ready = C.conflict_starts(condition, ends)
        for j, (h, arm) in enumerate(C.BODIES):
            state, extra = ready[h, arm]
            mine = calls[50 * j:50 * (j + 1)]
            self.assertEqual([c[2] for c in mine], np.diff(C.TIMES).tolist())
            shown = state[2] if condition == "frozen" else M
            self.assertEqual({c[:2] for c in mine}, {(live, DIGEST(shown))})
            stem = out / f"{seed}/conflict/{h}_{arm}_{condition}"
            z = load(f"{stem}.npz")
            meta = json.loads(Path(f"{stem}.json").read_text())
            self.assertEqual(sorted(z), ["A", "F", "G", "G_index", "low", "t"])
            self.assertEqual((z["t"].dtype, z["G_index"].dtype), (np.int64, np.int64))
            self.assertEqual(z["t"].tolist(),
                             [0, 1, *range(500, 24000, 500), 23999, 24000])
            self.assertEqual(z["G_index"].tolist(), [0, 1, 49, 50])
            for k, shape in (("A", (51, 3, 128, 128)), ("F", (51, 128, 128)),
                             ("G", (4, 9, 128, 128)), ("low", (50,))):
                self.assertEqual((z[k].shape, z[k].dtype), (shape, np.float64))
            for k, v in zip("AGF", state):
                self.assertEqual(z[k][0].tobytes(), v.tobytes())
            for i, k in enumerate(C.G_INDEX):
                np.testing.assert_array_equal(z["G"][i], np.roll(state[1], C.TIMES[k], axis=-1))
            want = {"schema": "conflict-v1", "seed": seed, "stage": "conflict", "host": h,
                    "arm": arm, "condition": condition, "lane": lane, "steps": 24000,
                    "valid": True, "map_sha256": DIGEST(M),
                    "start_sha256": DIGEST(*state),
                    "end_sha256": DIGEST(z["A"][-1], z["G"][-1], z["F"][-1]),
                    "npz_sha256": R.sha(Path(f"{stem}.npz").read_bytes()), **extra}
            self.assertEqual({k: meta.get(k) for k in want}, want)
            self.assertLessEqual({"seconds", "source_sha256", "machine"}, set(meta))
            self.assertIn("study/conflict/run.py", meta["source_sha256"])

    def test_world_102_lanes(self):
        with tempfile.TemporaryDirectory() as tmp:
            ends = C.formed_102(X102, DIGEST, ECHO)
            for lane in (1, 5):                                  # frozen and food_both
                out, calls = Path(tmp) / str(lane), []
                good, text = quiet(C.run_conflict, 102, lane, out, ECHO, fake_engine(calls))
                self.assertTrue(good)
                words = [line.split()[0] for line in text.splitlines()]
                self.assertEqual(words, ["READY"] + ["START", "DONE"] * 8)
                self.check_lane(out, 102, lane, calls, ends)
            before = (out / "102/conflict/cw_self_food_both.npz").read_bytes()
            calls = []
            with self.assertRaisesRegex(R.RunError, "already exists"):
                quiet(C.run_conflict, 102, 5, out, ECHO, fake_engine(calls))
            self.assertEqual(calls, [])
            self.assertEqual(before, (out / "102/conflict/cw_self_food_both.npz").read_bytes())
            with self.assertRaisesRegex(R.RunError, "no forming stage"):
                quiet(C.run_form, 102, 0, out, engine=fake_engine(calls))
            self.assertEqual(calls, [])

    def test_world_106_form_gate_conflict(self):
        with tempfile.TemporaryDirectory() as tmp:
            out, calls = Path(tmp), []
            for lane in range(4):
                self.assertTrue(quiet(C.run_form, 106, lane, out, engine=leaky_engine(calls))[0])
            self.assertEqual(len(calls), 8 * 26)
            self.assertTrue(all(c[:2] == (False, X106.map_sha) for c in calls))
            edits = C.form_starts(X106)
            for h, arm in C.BODIES:
                stem = out / f"106/form/{h}_{arm}"
                z = load(f"{stem}.npz")
                meta = json.loads(Path(f"{stem}.json").read_text())
                self.assertEqual(z["t"].tolist(), E.TIMES.tolist())
                self.assertEqual((z["A"].shape, z["G"].shape, z["F"].shape, z["low"].shape),
                                 ((27, 3, 128, 128), (27, 9, 128, 128), (27, 128, 128), (26,)))
                self.assertEqual(z["A"][0].tobytes(), edits[h, arm][0][0].tobytes())
                self.assertEqual((meta["schema"], meta["seed"], meta["stage"], meta["arm"],
                                  meta["steps"], meta["valid"]),
                                 ("conflict-form-v1", 106, "form", arm, 12000, True))
                self.assertLessEqual(
                    {"host", "lane", "seconds", "map_sha256", "start_sha256", "end_sha256",
                     "npz_sha256", "input_start_sha256", "source_sha256", "edit", "machine"},
                    set(meta))
            with self.assertRaisesRegex(R.RunError, "already exists"):
                quiet(C.run_form, 106, 0, out, engine=fake_engine([]))

            calls = []
            with self.assertRaises(OSError):                       # no gate yet
                quiet(C.run_conflict, 106, 0, out, engine=fake_engine(calls))
            (out / "106/gate.json").write_text('{"proceed": false, "reason": "test"}')
            with self.assertRaisesRegex(R.RunError, "proceed"):
                quiet(C.run_conflict, 106, 0, out, engine=fake_engine(calls))
            self.assertEqual(calls, [])
            self.assertFalse((out / "106/conflict").exists())

            (out / "106/gate.json").write_text('{"proceed": true, "reason": "FAKE"}')
            self.assertTrue(quiet(C.run_conflict, 106, 3, out, engine=fake_engine(calls))[0])
            ends = C.formed_106(X106, DIGEST, out)
            self.check_lane(out, 106, 3, calls, ends)

            side = out / "106/form/ccw_both.json"                  # the last start is broken
            meta = json.loads(side.read_text())
            meta["end_sha256"] = "0" * 64
            side.write_text(json.dumps(meta))
            calls = []
            with self.assertRaisesRegex(R.RunError, "does not verify"):
                quiet(C.run_conflict, 106, 0, out, engine=fake_engine(calls))
            self.assertEqual(calls, [])

    def test_bad_values_are_invalid(self):
        def gain(live, A, G, F, smap, n):
            return A * 1.001, G, F, 0.0

        def nan(live, A, G, F, smap, n):
            return A, G, F, float("nan")

        def bad_g(live, A, G, F, smap, n):
            return A, np.full_like(G, np.nan) if n == 500 else G, F, 0.0
        for block in (gain, nan, bad_g):
            _, facts = C.capture(block, np.array, "live", X102.hosts["cw"], X102.M)
            self.assertFalse(facts["valid"])

    @unittest.skipUnless((PRACTICE / "study/theseus/results/runs/99/cw.npz").is_file(),
                         "no practice archive")
    def test_calibrate(self):
        calls = []
        out = C.calibrate(PRACTICE, engine=fake_engine(calls))
        self.assertEqual(sorted(out), ["end_sha256", "end_sha256_live", "steady_seconds",
                                       "steady_seconds_live", "updates", "valid"])
        self.assertEqual([(c[0], c[2]) for c in calls],
                         [(False, 200), (False, 200), (True, 200), (True, 200)])


class Imports(unittest.TestCase):
    def test_guard_refuses_only_unlisted_modules(self):
        with self.assertRaisesRegex(R.RunError, "unchecked import"):
            CHECK_IMPORTS()
        with mock.patch.dict(sys.modules):
            sys.modules.pop("__main__", None)
            sys.modules.pop(__name__, None)
            CHECK_IMPORTS()


class Arguments(unittest.TestCase):
    def test_parse_and_order(self):
        self.assertEqual(C.CONDITIONS,
                         ("fixed", "frozen", "live", "food_one", "food_two", "food_both"))
        self.assertEqual([f"{h}_{a}" for h, a in C.BODIES],
                         [f"{h}_{a}" for h in ("cw", "ccw")
                          for a in ("self", "one", "two", "both")])
        self.assertTrue(C.parse(["--calibrate"]).calibrate)
        base = ["--out", "d"]
        self.assertEqual(
            C.parse(["--world", "102", "--stage", "conflict", "--lane", "5"] + base).lane, 5)
        for bad in (["--world", "102", "--stage", "form", "--lane", "0"] + base,
                    ["--world", "106", "--stage", "form", "--lane", "4"] + base,
                    ["--world", "106", "--stage", "conflict"] + base,
                    ["--calibrate", "--lane", "0"], []):
            with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                C.parse(bad)


if __name__ == "__main__":
    unittest.main()
