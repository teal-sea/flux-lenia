"""Frozen protocol constants and case enumeration for the OSCILLIS two-founder
fusion and lamp-approach screen (study/light SPEC question 2).

Everything a run or a score needs to reconstruct the exact case list lives
here. No JAX, no engine imports: this module is importable on a bare
NumPy host and by the JAX-free scorer.

The five genome-vector pairs below are transcribed from the immutable inputs
and re-verified against those files at run and score time (see
``verify_vectors_against_roster``). If the roster on the guest differs from
the SHA256 pinned in SPEC, run and score both refuse.
"""
from __future__ import annotations

import hashlib
import json
import os
import zlib

VERSION = "fusion-protocol-1.0"

# --------------------------------------------------------------------------
# Immutable input digests (frozen from the worktree the lane was authored in)
# --------------------------------------------------------------------------
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
ROSTER_RELPATH = os.path.join("study", "light", "inputs", "roster.json")
OSCILLIS_RELPATH = os.path.join("outputs", "species", "SPECIES_001_OSCILLIS_genome.json")
ENGINE_RELPATHS = {
    "engine/neural_field.py": "4d4f45213c2e2ce7c34a9c132e6951d172cd2e884947d4ff95a2c783f1f945e1",
    "engine/nutrient.py": "c6496efaedc9c6d85f32b0b9ab85f6dc372f4988d43c6afa71cfa9d78ea7a87e",
    "engine/novelty_oracle.py": "2c76f16f6bdcfa214ed54244945f4a05e3821ab6bc40401516a09c1f3739b99b",
}
INPUT_SHA256 = {
    ROSTER_RELPATH: "e70046b90eb13cfd948b8f3dcbf59f2bbfabdac5bc0ff19c3c51364d9e04b36f",
    OSCILLIS_RELPATH: "c5f81ab67ae9b646e0d21f51684a42d94e1bbe8c73a97fbdc7b68e9acaa2f3cb",
}

# --------------------------------------------------------------------------
# Frozen world / assay constants
# --------------------------------------------------------------------------
SIZE = 128
SPAWN_RADIUS = 16.0          # from SPECIES_001 OSCILLIS json
SPAWN_PEAK = 0.9              # from SPECIES_001 OSCILLIS json
SPAWN_NOISE = 0.25            # engine World.spawn default

TAG_A = 1.0                   # neutral lineage tag, origin A (+1)
TAG_B = -1.0                  # neutral lineage tag, origin B (-1)

SOLO_POS = (64.0, 64.0)       # parent-alone body centre (y, x)
PAIR_POS = ((64.0, 44.0), (64.0, 84.0))   # two founders, 8-cell edge gap
FAR_POS = ((32.0, 32.0), (96.0, 96.0))    # non-contact placement

LAMPS = ((32.0, 64.0), (96.0, 64.0), (64.0, 16.0))  # N, S (N's reversal), W
LAMP_NAMES = ("N", "S", "W")
LAMP_SIGMA = 26.0             # engine World.set_light default
LAMP_AMP = 1.0

HORIZONS = {
    "smoke": {"dark": 60, "test": 100, "stride": 20},
    "screen": {"dark": 600, "test": 400, "stride": 100},
}

# Frozen decision thresholds. See PROTOCOL.md for the full rules.
APPROACH_BENCH = 0.05         # fractional distance reduction, per static lamp
DARK_MARGIN = 0.05             # lamp approach must beat matched dark by this
MIX_MIN = 0.10                 # dyadic mixed-mass fraction required at fork
INTER_MIN = 0.05               # intermediate-genome mass fraction required
CONTACT_TRACE = 0.005          # mixed_frac above this counts as contact onset
MOTION_MIN = 2.0               # cells of net motion per origin over dark phase
MASS_DRIFT_TOL = 1e-6          # relative total-mass drift invalidation
DYE_DRIFT_TOL = 1e-8           # relative per-channel dye (sum A_c*tag) drift
TAG_RANGE_TOL = 1e-6           # |tag| <= 1 + tol wherever mass is
LABEL_TOL = 1e-12               # label-swap max |delta A| (expected exactly 0)
FRAME_CENTROID_TOL = 0.5        # cells: frames-derived vs ts-derived centroid

# --------------------------------------------------------------------------
# Archived genome vectors (8-dim, from the immutable roster). Re-verified at
# run and score time against roster.json.
# --------------------------------------------------------------------------
LEADS_A = [-0.0753173828125, 0.0426025390625, -0.407470703125, -0.287109375,
           -0.5068359375, 0.284912109375, 0.11199951171875, -0.10321044921875]
LEADS_B = [-0.5087890625, -0.122314453125, 0.47119140625, -0.45361328125,
           0.70263671875, -0.82275390625, -0.2120361328125, 0.448486328125]
# world 85, seed 92034, shard 8, slot 1: candidates M/E/L of pairs ME, LM, LE
V_M = [0.4599609375, -0.625, 0.1923828125, 0.3447265625, 0.1448974609375,
       -0.31298828125, 0.5224609375, 0.35400390625]
V_E = [0.174560546875, -0.89013671875, 0.17431640625, -0.4072265625,
       -0.6484375, 0.330078125, -0.322021484375, 0.0924072265625]
V_L = [-0.20458984375, -0.02557373046875, -0.58447265625, -0.1373291015625,
       0.35107421875, 0.2216796875, 0.1663818359375, 0.154541015625]
FOUNDER_0 = [0.3856599175591058, 0.5086698886185373, -0.44937590136670913,
            0.5202608998003038, -0.10576737156944778, -0.23962299396965447,
            -0.06765506595651537, -0.2161669348759735]
FOUNDER_1 = [-0.06553946306938496, -0.019518489856607674, -0.10289009070732752,
             -0.6937933375449685, 0.36724672355683535, -0.08331267677860535,
             0.01891503296451092, 0.60101506204042]

# (pair id, genome A, genome B, description, primary pair?)
PAIRS = (
    ("leadsAB", LEADS_A, LEADS_B,
     "tournament leads A x B (two founders, roster leads panels A/B)", True),
    ("g0924ME", V_M, V_E,
     "roster game g0924 pair ME, world 85 seed 92034", False),
    ("g0926LM", V_L, V_M,
     "roster game g0926 pair LM, world 85 seed 92034", False),
    ("g0928LE", V_L, V_E,
     "roster game g0928 pair LE, world 85 seed 92034", False),
    ("founder01", FOUNDER_0, FOUNDER_1,
     "roster founders[0] x founders[1]", False),
)


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 16), b""):
            h.update(chunk)
    return h.hexdigest()


def verify_inputs(root=None):
    """Raise if any immutable input differs from the pinned digest, and check
    the transcribed vectors round-trip against the parsed roster."""
    root = root or ROOT
    problems = []
    for rel, want in INPUT_SHA256.items():
        got = sha256_file(os.path.join(root, rel))
        if got != want:
            problems.append(f"{rel}: sha256 {got} != pinned {want}")
    for rel, want in ENGINE_RELPATHS.items():
        got = sha256_file(os.path.join(root, rel))
        if got != want:
            problems.append(f"{rel}: sha256 {got} != pinned {want}")
    if problems:
        raise RuntimeError("immutable input mismatch:\n" + "\n".join(problems))
    verify_vectors_against_roster(os.path.join(root, ROSTER_RELPATH))


def verify_vectors_against_roster(roster_path):
    """Parse the roster and confirm every transcribed vector matches."""
    with open(roster_path) as f:
        r = json.load(f)
    def eq(a, b):
        return len(a) == len(b) and all(abs(x - y) < 1e-12 for x, y in zip(a, b))
    def chk(name, got, want):
        if not eq(got, want):
            raise RuntimeError(f"vector {name} does not match roster")
    chk("leads.A", r["leads"]["A"], LEADS_A)
    chk("leads.B", r["leads"]["B"], LEADS_B)
    chk("founders[0]", r["founders"][0], FOUNDER_0)
    chk("founders[1]", r["founders"][1], FOUNDER_1)
    games = {g["id"]: g for g in r["games"]}
    for gid, (a, b) in (("g0924", (V_M, V_E)), ("g0926", (V_L, V_M)), ("g0928", (V_L, V_E))):
        g = games.get(gid)
        if g is None or g.get("world") != 85 or g.get("seed") != 92034:
            raise RuntimeError(f"roster game {gid} missing or not world 85 seed 92034")
        chk(f"{gid}.candidate", g["candidate"], a)
        chk(f"{gid}.rival", g["rival"], b)


def channel_mix(pair_id):
    """Deterministic per-pair channel mix, shared by both bodies and by every
    arm of the pair (so controls differ only in genomes)."""
    rng = _rng(f"{pair_id}|channelmix")
    return rng.uniform(0.4, 1.0, size=3).tolist()


def _rng(tag):
    import numpy as np
    return np.random.default_rng(zlib.crc32(tag.encode("utf-8")) & 0xFFFFFFFF)


def world_seed(pair_id):
    return zlib.crc32(f"{pair_id}|world".encode("utf-8")) & 0xFFFFFFFF


def spawn_seed(pair_id, slot):
    return zlib.crc32(f"{pair_id}|{slot}|spawn".encode("utf-8")) & 0xFFFFFFFF


# --------------------------------------------------------------------------
# Case enumeration
# --------------------------------------------------------------------------
def _body(pair_id, pos, genome, tag, slot):
    return {
        "pos": list(pos),
        "genome": list(genome),
        "tag": tag,
        "slot": slot,
        "channel_mix": channel_mix(pair_id),
        "seed": spawn_seed(pair_id, slot),
    }


def build_cases(mode):
    """The complete frozen case list for a mode. Order: bases first, then
    forks/checks (which reference their parent base)."""
    if mode not in HORIZONS:
        raise ValueError(f"unknown mode {mode!r}")
    h = HORIZONS[mode]
    # Smoke is the primary pair only, with short horizons; the screen runs
    # every pair at full length. Arm coverage is identical.
    pairs = [p for p in PAIRS if p[4]] if mode == "smoke" else list(PAIRS)
    cases = []
    for pair_id, ga, gb, _desc, primary in pairs:
        # parent-alone arms
        for slot, genome in (("pA", ga), ("pB", gb)):
            base_id = f"{pair_id}.{slot}.base"
            cases.append({
                "id": base_id, "pair": pair_id, "arm": f"{slot}.base",
                "kind": "base", "parent": None, "lamp": None,
                "genomeA": list(ga), "genomeB": list(gb),
                "bodies": [_body(pair_id, SOLO_POS, genome, TAG_A, slot)],
                "steps": h["dark"], "stride": h["stride"], "phase": "dark",
            })
            for fork in ["dark"] + [f"lamp{k}" for k in range(len(LAMPS))]:
                cases.append({
                    "id": f"{pair_id}.{slot}.{fork}", "pair": pair_id,
                    "arm": f"{slot}.{fork}", "kind": "fork", "parent": base_id,
                    "lamp": fork[4:] if fork.startswith("lamp") else None,
                    "genomeA": list(ga), "genomeB": list(gb), "bodies": [],
                    "steps": h["test"], "stride": h["stride"], "phase": "test",
                })
        # two-founder contact arm with all controls
        base_id = f"{pair_id}.mix.base"
        cases.append({
            "id": base_id, "pair": pair_id, "arm": "mix.base",
            "kind": "base", "parent": None, "lamp": None,
            "genomeA": list(ga), "genomeB": list(gb),
            "bodies": [_body(pair_id, PAIR_POS[0], ga, TAG_A, "A"),
                       _body(pair_id, PAIR_POS[1], gb, TAG_B, "B")],
            "steps": h["dark"], "stride": h["stride"], "phase": "dark",
        })
        mix_forks = (["dark"] + [f"lamp{k}" for k in range(len(LAMPS))]
                     + [f"unif.lamp{k}" for k in range(len(LAMPS))]
                     + ["unif.dark"]
                     + [f"lin.lamp{k}" for k in range(len(LAMPS))]
                     + ["lin.dark"])
        for fork in mix_forks:
            cases.append({
                "id": f"{pair_id}.mix.{fork}", "pair": pair_id,
                "arm": f"mix.{fork}", "kind": "fork", "parent": base_id,
                "lamp": fork.split("lamp")[-1] if "lamp" in fork else None,
                "genomeA": list(ga), "genomeB": list(gb), "bodies": [],
                "steps": h["test"], "stride": h["stride"], "phase": "test",
            })
        # pure same-geometry controls (both bodies one parental genome) —
        # both parental genomes, for every pair
        for pure, genome in (("pureA", ga), ("pureB", gb)):
            base_id = f"{pair_id}.{pure}.base"
            cases.append({
                "id": base_id, "pair": pair_id, "arm": f"{pure}.base",
                "kind": "base", "parent": None, "lamp": None,
                "genomeA": list(ga), "genomeB": list(gb),
                "bodies": [_body(pair_id, PAIR_POS[0], genome, TAG_A, "A"),
                           _body(pair_id, PAIR_POS[1], genome, TAG_B, "B")],
                "steps": h["dark"], "stride": h["stride"], "phase": "dark",
            })
            for fork in ["dark"] + [f"lamp{k}" for k in range(len(LAMPS))]:
                cases.append({
                    "id": f"{pair_id}.{pure}.{fork}", "pair": pair_id,
                    "arm": f"{pure}.{fork}", "kind": "fork", "parent": base_id,
                    "lamp": fork[4:] if fork.startswith("lamp") else None,
                    "genomeA": list(ga), "genomeB": list(gb), "bodies": [],
                    "steps": h["test"], "stride": h["stride"], "phase": "test",
                })
        # non-contact negative (same vectors, far placement)
        base_id = f"{pair_id}.far.base"
        cases.append({
            "id": base_id, "pair": pair_id, "arm": "far.base",
            "kind": "base", "parent": None, "lamp": None,
            "genomeA": list(ga), "genomeB": list(gb),
            "bodies": [_body(pair_id, FAR_POS[0], ga, TAG_A, "A"),
                       _body(pair_id, FAR_POS[1], gb, TAG_B, "B")],
            "steps": h["dark"], "stride": h["stride"], "phase": "dark",
        })
        for fork in ["dark"] + [f"lamp{k}" for k in range(len(LAMPS))]:
            cases.append({
                "id": f"{pair_id}.far.{fork}", "pair": pair_id,
                "arm": f"far.{fork}", "kind": "fork", "parent": base_id,
                "lamp": fork[4:] if fork.startswith("lamp") else None,
                "genomeA": list(ga), "genomeB": list(gb), "bodies": [],
                "steps": h["test"], "stride": h["stride"], "phase": "test",
            })
        # plumbing validity checks on the primary pair only
        if primary:
            cases.append({
                "id": f"{pair_id}.labelswap", "pair": pair_id, "arm": "labelswap",
                "kind": "check", "parent": f"{pair_id}.mix.base", "lamp": None,
                "genomeA": list(ga), "genomeB": list(gb),
                "bodies": [_body(pair_id, PAIR_POS[0], ga, TAG_B, "A"),
                           _body(pair_id, PAIR_POS[1], gb, TAG_A, "B")],
                "steps": h["dark"], "stride": h["stride"], "phase": "dark",
            })
            cases.append({
                "id": f"{pair_id}.determinism", "pair": pair_id, "arm": "determinism",
                "kind": "check", "parent": f"{pair_id}.mix.base", "lamp": None,
                "genomeA": list(ga), "genomeB": list(gb),
                "bodies": [_body(pair_id, PAIR_POS[0], ga, TAG_A, "A"),
                           _body(pair_id, PAIR_POS[1], gb, TAG_B, "B")],
                "steps": h["dark"], "stride": h["stride"], "phase": "dark",
            })
    ids = [c["id"] for c in cases]
    if len(ids) != len(set(ids)):
        raise RuntimeError("duplicate case ids")
    by_id = {c["id"]: c for c in cases}
    for c in cases:
        if c["parent"] is not None and c["parent"] not in by_id:
            raise RuntimeError(f"case {c['id']} references unknown parent {c['parent']}")
    return cases


def constants_digest():
    """Stable digest of every frozen number/string the verdicts depend on."""
    blob = json.dumps({
        "version": VERSION, "size": SIZE, "spawn_radius": SPAWN_RADIUS,
        "spawn_peak": SPAWN_PEAK, "spawn_noise": SPAWN_NOISE,
        "tag_a": TAG_A, "tag_b": TAG_B, "solo_pos": SOLO_POS,
        "pair_pos": PAIR_POS, "far_pos": FAR_POS, "lamps": LAMPS,
        "lamp_sigma": LAMP_SIGMA, "lamp_amp": LAMP_AMP, "horizons": HORIZONS,
        "lamp_names": LAMP_NAMES,
        "thresholds": {k: v for k, v in globals().items()
                       if k.isupper() and isinstance(v, (int, float))},
        "pairs": [(p[0], p[1], p[2]) for p in PAIRS],
    }, sort_keys=True)
    return hashlib.sha256(blob.encode()).hexdigest()
