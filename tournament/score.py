"""Original tournament scorer. The chase study reuses the record and numerical helpers.

Usage: python -m tournament.score COLLECTED OUTPUT.json

Any missing, extra or invalid record stops the score. Nothing is dropped.
"""
import argparse
from collections import defaultdict
import hashlib
import json
import math
from pathlib import Path
import re
import sys

import numpy as np


ROSTER = Path(__file__).resolve().parent / "roster.json"
WORLDS = (81, 82, 83, 84, 85)
EPOCHS = (50_000, 150_000, 300_000)
FOUNDERS = ("f0", "f1", "f2")
OPPONENTS = (*FOUNDERS, "random")
CONTROLS = ("self0", "self1", "self2", "selflate")
STEPS = list(range(0, 30_001, 1000))
LATE = slice(25, 31)  # Steps 25000 to 30000 inclusive.
SERIES = ("body", "food", "share", "hybrid", "affine_error")
MIN_SHARE = 0.52
MIN_GAIN = 0.02
TOLERANCE = 1e-8


def require(condition, message):
    if not condition:
        raise ValueError(message)


def mean(values):
    values = [float(x) for x in values]
    return math.fsum(values) / len(values)


# Reading and validation

def _unique(pairs):
    result = dict(pairs)
    require(len(result) == len(pairs), "duplicate JSON key")
    return result


def parse_object(raw):
    value = json.loads(raw, object_pairs_hook=_unique)
    require(isinstance(value, dict), "expected a JSON object")
    return value


def numbers(value, length, name):
    """Return a finite float array, refusing strings, booleans and wrong lengths."""
    require(isinstance(value, list) and len(value) == length, f"{name}: expected {length} values")
    require(all(type(x) in (int, float) for x in value), f"{name}: expected only numbers")
    try:
        array = np.array(value, dtype=float)
    except OverflowError as exc:
        raise ValueError(f"{name}: number too large") from exc
    require(np.isfinite(array).all(), f"{name}: nonfinite value")
    return array


def expected_games():
    """Every roster field except the genomes, in frozen order."""
    games = []
    for b in range(20):
        contests = [(t, o, s) for t in EPOCHS for o in OPPONENTS for s in (0, 1)]
        for epoch, opponent, swap in contests + [(0, name, 0) for name in CONTROLS]:
            n = len(games)
            games.append(dict(id=f"g{n:03d}", shard=n // 56, world=81 + b // 4, slot=b % 4,
                              seed=91001 + b, epoch=epoch, opponent=opponent, swap=swap))
    return games


def _check_random(candidate, rival, founders):
    require(np.linalg.norm(candidate - rival) > 1e-10, "random rival duplicates the candidate")
    for origin in (np.zeros(8), *founders):
        gap = np.linalg.norm(candidate - origin) - np.linalg.norm(rival - origin)
        require(abs(gap) <= 1e-10, "random rival does not match norm and founder distances")


def load_roster(path):
    """Return the validated games and the SHA256 of the exact roster bytes."""
    raw = Path(path).read_bytes()
    roster = parse_object(raw)
    games, founders = roster.get("games"), roster.get("founders")
    expected = expected_games()
    require(isinstance(games, list) and len(games) == len(expected), "roster: expected 560 games")
    require(isinstance(founders, list) and len(founders) == 3, "roster: expected 3 founders")
    founders = [numbers(f, 8, f"roster founder {i}") for i, f in enumerate(founders)]

    candidates, randoms = {}, {}
    for game, want in zip(games, expected):
        where = f"roster {want['id']}"
        require(isinstance(game, dict) and set(game) == {*want, "candidate", "rival"},
                f"{where}: wrong keys")
        for key, value in want.items():
            require(type(game[key]) is type(value) and game[key] == value,
                    f"{where}: {key} is {game[key]!r}, expected {value!r}")
        candidate = numbers(game["candidate"], 8, f"{where} candidate")
        rival = numbers(game["rival"], 8, f"{where} rival")
        require(max(abs(candidate).max(), abs(rival).max()) <= 1, f"{where}: genome outside [-1, 1]")

        group, epoch, opponent = want["seed"], want["epoch"], want["opponent"]
        if epoch == 0:
            genome = candidates[group, 300_000] if opponent == "selflate" else founders[int(opponent[-1])]
            require(np.array_equal(candidate, genome) and np.array_equal(rival, genome),
                    f"{where}: wrong self control genome")
            continue
        require(np.array_equal(candidate, candidates.setdefault((group, epoch), candidate)),
                f"{where}: candidate changes within its group and epoch")
        if opponent == "random":
            require(np.array_equal(rival, randoms.setdefault((group, epoch), rival)),
                    f"{where}: random rival differs between positions")
            try:
                _check_random(candidate, rival, founders)
            except ValueError as exc:
                raise ValueError(f"{where}: {exc}") from exc
        else:
            require(np.array_equal(rival, founders[int(opponent[-1])]), f"{where}: wrong founder rival")
    return games, hashlib.sha256(raw).hexdigest()


def check_record(record, game, roster_sha):
    """Return the numeric series of one valid record, or raise ValueError."""
    missing = {"game", "pilot", "roster_sha256", "start_sha256", "t", *SERIES} - set(record)
    require(not missing, f"missing fields {sorted(missing)}")
    require("invalid" not in record, f"flagged invalid by the runner: {record.get('invalid')!r}")
    require(record["game"] == game, "game does not match the roster")
    require(record["pilot"] is False, "pilot must be false")
    require(record["roster_sha256"] == roster_sha, "roster_sha256 does not match")
    start = record["start_sha256"]
    require(isinstance(start, str) and re.fullmatch("[0-9a-f]{64}", start), "malformed start_sha256")
    require(numbers(record["t"], len(STEPS), "t").tolist() == STEPS, "t: wrong schedule")

    data = {key: numbers(record[key], len(STEPS), key) for key in SERIES}
    body, food = data["body"], data["food"]
    for key in ("share", "hybrid"):
        require((data[key] >= -TOLERANCE).all() and (data[key] <= 1 + TOLERANCE).all(),
                f"{key}: outside [0, 1]")
    require(abs(data["share"][0] - 0.5) <= TOLERANCE, "share: does not start at 0.5")
    require(abs(data["hybrid"][0]) <= TOLERANCE, "hybrid: does not start at 0")
    require(abs(food[0] - body[0]) <= TOLERANCE, "food: does not start equal to body")
    require((body > 0).all(), "body: no living mass")
    require((food >= -TOLERANCE).all(), "food: negative")
    total = body + food
    drift = float((abs(total - total[0]) / total[0]).max())
    require(drift <= TOLERANCE, f"mass drift {drift:.3g} exceeds {TOLERANCE}")
    error = data["affine_error"]
    require((error >= 0).all() and (error <= 1e-7).all(), "affine_error: outside [0, 1e-7]")
    return dict(data, start=start, drift=drift)


def check_shard(check, shard, roster_sha):
    for key, value in dict(shard=shard, pilot=False, passed=True, tag_neutral=True,
                           roster_sha256=roster_sha).items():
        require(type(check.get(key)) is type(value) and check[key] == value,
                f"{key} is {check.get(key)!r}, expected {value!r}")
    require((numbers(check.get("seconds_per_1k"), 8, "seconds_per_1k") > 0).all(),
            "seconds_per_1k: must be positive")
    require(numbers([check.get("projected_seconds")], 1, "projected_seconds")[0] > 0,
            "projected_seconds: must be positive")


def _check_names(folder, wanted, pattern="*"):
    found = {path.name for path in folder.glob(pattern)}
    missing, extra = sorted(wanted - found), sorted(found - wanted)
    require(not missing and not extra, f"missing {missing}, unexpected {extra}")


def load_records(collected, games, roster_sha):
    """Validate the whole collection, reporting every problem at once."""
    collected = Path(collected)
    problems, records = [], {}

    def attempt(where, function, *args):
        try:
            return function(*args)
        except (OSError, ValueError, RecursionError) as exc:
            problems.append(f"{where}: {exc}")

    attempt(collected, _check_names, collected, {f"shard-{n:02d}" for n in range(10)}, "shard-*")
    for shard in range(10):
        folder = collected / f"shard-{shard:02d}"
        if not folder.is_dir():
            continue
        members = [g for g in games if g["shard"] == shard]
        attempt(folder, _check_names, folder, {"check.json", "records"})
        attempt(folder / "records", _check_names, folder / "records",
                {f"{g['id']}.json" for g in members})
        path = folder / "check.json"
        attempt(path, lambda: check_shard(parse_object(path.read_bytes()), shard, roster_sha))
        for game in members:
            path = folder / "records" / f"{game['id']}.json"
            if path.exists():
                records[game["id"]] = attempt(
                    path, lambda: check_record(parse_object(path.read_bytes()), game, roster_sha))

    starts, owner = defaultdict(set), {}
    for game in games:
        if records.get(game["id"]):
            starts[game["seed"]].add(records[game["id"]]["start"])
    for seed, hashes in starts.items():
        if len(hashes) != 1:
            problems.append(f"seed {seed}: {len(hashes)} different start hashes")
        for value in hashes:
            if owner.setdefault(value, seed) != seed:
                problems.append(f"seeds {owner[value]} and {seed} share a start hash")
    if problems:
        raise ValueError(f"{len(problems)} problem(s) in collection:\n" + "\n".join(problems))
    require(set(records) == {g["id"] for g in games}, "collection does not cover the roster")
    return records


# Scoring

def summarize_game(data):
    share, body, hybrid = data["share"], data["body"], data["hybrid"]
    candidate = share * body
    rival = body - candidate
    return dict(late_share=mean(share[LATE]), share_5k=float(share[5]),
                share_15k=float(share[15]), share_final=float(share[-1]),
                late_candidate_mass=mean(candidate[LATE]), final_candidate_mass=float(candidate[-1]),
                late_rival_mass=mean(rival[LATE]), final_rival_mass=float(rival[-1]),
                late_hybrid=mean(hybrid[LATE]), final_hybrid=float(hybrid[-1]),
                peak_hybrid=float(hybrid.max()))


def average(rows):
    return {key: mean(row[key] for row in rows) for key in rows[0]}


def pair_games(games, summaries):
    """Join the two positions. Swap 0 puts the candidate on the first site."""
    pairs = []
    for first, second in zip(games, games[1:]):
        if first["epoch"] and first["swap"] == 0:
            legs = summaries[first["id"]], summaries[second["id"]]
            shares = [leg["late_share"] for leg in legs]
            pairs.append(dict(id=first["id"], world=first["world"], epoch=first["epoch"],
                              opponent=first["opponent"], legs=legs, shares=shares, score=mean(shares)))
    return pairs


def donor_passes(rows):
    early, late = rows["50000"], rows["300000"]
    return all(late[kind] > MIN_SHARE and late[kind] - early[kind] >= MIN_GAIN
               for kind in ("founders", "random"))


def verdict_for(passing):
    return "supported" if passing >= 4 else "mixed" if passing else "not_supported"


def core_score(pairs):
    donors = {}
    for world in WORLDS:
        donors[str(world)] = {
            str(epoch): {kind: mean(p["score"] for p in pairs
                                    if p["world"] == world and p["epoch"] == epoch
                                    and p["opponent"] in names)
                         for kind, names in (("founders", FOUNDERS), ("random", ("random",)))}
            for epoch in EPOCHS}
    passing = [world for world in WORLDS if donor_passes(donors[str(world)])]
    return dict(verdict=verdict_for(len(passing)), passing=passing, donors=donors,
                pairs={p["id"]: p["score"] for p in pairs})


# Descriptive diagnostics, which never affect the verdict

def describe_pairs(pairs):
    first = mean(p["shares"][0] for p in pairs)
    second = mean(p["shares"][1] for p in pairs)
    return dict(average([leg for p in pairs for leg in p["legs"]]), pairs=len(pairs),
                paired_wins=sum(p["score"] > 0.5 for p in pairs),
                both_leg_wins=sum(min(p["shares"]) > 0.5 for p in pairs),
                late_share_by_side=dict(candidate_first=first, candidate_second=second),
                site_bias=(first - second) / 2)


def by_epoch(pairs):
    groups = {name: (name,) for name in OPPONENTS} | {"founders": FOUNDERS}
    return {str(epoch): {label: describe_pairs([p for p in pairs if p["epoch"] == epoch
                                                and p["opponent"] in names])
                         for label, names in groups.items()}
            for epoch in EPOCHS}


def describe_control(name, games, summaries):
    """Both genomes are equal, so a late share away from 0.5 is site bias."""
    members = [g for g in games if g["opponent"] == name]
    bias = {g["id"]: summaries[g["id"]]["late_share"] - 0.5 for g in members}
    return dict(average([summaries[g["id"]] for g in members]), games=len(members),
                late_bias=mean(bias.values()), mean_absolute_late_bias=mean(map(abs, bias.values())),
                late_bias_by_world={str(w): mean(bias[g["id"]] for g in members if g["world"] == w)
                                    for w in WORLDS})


def score(collected, roster_path=None):
    games, roster_sha = load_roster(roster_path or ROSTER)
    records = load_records(collected, games, roster_sha)
    summaries = {key: summarize_game(data) for key, data in records.items()}
    pairs = pair_games(games, summaries)
    core = core_score(pairs)
    labels = ("world", "slot", "seed", "epoch", "opponent", "swap")
    diagnostics = dict(
        roster_sha256=roster_sha,
        max_mass_drift=max(r["drift"] for r in records.values()),
        max_affine_error=max(float(r["affine_error"].max()) for r in records.values()),
        improvement={w: {kind: rows["300000"][kind] - rows["50000"][kind] for kind in rows["50000"]}
                     for w, rows in core["donors"].items()},
        pooled=by_epoch(pairs),
        by_world={str(w): by_epoch([p for p in pairs if p["world"] == w]) for w in WORLDS},
        controls={name: describe_control(name, games, summaries) for name in CONTROLS},
        games={g["id"]: {key: g[key] for key in labels} | summaries[g["id"]] for g in games})
    return dict(core=core, diagnostics=diagnostics)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Score the frozen tournament.")
    parser.add_argument("collected", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args(argv)
    try:
        result = score(args.collected)
    except (OSError, ValueError) as exc:
        print(f"score refused, no output written: {exc}", file=sys.stderr)
        return 2
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n")
    print(f"{result['core']['verdict']}: passing donors {result['core']['passing']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
