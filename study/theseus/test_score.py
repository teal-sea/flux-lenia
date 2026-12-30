"""Scorer tests on hand made toy records. No world is advanced; nothing here is measured data.

The toys keep labels only where a rule puts them. Between gates a counter is the unfiltered
field scaled to the amount its last filter retained, which is not engine dynamics.
"""
from __future__ import annotations

import contextlib
import importlib.util
import io
import json
import shutil
import subprocess
import sys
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


S = _load("theseus_score_test", HERE / "score.py")
OC = _load("theseus_old_capacity_test", HERE / "old_capacity.py")
CENTER = [10, 120]   # both disk axes wrap for some offsets


def toy_start(kind="move"):
    A = np.zeros((3, 128, 128))
    if kind == "uniform":   # thinner crowds wherever an inspection looks
        for order in S.DIRECTIONS:
            for off in S.MASKS[order][:4]:
                A[:, S.disk(CENTER, off)] = 0.05
    A[:, S.disk(CENTER, (0, 0))] = np.array([0.2, 0.3, 0.5])[:, None]
    A[2, CENTER[0], CENTER[1]] = 0.75
    return A, np.zeros((9, 128, 128)), np.ones((128, 128))


def center_of(A):
    return S.first_center(A)


def toy_record(arm, kind="move", N=1):
    """kind 'move': physical state and labels translate with the drive (home arm stays).
    kind 'uniform': static body, both sources split in one proportion everywhere after t0.
    kind 'crowds': as 'move', but nothing has left home by the first inspection."""
    A0, G0, F0 = toy_start(kind)
    center = center_of(A0)
    home = S.disk(center, (0, 0))
    P0 = float((A0 * home).sum())
    Q0 = float((A0 * ~home).sum() + F0.sum())
    total = P0 + Q0
    offs = S.offsets_for(arm, N)

    def physical(step):
        off = tuple(offs[step // N])
        if kind == "uniform":
            off = (0, 0)
        if kind == "crowds" and step <= 32 * N:
            off = (0, 0)
        A, F = (np.roll(x, off, axis=(-2, -1)) for x in (A0, F0))
        if kind == "uniform":
            alpha = P0 / total
            return A, F, alpha * A, alpha * F, (1 - alpha) * A, (1 - alpha) * F
        m = np.roll(home, off, axis=(0, 1))
        return A, F, A * m, np.zeros_like(F), A * ~m, F.copy()

    times = {"gate": [32 * k * N for k in range(1, 6)],
             "probe": [1] + [32 * k * N + 1 for k in range(1, 5)]}
    rec = {f"{p}_{n}": np.zeros(s) for p in times for n, s in S.STATE_SHAPES.items()}
    kept = {o: [P0, Q0] for o in S.DIRECTIONS}
    after = {}
    for k in range(5):
        for prefix in ("probe", "gate"):
            # a probe follows its filter by one update: use the offset of the block it is in
            step = times[prefix][k]
            A, F, PA, PF, QA, QF = physical(step if prefix == "gate" else (step - 1))
            if prefix == "probe" and k == 0:
                A, F, PA, PF, QA, QF = A0, F0, A0 * home, 0 * F0, A0 * ~home, F0
                if kind == "uniform":
                    a = P0 / total
                    PA, PF, QA, QF = a * A0, a * F0, (1 - a) * A0, (1 - a) * F0
            rec[f"{prefix}_A"][k], rec[f"{prefix}_F"][k] = A, F
            DA, DF = rec[f"{prefix}_DA"][k], rec[f"{prefix}_DF"][k]
            DA[0], DF[0], DA[1], DF[1] = PA, PF, QA, QF
            for order, (p, q) in S.COUNTER.items():
                for field, plain, amount, scale in ((p, 0, kept[order][0], P0),
                                                    (q, 1, kept[order][1], Q0)):
                    DA[field] = DA[plain] * (amount / scale)
                    DF[field] = DF[plain] * (amount / scale)
        for order, (p, q) in S.COUNTER.items():
            m = S.disk(center, S.MASKS[order][k])
            after[order] = [float(rec["gate_DA"][k, f][:, m].sum()) for f in (p, q)]
        kept = dict(after)

    rec["gate_t"] = np.array(times["gate"], dtype=np.int64)
    rec["probe_t"] = np.array(times["probe"], dtype=np.int64)
    rec["frame_t"] = np.arange(41, dtype=np.int64) * 4 * N
    rec["sample_t"] = np.arange(161, dtype=np.int64) * N
    rec["offsets"] = offs
    for key in S.VISUALS:
        rec[key] = np.zeros((41, 128, 128), dtype=np.float32)
    rec["body"][0], rec["mark_body"][0] = A0.sum(0), (A0 * home).sum(0)
    for key in ("tv", "drift", "residual", "minimum", "subset"):
        rec[key] = np.zeros(161)
    rec["tv"][0] = 1.0
    for k in range(5):
        s, DA, DF = 32 * (k + 1), rec["gate_DA"][k], rec["gate_DF"][k]
        rec["body"][8 * (k + 1)] = rec["gate_A"][k].sum(0)
        rec["mark_body"][8 * (k + 1)] = DA[0].sum(0)
        rec["mark_food"][8 * (k + 1)] = DF[0]
        d = S.diagnostics_of(rec["gate_A"][k], rec["gate_F"][k], DA, DF, total, P0, Q0)
        for key, value in d.items():
            rec[key][s] = value
    # tv between gates: hold the previous bound (any non increasing series is acceptable)
    level = 0.0 if kind == "uniform" else 1.0
    rec["tv"][1:] = level
    for k in range(5):
        DA, DF = rec["gate_DA"][k], rec["gate_DF"][k]
        rec["tv"][32 * (k + 1)] = S.tv_of(DA[0], DF[0], DA[1], DF[1], P0, Q0)
    return rec


def write_world(root: Path, kind="move", N=1):
    """Practice layout: root/start and root/runs/99."""
    start, runs = root / "start", root / "runs" / "99"
    start.mkdir(parents=True)
    runs.mkdir(parents=True)
    A, G, F = toy_start(kind)
    np.savez_compressed(start / "start.npz", A=A, G=G, F=F)
    (start / "start.meta.json").write_text(json.dumps({
        "seed": 99, "start_state_sha256": S.SC.digest(A, G, F),
        "npz_sha256": S.file_sha(start / "start.npz")}))
    for arm in S.ARMS:
        save_arm(root, arm, toy_record(arm, kind, N))
        side = {"schema": 1, "seed": 99, "arm": arm, "practice": True, "interval": N,
                "steps": 160 * N, "center": center_of(A),
                "start_sha256": S.file_sha(start / "start.npz"),
                "state_sha256": S.SC.digest(A, G, F),
                "map_sha256": S.SC.digest(S.RL.fixed_body_mirror(A)), "manifest_sha256": None,
                "npz_sha256": S.file_sha(runs / f"{arm}.npz"), **S.VERSIONS, "cpu": "toy",
                "seconds": 2.0, "steady_seconds": 1.0}
        (runs / f"{arm}.json").write_text(json.dumps(side))


def save_arm(root: Path, arm: str, rec: dict):
    np.savez_compressed(root / "runs" / "99" / f"{arm}.npz", **rec)


def edit_side(root: Path, name: str, changes: dict):
    path = root / "runs" / "99" / f"{name}.json"
    side = json.loads(path.read_text())
    side.update(changes)
    path.write_text(json.dumps(side))


def score_toy(root: Path):
    return S.score(root / "runs", root / "start", 1)


class ToyWorlds(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.move = Path(cls.tmp.name) / "move"
        write_world(cls.move)
        cls.result = score_toy(cls.move)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_translated_positive_and_row_keys(self):
        rows = self.result["rows"]
        self.assertEqual([r["direction"] for r in rows], ["cw", "ccw"])
        keys = {"seed", "direction", "anchor", "hits", "tour", "carry", "background", "opposite",
                "stationary", "single", "capacity", "pooled", "excess", "tv", "large"}
        for r in rows:
            self.assertEqual(set(r), keys)
            self.assertTrue(r["anchor"] and r["tour"] and r["large"], r)
            self.assertEqual(r["hits"], [True] * 5)
            for key in ("carry", "single", "capacity", "excess", "tv"):
                np.testing.assert_allclose(r[key], [1] * 5, atol=1e-12, err_msg=key)
            for key in ("background", "opposite", "stationary"):
                self.assertEqual(r[key], [0.0] * 5, key)
        P0, Q0 = (self.result["worlds"][0][k] for k in ("P0", "Q0"))
        self.assertAlmostEqual(rows[0]["pooled"][3], P0 / (P0 + Q0), places=12)

    def test_immobile_home_and_both_orders_are_shown(self):
        world = self.result["worlds"][0]
        self.assertFalse(any(world["shape"]["home"]["corner_matches"][0][k] > 0.5
                             for k in ("N", "NE", "E")))
        self.assertEqual(world["arms"]["home"]["orders"]["cw"]["carry"], [0.0] * 5)
        self.assertEqual(set(world["arms"]["cw"]["orders"]), {"cw", "ccw"})
        self.assertIsNone(self.result["panel"])
        self.assertIn("max_errors", world["arms"]["ccw"])

    def test_uniform_split_null(self):
        with tempfile.TemporaryDirectory() as d:
            write_world(Path(d), "uniform")
            for r in score_toy(Path(d))["rows"]:
                np.testing.assert_allclose(r["carry"], r["background"], atol=1e-12)
                self.assertGreater(min(r["carry"]), 0.0)
                self.assertLessEqual(max(r["excess"]), 1e-12)
                self.assertFalse(r["large"] or r["tour"])
                np.testing.assert_allclose(r["tv"], [0] * 5, atol=1e-12)

    def test_different_crowds_give_no_joint_passage(self):
        with tempfile.TemporaryDirectory() as d:
            write_world(Path(d), "crowds")
            for r in score_toy(Path(d))["rows"]:
                self.assertEqual(r["carry"], [0.0] * 5)
                self.assertEqual(r["single"][0], 0.0)
                np.testing.assert_allclose(r["single"][1:], [1] * 4, atol=1e-12)
                self.assertFalse(r["large"])

    def copy(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        root = Path(d.name) / "w"
        shutil.copytree(self.move, root)
        return root

    def reject(self, pattern, arm="cw", mutate=None, side=None):
        root = self.copy()
        if mutate:
            with np.load(root / "runs" / "99" / f"{arm}.npz") as z:
                rec = dict(z)
            mutate(rec)
            save_arm(root, arm, rec)
            edit_side(root, arm,
                      {"npz_sha256": S.file_sha(root / "runs" / "99" / f"{arm}.npz")})
        if side:
            edit_side(root, arm, side)
        with self.assertRaisesRegex(S.Invalid, pattern):
            score_toy(root)

    def test_sidecar_corruption(self):
        for side, word in (({"npz_sha256": "0" * 64}, "array file changed"),
                           ({"state_sha256": "0" * 64}, "state_sha256"),
                           ({"map_sha256": "0" * 64}, "map_sha256"),
                           ({"center": [0, 0]}, "center"), ({"jax": "0.11"}, "jax"),
                           ({"seed": True}, "seed"), ({"arm": "ccw"}, "arm"),
                           ({"manifest_sha256": "0" * 64}, "manifest"),
                           ({"seconds": 0}, "positive"), ({"host": "x"}, "keys differ"),
                           ({"cpu": "other"}, "cpu differs")):
            with self.subTest(word):
                self.reject(word, side=side)

    def test_record_corruption(self):
        def extra(r):
            r["more"] = np.zeros(1)

        def narrow(r):
            r["gate_A"] = r["gate_A"].astype(np.float32)

        def clock(r):
            r["probe_t"][1] += 1

        def drive(r):
            r["offsets"][40] = 0

        def nan(r):
            r["probe_G"][2, 3, 4, 5] = np.nan

        def overlap(r):   # marked mass counted in both sources
            r["gate_DA"][0, 1] += r["gate_DA"][0, 0]

        def probe(r):
            r["probe_DF"][3, 0, 1, 1] += 1e-3

        def unfiltered(r):   # a counter that was never filtered
            r["gate_DA"][2, 3], r["gate_DF"][2, 3] = r["gate_DA"][2, 1], r["gate_DF"][2, 1]

        def series(r):
            r["residual"][7] = 2e-8

        def rise(r):
            r["tv"][5] = 0.5

        def gate_record(r):
            r["drift"][32] = 5e-9

        def display(r):
            r["body"][8, 0, 0] += 1

        for mutate, word in ((extra, "keys differ"), (narrow, "float32"), (clock, "clock"),
                             (drive, "offsets"), (nan, "not finite"), (overlap, "gate 0"),
                             (probe, "probe 3"), (unfiltered, "retained"),
                             (series, "residual"), (rise, "tv increases"),
                             (gate_record, "recorded drift"), (display, "display field")):
            with self.subTest(word):
                self.reject(word, mutate=mutate)

    def test_missing_arm_and_stray_entry(self):
        root = self.copy()
        (root / "runs" / "99" / "ccw.npz").unlink()
        with self.assertRaisesRegex(S.Invalid, "files missing"):
            score_toy(root)
        root = self.copy()
        (root / "runs" / "SHA256SUMS").write_text("")
        with self.assertRaisesRegex(S.Invalid, "exactly the seed folders"):
            score_toy(root)
        with self.assertRaisesRegex(S.Invalid, "missing"):
            S.score(self.move / "runs")   # a practice folder is not a panel

    def test_command_line_fresh_check_and_optimised(self):
        root = self.copy()
        args = ["--runs", str(root / "runs"), "--practice-start", str(root / "start"),
                "--interval", "1"]
        out = root / "score.json"

        def run(*extra):
            return subprocess.run([sys.executable, "-O", "-B", str(HERE / "score.py"), *args,
                                   *extra], capture_output=True, text=True)

        first = run("--out", str(out))
        self.assertEqual(first.returncode, 0, first.stderr)
        self.assertEqual(run("--check", str(out)).returncode, 0)
        before = out.read_bytes()
        self.assertEqual(run("--out", str(out)).returncode, 1)
        self.assertEqual(out.read_bytes(), before)
        out.write_bytes(before + b" ")
        self.assertEqual(run("--check", str(out)).returncode, 2)
        edit_side(root, "home", {"numpy": "1"})
        bad = run("--out", str(root / "other.json"))
        self.assertEqual(bad.returncode, 1, bad.stdout)
        self.assertIn("INVALID", bad.stderr)
        self.assertFalse((root / "other.json").exists())


class Thresholds(unittest.TestCase):
    def test_gate_edges(self):
        ok = {"drift": 1e-8, "residual": 1e-8, "subset": 1e-8, "minimum": -1e-10}
        S.check_gates(ok, "edge")
        for key, value in ok.items():
            worse = np.nextafter(value, -np.inf if key == "minimum" else np.inf)
            for bad in (worse, np.nan):
                with self.assertRaises(S.Invalid):
                    S.check_gates({**ok, key: bad}, "edge")
        S.check_nonincreasing([0.0, 1e-8], "x")
        with self.assertRaises(S.Invalid):
            S.check_nonincreasing([0.0, np.nextafter(1e-8, 1)], "x")

    def test_large_is_strict_and_excess_uses_the_greatest_comparison(self):
        self.assertFalse(S.is_large(0.01))
        self.assertTrue(S.is_large(np.nextafter(0.01, 1)))
        got = S.excess_of([0.5] * 3, [0.4, 0.1, 0.1], [0.1, 0.3, 0.1], [0.1, 0.1, 0.2])
        np.testing.assert_allclose(got, [0.1, 0.2, 0.3])
        self.assertEqual(S.first_not_above([0.2, 0.01, 0.3], 0.01), 2)
        self.assertIsNone(S.first_not_above([0.2], 0.01))

    def test_verdict_counts(self):
        def minima(above):
            return {s: 0.02 if i < above else 0.01 for i, s in enumerate(S.SEEDS)}

        self.assertEqual([S.verdict_of(minima(n))["prediction"] for n in (4, 5, 6)],
                         ["supported", "mixed", "contradicted"])
        with self.assertRaises(S.Invalid):
            S.verdict_of({101: 0.0})

    def test_panel_uses_the_lesser_direction_per_world(self):
        rows = [{"seed": s, "direction": d, "carry": [0.5] * 5, "tour": d == "cw",
                 "excess": [0, 0, 0, 0.5 if d == "cw" or s < 104 else 0.0, 0.0],
                 "large": d == "cw" or s < 104} for s in S.SEEDS for d in S.DIRECTIONS]
        got = S.panel_of(rows)
        self.assertEqual((got["prediction"], got["worlds_above"]), ("supported", 3))
        self.assertEqual(got["large_directions"], {"cw": 10, "ccw": 3})
        self.assertEqual((got["tours"], got["worlds_with_both_tours"]), ({"cw": 10, "ccw": 0}, 0))
        self.assertEqual(got["minima"], {"min": 0.0, "median": 0.0, "max": 0.5})

    def test_disk_wraps_and_is_closed(self):
        m = S.disk([0, 0], (0, 0))
        self.assertTrue(m[8, 0] and m[-8, 0] and m[0, -8])
        self.assertFalse(m[9, 0] or m[8, 1])
        self.assertEqual(int(m.sum()), 197)
        for offs in S.MASKS.values():
            self.assertFalse((S.disk([3, 4], offs[0]) & S.disk([3, 4], offs[1])).any())
            self.assertEqual(offs[3], (0, 0))

    def test_gate_offsets_match_the_drive(self):
        for d in S.DIRECTIONS:
            np.testing.assert_array_equal(S.offsets_for(d, 500)[32::32], S.MASKS[d])
        self.assertFalse(S.offsets_for("home", 500).any())


class Manifest(unittest.TestCase):
    def test_required_files_and_bytes(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            names = list(S.REQUIRED_SOURCES) + [
                f"study/loop_body_map/results/runs/{s}/{n}" for s in S.SEEDS
                for n in ("start.npz", "start.meta.json")]
            for name in names:
                (root / name).parent.mkdir(parents=True, exist_ok=True)
                (root / name).write_text(name)
            path = root / "manifest.json"

            def write(files):
                path.write_text(json.dumps({"schema": 1, "base": S.BASE, "files": files}))

            files = {n: S.file_sha(root / n) for n in names}
            write(files)
            self.assertEqual(S.load_manifest(path, root), S.file_sha(path))
            write({k: v for k, v in files.items() if not k.endswith("run.py")})
            with self.assertRaisesRegex(S.Invalid, "lacks required"):
                S.load_manifest(path, root)
            write(files)
            (root / names[-1]).write_text("changed")
            with self.assertRaisesRegex(S.Invalid, "differs from the manifest"):
                S.load_manifest(path, root)


class Capacity(unittest.TestCase):
    def test_ratios_and_world_rule(self):
        A, _, _ = toy_start()
        B0 = A.sum(0)
        center = S.first_center(A)
        bodies = [np.roll(B0, off, axis=(0, 1)) for off in S.MASKS["cw"]]
        bodies[1] = 0.25 * bodies[1]
        bodies[4] = 0.0 * bodies[4]
        got = OC.ratios(B0, bodies, "cw", 8)
        np.testing.assert_allclose(got["ratio"], [1, 0.25, 1, 1, 0])
        self.assertEqual((got["bound_four"], got["bound_five"]), (0.25, 0.0))
        self.assertEqual(center, CENTER)
        worlds = [{"8": {"cw": got, "ccw": {**got, "bound_four": 0.75}}}]
        s = OC.summarize(worlds, 8)["bound_four"]
        self.assertEqual((s["worlds_above_0.1"], s["worlds_above_0.5"]), (1, 0))


if __name__ == "__main__":
    unittest.main()
