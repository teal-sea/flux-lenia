"""Remaining record checks that need no engine: manifest, gates, controls, provenance, food table, facts."""
import json, sys, hashlib
from pathlib import Path
R, X = Path(sys.argv[1]), Path(sys.argv[2])
J = lambda p: json.loads(p.read_text())
f, r = J(R/"study/scaled_donor/frozen/predictions.json"), J(R/"study/scaled_donor/results/raw.json")
m = J(X/"prepare-manifest.json"); c = [json.loads(t) for t in (X/"first-stream.controls.jsonl").read_text().splitlines()]
print("manifest freeze, predictions, features, sources", m["freeze_commit"] == r["freeze_commit"], m["predictions_sha256"] == r["predictions_sha256"],
      m["features_sha256"] == [q["features_sha256"] for q in f["rows"]] == [q["features_sha256"] for q in r["rows"]], m["source_sha256"] == f["source_sha256"])
print("gates", len(f["gates"]), len(m["gates"]), len(r["gates"]), all(v is True for d in (f, m, r) for v in d["gates"].values()))
print("controls", len(c), c[0]["complete"], c[0]["rows"], c[0]["failed"], sum(k["fraction_abs"] == 0 and k["arrival_identical"] for k in c[0]["known_blind"]))
print("scaled total error max", max(q["scaled_total_error"] for q in f["foods"]), "checks max", max(q["scaled_total_relative"] for q in f["checks"]))
print("feature mean shift max", max(q["feature_mean_shift_abs"] for q in f["checks"]))
print("native path max, blind", [(q["side"], len(q["native_path_abs"]), max(q["native_path_abs"].values()), q["blind_any_cue_abs"]) for q in f["checks"] if q["seed"] == 51])
print("cues as unscaled times scale", all(q["cue_is_unscaled_map_times_scale"] and q["cues_match_second_recipe"] and q["donor_values_preserved"] for q in f["checks"]))
print("source files equal frozen hashes", all(hashlib.sha256((R/p).read_bytes()).hexdigest() == v for p, v in f["source_sha256"].items()), len(f["source_sha256"]))
F = J(Path(sys.argv[3]))["facts"]
for k, v in F.items(): print(k, v)
