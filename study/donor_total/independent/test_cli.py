"""The real command line, as a separate process, on throwaway repositories.

Bodies, food, donors, the blind row and all earlier rows are the recorded ones, because the command
reads them at the pinned base. All new movements and meals are invented, so no number here is a result.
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
SIX = [[51, 53], [52, 55], [54, 55], [57, 56], [58, 56], [60, 56]]


def earlier_blind(seed, side):
    return check.np.load(syn.ROOT / f"study/body_mirror/results/arrivals/{seed}{side}.npy")[16]


def plain_rule(get, true) -> bool:
    """The registered rule for one pair, written out again. get(arm) and true are raw fractions."""
    h, mean, avg = get("H"), get("mean"), sum(get(m) for m in "NESW") / 4
    return h - avg > 1e-6 and h - mean > 1e-6 and h - get("blind") > 1e-6 and h - true >= -1e-6 and avg - mean <= 1e-6


def plain_table(states, rows) -> dict:
    """{(cell, side, recipient, donor): pass} from raw rows only."""
    new, out = {(r["seed"], r["side"], r["donor"], r["arm"]): r["fraction"] for r in rows}, {}
    for (s, x), st in states.items():
        for d in syn.MATES[s]:
            get = {"OO": lambda m: st["OO"][m if m == "blind" else f"hist_{m}"]["fraction"],  # noqa: B023
                   "OD": lambda m: new[s, x, None if m == "blind" else d, m],  # noqa: B023
                   "DD": lambda m: st["DD"][None if m == "blind" else d, m]["fraction"],  # noqa: B023
                   "DO": lambda m: st["DO"][None if m == "blind" else d, m]["fraction"]}  # noqa: B023
            out |= {(c, x, s, d): plain_rule(g, st["OO"]["real_H"]["fraction"]) for c, g in get.items()}
    return out


class Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="total-cli-"))
        cls.n = 0
        states = check.load_inputs(check.Git(syn.ROOT))
        # Every invented new pair passes except five targets and two others, which move away from food.
        weak = lambda s, x, d: {"H": -.3} if [s, d] in SIX[:5] + [[57, 58], [63, 61]] else {}  # noqa: E731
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

    def redo(self, change):
        """change(row, own state) edits the matching rows of both files before the freeze."""
        f, r = copy.deepcopy(self.f), copy.deepcopy(self.r)
        for doc in (f, r):
            for q in doc["rows"]:
                if q["donor"] is not None:
                    change(q, self.states[q["seed"], q["side"]])
        self.repo.back(self.repo.source_sha)
        self.repo.freeze(f)
        self.repo.measure(r, self.a)


class Valid(Base):
    def test_valid_evidence_is_accepted_and_scored(self):
        p, out = self.cli()
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        print("\n   ", p.stdout.strip())
        doc = json.loads(out.read_text())
        self.assertTrue(doc["valid"] and doc["rebuilt_meals_give_the_same_decisions"])
        self.assertEqual((doc["rows"], doc["failures"], doc["aliases_to_investigate"]), (750, {}, 0))
        want, s = plain_table(self.states, self.r["rows"]), doc["score"]
        for x in "XY":
            got = {(c, x, *map(int, k.split("<-"))): q["pass"] for k, v in s["sides"][x]["per_pair"].items()
                   for c, q in v["cells"].items()}
            self.assertEqual(got, {k: v for k, v in want.items() if k[1] == x})
        # what is on record for the three earlier cells, from raw rows by the rule written here
        y = {c: [[a, b] for (n, x, a, b), ok in want.items() if n == c and x == "Y" and ok] for c in ("OO", "DD", "DO")}
        self.assertEqual([len(v) for v in y.values()], [52, 41, 47])
        self.assertEqual([k for k in y["DO"] if k not in y["DD"]], SIX)
        self.assertEqual(sum(ok for (n, x, *_), ok in want.items() if x == "X" and n != "OD"), 0)
        lost = [k for k in y["OO"] if not want["OD", "Y", *k]]
        self.assertEqual(s["sides"]["Y"]["transitions"]["all"]["pairs_lost"], lost)
        self.assertEqual((s["primary"]["lost"], s["primary"]["answer"]), (sum(k in SIX for k in lost), "partial recurrence"))
        self.assertEqual(s["specificity"]["pairs_lost"], [k for k in lost if k not in SIX])
        self.assertLessEqual({(57, 58), (63, 61)}, {tuple(k) for k in lost})
        st, e = self.states[57, "Y"], s["sides"]["Y"]["per_pair"]["57<-56"]["effects"]["fraction"]["H"]
        new = next(r["fraction"] for r in self.r["rows"] if (r["seed"], r["side"], r["donor"], r["arm"]) == (57, "Y", 56, "H"))
        self.assertEqual(e["D_own"], st["OO"]["hist_H"]["fraction"] - new)
        self.assertEqual(e["D_donor"], st["DO"][56, "H"]["fraction"] - st["DD"][56, "H"]["fraction"])
        self.assertEqual(e["interaction"], e["D_own"] - e["D_donor"])
        before = out.read_bytes()
        self.assertEqual(self.cli(out)[0].returncode, 2)          # never overwrites
        self.assertEqual(out.read_bytes(), before)
        self.assertEqual(self.cli(self.repo.path / "x.json")[0].returncode, 2)


class TamperedCues(Base):
    def test_reciprocal_direction_in_every_file(self):
        def change(q, st):
            if (q["seed"], q["side"]) == (59, "Y"):
                k = st["DO"][q["donor"], "H"]["scale"]             # recipient over donor: the previous study's factor
                q.update(scale=k, cue_sha256=syn.dig(syn.fast_cue(st["a"], st["F"], q["arm"], k)))
        self.redo(change)
        bad = self.invalid("frozen_cue_digest", "raw_cue_digest", "frozen_scale", "raw_scale", only=True)
        self.assertEqual(bad["raw_scale"]["count"], 24)
        self.assertIn("scaled the wrong way round", bad["raw_cue_digest"]["examples"][0])

    def test_previous_study_rows_passed_off_as_new(self):
        def change(q, st):
            if (q["seed"], q["side"], q["donor"]) == (57, "Y", 56):
                old = st["DO"][56, q["arm"]]
                q.update({n: old[n] for n in ("scale", "cue_sha256", "unscaled_cue_sha256", "features_sha256", "displacement_sha256")})
        self.redo(change)
        bad = self.invalid("raw_cue_digest", "raw_scale", "raw_unscaled_cue", "frozen_cue_digest", "frozen_scale",
                           "frozen_unscaled_cue", only=True)
        self.assertIn("DO, donor values at own total", bad["raw_cue_digest"]["examples"][0])

    def test_own_total_motion_under_the_new_labels(self):
        def change(q, st):
            if (q["seed"], q["side"], q["donor"]) == (57, "Y", 56):
                old = st["OO"][f"hist_{q['arm']}"]
                q.update(features_sha256=old["features_sha256"], displacement_sha256=old["displacement_sha256"])
        self.redo(change)
        self.assertIn("OO", self.invalid("motion_of_another_cell", only=True)["motion_of_another_cell"]["examples"][0])

    def test_rounded_reciprocal_is_rejected_when_its_bits_differ(self):
        n = [0]

        def change(q, st):
            k = 1 / st["DO"][q["donor"], "H"]["scale"]
            n[0] += k != q["scale"]
            q["scale"] = k
        self.redo(change)
        self.assertGreater(n[0], 0)
        self.assertEqual(self.invalid("frozen_scale", "raw_scale", only=True)["raw_scale"]["count"], n[0] / 2)


class TamperedOutcomes(Base):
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
        self.assertEqual({tuple(len(v[c]) for c in ("OO", "DD", "DO")) for v in st.values()}, {(17, 25, 25)})
        for (s, x), v in st.items():
            self.assertEqual({syn.dig(earlier_blind(s, x))}, {v[c][k]["arrival_sha256"] for c, k in
                                                             (("OO", "blind"), ("DD", (None, "blind")), ("DO", (None, "blind")))})
            self.assertEqual(np.unique(v["a"]).size, 16384)


if __name__ == "__main__":
    unittest.main()
