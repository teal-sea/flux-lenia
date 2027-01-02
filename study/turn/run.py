"""Reciprocal channel transplant and trajectory capture on the unchanged OSCILLIS engine.

    python -B study/turn/run.py --seed 101..110 --lane 0..7 --out DIR
    python -B study/turn/run.py --seed 99 --practice --lane 0..7 --out DIR

One process runs the four arms of one lane in order and writes DIR/<seed>/<host>_<mix>_<probe>.npz
and .json. An existing file is never replaced. Nothing here prints or judges a direction.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import io
import json
import math
import os
import sys
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]

SEEDS, PRACTICE_SEED = tuple(range(101, 111)), 99
HOSTS = ("cw", "ccw")
PROBES = ("fork", "hold", "ramp", "cross", "release")
CONTROLS = (("flat", "fork"), ("flat", "hold"), ("tiny_self", "fork"), ("tiny_swap", "fork"),
            ("self", "plus"), ("self", "minus"))
ARMS = tuple((h, m, p) for h in HOSTS
             for m, p in tuple((m, p) for m in ("self", "swap") for p in PROBES) + CONTROLS)
LANES, BLOCKS, SHIFT = 8, 24, 12
INTERVAL = {False: 500, True: 10}            # updates per block; the key is practice
TINY = 1e-9
SITE_TOL, LOW_TOL, DRIFT_TOL = 1e-12, -1e-12, 1e-10
EXCHANGE_RULE = "shared-mass-v1"
VERSIONS = {"python": "3.14.10", "numpy": "2.5.5", "jax": "0.12.1"}

# Frozen records of the earlier studies. Everything read or imported is checked against them.
SUMS_SHA = "c2925419028cb71b0425d7974eddaae4b8a4a48cc2f4c57687b028c642d3f094"
MANIFEST_SHA = "52c2fad9e7bf246ecc81060f3c4e84c401bd8e211496dff8bf43389c625aa666"
SUMS = "study/theseus/results/SHA256SUMS"
MANIFEST = "study/theseus/frozen/manifest.json"
SOURCES = ("engine/__init__.py", "engine/mutation.py", "engine/neural_field.py",
           "engine/novelty_oracle.py", "engine/nutrient.py", "scripts/food_selection.py",
           "outputs/species/SPECIES_001_OSCILLIS_genome.json",
           "study/loop_body_map/run_loop.py", "study/loop_body_map/score.py")


class RunError(RuntimeError):
    pass


def require(ok, what):
    if not ok:
        raise RunError(what)


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def read(root: Path, name: str) -> bytes:
    path = Path(root) / name
    require(path.is_file(), f"file not found: {name}")
    return path.read_bytes()


def load_old():
    """The earlier loop runner: world, engine block, body map and digests. No JAX import yet."""
    spec = importlib.util.spec_from_file_location("turn_run_loop",
                                                  ROOT / "study/loop_body_map/run_loop.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def arm_id(arm) -> str:
    return "_".join(arm)


def lane_arms(lane: int) -> tuple:
    return ARMS[lane::LANES]


# ------------------------------- sensor -------------------------------
def offsets(probe: str, step: int, interval: int):
    """(row, column) shifts of the original map averaged during 1-based update `step`.
    None means that the sensor reads the live food."""
    k = SHIFT
    if probe == "ramp":
        k = min(SHIFT, 1 + (step - 1) // interval)
    return {"fork": ((k, k), (-k, -k)), "ramp": ((k, k), (-k, -k)), "cross": ((-k, k), (k, -k)),
            "hold": ((0, 0),), "plus": ((k, k),), "minus": ((-k, -k),), "release": None}[probe]


def cue(M, shifts) -> np.ndarray:
    maps = [np.roll(M, s, axis=(0, 1)) for s in shifts]
    return maps[0] if len(maps) == 1 else 0.5 * (maps[0] + maps[1])


# ------------------------------- transplant -------------------------------
def shares(W) -> np.ndarray:
    """Channel proportions of each cell; 0 where the cell is empty."""
    s = W.sum(axis=0)
    return W / np.where(s > 0.0, s, 1.0)


def settle(out, total) -> np.ndarray:
    """Put the rounding residual of each cell total into the cell's largest channel."""
    big = out.argmax(axis=0)[None]
    fix = (total - out.sum(axis=0))[None]
    np.put_along_axis(out, big, np.take_along_axis(out, big, 0) + fix, 0)
    return out


def recompose(W, total) -> np.ndarray:
    """`total` split over the channels in the proportions of W, 0 where W is empty."""
    return settle(total * shares(W), np.where(W.sum(axis=0) > 0.0, total, 0.0))


def exchange(host, donor) -> np.ndarray:
    """Trade only the mass both bodies have in a cell, each part in its owner's proportions; the
    host's excess keeps the host's. The host's own bits stay where either cell is empty and where
    the two are equal. exchange(b, a) is the other body of the same trade."""
    h, d = host.sum(axis=0), donor.sum(axis=0)
    q = np.minimum(h, d)
    keep = (h == 0.0) | (d == 0.0) | (host == donor).all(axis=0)
    return np.where(keep, host, settle((h - q) * shares(host) + q * shares(donor), h))


def check_pair(bodies: dict) -> dict:
    """The two unperturbed exchanges of a world only trade: every cell and channel keeps its sum
    over the pair. Returns the absolute residuals and the channel budgets around the trade."""
    old = [bodies[h] for h in HOSTS]
    new = [exchange(old[0], old[1]), exchange(old[1], old[0])]
    require(all(np.isfinite(x).all() and x.min() >= 0.0 for x in new), "pair: a bad channel")
    want, have = old[0] + old[1], new[0] + new[1]
    site = np.abs(have - want)
    require((site <= SITE_TOL * np.maximum(1.0, np.abs(want))).all(), "pair: a cell is not traded")
    before, after = ([x.sum(axis=(1, 2)) for x in xs] for xs in (old, new))
    total, got = before[0] + before[1], after[0] + after[1]
    require((np.abs(got - total) <= SITE_TOL * np.maximum(1.0, np.abs(total))).all(),
            "pair: the channel budgets changed")
    return {"max_site_residual": float(site.max()),
            "channel_residual": np.abs(got - total).tolist(),
            **{h: {"budget_before": before[i].tolist(), "budget_after": after[i].tolist(),
                   "reassigned_fraction": 0.5 * float(np.abs(new[i] - old[i]).sum() / old[i].sum())}
               for i, h in enumerate(HOSTS)}}


def transplant(mix: str, host, donor, seed: int, side: str) -> np.ndarray:
    if mix == "self":
        return host.copy()
    if mix == "swap":
        return exchange(host, donor)
    total = host.sum(axis=0)
    if mix == "flat":
        budget = exchange(host, donor).sum(axis=(1, 2))
        return recompose(np.broadcast_to(budget[:, None, None], host.shape), total)
    require(mix in ("tiny_self", "tiny_swap"), f"unknown mix {mix}")
    z = np.random.default_rng(1000 * seed + HOSTS.index(side)).standard_normal(host.shape)
    base = host if mix == "tiny_self" else exchange(host, donor)
    return recompose(base * (1.0 + TINY * z), total)


def check_transplant(mix: str, A, host, donor) -> dict:
    """Stop on a broken intervention; return its honest numerical residuals."""
    total, got = host.sum(axis=0), A.sum(axis=0)
    require(A.dtype == np.float64 and np.isfinite(A).all() and A.min() >= 0.0,
            f"{mix}: a channel is negative or not finite")
    require(np.array_equal(got.astype(np.float32), total.astype(np.float32)),
            f"{mix}: the displayed density changed")
    site = np.abs(got - total)
    require((site <= SITE_TOL * np.maximum(1.0, np.abs(total))).all(), f"{mix}: cell totals changed")
    mass, body = float(A.sum()), float(host.sum())
    require(abs(mass - body) <= SITE_TOL * max(1.0, abs(body)), f"{mix}: the body mass changed")
    if mix == "self":
        require(A.tobytes() == host.tobytes(), "self: the host changed")
    base = host if mix in ("self", "tiny_self") else exchange(host, donor)
    want, have = base.sum(axis=(1, 2)), A.sum(axis=(1, 2))
    if mix == "flat":
        require((np.abs(have - want) <= SITE_TOL * np.maximum(1.0, np.abs(want))).all(),
                "flat: the channel budgets changed")
    given = donor.sum(axis=0)
    empty = (given == 0.0) & (total > 0.0)
    # channels that the exact mixture holds but whose amount here is below the smallest float64
    holds = host > 0.0
    if mix in ("swap", "tiny_swap"):
        holds = (holds & (total > given)) | ((donor > 0.0) & (total > 0.0))
    lost = holds & (A == 0.0) if mix != "flat" else np.zeros(1, bool)
    return {"max_site_residual": float(site.max()), "cells_with_residual": int((site > 0).sum()),
            "mass_residual": mass - body, "budget_residual": (have - want).tolist(),
            "budget": have.tolist(), "empty_donor_cells": int(empty.sum()),
            "empty_donor_mass": float(total[empty].sum()), "lost_channel_cells": int(lost.sum()),
            "reassigned_fraction": 0.5 * float(np.abs(A - host).sum()) / body}


# ------------------------------- inputs -------------------------------
def check_sources(root: Path = ROOT) -> dict:
    """The frozen file list, after checking every earlier source that this runner uses."""
    raw = read(root, MANIFEST)
    require(sha(raw) == MANIFEST_SHA, "the frozen Theseus manifest changed")
    files = json.loads(raw)["files"]
    for name in SOURCES:
        require(sha(read(root, name)) == files[name], f"source differs from the manifest: {name}")
    return files


def check_imports(root: Path = ROOT) -> None:
    """Every repository module in this process is this file or a checked source."""
    allowed = {(root / name).resolve() for name in SOURCES} | {Path(__file__).resolve()}
    for mod in list(sys.modules.values()):
        f = getattr(mod, "__file__", None)
        if f and Path(f).resolve().is_relative_to(root):
            require(Path(f).resolve() in allowed, f"unchecked import: {Path(f).name}")


def state_of(z, keys, index=None) -> tuple:
    out = tuple(np.array(z[k] if index is None else z[k][index]) for k in keys)
    shapes = ((3, 128, 128), (9, 128, 128), (128, 128))
    require(all(x.dtype == np.float64 and x.shape == s and np.isfinite(x).all()
                for x, s in zip(out, shapes)), "unexpected state arrays")
    require(out[0].min() >= 0.0 and out[2].min() >= 0.0, "negative density in an input")
    return out


def load_inputs(seed: int, practice: bool, old, files: dict, root: Path = ROOT) -> SimpleNamespace:
    """Both returned states and the original body map. `root` holds the study/ input tree; `files`
    is the frozen list from check_sources."""
    require(seed == PRACTICE_SEED if practice else seed in SEEDS, f"seed {seed} is not allowed here")
    runs, starts = f"study/theseus/results/runs/{seed}/", f"study/loop_body_map/results/runs/{seed}/"
    digest, gate = old.SC.digest, 160 * INTERVAL[practice]
    names = [runs + f"{h}.{e}" for h in HOSTS for e in ("npz", "json")]
    names += [starts + "start.npz", starts + "start.meta.json"]
    raw = {n: read(root, n) for n in names}
    if not practice:
        sums = read(root, SUMS)
        require(sha(sums) == SUMS_SHA, "the Theseus checksum list changed")
        listed = {n: s for s, _, n in (line.partition("  ") for line in sums.decode().splitlines())}
        for n in names:
            want = files.get(n) if n.startswith(starts) else listed.get(n[len("study/theseus/results/"):])
            require(want is not None and sha(raw[n]) == want, f"input differs from its record: {n}")

    start_sha, meta = sha(raw[starts + "start.npz"]), json.loads(raw[starts + "start.meta.json"])
    with np.load(io.BytesIO(raw[starts + "start.npz"]), allow_pickle=False) as z:
        start = state_of(z, "AGF")
    require(meta["seed"] == seed and meta["npz_sha256"] == start_sha
            and meta["start_state_sha256"] == digest(*start), "the original start does not verify")
    require(all(files.get(n) == s for n, s in meta["source_sha256"].items()),
            "the original start was made by other sources")
    M = old.fixed_body_mirror(start[0])
    total = float(start[0].sum() + start[2].sum())

    hosts, npz_sha = {}, {}
    for h in HOSTS:
        side, npz_sha[h] = json.loads(raw[runs + h + ".json"]), sha(raw[runs + h + ".npz"])
        want = {"schema": 1, "seed": seed, "arm": h, "practice": practice, "steps": gate,
                "interval": INTERVAL[practice], "npz_sha256": npz_sha[h], "start_sha256": start_sha,
                "state_sha256": digest(*start), "map_sha256": digest(M),
                "manifest_sha256": None if practice else MANIFEST_SHA}
        bad = sorted(k for k, v in want.items() if k not in side or side[k] != v)
        require(not bad, f"sidecar of {seed}/{h} disagrees in {bad}")
        with np.load(io.BytesIO(raw[runs + h + ".npz"]), allow_pickle=False) as z:
            at, frame = np.flatnonzero(z["gate_t"] == gate), np.flatnonzero(z["frame_t"] == gate)
            require(len(at) == 1 and len(frame) == 1, f"{seed}/{h} has no unique return")
            hosts[h] = state_of(z, ("gate_A", "gate_G", "gate_F"), int(at[0]))
            film = z["body"][int(frame[0])]
        A, _, F = hosts[h]
        require(np.array_equal(A.sum(axis=0).astype(np.float32), film)
                and abs(float(A.sum() + F.sum()) - total) <= DRIFT_TOL * total,
                f"the return of {seed}/{h} disagrees with its own record")
    return SimpleNamespace(hosts=hosts, npz_sha=npz_sha, start_sha=start_sha, M=M, map_sha=digest(M))


# ------------------------------- capture -------------------------------
def engine(old, seed: int):
    """(block for live or shown sensing, host -> device). Compiled once per kind and process."""
    import jax
    import jax.numpy as jnp

    r = old.build_world(seed)        # constants only; its fields are not used
    require(jax.default_backend() == "cpu" and jax.config.jax_enable_x64, "CPU and x64 are required")
    made = {}

    def block(live, *args):
        if live not in made:
            made[live] = old.make_block(r, live=live)
        return made[live](*args)

    return block, jnp.asarray


def capture(block, put, digest, state, M, probe: str, interval: int):
    """24 blocks from one prepared state. Returns (npz arrays, facts)."""
    live = probe == "release"
    dev = tuple(put(x) for x in state)
    require(all(np.asarray(d).dtype == np.float64 and np.asarray(d).tobytes() == x.tobytes()
                for d, x in zip(dev, state)), "the state changed on its way to the device")
    A0, _, F0 = state
    total0 = float(A0.sum() + F0.sum())
    body, food, low, cues, shown = [A0.sum(axis=0)], [float(F0.sum())], [], [], {}
    A1, first, drift, finite = None, None, 0.0, True
    for b in range(BLOCKS):
        shifts = offsets(probe, b * interval + 1, interval)
        require(shifts == offsets(probe, (b + 1) * interval, interval), "the map moves in a block")
        if shifts not in shown:
            want = M if live else cue(M, shifts)     # the live block ignores its map
            smap = put(want)
            require(digest(np.asarray(smap)) == digest(want), "the map changed on the device")
            shown[shifts] = smap, "live" if live else digest(want)
        smap, name = shown[shifts]
        cues.append(name)
        seen = math.inf
        for n in (1, interval - 1) if b == 0 else (interval,):
            *dev, least = block(live, *dev, smap, n)
            seen = float(np.minimum(seen, float(least)))
            if A1 is None:
                A1 = np.array(dev[0], dtype="<f8")
        A, G, F = (np.asarray(x) for x in dev)       # waits for the device
        body.append(A.sum(axis=0))
        food.append(float(F.sum()))
        low.append(seen)
        drift = float(np.maximum(drift, abs(float(A.sum() + F.sum()) - total0) / total0))
        finite = finite and all(bool(np.isfinite(x).all()) for x in (A, G, F, A1, seen))
        if b == 0:
            first = time.perf_counter()
    steady = time.perf_counter() - first
    arrays = {"t": np.arange(BLOCKS + 1, dtype="<i8") * interval, "body": np.array(body, dtype="<f8"),
              "A0": np.array(A0, dtype="<f8"), "A1": A1, "food": np.array(food, dtype="<f8"),
              "low": np.array(low, dtype="<f8")}
    least = float(np.min(low))
    valid = finite and least >= LOW_TOL and drift <= DRIFT_TOL
    return arrays, {"steady_seconds": steady, "cue_sha256": cues, "end_sha256": digest(A, G, F),
                    "finite": finite, "valid": bool(valid),
                    "max_rel_drift": drift if math.isfinite(drift) else None,
                    "min_density": least if math.isfinite(least) else None}


# ------------------------------- output -------------------------------
def write_new(path: Path, data: bytes) -> None:
    """Appears complete or not at all, and never replaces a file."""
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.link(tmp, path)
    finally:
        os.unlink(tmp)


def parse(argv):
    ap = argparse.ArgumentParser(allow_abbrev=False)
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument("--lane", type=int, choices=range(LANES), required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--practice", action="store_true")
    a = ap.parse_args(argv)
    if a.seed not in ((PRACTICE_SEED,) if a.practice else SEEDS):
        ap.error("a study run takes --seed 101..110; practice takes --seed 99 --practice")
    return a


def run(a, root: Path = ROOT) -> bool:
    """One lane. Returns whether every arm passed the numerical checks."""
    folder, arms, interval = a.out / str(a.seed), lane_arms(a.lane), INTERVAL[a.practice]
    for arm in arms:
        for ext in (".npz", ".json"):
            require(not os.path.lexists(folder / (arm_id(arm) + ext)),
                    f"{a.seed}/{arm_id(arm)}{ext} already exists; it is kept, use a new folder")
    files = check_sources()
    own = sha(Path(__file__).read_bytes())
    old = load_old()
    machine, digest = old.machine(), old.SC.digest
    for key, want in VERSIONS.items():
        require(machine[key] == want, f"{key} {machine[key]} is not the pinned {want}")
    x = load_inputs(a.seed, a.practice, old, files, root)
    pair = check_pair({h: x.hosts[h][0] for h in HOSTS})
    ready = {}
    for host, mix, probe in arms:                    # every edit is checked before any update
        A, donor = x.hosts[host][0], x.hosts[HOSTS[1 - HOSTS.index(host)]][0]
        A0 = transplant(mix, A, donor, a.seed, host)
        ready[host, mix, probe] = A0, check_transplant(mix, A0, A, donor)
    block, put = engine(old, a.seed)
    check_imports()
    folder.mkdir(parents=True, exist_ok=True)

    good = True
    for i, arm in enumerate(arms, 1):
        host, mix, probe = arm
        tag = f"seed={a.seed} lane={a.lane} arm={arm_id(arm)} {i}/{len(arms)}"
        print(f"START {tag}", flush=True)
        begin = time.perf_counter()
        A0, edit = ready[arm]
        state = (A0,) + x.hosts[host][1:]
        arrays, facts = capture(block, put, digest, state, x.M, probe, interval)
        buf = io.BytesIO()
        np.savez_compressed(buf, **arrays)
        data = buf.getvalue()
        write_new(folder / f"{arm_id(arm)}.npz", data)
        meta = {"schema": 1, "seed": a.seed, "host": host, "mix": mix, "probe": probe,
                "practice": a.practice, "interval": interval, "steps": BLOCKS * interval,
                "lane": a.lane, "npz_sha256": sha(data), "host_sha256": x.npz_sha[host],
                "donor_sha256": x.npz_sha[HOSTS[1 - HOSTS.index(host)]],
                "start_sha256": x.start_sha, "state_sha256": digest(*state),
                "map_sha256": x.map_sha, "exchange_rule": EXCHANGE_RULE, "transplant": edit,
                "pair_exchange": pair, **facts, **machine,
                "source_sha256": {**{n: files[n] for n in SOURCES}, "study/turn/run.py": own},
                "seconds": time.perf_counter() - begin}
        text = json.dumps(meta, indent=1, sort_keys=True, allow_nan=False) + "\n"
        write_new(folder / f"{arm_id(arm)}.json", text.encode())
        good = good and facts["valid"]
        print(f"{'DONE' if facts['valid'] else 'INVALID'} {tag} seconds={meta['seconds']:.1f}",
              flush=True)
    return good


def main(argv) -> int:
    a = parse(argv)
    try:
        good = run(a)
    except (RuntimeError, OSError, KeyError, ValueError) as e:
        text = e.strerror if isinstance(e, OSError) and e.strerror else e
        print(f"ERROR {type(e).__name__}: {text}", file=sys.stderr, flush=True)
        return 1
    return 0 if good else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
