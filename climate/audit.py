"""Score the five OSCILLIS climate or local worlds from series.npz and meta.json alone.

Usage: python -B -m climate.audit COLLECTED [--variant {climate,local}] [--details OUT.json]

A malformed collection fails before scoring. A recorded gate failure is part
of the study and makes its world incomplete. Its row uses zero counts and
churn, false for dead, class "invalid" and null for both optional metrics.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
import zipfile

import numpy as np

WORLDS = (76, 77, 78, 79, 80)
TAUS = ("fast", "slow")
CONTROLS = ("none", "fixed69")
LOOPS = {tau: tuple(f"loop{j}_{tau}" for j in (1, 2, 3)) for tau in TAUS}
ARMS = sorted((*CONTROLS, *LOOPS["fast"], *LOOPS["slow"]))
LOCAL = {tau: tuple(f"local{j}_{tau}" for j in (1, 2, 3)) for tau in TAUS}
LOCAL_ARMS = sorted((*CONTROLS, *LOCAL["fast"], *LOCAL["slow"]))
VARIANTS = {"climate": (ARMS, LOOPS), "local": (LOCAL_ARMS, LOCAL)}
TIMES = np.arange(301, dtype=np.int64) * 1000
SNAPSHOTS = (0, 100_000, 150_000, 200_000, 250_000, 300_000)
THRESHOLDS = (2.5e-4, 5e-4, 1e-3)
DIAGONALS = np.add.outer(np.arange(50), np.arange(50)).ravel()


def require(ok, message):
    if not ok:
        raise ValueError(message)


def _unique(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, f"duplicate metadata key {key}")
        result[key] = value
    return result


def _directories(parent, expected):
    require(parent.is_dir() and not parent.is_symlink(), f"missing or linked folder {parent}")
    found = {p.name for p in parent.iterdir() if p.is_dir() and not p.is_symlink()}
    expected = set(expected)
    require(found == expected,
            f"{parent}: missing {sorted(expected - found)}, unexpected {sorted(found - expected)}")


def _read_run(folder, world, arm, variant="climate"):
    for name in ("meta.json", "series.npz"):
        path = folder / name
        require(path.is_file() and not path.is_symlink(), f"missing or linked {name}")
    meta = json.loads((folder / "meta.json").read_text(encoding="utf-8"), object_pairs_hook=_unique)
    require(isinstance(meta, dict), "meta.json must be an object")
    require(type(meta.get("world")) is int and meta["world"] == world, "wrong meta world")
    require(meta.get("arm") == arm, "wrong meta arm")
    if variant == "local":
        require(meta.get("variant") == "local", "wrong meta variant")
    invalid = meta.get("invalid", False)
    require(type(invalid) is bool, "meta invalid must be boolean")

    with np.load(folder / "series.npz", allow_pickle=False) as data:
        require("t" in data.files, "missing t")
        t = data["t"]
        n = t.size
        require(n == len(TIMES) or (invalid and 1 <= n < len(TIMES)), "wrong t length")
        shapes = dict(t=(n,), body=(n,), food=(n,), gbar=(n, 8), mem=(n, 8),
                      smell=(n, 32), comp=(n, 50, 50), gcov=(n, 3), wmass=(n, 3),
                      ncells=(n,), resid=(n,), outside=(n,), mem_fine=(10 * (n - 1) + 1, 8),
                      w1f=(32, 24), target=())
        if variant == "local":
            shapes.update(strength=(n,), smell_step=(n,))
        require(sorted(data.files) == sorted(shapes),
                f"expected series fields {sorted(shapes)}, got {sorted(data.files)}")
        series = {}
        for key, shape in shapes.items():
            a = t if key == "t" else data[key]
            dtype = np.int64 if key in ("t", "ncells") else np.float64
            require(a.shape == shape, f"{key} shape {a.shape}, expected {shape}")
            require(a.dtype == dtype, f"{key} dtype {a.dtype}, expected {np.dtype(dtype)}")
            require(np.isfinite(a).all(), f"nonfinite {key}")
            series[key] = a
    require(np.array_equal(t, TIMES[:n]), "wrong t grid")
    if variant == "local":
        require(series["mem"].tobytes() == series["mem_fine"][::10].tobytes(),
                "mem differs from mem_fine")
    require(series["target"] > 0, "nonpositive target")
    require((series["body"] > 0).all(), "nonpositive body")
    require((series["comp"] >= 0).all(), "negative comp mass")
    total = series["comp"].sum(axis=(1, 2))
    require(np.allclose(total, series["body"], rtol=1e-9, atol=0), "comp total differs from body")
    return series, invalid, meta.get("reason")


def load_study(root, variant="climate"):
    """Validate all records before computing any scores."""
    root = Path(root)
    require(variant in VARIANTS, f"unknown variant {variant}")
    names, _ = VARIANTS[variant]
    _directories(root, map(str, WORLDS))
    folders = {}
    for world in WORLDS:
        records = root / str(world) / "records"
        _directories(records, [str(world)])
        folders[world] = records / str(world)
        _directories(folders[world], names)

    runs = {}
    reference = None
    for world, parent in folders.items():
        for arm in names:
            try:
                series, invalid, reason = _read_run(parent / arm, world, arm, variant)
                if reference is None:
                    reference = series
                for field in ("w1f", "target"):
                    require(np.array_equal(series[field], reference[field]),
                            f"{field} differs across runs")
                runs[world, arm] = series, invalid, reason
            except (OSError, EOFError, ValueError, TypeError, AttributeError, zipfile.BadZipFile) as exc:
                raise ValueError(f"{world}/{arm}: {exc}") from exc
    return runs


def projections(p):
    """Concatenate three separate cumulative distributions for each sample."""
    diagonal = np.stack([np.bincount(DIAGONALS, weights=h.ravel(), minlength=99) for h in p])
    return np.concatenate([np.cumsum(m, axis=1)
                           for m in (p.sum(axis=2), p.sum(axis=1), diagonal)], axis=1)


def distance(left, right):
    """D between projected samples or corresponding rows of two series."""
    return 0.02 * np.abs(left - right).sum(axis=-1)


def late_series(p):
    """Use interval end times for D and include only recorded samples."""
    times = TIMES[200:len(p)]
    fine = projections(p[200:])
    late = fine[::10]
    terms = distance(late[:-1], late[1:])
    fast = distance(fine[:-1], fine[1:])
    details = dict(t_1k=times[1:].tolist(), d_1k=fast.tolist(),
                   t_10k=times[10::10].tolist(), d_10k=terms.tolist(),
                   t_from_200k=times.tolist(), d_from_200k=distance(fine, fine[0]).tolist())
    return late, terms, fast, details


def late_metrics(p):
    late, terms, fast, details = late_series(p)
    churn = float(terms.mean())
    recurrence = float(distance(late[0], late[-1]) / (10 * churn)) if churn else None

    first = []
    membership = []
    for sample in late:
        for index, anchor in enumerate(first):
            if distance(sample, anchor) <= 0.05:
                break
        else:
            index = len(first)
            first.append(sample)
        membership.append(index)
    states = len(first)
    if states == 1:
        label = "settled"
    elif states == 2:
        label = "two_state"
    else:
        label = "multi_state" if recurrence < 0.5 else "drift"
    metrics = dict(churn=churn, churn_2=float(terms[5:].mean()), churn_1k=float(fast.mean()),
                   recurrence=recurrence, states=states, state_class=label)
    details.update(state_t=TIMES[200::10].tolist(), state_ids=membership)
    return metrics, details


def kinds(p, threshold=5e-4):
    """Flood fill occupied bins in row order. The grid edges do not wrap."""
    occupied = p >= threshold
    result = []
    for i, j in np.argwhere(occupied).tolist():
        if not occupied[i, j]:
            continue
        occupied[i, j] = False
        component = [(i, j)]
        # Newly appended neighbours join the same traversal.
        for x, y in component:
            for a in range(max(0, x - 1), min(50, x + 2)):
                for b in range(max(0, y - 1), min(50, y + 2)):
                    if occupied[a, b]:
                        occupied[a, b] = False
                        component.append((a, b))
        bins = np.asarray(component)
        weights = p[bins[:, 0], bins[:, 1]]
        share = float(weights.sum())
        if share >= 0.02:
            w1, w2 = (np.average(bins, axis=0, weights=weights) + 0.5) / 50
            result.append(dict(share=share, centroid=[float(w1), float(w2), float(1 - w1 - w2)]))
    return result


def novelty(early, final):
    seen = np.array([kind["centroid"] for group in early for kind in group]).reshape(-1, 3)
    return sum(bool(np.all(np.linalg.norm(seen - kind["centroid"], axis=1) > 0.1))
               for kind in final)


def score_run(world, arm, series, invalid=False, reason=None):
    row = dict(world=world, arm=arm, invalid=invalid)
    comp = series["comp"]
    p = comp / comp.sum(axis=(1, 2), keepdims=True)
    groups = [kinds(sample) for sample in p]
    last = int(series["t"][-1])
    details = dict(t=series["t"].tolist(), kinds_count=list(map(len, groups)),
                   kinds={str(t): groups[t // 1000] for t in SNAPSHOTS if t <= last})
    if invalid:
        row.update(dead=False, churn=0.0, churn_2=0.0, churn_1k=0.0, recurrence=None,
                   states=0, state_class="invalid", novelty=0, kinds_end=0, smell_path=None)
        details.update(reason=reason, last_step=last,
                       late=late_series(p)[-1] if last >= 200_000 else None)
        return row, details

    metrics, late = late_metrics(p)
    counts = {}
    for threshold in THRESHOLDS:
        if threshold == 5e-4:
            count = novelty(groups[:151], groups[-1])
        else:
            early = (kinds(sample, threshold) for sample in p[:151])
            count = novelty(early, kinds(p[-1], threshold))
        counts[str(threshold)] = count

    path = None
    if arm.startswith("local"):
        # Each change already includes the mass weighting and target scaling.
        path = float(series["smell_step"][201:301].sum())
    elif arm not in CONTROLS:
        projected = np.diff(series["smell"][200:], axis=0) @ series["w1f"]
        path = float((np.linalg.norm(projected, axis=1) / series["target"]).sum())
    va, _, vb = series["gcov"][200]
    row.update(metrics, dead=bool(va + vb < 1e-4), novelty=min(counts.values()),
               kinds_end=len(groups[-1]), smell_path=path)
    details.update(novelty_by_threshold=counts, late=late)
    return row, details


def score_world(arms, variant="climate"):
    names, groups = VARIANTS[variant]
    invalid = [arm for arm in names if arms[arm]["invalid"]]
    result = dict(complete=not invalid)
    details = dict(invalid=invalid)
    controls = [arms[arm] for arm in CONTROLS]
    baseline = None if any(r["invalid"] for r in controls) else max(r["churn"] for r in controls)
    details["control_max"] = baseline
    for tau, group in groups.items():
        valid = [arms[name] for name in group if not arms[name]["invalid"]]
        dead = [r["arm"] for r in valid if r["dead"]]
        passing = [r["arm"] for r in valid if baseline is not None and r["churn"] > baseline
                   and r["churn"] >= 0.005 and r["churn_2"] >= 0.005]
        keeps = result["complete"] and len(passing) >= 2
        uninformative = all(r["dead"] and not r["invalid"] for r in controls) and len(dead) >= 2
        result[tau] = "uninformative" if uninformative else "keeps" if keeps else "not"
        details[tau] = dict(dead=dead, passing=passing, keeps=keeps, uninformative=uninformative)
    return result, details


def verdict(world_details, tau):
    if sum(w[tau]["uninformative"] for w in world_details.values()) >= 2:
        return "uninformative"
    keeps = sum(w[tau]["keeps"] for w in world_details.values())
    if keeps >= 4:
        return "keeps_changing"
    return "no_effect" if keeps <= 1 else "mixed"


def evaluate(root, variant="climate"):
    runs = load_study(root, variant)
    names, _ = VARIANTS[variant]
    rows, figures, worlds, details, warnings = [], {}, {}, {}, []
    for world in WORLDS:
        key = str(world)
        figures[key] = {}
        arms = {}
        for arm in names:
            row, figures[key][arm] = score_run(world, arm, *runs[world, arm])
            rows.append(row)
            arms[arm] = row
            if row["invalid"]:
                warnings.append(f"{world}/{arm} invalid: {figures[key][arm]['reason']}")
        worlds[key], details[key] = score_world(arms, variant)

    rich = [r for r in rows if not r["invalid"]
            and (r["state_class"] == "multi_state" or r["novelty"] >= 1)]
    loops = sum(r["arm"] not in CONTROLS for r in rich)
    core = dict(verdict_fast=verdict(details, "fast"), verdict_slow=verdict(details, "slow"),
                worlds=worlds, rows=rows, richness_loop=loops, richness_control=len(rich) - loops,
                richer_than_seesaw=loops > 0)
    passed = [tau for tau in TAUS if core[f"verdict_{tau}"] == "keeps_changing"]
    baseline = "a uniform fixed input" if variant == "local" else "a fixed input"
    headline = f"{' and '.join(passed) or 'Neither tau'} passed versus {baseline}."
    report = dict(core=core, warnings=warnings, worlds=details, headline=headline, multiplicity=2,
                  incomplete=[w for w in worlds if not worlds[w]["complete"]])
    return report, figures


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("collected", type=Path)
    parser.add_argument("--variant", choices=VARIANTS, default="climate")
    parser.add_argument("--details", type=Path)
    args = parser.parse_args(argv)
    try:
        report, figures = evaluate(args.collected, args.variant)
        output = json.dumps(report, sort_keys=True, allow_nan=False)
        if args.details:
            payload = json.dumps(dict(report, runs=figures), sort_keys=True, allow_nan=False)
            args.details.write_text(payload + "\n", encoding="utf-8")
    except (OSError, ValueError) as exc:
        print(f"Climate audit failed: {exc}", file=sys.stderr)
        return 1
    print(output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
