import builtins
import hashlib
import json
import subprocess
import sys
import time

import numpy as np
import pytest

from chase import game as gm
from chase import inputs as ci
from climate import run as climate
from reversal import run
from tournament import game as tournament

FAKE_WORKER = """
import json, pathlib, sys
index, payload, seconds, fault = sys.argv[1:]
index, payload = int(index), json.loads(payload)
if fault == "arms" and index == 7:
    sys.exit(4)
print("ready", flush=True)
assert input() == "time"
print("nan" if fault == "rate" else seconds, flush=True)
if input() != "run":
    sys.exit()
roster = json.loads(pathlib.Path("chase/roster.json").read_text())
games = [g for g in roster["games"] if g["shard"] == payload["shard"]]
if payload["pilot"]:
    games = [dict(g, seed=905) for g in games[:16]][index::8]
else:
    games = [g for i, g in enumerate(games) if i // 8 % 8 == index]
for game in games:
    if fault == "missing" and index == 7:
        break
    n = 3 if payload["pilot"] else 31
    record = dict(game=game, pilot=payload["pilot"], roster_sha256=payload["roster_sha256"],
                  start_sha256=roster["physical"].get(str(game["seed"]), "0" * 64),
                  initial_genome_sha256=roster["composition"][game["id"]],
                  t=list(range(0, 1000 * n, 1000)), body=[1.] * n, food=[1.] * n,
                  share=[.5] * n, hybrid=[0.] * n, affine_error=[0.] * n)
    if fault == "start":
        record["start_sha256"] = "1" * 64
    if fault == "old_start":
        record["start_sha256"] = roster["physical"]["92001"]
    if fault == "genome" and game["swap"]:
        record["initial_genome_sha256"] = "2" * 64
    if fault == "multiplier":
        record["game"] = dict(game, multiplier=1)
    if fault == "drift":
        record["body"][-1] = 1.1
    if fault == "extra":
        record["coefficient"] = 6
    if fault == "repeat" and game["pair"] == "RE":
        record["share"][-1] += 2e-12
    path = pathlib.Path(payload["out"]) / "records" / (game["id"] + ".json")
    path.write_text(json.dumps(record))
sys.exit(3 if fault == "exit" else 0)
"""


@pytest.fixture(scope="module")
def roster():
    return ci.load_roster()[1]


@pytest.fixture(scope="module")
def runtime():
    r = climate._build(905)
    return r, gm._compile(r)


@pytest.fixture(scope="module")
def references(runtime):
    return gm._references(runtime[0])


@pytest.fixture(scope="module")
def starts():
    return ci.load_starts()


def _far(a, b):
    return max(float(np.abs(np.asarray(x) - np.asarray(y)).max()) for x, y in zip(a, b))


def test_schedule(roster):
    for shard in (0, 1):
        games = [g for g in roster["games"] if g["shard"] == shard]
        assert gm._load(shard)[2] == games and len(games) == 320
        plan = [gm._assign(games, False, i) for i in range(8)]
        assert [len(x) for x in plan] == [40] * 8
        assert sorted(g["id"] for x in plan for g in x) == [g["id"] for g in games]
        for index, mine in enumerate(plan):
            for g in mine:
                b, offset = divmod(int(g["id"][1:]), 16)
                assert (2 * (b // 2) + offset // 8) % 8 == index
    pilot = gm._select(gm._load(0)[2], True)
    assert pilot == [dict(g, seed=905) for g in roster["games"][:16]]
    assert [gm._assign(pilot, True, i) for i in range(8)] == [pilot[i::8] for i in range(8)]


def test_starts(roster, runtime, starts):
    """Archived arrays reach the device unchanged. Practice uses the tournament's start."""
    for n in (0, 1, 7, 9, 639):
        game = roster["games"][n]
        state = gm._start(runtime[0], game, starts)
        assert gm._digests(state) == (roster["physical"][str(game["seed"])],
                                      roster["composition"][game["id"]])
        assert not np.asarray(state[3]).any()
    game = dict(roster["games"][1], seed=905)
    state = gm._start(runtime[0], game, starts)
    assert _far(state, tournament._start(runtime[0], game)) == 0
    assert run._digest(state[:2]) not in roster["physical"].values()


def test_mechanism(roster, runtime, references):
    """Match both old transitions, and an independent velocity in all three arms."""
    r, advance = runtime
    game = dict(roster["games"][gm.PROOF], seed=905)
    contact = gm._contact(gm._start(r, game, None), game)
    vy, vx = gm._reference_velocity(*(np.asarray(contact[i]) for i in (0, 2)))
    old = gm.sweep._chase_velocity(contact[0], contact[2], r.cfg)
    assert min(np.abs(vy).max(), np.abs(vx).max()) > .01 and _far((vy, vx), old) < 1e-12
    evidence = gm._check_mechanism(r, advance, references, game)
    assert evidence["normal_vs_tournament"] <= 1e-12
    assert evidence["off_vs_no_chase"] <= 1e-12
    assert max(evidence["vs_independent"].values()) <= 1e-12
    assert min(evidence["arm_differences"].values()) > 1e-6
    assert advance._cache_size() == 1


def test_mechanism_rejects_a_wrong_multiplier(roster, runtime, references):
    r, advance = runtime
    game = dict(roster["games"][gm.PROOF], seed=905)
    for wrong, message in ((lambda m: 1., "old compiled"), (lambda m: -m, "old compiled"),
                           (abs, "NumPy step")):
        def broken(state, start, count, multiplier):
            return advance(state, start, count, wrong(multiplier))
        with pytest.raises(RuntimeError, match=message):
            gm._check_mechanism(r, broken, references, game)


def test_worker_proof_rejects_faults(roster, runtime):
    r, advance = runtime
    game = dict(roster["games"][gm.PROOF], seed=905)
    state = gm._start(r, game, None)
    called = []

    def watched(state, start, count, multiplier):
        result = advance(state, start, count, multiplier)
        called.append((state, count, multiplier, result))
        return result

    warm = gm._check_arms(watched, state, game)
    assert called[-1][0] is state and called[-1][1:3] == (50, 1.) and called[-1][3] is warm
    assert [m for _, count, m, _ in called if count == 50] == [1., 1., 0., 0., -1., -1., 1.]
    with pytest.raises(RuntimeError, match="chase"):
        gm._check_arms(lambda s, t, n, m: advance(s, t, n, 1.), state, game)
    with pytest.raises(RuntimeError, match="chase"):
        gm._check_arms(lambda s, t, n, m: advance(s, t, n, m * (1 if m > 0 else -.5)), state, game)


@pytest.mark.parametrize("arm", [1., 0., -1.])
def test_worker_proof_checks_labels_in_every_arm(roster, runtime, arm):
    """A cheap stand-in for the physics, whose label leaks into one arm only."""
    game = dict(roster["games"][gm.PROOF], seed=905)
    state = gm._start(runtime[0], game, None)

    def toy(state, start, count, multiplier, leak=0.):
        A, F, G, m = state
        return A * (1 + .1 * multiplier * G[0]) + leak * G[8], F, G, m

    gm._check_arms(toy, state, game)
    with pytest.raises(RuntimeError, match="neutral"):
        gm._check_arms(lambda s, t, n, m: toy(s, t, n, m, 1e-4 * (m == arm)), state, game)


def test_record_uses_the_saved_multiplier(roster, runtime, starts, tmp_path):
    fed = []

    def still(state, start, count, multiplier):
        fed.append(multiplier)
        return state

    for n in (0, 2, 4):
        game = roster["games"][n]
        gm._record(still, runtime[0], game, starts, roster, tmp_path, False, "d", 2, 1)
        record = json.loads((tmp_path / "records" / f"{game['id']}.json").read_text())
        assert record.keys() == {"game", "pilot", "roster_sha256", *gm.DIGESTS, *gm.FIELDS}
        assert record["game"] == game and record["t"] == [0, 1, 2]
        assert record["start_sha256"] == roster["physical"]["92001"]
        assert record["initial_genome_sha256"] == roster["composition"][game["id"]]
        assert fed == [game["multiplier"]] * 2 and type(fed[0]) is float
        fed.clear()
    with pytest.raises(FileExistsError):
        gm._record(still, runtime[0], game, starts, roster, tmp_path, False, "d", 2, 1)
    other = dict(roster, composition=dict(roster["composition"], g0001="0" * 64))
    fed.clear()
    with pytest.raises(RuntimeError, match="g0001.*frozen"):
        gm._record(still, runtime[0], roster["games"][1], starts, other, tmp_path, False, "d", 2, 1)
    assert not fed

    def lossy(state, start, count, multiplier):
        return state[0] * .99, *state[1:]

    with pytest.raises(RuntimeError, match="g0003.*drift"):
        gm._record(lossy, runtime[0], roster["games"][3], starts, roster, tmp_path, False, "d", 2, 1)
    record = json.loads((tmp_path / "records" / "g0003.json").read_text())
    assert "drift" in record["invalid"] and record["t"] == [0]


def test_worker(roster, runtime, starts, tmp_path, monkeypatch, capsys):
    r, advance = runtime
    monkeypatch.setattr(gm.os, "sched_getaffinity", lambda pid: {3})
    monkeypatch.setattr(climate, "_build", lambda seed: r)
    monkeypatch.setattr(gm, "_compile", lambda r: advance)
    monkeypatch.setattr(gm.inputs, "load_starts", lambda: starts)
    monkeypatch.setattr(gm, "SAMPLE", 2)
    monkeypatch.setattr(gm, "PILOT_STEPS", 2)
    monkeypatch.setattr(gm, "_check_arms", lambda advance, state, game: state)
    replies = iter(["time", "run"] * 2)
    monkeypatch.setattr(builtins, "input", lambda: next(replies))
    payload = dict(shard=0, pilot=True, out=str(tmp_path), roster_sha256=ci.load_roster()[0])
    with pytest.raises(RuntimeError, match="affinity"):
        gm._worker(2, "2", json.dumps(payload))
    with pytest.raises(RuntimeError, match="roster"):
        gm._worker(3, "2", json.dumps(dict(payload, roster_sha256="wrong")))
    gm._worker(3, "2", json.dumps(payload))
    lines = capsys.readouterr().out.splitlines()
    assert lines[0] == "ready" and float(lines[1]) > 0
    assert {p.name for p in (tmp_path / "records").iterdir()} == {"g0002.json", "g0010.json"}
    record = json.loads((tmp_path / "records" / "g0002.json").read_text())
    assert record["game"] == dict(roster["games"][2], seed=905) and record["pilot"] is True

    played = []
    monkeypatch.setattr(gm, "_record", lambda advance, r, game, *rest: played.append(game))
    gm._worker(3, "3", json.dumps(dict(payload, shard=1, pilot=False)))
    assert played == gm._assign(gm._load(1)[2], False, 3)


def _fake(monkeypatch, seconds, fault=""):
    procs = []

    def spawn(core, index, payload, env, *, module):
        assert module == "chase.game" and env["JAX_ENABLE_X64"] == "1" and core == int(index)
        slow = seconds if index == "7" else seconds / 2
        procs.append(subprocess.Popen(
            [sys.executable, "-S", "-c", FAKE_WORKER, index, payload, str(slow), fault],
            cwd=ci.ROOT, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True))
        return procs[-1]

    monkeypatch.setattr(gm.os, "sched_getaffinity", lambda pid: set(range(8)))
    monkeypatch.setattr(climate, "_spawn", spawn)
    return procs


def _command(out, *extra, shard=0, seconds=2200):
    return ["shard", "--shard", str(shard), "--out", str(out),
            "--deadline", str(int(time.time()) + seconds), *extra]


def _check(out):
    return json.loads((out / "check.json").read_text())


@pytest.mark.parametrize("shard,pilot", [(1, False), (0, True)])
def test_shard(tmp_path, monkeypatch, shard, pilot):
    procs = _fake(monkeypatch, 1.)
    out = tmp_path / "out"
    command = _command(out, *["--pilot"] * pilot, shard=shard)
    assert gm.main(command) == 0
    assert {p.name for p in out.iterdir()} == {"check.json", "records"}
    assert len(list((out / "records").iterdir())) == (16 if pilot else 320)
    check = _check(out)
    assert type(check.pop("gate_time")) is float
    assert check == dict(
        shard=shard, pilot=pilot, passed=True, tag_neutral=True, arms_checked=[1, 0, -1],
        roster_sha256=hashlib.sha256((ci.ROOT / "chase/roster.json").read_bytes()).hexdigest(),
        seconds_per_1k=[.5] * 7 + [1.], projected_seconds=2100., deadline=int(command[-1 - pilot]))
    assert all(p.returncode == 0 for p in procs)
    with pytest.raises(FileExistsError):
        gm.main(_command(out))


def test_slow(tmp_path, monkeypatch):
    procs = _fake(monkeypatch, 2.)
    out = tmp_path / "out"
    assert gm.main(_command(out)) == 75
    assert [p.name for p in out.iterdir()] == ["check.json"]
    check = _check(out)
    assert check["passed"] is False and check["projected_seconds"] == 3600.
    assert check["arms_checked"] == [1, 0, -1] and check["tag_neutral"] is True
    assert check["gate_time"] + check["projected_seconds"] > check["deadline"]
    assert all(p.returncode is not None for p in procs)


@pytest.mark.parametrize("fault,message,proved,timed", [
    ("arms", "exited before admission", False, False),
    ("rate", "invalid worker timings", True, False),
    ("exit", "worker failed", True, True), ("missing", "missing record", True, True),
    ("start", None, True, True), ("old_start", "practice", True, True),
    ("genome", "genome", True, True), ("multiplier", "bad record", True, True),
    ("drift", "bad record", True, True), ("extra", "bad record", True, True),
    ("repeat", "repeat", True, True),
])
def test_failed_pilot(tmp_path, monkeypatch, fault, message, proved, timed):
    procs = _fake(monkeypatch, 1., fault)
    out = tmp_path / "out"
    if message is None:  # Practice has no frozen start hash, so a new shared one is fine.
        assert gm.main(_command(out, "--pilot")) == 0
        return
    with pytest.raises((RuntimeError, ValueError), match=message):
        gm.main(_command(out, "--pilot"))
    check = _check(out)
    assert check["passed"] is False and message in check["error"]
    assert check["tag_neutral"] is proved
    assert check["arms_checked"] == ([1, 0, -1] if proved else None)
    assert (check["gate_time"] is not None) is timed
    assert (out / "records").exists() is timed
    assert all(p.returncode is not None for p in procs)


@pytest.mark.parametrize("fault,message", [("start", "initial fields"), ("genome", "genome")])
def test_failed_study_starts(tmp_path, monkeypatch, fault, message):
    _fake(monkeypatch, 1., fault)
    with pytest.raises(ValueError, match=message):
        gm.main(_command(tmp_path / "out"))


def test_refusals(tmp_path, monkeypatch):
    out = tmp_path / "out"
    with pytest.raises(ValueError, match="pilot"):
        gm.main(_command(out, "--pilot", shard=1))
    with pytest.raises(ValueError, match="deadline"):
        gm.main(_command(out, seconds=-10))
    monkeypatch.setattr(gm.os, "sched_getaffinity", lambda pid: {0})
    with pytest.raises(RuntimeError, match="eight"):
        gm.main(_command(out))
    assert not out.exists()


def test_smoke(runtime, references, tmp_path, monkeypatch, capsys):
    r, advance = runtime
    monkeypatch.setattr(climate, "_build", lambda seed: r)
    monkeypatch.setattr(gm, "_compile", lambda r: advance)
    monkeypatch.setattr(gm, "_references", lambda r: references)
    proved = []  # The proof itself runs for real in test_worker_proof_rejects_faults.
    monkeypatch.setattr(gm, "_check_arms", lambda *args: proved.append(args))
    out = tmp_path / "smoke"
    assert gm.main(["smoke", "--out", str(out)]) == 0
    evidence = json.loads(capsys.readouterr().out)
    assert evidence["multipliers"] == dict(g0000=1, g0002=0, g0004=-1, g0006=1)
    assert evidence["initial_fields_equal"] is True and evidence["repeat_error"] == 0
    assert evidence["study_starts_checked"] == 200 and len(proved) == 1
    assert {p.name for p in (out / "records").iterdir()} == {
        "g0000.json", "g0002.json", "g0004.json", "g0006.json"}
    with pytest.raises(FileExistsError):
        gm.main(["smoke", "--out", str(out)])
