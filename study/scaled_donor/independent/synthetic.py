"""Invented evidence for the scaled-donor checker tests: no engine, no measured row of the new study.

Thirty states, either invented here or the published bodies and food. Movements are always invented:
a common drift plus a chosen push up (or down) the slope of the food payoff, so a test can decide
which arm eats more. Mass is moved with the plain bilinear split; the forecast uses the matching
gather. With the archived states the blind row is the earlier recorded one, which the checker
demands; every other outcome is made up and says nothing about the study.

Each world has two layers: the earlier unscaled donor rows and the new rows, whose cues use donor
food times one factor. The factor here is a ratio of exact rational sums, not the checker's fsum.
"""
from __future__ import annotations

import copy
import hashlib
import io
import json
import os
import subprocess
from fractions import Fraction
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
N = 128
SEEDS = tuple(range(51, 66))
GROUP = {s: ("reversal", "pulse", "density")[(s - 51) // 5] for s in SEEDS}
MATES = {s: [d for d in SEEDS if GROUP[d] == GROUP[s] and d != s] for s in SEEDS}
ARMS = ("H", "N", "E", "S", "W", "mean")
ROLL = {"H": (0, 0), "N": (-32, 0), "E": (0, 32), "S": (32, 0), "W": (0, -32), "mean": (0, 0)}
# push of each arm: aligned best, moved copies worse than their own mean
PUSH = dict(zip(ARMS, (.30, .04, .05, .06, .07, .10)))
OLD_PUSH = {m: v - .012 for m, v in PUSH.items()}      # the earlier, unscaled layer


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


def exact_total(F):
    return float(sum(map(Fraction, F.ravel().tolist())))


def ratio(own, donor):
    return exact_total(own) / exact_total(donor)


def loop_cue(a, donor_food, arm, scale=1.0):
    """Loop version of the registered map, on purpose unlike the checker's."""
    flat = a.ravel().tolist()
    dense_first = sorted(range(N * N), key=lambda i: -flat[i])
    m = [0.0] * (N * N)
    for site, v in zip(dense_first, sorted(donor_food.ravel().tolist())):
        m[site] = scale * v
    return np.roll(np.array(m).reshape(N, N), ROLL[arm], (0, 1))


def invented_states():
    out = {}
    for seed in SEEDS:
        for side in "XY":
            rng = np.random.default_rng(1000 * seed + ord(side))
            a = .6 + .5 * smooth(rng) + .02 * rng.random((N, N))
            F = (.016 + .0003 * (seed - 58) + .0002 * (side == "Y")) + .004 * smooth(rng) - .003 * (a - a.mean())
            out[seed, side] = {"state": label(f"state{seed}{side}"), "group": GROUP[seed], "a": a, "F": F}
    return out


def world(states=None, push=None, blind=None):
    """(states, frozen, raw, arrivals). push(seed, side, donor) may return replacements for PUSH.

    blind(seed, side) gives the recorded blind density; the states then carry their recorded rows."""
    states = states or invented_states()
    push = push or (lambda *_: {})
    fro, raw, arr = [], [], {}
    whole = {k: exact_total(st["F"]) for k, st in states.items()}
    for (seed, side), st in sorted(states.items()):
        rng, a, F = np.random.default_rng(7000 * seed + ord(side)), st["a"], st["F"]
        w = F * slope(a)
        gy, gx = (np.roll(w, -1, i) - np.roll(w, 1, i) for i in (0, 1))
        big = np.hypot(gy, gx).max()
        by, bx = .1 * smooth(rng), .1 * smooth(rng)
        ident = {"seed": seed, "side": side, "state_sha256": st["state"], "food_sha256": dig(F)}
        still = blind(seed, side) if blind else scatter(a, corners(by, bx))
        moved = st["prior"]["blind"]["displacement_sha256"] if blind else label(f"disp{seed}{side}blind")
        plan = [(d, m) for d in MATES[seed] for m in ARMS] + [(None, "blind")]

        def layer(old, change, a=a, F=F, w=w, gy=gy, gx=gx, big=big, by=by, bx=bx, ident=ident, still=still,
                  moved=moved, plan=plan, seed=seed, side=side):
            rows, preds, stack, tag = [], [], [], "old" if old else ""
            for d, m in plan:
                if d is None:
                    a2, pred = still, 0.0
                    row = {**ident, "donor": None, "arm": m, "scale": None, "donor_food_sha256": None,
                           "cue_sha256": None, "features_sha256": None, "displacement_sha256": moved, "gain": 0.0}
                else:
                    c = change(d)[m] + .003 * MATES[seed].index(d)
                    go = corners(by + c * gy / big, bx + c * gx / big)
                    a2 = scatter(a, go)
                    pred = (gather(w, a, go) - float((w * still).sum())) / float(F.sum())
                    food, k = states[d, side]["F"], 1.0 if old else whole[seed, side] / whole[d, side]
                    row = {**ident, "donor": d, "arm": m, "scale": k, "donor_food_sha256": dig(food),
                           "cue_sha256": dig(fast_cue(a, food, m, k)),
                           "features_sha256": label(f"feat{tag}{seed}{side}{d}{m}"),
                           "displacement_sha256": label(f"disp{tag}{seed}{side}{d}{m}"), "gain": 10.0}
                if old:
                    del row["scale"]
                b, s = bite(a2), float(F.sum())
                stack.append(a2)
                preds.append(pred)
                rows.append({**row, "fraction": float((F * b).sum()) / s, "eaten": float((F * b).sum()),
                             "food_total": s, "mass_drift": 1e-16, "packing": float(b.mean()),
                             "overlap": float(((F - F.mean()) * b).sum()) / s, "arrival_sha256": dig(a2)})
            return rows, preds, np.stack(stack)

        rows, preds, arr[seed, side] = layer(False, lambda d: {**PUSH, **push(seed, side, d)})
        raw += rows
        fro += [{**{k: r[k] for k in (*ident, "donor", "arm", "scale", "donor_food_sha256", "cue_sha256",
                                      "features_sha256", "displacement_sha256", "gain")}, "pred": p}
                for r, p in zip(rows, preds)]
        if not blind:
            before = layer(True, lambda d: OLD_PUSH)[0]
            st["unscaled"] = {(r["donor"], r["arm"]): r for r in before}
            # made again on request, so that two full stacks per state are never held at once
            st["unscaled_arrivals"] = lambda layer=layer: layer(True, lambda d: OLD_PUSH)[2]
            got = {(r["donor"], r["arm"]): r for r in rows}
            low = min((got[d, "H"] for d in MATES[seed]), key=lambda r: r["fraction"])
            first = MATES[seed][0]
            rename = lambda r, t: {**r, **{n: label(t + r[n]) for n in  # noqa: E731
                                           ("features_sha256", "displacement_sha256", "arrival_sha256")}}
            st["prior"] = {**{f"{fam}_{m}": rename(got[first, m], fam) for fam in ("hist", "mirror") for m in ARMS},
                           "real_H": rename(low, "real"), "real_mean": rename(got[first, "mean"], "real"),
                           "blind": got[None, "blind"]}
    return (states, {"rows": fro, "gates": {"invented": True}, "synthetic": True},
            {"rows": raw, "gates": {"invented": True}, "synthetic": True}, arr)


def fast_cue(a, food, m, scale=1.0):
    out = np.zeros(N * N)
    out[np.argsort(-a, axis=None)] = np.sort(scale * food, axis=None)
    return np.roll(out.reshape(N, N), ROLL[m], (0, 1))


def npy(a):
    b = io.BytesIO()
    np.save(b, a)
    return b.getvalue()


def clone(world_):
    s, f, r, a = world_
    return dict(s), copy.deepcopy(f), copy.deepcopy(r), dict(a)


# ------------------------------- throwaway repositories -------------------------------
STUDY = "study/scaled_donor"
FROZEN, RAW = f"{STUDY}/frozen/predictions.json", f"{STUDY}/results/raw.json"
BASE = "e0ba1817c2611ab9bfafdb0241edaeb575241f69"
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
        for n in ("PROTOCOL.md", "run_scaled.py", "test_donor.py", "score.py"):
            self.write(f"{STUDY}/{n}", "# invented\n")
        self.source_sha = self.commit("source", STUDY)
        return self.source_sha

    def freeze(self, frozen):
        self.write(FROZEN, json.dumps({**frozen, "protocol_commit": self.source_sha}))
        self.freeze_sha = self.commit("freeze", FROZEN)
        return self.freeze_sha

    def measure(self, raw, arrivals, **change):
        blob = (self.path / FROZEN).read_bytes()
        files = {f"{seed}{side}.npy": npy(a) for (seed, side), a in arrivals.items()}
        doc = {**raw, "freeze_commit": self.freeze_sha,
               "predictions_sha256": hashlib.sha256(blob).hexdigest(),
               "arrival_files_sha256": {n: hashlib.sha256(b).hexdigest() for n, b in files.items()}, **change}
        self.write(RAW, json.dumps(doc))
        for n, b in files.items():
            self.write(f"{STUDY}/results/arrivals/{n}", b)
        self.raw_sha = self.commit("raw", f"{STUDY}/results")
        return self.raw_sha
