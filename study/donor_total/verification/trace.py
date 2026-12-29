"""Remaining record checks that need no engine: manifest, gates, controls, food table, source hashes.

    python3 -B trace.py REPO DIR_WITH_MANIFEST_AND_CONTROLS
"""
import hashlib, json, math, sys
from pathlib import Path

R, X = Path(sys.argv[1]), Path(sys.argv[2])
J = lambda p: json.loads(p.read_text())
f, r = J(R / "study/donor_total/frozen/predictions.json"), J(R / "study/donor_total/results/raw.json")
m, c = J(X / "prepare-manifest.json"), [json.loads(t) for t in (X / "first-stream.controls.jsonl").read_text().splitlines()]
ok = []


def say(name, good, *more):
    ok.append(bool(good))
    print("ok " if good else "BAD", name, *more)


say("manifest: freeze, predictions, sources", (m["freeze_commit"], m["predictions_sha256"], m["source_sha256"]) == (r["freeze_commit"], r["predictions_sha256"], f["source_sha256"]))
for h in ("features_sha256", "displacement_sha256"):
    say(f"manifest {h} equals frozen and raw", m[h] == [q[h] for q in f["rows"]] == [q[h] for q in r["rows"]])
say("gates all true", all(v is True for d in (f, m, r) for v in d["gates"].values()), len(f["gates"]), len(m["gates"]), len(r["gates"]))
say("controls", len(c) == 1 and c[0]["complete"] and c[0]["rows"] == 750 and not c[0]["failed"] and len(c[0]["known_blind"]) == 30
    and all(k["fraction_abs"] == 0 and k["arrival_identical"] for k in c[0]["known_blind"]))
say("scale is donor total over own total, bit for bit", all(q["scale"] == q["donor_total"] / q["recipient_total"] for q in f["foods"]) and len(f["foods"]) == 120)
turned = sum(1 / (q["recipient_total"] / q["donor_total"]) != q["scale"] for q in f["foods"])
print("    pairs where the rounded reciprocal has other bits:", turned)
say("scaled totals", max(max(q["scaled_total_error"] for q in f["foods"]), max(q["scaled_total_relative"] for q in f["checks"])) < 1e-12,
    max(q["scaled_total_error"] for q in f["foods"]), max(q["scaled_total_relative"] for q in f["checks"]))
say("cues: own map times scale, second recipe, values kept, nonnegative", all(q[k] for q in f["checks"] for k in (
    "cue_is_own_map_times_scale", "cues_match_second_recipe", "donor_values_preserved", "cues_nonnegative", "scales_positive_and_finite", "inputs_unchanged")))
say("feature averages do not depend on place", max(q["feature_mean_shift_abs"] for q in f["checks"]) <= 1e-12, max(q["feature_mean_shift_abs"] for q in f["checks"]))
n = [q for q in f["checks"] if q["seed"] == 51]
say("seed 51 ordinary sensing path", len(n) == 2 and all(len(q["native_path_abs"]) == 20 and max(q["native_path_abs"].values()) == 0 == q["blind_any_cue_abs"] for q in n))
say("source files equal the frozen hashes", all(hashlib.sha256((R / p).read_bytes()).hexdigest() == v for p, v in f["source_sha256"].items()), len(f["source_sha256"]))
say("software equal in all records", f["provenance"] == m["provenance"] == r["provenance"] == J(R / "study/scaled_donor/results/raw.json")["provenance"])
own = {(q["seed"], q["side"], q["arm"]): q for q in J(R / "study/body_mirror/results/raw.json")["rows"]}
say("maps before scaling are the recorded hist_* cues", all(q["unscaled_cue_sha256"] == own[q["seed"], q["side"], f"hist_{q['arm']}"]["cue_sha256"]
                                                            for q in r["rows"] if q["donor"]))
food = {(q["seed"], q["side"]): q["food_sha256"] for q in r["rows"]}
say("donor food hashes are the donors' own", all(q["donor_food_sha256"] == food[q["donor"], q["side"]] for q in r["rows"] if q["donor"]))
say("eaten over food present", all(q["fraction"] == q["eaten"] / q["food_total"] and math.isfinite(q["fraction"]) for q in r["rows"]))
sys.exit(not all(ok))
