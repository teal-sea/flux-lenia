"""Offline verification and replay for the OSCILLIS 96-combo sweep and 300k confirmation.

The default command needs only Python 3.11+ and NumPy. It checks both bundle inventories
and checksums, the source files named in each source-manifest.json, and the grid, metadata
and time series of all 96 sweep and 40 confirmation records. It rescores both studies,
compares every committed score field, and confirms that a corrupted series is rejected.

Pass --engine to also run dragnet.confirm.score and short live JAX float64 checks on a
16x16 torus: mass conservation in all four interaction modes, and post-shutoff transitions
for both shutoff arms. It does not rerun the recorded histories.
"""
import argparse
from dataclasses import replace
import hashlib
from itertools import product
import json
import math
from pathlib import Path, PurePosixPath
import re
import shutil
import sys
import tempfile
from typing import NoReturn

try:
    import numpy as np
except ModuleNotFoundError:
    print("dragnet.replay: FAIL: NumPy is required; install dependencies from requirements.txt",
          file=sys.stderr)
    raise SystemExit(2) from None
from dragnet import confirm_recount

ROOT = Path(__file__).resolve().parent.parent
SWEEP_BUNDLE = ROOT / "dragnet/results/boat-cpu-world78-96"
CONFIRM_BUNDLE = ROOT / "dragnet/results/boat-cpu-confirm-81-85"
TOL = 1e-12


def _die(msg: str) -> NoReturn:
    print(f"dragnet.replay: FAIL: {msg}", file=sys.stderr)
    raise SystemExit(2)


# The runners import JAX, so the default command restates their frozen grids here.
SWEEP_GRID = tuple(product(
    ("steady_low", "steady_high", "eat_low", "eat_high",
     "border_low", "border_high", "burst_mild", "burst_wild"),
    ("push_k6", "push_k16", "fusion_block", "chase_run"),
    ("forage", "climate", "fixed69")))
SHARDS = 12
CONFIRM_MODES = (
    ("border_high", "chase_run", "forage"), ("border_high", "chase_run", "climate"),
    ("burst_wild", "chase_run", "climate"), ("burst_mild", "fusion_block", "fixed69"),
    ("none", "chase_run", "forage"), ("none", "chase_run", "climate"),
    ("none", "fusion_block", "fixed69"), ("border_high", "push_k6", "forage"))
RECORD_FILES = ("meta.json", "series.npz", "frames.npz")
FLOAT_SERIES = {"body": (), "food": (), "gvar_8d": (), "off_plane_share": (),
                "non_founder_share": (), "gbar": (8,), "hist_8d": (8, 40)}


def _sha256(path: Path) -> str:
    with path.open("rb") as fh:
        return hashlib.file_digest(fh, "sha256").hexdigest()


def _json(path: Path):
    def reject(token):
        raise ValueError(f"nonfinite number {token}")

    try:
        return json.loads(path.read_bytes(), parse_constant=reject)
    except (OSError, ValueError) as exc:
        _die(f"cannot read {path.name} in {path.parent.name}: {exc}")


def _diff(a, b, at: str = "$") -> str | None:
    """Return the first mismatching location, or None if the JSON values agree."""
    if type(a) is not type(b):
        return at
    if isinstance(a, dict):
        if a.keys() != b.keys():
            return at
        return next((d for k in a if (d := _diff(a[k], b[k], f"{at}.{k}"))), None)
    if isinstance(a, list):
        if len(a) != len(b):
            return at
        return next((d for i, (x, y) in enumerate(zip(a, b, strict=True))
                     if (d := _diff(x, y, f"{at}[{i}]"))), None)
    if isinstance(a, float):
        return None if math.isfinite(a) and abs(a - b) <= TOL else at
    return None if a == b else at


def require_match(actual, committed, label: str) -> None:
    if where := _diff(actual, committed):
        _die(f"{label} differs from the committed result at {where}")


def verify_bundle_checksums(bundle: Path, expected: int) -> int:
    sums = bundle / "SHA256SUMS"
    if not sums.is_file():
        _die(f"missing SHA256SUMS in {bundle.name}")
    listed: dict[str, str] = {}
    for line in sums.read_text(encoding="utf-8").splitlines():
        match = re.fullmatch(r"([0-9a-f]{64})  (?:\./)?(.+)", line)
        if not match:
            _die(f"malformed SHA256SUMS line in {bundle.name}")
        digest, rel = match.groups()
        if rel in listed:
            _die(f"duplicate path {rel} in {bundle.name}/SHA256SUMS")
        listed[rel] = digest
    actual = {p.relative_to(bundle).as_posix() for p in bundle.rglob("*")
              if p.is_file() and p != sums}
    if listed.keys() != actual:
        _die(f"file inventory mismatch in {bundle.name}: {sorted(listed.keys() ^ actual)[:3]}")
    if len(listed) != expected:
        _die(f"expected {expected} files in {bundle.name}, found {len(listed)}")
    for rel, digest in listed.items():
        if _sha256(bundle / rel) != digest:
            _die(f"checksum mismatch for {bundle.name}/{rel}")
    return len(listed)


def verify_sources(bundle: Path, guest: str, root: Path = ROOT) -> int:
    """Check that the checkout holds the exact source files recorded with a bundle."""
    manifest = _json(bundle / "source-manifest.json")
    try:
        files = manifest["files"]
        if files[guest]["sha256"] != manifest["guest_sha256"]:
            _die(f"guest script digest mismatch in {bundle.name}/source-manifest.json")
        for rel, entry in files.items():
            pure = PurePosixPath(rel)
            if pure.is_absolute() or ".." in pure.parts:
                _die(f"unsafe source path in {bundle.name}/source-manifest.json")
            path = root / rel
            if not path.is_file():
                _die(f"source file {rel} recorded by {bundle.name} is missing")
            if path.stat().st_size != entry["bytes"] or _sha256(path) != entry["sha256"]:
                _die(f"source file {rel} differs from the one recorded by {bundle.name}")
    except (KeyError, TypeError, AttributeError):
        _die(f"malformed source-manifest.json in {bundle.name}")
    return len(files)


def check_layout(collected: Path, folders, checks) -> None:
    """Require exactly the expected record files, with nothing missing or extra."""
    expected = {f"{folder}/{name}" for folder in folders for name in RECORD_FILES} | set(checks)
    actual = {p.relative_to(collected).as_posix() for p in collected.rglob("*") if p.is_file()}
    if expected != actual:
        _die(f"record grid mismatch: {sorted(expected ^ actual)[:3]}")


def _require_fields(data, expected: dict, label: str) -> None:
    if not isinstance(data, dict) or _diff({k: data.get(k) for k in expected}, expected):
        _die(f"unexpected metadata in {label}")


def load_record(folder: Path, identity: dict, sample: int, counts) -> tuple[dict, dict]:
    """Load one record after checking its metadata, digests, time grid and arrays."""
    label = f"{folder.parent.parent.name}/{folder.name}"
    meta = _json(folder / "meta.json")
    _require_fields(meta, identity, label)
    if meta.keys() != identity.keys() | {"max_drift", "wall_seconds", "sha256"}:
        _die(f"unexpected metadata fields in {label}")
    drift, wall = meta["max_drift"], meta["wall_seconds"]
    if (type(drift) is not float or not 0 <= drift <= 1e-9
            or type(wall) is not float or not 0 < wall < math.inf):
        _die(f"invalid drift or wall time in {label}")
    if meta["sha256"] != {name: _sha256(folder / name) for name in RECORD_FILES[1:]}:
        _die(f"recorded sha256 mismatch in {label}")
    try:
        with np.load(folder / "series.npz", allow_pickle=False) as data:
            series = dict(data)
    except Exception as exc:  # NumPy can surface many archive and decompression errors.
        _die(f"unreadable series in {label}: {exc}")
    times = np.arange(0, identity["steps"] + 1, sample)
    # Only confirmation records have an arm, and only they measure within_body_sd.
    floats = FLOAT_SERIES | ({"within_body_sd": ()} if "arm" in identity else {})
    shapes = floats | dict.fromkeys(("t", "n_bodies", *counts), ())
    if series.keys() != shapes.keys():
        _die(f"unexpected series fields in {label}")
    for name, tail in shapes.items():
        array = series[name]
        if (array.shape != (len(times), *tail)
                or array.dtype != (np.float64 if name in floats else np.int64)
                or not np.isfinite(array).all()):
            _die(f"malformed or nonfinite series {name} in {label}")
    if not np.array_equal(series["t"], times):
        _die(f"unexpected time grid in {label}")
    return meta, series


def sweep_identity(index: int) -> dict:
    mut, interact, sense = SWEEP_GRID[index]
    return dict(combo_id=index, combo_code=f"c{index:03d}", mut_mode=mut,
                interact_mode=interact, sense_mode=sense, world=78, steps=100_000,
                invalid=False, reason=None)


def _score_sweep_row(meta: dict, s: dict) -> dict:
    late = s["t"] >= 0.6 * meta["steps"]
    cdf = s["hist_8d"][late].cumsum(axis=-1)
    churn = float(np.abs(np.diff(cdf, axis=0)).mean())
    kinds = float(s["kinds_8d"][late].mean())
    row = dict(meta, churn_8d=churn, kinds_late_mean=kinds, kinds_end=int(s["kinds_8d"][-1]),
               gvar_end=float(s["gvar_8d"][-1]), body_end=float(s["body"][-1]),
               off_plane_end=float(s["off_plane_share"][-1]),
               non_founder_end=float(s["non_founder_share"][-1]),
               bodies_end=int(s["n_bodies"][-1]))
    if row["body_end"] < 200:
        trashed = "dead_or_invalid"
    elif row["kinds_end"] < 2 or row["gvar_end"] < 0.04:
        trashed = "melted_soup"
    elif churn < 0.0025:
        trashed = "frozen"
    else:
        trashed = None
    score = churn * (1 + 0.5 * min(kinds, 6)) * (
        1 + row["off_plane_end"] + 0.5 * row["non_founder_end"])
    return dict(row, score=score, trashed=trashed)


def _counts(rows: list[dict]) -> dict:
    counts = {reason: sum(r["trashed"] == reason for r in rows)
              for reason in ("dead_or_invalid", "melted_soup", "frozen")}
    return dict(total=len(rows), survivors=len(rows) - sum(counts.values()), **counts)


def rescore_sweep(collected: Path) -> dict:
    """Rebuild the full output of dragnet.sweep.score with NumPy alone."""
    folders = [f"shard-{i % SHARDS:02d}/records/c{i:03d}" for i in range(len(SWEEP_GRID))]
    checks = [f"shard-{i:02d}/shard_check.json" for i in range(SHARDS)]
    check_layout(collected, folders, checks)
    for i, name in enumerate(checks):
        _require_fields(_json(collected / name), dict(
            shard=i, num_shards=SHARDS, world=78, steps=100_000, poc=False, completed=True,
            passed=True, combos=[f"c{j:03d}" for j in range(i, len(SWEEP_GRID), SHARDS)]), name)
    rows = [_score_sweep_row(*load_record(collected / folder, sweep_identity(i), 2000, ("kinds_8d",)))
            for i, folder in enumerate(folders)]
    rows.sort(key=lambda r: (r["trashed"] is not None, -r["score"], r["combo_code"]))
    survivors = [r for r in rows if r["trashed"] is None]
    summary = _counts(rows)
    for field in ("mut_mode", "interact_mode", "sense_mode"):
        summary["by_" + field] = {mode: _counts([r for r in rows if r[field] == mode])
                                  for mode in sorted({r[field] for r in rows})}
    return dict(summary=summary, survivors=survivors, top10=survivors[:10], all_combos=rows)


def check_sweep(bundle: Path) -> int:
    board = rescore_sweep(bundle / "collected")
    require_match(board, _json(bundle / "leaderboard.json"), "sweep leaderboard")
    return len(board["all_combos"])


def check_confirm(bundle: Path) -> int:
    collected = bundle / "collected"
    worlds, arms = confirm_recount.WORLDS, confirm_recount.ARMS
    checks = {w: f"world-{w}/world_check.json" for w in worlds}
    check_layout(collected, [f"world-{w}/records/{arm}" for w in worlds for arm in arms],
                 checks.values())
    for w in worlds:
        _require_fields(_json(collected / checks[w]), dict(
            world=w, steps=300_000, arms=list(arms), passed=True, completed=True, x64=True), checks[w])
        for i, (arm, (mut, interact, sense)) in enumerate(zip(arms, CONFIRM_MODES, strict=True)):
            identity = dict(
                arm_idx=i, arm=arm, mut_mode=mut,
                shutoff_step=50_000 if arm.startswith("shutoff_") else None,
                interact_mode=interact, sense_mode=sense,
                primary_control=confirm_recount.CONTROLS.get(arm), world=w, steps=300_000,
                recorded_steps=300_000, invalid=False, reason=None)
            load_record(collected / f"world-{w}/records/{arm}", identity, 5000,
                        ("mut_active", "kinds_1pct", "kinds_3pct", "body_species_1pct"))
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "recount.json"
        if confirm_recount.main([str(collected), str(out)]) != 0:
            _die("confirm_recount rejected a recorded run")
        regenerated = _json(out)
    for name in ("recount.json", "confirm.json"):
        require_match(regenerated, _json(bundle / "scoring" / name), f"recount against {name}")
    return len(regenerated["core"]["rows"])


def check_corruption_control() -> None:
    """Flip one byte of a scratch series and require the recount to reject that run only."""
    with tempfile.TemporaryDirectory() as tmp:
        root, out = Path(tmp) / "corrupt", Path(tmp) / "bad.json"
        shutil.copytree(CONFIRM_BUNDLE / "collected/world-81", root / "world-81")
        victim = root / "world-81/records/border_chase_forage/series.npz"
        raw = bytearray(victim.read_bytes())
        raw[-1] ^= 0xFF
        victim.write_bytes(raw)
        code = confirm_recount.main([str(root), str(out), "--worlds", "81"])
        rejected = [r["arm"] for r in _json(out)["core"]["rows"] if r["invalid"]]
        if code != 2 or rejected != ["border_chase_forage"]:
            _die(f"corruption control failed: exit {code}, rejected {rejected}")


def _small_world(climate, nf):
    """Keep the real controller and founders on a 16x16 torus."""
    r = climate._build(904)
    r.cfg = replace(r.cfg, size=16)
    r.w = nf.World(r.cfg, r.w.spec, r.p)
    for i, founder in enumerate(r.founders):
        r.w.spawn(4 + 8 * (i == 2), 4 + 8 * (i == 1), np.r_[founder, 0.0],
                  radius=4.0, seed=100 + i)
    r.A, r.G, r.F = r.w.A, r.w.Gf, r.F[:16, :16]
    r.total0 = float(r.A.sum() + r.F.sum())
    return r


def _check_physics(climate, cf, sw, nf) -> float:
    """Return the largest relative mass drift. Six scans are compiled in total."""
    r = _small_world(climate, nf)
    select = cf._simulation(r)
    drifts = []

    def audit(label, before, A, F, G, m):
        A, F, G, m = map(np.asarray, (A, F, G, m))
        if not all(np.isfinite(x).all() for x in (A, F, G, m)):
            _die(f"nonfinite state in {label}")
        drift = float(abs(A.sum() + F.sum() - r.total0) / r.total0)
        if not drift < 1e-12:
            _die(f"mass drift {drift:.3e} in {label}")
        if np.array_equal(A, before) or G[8].any():
            _die(f"static tissue or nonzero neutral tag in {label}")
        drifts.append(drift)

    # Confirmation states are (A, F, G, m). Sweep states are (A, G, F, m).
    state, advance = select(cf.BY_NAME["ctrl_border_push_forage"], 0)
    audit("push_k6", state[0], *advance(state, 0, 20))
    combo = next(c for c in sw.COMBOS if (c.mut_mode, c.interact_mode, c.sense_mode)
                 == ("border_high", "push_k16", "forage"))
    state, advance = sw._simulation(r, combo)
    A, G, F, m = advance(state, 0, 20)
    audit("push_k16", state[0], A, F, G, m)

    # These two arms cover chase_run and fusion_block.
    for name, period in (("shutoff_chase_climate", 250), ("shutoff_fusion_fixed69", 500)):
        arm = cf.BY_NAME[name]
        stop = arm.shutoff_step
        state, burst = select(arm, stop - 1)
        _, after = select(arm, stop)
        _, control = select(cf.BY_NAME[arm.primary_control], stop)
        # The last active step fires a burst. Both scans continue from its result.
        mutated = burst(state, stop - 1, 1)
        if np.array_equal(mutated[2], control(state, stop - 1, 1)[2]):
            _die(f"no mutation before shutoff in {name}")
        # The second window crosses the time of the next burst, had it stayed on.
        for start in (stop, stop + period - 10):
            actual, expected = after(mutated, start, 20), control(mutated, start, 20)
            for x, y in zip(actual, expected, strict=True):
                if np.asarray(x).tobytes() != np.asarray(y).tobytes():
                    _die(f"post-shutoff transition differs from control in {name}")
            audit(name, mutated[0], *actual)
        if np.array_equal(burst(mutated, start, 20)[2], expected[2]):
            _die(f"shutoff comparison is insensitive to mutation in {name}")
    return max(drifts)


def run_engine_checks() -> str:
    try:
        import jax
        import scipy  # noqa: F401
    except ModuleNotFoundError as exc:
        _die(f"--engine requires jax and scipy ({exc.name} missing); install requirements.txt")
    jax.config.update("jax_enable_x64", True)
    from climate import run as climate
    from dragnet import confirm as cf
    from dragnet import sweep as sw
    from engine import neural_field as nf

    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "confirm.json"
        if cf.score(CONFIRM_BUNDLE / "collected", out) != 0:
            _die("dragnet.confirm.score rejected a recorded run")
        require_match(_json(out), _json(CONFIRM_BUNDLE / "scoring/confirm.json"),
                      "dragnet.confirm.score")

    # Compilation dominates these short scans, so skip the expensive optimizer passes.
    flag = "jax_disable_most_optimizations"
    previous = jax.config.read(flag)
    try:
        jax.config.update(flag, True)
        drift = _check_physics(climate, cf, sw, nf)
    finally:
        jax.config.update(flag, previous)
    return (f"confirm.score matched, 4 interactions max drift {drift:.1e}, "
            "2 shutoff arms bit-identical to controls")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--engine", action="store_true",
                    help="also run dragnet.confirm.score and live JAX physics checks")
    args = ap.parse_args(argv)

    def passed(label, detail):
        print(f"  [PASS] {label:<26} {detail}", flush=True)

    passed("sweep checksums", f"{verify_bundle_checksums(SWEEP_BUNDLE, 329)} files verified")
    passed("confirmation checksums", f"{verify_bundle_checksums(CONFIRM_BUNDLE, 149)} files verified")
    passed("sweep sources",
           f"{verify_sources(SWEEP_BUNDLE, 'dragnet/guest_shard.sh')} files match the manifest")
    passed("confirmation sources",
           f"{verify_sources(CONFIRM_BUNDLE, 'dragnet/guest_confirm.sh')} files match the manifest")
    passed("sweep rescore", f"{check_sweep(SWEEP_BUNDLE)} runs matched committed leaderboard.json")
    passed("confirmation recount", f"{check_confirm(CONFIRM_BUNDLE)} runs matched both committed scorers")
    check_corruption_control()
    passed("corruption control", "1-byte flip rejected with exit 2")
    if args.engine:
        passed("engine checks", run_engine_checks())
    print("ALL CHECKS PASSED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
