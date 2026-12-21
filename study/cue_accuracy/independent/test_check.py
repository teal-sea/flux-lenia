"""Synthetic challenge suite. Run: python -B -m unittest discover -s study/cue_accuracy/independent -p 'test_*.py' -v"""
from __future__ import annotations

import copy
import hashlib
import io
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import check  # noqa: E402
import synthetic as syn  # noqa: E402

_STATES = None


def states():
    global _STATES
    if _STATES is None:
        _STATES = check.load_published(check.Git(syn.ROOT))["states"]
    return _STATES


def pick(rows, seed, side, source, food, cue):
    return next(r for r in rows if (r["seed"], r["side"], r["source"], r["food"], r["cue"])
                == (seed, side, source, food, cue))


class Records(unittest.TestCase):
    """Row identity, types, numbers and technical limits, without Git."""

    def setUp(self):
        self.frozen, self.raw = syn.make(states())

    def failures(self):
        f = check.strict_json(syn.dump(self.frozen).encode())
        r = check.strict_json(syn.dump(self.raw).encode())
        return check.check_records(f, r, states())[1]

    def rejects(self, word):
        got = self.failures()
        self.assertTrue(any(word in name for name in got), f"expected {word}, got {got}")

    def row(self, *key, rows=None):
        return pick((rows or self.raw)["rows"], *key)

    def test_valid_records_accepted(self):
        self.assertEqual(self.failures(), {})

    def test_missing_row(self):
        self.raw["rows"].pop(700)
        self.rejects("raw_coverage")

    def test_missing_forecast_row(self):
        self.frozen["rows"].pop()
        self.rejects("frozen_coverage")

    def test_duplicate_row_replacing_another(self):
        self.raw["rows"][5] = copy.deepcopy(self.raw["rows"][6])
        self.rejects("raw_coverage")

    def test_unregistered_cell(self):
        self.raw["rows"][0]["food"] = "N"
        self.rejects("raw_coverage")

    def test_identity_types(self):
        for value in (51.0, True, "51", None):
            with self.subTest(seed=value):
                self.setUp()
                self.raw["rows"][0]["seed"] = value
                self.rejects("raw_schema")

    def test_unhashable_identity(self):
        self.raw["rows"][0]["cue"] = ["H"]
        self.rejects("raw_schema")

    def test_missing_number_field(self):
        for name in ("fraction", "packing", "overlap", "mass_drift", "food_total", "eaten"):
            with self.subTest(name):
                self.setUp()
                del self.raw["rows"][3][name]
                self.rejects("raw_schema")

    def test_number_types(self):
        for value in (True, "0.1", None, [0.1], 10 ** 400):
            with self.subTest(str(value)[:8]):
                self.setUp()
                self.raw["rows"][3]["fraction"] = value
                self.rejects("raw_schema")

    def test_bad_forecast_number(self):
        self.frozen["rows"][3]["pred"] = False
        self.rejects("frozen_schema")

    def test_nonfinite_and_duplicate_json_keys(self):
        for text in (b'{"rows": NaN}', b'{"rows": Infinity}', b'{"rows": 1e999}',
                     b'{"rows": [], "rows": []}', b'\xff', b'[1]', b'{'):
            with self.subTest(text), self.assertRaises(check.Malformed):
                check.strict_json(text)

    def test_deeply_nested_json_is_malformed(self):
        with self.assertRaises(check.Malformed):
            check.strict_json(b'{"a":' + b"[" * 200000)

    def test_rows_not_a_list(self):
        self.raw["rows"] = {"0": self.raw["rows"][0]}
        self.rejects("raw_schema")

    def test_state_from_other_side(self):
        self.row(56, "X", "own", "N", "E")["state_sha256"] = states()[56, "Y"]["state"]
        self.rejects("raw_state_digest")

    def test_donor_swap_own_for_foreign(self):
        self.row(56, "X", "own", "N", "E")["food_sha256"] = states()[56, "X"]["food"]["foreign", "N"]
        self.rejects("raw_food_digest")

    def test_edible_position_swap_in_forecast(self):
        self.row(60, "Y", "foreign", "S", "S", rows=self.frozen)["food_sha256"] = \
            states()[60, "Y"]["food"]["foreign", "N"]
        self.rejects("frozen_food_digest")

    def test_wrong_food_total(self):
        r = self.row(60, "Y", "foreign", "S", "S")
        r["food_total"] *= 1.001
        r["eaten"] *= 1.001
        self.rejects("food_total")

    def test_fraction_not_eaten_over_total(self):
        self.row(60, "Y", "foreign", "S", "S")["eaten"] *= 1.001
        self.rejects("eaten_ratio")

    def test_decomposition_error(self):
        self.row(60, "Y", "foreign", "S", "S")["overlap"] += 2e-12
        self.rejects("decomposition")

    def test_mass_limit_is_strict(self):
        self.row(60, "Y", "foreign", "S", "S")["mass_drift"] = 1e-12
        self.rejects("mass_drift")

    def test_negative_mass_drift(self):
        self.row(60, "Y", "foreign", "S", "S")["mass_drift"] = -1e-16
        self.rejects("mass_drift")

    def test_fraction_out_of_range(self):
        r = self.row(60, "Y", "foreign", "S", "S")
        r["overlap"] += 1.0
        r["fraction"] += 1.0
        r["eaten"] = r["fraction"] * r["food_total"]
        self.rejects("fraction_range")

    def test_native_true_and_blind_must_match_published(self):
        for cue in ("H", "blind"):
            with self.subTest(cue):
                self.setUp()
                r = self.row(63, "Y", "home", "H", cue)
                r["overlap"] += 1e-11
                r["fraction"] += 1e-11
                r["eaten"] = r["fraction"] * r["food_total"]
                self.rejects("native_equivalence")

    def test_native_forecast_must_match_published(self):
        self.row(63, "Y", "home", "H", "H", rows=self.frozen)["pred"] += 1e-9
        self.rejects("native_forecast")

    def test_blind_forecast_must_be_zero(self):
        self.row(63, "Y", "own", "N", "blind", rows=self.frozen)["pred"] = 1e-300
        self.rejects("blind_forecast")

    def test_forecast_containing_outcome(self):
        self.frozen["rows"][9]["eaten"] = 1.0
        self.rejects("forecast_has_outcome")

    def shift_packing(self, row, d):
        row["packing"] += d
        row["overlap"] -= d

    def test_same_motion_must_have_same_packing(self):
        for key in ((63, "Y", "own", "N", "E"), (63, "Y", "foreign", "N", "blind"),
                    (63, "Y", "home", "H", "S"), (63, "Y", "home", "H", "mean")):
            with self.subTest(key):
                self.setUp()
                self.shift_packing(self.row(*key), 1e-9)
                self.rejects("motion_packing")

    def test_swapped_cue_labels_detected(self):
        a, b = self.row(63, "Y", "own", "N", "E"), self.row(63, "Y", "own", "N", "S")
        a["cue"], b["cue"] = b["cue"], a["cue"]
        self.rejects("motion_packing")

    def test_one_motion_reused_for_two_cues(self):
        for f in "NESW":
            r = self.row(63, "Y", "foreign", f, "E")
            self.shift_packing(r, self.row(63, "Y", "foreign", f, "S")["packing"] - r["packing"])
            r["packing"] = self.row(63, "Y", "foreign", f, "S")["packing"]
        self.rejects("motion_collision")

    def test_runner_gates(self):
        for gates in ({}, [], None, {"a": 1}, {"a": "true"}, {"a": False}, {"": True}):
            with self.subTest(gates):
                self.raw["gates"] = gates
                self.rejects("runner_gates")


class EdibleMaps(unittest.TestCase):
    def test_digests_follow_the_contract_formula(self):
        root = "study/reached_flow/inputs/pulse/results/modal-56-60/records/58"
        food = {}
        for side, arm in (("X", "never"), ("Y", "always")):
            blob = subprocess.run(["git", "cat-file", "blob", f"{syn.BASE}:{root}/{arm}.npz"],
                                  cwd=syn.ROOT, capture_output=True, check=True).stdout
            with np.load(io.BytesIO(blob)) as z:
                food[side] = z["F"]
        shifts = {"N": (-32, 0), "E": (0, 32), "S": (32, 0), "W": (0, -32)}
        for me, other in (("X", "Y"), ("Y", "X")):
            F_recipient, F_other = food[me], food[other]
            foreign = F_other * (np.sum(F_recipient) / np.sum(F_other))
            got = states()[58, me]["food"]
            self.assertEqual(got["home", "H"], hashlib.sha256(F_recipient.tobytes()).hexdigest())
            for p, by in shifts.items():
                for source, m in (("own", F_recipient), ("foreign", foreign)):
                    want = hashlib.sha256(np.roll(m, by, (0, 1)).astype("<f8").tobytes()).hexdigest()
                    self.assertEqual(got[source, p], want, (me, source, p))


class Statistics(unittest.TestCase):
    """Readout from invented cells with known answers."""

    def score(self, edit=None, **kw):
        frozen, raw = syn.make(states(), **kw)
        if edit:
            edit(frozen["rows"], raw["rows"])
        cells, bad = check.check_records(frozen, raw, states())
        self.assertEqual(bad, {})
        return check.score(cells, states())

    def test_matched_overlap_everywhere_passes_primary(self):
        s = self.score()
        self.assertTrue(s["primary"]["pass"])
        self.assertEqual(s["primary"]["count"], 15)
        self.assertEqual(s["primary"]["by_group"], {"reversal": 5, "pulse": 5, "density": 5})
        for r in s["recipients"]:
            if r["source"] != "home":
                self.assertAlmostEqual(r["D"], 5e-6, delta=1e-15)

    def test_general_packing_is_not_accuracy(self):
        s = self.score(bonus=lambda *a: 0.0, cue_packing=lambda c: 1e-4 + 1e-8 * "HNESW".find(c))
        self.assertFalse(s["primary"]["pass"])
        y = s["rules"]["Y"]["foreign"]
        self.assertTrue(y["T_minus_B"]["above_p"]["pass"])
        self.assertTrue(y["W_minus_B"]["above_p"]["pass"])
        self.assertEqual(y["D"]["above_p"]["count"], 0)
        self.assertEqual(y["D"]["below_minus_p"]["count"], 0)

    def test_mean_cue_as_good_as_true_map_fails_joint_margin(self):
        s = self.score(cue_packing=lambda c: 6e-6 if c == "mean" else 1e-8 * (1 + "HNESW".find(c)))
        y = s["rules"]["Y"]["foreign"]
        self.assertTrue(y["D"]["above_p"]["pass"])
        self.assertFalse(y["T_minus_M"]["above_p"]["pass"])
        self.assertFalse(s["primary"]["pass"])

    def test_harmful_accuracy_reported_as_negative(self):
        s = self.score(bonus=lambda *a: -5e-6)
        self.assertTrue(s["rules"]["Y"]["foreign"]["D"]["below_minus_p"]["pass"])
        self.assertFalse(s["primary"]["pass"])

    def test_only_the_foreign_source_in_y_decides(self):
        s = self.score(bonus=lambda seed, side, src: 0.0 if (side, src) == ("Y", "foreign") else 5e-6)
        self.assertFalse(s["primary"]["pass"])
        self.assertTrue(s["rules"]["Y"]["own"]["J"]["above_p"]["pass"])
        self.assertTrue(s["rules"]["X"]["foreign"]["J"]["above_p"]["pass"])

    def test_agreement_needs_every_group(self):
        def rule(*seeds):
            return check.agreement({x: 1.0 if x in seeds else 0.0 for x in syn.SEEDS})
        self.assertFalse(rule(*range(51, 63))["pass"])                       # 5 5 2
        self.assertTrue(rule(*range(51, 64), 64)["pass"])                    # 5 5 4
        self.assertTrue(rule(51, 52, 53, 54, 56, 57, 58, 59, 61, 62, 63, 64)["pass"])
        self.assertFalse(rule(*range(51, 56), 56, 57, 58, 61, 62, 63)["pass"])  # 11

    def test_floor_is_strict(self):
        self.assertEqual(check.agreement({x: 1e-6 for x in syn.SEEDS})["count"], 0)
        self.assertEqual(check.agreement({x: -1e-6 for x in syn.SEEDS}, negative=True)["count"], 0)

    def test_matches_brute_force_with_irregular_cells(self):
        def edit(frozen, raw):
            for r in raw:
                if r["source"] != "home":
                    d = 1e-6 * ((hash_int(r) % 1000) / 100 - 5)
                    r["overlap"] += d
                    r["fraction"] = r["packing"] + r["overlap"]
                    r["eaten"] = r["fraction"] * r["food_total"]
            self.raw = raw
        s = self.score(edit)
        got = {(r["seed"], r["side"], r["source"]): r for r in s["recipients"]}
        for key in ((51, "X", "own"), (58, "Y", "foreign"), (65, "Y", "own")):
            v = {(r["food"], r["cue"]): r["fraction"] for r in self.raw
                 if (r["seed"], r["side"], r["source"]) == key}
            t = sum(v[f, f] for f in "NESW") / 4
            grand = sum(v[f, c] for f in "NESW" for c in "NESW") / 16
            m, b = (sum(v[f, c] for f in "NESW") / 4 for c in ("mean", "blind"))
            r = got[key]
            self.assertAlmostEqual(r["D"], (t - grand) * 4 / 3, delta=1e-15)
            self.assertAlmostEqual(r["J"], min((t - grand) * 4 / 3, t - m, t - b), delta=1e-15)
            self.assertAlmostEqual(r["D_overlap"], r["D"], delta=1e-15)

    def test_home_packing_does_not_cancel(self):
        s = self.score(cue_packing=lambda c: {"N": 5e-7, "E": 1e-6, "S": 1.5e-6, "W": 3e-6}.get(c, 2e-5))
        for r in s["recipients"]:
            if r["source"] == "home":
                self.assertAlmostEqual(r["D_packing"], 1.85e-5, delta=1e-12)
            else:
                self.assertAlmostEqual(r["D_packing"], 0.0, delta=1e-15)

    def test_pattern_effect_is_not_a_history_effect(self):
        # The gain follows the donor map (Y map easier), not the body reading it.
        def bonus(seed, side, src):
            return 8e-6 if (side == "Y") == (src == "own") else 2e-6
        h = self.score(bonus=bonus)["history"]
        self.assertAlmostEqual(h["D_Y_minus_X"]["own"]["median"], 6e-6, delta=1e-14)
        self.assertAlmostEqual(h["D_Y_minus_X"]["foreign"]["median"], -6e-6, delta=1e-14)
        for name in ("Y_pattern", "X_pattern", "mean"):
            self.assertAlmostEqual(h["within_donor"][name]["median"], 0.0, delta=1e-14)
        self.assertAlmostEqual(h["pattern_effect"]["median"], 6e-6, delta=1e-14)
        self.assertAlmostEqual(h["own_map_advantage"]["median"], 0.0, delta=1e-14)

    def test_history_effect_survives_donor_pairing(self):
        h = self.score(bonus=lambda seed, side, src: 8e-6 if side == "Y" else 2e-6)["history"]
        for name in ("Y_pattern", "X_pattern", "mean"):
            self.assertAlmostEqual(h["within_donor"][name]["median"], 6e-6, delta=1e-14)
        self.assertAlmostEqual(h["pattern_effect"]["median"], 0.0, delta=1e-14)

    def test_body_match_shows_as_own_map_advantage(self):
        h = self.score(bonus=lambda seed, side, src: 8e-6 if src == "own" else 2e-6)["history"]
        self.assertAlmostEqual(h["own_map_advantage"]["median"], 6e-6, delta=1e-14)
        self.assertAlmostEqual(h["within_donor"]["mean"]["median"], 0.0, delta=1e-14)

    def test_sensing_with_true_map_hurts_x_at_home(self):
        s = self.score()
        self.assertEqual(s["rules"]["X"]["home"]["T_minus_B"]["below_minus_p"]["count"], 15)
        self.assertEqual(s["rules"]["Y"]["home"]["T_minus_B"]["below_minus_p"]["count"], 0)

    def test_forecast_success(self):
        f = self.score()["forecast"]["primary"]
        self.assertTrue(f["success"])
        self.assertAlmostEqual(f["mae"], 5e-7, delta=1e-13)
        self.assertAlmostEqual(f["mae_zero"], 5e-6, delta=1e-13)

    def test_forecast_right_sign_but_worse_error_fails(self):
        f = self.score(pred_scale=3.0)["forecast"]["primary"]
        self.assertEqual(f["signs_correct"], 15)
        self.assertFalse(f["success"])

    def test_zero_forecast_is_not_success(self):
        f = self.score(pred_scale=0.0)["forecast"]["primary"]
        self.assertEqual((f["signs_correct"], f["success"]), (0, False))
        self.assertEqual(f["mae"], f["mae_zero"])

    def test_unresolved_actual_counts_against_sign_total(self):
        f = self.score(bonus=lambda seed, *a: 0.0 if seed in (51, 56, 61, 62) else 5e-6)["forecast"]["primary"]
        self.assertEqual((f["signs_correct"], f["n"], f["success"]), (11, 15, False))


class CommandLine(unittest.TestCase):
    """The real command on throwaway repositories built on the published base."""

    def setUp(self):
        t = tempfile.TemporaryDirectory(prefix="cue-check-")
        self.addCleanup(t.cleanup)
        self.dir = Path(t.name)
        self.repo = syn.Repo(self.dir / "repo")
        self.frozen, self.raw = syn.make(states())
        self.out = self.dir / "out.json"

    def run_cli(self):
        return syn.run_cli(self.repo.path, self.out)

    def invalid(self, word):
        p, out = self.run_cli()
        self.assertEqual(p.returncode, 1, p.stderr)
        self.assertIs(out["valid"], False)
        self.assertNotIn("score", out)
        self.assertTrue(any(word in f for f in out["failures"]), f"expected {word}: {out['failures']}")

    def test_valid_positive(self):
        self.repo.standard(self.frozen, self.raw)
        p, out = self.run_cli()
        self.assertEqual(p.returncode, 0, p.stderr + p.stdout)
        self.assertIs(out["valid"], True)
        self.assertIs(out["score"]["primary"]["pass"], True)
        self.assertEqual(out["provenance"]["freeze_commit"], self.repo.freeze_sha)
        self.assertEqual(out["runner_gate_names"], ["another_name", "some_runner_name"])

    def test_valid_negative_is_exit_zero(self):
        self.repo.standard(*syn.make(states(), bonus=lambda *a: 0.0))
        p, out = self.run_cli()
        self.assertEqual((p.returncode, out["valid"], out["score"]["primary"]["pass"]), (0, True, False))

    def test_existing_output_is_kept(self):
        self.out.write_text("{}")
        p, _ = self.run_cli()
        self.assertEqual((p.returncode, self.out.read_text()), (2, "{}"))

    def test_nonfinite_raw(self):
        self.repo.standard(self.frozen, '{"rows": [NaN]}')
        self.invalid("malformed")

    def test_bad_row_reaches_the_command_line(self):
        self.raw["rows"][11]["seed"] = True
        self.repo.standard(self.frozen, self.raw)
        self.invalid("raw_schema")

    def test_missing_raw_file(self):
        self.repo.source()
        self.repo.freeze(self.frozen)
        self.invalid("malformed")

    def test_wrong_predictions_digest(self):
        self.raw["predictions_sha256"] = "0" * 64
        self.repo.standard(self.frozen, self.raw)
        self.invalid("predictions_digest")

    def test_freeze_commit_must_be_a_full_commit_id(self):
        self.repo.source()
        sha = self.repo.freeze(self.frozen)
        self.raw["freeze_commit"] = sha[:12]
        self.repo.measure(self.raw, sha)
        self.invalid("freeze_commit")

    def test_freeze_commit_without_the_predictions(self):
        source = self.repo.source()
        self.repo.freeze(self.frozen)
        self.repo.measure(self.raw, source)
        self.invalid("freeze_commit")

    def test_predictions_edited_after_the_outcome(self):
        self.repo.standard(self.frozen, self.raw)
        self.frozen["rows"][8]["pred"] *= 1.01
        self.repo.freeze(self.frozen)
        self.invalid("predictions_history")

    def test_raw_replaced(self):
        self.repo.standard(self.frozen, self.raw)
        self.raw["note"] = "second capture"
        self.repo.measure(self.raw, self.repo.freeze_sha)
        self.invalid("raw_history")

    def test_raw_and_predictions_in_one_commit(self):
        self.repo.source()
        self.repo.write(syn.FROZEN, syn.dump(self.frozen))
        self.repo.measure(self.raw, "0" * 40)
        syn.git(self.repo.path, "add", "--sparse", syn.FROZEN)
        syn.git(self.repo.path, "commit", "-q", "--amend", "--no-edit")
        self.invalid("freeze_commit")

    def test_outcome_committed_before_the_freeze(self):
        self.repo.source()
        self.repo.write(syn.FROZEN, syn.dump(self.frozen))
        self.repo.measure(self.raw, "0" * 40)
        self.repo.freeze(self.frozen)
        self.invalid("freeze_commit")

    def test_runner_changed_between_freeze_and_raw(self):
        self.repo.source()
        sha = self.repo.freeze(self.frozen)
        self.repo.write("study/cue_accuracy/run_cue.py", "# changed rule\n")
        self.repo.commit("sneak", "study/cue_accuracy/run_cue.py")
        self.repo.measure(self.raw, sha)
        self.invalid("source_frozen")

    def freeze_with(self, rel):
        self.repo.source()
        self.repo.write(syn.FROZEN, syn.dump(self.frozen))
        self.repo.write(rel, "added with the forecasts\n")
        self.repo.measure(self.raw, self.repo.commit("freeze", syn.FROZEN, rel))

    def test_log_added_with_the_forecasts_is_fine(self):
        self.freeze_with("study/cue_accuracy/verification/freeze.log")
        p, _ = self.run_cli()
        self.assertEqual(p.returncode, 0, p.stdout)

    def test_module_added_with_the_forecasts(self):
        self.freeze_with("study/cue_accuracy/json.py")
        self.invalid("source_frozen")

    def test_module_added_with_the_outcome(self):
        self.repo.source()
        sha = self.repo.freeze(self.frozen)
        self.repo.write("study/cue_accuracy/json.py", "# shadows an import\n")
        self.repo.commit("sneak", "study/cue_accuracy/json.py")
        self.repo.measure(self.raw, sha)
        self.invalid("source_frozen")

    def test_runner_first_committed_with_the_predictions(self):
        self.repo.write("study/cue_accuracy/run_cue.py", "# late\n")
        self.repo.write(syn.FROZEN, syn.dump(self.frozen))
        sha = self.repo.commit("both", "study/cue_accuracy")
        self.repo.measure(self.raw, sha)
        self.invalid("source_before_freeze")

    def test_engine_changed(self):
        self.repo.write("engine/neural_field.py", "# other engine\n")
        self.repo.commit("engine", "engine/neural_field.py")
        self.repo.standard(self.frozen, self.raw)
        self.invalid("published_tree")

    def test_uncommitted_edit(self):
        self.repo.standard(self.frozen, self.raw)
        self.raw["note"] = "edited"
        self.repo.write(syn.RAW, syn.dump(self.raw))
        self.invalid("worktree")

    def test_unrelated_history(self):
        self.repo.standard(self.frozen, self.raw)
        syn.git(self.repo.path, "checkout", "-q", "--orphan", "other")
        syn.git(self.repo.path, "commit", "-q", "-m", "orphan")
        self.invalid("published_base")

    def test_later_correction_is_reported_not_hidden(self):
        self.repo.standard(self.frozen, self.raw)
        self.repo.write("study/cue_accuracy/run_cue.py", "# later correction\n")
        self.repo.commit("fix", "study/cue_accuracy/run_cue.py")
        p, out = self.run_cli()
        self.assertEqual(p.returncode, 0)
        self.assertEqual(out["provenance"]["changed_after_raw"], ["study/cue_accuracy/run_cue.py"])

    def test_merging_the_checker_branch_is_harmless(self):
        self.repo.standard(self.frozen, self.raw)
        g = lambda *a: syn.git(self.repo.path, *a)  # noqa: E731
        main = g("rev-parse", "--abbrev-ref", "HEAD")
        g("checkout", "-q", "-b", "checker", syn.BASE)
        self.repo.write("study/cue_accuracy/independent/check.py", "# checker\n")
        self.repo.commit("checker", "study/cue_accuracy/independent")
        g("checkout", "-q", main)
        g("merge", "-q", "--no-edit", "checker")
        p, out = self.run_cli()
        self.assertEqual(p.returncode, 0, p.stdout)

    def test_optional_cue_digest_is_compared(self):
        for r in self.raw["rows"]:
            if r["cue"] in "HNESW":
                src = "own" if r["source"] == "home" and r["cue"] != "H" else r["source"]
                r["cue_sha256"] = states()[r["seed"], r["side"]]["food"][src, r["cue"]]
        self.raw["rows"][1]["cue_sha256"] = "0" * 64
        self.repo.standard(self.frozen, self.raw)
        p, out = self.run_cli()
        self.assertEqual(out["cue_digest_advisory"], {"rows_with_field": 1110, "match": 1109, "differ": 1})


def hash_int(r):
    return int(hashlib.sha256(json.dumps([r[k] for k in ("seed", "side", "source", "food", "cue")]
                                         ).encode()).hexdigest()[:8], 16)


if __name__ == "__main__":
    unittest.main()
