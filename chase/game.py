"""Run one shard of the frozen chase reversal study on eight pinned workers.

    python -B -m chase.game shard --shard N --out DIR --deadline UNIX_INT [--pilot]
    python -B -m chase.game smoke --out DIR

See docs/OSCILLIS-CHASE.md. Measurements and record checks come from the earlier leagues.
Exit 75 means the timing test was too slow and no study step ran. Smoke plays two steps on
the practice layout and prints evidence that the chase multiplier does what it says.
"""
import argparse
import contextlib
from itertools import combinations
import json
import math
import os
from pathlib import Path
import sys
import time

import jax
import jax.numpy as jnp
import numpy as np

from chase import inputs
from climate import run as climate
from dragnet import confirm, sweep
from engine import neural_field as nf
from engine import nutrient as nu
from reversal import run
from timeleague.game import DIGESTS, FIELDS, _save, _valid
from tournament import game as tournament
from tournament.game import _check_neutral, _play, _relay, _steps

PRACTICE = 905
WORKERS = 8
PILOT_GAMES = 16
PROOF = 8  # Block 0 MR. Its genomes chase about 200 times harder than the block 0 LE pair.
STEPS = 30_000
PILOT_STEPS = 2_000
SAMPLE = 1_000
ARMS = inputs.MULTIPLIERS
REPEAT_TOL = 1e-12
MATCH_TOL = 1e-12
ACTIVE = 1e-6


def _flow(E, gain, theta, A, cfg, G, multiplier):
    """Mirror sweep._chase_flow. Only the chase velocity is multiplied, before the speed limit."""
    ey, ex = nf._grad2(E)
    ay, ax = nf._grad2(A.sum(0))
    fy, fx = nf._grad2(nf.foreign_mass_field(A, G, cfg))
    cy, cx = (multiplier * v for v in sweep._chase_velocity(A, G, cfg))
    c, s = jnp.cos(theta), jnp.sin(theta)
    vy = gain * (c * ey - s * ex) - cfg.alpha * ay - cfg.repulsion_kappa * fy + cy
    vx = gain * (s * ey + c * ex) - cfg.alpha * ax - cfg.repulsion_kappa * fx + cx
    dy, dx = cfg.dt * vy, cfg.dt * vx
    mag = jnp.sqrt(dy**2 + dx**2) + nf.EPS
    scale = cfg.max_step * jnp.tanh(mag / cfg.max_step) / mag
    return dy * scale, dx * scale


def _motor(r, A, F, G):
    raw = nf.food_features(F, r.p, r.w.bank, r.cfg)
    features = raw - raw.mean(axis=(-2, -1), keepdims=True)
    U = nf.perceive(A, *r.w.bank)
    return nf.sensorimotor(U, A, G, r.w.light, r.p, r.cfg, features)


def _finish(r, A, F, G, dy, dx):
    A, G = nf.reintegrate(A, G, dy, dx, r.cfg)
    A, F, _, _ = nu.react_stats(A, F, r.food)
    return A, nu.diffuse(F, r.food.diffusion), G


def _compile(r):
    """The ctrl_chase_forage step of dragnet.confirm. One executable serves all three arms."""
    def step(state, multiplier):
        A, F, G, m = state
        dy, dx = _flow(*_motor(r, A, F, G), A, r.cfg, G, multiplier)
        return *_finish(r, A, F, G, dy, dx), m

    @jax.jit
    def advance(state, start, count, multiplier):
        def body(carry, i):
            return jax.lax.cond(i < count, lambda x: step(x, multiplier), lambda x: x, carry), None
        return jax.lax.scan(body, state, jnp.arange(sweep.CHUNK))[0]

    return advance


def _bind(advance, multiplier):
    """Fix the multiplier. Always a float, so that no arm triggers another compilation."""
    value = float(multiplier)
    return lambda state, start, count: advance(state, start, count, value)


def _start(r, game, starts):
    """Send archived arrays to the device. Only the practice layout is generated here."""
    if game["seed"] == PRACTICE:
        return tournament._start(r, game)
    A, F, sites = starts[game["seed"]]
    fields = A, F, inputs.genome_field(A, sites, game), np.zeros(8)
    return tuple(jnp.array(x, dtype=jnp.float64) for x in fields)


def _digests(state):
    """Hash the initial fields as read back from the device."""
    return run._digest(state[:2]), run._digest((state[2],))


def _checked_start(r, game, starts, roster):
    state = _start(r, game, starts)
    found = _digests(state)
    if game["seed"] != PRACTICE and found != (roster["physical"][str(game["seed"])],
                                              roster["composition"][game["id"]]):
        raise RuntimeError(f"{game['id']}: initial fields differ from the frozen roster")
    return state, found


# Proof that the multiplier acts. At a normal start the bodies are too far apart to interact.

def _contact(state, game):
    """Repaint both bodies as a checkerboard of the two genomes, so that they interact.

    The squares are twice as wide as the chase kernel's radius. Finer ones average out.
    """
    A, F, _, m = state
    board = (np.indices(A.shape[-2:]) // 16).sum(0) % 2 == 0
    candidate, rival = (np.array([*game[k], tag])[:, None, None]
                        for k, tag in (("candidate", 1.), ("rival", -1.)))
    G = np.where(np.asarray(A).sum(0) > 0, np.where(board, candidate, rival), 0.)
    return A, F, jnp.asarray(G), m


def _arm_differences(advance, contact):
    """Take one step per arm. All must differ, and off must lie between the two directions."""
    A = {k: np.asarray(advance(contact, 0, 1, float(k))[0]) for k in ARMS}
    gaps = {f"{a} vs {b}": float(np.abs(A[a] - A[b]).max()) for a, b in combinations(ARMS, 2)}
    forward, backward = A[1] - A[0], A[-1] - A[0]
    cosine = float((forward * backward).sum()
                   / max(np.linalg.norm(forward) * np.linalg.norm(backward), 1e-300))
    if min(gaps.values()) <= ACTIVE or cosine >= 0:
        raise RuntimeError(f"the chase multiplier has no proper effect: {gaps}, cosine {cosine}")
    return gaps, cosine


def _check_arms(advance, state, game):
    """Prove activity and label neutrality in every arm, on genomes that touch and mix.

    Return the ordinary start after 50 normal steps, ready for timing.
    """
    contact = _contact(state, game)
    _arm_differences(advance, contact)
    for multiplier in ARMS:
        _check_neutral(_bind(advance, multiplier), contact)
    return _bind(advance, 1)(state, 0, 50)


def _reference_velocity(A, G):
    """Normal chase velocity in plain NumPy, by summing the ring kernel over its cells."""
    mass = A.sum(0)
    kernel = nf.build_kernel(mass.shape[0], 8., np.array([1.]))
    near = np.zeros((8, *mass.shape))
    for y, x in zip(*np.nonzero(kernel)):
        near += kernel[y, x] * np.roll(mass * G[:8], (y, x), (1, 2))
    out = []
    for axis in (1, 2):
        slope = (np.roll(near, -1, axis) - np.roll(near, 1, axis)) / 2
        out.append(6 * sum(G[i] * slope[i + 1] - G[i + 1] * slope[i] for i in (0, 2, 4, 6)))
    return out


def _reference_step(r, state, multiplier):
    """One uncompiled step with the NumPy chase velocity. Off leaves the term out entirely."""
    A, F, G, m = state
    E, gain, theta = map(np.asarray, _motor(r, A, F, G))
    foreign = np.asarray(nf.foreign_mass_field(A, G, r.cfg))
    (ey, ex), (ay, ax), (fy, fx) = (
        [(np.roll(f, -1, axis) - np.roll(f, 1, axis)) / 2 for axis in (-2, -1)]
        for f in (E, np.asarray(A).sum(0), foreign))
    cos, sin = np.cos(theta), np.sin(theta)
    vy = gain * (cos * ey - sin * ex) - r.cfg.alpha * ay - r.cfg.repulsion_kappa * fy
    vx = gain * (sin * ey + cos * ex) - r.cfg.alpha * ax - r.cfg.repulsion_kappa * fx
    if multiplier:
        cy, cx = _reference_velocity(np.asarray(A), np.asarray(G))
        vy, vx = (vy + cy, vx + cx) if multiplier > 0 else (vy - cy, vx - cx)
    dy, dx = r.cfg.dt * vy, r.cfg.dt * vx
    speed = np.hypot(dy, dx) + nf.EPS
    scale = r.cfg.max_step * np.tanh(speed / r.cfg.max_step) / speed
    return *_finish(r, A, F, G, jnp.asarray(dy * scale), jnp.asarray(dx * scale)), m


def _gap(a, b):
    return max(float(np.abs(np.asarray(x) - np.asarray(y)).max()) for x, y in zip(a, b))


def _references(r):
    """Compile the old steps with and without the chase term."""
    select = confirm._simulation(r)
    # The second arm mutates too, but not before its tenth step.
    return tuple(select(confirm.BY_NAME[name], 0)[1]
                 for name in ("ctrl_chase_forage", "ctrl_border_push_forage"))


def _check_mechanism(r, advance, references, game):
    """Compare each arm with old compiled code and with the NumPy step, on touching genomes."""
    start = _start(r, game, None)
    contact = _contact(start, game)
    normal, off = references
    old = {name: max(_gap(advance(s, 0, 2, float(k)), f(s, 0, 2)) for s in (start, contact))
           for name, k, f in (("normal_vs_tournament", 1, normal), ("off_vs_no_chase", 0, off))}
    if max(old.values()) > MATCH_TOL:
        raise RuntimeError(f"a chase arm differs from the old compiled step: {old}")
    independent = {str(k): _gap(advance(contact, 0, 1, float(k)), _reference_step(r, contact, k))
                   for k in ARMS}
    if max(independent.values()) > MATCH_TOL:
        raise RuntimeError(f"a chase arm differs from the NumPy step: {independent}")
    gaps, cosine = _arm_differences(advance, contact)
    speed = np.hypot(*_reference_velocity(np.asarray(contact[0]), np.asarray(contact[2])))
    return dict(old, vs_independent=independent, arm_differences=gaps, opposite_cosine=cosine,
                max_chase_speed=float(speed.max()))


def smoke(out):
    """Play two practice steps per arm through the production path. Print the evidence."""
    out = Path(out)
    if out.exists() and any(out.iterdir()):
        raise FileExistsError(f"{out} is not empty")
    digest, roster, games = _load(0)
    starts = inputs.load_starts()
    r = climate._build(PRACTICE)
    advance = _compile(r)
    distinct = {roster["composition"][g["id"]]: g for g in roster["games"]}
    for game in distinct.values():
        _checked_start(r, game, starts, roster)
    pilot = _select(games, True)
    evidence = _check_mechanism(r, advance, _references(r), pilot[PROOF])
    _check_arms(advance, _start(r, pilot[PROOF], starts), pilot[PROOF])
    records = []
    with contextlib.redirect_stdout(sys.stderr):
        for game in (pilot[0], pilot[2], pilot[4], pilot[6]):
            _record(advance, r, game, starts, roster, out, True, digest, 2, 1)
            path = out / "records" / f"{game['id']}.json"
            records.append(json.loads(path.read_text()))
    if len({tuple(x[k] for k in DIGESTS) for x in records}) != 1:
        raise RuntimeError("the arms did not begin from the same initial fields")
    error = _repeat_error(records[0], records[3])
    if error > REPEAT_TOL:
        raise RuntimeError(f"the repeat differs by {error}")
    evidence.update(
        passed=True, roster_sha256=digest, study_starts_checked=len(distinct),
        multipliers={x["game"]["id"]: x["game"]["multiplier"] for x in records},
        initial_fields_equal=True, repeat_error=error, arms_checked=list(ARMS), tag_neutral=True)
    print(json.dumps(evidence, indent=2, allow_nan=False))
    return 0


# Production

def _load(shard):
    digest, roster = inputs.load_roster()
    return digest, roster, [g for g in roster["games"] if g["shard"] == shard]


def _select(games, pilot):
    return [dict(g, seed=PRACTICE) for g in games[:PILOT_GAMES]] if pilot else games


def _assign(games, pilot, index):
    """Practice strides over the workers. The study keeps each group of eight on one worker."""
    if pilot:
        return games[index::WORKERS]
    return [g for i, g in enumerate(games) if i // 8 % WORKERS == index]


def _record(advance, r, game, starts, roster, out, pilot, digest, steps, sample):
    state, found = _checked_start(r, game, starts, roster)
    record = dict(game=game, pilot=pilot, roster_sha256=digest, **dict(zip(DIGESTS, found)))
    play = _bind(advance, game["multiplier"])
    rows, reason = _play(play, game, state, steps, sample)
    record.update({k: [row[k] for row in rows] for k in FIELDS})
    if reason:
        record["invalid"] = reason
    _save(Path(out) / "records" / f"{game['id']}.json", record)
    if reason:
        raise RuntimeError(f"{game['id']}: {reason}")


def _worker(core, index, payload):
    """Called by the climate bootstrap, which pins the core before importing JAX."""
    if os.sched_getaffinity(0) != {core}:
        raise RuntimeError("worker affinity mismatch")
    args = json.loads(payload)
    digest, roster, games = _load(args["shard"])
    if digest != args["roster_sha256"]:
        raise RuntimeError("roster changed after launch")
    games = _assign(_select(games, args["pilot"]), args["pilot"], int(index))
    starts = inputs.load_starts()
    r = climate._build(PRACTICE)
    for game in games:  # Find a bad start before the timing gate, while no study step has run.
        _checked_start(r, game, starts, roster)
    advance = _compile(r)
    practice = dict(roster["games"][PROOF], seed=PRACTICE)
    warm = _check_arms(advance, _start(r, practice, starts), practice)
    print("ready", flush=True)
    if input() != "time":
        raise RuntimeError("missing timing release")
    began = time.monotonic()
    _steps(_bind(advance, 1), warm, 50, SAMPLE)
    print((time.monotonic() - began) * 1000 / SAMPLE, flush=True)
    if input() != "run":
        raise RuntimeError("missing run release")
    steps = PILOT_STEPS if args["pilot"] else STEPS
    for game in games:
        _record(advance, r, game, starts, roster, args["out"], args["pilot"], digest, steps, SAMPLE)


def _batch(args, cores, check):
    """Time all workers together, then release the same warm processes to play."""
    payload = json.dumps(dict(shard=args.shard, pilot=args.pilot,
                              roster_sha256=check["roster_sha256"],
                              out=str(Path(args.out).absolute())))
    workers = {}
    try:
        for index, core in enumerate(cores):
            workers[index] = climate._spawn(core, str(index), payload, climate._worker_env(),
                                            module="chase.game")
        limit = min(args.deadline, time.time() + 900)
        for proc in workers.values():
            if climate._receive(proc, limit) != "ready":
                raise RuntimeError("bad worker handshake")
        # Each worker says ready only after _check_arms passes.
        check.update(tag_neutral=True, arms_checked=list(ARMS))
        climate._release(workers, "time")
        rates = [float(climate._receive(proc, limit)) for proc in workers.values()]
        if not all(math.isfinite(x) and x > 0 for x in rates):
            raise RuntimeError(f"invalid worker timings {rates}")
        projected = 1200 * max(rates) * 1.25 + 600
        now = time.time()
        check.update(seconds_per_1k=rates, projected_seconds=projected, gate_time=now)
        if now + projected > args.deadline:
            return False
        (Path(args.out) / "records").mkdir()
        climate._release(workers, "run")
        _relay(workers, args.deadline)
        return True
    finally:
        for proc in workers.values():
            if proc.poll() is None:
                proc.kill()
            proc.wait()
            proc.stdin.close()
            proc.stdout.close()


def _repeat_error(a, b):
    return max(abs(x - y) for k in FIELDS for x, y in zip(a[k], b[k], strict=True))


def _verify(out, games, roster, check):
    """Confirm complete records, the frozen starts and an identical repeat in every block."""
    folder = out / "records"
    if {p.name for p in folder.iterdir()} != {f"{g['id']}.json" for g in games}:
        raise ValueError("unexpected or missing record files")
    times = list(range(0, (PILOT_STEPS if check["pilot"] else STEPS) + 1, SAMPLE))
    records, physical, genomes = {}, set(), {}
    for game in games:
        record = json.loads((folder / f"{game['id']}.json").read_text())
        if not _valid(record, game, check, times):
            raise ValueError(f"bad record for {game['id']}")
        start, genome = (record[k] for k in DIGESTS)
        if check["pilot"]:
            physical.add(start)
            genomes.setdefault((game["swap"], *game["candidate"], *game["rival"]), set()).add(genome)
        elif start != roster["physical"][str(game["seed"])]:
            raise ValueError(f"initial fields of {game['id']} differ from the roster")
        elif genome != roster["composition"][game["id"]]:
            raise ValueError(f"initial genome field of {game['id']} differs from the roster")
        if (game["pair"], game["multiplier"], game["swap"]) in (("LE", 1, 0), ("RE", 1, 0)):
            records[game["seed"], game["pair"]] = record
    if check["pilot"]:
        if len(physical) != 1 or physical & set(roster["physical"].values()):
            raise ValueError("practice games must share one start that no study game uses")
        if any(len(x) != 1 for x in genomes.values()) or len(set.union(*genomes.values())) != len(genomes):
            raise ValueError("initial genome fields must match exactly when the contests do")
    for seed in {g["seed"] for g in games}:
        error = _repeat_error(records[seed, "LE"], records[seed, "RE"])
        if not error <= REPEAT_TOL:
            raise ValueError(f"the repeat for seed {seed} differs by {error}")


def shard(args):
    if args.pilot and args.shard != 0:
        raise ValueError("the pilot runs on shard 0 only")
    if args.deadline <= time.time():
        raise ValueError("deadline already expired")
    out = Path(args.out)
    if out.exists() and any(out.iterdir()):
        raise FileExistsError(f"{out} is not empty")
    cores = sorted(os.sched_getaffinity(0))[:WORKERS]
    if len(cores) != WORKERS:
        raise RuntimeError("requires eight available cores")
    digest, roster, games = _load(args.shard)
    out.mkdir(parents=True, exist_ok=True)
    check = dict(shard=args.shard, pilot=args.pilot, passed=False, roster_sha256=digest,
                 tag_neutral=False, arms_checked=None, seconds_per_1k=None,
                 projected_seconds=None, deadline=args.deadline, gate_time=None)
    try:
        if not _batch(args, cores, check):
            return 75
        _verify(out, _select(games, args.pilot), roster, check)
        check["passed"] = True
        return 0
    except Exception as exc:
        check["error"] = f"{type(exc).__name__}: {exc}"
        raise
    finally:
        _save(out / "check.json", check)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    play = commands.add_parser("shard")
    play.add_argument("--shard", type=int, required=True, choices=range(2))
    play.add_argument("--out", required=True)
    play.add_argument("--deadline", type=int, required=True)
    play.add_argument("--pilot", action="store_true")
    short = commands.add_parser("smoke", help="two practice steps per arm on one core")
    short.add_argument("--out", required=True)
    args = parser.parse_args(argv)
    return smoke(args.out) if args.command == "smoke" else shard(args)


if __name__ == "__main__":
    raise SystemExit(main())
