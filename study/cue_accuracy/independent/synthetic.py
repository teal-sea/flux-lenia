"""Synthetic evidence for the checker tests. No engine, no measured cue cells.

A throwaway repository borrows the published objects (git alternates), puts invented
runner files, invented forecasts and invented outcomes on top of the published base and is
handed to the real command line. Only the two already published native home values per
state (sensing on and off) are real numbers, because the checker compares against them.
"""
from __future__ import annotations

import copy
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
CHECK = HERE / "check.py"
BASE = "d0d1a801bfa5ccb84c63fa1d1a3b6e28a55d7a78"
FROZEN = "study/cue_accuracy/frozen/predictions.json"
RAW = "study/cue_accuracy/results/raw.json"
SEEDS = tuple(range(51, 66))
SPATIAL = "NESW"
IDENT = ("-c", "user.name=synthetic", "-c", "user.email=synthetic@example.invalid",
         "-c", "commit.gpgsign=false", "-c", "core.packedGitWindowSize=16m",
         "-c", "core.packedGitLimit=64m", "-c", "gc.auto=0")


def git(repo, *args, data=None):
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    p = subprocess.run(["git", *IDENT, *args], cwd=repo, env=env, input=data,
                       capture_output=True, text=True)
    if p.returncode:
        raise RuntimeError(f"git {args}: {p.stderr}")
    return p.stdout.strip()


def cells():
    out = [("home", "H", c) for c in ("H", "N", "E", "S", "W", "mean", "blind")]
    for s in ("own", "foreign"):
        out += [(s, f, c) for f in SPATIAL for c in ("N", "E", "S", "W", "mean", "blind")]
    return out


def make(states, bonus=None, cue_packing=None, pred_scale=0.9):
    """states: {(seed, side): dict(state, total, food{(source, food)}, on, off, forecast)}.

    fraction = packing[motion] + overlap[food, cue]. `bonus(seed, side, source)` is the
    extra matched overlap; `cue_packing(cue)` moves packing only. Returns frozen, raw."""
    bonus = bonus or (lambda seed, side, source: 5e-6)
    cue_packing = cue_packing or (lambda cue: 1e-7 * (1 + "HNESW".find(cue)))
    frozen, raw = [], []
    for (seed, side), st in states.items():
        u0 = 0.9 * st["off"]
        blind = {}
        rows = []
        for source, food, cue in cells():
            fam = "foreign" if source == "foreign" else "native"
            if cue == "blind":
                u = u0
            else:
                u = u0 + cue_packing(cue) + (3.3e-8 if fam == "foreign" else 0.0)
            v = 0.1 * st["off"] + 1e-7 * (1 + "HNESW".index(food))
            if source == "home":
                v = 0.1 * st["off"]
                if cue == "H":
                    v = st["on"] - u
            elif cue == food:
                v += bonus(seed, side, source)
            frac = u + v
            if cue == "blind":
                blind[source, food] = frac
            rows.append((source, food, cue, u, v, frac))
        for source, food, cue, u, v, frac in rows:
            ident = {"seed": seed, "side": side, "source": source, "food": food, "cue": cue,
                     "state_sha256": st["state"], "food_sha256": st["food"][source, food]}
            pred = 0.0 if cue == "blind" else pred_scale * (frac - blind[source, food])
            if (source, cue) == ("home", "H"):
                pred = st["forecast"]
            frozen.append({**ident, "pred": pred})
            raw.append({**ident, "fraction": frac, "packing": u, "overlap": v,
                        "mass_drift": 1e-16, "food_total": st["total"],
                        "eaten": frac * st["total"], "voluntary_note": "extra"})
    return ({"rows": frozen, "synthetic": True},
            {"rows": raw, "gates": {"some_runner_name": True, "another_name": True},
             "synthetic": True})


def dump(obj):
    return json.dumps(obj, indent=1, sort_keys=True)


class Repo:
    """Published base + runner commit + freeze commit + raw commit, each step replaceable."""

    def __init__(self, path):
        self.path = Path(path)
        self.path.mkdir(parents=True)
        git(self.path, "init", "-q")
        common = Path(git(ROOT, "rev-parse", "--path-format=absolute", "--git-common-dir"))
        (self.path / ".git/objects/info/alternates").write_text(f"{common / 'objects'}\n")
        git(self.path, "sparse-checkout", "set", "study/cue_accuracy")
        git(self.path, "reset", "-q", "--hard", BASE)

    def write(self, rel, text):
        p = self.path / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)

    def commit(self, message, *paths):
        git(self.path, "add", "--sparse", "--", *paths)
        git(self.path, "commit", "-q", "-m", message)
        return git(self.path, "rev-parse", "HEAD")

    def source(self):
        d = "study/cue_accuracy"
        self.write(f"{d}/PROTOCOL.md", "synthetic protocol\n")
        self.write(f"{d}/run_cue.py", "# synthetic runner\n")
        self.write(f"{d}/test_cue.py", "# synthetic tests\n")
        return self.commit("runner", d)

    def freeze(self, frozen):
        self.write(FROZEN, frozen if isinstance(frozen, str) else dump(frozen))
        return self.commit("freeze", FROZEN)

    def measure(self, raw, freeze_sha):
        if not isinstance(raw, str):
            raw = copy.copy(raw)
            raw.setdefault("freeze_commit", freeze_sha)
            raw.setdefault("predictions_sha256",
                           hashlib.sha256((self.path / FROZEN).read_bytes()).hexdigest())
            raw = dump(raw)
        self.write(RAW, raw)
        return self.commit("raw", RAW)

    def standard(self, frozen, raw):
        self.source()
        self.freeze_sha = self.freeze(frozen)
        self.raw_sha = self.measure(raw, self.freeze_sha)
        return self


def run_cli(repo, out):
    env = {k: v for k, v in os.environ.items() if k != "PYTHONPATH"}
    env.update(OPENBLAS_NUM_THREADS="1", OMP_NUM_THREADS="1", MKL_NUM_THREADS="1")
    p = subprocess.run([sys.executable, "-B", str(CHECK), "--repo", str(repo), "--out", str(out)],
                       env=env, capture_output=True, text=True, timeout=120)
    return p, (json.loads(Path(out).read_text()) if Path(out).exists() else None)
