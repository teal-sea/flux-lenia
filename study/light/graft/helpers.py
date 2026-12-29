"""Graft lane: case definitions, gate selection, metrics and verdict logic.

Pure NumPy + stdlib only (no JAX, no SciPy, no PIL) so the exact same code
runs inside the JAX workers, inside the offline scorer, and in the local
tests. The lane question (SPEC.md, question 3): how small a light-responsive
region steers an otherwise blind SYNTH_001? The intervention is a *gate on
the local light input* whose field is transported with the mass - never a
genome transplant.

Single source of truth for the frozen protocol constants; PROTOCOL.md is the
human-readable rendering of what is encoded here.
"""

from __future__ import annotations

import hashlib
import json
import math
from dataclasses import dataclass, asdict
from pathlib import Path

import numpy as np

# ---------------------------------------------------------------------------
# Frozen protocol constants
# ---------------------------------------------------------------------------

ROOT = Path(__file__).resolve().parents[3]
GENOME_REL = "study/light/inputs/SPECIES_901_SYNTH001_genome.json"
ROSTER_REL = "study/light/inputs/roster.json"
ENGINE_NF_REL = "engine/neural_field.py"
ENGINE_NO_REL = "engine/novelty_oracle.py"

# SHA256 pins from study/light/SPEC.md (immutable inputs).
PINNED_SHA = {
    GENOME_REL: "b9f727129f10419652352e8028ebf30f13340bbef32f6877c3bffa2f30a55e5e",
    ROSTER_REL: "e70046b90eb13cfd948b8f3dcbf59f2bbfabdac5bc0ff19c3c51364d9e04b36f",
}

DOSES = (0.01, 0.02, 0.05, 0.10, 0.20, 0.40)
LAYOUTS = ("core", "edge", "dispersed")
PLACEMENTS = {"pN": (0.20, 0.50), "pS": (0.80, 0.50), "pW": (0.50, 0.20)}

LIGHT_SIGMA = 26.0    # World.set_light defaults = the established static-lamp assay
LIGHT_AMP = 1.0

# Modes: settle (dark) then assay, all arms from one identical settled state.
MODES = {
    "smoke": dict(settle=120, assay=200, sample_every=20, frame_every=50),
    "screen": dict(settle=360, assay=400, sample_every=20, frame_every=100),
}

SPAWN_SEED = 101          # from the SYNTH001 genome JSON ("seed")
SPAWN_RADIUS = 20.0       # from the SYNTH001 genome JSON
SPAWN_PEAK = 1.2          # from the SYNTH001 genome JSON
DISPERSED_SEED = 20261229
TAG_SEED = 777

BENCHMARK = 0.05          # established per-lamp fractional distance reduction
MASS_TOL = 1e-6           # relative mass drift bound (float64 transport)
DYE_TOL = 1e-9            # relative gated-mass (dye) conservation bound
IDENTITY_ATOL = 1e-12      # 0% == dark / 100% == native control tolerance
FRAME_MASS_RTOL = 2e-2    # float16 frame vs recorded mass
COHESION_MAX_RATIO = 1.5  # blind-mass RMS radius growth bound (anti-spreading)
MIN_CONCENTRATION = 6.0   # engine viability gate value (anti-spreading)
MAX_OCCUPANCY = 0.45      # engine viability gate value
MIN_SPEED = 0.02          # engine activity gate, cells/frame (dense body)
LIVE_FRAC = 0.02          # live-cell threshold, engine mutation_brush value
BLOB_REL_THR = 0.08       # engine extract_blobs default rel_threshold
BLOB_MIN_AREA = 12        # engine extract_blobs default min_area
MIXED_GATE_LO, MIXED_GATE_HI = 0.1, 0.9
EPS = 1e-12

DOSE_TAG = {0.0: "d000", 0.01: "d001", 0.02: "d002", 0.05: "d005",
            0.10: "d010", 0.20: "d020", 0.40: "d040", 1.0: "d100"}

# Every (dose, layout) selection the paired dark transports as tracers.
DOSE_LAYOUT_ROWS = [(d, lay) for d in DOSES for lay in LAYOUTS]


# ---------------------------------------------------------------------------
# Case definitions
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class Case:
    case_id: str
    kind: str            # dose | zero | full | dark | native | sham | frozen | nodir | paireddark
    dose: float
    layout: str          # "none" where meaningless
    placement: str | None
    light: str           # lamp | uniform | dark
    gate_mode: str       # graft | zero | none
    transport_gate: bool

    def to_dict(self) -> dict:
        return asdict(self)

    def arm_path(self) -> str:
        """Which compiled pipeline executes the arm.

        "native": the engine's own nf.step, with the gated light field
        precomputed — 0% (light 0) and 100% (light = lamp) are EXACTLY the
        dark and native conditions, so their identities hold by construction.
        "gate": the composed pipeline transporting gate/tag/dye rows with
        the mass (partial doses, sham, frozen, no-direction, paired dark).
        """
        if self.kind in ("dark", "native", "zero", "full"):
            return "native"
        return "gate"


def _dose_case(dose: float, layout: str, placement: str) -> Case:
    tag = DOSE_TAG[dose]
    return Case(f"{tag}_{layout}_{placement}", "dose", dose, layout,
                placement, "lamp", "graft", True)


def build_cases(mode: str) -> list[Case]:
    """The frozen arm list. Smoke is a short rehearsal of every mechanism;
    screen is the compact full design."""
    if mode == "screen":
        cases: list[Case] = []
        for p in PLACEMENTS:
            cases.append(Case(f"d000_{p}", "zero", 0.0, "none", p, "lamp",
                              "zero", True))
            cases.append(Case(f"d100_{p}", "full", 1.0, "none", p, "lamp",
                              "graft", True))
            for d in DOSES:
                for lay in LAYOUTS:
                    cases.append(_dose_case(d, lay, p))
        cases.append(Case("dark", "dark", 0.0, "none", None, "dark", "none",
                          False))
        for p in PLACEMENTS:
            cases.append(Case(f"native_{p}", "native", 0.0, "none", p, "lamp",
                              "none", False))
        cases.append(Case("sham_d020_core_pN", "sham", 0.20, "core", "pN",
                          "lamp", "zero", True))
        cases.append(Case("frozen_d020_core_pN", "frozen", 0.20, "core", "pN",
                          "lamp", "graft", False))
        cases.append(Case("nodir_d020_core", "nodir", 0.20, "core", None,
                          "uniform", "graft", True))
        cases.append(Case("nodir_d100", "nodir", 1.0, "none", None, "uniform",
                          "graft", True))
        # One compact paired dark: every (dose, layout) selection transported
        # as a passive tracer under the exact per-channel advection, lamp
        # off. Yields the matched blind-control displacement of BOTH the
        # would-be graft material and the corresponding host material.
        cases.append(Case("paireddark", "paireddark", 0.0, "all", None,
                          "dark", "none", True))
        return cases
    if mode == "smoke":
        return [
            Case("d000_pN", "zero", 0.0, "none", "pN", "lamp", "zero", True),
            Case("d100_pN", "full", 1.0, "none", "pN", "lamp", "graft", True),
            _dose_case(0.10, "core", "pN"),
            _dose_case(0.10, "edge", "pN"),
            _dose_case(0.10, "dispersed", "pN"),
            _dose_case(0.20, "core", "pS"),
            Case("sham_d020_core_pN", "sham", 0.20, "core", "pN", "lamp",
                 "zero", True),
            Case("frozen_d020_core_pN", "frozen", 0.20, "core", "pN", "lamp",
                 "graft", False),
            Case("nodir_d020_core", "nodir", 0.20, "core", None, "uniform",
                 "graft", True),
            Case("dark", "dark", 0.0, "none", None, "dark", "none", False),
            Case("native_pN", "native", 0.0, "none", "pN", "lamp", "none",
                 False),
            Case("paireddark", "paireddark", 0.0, "all", None, "dark",
                 "none", True),
        ]
    raise ValueError(f"unknown mode {mode!r}")


def expected_ids(mode: str) -> list[str]:
    return sorted(c.case_id for c in build_cases(mode))


def build_manifest(mode: str, digests: dict) -> dict:
    """The run manifest (also used by the tests to fabricate scorer input)."""
    return dict(
        mode=mode, params=MODES[mode],
        expected_case_ids=expected_ids(mode),
        input_digests=digests, pinned_sha=PINNED_SHA,
        spawn=dict(seed=SPAWN_SEED, radius=SPAWN_RADIUS, peak=SPAWN_PEAK,
                   genome="zeros"),
        placements={k: list(v) for k, v in PLACEMENTS.items()},
        light=dict(sigma=LIGHT_SIGMA, amp=LIGHT_AMP),
        seeds=dict(dispersed=DISPERSED_SEED, tag=TAG_SEED),
        tolerances=dict(mass=MASS_TOL, dye=DYE_TOL,
                        identity_atol=IDENTITY_ATOL),
        benchmark=BENCHMARK, root=str(ROOT),
    )


# ---------------------------------------------------------------------------
# Digests and IO
# ---------------------------------------------------------------------------

def sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def sha256_file(path: Path) -> str:
    return sha256_bytes(Path(path).read_bytes())


def array_digest(a: np.ndarray) -> str:
    a = np.ascontiguousarray(np.asarray(a, dtype=np.float64))
    return sha256_bytes(a.tobytes())


def input_digests(root: Path = ROOT) -> dict:
    """Digests of the immutable inputs + engine files actually used."""
    out = {}
    for rel in (GENOME_REL, ROSTER_REL, ENGINE_NF_REL, ENGINE_NO_REL):
        p = Path(root) / rel
        out[rel] = sha256_file(p) if p.exists() else None
    return out


def check_pinned_inputs(digests: dict) -> list[str]:
    """Return list of mismatches against the SPEC-pinned SHA256 (empty = ok)."""
    bad = []
    for rel, pinned in PINNED_SHA.items():
        got = digests.get(rel)
        if got is None:
            bad.append(f"{rel}: missing")
        elif got != pinned:
            bad.append(f"{rel}: {got} != pinned {pinned}")
    return bad


def dump_json(path: Path, obj) -> None:
    with open(path, "w") as f:
        json.dump(obj, f, indent=1, allow_nan=False)


def progress_line(out_dir: Path, payload: dict) -> None:
    """Append one flushed progress record (multi-process safe: single O_APPEND
    write of one line)."""
    line = json.dumps(payload, allow_nan=False) + "\n"
    fd = os_open(out_dir / "progress.jsonl")
    import os as _os
    _os.write(fd, line.encode())
    _os.close(fd)


def os_open(path: Path):
    import os as _os
    return _os.open(str(path), _os.O_WRONLY | _os.O_APPEND | _os.O_CREAT,
                    0o644)


# ---------------------------------------------------------------------------
# Light field (formula identical to engine.World.set_light; kept here so the
# offline scorer can verify it without JAX)
# ---------------------------------------------------------------------------

def lamp_field(size: int, cy: float, cx: float,
               sigma: float = LIGHT_SIGMA, amp: float = LIGHT_AMP) -> np.ndarray:
    yy, xx = np.meshgrid(np.arange(size), np.arange(size), indexing="ij")
    dy = ((yy - cy + size / 2) % size) - size / 2
    dx = ((xx - cx + size / 2) % size) - size / 2
    return amp * np.exp(-(dy ** 2 + dx ** 2) / (2 * sigma ** 2))


def uniform_level(size: int, fy: float = 0.20, fx: float = 0.50) -> float:
    """Spatial mean of the pN lamp field: the no-direction control intensity."""
    return float(lamp_field(size, fy * size, fx * size).mean())


# ---------------------------------------------------------------------------
# Gate region selection: a fraction of ACTUAL mass, three layouts
# ---------------------------------------------------------------------------

def select_region(tot: np.ndarray, dose: float, layout: str,
                  seed: int = DISPERSED_SEED) -> tuple[np.ndarray, dict]:
    """Gate field covering exactly `dose` of the TOTAL mass.

    Ordering is computed within live cells first (engine mutation_brush
    threshold, tot > 2% of peak): core = nearest the live-mass circular
    centroid, edge = farthest, dispersed = seeded shuffle; tail cells (if
    the target exceeds the live mass, not reached by the protocol doses)
    follow in the same order. The last selected cell is PARTIAL with an
    attenuated gate value w = (target - mass_before) / cell_mass, so the
    gated mass hits dose * total_mass exactly and the achieved fraction is
    reported truthfully. dose=0 -> empty gate (dark identity); dose=1 ->
    all-ones gate on every cell (native identity); an empty field yields an
    empty gate with no NaN.
    """
    tot = np.asarray(tot, dtype=np.float64)
    gate = np.zeros_like(tot)
    peak = float(tot.max()) if tot.size else 0.0
    M = float(tot.sum())
    if peak <= 0.0 or M <= 0.0 or dose <= 0.0:
        return gate, dict(n_cells=0, gated_mass=0.0, total_mass=M,
                          live_mass=0.0, target_mass=0.0, achieved_frac=0.0,
                          partial_weight=0.0)
    live = tot > LIVE_FRAC * peak
    m_live = float(tot[live].sum())
    if dose >= 1.0:
        # 100% of actual mass: gate every cell (vacuum included) so the
        # light input equals the native lamp field everywhere and the run is
        # bit-identical to the intact/native control.
        gate = np.ones_like(tot)
        return gate, dict(n_cells=int(live.sum()), gated_mass=M,
                          total_mass=M, live_mass=m_live, target_mass=M,
                          achieved_frac=1.0, partial_weight=0.0)

    target = dose * M

    def order_cells(ys, xs):
        if layout == "core":
            cy, cx = circular_centroid(tot * live)
            d = torus_dist_vec(ys, xs, cy, cx, tot.shape[0])
            return np.argsort(d, kind="stable")
        if layout == "edge":
            cy, cx = circular_centroid(tot * live)
            d = torus_dist_vec(ys, xs, cy, cx, tot.shape[0])
            return np.argsort(-d, kind="stable")
        if layout == "dispersed":
            return np.random.default_rng(seed).permutation(len(ys))
        raise ValueError(f"unknown layout {layout!r}")

    ys, xs = np.nonzero(live)
    order = order_cells(ys, xs)
    # Tail (sub-threshold) cells only matter if the target exceeds the live
    # mass; protocol doses (<= 40%) never reach them, but handle it anyway.
    if m_live < target:
        tail = (tot > 0.0) & ~live
        if tail.any():
            ty, tx = np.nonzero(tail)
            torder = order_cells(ty, tx)
            n_live = len(ys)
            ys = np.concatenate([ys, ty])
            xs = np.concatenate([xs, tx])
            order = np.concatenate([order, n_live + torder])

    sel_y = ys[order]
    sel_x = xs[order]
    cell_mass = tot[sel_y, sel_x]
    cum = np.cumsum(cell_mass)
    k_full = int(np.searchsorted(cum, target, side="left"))
    k_full = min(k_full, len(sel_y))
    gate[sel_y[:k_full], sel_x[:k_full]] = 1.0
    w = 0.0
    if k_full < len(sel_y):
        prev = float(cum[k_full - 1]) if k_full > 0 else 0.0
        w = float((target - prev) / cell_mass[k_full])
        if w > 0.0:
            gate[sel_y[k_full], sel_x[k_full]] = w
    gated = float((tot * gate).sum())
    return gate, dict(
        n_cells=int(k_full) + (1 if w > 0.0 else 0),
        gated_mass=gated, total_mass=M, live_mass=m_live,
        target_mass=target, achieved_frac=float(gated / M),
        partial_weight=w)


def tag_field(tot: np.ndarray, seed: int = TAG_SEED) -> np.ndarray:
    """Neutral label dye on live cells only: rides with the mass, never enters
    the dynamics (label invariance)."""
    tot = np.asarray(tot, dtype=np.float64)
    rng = np.random.default_rng(seed)
    tag = rng.uniform(0.0, 1.0, size=tot.shape)
    peak = float(tot.max()) if tot.size else 0.0
    if peak <= 0.0:
        return np.zeros_like(tot)
    tag[tot <= LIVE_FRAC * peak] = 0.0
    return tag


# ---------------------------------------------------------------------------
# Toroidal geometry (ports of engine.novelty_oracle's math)
# ---------------------------------------------------------------------------

def wrap_delta(a: float, b: float, n: int) -> float:
    return ((a - b + n / 2) % n) - n / 2


def torus_dist(y0: float, x0: float, y1: float, x1: float, n: int) -> float:
    return float(np.hypot(wrap_delta(y0, y1, n), wrap_delta(x0, x1, n)))


def torus_dist_vec(ys, xs, cy, cx, n) -> np.ndarray:
    dy = ((ys - cy + n / 2) % n) - n / 2
    dx = ((xs - cx + n / 2) % n) - n / 2
    return np.hypot(dy, dx)


def circular_centroid(w: np.ndarray):
    """Circular (torus-aware) centre of mass; None if the weight is empty.
    Same math as engine.novelty_oracle._circular_centroid."""
    w = np.asarray(w, dtype=np.float64)
    n = w.shape[0]
    m = float(w.sum())
    if m <= 0.0:
        return None
    ang = 2 * np.pi * np.arange(n) / n
    cos, sin = np.cos(ang), np.sin(ang)

    def circ(profile):
        a = float(np.sum(profile * cos) / m)
        b = float(np.sum(profile * sin) / m)
        return float((np.arctan2(b, a) % (2 * np.pi)) * n / (2 * np.pi))

    return (circ(w.sum(axis=1)), circ(w.sum(axis=0)))


def approach(d0: float, d1: float) -> float:
    """Established fractional distance reduction toward a static lamp."""
    if d0 is None or d1 is None:
        return None
    return float((d0 - d1) / (d0 + 1e-9))


def rms_radius(tot: np.ndarray, cent) -> float | None:
    """Mass-weighted RMS toroidal distance to the centroid: internal
    cohesion. Grows when mass spreads, not when a body locomotes."""
    if cent is None:
        return None
    tot = np.asarray(tot, dtype=np.float64)
    n = tot.shape[0]
    yy, xx = np.meshgrid(np.arange(n), np.arange(n), indexing="ij")
    dy = ((yy - cent[0] + n / 2) % n) - n / 2
    dx = ((xx - cent[1] + n / 2) % n) - n / 2
    m = float(tot.sum())
    if m <= 0.0:
        return None
    return float(math.sqrt(float((tot * (dy ** 2 + dx ** 2)).sum()) / m))


def label_periodic(mask: np.ndarray) -> tuple[np.ndarray, int]:
    """4-connected components on a torus, pure NumPy. The mask is padded with
    its own wrap so components joined across a seam get one label; the
    interior of the padded labeling is returned. Mirrors
    engine.novelty_oracle._label_periodic semantics (single code path, no
    SciPy dependency)."""
    mask = np.asarray(mask, dtype=bool)
    if not mask.any():
        return np.zeros(mask.shape, np.int32), 0
    H, W = mask.shape
    pad = np.zeros((H + 2, W + 2), dtype=bool)
    pad[1:-1, 1:-1] = mask
    pad[0, 1:-1] = mask[-1, :]
    pad[-1, 1:-1] = mask[0, :]
    pad[1:-1, 0] = mask[:, -1]
    pad[1:-1, -1] = mask[:, 0]
    lab = np.zeros(pad.shape, np.int32)
    cur = 0
    ys, xs = np.nonzero(pad)
    for y, x in zip(ys, xs):
        if lab[y, x]:
            continue
        cur += 1
        lab[y, x] = cur
        frontier = lab == cur
        while True:
            grow = frontier.copy()
            grow |= np.roll(grow, 1, 0) | np.roll(grow, -1, 0)
            grow |= np.roll(grow, 1, 1) | np.roll(grow, -1, 1)
            grow &= pad & (lab == 0)
            if not grow.any():
                break
            lab[grow] = cur
            frontier = grow
    return lab[1:-1, 1:-1].copy(), cur


# ---------------------------------------------------------------------------
# Per-sample metrics
# ---------------------------------------------------------------------------

def sample_metrics(A: np.ndarray, gate: np.ndarray | None, lamp_pos) -> dict:
    """One sample's bookkeeping. `gate` is the transported local gated-mass
    fraction (None for native/dark arms: no graft exists). All non-applicable
    values are None; no NaN is ever emitted."""
    tot = np.asarray(A, dtype=np.float64)
    if tot.ndim == 3:
        tot = tot.sum(axis=0)
    n = tot.shape[0]
    mass = float(tot.sum())
    peak = float(tot.max()) if tot.size else 0.0

    gated = float((tot * gate).sum()) if gate is not None else 0.0
    blind = mass - gated
    gw = tot * gate if gate is not None else np.zeros_like(tot)
    bw = tot - gw

    cent_t = circular_centroid(tot)
    cent_b = circular_centroid(bw) if blind > EPS else None
    cent_g = circular_centroid(gw) if gated > EPS else None

    d = lambda c: (torus_dist(c[0], c[1], lamp_pos[0], lamp_pos[1], n)
                   if (lamp_pos is not None and c is not None) else None)

    # Blobs (dense tissue) with gated/blind attribution.
    n_blobs, main, mixed_cells, contact = 0, None, 0, None
    if peak > 0.0:
        mask = tot > BLOB_REL_THR * peak
        lab, nlab = label_periodic(mask)
        masses = []
        for i in range(1, nlab + 1):
            m = lab == i
            area = int(m.sum())
            if area < BLOB_MIN_AREA:
                continue
            bmass = float(tot[m].sum())
            gmass = float(gw[m].sum())
            masses.append((bmass, i, m, gmass))
        n_blobs = len(masses)
        if masses:
            masses.sort(key=lambda t: -t[0])
            bmass, _, m, gmass = masses[0]
            main = dict(
                mass=bmass,
                centroid=circular_centroid(tot * m),
                area=int(m.sum()),
                gated_frac=float(gmass / (bmass + 1e-12)),
            )
            for bmass_i, _, m_i, gmass_i in masses:
                bm_i = bmass_i - gmass_i
                if (gmass_i >= 0.05 * bmass_i and bm_i >= 0.05 * bmass_i
                        and bmass_i > 1e-9):
                    contact = True
            if contact is None:
                contact = False
        if gate is not None:
            live = tot > LIVE_FRAC * peak
            frac = np.where(live, gate, 0.0)
            mixed_cells = int(np.count_nonzero(
                live & (frac > MIXED_GATE_LO) & (frac < MIXED_GATE_HI)))
            if gated > EPS and blind > EPS:
                contact = bool(contact or mixed_cells > 0)

    return dict(
        mass=mass,
        gated_mass=gated,
        blind_mass=blind,
        cent_total=None if cent_t is None else [float(cent_t[0]), float(cent_t[1])],
        cent_blind=None if cent_b is None else [float(cent_b[0]), float(cent_b[1])],
        cent_gated=None if cent_g is None else [float(cent_g[0]), float(cent_g[1])],
        d_lamp_total=d(cent_t),
        d_lamp_blind=d(cent_b),
        d_lamp_gated=d(cent_g),
        rms_total=rms_radius(tot, cent_t),
        rms_blind=rms_radius(bw, cent_b) if cent_b is not None else None,
        n_blobs=n_blobs,
        main_blob=main,
        mixed_cells=mixed_cells,
        contact=contact,
        concentration=float(peak / (tot.mean() + 1e-12)) if peak > 0 else 0.0,
        occupancy=float((tot > BLOB_REL_THR * peak).mean()) if peak > 0 else 0.0,
    )


# ---------------------------------------------------------------------------
# Per-case derived quantities (scorer side)
# ---------------------------------------------------------------------------

def _path_length(points, n) -> float:
    if not points or len(points) < 2:
        return 0.0
    L = 0.0
    for a, b in zip(points[:-1], points[1:]):
        L += torus_dist(a[0], a[1], b[0], b[1], n)
    return float(L)


def case_derived(rec: dict) -> dict:
    """Approach fractions, cohesion, detachment/spread flags and motion for
    one case record. Safe at 100% dose (no blind host: falls back to the
    dense body / total centroid)."""
    ts = rec["timeseries"]
    n = rec["size"]
    lampp = rec.get("lamp_pos")

    def dists(key):
        out = []
        for s in ts:
            if lampp is None:
                out.append(None)
            else:
                c = s.get(key)
                out.append(None if c is None else torus_dist(
                    c[0], c[1], lampp[0], lampp[1], n))
        return out

    d_tot = dists("cent_total")
    d_bld = dists("cent_blind")
    main = [s.get("main_blob") for s in ts]
    d_dense = [None if (m is None or lampp is None) else torus_dist(
        m["centroid"][0], m["centroid"][1], lampp[0], lampp[1], n)
        for m in main]

    first, last = ts[0], ts[-1]
    nsteps = rec["assay_steps"]
    blind_mass = last["blind_mass"]
    has_blind = blind_mass > 1e-9 * max(first["mass"], 1e-12)

    key_blind = "cent_blind" if has_blind else None
    pts_blind = [s["cent_blind"] for s in ts if s["cent_blind"] is not None] \
        if has_blind else []
    main_pts = [m["centroid"] for m in main if m is not None and m["centroid"]]

    steer_key = "blind" if has_blind else "dense"
    app_blind = approach(d_bld[0], d_bld[-1]) if has_blind else None
    app_dense = approach(d_dense[0], d_dense[-1])
    app_total = approach(d_tot[0], d_tot[-1]) if d_tot[0] is not None else None

    rms0 = first["rms_blind"] if has_blind else first["rms_total"]
    rmsT = last["rms_blind"] if has_blind else last["rms_total"]
    cohesion_ratio = (rmsT / rms0) if (rms0 and rms0 > 0) else None

    dense_path = _path_length(main_pts, n)
    speed = dense_path / max(nsteps, 1)

    detached = None
    if has_blind and last["gated_mass"] > 1e-9 * first["mass"]:
        detached = not bool(last["contact"])

    spread = False
    if cohesion_ratio is not None and cohesion_ratio > COHESION_MAX_RATIO:
        spread = True
    if last["concentration"] < MIN_CONCENTRATION:
        spread = True
    if last["occupancy"] > MAX_OCCUPANCY:
        spread = True

    return dict(
        steer_key=steer_key,
        approach_blind=app_blind,
        approach_dense=app_dense,
        approach_total=app_total,
        steer=app_blind if has_blind else app_dense,
        blind_disp=[wrap_delta(pts_blind[-1][0], pts_blind[0][0], n),
                    wrap_delta(pts_blind[-1][1], pts_blind[0][1], n)]
        if len(pts_blind) >= 2 else None,
        blind_net=(torus_dist(pts_blind[0][0], pts_blind[0][1],
                              pts_blind[-1][0], pts_blind[-1][1], n)
                   if len(pts_blind) >= 2 else None),
        blind_path=_path_length(pts_blind, n),
        dense_path=dense_path,
        speed=float(speed),
        cohesion_ratio=cohesion_ratio,
        detached=detached,
        spread=bool(spread),
        n_samples=len(ts),
    )


# ---------------------------------------------------------------------------
# Dose-level verdicts
# ---------------------------------------------------------------------------

def paired_dark_host_displacements(rec: dict):
    """{(dose, layout): [dy, dx]} of the CORRESPONDING HOST material (the
    complement of the would-be graft selection) in the paired dark run.
    The paired dark transports every selection as a passive tracer with the
    exact per-channel advection; host centroids are computed directly from
    tot*(1-row) at sample time, so no phasor algebra is needed."""
    ts = rec["timeseries"]
    n = rec["size"]
    first, last = ts[0], ts[-1]
    out = {}
    for r0, rT in zip(first["dye_tracks"], last["dye_tracks"]):
        key = (r0["dose"], r0["layout"])
        if r0["host_cent"] is None or rT["host_cent"] is None:
            out[key] = None
            continue
        out[key] = [wrap_delta(rT["host_cent"][0], r0["host_cent"][0], n),
                    wrap_delta(rT["host_cent"][1], r0["host_cent"][1], n)]
    return out


def _toward(disp, u) -> float | None:
    if disp is None or u is None:
        return None
    return float(disp[0] * u[0] + disp[1] * u[1])


def dose_verdict(records: dict[str, dict], dose: float, layout: str,
                 dark_host_disp: dict | None = None) -> dict:
    """Steering established for (dose, layout) iff, for EVERY lamp placement,
    the blind host's fractional distance reduction exceeds the 0.05 benchmark
    AND the matched blind control's own drift toward that lamp, AND the
    original blind host's displacement toward the lamp beats the
    corresponding host material's displacement in the paired dark (selective
    contrast, not just the full body), with the graft still attached, no
    spreading, and real body motion. No monotonicity across doses."""
    tag = DOSE_TAG[dose]
    per = {}
    ok = True
    n = None
    for p, (fy, fx) in PLACEMENTS.items():
        rec = records.get(f"{tag}_{layout}_{p}")
        ctrl = records.get(f"d000_{p}")
        if rec is None or ctrl is None:
            ok = False
            per[p] = dict(status="missing")
            continue
        n = n or rec["size"]
        d = rec["derived"]
        c = ctrl["derived"]
        steer = d["steer"]
        c_steer = c["steer"]
        if steer is None or c_steer is None:
            ok = False
            per[p] = dict(status="no-lamp", steer=steer)
            continue
        # selective contrast: original blind host vs corresponding host
        # material in the paired blind control, projected toward this lamp
        b0 = next((s["cent_blind"] for s in rec["timeseries"]
                   if s["cent_blind"] is not None), None)
        sel_ok = None
        if b0 is not None and n is not None:
            ly, lx = fy * n, fx * n
            uy, ux = wrap_delta(ly, b0[0], n), wrap_delta(lx, b0[1], n)
            norm = math.hypot(uy, ux)
            u = (uy / norm, ux / norm) if norm > 1e-9 else None
            dd = _toward(d["blind_disp"], u)
            dk = None
            if dark_host_disp is not None:
                dk = _toward(dark_host_disp.get((dose, layout)), u)
            if dd is None or dk is None:
                sel_ok = False   # no paired dark: cannot establish
            else:
                sel_ok = dd > dk
        else:
            sel_ok = False
        beats_ctrl = steer > c_steer
        over_bench = steer > BENCHMARK
        detached = bool(d["detached"])
        spread = bool(d["spread"])
        active = d["speed"] > MIN_SPEED
        passed = beats_ctrl and over_bench and not detached and not spread \
            and active and bool(sel_ok)
        ok = ok and passed
        per[p] = dict(status="pass" if passed else "fail", steer=steer,
                      control=c_steer, beats_control=beats_ctrl,
                      over_benchmark=over_bench, selective_host_contrast=sel_ok,
                      detached=detached, spread=spread, speed=d["speed"])
    return dict(dose=dose, layout=layout, established=bool(ok), per=per)


def lane_verdicts(records: dict[str, dict]) -> dict:
    dark_host_disp = None
    pd = records.get("paireddark")
    if pd is not None:
        dark_host_disp = paired_dark_host_displacements(pd)
    out = [dose_verdict(records, d, lay, dark_host_disp)
           for d, lay in DOSE_LAYOUT_ROWS]
    # The 100% arm is the intact control, not a discovery arm: report its
    # native phototaxis level alongside.
    full = []
    for p in PLACEMENTS:
        rec = records.get(f"d100_{p}")
        nat = records.get(f"native_{p}")
        if rec and nat:
            full.append(dict(placement=p, approach=rec["derived"]["steer"],
                             native_approach=nat["derived"]["steer"]))
    return dict(dose_layouts=out, full_arm=full,
                smallest_steering_dose=min(
                    [v["dose"] for v in out if v["established"]],
                    default=None))
