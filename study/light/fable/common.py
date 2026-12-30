"""Fable lane: frozen constants, roster, selections and per-sample measurements.

NumPy + stdlib only (no JAX), shared by the guest runner, the offline scorer
and the tests. PROTOCOL.md is the contract. Physics, region selection, sample
metrics and the six original checks come unchanged from study/light/graft.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

import numpy as np

from study.light.graft import helpers as H

ROOT = H.ROOT
LAMPS_REL = "study/light/results/graft/guest-lamps.npz"
SIZE = 128
DOSE = 0.40
LAMPS = ("pN", "pS", "pW")
MASKS = ("disp0", "disp1", "disp2")
LAYOUTS = ("core", "edge") + MASKS
DIM = 0.4
LABEL_TAG_SEED = H.TAG_SEED + 1
VERSIONS = dict(jax="0.11.1", numpy="2.5.2")

MODES = {
    "smoke": dict(settle=120, assay=200, sample_every=20, frame_every=100),
    "screen": dict(settle=360, assay=400, sample_every=20, frame_every=100),
}
SPAWNS = {"smoke": (2199,), "screen": tuple(range(2101, 2113))}
FIRST_SHUFFLE = {"smoke": 2026123101, "screen": 2026123001}
RECORDS_PER_SPAWN = 31

# Exact float64 input fields saved by the discovery guest. Never regenerated:
# the Gaussian's last bits depend on the CPU (results/graft/READOUT.md).
LAMP_DIGESTS = {
    "pN": "49f45d607750b418f489ad38a5a58808ca381e1495f531398319ac1bec9e287e",
    "pS": "3b84a57d5b4bf8b6c5e8158a26cbcbc16d2af622f3853a3c3e3c58e9f361cf2d",
    "pW": "e691e0c0050c94a2c3fa44f6e430d63a802cc1acc818049132152b9ef672a119",
}

# Engine hashes equal the blobs at flux-lenia 6fe4a90c (study/light/SPEC.md);
# graft and PROTOCOL.md hashes are those at 051956e3.
PINNED = {
    **H.PINNED_SHA,
    H.ENGINE_NF_REL:
        "4d4f45213c2e2ce7c34a9c132e6951d172cd2e884947d4ff95a2c783f1f945e1",
    H.ENGINE_NO_REL:
        "2c76f16f6bdcfa214ed54244945f4a05e3821ab6bc40401516a09c1f3739b99b",
    "study/light/graft/helpers.py":
        "a16048a9d08bc8e438c5882e23606a3afe9f742cb40ca7f73669ca3a5f47299c",
    "study/light/graft/run.py":
        "86e7d60f0f2ef9757bed1142c88ed598ba6880b66aad723c5d77d4a544005007",
    "study/light/fable/PROTOCOL.md":
        "cce88beef17f2f8aebb8c61039494d7420917bc550ecc2ad4ed1687f285c7b5b",
    LAMPS_REL:
        "f827422c76bd43d20789d0ffadbe8970e014d0dda9e1e6407cfe91bbdac3a2ed",
}
SOURCES = tuple(PINNED) + tuple(
    "study/light/fable/" + f for f in ("common.py", "run.py", "score.py"))

# Intact movement (PROTOCOL.md, decision 2)
BODY_REL_THR = 0.08
BODY_MIN_AREA = 12
BODY_MIN_FRAC = 0.80
MIN_MOMENT = 0.2


# ---------------------------------------------------------------- roster

def shuffle_seed(mode: str, spawn: int, mask: int) -> int:
    if mask not in (0, 1, 2):
        raise ValueError("invalid mask %r" % (mask,))
    if spawn not in SPAWNS[mode]:
        raise ValueError("spawn seed %r is not in the frozen %s roster" % (spawn, mode))
    return FIRST_SHUFFLE[mode] + 3 * SPAWNS[mode].index(spawn) + mask


def spawn_cases(spawn: int) -> list[dict]:
    """The 31 conditions of one start. `local` ids are what the original
    dose_verdict looks up, so each layout is judged under its own name."""
    out = []

    def add(local, kind, layout="none", lamp=None, scale=0.0):
        out.append(dict(case_id="s%d_%s" % (spawn, local), local=local, spawn=spawn,
                        kind=kind, layout=layout, lamp=lamp, lamp_scale=scale))

    for p in LAMPS:
        for lay in LAYOUTS:
            add("d040_%s_%s" % (lay, p), "partial", lay, p, 1.0)
        add("dim040_%s" % p, "dim", "none", p, DIM)
        add("native_%s" % p, "native", "none", p, 1.0)
        add("d100_%s" % p, "full", "none", p, 1.0)
        add("d000_%s" % p, "zero", "none", p, 1.0)
    add("dark", "dark")
    add("paireddark", "paireddark", "all")
    add("sham_d040_core_pN", "sham", "core", "pN", 1.0)
    add("label_d040_disp0_pN", "label", "disp0", "pN", 1.0)
    return out


def build_roster(mode: str) -> list[dict]:
    return [c for s in SPAWNS[mode] for c in spawn_cases(s)]


# Pairs whose final states must agree to H.IDENTITY_ATOL. "zero" and "full" use
# the engine's own step, as in the original lane, so those two hold by
# construction; sham, paired dark and label go through the gate pipeline.
IDENTITIES = tuple(
    [("d000_%s" % p, "dark") for p in LAMPS]
    + [("d100_%s" % p, "native_%s" % p) for p in LAMPS]
    + [("sham_d040_core_pN", "dark"), ("paireddark", "dark"),
       ("label_d040_disp0_pN", "d040_disp0_pN")])
EXACT_FINAL = {x for pair in IDENTITIES for x in pair}  # float64 finals kept


# ---------------------------------------------------------------- files

def write_json(path: Path, obj) -> None:
    """Complete file or no file: a killed run cannot leave a torn record."""
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(obj, indent=1, allow_nan=False) + "\n")
    os.replace(tmp, path)


def write_npz(path: Path, **arrays) -> str:
    tmp = path.with_name(path.name + ".tmp")
    with tmp.open("wb") as f:
        np.savez_compressed(f, **arrays)
    os.replace(tmp, path)
    return H.sha256_file(path)


def _no_constant(x):
    raise ValueError("non-finite JSON constant %s" % x)


def read_json(path: Path):
    return json.loads(path.read_text(), parse_constant=_no_constant)


def source_hashes(root: Path = ROOT) -> dict:
    return {r: H.sha256_file(root / r) if (root / r).is_file() else None for r in SOURCES}


def pin_errors(hashes: dict) -> list[str]:
    return ["%s: %s" % (r, hashes.get(r)) for r, want in PINNED.items()
            if hashes.get(r) != want]


def load_lamps(root: Path = ROOT) -> dict[str, np.ndarray]:
    if H.sha256_file(root / LAMPS_REL) != PINNED[LAMPS_REL]:
        raise ValueError("guest-lamps.npz hash mismatch")
    with np.load(root / LAMPS_REL) as z:
        lamps = {p: z[p] for p in LAMPS}
    for p, a in lamps.items():
        if a.dtype != np.float64 or a.shape != (SIZE, SIZE) \
                or H.array_digest(a) != LAMP_DIGESTS[p]:
            raise ValueError("lamp array mismatch: %s" % p)
    return lamps


def lamp_position(p: str | None):
    return None if p is None else [f * SIZE for f in H.PLACEMENTS[p]]


def light_field(case: dict, lamps: dict) -> np.ndarray:
    """The field offered to a condition, before any sensing gate."""
    if case["lamp"] is None:
        return np.zeros((SIZE, SIZE))
    lamp = lamps[case["lamp"]]
    return lamp if case["lamp_scale"] == 1.0 else case["lamp_scale"] * lamp


def frozen_manifest(mode: str, hashes: dict) -> dict:
    """Everything the scorer insists is identical to its own frozen copy."""
    return json.loads(json.dumps(dict(
        lane="fable", mode=mode, params=MODES[mode], dose=DOSE, dim=DIM,
        spawns=SPAWNS[mode], spawn=dict(radius=H.SPAWN_RADIUS, peak=H.SPAWN_PEAK,
                                        genome="zeros", center=[SIZE / 2] * 2),
        shuffles={str(s): [shuffle_seed(mode, s, j) for j in range(3)]
                  for s in SPAWNS[mode]},
        lamp_digests=LAMP_DIGESTS, versions=VERSIONS,
        source_sha256=hashes, roster=build_roster(mode))))


# ---------------------------------------------------------------- selections

def select_layouts(tot: np.ndarray, mode: str, spawn: int) -> dict[str, tuple]:
    """{layout: (gate, info)}: original selection rule, new shuffle seeds."""
    out = {lay: H.select_region(tot, DOSE, lay) for lay in ("core", "edge")}
    for j, lay in enumerate(MASKS):
        seed = shuffle_seed(mode, spawn, j)
        gate, info = H.select_region(tot, DOSE, "dispersed", seed=seed)
        out[lay] = (gate, dict(info, shuffle_seed=seed))
    return out


def condition_gate(case: dict, gates: dict) -> np.ndarray:
    """Initial sensitivity of a condition (all-ones for ungated lamp runs)."""
    if case["kind"] in ("partial", "label"):
        return gates[case["layout"]]
    if case["kind"] in ("native", "dim", "full"):
        return np.ones((SIZE, SIZE))
    return np.zeros((SIZE, SIZE))


def initial_light(tot: np.ndarray, gate: np.ndarray, field: np.ndarray) -> dict:
    mass, sensing = float(tot.sum()), float((tot * gate).sum())
    received = float((tot * gate * field).sum())
    return dict(per_total_mass=received / mass,
                per_sensing_mass=received / sensing if sensing > 0 else None)


# ---------------------------------------------------------------- intact body

def components(mask: np.ndarray) -> list[tuple[np.ndarray, np.ndarray]]:
    """4-connected components on the torus as (ys, xs) lists.

    Neighbours are indexed modulo the grid, so seams are ordinary edges. The
    original H.label_periodic grows vertically then horizontally without
    re-masking in between and therefore also joins diagonal neighbours; it is
    kept for the original checks only.
    """
    mask = np.asarray(mask, dtype=bool)
    ny, nx = mask.shape
    todo = {(int(y), int(x)) for y, x in zip(*np.nonzero(mask))}
    out = []
    while todo:
        stack, cells = [todo.pop()], []
        while stack:
            y, x = stack.pop()
            cells.append((y, x))
            for q in (((y + 1) % ny, x), ((y - 1) % ny, x),
                      (y, (x + 1) % nx), (y, (x - 1) % nx)):
                if q in todo:
                    todo.remove(q)
                    stack.append(q)
        a = np.array(sorted(cells))
        out.append((a[:, 0], a[:, 1]))
    return out


def moments(w: np.ndarray) -> list[list[float]] | None:
    """Complex first circular moment per axis (y then x) as [re, im]."""
    m = float(w.sum())
    if m <= 0:
        return None
    ang = 2 * np.pi * np.arange(w.shape[0]) / w.shape[0]
    return [[float((p * np.cos(ang)).sum() / m), float((p * np.sin(ang)).sum() / m)]
            for p in (w.sum(axis=1), w.sum(axis=0))]


def intact_sample(tot: np.ndarray, gate: np.ndarray | None) -> dict:
    """Raw evidence for the intact-body checks; no thresholds beyond what
    makes a component significant."""
    tot = np.asarray(tot, dtype=np.float64)
    blind = tot if gate is None else tot * (1.0 - np.asarray(gate, dtype=np.float64))
    parts = []
    for ys, xs in components(tot > BODY_REL_THR * tot.max()):
        if len(ys) >= BODY_MIN_AREA:
            body = np.zeros_like(tot)
            body[ys, xs] = tot[ys, xs]
            parts.append(dict(area=len(ys), mass=float(body.sum()),
                              blind_mass=float(blind[ys, xs].sum()),
                              centroid=list(H.circular_centroid(body))))
    parts.sort(key=lambda c: -c["mass"])
    return dict(components=parts, total_mass=float(tot.sum()),
                blind_mass=float(blind.sum()),
                moment_total=moments(tot), moment_blind=moments(blind))


def measure(A: np.ndarray, gate: np.ndarray | None, lamp_pos, t: int) -> dict:
    tot = A.sum(axis=0)
    return dict(H.sample_metrics(tot, gate, lamp_pos), t=t, intact=intact_sample(tot, gate))


def dark_tracks(A: np.ndarray, stack: np.ndarray) -> list[dict]:
    """Passive selections in darkness, in the original paired-dark format."""
    tot = A.sum(axis=0)
    out = []
    for lay, g in zip(LAYOUTS, stack, strict=True):
        host = tot * (1.0 - g)
        out.append(dict(dose=DOSE, layout=lay, gated_mass=float((tot * g).sum()),
                        cent=H.circular_centroid(tot * g),
                        host_cent=H.circular_centroid(host),
                        host_mass=float(host.sum())))
    return out
