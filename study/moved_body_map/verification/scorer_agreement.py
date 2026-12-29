"""Synthetic boundary parity check: pass 6,000 synthetic result sets to both independent scorers and compare every leaf."""
import importlib.util
import math
import sys
import numpy as np


def load(name, path):
    s = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    return m


S = load("score_a", sys.argv[1])
C = load("rules_b", sys.argv[2])
rng = np.random.default_rng(20261229)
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
        return False, f"keys differ: {sorted(set(la) ^ set(lb))[:4]}"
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
    mode = str(rng.choice(["pass_fed", "pass_cost", "fail_home", "fail_break", "c1_fail", "c2_fail", "undetermined"]))
    unscored = [56, 61, 62] if mode == "undetermined" else []
    seeds = [s for s in range(56, 66) if s not in unscored]
    worlds = []
    for s in seeds:
        grp = "pulse" if s <= 60 else "density"
        if mode == "undetermined" and s in (57, 63):
            worlds.append({"seed": s, "group": grp, "valid": False, "copies": None})
            continue
        hm = 0.30 if mode == "c1_fail" else float(rng.choice([0.50, 0.80, 0.90]))
        hl = float(rng.uniform(220.0, 300.0))
        f20_h = float(rng.uniform(0.003, 0.008))
        copies = {
            "home": {
                "left": hl,
                "matches": {"home": hm, **{d: float(rng.choice([-0.1, 0.05])) for d in DIRS}},
                "first20": f20_h,
                "course": {},
            },
            "twin": {
                "left": hl * (1.15 if mode == "c2_fail" else float(rng.choice([1.0, 0.98, 1.02]))),
                "matches": {"home": hm + (0.25 if mode == "c2_fail" else float(rng.choice([0.0, 0.02, -0.02]))),
                            **{d: 0.0 for d in DIRS}},
                "first20": f20_h,
                "course": {},
            },
        }
        for d in DIRS:
            if mode in ("pass_fed", "pass_cost"):
                md = max(0.5 * hm + 0.05, 0.65)
                mh = md - float(rng.choice([0.21, 0.45]))
                others = {o: md - float(rng.choice([0.11, 0.35])) for o in DIRS if o != d}
            elif mode == "fail_home":
                md = 0.15
                mh = 0.75
                others = {o: 0.0 for o in DIRS if o != d}
            else:
                md = 0.25
                mh = 0.10
                others = {o: 0.22 for o in DIRS if o != d}
            dl = hl * (float(rng.choice([0.96, 1.03])) if mode == "pass_fed" else float(rng.choice([1.08, 1.18])))
            df20 = f20_h - float(rng.choice([5e-6, 1e-6, -2e-6]))
            copies[d] = {"left": dl, "matches": {"home": mh, d: md, **others}, "first20": df20, "course": {}}
        worlds.append({"seed": s, "group": grp, "valid": True, "copies": copies})
    return worlds, unscored


n = int(sys.argv[3])
bad = 0
verdicts, readings = {}, {}
for i in range(n):
    w, u = synth_case()
    a, b = S.evaluate(w, unscored=u), C.evaluate(w)
    ok, msg = same(a, b)
    if not ok:
        bad += 1
        if bad <= 5:
            print("MISMATCH", i, msg)
    verdicts[a["primary"]["verdict"]] = verdicts.get(a["primary"]["verdict"], 0) + 1
    readings[str(a["reading"])] = readings.get(str(a["reading"]), 0) + 1
print(f"result sets {n} disagreements {bad} | verdicts {verdicts} | readings {readings}")
sys.exit(1 if bad else 0)
