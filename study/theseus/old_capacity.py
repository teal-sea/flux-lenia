"""Upper bounds from the OLD square runs: total body in each target disk over the initial patch.

    python -B study/theseus/old_capacity.py --out FILE

These are not dye measurements and use saved arrays only. Order of checkpoints:
16000, 32000, 48000, 64000, 80000. Nothing is advanced.
"""
from __future__ import annotations

import argparse
import importlib.util
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location("theseus_score", HERE / "score.py")
S = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(S)

RUNS = HERE.parent / "loop_body_map" / "results"
RADII = (6, 8, 10, 12, 15)
KEYS = ("B_w1", "B_w2", "B_w3", "B_w4", "A_end")


def disk(center, offset, radius) -> np.ndarray:
    y, x = (np.arange(128) - (c + o) for c, o in zip(center, offset))
    y, x = ((d + 64) % 128 - 64 for d in (y, x))
    return y[:, None] ** 2 + x[None, :] ** 2 <= radius ** 2


def ratios(B0, bodies, direction, radius) -> dict:
    """B0 and bodies are summed body fields. Unclipped mass ratios to the initial patch."""
    center = [int(i) for i in np.unravel_index(int(np.argmax(B0)), B0.shape)]
    patch = float(B0[disk(center, (0, 0), radius)].sum())
    total = float(B0.sum())
    S.require(patch > 0, "empty initial patch")
    r = [float(b[disk(center, off, radius)].sum()) / patch
         for b, off in zip(bodies, S.MASKS[direction])]
    return {"patch_fraction": patch / total, "ratio": r,
            "bound_four": min(1.0, min(r[:4])), "bound_five": min(1.0, min(r))}


def summarize(worlds: list, radius: int) -> dict:
    """worlds: {direction: ratios(...)} per world. A world needs both directions."""
    out = {"radius": radius}
    for name in ("bound_four", "bound_five"):
        low = [min(w[str(radius)][d][name] for d in S.DIRECTIONS) for w in worlds]
        each = [w[str(radius)][d][name] for w in worlds for d in S.DIRECTIONS]
        out[name] = {"worlds_above_0.5_seeds": [w.get("seed") for w, v in zip(worlds, low)
                                                if v > 0.5],
                     "median_direction_minimum": float(np.median(each)),
                     "worlds_above_0.1": sum(v > 0.1 for v in low),
                     "worlds_above_0.5": sum(v > 0.5 for v in low),
                     "worlds_above_0.01": sum(v > 0.01 for v in low),
                     "median_world_minimum": float(np.median(low))}
    f = [w[str(radius)]["cw"]["patch_fraction"] for w in worlds]
    out["patch_fraction"] = {"min": min(f), "median": float(np.median(f)), "max": max(f)}
    return out


def pinned() -> dict:
    lines = (RUNS / "SHA256SUMS").read_text().splitlines()
    return {name: sha for sha, name in (line.split(maxsplit=1) for line in lines if line)}


def load(seed: int, sums: dict) -> tuple:
    used = {}
    for name in ("start.npz", "cw.npz", "ccw.npz"):
        rel = f"runs/{seed}/{name}"
        used[rel] = S.file_sha(RUNS / rel)
        S.require(sums.get(rel) == used[rel], f"saved file differs from SHA256SUMS: {rel}")
    folder = RUNS / "runs" / str(seed)
    with np.load(folder / "start.npz", allow_pickle=False) as z:
        B0 = np.array(z["A"], dtype=np.float64).sum(axis=0)
    bodies = {}
    for d in S.DIRECTIONS:
        with np.load(folder / f"{d}.npz", allow_pickle=False) as z:
            got = [np.array(z[k], dtype=np.float64) for k in KEYS]
        bodies[d] = got[:4] + [got[4].sum(axis=0)]
        S.require(all(b.shape == (128, 128) and np.isfinite(b).all() for b in [B0, *bodies[d]]),
                  f"seed {seed} {d}: bad saved body")
    return B0, bodies, used


def build() -> dict:
    sums, worlds, inputs = pinned(), [], {}
    for seed in S.SEEDS:
        B0, bodies, used = load(seed, sums)
        inputs.update(used)
        world = {"seed": seed}
        for radius in RADII:
            world[str(radius)] = {d: ratios(B0, bodies[d], d, radius) for d in S.DIRECTIONS}
        worlds.append(world)
    return {"what": "upper bounds from total body in old runs, not dye measurements",
            "checkpoints": [16000, 32000, 48000, 64000, 80000], "inputs_sha256": inputs,
            "summary": [summarize(worlds, r) for r in RADII], "worlds": worlds}


def main(argv) -> int:
    ap = argparse.ArgumentParser(allow_abbrev=False)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args(argv)
    try:
        S.write_fresh(a.out, S.text_of(build()))
    except (S.Invalid, OSError) as error:
        print(f"INVALID, nothing written:\n{error}", file=sys.stderr)
        return 1
    print("wrote", a.out.name)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
