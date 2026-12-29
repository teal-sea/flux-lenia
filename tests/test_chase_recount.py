import copy
import hashlib
import json
import math
from pathlib import Path
import random

import pytest

from chase import recount

HISTORY = Path(__file__).resolve().parents[1] / "timeleague" / "roster.json"


def sha(text):
    return hashlib.sha256(text.encode()).hexdigest()


def direction(a, b):
    return math.fsum(x for i in (0, 2, 4, 6) for x in (a[i] * b[i + 1], -a[i + 1] * b[i]))


def make_roster():
    """Write the protocol's block layout out by hand, with synthetic new rivals."""
    old = json.loads(HISTORY.read_bytes())["games"]
    rng = random.Random(7)
    games = []
    for b in range(40):
        late, early = old[28 * b + 4]["candidate"], old[28 * b + 4]["rival"]
        middle = old[28 * b]["candidate"]
        draw = [rng.gauss(0, 1) for _ in range(8)]
        rival = [x / math.hypot(*draw) for x in draw]
        plan = [("LE", 1, 0), ("LE", 1, 1), ("LE", 0, 0), ("LE", 0, 1), ("LE", -1, 0),
                ("LE", -1, 1), ("RE", 1, 0), ("MM", 1, 0), ("MR", 1, 0), ("MR", 1, 1),
                ("MR", 0, 0), ("MR", 0, 1), ("MR", -1, 0), ("MR", -1, 1), ("MM", 0, 0),
                ("MM", -1, 0)]
        for i, (pair, multiplier, swap) in enumerate(plan):
            a, r = {"LE": (late, early), "RE": (late, early), "MM": (middle, middle),
                    "MR": (middle, rival)}[pair]
            games.append(dict(id=f"g{16 * b + i:04d}", shard=b % 2, world=81 + b // 8, slot=b % 8,
                              seed=92001 + b, pair=pair, swap=swap, candidate=a, rival=r,
                              multiplier=multiplier))
    return dict(games=games, physical={str(s): sha(f"body {s}") for s in range(92001, 92041)},
                composition={g["id"]: sha(json.dumps([g[k] for k in (
                    "seed", "swap", "candidate", "rival")])) for g in games})


def evader_shares(game):
    """Default original-evader score for one leg."""
    return {1: 0.75, 0: 0.5, -1: 0.25}[game["multiplier"]]


def make_records(roster, digest, scores=evader_shares):
    records = []
    for game in roster["games"]:
        late = scores(game)
        if game["pair"] != "MM" and direction(game["candidate"], game["rival"]) > 0:
            late = 1 - late
        records.append(dict(
            game=game, pilot=False, roster_sha256=digest,
            start_sha256=roster["physical"][str(game["seed"])],
            initial_genome_sha256=roster["composition"][game["id"]],
            t=[1000 * i for i in range(31)], body=[100.0] + [120.0] * 30,
            food=[100.0] + [80.0] * 30, share=[0.5] * 25 + [late] * 6,
            hybrid=[0.0] + [0.1] * 30, affine_error=[0.0] * 31))
    return records


def dump(value):
    return json.dumps(value, sort_keys=True, allow_nan=False, separators=(",", ":")) + "\n"


class Study:
    def __init__(self, root):
        self.root, self.path, self.collected = root, root / "roster.json", root / "collected"
        self.roster = make_roster()
        self.write_roster(self.roster)
        self.records = make_records(self.roster, self.digest)
        for shard in (0, 1):
            (self.folder(shard) / "records").mkdir(parents=True)
            self.write(self.folder(shard) / "check.json", self.check(shard))
        for record in self.records:
            self.write(self.file(record), record)

    def write(self, path, value):
        path.write_text(json.dumps(value))

    def write_roster(self, roster):
        text = dump(roster)
        self.digest = sha(text)
        self.path.write_text(text)
        (self.root / "roster.sha256").write_text(self.digest + "\n")

    def folder(self, shard):
        return self.collected / f"shard-{shard:02d}"

    def file(self, record):
        game = record["game"]
        return self.folder(game["shard"]) / "records" / f"{game['id']}.json"

    def check(self, shard):
        return dict(shard=shard, pilot=False, passed=True, roster_sha256=self.digest,
                    tag_neutral=True, seconds_per_1k=[10.0] * 7 + [12.0],
                    projected_seconds=12.0 * 1200 * 1.25 + 600, deadline=1_900_000_000,
                    gate_time=1_899_970_000.5, arms_checked=[1, 0, -1])


@pytest.fixture(scope="module")
def study(tmp_path_factory):
    return Study(tmp_path_factory.mktemp("study"))


@pytest.fixture(autouse=True)
def use_roster(study, monkeypatch):
    monkeypatch.setattr(recount, "ROSTER", study.path)
    monkeypatch.setattr(recount, "ROSTER_SHA256", study.root / "roster.sha256")


def scored(study, scores):
    return recount.decide(study.roster["games"], make_records(study.roster, study.digest, scores))


def test_full_collection_shape_and_values(study):
    result = recount.score(study.collected)
    assert set(result) == {"verdict", "majority_flips", "passing_worlds", "pairs", "all",
                           "panels", "worlds", "controls"}
    assert result["verdict"] == "supported" and result["majority_flips"] is True
    assert result["passing_worlds"] == [81, 82, 83, 84, 85]
    assert [(r["seed"], r["pair"]) for r in result["pairs"]] == [
        (92001 + b, pair) for b in range(40) for pair in ("LE", "MR")]
    signs = set()
    for i, row in enumerate(result["pairs"]):
        game = study.roster["games"][16 * (i // 2) + 8 * (i % 2)]
        z = direction(game["candidate"], game["rival"])
        signs.add(z > 0)
        assert row == dict(
            seed=game["seed"], world=game["world"], pair=game["pair"], z=z, candidate_evader=z < 0,
            normal=[0.75, 0.75], off=[0.5, 0.5], reverse=[0.25, 0.25], N=0.75, O=0.5, R=0.25,
            flip="predicted")
    assert signs == {True, False}
    flips = dict(predicted=80, opposite=0, held_evader=0, held_chaser=0, tie=0)
    whole = {"count": 80, "N": 0.75, "O": 0.5, "R": 0.25, "N-O": 0.25, "O-R": 0.25, "N-R": 0.5,
             "wins": [80, 0, 0], "both": [80, 0, 0], "flips": flips}
    assert result["all"] == whole
    assert {k: v["count"] for k, v in result["panels"].items()} == {"LE": 40, "MR": 40}
    assert {k: v["count"] for k, v in result["worlds"].items()} == {
        str(w): 16 for w in range(81, 86)}
    assert result["controls"] == dict(normal=0.75, off=0.5, reverse=0.25, repeat_error=0.0)


def test_signed_orientation():
    a, b = [1.0] + [0.0] * 7, [0.0, 0.5] + [0.0] * 6
    assert recount.chase_sign(a, b) == 0.5
    assert recount.chase_sign(b, a) == -0.5
    assert recount.chase_sign([0.0] * 7 + [1.0], [0.0] * 6 + [0.25, 0.0]) == -0.25


def test_legs_are_averaged_before_the_win(study):
    def scores(game):
        return (0.875, 0.375)[game["swap"]] if game["multiplier"] == 1 else 0.25
    result = scored(study, scores)
    assert result["pairs"][0]["normal"] == [0.875, 0.375]
    assert result["pairs"][0]["N"] == 0.625
    assert result["all"]["wins"] == [80, 0, 0] and result["all"]["both"] == [0, 0, 0]


def test_only_the_last_six_samples_count(study):
    records = make_records(study.roster, study.digest)
    for record in records:
        record["share"][24] = 0.99
    records[7]["share"][25:] = [0.0, 0.25, 0.5, 0.75, 1.0, 0.5]
    result = recount.decide(study.roster["games"], records)
    assert result["all"]["N"] == 0.75
    assert result["controls"]["normal"] == (39 * 0.75 + 0.5) / 40


@pytest.mark.parametrize("n, r, flip", [
    (0.75, 0.25, "predicted"), (0.25, 0.75, "opposite"), (0.75, 0.625, "held_evader"),
    (0.25, 0.375, "held_chaser"), (0.5, 0.25, "tie"), (0.75, 0.5, "tie"), (0.5, 0.5, "tie")])
def test_flip_classes(study, n, r, flip):
    result = scored(study, lambda g: {1: n, 0: 0.5, -1: r}[g["multiplier"]])
    assert {row["flip"] for row in result["pairs"]} == {flip}
    assert result["all"]["flips"][flip] == 80
    assert result["majority_flips"] is (flip == "predicted")


def test_reversed_labels_reverse_the_answer(study):
    result = scored(study, lambda g: 1 - evader_shares(g))
    assert result["verdict"] == "not_supported" and result["passing_worlds"] == []
    assert result["all"]["flips"]["opposite"] == 80


@pytest.mark.parametrize("failing, verdict", [((85,), "supported"), ((84, 85), "mixed")])
def test_four_histories_are_required(study, failing, verdict):
    result = scored(study, lambda g: 0.625 if g["world"] in failing else evader_shares(g))
    assert result["verdict"] == verdict
    assert result["passing_worlds"] == [w for w in range(81, 86) if w not in failing]


def test_each_panel_needs_both_contrasts(study):
    def scores(game):
        if game["pair"] == "MR":
            return {1: 0.75, 0: 0.745, -1: 0.25}[game["multiplier"]]
        return evader_shares(game)
    result = scored(study, scores)
    assert result["passing_worlds"] == [81, 82, 83, 84, 85] and result["verdict"] == "mixed"


def test_small_history_shift_fails(study):
    result = scored(study, lambda g: {1: 0.7595, 0: 0.75, -1: 0.7405}[g["multiplier"]])
    assert result["passing_worlds"] == [] and result["verdict"] == "mixed"


@pytest.mark.parametrize("flipped, majority", [(20, False), (21, True)])
def test_majority_is_strict_in_each_panel(study, flipped, majority):
    def scores(game):
        kept = game["pair"] == "MR" and game["seed"] - 92001 >= flipped
        return 0.625 if kept else evader_shares(game)
    result = scored(study, scores)
    assert result["panels"]["MR"]["flips"]["predicted"] == flipped
    assert result["majority_flips"] is majority


@pytest.mark.parametrize("name", recount.SERIES)
def test_repeat_error_covers_every_series(study, name):
    records = make_records(study.roster, study.digest)
    records[6][name][3] += 5e-13
    error = recount.decide(study.roster["games"], records)["controls"]["repeat_error"]
    assert 0 < error <= 1e-12
    records[6][name][3] += 1e-9
    with pytest.raises(recount.Invalid, match="repeat"):
        recount.decide(study.roster["games"], records)


def put(*path, value):
    def change(data):
        for key in path[:-1]:
            data = data[key]
        data[path[-1]] = value
    return change


@pytest.mark.parametrize("change", [
    put("pilot", value=True), put("pilot", value=0), put("roster_sha256", value="0" * 64),
    put("start_sha256", value="0" * 64), put("initial_genome_sha256", value="0" * 64),
    put("game", "multiplier", value=-1), put("game", "multiplier", value=1.0),
    put("game", "swap", value=False), put("game", "id", value="g0001"),
    put("t", 30, value=31000), put("t", 0, value=0.0), put("share", 30, value=math.nan),
    put("share", 30, value=math.inf), put("share", 30, value=1), put("share", 30, value=1.1),
    put("share", 0, value=0.6), put("hybrid", 0, value=0.1), put("hybrid", 5, value=-0.1),
    put("body", 9, value=121.0), put("body", 9, value=-1.0), put("food", 9, value=True),
    put("affine_error", 9, value=1e-6), put("affine_error", 9, value=-1e-9),
    put("invalid", value="mass drift"), put("extra", value=1),
    lambda r: r.pop("hybrid"), lambda r: r["share"].pop(), lambda r: r["share"].append(0.5)])
def test_bad_records_are_refused(study, change):
    record = copy.deepcopy(study.records[0])
    change(record)
    path = study.file(study.records[0])
    original = path.read_text()
    try:
        study.write(path, record)
        with pytest.raises(recount.Invalid):
            recount.score(study.collected)
    finally:
        path.write_text(original)


@pytest.mark.parametrize("change", [
    put("shard", value=1), put("shard", value=False), put("pilot", value=True),
    put("passed", value=False), put("tag_neutral", value=1), put("roster_sha256", value="0" * 64),
    put("arms_checked", value=[1, 0]), put("arms_checked", value=[True, False, -1]),
    put("seconds_per_1k", value=[12.0] * 7), put("seconds_per_1k", 0, value=13.0),
    put("seconds_per_1k", 0, value=0.0), put("projected_seconds", value=18600.0001),
    put("projected_seconds", value=None), put("deadline", value=1_899_988_600),
    put("deadline", value=1.9e9), put("gate_time", value=None), put("error", value="x"),
    lambda c: c.pop("arms_checked")])
def test_bad_receipts_are_refused(study, change):
    check, path = study.check(0), study.folder(0) / "check.json"
    change(check)
    try:
        study.write(path, check)
        with pytest.raises(recount.Invalid):
            recount.score(study.collected)
    finally:
        study.write(path, study.check(0))


def test_files_must_be_exact(study):
    path = study.file(study.records[0])
    original = path.read_text()

    def refused():
        with pytest.raises(recount.Invalid):
            recount.score(study.collected)
    try:
        for bad in ("", "[]", original[:-1], original[:-1] + ',"pilot":false}', "[" * 200_000):
            path.write_text(bad)
            refused()
        path.write_bytes(b"\xff\xfe")
        refused()
        path.unlink()
        refused()
        path.symlink_to(study.file(study.records[1]))
        refused()
        path.unlink()
    finally:
        path.write_text(original)
    for extra in (study.collected / "notes", study.folder(1) / "notes", path.with_name("g9.json")):
        extra.write_text("{}")
        refused()
        extra.unlink()
    moved = study.root / "away"
    study.folder(1).rename(moved)
    refused()
    moved.rename(study.folder(1))
    recount.score(study.collected)


def test_equal_swapped_legs_need_their_own_genome_digest(study):
    roster = copy.deepcopy(study.roster)
    roster["composition"]["g0001"] = roster["composition"]["g0000"]
    with pytest.raises(recount.Invalid):
        recount.check_roster(roster)


@pytest.mark.parametrize("change", [
    put("games", 2, "multiplier", value=1), put("games", 2, "multiplier", value=False),
    put("games", 16, "shard", value=0), put("games", 0, "pair", value="RE"),
    put("games", 0, "candidate", value=[0.5] * 8), put("games", 6, "rival", value=[0.5] * 8),
    put("games", 7, "rival", value=[0.5] * 8), put("games", 9, "rival", value=[0.5] * 8),
    put("games", 0, "extra", value=1), put("extra", value=1), lambda r: r["games"].pop(),
    put("physical", "92001", value="x"), lambda r: r["physical"].pop("92001"),
    lambda r: r["physical"].update({"92002": r["physical"]["92001"]}),
    lambda r: r["composition"].pop("g0639"), put("composition", "g0006", value="0" * 64)])
def test_bad_rosters_are_refused(study, change):
    roster = copy.deepcopy(study.roster)
    change(roster)
    with pytest.raises(recount.Invalid):
        recount.check_roster(roster)


@pytest.mark.parametrize("rival, reason", [
    ("scaled", "unit vector"), ("previous", "used before"), ("historical", "used before"),
    ("undirected", "no chase direction")])
def test_new_rivals_are_new_directed_unit_vectors(study, rival, reason):
    roster = copy.deepcopy(study.roster)
    games = roster["games"]
    old = json.loads(HISTORY.read_bytes())["games"]
    middle = games[24]["candidate"]
    # A short scale keeps every product symmetric, so the direction is exactly zero.
    scale = round(2**38 / math.hypot(*middle)) / 2**38
    value = dict(scaled=[x * 0.9 for x in games[24]["rival"]], previous=games[8]["rival"],
                 historical=next(g["rival"] for g in old if g["pair"] == "MP"),
                 undirected=[x * scale for x in middle])[rival]
    for game in games[24:30]:
        game["rival"] = value
    with pytest.raises(recount.Invalid, match=reason):
        recount.check_roster(roster)


def test_roster_hash_is_checked(study):
    path = study.root / "roster.sha256"
    try:
        path.write_text("0" * 64 + "\n")
        with pytest.raises(recount.Invalid):
            recount.score(study.collected)
    finally:
        path.write_text(study.digest + "\n")


def test_command_writes_once(study, tmp_path, capsys):
    output = tmp_path / "recount.json"
    assert recount.main([str(study.collected), str(output)]) == 0
    assert json.loads(output.read_text()) == recount.score(study.collected)
    before = output.read_bytes()
    assert recount.main([str(study.collected), str(output)]) == 1
    assert output.read_bytes() == before
    assert recount.main([str(tmp_path / "absent"), str(tmp_path / "other.json")]) == 1
    assert not (tmp_path / "other.json").exists()
    assert "refused" in capsys.readouterr().err
