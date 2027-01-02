"""World 102 echo screen: branch edits and capture on the unchanged engine. No scoring.

    python -B -u study/echo/run.py --stage {1,2} --lane 0..5 --out DIR
    python -B -u study/echo/run.py --calibrate

A lane runs one arm, cw then ccw, and writes DIR/s<stage>/<host>_<arm>.npz and .json. Stage 2
reads this host's stage 1 endpoints from DIR/s1 and needs DIR/gate.json with proceed true.
An existing file is never replaced.
"""
from __future__ import annotations

import argparse
import importlib.util
import io
import json
import math
import sys
import time
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]

_spec = importlib.util.spec_from_file_location("turn_run", ROOT / "study/turn/run.py")
R = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(R)
require, HOSTS = R.require, R.HOSTS

SEED, PRACTICE_SEED, STEPS = 102, 99, 12000
ARMS = {1: ("self", "full", "upper", "lower", "both", "tiny"),
        2: ("self", "retained", "echo", "reverse", "shuffle", "tiny")}
TIMES = np.array([0, 1, *range(500, 12000, 500), 11999, 12000], dtype="<i8")
CENTERS, RADIUS = ((67, 57), (99, 99)), 10
SHRINK, SHUFFLE_SEED, COSINE_MAX, TOL = 1.0 - 1e-8, 20261231, 0.25, 1e-12
CALIBRATE_UPDATES = 200
# A/brief/local.json regions, in its order (increasing center row). 4 and 5 are the cores.
MASK_SHA = (
    "55182b62207187d6a6c8f5c8995aded576c8225e82fc79ab962b93561b3fef67",
    "32f5f9bcd69d29c54f0693cfffbc2e29c989f0a32a62670c840435c32a961d11",
    "88051fbd60d2f8cedef0a65f914cf5011268d48ca433138252bd5853cf0ff1b3",
    "3a2a1440574accaacc1d3b9a4c2ebe95c4e9dbd15f9c9abc34022c7582af0c0f",
    "4166d0ff8ddc8a02b0e16af59144242a54981135e7e624dc7f38ca47414a4794",
    "0287b189ef3935e621d55cdddcd296b039fba4b88aaa92e964bf7091020c8764",
    "35efa159ca472975d391df42738a9d5ffcceb1ceb3e7885bb5d2614b31c80424")
NEIGHBORS, CORES = (0, 1, 2, 3, 6), (4, 5)


# ------------------------------- masks -------------------------------
def components(on):
    """8-connected components of a boolean image on the torus."""
    h, w = on.shape
    left = {(int(r), int(c)) for r, c in zip(*np.nonzero(on))}
    while left:
        stack = [left.pop()]
        out = np.zeros(on.shape, bool)
        while stack:
            r, c = stack.pop()
            out[r, c] = True
            for dr in (-1, 0, 1):
                for dc in (-1, 0, 1):
                    p = (r + dr) % h, (c + dc) % w
                    if p in left:
                        left.remove(p)
                        stack.append(p)
        yield out


def masks(A_cw, A_ccw) -> list:
    """The seven fixed regions, from the two initial states, checked against their hashes."""
    a, b = A_cw.sum(axis=0), A_ccw.sum(axis=0)
    mean = 0.5 * (a / a.sum() + b / b.sum())
    found = {R.sha(m.tobytes()): m for m in components(mean > 0.08 * mean.max())
             if mean[m].sum() > 0.01}
    require(sorted(found) == sorted(MASK_SHA), "the region masks differ from their recorded hashes")
    out = [found[s] for s in MASK_SHA]
    require(all(out[i][p] for i, p in zip(CORES, CENTERS)), "a write center is outside its core")
    return out


def disks() -> list:
    yy, xx = np.indices((128, 128))
    out = [((yy - r + 64) % 128 - 64) ** 2 + ((xx - c + 64) % 128 - 64) ** 2 <= RADIUS ** 2
           for r, c in CENTERS]
    require(not (out[0] & out[1]).any(), "the write disks overlap")
    return out


# ------------------------------- stage 1 edits -------------------------------
def reduced_exchange(host, donor, factor: float) -> np.ndarray:
    """R.exchange with `factor` times the shared amount."""
    h, d = host.sum(axis=0), donor.sum(axis=0)
    q = factor * np.minimum(h, d)
    keep = (h == 0.0) | (d == 0.0) | (host == donor).all(axis=0)
    return np.where(keep, host, R.settle((h - q) * R.shares(host) + q * R.shares(donor), h))


def stage1_edit(arm: str, host, donor) -> np.ndarray:
    if arm == "self":
        return host.copy()
    if arm == "full":
        return R.exchange(host, donor)
    upper, lower = disks()
    where = {"upper": upper, "lower": lower, "both": upper | lower, "tiny": upper | lower}[arm]
    new = reduced_exchange(host, donor, SHRINK) if arm == "tiny" else R.exchange(host, donor)
    return np.where(where, new, host)


def stage1_edits(bodies: dict):
    """All six arms of both hosts, checked. Returns ({(host, arm): A}, {(host, arm): facts})."""
    upper, lower = disks()
    region = {"self": np.zeros_like(upper), "full": np.ones_like(upper), "upper": upper,
              "lower": lower, "both": upper | lower, "tiny": upper | lower}
    A, facts = {}, {}
    for arm in ARMS[1]:
        for i, h in enumerate(HOSTS):
            A[h, arm] = stage1_edit(arm, bodies[h], bodies[HOSTS[1 - i]])
        have = A["cw", arm] + A["ccw", arm]
        want = bodies["cw"] + bodies["ccw"]
        site = np.abs(have - want)
        require((site <= TOL * np.maximum(1.0, np.abs(want))).all(),
                f"{arm}: the paired channel budgets changed")
        for h in HOSTS:
            new, old = A[h, arm], bodies[h]
            require(np.isfinite(new).all() and new.min() >= 0.0, f"{arm}: a bad channel")
            total, got = old.sum(axis=0), new.sum(axis=0)
            require(np.array_equal(got.astype(np.float32), total.astype(np.float32)),
                    f"{arm}: the displayed density changed")
            require((np.abs(got - total) <= TOL * np.maximum(1.0, total)).all(),
                    f"{arm}: cell totals changed")
            require(new[:, ~region[arm]].tobytes() == old[:, ~region[arm]].tobytes(),
                    f"{arm}: a cell outside the write region changed")
            facts[h, arm] = {"max_site_residual": float(np.abs(got - total).max()),
                             "max_pair_residual": float(site.max()),
                             "reassigned_fraction":
                                 0.5 * float(np.abs(new - old).sum() / old.sum())}
    for h in HOSTS:
        require(A[h, "self"].tobytes() == bodies[h].tobytes(), "self: the host changed")
        require(not np.array_equal(A[h, "tiny"], bodies[h])
                and not np.array_equal(A[h, "tiny"], A[h, "both"]), "tiny: the edit is empty")
    return A, facts


# ------------------------------- stage 2 edits -------------------------------
def shuffled(s, delta, i: int, j: int) -> np.ndarray:
    """delta reassigned inside bins of equal binary exponent of s; s and delta in C order."""
    rng = np.random.default_rng(SHUFFLE_SEED + 100 * j + i)
    bins = np.frexp(s)[1]
    out = np.empty_like(delta)
    for b in np.unique(bins):
        ix = np.flatnonzero(bins == b)
        out[ix] = rng.permutation(delta[ix])
    return out


def stage2_edits(self_A, both_density, regions: list, j: int):
    """echo, reverse, shuffle and tiny of one host (cw j=0, ccw j=1). self_A is the stage 1 self
    end, both_density the displayed density of the same host's both end. Returns (A, facts)."""
    names = ("echo", "reverse", "shuffle", "tiny")
    total = self_A.sum(axis=0)
    A = {n: self_A.copy() for n in names}
    facts = {n: {"regions": []} for n in names}
    for i in NEIGHBORS:
        m = regions[i]
        s, z, W = total[m], both_density[m], self_A[:, m]
        require((s > 0.0).all(), f"region {i}: an empty site")
        require(z.sum() > 0.0, f"region {i}: the both endpoint is empty")
        delta = z * (s.sum() / z.sum()) - s
        mix = shuffled(s, delta, i, j)
        norm = math.sqrt(float(delta @ delta)) * math.sqrt(float(mix @ mix))
        require(norm > 0.0, f"region {i}: the edit is empty")
        cosine = abs(float(delta @ mix)) / norm
        require(cosine < COSINE_MAX, f"region {i} host {j}: shuffle cosine {cosine:.3f}")
        change = {"echo": delta, "reverse": -delta, "shuffle": mix, "tiny": SHRINK * delta}
        dose = 0.5 * float(np.abs(delta).sum())
        for n in names:
            want = s + change[n]
            require(np.isfinite(want).all() and (want > 0.0).all(),
                    f"{n} region {i} host {j}: a target is not positive")
            new = R.recompose(W, want)
            got = new.sum(axis=0)
            require(new.min() >= 0.0 and (got > 0.0).all() and not np.array_equal(got, s),
                    f"{n} region {i}: invalid control")
            scale = TOL * max(1.0, float(s.sum()))
            require(abs(float(got.sum() - s.sum())) <= scale, f"{n} region {i}: mass changed")
            moved = 0.5 * float(np.abs(got - s).sum())
            factor = SHRINK if n == "tiny" else 1.0
            require(abs(moved - factor * dose) <= scale, f"{n} region {i}: dose differs")
            share = float(np.abs(R.shares(new) - R.shares(W)).max())
            require(share <= TOL, f"{n} region {i}: channel proportions changed")
            A[n][:, m] = new
            facts[n]["regions"].append(
                {"region": i, "half_l1": moved, "mass_residual": float(got.sum() - s.sum()),
                 "max_share_residual": share, "shuffle_cosine": cosine})
    require(not np.array_equal(A["tiny"], A["echo"]), "tiny does not differ from echo")
    outside = ~np.logical_or.reduce([regions[i] for i in NEIGHBORS])
    for n in names:
        require(A[n][:, outside].tobytes() == self_A[:, outside].tobytes(),
                f"{n}: a cell outside the neighbor masks changed")
    return A, facts


# ------------------------------- inputs -------------------------------
def check_imports() -> None:
    root = R.ROOT
    allowed = {(root / n).resolve() for n in R.SOURCES + ("study/turn/run.py",)}
    allowed.add(Path(__file__).resolve())
    for mod in list(sys.modules.values()):
        f = getattr(mod, "__file__", None)
        if f and Path(f).resolve().is_relative_to(root):
            require(Path(f).resolve() in allowed, f"unchecked import: {Path(f).name}")


def stage1_end(out: Path, host: str, arm: str, map_sha: str, digest, start_sha: str | None):
    """(A, G, F) at 12000 of a finished stage 1 arm, and the hash of its file."""
    stem = out / "s1" / f"{host}_{arm}"
    meta = json.loads(Path(f"{stem}.json").read_text())
    data = Path(f"{stem}.npz").read_bytes()
    want = {"schema": "echo-v1", "seed": SEED, "stage": 1, "host": host, "arm": arm,
            "steps": STEPS, "valid": True, "map_sha256": map_sha, "npz_sha256": R.sha(data)}
    if start_sha is not None:
        want["start_sha256"] = start_sha
    bad = sorted(k for k, v in want.items() if meta.get(k) != v)
    require(not bad, f"s1/{host}_{arm} disagrees in {bad}")
    with np.load(io.BytesIO(data), allow_pickle=False) as z:
        require(np.array_equal(z["t"], TIMES), f"s1/{host}_{arm}: wrong sample times")
        state = R.state_of(z, "AGF", -1)
    require(digest(*state) == meta["end_sha256"], f"s1/{host}_{arm}: the endpoint does not verify")
    return state, R.sha(data)


def starts(stage: int, x, out: Path, digest) -> dict:
    """{(host, arm): (state, facts)} for every arm of both hosts, all checked before any update."""
    bodies = {h: x.hosts[h][0] for h in HOSTS}
    regions = masks(bodies["cw"], bodies["ccw"])
    A1, facts = stage1_edits(bodies)
    if stage == 1:
        return {(h, a): ((A1[h, a],) + x.hosts[h][1:],
                         {"edit": facts[h, a], "host_npz_sha256": x.npz_sha[h]})
                for h, a in A1}
    gate = json.loads((out / "gate.json").read_text())
    require(gate.get("proceed") is True, "gate.json does not say proceed")
    ready = {}
    for j, h in enumerate(HOSTS):
        ends, parent = {}, {}
        for arm in ("self", "both"):
            ends[arm], parent[arm] = stage1_end(out, h, arm, x.map_sha, digest,
                                                digest(A1[h, arm], *x.hosts[h][1:]))
        base = ends["self"]
        ready[h, "self"] = base, {"parent_arm": "self", "parent_npz_sha256": parent["self"]}
        ready[h, "retained"] = ends["both"], {"parent_arm": "both",
                                              "parent_npz_sha256": parent["both"]}
        edited, facts2 = stage2_edits(base[0], ends["both"][0].sum(axis=0), regions, j)
        for arm, A in edited.items():
            ready[h, arm] = (A,) + base[1:], {
                "parent_arm": "self", "parent_npz_sha256": parent["self"],
                "target_npz_sha256": parent["both"], "edit": facts2[arm]}
    return ready


# ------------------------------- capture -------------------------------
def capture(block, put, state, M):
    """STEPS updates under the fixed map M. Returns (npz arrays, facts)."""
    dev = tuple(put(v) for v in state)
    require(all(np.asarray(d).dtype == np.float64 and np.asarray(d).tobytes() == v.tobytes()
                for d, v in zip(dev, state)), "the state changed on its way to the device")
    smap = put(M)
    require(np.asarray(smap).tobytes() == M.tobytes(), "the map changed on the device")
    A, G, F = (np.empty((len(TIMES),) + v.shape, "<f8") for v in state)
    A[0], G[0], F[0] = state
    total0 = float(state[0].sum() + state[2].sum())
    low = np.empty(len(TIMES) - 1, "<f8")
    drift, finite = 0.0, True
    for k, n in enumerate(np.diff(TIMES), 1):
        *dev, least = block(False, *dev, smap, int(n))
        low[k - 1] = float(least)
        A[k], G[k], F[k] = (np.asarray(v) for v in dev)
        drift = float(np.maximum(drift, abs(float(A[k].sum() + F[k].sum()) - total0) / total0))
        finite = finite and all(bool(np.isfinite(v).all()) for v in (A[k], G[k], F[k]))
    least = float(np.min(low))                                     # NaN propagates
    valid = finite and math.isfinite(least) and least >= R.LOW_TOL and drift <= R.DRIFT_TOL
    arrays = {"t": TIMES, "A": A, "G": G, "F": F, "low": low}
    return arrays, {"valid": bool(valid), "finite": finite,
                    "max_rel_drift": drift if math.isfinite(drift) else None,
                    "min_density": least if math.isfinite(least) else None}


# ------------------------------- runs -------------------------------
def prepare(seed: int, practice: bool, inputs: Path = R.ROOT):
    """Checked sources of this checkout and the saved inputs under `inputs`."""
    files = R.check_sources()
    old = R.load_old()
    machine = old.machine()
    for key, want in R.VERSIONS.items():
        require(machine[key] == want, f"{key} {machine[key]} is not the pinned {want}")
    return old, machine, files, R.load_inputs(seed, practice, old, files, inputs)


def run(stage: int, lane: int, out: Path, engine=R.engine) -> bool:
    arm, folder = ARMS[stage][lane], out / f"s{stage}"
    for h in HOSTS:
        for ext in ("npz", "json"):
            require(not (folder / f"{h}_{arm}.{ext}").exists()
                    and not (folder / f"{h}_{arm}.{ext}").is_symlink(),
                    f"s{stage}/{h}_{arm}.{ext} already exists; it is kept, use a new folder")
    begin = time.perf_counter()
    old, machine, files, x = prepare(SEED, False)
    digest = old.SC.digest
    ready = starts(stage, x, out, digest)
    block, put = engine(old, SEED)
    check_imports()
    folder.mkdir(parents=True, exist_ok=True)
    print(f"READY stage={stage} lane={lane} arm={arm} seconds={time.perf_counter() - begin:.1f}",
          flush=True)
    source = {**{n: files[n] for n in R.SOURCES},
              "study/turn/run.py": R.sha((R.ROOT / "study/turn/run.py").read_bytes()),
              "study/echo/run.py": R.sha(Path(__file__).read_bytes())}
    good = True
    for h in HOSTS:
        tag = f"stage={stage} lane={lane} arm={arm} host={h}"
        print(f"START {tag}", flush=True)
        begin = time.perf_counter()
        state, extra = ready[h, arm]
        arrays, facts = capture(block, put, state, x.M)
        seconds = time.perf_counter() - begin
        buf = io.BytesIO()
        np.savez(buf, **arrays)
        data = buf.getvalue()
        R.write_new(folder / f"{h}_{arm}.npz", data)
        meta = {"schema": "echo-v1", "seed": SEED, "stage": stage, "host": h, "arm": arm,
                "lane": lane, "steps": STEPS, "seconds": seconds, "map_sha256": x.map_sha,
                "start_sha256": digest(*state),
                "end_sha256": digest(*(arrays[k][-1] for k in "AGF")),
                "npz_sha256": R.sha(data), "input_start_sha256": x.start_sha,
                "source_sha256": source, **extra, **facts, **machine}
        text = json.dumps(meta, indent=1, sort_keys=True, allow_nan=False) + "\n"
        R.write_new(folder / f"{h}_{arm}.json", text.encode())
        good = good and facts["valid"]
        print(f"{'DONE' if facts['valid'] else 'INVALID'} {tag} seconds={seconds:.1f} "
              f"total={time.perf_counter() - begin:.1f}", flush=True)
    return good


def calibrate(inputs: Path = R.ROOT, engine=R.engine) -> dict:
    """Warm up and then time the same 200 updates of the practice world. Writes nothing."""
    old, _, _, x = prepare(PRACTICE_SEED, True, inputs)
    block, put = engine(old, PRACTICE_SEED)
    check_imports()
    smap = put(x.M)
    ends = []
    for _ in ("warmup", "steady"):
        dev = tuple(put(v) for v in x.hosts["cw"])
        begin = time.perf_counter()
        *dev, least = block(False, *dev, smap, CALIBRATE_UPDATES)
        state = tuple(np.asarray(v) for v in dev)              # waits for the device
        least = float(least)
        seconds = time.perf_counter() - begin
        require(all(np.isfinite(v).all() for v in state) and least >= R.LOW_TOL,
                "calibration: a bad state")
        ends.append(old.SC.digest(*state))
    require(ends[0] == ends[1], "calibration: the repeated updates differ")
    return {"steady_seconds": seconds, "updates": CALIBRATE_UPDATES, "end_sha256": ends[1],
            "valid": True}


def parse(argv):
    ap = argparse.ArgumentParser(allow_abbrev=False)
    ap.add_argument("--stage", type=int, choices=(1, 2))
    ap.add_argument("--lane", type=int, choices=range(6))
    ap.add_argument("--out", type=Path)
    ap.add_argument("--calibrate", action="store_true")
    a = ap.parse_args(argv)
    given = [v is not None for v in (a.stage, a.lane, a.out)]
    if (any(given) if a.calibrate else not all(given)):
        ap.error("use either --calibrate alone or --stage, --lane and --out together")
    return a


def main(argv) -> int:
    a = parse(argv)
    try:
        if a.calibrate:
            print(json.dumps(calibrate(), sort_keys=True, allow_nan=False), flush=True)
            return 0
        return 0 if run(a.stage, a.lane, a.out) else 1
    except (RuntimeError, OSError, KeyError, ValueError) as e:
        text = e.strerror if isinstance(e, OSError) and e.strerror else e
        print(f"ERROR {type(e).__name__}: {text}", file=sys.stderr, flush=True)
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
