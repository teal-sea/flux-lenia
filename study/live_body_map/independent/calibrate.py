"""Reproduce the published one-meal numbers of all 15 test worlds (one step each, nothing more).

    python -B study/live_body_map/independent/calibrate.py --repo . --out NEW.json
"""
from __future__ import annotations

import argparse
import json
import sys
import time

import replay as R


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    t0, worlds, faults = time.time(), {}, []
    for seed in R.TEST_SEEDS:
        start, group, digest = R.load_published(a.repo, seed)
        rec, bad = R.published_calibration(a.repo, seed, start)
        worlds[str(seed)] = {"group": group, "start_state_sha256": digest, **rec}
        faults += [f"seed {seed}: {f}" for f in bad]
    values = {(s, m["arm"]) for s, w in worlds.items() for m in w["meals"].values()}
    worst = max(m["abs"] for w in worlds.values() for m in w["meals"].values())
    bodies = [m["arrived_body_abs"] for w in worlds.values() for m in w["meals"].values()
              if "arrived_body_abs" in m]
    out = {"arrived_body_compared": len(bodies), "arrived_body_worst_abs": max(bodies, default=None),
           "published_values": len(values), "worst_abs": worst, "faults": faults,
           "seconds": time.time() - t0, "worlds": worlds}
    with open(a.out, "x") as f:
        json.dump(out, f, indent=1, sort_keys=True)
    print("arrived bodies compared", out["arrived_body_compared"], "worst", out["arrived_body_worst_abs"])
    print("published values", len(values), "worst absolute error", worst, "faults", faults,
          "seconds", round(out["seconds"], 1))
    return 1 if faults or len(values) != 60 else 0


if __name__ == "__main__":
    sys.exit(main())
