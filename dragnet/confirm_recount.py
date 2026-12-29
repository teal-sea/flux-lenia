"""Independently recount the confirmation study from saved time series."""
import hashlib
import json
import math
from pathlib import Path

import numpy as np


WORLDS = (81, 82, 83, 84, 85)
ARMS = ("border_chase_forage", "border_chase_climate", "shutoff_chase_climate",
        "shutoff_fusion_fixed69", "ctrl_chase_forage", "ctrl_chase_climate",
        "ctrl_fusion_fixed69", "ctrl_border_push_forage")
CONTROLS = dict(zip(ARMS[:4], (ARMS[4], ARMS[5], ARMS[5], ARMS[6])))


def _invalid(world, arm):
    return dict(world=world, arm=arm, invalid=True, status="invalid",
                body_end=0.0, churn_mid=0.0, churn_late=0.0, gvar_end=0.0,
                gvar_late_mean=0.0, kinds_1pct_late_mean=0.0, kinds_1pct_end=0,
                kinds_3pct_end=0, body_species_1pct_late_mean=0.0,
                body_species_1pct_end=0, within_body_sd_end=0.0, bodies_end=0,
                off_plane_end=0.0, non_founder_end=0.0)


def _churn(hist):
    cumulative = np.cumsum(hist, axis=2)
    return float(np.mean(np.abs(cumulative[1:] - cumulative[:-1])))


def _read(folder, world, arm):
    meta = json.loads((folder / "meta.json").read_bytes())
    steps = meta["steps"]
    exp_shutoff = (200 if world == 904 or steps == 400 else 50_000) if arm.startswith("shutoff_") else None
    if (meta["invalid"] is not False or meta["recorded_steps"] != steps
            or meta.get("world") != world or meta.get("arm") != arm
            or meta.get("shutoff_step") != exp_shutoff
            or not math.isfinite(meta["max_drift"]) or meta["max_drift"] > 1e-9):
        raise ValueError("invalid run")
    with (folder / "series.npz").open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != meta["sha256"]["series.npz"]:
            raise ValueError("checksum mismatch")
        stream.seek(0)
        try:
            with np.load(stream, allow_pickle=False) as archive:
                series = dict(archive)
        except Exception as exc:
            # NumPy can also surface archive and decompression errors.
            raise ValueError("unreadable series") from exc
    if not all(np.isfinite(a).all() for a in series.values()):
        raise ValueError("nonfinite series")

    t = series["t"]
    late = t >= (200_000 if steps == 300_000 else steps // 2)
    mid = (t >= 50_000) & (t <= 150_000) if steps == 300_000 else late
    if t.ndim != 1 or t[-1] != steps or late.sum() < 2 or mid.sum() < 2:
        raise ValueError("incomplete series")
    active = t > 0
    if arm in ("ctrl_chase_forage", "ctrl_chase_climate", "ctrl_fusion_fixed69"):
        active[:] = False
    elif arm.startswith("shutoff_"):
        active &= t <= exp_shutoff
    if not np.array_equal(series["mut_active"], active):
        raise ValueError("unexpected mutation schedule")

    hist = series["hist_8d"]
    body = float(series["body"][-1])
    variance = float(series["gvar_8d"][-1])
    kinds = float(series["kinds_1pct"][late].mean())
    species = int(series["body_species_1pct"][-1])
    churn = _churn(hist[late])
    if body < 200:
        status = "dead"
    elif variance < 0.04 or kinds < 2 or species < 2:
        status = "melted_or_single"
    elif churn < 0.005:
        status = "frozen"
    else:
        status = "churning"
    return dict(world=world, arm=arm, invalid=False, status=status,
                body_end=body, churn_mid=_churn(hist[mid]), churn_late=churn,
                gvar_end=variance, gvar_late_mean=float(series["gvar_8d"][late].mean()),
                kinds_1pct_late_mean=kinds, kinds_1pct_end=int(series["kinds_1pct"][-1]),
                kinds_3pct_end=int(series["kinds_3pct"][-1]),
                body_species_1pct_late_mean=float(series["body_species_1pct"][late].mean()),
                body_species_1pct_end=species, within_body_sd_end=float(series["within_body_sd"][-1]),
                bodies_end=int(series["n_bodies"][-1]), off_plane_end=float(series["off_plane_share"][-1]),
                non_founder_end=float(series["non_founder_share"][-1]))


def _compare(tr, ct):
    if tr["invalid"] or ct["invalid"]:
        return "invalid"
    if (tr["status"] == "churning" and tr["churn_late"] > ct["churn_late"]
            and (tr["kinds_1pct_late_mean"] > ct["kinds_1pct_late_mean"]
                 or tr["non_founder_end"] >= 0.50)):
        return "wins"
    return "loses"


def recount(collected, worlds=WORLDS):
    worlds = sorted(worlds)
    rows = {}
    valid = faster = better = 0
    for world in worlds:
        for arm in ARMS:
            folder = Path(collected) / f"world-{world}" / "records" / arm
            try:
                rows[world, arm] = _read(folder, world, arm)
            except (OSError, ValueError, TypeError, IndexError, KeyError, OverflowError):
                rows[world, arm] = _invalid(world, arm)
        chase, push = rows[world, ARMS[0]], rows[world, ARMS[7]]
        if not chase["invalid"] and not push["invalid"]:
            valid += 1
            ahead = chase["churn_late"] > push["churn_late"]
            faster += ahead
            better += chase["status"] == "churning" and (push["status"] != "churning" or ahead)

    verdicts = {}
    for treatment, control in CONTROLS.items():
        by_world = {str(w): _compare(rows[w, treatment], rows[w, control]) for w in worlds}
        wins = list(by_world.values()).count("wins")
        if "invalid" in by_world.values():
            verdict = "invalid"
        elif wins >= math.ceil(0.8 * len(worlds)):
            verdict = "confirmed"
        elif wins >= 2:
            verdict = "partial"
        else:
            verdict = "refuted"
        verdicts[treatment] = dict(verdict=verdict, wins=wins, total=len(worlds), by_world=by_world)
    synergy = dict(valid_worlds=valid, chase_beats_push_churn=faster, chase_beats_push_status=better)
    return dict(worlds=worlds, verdicts=verdicts, chase_vs_push_forage=synergy, rows=list(rows.values()))


def main(argv=None):
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("collected", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--worlds", type=lambda s: tuple(map(int, s.split(","))), default=WORLDS)
    args = parser.parse_args(argv)
    if 904 in args.worlds or len(set(args.worlds)) != len(args.worlds):
        parser.error("exclude practice and duplicate worlds")
    core = recount(args.collected, args.worlds)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps({"core": core}, indent=2, allow_nan=False) + "\n")
    return 2 if any(row["invalid"] for row in core["rows"]) else 0


if __name__ == "__main__":
    raise SystemExit(main())
