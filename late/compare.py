"""Offline comparison of late-constant records with the archived fixed-reading records.

Usage: python -B -m late.compare NEW_RECORDS OLD_FIXED_RECORDS --svg OUT.svg > OUT.json

Reads only saved files (stdlib and numpy). Imports no other study code and never
runs a simulation. NEW_RECORDS holds arms live, fixed, late; its parent folder
holds the run's check.json. OLD_FIXED_RECORDS holds the archived blind, live,
fixed records. Starts must be the exact pinned states of late/starts.json in
both archives. late/inputs.json must have the frozen SHA256 below, and the
check.json signals must carry those late vectors bit for bit.

For each world this reports the new closing means, winners, dominance, paired
differences, rescues and regressions, first 90% steps, habitat flags, the
historical drift of live and fixed against their archived counterparts (share
curves and final state digests) and late vector diagnostics. It is a
descriptive report, not a decision gate: the audit and recount score the study.
Exit 0 on success, 1 on invalid data (no SVG written), 2 on usage.
"""
from __future__ import annotations

import hashlib
import json
import math
import sys
from fractions import Fraction
from pathlib import Path

import numpy as np

SEEDS = (61, 62, 63, 64, 65)
ARMS = ("live", "fixed", "late")
OLD_ARMS = ("blind", "live", "fixed")
HISTORICAL = ("live", "fixed")
GAINS = [10, 10, 10]
OLD_GAINS = [0, 10, 10]
THRESHOLDS = [0.3, 0.3, 0.3]
SPECIES = "SPECIES_001_OSCILLIS"
GENOME = "c5f81ab67ae9b646e0d21f51684a42d94e1bbe8c73a97fbdc7b68e9acaa2f3cb"
STEPS = 300_000
KEYS = ("share", "hybrid", "body", "food", "cover", "food_cv")
STATE = {"A": ((3, 128, 128), np.float64), "G": ((9, 128, 128), np.float64),
         "F": ((128, 128), np.float64)}
TIMES = np.arange(301, dtype=np.int64) * 1000
CLOSE = slice(271, 301)  # steps 271,000 through 300,000 inclusive, 30 samples
HALF = Fraction(1, 2)
DOMINANT = Fraction(9, 10)
LAWN_MIN = 24
COVER_DENSITY = 0.05
DRIFT_LIMIT = 1e-12
ENDPOINT_TOL = 1e-12
FEATURES = 32
PROBES = [902, 903, 904, 905, 906]
SIGNAL_KEYS = ("initial", "live_end", "fixed_end", "late_start", "late_end")
# Frozen digest of late/inputs.json from docs/OSCILLIS-LATE.md. Hardcoded on purpose.
INPUTS_SHA256 = "8e86539c6fe74df8dd8a49025c767601af8a5e3af1d6b6041e8b0bd832e0a85b"
HERE = Path(__file__).resolve().parent
PINS = HERE / "starts.json"
INPUTS = HERE / "inputs.json"
HEX = frozenset("0123456789abcdef")
PATTERNS = ("LFT", "LF", "LT", "FT", "L", "F", "T", "none")
USAGE = "usage: python -B -m late.compare NEW_RECORDS OLD_FIXED_RECORDS --svg OUT.svg"
INVALID = (OSError, ValueError, KeyError, TypeError, ArithmeticError, RecursionError)


def need(ok, msg):
    if not ok:
        raise ValueError(msg)


def _unique(pairs):
    out = {}
    for k, v in pairs:
        need(k not in out, f"duplicate key {k!r}")
        out[k] = v
    return out


def _nonfinite(token):
    raise ValueError(f"nonfinite {token}")


def _finite(token):
    v = float(token)
    need(math.isfinite(v), f"nonfinite {token}")
    return v


def parse_json(data, name):
    try:
        obj = json.loads(data.decode("utf-8"), object_pairs_hook=_unique,
                         parse_constant=_nonfinite, parse_float=_finite)
    except UnicodeDecodeError as e:
        raise ValueError(f"{name} not utf-8") from e
    except json.JSONDecodeError as e:
        raise ValueError(f"{name} not json: {e.msg}") from e
    need(isinstance(obj, dict), f"{name} not an object")
    return obj


def read_bytes(path):
    need(path.is_file() and not path.is_symlink(), f"missing or linked {path.name}")
    return path.read_bytes()


def read_json(path):
    return parse_json(read_bytes(path), path.name)


def is_hex(v):
    return type(v) is str and len(v) == 64 and set(v) <= HEX


def is_number(v):
    return type(v) in (int, float) and math.isfinite(v)


def load_pins(path=None):
    """{decimal seed: {file, state}} from the frozen starts file, strictly."""
    pins = read_json(PINS if path is None else Path(path))
    need(sorted(pins) == [str(s) for s in SEEDS], "starts.json seeds")
    for s, entry in pins.items():
        need(type(entry) is dict and sorted(entry) == ["file", "state"]
             and all(is_hex(v) for v in entry.values()), f"starts.json pin {s}")
    need(len({e["state"] for e in pins.values()}) == len(SEEDS)
         and len({e["file"] for e in pins.values()}) == len(SEEDS), "duplicate pinned start")
    return pins


def vector(v, label):
    need(type(v) is list and len(v) == FEATURES and all(is_number(x) for x in v),
         f"{label} must be {FEATURES} finite numbers")
    return [float(x) for x in v]


def bits(vec):
    """Exact binary64 identity, so -0.0 and 0.0 differ."""
    return [float(x).hex() for x in vec]


def load_inputs():
    data = read_bytes(INPUTS)
    need(hashlib.sha256(data).hexdigest() == INPUTS_SHA256,
         "inputs.json digest differs from the frozen protocol value")
    raw = parse_json(data, "inputs.json")
    need(list(raw) == [str(s) for s in SEEDS], "inputs.json seeds")
    return {s: vector(v, f"inputs.json {s}") for s, v in raw.items()}


def load_check(path, pins, inputs):
    """Validate the pieces of the new run's check.json this report relies on."""
    c = read_json(path)
    need(c.get("passed") is True, "passed is not true")
    need(c.get("completed") is True, "completed is not true")
    need(c.get("inputs_sha256") == INPUTS_SHA256, "inputs_sha256 differs from protocol")
    arch = c.get("archive_sha256")
    need(type(arch) is dict and arch == {s: pins[s]["state"] for s in pins}
         and list(arch) == [str(s) for s in SEEDS], "archive_sha256 differs from pins")
    p = c.get("probe")
    need(type(p) is dict, "probe missing")
    need("gain_effect" not in p, "probe has gain_effect")
    for key in ("same_starts", "constant_effect", "update_effect", "width"):
        need(p.get(key) is True, f"probe {key} is not true")
    need(p.get("seeds") == PROBES and all(type(x) is int for x in p["seeds"]),
         "probe seeds")
    ends = p.get("end_sha256")
    need(type(ends) is dict and list(ends) == list(ARMS), "probe end_sha256 arms")
    need(all(type(v) is list and len(v) == len(PROBES) and all(is_hex(h) for h in v)
             for v in ends.values()), "probe end_sha256 values")
    for i in range(len(PROBES)):
        need(len({ends[a][i] for a in ARMS}) == len(ARMS),
             f"probe {PROBES[i]} ends not pairwise distinct")
    sig = c.get("signals")
    need(type(sig) is dict and list(sig) == [str(s) for s in SEEDS], "signals seeds")
    out = {}
    for s, obj in sig.items():
        need(type(obj) is dict and sorted(obj) == sorted(SIGNAL_KEYS), f"signals {s} keys")
        v = {k: vector(obj[k], f"signals {s} {k}") for k in SIGNAL_KEYS}
        need(bits(v["fixed_end"]) == bits(v["initial"]), f"signals {s} fixed_end != initial")
        for k in ("late_start", "late_end"):
            need(bits(v[k]) == bits(inputs[s]), f"signals {s} {k} != pinned late input")
        out[s] = v
    return out


def sha_file(path):
    return hashlib.sha256(read_bytes(path)).hexdigest()


def load_state(path):
    need(path.is_file() and not path.is_symlink(), f"missing or linked {path.name}")
    try:
        with np.load(path, allow_pickle=False) as z:
            need(sorted(z.files) == sorted(STATE), f"{path.name} arrays")
            out = {}
            for k, (shape, dtype) in STATE.items():
                a = z[k]
                need(a.shape == shape and a.dtype == dtype, f"{path.name} {k} shape or dtype")
                need(bool(np.isfinite(a).all()), f"{path.name} {k} nonfinite")
                out[k] = a
    except ValueError:
        raise
    except Exception as e:  # unreadable archive; never echo the path
        raise ValueError(f"{path.name} unreadable ({type(e).__name__})") from e
    return out


def state_digest(arrays):
    h = hashlib.sha256()
    for k in ("A", "G", "F"):
        h.update(arrays[k].astype("<f8", copy=False).tobytes(order="C"))
    return h.hexdigest()


def measure(arrays, name):
    need(bool((arrays["A"] >= 0).all() and (arrays["F"] >= 0).all()),
         f"{name} negative density")
    mass = arrays["A"].sum(axis=0)
    body = float(mass.sum())
    need(body > 0, f"{name} nonpositive body")
    ancestry = np.clip((1 + arrays["G"][-1]) / 2, 0, 1)
    mixed = (ancestry > .1) & (ancestry < .9)
    food = arrays["F"]
    cv = 0.0 if not np.any(food) else float(food.std() / food.mean())
    return dict(share=float((mass * ancestry).sum() / body),
                hybrid=float(mass[mixed].sum() / body), body=body,
                food=float(food.sum()), cover=float(np.mean(mass >= COVER_DENSITY)),
                food_cv=cv)


def load_series(path, n):
    need(path.is_file() and not path.is_symlink(), f"missing or linked {path.name}")
    try:
        with np.load(path, allow_pickle=False) as z:
            s = {k: z[k] for k in z.files}
    except Exception as e:
        raise ValueError(f"{path.name} unreadable ({type(e).__name__})") from e
    need(sorted(s) == sorted(("t", *KEYS)), f"{path.name} keys")
    t = s["t"]
    need(t.dtype == np.int64 and t.shape == TIMES.shape and np.array_equal(t, TIMES),
         "time schedule")
    for k in KEYS:
        a = s[k]
        need(a.dtype == np.float64 and a.shape == (n, TIMES.size), f"{k} shape or dtype")
        need(bool(np.isfinite(a).all()), f"{k} nonfinite")
        need(bool((a[:, 0] == a[0, 0]).all()), f"{k} differs across arms at start")
    for k in ("share", "hybrid", "cover"):
        need(bool(((s[k] >= 0) & (s[k] <= 1)).all()), f"{k} outside [0, 1]")
    need(bool((s["body"] > 0).all()), "nonpositive body")
    need(bool((s["food"] >= 0).all() and (s["food_cv"] >= 0).all()), "negative resource")
    total = s["body"] + s["food"]
    drift = float(np.max(np.abs(total - total[0, 0]) / total[0, 0]))
    need(math.isfinite(drift) and drift <= DRIFT_LIMIT, f"mass drift {drift} exceeds limit")
    return s, drift


def check_meta(meta, seed, arms, gains):
    want = dict(seed=seed, species=SPECIES, genome_sha256=GENOME, steps=STEPS,
                arms=list(arms))
    for k, v in want.items():
        need(type(meta.get(k)) is type(v) and meta[k] == v, f"meta {k}")
    for k, v in (("gains", gains), ("thresholds", THRESHOLDS)):
        got = meta.get(k)
        need(type(got) is list and got == v and all(is_number(x) for x in got), f"meta {k}")
    h = meta.get("sha256")
    need(type(h) is dict and list(h) == ["initial", *arms]
         and all(is_hex(v) for v in h.values()), "meta sha256")
    st = meta.get("start_sha256")
    need(type(st) is list and st == [h["initial"]] * len(arms), "meta start_sha256")
    d = meta.get("max_drift")
    need(is_number(d) and 0 <= d <= DRIFT_LIMIT, "meta max_drift")
    return h


def load_record(folder, seed, arms, gains):
    """Raw metadata, schedule, drift, state digests and endpoints of one world."""
    need(folder.is_dir() and not folder.is_symlink(), "folder missing or linked")
    files = {"series.npz", "meta.json", "initial.npz", *(f"{a}.npz" for a in arms)}
    names = {p.name for p in folder.iterdir()}
    need(names == files, f"files differ {sorted(names ^ files)}")
    meta = read_json(folder / "meta.json")
    h = check_meta(meta, seed, arms, gains)
    s, drift = load_series(folder / "series.npz", len(arms))
    need(meta["max_drift"] == drift, "meta max_drift disagrees with series")
    finals = {}
    for i, stem in enumerate(("initial", *arms)):
        arrays = load_state(folder / f"{stem}.npz")
        finals[stem] = state_digest(arrays)
        need(finals[stem] == h[stem], f"{stem} sha256 mismatch")
        col, row = (0, 0) if stem == "initial" else (300, i - 1)
        for k, v in measure(arrays, stem).items():
            need(math.isfinite(v) and abs(float(s[k][row, col]) - v) <= ENDPOINT_TOL,
                 f"{stem} {k} disagrees with state")
    need(len(set(finals.values())) == len(finals), "duplicate state within world")
    return s, finals


def load_world(new_dir, old_dir, seed, pin):
    need(type(pin) is dict and is_hex(pin.get("file")) and is_hex(pin.get("state")),
         "pin format")
    try:
        new_s, new_f = load_record(new_dir, seed, ARMS, GAINS)
    except ValueError as e:
        raise ValueError(f"new {e}") from e
    try:
        old_s, old_f = load_record(old_dir, seed, OLD_ARMS, OLD_GAINS)
    except ValueError as e:
        raise ValueError(f"old {e}") from e
    # Exact start identity: archived file bytes and both state digests equal the pin.
    need(sha_file(old_dir / "initial.npz") == pin["file"], "archived initial file != pin")
    need(old_f["initial"] == pin["state"], "archived initial state != pin")
    need(new_f["initial"] == pin["state"], "new initial state != pin")
    new_file = sha_file(new_dir / "initial.npz")
    start = dict(state_sha256=pin["state"], file_sha256_pin=pin["file"],
                 file_sha256_new=new_file, new_file_matches_pin=new_file == pin["file"])
    return new_s, old_s, new_f, old_f, start


def exact_mean(values):
    vals = [Fraction(float(v)) for v in values]
    need(len(vals) == 30, "closing window must hold 30 samples")
    return sum(vals, Fraction(0)) / len(vals)


def median(values):
    vals = sorted(values)
    need(len(vals) > 0, "empty median")
    mid = len(vals) // 2
    return vals[mid] if len(vals) % 2 else (vals[mid - 1] + vals[mid]) / 2


def winner(m):
    return "A" if m > HALF else "B" if m < HALF else "tie"


def first_90(row):
    """Step of the earliest stored sample with share >= 9/10 exactly, else None."""
    for i, v in enumerate(row):
        if Fraction(float(v)) >= DOMINANT:
            return int(TIMES[i])
    return None


def gap(a, b):
    return None if a is None or b is None else a - b


def lawn_count(s, i):
    flag = (s["cover"][i, CLOSE] >= 0.95) | (s["food_cv"][i, CLOSE] <= 0.05)
    return int(flag.sum())


def frac(x, paired):
    return dict(value=float(x), exact=str(x), paired=paired)


def vector_stats(ref, other):
    """Norm ratio |other|/|ref|, strict sign flips, cosine and bit identity."""
    na = math.sqrt(math.fsum(a * a for a in ref))
    nb = math.sqrt(math.fsum(b * b for b in other))
    dot = math.fsum(a * b for a, b in zip(ref, other, strict=True))
    return dict(norm_ratio=nb / na if na > 0 else None,
                sign_flips=sum(a * b < 0 for a, b in zip(ref, other, strict=True)),
                cosine=dot / (na * nb) if na > 0 and nb > 0 else None,
                identical=bits(ref) == bits(other))


def history(arm, new_s, old_s, new_final, old_final, new_mean):
    nb = new_s["share"][ARMS.index(arm)]
    ob = old_s["share"][OLD_ARMS.index(arm)]
    old_mean = exact_mean(ob[CLOSE])
    differ = np.flatnonzero(nb.view(np.uint64) != ob.view(np.uint64))
    first = int(differ[0]) if differ.size else None
    delta = new_mean - old_mean
    return dict(
        closing_mean_new=float(new_mean), closing_mean_new_exact=str(new_mean),
        closing_mean_old=float(old_mean), closing_mean_old_exact=str(old_mean),
        closing_mean_delta=float(delta), closing_mean_delta_exact=str(delta),
        winner_new=winner(new_mean), winner_old=winner(old_mean),
        winners_equal=winner(new_mean) == winner(old_mean),
        dominant_new=new_mean >= DOMINANT, dominant_old=old_mean >= DOMINANT,
        dominance_equal=(new_mean >= DOMINANT) == (old_mean >= DOMINANT),
        share_bytes_equal=nb.astype("<f8").tobytes() == ob.astype("<f8").tobytes(),
        share_max_abs_diff=float(np.max(np.abs(nb - ob))),
        first_different_index=first,
        first_different_step=None if first is None else int(TIMES[first]),
        first_90_step_new=first_90(nb), first_90_step_old=first_90(ob),
        final_sha256=dict(new=new_final[arm], old=old_final[arm]),
        final_match=new_final[arm] == old_final[arm])


def pattern(dom):
    p = "".join(c for c, a in zip("LFT", ARMS) if dom[a])
    return p or "none"


def score(seed, new_s, old_s, new_f, old_f, start, sig, late):
    means = {a: exact_mean(new_s["share"][i, CLOSE]) for i, a in enumerate(ARMS)}
    reach = {a: first_90(new_s["share"][i]) for i, a in enumerate(ARMS)}
    dom = {a: means[a] >= DOMINANT for a in ARMS}
    diffs = dict(late_minus_fixed=means["late"] - means["fixed"],
                 live_minus_late=means["live"] - means["late"],
                 live_minus_fixed=means["live"] - means["fixed"])
    lawn_n = {a: lawn_count(new_s, i) for i, a in enumerate(ARMS)}
    row = dict(
        seed=seed, start=start,
        arms={a: dict(closing_share=float(means[a]), closing_share_exact=str(means[a]),
                      winner=winner(means[a]), dominant=dom[a], first_90_step=reach[a])
              for a in ARMS},
        paired=dom["live"] and dom["late"],
        rescue=dom["live"] and dom["late"] and not dom["fixed"],
        regression=dom["live"] and dom["fixed"] and not dom["late"])
    for k, v in diffs.items():
        row[k], row[f"{k}_exact"] = float(v), str(v)
    row.update(
        time_gap_90=dict(late_minus_fixed=gap(reach["late"], reach["fixed"]),
                         live_minus_late=gap(reach["live"], reach["late"])),
        lawn_samples=lawn_n, lawn=[lawn_n[a] >= LAWN_MIN for a in ARMS],
        history={a: history(a, new_s, old_s, new_f, old_f, means[a]) for a in HISTORICAL},
        vectors=dict(late_vs_initial=vector_stats(sig["initial"], late),
                     new_live_end_vs_late=vector_stats(late, sig["live_end"]),
                     new_live_end_vs_initial=vector_stats(sig["initial"], sig["live_end"])))
    return row, means, pattern(dom)


def summarize(rows, means, patterns):
    seeds = [r["seed"] for r in rows]
    medians = dict(
        statistic="median over five worlds of closing means (steps 271,000 to 300,000); "
                  "paired medians take each difference within a world first",
        closing_share={a: frac(median([m[a] for m in means]), False) for a in ARMS},
        **{k: frac(median([Fraction(r[f"{k}_exact"]) for r in rows]), True)
           for k in ("late_minus_fixed", "live_minus_late", "live_minus_fixed")},
        historical_delta={a: frac(median([Fraction(r["history"][a]["closing_mean_delta_exact"])
                                          for r in rows]), True) for a in HISTORICAL})
    summary = dict(
        wins={a: {w: sum(r["arms"][a]["winner"] == w for r in rows) for w in ("A", "B", "tie")}
              for a in ARMS},
        dominant={a: sum(r["arms"][a]["dominant"] for r in rows) for a in ARMS},
        paired=[s for s, r in zip(seeds, rows) if r["paired"]],
        rescues=[s for s, r in zip(seeds, rows) if r["rescue"]],
        regressions=[s for s, r in zip(seeds, rows) if r["regression"]],
        overlaps={p: [s for s, q in zip(seeds, patterns) if q == p] for p in PATTERNS},
        reached_90={a: sum(r["arms"][a]["first_90_step"] is not None for r in rows)
                    for a in ARMS},
        lawns=sum(any(r["lawn"]) for r in rows),
        historical={a: {k: sum(r["history"][a][k] for r in rows)
                        for k in ("share_bytes_equal", "final_match", "winners_equal",
                                  "dominance_equal")} for a in HISTORICAL},
        new_initial_files_match_pins=sum(r["start"]["new_file_matches_pin"] for r in rows))
    return medians, summary


def compare(new_root, old_root, pins=None):
    return _compare(new_root, old_root, pins)[0]


def _err(e):
    if isinstance(e, OSError):  # never echo a filesystem path
        return e.strerror or type(e).__name__
    return str(e)


def _compare(new_root, old_root, pins=None):
    new_root, old_root = Path(new_root), Path(old_root)
    errors, rows, means, patterns, curves = [], [], [], [], []
    signals, inputs = None, None
    try:
        pins = load_pins() if pins is None else pins
    except INVALID as e:
        errors.append(f"pins: {_err(e)}")
        pins = None
    try:
        inputs = load_inputs()
    except INVALID as e:
        errors.append(f"inputs: {_err(e)}")
    for root, label in ((new_root, "new"), (old_root, "old")):
        try:
            need(root.is_dir() and not root.is_symlink(), f"{label} records missing")
            extra = {p.name for p in root.iterdir()} - {str(s) for s in SEEDS}
            need(not extra, f"unexpected {label} records {sorted(extra)}")
        except INVALID as e:
            errors.append(_err(e))
    if pins is not None and inputs is not None:
        try:
            signals = load_check(new_root.absolute().parent / "check.json", pins, inputs)
        except INVALID as e:
            errors.append(f"check.json: {_err(e)}")
    seen = set()
    for seed in SEEDS:
        try:
            need(pins is not None and signals is not None, "no valid pins, inputs or check")
            new_s, old_s, new_f, old_f, start = load_world(
                new_root / str(seed), old_root / str(seed), seed, pins.get(str(seed)))
            need(start["state_sha256"] not in seen, "start shared with another seed")
            seen.add(start["state_sha256"])
            row, m, p = score(seed, new_s, old_s, new_f, old_f, start,
                              signals[str(seed)], inputs[str(seed)])
            rows.append(row)
            means.append(m)
            patterns.append(p)
            curves.append(new_s["share"])
        except INVALID as e:
            errors.append(f"{seed}: {_err(e)}")
    out = dict(errors=errors, seeds=list(SEEDS), arms=list(ARMS),
               inputs_sha256=INPUTS_SHA256, results=rows, closing_mean_medians=None,
               summary=None)
    if errors or len(rows) != len(SEEDS):
        return out, None
    out["closing_mean_medians"], out["summary"] = summarize(rows, means, patterns)
    return out, np.stack(curves)


def svg(curves, rows, medians, summary):
    """Pointwise medians over starts at each of the 301 samples, one line per arm."""
    w, h, left, right, top, bottom = 780, 520, 70, 150, 62, 150
    pw, ph = w - left - right, h - top - bottom
    med = np.median(curves, axis=0)  # (arms, 301); odd count, so a stored value

    def x(i):
        return left + pw * i / (TIMES.size - 1)

    def y(v):
        return top + ph * (1 - v)
    colors = dict(live="#1f77b4", fixed="#d62728", late="#2ca02c")
    dash = dict(live="", fixed=' stroke-dasharray="6 3"', late=' stroke-dasharray="2 3"')
    dom = summary["dominant"]
    title = "Pointwise median of A body-mass share across 5 matched starts: live, fixed, late"
    desc = (f"Lines show the median taken separately at each of 301 samples, not a paired "
            f"statistic and not the decision. The decision uses each world's closing mean "
            f"over steps 271,000 to 300,000. Dominant closing means (at least 9/10): "
            f"live {dom['live']}, fixed {dom['fixed']}, late {dom['late']} of 5. "
            f"Rescues {summary['rescues'] or 'none'}; "
            f"regressions {summary['regressions'] or 'none'}.")
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" '
           f'viewBox="0 0 {w} {h}" font-family="sans-serif" font-size="12" role="img" '
           f'aria-labelledby="late-title late-desc">',
           f'<title id="late-title">{title}</title>',
           f'<desc id="late-desc">{desc}</desc>',
           f'<rect width="{w}" height="{h}" fill="white"/>',
           f'<text x="{left}" y="22" font-size="14">Pointwise median of A body-mass share '
           f'across 5 matched starts</text>',
           f'<text x="{left}" y="38" fill="#555">Median taken separately at each of 301 '
           f'samples; not a paired statistic and not the decision</text>',
           f'<text x="{left}" y="54" fill="#555">Decision: closing mean over the shaded '
           f'30 samples, per world</text>',
           f'<rect x="{x(271):.2f}" y="{top}" width="{x(300) - x(271):.2f}" height="{ph}" '
           f'fill="#eeeeee"/>',
           f'<text x="{x(271):.2f}" y="{top + ph + 30}" fill="#555">closing 30</text>']
    for v in (0, 0.5, 0.9, 1):
        out.append(f'<line x1="{left}" x2="{left + pw}" y1="{y(v):.2f}" y2="{y(v):.2f}" '
                   f'stroke="#bbbbbb" stroke-width="1"/>')
        out.append(f'<text x="{left - 8}" y="{y(v) + 4:.2f}" text-anchor="end">{v:g}</text>')
    for step in range(0, 300_001, 50_000):
        xi = x(step // 1000)
        out.append(f'<line x1="{xi:.2f}" x2="{xi:.2f}" y1="{top + ph}" y2="{top + ph + 5}" '
                   f'stroke="black"/>')
        out.append(f'<text x="{xi:.2f}" y="{top + ph + 18}" text-anchor="middle">'
                   f'{step // 1000}k</text>')
    out.append(f'<rect x="{left}" y="{top}" width="{pw}" height="{ph}" fill="none" '
               f'stroke="black"/>')
    out.append(f'<text x="{left + pw / 2:.2f}" y="{top + ph + 46}" text-anchor="middle">'
               f'step</text>')
    out.append(f'<text x="18" y="{top + ph / 2:.2f}" text-anchor="middle" '
               f'transform="rotate(-90 18 {top + ph / 2:.2f})">A share</text>')
    for i, a in enumerate(ARMS):
        pts = " ".join(f"{x(j):.2f},{y(float(v)):.2f}" for j, v in enumerate(med[i]))
        out.append(f'<polyline fill="none" stroke="{colors[a]}" stroke-width="2"{dash[a]} '
                   f'points="{pts}"><title>{a}: pointwise median</title></polyline>')
        ly = top + 20 + 20 * i
        out.append(f'<line x1="{left + pw + 12}" x2="{left + pw + 40}" y1="{ly}" y2="{ly}" '
                   f'stroke="{colors[a]}" stroke-width="2"{dash[a]}/>')
        out.append(f'<text x="{left + pw + 46}" y="{ly + 4}">{a}</text>')
    tmf, lmt = medians["late_minus_fixed"]["value"], medians["live_minus_late"]["value"]
    per_tf = ", ".join(f'{r["seed"]}: {100 * r["late_minus_fixed"]:+.2f}' for r in rows)
    per_lt = ", ".join(f'{r["seed"]}: {100 * r["live_minus_late"]:+.2f}' for r in rows)
    base = h - 70
    out.append(f'<text x="{left}" y="{base}">T minus F, closing mean share, paired median '
               f'{100 * tmf:+.2f} pp; per start {per_tf}</text>')
    out.append(f'<text x="{left}" y="{base + 18}">L minus T, closing mean share, paired '
               f'median {100 * lmt:+.2f} pp; per start {per_lt}</text>')
    out.append(f'<text x="{left}" y="{base + 36}" fill="#555">Dominant (closing mean at '
               f'least 9/10): live {dom["live"]}, fixed {dom["fixed"]}, late {dom["late"]} '
               f'of 5</text>')
    out.append("</svg>\n")
    return "\n".join(out)


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if len(argv) != 4 or argv.count("--svg") != 1 or argv.index("--svg") == 3:
        print(json.dumps(dict(errors=[USAGE], seeds=list(SEEDS), arms=list(ARMS),
                              inputs_sha256=INPUTS_SHA256, results=[],
                              closing_mean_medians=None, summary=None)))
        return 2
    i = argv.index("--svg")
    target = argv[i + 1]
    new_root, old_root = argv[:i] + argv[i + 2:]
    out, curves = _compare(new_root, old_root)
    code = 1
    if not out["errors"]:
        try:
            Path(target).write_text(svg(curves, out["results"], out["closing_mean_medians"],
                                        out["summary"]), encoding="utf-8")
            code = 0
        except OSError as e:
            out["errors"].append(f"svg not written: {e.strerror}")
            out["closing_mean_medians"] = out["summary"] = None
    print(json.dumps(out, allow_nan=False))
    return code


if __name__ == "__main__":
    sys.exit(main())
