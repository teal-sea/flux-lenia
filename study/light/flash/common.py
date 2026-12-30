"""Flash lane shared core: constants, case table, schedules, record I/O.

Pure NumPy + stdlib. Importing this module must never pull in JAX so the
offline scorer and the unit tests run on hosts without JAX.
"""

from __future__ import annotations

import hashlib
import json
import os
from dataclasses import dataclass

import numpy as np

# ---------------------------------------------------------------- immutable inputs
SYNTH001_PATH = os.path.join("study", "light", "inputs",
                             "SPECIES_901_SYNTH001_genome.json")
ROSTER_PATH = os.path.join("study", "light", "inputs", "roster.json")
ENGINE_PATH = os.path.join("engine", "neural_field.py")
SYNTH001_SHA256 = "b9f727129f10419652352e8028ebf30f13340bbef32f6877c3bffa2f30a55e5e"
ROSTER_SHA256 = "e70046b90eb13cfd948b8f3dcbf59f2bbfabdac5bc0ff19c3c51364d9e04b36f"


def sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for blk in iter(lambda: f.read(1 << 20), b""):
            h.update(blk)
    return h.hexdigest()


def digest_array(a: np.ndarray) -> str:
    return hashlib.sha256(np.ascontiguousarray(a).tobytes()).hexdigest()


# ---------------------------------------------------------------- design constants
AMP = 1.0            # uniform flash amplitude (identical in every flash arm)
FLASH_DUR = 8        # steps the uniform light is on
CHUNK = 16           # jitted scan chunk; ONE compiled rollout reused everywhere
SAMPLE_EVERY = 4     # series subsample stride (steps)
FRAME_EVERY = 32     # steps between saved frames
MEASURE_WINDOW = 64  # steps of the final window used for displacement/heading

STARTS = (
    # (id, spawn seed, cy, cx) -- repeated starts, all distinct
    ("S1", 101, 64.0, 64.0),
    ("S2", 202, 48.0, 80.0),
    ("S3", 303, 80.0, 48.0),
)
FLASH_TIMES = (32, 72, 112, 152, 192, 232, 272, 312)
SUSTAINED_FROM = 32

# pair dish: copy A runs alone PRE_T steps (dark) to a moving state, then copy
# B is dropped; both share one field from then on.
PAIR_PRE_T = 96
PAIR_HORIZON = 288
PAIR_FLASH = (32, 96, 160, 224)
PAIR_A = (44.0, 44.0)   # (cy, cx) of copy A
PAIR_B = (84.0, 84.0)   # (cy, cx) of copy B
PAIR_SEED_A = 101
PAIR_SEED_B = 202

# win / validity thresholds (frozen in PROTOCOL.md)
MIN_TURN_DEG = 10.0
MIN_DISP = 8.0          # cells, flash net displacement over the final window
DARK_DISP_FLOOR = 6.0   # cells, else the start is 'dark_immobile' and invalid
PHASE_SHIFT_TOL = 3.0   # cells RMSD under best time alignment
PHASE_SHIFT_RANGE = 16  # samples searched for the best alignment
SEP_DELTA = 8.0         # cells, pair convergence/divergence threshold vs dark
MASS_TOL = 1e-8         # relative mass / dye conservation tolerance
FISSION_THR = 0.05      # of frame max, live mask (engine convention)
FISSION_MIN_FRAC = 0.10  # a component with >=10% of frame mass counts
TURN_REPEATS = 2        # distinct starts needed for a discovery claim

HORIZON = 384           # total steps of a solitary case

# smoke: short realistic rehearsal of every mechanism
SMOKE_HORIZON = 128
SMOKE_FLASH = (16, 64)
SMOKE_SUSTAINED_FROM = 16
SMOKE_PAIR_PRE_T = 32
SMOKE_PAIR_HORIZON = 96
SMOKE_PAIR_FLASH = (32,)

SERIES_COLS = ("t", "mass", "dye0_m", "dye1_m", "rg0", "rg1",
              "cy0", "cx0", "cy1", "cx1")  # acc = unwrapped dye centroids
N_SERIES = len(SERIES_COLS)


# ---------------------------------------------------------------- case table
@dataclass(frozen=True)
class Case:
    case_id: str
    kind: str          # "solitary" | "pair"
    start_id: str
    arm: str           # dark | flash_tXXX | sustained | pair_dark | pair_flash_tXXX
    schedule: tuple    # (onset, dur) for flash arms; () otherwise
    horizon: int       # steps of the recorded phase (pair: shared phase only)
    seeds: dict
    positions: dict


def amp_schedule(horizon: int, arm: str, onset: int | None = None,
                 dur: int = FLASH_DUR) -> np.ndarray:
    """Per-step uniform light amplitude: identical pulses, timing alone differs."""
    amp = np.zeros(horizon, dtype=np.float64)
    if arm == "flash":
        amp[onset:onset + dur] = AMP
    elif arm == "sustained":
        amp[onset:] = AMP
    elif arm != "dark":
        raise ValueError(f"unknown arm {arm!r}")
    return amp


def case_table(mode: str) -> list[Case]:
    """Expected case ids and their exact interventions, in a fixed order."""
    cases: list[Case] = []
    if mode == "smoke":
        horizon, flashtimes, sus = SMOKE_HORIZON, SMOKE_FLASH, SMOKE_SUSTAINED_FROM
        pair_pre, pair_h, pair_flash = (SMOKE_PAIR_PRE_T, SMOKE_PAIR_HORIZON,
                                       SMOKE_PAIR_FLASH)
        starts = STARTS[:1]
    elif mode == "screen":
        horizon, flashtimes, sus = HORIZON, FLASH_TIMES, SUSTAINED_FROM
        pair_pre, pair_h, pair_flash = PAIR_PRE_T, PAIR_HORIZON, PAIR_FLASH
        starts = STARTS
    else:
        raise ValueError(f"unknown mode {mode!r}")

    for sid, seed, cy, cx in starts:
        base = dict(seed=int(seed), cy=cy, cx=cx)
        cases.append(Case(f"{sid}_dark", "solitary", sid, "dark", (),
                          horizon, base, {}))
        for t in flashtimes:
            cases.append(Case(f"{sid}_flash_t{t:03d}", "solitary", sid,
                              "flash", (t, FLASH_DUR), horizon, base, {}))
        cases.append(Case(f"{sid}_sustained", "solitary", sid, "sustained",
                          (sus, horizon - sus), horizon, base, {}))

    pbase = dict(seed_a=PAIR_SEED_A, seed_b=PAIR_SEED_B,
                 pre_t=pair_pre, pos_a=PAIR_A, pos_b=PAIR_B)
    cases.append(Case("PAIR_dark", "pair", "PAIR", "pair_dark", (),
                      pair_h, pbase, {}))
    for t in pair_flash:
        cases.append(Case(f"PAIR_flash_t{t:03d}", "pair", "PAIR",
                          "pair_flash", (t, FLASH_DUR), pair_h, pbase, {}))
    ids = [c.case_id for c in cases]
    assert len(ids) == len(set(ids))
    return cases


# ---------------------------------------------------------------- toroidal math
def wrap_half(x: np.ndarray, n: int = 128) -> np.ndarray:
    """Wrap to (-n/2, n/2]: signed toroidal coordinate difference."""
    return ((x + n // 2) % n) - n // 2


def toro_sep(c0: np.ndarray, c1: np.ndarray, n: int = 128) -> np.ndarray:
    """Toroidal distance between unwrapped accumulated positions."""
    dy = wrap_half(c0[..., 0] - c1[..., 0], n)
    dx = wrap_half(c0[..., 1] - c1[..., 1], n)
    return np.hypot(dy, dx)


def signed_angle_deg(v_dark: tuple, v_arm: tuple) -> float:
    """Signed turn (deg) from the dark heading to the arm heading."""
    ay, ax = float(v_dark[0]), float(v_dark[1])
    by, bx = float(v_arm[0]), float(v_arm[1])
    cross = ay * bx - ax * by
    dot = ay * by + ax * bx
    return float(np.degrees(np.arctan2(cross, dot)))


# ---------------------------------------------------------------- record I/O
def write_case(out_dir: str, case_id: str, meta: dict, series: np.ndarray,
               init: dict, frames: list[tuple[int, np.ndarray]]) -> None:
    """Atomically complete one case record. frames: (step, HxWx3 uint8)."""
    cdir = os.path.join(out_dir, case_id)
    os.makedirs(cdir, exist_ok=True)
    with open(os.path.join(cdir, "meta.json"), "w") as f:
        json.dump(meta, f, indent=1, sort_keys=True)
    np.savez_compressed(os.path.join(cdir, "series.npz"), series=series)
    np.savez_compressed(os.path.join(cdir, "init.npz"), **init)
    for step, img in frames:
        from PIL import Image
        Image.fromarray(img, mode="RGB").save(
            os.path.join(cdir, f"frame_{step:04d}.png"))
    with open(os.path.join(cdir, "DONE"), "w") as f:
        f.write("ok\n")


def read_case(out_dir: str, case_id: str) -> tuple[dict, np.ndarray, dict, list]:
    """Returns (meta, series, init, frames). Raises on any incompleteness."""
    cdir = os.path.join(out_dir, case_id)
    if not os.path.isfile(os.path.join(cdir, "DONE")):
        raise FileNotFoundError(f"{case_id}: missing DONE")
    with open(os.path.join(cdir, "meta.json")) as f:
        meta = json.load(f)
    z = np.load(os.path.join(cdir, "series.npz"))
    series = z["series"]
    if series.shape[1] != N_SERIES:
        raise ValueError(f"{case_id}: series has {series.shape[1]} cols")
    zi = np.load(os.path.join(cdir, "init.npz"))
    init = {k: zi[k] for k in zi.files}
    frames = []
    from PIL import Image
    for fn in sorted(os.listdir(cdir)):
        if fn.startswith("frame_") and fn.endswith(".png"):
            step = int(fn[6:10])
            frames.append((step, np.asarray(Image.open(
                os.path.join(cdir, fn)).convert("RGB"), dtype=np.uint8)))
    frames.sort()
    if not frames:
        raise FileNotFoundError(f"{case_id}: no frames")
    return meta, series, init, frames


def write_manifest(out_dir: str, mode: str, cases: list[Case], extra: dict) -> None:
    man = {
        "mode": mode,
        "expected_case_ids": [c.case_id for c in cases],
        "n_expected": len(cases),
        "flash_lane_version": 1,
        **extra,
    }
    with open(os.path.join(out_dir, "manifest.json"), "w") as f:
        json.dump(man, f, indent=1, sort_keys=True)


def read_manifest(out_dir: str) -> dict:
    with open(os.path.join(out_dir, "manifest.json")) as f:
        return json.load(f)
