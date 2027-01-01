"""Body against food: forming and conflict capture on the unchanged engine. No scoring.

    python -B -u study/conflict/run.py --calibrate
    python -B -u study/conflict/run.py --world 106 --stage form --lane 0..3 --out DIR
    python -B -u study/conflict/run.py --world {102,106} --stage conflict --lane 0..5 --out DIR

A forming lane runs one arm, cw then ccw, into DIR/106/form. A conflict lane runs one condition on
all eight formed bodies into DIR/<world>/conflict. World 106 reads its formed bodies from
DIR/106/form and needs DIR/106/gate.json with proceed true; world 102 reads the archived ones in
inputs/echo-000685. An existing file is never replaced.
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

_spec = importlib.util.spec_from_file_location("echo_run", ROOT / "study/echo/run.py")
E = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(E)
R = E.R                                            # study/turn/run.py, as echo loaded it
require, HOSTS = R.require, R.HOSTS

WORLDS, FORM_SEED = (102, 106), 106
# The index of an arm is its write set: bit 1 for W1, bit 2 for W2.
ARMS = ("self", "one", "two", "both")
ECHO_NAME = {"self": "self", "one": "upper", "two": "lower", "both": "both"}
CONDITIONS = ("fixed", "frozen", "live", "food_one", "food_two", "food_both")
TOGGLE = {"food_one": 1, "food_two": 2, "food_both": 3}
BODIES = tuple((h, a) for h in HOSTS for a in ARMS)
FORM_STEPS, STEPS = E.STEPS, 24000
TIMES = np.array([0, 1, *range(500, 24000, 500), 23999, 24000], dtype="<i8")
G_INDEX = np.array([0, 1, 49, 50], dtype="<i8")
MASK_SHA = ("c5cb103cf8e752030e23559d1b791c656ab4c25b0931acbcacb9d7735ff0a8bd",
            "3519acc63715b1c7ab350c1cc466714aca7b748af5eb2a701ec6a57092445434")
COMPONENTS = 5
ECHO_INPUTS = "inputs/echo-000685"
ECHO_SUMS_SHA = "6c3f7880c10addb9a716fa45399036daee8054b8da921c6f7f27a69accee6daa"
TOL = 1e-12


# ------------------------------- forming edits -------------------------------
def masks(A_cw, A_ccw) -> list:
    """[R1, R2] of world 106, from the two 80,000 returns, checked against their hashes."""
    a, b = A_cw.sum(axis=0), A_ccw.sum(axis=0)
    mean = 0.5 * (a / a.sum() + b / b.sum())
    found = [m for m in E.components(mean > 0.08 * mean.max()) if mean[m].sum() > 0.01]
    by_sha = {R.sha(m.tobytes()): m for m in found}
    require(len(found) == COMPONENTS and all(s in by_sha for s in MASK_SHA),
            "the region masks differ from their recorded hashes")
    return [by_sha[s] for s in MASK_SHA]


def form_edits(bodies: dict, regions: list):
    """All four arms of both hosts, checked. Returns ({(host, arm): A}, {(host, arm): facts})."""
    A, facts = {}, {}
    for bits, arm in enumerate(ARMS):
        where = np.zeros(regions[0].shape, bool)
        for i, m in enumerate(regions):
            if bits >> i & 1:
                where |= m
        for i, h in enumerate(HOSTS):
            host, donor = bodies[h], bodies[HOSTS[1 - i]]
            A[h, arm] = np.where(where, R.exchange(host, donor), host) if bits else host.copy()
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
            require(new[:, ~where].tobytes() == old[:, ~where].tobytes(),
                    f"{arm}: a cell outside the write region changed")
            require((new.tobytes() != old.tobytes()) == bool(bits),
                    f"{arm}: the write is empty" if bits else "self: the host changed")
            facts[h, arm] = {"written_cells": int(where.sum()),
                             "max_site_residual": float(np.abs(got - total).max()),
                             "max_pair_residual": float(site.max()),
                             "reassigned_fraction":
                                 0.5 * float(np.abs(new - old).sum() / old.sum())}
    return A, facts


def form_starts(x) -> dict:
    """{(host, arm): (state, facts)} of the eight forming runs."""
    bodies = {h: x.hosts[h][0] for h in HOSTS}
    A, facts = form_edits(bodies, masks(bodies["cw"], bodies["ccw"]))
    return {(h, a): ((A[h, a],) + x.hosts[h][1:], facts[h, a]) for h, a in A}


# ------------------------------- formed bodies -------------------------------
def formed_end(data: bytes, meta: dict, want: dict, name: str, digest) -> tuple:
    """(A, G, F) at 12000 of one formed file, checked against its sidecar."""
    want = {**want, "valid": True, "npz_sha256": R.sha(data)}
    bad = sorted(k for k, v in want.items() if meta.get(k) != v)
    require(not bad, f"{name} disagrees in {bad}")
    with np.load(io.BytesIO(data), allow_pickle=False) as z:
        require(np.array_equal(z["t"], E.TIMES), f"{name}: wrong sample times")
        state = R.state_of(z, "AGF", -1)
    require(digest(*state) == meta.get("end_sha256"), f"{name}: the endpoint does not verify")
    return state


def formed_102(x, digest, echo: Path) -> dict:
    """The eight archived stage 1 ends of world 102: {(host, arm): (state, npz_sha256)}."""
    sums = R.read(echo, "SHA256SUMS")
    require(R.sha(sums) == ECHO_SUMS_SHA, "the echo checksum list changed")
    listed = {n: s for s, _, n in (line.partition("  ") for line in sums.decode().splitlines())}
    ends = {}
    for h, arm in BODIES:
        old_arm = ECHO_NAME[arm]
        raw = {}
        for ext in ("npz", "json"):
            name = f"runs/s1/{h}_{old_arm}.{ext}"
            raw[ext] = R.read(echo, name)
            require(listed.get("./" + name) == R.sha(raw[ext]),
                    f"{name} differs from the returned checksum list")
        want = {"schema": "echo-v1", "seed": 102, "stage": 1, "host": h, "arm": old_arm,
                "steps": FORM_STEPS, "map_sha256": x.map_sha}
        state = formed_end(raw["npz"], json.loads(raw["json"]), want, f"{h}_{old_arm}", digest)
        ends[h, arm] = state, R.sha(raw["npz"])
    return ends


def formed_106(x, digest, out: Path) -> dict:
    """The eight forming ends of world 106 under `out`, only behind a proceed gate."""
    gate = json.loads((out / "106/gate.json").read_text())
    require(gate.get("proceed") is True, "106/gate.json does not say proceed")
    edits = form_starts(x)
    ends = {}
    for h, arm in BODIES:
        stem = out / "106/form" / f"{h}_{arm}"
        data = Path(f"{stem}.npz").read_bytes()
        meta = json.loads(Path(f"{stem}.json").read_text())
        want = {"schema": "conflict-form-v1", "seed": FORM_SEED, "stage": "form", "host": h,
                "arm": arm, "steps": FORM_STEPS, "map_sha256": x.map_sha,
                "start_sha256": digest(*edits[h, arm][0])}
        ends[h, arm] = formed_end(data, meta, want, f"106/form/{h}_{arm}", digest), R.sha(data)
    return ends


# ------------------------------- conflict starts -------------------------------
def food_edit(own, donor) -> tuple:
    """The donor's food field scaled to the body's own food total. Returns (F, facts)."""
    require(np.isfinite(donor).all() and donor.min() >= 0.0 and donor.sum() > 0.0,
            "food: a bad donor field")
    total = float(own.sum())
    require(total > 0.0, "food: the body has no food")
    new = donor * (total / float(donor.sum()))
    require(np.isfinite(new).all() and new.min() >= 0.0, "food: a bad result")
    residual = float(new.sum()) - total
    require(abs(residual) <= TOL * total, "food: the total changed")
    require(new.tobytes() != own.tobytes(), "food: the edit is empty")
    moved = 0.5 * float(np.abs(new / new.sum() - own / own.sum()).sum())
    return new, {"food_total_residual": residual, "food_moved_fraction": moved}


def conflict_starts(condition: str, ends: dict) -> dict:
    """{(host, arm): (state, facts)} of one condition for all eight formed bodies."""
    ready = {}
    for h, arm in BODIES:
        (A, G, F), parent = ends[h, arm]
        facts = {"parent_npz_sha256": parent}
        if condition in TOGGLE:
            donor = ARMS[ARMS.index(arm) ^ TOGGLE[condition]]
            (_, _, F_donor), donor_sha = ends[h, donor]
            before = A.tobytes(), G.tobytes()
            F, edit = food_edit(F, F_donor)
            require((A.tobytes(), G.tobytes()) == before, "food: the body changed")
            facts.update(edit, donor_arm=donor, donor_npz_sha256=donor_sha)
        ready[h, arm] = (A, G, F), facts
    return ready


# ------------------------------- capture -------------------------------
def capture(block, put, condition: str, state, M):
    """STEPS updates under one condition. Returns (npz arrays, facts). G is kept at G_INDEX."""
    dev = tuple(put(v) for v in state)
    require(all(np.asarray(d).dtype == np.float64 and np.asarray(d).tobytes() == v.tobytes()
                for d, v in zip(dev, state)), "the state changed on its way to the device")
    live = condition not in ("fixed", "frozen")        # the live block ignores its map
    shown = state[2] if condition == "frozen" else M
    smap = put(shown)
    require(np.asarray(smap).tobytes() == shown.tobytes(), "the map changed on the device")
    A, F = (np.empty((len(TIMES),) + v.shape, "<f8") for v in (state[0], state[2]))
    G = np.empty((len(G_INDEX),) + state[1].shape, "<f8")
    A[0], G[0], F[0] = state
    kept = {int(k): i for i, k in enumerate(G_INDEX)}
    total0 = float(state[0].sum() + state[2].sum())
    low = np.empty(len(TIMES) - 1, "<f8")
    drift, finite = 0.0, True
    for k, n in enumerate(np.diff(TIMES), 1):
        *dev, least = block(live, *dev, smap, int(n))
        low[k - 1] = float(least)
        a, g, f = (np.asarray(v) for v in dev)       # waits for the device
        A[k], F[k] = a, f
        if k in kept:
            G[kept[k]] = g
        drift = float(np.maximum(drift, abs(float(A[k].sum() + F[k].sum()) - total0) / total0))
        finite = finite and all(bool(np.isfinite(v).all()) for v in (a, g, f))
    least = float(np.min(low))                                     # NaN propagates
    valid = finite and math.isfinite(least) and least >= R.LOW_TOL and drift <= R.DRIFT_TOL
    arrays = {"t": TIMES, "A": A, "G": G, "G_index": G_INDEX, "F": F, "low": low}
    return arrays, {"valid": bool(valid), "finite": finite,
                    "max_rel_drift": drift if math.isfinite(drift) else None,
                    "min_density": least if math.isfinite(least) else None}


# ------------------------------- runs -------------------------------
def check_imports() -> None:
    root = R.ROOT
    allowed = {(root / n).resolve()
               for n in R.SOURCES + ("study/turn/run.py", "study/echo/run.py")}
    allowed.add(Path(__file__).resolve())
    for mod in list(sys.modules.values()):
        f = getattr(mod, "__file__", None)
        if f and Path(f).resolve().is_relative_to(root):
            require(Path(f).resolve() in allowed, f"unchecked import: {Path(f).name}")


def source_hashes(files: dict) -> dict:
    return {**{n: files[n] for n in R.SOURCES},
            "study/turn/run.py": R.sha((R.ROOT / "study/turn/run.py").read_bytes()),
            "study/echo/run.py": R.sha((R.ROOT / "study/echo/run.py").read_bytes()),
            "study/conflict/run.py": R.sha(Path(__file__).read_bytes())}


def refuse_existing(folder: Path, names: list) -> None:
    for name in names:
        for ext in ("npz", "json"):
            path = folder / f"{name}.{ext}"
            require(not path.exists() and not path.is_symlink(),
                    f"{folder.name}/{name}.{ext} already exists; it is kept, use a new folder")


def save(folder: Path, name: str, arrays: dict, meta: dict) -> None:
    buf = io.BytesIO()
    np.savez(buf, **arrays)
    data = buf.getbuffer()
    R.write_new(folder / f"{name}.npz", data)
    meta = {**meta, "npz_sha256": R.sha(data)}
    text = json.dumps(meta, indent=1, sort_keys=True, allow_nan=False) + "\n"
    R.write_new(folder / f"{name}.json", text.encode())


def report(tag: str, valid: bool, seconds: float, begin: float) -> None:
    print(f"{'DONE' if valid else 'INVALID'} {tag} seconds={seconds:.1f} "
          f"total={time.perf_counter() - begin:.1f}", flush=True)


def run_form(seed: int, lane: int, out: Path, engine=R.engine) -> bool:
    require(seed == FORM_SEED, f"world {seed} has no forming stage")
    require(lane in range(len(ARMS)), "a forming lane is 0..3")
    arm, folder = ARMS[lane], out / str(seed) / "form"
    refuse_existing(folder, [f"{h}_{arm}" for h in HOSTS])
    begin = time.perf_counter()
    old, machine, files, x = E.prepare(seed, False)
    digest = old.SC.digest
    ready = form_starts(x)
    block, put = engine(old, seed)
    check_imports()
    folder.mkdir(parents=True, exist_ok=True)
    source = source_hashes(files)
    print(f"READY world={seed} stage=form lane={lane} arm={arm} "
          f"seconds={time.perf_counter() - begin:.1f}", flush=True)
    good = True
    for h in HOSTS:
        tag = f"world={seed} stage=form lane={lane} arm={arm} host={h}"
        print(f"START {tag}", flush=True)
        begin = time.perf_counter()
        state, edit = ready[h, arm]
        arrays, facts = E.capture(block, put, state, x.M)      # exactly echo stage 1
        seconds = time.perf_counter() - begin
        save(folder, f"{h}_{arm}", arrays,
             {"schema": "conflict-form-v1", "seed": seed, "stage": "form", "host": h, "arm": arm,
              "lane": lane, "steps": FORM_STEPS, "seconds": seconds, "map_sha256": x.map_sha,
              "start_sha256": digest(*state),
              "end_sha256": digest(*(arrays[k][-1] for k in "AGF")),
              "input_start_sha256": x.start_sha, "host_npz_sha256": x.npz_sha[h],
              "source_sha256": source, "edit": edit, "machine": machine, **facts})
        good = good and facts["valid"]
        report(tag, facts["valid"], seconds, begin)
    return good


def run_conflict(seed: int, lane: int, out: Path, echo: Path | None = None,
                 engine=R.engine) -> bool:
    require(seed in WORLDS, f"world {seed} is not part of this study")
    require(lane in range(len(CONDITIONS)), "a conflict lane is 0..5")
    condition, folder = CONDITIONS[lane], out / str(seed) / "conflict"
    refuse_existing(folder, [f"{h}_{a}_{condition}" for h, a in BODIES])
    begin = time.perf_counter()
    old, machine, files, x = E.prepare(seed, False)
    digest = old.SC.digest
    ends = (formed_106(x, digest, out) if seed == FORM_SEED
            else formed_102(x, digest, R.ROOT / ECHO_INPUTS if echo is None else echo))
    ready = conflict_starts(condition, ends)         # all eight, before the first update
    del ends
    block, put = engine(old, seed)
    check_imports()
    folder.mkdir(parents=True, exist_ok=True)
    source = source_hashes(files)
    print(f"READY world={seed} stage=conflict lane={lane} condition={condition} "
          f"seconds={time.perf_counter() - begin:.1f}", flush=True)
    good = True
    for h, arm in BODIES:
        tag = f"world={seed} stage=conflict lane={lane} condition={condition} host={h} arm={arm}"
        print(f"START {tag}", flush=True)
        begin = time.perf_counter()
        state, extra = ready.pop((h, arm))
        arrays, facts = capture(block, put, condition, state, x.M)
        seconds = time.perf_counter() - begin
        save(folder, f"{h}_{arm}_{condition}", arrays,
             {"schema": "conflict-v1", "seed": seed, "stage": "conflict", "host": h, "arm": arm,
              "condition": condition, "lane": lane, "steps": STEPS, "seconds": seconds,
              "map_sha256": x.map_sha,
              "start_sha256": digest(*(arrays[k][0] for k in "AGF")),
              "end_sha256": digest(*(arrays[k][-1] for k in "AGF")),
              "source_sha256": source, "machine": machine, **extra, **facts})
        del arrays
        good = good and facts["valid"]
        report(tag, facts["valid"], seconds, begin)
    return good


def calibrate(inputs: Path = R.ROOT, engine=R.engine) -> dict:
    """Warm up and then time 200 updates of the practice world, shown map and live. Writes
    nothing."""
    old, _, _, x = E.prepare(E.PRACTICE_SEED, True, inputs)
    block, put = engine(old, E.PRACTICE_SEED)
    check_imports()
    smap = put(x.M)
    out = {"updates": E.CALIBRATE_UPDATES, "valid": True}
    for live, suffix in ((False, ""), (True, "_live")):
        ends = []
        for _ in ("warmup", "steady"):
            dev = tuple(put(v) for v in x.hosts["cw"])
            begin = time.perf_counter()
            *dev, least = block(live, *dev, smap, E.CALIBRATE_UPDATES)
            state = tuple(np.asarray(v) for v in dev)          # waits for the device
            least = float(least)
            seconds = time.perf_counter() - begin
            require(all(np.isfinite(v).all() for v in state) and least >= R.LOW_TOL,
                    "calibration: a bad state")
            ends.append(old.SC.digest(*state))
        require(ends[0] == ends[1], "calibration: the repeated updates differ")
        out["steady_seconds" + suffix] = seconds
        out["end_sha256" + suffix] = ends[1]
    return out


def parse(argv):
    ap = argparse.ArgumentParser(allow_abbrev=False)
    ap.add_argument("--world", type=int, choices=WORLDS)
    ap.add_argument("--stage", choices=("form", "conflict"))
    ap.add_argument("--lane", type=int, choices=range(len(CONDITIONS)))
    ap.add_argument("--out", type=Path)
    ap.add_argument("--calibrate", action="store_true")
    a = ap.parse_args(argv)
    given = [v is not None for v in (a.world, a.stage, a.lane, a.out)]
    if (any(given) if a.calibrate else not all(given)):
        ap.error("use either --calibrate alone or --world, --stage, --lane and --out together")
    if a.stage == "form" and (a.world != FORM_SEED or a.lane >= len(ARMS)):
        ap.error("forming takes --world 106 and --lane 0..3")
    return a


def main(argv) -> int:
    a = parse(argv)
    try:
        if a.calibrate:
            print(json.dumps(calibrate(), sort_keys=True, allow_nan=False), flush=True)
            return 0
        run = run_form if a.stage == "form" else run_conflict
        return 0 if run(a.world, a.lane, a.out) else 1
    except (RuntimeError, OSError, KeyError, ValueError) as e:
        text = e.strerror if isinstance(e, OSError) and e.strerror else e
        print(f"ERROR {type(e).__name__}: {text}", file=sys.stderr, flush=True)
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
