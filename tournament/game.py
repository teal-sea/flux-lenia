"""Run one shard of the frozen mutation-off tournament on eight pinned workers.

    python -m tournament.game shard --shard N --out DIR --deadline UNIX_INT [--pilot]

Exit 75 means the timing test was too slow and no study step ran.
"""
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import selectors
import time

import jax
import jax.numpy as jnp
import numpy as np

from climate import run as climate
from dragnet import confirm, sweep
from engine import neural_field as nf
from reversal import run
from scripts import food_selection as fs

ROSTER = Path(__file__).with_name("roster.json")
PRACTICE = 905
WORKERS = 8
PER_SHARD = 56
STEPS = 30_000
PILOT_STEPS = 2_000
SAMPLE = 1_000
TOL = 1e-8
FIELDS = ("t", "body", "food", "share", "hybrid", "affine_error")


def _header(n):
    """Everything the protocol fixes about game n except its two genomes."""
    group, offset = divmod(n, 28)
    if offset < 24:
        epoch = (50_000, 150_000, 300_000)[offset // 8]
        opponent = ("f0", "f1", "f2", "random")[offset // 2 % 4]
        swap = offset % 2
    else:
        epoch, swap = 0, 0
        opponent = ("self0", "self1", "self2", "selflate")[offset - 24]
    return dict(id=f"g{n:03d}", shard=n // PER_SHARD, world=81 + group // 4, slot=group % 4,
                seed=91001 + group, epoch=epoch, opponent=opponent, swap=swap)


def _genome(x):
    return (isinstance(x, list) and len(x) == 8
            and all(type(v) is float and abs(v) <= 1 for v in x))


def _load(shard):
    raw = ROSTER.read_bytes()
    games = json.loads(raw)["games"]
    if len(games) != 10 * PER_SHARD:
        raise ValueError(f"roster has {len(games)} games, expected {10 * PER_SHARD}")
    for n, game in enumerate(games):
        header = {k: v for k, v in game.items() if k not in ("candidate", "rival")}
        if (header != _header(n) or not _genome(game.get("candidate"))
                or not _genome(game.get("rival"))
                or (game["epoch"] == 0 and game["candidate"] != game["rival"])):
            raise ValueError(f"roster game {n} differs from the protocol")
    return hashlib.sha256(raw).hexdigest(), games[shard * PER_SHARD:(shard + 1) * PER_SHARD]


def _select(games, pilot):
    return [dict(g, seed=PRACTICE) for g in games[:WORKERS]] if pilot else games


def _compile(r):
    return confirm._simulation(r)(confirm.BY_NAME["ctrl_chase_forage"], 0)[1]


def _sites(seed):
    return [(round(y) % 128, round(x) % 128) for y, x in fs.placements(seed, 128)]


def _start(r, game):
    """Roll one body to both sites. The game seed never touches the physics."""
    data = json.loads((climate.ROOT / "outputs" / "species"
                       / f"{run.SPECIES}_genome.json").read_bytes())
    blank = nf.World(r.w.cfg, r.w.spec, r.w.params)
    blank.spawn(64, 64, np.zeros(8), radius=float(data["spawn_radius"]),
                peak=float(data["spawn_peak"]), seed=1000 + game["seed"])
    template = np.asarray(blank.A)
    bodies = [np.roll(template, (y - 64, x - 64), (1, 2)) for y, x in _sites(game["seed"])]
    masks = [body.sum(0) > 0 for body in bodies]
    if (masks[0] & masks[1]).any():
        raise ValueError(f"starting bodies overlap for seed {game['seed']}")
    A = bodies[0] + bodies[1]
    F = np.full((128, 128), A.sum() / 128**2)
    G = np.zeros((9, 128, 128))
    candidate, rival = masks[::-1] if game["swap"] else masks
    G[:, candidate] = np.array([*game["candidate"], 1.])[:, None]
    G[:, rival] = np.array([*game["rival"], -1.])[:, None]
    return tuple(jnp.asarray(x, dtype=jnp.float64) for x in (A, F, G, np.zeros(8)))


def _steps(advance, state, start, count):
    for t in range(start, start + count, sweep.CHUNK):
        state = advance(state, t, min(sweep.CHUNK, start + count - t))
    return jax.block_until_ready(state)


def _check_neutral(advance, state):
    """Flip every label. Only the label itself may change. Return the plain result."""
    A, F, G, m = state
    plain = advance(state, 0, 50)
    flipped = advance((A, F, G.at[8].multiply(-1.), m), 0, 50)
    if not (np.array_equal(plain[0], flipped[0]) and np.array_equal(plain[1], flipped[1])
            and np.array_equal(plain[2][:8], flipped[2][:8])
            and np.array_equal(plain[2][8], -flipped[2][8])):
        raise RuntimeError("the neutral label changed the physics")
    return plain


def _measure(A, F, G, game):
    mass = A.sum(0)
    body = mass.sum()
    q = (1 + G[8]) / 2
    candidate, rival = (np.array(game[k])[:, None, None] for k in ("candidate", "rival"))
    error = np.abs(G[:8] - (candidate * q + rival * (1 - q))).max(0)
    return dict(body=float(body), food=float(F.sum()), share=float((mass * q).sum() / body),
                hybrid=float(mass[(q > .1) & (q < .9)].sum() / body),
                affine_error=float((mass * error).sum() / body))


def _problem(t, row, total):
    if not all(map(math.isfinite, row.values())):
        return "nonfinite sample"
    if row["body"] <= 0:
        return "no living mass"
    if row["food"] < -TOL:
        return "negative food"
    if abs(row["body"] + row["food"] - total) > TOL * total:
        return "mass drift"
    if not all(-TOL <= row[k] <= 1 + TOL for k in ("share", "hybrid")):
        return "share or hybrid outside [0, 1]"
    if not 0 <= row["affine_error"] <= 1e-7:
        return "genomes differ from the labelled blend"
    if t == 0 and max(abs(row["share"] - .5), abs(row["hybrid"]),
                      abs(row["food"] - row["body"])) > TOL:
        return "unequal start"
    return None


def _play(advance, game, state, steps, sample):
    """Return the valid samples and the reason for stopping early, if any."""
    rows = []
    for t in range(0, steps + 1, sample):
        if t:
            state = _steps(advance, state, t - sample, sample)
        fields = tuple(map(np.asarray, state))
        if not all(np.isfinite(x).all() for x in fields):
            return rows, f"nonfinite field at t={t}"
        row = _measure(*fields[:3], game)
        total = rows[0]["body"] + rows[0]["food"] if rows else row["body"] + row["food"]
        reason = _problem(t, row, total)
        if reason:
            return rows, f"{reason} at t={t}: {row}"
        rows.append(dict(row, t=t))
        if t and (t % 10_000 == 0 or t == steps):
            print(f"PROGRESS shard={game['shard']} game={game['id']} t={t}/{steps}", flush=True)
    return rows, None


def _record(advance, r, game, out, pilot, digest):
    state = _start(r, game)
    start = run._digest(state[:2])
    rows, reason = _play(advance, game, state, PILOT_STEPS if pilot else STEPS, SAMPLE)
    record = dict(game=game, pilot=pilot, roster_sha256=digest, start_sha256=start,
                  **{k: [row[k] for row in rows] for k in FIELDS})
    if reason:
        record["invalid"] = reason
    sweep._save(Path(out) / "records" / f"{game['id']}.json", record)
    if reason:
        raise RuntimeError(f"{game['id']}: {reason}")


def _worker(core, index, payload):
    """Called by the climate bootstrap, which pins the core before importing JAX."""
    if os.sched_getaffinity(0) != {core}:
        raise RuntimeError("worker affinity mismatch")
    args = json.loads(payload)
    digest, games = _load(args["shard"])
    if digest != args["roster_sha256"]:
        raise RuntimeError("roster changed after launch")
    games = _select(games, args["pilot"])[int(index)::WORKERS]
    r = climate._build(PRACTICE)
    advance = _compile(r)
    warm = _check_neutral(advance, _start(r, dict(games[0], seed=PRACTICE)))
    print("ready", flush=True)
    if input() != "time":
        raise RuntimeError("missing timing release")
    began = time.monotonic()
    _steps(advance, warm, 50, SAMPLE)
    print((time.monotonic() - began) * 1000 / SAMPLE, flush=True)
    if input() != "run":
        raise RuntimeError("missing run release")
    for game in games:
        _record(advance, r, game, args["out"], args["pilot"], digest)


def _relay(workers, deadline):
    with selectors.DefaultSelector() as streams:
        for proc in workers.values():
            streams.register(proc.stdout, selectors.EVENT_READ, proc)
        while streams.get_map():
            climate._check_deadline(deadline)
            for key, _ in streams.select(1.):
                line = key.fileobj.readline()
                if line:
                    print(line, end="", flush=True)
                    continue
                streams.unregister(key.fileobj)
                if key.data.wait():
                    raise RuntimeError(f"worker failed with exit {key.data.returncode}")


def _batch(args, cores, check):
    """Time all workers together, then release the same warm processes to play."""
    payload = json.dumps(dict(shard=args.shard, pilot=args.pilot, roster_sha256=check["roster_sha256"],
                              out=str(Path(args.out).absolute())))
    workers = {}
    try:
        for index, core in enumerate(cores):
            workers[index] = climate._spawn(core, str(index), payload, climate._worker_env(),
                                            module="tournament.game")
        limit = min(args.deadline, time.time() + 900)
        for proc in workers.values():
            if climate._receive(proc, limit) != "ready":
                raise RuntimeError("bad worker handshake")
        check["tag_neutral"] = True  # Each worker says ready only after _check_neutral passes.
        climate._release(workers, "time")
        rates = [float(climate._receive(proc, limit)) for proc in workers.values()]
        if not all(math.isfinite(x) and x > 0 for x in rates):
            raise RuntimeError(f"invalid worker timings {rates}")
        projected = max(rates) * 210 * 1.25 + 600
        check.update(seconds_per_1k=rates, projected_seconds=projected)
        if time.time() + projected > args.deadline:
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


def _verify(out, games, check):
    """Confirm complete records and one distinct pair of starting fields per seed."""
    folder = out / "records"
    if {p.name for p in folder.iterdir()} != {f"{g['id']}.json" for g in games}:
        raise ValueError("unexpected or missing record files")
    times = list(range(0, (PILOT_STEPS if check["pilot"] else STEPS) + 1, SAMPLE))
    starts = {}
    for game in games:
        record = json.loads((folder / f"{game['id']}.json").read_text())
        if (record["game"] != game or record["pilot"] != check["pilot"] or "invalid" in record
                or record["roster_sha256"] != check["roster_sha256"]
                or any(len(record[k]) != len(times) for k in FIELDS) or record["t"] != times):
            raise ValueError(f"bad record for {game['id']}")
        starts.setdefault(game["seed"], set()).add(record["start_sha256"])
    if any(len(s) != 1 for s in starts.values()) or len(set.union(*starts.values())) != len(starts):
        raise ValueError("initial fields must match within a seed and differ between seeds")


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
    digest, games = _load(args.shard)
    out.mkdir(parents=True, exist_ok=True)
    check = dict(shard=args.shard, pilot=args.pilot, passed=False, roster_sha256=digest,
                 tag_neutral=False, seconds_per_1k=None, projected_seconds=None)
    try:
        if not _batch(args, cores, check):
            return 75
        _verify(out, _select(games, args.pilot), check)
        check["passed"] = True
        return 0
    except Exception as exc:
        check["error"] = f"{type(exc).__name__}: {exc}"
        raise
    finally:
        sweep._save(out / "check.json", check)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    play = commands.add_parser("shard")
    play.add_argument("--shard", type=int, required=True, choices=range(10))
    play.add_argument("--out", required=True)
    play.add_argument("--deadline", type=int, required=True)
    play.add_argument("--pilot", action="store_true")
    return shard(parser.parse_args(argv))


if __name__ == "__main__":
    raise SystemExit(main())
