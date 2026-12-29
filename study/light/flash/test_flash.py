"""Focused tests for the flash lane. Stdlib unittest + tiny NumPy fixtures.

Run from the archive root:  python -m unittest study.light.flash.test_flash
No JAX needed anywhere here: the runner's JAX paths are exercised on the
guest by the smoke mode; these tests pin the pure logic and the full offline
scoring pipeline.
"""

from __future__ import annotations

import json
import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

import numpy as np

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from study.light.flash import common as C  # noqa: E402


# ---------------------------------------------------------------- helpers
def blob_frame(size=48, blobs=((24, 24),)):
    """Synthetic mass frame (blue channel) with the given blob centres."""
    img = np.zeros((size, size, 3), dtype=np.uint8)
    yy, xx = np.mgrid[0:size, 0:size]
    for cy, cx in blobs:
        img[(yy - cy) ** 2 + (xx - cx) ** 2 <= 25, 2] = 200
    return img


def straight_track(heading_deg, n, speed=1.0):
    """Unwrapped track: straight line in the given heading (deg from +x)."""
    a = np.radians(heading_deg)
    d = np.stack([-np.sin(a) * speed, np.cos(a) * speed])  # (dy, dx) per sample
    t = np.arange(1, n + 1)[:, None] * d[None, :]
    return t  # positions relative to origin at sample 1


class TestSchedulesAndTable(unittest.TestCase):
    def test_amp_schedule(self):
        h = 64
        self.assertEqual(C.amp_schedule(h, "dark").sum(), 0.0)
        a = C.amp_schedule(h, "flash", onset=10, dur=8)
        self.assertTrue((a[:10] == 0).all() and (a[10:18] == C.AMP).all()
                        and (a[18:] == 0).all())
        s = C.amp_schedule(h, "sustained", onset=16)
        self.assertEqual(list(np.nonzero(s)[0]), list(range(16, h)))
        with self.assertRaises(ValueError):
            C.amp_schedule(h, "bogus", onset=1)

    def test_case_table_counts_and_ids(self):
        sm = C.case_table("smoke")
        sc = C.case_table("screen")
        self.assertEqual(len(sm), 6)          # 1 start: dark+2flash+sust + 2 pair
        self.assertEqual(len(sc), 35)         # 3 starts x 10 + 5 pair
        for c in sc:
            self.assertTrue(c.horizon % C.CHUNK == 0)
            self.assertTrue(c.horizon % C.SAMPLE_EVERY == 0)
            self.assertTrue(c.horizon % C.FRAME_EVERY == 0)
            if c.arm == "flash" or c.arm == "pair_flash":
                self.assertEqual(len(c.schedule), 2)
                self.assertGreater(c.schedule[0] + c.schedule[1], 0)
        ids = [c.case_id for c in sc]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertIn("PAIR_dark", ids)
        self.assertIn("S2_flash_t152", ids)
        # identical pulses: every flash arm uses the same duration/amplitude
        durs = {c.schedule[1] for c in sc if c.arm == "flash"}
        self.assertEqual(durs, {C.FLASH_DUR})

    def test_screen_flash_times_cover_early_and_late(self):
        onsets = sorted(c.schedule[0] for c in C.case_table("screen")
                       if c.arm == "flash" and c.start_id == "S1")
        self.assertEqual(onsets, list(C.FLASH_TIMES))
        self.assertLessEqual(onsets[0] + C.MEASURE_WINDOW, C.HORIZON)
        self.assertLessEqual(onsets[-1] + C.FLASH_DUR + C.MEASURE_WINDOW,
                             C.HORIZON)


class TestToroidalMath(unittest.TestCase):
    def test_wrap_and_sep(self):
        self.assertAlmostEqual(C.wrap_half(130.0, 128), 2.0)
        self.assertAlmostEqual(C.wrap_half(-130.0, 128), -2.0)
        a = np.array([[0.0, 0.0]])
        b = np.array([[126.0, 0.0]])
        self.assertAlmostEqual(C.toro_sep(a, b, 128)[0], 2.0)

    def test_signed_angle(self):
        # (y, x) coordinates: +90 is the rotation from +x toward +y
        self.assertAlmostEqual(C.signed_angle_deg((0, 1), (1, 0)), -90.0)
        self.assertAlmostEqual(C.signed_angle_deg((0, 1), (-1, 0)), 90.0)
        self.assertAlmostEqual(C.signed_angle_deg((0, 1), (0, 2)), 0.0)
        self.assertAlmostEqual(abs(C.signed_angle_deg((0, 1), (0, -1))), 180.0)


class TestMetrics(unittest.TestCase):
    def test_min_shift_rmsd_recovers_shift(self):
        from study.light.flash import score as S
        base = straight_track(0.0, 96)
        shifted = base + np.array([0.0, 1.0])       # same track, +1 sample off
        r, s = S.min_shift_rmsd(shifted, base, 8, 16)
        self.assertLess(r, 1.5)
        self.assertEqual(s, 1)
        other = straight_track(25.0, 96)             # genuinely different track
        r2, _ = S.min_shift_rmsd(other, base, 8, 16)
        self.assertGreater(r2, C.PHASE_SHIFT_TOL)

    def test_sig_components_and_wrap(self):
        from study.light.flash import score as S
        self.assertEqual(S.sig_components(blob_frame(), 2), 1)
        two = blob_frame(blobs=((12, 12), (36, 36)))
        self.assertEqual(S.sig_components(two, 2), 2)
        # seam-straddling blob: two edge halves are ONE torus component
        seam = np.zeros((48, 48, 3), np.uint8)
        yy, xx = np.mgrid[0:48, 0:48]
        for cx in (0, 47):
            seam[(yy - 24) ** 2 + (xx - cx) ** 2 <= 9, 2] = 200
        self.assertEqual(S.sig_components(seam, 2), 1)

    def test_final_vec(self):
        from study.light.flash import score as S
        tr = np.stack([np.arange(97) * 1.0, np.zeros(97)], axis=1)
        v = S.final_vec(tr, 64, 4)
        self.assertEqual(v[0], 16.0)


def _dye_frame(red_blobs=(), green_blobs=()):
    img = np.zeros((48, 48, 3), np.uint8)
    yy, xx = np.mgrid[0:48, 0:48]
    for cy, cx in red_blobs:
        img[(yy - cy) ** 2 + (xx - cx) ** 2 <= 25, 0] = 200
    for cy, cx in green_blobs:
        img[(yy - cy) ** 2 + (xx - cx) ** 2 <= 25, 1] = 200
    return img


class TestPairFission(unittest.TestCase):
    """Pairs: each DYE image must stay intact; two separated healthy bodies
    are NOT fission; a split dye IS; wrap-joined components are one."""

    def test_two_intact_bodies_not_fission(self):
        from study.light.flash import score as S
        img = _dye_frame([(12, 12)], [(36, 36)])
        self.assertEqual(S.sig_components(img, 0), 1)
        self.assertEqual(S.sig_components(img, 1), 1)

    def test_split_dye_is_fission(self):
        from study.light.flash import score as S
        img = _dye_frame([(12, 12)], [(12, 12), (36, 36)])
        self.assertEqual(S.sig_components(img, 1), 2)   # both >= 10% of dye

    def test_wrap_join_across_seam(self):
        from study.light.flash import score as S
        img = _dye_frame([(24, 0), (24, 47)], [(12, 12)])
        self.assertEqual(S.sig_components(img, 0), 1)


def _met(start, arm, turn=None, onset=None, disp=16.0, cls=None):
    return {"kind": "solitary", "start_id": start, "arm": arm,
            "disp0": disp, "turn_deg": turn,
            "schedule": [onset, 8] if onset is not None else [],
            "class": cls or ("persistent_turn" if turn is not None
                             else "no_dark"),
            "valid_motion": disp >= 8, "fission": False,
            "disp_vs_dark": 0.0, "onset": onset,
            "case_id": f"{start}_{arm}"}


def _dark(start, disp=16.0):
    return {"kind": "solitary", "start_id": start, "arm": "dark",
            "disp0": disp, "case_id": f"{start}_dark"}


class TestTurnAggregation(unittest.TestCase):
    def test_opposite_signs_on_disjoint_starts_flagged_not_won(self):
        from study.light.flash import score as S
        agg = S.aggregate([_dark("S1"), _dark("S2"),
                           _met("S1", "flash", turn=12.0, onset=32),
                           _met("S2", "flash", turn=-12.0, onset=32)])
        self.assertEqual(agg["solitary_verdict"], "turns_split_across_starts")
        self.assertEqual(agg["starts_with_both"], [])
        self.assertEqual(agg["right_turn_starts"], ["S1"])
        self.assertEqual(agg["left_turn_starts"], ["S2"])
        self.assertFalse(agg["timing_pair_differs"])

    def test_both_signs_same_start_repeated_and_timing_flag(self):
        from study.light.flash import score as S
        ms = [_dark("S1"), _dark("S2"),
              _met("S1", "flash", turn=12.0, onset=32),
              _met("S1", "flash", turn=-12.0, onset=72),
              _met("S2", "flash", turn=15.0, onset=32),
              _met("S2", "flash", turn=-15.0, onset=72)]
        agg = S.aggregate(ms)
        self.assertEqual(agg["solitary_verdict"],
                         "turns_both_directions_repeated")
        self.assertEqual(agg["starts_with_both"], ["S1", "S2"])
        self.assertFalse(agg["timing_pair_differs"])
        ms[-1]["schedule"] = [152, 8]
        ms[-1]["onset"] = 152
        agg = S.aggregate(ms)
        self.assertEqual(agg["solitary_verdict"],
                         "turns_both_directions_repeated")
        self.assertTrue(agg["timing_pair_differs"])
        self.assertEqual(agg["onset_pairs"], [[32, 72], [32, 152]])

    def test_sustained_never_wins_reported_separately(self):
        from study.light.flash import score as S
        agg = S.aggregate([_dark("S1"),
                           _met("S1", "flash", turn=2.0, onset=32,
                                cls="persistent_small"),
                           _met("S1", "sustained", turn=25.0, onset=32)])
        self.assertEqual(agg["solitary_verdict"], "null")
        self.assertEqual(len(agg["sustained_report"]), 1)
        self.assertEqual(agg["sustained_report"][0]["turn_deg"], 25.0)


# ---------------------------------------------------------------- synthetic run
def make_case_dir(out, case, track=None, sep_track=None, horizon=None,
                  turn_hint=None):
    """Write a plausible complete record through the SAME IO helpers the
    runner uses, so the scorer is tested against the real format."""
    horizon = horizon or case.horizon
    stride, win = C.SAMPLE_EVERY, C.MEASURE_WINDOW
    steps = np.arange(stride, horizon + 1, stride, dtype=np.float64)
    n = len(steps)
    if track is None:
        track = straight_track(0.0, n)
    acc0 = np.asarray(track)
    mass0, d0 = 3600.0, 1800.0
    if case.kind == "pair":
        acc1 = np.asarray(sep_track)
        d1 = 1800.0
    else:
        acc1 = np.zeros_like(acc0)
        d1 = 0.0
    series = np.stack([steps, np.full(n, mass0), np.full(n, d0),
                      np.full(n, d1), np.full(n, 12.0), np.full(n, 12.0),
                      acc0[:, 0], acc0[:, 1], acc1[:, 0], acc1[:, 1]], axis=1)
    A0 = np.zeros((3, 16, 16))
    A0[0, 6:10, 6:10] = mass0 / 16.0
    D0 = np.zeros((2, 16, 16))
    D0[0, 6:10, 6:10] = d0 / 16.0
    if d1:
        D0[1, 6:10, 10:14] = d1 / 16.0
    meta = {
        "case_id": case.case_id, "kind": case.kind, "start_id": case.start_id,
        "arm": case.arm, "schedule": list(case.schedule), "seeds": case.seeds,
        "horizon": horizon, "mode": "screen", "amp": C.AMP,
        "chunk": C.CHUNK, "sample_every": stride, "frame_every": C.FRAME_EVERY,
        "measure_window": win,        "frame_steps": list(range(0, horizon + 1, C.FRAME_EVERY)),
        "mass_0": mass0, "dye_mass_0": [d0, d1],
        "init_A_digest": C.digest_array(A0), "init_D_digest": C.digest_array(D0),
        "input_sha256": {"synth001": C.SYNTH001_SHA256,
                         "roster": C.ROSTER_SHA256,
                         "engine_neural_field": "x" * 64},
        "wall_s": 1.0,
    }
    if case.kind == "pair":   # two intact dye-labelled bodies + mass
        f0 = _dye_frame([(12, 12)], [(36, 36)])
        f0[(np.mgrid[0:48, 0:48][0] - 12) ** 2 +
           (np.mgrid[0:48, 0:48][1] - 12) ** 2 <= 25, 2] = 200
        f0[(np.mgrid[0:48, 0:48][0] - 36) ** 2 +
           (np.mgrid[0:48, 0:48][1] - 36) ** 2 <= 25, 2] = 200
    else:
        f0 = blob_frame(48)
    frames = [(s, f0.copy()) for s in range(0, horizon + 1, C.FRAME_EVERY)]
    C.write_case(out, case.case_id, meta, series, {"A0": A0, "D0": D0}, frames)


def bent_track(angle_deg, n, onset_i):
    """Follows the +x baseline, then a persistent turn after the flash."""
    base = straight_track(0.0, n)
    a = np.radians(angle_deg)
    new_dir = np.array([-np.sin(a), np.cos(a)])
    out = base.copy()
    for i in range(onset_i, n):
        out[i] = out[onset_i - 1] + new_dir * (i - onset_i + 1)
    return out


class TestScorePipeline(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(dir=os.environ.get("TMPDIR") or None)
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)

    def build(self, cases, tracks):
        rundir = os.path.join(self.tmp, "run")
        os.makedirs(rundir)
        C.write_manifest(rundir, "screen", cases, {})
        for c in cases:
            make_case_dir(rundir, c, tracks[c.case_id],
                          sep_track=tracks.get(c.case_id + "_sep1"))
        return rundir

    def score(self, rundir, name):
        from study.light.flash import score as S
        outdir = os.path.join(self.tmp, name)
        with mock.patch.object(sys, "argv",
                               ["score", "--input", rundir, "--out", outdir]):
            rc = S.main()
        return rc, outdir

    def test_verdict_and_outputs(self):
        cases = [c for c in C.case_table("screen")
                 if c.start_id == "S1" or c.kind == "pair"]
        # S1: dark straight, flashes bent +14/-14 deg, sustained straight;
        # pair: dark drifts apart slowly, one flash converges, one diverges.
        n = 96
        tracks = {f"S1_dark": straight_track(0.0, n)}
        for c in cases:
            if c.arm == "flash":
                ang = 30.0 if c.schedule[0] == 32 else -30.0
                tracks[c.case_id] = bent_track(ang, n,
                                               onset_i=c.schedule[0] // 4 + 2)
            elif c.arm == "sustained":
                tracks[c.case_id] = bent_track(3.0, n, onset_i=8)
        tracks["S1_sustained"] = straight_track(0.0, n)
        for c in cases:
            if c.kind == "pair":
                # separation = sqrt(2) * |30 - k * idx|: k steers it
                k = {"pair_dark": 0.01, "PAIR_flash_t032": 0.6,
                     "PAIR_flash_t096": -0.4}.get(c.case_id, 0.01)
                idx = np.arange(1, 73)
                t0 = np.stack([idx * 0.5, idx * 0.5], axis=1)
                off = 30.0 - k * idx
                t1 = t0 + np.stack([off, off], axis=1)
                tracks[c.case_id] = t0
                tracks[c.case_id + "_sep1"] = t1
        rundir = self.build(cases, tracks)
        rc, outdir = self.score(rundir, "score1")
        self.assertEqual(rc, 0)
        with open(os.path.join(outdir, "summary.json")) as f:
            summ = json.load(f)
        self.assertEqual(summ["verdict"], "TURNS_BOTH_DIRECTIONS_SINGLE_START"
                         "+PAIR_BOTH_DIRECTIONS")
        self.assertTrue(os.path.isfile(os.path.join(outdir, "RESULT.md")))
        self.assertTrue(os.path.isfile(os.path.join(outdir, "figure.png")))
        flash = next(m for m in summ["cases"] if m["case_id"] == "S1_flash_t032")
        self.assertGreaterEqual(flash["turn_deg"], C.MIN_TURN_DEG)
        self.assertEqual(flash["class"], "persistent_turn")
        pair = next(m for m in summ["cases"] if m["case_id"] == "PAIR_flash_t032")
        self.assertLessEqual(pair["dsep_final"], -C.SEP_DELTA)

    def test_valid_null_exit_zero(self):
        cases = [c for c in C.case_table("screen")
                 if c.start_id == "S1" and c.kind == "solitary"
                 or c.case_id == "PAIR_dark"]
        n = 96
        tracks = {c.case_id: straight_track(0.0, n) for c in cases
                  if c.kind == "solitary"}
        pn = 72  # pair horizon 288 / stride 4
        tracks["PAIR_dark"] = straight_track(0.0, pn)
        tracks["PAIR_dark_sep1"] = straight_track(0.0, pn) + np.array([40.0, 0.0])
        rundir = self.build(cases, tracks)
        rc, outdir = self.score(rundir, "score2")
        self.assertEqual(rc, 0)
        with open(os.path.join(outdir, "summary.json")) as f:
            summ = json.load(f)
        self.assertEqual(summ["verdict"], "VALID_NULL")

    def test_missing_case_exit_two(self):
        cases = [c for c in C.case_table("screen")
                 if c.start_id == "S1" and c.kind == "solitary"]
        rundir = self.build(cases, {c.case_id: straight_track(0.0, 96)
                                    for c in cases})
        os.remove(os.path.join(rundir, cases[0].case_id, "DONE"))
        rc, _ = self.score(rundir, "score3")
        self.assertEqual(rc, 2)

    def test_invalid_mass_exit_three(self):
        cases = [c for c in C.case_table("screen")
                 if c.start_id == "S1" and c.kind == "solitary"]
        rundir = self.build(cases, {c.case_id: straight_track(0.0, 96)
                                    for c in cases})
        # corrupt one series: mass drift
        p = os.path.join(rundir, "S1_flash_t032", "series.npz")
        s = np.load(p)["series"]
        s[10, 1] *= 1.01
        np.savez_compressed(p, series=s)
        rc, _ = self.score(rundir, "score4")
        self.assertEqual(rc, 3)

    def test_mismatched_initial_arrays_exit_three(self):
        cases = [c for c in C.case_table("screen")
                 if c.start_id == "S1" and c.kind == "solitary"]
        tracks = {c.case_id: straight_track(0.0, 96) for c in cases}
        rundir = self.build(cases, tracks)
        p = os.path.join(rundir, "S1_flash_t032", "meta.json")
        with open(p) as f:
            m = json.load(f)
        m["init_A_digest"] = "0" * 64
        with open(p, "w") as f:
            json.dump(m, f)
        rc, _ = self.score(rundir, "score5")
        self.assertEqual(rc, 3)


class TestPerChannelLabelTransport(unittest.TestCase):
    """The neutral label must ride the ACTUAL mass per-channel: exact
    conservation, per-site dye sum equal to the real mass, and swap
    invariance. Needs JAX (skipped locally, run on the guest)."""

    def test_fractions_conservative_and_swap_invariant(self):
        import importlib.util
        if importlib.util.find_spec("jax") is None:
            self.skipTest("jax not installed")
        import dataclasses

        import jax.numpy as jnp
        import numpy as np

        import engine.neural_field as nf

        n, c = 8, 3
        cfg = nf.Config(size=n, channels=c, genome_dim=8,
                        advect_genome=False, food_sense=0.0)
        cfg_pc = dataclasses.replace(cfg, advect_genome=True,
                                     genome_transport="per_channel")
        rng = np.random.default_rng(0)
        A = np.zeros((c, n, n))
        A[0, 1:3, 1:3] = 1.0
        A[1, 5:7, 5:7] = 0.8
        A[2, 1:3, 5:7] = 0.5
        D = np.zeros((2, n, n))
        frac = rng.uniform(0.0, 1.0, (n, n))   # both labels share every mass cell
        D[0] = A.sum(axis=0) * frac
        D[1] = A.sum(axis=0) - D[0]            # labels cover the mass EXACTLY
        dy = 0.3 * rng.uniform(-1, 1, (c, n, n))
        dx = 0.3 * rng.uniform(-1, 1, (c, n, n))
        Aj, Dj = jnp.asarray(A), jnp.asarray(D)
        Atot = jnp.sum(Aj, axis=0)
        has = Atot > 1e-30
        F = jnp.where(has[None], Dj / jnp.where(has, Atot, 1.0)[None], 0.0)
        A2, F2 = nf.reintegrate(Aj, F, jnp.asarray(dy), jnp.asarray(dx), cfg_pc)
        Atot2 = jnp.sum(A2, axis=0)
        has2 = Atot2 > 1e-12
        D2 = jnp.where(has2[None], F2 * Atot2[None], 0.0)

        npA2, npD2 = np.asarray(A2), np.asarray(D2)
        self.assertLess(abs(npA2.sum() - A.sum()) / A.sum(), 1e-12)
        for k in (0, 1):
            self.assertLess(abs(npD2[k].sum() - D[k].sum()) /
                            max(D[k].sum(), 1e-9), 1e-12)
        per_site = np.abs(npD2.sum(axis=0) - npA2.sum(axis=0))
        self.assertLessEqual(per_site.max(), 1e-9 * max(npA2.max(), 1.0))
        # swap invariance: identical mass, mirrored labels
        Fs = jnp.where(has[None], Dj[::-1] / jnp.where(has, Atot, 1.0)[None],
                       0.0)
        A2s, F2s = nf.reintegrate(Aj, Fs, jnp.asarray(dy), jnp.asarray(dx),
                                  cfg_pc)
        D2s = jnp.where(has2[None], F2s * Atot2[None], 0.0)
        self.assertTrue(np.array_equal(np.asarray(A2s), npA2))
        self.assertTrue(np.array_equal(np.asarray(D2s), npD2[::-1]))


class TestRunnerImportSafety(unittest.TestCase):
    def test_run_module_imports_without_jax(self):
        import importlib
        before = {k for k in sys.modules if "jax" in k}
        importlib.import_module("study.light.flash.run")
        added = {k for k in sys.modules if "jax" in k} - before
        self.assertFalse(added,
                         f"importing run pulled in jax: {sorted(added)}")

    def test_env_pinning_applied(self):
        import study.light.flash.run as R  # noqa: F401
        for v in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS",
                  "MKL_NUM_THREADS"):
            self.assertEqual(os.environ.get(v), "1")


if __name__ == "__main__":
    unittest.main()
