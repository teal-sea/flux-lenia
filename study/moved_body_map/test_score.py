"""Scorer tests on made-up records: every inclusive and strict boundary. NumPy only."""
import contextlib
import hashlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import score as S  # noqa: E402

SEEDS = S.TEST_SEEDS
TALLY = {"count", "valid", "by_group", "met"}


def copy_record(match=None, **over):
    matches = {p: 0.0 for p in S.PLACES}
    matches.update(match or {})
    return {"left": 100.0, "matches": matches, "first20": 0.004, "course": {}, **over}


def copies(follow=S.DIRS):
    """home holds 0.75; a following copy matches its target 0.75, another one stays home."""
    c = {"home": copy_record({"home": 0.75}, first20=0.005), "twin": copy_record({"home": 0.75})}
    for d in S.DIRS:
        c[d] = copy_record({d: 0.75} if d in follow else {"home": 0.75})
    return c


def world(seed, follow=S.DIRS, valid=True):
    return {"seed": seed, "group": S.group_of(seed), "valid": valid,
            "copies": copies(follow) if valid else None}


def study(miss=(), follow=(), invalid=()):
    return S.evaluate([world(s, follow if s in miss else S.DIRS, s not in invalid) for s in SEEDS])


def judged(change):
    w = world(56)
    change(w["copies"])
    return S.judge(w)


def put(copy, key, value):
    return lambda c: c[copy]["matches"].__setitem__(key, value)


class Quantities(unittest.TestCase):
    def test_left_ranks_and_first20(self):
        t = np.arange(0, 1001, 100)
        self.assertEqual(S.left_uneaten(t, np.arange(11.0), 1000), 9.5)       # t > 800 only
        self.assertEqual(int((5 * np.arange(0, 50001, 100) > 4 * 50000).sum()), 100)
        self.assertAlmostEqual(S.rank_corr([1, 1, 2, 3], [1, 2, 3, 4]),
                               np.corrcoef([1.5, 1.5, 3, 4], [1, 2, 3, 4])[0, 1], places=15)
        self.assertEqual(S.first20([0.5] * 100, [10.0] * 100), 0.05)

    def test_matches_point_at_the_shifted_body(self):
        B0 = np.random.default_rng(1).random((128, 128))
        for d in S.DIRS:
            z = {"A_end": np.stack([np.roll(B0, S.OFFSETS[d], (0, 1))] * 3),
                 "t": np.arange(0, 1001, 100), "food": np.ones(11), "held_home": np.arange(11.0),
                 "held_target": np.arange(11.0) + 20, "first_eaten": np.ones(100),
                 "first_food": np.ones(100)}
            v = S.copy_values(z, B0, 1000)
            self.assertAlmostEqual(v["matches"][d], 1.0, places=12)
            self.assertEqual(max(v["matches"], key=v["matches"].get), d)
            self.assertEqual(v["course"], {"1000": {"held_home": 10.0, "held_target": 30.0,
                                                    "food": 1.0}})


class Rules(unittest.TestCase):
    def test_direction_boundaries(self):
        north = lambda **m: judged(lambda c: c["north"].__setitem__("matches", {
            **{p: 0.0 for p in S.PLACES}, **m}))["directions"]["north"]
        self.assertTrue(north(north=0.45, home=0.25)["left_home"])            # inclusive 0.20
        self.assertFalse(north(north=0.45, home=0.2500001)["left_home"])
        self.assertTrue(north(north=0.5, east=0.39)["right_way"])
        self.assertEqual(north(north=0.1, east=0.0)["right_way"], True)         # inclusive 0.10
        self.assertFalse(north(north=0.5, east=0.41)["right_way"])
        self.assertTrue(north(north=0.375)["formed"])                          # half of 0.75
        self.assertFalse(north(north=np.nextafter(0.375, 0))["formed"])
        fed = lambda left: judged(lambda c: c["north"].__setitem__("left", left))["directions"]["north"]
        self.assertTrue(fed(1.05 * 100.0)["fed"])
        got = fed(np.nextafter(1.05 * 100.0, 200))
        self.assertEqual((got["fed"], got["follows"], got["steers_and_feeds"]), (False, True, False))

    def test_world_counts(self):
        r = S.judge(world(56, ("north", "east", "south")))
        self.assertEqual((r["n_follows"], r["world_follows"], r["all_four_follow"]), (3, True, False))
        self.assertFalse(S.judge(world(56, ("north", "east")))["world_follows"])
        self.assertTrue(r["first20_home_beats_all_shifts"])
        self.assertAlmostEqual(r["directions"]["west"]["first20_home_minus_dir_1e6"], 1000.0, places=6)
        tie = judged(lambda c: c["west"].__setitem__("first20", c["home"]["first20"]))
        self.assertFalse(tie["first20_home_beats_all_shifts"])

    def test_controls(self):
        self.assertTrue(judged(lambda c: None)["c1"])
        self.assertTrue(judged(put("home", "home", 0.40))["c1"])
        self.assertFalse(judged(put("home", "home", np.nextafter(0.40, 0)))["c1"])
        self.assertFalse(judged(put("home", "west", 0.56))["c1"])
        c2 = lambda key, value: judged(lambda c: c["twin"].__setitem__(key, value))["c2"]
        self.assertTrue(c2("left", 105.0))
        self.assertFalse(c2("left", np.nextafter(105.0, 200)))
        self.assertTrue(judged(put("twin", "home", 0.61))["c2"])
        self.assertFalse(judged(put("twin", "home", 0.59))["c2"])
        self.assertFalse(judged(put("twin", "north", 0.96))["c2"])

    def test_eight_of_ten_and_three_per_group(self):
        self.assertEqual(study([56, 57])["primary"]["verdict"], "pass")           # 8, 3 and 5
        self.assertEqual(study([56, 57, 61])["primary"]["verdict"], "fail")       # 7
        got = study([56, 57, 58])["primary"]                                      # 7, 2 and 5
        self.assertEqual((got["verdict"], got["by_group"]), ("fail", {"pulse": 2, "density": 5}))

    def test_invalid_and_missing_worlds_are_open_slots(self):
        got = study(invalid=(56, 57, 58))
        self.assertEqual((got["primary"]["verdict"], got["primary"]["valid"]), ("undetermined", 7))
        self.assertEqual(got["worlds"][0], {"seed": 56, "group": "pulse", "valid": False})
        self.assertEqual(got["values"][0], {"seed": 56, "copies": None})
        self.assertEqual(study(invalid=(56, 57))["primary"]["verdict"], "pass")
        self.assertEqual(study(miss=(56, 57, 58), invalid=(61,))["primary"]["verdict"], "fail")
        few = S.evaluate([world(s) for s in SEEDS[:3]])
        self.assertIsNone(few["primary"]["met"])
        self.assertIsNone(few["controls"]["c1_home_anchor"]["met"])

    def test_control_verdicts(self):
        rows = [world(s) for s in SEEDS]
        for w in rows[:3]:
            w["copies"]["home"]["matches"]["home"] = 0.3
        got = S.evaluate(rows)
        self.assertEqual(got["controls"]["c1_home_anchor"], {"met": False, "count": 7})
        self.assertEqual(got["primary"]["verdict"], "not testable")
        self.assertIsNone(got["reading"])
        rows = [world(s) for s in SEEDS]
        for w in rows[:3]:
            w["copies"]["twin"]["left"] = 200.0
        self.assertEqual(S.evaluate(rows)["primary"]["verdict"], "unresolved, copies diverge too much")

    def test_readings(self):
        self.assertEqual(study()["reading"], "steers and stays fed")
        rows = [world(s) for s in SEEDS]
        for w in rows:
            for d in S.DIRS:
                w["copies"][d]["left"] = 200.0
        got = S.evaluate(rows)
        self.assertEqual(got["reading"], "steers at a feeding cost")
        self.assertEqual(study(SEEDS)["reading"], "stays near home")
        rows = [world(s, ()) for s in SEEDS]
        for w in rows:
            for d in ("north", "east"):                  # exactly half prefer home
                w["copies"][d]["matches"]["home"] = 0.0
        got = S.evaluate(rows)
        self.assertEqual(got["direction_totals"],
                         {"follows": 0, "steers_and_feeds": 0, "home_preferred": 20, "of": 40})
        self.assertEqual(got["reading"], "breaks anchor without relocating")

    def test_schema_keys(self):
        got = study()
        self.assertEqual(set(got), {
            "schema", "unscored", "controls", "primary", "steers_and_feeds", "all_four_follow",
            "by_direction", "direction_totals", "first20", "reading", "worlds", "values"})
        self.assertEqual(set(got["primary"]), TALLY | {"verdict"})
        self.assertEqual(set(got["steers_and_feeds"]), TALLY | {"verdict"})
        self.assertEqual(set(got["all_four_follow"]), TALLY)
        self.assertEqual(set(got["by_direction"]["west"]["follows"]), TALLY)
        self.assertEqual(set(got["worlds"][0]), {
            "seed", "group", "valid", "c1", "c2", "n_follows", "n_fed", "n_steers_and_feeds",
            "world_follows", "all_four_follow", "world_steers_and_feeds",
            "first20_home_beats_all_shifts", "directions"})
        self.assertEqual(set(got["worlds"][0]["directions"]["north"]), {
            "left_home", "right_way", "formed", "follows", "fed", "steers_and_feeds",
            "first20_home_minus_dir_1e6"})


class Records(unittest.TestCase):
    def test_run_folder_score_and_check(self):
        rng = np.random.default_rng(3)
        with tempfile.TemporaryDirectory() as d:
            runs = Path(d) / "runs"
            A, G, F = rng.random((3, 128, 128)), rng.random((9, 128, 128)), rng.random((128, 128))
            start = Path(d) / "start.npz"
            np.savez(start, A=A, G=G, F=F)
            state = hashlib.sha256(A.tobytes() + G.tobytes() + F.tobytes()).hexdigest()
            meta = {"seed": 70, "practice": True, "start_file": str(start), "steps": 100,
                    "complete": True, "start_state_sha256": state,
                    "gates": {g: ("not applicable" if g in S.PRACTICE_NA else True) for g in S.GATES}}
            folder = runs / "70"
            folder.mkdir(parents=True)
            for c in S.COPIES:
                np.savez(folder / f"{c}.npz", A_end=np.roll(A, S.OFFSETS[c], (1, 2)),
                         t=np.array([0, 100]), food=np.ones(2), held_home=np.ones(2),
                         held_target=np.ones(2), first_eaten=np.ones(100), first_food=np.ones(100))
            (folder / "meta.json").write_text(json.dumps(meta))
            got = S.score_dir(runs)
            self.assertEqual((got["unscored"], got["primary"]["verdict"], got["primary"]["valid"]),
                             ([], "undetermined", 0))
            self.assertEqual(got["worlds"][0]["n_follows"], 4)
            out = Path(d) / "score.json"
            quiet = contextlib.redirect_stdout(io.StringIO())
            with quiet:
                self.assertEqual(S.main(["--runs", str(runs), "--out", str(out)]), 0)
                self.assertEqual(S.main(["--runs", str(runs), "--out", str(out), "--check"]), 0)
                self.assertEqual(S.main(["--runs", str(runs), "--tables"]), 0)
                out.write_text(out.read_text() + " ")
                self.assertEqual(S.main(["--runs", str(runs), "--out", str(out), "--check"]), 2)

            meta["gates"]["finite"] = False
            (folder / "meta.json").write_text(json.dumps(meta))
            self.assertEqual(S.score_dir(runs)["values"], [{"seed": 70, "copies": None}])

            # a test world with a failed gate is listed, an incomplete one is unscored
            for seed, complete in ((56, True), (57, False)):
                (runs / str(seed)).mkdir()
                for c in S.COPIES:
                    (runs / str(seed) / f"{c}.npz").write_bytes(b"")
                (runs / str(seed) / "meta.json").write_text(json.dumps(
                    {**meta, "seed": seed, "practice": False, "complete": complete}))
            got = S.score_dir(runs)
            self.assertEqual(got["unscored"], list(range(57, 66)))
            self.assertEqual([w["seed"] for w in got["worlds"]], [56, 70])

    def test_not_applicable_is_refused_on_a_test_world(self):
        gates = {g: ("not applicable" if g in S.PRACTICE_NA else True) for g in S.GATES}
        self.assertTrue(S.gates_pass({"seed": 70, "practice": True, "gates": gates}))
        self.assertFalse(S.gates_pass({"seed": 56, "practice": False, "gates": gates}))
        self.assertFalse(S.gates_pass({"seed": 56, "practice": True, "gates": gates}))


if __name__ == "__main__":
    unittest.main()
