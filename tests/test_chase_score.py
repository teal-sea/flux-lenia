"""Offline checks for the primary chase scorer, on synthetic records only."""
import copy
import hashlib
import json
import math
from pathlib import Path

import numpy as np
import pytest

from chase import score
from chase_fixture import REPEAT_ERROR, make, make_check, make_record


LEAGUE = Path(__file__).resolve().parents[1] / "timeleague" / "roster.json"
ARMS = (1, 0, -1)
SHA = "0" * 64


def digest(value):
    return hashlib.sha256(json.dumps(value).encode()).hexdigest()


@pytest.fixture(scope="module")
def plain_roster():
    """The protocol's roster with stand-in digests, written out by hand."""
    old = json.loads(LEAGUE.read_bytes())["games"]
    contests = [("LE", m, s) for m in ARMS for s in (0, 1)] + [("RE", 1, 0), ("MM", 1, 0)]
    contests += [("MR", m, s) for m in ARMS for s in (0, 1)] + [("MM", 0, 0), ("MM", -1, 0)]
    games = []
    for b in range(40):
        u = np.random.default_rng([2026122901, b]).normal(size=8)
        middle, late, early = old[28 * b]["candidate"], old[28 * b + 4]["candidate"], old[28 * b + 4]["rival"]
        sides = dict(LE=(late, early), RE=(late, early), MM=(middle, middle),
                     MR=(middle, (u / np.linalg.norm(u)).tolist()))
        for pair, multiplier, swap in contests:
            games.append(dict(id=f"g{len(games):04d}", shard=b % 2, world=81 + b // 8, slot=b % 8,
                              seed=92001 + b, pair=pair, swap=swap, candidate=sides[pair][0],
                              rival=sides[pair][1], multiplier=multiplier))
    return dict(games=games, physical={str(92001 + b): digest(b) for b in range(40)},
                composition={g["id"]: digest([g[k] for k in ("seed", "swap", "candidate", "rival")])
                             for g in games})


@pytest.fixture
def roster(plain_roster):
    return json.loads(json.dumps(plain_roster))


def write_roster(folder, roster):
    path = folder / "roster.json"
    path.write_text(json.dumps(roster, sort_keys=True, separators=(",", ":")) + "\n")
    (folder / "roster.sha256").write_text(hashlib.sha256(path.read_bytes()).hexdigest() + "\n")
    return path


@pytest.fixture(scope="module")
def tree(tmp_path_factory, plain_roster):
    """One valid collection. Tests that damage it must restore it."""
    folder = tmp_path_factory.mktemp("chase")
    path = write_roster(folder, plain_roster)
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(score, "ROSTER", path)
        yield make(folder / "collected", path)


@pytest.fixture(scope="module")
def result(tree):
    return score.score(tree)


# Whole collection

def test_decisions(result):
    assert set(result) == {"verdict", "majority_flips", "passing_worlds", "pairs", "all", "panels",
                           "worlds", "controls"}
    assert result["verdict"] == "supported"
    assert result["majority_flips"] is True
    assert result["passing_worlds"] == [81, 82, 83, 84]
    for panel in ("LE", "MR"):
        flips = result["panels"][panel]["flips"]
        assert flips == dict(predicted=28, opposite=8, held_evader=1, held_chaser=1, tie=2)
    assert result["all"]["count"] == 80
    assert result["panels"]["LE"]["count"] == 40
    assert {w: row["count"] for w, row in result["worlds"].items()} == {str(w): 16 for w in range(81, 86)}
    assert result["worlds"]["85"]["N-R"] < 0


def test_pairs(result):
    rows = result["pairs"]
    assert [(r["seed"], r["pair"]) for r in rows] == [
        (92001 + b, p) for b in range(40) for p in ("LE", "MR")]
    assert {r["candidate_evader"] for r in rows} == {True, False}
    for row in rows:
        assert set(row) == {"seed", "world", "pair", "z", "candidate_evader", "normal", "off",
                            "reverse", "N", "O", "R", "flip"}
        assert row["candidate_evader"] is (row["z"] < 0)
        assert row["world"] == 81 + (row["seed"] - 92001) // 8
        for arm, key in (("normal", "N"), ("off", "O"), ("reverse", "R")):
            assert row[key] == pytest.approx(sum(row[arm]) / 2, abs=1e-15)
            # The first site helps the candidate, whichever side is the evader.
            assert (row[arm][0] > row[arm][1]) is row["candidate_evader"]
    flips = {b: {r["flip"] for r in rows if r["seed"] == 92001 + b} for b in (1, 5, 10, 19, 28, 39)}
    assert flips == {1: {"tie"}, 5: {"predicted"}, 10: {"tie"}, 19: {"held_evader"},
                     28: {"held_chaser"}, 39: {"opposite"}}
    assert all(r["N"] == 0.5 for r in rows if r["seed"] == 92002)
    assert all(r["R"] == 0.5 for r in rows if r["seed"] == 92011)


def test_controls(result):
    wobble = math.fsum(0.002 * math.sin(b) + 0.003 * math.sin(t + b) / 6 * (b not in (1, 5, 10, 19, 28))
                       for b in range(40) for t in range(25, 31)) / 40
    wobble -= 5 * math.fsum(0.002 * math.sin(b) for b in range(40)) / 40
    controls = result["controls"]
    assert set(controls) == {"normal", "off", "reverse", "repeat_error"}
    assert controls["normal"] == pytest.approx(0.51 + wobble, abs=1e-12)
    assert controls["off"] == pytest.approx(0.505 + wobble, abs=1e-12)
    assert controls["reverse"] == pytest.approx(0.49 + wobble, abs=1e-12)
    assert controls["repeat_error"] == pytest.approx(REPEAT_ERROR, rel=1e-3)


def test_main_writes_once(tree, result, tmp_path):
    output = tmp_path / "out" / "score.json"
    assert score.main([str(tree), str(output)]) == 0
    before = output.read_bytes()
    assert json.loads(before) == result
    assert score.main([str(tree), str(output)]) == 2
    assert output.read_bytes() == before


# Orientation and arithmetic

A = [1.0, 0.0] + [0.0] * 6
B = [0.0, 0.5] + [0.0] * 6


def test_chase_sign_and_order():
    assert score.chase(A, B) == 0.5
    assert score.chase(B, A) == -0.5
    assert score.chase([0.0, 1.0] * 4, [0.25, 0.0] * 4) == -1.0
    assert score.chase(A, A) == 0


@pytest.mark.parametrize("a,b,evader", [(B, A, True), (A, B, False)])
def test_same_original_side_in_every_arm(a, b, evader):
    row = score.pair_row(dict(seed=92001, world=81, pair="LE", candidate=a, rival=b),
                         [[0.75, 0.5], [0.5, 0.5], [0.25, 0.375]])
    assert row["candidate_evader"] is evader
    if evader:
        assert (row["normal"], row["reverse"]) == ([0.75, 0.5], [0.25, 0.375])
        assert (row["N"], row["O"], row["R"], row["flip"]) == (0.625, 0.5, 0.3125, "predicted")
    else:
        assert (row["normal"], row["reverse"]) == ([0.25, 0.5], [0.75, 0.625])
        assert (row["N"], row["O"], row["R"], row["flip"]) == (0.375, 0.5, 0.6875, "opposite")


def test_complement_follows_the_average():
    """Averaging complemented legs would lose the last bit here."""
    legs = [0.01, 0.08]
    assert 1 - math.fsum(legs) / 2 != math.fsum(1 - x for x in legs) / 2
    row = score.pair_row(dict(seed=92001, world=81, pair="LE", candidate=A, rival=B), [legs] * 3)
    assert row["N"] == 1 - math.fsum(legs) / 2


@pytest.mark.parametrize("n,r,flip", [
    (0.6, 0.4, "predicted"), (0.4, 0.6, "opposite"), (0.6, 0.6, "held_evader"),
    (0.4, 0.4, "held_chaser"), (0.5, 0.4, "tie"), (0.6, 0.5, "tie"), (0.5, 0.5, "tie"),
    (math.nextafter(0.5, 1), math.nextafter(0.5, 0), "predicted")])
def test_flip(n, r, flip):
    assert score.flip(n, r) == flip


def paired(n, o, r, pair="LE", world=81, spread=0.0):
    legs = [[x + spread, x - spread] for x in (n, o, r)]
    return dict(world=world, pair=pair, N=n, O=o, R=r, flip=score.flip(n, r),
                **dict(zip(("normal", "off", "reverse"), legs)))


def test_aggregate():
    got = score.aggregate([paired(0.75, 0.5, 0.25, spread=0.125), paired(0.625, 0.625, 0.625, spread=0.25)])
    assert got == {"count": 2, "N": 0.6875, "O": 0.5625, "R": 0.4375, "N-O": 0.125, "O-R": 0.125,
                   "N-R": 0.25, "wins": [2, 1, 1], "both": [1, 0, 0],
                   "flips": dict(predicted=1, opposite=0, held_evader=1, held_chaser=0, tie=0)}


# Decisions

def decide(levels, panels=("LE", "MR")):
    """Five histories of eight pairs per panel, at one level or one level per (world, panel)."""
    rows = [paired(*(levels(w, p) if callable(levels) else levels), pair=p, world=w)
            for w in range(81, 86) for _ in range(8) for p in panels]
    got = score.decide(rows)
    return got["verdict"], got["majority_flips"], got["passing_worlds"]


GOOD, FLAT, BACK = (0.5625, 0.5, 0.4375), (0.5, 0.5, 0.5), (0.4375, 0.5, 0.5625)
EVERY = [81, 82, 83, 84, 85]


@pytest.mark.parametrize("levels,want", [
    (GOOD, ("supported", True, EVERY)),
    (BACK, ("not_supported", False, [])),
    (FLAT, ("not_supported", False, [])),
    (lambda w, p: GOOD if w < 85 else FLAT, ("supported", True, EVERY[:4])),
    (lambda w, p: GOOD if w < 84 else FLAT, ("mixed", True, EVERY[:3])),
    # Shift without any change of winner.
    ((0.75, 0.6875, 0.625), ("supported", False, EVERY)),
    # Each step must reach 0.01 in each panel, even when every history passes.
    ((0.5625, 0.5, 0.4951171875), ("mixed", True, EVERY)),
    (lambda w, p: GOOD if p == "LE" else FLAT, ("mixed", False, EVERY)),
    (lambda w, p: GOOD if p == "MR" else (0.505, 0.5, 0.495), ("mixed", True, EVERY)),
    # Ordered, but the total change is below 0.02.
    ((0.509, 0.5, 0.491), ("mixed", True, [])),
    # A large total change without the order N > O > R.
    ((0.5625, 0.5625, 0.4375), ("mixed", True, []))])
def test_decide(levels, want):
    assert decide(levels) == want


def test_majority_needs_more_than_twenty_in_each_panel():
    def rows(le, mr):
        return [paired(*(GOOD if i < n else FLAT), pair=p, world=81 + i // 8)
                for p, n in (("LE", le), ("MR", mr)) for i in range(40)]
    assert score.decide(rows(21, 21))["majority_flips"] is True
    assert score.decide(rows(20, 40))["majority_flips"] is False
    assert score.decide(rows(40, 20))["majority_flips"] is False


# Corruption

def put(key, index, value):
    return lambda r: r[key].__setitem__(index, value)


BAD_RECORDS = {
    "pilot": lambda r: r.update(pilot=True),
    "pilot type": lambda r: r.update(pilot=0),
    "practice seed": lambda r: r["game"].update(seed=905),
    "arm": lambda r: r["game"].update(multiplier=-1),
    "arm type": lambda r: r["game"].update(multiplier=1.0),
    "arm boolean": lambda r: r["game"].update(multiplier=True),
    "arm missing": lambda r: r["game"].pop("multiplier"),
    "pair": lambda r: r["game"].update(pair="RE"),
    "tags exchanged": lambda r: r["game"].update(candidate=r["game"]["rival"], rival=r["game"]["candidate"]),
    "roster hash": lambda r: r.update(roster_sha256="1" * 64),
    "start hash": lambda r: r.update(start_sha256="1" * 64),
    "genome hash": lambda r: r.update(initial_genome_sha256="1" * 64),
    "genome hash missing": lambda r: r.pop("initial_genome_sha256"),
    "extra field": lambda r: r.update(note=1),
    "invalid": lambda r: r.update(invalid=None),
    "short": lambda r: r["share"].pop(),
    "schedule": put("t", 7, 7001),
    "schedule type": put("t", 7, 7000.0),
    "nonfinite": put("body", 4, float("nan")),
    "integer": put("share", 4, 1),
    "boolean": put("share", 4, True),
    "share": put("share", 9, 1.0001),
    "initial share": put("share", 0, 0.501),
    "initial hybrid": put("hybrid", 0, 0.001),
    "mass drift": lambda r: put("food", 12, r["food"][12] + 0.001)(r),
    "no mass": put("body", 12, 0.0),
    "affine": put("affine_error", 3, 2e-7),
}


@pytest.mark.parametrize("fault", BAD_RECORDS)
def test_bad_record_is_rejected(roster, fault):
    game = roster["games"][0]
    record = make_record(copy.deepcopy(game), SHA, "a" * 64, "b" * 64)
    score.check_record(record, game, SHA, "a" * 64, "b" * 64)
    BAD_RECORDS[fault](record)
    with pytest.raises(ValueError):
        score.check_record(record, game, SHA, "a" * 64, "b" * 64)


@pytest.mark.parametrize("change", [
    dict(passed=False), dict(passed=1), dict(pilot=True), dict(tag_neutral=False), dict(shard=0),
    dict(shard=True), dict(roster_sha256="1" * 64), dict(error="late"), dict(note=1),
    dict(arms_checked=[1, 0]), dict(arms_checked=[-1, 0, 1]), dict(arms_checked=[True, 0, -1]),
    dict(seconds_per_1k=[17.5] * 7), dict(seconds_per_1k=[1.0] * 7 + [0.0]),
    dict(projected_seconds=26850.001), dict(deadline=1.8e9), dict(deadline=None),
    dict(gate_time=1_799_973_151.0), dict(gate_time=float("nan")), dict(gate_time=True)])
def test_bad_check_is_rejected(change):
    check = make_check(1, SHA)
    score.check_shard(check, 1, SHA)
    with pytest.raises(ValueError):
        score.check_shard(check | change, 1, SHA)


@pytest.mark.parametrize("key", list(make_check(0, SHA)))
def test_check_needs_every_key(key):
    check = make_check(0, SHA)
    del check[key]
    with pytest.raises(ValueError):
        score.check_shard(check, 0, SHA)


RECORD = "shard-01/records/g0024.json"
REPEAT = "shard-00/records/g0006.json"


def edit(name, change):
    def damage(root):
        value = json.loads((root / name).read_bytes())
        change(value)
        (root / name).write_text(json.dumps(value))
    return name, damage


def nudge(key, amount):
    return lambda r: r[key].__setitem__(20, r[key][20] + amount)


BAD_TREES = {
    "missing": (RECORD, lambda d: (d / RECORD).unlink(), "g0024"),
    "truncated": (RECORD, lambda d: (d / RECORD).write_text('{"game":'), "g0024"),
    "duplicate key": (RECORD, lambda d: (d / RECORD).write_text('{"a": 1, "a": 2}'), "duplicate"),
    "copied record": (RECORD, lambda d: (d / RECORD).write_bytes((d / REPEAT).read_bytes()), "g0024"),
    "extra": ("shard-01/records/g9999.json",
              lambda d: (d / "shard-01/records/g9999.json").write_text("{}"), "g9999"),
    "extra in shard": ("shard-01/log", lambda d: (d / "shard-01/log").write_text(""), "log"),
    "third shard": ("shard-02", lambda d: (d / "shard-02").write_text(""), "shard-02"),
    "missing check": ("shard-01/check.json", lambda d: (d / "shard-01/check.json").unlink(), "check.json"),
    "repeat share": (*edit(REPEAT, nudge("share", 1e-11)), "repeat"),
    "repeat hybrid": (*edit(REPEAT, nudge("hybrid", -1e-11)), "repeat"),
    "repeat affine": (*edit(REPEAT, nudge("affine_error", 1e-11)), "repeat"),
    "repeat body": (*edit(REPEAT, nudge("body", 1e-10)), "repeat"),
    "repeat food": (*edit(REPEAT, nudge("food", 1e-10)), "repeat"),
}


@pytest.mark.parametrize("fault", BAD_TREES)
def test_bad_collection_writes_nothing(tree, tmp_path, capsys, fault):
    name, damage, message = BAD_TREES[fault]
    path, output = tree / name, tmp_path / "score.json"
    before = path.read_bytes() if path.exists() else None
    try:
        damage(tree)
        assert score.main([str(tree), str(output)]) == 2
    finally:
        path.unlink(missing_ok=True)
        if before is not None:
            path.write_bytes(before)
    assert message in capsys.readouterr().err
    assert not output.exists()


def test_both_shards_are_required(tree, capsys, tmp_path):
    moved = tree.parent / "away"
    (tree / "shard-01").rename(moved)
    try:
        assert score.main([str(tree), str(tmp_path / "score.json")]) == 2
    finally:
        moved.rename(tree / "shard-01")
    assert "shard-01" in capsys.readouterr().err


def games(ids, **change):
    return lambda r: [r["games"][n].update(copy.deepcopy(change)) for n in ids]


UNIT = [1.0] + [0.0] * 7
BAD_ROSTERS = {
    "short": (lambda r: r["games"].pop(), "640"),
    "extra top key": (lambda r: r.update(samples=[]), "keys"),
    "order": (lambda r: r["games"].reverse(), "g0000"),
    "arms exchanged": (games([0], multiplier=-1), "g0000: multiplier"),
    "arm type": (games([2], multiplier=False), "g0002: multiplier"),
    "shard not strided": (games([16], shard=0), "g0016: shard"),
    "practice seed": (games([0], seed=905), "g0000: seed"),
    "extra key": (games([0], note=1), "g0000: wrong keys"),
    "one leg": (games([1], candidate=UNIT), "g0001: L "),
    "repeat genome": (games([6], rival=UNIT), "g0006: E "),
    "self control": (games([7], rival=UNIT), "g0007: M "),
    "reverse opponent": (games([12, 13], rival=UNIT), "g0012: R "),
    "integer genome": (games([0], candidate=[1] + [0.0] * 7), "g0000"),
    "large genome": (games([0], candidate=[1.5] + [0.0] * 7), "g0000"),
    "no direction": (games(range(8, 14), rival=[0.0] * 8), "no chase direction"),
    "opponent reused": (lambda r: games(range(24, 30), rival=r["games"][8]["rival"])(r), "opponent"),
    "seed missing": (lambda r: r["physical"].pop("92040"), "physical"),
    "shared start": (lambda r: r["physical"].update({"92002": r["physical"]["92001"]}), "physical"),
    "bad digest": (lambda r: r["composition"].update(g0000="A" * 64), "composition"),
    "arms differ at start": (lambda r: r["composition"].update(g0002="1" * 64), "g0002"),
    "swap has no effect": (lambda r: [r["composition"].update({f"g{n:04d}": r["composition"]["g0000"]})
                                      for n in (1, 3, 5)], "g0001"),
}


@pytest.mark.parametrize("fault", BAD_ROSTERS)
def test_bad_roster_is_rejected(tmp_path, roster, fault):
    change, message = BAD_ROSTERS[fault]
    change(roster)
    with pytest.raises(ValueError, match=message):
        score.load_roster(write_roster(tmp_path, roster))


def test_roster_digest_is_exact(tmp_path, roster):
    path = write_roster(tmp_path, roster)
    score.load_roster(path)
    sha = (tmp_path / "roster.sha256").read_text()
    for text in (sha.strip(), sha.upper(), SHA + "\n"):
        (tmp_path / "roster.sha256").write_text(text)
        with pytest.raises(ValueError, match="roster.sha256"):
            score.load_roster(path)


# Sensitivity of the score to what was measured

def test_exchanging_normal_and_reverse_turns_the_result_round(tree, result):
    """Swap the measured series of the two arms, keeping every header valid."""
    folder, saved = tree / "shard-00" / "records", {}
    try:
        for a, b in [(8, 12), (9, 13)]:
            paths = [folder / f"g{n:04d}.json" for n in (a, b)]
            texts = [p.read_bytes() for p in paths]
            saved.update(zip(paths, texts))
            one, two = map(json.loads, texts)
            for key in ("body", "food", "share", "hybrid", "affine_error"):
                one[key], two[key] = two[key], one[key]
            for path, value in zip(paths, (one, two)):
                path.write_text(json.dumps(value))
        got = score.score(tree)["pairs"][1]
    finally:
        for path, text in saved.items():
            path.write_bytes(text)
    want = result["pairs"][1]
    assert (want["flip"], got["flip"]) == ("predicted", "opposite")
    assert (got["N"], got["O"], got["R"]) == (want["R"], want["O"], want["N"])
