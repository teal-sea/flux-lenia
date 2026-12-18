"""Independent second recount of OSCILLIS fixed-reading records.

Usage: python -B -m fixed.recount OUT/records

Reads only series.npz and meta.json (NumPy and stdlib only) and never imports the
primary scorer, the runner or the engine. This is a second numerical vote on the
saved measurements. Provenance, archive pins, endpoint states and check.json are
left to fixed.audit and the other validation layers.
Emits strict JSON; exit 1 on invalid data.
"""
from __future__ import annotations

import json
import math
import sys
from fractions import Fraction
from pathlib import Path

import numpy as np

SEEDS = (61, 62, 63, 64, 65)
ARMS = ("blind", "live", "fixed")
STATES = ("initial", *ARMS)
GENOME = "c5f81ab67ae9b646e0d21f51684a42d94e1bbe8c73a97fbdc7b68e9acaa2f3cb"
KEYS = ("share", "hybrid", "body", "food", "cover", "food_cv")
FILES = {"series.npz", "meta.json", *(f"{n}.npz" for n in STATES)}
TIMES = np.arange(0, 300_001, 1000, dtype=np.int64)
CLOSE = slice(271, 301)  # steps 271,000 to 300,000 inclusive: 30 samples
HALF = Fraction(1, 2)
DOMINANT = Fraction(9, 10)
DRIFT_MAX = 1e-12
LAWN_MIN = 24
USAGE = "usage: python -B -m fixed.recount OUT/records"


def need(ok, msg):
    if not ok:
        raise ValueError(msg)


def is_hex(v):
    return type(v) is str and len(v) == 64 and all(c in "0123456789abcdef" for c in v)


def exact_mean(values):
    values = [float(v) for v in values]
    need(len(values) > 0, "empty mean")
    return sum(map(Fraction, values), Fraction(0)) / len(values)


def strict(x):
    raise ValueError(f"nonfinite {x!r}")


def unique(pairs):
    out = {}
    for k, v in pairs:
        need(k not in out, f"duplicate key {k!r}")
        out[k] = v
    return out


def load(folder, seed):
    need(folder.is_dir() and not folder.is_symlink(), "missing folder")
    names = {p.name for p in folder.iterdir()}
    need(names == FILES, f"files differ {sorted(names ^ FILES)}")
    for n in FILES:
        p = folder / n
        need(p.is_file() and not p.is_symlink(), f"{n} not a regular file")
    meta = json.loads((folder / "meta.json").read_text(), parse_constant=strict,
                      object_pairs_hook=unique)
    need(isinstance(meta, dict), "meta not an object")
    want = dict(seed=seed, species="SPECIES_001_OSCILLIS", genome_sha256=GENOME,
                steps=300_000, arms=list(ARMS), gains=[0, 10, 10],
                thresholds=[0.3, 0.3, 0.3])
    for k, v in want.items():
        need(k in meta and meta[k] == v and type(meta[k]) is type(v), f"meta {k}")
    for k in ("seed", "steps"):
        need(type(meta[k]) is int, f"meta {k} type")
    for k, t in (("gains", int), ("thresholds", float)):
        need(all(type(x) is t for x in meta[k]), f"meta {k} element type")
    h = meta.get("sha256")
    need(type(h) is dict and set(h) == set(STATES), "meta sha256 keys")
    need(all(is_hex(v) for v in h.values()), "meta sha256 values")
    st = meta.get("start_sha256")
    need(type(st) is list and len(st) == len(ARMS) and all(is_hex(v) for v in st),
         "meta start_sha256")
    need(all(v == h["initial"] for v in st), "meta start_sha256 != initial")
    d = meta.get("max_drift")
    need(type(d) is float and 0 <= d <= DRIFT_MAX, "meta max_drift")

    with np.load(folder / "series.npz", allow_pickle=False) as z:
        s = {k: z[k] for k in z.files}
    need(set(s) == {"t", *KEYS}, f"series keys {sorted(s)}")
    t = s["t"]
    need(t.dtype == np.int64 and t.shape == TIMES.shape and np.array_equal(t, TIMES),
         "time schedule")
    for k in KEYS:
        a = s[k]
        need(a.dtype == np.float64 and a.shape == (len(ARMS), TIMES.size),
             f"{k} shape or dtype")
        need(np.isfinite(a).all(), f"{k} nonfinite")
    need((s["body"] > 0).all(), "nonpositive body")
    need((s["food"] >= 0).all() and (s["food_cv"] >= 0).all(), "negative resource")
    for k in ("share", "hybrid", "cover"):
        need(((s[k] >= 0) & (s[k] <= 1)).all(), f"{k} outside [0, 1]")
    # Shared start: every arm is measured from the same initial state at t = 0.
    for k in KEYS:
        need(bool((s[k][:, 0] == s[k][0, 0]).all()), f"{k} differs across arms at start")
    # Independent drift from the stored totals, never trusting meta alone.
    total = s["body"] + s["food"]
    drift = float(np.max(np.abs(total - total[:, :1]) / total[:, :1]))
    need(math.isfinite(drift) and drift <= DRIFT_MAX, f"series drift {drift!r}")
    return s


def win(m):
    return "A" if m > HALF else "B" if m < HALF else "tie"


def score(seed, s):
    means = dict(zip(ARMS, (exact_mean(s["share"][i, CLOSE]) for i in range(len(ARMS)))))
    b, l, f = means["blind"], means["live"], means["fixed"]
    control = b < HALF and l >= DOMINANT
    retained = control and f >= DOMINANT
    lost = control and f < HALF
    outcome = ("ineligible" if not control else "retained" if retained else
               "lost" if lost else "intermediate")
    lmf, fmb = l - f, f - b
    lawn_n = {a: int(((s["cover"][i, CLOSE] >= 0.95) | (s["food_cv"][i, CLOSE] <= 0.05)).sum())
              for i, a in enumerate(ARMS)}
    habitat = {a: {k: dict(first=float(s[k][i, 0]), last=float(s[k][i, -1]),
                           mean_last30=float(exact_mean(s[k][i, CLOSE])))
                   for k in ("cover", "food_cv")} for i, a in enumerate(ARMS)}
    return dict(
        seed=seed,
        means={a: float(v) for a, v in means.items()},
        means_exact={a: str(v) for a, v in means.items()},
        wins={a: win(v) for a, v in means.items()},
        control=control, retained=retained, lost=lost, outcome=outcome,
        live_minus_fixed=float(lmf), live_minus_fixed_exact=str(lmf),
        fixed_minus_blind=float(fmb), fixed_minus_blind_exact=str(fmb),
        lawn_samples=lawn_n,
        lawn={a: n >= LAWN_MIN for a, n in lawn_n.items()},
        habitat=habitat)


def verdict(controls, retained, lost):
    return ("baseline_missing" if controls < 4 else
            "fixed_sufficient" if retained >= 4 else
            "updates_matter" if lost >= 4 else "mixed")


def recount(root):
    root, rows, errors = Path(root), [], []
    try:
        need(root.is_dir() and not root.is_symlink(), "missing records directory")
        extra = {p.name for p in root.iterdir()} - {str(s) for s in SEEDS}
        need(not extra, f"unexpected records {sorted(extra)}")
    except (OSError, ValueError) as e:
        errors.append(str(e))
    for seed in SEEDS:
        try:
            rows.append(score(seed, load(root / str(seed), seed)))
        except (OSError, ValueError, KeyError, TypeError, ArithmeticError) as e:
            errors.append(f"{seed}: {e}")
    out = dict(errors=errors, results=rows, controls=None, retained=None, lost=None,
               lawns=None, verdict="invalid")
    if errors or len(rows) != len(SEEDS):
        return out
    n = {k: sum(r[k] for r in rows) for k in ("control", "retained", "lost")}
    # Secondary diagnostic only: a world counts once if any arm flags; never a veto.
    lawns = sum(any(r["lawn"].values()) for r in rows)
    out.update(controls=n["control"], retained=n["retained"], lost=n["lost"], lawns=lawns,
               verdict=verdict(n["control"], n["retained"], n["lost"]))
    return out


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) != 1:
        out = dict(errors=[USAGE], results=[], controls=None, retained=None, lost=None,
                   lawns=None, verdict="invalid")
    else:
        out = recount(argv[0])
    print(json.dumps(out, allow_nan=False))
    return 1 if out["verdict"] == "invalid" else 0


if __name__ == "__main__":
    sys.exit(main())
