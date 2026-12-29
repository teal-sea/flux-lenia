"""Fable lane tests: synthetic arrays only, no JAX and no simulation.

    python -B -m unittest study.light.fable.test_fable

The end-to-end case drives the real runner and scorer with a stand-in engine
that shifts a made-up blob by whole cells. Its numbers mean nothing.
"""
from __future__ import annotations

import copy
import json
import math
import shutil
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

from study.light.fable import common as C
from study.light.fable import run as R
from study.light.fable import score as S
from study.light.graft import helpers as H

N = C.SIZE
TOWARD = {"pN": (-1, 0), "pS": (1, 0), "pW": (0, -1)}


def disc(cy, cx, r=13.0, seed=0):
    yy, xx = np.meshgrid(np.arange(N), np.arange(N), indexing="ij")
    d = H.torus_dist_vec(yy, xx, cy, cx, N)
    noise = np.random.default_rng(seed).uniform(0.9, 1.1, (N, N))
    return np.clip(1 - (d / r) ** 2, 0, None) ** 0.5 * noise


# ---------------------------------------------------------------- stand-in engine

class InlinePool:
    """ProcessPoolExecutor stand-in: same calls, this process, no JAX."""

    def __init__(self, *a, **k):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def submit(self, fn, *args):
        value = fn(*args)
        return types.SimpleNamespace(result=lambda: value)


def cells_per_sample(case):
    p, kind, lay = case["lamp"], case["kind"], case["layout"]
    if kind in ("native", "full", "label") or (kind == "partial" and lay != "core"):
        return TOWARD[p]
    if kind == "partial" and p == "pN":      # core moves away from the north lamp
        return (1, 0)
    return (0, 0)


def fake_engine():
    class World:
        def __init__(self, cfg, spec, params, seed):
            pass

        def spawn(self, cy, cx, genome, radius, peak, seed):
            assert (radius, peak, genome.sum()) == (20.0, 1.2, 0.0)
            self.A = disc(cy, cx, seed=seed)[None] * np.array([0.5, 0.3, 0.2])[:, None, None]
            self.Gf = np.zeros((8, N, N))

    def move(*fields):
        return [np.roll(f, G["move"], axis=(-2, -1)) for f in fields]

    G = dict(jax=types.SimpleNamespace(__version__="0.11.1"), jnp=np, pj=None, bank=None,
             nf=types.SimpleNamespace(World=World, rollout=lambda A, Gf, *a: (A, Gf, None)),
             cfg=types.SimpleNamespace(genome_dim=8), spec=None, params=None,
             lamps=C.load_lamps(),
             native_seg=lambda A, Gf, lamp, n: move(A, Gf),
             gate_seg=lambda A, Gf, stack, lamp, transport, n: move(A, Gf, stack))
    return G


def fabricate(out: Path) -> int:
    G, real = fake_engine(), R.simulate

    def simulate(case, mode, out_dir):
        G["move"] = cells_per_sample(case)
        return real(case, mode, out_dir)

    with mock.patch.object(R, "_G", G), mock.patch.object(R, "simulate", simulate), \
            mock.patch.object(R, "ProcessPoolExecutor", InlinePool), \
            mock.patch.object(R.os, "sched_getaffinity", lambda pid: {0}), \
            mock.patch.object(R.np, "__version__", "2.5.2"), \
            mock.patch("sys.stderr"):
        return R.main(["--mode", "smoke", "--workers", "6", "--out", str(out)])


# ---------------------------------------------------------------- definitions

class Definitions(unittest.TestCase):
    def test_roster(self):
        cases = C.build_roster("screen")
        self.assertEqual(len(cases), 372)
        self.assertEqual(len({c["case_id"] for c in cases}), 372)
        self.assertEqual({c["spawn"] for c in cases}, set(range(2101, 2113)))
        self.assertEqual(len(C.build_roster("smoke")), C.RECORDS_PER_SPAWN)
        kinds = [c["kind"] for c in C.spawn_cases(2101)]
        self.assertEqual({k: kinds.count(k) for k in set(kinds)}, dict(
            partial=15, dim=3, native=3, full=3, zero=3, dark=1, paireddark=1, sham=1, label=1))
        local = {c["local"] for c in C.spawn_cases(2101)}
        for pair in C.IDENTITIES:
            self.assertLessEqual(set(pair), local)

    def test_shuffle_seeds(self):
        got = [C.shuffle_seed("screen", s, j) for s in range(2101, 2113) for j in range(3)]
        self.assertEqual(got, list(range(2026123001, 2026123037)))
        self.assertEqual([C.shuffle_seed("smoke", 2199, j) for j in range(3)],
                         [2026123101, 2026123102, 2026123103])
        for mode, spawn, mask in (("screen", 2101, 3), ("screen", 2101, -1),
                                  ("screen", 2199, 0), ("smoke", 2101, 0), ("screen", 101, 0)):
            with self.assertRaises(ValueError):
                C.shuffle_seed(mode, spawn, mask)

    def test_exact_regions(self):
        tot = disc(64, 64, seed=3)
        sel = C.select_layouts(tot, "screen", 2101)
        self.assertEqual(tuple(sel), C.LAYOUTS)
        for gate, info in sel.values():
            self.assertAlmostEqual((tot * gate).sum() / tot.sum(), 0.4, delta=1e-12)
        self.assertEqual(len({H.array_digest(g) for g, _ in sel.values()}), 5)
        np.testing.assert_array_equal(sel["core"][0], H.select_region(tot, 0.4, "core")[0])

    def test_dim_field_and_light_input(self):
        lamps = C.load_lamps()
        case = next(c for c in C.spawn_cases(2101) if c["local"] == "dim040_pS")
        field = C.light_field(case, lamps)
        np.testing.assert_array_equal(field, 0.4 * lamps["pS"])
        tot = disc(64, 64)
        light = C.initial_light(tot, C.condition_gate(case, {}), field)
        self.assertAlmostEqual(light["per_total_mass"],
                               0.4 * (tot * lamps["pS"]).sum() / tot.sum(), places=12)

    def test_unique_starts_required(self):
        a = dict(a0_digest="a", gate_digests={k: "a" + k for k in C.LAYOUTS})
        b = dict(a0_digest="b", gate_digests={k: "b" + k for k in C.LAYOUTS})
        self.assertEqual(R.uniqueness_errors([a, b]), [])
        self.assertEqual(len(R.uniqueness_errors([a, a])), 2)

    def test_runner_and_scorer_do_not_import_jax(self):
        self.assertNotIn("jax", sys.modules)

    def test_pinning_precedes_jax(self):
        with mock.patch.dict(sys.modules, jax=types.ModuleType("jax")):
            with self.assertRaises(RuntimeError):
                R.pin_worker(None)


class Components(unittest.TestCase):
    def count(self, mask):
        return len(C.components(mask))

    def test_seams_are_ordinary_edges(self):
        base = np.zeros((16, 16), bool)
        base[5:9, 5:9] = True
        for shift in ((0, 0), (8, 0), (0, 8), (9, 9)):
            self.assertEqual(self.count(np.roll(base, shift, (0, 1))), 1, shift)
        line = np.zeros((16, 16), bool)
        line[3, :] = True
        self.assertEqual(self.count(line), 1)

    def test_diagonal_contact_is_not_a_connection(self):
        m = np.zeros((16, 16), bool)
        m[2:6, 2:6] = m[6:10, 6:10] = True
        for shift in ((0, 0), (10, 0), (10, 10)):  # interior, seam, both seams
            self.assertEqual(self.count(np.roll(m, shift, (0, 1))), 2, shift)
        # Why the original labels are not used here: they join the two squares.
        lab, _ = H.label_periodic(m)
        self.assertEqual(len(np.unique(lab[m])), 1)

    def test_shift_invariance(self):
        rng = np.random.default_rng(1)
        for _ in range(20):
            m = rng.random((16, 16)) < 0.5
            sizes = sorted(len(y) for y, _ in C.components(m))
            shifted = np.roll(m, tuple(rng.integers(0, 16, 2)), (0, 1))
            self.assertEqual(sorted(len(y) for y, _ in C.components(shifted)), sizes)
            self.assertEqual(sum(sizes), m.sum())

    def test_body_across_a_corner(self):
        s = C.intact_sample(disc(0, 0), None)
        self.assertEqual(S.intact_step(s), [])
        self.assertLess(H.torus_dist(*s["components"][0]["centroid"], 0, 0, N), 0.5)

    def test_fragments_and_specks(self):
        two = C.intact_sample(disc(40, 64) + disc(80, 64), None)
        self.assertEqual(len(two["components"]), 2)
        self.assertIn("component_count", S.intact_step(two))
        speck = disc(64, 64)
        speck[10:13, 10:13] = 1.0                       # 9 cells: below minimum area
        self.assertEqual(S.intact_step(C.intact_sample(speck, None)), [])
        speck[10:13, 10:14] = 1.0                       # 12 cells: counts
        self.assertIn("component_count", S.intact_step(C.intact_sample(speck, None)))

    def test_mass_and_moment_limits(self):
        part = [dict(mass=80.0, blind_mass=48.0)]
        s = dict(components=part, total_mass=100.0, blind_mass=60.0,
                 moment_total=[[0.2, 0.0], [0.0, 0.2]], moment_blind=[[0.2, 0.0], [0.2, 0.0]])
        self.assertEqual(S.intact_step(s), [])          # both limits are inclusive
        low = lambda **k: S.intact_step(dict(s, **k))  # noqa: E731
        self.assertEqual(low(total_mass=100.001), ["mass_in_body"])
        self.assertEqual(low(blind_mass=60.001), ["blind_mass_in_body"])
        self.assertEqual(low(moment_total=[[0.2, 0], [0.199, 0]]), ["moment_total"])
        self.assertEqual(low(moment_blind=[[0.199, 0], [0.2, 0]]), ["moment_blind"])
        self.assertIn("component_count", low(components=[]))
        flat = C.moments(np.ones((N, N)))
        self.assertLess(max(math.hypot(*z) for z in flat), 1e-12)


# ---------------------------------------------------------------- fabricated run

class Fabricated(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.td = tempfile.TemporaryDirectory()
        cls.base = Path(cls.td.name)
        cls.run_dir = cls.base / "run"
        cls.rc = fabricate(cls.run_dir)
        cls.loaded = S.load_run(cls.run_dir)

    @classmethod
    def tearDownClass(cls):
        cls.td.cleanup()

    def recs(self):
        return {r["local"]: copy.deepcopy(r) for r in self.loaded[2].values()}

    def problems(self, tamper):
        """Failed check names after `tamper(dir)` on a private copy."""
        d = Path(tempfile.mkdtemp(dir=self.base)) / "run"
        shutil.copytree(self.run_dir, d)
        tamper(d)
        bad, _ = S.run_checks(*S.load_run(d))
        return {k for k, v in bad.items() if v}

    @staticmethod
    def edit(d, local, fn):
        p = d / "records" / ("s2199_%s.json" % local)
        rec = json.loads(p.read_text())
        fn(rec)
        p.write_text(json.dumps(rec))

    @classmethod
    def edit_frames(cls, d, local, fn):
        p = d / "frames" / ("s2199_%s.npz" % local)
        with np.load(p) as z:
            a = {k: z[k] for k in z.files}
        fn(a)
        sha = C.write_npz(p, **a)
        cls.edit(d, local, lambda r: r.update(frames_sha256=sha))

    # -- whole path
    def test_end_to_end_smoke(self):
        self.assertEqual(self.rc, 0)
        out = self.base / "scored"
        with mock.patch("builtins.print"):
            self.assertEqual(S.main(["--input", str(self.run_dir), "--out", str(out)]), 0)
        s = json.loads((out / "summary.json").read_text())
        self.assertTrue(s["valid"], s["checks"])
        self.assertTrue(s["excluded_from_results"])
        self.assertIsNone(s["verdicts"])
        self.assertEqual((s["records"], len(s["identities"])), (31, 9))
        self.assertEqual(s["frame_component_audit"]["count_differs"], 0)
        self.assertEqual(len(json.loads((out / "trials.json").read_text())), 31)
        self.assertIn("Excluded from results", (out / "RESULT.md").read_text())
        with self.assertRaises(SystemExit):  # output must be fresh
            S.main(["--input", str(self.run_dir), "--out", str(out)])

    def test_invalid_run_withholds_verdicts(self):
        d, out = self.base / "short", self.base / "short-scored"
        shutil.copytree(self.run_dir, d)
        (d / "records" / "s2199_dark.json").unlink()
        with mock.patch("builtins.print"):
            self.assertEqual(S.main(["--input", str(d), "--out", str(out)]), 1)
        self.assertIsNone(json.loads((out / "summary.json").read_text())["verdicts"])
        self.assertIn("not a negative result", (out / "RESULT.md").read_text())

    def test_failed_case_is_kept_and_reported(self):
        out = self.base / "failing"
        with mock.patch.object(C, "intact_sample", side_effect=ValueError("boom")):
            self.assertEqual(fabricate(out), 1)
        self.assertEqual(len(list((out / "failures").iterdir())), 31)
        self.assertIn("complete", {k for k, v in S.run_checks(*S.load_run(out))[0].items() if v})

    # -- damage
    def test_missing_torn_and_extra_files(self):
        def torn(rel):
            def f(d):
                p = d / rel
                p.write_bytes(p.read_bytes()[: p.stat().st_size // 2])
            return f
        for tamper in (
                lambda d: (d / "frames" / "s2199_dark.npz").unlink(),
                lambda d: (d / "records" / "s2101_dark.json").write_text("{}"),
                torn("records/s2199_d040_disp1_pS.json"), torn("frames/s2199_d040_disp1_pS.npz"),
                torn("starts/s2199.npz")):
            self.assertIn("complete", self.problems(tamper))
        self.assertEqual(self.problems(torn("manifest.json")), {"complete"})

    def test_nonfinite_is_rejected(self):
        self.assertIn("complete", self.problems(lambda d: self.edit(
            d, "dark", lambda r: r["timeseries"][3].update(mass=float("nan")))))
        self.assertIn("complete", self.problems(lambda d: self.edit_frames(
            d, "dark", lambda a: a["final_a_tot"].__setitem__((0, 0), np.inf))))

    def test_label_and_lamp_swaps(self):
        def swap(a, b):
            def f(d):
                for sub, ext in (("records", ".json"), ("frames", ".npz")):
                    x, y = (d / sub / ("s2199_%s%s" % (k, ext)) for k in (a, b))
                    t = x.read_bytes()
                    x.write_bytes(y.read_bytes())
                    y.write_bytes(t)
            return f

        def relabel(a, b):  # the same swap with the labels rewritten to match
            def f(d):
                swap(a, b)(d)
                by = {c["local"]: c for c in C.spawn_cases(2199)}
                for k in (a, b):
                    self.edit(d, k, lambda r, k=k: r.update(by[k]))
            return f
        self.assertIn("roster_and_labels", self.problems(swap("d040_disp0_pN", "d040_disp1_pN")))
        bad = self.problems(relabel("d040_disp0_pS", "d040_disp1_pS"))
        self.assertLessEqual({"roster_and_labels", "paired_dark_regions"}, bad)
        self.assertIn("lamps", self.problems(relabel("d040_disp0_pS", "d040_disp0_pW")))
        self.assertIn("lamps", self.problems(relabel("dim040_pN", "native_pN")))

    def test_paired_dark_must_carry_all_five_in_order(self):
        for fn in (lambda s: s["dye_tracks"].pop(),
                   lambda s: s["dye_tracks"].reverse(),
                   lambda s: s["dye_tracks"][3].update(layout="disp0")):
            self.assertIn("roster_and_labels", self.problems(lambda d: self.edit(
                d, "paireddark", lambda r: [fn(s) for s in r["timeseries"]])))

    def test_dose_conservation_and_clock(self):
        ed = lambda fn, k="d040_disp2_pW": self.problems(  # noqa: E731
            lambda d: self.edit(d, k, fn))
        self.assertIn("exact_dose", ed(lambda r: [
            s.update(gated_mass=s["gated_mass"] * 1.001) for s in r["timeseries"]]))
        self.assertIn("dye_conservation", ed(lambda r: r["timeseries"][5].update(
            gated_mass=r["timeseries"][5]["gated_mass"] * (1 + 1e-6))))
        self.assertIn("mass_conservation", ed(lambda r: r["timeseries"][5].update(
            mass=r["timeseries"][5]["mass"] * (1 + 1e-5))))
        self.assertIn("clock_and_endpoints", ed(lambda r: r["timeseries"].pop()))
        self.assertIn("runtime", ed(lambda r: r["versions"].update(jax="0.0")))
        self.assertIn("matched_starts", ed(lambda r: r.update(a0_digest="0" * 64)))
        self.assertIn("raw_frames", ed(lambda r: r["timeseries"][-1]["intact"].update(
            moment_blind=[[1, 0], [1, 0]])))

    def test_controls_must_match(self):
        bump = lambda a: a["final_a_tot"].__setitem__((64, 64), a["final_a_tot"][64, 64] + 1e-11)  # noqa: E731,E501
        for k in ("sham_d040_core_pN", "paireddark", "d000_pS", "native_pW", "label_d040_disp0_pN"):
            self.assertEqual(self.problems(lambda d: self.edit_frames(d, k, bump)),
                             {"matched_controls"}, k)
        ref = self.recs()["d040_disp0_pN"]["tag_digest"]
        self.assertEqual(self.problems(lambda d: self.edit(
            d, "label_d040_disp0_pN", lambda r: r.update(tag_digest=ref))), {"neutral_label"})

    def test_manifest_and_region_tampering(self):
        def manifest(d):
            m = json.loads((d / "manifest.json").read_text())
            m["shuffles"]["2199"][0] += 1
            m["source_sha256"][C.LAMPS_REL] = "0" * 64
            (d / "manifest.json").write_text(json.dumps(m))
        self.assertLessEqual({"manifest", "hash_pins", "scorer_source"}, self.problems(manifest))

        def region(d):
            p = d / "starts" / "s2199"
            with np.load(p.with_suffix(".npz")) as z:
                a = {k: z[k] for k in z.files}
            a["gate_disp0"], a["gate_disp1"] = a["gate_disp1"], a["gate_disp0"]
            info = json.loads(p.with_suffix(".json").read_text())
            g = info["gate_digests"]
            g["disp0"], g["disp1"] = g["disp1"], g["disp0"]
            info["npz_sha256"] = C.write_npz(p.with_suffix(".npz"), **a)
            p.with_suffix(".json").write_text(json.dumps(info))
        self.assertIn("starts_and_regions", self.problems(region))

    # -- decisions
    def test_judged_start(self):
        j = S.judge_start(self.recs())
        self.assertEqual((j["material_masks"], j["intact_masks"]), (3, 3))
        self.assertTrue(j["material"] and j["intact"] and j["start_suitable"])
        self.assertTrue(j["north_sign_reversal"])
        self.assertFalse(j["layouts"]["core"]["material"])
        self.assertIn("not_over_5pct", j["layouts"]["core"]["lamps"]["pN"]["failed_checks"])
        self.assertAlmostEqual(j["whole"]["dim"]["pN"], 0.0)
        self.assertAlmostEqual(j["dispersed_minus_dim"], j["dispersed_mean"])
        self.assertAlmostEqual(j["edge_minus_core_mean"], sum(j["edge_minus_core"].values()) / 3)

    def test_five_percent_is_not_enough(self):
        recs = self.recs()
        S.judge_start(recs)
        shift = H.paired_dark_host_displacements(recs["paireddark"])
        d = recs["d040_disp0_pN"]["derived"]
        for x, want in ((0.05, False), (np.nextafter(0.05, 1), True)):
            d["steer"] = float(x)
            self.assertIs(H.dose_verdict(recs, 0.4, "disp0", shift)["established"], want)
            self.assertIs(S.over(float(x)), want)

    def test_each_mask_uses_its_own_dark(self):
        recs = self.recs()
        last = recs["paireddark"]["timeseries"][-1]["dye_tracks"]
        row = last[C.LAYOUTS.index("disp1")]
        row["host_cent"][0] -= 30.0                     # its dark twin outruns it north
        j = S.judge_start(recs)
        self.assertEqual([j["layouts"][m]["material"] for m in C.MASKS], [True, False, True])
        self.assertEqual(j["layouts"]["disp1"]["lamps"]["pN"]["failed_checks"],
                         ["not_over_own_dark_projection"])

    def test_directions_must_pass_for_the_same_mask(self):
        recs = self.recs()                              # each lamp passes in 2 of 3 masks
        for m, p in zip(C.MASKS, C.LAMPS):
            recs["d040_%s_%s" % (m, p)]["timeseries"][-1]["contact"] = False
        j = S.judge_start(recs)
        self.assertEqual(j["material_masks"], 0)
        recs = self.recs()                              # one bad mask is allowed
        for p in C.LAMPS:
            recs["d040_disp2_%s" % p]["timeseries"][-1]["contact"] = False
        self.assertTrue(S.judge_start(recs)["material"])

    def test_breakup_fails_intact_but_not_material(self):
        recs = self.recs()
        for m in C.MASKS[:2]:
            c = recs["d040_%s_pS" % m]["timeseries"][4]["intact"]["components"]
            c.append(dict(c[0], mass=1.0, blind_mass=1.0))
        j = S.judge_start(recs)
        self.assertEqual((j["material"], j["intact"], j["intact_masks"]), (True, False, 1))
        self.assertEqual(j["layouts"]["disp0"]["lamps"]["pS"]["intact"]["failed_samples"],
                         {"component_count": [80]})
        self.assertTrue(j["start_suitable"])

    def test_body_must_approach_too(self):
        recs = self.recs()
        ts = recs["d040_disp0_pN"]["timeseries"]
        ts[-1]["intact"]["components"][0]["centroid"] = ts[0]["intact"]["components"][0]["centroid"]
        j = S.judge_start(recs)["layouts"]["disp0"]
        self.assertEqual((j["material"], j["intact"]), (True, False))


class Study(unittest.TestCase):
    def starts(self, **columns):
        ok = dict(passed=True, failed_samples={})
        lay = dict(step0_failures=[], lamps={p: dict(intact=ok) for p in C.LAMPS})
        out = {}
        for i, s in enumerate(C.SPAWNS["screen"]):
            out[s] = dict(material=True, intact=True, start_suitable=True, material_masks=3,
                          intact_masks=3, north_sign_reversal=True, edge_minus_core_mean=0.1,
                          dispersed_minus_dim=0.03, layouts={m: lay for m in C.MASKS})
            out[s].update({k: v[i] for k, v in columns.items()})
        return out

    def test_ten_of_twelve(self):
        for n, want in ((9, False), (10, True), (12, True)):
            v = S.study_verdicts(self.starts(material=[i < n for i in range(12)],
                                             intact=[i < n for i in range(12)]))
            self.assertIs(v["material"]["passed"], want)
            self.assertIs(v["intact"]["passed"], want)
        # Pooling masks is not enough: 27 of 36 masks, but only 9 starts.
        v = S.study_verdicts(self.starts(material=[i < 9 for i in range(12)],
                                         material_masks=[3] * 9 + [0] * 3))
        self.assertEqual((v["material"]["masks"], v["material"]["passed"]), (27, False))

    def test_paired_rules_need_sign_and_size(self):
        for key, name, size in (("edge_minus_core_mean", "placement", 0.05),
                                ("dispersed_minus_dim", "dimming", 0.02)):
            run = lambda x: S.study_verdicts(self.starts(**{key: x}))[name]["passed"]  # noqa: E731,B023,E501
            self.assertTrue(run([size] * 10 + [-1.0] * 2))
            self.assertFalse(run([size] * 9 + [0.0] + [-1.0] * 2))
            self.assertFalse(run([float(np.nextafter(size, 0))] * 12))

    def test_unsuitable_starts_are_named(self):
        v = S.study_verdicts(self.starts(start_suitable=[i < 9 for i in range(12)],
                                         intact=[False] * 12))
        self.assertEqual(v["intact"]["status"], "unsuitable starts")
        self.assertTrue(v["material"]["passed"], "the material verdict stands on its own")

    def test_incomplete_panel_is_refused(self):
        s = self.starts()
        s.pop(2112)
        with self.assertRaises(ValueError):
            S.study_verdicts(s)

    def test_report_from_a_full_panel(self):
        lamp = dict(blind_approach=0.0496986275, same_blind_dark_approach=0.0,
                    whole_approach=0.06, failed_checks=["not_over_5pct"],
                    intact=dict(passed=False, whole_approach=0.06, body_approach=None,
                                failed_samples={"component_count": [0, 20]}))
        panel = self.starts()
        for x in panel.values():
            x.update(whole_mean={k: 0.01 for k in C.LAYOUTS + ("dim", "native", "dark")},
                     dispersed_mean=0.01,
                     layouts={m: dict(step0_failures=["component_count"],
                                      lamps={p: lamp for p in C.LAMPS}) for m in C.LAYOUTS})
        text = S.report(dict(mode="screen", valid=True, records=372, expected=372, checks=[],
                             verdicts=S.study_verdicts(panel)), panel)
        self.assertIn("+4.970%", text)                 # never rounded up to 5
        self.assertIn("component_count (2 samples)", text)
        self.assertEqual(sum(ln.startswith("| 21") for ln in text.splitlines()), 12 + 180)


if __name__ == "__main__":
    unittest.main()
