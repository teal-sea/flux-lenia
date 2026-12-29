"""Check the public chase evidence and reproduce the scores, diagnostics and matchup table.

    python -B -m chase.replay

Needs only Python 3.13 and NumPy 2.5.2. It reads the committed files, writes nothing and
runs no simulation, so it cannot show that the recorded series came from the engine.
Interrupted and practice games are checked but never scored.
"""
from collections import Counter
import hashlib
from pathlib import Path, PurePosixPath
import re
import sys

from chase import inputs, recount, score
from chase.recount import need, read, same
from scripts import chase_diagnostics as diagnostics

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "chase/results/boat-cpu-92001-92040"
MANIFEST_SHA = "85087500babc6d006502d1071472556c75a2b7ba6c07a73b7700aa298b2df028"
ROSTER_SHA = "8717033acb3b018819ec60417b516d956eb4c8377fd0b5062f36fcbe8894b6a8"
RECEIPTS = {
    "union/collected/shard-00": "732dbfe19aef0554a8ea7c653bf499ae55107ae9bf0f5564af1fdcb1824e33eb",
    "union/collected/shard-01": "8a9e3a922152218fa630a29cc234dabcbf300640d943b88b2bf5ac845783915a",
    "pilot/collected/shard-00": "a93415696ca6dff7f683a932adb45b9734dfb3ea11e9679050c9a7f6551380c4"}
INTERRUPTED = 201
# SHA256 of the interrupted game IDs in order, joined by newlines.
INTERRUPTED_SHA = "fce0fd19bb9bc41c4cb8df9dd61db8dd6238f5ae74ca783928678ed907ce05c3"
PRACTICE_SEED, PRACTICE_TIMES = 905, [0, 1000, 2000]
COLUMNS = ("world", "layout_seed", "panel", "original_evader", "original_evader_normal_pct",
           "original_evader_off_pct", "original_evader_reversed_pct", "normal_winner",
           "off_winner", "reversed_winner", "normal_to_reversed_outcome",
           "predicted_flip_from_both_starting_positions", "absolute_pair_coefficient_z")
CONTESTANTS = {"LE": ("late", "early"), "MR": ("middle", "new random rival")}
OUTCOMES = {"predicted": "new evader wins", "opposite": "new chaser wins",
            "held_evader": "original evader wins both", "held_chaser": "original chaser wins both",
            "tie": "tie"}


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def check_manifest(data):
    """Tie every file except the manifest and README.md to one pinned digest."""
    raw = (data / "SHA256SUMS").read_bytes()
    need(sha(raw) == MANIFEST_SHA, "SHA256SUMS differs from its pinned SHA256")
    listed = {}
    for line in raw.decode().removesuffix("\n").split("\n"):
        match = re.fullmatch(r"([0-9a-f]{64})  ([\w./-]+)", line, re.ASCII)
        need(match, f"SHA256SUMS: malformed line {line!r}")
        name, path = match[2], PurePosixPath(match[2])
        need(str(path) == name and not path.is_absolute() and ".." not in path.parts,
             f"SHA256SUMS: unsafe path {name!r}")
        need(name not in listed, f"SHA256SUMS: repeated path {name}")
        listed[name] = match[1]
    found = set()
    for path in data.rglob("*"):
        name = path.relative_to(data).as_posix()
        need(not path.is_symlink() and (path.is_file() or path.is_dir()),
             f"{name}: a link or special file")
        if path.is_file():
            found.add(name)
    odd = sorted(found - {"SHA256SUMS", "README.md"} ^ listed.keys())
    need(not odd, f"inventory differs from SHA256SUMS at {odd[:3]}")
    for name, digest in listed.items():
        need(sha((data / name).read_bytes()) == digest, f"{name}: checksum mismatch")
    return len(listed)


def check_roster(data):
    """Rebuild the roster from the pinned starts and check the receipts issued before play."""
    digest, roster = inputs.load_roster()
    need(digest == ROSTER_SHA, "roster.json differs from its pinned SHA256")
    need(same(inputs.build_roster(), roster), "the rebuilt roster differs from roster.json")
    games = roster["games"]
    counts = Counter((g["pair"], g["multiplier"]) for g in games)
    crosscheck = dict(
        games=len(games), counts={str(k): n for k, n in counts.items()},
        new_rivals=len({tuple(g["rival"]) for g in games if g["pair"] == "MR"}),
        archived_legs_matched=counts["LE", 1],  # build_roster compared these with the archive
        unique_physical=len(set(roster["physical"].values())),
        unique_composition=len(set(roster["composition"].values())))
    need(same(read(data / "checks/identity-crosscheck.json"), crosscheck),
         "identity-crosscheck.json differs from the roster")
    short = read(data / "checks/short.json")
    need(short.get("passed") is True and short.get("roster_sha256") == digest,
         "short.json is not a passed check of this roster")
    for name, pin in RECEIPTS.items():
        need(sha((data / name / "check.json").read_bytes()) == pin,
             f"{name}: receipt differs from its pinned SHA256")
    return digest, roster


def check_scores(data, roster):
    """Run both scorers on the raw games. Return the records in roster order and the result."""
    collected = data / "union/collected"
    result, second = score.score(collected), recount.score(collected)
    need(same(result, second), "the two scorers disagree")
    for name in ("score", "recount"):
        need(same(read(data / f"union/scoring/{name}.json"), result),
             f"{name}.json differs from the replayed score")
    return recount.read_collection(collected, roster, ROSTER_SHA), result


def check_interruption(data, roster):
    """Compare the interrupted games with the accepted ones, byte for byte."""
    folder = data / "interruption/records"
    names = sorted(path.name for path in folder.iterdir())
    ids = [name.removesuffix(".json") for name in names]
    need(len(ids) == INTERRUPTED and sha("\n".join(ids).encode()) == INTERRUPTED_SHA,
         "the interrupted games are not the 201 recorded ones")
    shards = {g["id"]: g["shard"] for g in roster["games"]}
    for name, game in zip(names, ids):
        accepted = data / f"union/collected/shard-{shards[game]:02d}/records/{name}"
        need((folder / name).read_bytes() == accepted.read_bytes(),
             f"interrupted {game} differs from the accepted game")
    # Equal bytes leave nothing to measure, so every published gap must be zero.
    return dict(descriptive=True, compared=len(ids), raw_identical=len(ids), raw_changed=[],
                numerically_identical=len(ids), numerically_changed={},
                earliest_differing_step=None, max_series_gaps=dict.fromkeys(recount.SERIES, 0.))


def world_by_panel(pairs):
    table = {}
    for world in score.WORLDS:
        for panel in score.PANELS:
            rows = [p for p in pairs if (p["world"], p["pair"]) == (world, panel)]
            row = score.aggregate(rows)
            need(len(rows) == 8 and same(row, recount.aggregate(rows)),
                 f"world {world} {panel}: the two scorers disagree")
            table.setdefault(str(world), {})[panel] = row
    return table


def check_diagnostics(data, records, result, overlap):
    pairs = result["pairs"]
    expected = dict(
        diagnostics=diagnostics.diagnose(records, pairs),
        history=diagnostics.compare_history(records, pairs, diagnostics.load_history()),
        world_by_panel=world_by_panel(pairs), overlap=overlap)
    published = read(data / "union/diagnostics.json")
    need(published.keys() == expected.keys(), "diagnostics.json: wrong sections")
    for name, value in expected.items():
        need(same(published[name], value), f"diagnostics.json: {name} differs from the replay")


def comparison(pair):
    """One row of comparisons.csv as text."""
    evader, chaser = CONTESTANTS[pair["pair"]][::1 if pair["candidate_evader"] else -1]
    shares = [pair[arm] for arm in score.LETTERS]
    winners = [evader if x > .5 else chaser if x < .5 else "tie" for x in shares]
    both = min(pair["normal"]) > .5 > max(pair["reverse"])
    return [str(pair["world"]), str(pair["seed"]), pair["pair"], evader,
            *(f"{100 * x:.6f}" for x in shares), *winners, OUTCOMES[pair["flip"]],
            str(int(both)), repr(abs(pair["z"]))]


def check_comparisons(data, result):
    lines = (data / "comparisons.csv").read_bytes().decode().split("\n")
    expected = [list(COLUMNS), *map(comparison, result["pairs"])]
    need(len(lines) == len(expected) + 1 and lines[-1] == "",
         f"comparisons.csv: expected {len(expected)} lines")
    for n, (line, row) in enumerate(zip(lines, expected), 1):
        cells = line.split(",")
        wrong = [k for k, a, b in zip(COLUMNS, cells, row) if a != b]
        need(cells == row, f"comparisons.csv line {n}: wrong {wrong or 'number of cells'}")
    return len(expected) - 1


def check_pilot(data, roster):
    """Check the 16 practice games: block 0 of the roster on a separate layout."""
    root = data / "pilot/collected"
    recount.check_names(root, {"shard-00"})
    recount.check_names(root / "shard-00", {"check.json", "records"})
    receipt = read(root / "shard-00/check.json")
    need(receipt.get("pilot") is True, "practice receipt: pilot should be true")
    recount.check_receipt(dict(receipt, pilot=False), 0, ROSTER_SHA)
    games = [dict(g, seed=PRACTICE_SEED) for g in roster["games"][:recount.BLOCK]]
    folder = root / "shard-00/records"
    names = [f"{g['id']}.json" for g in games]
    need({p.name for p in folder.iterdir()} == set(names), "missing or unexpected practice games")
    records = [read(folder / name) for name in names]
    starts, genomes = set(), {}
    for game, row in zip(games, records):
        label = f"practice {game['id']}"
        need(row.keys() == recount.RECORD_KEYS, f"{label}: wrong fields")
        for key, value in dict(game=game, pilot=True, roster_sha256=ROSTER_SHA,
                               t=PRACTICE_TIMES).items():
            need(same(row[key], value), f"{label}: {key} differs from the protocol")
        for key in recount.SERIES:
            need(recount.floats(row[key], len(PRACTICE_TIMES)), f"{label}: {key} is malformed")
        total = row["body"][0] + row["food"][0]
        need(all(abs(b + f - total) <= recount.TOLERANCE * total
                 for b, f in zip(row["body"], row["food"])), f"{label}: mass drifts")
        for key, slack, top in (("share", recount.TOLERANCE, 1), ("hybrid", recount.TOLERANCE, 1),
                                ("affine_error", 0, 1e-7)):
            need(-slack <= min(row[key]) and max(row[key]) <= top + slack,
                 f"{label}: {key} is out of range")
        starts.add(row["start_sha256"])
        contest = game["swap"], *game["candidate"], *game["rival"]
        genomes.setdefault(contest, set()).add(row["initial_genome_sha256"])
    need(len(starts) == 1 and all(map(recount.digest_text, starts))
         and not starts & set(roster["physical"].values()),
         "practice games must share one start that no scored game uses")
    need(all(len(x) == 1 for x in genomes.values())
         and len(set.union(*genomes.values())) == len(genomes),
         "practice genome digests do not match their contests")
    gap = diagnostics.series_gap(records[0], records[recount.REPEAT])
    need(gap <= recount.REPEAT_TOLERANCE, f"the practice repeat differs by {gap:.3g}")
    return len(records)


def replay(data):
    """Run every check in order and yield one line for each."""
    yield f"manifest: {check_manifest(data)} files"
    _, roster = check_roster(data)
    yield f"roster: {len(roster['games'])} games rebuilt from the archived starts"
    records, result = check_scores(data, roster)
    yield f"scores: {len(records)} games, both scorers match exactly"
    overlap = check_interruption(data, roster)
    yield f"interruption: {overlap['compared']} games identical to the accepted ones, not scored"
    check_diagnostics(data, records, result, overlap)
    yield "diagnostics: all sections match exactly"
    yield f"comparisons: {check_comparisons(data, result)} rows match"
    yield f"pilot: {check_pilot(data, roster)} practice games valid, not scored"
    yield f"ALL CHECKS PASSED: {result['verdict']}, passing worlds {result['passing_worlds']}"


def main(data=DATA):
    try:
        for line in replay(data):
            print(line, flush=True)
    except Exception as error:  # Damaged evidence can break a check in many ways.
        text = str(error).replace(f"{data}/", "").replace(f"{ROOT}/", "")
        print(f"chase.replay: FAIL: {type(error).__name__}: {text}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
