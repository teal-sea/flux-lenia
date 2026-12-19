"""Independently verify and score the registered late reading records.

Run with python -B -m late.audit OUT/records. Invalid inputs retain any
verified rows for diagnosis but never produce a study count or decision.
Every start must equal the archived state pinned in starts.json beside this
module, in addition to the internal hash, endpoint and schedule checks.
Arms are live, fixed, late (L, F, T). Dominance is an exact closing mean of
at least 9/10. Paired worlds have L and T, rescues L and T but not F,
regressions L and F but not T. Labels use counts over all five worlds and do
not imply pairing. Only the standard library and numpy; nothing is imported
from another scorer or from the engine. The late inputs are not part of the
records and are not read here.
"""

from fractions import Fraction
import hashlib
import json
import math
from pathlib import Path
import sys
from typing import NamedTuple

import numpy as np


SEEDS = range(61, 66)
ARMS = ("live", "fixed", "late")
GAINS = [10, 10, 10]
THRESHOLDS = [0.3, 0.3, 0.3]
GENOME = "c5f81ab67ae9b646e0d21f51684a42d94e1bbe8c73a97fbdc7b68e9acaa2f3cb"
STEPS = 300000
TIMES = np.arange(301, dtype=np.int64) * 1000
SERIES_FIELDS = ("share", "hybrid", "body", "food", "cover", "food_cv")
STATE = {"A": ((3, 128, 128), np.float64), "G": ((9, 128, 128), np.float64),
         "F": ((128, 128), np.float64)}
STEMS = ("initial",) + ARMS
FILES = {"series.npz", "meta.json"} | {f"{stem}.npz" for stem in STEMS}
CLOSE = slice(271, 301)  # steps 271,000 to 300,000 inclusive, 30 samples
DRIFT_LIMIT = 1e-12
MEASURE_TOL = 1e-12
COVER_DENSITY = 0.05
LAWN_MIN = 24
COVER_LAWN = 0.95
FOOD_CV_LAWN = 0.05
DOMINANCE = Fraction(9, 10)
PINS_PATH = Path(__file__).resolve().parent / "starts.json"
PIN_KEYS = ("file", "state")
HEX = frozenset("0123456789abcdef")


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


def _is_sha(value):
    return isinstance(value, str) and len(value) == 64 and set(value) <= HEX


def read_pins(path=PINS_PATH):
    """Return {seed: archived state digest} from the frozen starts file, strictly."""
    pins = read_json(Path(path))
    require(set(pins) == set(map(str, SEEDS)), "wrong seeds")
    states, files = {}, set()
    for seed in SEEDS:
        entry = pins[str(seed)]
        require(isinstance(entry, dict) and set(entry) == set(PIN_KEYS),
                f"wrong fields for {seed}")
        require(all(_is_sha(entry[k]) for k in PIN_KEYS), f"wrong digest for {seed}")
        states[seed] = entry["state"]
        files.add(entry["file"])
    require(len(set(states.values())) == len(SEEDS) and len(files) == len(SEEDS),
            "duplicate pinned start")
    return states


def _numbers(values, expected, name):
    require(isinstance(values, list) and len(values) == len(expected)
            and all(type(v) in (float, int) for v in values) and values == expected,
            f"wrong {name}")


def read_meta(path, seed):
    meta = read_json(path)
    expected = dict(seed=seed, species="SPECIES_001_OSCILLIS", genome_sha256=GENOME,
                    steps=STEPS, arms=list(ARMS))
    for key, value in expected.items():
        require(type(meta.get(key)) is type(value) and meta[key] == value, f"wrong {key}")
    _numbers(meta.get("gains"), GAINS, "gains")
    _numbers(meta.get("thresholds"), THRESHOLDS, "thresholds")
    sha = meta.get("sha256")
    require(isinstance(sha, dict) and set(sha) == set(STEMS), "wrong sha256 keys")
    require(list(sha) == list(STEMS), "wrong sha256 order")
    require(all(isinstance(v, str) and len(v) == 64 for v in sha.values()),
            "wrong sha256 values")
    start = meta.get("start_sha256")
    require(isinstance(start, list) and len(start) == len(ARMS)
            and all(isinstance(v, str) and len(v) == 64 for v in start),
            "wrong start_sha256")
    require(type(meta.get("max_drift")) in (int, float)
            and 0 <= meta["max_drift"] <= DRIFT_LIMIT, "invalid max_drift")
    return meta


def load_arrays(path, schema):
    arrays = {}
    try:
        with np.load(path, allow_pickle=False) as archive:
            require(isinstance(archive, np.lib.npyio.NpzFile), "not an npz archive")
            names = list(archive.files)
            require(len(names) == len(set(names)) and sorted(names) == sorted(schema),
                    "unexpected or missing arrays")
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
    schema = {f: ((len(ARMS), 301), np.float64) for f in SERIES_FIELDS}
    series = load_arrays(path, dict(schema, t=((301,), np.int64)))
    require(np.array_equal(series["t"], TIMES), "incorrect sample times")
    require(int(series["t"][-1]) == STEPS, "incorrect sample times")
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
    require(math.isfinite(drift) and drift <= DRIFT_LIMIT,
            f"mass drift {drift} exceeds {DRIFT_LIMIT}")
    return series, drift


def _state_digest(arrays):
    h = hashlib.sha256()
    for field in ("A", "G", "F"):
        h.update(arrays[field].astype("<f8", copy=False).tobytes(order="C"))
    return h.hexdigest()


def check_states(folder, meta, series):
    hashes = {}
    for name in STEMS:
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
            t_idx, arm_idx = 0, 0  # all arms agree at t=0, checked in read_series
        else:
            t_idx, arm_idx = 300, ARMS.index(name)
        for field, value in measured.items():
            require(math.isfinite(value), f"{name} nonfinite {field}")
            stored = float(series[field][arm_idx, t_idx])
            require(abs(stored - value) <= MEASURE_TOL,
                    f"{name} {field} disagrees with state")
    initial_hash = hashes["initial"]
    require(meta["start_sha256"] == [initial_hash] * len(ARMS), "start_sha256 mismatch")
    require(len(set(hashes.values())) == len(STEMS),
            "duplicate state within world (an arm equals the start or another arm)")
    return hashes


def finish(samples):
    """Exact arithmetic mean of binary64 samples, kept rational until reporting."""
    ratios = [float(x).as_integer_ratio() for x in samples]
    require(len(ratios) == 30, "closing window must hold 30 samples")
    scale = max(d for _, d in ratios)
    total = sum(n * (scale // d) for n, d in ratios)
    return Fraction(total, scale * len(ratios))


def _is_lawn(cover_row, food_cv_row):
    flagged = (cover_row[CLOSE] >= COVER_LAWN) | (food_cv_row[CLOSE] <= FOOD_CV_LAWN)
    return int(np.sum(flagged)) >= LAWN_MIN


class Scored(NamedTuple):
    """A public row and the exact dominance flags (L, F, T) it was derived from."""
    row: dict
    dominant: tuple


def score(seed, series, drift):
    share = series["share"]
    live, fixed, late = (finish(share[i, CLOSE]) for i in range(len(ARMS)))
    L, F, T = (mean >= DOMINANCE for mean in (live, fixed, late))
    lawns = [_is_lawn(series["cover"][i], series["food_cv"][i]) for i in range(len(ARMS))]
    row = dict(seed=seed, max_drift=drift,
               live_mean=float(live), fixed_mean=float(fixed), late_mean=float(late),
               late_minus_fixed=float(late - fixed), live_minus_late=float(live - late),
               paired=L and T, rescue=L and T and not F, regression=L and F and not T,
               lawn=lawns)
    return Scored(row, (L, F, T))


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
    hashes = check_states(folder, meta, series)  # endpoint errors take precedence
    require(meta["max_drift"] == drift,
            f"max_drift {meta['max_drift']!r} disagrees with series drift {drift!r}")
    return score(seed, series, drift), hashes


def _counts(scored):
    """Dominant finishes per arm over all five worlds, in arm order."""
    return tuple(sum(s.dominant[i] for s in scored) for i in range(len(ARMS)))


def _verdict(scored, errors):
    if errors or len(scored) != len(SEEDS):
        return "invalid"
    live, fixed, late = _counts(scored)
    if live < 4:
        return "baseline_missing"
    if late >= 4 and fixed >= 4:
        return "both_constants"
    if late >= 4:
        return "late_sufficient"
    if fixed >= 4:
        return "initial_only"
    return "live_only"


def report(scored, errors):
    v = _verdict(scored, errors)
    rows = [s.row for s in scored]
    result = dict(errors=errors, results=rows, live_count=None, fixed_count=None,
                  late_count=None, paired=None, rescues=None, regressions=None,
                  lawns=None, verdict=v)
    if v != "invalid":
        live, fixed, late = _counts(scored)
        result.update(
            live_count=live, fixed_count=fixed, late_count=late,
            paired=sum(r["paired"] for r in rows),
            rescues=sum(r["rescue"] for r in rows),
            regressions=sum(r["regression"] for r in rows),
            lawns=sum(any(r["lawn"]) for r in rows),
        )
    return result


def audit(root, starts=None):
    """Score OUT/records. starts overrides the module pins file, for isolated tests only."""
    root = Path(root)
    scored, errors, owners = [], [], {}
    invalid = (OSError, ValueError, KeyError, TypeError, ArithmeticError, RecursionError)
    try:
        pins = read_pins(PINS_PATH if starts is None else starts)
    except invalid as exc:
        return report([], [f"starts: {exc}"])
    try:
        require(root.is_dir() and not root.is_symlink(), "missing or linked records directory")
        extra = {path.name for path in root.iterdir()} - set(map(str, SEEDS))
        if extra:
            errors.append(f"unexpected records {sorted(extra)}")
    except (OSError, ValueError) as exc:
        return report([], [str(exc)])
    for seed in SEEDS:
        try:
            with np.errstate(over="raise", divide="raise", invalid="raise"):
                world, hashes = audit_world(root / str(seed), seed)
            for stem, digest in hashes.items():
                owners.setdefault(digest, []).append(f"{seed}/{stem}")
            require(hashes["initial"] == pins[seed],
                    f"initial state {hashes['initial']} does not match archived start "
                    f"{pins[seed]}")
            scored.append(world)
        except invalid as exc:
            errors.append(f"{seed}: {exc}")
    for places in owners.values():
        if len(places) > 1:
            kind = "initial" if all(p.endswith("/initial") for p in places) else "state"
            errors.append(f"duplicate {kind} across seeds {places}")
    return report(scored, errors)


def main():
    if len(sys.argv) != 2:
        print(json.dumps(report([], ["usage: python -B -m late.audit OUT/records"])))
        return 2
    result = audit(sys.argv[1])
    print(json.dumps(result, allow_nan=False))
    return 1 if result["verdict"] == "invalid" else 0


if __name__ == "__main__":
    sys.exit(main())
