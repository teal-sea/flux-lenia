"""Recount the climate or local study from meta.json and series.npz alone.

Run python -B -m climate.recount COLLECTED [--variant local].
A recorded gate stop leaves the world incomplete. Malformed input
prevents scoring the collection.
"""
import argparse
import hashlib
import json
import math
from pathlib import Path
import zipfile

import numpy as np


WORLDS = range(76, 81)
CONTROLS = ("fixed69", "none")
LOOPS = {speed: tuple(f"loop{i}_{speed}" for i in range(1, 4))
         for speed in ("fast", "slow")}
ARMS = sorted((*CONTROLS, *LOOPS["fast"], *LOOPS["slow"]))
LOCAL_ARMS = tuple(f"local{i}_{speed}" for i in range(1, 4)
                   for speed in ("fast", "slow")) + ("none", "fixed69")
VARIANTS = {"climate": ARMS, "local": sorted(LOCAL_ARMS)}
DIAGONAL = np.add.outer(np.arange(50), np.arange(50)).ravel()


def cumulative(p):
    """Concatenate the three cumulative distributions, resetting at each axis."""
    diagonal = np.bincount(DIAGONAL, weights=p.ravel(), minlength=99)
    return np.concatenate([np.add.accumulate(line)
                           for line in (p.sum(axis=1), p.sum(axis=0), diagonal)])


def distance(left, right):
    """Earth mover sum for two sets of cumulative distributions."""
    return 0.02 * float(np.abs(left - right).sum())


def kinds(p, threshold):
    """Union occupied neighbours in scan order and return the kind centroids."""
    parent = {}

    def root(cell):
        while parent[cell] != cell:
            parent[cell] = parent[parent[cell]]
            cell = parent[cell]
        return cell

    for cell in np.flatnonzero(p >= threshold).tolist():
        parent[cell] = cell
        j = cell % 50
        # Left and the three neighbours above are the only ones visited so far.
        for other in (cell - 1, cell - 51, cell - 50, cell - 49):
            if other in parent and abs(j - other % 50) <= 1:
                parent[root(other)] = root(cell)

    groups = {}
    for cell in parent:
        groups.setdefault(root(cell), []).append(cell)
    centres = []
    for cells in groups.values():
        mass = p.flat[cells]
        if math.fsum(mass) >= 0.02:
            bins = np.divmod(cells, 50)
            a, b = (np.average(bins, axis=1, weights=mass) + 0.5) / 50
            centres.append((a, b, 1 - a - b))
    return centres


def end_counts(shares):
    """Count ordinary kinds and take the smallest of three novelty counts."""
    counts = []
    for threshold in (0.0005, 0.00025, 0.001):
        candidates = kinds(shares[-1], threshold)
        if threshold == 0.0005:
            total = len(candidates)
        for early in shares[:151]:
            if not candidates:
                break
            previous = kinds(early, threshold)
            candidates = [c for c in candidates
                          if all(math.dist(c, other) > 0.1 for other in previous)]
        counts.append(len(candidates))
        if not candidates:
            break
    return total, min(counts)


def movement(late):
    """Measure the last 101 compositions, including both endpoints."""
    paths = [cumulative(p) for p in late]
    coarse = paths[::10]
    terms = [distance(a, b) for a, b in zip(coarse, coarse[1:])]
    churn = math.fsum(terms) / 10
    second = math.fsum(terms[5:]) / 5
    fast = math.fsum(distance(a, b) for a, b in zip(paths, paths[1:])) / 100
    recurrence = distance(paths[0], paths[-1]) / (10 * churn) if churn else None

    first = []
    for path in coarse:
        if all(distance(path, anchor) > 0.05 for anchor in first):
            first.append(path)
    if len(first) == 1:
        label = "settled"
    elif len(first) == 2:
        label = "two_state"
    else:
        label = "multi_state" if recurrence < 0.5 else "drift"
    return dict(churn=churn, churn_2=second, churn_1k=fast, recurrence=recurrence,
                states=len(first), state_class=label)


def score_arm(world, arm, s, variant="climate"):
    comp = s["comp"]
    shares = comp / comp.sum(axis=(1, 2), keepdims=True)
    total, novel = end_counts(shares)
    aa, _, bb = s["gcov"][200]
    path = None
    if arm not in CONTROLS:
        if variant == "local":
            # Each change is indexed by the later sample of the pair.
            path = math.fsum(s["smell_step"][201:301])
        else:
            change = np.diff(s["smell"][200:], axis=0)
            path = math.fsum(np.linalg.norm(s["w1f"].T @ d) / s["target"] for d in change)
        require(math.isfinite(path), "nonfinite smell path")
    return dict(world=world, arm=arm, invalid=False, dead=bool(aa + bb < 1e-4),
                kinds_end=total, novelty=novel, smell_path=path, **movement(shares[200:]))


def stopped(world, arm):
    """Placeholder only. A stopped arm supplies no evidence for any count."""
    return dict(world=world, arm=arm, invalid=True, dead=False, churn=0.0, churn_2=0.0,
                churn_1k=0.0, recurrence=None, states=0, state_class="invalid",
                novelty=0, kinds_end=0, smell_path=None)


def world_result(arms, variant="climate"):
    complete = not any(r["invalid"] for r in arms.values())
    result = {"complete": complete}
    baseline = max(arms[a]["churn"] for a in CONTROLS)
    controls_dead = all(arms[a]["dead"] for a in CONTROLS)
    for speed in ("fast", "slow"):
        loops = [arms[a] for a in VARIANTS[variant] if a.endswith("_" + speed)]
        if controls_dead and sum(r["dead"] for r in loops) >= 2:
            result[speed] = "uninformative"
        elif complete and sum(r["churn"] > baseline and r["churn"] >= 0.005
                              and r["churn_2"] >= 0.005 for r in loops) >= 2:
            result[speed] = "keeps"
        else:
            result[speed] = "not"
    return result


def verdict(results):
    if results.count("uninformative") >= 2:
        return "uninformative"
    keeps = results.count("keeps")
    if keeps >= 4:
        return "keeps_changing"
    return "no_effect" if keeps <= 1 else "mixed"


def summarize(rows, variant="climate"):
    worlds = {}
    for world in WORLDS:
        arms = {r["arm"]: r for r in rows if r["world"] == world}
        worlds[str(world)] = world_result(arms, variant)
    rich = [r for r in rows if not r["invalid"] and
            (r["state_class"] == "multi_state" or r["novelty"] >= 1)]
    controls = sum(r["arm"] in CONTROLS for r in rich)
    loops = len(rich) - controls
    return dict(verdict_fast=verdict([w["fast"] for w in worlds.values()]),
                verdict_slow=verdict([w["slow"] for w in worlds.values()]),
                worlds=worlds, rows=rows, richness_loop=loops, richness_control=controls,
                richer_than_seesaw=loops > 0)


def require(ok, message):
    if not ok:
        raise ValueError(message)


def unique(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, f"duplicate metadata key {key}")
        result[key] = value
    return result


def finite_number(token):
    number = float(token)
    require(math.isfinite(number), "nonfinite metadata")
    return number


def metadata(path, world, arm, variant="climate"):
    m = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique,
                   parse_constant=finite_number, parse_float=finite_number)
    require(isinstance(m, dict), "expected metadata object")
    invalid = m.get("invalid", False)
    require(type(invalid) is bool, "invalid must be boolean")
    # The contract also shows a minimal gate-stop record with only a reason.
    if invalid and "reason" in m and "world" not in m and "arm" not in m:
        m.update(world=world, arm=arm)
    require(type(m.get("world")) is int and m["world"] == world and m.get("arm") == arm,
            "wrong world or arm")
    tau = None if arm in CONTROLS else (1000 if arm.endswith("_fast") else 20000)
    expected = dict(mode="study", sample=1000, frame_every=10000, tau=tau,
                    kappa=6.0, food_sense=10.0)
    if not invalid:
        expected["steps"] = 300000
    if variant == "local":
        expected.update(variant="local", sigma=8.0)
    if arm not in CONTROLS:
        expected["matrix_seed"] = 2026122000 + int(arm.split("_")[0][-1])
    for key, value in expected.items():
        require(m.get(key, value) == value, f"wrong {key}")
    return m


def read_series(path, meta, variant="climate"):
    if "sha256" in meta:
        hashes = meta["sha256"]
        require(isinstance(hashes, dict) and
                hashes.get("series.npz") == hashlib.sha256(path.read_bytes()).hexdigest(),
                "series hash mismatch")
    invalid = meta.get("invalid", False)
    with np.load(path, allow_pickle=False) as archive:
        n = archive["t"].size
        require(n == 301 or (invalid and 1 <= n < 301), "wrong sample count")
        shapes = dict(t=(n,), body=(n,), food=(n,), gbar=(n, 8), mem=(n, 8),
                      smell=(n, 32), comp=(n, 50, 50), gcov=(n, 3), wmass=(n, 3),
                      ncells=(n,), resid=(n,), outside=(n,), mem_fine=(10 * n - 9, 8),
                      w1f=(32, 24), target=())
        if variant == "local":
            shapes.update(strength=(n,), smell_step=(n,))
        require(sorted(archive.files) == sorted(shapes), "wrong series members")
        s = {}
        for name, shape in shapes.items():
            a = archive[name]
            dtype = np.int64 if name in ("t", "ncells") else np.float64
            require(a.shape == shape and a.dtype == dtype, f"{name} shape or dtype")
            require(np.isfinite(a).all(), f"nonfinite {name}")
            s[name] = a
    require(np.array_equal(s["t"], 1000 * np.arange(n)), "wrong sample grid")
    require(s["target"] > 0, "nonpositive target")
    require(np.all((0 <= s["ncells"]) & (s["ncells"] <= 128**2)), "bad cell count")
    require(np.all(s["body"] > 0) and np.all(s["comp"] >= 0), "invalid living mass")
    for key in ("food", "resid", "outside"):
        require(np.all(s[key] >= 0), f"negative {key}")
    require(np.allclose(s["comp"].sum(axis=(1, 2)), s["body"], atol=0, rtol=1e-9),
            "composition total differs from body")
    require(np.array_equal(s["mem"], s["mem_fine"][::10]), "memory grids disagree")
    if variant == "local":
        require(np.all(s["strength"] >= 0), "negative strength")
        require(s["smell_step"][0] == 0 and np.all(s["smell_step"] >= 0), "bad smell_step")
        if meta["arm"] in CONTROLS:
            require(not s["smell_step"].any(), "changing control smell_step")
            expected = 1.0 if meta["arm"] == "fixed69" else 0.0
            require(np.allclose(s["strength"], expected, atol=0, rtol=1e-12),
                    "wrong control strength")
    if meta["arm"] in CONTROLS:
        require(not s["mem"].any() and not s["mem_fine"].any(), "control memory")
        require(np.all(s["smell"] == s["smell"][0]), "changing control smell")
        if meta["arm"] == "none":
            require(not s["smell"].any(), "nonzero smell for none")
        else:
            strength = np.linalg.norm(s["w1f"].T @ s["smell"][0])
            require(math.isclose(strength, s["target"], rel_tol=1e-12),
                    "target differs from fixed69 strength")
    if not invalid:
        total = s["body"] + s["food"]
        require(np.isfinite(total).all() and np.allclose(total, total[0], atol=0, rtol=1e-10),
                "total mass drift")
        require(0 <= meta.get("max_drift", 0) <= 1e-10, "reported drift")
        require(np.all(s["resid"] <= 1e-9), "off-plane residual")
        require(np.all(s["outside"] <= 1e-9 * s["body"]), "outside mass")
    return s


def directories(folder, expected):
    require(folder.is_dir() and not folder.is_symlink(), f"missing or linked {folder}")
    names = sorted(p.name for p in folder.iterdir() if p.is_dir() or p.is_symlink())
    require(names == sorted(expected), f"unexpected directories in {folder}: {names}")


def recount(root, variant="climate"):
    require(variant in VARIANTS, "unknown variant")
    arms = VARIANTS[variant]
    root = Path(root)
    directories(root, map(str, WORLDS))
    rows, warnings = [], []
    reference = None
    for world in WORLDS:
        box = root / str(world)
        require(not box.is_symlink(), f"linked world {world}")
        records = box / "records"
        directories(records, [str(world)])
        base = records / str(world)
        directories(base, arms)
        for arm in arms:
            folder = base / arm
            require(not folder.is_symlink(), f"linked arm {folder}")
            for name in ("meta.json", "series.npz"):
                path = folder / name
                require(path.is_file() and not path.is_symlink(), f"missing or linked {path}")
            try:
                meta = metadata(folder / "meta.json", world, arm, variant)
                s = read_series(folder / "series.npz", meta, variant)
                if reference is None:
                    reference = (s["w1f"], s["target"])
                require(np.array_equal(s["w1f"], reference[0]), "inconsistent w1f")
                require(s["target"] == reference[1], "inconsistent target")
                if meta.get("invalid", False):
                    rows.append(stopped(world, arm))
                    warnings.append(f"{world}/{arm} invalid: {meta.get('reason', 'gate stop')}")
                else:
                    rows.append(score_arm(world, arm, s, variant))
            except (ValueError, KeyError, TypeError, OSError, EOFError, zipfile.BadZipFile) as exc:
                raise ValueError(f"{world}/{arm}: {exc}") from exc
    return dict(core=summarize(rows, variant), warnings=warnings)


class RecountParser(argparse.ArgumentParser):
    def error(self, message):
        # Keep argument errors in the same JSON format as record errors.
        raise ValueError(message)


def main(argv=None):
    parser = RecountParser(allow_abbrev=False)
    parser.add_argument("collected")
    parser.add_argument("--variant", choices=VARIANTS, default="climate")
    try:
        args = parser.parse_args(None if argv is None else list(map(str, argv)))
        report = recount(args.collected, args.variant)
        print(json.dumps(report, sort_keys=True, allow_nan=False))
        return 0
    except Exception as exc:
        core = dict(verdict_fast="invalid", verdict_slow="invalid", worlds={}, rows=[],
                    richness_loop=0, richness_control=0, richer_than_seesaw=False)
        print(json.dumps(dict(core=core, warnings=[str(exc)]), sort_keys=True))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
