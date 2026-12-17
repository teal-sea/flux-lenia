"""Independent offline crosscheck of the rejected OSCILLIS archive comparison.

Usage: python -B crosscheck.py NEW_RECORDS EARLIER_RECORDS

NEW_RECORDS holds the locality batch (arms blind, local, mean). EARLIER_RECORDS
holds the density archive (arms normal_off, normal_on, free_off, free_on).
Self-contained: standard library and numpy only, no project imports. Each set
is validated first by rules that follow its own audit; any invalid input
prints a JSON error object and exits 1. Archive mismatches are reported as
data, not errors. This is a descriptive check, not a gate, and never changes
the registered return status.

Threshold rule: every share, cover and food_cv comparison is made exactly
between the stored binary64 value and the stated rational threshold (9/10,
1/2, 19/20, 1/20), never against a rounded binary literal. The output also
counts any sample where the binary literal comparison would have disagreed.
"""

from fractions import Fraction
import hashlib
import json
import math
from pathlib import Path
import sys

import numpy as np


SEEDS = tuple(range(61, 66))
GENOME = "c5f81ab67ae9b646e0d21f51684a42d94e1bbe8c73a97fbdc7b68e9acaa2f3cb"
SPECIES = "SPECIES_001_OSCILLIS"
STEPS = 300000
TIMES = np.arange(301, dtype=np.int64) * 1000
CLOSE = slice(271, 301)
SERIES_FIELDS = ("share", "hybrid", "body", "food", "cover", "food_cv")
STATE = {"A": ((3, 128, 128), np.float64), "G": ((9, 128, 128), np.float64),
         "F": ((128, 128), np.float64)}
DRIFT_LIMIT = 1e-12
MEASURE_TOL = 1e-12
COVER_DENSITY = 0.05

HALF = Fraction(1, 2)
DOMINANCE = Fraction(9, 10)
HIGH_COVER = Fraction(19, 20)
LOW_FOOD_CV = Fraction(1, 20)
FLAG_MIN = 24

NEW = dict(label="new", arms=("blind", "local", "mean"), gains=[0, 10, 10],
           thresholds=[0.3, 0.3, 0.3], distinct_states=True)
OLD = dict(label="earlier", arms=("normal_off", "normal_on", "free_off", "free_on"),
           gains=[0, 10, 0, 10], thresholds=[0.3, 0.3, 0, 0], distinct_states=False)
PAIRS = (("normal_off", "blind"), ("normal_on", "local"))

# Count of threshold comparisons where the binary64 literal would disagree with
# the exact rational comparison. Filled during the run, reported at the end.
AMBIGUOUS = {"share_ge_9_10": 0, "share_vs_1_2": 0, "cover_ge_19_20": 0,
             "food_cv_le_1_20": 0}


class Invalid(Exception):
    pass


def require(cond, message):
    if not cond:
        raise Invalid(message)


# ---------------------------------------------------------------- reading


def _unique(pairs):
    obj = {}
    for key, value in pairs:
        require(key not in obj, f"duplicate field {key}")
        obj[key] = value
    return obj


def _finite(token):
    value = float(token)
    require(math.isfinite(value), f"nonfinite number {token}")
    return value


def read_json(path, where):
    require(path.is_file() and not path.is_symlink(), f"{where}: missing or linked file")
    try:
        obj = json.loads(path.read_bytes().decode("utf-8"), object_pairs_hook=_unique,
                         parse_constant=_finite, parse_float=_finite)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise Invalid(f"{where}: unreadable JSON ({type(exc).__name__})") from None
    require(isinstance(obj, dict), f"{where}: not an object")
    return obj


def load_npz(path, schema, where):
    require(path.is_file() and not path.is_symlink(), f"{where}: missing or linked file")
    out = {}
    try:
        with np.load(path, allow_pickle=False) as archive:
            require(isinstance(archive, np.lib.npyio.NpzFile), f"{where}: not an npz archive")
            names = list(archive.files)
            require(len(names) == len(set(names)) and sorted(names) == sorted(schema),
                    f"{where}: unexpected or missing arrays {sorted(names)}")
            for name, (shape, dtype) in schema.items():
                a = archive[name]
                require(a.shape == shape, f"{where}: wrong {name} shape {a.shape}")
                require(a.dtype.type is dtype, f"{where}: wrong {name} dtype {a.dtype}")
                require(bool(np.isfinite(a).all()), f"{where}: nonfinite {name}")
                out[name] = a
    except Invalid:
        raise
    except Exception as exc:  # zip, header or pickle refusal; hide paths
        raise Invalid(f"{where}: unreadable npz ({type(exc).__name__})") from None
    return out


def digest(arrays):
    h = hashlib.sha256()
    for field in ("A", "G", "F"):
        h.update(arrays[field].astype("<f8", copy=False).tobytes(order="C"))
    return h.hexdigest()


def exact_mean(values):
    values = [Fraction(float(v)) for v in values]
    return sum(values, Fraction(0)) / len(values)


def ge(value, threshold, literal, key):
    exact = Fraction(float(value)) >= threshold
    if exact != (float(value) >= literal):
        AMBIGUOUS[key] += 1
    return exact


def le(value, threshold, literal, key):
    exact = Fraction(float(value)) <= threshold
    if exact != (float(value) <= literal):
        AMBIGUOUS[key] += 1
    return exact


def winner(mean):
    return "A" if mean > HALF else "B" if mean < HALF else "tie"


# ------------------------------------------------------------- validation


def read_meta(folder, seed, spec, where):
    meta = read_json(folder / "meta.json", f"{where}/meta.json")
    stems = ("initial",) + spec["arms"]
    expect = dict(seed=seed, species=SPECIES, genome_sha256=GENOME, steps=STEPS,
                  arms=list(spec["arms"]))
    for key, value in expect.items():
        require(type(meta.get(key)) is type(value) and meta[key] == value,
                f"{where}/meta.json: wrong {key}")
    for key in ("gains", "thresholds"):
        v = meta.get(key)
        require(isinstance(v, list) and all(type(x) in (int, float) for x in v)
                and v == spec[key], f"{where}/meta.json: wrong {key}")
    sha = meta.get("sha256")
    require(isinstance(sha, dict) and set(sha) == set(stems)
            and all(isinstance(x, str) and len(x) == 64 for x in sha.values()),
            f"{where}/meta.json: wrong sha256")
    start = meta.get("start_sha256")
    require(isinstance(start, list) and len(start) == len(spec["arms"])
            and all(isinstance(x, str) and len(x) == 64 for x in start),
            f"{where}/meta.json: wrong start_sha256")
    drift = meta.get("max_drift")
    require(type(drift) in (int, float) and 0 <= drift <= DRIFT_LIMIT,
            f"{where}/meta.json: invalid max_drift")
    return meta


def read_series(folder, spec, where):
    n = len(spec["arms"])
    schema = {f: ((n, 301), np.float64) for f in SERIES_FIELDS}
    s = load_npz(folder / "series.npz", dict(schema, t=((301,), np.int64)),
                 f"{where}/series.npz")
    require(np.array_equal(s["t"], TIMES), f"{where}/series.npz: wrong sample times")
    for f in SERIES_FIELDS:
        require(bool(np.all(s[f][:, 0] == s[f][0, 0])), f"{where}/series.npz: {f} differs at 0")
    for f in ("share", "hybrid", "cover"):
        require(bool(np.all((s[f] >= 0) & (s[f] <= 1))), f"{where}/series.npz: invalid {f}")
    require(bool(np.all(s["body"] > 0)), f"{where}/series.npz: nonpositive body")
    require(bool(np.all(s["food"] >= 0)), f"{where}/series.npz: negative food")
    require(bool(np.all(s["food_cv"] >= 0)), f"{where}/series.npz: invalid food_cv")
    total = s["body"] + s["food"]
    drift = float(np.max(np.abs(total - total[0, 0]) / total[0, 0]))
    require(math.isfinite(drift) and drift <= DRIFT_LIMIT, f"{where}: mass drift {drift}")
    return s, drift


def check_world(root, seed, spec):
    where = f"{spec['label']} records/{seed}"
    folder = root / str(seed)
    require(folder.is_dir() and not folder.is_symlink(), f"{where}: missing or linked folder")
    stems = ("initial",) + spec["arms"]
    want = {"meta.json", "series.npz"} | {f"{x}.npz" for x in stems}
    have = {p.name for p in folder.iterdir()}
    require(have == want, f"{where}: missing or unexpected files {sorted(have ^ want)}")
    meta = read_meta(folder, seed, spec, where)
    series, drift = read_series(folder, spec, where)
    states, hashes = {}, {}
    for stem in stems:
        a = load_npz(folder / f"{stem}.npz", STATE, f"{where}/{stem}.npz")
        hashes[stem] = digest(a)
        require(hashes[stem] == meta["sha256"][stem], f"{where}: {stem} sha256 mismatch")
        require(bool(np.all(a["A"] >= 0) and np.all(a["F"] >= 0)),
                f"{where}: {stem} negative density")
        mass = a["A"].sum(axis=0)
        body = float(mass.sum())
        require(body > 0, f"{where}: {stem} nonpositive body")
        anc = np.clip((1 + a["G"][-1]) / 2, 0, 1)
        mixed = (anc > .1) & (anc < .9)
        food = a["F"]
        measured = dict(body=body, food=float(food.sum()),
                        share=float((mass * anc).sum() / body),
                        hybrid=float(mass[mixed].sum() / body),
                        cover=float(np.mean(mass >= COVER_DENSITY)),
                        food_cv=0.0 if not np.any(food) else float(food.std() / food.mean()))
        t, i = (0, 0) if stem == "initial" else (300, spec["arms"].index(stem))
        for f, v in measured.items():
            require(math.isfinite(v) and abs(float(series[f][i, t]) - v) <= MEASURE_TOL,
                    f"{where}: {stem} {f} disagrees with state")
        if stem == "initial":
            states = a
    require(meta["start_sha256"] == [hashes["initial"]] * len(spec["arms"]),
            f"{where}: start_sha256 mismatch")
    if spec["distinct_states"]:
        require(len(set(hashes.values())) == len(stems), f"{where}: duplicate state in world")
    require(meta["max_drift"] == drift, f"{where}: max_drift disagrees with series")
    return dict(meta=meta, series=series, hashes=hashes, initial=states,
                within_batch=dict(
                    start_sha256_all_equal_initial=meta["start_sha256"]
                    == [hashes["initial"]] * len(spec["arms"]),
                    initial_samples_equal_across_arms=all(
                        bool(np.all(series[f][:, 0] == series[f][0, 0]))
                        for f in SERIES_FIELDS)))


def load_set(root, spec):
    root = Path(root)
    require(root.is_dir() and not root.is_symlink(),
            f"{spec['label']} records: missing or linked directory")
    extra = {p.name for p in root.iterdir()} - {str(s) for s in SEEDS}
    require(not extra, f"{spec['label']} records: unexpected entries {sorted(extra)}")
    worlds = {s: check_world(root, s, spec) for s in SEEDS}
    owners = {}
    for s, w in worlds.items():
        for stem, h in w["hashes"].items():
            owners.setdefault(h, []).append(f"{s}/{stem}")
    for places in owners.values():
        require(len(places) == 1, f"{spec['label']} records: duplicate state {places}")
    return worlds


# ---------------------------------------------------------------- metrics


def crossing(share):
    """Earliest sampled step with share >= 9/10 and whether it held afterwards."""
    hit = np.array([ge(x, DOMINANCE, 0.9, "share_ge_9_10") for x in share])
    idx = np.nonzero(hit)[0]
    if idx.size == 0:
        return None, None, 0
    first = int(idx[0])
    return int(TIMES[first]), bool(hit[first:].all()), int(hit.sum())


def arm_row(series, i):
    share, cover, cv = series["share"][i], series["cover"][i], series["food_cv"][i]
    step, held, n90 = crossing(share)
    close_mean = exact_mean(share[CLOSE])
    for x in share[CLOSE]:
        ge(x, HALF, 0.5, "share_vs_1_2")
    high = [ge(x, HIGH_COVER, 0.95, "cover_ge_19_20") for x in cover]
    low = [le(x, LOW_FOOD_CV, 0.05, "food_cv_le_1_20") for x in cv]
    flagged = sum(h or l for h, l in zip(high[CLOSE], low[CLOSE]))
    return dict(
        earliest_step_share_ge_90pct=step,
        stayed_ge_90pct_after_earliest=held,
        samples_share_ge_90pct=n90,
        closing_share_mean=float(close_mean),
        closing_share_mean_exact=str(close_mean),
        closing_winner=winner(close_mean),
        closing_cover_mean=float(exact_mean(cover[CLOSE])),
        closing_food_cv_mean=float(exact_mean(cv[CLOSE])),
        closing_high_cover_samples=int(sum(high[CLOSE])),
        all_high_cover_samples=int(sum(high)),
        max_cover=float(np.max(cover)),
        closing_low_food_cv_samples=int(sum(low[CLOSE])),
        closing_flagged_samples=int(flagged),
        habitat_flag=flagged >= FLAG_MIN,
    )


def start_compare(new_init, old_init, new_hashes, new_meta, old_hashes, old_meta):
    fields = {}
    for f in ("A", "G", "F"):
        a, b = new_init[f], old_init[f]
        bits = a.view(np.uint64) != b.view(np.uint64)
        fields[f] = dict(entries=int(a.size), differing_entries=int(bits.sum()),
                         value_differing_entries=int(np.sum(a != b)),
                         max_abs_delta=float(np.max(np.abs(a - b))),
                         bytes_equal=a.tobytes() == b.tobytes())
    nb = b"".join(new_init[f].astype("<f8").tobytes() for f in ("A", "G", "F"))
    ob = b"".join(old_init[f].astype("<f8").tobytes() for f in ("A", "G", "F"))
    return dict(
        new_initial_sha256=new_hashes["initial"],
        new_meta_initial_sha256=new_meta["sha256"]["initial"],
        new_hash_matches_meta=new_hashes["initial"] == new_meta["sha256"]["initial"],
        earlier_initial_sha256=old_hashes["initial"],
        earlier_meta_initial_sha256=old_meta["sha256"]["initial"],
        earlier_hash_matches_meta=old_hashes["initial"] == old_meta["sha256"]["initial"],
        hashes_equal=new_hashes["initial"] == old_hashes["initial"],
        exact_bytes_equal=nb == ob,
        fields=fields,
        max_abs_delta_any=max(v["max_abs_delta"] for v in fields.values()),
    )


def control_compare(old_s, i, old_hash, new_s, j, new_hash):
    a, b = old_s["share"][i], new_s["share"][j]
    bits = np.nonzero(a.view(np.uint64) != b.view(np.uint64))[0]
    diffs = [abs(Fraction(float(x)) - Fraction(float(y))) for x, y in zip(a, b)]
    peak = max(diffs)
    peak_idx = [k for k, d in enumerate(diffs) if d == peak]
    om, nm = exact_mean(a[CLOSE]), exact_mean(b[CLOSE])
    return dict(
        earlier_end_sha256=old_hash, new_end_sha256=new_hash,
        end_state_equal=old_hash == new_hash,
        share_series_bytes_equal=a.tobytes() == b.tobytes(),
        differing_share_samples=int(bits.size),
        earliest_differing_share_step=int(TIMES[bits[0]]) if bits.size else None,
        peak_abs_share_diff_points=float(100 * peak),
        peak_abs_share_diff_step=int(TIMES[peak_idx[0]]),
        peak_abs_share_diff_ties=len(peak_idx),
        earlier_closing_share_points=float(100 * om),
        new_closing_share_points=float(100 * nm),
        closing_new_minus_earlier_points=float(100 * (nm - om)),
        closing_new_minus_earlier_exact=str(nm - om),
        earlier_winner=winner(om), new_winner=winner(nm),
        same_winner=winner(om) == winner(nm),
    )


def seed_row(seed, new, old):
    n, o = new[seed], old[seed]
    arms = {arm: arm_row(n["series"], i) for i, arm in enumerate(NEW["arms"])}
    ls, ms = arms["local"]["earliest_step_share_ge_90pct"], arms["mean"]["earliest_step_share_ge_90pct"]
    controls = {}
    for old_arm, new_arm in PAIRS:
        controls[f"{old_arm}_vs_{new_arm}"] = control_compare(
            o["series"], OLD["arms"].index(old_arm), o["hashes"][old_arm],
            n["series"], NEW["arms"].index(new_arm), n["hashes"][new_arm])
    return dict(
        seed=seed,
        start=start_compare(n["initial"], o["initial"], n["hashes"], n["meta"],
                            o["hashes"], o["meta"]),
        within_batch=dict(new=n["within_batch"], earlier=o["within_batch"],
                          new_matched=all(n["within_batch"].values()),
                          earlier_matched=all(o["within_batch"].values())),
        initial_a_share=dict(new=float(n["series"]["share"][0, 0]),
                             earlier=float(o["series"]["share"][0, 0])),
        arms=arms,
        local_minus_mean_earliest_90pct_step=None if ls is None or ms is None else ls - ms,
        controls=controls,
    )


def _median(xs):
    xs = [x for x in xs if x is not None]
    return float(np.median(xs)) if xs else None


def summarize(rows):
    pairs = [f"{o}_vs_{n}" for o, n in PAIRS]
    ctl = [r["controls"][p] for r in rows for p in pairs]
    peak = max(ctl, key=lambda c: c["peak_abs_share_diff_points"])
    peak_at = next((r["seed"], p) for r in rows for p in pairs if r["controls"][p] is peak)
    def span(arm, key):
        v = [r["arms"][arm][key] for r in rows]
        return [min(v), max(v)]
    def cspan(pair):
        v = [r["controls"][pair]["closing_new_minus_earlier_points"] for r in rows]
        return [min(v), max(v)]
    return dict(
        seeds=len(rows),
        archive_start_hash_matches=sum(r["start"]["hashes_equal"] for r in rows),
        archive_start_mismatched_seeds=[r["seed"] for r in rows if not r["start"]["hashes_equal"]],
        meta_hash_checks_passed=sum(r["start"]["new_hash_matches_meta"]
                                    and r["start"]["earlier_hash_matches_meta"] for r in rows),
        within_batch_matched_new=sum(r["within_batch"]["new_matched"] for r in rows),
        max_abs_start_delta={f: max(r["start"]["fields"][f]["max_abs_delta"] for r in rows)
                             for f in ("A", "G", "F")},
        earliest_90pct_step_median={a: _median([r["arms"][a]["earliest_step_share_ge_90pct"]
                                                for r in rows]) for a in NEW["arms"]},
        reached_90pct={a: sum(r["arms"][a]["earliest_step_share_ge_90pct"] is not None
                              for r in rows) for a in NEW["arms"]},
        stayed_after_reaching={a: sum(bool(r["arms"][a]["stayed_ge_90pct_after_earliest"])
                                      for r in rows) for a in NEW["arms"]},
        local_earlier_than_mean=sum((r["local_minus_mean_earliest_90pct_step"] or 0) < 0
                                    for r in rows),
        local_minus_mean_step_median=_median([r["local_minus_mean_earliest_90pct_step"]
                                              for r in rows]),
        closing_cover_mean_range={a: span(a, "closing_cover_mean") for a in NEW["arms"]},
        closing_food_cv_mean_range={a: span(a, "closing_food_cv_mean") for a in NEW["arms"]},
        habitat_flags={a: [r["seed"] for r in rows if r["arms"][a]["habitat_flag"]]
                       for a in NEW["arms"]},
        control_end_states_equal=sum(c["end_state_equal"] for c in ctl),
        control_comparisons=len(ctl),
        control_earliest_differing_steps=sorted({c["earliest_differing_share_step"]
                                                 for c in ctl}, key=lambda x: (x is None, x)),
        control_peak=dict(seed=peak_at[0], pair=peak_at[1],
                          points=peak["peak_abs_share_diff_points"],
                          step=peak["peak_abs_share_diff_step"]),
        closing_new_minus_earlier_range_points={p: cspan(p) for p in pairs},
        control_same_winner=sum(c["same_winner"] for c in ctl),
    )


def main(argv):
    if len(argv) != 2:
        print(json.dumps({"error": "usage: crosscheck.py NEW_RECORDS EARLIER_RECORDS"},
                         indent=2))
        return 2
    try:
        with np.errstate(over="raise", divide="raise", invalid="raise"):
            new = load_set(argv[0], NEW)
            old = load_set(argv[1], OLD)
            rows = [seed_row(s, new, old) for s in SEEDS]
            result = dict(
                diagnostic="independent descriptive crosscheck, not a gate",
                threshold_rule=("binary64 samples compared exactly with rationals 9/10, "
                                "1/2, 19/20, 1/20; closing means are exact means of "
                                "samples at steps 271000 to 300000"),
                arms_new=list(NEW["arms"]), arms_earlier=list(OLD["arms"]),
                seeds=rows,
                summary=summarize(rows),
                binary_literal_disagreements=dict(AMBIGUOUS),
            )
    except (Invalid, OSError, ValueError, KeyError, TypeError, ArithmeticError) as exc:
        msg = str(exc) if isinstance(exc, Invalid) else type(exc).__name__
        print(json.dumps({"error": msg}, indent=2))
        return 1
    print(json.dumps(result, indent=2, allow_nan=False))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
