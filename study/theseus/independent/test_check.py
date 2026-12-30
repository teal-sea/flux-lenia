"""Synthetic cases and deliberately broken controls. No measured or matured data."""
import contextlib
import io
import json
import shutil
import tempfile
import unittest
from pathlib import Path

import numpy as np

import check as C

N = C.SIZE
CENTRE = (64, 64)


def brute_disk(centre, shift):
    """The mask written a second way, over signed wrapped differences."""
    y, x = np.indices((N, N))
    dy = (y - centre[0] - shift[0] + N // 2) % N - N // 2
    dx = (x - centre[1] - shift[1] + N // 2) % N - N // 2
    return dy * dy + dx * dx <= 64


class Toy:
    """Small dynamics with the exchange of the study. The map offset sets the drift."""
    decay, rate = 0.0005, 0.1
    M0 = np.zeros((N, N))

    def __init__(self, A0=None):
        pass

    def step(self, A, G, F, off):
        dy = np.full(A.shape, 0.3 + 0.004 * off[0])
        dx = np.full(A.shape, 0.2 + 0.004 * off[1])
        moved = C.move(A, dy, dx)
        den = moved.sum(axis=0)
        take = 0.01 * F * den / (1.0 + den)
        frac = np.divide(moved, den, out=np.zeros_like(moved), where=den > 0.0)
        uptake = take[None] * frac
        F1 = C.diffuse(F + self.decay * den - take, self.rate)
        return moved * (1.0 - self.decay) + uptake, G, F1, dy, dx, uptake


def synthetic_start():
    y, x = np.indices((N, N))
    blob = np.exp(-((y - 64) ** 2 + (x - 64) ** 2) / 128.0)
    A = np.stack([blob, 0.5 * blob, 0.25 * blob])
    G = np.ones((9, N, N)) * np.arange(9)[:, None, None] / 10.0
    return A, G, np.full((N, N), 0.05)


def produce(arm, start):
    """One practice archive at interval 1 under the toy dynamics."""
    toy, centre = Toy(), C.centre_of(start[0])
    z = {k: np.zeros(shape, dtype) for k, (dtype, shape) in C.layout().items()}
    z["gate_t"][:] = [32, 64, 96, 128, 160]
    z["probe_t"][:] = [1, 33, 65, 97, 129]
    z["frame_t"][:] = np.arange(41) * 4
    z["sample_t"][:] = np.arange(161)
    state = (*start, *C.initial_labels(start[0], start[2], centre))
    P0, Q0 = (float(v) for v in C.totals(state[3], state[4])[:2])

    def put(prefix, k, s):
        for name, value in zip(("A", "G", "F", "DA", "DF"), s):
            z[f"{prefix}_{name}"][k] = value

    for t in range(161):
        if t:
            off = C.offset(arm, t, 1)
            z["offsets"][t] = off
            state = C.advance(toy, state, off)
        A, _, F, DA, DF = state
        z["tv"][t] = C.total_variation(DA, DF, P0, Q0)
        mass = start[0].sum() + start[2].sum()
        dyed = C.totals(DA, DF)
        z["drift"][t] = max(abs((A.sum() + F.sum()) / mass - 1), abs(dyed[0] / P0 - 1),
                            abs(dyed[1] / Q0 - 1))
        z["residual"][t] = max(C.peak(DA[0] + DA[1] - A), C.peak(DF[0] + DF[1] - F))
        z["minimum"][t] = min(A.min(), F.min(), DA.min(), DF.min())
        z["subset"][t] = max(0.0, max((x[i] - x[i % 2]).max() for x in (DA, DF) for i in range(2, 6)))
        if t % 4 == 0:
            z["body"][t // 4] = A.sum(axis=0)
            z["mark_body"][t // 4] = DA[0].sum(axis=0)
            z["mark_food"][t // 4] = DF[0]
        if t % 32 == 1:
            put("probe", t // 32, state)
        if t and t % 32 == 0:
            k = t // 32 - 1
            put("gate", k, state)
            DA, DF = DA.copy(), DF.copy()
            for i, order in enumerate(C.ORDERS, 1):
                keep = brute_disk(centre, C.DISKS[order][k])
                DA[2 * i:2 * i + 2] *= keep
                DF[2 * i:2 * i + 2] = 0.0
            state = (*state[:3], DA, DF)
    return z


def write_run(folder, start_dir, arm, z, start):
    np.savez_compressed(folder / f"{arm}.npz", **z)
    meta = {"schema": 1, "seed": 99, "arm": arm, "practice": True, "interval": 1, "steps": 160,
            "center": list(C.centre_of(start[0])),
            "start_sha256": C.file_digest(start_dir / "start.npz"),
            "state_sha256": C.R.digest(*start), "map_sha256": C.R.digest(Toy.M0),
            "manifest_sha256": None, "npz_sha256": C.file_digest(folder / f"{arm}.npz"),
            "cpu": "synthetic", "seconds": 1.0, "steady_seconds": 1.0, **C.VERSIONS}
    (folder / f"{arm}.json").write_text(json.dumps(meta))


class Masks(unittest.TestCase):
    def test_disks(self):
        for centre in ((0, 0), (127, 3), CENTRE):
            for order in C.ORDERS:
                for shift in C.DISKS[order]:
                    self.assertTrue(np.array_equal(C.disk(centre, shift), brute_disk(centre, shift)))
        self.assertEqual(int(C.disk((0, 0)).sum()), 197)
        for order in C.ORDERS:
            masks = [C.disk(CENTRE, s) for s in C.DISKS[order][:4]]
            self.assertEqual(int(sum(m.astype(int) for m in masks).max()), 1)

    def test_gate_offsets_are_the_clock(self):
        for arm in C.ORDERS:
            for interval in (1, 500):
                for k in range(5):
                    self.assertEqual(C.offset(arm, 32 * (k + 1) * interval, interval), C.DISKS[arm][k])
        self.assertEqual(C.offset("cw", 1, 500), (-1, 0))
        self.assertEqual(C.offset("cw", 32 * 500 + 1, 500), (-32, 1))
        self.assertEqual(C.offset("home", 77, 1), (0, 0))

    def test_first_maximum_is_row_major(self):
        A = np.zeros((3, N, N))
        A[0, 5, 9] = A[1, 4, 100] = 2.0
        self.assertEqual(C.centre_of(A), (4, 100))


class Dye(unittest.TestCase):
    def test_move_wraps_and_splits(self):
        q = np.zeros((1, N, N))
        q[0, 127, 0] = 1.0
        got = C.move(q, np.full(q.shape, 0.25), np.full(q.shape, -0.5))
        self.assertEqual((got[0, 127, 0], got[0, 127, 127], got[0, 0, 0], got[0, 0, 127]),
                         (0.375, 0.375, 0.125, 0.125))

    def test_decay_to_food_then_uptake_and_old_fraction(self):
        DA, DF = np.zeros((2, 3, N, N)), np.zeros((2, N, N))
        DA[0, 0, 10, 10], DF[1, 10, 10] = 1.0, 1.0
        F = DF.sum(axis=0)
        still = np.zeros((3, N, N))
        eat = np.zeros((3, N, N))
        DA1, DF1 = C.label_step(DA, DF, F, still, still, eat, 0.0005, 0.1)
        self.assertAlmostEqual(DF1[0].sum(), 0.0005, delta=1e-15)
        self.assertAlmostEqual(DF1[0, 10, 10], 0.6 * 0.0005, delta=1e-15)
        eat[1, 10, 10] = 0.5
        F1 = DF1.sum(axis=0)
        DA2, DF2 = C.label_step(DA1, DF1, F1, still, still, eat, 0.0005, 0.1)
        share = DF1[0, 10, 10] / F1[10, 10]  # old food, before this step's decay
        self.assertAlmostEqual(DA2[0, 1, 10, 10], share * 0.5, delta=1e-15)
        self.assertAlmostEqual(C.totals(DA2, DF2).sum(), 2.0, delta=1e-13)

    def test_uniform_split_stays_split_and_swaps_commute(self):
        start = synthetic_start()
        A, G, F = start
        DA, DF = np.stack([0.3 * A, 0.7 * A]), np.stack([0.3 * F, 0.7 * F])
        one = C.advance(Toy(), (A, G, F, DA, DF), (0, 1))
        two = C.advance(Toy(), (A, G, F, DA[::-1], DF[::-1]), (0, 1))
        self.assertLess(C.peak(one[3][0] - 0.3 * one[0]), 1e-15)
        self.assertLess(C.peak(one[4][1] - 0.7 * one[2]), 1e-15)
        for i in range(3):
            self.assertTrue(np.array_equal(one[i], two[i]))
        self.assertTrue(np.array_equal(one[3][::-1], two[3]))

    def test_filter(self):
        DA, DF = np.ones((6, 3, N, N)), np.ones((6, N, N))
        A, F = C.inspect(DA, DF, CENTRE, 0)
        self.assertTrue(np.array_equal(A[:2], DA[:2]) and np.array_equal(F[:2], DF[:2]))
        self.assertEqual(float(F[2:].sum()), 0.0)
        self.assertEqual(float(A[2].sum()), 3 * 197)
        self.assertEqual((A[2, 0, 32, 64], A[4, 0, 64, 96], A[4, 0, 32, 64]), (1.0, 1.0, 0.0))


def visits(wheres, apart=()):
    """Hand built arrivals. At inspection k the marked body sits in the disk at wheres[k].

    Each counter carries what it kept last time. apart[k], if given, is where the
    counters' own material sits instead of with the unfiltered crowd.
    """
    A = np.zeros((3, N, N))
    A[0][C.disk(CENTRE)] = 2.0
    A[0, 0, 0] = 1.0
    start = (A, None, np.full((N, N), 0.01))
    mass = 2.0 * C.disk(CENTRE).sum()
    z = {"gate_A": np.zeros((5, 3, N, N)), "gate_DA": np.zeros((5, 6, 3, N, N)),
         "gate_DF": np.zeros((5, 6, N, N))}
    held = [mass, mass]
    for k, where in enumerate(wheres):
        DA, DF = z["gate_DA"][k], z["gate_DF"][k]
        crowd = C.disk(CENTRE, where)
        DA[0, 0][crowd] = mass / crowd.sum()
        own = C.disk(CENTRE, apart[k]) if apart else crowd
        for i in (1, 2):
            DA[2 * i, 0][own] = held[i - 1] / own.sum()
        z["gate_A"][k] = DA[0]
        kept = C.inspect(DA, DF, CENTRE, k)[0]
        held = [float(kept[2].sum()), float(kept[4].sum())]
    return C.count(z, start, CENTRE)


class Recount(unittest.TestCase):
    def test_translated_positive(self):
        t = visits(C.DISKS["cw"])
        np.testing.assert_allclose(t["orders"]["cw"]["carry"], 1.0, atol=1e-12)
        np.testing.assert_allclose(t["orders"]["cw"]["single"], 1.0, atol=1e-12)
        self.assertEqual(t["orders"]["ccw"]["carry"], [0.0] * 5)

    def test_immobile_negative(self):
        t = visits([(0, 0)] * 5)
        for order in C.ORDERS:
            self.assertEqual(t["orders"][order]["carry"], [0.0] * 5)
            self.assertEqual(t["orders"][order]["capacity"], [0.0] * 5)

    def test_different_crowds_pass_each_visit_but_not_all(self):
        route = C.DISKS["cw"]
        # The counted material stays at the first stop while other crowds appear at later ones.
        t = visits(route, apart=[route[0]] * 5)
        own = t["orders"]["cw"]
        np.testing.assert_allclose(own["single"], 1.0, atol=1e-12)
        self.assertAlmostEqual(own["carry"][0], 1.0, delta=1e-12)
        self.assertEqual(own["carry"][1:], [0.0] * 4)

    def test_rows_shape_and_controls(self):
        t = visits(C.DISKS["cw"])
        B0 = np.zeros((N, N))
        B0[C.disk(CENTRE)] = 1.0
        home = visits([(0, 0)] * 5)
        home["bodies"] = [B0] * 5
        t["bodies"] = [np.roll(B0, s, (0, 1)) for s in C.DISKS["cw"]]
        rows = C.make_rows(99, {"home": home, "cw": t, "ccw": home}, B0, 1)
        self.assertEqual([r["direction"] for r in rows], ["cw", "ccw"])
        cw = rows[0]
        self.assertEqual(cw["hits"], [True] * 5)
        self.assertTrue(cw["anchor"] and cw["tour"] and cw["large"])
        self.assertEqual(cw["stationary"], [0.0] * 5)
        self.assertFalse(rows[1]["tour"] or rows[1]["large"])


class RealEngine(unittest.TestCase):
    def test_flows_rebuild_the_published_step_and_labels_close(self):
        A, G, F = synthetic_start()
        physics = C.Physics(A)
        DA, DF = C.initial_labels(A, F, C.centre_of(A))
        A1, G1, F1, DA1, DF1 = C.advance(physics, (A, G, F, DA, DF), (-1, 0))
        self.assertLess(C.peak(DA1[0] + DA1[1] - A1), 1e-12)
        self.assertLess(C.peak(DF1[0] + DF1[1] - F1), 1e-12)
        home = C.advance(physics, (A, G, F, DA, DF), (0, 0))
        self.assertGreater(C.peak(home[0] - A1), C.DISCRIMINATE)


class Archive(unittest.TestCase):
    """One synthetic practice run accepted end to end, then broken copies refused."""

    @classmethod
    def setUpClass(cls):
        cls.dir = Path(tempfile.mkdtemp(prefix="theseus-test-"))
        cls.start_dir, cls.runs = cls.dir / "start", cls.dir / "runs"
        cls.start_dir.mkdir()
        (cls.runs / "99").mkdir(parents=True)
        cls.start = synthetic_start()
        np.savez(cls.start_dir / "start.npz", A=cls.start[0], G=cls.start[1], F=cls.start[2])
        (cls.start_dir / "start.meta.json").write_text(
            json.dumps({"start_state_sha256": C.R.digest(*cls.start)}))
        cls.z = {}
        for arm in C.ARMS:
            cls.z[arm] = produce(arm, cls.start)
            write_run(cls.runs / "99", cls.start_dir, arm, cls.z[arm], cls.start)
        with contextlib.redirect_stdout(io.StringIO()):
            cls.report = C.run_check(cls.runs, cls.start_dir, 1, physics_of=Toy)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.dir)

    def broken(self, message, key, edit, arm="cw"):
        z = dict(self.z[arm])
        z[key] = z[key].copy()
        edit(z[key])
        centre = C.centre_of(self.start[0])
        with self.assertRaisesRegex(C.Invalid, message):
            C.check_states(z, self.start, centre)
            C.check_probes(Toy(), arm, z, self.start, centre, 1)

    def test_good_run_passes(self):
        r = self.report
        self.assertEqual(r["failures"], [])
        self.assertTrue(r["complete"])
        self.assertEqual([(x["seed"], x["direction"]) for x in r["rows"]], [(99, "cw"), (99, "ccw")])
        for d in r["diagnostics"]:
            self.assertEqual("missed_filter" in d["controls"], d["arm"] != "home")
        out = self.dir / "receipt.json"
        C.write_fresh(out, r)
        with self.assertRaises(FileExistsError):
            C.write_fresh(out, r)

    def test_filter_not_applied(self):
        def edit(a):
            a[1, 2:4] = a[1, 0:2]
        self.broken("previous inspection left|counter|replay", "gate_DA", edit)

    def test_counter_keeps_food(self):
        def edit(a):
            a[1, 3] += 0.5 * a[1, 1]
        self.broken("previous inspection left|counter|recorded", "gate_DF", edit)

    def test_wrong_map_in_record(self):
        centre = C.centre_of(self.start[0])
        before = (*(self.z["cw"][f"gate_{x}"][0] for x in ("A", "G", "F")),
                  *C.inspect(self.z["cw"]["gate_DA"][0], self.z["cw"]["gate_DF"][0], centre, 0))
        wrong = C.advance(Toy(), before, C.offset("cw", 32, 1))
        z = {k: v.copy() for k, v in self.z["cw"].items() if k.startswith(("probe_", "gate_"))}
        for name, value in zip(("A", "G", "F", "DA", "DF"), wrong):
            z[f"probe_{name}"][1] = value
        with self.assertRaisesRegex(C.Invalid, "replay differs"):
            C.check_probes(Toy(), "cw", z, self.start, centre, 1)

    def test_tiny_late_dye_is_judged_against_its_parent(self):
        """An absolute tolerance alone would pass a tiny counter that is entirely wrong."""
        A, G, F = self.start
        DA, DF = C.initial_labels(A, F, C.centre_of(A))
        DA[2], DF[2] = DA[2] * 1e-12, DF[2] * 1e-12
        before = (A, G, F, DA, DF)
        good = C.advance(Toy(), before, (0, 0))
        C.replay_probe(Toy(), "tiny", before, good, (0, 0))
        bad = (*good[:3], good[3].copy(), good[4])
        bad[3][2] *= 1.001
        with self.assertRaisesRegex(C.Invalid, "relative to parent"):
            C.replay_probe(Toy(), "tiny", before, bad, (0, 0))

    def test_swapped_labels(self):
        def edit(a):
            a[2, [0, 1]] = a[2, [1, 0]]
        self.broken("replay differs|recorded|counter|total drift", "probe_DA", edit)

    def test_recorded_tv_and_negative_amount(self):
        def rise(a):
            a[100] += 0.5
        self.broken("tv increases|recorded tv", "tv", rise)

        def negative(a):
            a[0, 0, 0, 0, 0] = -1e-9
        self.broken("negative", "gate_DA", negative)

    def test_missing_arm_and_extra_file(self):
        folder = self.runs / "99"
        for change, undo in ((lambda: (folder / "ccw.npz").rename(self.dir / "held"),
                              lambda: (self.dir / "held").rename(folder / "ccw.npz")),
                             (lambda: (folder / "stray").write_text("x"),
                              lambda: (folder / "stray").unlink())):
            change()
            try:
                r = C.run_check(self.runs, self.start_dir, 1, physics_of=Toy)
            finally:
                undo()
            self.assertFalse(r["complete"])
            self.assertEqual(r["rows"], [])
            self.assertIn("files:", r["failures"][0]["error"])

    def test_full_study_needs_all_worlds(self):
        r = C.run_check(self.runs)
        self.assertFalse(r["complete"])
        self.assertIn("run directory must hold", r["failures"][0]["error"])


class Manifest(unittest.TestCase):
    def test_missing_input_and_changed_bytes(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "a").write_text("x")
            path = root / "m.json"
            path.write_text(json.dumps(
                {"schema": 1, "base": "b", "files": {"a": C.file_digest(root / "a")}}))
            with self.assertRaisesRegex(C.Invalid, "required files"):
                C.check_manifest(path, root)

    def test_archived_starts_match_history(self):
        for seed in C.SEEDS:
            C.check_history(seed)


if __name__ == "__main__":
    unittest.main()
