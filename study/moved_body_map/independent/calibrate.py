"""Reproduce the 50 published first meals of the 10 test worlds (one step each, nothing more).

    python -B study/moved_body_map/independent/calibrate.py --repo . --out NEW.json

Exit 0: constants, archives, maps and meals all agree. Exit 1: something differs.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    if Path(a.out).exists():
        ap.error("--out exists; give a new file")
    t0, worlds, faults = time.time(), {}, []
    try:
        import replay as R          # verifies the constants file beside this checker
        got = R.sha256_bytes((Path(a.repo) / R.CONSTANTS_REL).read_bytes())
        if got != R.CONSTANTS_SHA256:
            faults.append("engine_constants.npz in --repo does not match the pinned hash")
        for seed in R.TEST_SEEDS:
            try:
                start, group, digest = R.load_published(a.repo, seed)
                record, bad = R.published_calibration(a.repo, seed, start)
            except Exception as e:
                faults.append(f"seed {seed}: {type(e).__name__}: {e}")
                continue
            worlds[str(seed)] = {"group": group, "start_state_sha256": digest, **record}
            faults += [f"seed {seed}: {f}" for f in bad]
    except Exception as e:
        faults.append(f"{type(e).__name__}: {e}")
    meals = [m for w in worlds.values() for m in w["meals"].values()]
    out = {"published_meals": len(meals),
           "map_digests_equal": sum(m["map_sha256"] == m["cue_sha256"] for m in meals),
           "worst_abs": max((m["abs"] for m in meals), default=None),
           "tolerance": 1e-12, "faults": faults, "seconds": time.time() - t0, "worlds": worlds}
    with open(a.out, "x") as f:
        json.dump(out, f, indent=1, sort_keys=True)
    ok = not faults and len(meals) == 50
    print("PASS" if ok else "FAIL", "| meals", len(meals), "| map digests equal", out["map_digests_equal"],
          "| worst absolute error", out["worst_abs"], "| seconds", round(out["seconds"], 1))
    for f in faults[:20]:
        print("  fault:", f)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
