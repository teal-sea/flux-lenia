"""Post-run exploratory diagnostics for the World 102 echo pilot.

Reads verified stage 1 and stage 2 captures only. Never modifies frozen scores or runs the engine.
Reports:
1. Stage 2 neighbor erasure (whether untouched rings overwrite the 5 grafted neighbor shapes).
2. Stage 1 four-state chimera cross-host convergence and separation across all 7 regions.
3. Stage 1 disk-only (both) vs whole-world (full) and 1e-8 perturbation (tiny) distances.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

import numpy as np

HOSTS = ("cw", "ccw")
T = (0, 1) + tuple(range(500, 11501, 500)) + (11999, 12000)
MASK_SHA = (
    "55182b62207187d6a6c8f5c8995aded576c8225e82fc79ab962b93561b3fef67",
    "32f5f9bcd69d29c54f0693cfffbc2e29c989f0a32a62670c840435c32a961d11",
    "88051fbd60d2f8cedef0a65f914cf5011268d48ca433138252bd5853cf0ff1b3",
    "3a2a1440574accaacc1d3b9a4c2ebe95c4e9dbd15f9c9abc34022c7582af0c0f",
    "4166d0ff8ddc8a02b0e16af59144242a54981135e7e624dc7f38ca47414a4794",
    "0287b189ef3935e621d55cdddcd296b039fba4b88aaa92e964bf7091020c8764",
    "35efa159ca472975d391df42738a9d5ffcceb1ceb3e7885bb5d2614b31c80424",
)
NEIGHBORS = (0, 1, 2, 3, 6)
CORES = (4, 5)


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def build_masks(A_cw0: np.ndarray, A_ccw0: np.ndarray) -> list[np.ndarray]:
    d0 = A_cw0.sum(axis=0)
    d1 = A_ccw0.sum(axis=0)
    mean0 = 0.5 * (d0 / d0.sum() + d1 / d1.sum())
    pts = set(map(tuple, np.argwhere(mean0 > 0.08 * mean0.max())))
    by_sha = {}
    while pts:
        cells, stack = [], [pts.pop()]
        while stack:
            r, c = stack.pop()
            cells.append((r, c))
            for dr in (-1, 0, 1):
                for dc in (-1, 0, 1):
                    nb = ((r + dr) % 128, (c + dc) % 128)
                    if nb in pts:
                        pts.remove(nb)
                        stack.append(nb)
        m = np.zeros((128, 128), dtype=bool)
        m[tuple(np.array(cells).T)] = True
        if mean0[m].sum() > 0.01:
            by_sha[sha(m.tobytes())] = m
    assert set(by_sha) == set(MASK_SHA)
    return [by_sha[h] for h in MASK_SHA]


def tv_density(a: np.ndarray, b: np.ndarray, mask: np.ndarray) -> float:
    ra = a[:, mask].sum(axis=0)
    rb = b[:, mask].sum(axis=0)
    return float(0.5 * np.abs(ra / ra.sum() - rb / rb.sum()).sum())


def mix_distance(a: np.ndarray, b: np.ndarray, mask: np.ndarray, weights: np.ndarray) -> float:
    ma = a[:, mask]
    mb = b[:, mask]
    pa = ma / ma.sum(axis=0, keepdims=True)
    pb = mb / mb.sum(axis=0, keepdims=True)
    return float(0.5 * (np.abs(pa - pb).sum(axis=0) @ weights))


def analyze(runs: Path) -> dict:
    s1, s2 = {}, {}
    for h in HOSTS:
        for arm in ("self", "full", "upper", "lower", "both", "tiny"):
            with np.load(runs / f"s1/{h}_{arm}.npz", allow_pickle=False) as z:
                assert z["t"].tolist() == list(T)
                s1[h, arm] = z["A"]
        for arm in ("self", "retained", "echo", "reverse", "shuffle", "tiny"):
            with np.load(runs / f"s2/{h}_{arm}.npz", allow_pickle=False) as z:
                assert z["t"].tolist() == list(T)
                s2[h, arm] = z["A"]

    masks = build_masks(s1["cw", "self"][0], s1["ccw", "self"][0])
    full_mask = np.ones((128, 128), dtype=bool)
    p_cw = s1["cw", "self"][0].sum(axis=0)
    p_ccw = s1["ccw", "self"][0].sum(axis=0)
    w_all = np.minimum(p_cw / p_cw.sum(), p_ccw / p_ccw.sum())
    weights = {c: w_all[masks[c]] / w_all[masks[c]].sum() for c in CORES}

    # 1. Stage 2 neighbor erasure over all 27 timestamps
    erasure = []
    for idx, t in enumerate(T):
        ref = float(np.mean([tv_density(s2[h, "self"][idx], s2[h, "retained"][idx], masks[i])
                             for h in HOSTS for i in NEIGHBORS]))
        row = {"t": t, "mean_self_to_retained": ref, "arms": {}}
        for arm in ("echo", "tiny", "reverse", "shuffle"):
            row["arms"][arm] = {
                "mean_to_self": float(np.mean([tv_density(s2[h, arm][idx], s2[h, "self"][idx], masks[i])
                                               for h in HOSTS for i in NEIGHBORS])),
                "mean_to_retained": float(np.mean([tv_density(s2[h, arm][idx], s2[h, "retained"][idx], masks[i])
                                                   for h in HOSTS for i in NEIGHBORS])),
            }
        erasure.append(row)

    erasure_end = []
    for i in NEIGHBORS:
        for h in HOSTS:
            erasure_end.append({
                "region": i, "host": h,
                "to_self": tv_density(s2[h, "echo"][-1], s2[h, "self"][-1], masks[i]),
                "to_retained": tv_density(s2[h, "echo"][-1], s2[h, "retained"][-1], masks[i]),
                "self_to_retained": tv_density(s2[h, "self"][-1], s2[h, "retained"][-1], masks[i]),
            })

    # 2. Stage 1 four-state chimera comparisons
    pair_specs = [
        ("same_cw_cw", ("cw", "self"), ("ccw", "both")),
        ("same_ccw_ccw", ("cw", "both"), ("ccw", "self")),
        ("chimera_ccw_cw", ("cw", "upper"), ("ccw", "lower")),
        ("chimera_cw_ccw", ("cw", "lower"), ("ccw", "upper")),
        ("native_pair", ("cw", "self"), ("ccw", "self")),
        ("opposite_chimeras_cw", ("cw", "upper"), ("cw", "lower")),
        ("opposite_chimeras_ccw", ("ccw", "upper"), ("ccw", "lower")),
    ]
    chimera_end = {}
    for name, k1, k2 in pair_specs:
        a, b = s1[k1][-1], s1[k2][-1]
        chimera_end[name] = {
            "whole_tv": tv_density(a, b, full_mask),
            "regions_tv": {str(i): tv_density(a, b, masks[i]) for i in range(7)},
            "cores_mix": {str(c): mix_distance(a, b, masks[c], weights[c]) for c in CORES},
        }

    chimera_trajectory = []
    for idx, t in enumerate(T):
        chimera_trajectory.append({
            "t": t,
            "native_pair_whole": tv_density(s1["cw", "self"][idx], s1["ccw", "self"][idx], full_mask),
            "chimera_ccw_cw_whole": tv_density(s1["cw", "upper"][idx], s1["ccw", "lower"][idx], full_mask),
            "chimera_cw_ccw_whole": tv_density(s1["cw", "lower"][idx], s1["ccw", "upper"][idx], full_mask),
            "opposite_chimeras_cw_whole": tv_density(s1["cw", "upper"][idx], s1["cw", "lower"][idx], full_mask),
            "cw_upper_vs_cw_self": tv_density(s1["cw", "upper"][idx], s1["cw", "self"][idx], full_mask),
            "cw_upper_vs_ccw_self": tv_density(s1["cw", "upper"][idx], s1["ccw", "self"][idx], full_mask),
            "cw_lower_vs_cw_self": tv_density(s1["cw", "lower"][idx], s1["cw", "self"][idx], full_mask),
            "cw_lower_vs_ccw_self": tv_density(s1["cw", "lower"][idx], s1["ccw", "self"][idx], full_mask),
        })

    # 3. Disk-only vs full and tiny sensitivity at t=12000
    sensitivity = {}
    for h in HOSTS:
        sensitivity[h] = {
            "s1_both_vs_full_whole": tv_density(s1[h, "both"][-1], s1[h, "full"][-1], full_mask),
            "s1_both_vs_tiny_whole": tv_density(s1[h, "both"][-1], s1[h, "tiny"][-1], full_mask),
            "s2_echo_vs_tiny_whole": tv_density(s2[h, "echo"][-1], s2[h, "tiny"][-1], full_mask),
        }

    return {
        "schema": "echo-exploratory-v1",
        "scope": "Exploratory post-run diagnostics on World 102 only. Not preregistered endpoints.",
        "stage2_neighbor_erasure": erasure,
        "stage2_neighbor_end_echo": erasure_end,
        "stage1_chimera_end": chimera_end,
        "stage1_chimera_trajectory": chimera_trajectory,
        "sensitivity_t12000": sensitivity,
    }


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", required=True, type=Path)
    ap.add_argument("--out", required=True, type=Path)
    args = ap.parse_args(argv)
    if args.out.exists():
        raise SystemExit(f"refusing to overwrite {args.out}")
    data = analyze(args.runs)
    args.out.write_text(json.dumps(data, indent=2, sort_keys=True, allow_nan=False) + "\n")
    print(f"wrote {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
