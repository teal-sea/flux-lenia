"""Offline tests for the fusion lane (stdlib unittest + NumPy; no JAX, no
SciPy, no engine import — the engine modules need JAX, which the guest
provides and this host does not).

Physics is NOT tested here (no local simulation sweeps, per the SPEC). What
is tested:

  * frozen protocol: case lists, ids, parent ordering, roster round-trip;
  * metrics math on tiny hand-computable NumPy fixtures;
  * dye/dye-conservation identities and the uniform-replacement control;
  * the full run -> score plumbing end to end with a deterministic NumPy
    fake world swapped in for the engine (verifies phase ordering, fork
    state matching, records, frames, figure and exit codes — never physics);
  * the frozen verdict rules on fabricated in-memory records.

Run:  python -m unittest study.light.fusion.test_fusion  -or-
      pytest study/light/fusion/test_fusion.py
"""
from __future__ import annotations

import json
import os
import shutil
import sys
import tempfile
import types
import unittest
from unittest import mock

import numpy as np

from study.light.fusion import metrics as M
from study.light.fusion import protocol as P
from study.light.fusion import records as R


# ==========================================================================
# Protocol
# ==========================================================================
class TestProtocol(unittest.TestCase):
    def test_case_lists(self):
        smoke = P.build_cases("smoke")
        screen = P.build_cases("screen")
        self.assertEqual(len(smoke), 40)
        self.assertEqual(len(screen), 192)
        ids = [c["id"] for c in screen]
        self.assertEqual(len(ids), len(set(ids)))
        by_id = {c["id"]: c for c in screen}
        for c in screen:
            if c["parent"] is not None:
                self.assertEqual(by_id[c["parent"]]["kind"], "base")
        # every arm type appears in the smoke list too
        arms = {c["arm"] for c in smoke}
        for needed in ("pA.base", "pB.base", "mix.base", "mix.dark",
                       "mix.lamp0", "mix.unif.lamp0", "mix.unif.dark",
                       "mix.lin.lamp0", "mix.lin.dark",
                       "pureA.base", "pureB.base", "far.base", "labelswap",
                       "determinism"):
            self.assertIn(needed, arms)
        # pureB exists for every pair, not just the primary
        for pair_id, *_ in P.PAIRS:
            self.assertIn(f"{pair_id}.pureB.base", by_id)
        # lamp labels are N, S, W
        self.assertEqual(P.LAMP_NAMES, ("N", "S", "W"))

    def test_roster_vectors_round_trip(self):
        P.verify_vectors_against_roster(os.path.join(P.ROOT, P.ROSTER_RELPATH))

    def test_constants_digest_stable(self):
        self.assertEqual(P.constants_digest(), P.constants_digest())
        self.assertEqual(len(P.constants_digest()), 64)

    def test_horizons_frozen(self):
        self.assertEqual(P.HORIZONS["screen"], {"dark": 600, "test": 400,
                                                "stride": 100})


# ==========================================================================
# Metrics
# ==========================================================================
class TestMetrics(unittest.TestCase):
    def test_wrap_delta(self):
        self.assertAlmostEqual(M.wrap_delta(3, 125, 128), 6.0)
        self.assertAlmostEqual(M.wrap_delta(125, 3, 128), -6.0)
        self.assertAlmostEqual(M.wrap_delta(5, 5, 128), 0.0)

    def test_circular_centroid(self):
        w = np.zeros((128, 128))
        w[10:14, 60:64] = 1.0            # mass centred on (11.5, 61.5)
        cy, cx = M.circular_centroid(w)
        self.assertAlmostEqual(cy, 11.5, places=6)
        self.assertAlmostEqual(cx, 61.5, places=6)
        w2 = np.zeros((128, 128))
        w2[[126, 127, 0, 1], 60:64] = 1.0   # blob straddling the y seam
        cy, cx = M.circular_centroid(w2)
        self.assertLess(abs(M.wrap_delta(cy, 127.5, 128)), 0.1)
        self.assertAlmostEqual(cx, 61.5, places=6)

    def test_fractions_and_mixing(self):
        tag = np.full((8, 8), 1.0)
        fA, fB = M.fractions(tag)
        self.assertTrue(np.allclose(fA, 1.0) and np.allclose(fB, 0.0))
        Atot = np.ones((8, 8))
        self.assertAlmostEqual(M.mixed_frac(Atot, tag), 0.0)
        tag_blend = np.full((8, 8), 0.0)   # 50/50 everywhere
        self.assertAlmostEqual(M.mixed_frac(Atot, tag_blend), 0.25)

    def test_inter_frac(self):
        vA = np.array([1.0, 0.0, 0.0])
        vB = np.array([-1.0, 0.0, 0.0])
        Atot = np.ones((4, 4))
        G = np.zeros((3, 4, 4))
        G[0, :2] = 1.0                    # half the mass pure A ...
        G[0, 2:] = -1.0                   # ... half pure B (s=1 on the axis)
        self.assertIsNone(M.inter_frac(Atot, G, vA, vA))  # pure arm: None
        self.assertAlmostEqual(M.inter_frac(Atot, G, vA, vB), 0.0)
        G[0, 1, :] = 0.0                  # one row exactly intermediate (s=.5)
        self.assertAlmostEqual(M.inter_frac(Atot, G, vA, vB), 0.25)

    def test_dye_conservation_under_transport(self):
        rng = np.random.default_rng(7)
        A = rng.uniform(0, 1, size=(3, 32, 32))
        tag = np.where(rng.uniform(size=(32, 32)) < 0.5, 1.0, -1.0)
        d0 = M.dye_sums(A, tag)
        dt0 = M.dye_total(A, tag)
        for _ in range(5):                 # rigid translation carries the dye
            A = np.roll(A, (1, 2), axis=(1, 2))
            tag = np.roll(tag, (1, 2), axis=(0, 1))
        d1 = M.dye_sums(A, tag)
        for a, b in zip(d0, d1):
            self.assertAlmostEqual(a, b, places=12)
        self.assertAlmostEqual(dt0, M.dye_total(A, tag), places=12)

    def test_uniform_replace(self):
        rng = np.random.default_rng(3)
        Gf = rng.normal(size=(9, 16, 16))
        Atot = rng.uniform(0, 1, size=(16, 16))
        out = M.uniform_replace(Gf, Atot, n_func=8)
        m = Atot.sum()
        gbar = np.tensordot(Atot, Gf[:8], axes=([0, 1], [1, 2])) / m
        self.assertTrue(np.allclose(out[:8], gbar[:, None, None]))
        self.assertTrue(np.allclose(out[8], Gf[8]))      # tag untouched
        self.assertFalse(np.shares_memory(out, Gf))       # copy, not in place

    def test_approach_and_path(self):
        path = [(64.0, 64.0), (60.0, 60.0)]
        a = M.approach(path, (32.0, 64.0), 128)
        d0, d1 = 32.0, np.hypot(28, 4)
        self.assertAlmostEqual(a, (d0 - d1) / d0)
        self.assertIsNone(M.approach(path, (64.0, 64.0), 128))
        net, length, _ = M.path_stats(path, 128)
        self.assertAlmostEqual(net, np.hypot(4, 4))
        self.assertAlmostEqual(length, np.hypot(4, 4))

    def test_two_body_dye_identity(self):
        """Two separated tagged blobs hand-blended the way per-channel genome
        transport blends (by TOTAL arriving mass): the total dye
        sum_x A_tot*tag is exactly conserved; per-channel dye is not, which
        is why the lane enforces the total."""
        A = np.zeros((2, 32, 32))
        tag = np.zeros((32, 32))
        A[0, 5, 5] = 4.0
        A[1, 5, 25] = 4.0
        tag[5, 5] = 1.0
        tag[5, 25] = -1.0
        d0 = M.dye_sums(A, tag)
        t0 = M.dye_total(A, tag)
        # half of each origin's mass moves into one shared cell; the tag
        # there is the total-mass-weighted blend (+1 and -1 arriving equally)
        A[0, 5, 5] = 2.0
        A[1, 5, 25] = 2.0
        A[0, 5, 15] = 2.0
        A[1, 5, 15] = 2.0
        tag[5, 15] = 0.0
        self.assertAlmostEqual(M.dye_total(A, tag), t0, places=12)
        self.assertFalse(np.allclose(M.dye_sums(A, tag), d0))  # by design
        Atot = A.sum(axis=0)
        # shared cell: 4 units at fA=fB=0.5 -> 4*0.25 = 1 of 8 total mass
        self.assertAlmostEqual(M.mixed_frac(Atot, tag), 1.0 / 8.0)


# ==========================================================================
# Records I/O
# ==========================================================================
class TestRecords(unittest.TestCase):
    def test_roundtrip(self):
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp)
        payload = {"case_id": "x", "ts": {"mass": [1.5]}, "checks": {}}
        R.write_record(tmp, "x", payload)
        self.assertEqual(R.read_record(tmp, "x")["ts"]["mass"], [1.5])
        A = np.arange(12, dtype=float).reshape(1, 3, 4)
        Gf = np.arange(36, dtype=float).reshape(3, 3, 4)
        R.write_state(tmp, "x", A, Gf)
        A2, Gf2 = R.read_state(tmp, "x")
        self.assertTrue(np.array_equal(A, A2) and np.array_equal(Gf, Gf2))
        R.write_frames(tmp, "x", [0, 4], np.zeros((2, 3, 4)), np.ones((2, 3, 4)))
        t, Atot, tag = R.read_frames(tmp, "x")
        self.assertEqual(list(t), [0, 4])
        self.assertEqual(tag.shape, (2, 3, 4))


# ==========================================================================
# Fake world: deterministic NumPy stand-in for the JAX engine
# ==========================================================================
class FakeWorld:
    size = 128
    channels = 3
    genome_dim = 9

    def __init__(self, case):
        self.case = case
        self.cfg = types.SimpleNamespace(genome_dim=9)
        self.A = np.zeros((self.channels, self.size, self.size))
        self.Gf = np.zeros((self.genome_dim, self.size, self.size))
        self.t = 0
        self.lamp = None
        self.w = self

    def spawn(self, cy, cx, genome, radius=14.0, peak=1.0,
              channel_mix=None, noise=0.25, seed=None):
        rng = np.random.default_rng(seed if seed is not None else 0)
        n = self.size
        yy, xx = np.mgrid[0:n, 0:n]
        dy = np.abs(((yy - cy + n / 2) % n) - n / 2)
        dx = np.abs(((xx - cx + n / 2) % n) - n / 2)
        r = np.sqrt(dy ** 2 + dx ** 2)
        body = np.clip(1.0 - (r / radius) ** 2, 0.0, 1.0) ** 0.75
        body = body * (1.0 + noise * rng.normal(size=body.shape))
        body = np.clip(body, 0.0, None)
        add = peak * np.asarray(channel_mix)[:, None, None] * body[None]
        self.A = self.A + add
        old_tot = self.A.sum(axis=0) - add.sum(axis=0)
        new_tot = add.sum(axis=0)
        g_new = np.asarray(genome)[:, None, None] * np.ones_like(new_tot)[None]
        denom = old_tot + new_tot + 1e-9
        self.Gf = (self.Gf * old_tot[None] + g_new * new_tot[None]) / denom
        self.Gf = np.where((old_tot + new_tot)[None] > 1e-6, self.Gf, self.Gf)

    def step(self, lin=None):
        # deliberately stationary: the fake tests plumbing, never physics
        self.t += 1

    def set_lamp(self, cy, cx, sigma=26.0, amp=1.0):
        self.lamp = (cy, cx)

    def clear_lamp(self):
        self.lamp = None


def _patched_sim():
    import study.light.fusion.sim as sim
    return sim


class TestPipeline(unittest.TestCase):
    """Full run -> score rehearsal on a fake engine. Physics-free: verifies
    phase ordering, fork state identity, records, frames, verdict plumbing,
    summary/RESULT/figure emission and exit codes."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.out = os.path.join(self.tmp, "run")
        self.scored = os.path.join(self.tmp, "scored")
        import study.light.fusion.sim as sim
        self._sim = sim
        self._orig_make_world = sim.make_world
        sim.make_world = lambda case: FakeWorld(case)   # engine stand-in
        self.addCleanup(setattr, sim, "make_world", self._orig_make_world)

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def test_smoke_run_and_score(self):
        from study.light.fusion import run as runmod
        rc = runmod.main(["--mode", "smoke", "--out", self.out,
                          "--workers", "0"])
        self.assertEqual(rc, 0)
        cases = P.build_cases("smoke")
        for c in cases:
            self.assertTrue(os.path.isdir(R.case_dir(self.out, c["id"])),
                            c["id"])
        completion = R.read_json(os.path.join(self.out, "completion.json"))
        self.assertEqual(completion["completed"], len(cases))
        prog = R.read_json(os.path.join(self.out, "progress.json"))
        self.assertEqual(prog["done"], len(cases))
        # fork records must start from the parent's exact final state
        for c in cases:
            if c["kind"] == "fork":
                rec = R.read_record(self.out, c["id"])
                self.assertTrue(rec["fork_match"], c["id"])
        # label invariance + determinism on the primary pair
        swap = R.read_record(self.out, "leadsAB.labelswap")
        self.assertLessEqual(swap["a_max_diff"], 0.0)
        self.assertLessEqual(swap["gfunc_max_diff"], 0.0)
        self.assertLessEqual(swap["tag_antisymmetry"], 0.0)
        det = R.read_record(self.out, "leadsAB.determinism")
        self.assertTrue(det["digest_equal"])
        # score it
        from study.light.fusion import score as scoremod
        rc = scoremod.main(["--input", self.out, "--out", self.scored])
        self.assertEqual(rc, 0)
        summary = json.load(open(os.path.join(self.scored, "summary.json")))
        self.assertEqual(summary["mode"], "smoke")
        self.assertTrue(summary["valid"])
        self.assertTrue(os.path.exists(os.path.join(self.scored, "figure.png")))
        self.assertTrue(os.path.exists(os.path.join(self.scored, "RESULT.md")))
        for pid, v in summary["pair_verdicts"].items():
            self.assertIn(v, ("noncontact_negative", "no_effect",
                              "insufficient_origin_motion"))

    def test_score_detects_missing_record(self):
        from study.light.fusion import run as runmod
        from study.light.fusion import score as scoremod
        self.assertEqual(runmod.main(["--mode", "smoke", "--out", self.out,
                                       "--workers", "0"]), 0)
        shutil.rmtree(R.case_dir(self.out, "leadsAB.mix.lamp1"))
        rc = scoremod.main(["--input", self.out, "--out", self.scored])
        self.assertEqual(rc, 1)

    def test_run_refuses_nonempty_dir(self):
        from study.light.fusion import run as runmod
        os.makedirs(self.out)
        open(os.path.join(self.out, "x"), "w").close()
        self.assertEqual(runmod.main(["--mode", "smoke", "--out", self.out,
                                      "--workers", "0"]), 2)


# ==========================================================================
# Verdict rules on fabricated records (decision logic only)
# ==========================================================================
def _fabricate(mixed=0.2, inter=0.2, appr_by_arm=None, dark_appr=0.0,
               motionA=10.0, motionB=10.0, origin_follow=True):
    """Build the record dict for every arm of pair 'p' with controllable
    per-lamp approaches. appr_by_arm maps arm -> [aN, aS, aW]; each lamp fork
    path reduces distance to its OWN lamp by that fraction. With
    origin_follow=True both origins co-move with the total path (follow the
    lamps); with False they move opposite to it."""
    def fork_ts(k, a):
        lamp = P.LAMPS[k]
        d0 = M.torus_dist((64.0, 64.0), lamp, 128)
        d1 = d0 * (1.0 - a)
        vec = np.array([lamp[0] - 64.0, lamp[1] - 64.0], float)
        vec /= max(np.linalg.norm(vec), 1e-9)
        dy, dx = vec[0] * (d0 - d1), vec[1] * (d0 - d1)
        end = (64.0 + dy, 64.0 + dx)
        if origin_follow:
            oendA = oendB = end
        else:
            oendA = (64.0 - dy, 64.0 - dx)
            oendB = (64.0 - dy, 64.0 - dx)
        return {
            "t": [0, 1], "mass": [10.0, 10.0],
            "mass0": [3.4, 3.4], "mass1": [3.3, 3.3], "mass2": [3.3, 3.3],
            "dye0": [1.0, 1.0], "dye1": [0.0, 0.0], "dye2": [-1.0, -1.0],
            "dyeT": [0.0, 0.0],
            "mixed_frac": [mixed, mixed], "inter_frac": [inter, inter],
            "cy": [64.0, end[0]], "cx": [64.0, end[1]],
            "cAy": [64.0, oendA[0]], "cAx": [64.0, oendA[1]],
            "cBy": [64.0, oendB[0]], "cBx": [64.0, oendB[1]],
            "rgA": [8.0, 8.0], "rgB": [8.0, 8.0], "sep": [4.0, 4.0],
        }
    def base_ts():
        return {
            "t": [0, 1], "mass": [10.0, 10.0],
            "mass0": [3.4, 3.4], "mass1": [3.3, 3.3], "mass2": [3.3, 3.3],
            "dye0": [1.0, 1.0], "dye1": [0.0, 0.0], "dye2": [-1.0, -1.0],
            "dyeT": [0.0, 0.0],
            "mixed_frac": [0.0, mixed], "inter_frac": [0.0, inter],
            "cy": [64.0, 64.0], "cx": [64.0, 64.0],
            "cAy": [64.0, 64.0 + motionA], "cAx": [64.0, 64.0],
            "cBy": [64.0, 64.0 - motionB], "cBx": [64.0, 64.0],
            "rgA": [8.0, 8.0], "rgB": [8.0, 8.0], "sep": [40.0, 40.0],
        }
    def dark_ts():
        # dark total drifts toward lamp 0 by dark_appr; the dark origins stay
        # put, so any origin lamp-following in a lamp fork beats dark
        ts = base_ts()
        lamp = P.LAMPS[0]
        d0 = M.torus_dist((64.0, 64.0), lamp, 128)
        d1 = d0 * (1.0 - dark_appr)
        vec = np.array([lamp[0] - 64.0, lamp[1] - 64.0], float)
        vec /= max(np.linalg.norm(vec), 1e-9)
        end = (64.0 + vec[0] * (d0 - d1), 64.0 + vec[1] * (d0 - d1))
        ts["cy"], ts["cx"] = [64.0, end[0]], [64.0, end[1]]
        ts["cAy"], ts["cAx"] = [64.0, 64.0], [64.0, 64.0]
        ts["cBy"], ts["cBx"] = [64.0, 64.0], [64.0, 64.0]
        return ts
    appr_by_arm = appr_by_arm or {}
    recs = {}
    for arm in ("pA", "pB", "mix", "pureA", "pureB", "far"):
        recs[f"p.{arm}.base"] = {"ts": base_ts(), "kind": "base"}
        recs[f"p.{arm}.dark"] = {"ts": dark_ts(), "kind": "fork"}
        for k in range(3):
            a = appr_by_arm.get(arm, [0.0, 0.0, 0.0])[k]
            recs[f"p.{arm}.lamp{k}"] = {"ts": fork_ts(k, a), "kind": "fork"}
    for arm in ("mix.unif", "mix.lin"):
        recs[f"p.{arm}.dark"] = {"ts": dark_ts(), "kind": "fork"}
        for k in range(3):
            a = appr_by_arm.get(arm, [0.0, 0.0, 0.0])[k]
            recs[f"p.{arm}.lamp{k}"] = {"ts": fork_ts(k, a), "kind": "fork"}
    return recs


class TestVerdictRules(unittest.TestCase):
    """_score_pair decision table on fabricated ts dicts (no files)."""

    def _verdict(self, **kw):
        from study.light.fusion import score as scoremod
        problems = []
        recs = _fabricate(**kw)
        # score._score_pair reads mix.base etc. under prefix "p"
        info = scoremod._score_pair("p", "test pair", recs, problems)
        self.assertEqual(problems, [])
        return info

    def test_noncontact(self):
        info = self._verdict(mixed=0.001)
        self.assertEqual(info["verdict"], "noncontact_negative")

    def test_insufficient_motion(self):
        info = self._verdict(motionA=0.1, motionB=0.1)
        self.assertEqual(info["verdict"], "insufficient_origin_motion")

    def test_premise_violated(self):
        info = self._verdict(appr_by_arm={"pA": [0.3, 0.3, 0.3]})
        self.assertEqual(info["verdict"], "premise_violated_parent_approaches")

    def test_no_effect(self):
        info = self._verdict()
        self.assertEqual(info["verdict"], "no_effect")

    def test_geometry_artifact(self):
        info = self._verdict(appr_by_arm={"mix": [0.3, 0.3, 0.3],
                                          "pureA": [0.3, 0.3, 0.3]})
        self.assertEqual(info["verdict"], "geometry_artifact")

    def test_uniform_intermediate_sufficient(self):
        info = self._verdict(appr_by_arm={"mix": [0.3, 0.3, 0.3],
                                          "mix.unif": [0.3, 0.3, 0.3]})
        self.assertEqual(info["verdict"], "uniform_intermediate_candidate")

    def test_linear_blend_sufficient(self):
        info = self._verdict(appr_by_arm={"mix": [0.3, 0.3, 0.3],
                                          "mix.lin": [0.3, 0.3, 0.3]})
        self.assertEqual(info["verdict"], "linear_blend_candidate")

    def test_nonlinear_established(self):
        info = self._verdict(appr_by_arm={"mix": [0.3, 0.3, 0.3]})
        self.assertEqual(info["verdict"], "nonlinear_mixing_candidate")
        self.assertFalse(info["conditions"]["far_alternative"])

    def test_origin_uncoordinated_blocks_claim(self):
        # total mass approaches every lamp above dark, but the origins move
        # AWAY: no positive claim
        info = self._verdict(appr_by_arm={"mix": [0.3, 0.3, 0.3]},
                             origin_follow=False)
        self.assertFalse(info["mix"]["origins_follow"])
        self.assertTrue(info["mix"]["pass"])
        self.assertEqual(info["verdict"], "origin_uncoordinated_no_claim")

    def test_far_pass_without_mixing_flagged(self):
        # the non-contact far arm passes the lamp benchmark: alternative
        # explanation for any approach, flagged
        info = self._verdict(mixed=0.001,
                             appr_by_arm={"far": [0.3, 0.3, 0.3]})
        self.assertTrue(info["far"]["pass"])
        self.assertFalse(info["far"]["contacted"])
        self.assertTrue(info["far_alternative"])
        self.assertTrue(info["conditions"]["far_alternative"])

    def test_dark_contrast_blocks_drift(self):
        # mix arm drifts toward every lamp by 0.3, but so does the dark
        # control: contrast 0 -> no effect
        info = self._verdict(appr_by_arm={"mix": [0.3, 0.3, 0.3]},
                             dark_appr=0.3)
        self.assertFalse(info["mix"]["pass"])
        self.assertEqual(info["verdict"], "no_effect")


class TestWorkerPinning(unittest.TestCase):
    """Each spawned worker claims a distinct CPU via scheduler affinity,
    before JAX import (affinity call stubbed so the test process is
    untouched)."""

    def test_distinct_cpu_per_worker(self):
        from study.light.fusion import run as runmod
        claim = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, claim)
        seen = []
        real_setaffinity = os.sched_setaffinity
        real_getaffinity = os.sched_getaffinity

        def fake_getaffinity(pid):
            return {0, 1, 2, 3}

        def fake_setaffinity(pid, cpus):
            seen.append(frozenset(cpus))

        with mock.patch.object(os, "sched_getaffinity", fake_getaffinity), \
             mock.patch.object(os, "sched_setaffinity", fake_setaffinity):
            for _ in range(4):
                runmod._worker_init(claim)
            # distinct single CPUs, one per call
            self.assertEqual(sorted(seen), [{0}, {1}, {2}, {3}])
        self.assertIs(os.sched_setaffinity, real_setaffinity)
        self.assertIs(os.sched_getaffinity, real_getaffinity)

    def test_claim_index_atomic(self):
        from study.light.fusion import run as runmod
        claim = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, claim)
        self.assertEqual(runmod._claim_index(claim), 0)
        self.assertEqual(runmod._claim_index(claim), 1)
        self.assertEqual(runmod._claim_index(claim), 2)


if __name__ == "__main__":
    unittest.main()
