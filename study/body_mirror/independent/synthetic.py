"""Invented evidence for the checker tests: no engine, no archive values, no measured rows.

Thirty invented bodies and food maps. Each arm's displacement is invented too: a common drift plus
a chosen push up (or down) the slope of the food payoff, so a test can decide which arm eats more.
Mass is moved with the plain bilinear split; the forecast uses the matching bilinear gather.
"""
from __future__ import annotations

import copy
import hashlib
import io
import json
import os
import subprocess
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
N = 128
SEEDS = tuple(range(51, 66))
GROUP = {s: ("reversal", "pulse", "density")[(s - 51) // 5] for s in SEEDS}
ARMS = ("mirror_H", "mirror_N", "mirror_E", "mirror_S", "mirror_W", "mirror_mean",
        "hist_H", "hist_N", "hist_E", "hist_S", "hist_W", "hist_mean",
        "direct_H", "direct_mean", "real_H", "real_mean", "blind")
ROLL = {"H": (0, 0), "N": (-32, 0), "E": (0, 32), "S": (32, 0), "W": (0, -32)}
# push of each arm: mirror_H best, moved copies worse than their own mean
PUSH = dict(zip(ARMS, (.30, .04, .05, .06, .07, .10, .28, .03, .04, .05, .06, .09,
                       -.20, .08, .29, .11, 0.0)))


def dig(a):
    return hashlib.sha256(np.ascontiguousarray(a, dtype="<f8").tobytes()).hexdigest()


def label(text):
    return hashlib.sha256(text.encode()).hexdigest()


def smooth(rng, k=5):
    y, x = np.meshgrid(np.arange(N), np.arange(N), indexing="ij")
    out = np.zeros((N, N))
    for _ in range(6):
        p, q = rng.integers(-k, k + 1, 2)
        out += rng.normal() * np.cos(2 * np.pi * (p * y + q * x) / N + rng.uniform(0, 6.28))
    return out / (np.abs(out).max() + 1e-9)


def bite(a):
    return (1 - np.exp(-.05 * a)) * a * a / (a * a + .09)


def slope(a, e=1e-6):
    """Closed form, written out differently from the checker."""
    s = a * a + .09
    return .05 * np.exp(-.05 * a) * a * a / s + (1 - np.exp(-.05 * a)) * (.18 * a) / (s * s)


def corners(dy, dx):
    y, x = np.meshgrid(np.arange(N), np.arange(N), indexing="ij")
    fy, fx = np.floor(y + dy), np.floor(x + dx)
    ry, rx = y + dy - fy, x + dx - fx
    i, j = fy.astype(int) % N, fx.astype(int) % N
    k, m = (i + 1) % N, (j + 1) % N
    return ((i, j, (1 - ry) * (1 - rx)), (i, m, (1 - ry) * rx), (k, j, ry * (1 - rx)), (k, m, ry * rx))


def scatter(a, plan):
    out = np.zeros(N * N)
    for i, j, w in plan:
        out += np.bincount((i * N + j).ravel(), (a * w).ravel(), N * N)
    return out.reshape(N, N)


def gather(w, a, plan):
    return float(sum((a * c * w[i, j]).sum() for i, j, c in plan))


def raw_cue(arm, a, F):
    """Loop version of the registered map, on purpose unlike the checker's."""
    if arm == "blind":
        return None
    fam, pos = arm.split("_")
    if fam == "real":
        return F
    vals = sorted(F.ravel().tolist()) if fam == "hist" else np.linspace(.012, .021, N * N).tolist()
    order = sorted(range(N * N), key=a.ravel().tolist().__getitem__)
    if fam != "direct":
        vals = vals[::-1]
    m = [0.0] * (N * N)
    for site, v in zip(order, vals):
        m[site] = v
    m = np.array(m).reshape(N, N)
    return np.roll(m, ROLL.get(pos, (0, 0)), (0, 1))


def world(push=None):
    """(states, frozen, raw, arrivals). push(seed, side) may return replacements for PUSH."""
    push = push or (lambda seed, side: {})
    states, fro, raw, arr = {}, [], [], {}
    for seed in SEEDS:
        for side in "XY":
            rng = np.random.default_rng(1000 * seed + ord(side))
            a = .6 + .5 * smooth(rng) + .02 * rng.random((N, N))
            F = .016 + .004 * smooth(rng) - .003 * (a - a.mean())
            w = F * slope(a)
            gy, gx = (np.roll(w, -1, i) - np.roll(w, 1, i) for i in (0, 1))
            big = np.hypot(gy, gx).max()
            by, bx = .1 * smooth(rng), .1 * smooth(rng)
            coef = {**PUSH, **push(seed, side)}
            ident = {"seed": seed, "side": side, "state_sha256": label(f"state{seed}{side}"),
                     "food_sha256": dig(F)}
            plans = {m: corners(by + coef[m] * gy / big, bx + coef[m] * gx / big) for m in ARMS}
            pull0, stack, total = gather(w, a, plans["blind"]), [], float(F.sum())
            maps = {f: raw_cue(f + "_H", a, F) for f in ("mirror", "hist", "direct", "real")}
            for m in ARMS:
                a2 = scatter(a, plans[m])
                stack.append(a2)
                fam, pos = (m.split("_") + [None])[:2]
                cue = None if m == "blind" else np.roll(maps[fam], ROLL.get(pos, (0, 0)), (0, 1))
                row = {**ident, "arm": m, "cue_sha256": None if cue is None else dig(cue),
                       "features_sha256": None if cue is None else label(f"feat{seed}{side}{m}"),
                       "displacement_sha256": label(f"disp{seed}{side}{m}"),
                       "gain": 0.0 if m == "blind" else 10.0}
                b = bite(a2)
                fro.append({**row, "pred": 0.0 if m == "blind" else (gather(w, a, plans[m]) - pull0) / total})
                raw.append({**row, "fraction": float((F * b).sum()) / total, "eaten": float((F * b).sum()),
                            "food_total": total, "mass_drift": 1e-16, "packing": float(b.mean()),
                            "overlap": float(((F - F.mean()) * b).sum()) / total, "arrival_sha256": dig(a2)})
            arr[seed, side] = np.stack(stack)
            got = {r["arm"]: r for r in raw[-17:]}
            states[seed, side] = {
                "state": ident["state_sha256"], "group": GROUP[seed], "a": a, "F": F,
                "prior": {c: got[m]["fraction"] for c, m in (("H", "real_H"), ("mean", "real_mean"), ("blind", "blind"))},
                "prior_pred": {c: next(q["pred"] for q in fro[-17:] if q["arm"] == m)
                               for c, m in (("H", "real_H"), ("mean", "real_mean"))},
                "prior_motion": {}}
    return (states, {"rows": fro, "gates": {"invented": True}, "synthetic": True},
            {"rows": raw, "gates": {"invented": True}, "synthetic": True}, arr)


def npy(a):
    b = io.BytesIO()
    np.save(b, a)
    return b.getvalue()


def clone(world_):
    s, f, r, a = world_
    return dict(s), copy.deepcopy(f), copy.deepcopy(r), dict(a)


# ------------------------------- throwaway repositories -------------------------------
STUDY = "study/body_mirror"
FROZEN, RAW = f"{STUDY}/frozen/predictions.json", f"{STUDY}/results/raw.json"
BASE = "8328106223d088dbf112f51c981f8bb4b4794139"
IDENT = ("-c", "user.name=synthetic", "-c", "user.email=synthetic@example.invalid", "-c",
         "commit.gpgsign=false", "-c", "core.packedGitWindowSize=16m", "-c", "core.packedGitLimit=64m",
         "-c", "gc.auto=0", "-c", "core.compression=0", "-c", "core.hooksPath=/dev/null")


def git(repo, *args):
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    p = subprocess.run(["git", *IDENT, *args], cwd=repo, env=env, capture_output=True, text=True)
    if p.returncode:
        raise RuntimeError(f"git {args}: {p.stderr}")
    return p.stdout.strip()


class Repo:
    """Published base, then source, forecasts and outcomes in separate commits."""

    def __init__(self, path):
        self.path = Path(path)
        self.path.mkdir(parents=True)
        git(self.path, "init", "-q", "-b", "work")
        common = Path(git(ROOT, "rev-parse", "--path-format=absolute", "--git-common-dir"))
        (self.path / ".git/objects/info/alternates").write_text(f"{common / 'objects'}\n")
        git(self.path, "sparse-checkout", "set", STUDY)
        git(self.path, "reset", "-q", "--hard", BASE)

    def write(self, rel, data):
        p = self.path / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data if isinstance(data, bytes) else data.encode())
        return rel

    def commit(self, message, *paths):
        git(self.path, "add", "--sparse", "-A", "--", *paths)
        git(self.path, "commit", "-q", "-m", message)
        return git(self.path, "rev-parse", "HEAD")

    def back(self, sha):
        git(self.path, "reset", "-q", "--hard", sha)
        git(self.path, "clean", "-qfd")

    def source(self):
        for n in ("PROTOCOL.md", "run_mirror.py", "test_mirror.py", "score.py"):
            self.write(f"{STUDY}/{n}", "# invented\n")
        self.source_sha = self.commit("source", STUDY)
        return self.source_sha

    def freeze(self, frozen):
        self.write(FROZEN, json.dumps({**frozen, "protocol_commit": self.source_sha}))
        self.freeze_sha = self.commit("freeze", FROZEN)
        return self.freeze_sha

    def measure(self, raw, arrivals, **change):
        blob = (self.path / FROZEN).read_bytes()
        doc = {**raw, "freeze_commit": self.freeze_sha,
               "predictions_sha256": hashlib.sha256(blob).hexdigest(), **change}
        self.write(RAW, json.dumps(doc))
        for (seed, side), a in arrivals.items():
            self.write(f"{STUDY}/results/arrivals/{seed}{side}.npy", npy(a))
        self.raw_sha = self.commit("raw", f"{STUDY}/results")
        return self.raw_sha
