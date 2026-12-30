"""Graft lane focused tests: pure NumPy/stdlib, no JAX, no SciPy, no network.

Run locally:   python -m unittest study.light.graft.test_graft -v
Run with pytest (guest):  pytest study/light/graft/test_graft.py

The JAX runner itself (run.py) executes only on the guest; these tests pin
everything that is not JAX: the frozen case list, gate selection, toroidal
metrics, the 0%/100% control-identity logic, the verdict rules, and the full
offline scorer end-to-end on a synthetic (fabricated, clearly non-result)
smoke run.
"""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

from study.light.graft import helpers as H


def blob(size, cy, cx, total=50.0, sigma=4.0):
    yy, xx = np.meshgrid(np.arange(size), np.arange(size), indexing="ij")
    dy = ((yy - cy + size / 2) % size) - size / 2
    dx = ((xx - cx + size / 2) % size) - size / 2
    g = np.exp(-(dy ** 2 + dx ** 2) / (2 * sigma ** 2))
    return g / g.sum() * total


class TestLampField(unittest.TestCase):
    def test_matches_engine_set_light_formula(self):
        # Independent reimplementation of engine.World.set_light.
        n, cy, cx, sigma, amp = 128, 25.6, 64.0, 26.0, 1.0
        yy, xx = np.meshgrid(np.arange(n), np.arange(n), indexing="ij")
        dy = ((yy - cy + n / 2) % n) - n / 2
        dx = ((xx - cx + n / 2) % n) - n / 2
        expect = amp * np.exp(-(dy ** 2 + dx ** 2) / (2 * sigma ** 2))
        got = H.lamp_field(n, cy, cx)
        self.assertTrue(np.allclose(got, expect))
        self.assertEqual(H.array_digest(got), H.array_digest(H.lamp_field(n, cy, cx)))

    def test_uniform_level_is_lamp_mean(self):
        self.assertAlmostEqual(H.uniform_level(128),
                               float(H.lamp_field(128, 25.6, 64).mean()),
                               places=12)


class TestSelectRegion(unittest.TestCase):
    def setUp(self):
        self.tot = blob(64, 32, 32, total=100.0)
        self.M = float(self.tot.sum())

    def test_zero_and_full(self):
        g, info = H.select_region(self.tot, 0.0, "core")
        self.assertEqual(g.sum(), 0.0)
        g, info = H.select_region(self.tot, 1.0, "core")
        # 100% gates every cell (vacuum included) so the light input equals
        # the native lamp field exactly -> bit-identity with the native run.
        self.assertTrue(np.all(g == 1.0))
        self.assertAlmostEqual(info["achieved_frac"], 1.0)
        self.assertAlmostEqual(info["gated_mass"], self.M, delta=1e-9)

    def test_fraction_bounds_and_layouts(self):
        for dose in (0.01, 0.05, 0.20, 0.40):
            for layout in H.LAYOUTS:
                g, info = H.select_region(self.tot, dose, layout)
                # exact fraction of TOTAL mass via the partial last cell
                self.assertAlmostEqual(info["achieved_frac"], dose,
                                       delta=1e-12)
                self.assertAlmostEqual(
                    info["gated_mass"], dose * self.M, delta=1e-9)
                vals = g[(g > 0) & (g < 1)]
                self.assertLessEqual(len(vals), 1)  # at most one partial cell
                if len(vals):
                    self.assertGreater(info["partial_weight"], 0.0)
                    self.assertLessEqual(info["partial_weight"], 1.0)
                # truthful reporting
                self.assertAlmostEqual(
                    info["achieved_frac"],
                    info["gated_mass"] / info["total_mass"], delta=1e-12)

    def test_core_is_inner_edge_is_outer(self):
        gc, ic = H.select_region(self.tot, 0.2, "core")
        ge, _ = H.select_region(self.tot, 0.2, "edge")
        c0, c1 = H.circular_centroid(self.tot)
        ys_c, xs_c = np.nonzero(gc > 0)
        ys_e, xs_e = np.nonzero(ge > 0)
        self.assertLessEqual(
            H.torus_dist_vec(ys_c, xs_c, c0, c1, 64).mean(),
            H.torus_dist_vec(ys_e, xs_e, c0, c1, 64).mean())

    def test_partial_cell_is_last_in_order(self):
        g, info = H.select_region(self.tot, 0.05, "core")
        c0, c1 = H.circular_centroid(self.tot)
        full = np.nonzero(g == 1.0)
        part = np.nonzero((g > 0) & (g < 1))
        self.assertEqual(len(part[0]), 1)
        d_full = H.torus_dist_vec(full[0], full[1], c0, c1, 64).max()
        d_part = H.torus_dist_vec(part[0], part[1], c0, c1, 64)[0]
        self.assertGreaterEqual(d_part, d_full)  # partial is the farthest

    def test_dispersed_deterministic_and_different(self):
        g1, i1 = H.select_region(self.tot, 0.2, "dispersed", seed=7)
        g2, i2 = H.select_region(self.tot, 0.2, "dispersed", seed=7)
        g3, _ = H.select_region(self.tot, 0.2, "dispersed", seed=8)
        self.assertTrue(np.array_equal(g1, g2))
        self.assertFalse(np.array_equal(g1, g3))
        self.assertAlmostEqual(i1["achieved_frac"], i2["achieved_frac"])

    def test_empty_field_no_nan(self):
        g, info = H.select_region(np.zeros((16, 16)), 0.5, "core")
        self.assertTrue(np.all(g == 0))
        self.assertTrue(np.all(np.isfinite(g)))


class TestToroid(unittest.TestCase):
    def test_wrap(self):
        self.assertAlmostEqual(H.torus_dist(126, 5, 2, 5, 128), 4.0)
        self.assertAlmostEqual(H.wrap_delta(2, 126, 128), 4.0)

    def test_centroid_across_seam(self):
        w = blob(64, 1.0, 32, total=10.0, sigma=1.5)
        cy, cx = H.circular_centroid(w)
        self.assertAlmostEqual(cy, 1.0, delta=0.5)
        self.assertAlmostEqual(cx, 32.0, delta=0.5)

    def test_approach_sign(self):
        self.assertGreater(H.approach(30.0, 20.0), 0.05)
        self.assertLess(H.approach(30.0, 35.0), 0.0)


class TestSampleMetrics(unittest.TestCase):
    def test_single_blob_and_gate(self):
        A = np.stack([blob(64, 32, 32)] * 3)
        gate = 0.2 * np.ones((64, 64))
        s = H.sample_metrics(A, gate, [12.8, 32.0])
        self.assertAlmostEqual(s["mass"], A.sum(), places=5)
        self.assertAlmostEqual(s["gated_mass"], 0.2 * s["mass"], places=5)
        self.assertAlmostEqual(s["blind_mass"], 0.8 * s["mass"], places=5)
        self.assertEqual(s["n_blobs"], 1)
        self.assertGreater(s["mixed_cells"], 0)
        self.assertTrue(s["contact"])
        self.assertIsNotNone(s["d_lamp_blind"])
        self.assertGreater(s["rms_total"], 0)

    def test_full_dose_missing_host(self):
        A = np.stack([blob(64, 30, 32)] * 3)
        gate = H.select_region(A.sum(0), 1.0, "core")[0]
        s = H.sample_metrics(A, gate, [12.8, 32.0])
        self.assertAlmostEqual(s["blind_mass"], 0.0)
        self.assertIsNone(s["cent_blind"])
        self.assertIsNone(s["rms_blind"])
        d = H.case_derived(dict(size=64, assay_steps=200, lamp_pos=[12.8, 32.0],
                                timeseries=[s, s]))
        self.assertEqual(d["steer_key"], "dense")
        self.assertIsNone(d["approach_blind"])
        self.assertIsNotNone(d["approach_dense"])

    def test_gate_none_native(self):
        A = np.stack([blob(64, 32, 32)] * 3)
        s = H.sample_metrics(A, None, None)
        self.assertEqual(s["gated_mass"], 0.0)
        self.assertAlmostEqual(s["blind_mass"], s["mass"])
        self.assertIsNone(s["d_lamp_total"])

    def test_two_blobs_periodic_label(self):
        t = blob(64, 2, 32, total=20.0, sigma=2.0) + \
            blob(64, 62, 32, total=20.0, sigma=2.0)  # joined across the seam
        A = t[None]
        s = H.sample_metrics(A, None, None)
        self.assertEqual(s["n_blobs"], 1)  # torus: one body

    def test_empty_world(self):
        s = H.sample_metrics(np.zeros((3, 16, 16)), None, None)
        self.assertEqual(s["mass"], 0.0)
        self.assertEqual(s["n_blobs"], 0)
        self.assertIsNone(s["cent_total"])


class TestCaseList(unittest.TestCase):
    def test_counts_and_uniqueness(self):
        for mode, count in (("smoke", 12), ("screen", 69)):
            cases = H.build_cases(mode)
            ids = [c.case_id for c in cases]
            self.assertEqual(len(ids), len(set(ids)))
            self.assertEqual(len(ids), count)
            self.assertEqual(sorted(ids), H.expected_ids(mode))

    def test_arm_routing(self):
        cases = {c.case_id: c for c in H.build_cases("screen")}
        # 0% and 100% run through the engine's own step: identities by
        # construction; every partial-dose arm uses the gate pipeline.
        for rid in ("dark", "native_pN", "d000_pN", "d100_pN"):
            self.assertEqual(cases[rid].arm_path(), "native", rid)
        for rid in ("d020_core_pN", "sham_d020_core_pN",
                    "frozen_d020_core_pN", "nodir_d020_core", "paireddark"):
            self.assertEqual(cases[rid].arm_path(), "gate", rid)

    def test_screen_covers_design(self):
        cases = {c.case_id: c for c in H.build_cases("screen")}
        for p in H.PLACEMENTS:
            for dose in H.DOSES:
                for lay in H.LAYOUTS:
                    self.assertIn(f"{H.DOSE_TAG[dose]}_{lay}_{p}", cases)
            self.assertIn(f"d000_{p}", cases)
            self.assertIn(f"d100_{p}", cases)
            self.assertIn(f"native_{p}", cases)
        for extra in ("dark", "sham_d020_core_pN", "frozen_d020_core_pN",
                      "nodir_d020_core", "nodir_d100"):
            self.assertIn(extra, cases)

    def test_smoke_covers_every_mechanism(self):
        kinds = {c.kind for c in H.build_cases("smoke")}
        self.assertEqual(kinds, {"dose", "zero", "full", "dark", "native",
                                "sham", "frozen", "nodir", "paireddark"})
        lays = {c.layout for c in H.build_cases("smoke") if c.kind == "dose"}
        self.assertEqual(lays, set(H.LAYOUTS))


class TestVerdicts(unittest.TestCase):
    def _rec(self, steer, detached=False, spread=False, speed=0.1,
             blind_disp=(0.0, 0.0)):
        return {"size": 128,
                "derived": dict(steer=steer, detached=detached,
                                spread=spread, speed=speed,
                                blind_disp=list(blind_disp)),
                "timeseries": [{"cent_blind": [64.0, 64.0]}]}

    def _paired_dark(self, disp=(0.0, 0.0)):
        def row(d, lay, y, x):
            return dict(dose=d, layout=lay, host_cent=[y, x])
        y2, x2 = 32.0 + disp[0], 32.0 + disp[1]
        return {"size": 128, "timeseries": [
            {"dye_tracks": [row(d, lay, 32.0, 32.0)
                            for d, lay in H.DOSE_LAYOUT_ROWS]},
            {"dye_tracks": [row(d, lay, y2, x2)
                            for d, lay in H.DOSE_LAYOUT_ROWS]}]}

    def _base(self, dose_steer, dark_disp=(0.0, 0.0)):
        recs = {}
        for p, (fy, fx) in H.PLACEMENTS.items():
            uy, ux = fy * 128 - 64.0, fx * 128 - 64.0
            norm = (uy ** 2 + ux ** 2) ** 0.5
            u = (uy / norm, ux / norm)
            recs[f"d000_{p}"] = self._rec(0.0)
            for d in H.DOSES:
                for lay in H.LAYOUTS:
                    s = dose_steer.get((d, lay), 0.0)
                    recs[f"{H.DOSE_TAG[d]}_{lay}_{p}"] = self._rec(
                        s, blind_disp=(5.0 * s * u[0], 5.0 * s * u[1]))
            recs[f"d100_{p}"] = self._rec(0.12)
            recs[f"native_{p}"] = self._rec(0.12)
        recs["paireddark"] = self._paired_dark(dark_disp)
        return recs

    def test_established(self):
        recs = self._base({(0.20, "core"): 0.07, (0.10, "core"): 0.07})
        v = H.dose_verdict(recs, 0.20, "core",
                           H.paired_dark_host_displacements(recs["paireddark"]))
        self.assertTrue(v["established"])
        self.assertTrue(all(x["status"] == "pass" for x in v["per"].values()))
        v = H.dose_verdict(recs, 0.10, "core",
                           H.paired_dark_host_displacements(recs["paireddark"]))
        self.assertTrue(v["established"])
        v = H.dose_verdict(recs, 0.05, "core",
                           H.paired_dark_host_displacements(recs["paireddark"]))
        self.assertFalse(v["established"])

    def test_selective_contrast_blocks(self):
        # strong blind-control host drift (+y): beats the dose arm's host
        # displacement toward pS, so no establishment even at steer 0.07.
        recs = self._base({(0.20, "core"): 0.07}, dark_disp=(5.0, 0.0))
        v = H.dose_verdict(recs, 0.20, "core",
                           H.paired_dark_host_displacements(recs["paireddark"]))
        self.assertFalse(v["established"])
        self.assertFalse(all(x["selective_host_contrast"]
                             for x in v["per"].values()))

    def test_no_paired_dark_blocks(self):
        recs = self._base({(0.20, "core"): 0.07})
        v = H.dose_verdict(recs, 0.20, "core", None)
        self.assertFalse(v["established"])

    def test_paired_dark_displacements(self):
        recs = self._paired_dark((3.0, -1.0))
        disp = H.paired_dark_host_displacements(recs)
        self.assertEqual(len(disp), len(H.DOSE_LAYOUT_ROWS))
        for v in disp.values():
            self.assertAlmostEqual(v[0], 3.0)
            self.assertAlmostEqual(v[1], -1.0)

    def test_reversal_blocks(self):
        recs = self._base({(0.20, "core"): 0.07})
        rid = "d020_core_pW"
        recs[rid] = self._rec(-0.10)
        v = H.dose_verdict(recs, 0.20, "core")
        self.assertFalse(v["established"])

    def test_detached_and_spread_rejected(self):
        recs = self._base({(0.20, "core"): 0.07})
        recs["d020_core_pN"]["derived"]["detached"] = True
        self.assertFalse(H.dose_verdict(recs, 0.20, "core")["established"])
        recs = self._base({(0.20, "core"): 0.07})
        recs["d020_core_pN"]["derived"]["spread"] = True
        self.assertFalse(H.dose_verdict(recs, 0.20, "core")["established"])

    def test_control_beating_required(self):
        recs = self._base({})
        for p in H.PLACEMENTS:
            recs[f"d000_{p}"] = self._rec(0.3)  # strong blind drift
        for p in H.PLACEMENTS:
            recs[f"d020_core_{p}"] = self._rec(0.1)
        self.assertFalse(H.dose_verdict(recs, 0.20, "core")["established"])

    def test_lane_smallest_dose(self):
        recs = self._base({(0.05, "core"): 0.07, (0.20, "core"): 0.07,
                           (0.40, "edge"): 0.07})
        out = H.lane_verdicts(recs)
        self.assertEqual(out["smallest_steering_dose"], 0.05)


# ---------------------------------------------------------------------------
# Scorer end-to-end on a fabricated smoke run (never a result: synthetic
# kinematics, no engine, no JAX)
# ---------------------------------------------------------------------------

APPROACH_BY_DOSE = {0.0: 0.0, 0.01: 0.0, 0.02: 0.0, 0.05: 0.0,
                    0.10: 0.07, 0.20: 0.07, 0.40: 0.07, 1.0: 0.12}


def _synth_run(out: Path, mode="smoke", size=64):
    out.mkdir(parents=True)
    (out / "records").mkdir()
    (out / "frames").mkdir()
    digests = H.input_digests()
    manifest = H.build_manifest(mode, digests)
    H.dump_json(out / "manifest.json", manifest)
    mp = H.MODES[mode]
    n = size
    start = (n / 2, n / 2)

    for c in H.build_cases(mode):
        dose = c.dose if c.kind in ("dose", "full", "frozen", "sham",
                                    "nodir") else 0.0
        eff = dose if c.kind != "sham" else 0.0
        if c.kind in ("native",):
            eff_dose = 1.0
        elif c.kind == "dark":
            eff_dose = None
        else:
            eff_dose = eff
        lamp_pos = None
        if c.light == "lamp":
            fy, fx = H.PLACEMENTS[c.placement]
            lamp_np = H.lamp_field(n, fy * n, fx * n)
            lamp_pos = [fy * n, fx * n]
        elif c.light == "uniform":
            lamp_np = np.full((n, n), H.uniform_level(n))
        else:
            lamp_np = np.zeros((n, n))

        ts, frames_a, frames_g, ftimes = [], [], [], []
        T = mp["assay"]
        a = APPROACH_BY_DOSE.get(eff_dose if eff_dose is not None else 0.0, 0.0)
        if c.kind == "frozen":
            a = 0.07
        gate_field = np.full((n, n), (dose if c.kind not in
                                      ("zero", "dark", "native") else 0.0))
        if c.kind == "sham":
            gate_field = np.zeros((n, n))
        if c.kind == "full":
            gate_field = np.ones((n, n))
        tot0 = blob(n, *start)
        samples_t = list(range(0, T + 1, mp["sample_every"]))
        for t in samples_t:
            pos = list(start)
            if lamp_pos is not None and a != 0.0:
                d0 = H.torus_dist(start[0], start[1], lamp_pos[0],
                                  lamp_pos[1], n)
                u = np.array([start[0] - lamp_pos[0], start[1] - lamp_pos[1]])
                u = u / (np.linalg.norm(u) + 1e-9)
                shift = a * d0 * t / T
                pos[0] = start[0] - u[0] * shift
                pos[1] = start[1] - u[1] * shift
            perp = np.array([-(lamp_pos[1] - start[1]),
                             lamp_pos[0] - start[0]]) if lamp_pos else \
                np.array([0.0, 1.0])
            perp = perp / (np.linalg.norm(perp) + 1e-9)
            w = 0.8 * np.sin(2 * np.pi * t / T * 3)
            pos[0] += perp[0] * w
            pos[1] += perp[1] * w
            tot = blob(n, pos[0], pos[1])
            ts.append(dict(H.sample_metrics(tot[None], gate_field, lamp_pos),
                           t=t))
            if t % mp["frame_every"] == 0 or t == T:
                frames_a.append(tot.astype(np.float16))
                frames_g.append(gate_field.astype(np.float16))
                ftimes.append(t)
        mass = ts[0]["mass"]
        g0 = ts[0]["gated_mass"]
        dye_rows = None
        if c.kind == "paireddark":
            for s in ts:
                s["dye_tracks"] = [
                    dict(dose=d, layout=lay, gated_mass=d * mass,
                         cent=[32.0, 32.0], host_cent=[32.0, 32.0],
                         host_mass=(1.0 - d) * mass)
                    for d, lay in H.DOSE_LAYOUT_ROWS]
            dye_rows = [dict(dose=d, layout=lay, target_mass=d * mass,
                             gated_mass=d * mass)
                        for d, lay in H.DOSE_LAYOUT_ROWS]
        # pos after the loop is the position at t=T; arms with the same
        # identity class (a=0, same lamp) end on identical final arrays.
        final_a = blob(n, pos[0], pos[1])
        rec = dict(
            case_id=c.case_id,
            kind=c.kind, dose=c.dose, layout=c.layout,
            placement=c.placement, light=c.light, gate_mode=c.gate_mode,
            transport_gate=c.transport_gate,
            size=n, mode=mode, settle_steps=mp["settle"],
            assay_steps=mp["assay"], sample_every=mp["sample_every"],
            frame_every=mp["frame_every"],
            lamp_pos=lamp_pos, lamp_digest=H.array_digest(lamp_np),
            light_sigma=H.LIGHT_SIGMA, light_amp=H.LIGHT_AMP,
            spawn=dict(seed=H.SPAWN_SEED, radius=H.SPAWN_RADIUS,
                       peak=H.SPAWN_PEAK, genome="zeros", cy=n / 2, cx=n / 2),
            selection=dict(n_cells=0, gated_mass=g0, live_mass=mass,
                           achieved_frac=(g0 / mass if mass else 0.0),
                           total_mass=mass, target_mass=g0,
                           partial_weight=0.0),
            dye_rows=dye_rows,
            a0_digest=H.array_digest(tot0),
            final_a_digest=H.array_digest(frames_a[-1].astype(np.float64)),
            mass0=mass,
            versions=dict(jax="synthetic", numpy=np.__version__),
            input_digests=digests,
            timeseries=ts, duration_s=0.0,
        )
        H.dump_json(out / "records" / f"{c.case_id}.json", rec)
        np.savez_compressed(out / "frames" / f"{c.case_id}.npz",
                            a_tot=np.stack(frames_a),
                            gate=np.stack(frames_g),
                            times=np.asarray(ftimes),
                            final_a_tot=np.asarray(final_a, np.float64),
                            final_gate=gate_field.astype(np.float64))


class TestScorerEndToEnd(unittest.TestCase):
    def _score(self, run_dir, parent):
        from study.light.graft import score
        out = Path(parent) / "scored"
        rc = score.main(["--input", str(run_dir), "--out", str(out)])
        summary = json.loads((out / "summary.json").read_text())
        return rc, summary, out

    def test_valid_synthetic_smoke(self):
        with tempfile.TemporaryDirectory() as td:
            run_dir = Path(td) / "run"
            _synth_run(run_dir)
            rc, summary, out = self._score(run_dir, td)
            self.assertEqual(rc, 0)
            self.assertTrue(summary["valid"])
            self.assertTrue(summary["smoke_excluded_from_results"])
            self.assertEqual(summary["n_records"], 12)
            self.assertTrue((out / "RESULT.md").exists())
            self.assertTrue((out / "figure.png").exists())
            bad = [c for c in summary["checks"] if not c["ok"]]
            self.assertEqual(bad, [])

    def test_missing_record_invalidates(self):
        from study.light.graft import score
        with tempfile.TemporaryDirectory() as td:
            run_dir = Path(td) / "run"
            _synth_run(run_dir)
            (run_dir / "records" / "dark.json").unlink()
            rc, summary, _ = self._score(run_dir, td)
            self.assertNotEqual(rc, 0)
            self.assertFalse(summary["valid"])

    def test_broken_identity_invalidates(self):
        from study.light.graft import score
        with tempfile.TemporaryDirectory() as td:
            run_dir = Path(td) / "run"
            _synth_run(run_dir)
            fz = dict(np.load(run_dir / "frames" / "d100_pN.npz"))
            fz["final_a_tot"] = fz["final_a_tot"] + 1e-6
            np.savez_compressed(run_dir / "frames" / "d100_pN.npz", **fz)
            rc, summary, _ = self._score(run_dir, td)
            self.assertNotEqual(rc, 0)
            self.assertFalse(summary["valid"])


if __name__ == "__main__":
    unittest.main()
