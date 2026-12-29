"""Pure NumPy float64 replay of one world step, the sliding body map and its schedule.

The arithmetic follows the engine sources (neural field, then food uptake, decay and diffusion).
Nothing here imports the engine or JAX.
"""
import hashlib
import io
import json
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
CONSTANTS = "study/live_body_map/independent/engine_constants.npz"
CONSTANTS_SHA256 = "2f6fe04280b4d35722d4647a5a07d6e45f72ea73e1da62bc5db5ef27bab1fb75"
IDENTITIES = "study/reached_flow/verification/archive-identities.json"
PUBLISHED = "study/body_mirror/results/raw.json"

COPIES = ("home", "north", "east", "south", "west", "twin")
PLACES = ("home", "north", "east", "south", "west")
DIRS = ("north", "east", "south", "west")
UNIT_OFFSETS = {"home": (0, 0), "north": (-1, 0), "east": (0, 1), "south": (1, 0),
                "west": (0, -1), "twin": (0, 0)}
SLIDE_PERIOD, MAX_SHIFT = 500, 32
OFFSETS = {c: (MAX_SHIFT * y, MAX_SHIFT * x) for c, (y, x) in UNIT_OFFSETS.items()}
TEST_SEEDS = tuple(range(56, 66))
AXES = (-2, -1)


def group_of(seed):
    return "pulse" if 56 <= seed <= 60 else "density" if 61 <= seed <= 65 else "outside"


def stage_at(s):
    return min(MAX_SHIFT, (s - 1) // SLIDE_PERIOD + 1)


def offset_at_stage(copy, stage):
    y, x = UNIT_OFFSETS[copy]
    return (stage * y, stage * x)


def step_offset(copy, s):
    return offset_at_stage(copy, stage_at(s))


def sensor_map_at(copy, M0, s):
    return np.roll(M0, step_offset(copy, s), axis=(0, 1))


def turn_step(T):
    return 15500 if T >= 15510 else 500 if T >= 510 else None


def digest(a):
    return hashlib.sha256(np.ascontiguousarray(a, dtype="<f8").tobytes()).hexdigest()


def state_digest(A, G, F):
    h = hashlib.sha256()
    for a in (A, G, F):
        h.update(np.ascontiguousarray(a, dtype="<f8").tobytes())
    return h.hexdigest()


def body_map(A0):
    """Fixed-range rank map: the emptiest cell gets 0.021, the densest 0.012, ties averaged."""
    a = np.asarray(A0, np.float64).sum(axis=0)
    ladder = np.linspace(0.012, 0.021, a.size, dtype=np.float64)[::-1]
    ordered = np.sort(a, axis=None)
    lo = np.searchsorted(ordered, a, side="left")
    hi = np.searchsorted(ordered, a, side="right")
    return 0.5 * (ladder[lo] + ladder[hi - 1])


def _ranks(a):
    _, inverse, counts = np.unique(np.ravel(a), return_inverse=True, return_counts=True)
    return (np.cumsum(counts) - 0.5 * (counts - 1))[inverse]


def rank_corr(a, b):
    x, y = _ranks(a), _ranks(b)
    x, y = x - x.mean(), y - y.mean()
    return float(np.dot(x, y) / np.sqrt(np.dot(x, x) * np.dot(y, y)))


def start_body(copy, A0):
    if copy != "twin":
        return A0
    return A0 * (1.0 + 1e-9 * np.random.default_rng(7).standard_normal(A0.shape))


def g_diff_where_channel_body(G_got, G_want, A_ref):
    worst = 0.0
    for g in range(9):
        mask = A_ref[g // 3] > 1e-6
        if mask.any():
            worst = max(worst, float(np.max(np.abs(G_got[g][mask] - G_want[g][mask]))))
    return worst


def load_constants(root):
    raw = (Path(root) / CONSTANTS).read_bytes()
    if hashlib.sha256(raw).hexdigest() != CONSTANTS_SHA256:
        raise ValueError("engine constants differ from the pinned file")
    with np.load(io.BytesIO(raw), allow_pickle=False) as z:
        c = {k: z[k] for k in z.files}
    c["cfg"], c["food"] = json.loads(str(c.pop("cfg_json"))), json.loads(str(c.pop("food_json")))
    cfg = c["cfg"]
    if (cfg["genome_transport"], cfg["repulsion_kappa"], cfg["food_sense"], cfg["size"]) != (
            "per_channel", 3.0, 10.0, 128) or float(c["light_sum"]) != 0.0:
        raise ValueError("unexpected world settings in the engine constants")
    return c


def load_state(raw):
    with np.load(io.BytesIO(raw), allow_pickle=False) as z:
        return tuple(np.asarray(z[k], np.float64) for k in ("A", "G", "F"))


def archive_state(root, seed):
    """The published sensing-on state of a test seed, with file and state checksums verified."""
    root = Path(root)
    want, = [r for r in json.loads((root / IDENTITIES).read_text())
             if r["seed"] == seed and r["side"] == "Y"]
    path = root / want["path"]
    if not path.exists():
        path = root / "study/reached_flow/inputs" / want["path"]
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != want["file_sha256"]:
        raise ValueError(f"archive file checksum mismatch for seed {seed}")
    state = load_state(raw)
    if state_digest(*state) != want["state_sha256"]:
        raise ValueError(f"state digest mismatch for seed {seed}")
    return state


def published_rows(root):
    rows = json.loads((Path(root) / PUBLISHED).read_text())["rows"]
    return {(r["seed"], r["arm"]): r for r in rows if r["side"] == "Y"}


def published_home(root, seed):
    return published_rows(root)[(seed, "mirror_H")]


def _grad(f):
    return (0.5 * (np.roll(f, -1, -2) - np.roll(f, 1, -2)),
            0.5 * (np.roll(f, -1, -1) - np.roll(f, 1, -1)))


class Engine:
    def __init__(self, constants):
        self.c = constants
        self.cfg, self.food = constants["cfg"], constants["food"]
        self._cues = {}

    def _bell(self, u):
        m = self.c["p_bell_m"][:, None, None]
        s = np.abs(self.c["p_bell_s"])[:, None, None] + 1e-3
        return 2.0 * np.exp(-0.5 * ((u - m) / s) ** 2) - 1.0

    def cue(self, sensed):
        """Food-sense features of a sensed map, weighted into the hidden layer."""
        key = digest(sensed)
        if key not in self._cues:
            if len(self._cues) > 200:
                self._cues.clear()
            U = np.fft.irfft2(np.fft.rfft2(sensed)[None] * self.c["khat"], s=sensed.shape)
            Ff = np.concatenate([U, self._bell(U) - self._bell(np.zeros_like(U))])
            self._cues[key] = self.cfg["food_sense"] * np.tensordot(self.c["p_W1f"].T, Ff, axes=1)
        return self._cues[key]

    def step(self, A, G, F, cue):
        """One step. Returns A, G, F, eaten, decayed and the body total that arrived."""
        c, cfg, food = self.c, self.cfg, self.food
        U = np.fft.irfft2(np.fft.rfft2(A)[c["ksrc"]] * c["khat"], s=F.shape)
        X = np.concatenate([U, self._bell(U), A, np.zeros((1,) + F.shape)])
        pre = np.tensordot(c["p_W1"].T, X, axes=1) + c["p_b1"][:, None, None] + cue
        gamma = 1.0 + np.tensordot(c["p_Wg1"].T, G, axes=1)
        beta = np.tensordot(c["p_Wg2"].T, G, axes=1)
        h = np.tanh(pre * gamma + beta)
        out = np.tensordot(c["p_W2"].T, h, axes=1) + c["p_b2"][:, None, None]
        n = cfg["channels"]
        E = cfg["e_scale"] * np.tanh(out[:n])
        gain = cfg["gain_max"] / (1.0 + np.exp(-out[n:2 * n]))
        theta = cfg["theta_max"] * np.tanh(out[2 * n:])

        gEy, gEx = _grad(E)
        ct, st = np.cos(theta), np.sin(theta)
        Atot = A.sum(axis=0)
        gAy, gAx = _grad(Atot)
        gFy, gFx = _grad(self._foreign(A, G))
        vy = gain * (ct * gEy - st * gEx) - cfg["alpha"] * gAy - cfg["repulsion_kappa"] * gFy
        vx = gain * (st * gEy + ct * gEx) - cfg["alpha"] * gAx - cfg["repulsion_kappa"] * gFx
        dy, dx = cfg["dt"] * vy, cfg["dt"] * vx
        mag = np.sqrt(dy ** 2 + dx ** 2) + 1e-12
        scale = cfg["max_step"] * np.tanh(mag / cfg["max_step"]) / mag
        dy, dx = dy * scale, dx * scale

        # Bilinear shares are worked out at each source cell and then shifted to the receiver.
        A_new, g_num = np.zeros_like(A), np.zeros_like(G)
        wys = [np.clip(1.0 - np.abs(o - dy), 0.0, 1.0) for o in (-1, 0, 1)]
        wxs = [np.clip(1.0 - np.abs(o - dx), 0.0, 1.0) for o in (-1, 0, 1)]
        for oi, wy in zip((-1, 0, 1), wys):
            for oj, wx in zip((-1, 0, 1), wxs):
                moved = wy * wx * A
                A_new += np.roll(moved, (oi, oj), AXES)
                g_num += np.roll(moved.sum(axis=0) * G, (oi, oj), AXES)
        den = A_new.sum(axis=0)
        has = den > 1e-30
        G_new = np.where(has, g_num / np.where(has, den, 1.0), G)
        arrived = float(A_new.sum())

        Atot = A_new.sum(axis=0)
        U = F * (1.0 - np.exp(-food["uptake"] * Atot))
        U = U * Atot ** 2 / (Atot ** 2 + food["threshold"] ** 2)
        frac = np.where(Atot > 0.0, A_new / np.where(Atot > 0.0, Atot, 1.0), 0.0)
        got = U[None] * frac
        loss = food["decay"] * A_new
        A_out = A_new - loss + got
        F = F + loss.sum(axis=0) - got.sum(axis=0)
        lap = (np.roll(F, 1, 0) + np.roll(F, -1, 0) + np.roll(F, 1, 1) + np.roll(F, -1, 1) - 4.0 * F)
        F = F + food["diffusion"] * lap
        return A_out, G_new, F, float(got.sum()), float(loss.sum()), arrived

    def _foreign(self, A, G):
        n = min(self.cfg["repulsion_genome_dims"], G.shape[0])
        Atot = A.sum(axis=0)
        mean = (G[:n] * Atot).sum(axis=(1, 2)) / (Atot.sum() + 1e-12)
        Gc = G[:n] - mean[:, None, None]
        q = (Gc ** 2).sum(axis=0)
        stack = np.concatenate([Atot[None], (Atot * q)[None], Atot * Gc])
        conv = np.fft.irfft2(np.fft.rfft2(stack) * self.c["repulsion_khat"], s=Atot.shape)
        ka, kaq, kag = conv[0], conv[1], conv[2:]
        ok = ka > 1e-12
        var = kaq - (kag ** 2).sum(axis=0) / np.where(ok, ka, 1.0)
        return np.where(ok, np.maximum(var, 0.0), 0.0)

    def run(self, copy, M0, A, G, F, first, last, stage=None):
        """Steps first..last (1-indexed). A fixed stage overrides the sliding schedule."""
        eaten, decayed, food = [], [], []
        for s in range(first, last + 1):
            off = offset_at_stage(copy, stage_at(s) if stage is None else stage)
            food.append(float(F.sum()))
            A, G, F, e, d, _ = self.step(A, G, F, self.cue(np.roll(M0, off, axis=(0, 1))))
            eaten.append(e)
            decayed.append(d)
        return {"A": A, "G": G, "F": F, "first_eaten": np.array(eaten),
                "first_decayed": np.array(decayed), "first_food": np.array(food)}
