"""Calibrate the replay against published values.

    python -B study/gradual_body_map/independent/calibrate.py --repo . --out NEW.json

Checks the pinned engine constants against the base commit, the 50 final map checksums, that the
40 one-cell maps of step 1 are new maps, and the 10 published first meals of the unmoved map.
No test world is stepped further than that one meal.
"""
import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path

import numpy as np

import replay as R
from check import MAP_ARM, write_new

BASE = "1baada17797ebba6c139353f9e3cf062d4c79251"


def main(argv):
    p = argparse.ArgumentParser()
    p.add_argument("--repo", default=str(R.ROOT))
    p.add_argument("--out", required=True)
    a = p.parse_args(argv)
    root = Path(a.repo).resolve()
    if Path(a.out).exists():
        p.error("--out already exists")
    blob = subprocess.run(["git", "show", f"{BASE}:{R.CONSTANTS}"], cwd=root, capture_output=True,
                          check=True).stdout
    engine = R.Engine(R.load_constants(root))
    published = R.published_rows(root)
    finals, step1, meals = 0, [], {}
    for seed in R.TEST_SEEDS:
        A, G, F = R.archive_state(root, seed)
        M = R.body_map(A)
        known = {published[(seed, MAP_ARM[c])]["cue_sha256"] for c in R.PLACES}
        finals += sum(R.digest(np.roll(M, R.OFFSETS[c], axis=(0, 1)))
                      == published[(seed, MAP_ARM[c])]["cue_sha256"] for c in R.PLACES)
        step1 += [(R.digest(R.sensor_map_at(c, M, 1)), known) for c in R.DIRS]
        out = engine.run("home", M, A, G, F, 1, 1)
        got = float(out["first_eaten"][0] / out["first_food"][0])
        want = published[(seed, "mirror_H")]["fraction"]
        meals[str(seed)] = {"published": want, "got": got, "abs": abs(got - want)}
    new = len({d for d, known in step1 if d not in known})
    worst = max(m["abs"] for m in meals.values())
    checks = {"constants_match_base_commit": hashlib.sha256(blob).hexdigest() == R.CONSTANTS_SHA256,
              "final_map_digests_match": finals == 50,
              "step1_map_digests_distinct": len(step1) == 40 and new == 40,
              "first_meals_within_1e-12": worst <= 1e-12}
    write_new(a.out, {"schema": "gradual-body-map-calibration/1", "checks": checks,
                      "constants_sha256": R.CONSTANTS_SHA256, "final_map_digests_matched": finals,
                      "step1_map_digests_distinct": new, "first_meals": meals,
                      "first_meal_worst_abs": worst, "numpy": np.__version__})
    print(f"checks {checks} final {finals}/50 step1 {new}/40 first meal worst {worst:.3g}")
    return 0 if all(checks.values()) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
