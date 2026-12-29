"""Synthetic boundary parity check for gradual-body-map-score/1 across 6,000 sets."""
import importlib.util
import json
import math
import sys
from pathlib import Path
import numpy as np


def load(name, path):
    d = str(Path(path).resolve().parent)
    if d not in sys.path:
        sys.path.insert(0, d)
    s = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    return m


S = load("score_a", sys.argv[1])
C = load("rules_b", sys.argv[2])
rng = np.random.default_rng(2026122902)
DIRS = ("north", "east", "south", "west")


def leaves(obj, path=()):
    if isinstance(obj, dict) and obj:
        for k, v in obj.items():
            yield from leaves(v, path + (str(k),))
    elif isinstance(obj, list) and obj:
        for i, v in enumerate(obj):
            yield from leaves(v, path + (str(i),))
    else:
        yield path, obj


def same(a, b):
    la, lb = dict(leaves(a)), dict(leaves(b))
    if set(la) != set(lb):
        return False, f"keys differ: {sorted(set(la) ^ set(lb))[:6]}"
    for k, va in la.items():
        vb = lb[k]
        if type(va) is not type(vb):
            return False, f"{'.'.join(k)} type {type(va)} vs {type(vb)}"
        if va is None or isinstance(va, bool):
            if va is not vb:
                return False, f"{'.'.join(k)} {va!r} vs {vb!r}"
        elif isinstance(va, float):
            if not math.isclose(va, vb, rel_tol=1e-9, abs_tol=1e-12):
                return False, f"{'.'.join(k)} {va!r} vs {vb!r}"
        elif va != vb:
            return False, f"{'.'.join(k)} {va!r} vs {vb!r}"
    return True, "ok"


def synth_case():
    mode = str(rng.choice(["pass_fed", "pass_cost", "fail_home", "fail_lose", "c1_fail", "c2_fail", "undetermined", "practice_only"]))
    if mode == "practice_only":
        seeds = [66, 67]
    elif mode == "undetermined":
        seeds = [s for s in range(56, 66) if s not in (56, 61, 62)]
    else:
        seeds = list(range(56, 66))
    worlds = []
    for s in seeds:
        grp = "pulse" if 56 <= s <= 60 else "density" if 61 <= s <= 65 else "outside"
        if mode == "undetermined" and s in (57, 63):
            worlds.append({"seed": s, "group": grp, "valid": False, "copies": None})
            continue
        hm = 0.30 if mode == "c1_fail" else float(rng.choice([0.55, 0.82, 0.91]))
        hl = float(rng.uniform(230.0, 290.0))
        f0 = float(rng.uniform(250.0, 270.0))
        f20_h = float(rng.uniform(0.003, 0.008))
        copies = {
            "home": {
                "left": hl, "peak_food": hl * 1.03, "food0": f0,
                "matches": {"home": hm, **{d: float(rng.choice([-0.1, 0.05])) for d in DIRS}},
                "first20": f20_h, "course": {},
            },
            "twin": {
                "left": hl * (1.15 if mode == "c2_fail" else float(rng.choice([1.0, 0.99, 1.01]))),
                "peak_food": hl * 1.03, "food0": f0,
                "matches": {"home": hm + (0.25 if mode == "c2_fail" else float(rng.choice([0.0, 0.01, -0.01]))),
                            **{d: 0.0 for d in DIRS}},
                "first20": f20_h, "course": {},
            },
        }
        for d in DIRS:
            if mode in ("pass_fed", "pass_cost"):
                md = max(0.5 * hm + 0.05, 0.68)
                mh = md - float(rng.choice([0.22, 0.45]))
                others = {o: md - float(rng.choice([0.12, 0.35])) for o in DIRS if o != d}
            elif mode == "fail_home":
                md = 0.15
                mh = 0.75
                others = {o: 0.0 for o in DIRS if o != d}
            else:
                md = 0.25
                mh = 0.10
                others = {o: 0.22 for o in DIRS if o != d}
            dl = hl * (float(rng.choice([0.96, 1.03])) if mode == "pass_fed" else float(rng.choice([1.09, 1.22])))
            copies[d] = {
                "left": dl, "peak_food": max(dl, f0 * float(rng.choice([1.05, 1.25]))), "food0": f0,
                "matches": {"home": mh, d: md, **others}, "first20": f20_h - 3e-6, "course": {},
            }
        worlds.append({"seed": s, "group": grp, "valid": True, "copies": copies})
    return worlds


MOVED = json.load(open(Path(sys.argv[1]).resolve().parents[2] / "study/moved_body_map/results/score.json"))
n = int(sys.argv[3])
bad = 0
verdicts, readings = {}, {}
for i in range(n):
    w = synth_case()
    a = S.evaluate(w)
    b = C.evaluate(w, MOVED)
    ok, msg = same(a, b)
    if not ok:
        bad += 1
        if bad <= 5:
            print("MISMATCH", i, msg)
    verdicts[a["primary"]["verdict"]] = verdicts.get(a["primary"]["verdict"], 0) + 1
    readings[str(a["reading"])] = readings.get(str(a["reading"]), 0) + 1
print(f"result sets {n} disagreements {bad} | verdicts {verdicts} | readings {readings}")
sys.exit(1 if bad else 0)
