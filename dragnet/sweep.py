"""Run a strided shard of the 96 experiments or score collected records."""
import argparse
from dataclasses import asdict, dataclass, replace
from functools import lru_cache
from itertools import product
import json
import math
import os
from pathlib import Path
import selectors
import time

import jax
import jax.numpy as jnp
import numpy as np
from scipy import ndimage

from climate import run as climate
from engine import neural_field as nf
from engine import nutrient as nu
from engine.mutation import mutate_genome


MUT_MODES = ("steady_low", "steady_high", "eat_low", "eat_high",
             "border_low", "border_high", "burst_mild", "burst_wild")
INTERACT_MODES = ("push_k6", "push_k16", "fusion_block", "chase_run")
SENSE_MODES = ("forage", "climate", "fixed69")
CHUNK = 200
POC_STEPS = 200


@dataclass(frozen=True)
class Combo:
    combo_id: int
    combo_code: str
    mut_mode: str
    interact_mode: str
    sense_mode: str


COMBOS = tuple(Combo(i, f"c{i:03d}", *modes) for i, modes in
               enumerate(product(MUT_MODES, INTERACT_MODES, SENSE_MODES)))


@lru_cache(None)
def _gaussian(size, sigma, unit_noise=False):
    x = np.arange(size)
    d2 = np.minimum(x, size - x) ** 2
    kernel = np.exp(-(d2[:, None] + d2) / (2 * sigma**2))
    kernel /= np.linalg.norm(kernel) if unit_noise else kernel.sum()
    return np.fft.rfft2(kernel)


def _chase_velocity(A, G, cfg):
    g = G[:8]
    rotated = jnp.stack([-g[1], g[0], -g[3], g[2], -g[5], g[4], -g[7], g[6]])
    kernel = nf._repulsion_khat(A.shape[-1], float(cfg.repulsion_radius))
    kag = jnp.fft.irfft2(jnp.fft.rfft2(A.sum(0) * g) * kernel, s=A.shape[-2:])
    return tuple(6.0 * (rotated * grad).sum(0) for grad in nf._grad2(kag))


def _chase_flow(E, gain, theta, A, cfg, G):
    # Mirror flow_field so chase and repulsion share the same speed limit.
    ey, ex = nf._grad2(E)
    ay, ax = nf._grad2(A.sum(0))
    fy, fx = nf._grad2(nf.foreign_mass_field(A, G, cfg))
    cy, cx = _chase_velocity(A, G, cfg)
    c, s = jnp.cos(theta), jnp.sin(theta)
    vy = gain * (c * ey - s * ex) - cfg.alpha * ay - cfg.repulsion_kappa * fy + cy
    vx = gain * (s * ey + c * ex) - cfg.alpha * ax - cfg.repulsion_kappa * fx + cx
    dy, dx = cfg.dt * vy, cfg.dt * vx
    mag = jnp.sqrt(dy**2 + dx**2) + nf.EPS
    scale = cfg.max_step * jnp.tanh(mag / cfg.max_step) / mag
    return dy * scale, dx * scale


def _fusion_block(A, G, dy, dx, cfg):
    # Keep the engine's exact mass loop. XLA drops its unused genome output.
    moved, _ = nf.reintegrate(A, G, dy, dx, cfg)
    A, G, dy, dx = jax.lax.optimization_barrier((A, G, dy, dx))
    occupied = A.sum(0) > 0.05
    resident = G[:8]
    num_c = num_s = jnp.zeros_like(resident)
    den_c = den_s = jnp.zeros_like(occupied, dtype=A.dtype)
    offsets = range(-cfg.window, cfg.window + 1)
    for i, j in product(offsets, repeat=2):
        def roll(x):
            return jnp.roll(x, (i, j), axis=(-2, -1))

        wy = jnp.clip(1 - jnp.abs(i - roll(dy)), 0, 1)
        wx = jnp.clip(1 - jnp.abs(j - roll(dx)), 0, 1)
        arriving = (wy * wx * roll(A)).sum(0)
        source = roll(resident)
        d2 = ((source - resident)**2).sum(0)
        weight = arriving * jnp.where(occupied, jnp.exp(-d2 / 0.15), 1.0)
        num_c = num_c + weight * source
        den_c = den_c + weight
        num_s = num_s + arriving * source
        den_s = den_s + arriving
    fallback = jnp.where(den_s > 1e-30, num_s / jnp.maximum(den_s, 1e-30), resident)
    genes = jnp.where(den_c > 1e-12, num_c / jnp.maximum(den_c, 1e-12), fallback)
    return moved, jnp.concatenate((genes, jnp.zeros_like(G[8:])))


def _mutate(mode, A, G, key, t, pre, eaten, r):
    # Transport preserves the zero tag and none of these rules writes to it.
    if mode.startswith("steady"):
        rate = 5e-4 if mode == "steady_low" else 3e-3
        return mutate_genome(A, G, jax.random.fold_in(key, t), 8, rate, 0.05, 1.0)

    period = {"burst_mild": 500, "burst_wild": 250}.get(mode, 10)

    def fire(_):
        draw = jax.random.fold_in(key, t)
        mask = A.sum(0) > 0.05
        n = A.shape[-1]
        if mode.startswith("burst"):
            sigma, radius = (0.35, 10.) if period == 500 else (0.70, 12.)
            center, vector = jax.random.split(draw)
            coords = jax.random.randint(center, (2,), 0, n)
            d = jnp.abs(jnp.arange(n) - coords[:, None])
            y2, x2 = jnp.minimum(d, n - d)**2
            env = jnp.exp(-(y2[:, None] + x2) / (2 * radius**2))
            mask &= env > 0.05
            change = sigma * jax.random.normal(vector, (8,))[:, None, None] * env
        else:
            noise = jax.random.normal(draw, G[:8].shape)
            smooth = jnp.fft.irfft2(jnp.fft.rfft2(noise) * _gaussian(n, 3., True), s=(n, n))
            if mode.startswith("eat"):
                sigma = 0.02 if mode == "eat_low" else 0.08
                rate = jnp.clip(eaten / (r.food.uptake * jnp.maximum(pre, 0.3)), 0, 1)
            else:
                sigma = 0.025 if mode == "border_low" else 0.09
                rate = jnp.tanh(nf.foreign_mass_field(A, G, r.cfg) / 0.05)
            change = sigma * rate * smooth
        genes = jnp.where(mask, jnp.clip(G[:8] + change, -1., 1.), G[:8])
        return jnp.concatenate((genes, G[8:]))

    return jax.lax.cond((t + 1) % period == 0, fire, lambda _: G, None)


def _simulation(r, combo):
    """Build one compiled scan per worker. Start and length are dynamic scalars."""
    signal, _ = climate._read_signal()
    arm = "loop3_slow" if combo.sense_mode == "climate" else "fixed69"
    rule, _ = climate._rule(r, arm, signal)
    key = jax.random.PRNGKey(100_000 + r.seed * 1000 + combo.combo_id)
    cfg = replace(r.cfg, repulsion_kappa=16.) if combo.interact_mode == "push_k16" else r.cfg
    flow = _chase_flow if combo.interact_mode == "chase_run" else nf.flow_field
    move = _fusion_block if combo.interact_mode == "fusion_block" else nf.reintegrate

    def step(state, t):
        A, G, F, m = state
        if combo.sense_mode == "forage":
            raw = nf.food_features(F, r.p, r.w.bank, cfg)
            features = raw - raw.mean(axis=(-2, -1), keepdims=True)
        else:
            if rule.tau is not None:
                m = m + (climate._gbar(A, G) - m) / rule.tau
            smell = climate._smell(rule, m)
            features = jnp.broadcast_to(smell[:, None, None], (32, *F.shape))
        U = nf.perceive(A, *r.w.bank)
        motor = nf.sensorimotor(U, A, G, r.w.light, r.p, cfg, features)
        dy, dx = flow(*motor, A, cfg, G)
        A, G = move(A, G, dy, dx, cfg)
        pre = A.sum(0)
        eaten = nu.uptake(pre, F, r.food)
        A, F, _, _ = nu.react_stats(A, F, r.food)
        F = nu.diffuse(F, r.food.diffusion)
        G = _mutate(combo.mut_mode, A, G, key, t, pre, eaten, r)
        return A, G, F, m

    @jax.jit
    def advance(state, start, count):
        def body(carry, i):
            return jax.lax.cond(i < count, step, lambda x, t: x, carry, start + i), None

        return jax.lax.scan(body, state, jnp.arange(CHUNK))[0]

    # jnp.full can produce weakly typed initial food. Match the scan output
    # types so the timed call uses the executable compiled during warmup.
    initial = tuple(jnp.asarray(x, dtype=jnp.float64) for x in climate._start(r, rule))
    return initial, advance


def _bodies(mass):
    """Merge labels touching opposite edges, including diagonal contacts."""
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
    weights = np.bincount(labels.ravel(), mass.ravel())
    merged = np.bincount([root(i) for i in range(count + 1)], weights)
    return int(np.count_nonzero(merged[1:] >= 5.0))


def _kinds(g, weights):
    remaining = np.argsort(-weights, kind="stable")
    threshold = 0.03 * weights.sum()
    count = 0
    while remaining.size and weights[remaining].sum() >= threshold:
        delta = g[remaining] - g[remaining[0]]
        near = np.einsum("ij,ij->i", delta, delta) <= 0.38**2
        count += int(weights[remaining[near]].sum() >= threshold)
        remaining = remaining[~near]
    return count


def _measure(r, A, G, F):
    mass = A.sum(0)
    body = mass.sum()
    genes = G[:8]
    gbar = (mass * genes).sum((1, 2)) / body if body else np.zeros(8)
    var = (mass * (genes - gbar[:, None, None])**2).sum() / body if body else 0.
    stack = np.concatenate((mass[None], mass * genes))
    smooth = np.fft.irfft2(np.fft.rfft2(stack) * _gaussian(mass.shape[0], 2.), s=mass.shape)
    mask = mass > 0.2
    weights = mass[mask]
    g = (smooth[1:, mask] / smooth[0, mask]).T
    length = np.linalg.norm(g, axis=1)
    perp = g - np.outer(g @ r.u, r.u) - np.outer(g @ r.v, r.v)
    evolved = (np.linalg.norm(perp, axis=1) > 0.25) & (length > 0.35)
    distances = np.linalg.norm(g[:, None] - r.founders, axis=2)
    novel = (distances.min(axis=1) > 0.50) & (length > 0.45)
    hist = np.zeros((8, 40))
    if weights.size:
        for i in range(8):
            hist[i] = np.histogram(g[:, i], 40, (-1.2, 1.2), weights=weights)[0] / weights.sum()
    return dict(body=body, food=F.sum(), gbar=gbar, gvar_8d=var,
                kinds_8d=_kinds(g, weights), n_bodies=_bodies(mass), hist_8d=hist,
                off_plane_share=weights[evolved].sum() / weights.sum() if weights.size else 0.,
                non_founder_share=weights[novel].sum() / weights.sum() if weights.size else 0.)


def _save(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, allow_nan=False) + "\n")


def _run(r, combo, initial, advance, args):
    started = time.monotonic()
    folder = Path(args.out) / "records" / combo.combo_code
    folder.mkdir(parents=True, exist_ok=True)
    sample, frame = (args.steps // 2,) * 2 if args.poc else (2000, 10000)
    rows, frames = [], []
    state = initial
    t = 0
    max_drift = 0.
    reason = None
    while True:
        A, G, F, m = map(np.asarray, state)
        body = A.sum()
        drift = abs(body + F.sum() - r.total0) / r.total0
        if np.isfinite(drift):
            max_drift = max(max_drift, float(drift))
        if not all(np.isfinite(x).all() for x in (A, G, F, m)):
            reason = "nonfinite"
        elif body <= 0:
            reason = "extinct"
        elif drift > 1e-9:
            reason = "conservation"
        if reason:
            break
        if t % sample == 0 or t == args.steps:
            rows.append(dict(t=t, **_measure(r, A, G, F)))
        if t % frame == 0 or t == args.steps:
            frames.append(dict(t=t, A=A.astype("f2"), G=G[:8].astype("f2"), F=F.astype("f2")))
        if t and t % 20000 == 0:
            print(f"shard={args.shard} combo={combo.combo_code} step={t}/{args.steps}", flush=True)
        if t == args.steps:
            break
        count = min(CHUNK, sample, args.steps - t)
        state = advance(state, t, count)
        t += count
    hashes = {}
    for name, entries in (("series.npz", rows), ("frames.npz", frames)):
        path = folder / name
        np.savez_compressed(path, **{k: np.stack([e[k] for e in entries]) for k in entries[0]})
        hashes[name] = climate._sha_file(path)
    _save(folder / "meta.json", dict(**asdict(combo), world=r.seed, steps=args.steps,
                                     invalid=bool(reason), reason=reason, max_drift=max_drift,
                                     wall_seconds=time.monotonic() - started, sha256=hashes))


def _worker(core, index, payload):
    """Called by the climate bootstrap after it has set CPU affinity."""
    args = argparse.Namespace(**json.loads(payload))
    if os.sched_getaffinity(0) != {core}:
        raise RuntimeError("worker affinity mismatch")
    combo = COMBOS[int(index)]
    r = climate._build(args.world)
    initial, advance = _simulation(r, combo)
    if args.gate:
        warm = jax.block_until_ready(advance(initial, 0, 50))
        print("ready", flush=True)
        if input() != "time":
            raise RuntimeError("missing timing release")
        start = time.monotonic()
        jax.block_until_ready(advance(warm, 50, CHUNK))
        print(time.monotonic() - start, flush=True)
        if input() != "run":
            return
    _run(r, combo, initial, advance, args)


def _batch(args, combos, cores, check, gate):
    workers = {}
    try:
        payload = json.dumps(dict(vars(args), gate=gate))
        for core, combo in zip(cores, combos):
            workers[combo.combo_code] = climate._spawn(
                core, str(combo.combo_id), payload, climate._worker_env(), module="dragnet.sweep")
        if gate:
            deadline = time.time() + 600
            for proc in workers.values():
                if climate._receive(proc, deadline) != "ready":
                    raise RuntimeError("bad worker handshake")
            climate._release(workers, "time")
            times = {code: float(climate._receive(p, deadline)) for code, p in workers.items()}
            rate = max(times.values()) * 5.
            batches = math.ceil(len(check["combos"]) / len(cores))
            required = batches * rate * args.steps / 1000 + 240
            passed = rate <= 50. and (args.deadline is None or time.time() + required <= args.deadline)
            check.update(timing_passed=passed, timing_sec_per_1k=rate, timed_seconds=times,
                         required_seconds=required)
            _save(Path(args.out) / "shard_check.json", check)
            if not passed:
                return False
            climate._release(workers, "run")

        # Relay each worker's progress as it arrives.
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
            raise RuntimeError("shard worker failed")
        return True
    finally:
        for proc in workers.values():
            if proc.poll() is None:
                proc.kill()
            proc.wait()
            proc.stdin.close()
            proc.stdout.close()


def shard(args):
    if args.poc:
        args.shard, args.num_shards, args.steps = 0, 32, POC_STEPS
    elif os.environ.get("OSCILLIS_DRAGNET_APPROVED") != "YES":
        raise PermissionError("production requires OSCILLIS_DRAGNET_APPROVED=YES")
    if not 0 <= args.shard < min(args.num_shards, 96) or args.steps <= 0:
        raise ValueError("invalid shard or steps")
    combos = COMBOS[args.shard::args.num_shards]
    cores = sorted(os.sched_getaffinity(0))[:min(8, len(combos))]
    check = dict(**vars(args), cores=cores, combos=[c.combo_code for c in combos],
                 timing_passed=args.poc, timing_sec_per_1k=None, completed=False)
    for i in range(0, len(combos), len(cores)):
        if not _batch(args, combos[i:i + len(cores)], cores, check, i == 0 and not args.poc):
            return 75
    check.update(completed=True, passed=True)
    _save(Path(args.out) / "shard_check.json", check)
    return 0


def _score(folder):
    meta = json.loads((folder / "meta.json").read_text())
    with np.load(folder / "series.npz") as series:
        late = series["t"] >= 0.6 * meta["steps"]
        cdf = series["hist_8d"][late].cumsum(axis=-1)
        churn = float(np.abs(np.diff(cdf, axis=0)).mean()) if len(cdf) >= 2 else 0.
        kinds = series["kinds_8d"]
        mean = float(kinds[late].mean()) if late.any() else 0.
        row = dict(meta, churn_8d=churn, kinds_late_mean=mean, kinds_end=int(kinds[-1]),
                   gvar_end=float(series["gvar_8d"][-1]), body_end=float(series["body"][-1]),
                   off_plane_end=float(series["off_plane_share"][-1]),
                   non_founder_end=float(series["non_founder_share"][-1]),
                   bodies_end=int(series["n_bodies"][-1]))
    if meta["invalid"] or row["body_end"] < 200:
        trash = "dead_or_invalid"
    elif row["kinds_end"] < 2 or row["gvar_end"] < 0.04:
        trash = "melted_soup"
    elif churn < 0.0025:
        trash = "frozen"
    else:
        trash = None
    score = churn * (1 + 0.5 * min(mean, 6)) * (
        1 + row["off_plane_end"] + 0.5 * row["non_founder_end"])
    return dict(row, score=score, trashed=trash)


def _counts(rows):
    counts = {reason: sum(r["trashed"] == reason for r in rows)
              for reason in ("dead_or_invalid", "melted_soup", "frozen")}
    return dict(total=len(rows), survivors=len(rows) - sum(counts.values()), **counts)


def score(collected, output):
    folders = [p.parent for pattern in ("records/c*/meta.json", "shard-*/records/c*/meta.json")
               for p in Path(collected).glob(pattern)]
    rows = sorted(map(_score, folders),
                  key=lambda r: (r["trashed"] is not None, -r["score"], r["combo_code"]))
    survivors = [row for row in rows if row["trashed"] is None]
    summary = _counts(rows)
    for field in ("mut_mode", "interact_mode", "sense_mode"):
        summary["by_" + field] = {mode: _counts([r for r in rows if r[field] == mode])
                                  for mode in sorted({r[field] for r in rows})}
    _save(Path(output), dict(summary=summary, survivors=survivors,
                             top10=survivors[:10], all_combos=rows))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    run = commands.add_parser("shard")
    run.add_argument("--out", required=True)
    run.add_argument("--shard", type=int, default=0)
    run.add_argument("--num-shards", type=int, default=12)
    run.add_argument("--world", type=int, default=78)
    run.add_argument("--steps", type=int, default=100_000)
    run.add_argument("--deadline", type=float)
    run.add_argument("--poc", action="store_true")
    rank = commands.add_parser("score")
    rank.add_argument("collected")
    rank.add_argument("output")
    args = parser.parse_args(argv)
    if args.command == "shard":
        return shard(args)
    score(args.collected, args.output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
