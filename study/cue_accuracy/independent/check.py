"""Independent offline checker for the one-step food cue accuracy study.

    python -B study/cue_accuracy/independent/check.py --repo CHECKOUT --out NEW.json

Reads the runner's two JSON records, Git history and the published inputs. It never imports
runner code, the engine or JAX, and never measures anything. Standard library plus NumPy.

Exit 0: the evidence is valid (the scientific answer may be yes or no).
Exit 1: the evidence is invalid; the reasons are in the output and no score is given.
Exit 2: usage error or the output file already exists.
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import math
import os
import re
import statistics
import subprocess
import sys
from pathlib import Path

for _v in ("OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "OMP_NUM_THREADS"):
    os.environ.setdefault(_v, "1")

import numpy as np  # noqa: E402

BASE = "d0d1a801bfa5ccb84c63fa1d1a3b6e28a55d7a78"
STUDY = "study/cue_accuracy"
FROZEN = f"{STUDY}/frozen/predictions.json"
RAW = f"{STUDY}/results/raw.json"
PUBLISHED_RAW = "study/reached_flow/results/raw.json"
PUBLISHED_RAW_SHA256 = "6cbec5f9eda49eed33516c2c51099d57356166c8e855d68c274dcef2a752250e"
PUBLISHED_FROZEN = "study/reached_flow/frozen/predictions.json"
THRESHOLD_FROZEN = "study/threshold_flow/frozen/predictions.json"
GENOME = "outputs/species/SPECIES_001_OSCILLIS_genome.json"
GENOME_SHA256 = "c5f81ab67ae9b646e0d21f51684a42d94e1bbe8c73a97fbdc7b68e9acaa2f3cb"
# Everything the readout depends on; must be the published bytes at every relevant commit.
PINNED = ("engine", "scripts/food_selection.py", "outputs/species", "study/reached_flow",
          "study/threshold_flow", "study/triple_response", "study/marked_l",
          "density/results/modal-61-65")
GROUPS = {
    "reversal": {"seeds": (51, 52, 53, 54, 55), "X": "control", "Y": "switch",
                 "root": "study/reached_flow/inputs/reversal/results/modal-51-55"},
    "pulse": {"seeds": (56, 57, 58, 59, 60), "X": "never", "Y": "always",
              "root": "study/reached_flow/inputs/pulse/results/modal-56-60"},
    "density": {"seeds": (61, 62, 63, 64, 65), "X": "normal_off", "Y": "normal_on",
                "root": "density/results/modal-61-65"},
}
SEEDS = tuple(s for g in GROUPS.values() for s in g["seeds"])
SIDES = ("X", "Y")
OFFSET = {"H": (0, 0), "N": (-32, 0), "E": (0, 32), "S": (32, 0), "W": (0, -32)}
SHIFTED = ("N", "E", "S", "W")
SOURCES = ("home", "own", "foreign")
CELLS = tuple([("home", "H", c) for c in ("H", *SHIFTED, "mean", "blind")]
              + [(s, f, c) for s in ("own", "foreign") for f in SHIFTED
                 for c in (*SHIFTED, "mean", "blind")])
KEYS = frozenset((s, x, *c) for s in SEEDS for x in SIDES for c in CELLS)
NUMBERS = ("fraction", "packing", "overlap", "mass_drift", "food_total", "eaten")
TOL = 1e-12          # fraction units: identity checks and sign deadband
FLOOR = 1e-6         # practical floor p, strict
SHA = re.compile(r"[0-9a-f]{64}\Z")


class Malformed(ValueError):
    """The evidence cannot be read as the agreed record."""


class Failures(dict):
    """check name -> {count, first examples}; an empty mapping means nothing failed."""

    def add(self, name, detail):
        e = self.setdefault(name, {"count": 0, "examples": []})
        e["count"] += 1
        if len(e["examples"]) < 5:
            e["examples"].append(str(detail)[:300])


# ------------------------------- reading -------------------------------
class Git:
    """Read-only Git access with small pack windows, no replacement objects, no inherited GIT_*."""

    def __init__(self, repo):
        self.repo = Path(repo)
        self.env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        self.env.update(GIT_NO_REPLACE_OBJECTS="1", GIT_OPTIONAL_LOCKS="0",
                        GIT_NO_LAZY_FETCH="1", GIT_TERMINAL_PROMPT="0", LC_ALL="C")

    def run(self, *args):
        return subprocess.run(
            ["git", "-c", "core.packedGitWindowSize=16m", "-c", "core.packedGitLimit=64m",
             "-c", "core.fsmonitor=false", *args],
            cwd=self.repo, env=self.env, capture_output=True)

    def bytes(self, *args):
        p = self.run(*args)
        if p.returncode:
            raise Malformed(f"git {' '.join(args)[:200]}: {p.stderr.decode(errors='replace')[:200]}")
        return p.stdout

    def text(self, *args):
        return self.bytes(*args).decode("utf-8", "surrogateescape").strip()

    def blob(self, commit, path):
        return self.bytes("cat-file", "blob", f"{commit}:{path}")

    def has(self, commit, path):
        return self.run("cat-file", "-e", f"{commit}:{path}").returncode == 0

    def ancestor(self, a, b):
        return self.run("merge-base", "--is-ancestor", a, b).returncode == 0

    def names(self, *args):
        return [n for n in self.bytes(args[0], "-z", *args[1:]).decode("utf-8", "surrogateescape").split("\0") if n]


def strict_json(raw: bytes) -> dict:
    """JSON object; duplicate keys, NaN, infinities and overflowing numbers are errors."""
    def pairs(items):
        d = dict(items)
        if len(d) != len(items):
            raise Malformed("duplicate JSON key")
        return d

    def constant(name):
        raise Malformed(f"non-finite JSON number {name}")

    def real(text):
        v = float(text)
        if not math.isfinite(v):
            raise Malformed(f"non-finite JSON number {text[:40]}")
        return v
    try:
        obj = json.loads(raw.decode("utf-8"), object_pairs_hook=pairs, parse_constant=constant,
                         parse_float=real)
    except Malformed:
        raise
    except (ValueError, RecursionError) as e:
        raise Malformed(f"unreadable JSON: {e}") from None
    if type(obj) is not dict:
        raise Malformed("top level is not an object")
    return obj


def sha256(b) -> str:
    return hashlib.sha256(b).hexdigest()


def le_bytes(a) -> bytes:
    return np.asarray(a, dtype="<f8").tobytes(order="C")


def pearson(a, b) -> float:
    a, b = a - a.mean(), b - b.mean()
    return float(np.sum(a * b) / math.sqrt(float(np.sum(a * a)) * float(np.sum(b * b))))


# ------------------------------- published inputs -------------------------------
def _meta_ok(meta, group, seed, side):
    """Labels in meta.json and the state digest it promises for this arm."""
    arm = GROUPS[group][side]
    ok = (meta["seed"] == seed and meta["species"] == "SPECIES_001_OSCILLIS"
          and meta["genome_sha256"] == GENOME_SHA256 and meta["steps"] == 300000)
    if group == "reversal":
        return (ok and meta["gain"] == [0, 10] and meta["fork_step"] == 150000
                and meta["start_sha256"][0] == meta["start_sha256"][1] == meta["fork_sha256"],
                meta["end_sha256"][SIDES.index(side)])
    i = meta["arms"].index(arm)
    if group == "pulse":
        ok = ok and meta["fork_step"] == 1000 and meta["gains"][i] == ([0, 0] if side == "X" else [10, 10])
    else:
        ok = ok and meta["gains"][i] == (0 if side == "X" else 10) and meta["thresholds"][i] == 0.3
    return ok, meta["sha256"][arm]


def load_published(git: Git) -> dict:
    """Rebuild identities, edible maps and native values from the published commit only."""
    def need(ok, what):
        if not ok:
            raise Malformed(f"published input check failed: {what}")

    raw_bytes = git.blob(BASE, PUBLISHED_RAW)
    need(sha256(raw_bytes) == PUBLISHED_RAW_SHA256, "published raw.json digest")
    need(sha256(git.blob(BASE, GENOME)) == GENOME_SHA256, "genome digest")
    pub = {(r["seed"], r["side"]): r for r in strict_json(raw_bytes)["rows"]}
    fro = {(r["seed"], r["side"]): r for r in strict_json(git.blob(BASE, PUBLISHED_FROZEN))["rows"]}
    tf = strict_json(git.blob(BASE, THRESHOLD_FROZEN))
    c = tf["config"]
    need((c["species"], c["seed"], c["transport"], c["kappa"], c["food_sense_on"], c["food_sense_off"])
         == ("SPECIES_001_OSCILLIS", 442, "per_channel", 3.0, 10.0, 0.0), "readout settings")
    need(c["food_params"]["uptake"] == 0.05 and c["food_params"]["threshold"] == 0.3
         and c["cfg"]["food_sense"] == 10.0 and c["cfg"]["size"] == 128, "feeding settings")
    for path, digest in tf["engine_file_sha256"].items():
        need(sha256(git.blob(BASE, path)) == digest, f"engine file {path}")

    maps, states = {}, {}
    for group, g in GROUPS.items():
        sums = dict(reversed(line.split(None, 1)) for line in
                    git.blob(BASE, f"{g['root']}/SHA256SUMS").decode().splitlines() if line.strip())
        for seed in g["seeds"]:
            mrel = f"records/{seed}/meta.json"
            mraw = git.blob(BASE, f"{g['root']}/{mrel}")
            need(sums.get(mrel) == sha256(mraw), f"{seed} meta checksum")
            meta = strict_json(mraw)
            for side in SIDES:
                rel = f"records/{seed}/{g[side]}.npz"
                blob = git.blob(BASE, f"{g['root']}/{rel}")
                need(sums.get(rel) == sha256(blob), f"{seed}{side} file checksum")
                with np.load(io.BytesIO(blob), allow_pickle=False) as z:
                    need(sorted(z.files) == ["A", "F", "G"], f"{seed}{side} fields")
                    A, G, F = z["A"], z["G"], z["F"]
                need([a.shape for a in (A, G, F)] == [(3, 128, 128), (9, 128, 128), (128, 128)]
                     and all(a.dtype == np.float64 and np.isfinite(a).all() for a in (A, G, F)),
                     f"{seed}{side} arrays")
                d = hashlib.sha256()
                for a in (A, G, F):
                    d.update(le_bytes(a))
                digest = d.hexdigest()
                labels, promised = _meta_ok(meta, group, seed, side)
                need(labels, f"{seed}{side} labels")
                p, f = pub[seed, side], fro[seed, side]
                need(digest == promised == p["state_sha256"] == f["state_sha256"], f"{seed}{side} state")
                F = np.ascontiguousarray(F)
                need(float(F.min()) >= 0 and float(np.sum(F)) > 0, f"{seed}{side} food")
                maps[seed, side] = F
                states[seed, side] = {
                    "state": digest, "group": group, "total": float(np.sum(F)), "on": p["on"],
                    "off": p["off"], "forecast": f["threshold"], "food": {},
                    "corr_body_food": pearson(A.sum(0), F)}
    need(set(states) == {(s, x) for s in SEEDS for x in SIDES} and
         len({s["state"] for s in states.values()}) == 30, "30 distinct states")

    for (seed, side), st in states.items():
        F, D = maps[seed, side], maps[seed, "Y" if side == "X" else "X"]
        foreign = D * (np.sum(F) / np.sum(D))
        for source, m in (("home", F), ("own", F), ("foreign", foreign)):
            for pos in (("H",) if source == "home" else SHIFTED):
                st["food"][source, pos] = sha256(le_bytes(np.roll(m, OFFSET[pos], (0, 1))))
        need(len(set(st["food"].values())) == 9, f"{seed}{side} edible maps distinct")
        roll = lambda m, a: np.roll(m, OFFSET[a], (0, 1))  # noqa: E731
        st["corr"] = {"own_vs_foreign_unshifted": pearson(F, D),
                      "home_food_vs_shifted_cue": {c: pearson(F, roll(F, c)) for c in SHIFTED}}
        for source, m in (("own", F), ("foreign", D)):
            st["corr"][source] = {f"{a}{b}": pearson(roll(m, a), roll(m, b))
                                  for i, a in enumerate(SHIFTED) for b in SHIFTED[i + 1:]}
    return {"states": states}


# ------------------------------- records -------------------------------
def _number(v):
    """float for a finite int/float that is not a bool, else None."""
    if type(v) not in (int, float):
        return None
    try:
        v = float(v)
    except OverflowError:
        return None
    return v if math.isfinite(v) else None


def _index(doc, name, numbers, states, bad):
    """Rows by key, or None if any row or the coverage is unusable."""
    rows = doc.get("rows")
    if type(rows) is not list:
        bad.add(f"{name}_schema", "rows is not a list")
        return None
    out, broken = {}, False
    for i, r in enumerate(rows):
        if type(r) is not dict:
            bad.add(f"{name}_schema", f"row {i} is not an object")
            broken = True
            continue
        key = tuple(r.get(k) for k in ("seed", "side", "source", "food", "cue"))
        if type(key[0]) is not int or any(type(k) is not str for k in key[1:]):
            bad.add(f"{name}_schema", f"row {i} identity {key!r}")
            broken = True
            continue
        if key not in KEYS or key in out:
            bad.add(f"{name}_coverage", f"row {i} {'repeated' if key in out else 'unregistered'} {key}")
            broken = True
            continue
        vals = {n: _number(r.get(n)) for n in numbers}
        for n, v in vals.items():
            if v is None:
                bad.add(f"{name}_schema", f"{key} {n}={r.get(n, 'missing')!r:.60}")
                broken = True
        st = states[key[:2]]
        if r.get("state_sha256") != st["state"]:
            bad.add(f"{name}_state_digest", key)
        if r.get("food_sha256") != st["food"][key[2:4]]:
            bad.add(f"{name}_food_digest", key)
        out[key] = vals
    missing = KEYS - set(out)
    if missing:
        bad.add(f"{name}_coverage", f"{len(missing)} missing, first {sorted(missing)[0]}")
    return None if broken or missing else out


def check_records(frozen: dict, raw: dict, states: dict):
    """(cells, failures). cells is None when either table is structurally unusable."""
    bad = Failures()
    gates = raw.get("gates")
    if type(gates) is not dict or not gates or any(not k.strip() or v is not True for k, v in gates.items()):
        bad.add("runner_gates", f"need a nonempty map of names to true, got {gates!r:.200}")
    f = _index(frozen, "frozen", ("pred",), states, bad)
    r = _index(raw, "raw", NUMBERS, states, bad)
    if f is None or r is None:
        return None, bad
    for row in frozen["rows"]:
        leak = set(row) & set(NUMBERS) - {"food_total"}
        if leak:
            bad.add("forecast_has_outcome", sorted(leak))
    for row in raw["rows"]:
        key = tuple(row[k] for k in ("seed", "side", "source", "food", "cue"))
        if "pred" in row and _number(row["pred"]) != f[key]["pred"]:
            bad.add("raw_forecast_copy", key)
    for key, v in r.items():
        st = states[key[:2]]
        if not 0 <= v["fraction"] <= 1 or not 0 <= v["packing"] <= 1 or v["eaten"] < 0:
            bad.add("fraction_range", key)
        if not 0 <= v["mass_drift"] < TOL:
            bad.add("mass_drift", (key, v["mass_drift"]))
        if v["food_total"] <= 0 or abs(v["food_total"] - st["total"]) > TOL * st["total"]:
            bad.add("food_total", (key, v["food_total"], st["total"]))
        elif abs(v["eaten"] / v["food_total"] - v["fraction"]) > TOL:
            bad.add("eaten_ratio", key)
        if abs(math.fsum((v["packing"], v["overlap"], -v["fraction"]))) > TOL:
            bad.add("decomposition", key)
        if key[4] == "blind" and f[key]["pred"] != 0:
            bad.add("blind_forecast", key)
    for (seed, side), st in states.items():
        home = (seed, side, "home", "H")
        for cue, want in (("H", st["on"]), ("blind", st["off"])):
            if abs(r[(*home, cue)]["fraction"] - want) > TOL:
                bad.add("native_equivalence", (seed, side, cue, r[(*home, cue)]["fraction"], want))
        if abs(f[(*home, "H")]["pred"] - st["forecast"]) > TOL:
            bad.add("native_forecast", (seed, side, f[(*home, "H")]["pred"], st["forecast"]))
        # Packing depends on the motion alone, and the motion on the cue map alone. Home and
        # own cues are the same maps; blind ignores the map entirely.
        motion = {}
        for source, food, cue in CELLS:
            family = "any" if cue == "blind" else "donor" if source == "foreign" else "native"
            motion.setdefault((family, cue), []).append(r[seed, side, source, food, cue]["packing"])
        for m, u in motion.items():
            if max(u) - min(u) > TOL:
                bad.add("motion_packing", (seed, side, *m, max(u) - min(u)))
        first = {}
        for m, u in motion.items():
            if m[1] != "mean" and first.setdefault(u[0], m) != m:
                bad.add("motion_collision", (seed, side, first[u[0]], m))
    return {k: {**r[k], "pred": f[k]["pred"]} for k in r}, bad



# ------------------------------- readout -------------------------------
def mean(values) -> float:
    values = list(values)
    return math.fsum(values) / len(values)


def agreement(values: dict, negative=False, floor=FLOOR) -> dict:
    """At least 12 of 15 seeds, and at least 3 of 5 in every group, strictly beyond the floor."""
    hit = {s: (-v if negative else v) > floor for s, v in values.items()}
    by_group = {g: sum(hit[s] for s in GROUPS[g]["seeds"]) for g in GROUPS}
    count = sum(by_group.values())
    return {"count": count, "n": len(SEEDS), "by_group": by_group,
            "pass": count >= 12 and min(by_group.values()) >= 3}


def summary(values: dict) -> dict:
    """One number per seed: never pools cells or sides."""
    return {"per_seed": {str(s): values[s] for s in SEEDS},
            "median": statistics.median(values.values()),
            "group_mean": {g: mean(values[s] for s in GROUPS[g]["seeds"]) for g in GROUPS},
            "above_p": agreement(values), "below_minus_p": agreement(values, negative=True),
            "above_zero_count": agreement(values, floor=TOL)["count"],
            "below_zero_count": agreement(values, negative=True, floor=TOL)["count"],
            "within_1e-12_of_floor": [s for s, v in values.items() if abs(abs(v) - FLOOR) <= TOL]}


def levels(cells, seed, side, source, field) -> dict:
    """T truthful, W wrong, M mean cue, B blind, averaged over edible positions."""
    foods = ("H",) if source == "home" else SHIFTED
    get = lambda f, c: cells[seed, side, source, f, c][field]  # noqa: E731
    return {"T": mean(get(f, f) for f in foods),
            "W": mean(get(f, c) for f in foods for c in SHIFTED if c != f),
            "M": mean(get(f, "mean") for f in foods), "B": mean(get(f, "blind") for f in foods)}


CONTRASTS = {"D": "TW", "T_minus_M": "TM", "T_minus_B": "TB", "W_minus_B": "WB", "M_minus_B": "MB"}
METRICS = ("D", "T_minus_M", "T_minus_B", "J", "W_minus_B", "M_minus_B")


def score(cells: dict, states: dict) -> dict:
    rec = {}
    for seed in SEEDS:
        for side in SIDES:
            for source in SOURCES:
                lv = {f: levels(cells, seed, side, source, f)
                      for f in ("fraction", "packing", "overlap", "pred")}
                r = {"seed": seed, "group": states[seed, side]["group"], "side": side,
                     "source": source, **lv["fraction"]}
                for name, (a, b) in CONTRASTS.items():
                    r[name] = lv["fraction"][a] - lv["fraction"][b]
                    r[f"{name}_packing"] = lv["packing"][a] - lv["packing"][b]
                    r[f"{name}_overlap"] = lv["overlap"][a] - lv["overlap"][b]
                    r[f"{name}_pred"] = lv["pred"][a] - lv["pred"][b]
                r["J"] = min(r["D"], r["T_minus_M"], r["T_minus_B"])
                foods = ("H",) if source == "home" else SHIFTED
                ids = [(seed, side, source, f, c) for f in foods for c in
                       (("H",) if source == "home" else ()) + (*SHIFTED, "mean")]
                actual = [cells[k]["fraction"] - cells[(*k[:4], "blind")]["fraction"] for k in ids]
                r["movement_mae"] = mean(abs(a - cells[k]["pred"]) for a, k in zip(actual, ids))
                r["movement_mae_zero"] = mean(abs(a) for a in actual)
                r["movement_mean_residual"] = mean(a - cells[k]["pred"] for a, k in zip(actual, ids))
                rec[seed, side, source] = r

    def by_seed(fn):
        return summary({s: fn(s) for s in SEEDS})

    rules = {x: {q: {m: by_seed(lambda s: rec[s, x, q][m]) for m in METRICS}
                 for q in SOURCES} for x in SIDES}
    parts = {x: {q: {m: {p: statistics.median(rec[s, x, q][f"{m}_{p}"] for s in SEEDS)
                         for p in ("packing", "overlap")} for m in CONTRASTS}
                 for q in SOURCES} for x in SIDES}

    d = lambda s, x, q: rec[s, x, q]["D"]  # noqa: E731
    history = {
        "D_Y_minus_X": {q: by_seed(lambda s: d(s, "Y", q) - d(s, "X", q)) for q in SOURCES},
        "within_donor": {
            "Y_pattern": by_seed(lambda s: d(s, "Y", "own") - d(s, "X", "foreign")),
            "X_pattern": by_seed(lambda s: d(s, "Y", "foreign") - d(s, "X", "own")),
            "mean": by_seed(lambda s: mean((d(s, "Y", "own") - d(s, "X", "foreign"),
                                            d(s, "Y", "foreign") - d(s, "X", "own"))))},
        "pattern_effect": by_seed(lambda s: mean((d(s, "Y", "own") - d(s, "Y", "foreign"),
                                                  d(s, "X", "foreign") - d(s, "X", "own")))),
        "own_map_advantage": by_seed(lambda s: mean((d(s, "Y", "own") - d(s, "Y", "foreign"),
                                                     d(s, "X", "own") - d(s, "X", "foreign")))),
        "note": "within_donor.mean equals the average of the own and foreign Y-X differences by "
                "algebra, so it is not separate support; agreement of Y_pattern and X_pattern is."}
    home = {x: {f"home_minus_{q}": {m: by_seed(lambda s: rec[s, x, "home"][m] - rec[s, x, q][m])
                                    for m in ("D", "J", "T_minus_M", "T_minus_B")}
                for q in ("own", "foreign")} for x in SIDES}

    def forecast(x, q, metric="D"):
        act = {s: rec[s, x, q][metric] for s in SEEDS}
        prd = {s: rec[s, x, q][f"{metric}_pred"] for s in SEEDS}
        ok = {s: abs(act[s]) > TOL and abs(prd[s]) > TOL and (act[s] > 0) == (prd[s] > 0)
              for s in SEEDS}
        e, e0 = mean(abs(act[s] - prd[s]) for s in SEEDS), mean(abs(v) for v in act.values())
        return {"mae": e, "mae_zero": e0, "signs_correct": sum(ok.values()), "n": len(SEEDS),
                "unresolved_actual": sum(abs(v) <= TOL for v in act.values()),
                "success": e < e0 and sum(ok.values()) >= 12,
                "by_group": {g: {"mae": mean(abs(act[s] - prd[s]) for s in v["seeds"]),
                                 "mae_zero": mean(abs(act[s]) for s in v["seeds"]),
                                 "signs_correct": sum(ok[s] for s in v["seeds"])}
                             for g, v in GROUPS.items()},
                "per_seed": {str(s): {"actual": act[s], "predicted": prd[s], "sign_correct": ok[s]}
                             for s in SEEDS}}

    movement = {x: {q: {k: mean(rec[s, x, q][k] for s in SEEDS) for k in
                        ("movement_mae", "movement_mae_zero", "movement_mean_residual")}
                    for q in SOURCES} for x in SIDES}
    return {"units": "fraction of edible food (times 100 = percentage points)",
            "floor_p": FLOOR, "deadband": TOL,
            "primary": {"question": "Y state, foreign map: J > p in 12/15 seeds and 3/5 per group",
                        **rules["Y"]["foreign"]["J"]["above_p"]},
            "rules": rules, "median_contributions": parts, "history": history,
            "home_versus_displaced": home,
            "forecast": {"primary": forecast("Y", "foreign"),
                         "all": {x: {q: {m: forecast(x, q, m) for m in ("D", "T_minus_M", "T_minus_B")}
                                     for q in SOURCES} for x in SIDES},
                         "movement_versus_blind": movement},
            "recipients": list(rec.values())}


# ------------------------------- commit order -------------------------------
def check_history(git: Git, raw: dict, bad: Failures) -> dict:
    """Base -> committed source -> forecasts -> outcomes, each file committed exactly once."""
    info = {"base": BASE, "head": git.text("rev-parse", "--verify", "HEAD^{commit}")}
    if git.run("cat-file", "-e", f"{BASE}^{{commit}}").returncode or not git.ancestor(BASE, "HEAD"):
        bad.add("published_base", f"{BASE} is not an ancestor of HEAD")
        return info
    dirty = git.names("status", "--porcelain=v1", "--untracked-files=no")
    if dirty:
        bad.add("worktree", f"tracked changes: {dirty[:5]}")

    commits = {}
    for name, path in (("predictions", FROZEN), ("raw", RAW)):
        touched = git.text("log", "--no-merges", "--full-history", "--format=%H", "HEAD", "--", path).split()
        disk = (git.repo / path).read_bytes()
        if len(touched) != 1:
            bad.add(f"{name}_history", f"{len(touched)} commits touch {path}; exactly one is allowed")
        elif not git.has(touched[0], path) or not git.has("HEAD", path):
            bad.add(f"{name}_history", f"{path} is not kept in history")
        elif not git.blob(touched[0], path) == git.blob("HEAD", path) == disk:
            bad.add(f"{name}_history", f"{path} differs between its commit, HEAD and disk")
        else:
            commits[name] = touched[0]
    info["predictions_commit"], info["raw_commit"] = commits.get("predictions"), commits.get("raw")

    freeze = raw.get("freeze_commit")
    info["freeze_commit"] = freeze if type(freeze) is str else None
    if type(freeze) is not str or not re.fullmatch(r"[0-9a-f]{40}", freeze) \
            or git.run("cat-file", "-e", f"{freeze}^{{commit}}").returncode \
            or git.text("rev-parse", f"{freeze}^{{commit}}") != freeze:
        bad.add("freeze_commit", f"not a full existing commit id: {freeze!r:.80}")
        return info
    if not git.has(freeze, FROZEN) or git.has(freeze, RAW):
        bad.add("freeze_commit", "must contain the predictions and must not contain the outcome")
    if len(commits) != 2:
        return info
    pred_c, raw_c = commits["predictions"], commits["raw"]
    if not (git.ancestor(BASE, pred_c) and git.ancestor(pred_c, freeze)
            and git.ancestor(freeze, raw_c) and freeze != raw_c):
        bad.add("freeze_commit", "order must be base, predictions, freeze, then a later raw commit")
        return info

    keep = [f":(exclude){STUDY}/{d}" for d in ("frozen", "results", "independent")]
    before = f"{pred_c}^"
    src = [n for n in git.names("ls-tree", "-r", "--name-only", before, "--", STUDY)
           if "/independent/" not in n]
    info["source_before_freeze"] = src
    top = [n[len(STUDY) + 1:] for n in src]
    if not ("PROTOCOL.md" in top and any(t.startswith("test_") and t.endswith(".py") for t in top)
            and any(t.endswith(".py") and "/" not in t and not t.startswith("test_") for t in top)):
        bad.add("source_before_freeze", f"protocol, runner and tests must precede the forecasts: {top}")
    changed = set()
    for a, b in ((before, freeze), (freeze, raw_c)):
        diff = ("diff", "--no-renames", "--name-only")
        changed.update(git.names(*diff, "--diff-filter=a", a, b, "--", STUDY, *keep))
        # Logs may be added; a new module could change what the frozen runner imports.
        changed.update(n for n in git.names(*diff, "--diff-filter=A", a, b, "--", STUDY, *keep)
                       if n.endswith((".py", ".pth", ".so")))
    if changed:
        bad.add("source_frozen", f"changed between source commit and raw commit: {sorted(changed)[:8]}")
    for label, c in (("freeze", freeze), ("raw", raw_c)):
        outside = git.names("diff", "--no-renames", "--name-only", BASE, c, "--", ".",
                            f":(exclude){STUDY}")
        if outside:
            bad.add("published_tree", f"{label} commit changes files outside the study: {outside[:5]}")
    pinned = git.names("diff", "--no-renames", "--name-only", BASE, "HEAD", "--", *PINNED)
    if pinned:
        bad.add("published_tree", f"HEAD changes pinned inputs: {pinned[:5]}")
    info["changed_after_raw"] = git.names("diff", "--no-renames", "--name-only", "--diff-filter=a",
                                          raw_c, "HEAD", "--", STUDY)
    info["raw_commit_directly_after_freeze"] = git.text("rev-parse", f"{raw_c}^") == freeze
    info["added_with_raw"] = git.names("diff", "--no-renames", "--name-only", freeze, raw_c, "--", STUDY)
    info["commit_times"] = {k: git.text("show", "-s", "--format=%cI", c) for k, c in
                            (("predictions", pred_c), ("freeze", freeze), ("raw", raw_c))}
    return info


def cue_digest_advisory(raw, states):
    """Voluntary cue_sha256 on spatial cues, if the runner recorded it. Never decides validity."""
    n = {"rows_with_field": 0, "match": 0, "differ": 0}
    for r in raw["rows"]:
        if "cue_sha256" in r and r["cue"] in OFFSET:
            source = "own" if r["source"] == "home" and r["cue"] != "H" else r["source"]
            same = r["cue_sha256"] == states[r["seed"], r["side"]]["food"][source, r["cue"]]
            n["rows_with_field"] += 1
            n["match" if same else "differ"] += 1
    return n


LIMITS = [
    "Fresh outcomes, forecasts and arrival densities are not recomputed: that needs the engine. "
    "Only the native home cells are tied to independently published values.",
    "A cue label exchanged consistently over all foreign cells is not detectable from the "
    "required fields; see cue_digest_advisory if the runner recorded cue_sha256.",
    "Runner gates are checked as named true values. Their names and meaning are the runner's.",
    "Git order proves which bytes were committed first, not that nothing was run unrecorded. "
    "Commit times are self-reported.",
    "One step, 15 seeds, reused states: no claim about lasting benefit, learning or new seeds.",
]


def audit(repo) -> dict:
    git, bad = Git(repo), Failures()
    out = {"schema": "cue-accuracy-independent/1", "numpy": np.__version__,
           "python": sys.version.split()[0], "limits": LIMITS}
    try:
        states = load_published(git)["states"]
        fb, rb = (git.repo / FROZEN).read_bytes(), (git.repo / RAW).read_bytes()
        out["predictions_sha256"], out["raw_sha256"] = sha256(fb), sha256(rb)
        frozen, raw = strict_json(fb), strict_json(rb)
        if raw.get("predictions_sha256") != sha256(fb):
            bad.add("predictions_digest", raw.get("predictions_sha256"))
        out["provenance"] = check_history(git, raw, bad)
        cells, row_bad = check_records(frozen, raw, states)
        bad.update(row_bad)
        if not bad:
            out["runner_gate_names"] = sorted(raw["gates"])
            out["max_mass_drift"] = max(c["mass_drift"] for c in cells.values())
            out["max_decomposition_error"] = max(
                abs(math.fsum((c["packing"], c["overlap"], -c["fraction"]))) for c in cells.values())
            out["cue_digest_advisory"] = cue_digest_advisory(raw, states)
            out["map_correlations"] = {f"{s}{x}": {**st["corr"], "body_vs_food": st["corr_body_food"]}
                                       for (s, x), st in states.items()}
            out["score"] = score(cells, states)
    except (Malformed, OSError, KeyError, IndexError, TypeError) as e:
        bad.add("malformed", f"{type(e).__name__}: {e}")
    return {**out, "rows": len(KEYS), "valid": not bad, "failures": bad}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--repo", required=True, type=Path, help="finished runner checkout")
    ap.add_argument("--out", required=True, type=Path, help="new JSON file; never overwritten")
    a = ap.parse_args(argv)
    if a.out.exists() or a.out.is_symlink() or not a.out.absolute().parent.is_dir():
        print(f"refusing output path {a.out}", file=sys.stderr)
        return 2
    if not a.repo.is_dir():
        print(f"no such checkout {a.repo}", file=sys.stderr)
        return 2
    out = audit(a.repo)
    if not out["valid"]:
        out.pop("score", None)
    with open(a.out, "x", encoding="utf-8") as f:
        f.write(json.dumps(out, indent=1, sort_keys=True, allow_nan=False) + "\n")
    if out["valid"]:
        s = out["score"]
        print(f"VALID rows={out['rows']} primary={'PASS' if s['primary']['pass'] else 'MISS'} "
              f"count={s['primary']['count']}/15 groups={s['primary']['by_group']} "
              f"forecast={'PASS' if s['forecast']['primary']['success'] else 'MISS'}")
        return 0
    print("INVALID " + "; ".join(f"{k} x{v['count']}: {v['examples'][0]}" for k, v in out["failures"].items()))
    return 1


if __name__ == "__main__":
    sys.exit(main())
