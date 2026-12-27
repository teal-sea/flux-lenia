"""Report the registered secondary comparisons from records and scorer A.

    python -B -m climate.compare LOCAL_COLLECTED CLIMATE_RESULTS
"""
import argparse
import json
from pathlib import Path

import numpy as np


STEPS = (0, 50_000, 100_000, 200_000, 300_000)
WORLDS = range(76, 81)


def _series(root, world, arm):
    path = root / str(world) / "records" / str(world) / arm / "series.npz"
    return np.load(path, allow_pickle=False)


def _control(local, climate, world, arm):
    first = None
    largest = 0.0
    with _series(local, world, arm) as new, _series(climate, world, arm) as old:
        # The preserved archive defines the climate keys and their order.
        for key in old.files:
            a = old[key]
            b = new.get(key)
            if b is None or a.shape != b.shape:
                first = first or key
                largest = None
                continue
            if a.dtype != b.dtype or a.tobytes() != b.tobytes():
                first = first or key
                if largest is not None:
                    delta = np.abs(a.astype(np.float64) - b.astype(np.float64))
                    largest = max(largest, float(delta.max(initial=0)))
    return dict(equal=first is None, first_differing_key=first, max_abs_difference=largest)


def _audit(root):
    core = json.loads((root / "scoring/audit.json").read_bytes())["core"]
    rows = {(row["world"], row["arm"]): row for row in core["rows"]}
    if len(rows) != len(core["rows"]):
        raise ValueError("duplicate audit row")
    return rows, core["richness_loop"]


def _strength(root, world, arm, invalid):
    with _series(root, world, arm) as data:
        index = {int(t): i for i, t in enumerate(data["t"])}
        if arm.startswith("local"):
            values = data["strength"]
        else:
            w, target = data["w1f"].T, data["target"]
            values = [np.linalg.norm(w @ s) / target for s in data["smell"]]
        return [None if invalid and t not in index else float(values[index[t]]) for t in STEPS]


def compare(local, results):
    climate = results / "collected"
    new, local_richness = _audit(local.parent)
    old, loop_richness = _audit(results)
    controls, pairs, strength = {}, [], []
    for world in WORLDS:
        controls[world] = {arm: _control(local, climate, world, arm)
                           for arm in ("none", "fixed69")}
        for j in (1, 2, 3):
            for tau in ("fast", "slow"):
                arm, loop = f"local{j}_{tau}", f"loop{j}_{tau}"
                a, b = new[world, arm], old[world, loop]
                identity = dict(world=world, wiring=j, tau=tau, local_arm=arm, loop_arm=loop)
                # An invalid audit row uses zero as a placeholder for missing churn.
                delta = None if a["invalid"] or b["invalid"] else a["churn"] - b["churn"]
                pairs.append(dict(identity, churn_difference=delta))
                strength.append(dict(identity, local=_strength(local, world, arm, a["invalid"]),
                                     loop=_strength(climate, world, loop, b["invalid"])))
    same = all(run["equal"] for arms in controls.values() for run in arms.values())
    positive = sum(p["churn_difference"] is not None and p["churn_difference"] > 0 for p in pairs)
    return dict(
        control_reproduction=dict(all_equal=same, worlds=controls),
        local_vs_dish_wide=dict(comparison="same-instrument" if same else "cross-campaign",
                                descriptive=True, pairs=pairs, count_above_zero=positive,
                                richness_local=local_richness, richness_loop=loop_richness),
        strength_over_time=dict(steps=STEPS, rows=strength),
    )


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("local_collected", type=Path)
    parser.add_argument("climate_results", type=Path)
    args = parser.parse_args(argv)
    print(json.dumps(compare(args.local_collected, args.climate_results), allow_nan=False))


if __name__ == "__main__":
    main()
