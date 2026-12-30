"""Small synthetic fixtures with a stand-in step. Negative cases rewrite files with fresh hashes."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import check as C  # noqa: E402


def fake_step(A, G, F, sensed):
    s = F if sensed is None else sensed
    return A * (1 - s) + G[:3] * 1e-3


def make_source():
    rng = np.random.default_rng(1)
    hosts = {}
    for name in C.HOSTS:
        A = rng.random((3, 16, 16))
        A[:, :2] = 0.0            # empty host and donor cells
        A[0, 3, 3] = 1e-20        # very small channel
        if name == "ccw":
            A[:, 4, 4] = 0.0      # empty donor on an occupied cw cell
        hosts[name] = {"A": A, "G": rng.random((9, 16, 16)), "F": rng.random((16, 16)),
                       "sha": name * 8}
    return {"seed": 101, "practice": False, "interval": 500, "M": rng.random((16, 16)) * 0.02,
            "start_sha": "s", "hosts": hosts}


def write_arm(folder, src, arm, A0=None, maps=None, meta_edit=()):
    host, mix, probe = arm
    h, o = src["hosts"][host], src["hosts"][C.other(host)]
    if A0 is None:
        A0 = C.variants(h["A"], o["A"], src["seed"], host)[mix]
    if maps is None:
        maps = C.cues(src["M"], probe, src["interval"])
    name = folder / C.arm_id(*arm)
    np.savez_compressed(f"{name}.npz", t=np.arange(25, dtype="<i8") * 500,
                        body=np.repeat(A0.sum(0)[None], 25, 0), A0=A0,
                        A1=fake_step(A0, h["G"], h["F"], maps[0]),
                        food=np.full(25, h["F"].sum()), low=np.zeros(24))
    meta = {"schema": 1, "seed": 101, "host": host, "mix": mix, "probe": probe, "practice": False,
            "interval": 500, "steps": 12000, "seconds": 1.0, "steady_seconds": 1.0, "finite": True,
            "npz_sha256": C.file_sha(f"{name}.npz"), "host_sha256": h["sha"],
            "donor_sha256": o["sha"], "start_sha256": "s", "map_sha256": C.digest(src["M"]),
            "state_sha256": C.digest(A0, h["G"], h["F"]), "cue_sha256": C.cue_digests(maps),
            "end_sha256": "0" * 64}
    meta.update(meta_edit)
    Path(f"{name}.json").write_text(json.dumps(meta))


class Captures(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.src = make_source()
        self.folder = Path(self.tmp.name) / "101"
        self.folder.mkdir()
        for arm in C.ARMS:
            write_arm(self.folder, self.src, arm)

    def tearDown(self):
        self.tmp.cleanup()

    def fails(self, text):
        r = C.check_seed(self.tmp.name, self.src, fake_step)
        self.assertFalse(r["valid"])
        self.assertTrue(any(text in f for f in r["failures"]), r["failures"])

    def test_good(self):
        r = C.check_seed(self.tmp.name, self.src, fake_step)
        self.assertEqual((r["valid"], r["arms_checked"]), (True, 32), r["failures"])

    def test_variant_properties(self):
        a = C.host_audit(self.src["hosts"]["cw"]["A"], self.src["hosts"]["ccw"]["A"], 101, "cw")
        self.assertTrue(a["passes"], a)
        self.assertEqual(a["empty_donor_on_occupied_host_cells"], 1)
        self.assertGreater(a["swap_over_tiny"], 1e6)

    def test_wrong_donor(self):
        h = self.src["hosts"]["cw"]["A"]
        wrong = C.variants(h, h[::-1], 101, "cw")["swap"]
        write_arm(self.folder, self.src, ("cw", "swap", "fork"), A0=wrong)
        self.fails("A0 differs")

    def test_tiny_missing_or_wrong_noise(self):
        h, o = self.src["hosts"]["cw"]["A"], self.src["hosts"]["ccw"]["A"]
        write_arm(self.folder, self.src, ("cw", "tiny_self", "fork"), A0=h)
        self.fails("A0 differs")
        write_arm(self.folder, self.src, ("cw", "tiny_self", "fork"),
                  A0=C.variants(h, o, 101, "ccw")["tiny_self"])
        self.fails("A0 differs")

    def test_wrong_map(self):
        M = self.src["M"]
        write_arm(self.folder, self.src, ("ccw", "self", "fork"), maps=[M] * 24)
        self.fails("sidecar cue_sha256")
        write_arm(self.folder, self.src, ("ccw", "self", "fork"), maps=[M] * 24,
                  meta_edit={"cue_sha256": C.cue_digests(C.cues(M, "fork", 500))})
        self.fails("A1 differs")

    def test_altered_G(self):
        write_arm(self.folder, self.src, ("cw", "self", "hold"),
                  meta_edit={"state_sha256": C.digest(self.src["hosts"]["cw"]["A"],
                                                     self.src["hosts"]["ccw"]["G"],
                                                     self.src["hosts"]["cw"]["F"])})
        self.fails("state_sha256")

    def test_negative_A0(self):
        h, o = self.src["hosts"]["cw"]["A"], self.src["hosts"]["ccw"]["A"]
        bad = C.variants(h, o, 101, "cw")["swap"].copy()
        self.assertEqual(bad[0, 0, 0], 0.0)
        bad[0, 0, 0] = -5e-324          # an empty cell: inside every numerical tolerance
        write_arm(self.folder, self.src, ("cw", "swap", "fork"), A0=bad)
        self.fails("negative entry")

    def test_timing_must_be_a_finite_number(self):
        for bad in (True, float("inf"), "1"):
            write_arm(self.folder, self.src, ("cw", "self", "fork"), meta_edit={"seconds": bad})
            r = C.check_seed(self.tmp.name, self.src, fake_step)
            self.assertFalse(r["valid"], bad)

    def test_missing_arm(self):
        (self.folder / "ccw_self_minus.npz").unlink()
        self.fails("ccw_self_minus: missing arm file")


class Underflow(unittest.TestCase):
    """Channel 2 of the donor holds the least float64; donor/total rounds to zero."""

    def audit(self, host_cell):
        rng = np.random.default_rng(5)
        host, donor = rng.random((3, 4, 4)), rng.random((3, 4, 4))
        host[:, 0, 0] = host_cell
        donor[:, 0, 0] = [4.0, 0.0, 5e-324]
        x = C.variants(host, donor, 101, "cw")["swap"]
        self.assertEqual(x[2, 0, 0], 0.0)
        # the old test asked for x > 0 and x == 0 at once, so it could never report this
        self.assertEqual(int(((x > 0) & (x == 0)).sum()), 0)
        return C.host_audit(host, donor, 101, "cw")

    def test_avoidable_loss_is_refused(self):     # exact value: 4 least float64s
        a = self.audit([8.0, 8.0, 0.0])
        self.assertEqual(a["mixes"]["swap"]["positive_entries_zeroed"], 1)
        self.assertEqual(a["mixes"]["tiny_swap"]["positive_entries_zeroed"], 1)
        self.assertFalse(a["passes"])

    def test_unavoidable_underflow_is_reported(self):   # exact value: a quarter of one
        a = self.audit([0.5, 0.5, 0.0])
        row = a["mixes"]["swap"]
        self.assertEqual((row["positive_entries_zeroed"], row["positive_entries_underflow_unavoidable"]), (0, 1))
        self.assertTrue(a["passes"], a)

    def test_representable_subnormal_removed_is_refused(self):
        h = np.ones((3, 4, 4))
        h[0, 0, 0] = 5e-324
        x = h.copy()
        x[0, 0, 0] = 0.0
        self.assertEqual(C.lost_support(x, h, h, 101, "cw", "self"), (1, 0))
        self.assertEqual(C.lost_support(h, h, h, 101, "cw", "self"), (0, 0))


class Pieces(unittest.TestCase):
    def test_arms_and_cues(self):
        self.assertEqual((len(C.ARMS), len(set(C.ARMS))), (32, 32))
        M = np.arange(128 * 128, dtype=float).reshape(128, 128)
        ramp = C.cues(M, "ramp", 500)
        at = lambda k: 0.5 * (np.roll(M, (k, k), (0, 1)) + np.roll(M, (-k, -k), (0, 1)))
        for block, k in ((0, 1), (1, 2), (11, 12), (23, 12)):
            np.testing.assert_array_equal(ramp[block], at(k))
        np.testing.assert_array_equal(C.cues(M, "fork", 500)[0], at(12))

    def test_published_step_loads_and_runs(self):
        rng = np.random.default_rng(3)
        A, G, F = rng.random((3, 128, 128)) * 0.1, rng.random((9, 128, 128)), rng.random((128, 128))
        step = C.replay_step()
        out = step(A, G, F, None)
        self.assertEqual(out.shape, A.shape)
        self.assertTrue(np.isfinite(out).all())


if __name__ == "__main__":
    unittest.main()
