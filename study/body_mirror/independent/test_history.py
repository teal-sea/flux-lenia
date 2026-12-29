"""Commit order, clean tree and the command line, on throwaway repositories with invented records."""
import contextlib
import io
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import check  # noqa: E402
import synthetic as syn  # noqa: E402

S = syn.STUDY


class History(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="mirror-check-"))
        cls.world = syn.world()
        cls.r = r = syn.Repo(cls.tmp / "repo")
        r.source()
        r.freeze(cls.world[1])
        cls.raw_sha = r.measure(cls.world[2], cls.world[3])
        r.write(f"{S}/results/score.json", "{}")
        r.write(f"{S}/REPORT.md", "invented\n")
        cls.done = r.commit("report", S)
        cls.stub = {**cls.world[2], "rows": []}

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp)

    def tearDown(self):
        self.r.back(self.done)
        self.r.freeze_sha = syn.git(self.r.path, "log", "--format=%H", "-1", "--", syn.FROZEN)

    def failures(self):
        bad = check.Failures()
        docs = [json.loads((self.r.path / p).read_text()) for p in (syn.FROZEN, syn.RAW)]
        self.info = check.check_history(check.Git(self.r.path), *docs, bad)
        return bad

    def rejects(self, name):
        got = self.failures()
        self.assertIn(name, got, dict(got))

    def cli(self, out, load=None):
        text = io.StringIO()
        with contextlib.redirect_stdout(text), contextlib.redirect_stderr(text):
            code = check.main(["--repo", str(self.r.path), "--out", str(out)],
                              **({"load": load} if load else {}))
        return code, text.getvalue()

    def small(self, change=None):
        """Restart after the freeze with a tiny outcome commit (history checks only)."""
        self.r.back(self.r.freeze_sha)
        if change:
            change()
        return self.r.measure(self.stub, {k: v[:1, :1, :1] for k, v in self.world[3].items()})

    def test_good_history(self):
        self.assertEqual(self.failures(), {})
        self.assertEqual(self.info["raw_commit"], self.raw_sha)
        self.assertTrue(self.info["raw_commit_directly_after_freeze"])

    def test_command_line_accepts_valid_and_never_overwrites(self):
        out = self.tmp / "ok.json"
        code, text = self.cli(out, lambda git: self.world[0])
        self.assertEqual(code, 0, text)
        doc = json.loads(out.read_text())
        self.assertTrue(doc["valid"])
        self.assertEqual((doc["rows"], doc["score"]["primary"]["count"]), (510, 15))
        self.assertEqual(self.cli(out)[0], 2)

    def test_real_inputs_with_invented_records_are_invalid(self):
        out = self.tmp / "no.json"
        code, text = self.cli(out)
        self.assertEqual(code, 1, text)
        doc = json.loads(out.read_text())
        self.assertNotIn("score", doc)
        for name in ("raw_identity", "raw_cue_digest", "calibration", "meal_reconstruction"):
            self.assertIn(name, doc["failures"])
        self.assertNotIn("malformed", doc["failures"])

    def test_untracked_and_changed_files(self):
        self.r.write("stray.txt", "x")
        self.rejects("worktree")
        self.r.back(self.done)
        self.r.write(f"{S}/REPORT.md", "edited\n")
        self.rejects("worktree")

    def test_outcome_rewritten(self):
        self.r.write(syn.RAW, (self.r.path / syn.RAW).read_text() + "\n")
        self.r.commit("touch up", syn.RAW)
        self.rejects("raw_history")

    def test_arrival_rewritten(self):
        self.r.write(f"{S}/results/arrivals/51X.npy", b"new")
        self.r.commit("touch up", S)
        self.rejects("arrivals_history")

    def test_forecast_rewritten(self):
        self.r.write(syn.FROZEN, (self.r.path / syn.FROZEN).read_text() + "\n")
        self.r.commit("touch up", syn.FROZEN)
        self.rejects("predictions_history")

    def test_missing_and_extra_arrival_files(self):
        syn.git(self.r.path, "rm", "-q", f"{S}/results/arrivals/60Y.npy")
        self.r.write(f"{S}/results/arrivals/60Y-copy.npy", b"x")
        self.r.commit("rename", S)
        self.rejects("arrivals_history")

    def test_source_changed_between_freeze_and_outcome(self):
        def change():
            self.r.write(f"{S}/run_mirror.py", "# other\n")
            self.r.commit("late edit", S)
        self.small(change)
        self.rejects("source_frozen")

    def test_new_module_with_the_outcome(self):
        self.small(lambda: self.r.write(f"{S}/results/helper.py", "x = 1\n"))
        self.rejects("source_frozen")

    def test_engine_changed(self):
        def change():
            self.r.write("engine/nutrient.py", "# other\n")
            self.r.commit("engine", "engine/nutrient.py")
        self.small(change)
        self.rejects("published_tree")

    def test_score_or_report_with_the_outcome(self):
        self.small(lambda: self.r.write(f"{S}/results/score.json", "{}"))
        self.rejects("outcome_commit_alone")

    def test_forecast_committed_with_other_files(self):
        self.r.back(self.r.source_sha)
        self.r.write(f"{S}/PROTOCOL.md", "changed late\n")
        self.r.write(syn.FROZEN, json.dumps({**self.stub, "protocol_commit": self.r.source_sha}))
        self.r.freeze_sha = self.r.commit("freeze and edit", S)
        self.r.measure(self.stub, {})
        self.rejects("freeze_commit_alone")

    def test_wrong_freeze_id_or_protocol_id(self):
        for freeze in (self.r.source_sha, "f" * 40, self.r.freeze_sha[:12], None):
            self.r.back(self.r.freeze_sha)
            self.r.measure(self.stub, {}, freeze_commit=freeze)
            self.rejects("freeze_commit")
            self.r.back(self.done)
        self.r.back(self.r.source_sha)
        self.r.write(syn.FROZEN, json.dumps({**self.stub, "protocol_commit": syn.BASE}))
        self.r.freeze_sha = self.r.commit("freeze", syn.FROZEN)
        self.r.measure(self.stub, {})
        self.rejects("protocol_commit")

    def test_predictions_digest(self):
        self.r.back(self.r.freeze_sha)
        self.r.measure(self.stub, {}, predictions_sha256="0" * 64)
        self.rejects("predictions_digest")

    def test_merge_and_later_verification_files_are_fine(self):
        syn.git(self.r.path, "checkout", "-q", "-b", "side", syn.BASE)
        self.r.write(f"{S}/independent/check.py", "# invented\n")
        self.r.commit("checker", S)
        syn.git(self.r.path, "checkout", "-q", "work")
        syn.git(self.r.path, "merge", "-q", "--no-ff", "-m", "merge", "side")
        self.r.write(f"{S}/verification/README.md", "x\n")
        self.r.commit("notes", S)
        self.assertEqual(self.failures(), {})


class Inputs(unittest.TestCase):
    def test_published_panel(self):
        st = check.load_inputs(check.Git(syn.ROOT))
        self.assertEqual(sorted(st), [(s, x) for s in syn.SEEDS for x in "XY"])
        a = st[51, "X"]
        self.assertEqual(a["state"], "741616d70bb6f3069bb46fb73dcc96a1b8dd927ecab038c1f493124ea400ad1b")
        self.assertEqual(syn.dig(a["F"]), "a911ca6cab94630f179c3304aa1ba1b990ec77388234410e369284999376aad2")
        self.assertEqual(a["prior"]["mean"], 0.005288344351954645)
        self.assertEqual(set(a["prior_motion"]), {"H", "mean", "blind"})


if __name__ == "__main__":
    unittest.main()
