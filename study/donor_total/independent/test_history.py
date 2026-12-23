"""Commit order and clean tree, on throwaway repositories with stub records."""
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import check  # noqa: E402
import synthetic as syn  # noqa: E402

S = syn.STUDY
STUB = {"rows": [], "gates": {"invented": True}}
TINY = {(s, x): np.full((1, 1, 1), s + (x == "Y") / 2) for s in syn.SEEDS for x in "XY"}


class History(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="total-history-"))
        cls.r = r = syn.Repo(cls.tmp / "repo")
        r.source()
        r.freeze(STUB)
        cls.first = r.freeze_sha
        cls.raw_sha = r.measure(STUB, TINY)
        r.write(f"{S}/results/score.json", "{}")
        r.write(f"{S}/REPORT.md", "invented\n")
        cls.done = r.commit("report", S)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp)

    def tearDown(self):
        self.r.back(self.done)
        self.r.freeze_sha = self.first

    def failures(self):
        bad = check.Failures()
        docs = [json.loads((self.r.path / p).read_text()) for p in (syn.FROZEN, syn.RAW)]
        self.info = check.check_history(check.Git(self.r.path), *docs, bad)
        return bad

    def rejects(self, name):
        got = self.failures()
        self.assertIn(name, got, dict(got))

    def again(self, change=None, arrivals=TINY, **fields):
        """Restart after the freeze, optionally with an edit, then commit outcomes."""
        self.r.back(self.first)
        if change:
            change()
        return self.r.measure(STUB, arrivals, **fields)

    def test_good_history_with_and_without_the_report(self):
        self.assertEqual(self.failures(), {})
        self.assertEqual((self.info["raw_commit"], self.info["freeze_commit"]), (self.raw_sha, self.first))
        self.r.back(self.raw_sha)
        self.assertEqual(self.failures(), {})

    def test_untracked_and_changed_files(self):
        self.r.write("stray.txt", "x")
        self.rejects("worktree")
        self.r.back(self.done)
        self.r.write(f"{S}/REPORT.md", "edited\n")
        self.rejects("worktree")

    def test_records_rewritten_later(self):
        for path, name in ((syn.RAW, "raw_history"), (syn.FROZEN, "predictions_history"),
                           (f"{S}/results/arrivals/51X.npy", "arrivals_history")):
            self.r.back(self.done)
            self.r.write(path, (self.r.path / path).read_bytes() + b"\n")
            self.r.commit("touch up", path)
            self.rejects(name)

    def test_missing_arrival_file(self):
        self.again(arrivals={k: v for k, v in TINY.items() if k != (60, "Y")})
        self.rejects("outcome_commit_alone")
        self.rejects("arrivals_history")

    def test_anything_else_with_the_outcome(self):
        for path in (f"{S}/results/score.json", f"{S}/REPORT.md", f"{S}/results/helper.py"):
            self.again(lambda: self.r.write(path, "{}"))
            syn.git(self.r.path, "add", "--sparse", "-A")
            syn.git(self.r.path, "commit", "-q", "--amend", "--no-edit")
            self.rejects("outcome_commit_alone")

    def test_commit_between_freeze_and_outcome(self):
        def change():
            self.r.write(f"{S}/run_total.py", "# other\n")
            self.r.commit("late edit", S)
        self.again(change)
        self.rejects("commit_order")

    def test_published_files_changed(self):
        self.r.write("engine/nutrient.py", "# other\n")
        self.r.commit("engine", "engine/nutrient.py")
        self.rejects("published_tree")
        self.r.back(self.done)
        self.r.write("README.md", "new index line\n")
        self.r.commit("index", "README.md")
        self.assertEqual(self.failures(), {})
        self.assertEqual(self.info["index_pages_changed"], ["README.md"])

    def test_forecast_committed_with_other_files(self):
        self.r.back(self.r.source_sha)
        self.r.write(f"{S}/PROTOCOL.md", "changed late\n")
        self.r.write(syn.FROZEN, json.dumps({**STUB, "protocol_commit": self.r.source_sha}))
        self.r.freeze_sha = self.r.commit("freeze and edit", S)
        self.r.measure(STUB, TINY)
        self.rejects("freeze_commit_alone")

    def test_source_missing_before_the_forecast(self):
        self.r.back(self.r.source_sha)
        syn.git(self.r.path, "rm", "-q", f"{S}/score.py")          # then the forecast comes anyway
        early = self.r.commit("drop scorer", S)
        self.r.write(syn.FROZEN, json.dumps({**STUB, "protocol_commit": early}))
        self.r.freeze_sha = self.r.commit("freeze", syn.FROZEN)
        self.r.measure(STUB, TINY)
        self.rejects("source_before_forecasts")

    def test_registered_source_edited_after_the_forecast(self):
        for path in ("score.py", "PROTOCOL.md", "run_total.py", "test_total.py"):
            self.r.back(self.done)
            self.r.write(f"{S}/{path}", "# changed after the outcome\n")
            self.r.commit("edit", S)
            self.rejects("registered_source_edited")
        self.r.back(self.done)
        syn.git(self.r.path, "rm", "-q", f"{S}/score.py")
        self.r.commit("drop", S)
        self.rejects("registered_source_edited")

    def test_earlier_studies_are_left_alone(self):
        for study in ("body_mirror", "donor_mirror", "scaled_donor"):
            self.r.back(self.done)
            syn.git(self.r.path, "sparse-checkout", "set", S, f"study/{study}/frozen")
            old = f"study/{study}/frozen/predictions.json"
            self.r.write(old, (self.r.path / old).read_bytes() + b"\n")
            self.r.commit("touch an earlier study", old)
            self.rejects("published_tree")
        syn.git(self.r.path, "sparse-checkout", "set", S)

    def test_runtime_and_shared_source_hashes_match_the_scaled_donor_study(self):
        old = check.strict_json(check.Git(syn.ROOT).blob(syn.BASE, "study/scaled_donor/results/raw.json"))["provenance"]
        engine = {"engine/nutrient.py": "e43c4efdd7ca2fa6bcb8b35ce43a170b682788ca107dde9379338901a6612cef"}
        git = check.Git(self.r.path)

        def go(frozen, raw):
            bad = check.Failures()
            return check.check_runtime(git, frozen, raw, bad), bad
        info, bad = go({"provenance": old, "source_sha256": engine}, {"provenance": old})
        self.assertEqual(bad, {})
        self.assertEqual(info["raw"]["same_as_scaled_donor"], True)
        self.assertEqual(go({}, {})[1], {})                       # absent: said so, not invented
        self.assertEqual(go({}, {})[0]["raw"]["same_as_scaled_donor"], None)
        self.assertIn("runtime_differs", go({}, {"provenance": {**old, "jax": "0.12.0"}})[1])
        more = {**old, "env": {**old["env"], "MKL_NUM_THREADS": "1"}}
        self.assertEqual(go({}, {"provenance": more})[1], {})
        changed = {**old, "env": {**old["env"], "XLA_FLAGS": "--x"}}
        self.assertIn("runtime_differs", go({}, {"provenance": changed})[1])
        self.assertIn("source_digest", go({"source_sha256": {"engine/nutrient.py": "0" * 64}}, {})[1])

    def test_wrong_ids_and_digest(self):
        for wrong in (self.r.source_sha, "f" * 40, self.first[:12], None):
            self.again(freeze_commit=wrong)
            self.rejects("freeze_commit")
        self.again(predictions_sha256="0" * 64)
        self.rejects("predictions_digest")
        self.r.back(self.r.source_sha)
        self.r.write(syn.FROZEN, json.dumps({**STUB, "protocol_commit": syn.BASE}))
        self.r.freeze_sha = self.r.commit("freeze", syn.FROZEN)
        self.r.measure(STUB, TINY)
        self.rejects("protocol_commit")

    def test_merged_checker_and_later_verification_files_are_fine(self):
        syn.git(self.r.path, "checkout", "-q", "-b", "side", syn.BASE)
        self.r.write(f"{S}/independent/check.py", "# invented\n")
        self.r.commit("checker", S)
        syn.git(self.r.path, "checkout", "-q", "work")
        syn.git(self.r.path, "merge", "-q", "--no-ff", "-m", "merge", "side")
        self.r.write(f"{S}/verification/README.md", "x\n")
        self.r.commit("notes", S)
        self.assertEqual(self.failures(), {})


if __name__ == "__main__":
    unittest.main()
