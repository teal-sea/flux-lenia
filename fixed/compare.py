"""Offline comparison of fixed-reading records with the archived density control.

Usage: python -B -m fixed.compare NEW_RECORDS OLD_DENSITY_RECORDS --svg OUT.svg > OUT.json

Reads only saved files (stdlib and numpy). Never imports the engine, the audit
or the recount, and never runs a simulation. Starts are checked against the
frozen pins in fixed/starts.json. For each start the new blind arm is compared
with the archived normal_off arm, and each new arm is summarized. This is a
descriptive report, not a decision gate: the audit and recount score the
study. Exit 0 on success, 1 on invalid data (no SVG written), 2 on usage.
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
ARMS = ("blind", "live", "fixed")
OLD_ARMS = ("normal_off", "normal_on", "free_off", "free_on")
CONTROL = "normal_off"
GENOME = "c5f81ab67ae9b646e0d21f51684a42d94e1bbe8c73a97fbdc7b68e9acaa2f3cb"
KEYS = ("share", "hybrid", "body", "food", "cover", "food_cv")
STATE = {"A": ((3, 128, 128), np.float64), "G": ((9, 128, 128), np.float64),
         "F": ((128, 128), np.float64)}
NEW_FILES = {"series.npz", "meta.json", "initial.npz", *(f"{a}.npz" for a in ARMS)}
OLD_FILES = {"series.npz", "meta.json", "initial.npz", *(f"{a}.npz" for a in OLD_ARMS)}
TIMES = np.arange(301, dtype=np.int64) * 1000
CLOSE = slice(271, 301)  # steps 271,000 through 300,000 inclusive, 30 samples
HALF = Fraction(1, 2)
DOMINANT = Fraction(9, 10)
LAWN_MIN = 24
PINS = Path(__file__).resolve().with_name("starts.json")
USAGE = "usage: python -B -m fixed.compare NEW_RECORDS OLD_DENSITY_RECORDS --svg OUT.svg"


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


def read_json(path):
    need(path.is_file() and not path.is_symlink(), f"missing or linked {path.name}")
    obj = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=_unique,
                     parse_constant=_nonfinite)
    need(isinstance(obj, dict), f"{path.name} not an object")
    return obj


def load_pins():
    pins = read_json(PINS)
    need(sorted(pins) == [str(s) for s in SEEDS], "starts.json seeds")
    return pins


def is_hex(v):
    return type(v) is str and len(v) == 64 and all(c in "0123456789abcdef" for c in v)


def sha_file(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_state(path):
    need(path.is_file() and not path.is_symlink(), f"missing or linked {path.name}")
    with np.load(path, allow_pickle=False) as z:
        need(sorted(z.files) == sorted(STATE), f"{path.name} arrays")
        out = {}
        for k, (shape, dtype) in STATE.items():
            a = z[k]
            need(a.shape == shape and a.dtype == dtype, f"{path.name} {k} shape or dtype")
            need(bool(np.isfinite(a).all()), f"{path.name} {k} nonfinite")
            out[k] = a
    return out


def state_digest(arrays):
    h = hashlib.sha256()
    for k in ("A", "G", "F"):
        h.update(arrays[k].astype("<f8", copy=False).tobytes(order="C"))
    return h.hexdigest()


def load_series(path, n):
    need(path.is_file() and not path.is_symlink(), f"missing or linked {path.name}")
    with np.load(path, allow_pickle=False) as z:
        s = {k: z[k] for k in z.files}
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
    return s


def check_folder(folder, files, label):
    need(folder.is_dir() and not folder.is_symlink(), f"{label} folder missing or linked")
    names = {p.name for p in folder.iterdir()}
    need(names == files, f"{label} files differ {sorted(names ^ files)}")


def check_meta_hashes(meta, stems, arms, label):
    need(meta.get("arms") == list(arms), f"{label} arm order")
    h = meta.get("sha256")
    need(type(h) is dict and list(h) == list(stems) and all(is_hex(v) for v in h.values()),
         f"{label} meta sha256")
    st = meta.get("start_sha256")
    need(type(st) is list and len(st) == len(arms) and all(v == h["initial"] for v in st),
         f"{label} start_sha256")
    return h


def load_world(new_dir, old_dir, seed, pin):
    need(type(pin) is dict and is_hex(pin.get("file")) and is_hex(pin.get("state")),
         "pin format")
    check_folder(new_dir, NEW_FILES, "new")
    check_folder(old_dir, OLD_FILES, "old")
    nm, om = read_json(new_dir / "meta.json"), read_json(old_dir / "meta.json")
    want = dict(seed=seed, species="SPECIES_001_OSCILLIS", genome_sha256=GENOME,
                steps=300_000, gains=[0, 10, 10], thresholds=[0.3, 0.3, 0.3])
    for k, v in want.items():
        need(nm.get(k) == v and type(nm.get(k)) is type(v), f"new meta {k}")
    need(om.get("seed") == seed and type(om.get("seed")) is int, "old meta seed")
    nh = check_meta_hashes(nm, ("initial", *ARMS), ARMS, "new")
    oh = check_meta_hashes(om, ("initial", *OLD_ARMS), OLD_ARMS, "old")

    # Matched start: archived file bytes and both state digests equal the frozen pin.
    need(sha_file(old_dir / "initial.npz") == pin["file"], "archived initial file != pin")
    old_init = state_digest(load_state(old_dir / "initial.npz"))
    new_init = state_digest(load_state(new_dir / "initial.npz"))
    need(old_init == pin["state"] and oh["initial"] == pin["state"],
         "archived initial state != pin")
    need(new_init == pin["state"] and nh["initial"] == pin["state"],
         "new initial state != pin")
    finals = {}
    for a in ARMS:
        finals[a] = state_digest(load_state(new_dir / f"{a}.npz"))
        need(finals[a] == nh[a], f"new {a} sha256 mismatch")
    finals[CONTROL] = state_digest(load_state(old_dir / f"{CONTROL}.npz"))
    need(finals[CONTROL] == oh[CONTROL], f"old {CONTROL} sha256 mismatch")
    new_s = load_series(new_dir / "series.npz", len(ARMS))
    try:
        old_s = load_series(old_dir / "series.npz", len(OLD_ARMS))
    except ValueError as e:
        raise ValueError(f"old {e}") from e
    return new_s, old_s, finals, new_init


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


def frac(x):
    return dict(value=float(x), exact=str(x))


def score(seed, new_s, old_s, finals, start):
    means = {a: exact_mean(new_s["share"][i, CLOSE]) for i, a in enumerate(ARMS)}
    reach = {a: first_90(new_s["share"][i]) for i, a in enumerate(ARMS)}
    nb = new_s["share"][ARMS.index("blind")]
    ob = old_s["share"][OLD_ARMS.index(CONTROL)]
    old_mean = exact_mean(ob[CLOSE])
    differ = np.flatnonzero(nb.view(np.uint64) != ob.view(np.uint64))
    first = int(differ[0]) if differ.size else None
    delta = means["blind"] - old_mean
    old_lawn = lawn_count(old_s, OLD_ARMS.index(CONTROL))
    control = dict(
        new_blind_mean=float(means["blind"]), new_blind_mean_exact=str(means["blind"]),
        old_normal_off_mean=float(old_mean), old_normal_off_mean_exact=str(old_mean),
        closing_mean_delta=float(delta), closing_mean_delta_exact=str(delta),
        winner_new=winner(means["blind"]), winner_old=winner(old_mean),
        winners_equal=winner(means["blind"]) == winner(old_mean),
        share_bytes_equal=nb.astype("<f8").tobytes() == ob.astype("<f8").tobytes(),
        share_max_abs_diff=float(np.max(np.abs(nb - ob))),
        first_different_index=first,
        first_different_step=None if first is None else int(TIMES[first]),
        first_90_step_new=reach["blind"], first_90_step_old=first_90(ob),
        final_sha256=dict(new_blind=finals["blind"], old_normal_off=finals[CONTROL]),
        final_match=finals["blind"] == finals[CONTROL],
        lawn_samples_old=old_lawn, lawn_old=old_lawn >= LAWN_MIN)
    lmf, fmb = means["live"] - means["fixed"], means["fixed"] - means["blind"]
    lawn_n = {a: lawn_count(new_s, i) for i, a in enumerate(ARMS)}
    return dict(
        seed=seed, start=dict(state_sha256=start),
        control=control,
        arms={a: dict(closing_share=float(means[a]), closing_share_exact=str(means[a]),
                      winner=winner(means[a]), first_90_step=reach[a]) for a in ARMS},
        live_minus_fixed=float(lmf), live_minus_fixed_exact=str(lmf),
        fixed_minus_blind=float(fmb), fixed_minus_blind_exact=str(fmb),
        time_gap_90=dict(live_minus_fixed=gap(reach["live"], reach["fixed"]),
                         fixed_minus_blind=gap(reach["fixed"], reach["blind"]),
                         new_minus_old_blind=gap(reach["blind"],
                                                 control["first_90_step_old"])),
        lawn_samples=lawn_n, lawn=[lawn_n[a] >= LAWN_MIN for a in ARMS]), means


def summarize(rows, means):
    def med(xs):
        m = median(xs)
        return dict(value=float(m), exact=str(m), paired=True)
    cs = {a: frac(median([m[a] for m in means])) for a in ARMS}
    medians = dict(
        closing_share=cs,
        live_minus_fixed=med([m["live"] - m["fixed"] for m in means]),
        fixed_minus_blind=med([m["fixed"] - m["blind"] for m in means]),
        control_delta=med([Fraction(r["control"]["closing_mean_delta_exact"]) for r in rows]))
    summary = dict(
        wins={a: {w: sum(r["arms"][a]["winner"] == w for r in rows) for w in ("A", "B", "tie")}
              for a in ARMS},
        reached_90={a: sum(r["arms"][a]["first_90_step"] is not None for r in rows)
                    for a in ARMS},
        control_share_bytes_equal=sum(r["control"]["share_bytes_equal"] for r in rows),
        control_final_match=sum(r["control"]["final_match"] for r in rows),
        control_winners_equal=sum(r["control"]["winners_equal"] for r in rows),
        lawns=sum(any(r["lawn"]) for r in rows))
    return medians, summary


def compare(new_root, old_root, pins=None):
    return _compare(new_root, old_root, pins)[0]


def _compare(new_root, old_root, pins=None):
    new_root, old_root = Path(new_root), Path(old_root)
    errors, rows, means, curves = [], [], [], []
    try:
        pins = load_pins() if pins is None else pins
        for root, label in ((new_root, "new"), (old_root, "old")):
            need(root.is_dir() and not root.is_symlink(), f"{label} records missing")
            extra = {p.name for p in root.iterdir()} - {str(s) for s in SEEDS}
            need(not extra, f"unexpected {label} records {sorted(extra)}")
    except (OSError, ValueError) as e:
        errors.append(str(e))
        pins = pins if isinstance(pins, dict) else {}
    seen = set()
    for seed in SEEDS:
        try:
            new_s, old_s, finals, start = load_world(
                new_root / str(seed), old_root / str(seed), seed, pins.get(str(seed)))
            need(start not in seen, "start shared with another seed")
            seen.add(start)
            row, m = score(seed, new_s, old_s, finals, start)
            rows.append(row)
            means.append(m)
            curves.append(new_s["share"])
        except (OSError, ValueError, KeyError, TypeError, ArithmeticError) as e:
            errors.append(f"{seed}: {e}")
    out = dict(errors=errors, seeds=list(SEEDS), arms=list(ARMS), results=rows,
               medians=None, summary=None)
    if errors or len(rows) != len(SEEDS):
        return out, None
    out["medians"], out["summary"] = summarize(rows, means)
    return out, np.stack(curves)


def svg(curves, rows, medians):
    """Pointwise medians over starts at each of the 301 samples, one line per arm."""
    w, h, left, right, top, bottom = 760, 470, 70, 150, 50, 120
    pw, ph = w - left - right, h - top - bottom
    med = np.median(curves, axis=0)  # (arms, 301); odd count, so a stored value

    def x(i):
        return left + pw * i / (TIMES.size - 1)

    def y(v):
        return top + ph * (1 - v)
    colors = dict(blind="#555555", live="#1f77b4", fixed="#d62728")
    dash = dict(blind="", live="", fixed=' stroke-dasharray="6 3"')
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" '
           f'viewBox="0 0 {w} {h}" font-family="sans-serif" font-size="12">',
           f'<rect width="{w}" height="{h}" fill="white"/>',
           f'<text x="{left}" y="22" font-size="14">Pointwise median of A body-mass share '
           f'across 5 matched starts</text>',
           f'<text x="{left}" y="38" fill="#555">Median taken separately at each of 301 '
           f'samples; not a paired statistic</text>',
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
                   f'points="{pts}"/>')
        ly = top + 20 + 20 * i
        out.append(f'<line x1="{left + pw + 12}" x2="{left + pw + 40}" y1="{ly}" y2="{ly}" '
                   f'stroke="{colors[a]}" stroke-width="2"{dash[a]}/>')
        out.append(f'<text x="{left + pw + 46}" y="{ly + 4}">{a}</text>')
    lmf = medians["live_minus_fixed"]["value"]
    per = ", ".join(f'{r["seed"]}: {100 * r["live_minus_fixed"]:+.2f}' for r in rows)
    out.append(f'<text x="{left}" y="{h - 34}">L minus F, closing mean share, paired '
               f'median {100 * lmf:+.2f} pp</text>')
    out.append(f'<text x="{left}" y="{h - 16}" fill="#555">per start (pp) {per}</text>')
    out.append("</svg>\n")
    return "\n".join(out)


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if len(argv) != 4 or argv.count("--svg") != 1 or argv.index("--svg") == 3:
        print(json.dumps(dict(errors=[USAGE], seeds=list(SEEDS), arms=list(ARMS),
                              results=[], medians=None, summary=None)))
        return 2
    i = argv.index("--svg")
    target = argv[i + 1]
    new_root, old_root = argv[:i] + argv[i + 2:]
    out, curves = _compare(new_root, old_root)
    code = 1
    if not out["errors"]:
        try:
            Path(target).write_text(svg(curves, out["results"], out["medians"]),
                                    encoding="utf-8")
            code = 0
        except OSError as e:
            out["errors"].append(f"svg not written: {e.strerror}")
            out["medians"] = out["summary"] = None
    print(json.dumps(out, allow_nan=False))
    return code


if __name__ == "__main__":
    sys.exit(main())
