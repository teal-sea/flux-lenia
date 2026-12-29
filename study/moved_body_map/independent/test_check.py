"""Checker tests on a practice run of an outside world.

Set MOVED_BODY_FIXTURE (a run folder) and MOVED_BODY_OUTSIDE (its start records) to reuse a
practice run made by replay.py. Without them a 100-step run from a synthetic start is made.
"""
import contextlib
import copy
import io
import json
import os
import shutil
import tempfile
import unittest
from pathlib import Path

import numpy as np

import check
import replay as R
import rules

ROOT = Path(__file__).resolve().parents[3]


def synthetic_start():
    rng = np.random.default_rng(3)
    y, x = np.meshgrid(np.arange(128), np.arange(128), indexing="ij")
    blob = np.exp(-((y - 60) ** 2 + (x - 70) ** 2) / 200.0)
    A = blob[None] * rng.uniform(0.4, 1.2, (3, 128, 128))
    return A, rng.uniform(-1, 1, (9, 128, 128)), rng.uniform(0.1, 0.5, (128, 128))


def quiet(argv):
    with contextlib.redirect_stdout(io.StringIO()):
        return check.main(argv)


class Practice(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp())
        runs, outside = os.environ.get("MOVED_BODY_FIXTURE"), os.environ.get("MOVED_BODY_OUTSIDE")
        if runs and outside:
            cls.runs, cls.outside = Path(runs), Path(outside)
            cls.seed = int(next(p.name for p in sorted(cls.runs.iterdir()) if p.is_dir()))
        else:
            cls.seed, cls.runs, cls.outside = 90, cls.tmp / "runs", cls.tmp / "records"
            (cls.outside / "90").mkdir(parents=True)
            path = cls.outside / "90" / "spatial.npz"
            np.savez(path, **dict(zip("AGF", synthetic_start())))
            R.practice_run(R.load_outside(cls.outside, 90)[0], 90, 100, cls.runs, path)
        cls.folder = cls.runs / str(cls.seed)
        cls.T = json.loads((cls.folder / "meta.json").read_text())["steps"]
        cls.part = cls.tmp / "part.json"
        cls.code = quiet(["--repo", str(ROOT), "--runs", str(cls.runs), "--outside", str(cls.outside),
                          "--out", str(cls.part)])
        cls.report = json.loads(cls.part.read_text())

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp)

    def against(self, score, name):
        path, out = self.tmp / f"{name}.score.json", self.tmp / f"{name}.out.json"
        path.write_text(json.dumps(score))
        code = quiet(["--merge", str(self.part), "--out", str(out), "--score", str(path)])
        return code, json.loads(out.read_text())["score_comparison"]

    def test_clean_run_is_valid(self):
        self.assertEqual((self.code, self.report["faults"]), (0, []))
        self.assertGreater(self.report["largest_differences"]["smallest_wrong_map_A_end"], 1e-4)

    def test_own_score_matches(self):
        code, result = self.against(self.report["recomputed_score"], "same")
        self.assertEqual((code, result["disagreements"], result["missing_in_score"],
                          result["extra_in_score"]), (0, [], [], []))
        self.assertGreater(result["matched_leaves"], 100)

    def test_wrong_score_is_rejected(self):
        good = self.report["recomputed_score"]
        changes = {
            "value": lambda s: s["values"][0]["copies"]["north"].update(left=s["values"][0]["copies"]["north"]["left"] * 1.001),
            "flag": lambda s: s["worlds"][0]["directions"]["north"].update(
                follows=not s["worlds"][0]["directions"]["north"]["follows"]),
            "type": lambda s: s["direction_totals"].update(of=0.0),
            "null": lambda s: s.update(reading=False),
            "missing": lambda s: s.pop("first20"),
            "extra": lambda s: s.update(surplus=1),
        }
        for name, change in changes.items():
            score = copy.deepcopy(good)
            change(score)
            code, result = self.against(score, name)
            self.assertEqual(code, 1, name)
            self.assertTrue(result["disagreements"] or result["missing_in_score"]
                            or result["extra_in_score"], name)

    def test_damaged_files_are_rejected(self):
        raw = (self.folder / "home.npz").read_bytes()
        middle = len(raw) // 2
        damaged = {"cut": raw[:middle], "flipped": raw[:middle] + bytes([raw[middle] ^ 1]) + raw[middle + 1:],
                   "text": b"not an archive"}
        with np.load(self.folder / "home.npz") as z:
            data = dict(z)
        for name, change in (("packed", None), ("pickled", {"t": np.array([None], dtype=object)}),
                             ("short", {"body": data["body"][:-1]}),
                             ("nan", {"food": np.full_like(data["food"], np.nan)})):
            buf = io.BytesIO()
            (np.savez_compressed if change is None else np.savez)(buf, **{**data, **(change or {})})
            damaged[name] = buf.getvalue()
        for name, content in damaged.items():
            path, faults = self.tmp / f"{name}.npz", check.Faults()
            path.write_bytes(content)
            check.load_copy(path, self.T, True, faults, [], name)
            self.assertTrue(faults, name)

    def test_changed_record_fails_replay_and_books(self):
        start = R.load_outside(self.outside, self.seed)[0]
        feats = R.sensor_features(R.sensor_maps(start[0]))
        with np.load(self.folder / "north.npz") as z:
            data = dict(z)
        data["a20"] = data["a20"] + 1e-8
        faults = check.Faults()
        check.replay_first(data, R.copy_start(start, "north"), feats["north"], faults, "north")
        self.assertEqual(len(faults), 1)
        data["eaten"] = data["eaten"] * (1 + 1e-6)
        faults = check.Faults()
        check.check_books(data, R.copy_start(start, "north"), start, "north", self.T, faults, [], "north")
        self.assertTrue(any("body_book" in f for f in faults))

    def test_damaged_world_is_invalid_and_scores_as_nothing(self):
        runs = self.tmp / "broken"
        shutil.copytree(self.folder, runs / str(self.seed))
        (runs / str(self.seed) / "home.npz").write_bytes(b"not an archive")
        out = self.tmp / "broken.json"
        code = quiet(["--repo", str(ROOT), "--runs", str(runs), "--outside", str(self.outside),
                      "--out", str(out)])
        score = json.loads(out.read_text())["recomputed_score"]
        self.assertEqual(code, 1)
        self.assertEqual(score["worlds"], [{"seed": self.seed, "group": "outside", "valid": False}])
        self.assertEqual(score["values"], [{"seed": self.seed, "copies": None}])

    def test_incomplete_record_is_left_out_of_the_score(self):
        runs = self.tmp / "partial"
        folder = runs / str(self.seed)
        folder.mkdir(parents=True)
        for name in ("meta.json", "home.npz"):
            shutil.copy(self.folder / name, folder / name)
        (folder / "home.run.json").write_text("{}")
        out = self.tmp / "partial.json"
        code = quiet(["--repo", str(ROOT), "--runs", str(runs), "--outside", str(self.outside),
                      "--out", str(out)])
        report = json.loads(out.read_text())
        self.assertEqual(code, 1)
        self.assertIn(f"seed {self.seed}: north: file is missing", report["faults"])
        self.assertFalse([n for n in report["worlds"][0]["notes"] if "unexpected file" in n])
        score = report["recomputed_score"]
        self.assertEqual((score["worlds"], score["values"], score["unscored"]), ([], [], []))

    def test_what_counts_as_incomplete(self):
        folder = self.tmp / "marks"
        shutil.copytree(self.folder, folder)
        self.assertFalse(check.incomplete(folder))
        meta = json.loads((folder / "meta.json").read_text())
        (folder / "meta.json").write_text(json.dumps({**meta, "complete": False}))
        self.assertTrue(check.incomplete(folder))
        (folder / "meta.json").write_text(json.dumps(meta))
        (folder / "twin.npz").unlink()
        self.assertTrue(check.incomplete(folder))


class TestWorldRecords(unittest.TestCase):
    """Meta, manifest and first meal checks of a test world, without stepping one."""

    def test_first_meal(self):
        published = R.published_rows(ROOT)
        tables = {"first_meal": {c: {"arm": R.MEAL_ARM[c], "published": published[(56, R.MEAL_ARM[c])]["fraction"],
                                     "got": published[(56, R.MEAL_ARM[c])]["fraction"], "abs": 0.0}
                                 for c in R.MEAL_ARM} | {"twin": "not applicable"}}
        data = {c: {"first_eaten": np.array([published[(56, a)]["fraction"] * 8.0]),
                    "first_food": np.array([8.0])} for c, a in R.MEAL_ARM.items()}
        faults = check.Faults()
        check.check_first_meal(tables, data, published, 56, False, faults)
        self.assertEqual(faults, [])
        data["west"]["first_eaten"] = data["west"]["first_eaten"] + 1e-9
        check.check_first_meal(tables, data, published, 56, False, faults)
        self.assertEqual(len(faults), 1)

    def test_meta_gates(self):
        start = synthetic_start()
        maps = R.sensor_maps(start[0])
        gates = {k: True for k in check.GATES}
        gates["manifest"] = "not applicable"
        faults = check.Faults()
        check.check_meta({"gates": gates}, 56, "pulse", 200, start, maps, ROOT, faults, [])
        self.assertIn("meta: gate manifest is 'not applicable'", faults)
        self.assertIn("meta: a test world must run 50000 steps", faults)

    def test_manifest(self):
        with tempfile.TemporaryDirectory() as d:
            faults, notes = check.Faults(), []
            self.assertEqual(check.check_manifest(d, {}, faults, notes), "absent")
            table = {}
            for name in check.REQUIRED_SOURCES:
                path = Path(d) / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(name)
                table[name] = R.sha256_bytes(name.encode())
            manifest = Path(d) / check.MANIFEST_REL
            manifest.parent.mkdir(parents=True)
            manifest.write_text(json.dumps({"source_sha256": table}))
            self.assertEqual(check.check_manifest(d, table, faults, notes), "compared")
            (Path(d) / check.REQUIRED_SOURCES[1]).write_text("changed")
            self.assertEqual(check.check_manifest(d, table, faults, notes), "failed")


class Parts(unittest.TestCase):
    def test_incomplete_test_world_is_unscored(self):
        def record(seed, partial):
            return {"seed": seed, "group": "pulse", "valid": False, "copies": None, "faults": ["x"],
                    "incomplete": partial}
        score = check.assemble([record(56, True), record(57, False)], [56, 57], [], False)["recomputed_score"]
        self.assertEqual(score["worlds"], [{"seed": 57, "group": "pulse", "valid": False}])
        self.assertEqual(score["values"], [{"seed": 57, "copies": None}])
        self.assertEqual(score["unscored"], [56, *range(58, 66)])

    def test_merge_accounts_for_every_test_seed(self):
        part = {"worlds": [], "expected_seeds": list(range(56, 61)), "run_faults": [], "outside": False}
        _, expected, faults, _ = check.merge([part])
        self.assertEqual((sorted(expected), len(faults)), (list(rules.TEST_SEEDS), 5))
        with self.assertRaises(ValueError):
            check.merge([part, part])


if __name__ == "__main__":
    unittest.main()
