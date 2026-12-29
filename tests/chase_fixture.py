"""A complete synthetic chase collection for scorer tests. These are never results.

make(collected, roster) reads a real or synthetic roster and invents every score.
It imports neither scorer, so both can be exercised on the same files.

Designed outcome for any roster whose chase signs are nonzero:
  verdict supported, majority_flips true, passing worlds 81 to 84.
  World 85 runs the wrong way (opposite flips). The blocks in SPECIAL give an exact
  tie in N, an exact tie in R, both retained winners and a 1e-9 borderline flip.
"""
import hashlib
import json
import math
from pathlib import Path


SITE = 1 / 32  # Exact in binary, so the two legs of a designed tie average to exactly 0.5.
LEVELS = {"LE": (0.58, 0.52, 0.45), "MR": (0.55, 0.51, 0.47)}  # Evader share at N, O, R.
WRONG_WAY = (0.46, 0.49, 0.53)
SPECIAL = {
    1: (0.5, 0.49, 0.45),
    10: (0.57, 0.52, 0.5),
    19: (0.60, 0.57, 0.53),
    28: (0.47, 0.44, 0.41),
    5: (0.5 + 1e-9, 0.5, 0.5 - 1e-9),
}
MM = {1: 0.51, 0: 0.505, -1: 0.49}
REPEAT_ERROR = 2.0**-42  # About 2.3e-13, inside the 1e-12 allowance.


def chase_sign(a, b):
    """Positive when the rival is the assigned evader."""
    z = math.fsum(x for i in (0, 2, 4, 6) for x in (a[i] * b[i + 1], -a[i + 1] * b[i]))
    return 1 if z > 0 else -1


def evader_level(b, pair, multiplier):
    arm = (1, 0, -1).index(multiplier)
    if b in SPECIAL:
        return SPECIAL[b][arm]
    level = WRONG_WAY[arm] if b >= 32 else LEVELS[pair][arm]
    return level + 0.004 * math.sin(7 * b + 3 * arm + len(pair) * (pair == "MR"))


def candidate_level(game):
    b, pair = game["seed"] - 92001, game["pair"]
    if pair == "MM":
        return MM[game["multiplier"]] + 0.002 * math.sin(b)
    level = evader_level(b, "LE" if pair == "RE" else pair, game["multiplier"])
    if chase_sign(game["candidate"], game["rival"]) > 0:
        level = 1 - level
    return level + (-SITE if game["swap"] else SITE)


def make_record(game, roster_sha, start, genome):
    b, level = game["seed"] - 92001, candidate_level(game)
    # Special blocks stay flat at the end. Elsewhere the six closing samples differ.
    wobble = 0.0 if b in SPECIAL else 0.003
    total = 3400.0 + 2 * b
    body = [total / 2] + [total * (0.6 + 0.01 * game["multiplier"] + t / 1000) for t in range(1, 31)]
    record = dict(
        game=game, pilot=False, roster_sha256=roster_sha, start_sha256=start,
        initial_genome_sha256=genome, t=list(range(0, 30_001, 1000)),
        body=body, food=[total - x for x in body],
        # The first 24 readings favor nobody, so only the frozen window gives the score.
        share=[0.5] * 25 + [level + wobble * math.sin(t + b) for t in range(25, 31)],
        hybrid=[0.0] + [0.1 + 0.001 * t for t in range(1, 31)],
        affine_error=[0.0] + [1e-15 * t for t in range(1, 31)])
    if game["pair"] == "RE" and b == 7:
        record["hybrid"][17] += REPEAT_ERROR
    return record


def make_check(shard, roster_sha):
    return dict(shard=shard, pilot=False, passed=True, roster_sha256=roster_sha, tag_neutral=True,
                seconds_per_1k=[15.0] * 7 + [16.5 + shard], projected_seconds=25350.0 + 1500 * shard,
                deadline=1_800_000_000, gate_time=1_799_960_000.5, arms_checked=[1, 0, -1])


def make(collected: Path, roster: Path) -> Path:
    """Write both synthetic shards to a new directory and return it."""
    raw = Path(roster).read_bytes()
    sha, data = hashlib.sha256(raw).hexdigest(), json.loads(raw)
    collected = Path(collected)
    collected.mkdir(parents=True)
    for shard in (0, 1):
        folder = collected / f"shard-{shard:02d}"
        (folder / "records").mkdir(parents=True)
        (folder / "check.json").write_text(json.dumps(make_check(shard, sha)))
    for game in data["games"]:
        record = make_record(game, sha, data["physical"][str(game["seed"])],
                             data["composition"][game["id"]])
        path = collected / f"shard-{game['shard']:02d}" / "records" / f"{game['id']}.json"
        path.write_text(json.dumps(record))
    return collected
