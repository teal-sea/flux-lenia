"""Calibrate the NumPy replay and the fixed body map against published records.

    python -B study/loop_body_map/independent/calibrate.py --repo . --out NEW.json

1. Constants equal the published genome.
2. The fixed body map reproduces the published map digest of every saved world bit for bit.
3. One step from each of those worlds reproduces the published first meal to 1e-13.
4. A 1000 step run with live food sensing follows a published series (this exercises genome carry,
   which one step cannot).
"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np

import replay as R

PUBLISHED = "study/body_mirror/results/raw.json"
STATES = ("study/reached_flow/inputs/*/results/*/records/*/*.npz",
          "density/results/modal-61-65/records/*/*.npz")
DENSITY = "density/results/modal-61-65/records/61"
LONG_STEPS = 1000
ONE_STEP_TOL, LONG_REL_TOL, LONG_SHARE_TOL = 1e-13, 1e-4, 1e-3


def genome_errors(root, c):
    params = json.loads((root / R.GENOME).read_text())["params"]
    errors = {}
    for name, value in params.items():
        want, got = np.asarray(value), c["p_" + name]
        rows = want.shape[0]
        # The constants carry one extra all zero genome row for the lineage tag.
        extra = float(np.abs(got[rows:]).max()) if got.shape[0] > rows else 0.0
        errors[name] = max(float(np.abs(got[:rows] - want).max()), extra)
    return errors


def one_step(root, engine):
    rows = {r["cue_sha256"]: r for r in json.loads((root / PUBLISHED).read_text())["rows"]
            if r["arm"] == "mirror_H"}
    found = {}
    for pattern in STATES:
        for path in sorted(root.glob(pattern)):
            if path.name == "series.npz":
                continue
            with np.load(path, allow_pickle=False) as z:
                A, G, F = z["A"], z["G"], z["F"]
            M = R.fixed_body_mirror(A)
            key = R.digest(M)
            row = rows.get(key)
            if row is None:
                continue
            _, _, _, eaten, decayed = engine.step(A, G, F, engine.cue(M))
            food = float(F.sum())
            found[key] = {
                "seed": row["seed"], "side": row["side"],
                "eaten": abs(eaten - row["eaten"]), "decayed": abs(decayed - row["decayed"]),
                "food_total": abs(food - row["food_total"]),
                "fraction": abs(eaten / food - row["fraction"]),
                "map_sum": abs(float(M.sum()) - 270.336)}
    return len(rows), list(found.values())


def long_run(root, engine):
    with np.load(root / DENSITY / "initial.npz", allow_pickle=False) as z:
        state = (z["A"], z["G"], z["F"])
    for _ in range(LONG_STEPS):
        state = engine.step(*state, engine.cue(state[2]))[:3]
    A, G, F = state
    with np.load(root / DENSITY / "series.npz", allow_pickle=False) as z:
        arm, k = 1, int(np.searchsorted(z["t"], LONG_STEPS))  # arm 1 is the sensing run
        want = {n: float(z[n][arm, k]) for n in ("body", "food", "share")}
    body = A.sum(axis=0)
    got = {"body": float(body.sum()), "food": float(F.sum()),
           "share": float(body[G[8] > 0.5].sum() / body.sum())}
    return {"steps": LONG_STEPS, "got": got, "published": want,
            "body_rel": abs(got["body"] / want["body"] - 1.0),
            "food_rel": abs(got["food"] / want["food"] - 1.0),
            "share_abs": abs(got["share"] - want["share"])}


def main(argv):
    p = argparse.ArgumentParser()
    p.add_argument("--repo", default=".")
    p.add_argument("--out", required=True)
    a = p.parse_args(argv)
    root = Path(a.repo).resolve()
    if Path(a.out).exists():
        p.error("--out already exists")
    engine = R.Engine()
    genome = genome_errors(root, engine.c)
    total, meals = one_step(root, engine)
    worst = {k: max((m[k] for m in meals), default=float("inf"))
             for k in ("eaten", "decayed", "food_total", "fraction", "map_sum")}
    worst_one = max(worst[k] for k in ("eaten", "decayed", "food_total", "fraction"))
    long = long_run(root, engine)
    checks = {
        "genome_matches_constants": max(genome.values()) == 0.0,
        "all_published_map_digests_reproduced": total > 0 and len(meals) == total,
        "one_step_within_1e-13": worst_one < ONE_STEP_TOL,
        "map_sum_within_1e-9": worst["map_sum"] <= 1e-9,
        "long_run_follows_series": (long["body_rel"] <= LONG_REL_TOL and long["food_rel"] <= LONG_REL_TOL
                                    and long["share_abs"] <= LONG_SHARE_TOL)}
    with open(a.out, "x") as f:
        json.dump({"schema": "loop-body-map-calibration/1", "checks": checks,
                   "constants_sha256": R.CONSTANTS_SHA256, "published_maps": total,
                   "maps_reproduced": len(meals), "worst_one_step_abs": worst_one, "worst": worst,
                   "long_run": long, "meals": meals, "numpy": np.__version__}, f, indent=1)
        f.write("\n")
    print(f"checks {checks}\nmaps {len(meals)}/{total} worst one step {worst_one:.3g} long {long}")
    return 0 if all(checks.values()) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
