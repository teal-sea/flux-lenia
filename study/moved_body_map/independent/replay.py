"""The moved-map study, written again in NumPy. No engine, no JAX.

The physics follows engine/neural_field.py and engine/nutrient.py at the base commit. The
constants (brain, ring kernels, repulsion kernel, settings) are read from the file exported for
the long body-map check and are pinned here by hash.

Run directly, this file makes a short practice run on an outside world:

    python -B study/moved_body_map/independent/replay.py --outside DIR --seed 68 --steps 200 --out NEW_DIR
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import platform
import sys
import time
from pathlib import Path

import numpy as np

import rules

HERE = Path(__file__).resolve().parent
CONSTANTS_REL = "study/live_body_map/independent/engine_constants.npz"
CONSTANTS = HERE.parents[1] / "live_body_map" / "independent" / "engine_constants.npz"
CONSTANTS_SHA256 = "2f6fe04280b4d35722d4647a5a07d6e45f72ea73e1da62bc5db5ef27bab1fb75"
EPS = 1e-12
SIZE, CELLS = 128, 128 * 128
COPIES = rules.COPIES
OFFSETS = rules.OFFSETS
TEST_SEEDS = rules.TEST_SEEDS
LATE_SEEDS = (56, 61)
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


def shifted(x, copy):
    return np.roll(x, OFFSETS[copy], axis=(0, 1))


def sensor_maps(start_A) -> dict:
    """The constant sensor map of every copy. home and twin share the unshifted map."""
    m0 = body_map(np.asarray(start_A).sum(axis=0))
    return {c: (m0 if OFFSETS[c] == (0, 0) else shifted(m0, c)) for c in COPIES}


def sensor_features(maps) -> dict:
    return {c: food_features(m) for c, m in maps.items()}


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


def move(A, G, F, Ff):
    """Sense, decide and transport with the constant sensor features Ff. F is not sensed."""
    U = perceive(A)
    E, gain, theta = sensorimotor(U, A, G, Ff)
    dy, dx = flow_field(E, gain, theta, A, G)
    return reintegrate(A, G, dy, dx)


def step(A, G, F, Ff):
    """One full step. Returns A, G, F, eaten, decayed."""
    A, G = move(A, G, F, Ff)
    A, F, eaten, decayed = react_stats(A, F)
    return A, G, diffuse(F), eaten, decayed


def run(A, G, F, Ff, n):
    """n steps. Returns A, G, F and per-step arrays eaten, decayed, food at the step start."""
    eaten, decayed, food = np.zeros(n), np.zeros(n), np.zeros(n)
    for i in range(n):
        food[i] = F.sum()
        A, G, F, eaten[i], decayed[i] = step(A, G, F, Ff)
    return A, G, F, eaten, decayed, food


def copy_start(start, copy):
    A, G, F = start
    if copy == "twin":
        z = np.random.default_rng(7).standard_normal((3, SIZE, SIZE))
        A = A * (1.0 + 1e-9 * z)
    return A, G, F


def frame_steps(T):
    return [s for s in sorted({0, 100, 300, 1000, 3000, 5000, *range(5000, T + 1, 5000)}) if s <= T]


# ------------------------------- states -------------------------------
_GROUPS = (  # seeds, group, folder, sensing-on arm (side Y)
    (range(56, 61), "pulse", "study/reached_flow/inputs/pulse/results/modal-56-60", "always"),
    (range(61, 66), "density", "density/results/modal-61-65", "normal_on"),
)
IDENTITIES = "study/reached_flow/verification/archive-identities.json"
RAW = "study/body_mirror/results/raw.json"
GENOME_SHA256 = "c5f81ab67ae9b646e0d21f51684a42d94e1bbe8c73a97fbdc7b68e9acaa2f3cb"
MEAL_ARM = {"home": "mirror_H", "north": "mirror_N", "east": "mirror_E", "south": "mirror_S",
            "west": "mirror_W"}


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
    pinned = [r for r in json.loads((Path(repo) / IDENTITIES).read_text())
              if (r["seed"], r["side"]) == (seed, "Y")]
    if digest != meta["sha256"][arm] or len(pinned) != 1 or digest != pinned[0]["state_sha256"] \
            or sha256_bytes(raw) != pinned[0]["file_sha256"] or len(raw) != pinned[0]["bytes"]:
        raise CheckError(f"seed {seed}: state digest mismatch")
    return start, group, digest


def load_outside(folder, seed):
    """An outside world: DIR/{seed}/spatial.npz."""
    if seed in TEST_SEEDS:
        raise CheckError(f"seed {seed} is a test world, not an outside world")
    start = read_state((Path(folder) / str(seed) / "spatial.npz").read_bytes())
    return start, "outside", state_digest(*start)


def published_rows(repo) -> dict:
    """{(seed, arm): row} of the published one-meal study, side Y."""
    rows = json.loads((Path(repo) / RAW).read_text())["rows"]
    out = {}
    for r in rows:
        if r["side"] == "Y" and r["arm"] in MEAL_ARM.values():
            if (r["seed"], r["arm"]) in out:
                raise CheckError("a published row is listed twice")
            out[(r["seed"], r["arm"])] = r
    return out


def published_calibration(repo, seed, start):
    """The five published first meals of one test world. Returns a record and a list of faults."""
    published = published_rows(repo)
    maps = sensor_maps(start[0])
    faults, meals = [], {}
    for copy, arm in MEAL_ARM.items():
        row = published[(seed, arm)]
        digest = map_digest(maps[copy])
        if digest != row["cue_sha256"]:
            faults.append(f"step-0 map of {copy} differs from the published {arm} cue")
        got = step(*start, food_features(maps[copy]))[3] / float(np.sum(start[2]))
        err = abs(got - row["fraction"])
        meals[copy] = {"arm": arm, "published": row["fraction"], "got": got, "abs": err,
                       "map_sha256": digest, "cue_sha256": row["cue_sha256"]}
        if not err <= 1e-12:
            faults.append(f"first meal of {copy} differs from published {arm} by {err:.3e}")
    return {"meals": meals}, faults


# ------------------------------- practice runs -------------------------------
def machine() -> dict:
    cpu = platform.processor() or platform.machine()
    return {"cpu": cpu, "python": platform.python_version(), "numpy": np.__version__,
            "jax": "not used", "jaxlib": "not used"}


def save_npz(path: Path, data: dict):
    tmp = path.with_name(path.name + ".tmp")
    with open(tmp, "wb") as f:
        np.savez(f, **data)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


def record_copy(start, ref_body, copy, Ff, T):
    """Run one copy for T steps and return its arrays in the run file layout."""
    A, G, F = copy_start(start, copy)
    target = shifted(ref_body, copy)
    total0 = float(A.sum() + F.sum())
    n, m = T // 100 + 1, min(100, T)
    out = {k: np.zeros(m) for k in ("first_eaten", "first_decayed", "first_food")}
    series = {k: np.zeros(n) for k in ("body", "food", "eaten", "decayed", "held_home", "held_target")}
    frames, drift = [], 0.0

    def checkpoint(i, step_no):
        nonlocal drift
        body = A.sum(axis=0)
        series["body"][i], series["food"][i] = A.sum(), F.sum()
        series["held_home"][i] = rules.rank_corr(body, ref_body)
        series["held_target"][i] = rules.rank_corr(body, target)
        drift = max(drift, abs(float(A.sum() + F.sum()) - total0) / total0)
        if step_no in frame_steps(T):
            frames.append(body.astype(np.float32))

    checkpoint(0, 0)
    block_e, block_d = [], []
    for s in range(1, T + 1):
        food = float(F.sum())
        A, G, F, eaten, decayed = step(A, G, F, Ff)
        block_e.append(eaten)
        block_d.append(decayed)
        if s <= m:
            out["first_food"][s - 1] = food
            out["first_eaten"][s - 1], out["first_decayed"][s - 1] = eaten, decayed
        if s == min(20, T):
            out["a20"], out["F20"] = A.sum(axis=0), F.copy()
        if s == T - 20:
            out.update(A_late=A.copy(), G_late=G.copy(), F_late=F.copy())
        if s % 100 == 0:
            i = s // 100
            series["eaten"][i], series["decayed"][i] = sum(block_e), sum(block_d)
            block_e, block_d = [], []
            checkpoint(i, s)
    out.update(series)
    out["t"] = np.arange(n, dtype=np.int64) * 100
    out["frame_t"] = np.array(frame_steps(T), dtype=np.int64)
    out["frames"] = np.stack(frames)
    out.update(A_end=A, G_end=G, F_end=F)
    return out, drift


def practice_run(start, seed, T, out_dir, start_file):
    """A practice run of an outside world in the run file layout. Plumbing only, never evidence."""
    if seed in TEST_SEEDS:
        raise CheckError("practice runs are refused on test worlds")
    if T < 100 or T % 100:
        raise CheckError("steps must be a positive multiple of 100")
    folder = Path(out_dir) / str(seed)
    folder.mkdir(parents=True, exist_ok=False)
    maps = sensor_maps(start[0])
    ref = start[0].sum(axis=0)
    mach = machine()
    meta = {"seed": seed, "group": "outside", "practice": True, "start_file": str(start_file),
            "steps": T, "copies": list(COPIES), "complete": True,
            "start_state_sha256": state_digest(*start),
            "start_sha256": {c: state_digest(*copy_start(start, c)) for c in COPIES},
            "map_sha256": {c: map_digest(maps[c]) for c in COPIES},
            "source_sha256": {f"study/moved_body_map/independent/{n}": sha256_bytes((HERE / n).read_bytes())
                              for n in ("replay.py", "rules.py")},
            "machine": mach, "wall_seconds": {}, "first_meal": {}, "max_rel_drift": {},
            "gates": {"archive_and_settings": True, "manifest": "not applicable",
                      "step0_map": "not applicable", "first_meal": "not applicable",
                      "same_machine": True, "finite": True, "no_negative_density": True,
                      "mass_conserved": True, "decayed_equals_rate_times_arrived": True,
                      "books_balanced": True}}
    for c in COPIES:
        t0 = time.time()
        data, drift = record_copy(start, ref, c, food_features(maps[c]), T)
        save_npz(folder / f"{c}.npz", data)
        meta["wall_seconds"][c] = time.time() - t0
        meta["first_meal"][c] = "not applicable"
        meta["max_rel_drift"][c] = drift
    (folder / "meta.json").write_text(json.dumps(meta, indent=1))
    return folder


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Short practice run on an outside world.")
    ap.add_argument("--outside", required=True)
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument("--steps", type=int, default=200)
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    if a.seed in TEST_SEEDS:
        ap.error("practice runs are refused on test worlds")
    start, _, _ = load_outside(a.outside, a.seed)
    t0 = time.time()
    practice_run(start, a.seed, a.steps, a.out, Path(a.outside) / str(a.seed) / "spatial.npz")
    print("practice run done, seconds", round(time.time() - t0, 1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
