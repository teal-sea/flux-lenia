"""Second, independent scorer for the OSCILLIS chase intervention.

Written from docs/OSCILLIS-CHASE.md with the standard library only. It shares no code
with the roster builder, the game runner, the primary scorer or earlier packages.

    python -B -m chase.recount COLLECTED OUTPUT.json
"""
import argparse
import hashlib
import json
import math
from pathlib import Path
import re
import sys

ROSTER = Path(__file__).with_name("roster.json")
ROSTER_SHA256 = Path(__file__).with_name("roster.sha256")
HISTORY = Path(__file__).resolve().parents[1] / "timeleague" / "roster.json"
HISTORY_SHA256 = "e70046b90eb13cfd948b8f3dcbf59f2bbfabdac5bc0ff19c3c51364d9e04b36f"
BLOCKS, BLOCK, HISTORY_BLOCK = 40, 16, 28
WORLDS = range(81, 86)
ARMS = (1, 0, -1)
# Pair, multiplier and swap at each of the 16 offsets of a block.
PLAN = ([("LE", arm, swap) for arm in ARMS for swap in (0, 1)] + [("RE", 1, 0), ("MM", 1, 0)]
        + [("MR", arm, swap) for arm in ARMS for swap in (0, 1)] + [("MM", 0, 0), ("MM", -1, 0)])
FIRST = {"LE": 0, "MR": 8}  # offset of each panel's first game
REPEAT = 6
SELVES = (7, 14, 15)  # MM offsets in arm order
TIMES = list(range(0, 30001, 1000))
SERIES = ("body", "food", "share", "hybrid", "affine_error")
RECORD_KEYS = {"game", "pilot", "roster_sha256", "start_sha256", "initial_genome_sha256",
               "t", *SERIES}
CHECK_KEYS = {"shard", "pilot", "passed", "roster_sha256", "tag_neutral", "seconds_per_1k",
              "projected_seconds", "deadline", "gate_time", "arms_checked"}
FLIPS = ("predicted", "opposite", "held_evader", "held_chaser", "tie")
TOLERANCE = 1e-8
UNIT_TOLERANCE = 1e-10
REPEAT_TOLERANCE = 1e-12


class Invalid(ValueError):
    """The roster or the collected evidence breaks the frozen protocol."""


def need(condition, message):
    if not condition:
        raise Invalid(message)


def mean(values):
    values = list(values)
    return math.fsum(values) / len(values)


def key(value):
    return json.dumps(value, sort_keys=True)


def same(a, b):
    """Exact JSON equality, where 1, 1.0 and true are all different."""
    return key(a) == key(b)


def finite(value):
    try:
        return type(value) in (int, float) and math.isfinite(value)
    except OverflowError:  # an integer too large for a float
        return False


def floats(value, length):
    return (isinstance(value, list) and len(value) == length
            and all(type(x) is float and math.isfinite(x) for x in value))


def genome(value):
    return floats(value, 8) and all(abs(x) <= 1 for x in value)


def digest_text(value):
    return isinstance(value, str) and re.fullmatch("[0-9a-f]{64}", value) is not None


def _unique(pairs):
    result = dict(pairs)
    need(len(result) == len(pairs), "repeated key in an object")
    return result


def _constant(name):
    raise Invalid(f"nonfinite number {name}")


def parse(raw, label):
    try:
        value = json.loads(raw, object_pairs_hook=_unique, parse_constant=_constant)
    except (ValueError, RecursionError) as error:
        raise Invalid(f"{label}: unusable JSON: {error}") from error
    need(isinstance(value, dict), f"{label}: expected a JSON object")
    return value


def read(path):
    need(path.is_file() and not path.is_symlink(), f"{path}: not a regular file")
    return parse(path.read_bytes(), path)


def check_names(folder, expected):
    need(folder.is_dir() and not folder.is_symlink(), f"{folder}: not a directory")
    odd = {path.name for path in folder.iterdir()} ^ expected
    need(not odd, f"{folder}: missing or unexpected {sorted(odd)[:5]}")


def chase_sign(candidate, rival):
    """(J candidate) dot rival. Negative means the candidate is the assigned evader."""
    terms = []
    for i in (0, 2, 4, 6):
        terms += [candidate[i] * rival[i + 1], -(candidate[i + 1] * rival[i])]
    return math.fsum(terms)


def schedule():
    """Every field of the 640 games that the protocol fixes without any genome."""
    return [dict(id=f"g{BLOCK * b + i:04d}", shard=b % 2, world=81 + b // 8, slot=b % 8,
                 seed=92001 + b, pair=pair, swap=swap, multiplier=arm)
            for b in range(BLOCKS) for i, (pair, arm, swap) in enumerate(PLAN)]


def check_cast(games):
    """Check L, E and M against the archived roster, and that every R is new."""
    raw = HISTORY.read_bytes()
    need(hashlib.sha256(raw).hexdigest() == HISTORY_SHA256,
         f"{HISTORY}: differs from its pinned SHA256")
    old = parse(raw, HISTORY)["games"]
    used = {key(game[side]) for game in old for side in ("candidate", "rival")}
    for b in range(BLOCKS):
        block, source = games[BLOCK * b:BLOCK * (b + 1)], old[HISTORY_BLOCK * b:]
        late, early, middle = source[4]["candidate"], source[4]["rival"], source[0]["candidate"]
        new = block[FIRST["MR"]]["rival"]
        need(abs(math.hypot(*new) - 1) <= UNIT_TOLERANCE, f"roster block {b}: R is not a unit vector")
        need(key(new) not in used, f"roster block {b}: R was used before")
        used.add(key(new))
        cast = dict(LE=(late, early), RE=(late, early), MM=(middle, middle), MR=(middle, new))
        for game in block:
            need(same([game["candidate"], game["rival"]], list(cast[game["pair"]])),
                 f"roster {game['id']}: wrong contestants for {game['pair']}")
        for pair in FIRST:
            need(chase_sign(*cast[pair]) != 0, f"roster block {b}: {pair} has no chase direction")


def check_digests(games, physical, composition):
    """Bodies depend on the seed alone, genomes on seed, position and both recipes."""
    need(isinstance(physical, dict) and set(physical) == {str(92001 + b) for b in range(BLOCKS)},
         "roster: physical must name the 40 seeds")
    need(isinstance(composition, dict) and set(composition) == {game["id"] for game in games},
         "roster: composition must name the 640 games")
    need(all(map(digest_text, [*physical.values(), *composition.values()])),
         "roster: initial digests must be lowercase SHA256")
    need(len(set(physical.values())) == BLOCKS, "roster: two seeds share a physical start")
    digests, owners = {}, {}
    for game in games:
        design = key([game[part] for part in ("seed", "swap", "candidate", "rival")])
        value = composition[game["id"]]
        need(digests.setdefault(design, value) == value and owners.setdefault(value, design) == design,
             f"roster {game['id']}: composition digest does not match its design")


def check_roster(roster):
    """Rebuild every identity from the protocol and return the 640 games."""
    need(set(roster) == {"games", "physical", "composition"}, "roster: wrong top-level keys")
    games, rows = roster["games"], schedule()
    need(isinstance(games, list) and len(games) == len(rows), f"roster: expected {len(rows)} games")
    for game, row in zip(games, rows):
        label = f"roster {row['id']}"
        need(isinstance(game, dict) and set(game) == {*row, "candidate", "rival"},
             f"{label}: wrong keys")
        need(same({k: game[k] for k in row}, row), f"{label}: differs from the schedule")
        need(genome(game["candidate"]) and genome(game["rival"]), f"{label}: bad genome")
    check_cast(games)
    check_digests(games, roster["physical"], roster["composition"])
    return games


def check_receipt(check, shard, digest):
    """Check the admission receipt and repeat the timing decision."""
    label = f"shard-{shard:02d}/check.json"
    need(set(check) == CHECK_KEYS, f"{label}: wrong fields {sorted(set(check) ^ CHECK_KEYS)}")
    fixed = dict(shard=shard, pilot=False, passed=True, roster_sha256=digest, tag_neutral=True,
                 arms_checked=list(ARMS))
    for name, value in fixed.items():
        need(same(check[name], value), f"{label}: {name} should be {value!r}")
    rates, projected = check["seconds_per_1k"], check["projected_seconds"]
    need(isinstance(rates, list) and len(rates) == 8 and all(finite(x) and x > 0 for x in rates),
         f"{label}: needs eight positive timings")
    expected = max(rates) * 1200 * 1.25 + 600
    need(finite(projected) and abs(projected - expected) <= TOLERANCE,
         f"{label}: projected_seconds should be {expected}")
    deadline, gate = check["deadline"], check["gate_time"]
    need(type(deadline) is int and finite(deadline) and deadline > 0,
         f"{label}: deadline must be a positive integer")
    need(finite(gate) and gate > 0, f"{label}: gate_time must be positive")
    need(gate + projected <= deadline, f"{label}: projection passes the deadline")


def check_record(record, game, digest, physical, composition):
    label = game["id"]
    need(set(record) == RECORD_KEYS, f"{label}: wrong fields {sorted(set(record) ^ RECORD_KEYS)}")
    fixed = dict(game=game, pilot=False, roster_sha256=digest, start_sha256=physical,
                 initial_genome_sha256=composition, t=TIMES)
    for name, value in fixed.items():
        need(same(record[name], value), f"{label}: {name} differs from the protocol")
    for name in SERIES:
        need(floats(record[name], len(TIMES)), f"{label}: {name} needs {len(TIMES)} finite floats")
    body, food, share, hybrid, error = (record[name] for name in SERIES)
    need(min(body) > 0, f"{label}: body mass is not positive")
    need(min(food) >= -TOLERANCE, f"{label}: food is negative")
    for name in ("share", "hybrid"):
        need(-TOLERANCE <= min(record[name]) and max(record[name]) <= 1 + TOLERANCE,
             f"{label}: {name} leaves [0, 1]")
    need(max(abs(share[0] - 0.5), abs(hybrid[0]), abs(food[0] - body[0])) <= TOLERANCE,
         f"{label}: unequal start")
    total = body[0] + food[0]
    need(all(abs(b + f - total) <= TOLERANCE * total for b, f in zip(body, food)),
         f"{label}: total mass drifts")
    need(0 <= min(error) and max(error) <= 1e-7, f"{label}: affine_error leaves [0, 1e-7]")


def read_collection(root, roster, digest):
    """Validate both complete shards and return the records in roster order."""
    games, records = roster["games"], []
    check_names(root, {"shard-00", "shard-01"})
    for shard in (0, 1):
        folder = root / f"shard-{shard:02d}"
        check_names(folder, {"check.json", "records"})
        check_names(folder / "records",
                    {f"{game['id']}.json" for game in games if game["shard"] == shard})
        check_receipt(read(folder / "check.json"), shard, digest)
    for game in games:
        record = read(root / f"shard-{game['shard']:02d}" / "records" / f"{game['id']}.json")
        check_record(record, game, digest, roster["physical"][str(game["seed"])],
                     roster["composition"][game["id"]])
        records.append(record)
    return records


def classify(n, r):
    if n == 0.5 or r == 0.5:
        return "tie"
    if n > 0.5:
        return "predicted" if r < 0.5 else "held_evader"
    return "opposite" if r > 0.5 else "held_chaser"


def score_pair(games, late):
    """Score the six games of one matchup for its original evader."""
    first = games[0]
    z = chase_sign(first["candidate"], first["rival"])
    evader = z < 0
    legs, means = [], []
    for i in (0, 2, 4):
        raw = late[i:i + 2]
        average = mean(raw)
        legs.append(raw if evader else [1 - x for x in raw])
        means.append(average if evader else 1 - average)
    n, o, r = means
    return dict(seed=first["seed"], world=first["world"], pair=first["pair"], z=z,
                candidate_evader=evader, normal=legs[0], off=legs[1], reverse=legs[2],
                N=n, O=o, R=r, flip=classify(n, r))


def aggregate(rows):
    result = dict(count=len(rows))
    for name in "NOR":
        result[name] = mean(row[name] for row in rows)
    for a, b in ("NO", "OR", "NR"):
        result[f"{a}-{b}"] = mean(row[a] - row[b] for row in rows)
    result["wins"] = [sum(row[name] > 0.5 for row in rows) for name in "NOR"]
    result["both"] = [sum(min(row[arm]) > 0.5 for row in rows)
                      for arm in ("normal", "off", "reverse")]
    flips = [row["flip"] for row in rows]
    result["flips"] = {name: flips.count(name) for name in FLIPS}
    return result


def repeat_error(records):
    """Largest difference between each normal LE game and its fresh repeat."""
    worst = max(abs(a - b) for start in range(0, len(records), BLOCK) for name in SERIES
                for a, b in zip(records[start][name], records[start + REPEAT][name]))
    need(worst <= REPEAT_TOLERANCE, f"a repeat differs by {worst:.3g}")
    return worst


def decide(games, records):
    """Score validated records in roster order and apply the frozen rules."""
    late = [mean(record["share"][-6:]) for record in records]  # 25,000 to 30,000
    pairs = [score_pair(games[start:start + 6], late[start:start + 6])
             for b in range(BLOCKS) for start in (BLOCK * b + FIRST[pair] for pair in ("LE", "MR"))]
    panels = {name: aggregate([row for row in pairs if row["pair"] == name]) for name in FIRST}
    worlds = {str(w): aggregate([row for row in pairs if row["world"] == w]) for w in WORLDS}
    whole = aggregate(pairs)
    passing = [w for w in WORLDS if worlds[str(w)]["N"] > worlds[str(w)]["O"] > worlds[str(w)]["R"]
               and worlds[str(w)]["N-R"] >= 0.02]
    supported = len(passing) >= 4 and all(
        panel[contrast] >= 0.01 for panel in panels.values() for contrast in ("N-O", "O-R"))
    verdict = "supported" if supported else "mixed" if whole["N-R"] > 0 else "not_supported"
    controls = {name: mean(late[BLOCK * b + offset] for b in range(BLOCKS))
                for name, offset in zip(("normal", "off", "reverse"), SELVES)}
    return dict(verdict=verdict,
                majority_flips=all(p["flips"]["predicted"] > 20 for p in panels.values()),
                passing_worlds=passing, pairs=pairs, all=whole, panels=panels, worlds=worlds,
                controls=dict(controls, repeat_error=repeat_error(records)))


def score(collected):
    raw = ROSTER.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    need(ROSTER_SHA256.read_bytes() == digest.encode() + b"\n",
         f"{ROSTER}: differs from its frozen SHA256")
    roster = parse(raw, ROSTER)
    games = check_roster(roster)
    return decide(games, read_collection(Path(collected), roster, digest))


def main(argv=None):
    parser = argparse.ArgumentParser(description="Independently score the OSCILLIS chase study.")
    parser.add_argument("collected", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args(argv)
    try:
        need(not args.output.exists(), f"{args.output}: already exists")
        result = score(args.collected)
        text = json.dumps(result, indent=2, sort_keys=True, allow_nan=False) + "\n"
        with args.output.open("x", encoding="utf-8") as stream:
            stream.write(text)
    except (Invalid, OSError) as error:
        print(f"recount refused: {error}", file=sys.stderr)
        return 1
    print(f"{result['verdict']}: passing {result['passing_worlds']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
