"""Independent second recount of OSCILLIS density records.

Usage: python -B -m density.recount OUT/records

Reads only series.npz and meta.json (NumPy and stdlib only). Endpoint and state
integrity are left to density.audit. Emits strict JSON; exit 1 on invalid data.
"""
from __future__ import annotations

import json
import math
import sys
from fractions import Fraction
from pathlib import Path

import numpy as np

SEEDS = (61, 62, 63, 64, 65)
ARMS = ("normal_off", "normal_on", "free_off", "free_on")
GENOME = "c5f81ab67ae9b646e0d21f51684a42d94e1bbe8c73a97fbdc7b68e9acaa2f3cb"
KEYS = ("share", "hybrid", "body", "food", "cover", "food_cv")
FILES = {"initial.npz", "series.npz", "meta.json", *(f"{a}.npz" for a in ARMS)}
TIMES = np.arange(0, 300_001, 1000, dtype=np.int64)
HALF = Fraction(1, 2)


def need(ok, msg):
    if not ok:
        raise ValueError(msg)


def is_hex(v):
    return type(v) is str and len(v) == 64 and all(c in "0123456789abcdef" for c in v)


def exact_mean(values):
    return sum(map(Fraction, (float(v) for v in values)), Fraction(0)) / len(values)


def strict(x):
    return x if math.isfinite(x) else (_ for _ in ()).throw(ValueError(f"nonfinite {x!r}"))


def load(folder, seed):
    need(folder.is_dir() and not folder.is_symlink(), "missing folder")
    names = {p.name for p in folder.iterdir()}
    need(names == FILES, f"files differ {sorted(names ^ FILES)}")
    meta = json.loads((folder / "meta.json").read_text(), parse_constant=strict)
    want = dict(seed=seed, species="SPECIES_001_OSCILLIS", genome_sha256=GENOME,
                steps=300_000, arms=list(ARMS), gains=[0, 10, 0, 10],
                thresholds=[0.3, 0.3, 0, 0])
    need(isinstance(meta, dict), "meta not an object")
    for k, v in want.items():
        need(k in meta and meta[k] == v and type(meta[k]) is type(v), f"meta {k}")
    for k in ("seed", "steps"):
        need(type(meta[k]) is int, f"meta {k} type")
    for k in ("gains", "thresholds"):
        need(not any(type(x) is bool for x in meta[k]), f"meta {k} bool")
    h = meta.get("sha256")
    need(type(h) is dict and set(h) == {"initial", *ARMS}, "meta sha256 keys")
    need(all(is_hex(v) for v in h.values()), "meta sha256 values")
    st = meta.get("start_sha256")
    need(type(st) is list and len(st) == 4 and all(is_hex(v) for v in st), "meta start_sha256")
    need(all(v == h["initial"] for v in st), "meta start_sha256 != initial")
    d = meta.get("max_drift")
    need(type(d) is float and 0 <= d <= 1e-12, "meta max_drift")
    with np.load(folder / "series.npz", allow_pickle=False) as z:
        s = {k: z[k] for k in z.files}
    need(set(s) == {"t", *KEYS}, f"series keys {sorted(s)}")
    need(s["t"].dtype == np.int64 and np.array_equal(s["t"], TIMES), "time schedule")
    for k in KEYS:
        a = s[k]
        need(a.dtype == np.float64 and a.shape == (4, 301), f"{k} shape or dtype")
        need(np.isfinite(a).all(), f"{k} nonfinite")
    need((s["body"] > 0).all(), "nonpositive body")
    need((s["food"] >= 0).all() and (s["food_cv"] >= 0).all(), "negative resource")
    for k in ("share", "hybrid", "cover"):
        need(((s[k] >= 0) & (s[k] <= 1)).all(), f"{k} outside [0, 1]")
    return s


def score(seed, s):
    means = [exact_mean(s["share"][i, 271:]) for i in range(4)]
    no, nn, fo, fn = means
    inter = (nn - no) - (fn - fo)
    control = no < HALF < nn
    lawn_n = [int(((s["cover"][i, 271:] >= 0.95) | (s["food_cv"][i, 271:] <= 0.05)).sum())
              for i in range(4)]
    habitat = {a: {k: dict(first=float(s[k][i, 0]), last=float(s[k][i, -1]),
                           mean_last30=float(exact_mean(s[k][i, 271:])))
                   for k in ("cover", "food_cv")} for i, a in enumerate(ARMS)}
    return dict(
        seed=seed,
        means={a: float(m) for a, m in zip(ARMS, means)},
        means_exact={a: str(m) for a, m in zip(ARMS, means)},
        interaction=float(inter), interaction_exact=str(inter),
        wins={a: "A" if m > HALF else "B" if m < HALF else "tie" for a, m in zip(ARMS, means)},
        control=control,
        retained=control and fo < HALF < fn,
        lost=control and fn < HALF and inter > 0,
        lawn_samples=dict(zip(ARMS, lawn_n)),
        lawn={a: n >= 24 for a, n in zip(ARMS, lawn_n)},
        habitat=habitat)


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
    lawns = sum(any(r["lawn"].values()) for r in rows)
    out.update(controls=n["control"], retained=n["retained"], lost=n["lost"], lawns=lawns)
    out["verdict"] = ("baseline_missing" if n["control"] < 4 else
                      "habitat_changed" if lawns else
                      "flip_survives" if n["retained"] >= 4 else
                      "A_win_lost" if n["lost"] >= 4 else "mixed")
    return out


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) != 1:
        out = dict(errors=["usage: python -B -m density.recount OUT/records"], verdict="invalid")
    else:
        out = recount(argv[0])
    print(json.dumps(out, allow_nan=False))
    return 1 if out["verdict"] == "invalid" else 0


if __name__ == "__main__":
    sys.exit(main())
