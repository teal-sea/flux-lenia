"""Tests for dragnet.replay offline verification and negative controls."""
from copy import deepcopy
import hashlib
import json
import shutil
import subprocess
import sys

import numpy as np
import pytest

from dragnet import replay

COLLECTED = replay.SWEEP_BUNDLE / "collected"


def _fails(capsys, text, call, *args):
    with pytest.raises(SystemExit) as exc:
        call(*args)
    assert exc.value.code == 2
    assert text in capsys.readouterr().err


def test_default_needs_only_numpy():
    # A None entry makes any import of that module fail.
    code = ("import sys; sys.modules.update(jax=None, scipy=None, PIL=None); "
            "from dragnet import replay; raise SystemExit(replay.main([]))")
    proc = subprocess.run([sys.executable, "-B", "-c", code], cwd=replay.ROOT,
                          capture_output=True, text=True, timeout=300)
    assert proc.returncode == 0, proc.stderr
    assert "ALL CHECKS PASSED" in proc.stdout


def test_engine(capsys):
    assert replay.main(["--engine"]) == 0
    out = capsys.readouterr().out
    assert "4 interactions" in out and "2 shutoff arms" in out


def test_grids_match_runners():
    from dragnet import confirm, sweep
    assert replay.SWEEP_GRID == tuple(
        (c.mut_mode, c.interact_mode, c.sense_mode) for c in sweep.COMBOS)
    assert replay.CONFIRM_MODES == tuple(
        (a.mut_mode, a.interact_mode, a.sense_mode) for a in confirm.ARMS)
    assert replay.confirm_recount.ARMS == tuple(confirm.BY_NAME)
    assert replay.confirm_recount.CONTROLS == confirm.PRIMARY_CONTROL


@pytest.mark.parametrize("sums,text", [
    ("0" * 64 + "  a.txt\n", "checksum mismatch"),
    ("0" * 63 + "  a.txt\n", "malformed"),
    ("0" * 64 + "  b.txt\n", "inventory mismatch"),
    ("", "inventory mismatch"),
    (("0" * 64 + "  a.txt\n") * 2, "duplicate path"),
])
def test_rejects_bad_checksums(tmp_path, capsys, sums, text):
    (tmp_path / "a.txt").write_text("hello\n")
    (tmp_path / "SHA256SUMS").write_text(sums)
    _fails(capsys, text, replay.verify_bundle_checksums, tmp_path, 1)


def test_sources(tmp_path, capsys):
    source = tmp_path / "guest.sh"
    source.write_text("run\n")
    digest = hashlib.sha256(source.read_bytes()).hexdigest()
    (tmp_path / "source-manifest.json").write_text(json.dumps(dict(
        files={"guest.sh": dict(bytes=4, sha256=digest)}, guest_sha256=digest)))
    args = (tmp_path, "guest.sh", tmp_path)
    assert replay.verify_sources(*args) == 1
    source.write_text("ran\n")
    _fails(capsys, "differs", replay.verify_sources, *args)
    source.unlink()
    _fails(capsys, "missing", replay.verify_sources, *args)


def test_layout(tmp_path, capsys):
    folder = tmp_path / "shard-00/records/c000"
    folder.mkdir(parents=True)
    for name in replay.RECORD_FILES:
        (folder / name).touch()
    args = (tmp_path, ["shard-00/records/c000"], [])
    replay.check_layout(*args)
    (folder / "extra.npz").touch()
    _fails(capsys, "grid mismatch", replay.check_layout, *args)
    (folder / "extra.npz").unlink()
    (folder / "meta.json").unlink()
    _fails(capsys, "grid mismatch", replay.check_layout, *args)


def test_planted_score_discrepancy(tmp_path, capsys):
    board = json.loads((replay.SWEEP_BUNDLE / "leaderboard.json").read_text())
    planted = deepcopy(board)
    planted["all_combos"][-1]["score"] += 1e-9
    (tmp_path / "collected").symlink_to(COLLECTED, target_is_directory=True)
    (tmp_path / "leaderboard.json").write_text(json.dumps(planted))
    _fails(capsys, "$.all_combos[95].score", replay.check_sweep, tmp_path)

    def swap(b):
        rows = b["all_combos"]
        rows[0], rows[1] = rows[1], rows[0]

    replay.require_match(board, board, "board")
    for change in (swap, lambda b: b["all_combos"].pop(), lambda b: b["top10"].pop(),
                   lambda b: b["survivors"].pop(), lambda b: b["summary"].update(frozen=0),
                   lambda b: b["all_combos"][0].update(max_drift=float("nan"))):
        planted = deepcopy(board)
        change(planted)
        _fails(capsys, "differs", replay.require_match, board, planted, "board")
        _fails(capsys, "differs", replay.require_match, planted, board, "board")


@pytest.mark.parametrize("change,text", [
    (None, None),
    ("nan", "nonfinite series food"),
    ("grid", "unexpected time grid"),
    ("short", "malformed or nonfinite"),
    ("digest", "sha256 mismatch"),
    ("world", "unexpected metadata"),
    ("extra", "unexpected metadata fields"),
    ("drift", "cannot read meta.json"),
])
def test_record_validation(tmp_path, capsys, change, text):
    folder = tmp_path / "shard-09/records/c069"
    shutil.copytree(COLLECTED / "shard-09/records/c069", folder)
    path = folder / "series.npz"
    meta = json.loads((folder / "meta.json").read_text())
    if change in ("nan", "grid", "short"):
        with np.load(path) as data:
            arrays = dict(data)
        if change == "nan":
            arrays["food"][1] = np.nan
        elif change == "grid":
            arrays["t"][1] += 1
        else:
            arrays = {k: v[:-1] for k, v in arrays.items()}
        np.savez(path, **arrays)
        # Rehash so that only the array checks can catch the change.
        meta["sha256"]["series.npz"] = hashlib.sha256(path.read_bytes()).hexdigest()
    elif change == "digest":
        meta["sha256"]["frames.npz"] = "0" * 64
    elif change == "world":
        meta["world"] = 79
    elif change == "extra":
        meta["note"] = "unexpected"
    elif change == "drift":
        meta["max_drift"] = float("nan")
    (folder / "meta.json").write_text(json.dumps(meta))
    args = (folder, replay.sweep_identity(69), 2000, ("kinds_8d",))
    if text:
        _fails(capsys, text, replay.load_record, *args)
    else:
        assert replay.load_record(*args)[0] == meta


def test_confirmation_requires_within_body_sd(tmp_path, capsys):
    folder = tmp_path / "world-81/records/border_chase_forage"
    shutil.copytree(replay.CONFIRM_BUNDLE / "collected/world-81/records/border_chase_forage", folder)
    path = folder / "series.npz"
    meta = json.loads((folder / "meta.json").read_text())
    identity = {k: v for k, v in meta.items() if k not in ("max_drift", "wall_seconds", "sha256")}
    args = (folder, identity, 5000, ("mut_active", "kinds_1pct", "kinds_3pct", "body_species_1pct"))
    series = replay.load_record(*args)[1]
    nonfinite = series["within_body_sd"].copy()
    nonfinite[1] = np.nan
    missing = {k: v for k, v in series.items() if k != "within_body_sd"}
    for arrays, text in ((missing, "unexpected series fields"),
                         (series | {"within_body_sd": nonfinite}, "nonfinite series within_body_sd")):
        np.savez(path, **arrays)
        # Rehash so that only the array checks can catch the change.
        meta["sha256"]["series.npz"] = hashlib.sha256(path.read_bytes()).hexdigest()
        (folder / "meta.json").write_text(json.dumps(meta))
        _fails(capsys, text, replay.load_record, *args)
