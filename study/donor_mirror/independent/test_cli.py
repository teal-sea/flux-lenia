"""The real command line, as a separate process, on throwaway repositories.

Bodies, food, donors and the blind row are the published ones, because the command reads them at the
pinned base. All other movements and meals are invented, so no number here is a result.
"""
import copy
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import check  # noqa: E402
import synthetic as syn  # noqa: E402

OUT = ("arrival_sha256", "fraction", "eaten", "packing", "overlap", "mass_drift")


def earlier_blind(seed, side):
    return check.np.load(syn.ROOT / f"study/body_mirror/results/arrivals/{seed}{side}.npy")[16]


def plain_rule(rows, prior, side):
    """The registered count, written out again from the raw rows."""
    q = {(r["seed"], r["donor"], r["arm"]): r["fraction"] for r in rows if r["side"] == side}
    wins = {}
    for s in syn.SEEDS:
        wins[s] = 0
        for d in syn.MATES[s]:
            h, mean, still = q[s, d, "H"], q[s, d, "mean"], q[s, None, "blind"]
            avg = sum(q[s, d, m] for m in "NESW") / 4
            wins[s] += (h - avg > 1e-6 and h - mean > 1e-6 and h - still > 1e-6
                        and h - prior[s, side]["real_H"]["fraction"] >= -1e-6 and avg - mean <= 1e-6)
    return wins


class CommandLine(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="donor-cli-"))
        cls.n = 0
        states = check.load_inputs(check.Git(syn.ROOT))
        # Three recipients get two donors that do not help, so counts differ between recipients.
        weak = lambda s, x, d: {"H": -.3} if s in (53, 58, 61) and syn.MATES[s].index(d) < 2 else {}  # noqa: E731
        cls.states, cls.f, cls.r, cls.a = syn.world(states, weak, earlier_blind)
        cls.repo = r = syn.Repo(cls.tmp / "repo")
        r.source()
        r.freeze(cls.f)
        cls.first = r.freeze_sha
        r.measure(cls.r, cls.a)
        r.write(f"{syn.STUDY}/results/score.json", "{}")
        r.write(f"{syn.STUDY}/REPORT.md", "invented\n")
        cls.done = r.commit("report", syn.STUDY)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp)

    def tearDown(self):
        self.repo.back(self.done)
        self.repo.freeze_sha = self.first

    def cli(self, out=None):
        type(self).n += 1
        out = out or self.tmp / f"out{self.n}.json"
        p = subprocess.run([sys.executable, "-B", str(syn.HERE / "check.py"), "--repo", str(self.repo.path),
                            "--out", str(out)], capture_output=True, text=True, cwd=self.tmp)
        return p, out

    def invalid(self, *names, only=False):
        p, out = self.cli()
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        doc = json.loads(out.read_text())
        self.assertFalse(doc["valid"])
        self.assertNotIn("score", doc)
        self.assertNotIn("malformed", doc["failures"])
        (self.assertEqual if only else self.assertLessEqual)(set(names), set(doc["failures"]))
        print("\n   ", p.stdout.strip()[:300])
        return doc["failures"]

    def redo(self, f, r, a):
        self.repo.back(self.repo.source_sha)
        self.repo.freeze(f)
        self.repo.measure(r, a)

    def test_valid_evidence_is_accepted_and_scored(self):
        p, out = self.cli()
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        print("\n   ", p.stdout.strip())
        doc = json.loads(out.read_text())
        self.assertTrue(doc["valid"] and doc["rebuilt_meals_give_the_same_decisions"])
        self.assertEqual((doc["rows"], doc["failures"]), (750, {}))
        prior = {k: v["prior"] for k, v in self.states.items()}
        for side in "XY":
            want = plain_rule(self.r["rows"], prior, side)
            self.assertEqual(doc["score"]["sides"][side]["counts"], {str(s): n for s, n in want.items()})
            self.assertEqual(doc["score"]["sides"][side]["robust"]["count"], sum(n >= 3 for n in want.values()))
        self.assertEqual({s: doc["score"]["sides"]["Y"]["counts"][s] < 3 for s in ("53", "58", "61")},
                         {"53": True, "58": True, "61": True})
        # the earlier decisions, rebuilt from the published raw rows
        old = doc["score"]["sides"]["Y"]["earlier"]
        self.assertEqual((old["own_values"]["count"], old["fixed_ladder"]["count"]), (13, 10))
        self.assertEqual([s for s in old["own_values"]["seeds"] if s not in old["fixed_ladder"]["seeds"]], [51, 52, 54])
        before = out.read_bytes()
        self.assertEqual(self.cli(out)[0].returncode, 2)          # never overwrites
        self.assertEqual(out.read_bytes(), before)
        self.assertEqual(self.cli(self.repo.path / "x.json")[0].returncode, 2)

    def test_normalized_donor_cue_in_every_file_is_rejected(self):
        f, r = copy.deepcopy(self.f), copy.deepcopy(self.r)
        for doc in (f, r):
            for q in doc["rows"]:
                if q["donor"] is not None:
                    st, food = self.states[q["seed"], q["side"]], self.states[q["donor"], q["side"]]["F"]
                    if (q["seed"], q["side"]) == (59, "Y"):
                        scaled = food * (float(st["F"].sum()) / float(food.sum()))
                        q["cue_sha256"] = syn.dig(syn.fast_cue(st["a"], scaled, q["arm"]))
        self.redo(f, r, self.a)
        bad = self.invalid("frozen_cue_digest", "raw_cue_digest", only=True)
        self.assertEqual(bad["raw_cue_digest"]["count"], 24)
        self.assertIn("scaled to recipient total", bad["raw_cue_digest"]["examples"][0])

    def test_whole_outcomes_of_two_donors_exchanged_after_the_freeze(self):
        r, a = copy.deepcopy(self.r), dict(self.a)
        i, j = check.SLOTS[62].index((61, "H")), check.SLOTS[62].index((65, "H"))
        turned = list(range(25))
        turned[i], turned[j] = j, i
        a[62, "Y"] = a[62, "Y"][turned]
        p, q = (next(x for x in r["rows"] if (x["seed"], x["side"], x["donor"], x["arm"]) == (62, "Y", d, "H"))
                for d in (61, 65))
        for n in OUT:
            p[n], q[n] = q[n], p[n]
        self.repo.back(self.first)
        self.repo.measure(r, a)
        self.assertEqual(self.invalid("forecast_arrival_identity", only=True)["forecast_arrival_identity"]["count"], 2)

    def test_other_history_as_donor_in_every_file_is_rejected(self):
        f, r = copy.deepcopy(self.f), copy.deepcopy(self.r)
        for doc in (f, r):
            for q in doc["rows"]:
                if (q["seed"], q["side"], q["donor"]) == (51, "Y", 54):
                    food = self.states[54, "X"]["F"]
                    q["donor_food_sha256"] = syn.dig(food)
                    q["cue_sha256"] = syn.dig(syn.fast_cue(self.states[51, "Y"]["a"], food, q["arm"]))
        self.redo(f, r, self.a)
        bad = self.invalid("raw_donor_food", "raw_cue_digest", "frozen_donor_food", "frozen_cue_digest", only=True)
        self.assertIn("donor 54X", bad["raw_cue_digest"]["examples"][0])

    def test_arrival_file_digest_and_raised_fraction(self):
        r = copy.deepcopy(self.r)
        r["rows"][-2]["fraction"] += 1e-9
        self.repo.back(self.first)
        listed = {f"{s}{x}.npy": "0" * 64 for s, x in self.a}
        self.repo.measure(r, self.a, arrival_files_sha256=listed)
        self.assertEqual(self.invalid("arrival_files", "meal_reconstruction")["arrival_files"]["count"], 30)


class Inputs(unittest.TestCase):
    def test_published_panel(self):
        st = check.load_inputs(check.Git(syn.ROOT))
        self.assertEqual(sorted(st), [(s, x) for s in syn.SEEDS for x in "XY"])
        self.assertEqual(syn.dig(st[51, "X"]["F"]), "a911ca6cab94630f179c3304aa1ba1b990ec77388234410e369284999376aad2")
        for (s, x), v in st.items():                  # the earlier blind row and its stored density belong together
            self.assertEqual(syn.dig(earlier_blind(s, x)), v["prior"]["blind"]["arrival_sha256"])
            self.assertEqual(np.unique(v["a"]).size, 16384)


if __name__ == "__main__":
    unittest.main()
