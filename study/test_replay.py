"""Regression tests for study/replay.py (stdlib only, no engine).

Run from the repository root: python3 -B study/test_replay.py
"""
from __future__ import annotations

import copy
import importlib.util
import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("replay", HERE / "replay.py")
R = importlib.util.module_from_spec(spec)
spec.loader.exec_module(R)


def quiet(f, *a, **k):
    with redirect_stdout(io.StringIO()):
        return f(*a, **k)


class Base(unittest.TestCase):
    def setUp(self):
        R.failures.clear()
        self.t = tempfile.TemporaryDirectory(prefix="replay-test-")
        self.tmp = Path(self.t.name)

    def tearDown(self):
        R.failures.clear()
        self.t.cleanup()

    def script(self, body: str) -> Path:
        p = self.tmp / "prog.py"
        p.write_text(body)
        return p


class Produce(Base):
    def test_noop_exit_zero_without_output_fails(self):
        self.script("pass\n")
        out = self.tmp / "out.json"
        self.assertIsNone(quiet(R.produce, "noop", ["prog.py"], self.tmp, out))
        self.assertIn("noop wrote out.json", R.failures)
        quiet(R.compare, "noop matches", None, {"a": 1})
        self.assertIn("noop matches", R.failures)

    def test_stale_record_is_refused(self):
        self.script("pass\n")
        out = self.tmp / "out.json"
        out.write_text("{}")
        self.assertIsNone(quiet(R.produce, "stale", ["prog.py"], self.tmp, out))
        self.assertIn("stale: no stale record before run", R.failures)

    def test_failed_run_with_output_fails(self):
        self.script("open('out.json', 'w').write('{\"a\": 1}')\nraise SystemExit(3)\n")
        out = self.tmp / "out.json"
        self.assertIsNone(quiet(R.produce, "crash", ["prog.py"], self.tmp, out))
        self.assertIn("crash exit 0", R.failures)

    def test_fresh_record_passes(self):
        self.script("open('out.json', 'w').write('{\"a\": 1, \"wall\": 9}')\n")
        new = quiet(R.produce, "ok", ["prog.py"], self.tmp, self.tmp / "out.json")
        quiet(R.compare, "ok matches", new, {"a": 1, "wall": 2})
        self.assertEqual(R.failures, [])


class Compare(Base):
    REC = {"meta": {"host": "a", "git": {"sha": "1"}, "jax": "0.12.1", "backend": "cpu",
                    "x64": True, "wall_seconds": 1.0},
           "measurements": {"X_on": {"eaten": 0.5, "digest_A2": "aa", "wall": 1.0}}}

    def test_metadata_and_timings_ignored(self):
        new = copy.deepcopy(self.REC)
        new["meta"].update(host="b", git={"sha": ""}, jax="9", wall_seconds=5.0)
        new["measurements"]["X_on"]["wall"] = 7.0
        self.assertTrue(quiet(R.compare, "m", new, self.REC, ignore_meta=True))

    def test_digest_difference_fails(self):
        new = copy.deepcopy(self.REC)
        new["measurements"]["X_on"]["digest_A2"] = "ab"
        self.assertFalse(quiet(R.compare, "d", new, self.REC, ignore_meta=True))

    def test_x64_off_fails(self):
        new = copy.deepcopy(self.REC)
        new["meta"]["x64"] = False
        self.assertFalse(quiet(R.compare, "x", new, self.REC, ignore_meta=True))

    def test_missing_field_fails(self):
        new = copy.deepcopy(self.REC)
        del new["measurements"]["X_on"]["eaten"]
        self.assertFalse(quiet(R.compare, "f", new, self.REC, ignore_meta=True))


class Prepare(Base):
    def test_generated_records_are_tracked_and_deleted_from_copy(self):
        for rel in R.GENERATED:
            self.assertTrue((R.ROOT / rel).is_file(), rel)
        R.prepare(self.tmp)
        for rel in R.GENERATED:
            self.assertFalse((self.tmp / rel).exists(), rel)
        for rel in ("study/marked_l/frozen/selection.json", "study/triple_law/witness_X_2x32.txt"):
            self.assertTrue((self.tmp / rel).is_file(), rel)

    def test_every_written_record_is_listed(self):
        # each replayed program's output path, as named in its source
        for rel in ("study/response_law/evidence.json", "study/triple_law/evidence_search.json",
                    "study/triple_law/evidence_tests.json", "study/pair_response/results/raw.json",
                    "study/triple_response/results/raw.json", "study/marked_l/results/raw.json"):
            self.assertIn(rel, R.GENERATED)

    def test_engine_inputs_copy_the_oscillis_genome(self):
        ok = quiet(R.engine_inputs, self.tmp)
        self.assertTrue(ok, R.failures)
        self.assertEqual(R.sha(self.tmp / R.GENOME), R.sha(R.ROOT / R.GENOME))
        self.assertTrue((self.tmp / "engine").is_dir() and (self.tmp / "scripts").is_dir())


class ExactChecks(Base):
    def setUp(self):
        super().setUp()
        self.prior = R.load(HERE / "triple_response/results/raw.json")
        z = self.prior["triple_statistics"]
        self.tiles = {k: z[k + "_tile"] for k in "XY"}
        self.four = R.load(HERE / "verification/four_site_counts.json")
        self.frozen = R.load(HERE / "marked_l/frozen/selection.json")

    def test_tracked_data_passes(self):
        self.assertEqual(R.four_site_ok(self.four, self.tiles), (True, ""))
        self.assertEqual(R.marked_l_ok(self.frozen, self.prior), (True, ""))

    def test_incomplete_shape_inventory_fails(self):
        f = copy.deepcopy(self.four)
        del f["shapes"]["L"]
        self.assertFalse(R.four_site_ok(f, self.tiles)[0])
        f = copy.deepcopy(self.four)
        f["shapes"]["square"]["offsets"] = [[0, 0], [0, 1], [0, 2], [0, 3]]
        self.assertFalse(R.four_site_ok(f, self.tiles)[0])
        f = copy.deepcopy(self.four)
        f["shapes"]["vertical"]["counts_Y"][0] += 1
        self.assertFalse(R.four_site_ok(f, self.tiles)[0])

    def test_tampered_marked_l_selection_fails(self):
        for mutate in (lambda f: f["pairs"][0].__setitem__("L_Y", f["pairs"][0]["L_Y"] + 1),
                       lambda f: f["pairs"][2].__setitem__("predicted_dR_fitted", 0.0),
                       lambda f: f["pairs"][1]["X_tile"][3].__setitem__(5, 1 - f["pairs"][1]["X_tile"][3][5]),
                       lambda f: f["pairs"].pop(),
                       lambda f: f["fitted_rule"].__setitem__("RY_prior", 0.0)):
            f = copy.deepcopy(self.frozen)
            mutate(f)
            self.assertFalse(R.marked_l_ok(f, self.prior)[0])
        p = copy.deepcopy(self.prior)
        p["response"]["RX"] += 1e-9
        self.assertFalse(R.marked_l_ok(self.frozen, p)[0])


class Cli(Base):
    def test_unknown_argument_is_usage_error(self):
        self.assertEqual(quiet(R.main, ["bogus"]), 2)

    def test_help(self):
        buf = io.StringIO()
        with redirect_stdout(buf):
            self.assertEqual(R.main(["--help"]), 0)
        self.assertIn("marked_l", buf.getvalue())

    def test_group_selection(self):
        self.assertEqual(quiet(R.parse, []), ["ring", "law", "tiles"])
        self.assertEqual(quiet(R.parse, ["--engine"]), ["ring", "law", "tiles", "engine"])
        self.assertEqual(quiet(R.parse, ["engine"]), ["engine"])


if __name__ == "__main__":
    sys.exit(0 if unittest.main(exit=False).result.wasSuccessful() else 1)
