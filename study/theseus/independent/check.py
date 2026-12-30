"""Independent replay and ordered itinerary check of the material study runs.

    python -B study/theseus/independent/check.py --runs DIR --out RECEIPT
        [--manifest FILE] [--practice-start PATH_TO_99 --interval N]

Written from study/theseus/PROTOCOL.md and the shared array interface. Unlabelled
dynamics come from the published pure NumPy replay of the loop body map study,
and the anchor and rank rules from its rules module. Dye, masks, counters and
all counts are implemented here. Exit status 0 only if every requested arm of
every world is present, valid and agrees. A failed check halts at that arm,
leaves rows empty and records what differed.
"""
import argparse
import hashlib
import json
import math
import os
import sys
import tempfile
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
sys.path.append(str(ROOT / "study" / "loop_body_map" / "independent"))

import replay as R  # noqa: E402
import rules  # noqa: E402

SCHEMA = "theseus-independent-check/1"
ARMS = ("home", "cw", "ccw")
ORDERS = ("cw", "ccw")
FIELDS = ("P", "Q", "cw_P", "cw_Q", "ccw_P", "ccw_Q")
SEEDS = tuple(range(101, 111))
PRACTICE_SEED = 99
REAL_INTERVAL = 500
SIDE = 32
RADIUS = 8
SIZE = 128
# Disk offsets (row, column) from the starting centre at inspections 1..5.
DISKS = {"cw": ((-32, 0), (-32, 32), (0, 32), (0, 0), (0, 0)),
         "ccw": ((0, 32), (-32, 32), (-32, 0), (0, 0), (0, 0))}
# Tolerances fixed by the protocol.
TOL = 1e-8
NEGATIVE = -1e-10
BODY_FLOOR = 1e-4
LARGE = 0.01
# A control must be told apart by more than this.
DISCRIMINATE = 1e-9
# A recorded diagnostic or TV must match its recomputation from the saved state.
RECORD_TOL = 1e-9
VERSIONS = {"python": "3.14.10", "numpy": "2.5.5", "jax": "0.12.1"}

SIDECAR_KEYS = {"schema", "seed", "arm", "practice", "interval", "steps", "center",
                "start_sha256", "state_sha256", "map_sha256", "manifest_sha256",
                "npz_sha256", "python", "numpy", "jax", "cpu", "seconds",
                "steady_seconds"}
SERIES = ("tv", "drift", "residual", "minimum", "subset")


class Invalid(Exception):
    pass


def require(ok, message):
    if not ok:
        raise Invalid(message)


def layout():
    """Exact name -> (dtype, shape) of one run archive."""
    n = SIZE
    out = {"gate_t": ("int64", (5,)), "probe_t": ("int64", (5,)),
           "frame_t": ("int64", (41,)), "sample_t": ("int64", (161,)),
           "offsets": ("int64", (161, 2))}
    for p in ("gate", "probe"):
        out.update({f"{p}_A": ("float64", (5, 3, n, n)), f"{p}_G": ("float64", (5, 9, n, n)),
                    f"{p}_F": ("float64", (5, n, n)), f"{p}_DA": ("float64", (5, 6, 3, n, n)),
                    f"{p}_DF": ("float64", (5, 6, n, n))})
    out.update({k: ("float32", (41, n, n)) for k in ("body", "mark_body", "mark_food")})
    out.update({k: ("float64", (161,)) for k in SERIES})
    return out


def plan_of(interval):
    return R.Plan(300000, SIDE, interval, SIDE * interval, 4 * interval)


def offset(arm, step, interval):
    return tuple(int(v) for v in R.offset(arm, step, plan_of(interval)))


def centre_of(A):
    total = A.sum(axis=0)
    return tuple(int(v) for v in np.unravel_index(np.argmax(total), total.shape))


def disk(centre, shift=(0, 0), size=SIZE, radius=RADIUS):
    """Closed disk on the torus, shortest wrapped distances."""
    parts = []
    for c, s in zip(centre, shift):
        d = np.abs(np.arange(size) - (c + s) % size)
        parts.append(np.minimum(d, size - d))
    return parts[0][:, None] ** 2 + parts[1][None, :] ** 2 <= radius ** 2


def initial_labels(A, F, centre):
    """(DA[6,3,H,W], DF[6,H,W]). Both counters start as copies of P and Q."""
    m = disk(centre, size=F.shape[0])
    P, Q = np.where(m, A, 0.0), np.where(m, 0.0, A)
    DA = np.stack([P, Q] * 3)
    DF = np.stack([np.zeros_like(F), F.copy()] * 3)
    return DA, DF


def inspect(DA, DF, centre, k):
    """Apply inspection k (0..4): each counter keeps only its own target body disk."""
    DA, DF = DA.copy(), DF.copy()
    for i, order in enumerate(ORDERS, 1):
        keep = disk(centre, DISKS[order][k], size=DF.shape[-1])
        DA[2 * i:2 * i + 2] = np.where(keep, DA[2 * i:2 * i + 2], 0.0)
        DF[2 * i:2 * i + 2] = 0.0
    return DA, DF


def move(q, dy, dx):
    """Periodic bilinear transport of per channel amounts q[..., channel, H, W]."""
    out = np.zeros_like(q)
    for oi in (-1, 0, 1):
        wy = np.maximum(1.0 - np.abs(oi - dy), 0.0)
        for oj in (-1, 0, 1):
            wx = np.maximum(1.0 - np.abs(oj - dx), 0.0)
            out += np.roll(q * (wy * wx), (oi, oj), (-2, -1))
    return out


def diffuse(f, rate):
    near = sum(np.roll(f, s, axis) for s in (1, -1) for axis in (-2, -1))
    return (1.0 - 4.0 * rate) * f + rate * near


def label_step(DA, DF, F_old, dy, dx, uptake, decay, rate):
    """One update of labels. uptake[channel] is the gross food taken by that channel."""
    moved = move(DA, dy, dx)
    lost = decay * moved
    marked = np.divide(DF, F_old, out=np.zeros_like(DF), where=F_old > 0.0)
    gained = marked[:, None] * uptake[None]
    food = DF + lost.sum(axis=1) - gained.sum(axis=1)
    return moved - lost + gained, diffuse(food, rate)


class Physics:
    """Unlabelled step from the published replay, plus the flows the labels ride on."""

    def __init__(self, A0, engine=None):
        self.engine = R.Engine() if engine is None else engine
        self.M0 = R.fixed_body_mirror(A0)
        self.decay = float(self.engine.food["decay"])
        self.rate = float(self.engine.food["diffusion"])
        require(self.decay == 0.0005 and self.rate == 0.1, "constants: decay or diffusion")

    def step(self, A, G, F, off):
        """Returns A1, G1, F1, dy, dx, gross uptake per channel."""
        e = self.engine
        c, cfg = e.c, e.cfg
        cue = e.map_cue(self.M0, off)
        A1, G1, F1, _, _ = e.step(A, G, F, cue)
        # Displacements exactly as the replay computes them inside its step.
        n = cfg["channels"]
        U = np.fft.irfft2(np.fft.rfft2(A)[c["ksrc"]] * c["khat"], s=F.shape)
        X = np.concatenate([U, e._bell(U), A, np.zeros((1,) + F.shape)])
        pre = np.tensordot(c["p_W1"].T, X, axes=1) + c["p_b1"][:, None, None] + cue
        h = np.tanh(pre * (1.0 + np.tensordot(c["p_Wg1"].T, G, axes=1))
                    + np.tensordot(c["p_Wg2"].T, G, axes=1))
        out = np.tensordot(c["p_W2"].T, h, axes=1) + c["p_b2"][:, None, None]
        E = cfg["e_scale"] * np.tanh(out[:n])
        speed = cfg["gain_max"] / (1.0 + np.exp(-out[n:2 * n]))
        theta = cfg["theta_max"] * np.tanh(out[2 * n:])
        gEy, gEx = R._grad(E)
        ct, st = np.cos(theta), np.sin(theta)
        gAy, gAx = R._grad(A.sum(axis=0))
        gFy, gFx = R._grad(e._foreign(A, G))
        vy = speed * (ct * gEy - st * gEx) - cfg["alpha"] * gAy - cfg["repulsion_kappa"] * gFy
        vx = speed * (st * gEy + ct * gEx) - cfg["alpha"] * gAx - cfg["repulsion_kappa"] * gFx
        dy, dx = cfg["dt"] * vy, cfg["dt"] * vx
        mag = np.sqrt(dy ** 2 + dx ** 2) + 1e-12
        scale = cfg["max_step"] * np.tanh(mag / cfg["max_step"]) / mag
        dy, dx = dy * scale, dx * scale
        moved = move(A, dy, dx)
        den = moved.sum(axis=0)
        food = e.food
        take = F * (1.0 - np.exp(-food["uptake"] * den)) * den ** 2 / (den ** 2 + food["threshold"] ** 2)
        frac = np.divide(moved, den, out=np.zeros_like(moved), where=den > 0.0)
        uptake = take[None] * frac
        rebuilt = moved - self.decay * moved + uptake
        require(float(np.max(np.abs(rebuilt - A1))) <= 1e-12, "flows do not rebuild the replay step")
        return A1, G1, F1, dy, dx, uptake


def advance(physics, state, off):
    """state = (A, G, F, DA, DF) advanced once with the map shifted by off."""
    A, G, F, DA, DF = state
    A1, G1, F1, dy, dx, uptake = physics.step(A, G, F, off)
    DA1, DF1 = label_step(DA, DF, F, dy, dx, uptake, physics.decay, physics.rate)
    return A1, G1, F1, DA1, DF1


def peak(x):
    return float(np.max(np.abs(x))) if x.size else 0.0


def differences(got, want):
    """Maximum absolute differences of two states, genome only where there is body."""
    body = want[0].sum(axis=0) > BODY_FLOOR
    out = {"A": peak(got[0] - want[0]), "F": peak(got[2] - want[2]),
           "G": peak((got[1] - want[1])[:, body])}
    for i, name in enumerate(FIELDS):
        out[name] = max(peak(got[3][i] - want[3][i]), peak(got[4][i] - want[4][i]))
    return out


def totals(DA, DF):
    return DA.sum(axis=(-3, -2, -1)) + DF.sum(axis=(-2, -1))


def replay_probe(physics, name, before, stored, off):
    """Replay one step and compare with the stored record, absolute and per parent amount."""
    got = advance(physics, before, off)
    diff = differences(got, stored)
    require(all(v <= TOL for v in diff.values()), f"{name}: replay differs {diff}")
    parent = totals(before[3], before[4])
    relative = {}
    for i, field in enumerate(FIELDS):
        if parent[i] > 0.0:
            relative[field] = diff[field] / float(parent[i])
        else:
            require(diff[field] == 0.0, f"{name}: {field} appears from an empty parent")
            relative[field] = 0.0
    require(all(v <= TOL for v in relative.values()),
            f"{name}: replay differs relative to parent amounts {relative}")
    return {"absolute": diff, "relative_to_parent": relative,
            "parent_amounts": [float(v) for v in parent]}


def largest(diff, keys):
    return max(diff[k] for k in keys)


def check_probes(physics, arm, z, start, centre, interval):
    """Replay step 1 and one step after each of the first four inspections."""
    records, controls = [], {}
    DA0, DF0 = initial_labels(start[0], start[2], centre)
    for k in range(5):
        stored = tuple(z[f"probe_{x}"][k] for x in ("A", "G", "F", "DA", "DF"))
        if k == 0:
            raw = None
            before = (*start, DA0, DF0)
            step = 1
        else:
            raw = tuple(z[f"gate_{x}"][k - 1] for x in ("A", "G", "F", "DA", "DF"))
            before = (*raw[:3], *inspect(raw[3], raw[4], centre, k - 1))
            step = SIDE * k * interval + 1
        name = f"{arm} probe at {step}"
        records.append({"step": step, **replay_probe(physics, name, before, stored,
                                                     offset(arm, step, interval))})
        if k != 1 or arm == "home":
            continue
        # First turn: the previous leg's map position, and a missed filter.
        stuck = advance(physics, before, offset(arm, step - 1, interval))
        d = differences(stuck, stored)
        seen = largest(d, ("A", "F", *FIELDS))
        require(seen > DISCRIMINATE, f"{name}: stuck map is not told apart ({seen:.3g})")
        controls["stuck"] = d
        missed = advance(physics, raw, offset(arm, step, interval))
        d = differences(missed, stored)
        seen = largest(d, FIELDS[2:])
        require(seen > DISCRIMINATE, f"{name}: missed filter is not told apart ({seen:.3g})")
        controls["missed_filter"] = d
    if arm != "home":
        frozen = advance(physics, (*start, DA0, DF0), (0, 0))
        stored = tuple(z[f"probe_{x}"][0] for x in ("A", "G", "F", "DA", "DF"))
        controls["frozen_map_step_1"] = differences(frozen, stored)
    return records, controls


def check_arrays(z):
    want = layout()
    require(set(z) == set(want), f"keys: missing {sorted(set(want) - set(z))} "
            f"extra {sorted(set(z) - set(want))}")
    for k, (dtype, shape) in want.items():
        require(z[k].dtype == np.dtype(dtype) and z[k].shape == shape, f"{k}: bad dtype or shape")
        require(dtype == "int64" or bool(np.isfinite(z[k]).all()), f"{k}: not finite")


def check_clocks(z, arm, interval):
    N = interval
    require(np.array_equal(z["gate_t"], SIDE * N * np.arange(1, 6)), "gate_t")
    require(np.array_equal(z["probe_t"], SIDE * N * np.arange(5) + 1), "probe_t")
    require(np.array_equal(z["frame_t"], 4 * N * np.arange(41)), "frame_t")
    require(np.array_equal(z["sample_t"], N * np.arange(161)), "sample_t")
    want = [(0, 0)] + [offset(arm, i * N, N) for i in range(1, 161)]
    require(np.array_equal(z["offsets"], np.array(want)), "offsets")


def total_variation(DA, DF, P0, Q0):
    return float(0.5 * (np.abs(DA[0] / P0 - DA[1] / Q0).sum() + np.abs(DF[0] / P0 - DF[1] / Q0).sum()))


def check_states(z, start, centre):
    """Invariants of every saved state, and recorded diagnostics against them."""
    A0, _, F0 = start
    DA0, DF0 = initial_labels(A0, F0, centre)
    start_totals = totals(DA0, DF0)
    P0, Q0 = float(start_totals[0]), float(start_totals[1])
    mass = float(A0.sum() + F0.sum())
    require(P0 > 0.0 and Q0 > 0.0, "empty denominator")

    require(np.all(z["tv"][1:] - z["tv"][:-1] <= TOL), "tv increases")
    for k in ("drift", "residual", "subset"):
        require(float(z[k].max()) <= TOL, f"{k} above tolerance")
    require(float(z["minimum"].min()) >= NEGATIVE, "recorded negative amount")
    require(abs(z["tv"][0] - total_variation(DA0, DF0, P0, Q0)) <= RECORD_TOL, "tv at time zero")

    retained = None
    for prefix in ("gate", "probe"):
        for k in range(5):
            A, G, F, DA, DF = (z[f"{prefix}_{x}"][k] for x in ("A", "G", "F", "DA", "DF"))
            name = f"{prefix} {k + 1}"
            amounts = totals(DA, DF)
            low = float(min(A.min(), F.min(), DA.min(), DF.min()))
            require(low >= NEGATIVE, f"{name}: negative amount {low:.3g}")
            drift = max(abs(float(A.sum() + F.sum()) / mass - 1.0),
                        abs(float(amounts[0]) / P0 - 1.0), abs(float(amounts[1]) / Q0 - 1.0))
            residual = max(peak(DA[0] + DA[1] - A), peak(DF[0] + DF[1] - F))
            subset = max(0.0, *(float(np.max(x[i] - x[i % 2])) for x in (DA, DF) for i in range(2, 6)))
            require(drift <= TOL, f"{name}: total drift {drift:.3g}")
            require(residual <= TOL, f"{name}: P plus Q differs from the physical field {residual:.3g}")
            require(subset <= TOL, f"{name}: counter exceeds its source {subset:.3g}")
            if prefix == "probe":
                continue
            i = 32 * (k + 1)
            for key, value in (("drift", drift), ("residual", residual), ("subset", subset),
                               ("minimum", low), ("tv", total_variation(DA, DF, P0, Q0))):
                require(abs(float(z[key][i]) - value) <= RECORD_TOL,
                        f"{name}: recorded {key} {float(z[key][i]):.17g} != {value:.17g}")
            # Arriving counters hold exactly what the previous inspection kept.
            expected = start_totals[2:] if k == 0 else retained
            for j, field in enumerate(FIELDS[2:]):
                got, was = float(amounts[2 + j]), float(expected[j])
                require(abs(got - was) <= TOL * was, f"{name}: {field} holds {got:.17g}, "
                        f"previous inspection left {was:.17g}")
            if k == 0:
                require(max(peak(DA[2:] - np.stack([*DA[:2]] * 2)),
                            peak(DF[2:] - np.stack([*DF[:2]] * 2))) <= TOL,
                        f"{name}: counter differs from its source before any inspection")
            retained = totals(*inspect(DA, DF, centre, k))[2:]

    frames = [(0, A0, DA0, DF0)] + [(8 * (k + 1), z["gate_A"][k], z["gate_DA"][k], z["gate_DF"][k])
                                    for k in range(5)]
    for i, A, DA, DF in frames:
        for key, value in (("body", A.sum(axis=0)), ("mark_body", DA[0].sum(axis=0)),
                           ("mark_food", DF[0])):
            require(np.allclose(z[key][i], value.astype(np.float32), rtol=1e-6, atol=1e-12),
                    f"{key} frame {i}")


def count(z, start, centre):
    """Independent recount of one arm from the states that arrive at the inspections."""
    P0, Q0 = (float(v) for v in totals(*initial_labels(start[0], start[2], centre))[:2])
    out = {"P0": P0, "Q0": Q0, "orders": {}, "bodies": [], "tv": []}
    for k in range(5):
        out["bodies"].append(z["gate_A"][k].sum(axis=0))
        out["tv"].append(total_variation(z["gate_DA"][k], z["gate_DF"][k], P0, Q0))
    for i, order in enumerate(ORDERS, 1):
        got = {"carry": [], "background": [], "single": [], "capacity": []}
        room = math.inf
        for k in range(5):
            keep = disk(centre, DISKS[order][k], size=out["bodies"][k].shape[0])
            DA = z["gate_DA"][k]
            got["carry"].append(float(DA[2 * i][:, keep].sum()) / P0)
            got["background"].append(float(DA[2 * i + 1][:, keep].sum()) / Q0)
            got["single"].append(float(DA[0][:, keep].sum()) / P0)
            room = min(room, float(out["bodies"][k][keep].sum()))
            got["capacity"].append(min(1.0, room / P0))
        out["orders"][order] = got
    return out


def check_bounds(tally):
    for order, v in tally["orders"].items():
        for k in range(5):
            C, B = v["carry"][k], v["background"][k]
            if k:
                require(C <= v["carry"][k - 1] + TOL and B <= v["background"][k - 1] + TOL,
                        f"order {order}: prefix fraction increases at {k + 1}")
            require(C <= v["capacity"][k] + TOL, f"order {order}: carry above capacity at {k + 1}")
            require(C <= v["single"][k] + TOL, f"order {order}: carry above single visit at {k + 1}")
            require(abs(C - B) <= tally["tv"][0] + TOL, f"order {order}: TV bound broken at {k + 1}")


def make_rows(seed, tallies, B0, interval):
    """The two common result rows of one world from its three arm tallies."""
    home = tallies["home"]
    home_end = rules.corner_matches(home["bodies"][4], B0, SIDE)
    anchor = bool(home_end["H"] >= 0.40
                  and home_end["H"] - max(home_end[k] for k in ("N", "NE", "E")) >= 0.20)
    rows = []
    for d, other in (("cw", "ccw"), ("ccw", "cw")):
        arm = tallies[d]
        hits = []
        for k in range(5):
            step = SIDE * (k + 1) * interval
            m = rules.corner_matches(arm["bodies"][k], B0, SIDE)
            stay = rules.rank_corr(home["bodies"][k], B0)
            # 16k, 32k, 48k are away stops; 64k (unheld) and 80k (held) are returns.
            hit = (rules.away_waypoint(m, rules.TARGETS[d][k], step, stay) if k < 3
                   else rules.return_waypoint(m, step, stay))
            hits.append(hit["hit"])
        own = arm["orders"][d]
        row = {"seed": int(seed), "direction": d, "anchor": anchor, "hits": hits,
               "tour": bool(anchor and all(hits[i] for i in (0, 1, 2, 4))),
               "carry": list(own["carry"]), "background": list(own["background"]),
               "opposite": list(arm["orders"][other]["carry"]),
               "stationary": list(home["orders"][d]["carry"]),
               "single": list(own["single"]), "capacity": list(own["capacity"])}
        P0, Q0 = arm["P0"], arm["Q0"]
        row["pooled"] = [(P0 * c + Q0 * b) / (P0 + Q0)
                         for c, b in zip(row["carry"], row["background"])]
        row["excess"] = [c - max(b, o, s) for c, b, o, s in
                         zip(row["carry"], row["background"], row["opposite"], row["stationary"])]
        row["tv"] = list(arm["tv"])
        row["large"] = bool(row["excess"][3] > LARGE)
        rows.append(row)
    return rows


def file_digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def check_history(seed, root=ROOT):
    """The archived start of a study world still has its historical digest."""
    results = root / "study/loop_body_map/results"
    listed = {}
    for line in (results / "SHA256SUMS").read_text().split("\n"):
        if line:
            digest, name = line.split(maxsplit=1)
            listed[name.lstrip("*").removeprefix("./")] = digest
    for name in ("start.npz", "start.meta.json"):
        ends = [d for n, d in listed.items() if n.endswith(f"runs/{seed}/{name}")]
        require(ends == [file_digest(results / "runs" / str(seed) / name)],
                f"historical digest of {seed}/{name}")


def read_npz(path):
    with np.load(path, allow_pickle=False) as z:
        return {k: z[k] for k in z.files}


def read_start(folder):
    folder = Path(folder)
    z = read_npz(folder / "start.npz")
    start = tuple(z[k] for k in ("A", "G", "F"))
    for a, shape in zip(start, ((3, SIZE, SIZE), (9, SIZE, SIZE), (SIZE, SIZE))):
        require(a.dtype == np.float64 and a.shape == shape and bool(np.isfinite(a).all()),
                "start: bad array")
    meta = json.loads((folder / "start.meta.json").read_text())
    require(meta["start_state_sha256"] == R.digest(*start), "start state digest")
    return start


def check_manifest(path, root=ROOT):
    """Every listed file has the listed bytes, and the required inputs are listed."""
    data = json.loads(Path(path).read_text())
    require(data.get("schema") == 1 and isinstance(data.get("base"), str)
            and isinstance(data.get("files"), dict), "manifest: form")
    files = data["files"]
    needed = ["study/theseus/run.py", "study/theseus/PROTOCOL.md"]
    needed += [f"study/loop_body_map/results/runs/{s}/{n}" for s in SEEDS
               for n in ("start.npz", "start.meta.json")]
    missing = [n for n in needed if n not in files]
    require(not missing, f"manifest: required files not listed {missing[:4]}")
    for name, want in files.items():
        p = Path(name)
        require(not p.is_absolute() and ".." not in p.parts, "manifest: path leaves the repository")
        require((root / p).is_file() and file_digest(root / p) == want, f"manifest: {name} differs")
    return file_digest(path)


def check_sidecar(meta, seed, arm, interval, practice, expect):
    require(set(meta) == SIDECAR_KEYS, f"sidecar keys differ {sorted(set(meta) ^ SIDECAR_KEYS)}")
    exact = {"schema": 1, "seed": seed, "arm": arm, "practice": practice, "interval": interval,
             "steps": 160 * interval, **expect, **VERSIONS}
    for k, v in exact.items():
        require(type(meta[k]) is type(v) and meta[k] == v, f"sidecar {k}: {meta[k]!r} != {v!r}")
    require(isinstance(meta["cpu"], str) and meta["cpu"], "sidecar cpu")
    for k in ("seconds", "steady_seconds"):
        require(isinstance(meta[k], (int, float)) and math.isfinite(meta[k]) and meta[k] > 0,
                f"sidecar {k}")


def check_world(seed, runs, start_dir, interval, practice, manifest_sha, report, physics_of):
    folder = Path(runs) / str(seed)
    start = read_start(start_dir)
    centre = centre_of(start[0])
    physics = physics_of(start[0])
    expect = {"center": list(centre), "start_sha256": file_digest(Path(start_dir) / "start.npz"),
              "state_sha256": R.digest(*start), "map_sha256": R.digest(physics.M0),
              "manifest_sha256": manifest_sha}
    want = {f"{a}{e}" for a in ARMS for e in (".npz", ".json")}
    have = {p.name for p in folder.iterdir()}
    require(have == want, f"files: missing {sorted(want - have)} extra {sorted(have - want)}")
    tallies, cpus = {}, set()
    for arm in ARMS:
        report["at"] = {"seed": seed, "arm": arm}
        meta = json.loads((folder / f"{arm}.json").read_text())
        check_sidecar(meta, seed, arm, interval, practice, expect)
        require(meta["npz_sha256"] == file_digest(folder / f"{arm}.npz"), "npz digest")
        cpus.add(meta["cpu"])
        require(len(cpus) == 1, "arms of one world ran on different processors")
        require((folder / f"{arm}.npz").stat().st_size < 70 * 2 ** 20, "archive too large")
        z = read_npz(folder / f"{arm}.npz")
        check_arrays(z)
        check_clocks(z, arm, interval)
        check_states(z, start, centre)
        probes, controls = check_probes(physics, arm, z, start, centre, interval)
        tally = count(z, start, centre)
        check_bounds(tally)
        tallies[arm] = tally
        report["diagnostics"].append({"seed": seed, "arm": arm, "probes": probes,
                                      "controls": controls, "orders": tally["orders"],
                                      "tv": tally["tv"], "P0": tally["P0"], "Q0": tally["Q0"]})
        print("checked", seed, arm, flush=True)
    return make_rows(seed, tallies, start[0].sum(axis=0), interval)


def run_check(runs, practice_start=None, interval=None, manifest=None, physics_of=Physics):
    practice = practice_start is not None
    require(practice == (interval is not None), "--practice-start and --interval go together")
    interval = interval if practice else REAL_INTERVAL
    require(interval >= 1, "interval must be positive")
    report = {"schema": SCHEMA, "practice": practice, "interval": interval, "complete": False,
              "rows": [], "failures": [], "diagnostics": [], "at": None, "numpy": np.__version__,
              "tolerances": {"agreement": TOL, "negative": NEGATIVE, "genome_body_floor": BODY_FLOOR,
                             "control": DISCRIMINATE, "recorded": RECORD_TOL}}
    seeds = (PRACTICE_SEED,) if practice else SEEDS
    rows = []
    try:
        runs = Path(runs)
        have = sorted(p.name for p in runs.iterdir())
        require(have == sorted(str(s) for s in seeds),
                f"run directory must hold exactly {[str(s) for s in seeds]}, has {have}")
        manifest_sha = None
        if not practice:
            manifest_sha = check_manifest(manifest or ROOT / "study/theseus/frozen/manifest.json")
        for seed in seeds:
            report["at"] = {"seed": seed, "arm": None}
            start_dir = (Path(practice_start) if practice
                         else ROOT / "study/loop_body_map/results/runs" / str(seed))
            if not practice:
                check_history(seed)
            rows += check_world(seed, runs, start_dir, interval, practice, manifest_sha,
                                report, physics_of)
        report["rows"], report["complete"], report["at"] = rows, True, None
    except Exception as e:  # a malformed record is a failure with a reason, never skipped
        report["failures"].append({"where": report["at"], "error": f"{type(e).__name__}: {e}"})
    return report


def write_fresh(path, data):
    path = Path(path)
    handle, temp = tempfile.mkstemp(prefix=".receipt-", dir=path.parent)
    try:
        with os.fdopen(handle, "w") as f:
            json.dump(data, f, indent=1, allow_nan=False)
            f.write("\n")
        os.link(temp, path)  # fails rather than overwrite
    finally:
        os.unlink(temp)


def main(argv):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--runs", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--manifest")
    p.add_argument("--practice-start")
    p.add_argument("--interval", type=int)
    a = p.parse_args(argv)
    if Path(a.out).exists():
        p.error("--out already exists")
    if (a.practice_start is None) != (a.interval is None):
        p.error("--practice-start and --interval go together")
    if a.practice_start and a.manifest:
        p.error("practice runs take no manifest")
    report = run_check(a.runs, a.practice_start, a.interval, a.manifest)
    write_fresh(a.out, report)
    for failure in report["failures"]:
        print("FAIL", failure["where"], failure["error"], flush=True)
    print(f"complete {report['complete']} rows {len(report['rows'])}")
    return 0 if report["complete"] else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
