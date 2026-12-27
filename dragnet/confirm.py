"""Run or score the five-world Flux-Lenia confirmation study."""
import argparse
from dataclasses import asdict, dataclass, replace
from functools import lru_cache
import json
import math
import os
from pathlib import Path
import selectors
import time
from zipfile import BadZipFile
import zlib

import jax
import jax.numpy as jnp
import numpy as np
from scipy import ndimage

from climate import run as climate
from dragnet import sweep
from engine import neural_field as nf
from engine import nutrient as nu

WORLDS = (81, 82, 83, 84, 85)
STEPS = 300_000
POC_WORLD = 904


@dataclass(frozen=True)
class Arm:
    arm_idx: int
    arm: str
    mut_mode: str
    shutoff_step: int | None
    interact_mode: str
    sense_mode: str
    primary_control: str | None = None


ARMS = (
    Arm(0, "border_chase_forage", "border_high", None, "chase_run", "forage", "ctrl_chase_forage"),
    Arm(1, "border_chase_climate", "border_high", None, "chase_run", "climate", "ctrl_chase_climate"),
    Arm(2, "shutoff_chase_climate", "burst_wild", 50_000, "chase_run", "climate", "ctrl_chase_climate"),
    Arm(3, "shutoff_fusion_fixed69", "burst_mild", 50_000, "fusion_block", "fixed69", "ctrl_fusion_fixed69"),
    Arm(4, "ctrl_chase_forage", "none", None, "chase_run", "forage"),
    Arm(5, "ctrl_chase_climate", "none", None, "chase_run", "climate"),
    Arm(6, "ctrl_fusion_fixed69", "none", None, "fusion_block", "fixed69"),
    Arm(7, "ctrl_border_push_forage", "border_high", None, "push_k6", "forage"),
)
BY_NAME = {a.arm: a for a in ARMS}
PRIMARY_CONTROL = {a.arm: a.primary_control for a in ARMS if a.primary_control}
TREATMENTS = tuple(PRIMARY_CONTROL)
POC_ARMS = (ARMS[0], ARMS[2], ARMS[5])


def _effective(arm, poc):
    return replace(arm, shutoff_step=200) if poc and arm.shutoff_step else arm


def _active(arm, t):
    return (t > 0) & (arm.mut_mode != "none") & (
        True if arm.shutoff_step is None else t <= arm.shutoff_step)


def _simulation(r):
    """Share each compiled scan across arms that use the same transition."""
    signal, _ = climate._read_signal()

    @lru_cache(None)
    def build(arm):
        sense = "loop3_slow" if arm.sense_mode == "climate" else "fixed69"
        rule, _ = climate._rule(r, sense, signal)
        flow = sweep._chase_flow if arm.interact_mode == "chase_run" else nf.flow_field
        move = sweep._fusion_block if arm.interact_mode == "fusion_block" else nf.reintegrate
        if arm.mut_mode != "none":
            key = jax.random.PRNGKey(500_000 + r.seed * 1000 + arm.arm_idx)

        def step(state, t):
            A, F, G, m = state
            if arm.sense_mode == "forage":
                raw = nf.food_features(F, r.p, r.w.bank, r.cfg)
                features = raw - raw.mean(axis=(-2, -1), keepdims=True)
            else:
                if rule.tau is not None:
                    m = m + (climate._gbar(A, G) - m) / rule.tau
                smell = climate._smell(rule, m)
                features = jnp.broadcast_to(smell[:, None, None], (32, *F.shape))
            U = nf.perceive(A, *r.w.bank)
            motor = nf.sensorimotor(U, A, G, r.w.light, r.p, r.cfg, features)
            dy, dx = flow(*motor, A, r.cfg, G)
            A, G = move(A, G, dy, dx, r.cfg)
            A, F, _, _ = nu.react_stats(A, F, r.food)
            F = nu.diffuse(F, r.food.diffusion)
            # This branch is static at trace time. Neither bursts nor border
            # mutation uses the pre-reaction mass or the uptake field.
            if arm.mut_mode != "none":
                G = sweep._mutate(arm.mut_mode, A, G, key, t, None, None, r)
            return A, F, G, m

        @jax.jit
        def advance(state, start, count):
            def body(carry, i):
                result = jax.lax.cond(i < count, step, lambda x, t: x, carry, start + i)
                return result, None
            return jax.lax.scan(body, state, jnp.arange(sweep.CHUNK))[0]

        A, G, F, m = climate._start(r, rule)
        initial = tuple(jnp.asarray(x, dtype=jnp.float64) for x in (A, F, G, m))
        return initial, advance

    def select(arm, start):
        if arm.shutoff_step is not None and start >= arm.shutoff_step:
            arm = BY_NAME[arm.primary_control]
        # The effective stop changes scheduling only, never the compiled step.
        return build(BY_NAME[arm.arm])

    return select


def _species(genes, weights, fraction):
    remaining = np.argsort(-weights, kind="stable")
    threshold = fraction * weights.sum()
    count = 0
    while remaining.size and weights[remaining].sum() >= threshold:
        delta = genes[remaining] - genes[remaining[0]]
        near = np.einsum("ij,ij->i", delta, delta) <= 0.38**2
        count += int(weights[remaining[near]].sum() >= threshold)
        remaining = remaining[~near]
    return count


def _bodies(mass, genes):
    """Join diagonal and direct contacts across both seams before filtering."""
    labels, count = ndimage.label(mass > 0.2, np.ones((3, 3)))
    parent = list(range(count + 1))

    def root(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for grid in (labels, labels.T):
        for shift in (-1, 0, 1):
            for a, b in zip(grid[0], np.roll(grid[-1], shift)):
                if a and b:
                    parent[root(a)] = root(b)
    pixels = np.flatnonzero(labels)
    if not pixels.size:
        return 0, 0, 0.
    ids = np.array([root(i) for i in range(count + 1)])[labels.ravel()[pixels]]
    weights = mass.ravel()[pixels]
    totals = np.bincount(ids, weights)
    first = np.full(totals.size, mass.size)
    np.minimum.at(first, ids, pixels)
    keep = np.flatnonzero(totals >= 5.)
    if not keep.size:
        return 0, 0, 0.
    keep = keep[np.lexsort((first[keep], -totals[keep]))]
    g = genes[:8].reshape(8, -1)[:, pixels]
    sums = np.stack([np.bincount(ids, weights * row) for row in g])
    means = sums / np.where(totals > 0, totals, 1.)
    squared = ((g - means[:, ids])**2).sum(axis=0)
    masses = totals[keep]
    sd = np.sqrt(np.bincount(ids, weights * squared)[keep] / masses)
    return len(keep), _species(means[:, keep].T, masses, .01), float(np.average(sd, weights=masses))


def _measure(r, A, F, G):
    row = sweep._measure(r, A, G, F)
    row["kinds_3pct"] = row.pop("kinds_8d")
    mass = A.sum(0)
    mask = mass > .2
    stack = np.concatenate((mass[None], mass * G[:8]))
    smooth = np.fft.irfft2(np.fft.rfft2(stack) * sweep._gaussian(len(mass), 2.), s=mass.shape)
    row["kinds_1pct"] = _species((smooth[1:, mask] / smooth[0, mask]).T, mass[mask], .01) if mask.any() else 0
    row["n_bodies"], row["body_species_1pct"], row["within_body_sd"] = _bodies(mass, G)
    return row


def _run(r, arm, select, args):
    started = time.monotonic()
    folder = Path(args.out) / "records" / arm.arm
    folder.mkdir(parents=True, exist_ok=True)
    sample, frame = (100, 200) if args.poc else (5000, 25000)
    state, _ = select(arm, 0)
    rows, frames = [], []
    t, max_drift, reason = 0, 0., None
    while True:
        A, F, G, m = map(np.asarray, state)
        drift = abs(A.sum() + F.sum() - r.total0) / r.total0
        if np.isfinite(drift):
            max_drift = max(max_drift, float(drift))
        if not all(np.isfinite(x).all() for x in (A, F, G, m)):
            reason = "nonfinite"
        elif drift > 1e-9:
            reason = "conservation"
        if reason:
            break
        if t % sample == 0 or t == args.steps:
            rows.append(dict(t=t, mut_active=int(_active(arm, t)), **_measure(r, A, F, G)))
        if t % frame == 0 or t == args.steps:
            frames.append(dict(t=t, A=A.astype("f2"), F=F.astype("f2"), G=G[:8].astype("f2")))
        if t and t % 25000 == 0:
            print(f"world={r.seed} arm={arm.arm} step={t}/{args.steps}", flush=True)
        if t == args.steps:
            break
        end = min(t + sweep.CHUNK, (t // sample + 1) * sample, args.steps)
        if arm.shutoff_step is not None and t < arm.shutoff_step:
            end = min(end, arm.shutoff_step)
        _, advance = select(arm, t)
        state = advance(state, t, end - t)
        t = end

    hashes = {}
    for name, entries in (("series.npz", rows), ("frames.npz", frames)):
        path = folder / name
        np.savez_compressed(path, **{k: np.stack([e[k] for e in entries]) for k in entries[0]})
        hashes[name] = climate._sha_file(path)
    sweep._save(folder / "meta.json", dict(**asdict(arm), world=r.seed, steps=args.steps,
                recorded_steps=rows[-1]["t"], invalid=bool(reason), reason=reason,
                max_drift=max_drift, wall_seconds=time.monotonic() - started, sha256=hashes))


def _worker(core, index, payload):
    if os.sched_getaffinity(0) != {core}:
        raise RuntimeError("worker affinity mismatch")
    args = argparse.Namespace(**json.loads(payload))
    arm = ARMS[int(index)]
    r = climate._build(args.world)
    select = _simulation(r)
    initial, advance = select(arm, 0)
    warm = jax.block_until_ready(advance(initial, 0, 50))
    print("ready", flush=True)
    if input() != "time":
        raise RuntimeError("missing timing release")
    start = time.monotonic()
    jax.block_until_ready(advance(warm, 50, 200))
    print(time.monotonic() - start, flush=True)
    if input() == "run":
        _run(r, arm, select, args)


def _batch(args, check):
    cores = sorted(os.sched_getaffinity(0))[:8]
    if len(cores) != 8:
        raise RuntimeError("production requires eight cores")
    workers = {}
    try:
        for core, arm in zip(cores, ARMS):
            workers[arm.arm] = climate._spawn(core, str(arm.arm_idx), json.dumps(vars(args)),
                                              climate._worker_env(), module="dragnet.confirm")
        deadline = time.time() + 600
        for proc in workers.values():
            if climate._receive(proc, deadline) != "ready":
                raise RuntimeError("bad worker handshake")
        climate._release(workers, "time")
        times = [float(climate._receive(p, deadline)) for p in workers.values()]
        rate = max(times) * 5.
        finish = time.time() + rate * (args.steps / 1000) + 300
        check.update(timing_sec_per_1k=rate, timing_passed=rate <= 38. and (
            args.deadline is None or finish <= args.deadline))
        if not check["timing_passed"]:
            return False
        climate._release(workers, "run")
        with selectors.DefaultSelector() as streams:
            for proc in workers.values():
                streams.register(proc.stdout, selectors.EVENT_READ)
            while streams.get_map():
                for key, _ in streams.select():
                    line = key.fileobj.readline()
                    if line:
                        print(line, end="", flush=True)
                    else:
                        streams.unregister(key.fileobj)
        if any(p.wait() for p in workers.values()):
            raise RuntimeError("confirmation worker failed")
        return True
    finally:
        for proc in workers.values():
            if proc.poll() is None:
                proc.kill()
            proc.wait()
            proc.stdin.close()
            proc.stdout.close()


def world(args):
    arms = ARMS
    if args.poc:
        args.world, args.steps = POC_WORLD, 400
        if args.arms:
            arms = tuple(BY_NAME[name] for name in args.arms.split(","))
        elif not args.all_arms:
            arms = POC_ARMS
    elif os.environ.get("OSCILLIS_CONFIRM_APPROVED") != "YES":
        raise PermissionError("production requires OSCILLIS_CONFIRM_APPROVED=YES")
    elif args.world not in WORLDS or args.steps <= 0 or args.arms:
        raise ValueError("expected a study world, all arms and positive steps")
    check = dict(world=args.world, steps=args.steps, arms=[a.arm for a in arms],
                 passed=False, completed=False, timing_passed=args.poc,
                 timing_sec_per_1k=None, x64=True)
    path = Path(args.out) / "world_check.json"
    if args.poc:
        r = climate._build(args.world)
        select = _simulation(r)
        for arm in arms:
            _run(r, _effective(arm, True), select, args)
    elif not _batch(args, check):
        sweep._save(path, check)
        return 75
    check.update(completed=True, passed=True)
    sweep._save(path, check)
    return 0


def _emd_seq(hist):
    cdf = np.cumsum(hist, axis=2)
    return float(np.mean(np.abs(cdf[1:] - cdf[:-1])))


def _score_row(root, w, arm):
    invalid = dict(world=w, arm=arm.arm, invalid=True, status="invalid", body_end=0.,
                   churn_mid=0., churn_late=0., gvar_end=0., gvar_late_mean=0.,
                   kinds_1pct_late_mean=0., kinds_1pct_end=0, kinds_3pct_end=0,
                   body_species_1pct_late_mean=0., body_species_1pct_end=0,
                   within_body_sd_end=0., bodies_end=0, off_plane_end=0., non_founder_end=0.)
    folder = root / f"world-{w}" / "records" / arm.arm
    path = folder / "series.npz"
    try:
        meta = json.loads((folder / "meta.json").read_text())
        steps = meta["steps"]
        arm = _effective(arm, w == POC_WORLD or steps == 400)
        if (meta["invalid"] is not False or meta["recorded_steps"] != steps
                or not math.isfinite(meta["max_drift"]) or meta["max_drift"] > 1e-9
                or meta["world"] != w or meta["arm"] != arm.arm
                or meta["shutoff_step"] != arm.shutoff_step
                or climate._sha_file(path) != meta["sha256"]["series.npz"]):
            return invalid
        with np.load(path, allow_pickle=False) as data:
            s = dict(data)
        t = s["t"]
        if (t.ndim != 1 or t[-1] != steps or s["hist_8d"].shape != (len(t), 8, 40)
                or any(len(a) != len(t) or not np.isfinite(a).all() for a in s.values())
                or not np.array_equal(s["mut_active"], _active(arm, t))):
            return invalid
        late = t >= (200_000 if steps == STEPS else steps // 2)
        mid = (t >= 50_000) & (t <= 150_000) if steps == STEPS else late
        if late.sum() < 2 or mid.sum() < 2:
            return invalid
        row = dict(world=w, arm=arm.arm, invalid=False, body_end=float(s["body"][-1]),
                   churn_mid=_emd_seq(s["hist_8d"][mid]), churn_late=_emd_seq(s["hist_8d"][late]),
                   gvar_end=float(s["gvar_8d"][-1]), gvar_late_mean=float(s["gvar_8d"][late].mean()),
                   kinds_1pct_late_mean=float(s["kinds_1pct"][late].mean()),
                   kinds_1pct_end=int(s["kinds_1pct"][-1]), kinds_3pct_end=int(s["kinds_3pct"][-1]),
                   body_species_1pct_late_mean=float(s["body_species_1pct"][late].mean()),
                   body_species_1pct_end=int(s["body_species_1pct"][-1]),
                   within_body_sd_end=float(s["within_body_sd"][-1]),
                   bodies_end=int(s["n_bodies"][-1]), off_plane_end=float(s["off_plane_share"][-1]),
                   non_founder_end=float(s["non_founder_share"][-1]))
    except (OSError, EOFError, BadZipFile, zlib.error, KeyError, ValueError, TypeError,
            IndexError, OverflowError, AttributeError):
        return invalid
    if row["body_end"] < 200:
        status = "dead"
    elif (row["gvar_end"] < .04 or row["kinds_1pct_late_mean"] < 2
          or row["body_species_1pct_end"] < 2):
        status = "melted_or_single"
    elif row["churn_late"] < .005:
        status = "frozen"
    else:
        status = "churning"
    return dict(row, status=status)


def _compare(tr, ct):
    if tr["invalid"] or ct["invalid"]:
        return "invalid"
    if (tr["status"] == "churning" and tr["churn_late"] > ct["churn_late"]
            and (tr["kinds_1pct_late_mean"] > ct["kinds_1pct_late_mean"]
                 or tr["non_founder_end"] >= .50)):
        return "wins"
    return "loses"


def score(collected, output, worlds=WORLDS):
    worlds = sorted(set(worlds))
    rows = {(w, a.arm): _score_row(Path(collected), w, a) for w in worlds for a in ARMS}
    verdicts = {}
    for treatment, control in PRIMARY_CONTROL.items():
        by_world = {str(w): _compare(rows[w, treatment], rows[w, control]) for w in worlds}
        wins = list(by_world.values()).count("wins")
        if "invalid" in by_world.values():
            verdict = "invalid"
        elif wins >= math.ceil(.8 * len(worlds)):
            verdict = "confirmed"
        else:
            verdict = "partial" if wins >= 2 else "refuted"
        verdicts[treatment] = dict(verdict=verdict, wins=wins, total=len(worlds), by_world=by_world)
    synergy = dict(valid_worlds=0, chase_beats_push_churn=0, chase_beats_push_status=0)
    for w in worlds:
        chase, push = rows[w, "border_chase_forage"], rows[w, "ctrl_border_push_forage"]
        if chase["invalid"] or push["invalid"]:
            continue
        more = chase["churn_late"] > push["churn_late"]
        synergy["valid_worlds"] += 1
        synergy["chase_beats_push_churn"] += int(more)
        synergy["chase_beats_push_status"] += int(
            chase["status"] == "churning" and (push["status"] != "churning" or more))
    core = dict(worlds=worlds, verdicts=verdicts, chase_vs_push_forage=synergy, rows=list(rows.values()))
    sweep._save(Path(output), {"core": core})
    return 2 if any(row["invalid"] for row in rows.values()) else 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    run = commands.add_parser("world")
    run.add_argument("--world", type=int)
    run.add_argument("--out", required=True)
    run.add_argument("--steps", type=int, default=STEPS)
    run.add_argument("--deadline", type=float)
    run.add_argument("--poc", action="store_true")
    selection = run.add_mutually_exclusive_group()
    selection.add_argument("--arms")
    selection.add_argument("--all-arms", action="store_true")
    rank = commands.add_parser("score")
    rank.add_argument("collected")
    rank.add_argument("output")
    rank.add_argument("--worlds", type=lambda s: tuple(map(int, s.split(","))), default=WORLDS)
    args = parser.parse_args(argv)
    if args.command == "world":
        return world(args)
    return score(args.collected, args.output, args.worlds)


if __name__ == "__main__":
    raise SystemExit(main())
