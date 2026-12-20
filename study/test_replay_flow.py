"""Regression tests for study/replay_flow.py. No simulation, freeze or measurement runs.

Run from the repository (or exported snapshot) root with the pinned offline interpreter:
    env -u PYTHONPATH uv run --offline --no-project --python 3.14.10 \
        --with 'jax==0.12.1' --with 'numpy==2.5.5' python -B study/test_replay_flow.py

Uses real Git in disposable repositories. Fake runners stand in for the two engine
programs so the orchestration (stale outputs, exit codes, regenerated and recorded data,
Git HEAD validation) is exercised end to end; the real runners are exercised only in
their engine-free modes (--select geometry, --inventory archive reads). The archive tests
need the bundled reached-state inputs and are skipped, with a message, when absent.
"""
from __future__ import annotations

import copy
import importlib.util
import io
import json
import os
import subprocess
import sys
import tempfile
import textwrap
import unittest
from contextlib import redirect_stdout
from pathlib import Path

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("replay_flow", HERE / "replay_flow.py")
RF = importlib.util.module_from_spec(spec)
spec.loader.exec_module(RF)
ROOT = RF.ROOT
TH, RE = RF.STUDIES["threshold"], RF.STUDIES["reached"]
BUNDLE = (ROOT / RF.INPUTS).is_dir()
NO_BUNDLE = f"bundled archive inputs absent ({RF.INPUTS})"


def quiet(f, *a, **k):
    with redirect_stdout(io.StringIO()):
        return f(*a, **k)


def ref(spec_, kind):
    return RF.load(ROOT / spec_["dir"] / RF.GENERATED[kind])


class Base(unittest.TestCase):
    def setUp(self):
        RF.failures.clear()
        self.t = tempfile.TemporaryDirectory(prefix="replay-flow-test-")
        self.tmp = Path(self.t.name)

    def tearDown(self):
        RF.failures.clear()
        self.t.cleanup()


class References(Base):
    def test_pinned_references_hold(self):
        self.assertEqual(RF.reference_problems(ROOT, ["threshold", "reached"]), [])

    def test_original_records_carry_the_pinned_historical_commits(self):
        for s in (TH, RE):
            self.assertEqual(ref(s, "frozen")["git"], {"head": s["freeze_head"], "dirty": False})
            self.assertEqual(ref(s, "raw")["frozen_sha"], s["frozen_commit"])
            self.assertEqual(ref(s, "raw")["frozen_predictions_sha256"], s["frozen_sha256"])

    def test_tampered_or_missing_reference_is_reported(self):
        root = self.tmp / "snap"
        for s in (TH, RE):
            for k in ("frozen", "raw"):
                p = root / s["dir"] / RF.GENERATED[k]
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_bytes((ROOT / s["dir"] / RF.GENERATED[k]).read_bytes())
        p = root / TH["dir"] / RF.GENERATED["frozen"]
        p.write_bytes(p.read_bytes().replace(b'"dirty": false', b'"dirty": true'))
        (root / RE["dir"] / RF.GENERATED["raw"]).unlink()
        probs = RF.reference_problems(root, ["threshold", "reached"])
        self.assertEqual(len(probs), 2, probs)

    def test_main_stops_before_any_run_on_bad_reference(self):
        root = self.tmp / "snap"
        (root / "study").mkdir(parents=True)
        self.assertEqual(quiet(RF.main, ["threshold"], root=root), 1)
        self.assertTrue(RF.failures and all("reference" in f for f in RF.failures), RF.failures)


class Normalize(Base):
    """Fresh vs original: only validated timing, CPU affinity and Git head may differ."""

    def fresh(self, s, kind, head):
        rec = copy.deepcopy(ref(s, kind))
        for path, rule in s["rules"][kind].items():
            for parent, key in RF.matches(rec, path):
                parent[key] = {"timing": 0.25, "affinity": [5, 6], "head": head}[rule]
        return rec

    def same(self, s, kind, rec, head="f" * 40):
        orig = s["freeze_head"] if kind == "frozen" else s["frozen_commit"]
        return quiet(RF.same, "t", rec, ref(s, kind), s["rules"][kind], head, orig)

    def test_volatile_fields_validated_then_ignored(self):
        for s in (TH, RE):
            for kind in ("frozen", "raw"):
                self.assertTrue(self.same(s, kind, self.fresh(s, kind, "f" * 40)), (s["dir"], kind))
        self.assertEqual(RF.failures, [])

    def test_every_rule_matches_the_original_records(self):
        for s in (TH, RE):
            for kind in ("frozen", "raw"):
                for path in s["rules"][kind]:
                    self.assertTrue(RF.matches(ref(s, kind), path), (s["dir"], kind, path))

    def test_recomputed_science_differences_fail(self):
        muts = {
            ("threshold", "frozen"): [lambda r: r["rows"][3].__setitem__("predicted", r["rows"][3]["predicted"] * (1 + 1e-15)),
                             lambda r: r["inputs"]["layouts"][0].__setitem__("digest_d_on", "0" * 64),
                             lambda r: r["geometry_gates"].__setitem__("g_density_half", False),
                             lambda r: r["git"].__setitem__("dirty", True),
                             lambda r: r["provenance"].__setitem__("jax", "0.12.2"),
                             lambda r: r["provenance"].__setitem__("x64", False),
                             lambda r: r["provenance"]["env"].__setitem__("XLA_FLAGS", "--x"),
                             lambda r: r.__setitem__("extra", 1),
                             lambda r: r["selection"].pop("trials")],
            ("threshold", "raw"): [lambda r: r["measurements"]["pair01_X_on"].__setitem__("digest_A2", "0" * 64),
                          lambda r: r["score"]["MAE_frac"].__setitem__("forecast", 0.0),
                          lambda r: r["gates"].__setitem__("repeat_bit_identical", False),
                          lambda r: r["translations"][0].__setitem__("delta_R", 1e-30),
                          lambda r: r.__setitem__("frozen_predictions_sha256", "0" * 64),
                          lambda r: r["provenance"].__setitem__("backend", "gpu"),
                          lambda r: r["score"].__setitem__("n_pairs", float(r["score"]["n_pairs"])),
                          lambda r: r["gates"].__setitem__("finite", 1)],
            ("reached", "frozen"): [lambda r: r["archive"][0].__setitem__("commit", "0" * 40),
                             lambda r: r["pair_predictions"][0].__setitem__("smooth", 0.0),
                             lambda r: r["inputs"][5]["coverage"].__setitem__("food_cv", 1.0)],
            ("reached", "raw"): [lambda r: r["controls"]["zero_food"].__setitem__("eaten_on", 1e-300),
                          lambda r: r["level_errors"]["MAE_pp"].__setitem__("err_zero", 0.0),
                          lambda r: r["score"].__setitem__("primary_transfer", "fail"),
                          lambda r: r.__setitem__("noise", 1e-20),
                          lambda r: r["provenance"].__setitem__("numpy", "2.5.6")],
        }
        for (name, kind), fs in muts.items():
            s = RF.STUDIES[name]
            for f in fs:
                rec = self.fresh(s, kind, "f" * 40)
                f(rec)
                self.assertFalse(self.same(s, kind, rec), (s["dir"], kind))

    def test_invalid_volatile_values_fail(self):
        bad = [("wall_seconds", -1.0), ("wall_seconds", float("nan")), ("wall_seconds", "1"),
               ("wall_seconds", True)]
        for key, v in bad:
            rec = self.fresh(TH, "frozen", "f" * 40)
            rec[key] = v
            self.assertFalse(self.same(TH, "frozen", rec), (key, v))
        for v in ([], [-1], ["0"], 0, [0, 0]):
            rec = self.fresh(RE, "raw", "f" * 40)
            rec["provenance"]["affinity"] = v
            self.assertFalse(self.same(RE, "raw", rec), v)
        rec = self.fresh(RE, "raw", "f" * 40)
        del rec["timing"]["seconds_before_first_step"]
        self.assertFalse(self.same(RE, "raw", rec))
        rec = self.fresh(TH, "raw", "f" * 40)
        rec["measurements"]["pair01_X_on"]["wall"] = None
        self.assertFalse(self.same(TH, "raw", rec))

    def test_head_must_be_the_real_replay_commit(self):
        # the original historical head copied into a fresh record is not accepted
        rec = self.fresh(TH, "frozen", TH["freeze_head"])
        self.assertFalse(self.same(TH, "frozen", rec, head="f" * 40))
        rec = self.fresh(RE, "raw", "e" * 40)
        self.assertFalse(self.same(RE, "raw", rec, head="f" * 40))
        # and the original must carry the pinned historical commit
        orig = copy.deepcopy(ref(TH, "frozen"))
        orig["git"]["head"] = "f" * 40
        self.assertFalse(quiet(RF.same, "t", self.fresh(TH, "frozen", "f" * 40), orig,
                               TH["rules"]["frozen"], "f" * 40, TH["freeze_head"]))

    def test_json_without_nan(self):
        p = self.tmp / "x.json"
        p.write_text('{"a": NaN}')
        with self.assertRaises(ValueError):
            RF.load(p)


class Trees(Base):
    def test_threshold_tree_is_a_clean_minimal_repository(self):
        tree = self.tmp / "t"
        head = RF.build_tree(ROOT, TH, tree)
        self.assertRegex(head, r"^[0-9a-f]{40}$")
        self.assertEqual(RF.git(tree, "rev-parse", "HEAD"), head)
        self.assertEqual(RF.git(tree, "status", "--porcelain"), "")
        for k in ("frozen", "raw"):
            self.assertFalse((tree / TH["dir"] / RF.GENERATED[k]).exists())
        self.assertFalse((tree / RE["dir"]).exists())
        rel = "study/threshold_flow/run_fixture.py"
        blob = subprocess.run(["git", "show", f"HEAD:{rel}"], cwd=tree, capture_output=True,
                              env=RF.clean_env()).stdout
        self.assertEqual(blob, (ROOT / rel).read_bytes())

    def test_reached_tree_holds_only_the_authentic_threshold_freeze(self):
        tree = self.tmp / "t"
        RF.build_tree(ROOT, RE, tree)
        tf = tree / TH["dir"] / RF.GENERATED["frozen"]
        self.assertEqual(RF.sha(tf), TH["frozen_sha256"])
        self.assertFalse((tree / TH["dir"] / RF.GENERATED["raw"]).exists())
        for k in ("frozen", "raw"):
            self.assertFalse((tree / RE["dir"] / RF.GENERATED[k]).exists())
        self.assertFalse((tree / RF.INPUTS).exists())

    def test_commit_frozen_restores_the_exact_original(self):
        tree = self.tmp / "t"
        base = RF.build_tree(ROOT, TH, tree)
        out = tree / TH["dir"] / RF.GENERATED["frozen"]
        out.parent.mkdir(parents=True)
        out.write_text("{}")  # stands in for the regenerated file
        sha = RF.commit_frozen(ROOT, TH, tree)
        self.assertNotEqual(sha, base)
        self.assertEqual(RF.git(tree, "status", "--porcelain"), "")
        self.assertEqual(RF.git(tree, "rev-parse", "HEAD~1"), base)
        blob = subprocess.run(["git", "show", f"{sha}:{TH['dir']}/{RF.GENERATED['frozen']}"],
                              cwd=tree, capture_output=True, env=RF.clean_env()).stdout
        self.assertEqual(RF.sha_bytes(blob), TH["frozen_sha256"])

    def test_clean_env_isolates_git_and_pins_threads(self):
        os.environ["GIT_DIR"] = "/nonexistent"
        os.environ["XLA_FLAGS"] = "--bogus"
        try:
            e = RF.clean_env()
        finally:
            del os.environ["GIT_DIR"], os.environ["XLA_FLAGS"]
        self.assertNotIn("GIT_DIR", e)
        self.assertNotIn("XLA_FLAGS", e)
        self.assertNotIn("PYTHONPATH", e)
        self.assertEqual((e["JAX_PLATFORMS"], e["OMP_NUM_THREADS"], e["OPENBLAS_NUM_THREADS"]),
                         ("cpu", "1", "1"))
        self.assertEqual(e["GIT_CONFIG_GLOBAL"], os.devnull)


FAKE = '''
import json, subprocess, sys
from pathlib import Path
HERE = Path(__file__).resolve().parent
MODE, FROZEN_REF, RAW_REF, OLD_HEAD = {mode!r}, {frozen!r}, {raw!r}, {old!r}
def g(*a):
    return subprocess.run(["git", *a], cwd=HERE, capture_output=True).stdout
head = g("rev-parse", "HEAD").decode().strip()
if sys.argv[1] == "--freeze":
    out = HERE / "frozen" / "predictions.json"
    if out.exists(): sys.exit("refusing to overwrite")
    if MODE == "freeze_nothing": sys.exit(0)
    rec = json.loads(Path(FROZEN_REF).read_text())
    rec["wall_seconds"], rec["provenance"]["affinity"] = 0.5, [1, 2]
    rec["git"] = {{"head": OLD_HEAD if MODE == "freeze_oldhead" else head, "dirty": bool(g("status", "--porcelain"))}}
    if MODE == "freeze_tamper": rec["rows"][0]["predicted"] += 1e-18
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps(rec))
    sys.exit(3 if MODE == "freeze_exit" else 0)
sha = sys.argv[2]
if head != sha or g("status", "--porcelain"):
    sys.exit("refusing: HEAD or dirty")
if g("show", sha + ":fake/frozen/predictions.json") != Path(FROZEN_REF).read_bytes():
    sys.exit("frozen differs")
rec = json.loads(Path(RAW_REF).read_text())
rec["frozen_sha"], rec["wall_seconds"] = sha, 7.0
for m in rec["measurements"].values(): m["wall"] = 0.01
if MODE == "measure_tamper": rec["measurements"]["pair01_Y_off"]["eaten"] *= 1 + 2 ** -52
out = HERE / "results" / "raw.json"
out.parent.mkdir(exist_ok=True)
out.write_text(json.dumps(rec))
sys.exit(2 if MODE == "measure_exit" else 0)
'''


class Orchestration(Base):
    """replay_study end to end with a fake runner in a real temporary Git repository."""

    def run_mode(self, mode):
        root = self.tmp / "snap"
        refs = {k: ROOT / TH["dir"] / RF.GENERATED[k] for k in ("frozen", "raw")}
        for k, p in refs.items():
            q = root / "fake" / RF.GENERATED[k]
            q.parent.mkdir(parents=True, exist_ok=True)
            q.write_bytes(p.read_bytes())
        (root / "fake/run.py").write_text(FAKE.format(mode=mode, frozen=str(refs["frozen"]),
                                                      raw=str(refs["raw"]), old=TH["freeze_head"]))
        fake = dict(TH, dir="fake", runner="fake/run.py", tree=("fake/run.py",))
        buf = io.StringIO()
        with redirect_stdout(buf):
            RF.replay_study("fake", root=root, spec=fake)
        return list(RF.failures), buf.getvalue()

    def test_green_path(self):
        fails, out = self.run_mode("ok")
        self.assertEqual(fails, [], out)
        self.assertIn("PASS fake: measured record matches", out)

    def test_freeze_failures(self):
        for mode, want in (("freeze_nothing", "fake: freeze wrote predictions.json"),
                           ("freeze_exit", "fake: freeze exit 0"),
                           ("freeze_tamper", "fake: regenerated forecast matches"),
                           ("freeze_oldhead", "fake: regenerated forecast matches")):
            RF.failures.clear()
            fails, out = self.run_mode(mode)
            self.assertIn(want, fails, (mode, out))
            self.assertNotIn("measure", out.split(want)[-1], (mode, out))

    def test_measure_failures(self):
        for mode, want in (("measure_tamper", "fake: measured record matches"),
                           ("measure_exit", "fake: measure exit 0")):
            RF.failures.clear()
            fails, out = self.run_mode(mode)
            self.assertEqual(fails, [want], (mode, out))

    def test_stale_output_refused(self):
        tree = self.tmp / "t"
        tree.mkdir()
        (tree / "p.py").write_text("open('out.json', 'w').write('{}')\n")
        out = tree / "out.json"
        out.write_text("{}")
        self.assertIsNone(quiet(RF.produce, "stale", [sys.executable, "-B", "p.py"], tree, out))
        self.assertIn("stale: no stale output", RF.failures)


class Cli(Base):
    def test_usage(self):
        self.assertEqual(quiet(RF.main, ["bogus"]), 2)
        self.assertEqual(quiet(RF.main, ["--routed-reached"]), 2)
        self.assertEqual(RF.parse([]), ["threshold", "reached"])
        self.assertEqual(RF.parse(["reached"]), ["reached"])
        self.assertEqual(RF.parse(["reached", "threshold"]), ["threshold", "reached"])

    def test_help_subprocess(self):
        r = subprocess.run([sys.executable, "-B", str(HERE / "replay_flow.py"), "--help"],
                           capture_output=True, text=True, cwd=self.tmp)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("threshold", r.stdout)
        self.assertIn("reached", r.stdout)


class Archive(Base):
    ARCH = RF.load_runner(ROOT / RE["runner"]).ARCHIVE

    def test_routes(self):
        rev, pulse, dens = self.ARCH
        p = RF.archive_path(ROOT, self.ARCH, rev["commit"], f"{rev['root']}/records/51/control.npz")
        self.assertEqual(p, ROOT / RF.INPUTS / rev["root"] / "records/51/control.npz")
        p = RF.archive_path(ROOT, self.ARCH, pulse["commit"], f"{pulse['root']}/SHA256SUMS")
        self.assertEqual(p, ROOT / RF.INPUTS / pulse["root"] / "SHA256SUMS")
        p = RF.archive_path(ROOT, self.ARCH, dens["commit"], f"{dens['root']}/records/65/meta.json")
        self.assertEqual(p, ROOT / dens["root"] / "records/65/meta.json")
        for commit, path in ((rev["commit"], f"{rev['root']}/records/51/frames.npz"),
                             (rev["commit"], f"{rev['root']}/records/56/meta.json"),
                             (rev["commit"], f"{pulse['root']}/SHA256SUMS"),
                             (dens["commit"], f"{dens['root']}/records/61/../61/meta.json"),
                             ("HEAD", f"{rev['root']}/SHA256SUMS")):
            with self.assertRaises(LookupError, msg=path):
                RF.archive_path(ROOT, self.ARCH, commit, path)

    def test_absent_bundle_fails_closed(self):
        mod = RF.routed_runner(ROOT / RE["runner"], self.tmp)
        with self.assertRaisesRegex(RuntimeError, "bundled archive file missing"):
            mod.inventory(with_arrays=False)

    def mirror(self, dst: Path, edit=None):
        """Symlink every routed file of the real bundle into dst; edit one copy."""
        for g in self.ARCH:
            rels = ["SHA256SUMS"] + [f"records/{s}/{n}" for s in g["seeds"]
                                     for n in ("meta.json", f"{g['X']}.npz", f"{g['Y']}.npz")]
            for rel in rels:
                src = RF.archive_path(ROOT, self.ARCH, g["commit"], f"{g['root']}/{rel}")
                d = RF.archive_path(dst, self.ARCH, g["commit"], f"{g['root']}/{rel}")
                d.parent.mkdir(parents=True, exist_ok=True)
                if edit and edit[0] == f"{g['root']}/{rel}":
                    d.write_bytes(edit[1](src.read_bytes()))
                else:
                    d.symlink_to(src)

    @unittest.skipUnless(BUNDLE, NO_BUNDLE)
    def test_bundle_reproduces_the_frozen_archive_inventory(self):
        mod = RF.routed_runner(ROOT / RE["runner"], ROOT)
        inv, _ = mod.inventory(with_arrays=False)
        self.assertEqual(inv, ref(RE, "frozen")["archive"])
        self.assertTrue(all(mod.inventory_gates(inv).values()))

    @unittest.skipUnless(BUNDLE, NO_BUNDLE)
    def test_corrupt_bundle_fails(self):
        cases = [("pulse/results/modal-56-60/records/58/meta.json", lambda b: b + b" "),
                 ("reversal/results/modal-51-55/SHA256SUMS",
                  lambda b: b"\n".join(l for l in b.split(b"\n") if b"53/switch" not in l)),
                 ("density/results/modal-61-65/records/64/normal_on.npz",
                  lambda b: b[:-200] + bytes(x ^ 1 for x in b[-200:]))]
        for i, edit in enumerate(cases):
            bundle = self.tmp / f"b{i}"
            self.mirror(bundle, edit)
            mod = RF.routed_runner(ROOT / RE["runner"], bundle)
            try:
                inv, _ = mod.inventory(with_arrays=False)
            except Exception:
                continue  # unreadable archive: the runner fails closed
            self.assertFalse(mod.inventory_gates(inv)["all_archive_checks"], edit[0])
            self.assertNotEqual(inv, ref(RE, "frozen")["archive"])

    @unittest.skipUnless(BUNDLE, NO_BUNDLE)
    def test_routed_runner_subprocess(self):
        tree = self.tmp / "t"
        RF.build_tree(ROOT, RE, tree)
        cmd = [sys.executable, "-B", str(HERE / "replay_flow.py"), "--routed-reached",
               str(tree), str(ROOT), "--", "--inventory"]
        r = subprocess.run(cmd, cwd=tree, capture_output=True, text=True, env=RF.clean_env(),
                           timeout=120)
        self.assertEqual(r.returncode, 0, r.stderr[-800:])
        self.assertIn("'all_archive_checks': True", r.stdout)
        self.assertEqual(sum(ln.endswith(" True") for ln in r.stdout.splitlines()), 30, r.stdout)
        self.assertEqual(RF.git(tree, "status", "--porcelain"), "")
        cmd[cmd.index(str(ROOT))] = str(self.tmp / "empty")
        r = subprocess.run(cmd, cwd=tree, capture_output=True, text=True, env=RF.clean_env(),
                           timeout=120)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("bundled archive file missing", r.stderr)


class ThresholdTree(Base):
    def test_real_selector_runs_in_the_minimal_tree(self):
        """--select is geometry only (no engine); proves the copied tree imports cleanly."""
        tree = self.tmp / "t"
        RF.build_tree(ROOT, TH, tree)
        r = subprocess.run([sys.executable, "-B", TH["runner"], "--select"], cwd=tree,
                           capture_output=True, text=True, env=RF.clean_env(), timeout=140)
        self.assertEqual(r.returncode, 0, r.stderr[-800:])
        got = [tuple(map(int, ln.split()[1:3])) for ln in r.stdout.splitlines()[:12]]
        want = [(d["q"], d["p"]) for d in ref(TH, "frozen")["selection"]["pairs"]]
        self.assertEqual(got, want)
        self.assertEqual(RF.git(tree, "status", "--porcelain"), "")


if __name__ == "__main__":
    sys.exit(0 if unittest.main(exit=False).result.wasSuccessful() else 1)
