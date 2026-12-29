"""Run one shard of the frozen time league on eight pinned workers.

    python -m timeleague.game shard --shard N --out DIR --deadline UNIX_INT [--pilot]

Physics and measurements come from tournament.game. See docs/OSCILLIS-CHASE.md for reuse.
Exit 75 means the timing test was too slow and no study step ran.
"""
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import re
import time

from climate import run as climate
from reversal import run
from tournament.game import (_check_neutral, _compile, _genome, _play, _problem, _relay,
                             _start, _steps)

ROSTER = Path(__file__).with_name("roster.json")
ROSTER_SHA = Path(__file__).with_name("roster.sha256")
PRACTICE = 905
WORKERS = 8
PER_SHARD = 112
PER_BLOCK = 28
STEPS = 30_000
PILOT_STEPS = 2_000
SAMPLE = 1_000
FIELDS = ("t", "body", "food", "share", "hybrid", "affine_error")
DIGESTS = ("start_sha256", "initial_genome_sha256")
PAIRS = ("ME", "LM", "LE", "EP", "MP", "LP", "AP", "BP", "ARA", "BRB", "AX", "BX")
SELVES = ("EE", "MM", "LL", "PP")


def _header(n):
    """Everything the protocol fixes about game n except its two genomes."""
    block, offset = divmod(n, PER_BLOCK)
    pair, swap = (PAIRS[offset // 2], offset % 2) if offset < 24 else (SELVES[offset - 24], 0)
    return dict(id=f"g{n:04d}", shard=n // PER_SHARD, world=81 + block // 8, slot=block % 8,
                seed=92001 + block, pair=pair, swap=swap)


def _same(a, b):
    """Compare as JSON, so that True, 1 and 1.0 all differ."""
    return json.dumps(a, sort_keys=True) == json.dumps(b, sort_keys=True)


def _load(shard):
    raw = ROSTER.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    if ROSTER_SHA.read_bytes() != f"{digest}\n".encode():
        raise ValueError("roster differs from its frozen SHA256")
    roster = json.loads(raw)
    games = roster["games"]
    if len(games) != 10 * PER_SHARD:
        raise ValueError(f"roster has {len(games)} games, expected {10 * PER_SHARD}")
    for n, game in enumerate(games):
        if n % PER_BLOCK == 0:
            genomes = {k: roster["leads"][k] for k in ("A", "B")}
        header = {k: v for k, v in game.items() if k not in ("candidate", "rival")}
        candidate, rival = game.get("candidate"), game.get("rival")
        # The first letter names the candidate, the rest the rival. A name is one genome per block.
        name, other = game.get("pair", " ")[0], game.get("pair", " ")[1:]
        if (not _same(header, _header(n)) or not _genome(candidate) or not _genome(rival)
                or genomes.setdefault(name, candidate) != candidate
                or genomes.setdefault(other, rival) != rival):
            raise ValueError(f"roster game {n} differs from the protocol")
    return digest, games[shard * PER_SHARD:(shard + 1) * PER_SHARD]


def _select(games, pilot):
    return [dict(g, seed=PRACTICE) for g in games[:WORKERS]] if pilot else games


def _save(path, data):
    """Write JSON to a new file. Refuse to replace an existing one."""
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(data, indent=2, allow_nan=False) + "\n"
    with path.open("x") as f:
        f.write(text)


def _record(advance, r, game, out, pilot, digest):
    state = _start(r, game)
    record = dict(game=game, pilot=pilot, roster_sha256=digest,
                  start_sha256=run._digest(state[:2]),
                  initial_genome_sha256=run._digest((state[2],)))
    rows, reason = _play(advance, game, state, PILOT_STEPS if pilot else STEPS, SAMPLE)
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


def _batch(args, cores, check):
    """Time all workers together, then release the same warm processes to play."""
    payload = json.dumps(dict(shard=args.shard, pilot=args.pilot,
                              roster_sha256=check["roster_sha256"],
                              out=str(Path(args.out).absolute())))
    workers = {}
    try:
        for index, core in enumerate(cores):
            workers[index] = climate._spawn(core, str(index), payload, climate._worker_env(),
                                            module="timeleague.game")
        limit = min(args.deadline, time.time() + 900)
        for proc in workers.values():
            if climate._receive(proc, limit) != "ready":
                raise RuntimeError("bad worker handshake")
        check["tag_neutral"] = True  # Each worker says ready only after _check_neutral passes.
        climate._release(workers, "time")
        rates = [float(climate._receive(proc, limit)) for proc in workers.values()]
        if not all(math.isfinite(x) and x > 0 for x in rates):
            raise RuntimeError(f"invalid worker timings {rates}")
        projected = max(rates) * 420 * 1.25 + 600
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


def _valid(record, game, check, times):
    """Check one saved record's exact layout and repeat the numerical gates."""
    fixed = dict(game=game, pilot=check["pilot"], roster_sha256=check["roster_sha256"], t=times)
    if (record.keys() != {*fixed, *DIGESTS, *FIELDS}
            or not _same({k: record[k] for k in fixed}, fixed)
            or not all(isinstance(record[k], str) and re.fullmatch(r"[0-9a-f]{64}", record[k])
                       for k in DIGESTS)):
        return False
    series = [record[k] for k in FIELDS[1:]]
    if not all(isinstance(x, list) and len(x) == len(times) and all(type(v) is float for v in x)
               for x in series):
        return False
    total = record["body"][0] + record["food"][0]
    return not any(_problem(t, dict(zip(FIELDS[1:], row)), total)
                   for t, row in zip(times, zip(*series)))


def _verify(out, games, check):
    """Confirm complete records, one distinct physical start per seed and swapped genomes."""
    folder = out / "records"
    if {p.name for p in folder.iterdir()} != {f"{g['id']}.json" for g in games}:
        raise ValueError("unexpected or missing record files")
    times = list(range(0, (PILOT_STEPS if check["pilot"] else STEPS) + 1, SAMPLE))
    starts, legs = {}, {}
    for game in games:
        record = json.loads((folder / f"{game['id']}.json").read_text())
        if not _valid(record, game, check, times):
            raise ValueError(f"bad record for {game['id']}")
        starts.setdefault(game["seed"], set()).add(record["start_sha256"])
        legs.setdefault((game["seed"], game["pair"]), []).append(record["initial_genome_sha256"])
    if any(len(s) != 1 for s in starts.values()) or len(set.union(*starts.values())) != len(starts):
        raise ValueError("initial fields must match within a seed and differ between seeds")
    if any(len(set(x)) != len(x) for x in legs.values()):
        raise ValueError("initial genomes must differ between the two legs of a pair")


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
                 tag_neutral=False, seconds_per_1k=None, projected_seconds=None,
                 deadline=args.deadline, gate_time=None)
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
        _save(out / "check.json", check)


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
