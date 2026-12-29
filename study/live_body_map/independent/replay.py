"""One step of the long body-map run, written again in NumPy. No engine, no JAX.

The physics follows engine/neural_field.py and engine/nutrient.py at the base commit. The
constants (brain, ring kernels, repulsion kernel, settings) are in engine_constants.npz,
exported from that engine and pinned here by hash.
"""
from __future__ import annotations

import hashlib
import io
import json
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
CONSTANTS = HERE / "engine_constants.npz"
CONSTANTS_SHA256 = "2f6fe04280b4d35722d4647a5a07d6e45f72ea73e1da62bc5db5ef27bab1fb75"
EPS = 1e-12
SIZE, CELLS = 128, 128 * 128
COPIES = ("food", "live", "frozen", "flat", "blind", "twin")
TEST_SEEDS = tuple(range(51, 66))
LEVELS = np.linspace(0.012, 0.021, CELLS)[::-1]     # LEVELS[0] = 0.021 is for the emptiest cell
SHAPES = {"A": (3, SIZE, SIZE), "G": (9, SIZE, SIZE), "F": (SIZE, SIZE)}


class CheckError(RuntimeError):
    """An input is not what it must be."""


def sha256_bytes(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def state_digest(A, G, F) -> str:
    d = hashlib.sha256()
    for a in (A, G, F):
        d.update(np.asarray(a, dtype="<f8").tobytes(order="C"))
    return d.hexdigest()


def map_digest(m) -> str:
    return sha256_bytes(np.ascontiguousarray(m, dtype="<f8").tobytes())


# ------------------------------- constants -------------------------------
def _load_constants():
    raw = CONSTANTS.read_bytes()
    if sha256_bytes(raw) != CONSTANTS_SHA256:
        raise CheckError("engine_constants.npz does not match the pinned hash")
    with np.load(io.BytesIO(raw), allow_pickle=False) as z:
        d = {k: np.array(z[k]) for k in z.files}
    text = lambda a: json.loads(a.tobytes().decode() if a.dtype == np.uint8 else str(a.item()))
    cfg, food = text(d["cfg_json"]), text(d["food_json"])
    want = {"size": SIZE, "channels": 3, "genome_dim": 9, "genome_transport": "per_channel",
            "repulsion_kappa": 3.0, "food_sense": 10.0, "repulsion_genome_dims": 8,
            "advect_genome": True}
    for k, v in want.items():
        if cfg[k] != v:
            raise CheckError(f"unexpected setting {k} = {cfg[k]!r}")
    for k, v in {"uptake": 0.05, "decay": 5e-4, "diffusion": 0.1, "threshold": 0.3,
                 "enabled": True}.items():
        if food[k] != v:
            raise CheckError(f"unexpected food setting {k} = {food[k]!r}")
    if float(np.abs(d["light_sum"]).max()) != 0.0:
        raise CheckError("light is not zero")
    return d, cfg, food


K, CFG, FOOD = _load_constants()
P = {k[2:]: K[k] for k in K if k.startswith("p_")}
KHAT, KSRC, RKHAT = K["khat"], K["ksrc"].astype(np.int64), K["repulsion_khat"]
_BM = P["bell_m"][:, None, None]
_BS = np.abs(P["bell_s"][:, None, None]) + 1e-3


def _irfft(x):
    return np.fft.irfft2(x, s=(SIZE, SIZE))


def _bell(u):
    return 2.0 * np.exp(-0.5 * ((u - _BM) / _BS) ** 2) - 1.0


_BELL0 = _bell(np.zeros((len(P["bell_m"]), 1, 1)))


BLOCK = 1024            # cells handled together by the controller, to stay in the processor cache
_WT = {k: np.ascontiguousarray(P[k].T) for k in ("W1", "W1f", "Wg1", "Wg2", "W2")}


# ------------------------------- sensor input -------------------------------
def body_map(a):
    """Fixed-range body map with ties averaged, never using position."""
    a = np.asarray(a, dtype=np.float64)
    order = np.sort(a, axis=None)
    lo = np.searchsorted(order, a, side="left")
    hi = np.searchsorted(order, a, side="right")
    return 0.5 * (LEVELS[lo] + LEVELS[hi - 1])


def food_features(F):
    Uf = _irfft(np.fft.rfft2(F)[None] * KHAT)
    return np.concatenate([Uf, _bell(Uf) - _BELL0], axis=0)


def sensor_input(copy, A, F, frozen):
    """What the food sensor receives, by copy name. `frozen` is the feature stack of the body
    map of the published starting state (used by the frozen copy only)."""
    if copy in ("food", "twin"):
        return food_features(F)
    if copy == "live":
        return food_features(body_map(A.sum(axis=0)))
    if copy == "frozen":
        return frozen
    if copy == "flat":
        f = food_features(body_map(A.sum(axis=0)))
        return np.broadcast_to(f.mean(axis=(1, 2))[:, None, None], f.shape)
    if copy == "blind":
        return None
    raise CheckError(f"unknown copy {copy!r}")


def frozen_input(start_A):
    return food_features(body_map(np.asarray(start_A).sum(axis=0)))


# ------------------------------- dynamics -------------------------------
def perceive(A):
    return _irfft(np.fft.rfft2(A)[KSRC] * KHAT)


def sensorimotor(U, A, G, Ff):
    """Per-cell network. Cells do not interact here, so they are processed in blocks."""
    c, m, sd = CFG["channels"], P["bell_m"][:, None], np.abs(P["bell_s"][:, None]) + 1e-3
    U, A, G = (x.reshape(len(x), -1) for x in (U, A, G))
    Ff = None if Ff is None else np.ascontiguousarray(Ff).reshape(len(Ff), -1)
    out = np.empty((3 * c, CELLS))
    for i in range(0, CELLS, BLOCK):
        j = slice(i, i + BLOCK)
        u = U[:, j]
        bell = 2.0 * np.exp(-0.5 * ((u - m) / sd) ** 2) - 1.0
        X = np.concatenate([u, bell, A[:, j], np.zeros((1, u.shape[1]))], axis=0)    # light is zero
        pre = _WT["W1"] @ X + P["b1"][:, None]
        if Ff is not None:
            pre = pre + CFG["food_sense"] * (_WT["W1f"] @ Ff[:, j])
        h = np.tanh(pre * (1.0 + _WT["Wg1"] @ G[:, j]) + _WT["Wg2"] @ G[:, j])
        out[:, j] = _WT["W2"] @ h + P["b2"][:, None]
    out = out.reshape(3 * c, SIZE, SIZE)
    E = CFG["e_scale"] * np.tanh(out[:c])
    gain = CFG["gain_max"] / (1.0 + np.exp(-out[c:2 * c]))
    theta = CFG["theta_max"] * np.tanh(out[2 * c:])
    return E, gain, theta


def _grad(f):
    gy = 0.5 * (np.roll(f, -1, axis=-2) - np.roll(f, 1, axis=-2))
    gx = 0.5 * (np.roll(f, -1, axis=-1) - np.roll(f, 1, axis=-1))
    return gy, gx


def foreign_mass(A, G):
    Atot = A.sum(axis=0)
    g = G[:CFG["repulsion_genome_dims"]]
    Gm = (g * Atot).sum(axis=(1, 2)) / (Atot.sum() + EPS)
    Gc = g - Gm[:, None, None]
    q = (Gc ** 2).sum(axis=0)
    stack = np.concatenate([Atot[None], (Atot * q)[None], Atot * Gc], axis=0)
    conv = _irfft(np.fft.rfft2(stack) * RKHAT)
    ka, kaq, kag = conv[0], conv[1], conv[2:]
    ok = ka > 1e-12
    var = kaq - (kag ** 2).sum(axis=0) / np.where(ok, ka, 1.0)
    return np.where(ok, np.maximum(var, 0.0), 0.0)


def flow_field(E, gain, theta, A, G):
    gEy, gEx = _grad(E)
    ct, st = np.cos(theta), np.sin(theta)
    ry, rx = ct * gEy - st * gEx, st * gEy + ct * gEx
    gAy, gAx = _grad(A.sum(axis=0))
    vy = gain * ry - CFG["alpha"] * gAy
    vx = gain * rx - CFG["alpha"] * gAx
    gFy, gFx = _grad(foreign_mass(A, G))
    vy = vy - CFG["repulsion_kappa"] * gFy
    vx = vx - CFG["repulsion_kappa"] * gFx
    dy, dx = CFG["dt"] * vy, CFG["dt"] * vx
    mag = np.sqrt(dy ** 2 + dx ** 2) + EPS
    scale = CFG["max_step"] * np.tanh(mag / CFG["max_step"]) / mag
    return dy * scale, dx * scale


def reintegrate(A, G, dy, dx):
    """per_channel transport: mass and genome-weighted mass move with each channel."""
    A_new = np.zeros_like(A)
    g_num = np.zeros_like(G)
    for oi in (-1, 0, 1):
        for oj in (-1, 0, 1):
            sh = (oi, oj)
            wy = np.clip(1.0 - np.abs(oi - np.roll(dy, sh, axis=(-2, -1))), 0.0, 1.0)
            wx = np.clip(1.0 - np.abs(oj - np.roll(dx, sh, axis=(-2, -1))), 0.0, 1.0)
            moved = wy * wx * np.roll(A, sh, axis=(-2, -1))
            A_new += moved
            g_num += moved.sum(axis=0) * np.roll(G, sh, axis=(-2, -1))
    den = A_new.sum(axis=0)
    has = den > 1e-30
    return A_new, np.where(has, g_num / np.where(has, den, 1.0), G)


def react_stats(A, F):
    Atot = A.sum(axis=0)
    U = F * (1.0 - np.exp(-FOOD["uptake"] * Atot))
    U = U * Atot ** 2 / (Atot ** 2 + FOOD["threshold"] ** 2)
    frac = np.where(Atot > 0.0, A / np.where(Atot > 0.0, Atot, 1.0), 0.0)
    gain = U[None] * frac
    loss = FOOD["decay"] * A
    A_new = A - loss + gain
    F_new = F + loss.sum(axis=0) - gain.sum(axis=0)
    return A_new, F_new, float(gain.sum()), float(loss.sum())


def diffuse(F):
    lap = (np.roll(F, 1, axis=0) + np.roll(F, -1, axis=0)
           + np.roll(F, 1, axis=1) + np.roll(F, -1, axis=1) - 4.0 * F)
    return F + FOOD["diffusion"] * lap


def step(A, G, F, copy, frozen=None):
    """One full step. Returns A, G, F, eaten, decayed."""
    A, G = move(A, G, F, copy, frozen)
    A, F, eaten, decayed = react_stats(A, F)
    return A, G, diffuse(F), eaten, decayed


def move(A, G, F, copy, frozen=None):
    """Sense, decide and transport: the body and genome before the meal."""
    if copy == "frozen" and frozen is None:
        raise CheckError("the frozen copy needs the map of the starting body")
    U = perceive(A)
    Ff = sensor_input(copy, A, F, frozen)
    E, gain, theta = sensorimotor(U, A, G, Ff)
    dy, dx = flow_field(E, gain, theta, A, G)
    return reintegrate(A, G, dy, dx)


def run(A, G, F, copy, n, frozen=None):
    """n steps. Returns A, G, F and per-step arrays eaten, decayed, food at the step start."""
    eaten, decayed, food = np.zeros(n), np.zeros(n), np.zeros(n)
    for i in range(n):
        food[i] = F.sum()
        A, G, F, eaten[i], decayed[i] = step(A, G, F, copy, frozen)
    return A, G, F, eaten, decayed, food


def first_meal(A, G, F, copy, frozen=None) -> float:
    """Fraction of the food eaten in one step (the published one-meal number)."""
    return step(A, G, F, copy, frozen)[3] / float(np.sum(F))


def copy_start(start, copy):
    A, G, F = start
    if copy == "twin":
        z = np.random.default_rng(7).standard_normal((3, SIZE, SIZE))
        A = A * (1 + 1e-9 * z)
    return A, G, F


# ------------------------------- states -------------------------------
_GROUPS = (  # seeds, group, folder, sensing-on arm (side Y)
    (range(51, 56), "reversal", "study/reached_flow/inputs/reversal/results/modal-51-55", "switch"),
    (range(56, 61), "pulse", "study/reached_flow/inputs/pulse/results/modal-56-60", "always"),
    (range(61, 66), "density", "density/results/modal-61-65", "normal_on"),
)
IDENTITIES = "study/reached_flow/verification/archive-identities.json"
GENOME_SHA256 = "c5f81ab67ae9b646e0d21f51684a42d94e1bbe8c73a97fbdc7b68e9acaa2f3cb"


def read_state(raw: bytes):
    with np.load(io.BytesIO(raw), allow_pickle=False) as z:
        if set(z.files) != set(SHAPES):
            raise CheckError(f"state file has fields {z.files}")
        out = tuple(np.array(z[k]) for k in SHAPES)
    for (k, shape), a in zip(SHAPES.items(), out):
        if a.shape != shape or a.dtype != np.float64 or not np.isfinite(a).all():
            raise CheckError(f"state array {k} is invalid")
    if out[0].min() < 0 or out[2].min() < 0:
        raise CheckError("negative density in a start state")
    return out


def load_published(repo, seed):
    """The published Y state of a test seed, with checksum and state digest checks."""
    seeds, group, folder, arm = next(g for g in _GROUPS if seed in g[0])
    base = Path(repo) / folder
    sums = {}
    for line in (base / "SHA256SUMS").read_text().splitlines():
        if line.strip():
            h, name = line.split(None, 1)
            sums[name.strip().lstrip("*")] = h
    mrel, rel = f"records/{seed}/meta.json", f"records/{seed}/{arm}.npz"
    mraw, raw = (base / mrel).read_bytes(), (base / rel).read_bytes()
    if sha256_bytes(mraw) != sums.get(mrel) or sha256_bytes(raw) != sums.get(rel):
        raise CheckError(f"seed {seed}: archive checksum mismatch")
    meta = json.loads(mraw)
    if (meta.get("seed"), meta.get("genome_sha256"), meta.get("steps")) != (seed, GENOME_SHA256, 300000):
        raise CheckError(f"seed {seed}: archive metadata mismatch")
    start = read_state(raw)
    digest = state_digest(*start)
    want = meta["end_sha256"][1] if group == "reversal" else meta["sha256"][arm]
    pinned = [r for r in json.loads((Path(repo) / IDENTITIES).read_text())
              if (r["seed"], r["side"]) == (seed, "Y")]
    if digest != want or len(pinned) != 1 or digest != pinned[0]["state_sha256"] \
            or sha256_bytes(raw) != pinned[0]["file_sha256"]:
        raise CheckError(f"seed {seed}: state digest mismatch")
    return start, group, digest


def load_outside(folder, seed):
    """An outside world: DIR/{seed}/spatial.npz."""
    start = read_state((Path(folder) / str(seed) / "spatial.npz").read_bytes())
    return start, "outside", state_digest(*start)


def published_calibration(repo, seed, start):
    """The single published meal of one test world. Returns a record and the list of faults."""
    repo = Path(repo)
    raw = json.loads((repo / "study/body_mirror/results/raw.json").read_text())["rows"]
    pred = json.loads((repo / "study/body_mirror/frozen/predictions.json").read_text())["rows"]
    pick = lambda rows, arm: next(r for r in rows if (r["seed"], r["side"], r["arm"]) == (seed, "Y", arm))
    faults, meals = [], {}
    digest = map_digest(body_map(start[0].sum(axis=0)))
    if digest != pick(pred, "mirror_H")["cue_sha256"]:
        faults.append("step-0 body map differs from the published mirror_H cue")
    frozen = frozen_input(start[0])
    # The published study also stored the body after transport for every arm. Reported, not a gate.
    stored = repo / f"study/body_mirror/results/arrivals/{seed}Y.npy"
    stored = np.load(stored, allow_pickle=False) if stored.is_file() else None
    index = {"real_H": 14, "mirror_H": 0, "mirror_mean": 5, "blind": 16}     # published arm order
    for copy, arm in (("food", "real_H"), ("live", "mirror_H"), ("frozen", "mirror_H"),
                      ("flat", "mirror_mean"), ("blind", "blind")):
        published, got = pick(raw, arm)["fraction"], first_meal(*start, copy, frozen)
        meals[copy] = {"arm": arm, "published": published, "got": got, "abs": abs(got - published)}
        if stored is not None:
            body = move(*start, copy, frozen)[0].sum(axis=0)
            meals[copy]["arrived_body_abs"] = float(np.abs(body - stored[index[arm]]).max())
        if not abs(got - published) <= 1e-12:
            faults.append(f"first meal of {copy} differs from published {arm} by {abs(got - published):.3e}")
    return {"map_sha256": digest, "meals": meals}, faults
