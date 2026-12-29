"""Pure NumPy float64 world step, fixed body map and closed loop schedule.

Written from the study contract and the constants file. Nothing here imports the engine or JAX.
"""
import hashlib
import json
from pathlib import Path
from typing import NamedTuple

import numpy as np

HERE = Path(__file__).resolve().parent
CONSTANTS = HERE / "engine_constants.npz"
CONSTANTS_SHA256 = "2f6fe04280b4d35722d4647a5a07d6e45f72ea73e1da62bc5db5ef27bab1fb75"
GENOME = "outputs/species/SPECIES_001_OSCILLIS_genome.json"

COPIES = ("home", "cw", "ccw", "food", "twin")
LOOPS = ("cw", "ccw")
TEST_SEEDS = tuple(range(101, 111))
PRACTICE_SEED = 99
AXES = (-2, -1)


class Plan(NamedTuple):
    mature_steps: int
    leg_cells: int
    step_interval: int
    hold_steps: int
    frame_every: int
    sample_every: int = 100

    def waypoint(self, i):
        """Step at which leg i (1..4) ends."""
        return i * self.leg_cells * self.step_interval

    @property
    def steps(self):
        return self.waypoint(4) + self.hold_steps


REAL = Plan(300000, 32, 500, 16000, 4000)
PRACTICE = Plan(300, 2, 100, 200, 200)


def group_of(seed):
    return "batch_a" if 101 <= seed <= 105 else "batch_b" if 106 <= seed <= 110 else "outside"


def corners(L):
    return {"H": (0, 0), "N": (-L, 0), "NE": (-L, L), "E": (0, L)}


def offset(copy, s, plan):
    """Shift of the frozen map used on step s (1 based). Step 0 is (0, 0)."""
    if copy not in COPIES:
        raise ValueError(f"unknown copy {copy}")
    L, I = plan.leg_cells, plan.step_interval
    if copy not in LOOPS or s <= 0 or s > plan.waypoint(4):
        return (0, 0)
    leg = (s - 1) // (L * I)
    k = (s - leg * L * I - 1) // I + 1
    if copy == "cw":
        return ((-k, 0), (-L, k), (-L + k, L), (0, L - k))[leg]
    return ((0, k), (-k, L), (-L, L - k), (-L + k, 0))[leg]


def shifted(M, off):
    return np.roll(M, shift=off, axis=(0, 1))


def digest(*arrays):
    h = hashlib.sha256()
    for a in arrays:
        h.update(np.ascontiguousarray(a, dtype="<f8").tobytes())
    return h.hexdigest()


def fixed_body_mirror(A0):
    """Fixed range rank map: emptiest cell 0.021, densest 0.012, exact ties averaged."""
    a = np.asarray(A0, np.float64).sum(axis=0)
    ladder = np.linspace(0.012, 0.021, a.size, dtype=np.float64)[::-1]
    ordered = np.sort(a, axis=None)
    lo = np.searchsorted(ordered, a, side="left")
    hi = np.searchsorted(ordered, a, side="right")
    return 0.5 * (ladder[lo] + ladder[hi - 1])


def start_body(copy, A0):
    if copy != "twin":
        return A0
    return A0 * (1.0 + 1e-9 * np.random.default_rng(7).standard_normal(A0.shape))


def load_constants(path=CONSTANTS):
    path = Path(path)
    if hashlib.sha256(path.read_bytes()).hexdigest() != CONSTANTS_SHA256:
        raise ValueError("engine constants differ from the pinned file")
    with np.load(path, allow_pickle=False) as z:
        c = {k: z[k] for k in z.files}
    c["cfg"], c["food"] = json.loads(str(c.pop("cfg_json"))), json.loads(str(c.pop("food_json")))
    cfg = c["cfg"]
    got = (cfg["genome_transport"], cfg["repulsion_kappa"], cfg["food_sense"], cfg["size"],
           cfg["channels"], cfg["genome_dim"], float(c["light_sum"]))
    if got != ("per_channel", 3.0, 10.0, 128, 3, 9, 0.0):
        raise ValueError("unexpected world settings in the engine constants")
    return c


def _grad(f):
    return (0.5 * (np.roll(f, -1, -2) - np.roll(f, 1, -2)),
            0.5 * (np.roll(f, -1, -1) - np.roll(f, 1, -1)))


class Engine:
    def __init__(self, constants=None):
        self.c = load_constants() if constants is None else constants
        self.cfg, self.food = self.c["cfg"], self.c["food"]
        self._cues = {}

    def _bell(self, u):
        m = self.c["p_bell_m"][:, None, None]
        s = np.abs(self.c["p_bell_s"])[:, None, None] + 1e-3
        return 2.0 * np.exp(-0.5 * ((u - m) / s) ** 2) - 1.0

    def cue(self, sensed, gain=None):
        """Food sense features of a sensed field, weighted into the hidden layer."""
        U = np.fft.irfft2(np.fft.rfft2(sensed)[None] * self.c["khat"], s=sensed.shape)
        Ff = np.concatenate([U, self._bell(U) - self._bell(np.zeros_like(U))])
        gain = self.cfg["food_sense"] if gain is None else gain
        return gain * np.tensordot(self.c["p_W1f"].T, Ff, axes=1)

    def map_cue(self, M0, off):
        key = (digest(M0), off)
        if key not in self._cues:
            if len(self._cues) >= 24:
                self._cues.clear()
            self._cues[key] = self.cue(shifted(M0, off))
        return self._cues[key]

    def step(self, A, G, F, cue):
        """One world step. Returns A, G, F, eaten, decayed."""
        c, cfg, food = self.c, self.cfg, self.food
        n = cfg["channels"]
        U = np.fft.irfft2(np.fft.rfft2(A)[c["ksrc"]] * c["khat"], s=F.shape)
        X = np.concatenate([U, self._bell(U), A, np.zeros((1,) + F.shape)])
        pre = np.tensordot(c["p_W1"].T, X, axes=1) + c["p_b1"][:, None, None] + cue
        film_gain = 1.0 + np.tensordot(c["p_Wg1"].T, G, axes=1)
        film_bias = np.tensordot(c["p_Wg2"].T, G, axes=1)
        h = np.tanh(pre * film_gain + film_bias)
        out = np.tensordot(c["p_W2"].T, h, axes=1) + c["p_b2"][:, None, None]
        E = cfg["e_scale"] * np.tanh(out[:n])
        speed = cfg["gain_max"] / (1.0 + np.exp(-out[n:2 * n]))
        theta = cfg["theta_max"] * np.tanh(out[2 * n:])

        gEy, gEx = _grad(E)
        ct, st = np.cos(theta), np.sin(theta)
        gAy, gAx = _grad(A.sum(axis=0))
        gFy, gFx = _grad(self._foreign(A, G))
        vy = speed * (ct * gEy - st * gEx) - cfg["alpha"] * gAy - cfg["repulsion_kappa"] * gFy
        vx = speed * (st * gEy + ct * gEx) - cfg["alpha"] * gAx - cfg["repulsion_kappa"] * gFx
        dy, dx = cfg["dt"] * vy, cfg["dt"] * vx
        mag = np.sqrt(dy ** 2 + dx ** 2) + 1e-12
        scale = cfg["max_step"] * np.tanh(mag / cfg["max_step"]) / mag
        dy, dx = dy * scale, dx * scale

        # Each channel moves with its own flow and carries the local genome with its mass.
        # The genome that arrives in a cell is the mass weighted mean over all channels.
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

        U = F * (1.0 - np.exp(-food["uptake"] * den))
        U = U * den ** 2 / (den ** 2 + food["threshold"] ** 2)
        frac = np.where(den > 0.0, A_new / np.where(den > 0.0, den, 1.0), 0.0)
        got = U[None] * frac
        loss = food["decay"] * A_new
        A_out = A_new - loss + got
        F = F + loss.sum(axis=0) - got.sum(axis=0)
        lap = (np.roll(F, 1, 0) + np.roll(F, -1, 0) + np.roll(F, 1, 1) + np.roll(F, -1, 1) - 4.0 * F)
        F = F + food["diffusion"] * lap
        return A_out, G_new, F, float(got.sum()), float(loss.sum())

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

    def run(self, state, M0, senses):
        """Advance once per entry of senses: an (dy, dx) map shift, or None for live food."""
        A, G, F = state
        for off in senses:
            cue = self.cue(F) if off is None else self.map_cue(M0, off)
            A, G, F, _, _ = self.step(A, G, F, cue)
        return A, G, F


def senses(copy, first, last, plan):
    """What a copy senses on steps first..last."""
    if copy == "food":
        return [None] * (last - first + 1)
    return [offset(copy, s, plan) for s in range(first, last + 1)]
