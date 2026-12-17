"""Independently verify and score the registered density records.

Run with python -B -m density.audit OUT/records. Invalid inputs retain any
verified rows for diagnosis but never produce a study count or decision.
"""

from fractions import Fraction
import hashlib
import json
import math
from pathlib import Path
import sys

import numpy as np


SEEDS = range(61, 66)
ARMS = ("normal_off", "normal_on", "free_off", "free_on")
GENOME = "c5f81ab67ae9b646e0d21f51684a42d94e1bbe8c73a97fbdc7b68e9acaa2f3cb"
TIMES = np.arange(301, dtype=np.int64) * 1000
SERIES_FIELDS = ("body", "food", "share", "hybrid", "cover", "food_cv")
STATE = {"A": ((3, 128, 128), np.float64), "G": ((9, 128, 128), np.float64),
         "F": ((128, 128), np.float64)}
FILES = {"series.npz", "meta.json", "initial.npz"} | {f"{arm}.npz" for arm in ARMS}
DRIFT_LIMIT = 1e-12
MEASURE_TOL = 1e-12
COVER_DENSITY = 0.05
LAWN_MIN = 24
COVER_LAWN = 0.95
FOOD_CV_LAWN = 0.05


def require(condition, message):
    if not condition:
        raise ValueError(message)


def unique_fields(pairs):
    obj = {}
    for key, value in pairs:
        require(key not in obj, f"duplicate field {key}")
        obj[key] = value
    return obj


def finite_float(token):
    value = float(token)
    require(math.isfinite(value), f"nonfinite number {token}")
    return value


def read_json(path):
    require(path.is_file() and not path.is_symlink(), f"missing or linked {path.name}")
    obj = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique_fields,
                     parse_constant=finite_float, parse_float=finite_float)
    require(isinstance(obj, dict), f"{path.name} must be an object")
    return obj


def read_meta(path, seed):
    meta = read_json(path)
    expected = dict(seed=seed, species="SPECIES_001_OSCILLIS", genome_sha256=GENOME,
                    steps=300000, arms=list(ARMS))
    for key, value in expected.items():
        require(type(meta.get(key)) is type(value) and meta[key] == value, f"wrong {key}")
    gains = meta["gains"]
    require(isinstance(gains, list) and gains == [0, 10, 0, 10]
            and all(type(g) in (float, int) for g in gains), "wrong gains")
    thresholds = meta["thresholds"]
    require(isinstance(thresholds, list) and thresholds == [0.3, 0.3, 0, 0]
            and all(type(t) in (float, int) for t in thresholds), "wrong thresholds")
    sha = meta.get("sha256")
    expected_stems = {"initial"} | set(ARMS)
    require(isinstance(sha, dict) and set(sha.keys()) == expected_stems, "wrong sha256 keys")
    require(all(isinstance(v, str) and len(v) == 64 for v in sha.values()), "wrong sha256 values")
    start = meta.get("start_sha256")
    require(isinstance(start, list) and len(start) == len(ARMS), "wrong start_sha256")
    require(type(meta.get("max_drift")) in (int, float)
            and 0 <= meta["max_drift"] <= DRIFT_LIMIT, "invalid max_drift")
    return meta


def load_arrays(path, schema):
    arrays = {}
    try:
        with np.load(path, allow_pickle=False) as archive:
            require(sorted(archive.files) == sorted(schema), "unexpected or missing arrays")
            for name, (shape, dtype) in schema.items():
                a = archive[name]
                require(a.shape == shape, f"wrong {name} shape {a.shape}")
                require(a.dtype.type is dtype, f"wrong {name} dtype {a.dtype}")
                require(np.isfinite(a).all(), f"nonfinite {name}")
                arrays[name] = a
    except Exception as exc:
        raise ValueError(f"{path.name}: {exc}") from exc
    return arrays


def read_series(path):
    schema = {f: ((4, 301), np.float64) for f in SERIES_FIELDS}
    series = load_arrays(path, dict(schema, t=((301,), np.int64)))
    require(np.array_equal(series["t"], TIMES), "incorrect sample times")
    for field in SERIES_FIELDS:
        a = series[field]
        require(np.all(a[:, 0] == a[0, 0]), f"{field} differs at initial")
    for field in ("share", "hybrid"):
        a = series[field]
        require(np.all((0 <= a) & (a <= 1)), f"invalid {field}")
    require(np.all(series["body"] > 0), "nonpositive body")
    require(np.all(series["food"] >= 0), "negative food")
    require(np.all((0 <= series["cover"]) & (series["cover"] <= 1)), "invalid cover")
    require(np.all(series["food_cv"] >= 0), "invalid food_cv")
    total = series["body"] + series["food"]
    initial = total[0, 0]
    drift = float(np.max(np.abs(total - initial) / initial))
    require(drift <= DRIFT_LIMIT, f"mass drift {drift} exceeds {DRIFT_LIMIT}")
    return series, drift


def _state_digest(arrays):
    h = hashlib.sha256()
    for field in ("A", "G", "F"):
        h.update(arrays[field].astype("<f8", copy=False).tobytes(order="C"))
    return h.hexdigest()


def check_states(folder, meta, series):
    stems = ["initial"] + list(ARMS)
    hashes = {}
    for name in stems:
        arrays = load_arrays(folder / f"{name}.npz", STATE)
        hashes[name] = _state_digest(arrays)
        require(meta["sha256"][name] == hashes[name], f"{name} sha256 mismatch")
        require(np.all(arrays["A"] >= 0) and np.all(arrays["F"] >= 0),
                f"{name} negative density")
        mass = arrays["A"].sum(axis=0)
        body = float(mass.sum())
        require(body > 0, f"{name} nonpositive body")
        ancestry = np.clip((1 + arrays["G"][-1]) / 2, 0, 1)
        mixed = (ancestry > .1) & (ancestry < .9)
        food = arrays["F"]
        food_mean = float(food.mean())
        food_cv = 0.0 if not np.any(food) else float(food.std() / food_mean)
        measured = dict(body=body, food=float(food.sum()),
                        share=float((mass * ancestry).sum() / body),
                        hybrid=float(mass[mixed].sum() / body),
                        cover=float(np.mean(mass >= COVER_DENSITY)), food_cv=food_cv)
        if name == "initial":
            t_idx, arm_idx = 0, 0
        else:
            t_idx, arm_idx = 300, ARMS.index(name)
        for field, value in measured.items():
            require(math.isfinite(value), f"{name} nonfinite {field}")
            stored = float(series[field][arm_idx, t_idx])
            require(abs(stored - value) <= MEASURE_TOL,
                    f"{name} {field} disagrees with state")
    initial_hash = hashes["initial"]
    require(meta["start_sha256"] == [initial_hash] * len(ARMS), "start_sha256 mismatch")
    return initial_hash


def finish(samples):
    """Keep the exact integer ratio through comparisons and paired differences."""
    ratios = [float(x).as_integer_ratio() for x in samples]
    scale = max(d for _, d in ratios)
    total = sum(n * (scale // d) for n, d in ratios)
    return Fraction(total, scale * len(ratios))


def _is_lawn(cover_row, food_cv_row):
    final_cover = cover_row[271:301]
    final_food_cv = food_cv_row[271:301]
    count = int(np.sum((final_cover >= COVER_LAWN) | (final_food_cv <= FOOD_CV_LAWN)))
    return count >= LAWN_MIN


def score(seed, series, drift):
    share = series["share"]
    cover = series["cover"]
    food_cv = series["food_cv"]
    half = Fraction(1, 2)
    means = [finish(share[i, 271:301]) for i in range(4)]
    normal_off, normal_on, free_off, free_on = means
    controls = normal_off < half < normal_on
    retained_flip = controls and free_off < half < free_on
    paired = (normal_on - normal_off) - (free_on - free_off)
    lost_a_win = controls and free_on < half and paired > 0
    lawns = [_is_lawn(cover[i], food_cv[i]) for i in range(4)]
    row = dict(seed=seed, max_drift=drift,
               controls_reproduced=controls,
               retained_flip=retained_flip,
               lost_a_win=lost_a_win,
               paired_interaction=float(paired),
               lawn=lawns)
    for i, arm in enumerate(ARMS):
        row[f"{arm}_mean"] = float(means[i])
    return row


def audit_world(folder, seed):
    require(seed in SEEDS and folder.name == str(seed), "wrong seed")
    require(folder.is_dir() and not folder.is_symlink(), "missing or linked folder")
    files = {path.name for path in folder.iterdir()}
    require(files == FILES, f"missing or unexpected files {sorted(files ^ FILES)}")
    for name in FILES:
        path = folder / name
        require(path.is_file() and not path.is_symlink(), f"invalid or linked {name}")
    meta = read_meta(folder / "meta.json", seed)
    series, drift = read_series(folder / "series.npz")
    initial_hash = check_states(folder, meta, series)  # endpoint errors take precedence
    require(meta["max_drift"] == drift,
            f"max_drift {meta['max_drift']!r} disagrees with series drift {drift!r}")
    return score(seed, series, drift), initial_hash


def _verdict(rows, errors):
    if errors or len(rows) < len(SEEDS):
        return "invalid"
    n_controls = sum(r["controls_reproduced"] for r in rows)
    if n_controls < 4:
        return "baseline_missing"
    if any(any(r["lawn"]) for r in rows):
        return "habitat_changed"
    if sum(r["retained_flip"] for r in rows) >= 4:
        return "flip_survives"
    if sum(r["lost_a_win"] for r in rows) >= 4:
        return "A_win_lost"
    return "mixed"


def report(rows, errors):
    v = _verdict(rows, errors)
    result = dict(errors=errors, results=rows,
                  controls=None, retained=None, lost=None, lawns=None, verdict=v)
    if v != "invalid":
        result.update(
            controls=sum(r["controls_reproduced"] for r in rows),
            retained=sum(r["retained_flip"] for r in rows),
            lost=sum(r["lost_a_win"] for r in rows),
            lawns=sum(any(r["lawn"]) for r in rows),
        )
    return result


def audit(root):
    root = Path(root)
    rows, errors, starts = [], [], {}
    try:
        require(root.is_dir() and not root.is_symlink(), "missing or linked records directory")
        extra = {path.name for path in root.iterdir()} - set(map(str, SEEDS))
        if extra:
            errors.append(f"unexpected records {sorted(extra)}")
    except (OSError, ValueError) as exc:
        return report([], [str(exc)])
    invalid = (OSError, ValueError, KeyError, TypeError, ArithmeticError, RecursionError)
    for seed in SEEDS:
        try:
            with np.errstate(over="raise", divide="raise", invalid="raise"):
                row, initial_hash = audit_world(root / str(seed), seed)
            rows.append(row)
            starts.setdefault(initial_hash, []).append(seed)
        except invalid as exc:
            errors.append(f"{seed}: {exc}")
    for seeds in starts.values():
        if len(seeds) > 1:
            errors.append(f"duplicate initial state across seeds {seeds}")
    return report(rows, errors)


def main():
    if len(sys.argv) != 2:
        print(json.dumps(report([], ["usage: python -B -m density.audit OUT/records"])))
        return 2
    result = audit(sys.argv[1])
    print(json.dumps(result, allow_nan=False))
    return 1 if result["verdict"] == "invalid" else 0


if __name__ == "__main__":
    sys.exit(main())
