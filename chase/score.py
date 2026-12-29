"""Primary score for the frozen chase intervention in docs/OSCILLIS-CHASE.md.

Usage: python -B -m chase.score COLLECTED OUTPUT.json

Any missing, extra or invalid record stops the score. Nothing is dropped.
Every effect refers to the same original evader under all three settings.
"""
import argparse
import hashlib
import json
import math
from pathlib import Path
import re
import sys

import numpy as np

from tournament import score as base
from tournament.score import mean, numbers, parse_object, require


ROSTER = Path(__file__).resolve().parent / "roster.json"
WORLDS = (81, 82, 83, 84, 85)
PANELS = ("LE", "MR")
ARMS = {"normal": 1, "off": 0, "reverse": -1}  # Reported as N, O and R in this order.
LETTERS = ("N", "O", "R")
STEPS = [("N-O", "N", "O"), ("O-R", "O", "R"), ("N-R", "N", "R")]
FLIPS = ("predicted", "opposite", "held_evader", "held_chaser", "tie")
CONTESTS = (*(("LE", m, s) for m in ARMS.values() for s in (0, 1)), ("RE", 1, 0), ("MM", 1, 0),
            *(("MR", m, s) for m in ARMS.values() for s in (0, 1)), ("MM", 0, 0), ("MM", -1, 0))
RECORD_KEYS = {"game", "pilot", "roster_sha256", "start_sha256", "initial_genome_sha256",
               "t", *base.SERIES}
CHECK_KEYS = {"shard", "pilot", "passed", "roster_sha256", "tag_neutral", "seconds_per_1k",
              "projected_seconds", "deadline", "gate_time", "arms_checked"}
MIN_SHIFT = 0.02  # Per history, normal minus reverse.
MIN_STEP = 0.01  # Per panel, for each of the two steps.
MIN_HISTORIES = 4
MIN_FLIPS = 20  # A majority must exceed this in each panel of 40.
REPEAT_TOLERANCE = 1e-12


def canonical(value):
    """Text that also separates 0 from False and 1 from 1.0."""
    return json.dumps(value, sort_keys=True)


def is_digest(value):
    return isinstance(value, str) and re.fullmatch("[0-9a-f]{64}", value) is not None


def chase(a, b):
    """(Ja) dot b. Negative when a is the assigned evader, positive when b is."""
    return math.fsum(x for i in (0, 2, 4, 6) for x in (a[i] * b[i + 1], -a[i + 1] * b[i]))


# Roster

def expected_games():
    """Every roster field except the genomes, in frozen order."""
    return [dict(id=f"g{16 * b + k:04d}", shard=b % 2, world=81 + b // 8, slot=b % 8,
                 seed=92001 + b, pair=pair, swap=swap, multiplier=multiplier)
            for b in range(40) for k, (pair, multiplier, swap) in enumerate(CONTESTS)]


def _check_digests(games, physical, composition):
    """Equal starts must share a digest, and different ones must not."""
    for name, table, wanted in (("physical", physical, {str(g["seed"]) for g in games}),
                                ("composition", composition, {g["id"] for g in games})):
        require(isinstance(table, dict) and set(table) == wanted, f"roster {name}: wrong keys")
        require(all(map(is_digest, table.values())), f"roster {name}: malformed digest")
    require(len(set(physical.values())) == 40, "roster physical: two seeds share a digest")
    digests, owners = {}, {}
    for game in games:
        value = composition[game["id"]]
        start = canonical([game[k] for k in ("seed", "swap", "candidate", "rival")])
        require(digests.setdefault(start, value) == value,
                f"roster composition {game['id']}: differs from an equal start")
        require(owners.setdefault(value, start) == start,
                f"roster composition {game['id']}: repeats that of a different start")


def load_roster(path):
    """Return the validated roster and the SHA256 of its exact bytes."""
    path = Path(path)
    raw = path.read_bytes()
    sha = hashlib.sha256(raw).hexdigest()
    require(path.with_suffix(".sha256").read_bytes() == f"{sha}\n".encode(),
            "roster.sha256 does not match the roster bytes")
    roster = parse_object(raw)
    require(set(roster) == {"games", "physical", "composition"}, "roster: wrong top-level keys")
    games, expected = roster["games"], expected_games()
    require(isinstance(games, list) and len(games) == len(expected), "roster: expected 640 games")
    roles = {}
    for game, want in zip(games, expected):
        where = f"roster {want['id']}"
        require(isinstance(game, dict) and set(game) == {*want, "candidate", "rival"},
                f"{where}: wrong keys")
        for key, value in want.items():
            require(type(game[key]) is type(value) and game[key] == value,
                    f"{where}: {key} is {game[key]!r}, expected {value!r}")
        # The repeat RE holds the L and E genomes. Each letter is one genome per block.
        letters = "LE" if want["pair"] == "RE" else want["pair"]
        for side, letter in zip(("candidate", "rival"), letters):
            genome = game[side]
            values = numbers(genome, 8, f"{where} {side}")
            require(all(type(x) is float for x in genome) and np.abs(values).max() <= 1,
                    f"{where} {side}: expected floats in [-1, 1]")
            require(roles.setdefault((want["seed"], letter), genome) == genome,
                    f"{where}: {letter} differs from its genome in this block")
        if want["pair"] in PANELS:
            require(chase(game["candidate"], game["rival"]) != 0, f"{where}: no chase direction")
    fresh = {tuple(genome) for (_, letter), genome in roles.items() if letter == "R"}
    require(len(fresh) == 40, "roster: a new opponent is used in two blocks")
    _check_digests(games, roster["physical"], roster["composition"])
    return roster, sha


# Records

def check_record(record, game, roster_sha, start, genome):
    """Return the numeric series of one valid study record, or raise ValueError."""
    require(set(record) == RECORD_KEYS, f"wrong fields {sorted(set(record) ^ RECORD_KEYS)}")
    require(canonical(record["game"]) == canonical(game), "game does not match the roster")
    require(record["start_sha256"] == start, "start_sha256 does not match the roster")
    require(record["initial_genome_sha256"] == genome,
            "initial_genome_sha256 does not match the roster")
    data = base.check_record(record, game, roster_sha)
    require(all(type(t) is int for t in record["t"]), "t: expected integers")
    for key in base.SERIES:
        require(all(type(x) is float for x in record[key]), f"{key}: expected floats")
    return {key: data[key] for key in base.SERIES}


def check_shard(check, shard, roster_sha):
    """Validate one release check, including its timing gate."""
    require(set(check) == CHECK_KEYS, f"wrong fields {sorted(set(check) ^ CHECK_KEYS)}")
    base.check_shard(check, shard, roster_sha)
    require(canonical(check["arms_checked"]) == canonical(list(ARMS.values())),
            "arms_checked: expected [1, 0, -1]")
    projected, deadline, gate = (check[k] for k in ("projected_seconds", "deadline", "gate_time"))
    require(abs(projected - (1200 * max(check["seconds_per_1k"]) * 1.25 + 600)) <= 1e-8,
            "projected_seconds does not follow from seconds_per_1k")
    require(type(deadline) is int, "deadline: expected an integer")
    require(type(gate) is float and numbers([gate], 1, "gate_time")[0] > 0,
            "gate_time: expected positive float seconds")
    require(gate + projected <= deadline, "released without enough time before the deadline")


def load_records(collected, roster, roster_sha):
    """Validate the whole collection, reporting every problem at once."""
    collected = Path(collected)
    problems, records = [], {}

    def attempt(where, function, *args):
        try:
            return function(*args)
        except (OSError, ValueError, RecursionError) as exc:
            problems.append(f"{where}: {exc}")

    attempt(collected, base._check_names, collected, {"shard-00", "shard-01"})
    for shard in (0, 1):
        folder = collected / f"shard-{shard:02d}"
        members = [g for g in roster["games"] if g["shard"] == shard]
        attempt(folder, base._check_names, folder, {"check.json", "records"})
        attempt(folder / "records", base._check_names, folder / "records",
                {f"{g['id']}.json" for g in members})
        path = folder / "check.json"
        attempt(path, lambda: check_shard(parse_object(path.read_bytes()), shard, roster_sha))
        for game in members:
            path = folder / "records" / f"{game['id']}.json"
            records[game["id"]] = attempt(path, lambda: check_record(
                parse_object(path.read_bytes()), game, roster_sha,
                roster["physical"][str(game["seed"])], roster["composition"][game["id"]]))
    if problems:
        raise ValueError(f"{len(problems)} problem(s) in collection:\n" + "\n".join(problems))
    return records


def repeat_error(index, records):
    """Largest difference between each repeat and its original, over all five series."""
    worst = 0.0
    for b in range(40):
        first, again = (records[index[92001 + b, pair, 1, 0]["id"]] for pair in ("LE", "RE"))
        gap = max(float(np.abs(first[key] - again[key]).max()) for key in base.SERIES)
        require(gap <= REPEAT_TOLERANCE, f"seed {92001 + b}: repeat differs by {gap:.3g}")
        worst = max(worst, gap)
    return worst


# Scoring

def flip(n, r):
    """What the original evader's result does when the chase is reversed."""
    if n == 0.5 or r == 0.5:
        return "tie"
    if n > 0.5:
        return "predicted" if r < 0.5 else "held_evader"
    return "opposite" if r > 0.5 else "held_chaser"


def pair_row(game, shares):
    """Score one matchup from the candidate's two closing shares in each arm."""
    z = chase(game["candidate"], game["rival"])
    evader = z < 0

    def original(share):
        return share if evader else 1 - share

    row = dict(seed=game["seed"], world=game["world"], pair=game["pair"], z=z, candidate_evader=evader)
    row |= {arm: [original(x) for x in legs] for arm, legs in zip(ARMS, shares)}
    # The complement is taken after the two candidate legs are averaged.
    row |= {letter: original(mean(legs)) for letter, legs in zip(LETTERS, shares)}
    return dict(row, flip=flip(row["N"], row["R"]))


def aggregate(rows):
    result = dict(count=len(rows), **{k: mean(r[k] for r in rows) for k in LETTERS})
    result |= {name: mean(r[a] - r[b] for r in rows) for name, a, b in STEPS}
    result["wins"] = [sum(r[k] > 0.5 for r in rows) for k in LETTERS]
    result["both"] = [sum(min(r[arm]) > 0.5 for r in rows) for arm in ARMS]
    result["flips"] = {name: sum(r["flip"] == name for r in rows) for name in FLIPS}
    return result


def decide(rows):
    """Apply the frozen rules to the 80 matchups."""
    every = aggregate(rows)
    panels = {p: aggregate([r for r in rows if r["pair"] == p]) for p in PANELS}
    worlds = {str(w): aggregate([r for r in rows if r["world"] == w]) for w in WORLDS}
    passing = [w for w in WORLDS if worlds[str(w)]["N"] > worlds[str(w)]["O"] > worlds[str(w)]["R"]
               and worlds[str(w)]["N-R"] >= MIN_SHIFT]
    steps = all(row[k] >= MIN_STEP for row in panels.values() for k in ("N-O", "O-R"))
    if len(passing) >= MIN_HISTORIES and steps:
        verdict = "supported"
    else:
        verdict = "mixed" if every["N-R"] > 0 else "not_supported"
    return {"verdict": verdict,
            "majority_flips": all(row["flips"]["predicted"] > MIN_FLIPS for row in panels.values()),
            "passing_worlds": passing, "pairs": rows, "all": every, "panels": panels, "worlds": worlds}


def score(collected: Path) -> dict:
    roster, roster_sha = load_roster(ROSTER)
    records = load_records(collected, roster, roster_sha)
    index = {(g["seed"], g["pair"], g["multiplier"], g["swap"]): g for g in roster["games"]}
    repeat = repeat_error(index, records)

    def closing(*key):
        return mean(records[index[key]["id"]]["share"][base.LATE])

    seeds = range(92001, 92041)
    rows = [pair_row(index[seed, pair, 1, 0],
                     [[closing(seed, pair, m, swap) for swap in (0, 1)] for m in ARMS.values()])
            for seed in seeds for pair in PANELS]
    controls = {arm: mean(closing(seed, "MM", m, 0) for seed in seeds) for arm, m in ARMS.items()}
    return decide(rows) | {"controls": controls | {"repeat_error": repeat}}


def main(argv=None):
    parser = argparse.ArgumentParser(description="Score the frozen chase intervention.")
    parser.add_argument("collected", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args(argv)
    try:
        require(not args.output.exists(), f"{args.output} already exists")
        result = score(args.collected)
        text = json.dumps(result, indent=2, allow_nan=False) + "\n"
        args.output.parent.mkdir(parents=True, exist_ok=True)
        with args.output.open("x") as stream:
            stream.write(text)
    except (OSError, ValueError) as exc:
        print(f"score refused, no output written: {exc}", file=sys.stderr)
        return 2
    print(f"{result['verdict']}: passing worlds {result['passing_worlds']}, "
          f"majority flips {result['majority_flips']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
