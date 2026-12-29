"""Clean replay of the public chase evidence, and proof that damaged evidence is refused.

Damage goes into one scratch copy and is undone after each test. Most tests call the
semantic check directly, so a refusal cannot come from the manifest alone.
"""
import hashlib
import json
import shutil
import subprocess
import sys

import pytest

from chase import replay

# Block JAX, sockets and every open for writing, then replay DATA or a given folder.
GUARDED = """
import os, sys
from pathlib import Path
sys.modules.update(jax=None, scipy=None)
def guard(event, args):
    if event.startswith("socket.") or event == "open" and args[2] & (os.O_WRONLY | os.O_RDWR | os.O_CREAT):
        raise RuntimeError(f"forbidden {event}")
sys.addaudithook(guard)
from chase import replay
raise SystemExit(replay.main(*map(Path, sys.argv[1:])))
"""


def run_guarded(*args):
    return subprocess.run([sys.executable, "-O", "-B", "-c", GUARDED, *map(str, args)],
                          cwd=replay.ROOT, capture_output=True, text=True, timeout=120)


@pytest.fixture(scope="module")
def scratch(tmp_path_factory):
    return shutil.copytree(replay.DATA, tmp_path_factory.mktemp("chase") / "data")


@pytest.fixture
def damage(scratch):
    """Replace or remove files of the scratch copy, and restore them afterwards."""
    saved = {}

    def change(name, new):
        path = scratch / name
        old = path.read_bytes() if path.exists() else None
        saved.setdefault(path, old)
        if new is None:
            path.unlink()
        else:
            path.write_bytes(new(old) if callable(new) else new)

    yield change
    for path, old in saved.items():
        path.unlink(missing_ok=True)
        if old is not None:
            path.write_bytes(old)


@pytest.fixture(scope="module")
def accepted():
    """The roster, records, result and overlap of the intact evidence."""
    _, roster = replay.check_roster(replay.DATA)
    records, result = replay.check_scores(replay.DATA, roster)
    return roster, records, result, replay.check_interruption(replay.DATA, roster)


def edited(function):
    """Turn an in-place change of parsed JSON into a change of bytes."""
    def change(raw):
        value = json.loads(raw)
        function(value)
        return json.dumps(value).encode()
    return change


def put(value, *path):
    def change(tree):
        for key in path[:-1]:
            tree = tree[key]
        tree[path[-1]] = value(tree[path[-1]]) if callable(value) else value
    return edited(change)


def record(n):
    return f"union/collected/shard-{n // 16 % 2:02d}/records/g{n:04d}.json"


def refuses(text, call, *args):
    with pytest.raises((ValueError, OSError), match=text):
        call(*args)


def test_clean_replay_without_writes_network_or_jax():
    done = run_guarded()
    assert done.returncode == 0, done.stderr
    assert "866 files" in done.stdout and "640 games" in done.stdout
    assert "201 " in done.stdout and "16 practice games" in done.stdout
    assert "supported" in done.stdout and len(done.stdout.splitlines()) < 12


def test_damage_exits_nonzero_under_optimization(scratch, damage):
    damage("comparisons.csv", lambda raw: raw.replace(b",late,", b",early,", 1))
    done = run_guarded(scratch)
    assert done.returncode == 1 and "FAIL" in done.stderr and "PASSED" not in done.stdout


# Manifest

def test_manifest_is_pinned(scratch, damage):
    damage("SHA256SUMS", lambda raw: raw + b"\n")
    refuses("pinned", replay.check_manifest, scratch)


@pytest.mark.parametrize("name,new,text", [
    ("comparisons.csv", lambda raw: raw + b"\n", "checksum"),
    ("comparisons.csv", None, "inventory"),
    ("union/extra.json", b"{}", "inventory")])
def test_manifest_covers_every_file(scratch, damage, name, new, text):
    damage(name, new)
    refuses(text, replay.check_manifest, scratch)


def test_readme_is_outside_the_manifest(scratch, damage):
    damage("README.md", b"words\n")
    assert replay.check_manifest(scratch) == 866


@pytest.mark.parametrize("name", ["../a", "/a", "b/../a", "./a", "b//a", "b\\a", ""])
def test_unsafe_manifest_paths(tmp_path, monkeypatch, name):
    raw = f"{'0' * 64}  {name}\n".encode()
    (tmp_path / "SHA256SUMS").write_bytes(raw)
    monkeypatch.setattr(replay, "MANIFEST_SHA", hashlib.sha256(raw).hexdigest())
    refuses("malformed|unsafe", replay.check_manifest, tmp_path)


def test_links_are_refused(tmp_path, monkeypatch):
    raw = f"{hashlib.sha256(b'x').hexdigest()}  a\n".encode()
    (tmp_path / "SHA256SUMS").write_bytes(raw)
    (tmp_path / "a").write_bytes(b"x")
    monkeypatch.setattr(replay, "MANIFEST_SHA", hashlib.sha256(raw).hexdigest())
    assert replay.check_manifest(tmp_path) == 1
    (tmp_path / "a").rename(tmp_path / "README.md")
    (tmp_path / "a").symlink_to("README.md")
    refuses("link", replay.check_manifest, tmp_path)


# Roster and receipts

def test_roster_must_be_rebuilt_exactly(monkeypatch, accepted):
    changed = json.loads(json.dumps(accepted[0]))
    changed["games"][8]["rival"][0] += 1e-15
    monkeypatch.setattr(replay.inputs, "build_roster", lambda: changed)
    refuses("rebuilt roster", replay.check_roster, replay.DATA)


@pytest.mark.parametrize("name,new,text", [
    ("checks/identity-crosscheck.json", put(199, "unique_composition"), "crosscheck"),
    ("checks/short.json", put(False, "passed"), "short"),
    ("union/collected/shard-01/check.json", put(1, "gate_time"), "receipt"),
    ("pilot/collected/shard-00/check.json", put(1, "gate_time"), "receipt")])
def test_receipts(scratch, damage, name, new, text):
    damage(name, new)
    refuses(text, replay.check_roster, scratch)


# Scores

@pytest.mark.parametrize("name,new,text", [
    (record(8), put(lambda x: x + 1e-9, "share", 27), "score.json"),
    (record(8), put(lambda x: x + 1., "body", 27), "mass"),
    (record(17), None, "g0017"),
    ("union/scoring/score.json", put("opposite", "pairs", 5, "flip"), "score.json"),
    ("union/scoring/recount.json", put(80., "all", "count"), "recount.json"),
    ("union/scoring/recount.json", put(float("nan"), "all", "N"), "recount.json"),
    ("union/scoring/score.json", None, "score.json")])
def test_wrong_records_and_scores(scratch, damage, accepted, name, new, text):
    damage(name, new)
    refuses(text, replay.check_scores, scratch, accepted[0])


def test_scorers_must_agree(monkeypatch, accepted):
    monkeypatch.setattr(replay.score, "score", lambda _: dict(accepted[2], verdict="mixed"))
    refuses("scorers disagree", replay.check_scores, replay.DATA, accepted[0])


# Diagnostics

@pytest.mark.parametrize("path,value", [
    (("diagnostics", "arms", "LE", "N", "evader_mass", "mean"), lambda x: x + 1e-9),
    (("history", "fresh_wins"), 32),
    (("world_by_panel", "81", "MR", "N"), lambda x: x + 1e-12),
    (("overlap", "raw_identical"), 200)])
def test_wrong_diagnostics(scratch, damage, accepted, path, value):
    damage("union/diagnostics.json", put(value, *path))
    refuses(f"diagnostics.json: {path[0]}", replay.check_diagnostics, scratch, *accepted[1:])


def test_diagnostics_catch_a_change_that_no_score_sees(scratch, damage, accepted):
    def move_food_to_body(row):
        row["body"][27] += 1.
        row["food"][27] -= 1.

    damage(record(8), edited(move_food_to_body))
    records, result = replay.check_scores(scratch, accepted[0])
    refuses("diagnostics.json: diagnostics", replay.check_diagnostics,
            scratch, records, result, accepted[3])


# Interrupted, tabulated and practice games

@pytest.mark.parametrize("name,new,text", [
    ("g0016", lambda raw: raw + b"\n", "g0016"),
    ("g0504", None, "interrupted"),
    ("g0505", b"{}", "interrupted")])
def test_interrupted_games(scratch, damage, accepted, name, new, text):
    damage(f"interruption/records/{name}.json", new)
    refuses(text, replay.check_interruption, scratch, accepted[0])


def test_interrupted_ids_are_pinned(scratch, damage, accepted):
    damage("interruption/records/g0504.json", None)
    damage("interruption/records/g0505.json", (scratch / record(505)).read_bytes())
    refuses("interrupted", replay.check_interruption, scratch, accepted[0])


def cell(line, column, value):
    def change(raw):
        rows = [row.split(",") for row in raw.decode().split("\n")]
        assert rows[line][column] != value
        rows[line][column] = value
        return "\n".join(map(",".join, rows)).encode()
    return change


def swap_rows(raw):
    rows = raw.split(b"\n")
    rows[1], rows[2] = rows[2], rows[1]
    return b"\n".join(rows)


@pytest.mark.parametrize("new,text", [
    (cell(0, 0, "history"), "line 1"),
    (cell(1, 4, "56.406256"), "original_evader_normal_pct"),
    (cell(1, 7, "late"), "normal_winner"),
    (cell(1, 10, "new evader wins"), "normal_to_reversed_outcome"),
    (cell(1, 11, "1"), "predicted_flip"),
    (cell(80, 12, "0.28880050"), "line 81"),
    (swap_rows, "line 2"),
    (lambda raw: raw[:raw[:-1].rindex(b"\n") + 1], "lines"),
    (lambda raw: raw + b"\n", "lines")])
def test_wrong_comparisons(scratch, damage, accepted, new, text):
    damage("comparisons.csv", new)
    refuses(text, replay.check_comparisons, scratch, accepted[2])


@pytest.mark.parametrize("n,new,text", [
    (3, None, "practice"),
    (3, put(92001, "game", "seed"), "g0003: game"),
    (3, put(False, "pilot"), "g0003: pilot"),
    (3, put(1, "share", 1), "g0003: share"),
    (3, put(lambda x: x + 1., "body", 1), "g0003: mass"),
    (3, put(1.1, "share", 1), "g0003: share is out"),
    (3, put(1e-6, "affine_error", 1), "g0003: affine_error is out"),
    (6, put(lambda x: x + 1e-9, "hybrid", 2), "repeat"),
    (3, put("0" * 64, "start_sha256"), "start"),
    (6, put("0" * 64, "initial_genome_sha256"), "genome")])
def test_wrong_practice_games(scratch, damage, accepted, n, new, text):
    damage(f"pilot/collected/shard-00/records/g{n:04d}.json", new)
    refuses(text, replay.check_pilot, scratch, accepted[0])
