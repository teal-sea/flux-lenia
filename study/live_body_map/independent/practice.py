"""Make a short practice run with this checker's own NumPy step, on outside worlds only.

    python -B study/live_body_map/independent/practice.py --outside DIR --seeds 66 --steps 300 --out NEW_DIR

The files follow the run format. Practice numbers test the plumbing and are never evidence.
"""
from __future__ import annotations

import argparse
import json
import os
import platform
import sys
import time
from pathlib import Path

import numpy as np

import check as C
import replay as R


def write_npz(path, data):
    tmp = path.with_suffix(".tmp")
    with open(tmp, "wb") as f:
        np.savez(f, **data)
    os.replace(tmp, path)


def run_copy(start, copy, frozen, T):
    A, G, F = R.copy_start(start, copy)
    ref = start[0].sum(axis=0)
    first = {k: np.zeros(100) for k in C.FIRST}
    series = {k: [] for k in C.SERIES}
    frames, data = [], {}
    eaten = decayed = 0.0
    wanted = set(C.frame_steps(T))
    for i in range(T + 1):
        if i % 100 == 0:
            for k, v in zip(C.SERIES, (i, A.sum(), F.sum(), eaten, decayed,
                                       C.rank_correlation(A.sum(axis=0), ref))):
                series[k].append(v)
            eaten = decayed = 0.0
        if i in wanted:
            frames.append(A.sum(axis=0).astype(np.float32))
        if i == 20:
            data.update(a20=A.sum(axis=0), F20=F.copy())
        if i == T - 20:
            data.update(A_late=A.copy(), G_late=G.copy(), F_late=F.copy())
        if i == T:
            break
        before = F.sum()
        A, G, F, e, d = R.step(A, G, F, copy, frozen)
        eaten, decayed = eaten + e, decayed + d
        if i < 100:
            first["first_eaten"][i], first["first_decayed"][i], first["first_food"][i] = e, d, before
    data.update(first)
    data.update({k: np.asarray(v, np.int64 if k == "t" else np.float64) for k, v in series.items()})
    data.update(frame_t=np.asarray(C.frame_steps(T), np.int64), frames=np.stack(frames),
                A_end=A, G_end=G, F_end=F)
    return data


def make_world(start, digest, seed, out, T):
    folder = Path(out) / str(seed)
    folder.mkdir(parents=True)
    frozen = R.frozen_input(start[0])
    wall = {}
    for c in R.COPIES:
        t0 = time.time()
        write_npz(folder / f"{c}.npz", run_copy(start, c, frozen, T))
        wall[c] = time.time() - t0
        print(seed, c, round(wall[c], 1), "s", flush=True)
    meta = {"seed": seed, "group": "outside", "steps": T, "copies": list(R.COPIES),
            "start_state_sha256": digest,
            "start_sha256": {c: R.state_digest(*R.copy_start(start, c)) for c in R.COPIES},
            "source_sha256": {"practice": "made by practice.py"}, "numpy": np.__version__,
            "python": platform.python_version(), "wall_seconds": wall,
            "gates": {"practice": True}, "complete": True}
    (folder / "meta.json").write_text(json.dumps(meta, indent=1))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--outside", required=True)
    ap.add_argument("--seeds", required=True)
    ap.add_argument("--steps", type=int, default=300)
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    seeds = C.parse_seeds(a.seeds)
    if set(seeds) & set(R.TEST_SEEDS):
        ap.error("practice runs are not allowed on test seeds")
    if a.steps < 100 or a.steps % 100:
        ap.error("--steps must be a multiple of 100")
    for s in seeds:
        start, _, digest = R.load_outside(a.outside, s)
        make_world(start, digest, s, a.out, a.steps)
    return 0


if __name__ == "__main__":
    sys.exit(main())
