"""Offline checks for independent scoring and the confirmation fleet."""
from datetime import datetime, timezone
import io
import json
from pathlib import Path
import re
import subprocess
import tarfile
import threading
import time

import numpy as np
import pytest

from dragnet import confirm_fleet as fleet
from dragnet import confirm_recount as recount


B = fleet.B
sha = fleet.source.sha
ARMS = fleet.ARMS
ROOT = Path(__file__).resolve().parents[1]


def record(world, index, fault=None):
    arm = ARMS[index]
    t = np.arange(0, 300_001, 5000)
    n = len(t)
    shutoff = 50_000 if index in (2, 3) else None
    active = (t > 0) & (index in (0, 1, 2, 3, 7))
    if shutoff:
        active &= t <= shutoff
    if fault == "schedule":
        active[-1] = not active[-1]
    hist = np.zeros((n, 8, 40))
    hist[:, :, 0] = 1
    # Move one bin per mid interval, two per late interval for winning arms.
    hist[11:31:2] = np.roll(hist[11:31:2], 1, axis=2)
    if world - 81 < (4, 3, 1, 5, 0, 0, 0, 0)[index]:
        hist[41::2] = np.roll(hist[41::2], 2, axis=2)
    food = np.full(n, 100.)
    if fault == "nonfinite":
        food[0] = np.nan
    arrays = dict(t=t, food=food, gbar=np.zeros((n, 8)), hist_8d=hist,
                  body=np.full(n, 199. if index == 6 else 200.),
                  gvar_8d=np.full(n, 0.04), kinds_1pct=np.full(n, 2),
                  kinds_3pct=np.ones(n, dtype=int), n_bodies=np.full(n, 7),
                  body_species_1pct=np.full(n, 1 if index in (5, 6) else 2),
                  within_body_sd=np.full(n, 0.1), off_plane_share=np.full(n, 0.25),
                  non_founder_share=np.full(n, 0.5), mut_active=active.astype(int))
    data = io.BytesIO()
    np.savez_compressed(data, **arrays)
    files = {"series.npz": data.getvalue(), "frames.npz": b"frames"}
    hashes = {k: sha(v) for k, v in files.items()}
    if fault in hashes:
        hashes[fault] = "0" * 64
    meta = dict(arm=arm, arm_idx=index, world=world, steps=300_000, recorded_steps=300_000,
                shutoff_step=shutoff, invalid=False, max_drift=1e-9, sha256=hashes)
    files["meta.json"] = json.dumps(meta).encode()
    return files


def collection(root, faults):
    for w in fleet.WORLDS:
        for i, arm in enumerate(ARMS):
            folder = root / f"world-{w}/records" / arm
            folder.mkdir(parents=True)
            files = record(w, i, faults.get((w, i)))
            for name in ("series.npz", "meta.json"):
                (folder / name).write_bytes(files[name])


def test_recount(tmp_path):
    collection(tmp_path, {})
    out = tmp_path / "out.json"
    assert recount.main([str(tmp_path), str(out), "--worlds", "84,83,82,85,81"]) == 0
    core = json.loads(out.read_bytes())["core"]
    assert core["worlds"] == list(fleet.WORLDS)
    rows = core["rows"]
    assert [(r["world"], r["arm"]) for r in rows] == [
        (w, arm) for w in fleet.WORLDS for arm in ARMS]
    assert [r["status"] for r in rows[:8]] == [
        "churning"] * 4 + ["frozen", "melted_or_single", "dead", "frozen"]
    assert rows[0] == dict(world=81, arm=ARMS[0], invalid=False, status="churning",
                           body_end=200., churn_mid=.025, churn_late=.05, gvar_end=.04,
                           gvar_late_mean=pytest.approx(.04), kinds_1pct_late_mean=2.,
                           kinds_1pct_end=2, kinds_3pct_end=1, body_species_1pct_late_mean=2.,
                           body_species_1pct_end=2, within_body_sd_end=.1, bodies_end=7,
                           off_plane_end=.25, non_founder_end=.5)
    for arm, wins, verdict in zip(ARMS[:4], (4, 3, 1, 5),
                                  ("confirmed", "partial", "refuted", "confirmed")):
        expected = {str(w): "wins" if w < 81 + wins else "loses" for w in fleet.WORLDS}
        assert core["verdicts"][arm] == dict(verdict=verdict, wins=wins, total=5, by_world=expected)
    assert core["chase_vs_push_forage"] == dict(valid_worlds=5, chase_beats_push_churn=4,
                                                chase_beats_push_status=4)


def test_invalid_rows(tmp_path):
    collection(tmp_path, {(81, 0): "series.npz", (82, 5): "nonfinite", (83, 2): "schedule",
                          (84, 4): "schedule", (85, 1): "schedule"})
    (tmp_path / "world-85/records" / ARMS[7] / "meta.json").unlink()
    out = tmp_path / "out.json"
    assert recount.main([str(tmp_path), str(out)]) == 2
    core = json.loads(out.read_bytes())["core"]
    assert [i for i, r in enumerate(core["rows"]) if r["invalid"]] == [0, 13, 18, 28, 33, 39]
    for row in core["rows"]:
        if row["invalid"]:
            assert row["status"] == "invalid"
            assert all(v == 0 for k, v in row.items() if k not in ("world", "arm", "invalid", "status"))
    assert core["verdicts"][ARMS[1]]["by_world"]["82"] == "invalid"
    assert core["verdicts"][ARMS[2]]["verdict"] == "invalid"
    assert core["chase_vs_push_forage"]["valid_worlds"] == 3


def results(world, fault):
    raw = io.BytesIO()
    with tarfile.open(fileobj=raw, mode="w:gz") as archive:
        def add(name, data):
            info = tarfile.TarInfo(name)
            info.size = len(data)
            archive.addfile(info, io.BytesIO(data))

        check = dict(world=world, steps=300_000, arms=ARMS, timing_passed=True,
                     passed=True, completed=True, x64=True, timing_sec_per_1k=38.)
        if fault == "timing":
            check["timing_sec_per_1k"] = 38.1
        if fault == "traversal":
            add("../escaped", b"x")
        add("world_check.json", json.dumps(check).encode())
        for i, arm in enumerate(ARMS):
            for name, data in record(world, i, fault if i == 7 else None).items():
                add(f"records/{arm}/{name}", data)
    return raw.getvalue()


def reply(obj, rc=0):
    return subprocess.CompletedProcess([], rc, json.dumps(obj), "")


class Boat:
    def __init__(self, art):
        self.art = art
        self.boxes = {}
        self.events = []
        self.files = {}
        self.offers = []
        self.fault = None
        self.waiting = threading.Event()
        self.deleted = threading.Event()
        self.hours = 35.
        self.last_return = None

    def __call__(self, args, timeout=120):
        cmd = args[0]
        if cmd == "limits":
            assert args == ["limits", "--json"]
            return reply(dict(canStart=True, nextStartDollars=0, keepGoing=dict(enabled=False),
                              planIncluded=dict(vmHoursRemaining=self.hours)))
        if cmd == "new":
            if self.last_return:
                assert time.monotonic() - self.last_return >= fleet.SPACING - .0001
            name = args[6]
            assert args == ["new", "--type", "large", "--ttl", "14400", "--name", name,
                            "--no-env", "--json"]
            assert re.fullmatch(r"confirm-w8[1-5]-[0-9a-f]{10}", name)
            bid = f"box{len(self.files) + 1}"
            self.events.append(("new", bid))
            archive = datetime.fromtimestamp(time.time() + 14400, timezone.utc).isoformat()
            box = dict(id=bid, name=name, type="large", state="idle", archiveAfter=archive)
            self.boxes[bid] = box
            self.files[bid] = {}
            time.sleep(.003)
            self.last_return = time.monotonic()
            if self.fault == "timeout" and bid == "box1":
                self.boxes["other"] = dict(box, id="other", name=name + "x")
                raise B.OpsError("lost reply")
            return reply(dict(sandbox=box))
        if cmd == "list":
            self.events.append(("list", tuple(self.boxes)))
            return reply(dict(sandboxes=list(self.boxes.values()), pageInfo={}))
        if cmd == "info":
            bid = args[1]
            if bid not in self.boxes:
                self.events.append(("404", bid))
                return reply(dict(status=404), 1)
            return reply(dict(sandbox=self.boxes[bid]))
        if cmd == "delete":
            assert args[1] == "--yes"
            bid = args[2]
            self.events.append(("delete", bid))
            box = self.boxes.pop(bid)
            if self.fault == "parallel" and box["name"].startswith("confirm-w81-"):
                assert self.waiting.is_set()
                assert (self.art / "collected/world-81/world_check.json").exists()
                self.deleted.set()
            return reply({})
        if cmd == "scp":
            if ":" in args[1]:
                bid, remote = args[1].split(":")
                Path(args[2]).write_bytes(self.files[bid][remote])
            else:
                bid, remote = args[2].split(":")
                assert ("accepted", bid) in self.events
                self.files[bid][remote] = Path(args[1]).read_bytes()
            return reply({})
        assert cmd == "exec"
        command = args[-1]
        detached = "--detach" in args
        bid = args[1] if detached else args[3]
        world = int(self.boxes[bid]["name"][9:11])
        number = int(bid[3:])
        offer = self.offers[number - 1] if number <= len(self.offers) else 0
        files = self.files[bid]
        if detached:
            assert command.endswith(f"guest_confirm.sh {world} 300000")
            assert re.search(r"DEADLINE_UNIX=\d{10}", command)
            self.events.append(("detach", bid))
            if not offer:
                blob = results(world, self.fault)
                files[B.WORK + "/results.tar.gz"] = blob
                digest = "0" * 64 if self.fault == "archive" else sha(blob)
                files[B.WORK + "/results.tar.gz.sha256"] = f"{digest}  results.tar.gz\n".encode()
            return reply({})
        if "lscpu" in command:
            assert "LC_ALL=C lscpu" in command and "nproc" in command
            model = 68 if offer == "wrong" else 2
            if model == 2:
                self.events.append(("accepted", bid))
            out = f"8\nCPU family:   26\nModel name: 2\n  Model:  {model}\n"
        elif "mkdir" in command:
            out = ""
        elif command.startswith("sha256sum"):
            out = "".join(f"{sha(files[p])}  {p}\n" for p in command.split()[1:])
        else:
            assert "tail -n 1 logs/guest.log" in command
            assert ("detach", bid) in self.events
            out = f"EXIT:{offer}"
            if self.fault == "parallel":
                if world == 81:
                    assert self.waiting.wait(5)
                if world == 85:
                    if self.waiting.is_set():
                        assert self.deleted.wait(5)
                    else:
                        self.waiting.set()
                        out = "RUNNING:world=85 arm=example step=25000/300000"
        return reply(dict(stdout=out, exitCode=0))


@pytest.fixture
def boat(tmp_path, monkeypatch):
    assert fleet.SPACING == 7.0 and fleet.POLL == 45 and fleet.MAX_ATTEMPTS == 14
    fake = Boat(tmp_path / "run")
    monkeypatch.setattr(B, "_run", fake)
    monkeypatch.setattr(B, "retry", lambda operation, **kw: operation())
    monkeypatch.setattr(fleet, "SPACING", .005)
    monkeypatch.setattr(fleet, "POLL", .005)
    return fake


def package(art, approved):
    (art / "source").mkdir()
    result = {"files": {}}
    for name, key in (("source.tar.gz", "tarball_sha256"), ("guest_confirm.sh", "guest_sha256")):
        (art / name).write_bytes(name.encode())
        result[key] = sha(name.encode())
    return result


def launch(boat, worlds=(81,)):
    boat.art.mkdir()
    fleet.Fleet(boat.art, package(boat.art, None), fleet.Study(worlds)).run()


def test_cpu_then_timing_then_setup(boat):
    boat.offers = ["wrong"] * 5 + [75, 1, 0]
    launch(boat)
    assert not boat.boxes
    assert len(boat.files) == 8
    for i in range(1, 9):
        hardware = json.loads((boat.art / f"world-81/attempt-{i}/hardware.json").read_bytes())
        assert hardware["cpu_accepted"] is (i > 5)
        assert hardware["model"] == (68 if i <= 5 else 2)
        assert bool(boat.files[f"box{i}"]) is (i > 5)
        if i < 8:
            check_release(boat, i)


def check_release(boat, i):
    events = boat.events
    deleted = events.index(("delete", f"box{i}"))
    absent = events.index(("404", f"box{i}"))
    new = events.index(("new", f"box{i+1}"))
    assert deleted < absent < new
    assert any(cmd == "list" and f"box{i}" not in boxes for cmd, boxes in events[absent:new])


def test_lost_create(boat):
    boat.fault = "timeout"
    launch(boat)
    check_release(boat, 1)
    assert set(boat.boxes) == {"other"}
    path = boat.art / "world-81/attempt-1/uncertain-create.json"
    assert json.loads(path.read_bytes())["reaped"] == ["box1"]


def test_parallel_release_and_score(boat, monkeypatch, capsys):
    boat.fault = "parallel"
    calls = []

    def run(cmd, **kwargs):
        assert not boat.boxes and kwargs["cwd"] == boat.art / "source"
        calls.append(cmd[3])
        if cmd[3] == "dragnet.confirm_render":
            assert kwargs["check"]
            assert (boat.art / "scoring/agreement.json").is_file()
        else:
            args = cmd[5:] if cmd[3] == "dragnet.confirm" else cmd[4:]
            assert args[-2:] == ["--worlds", "81,82,83,84,85"]
            assert recount.main(args) == 0
        return reply({})

    monkeypatch.setattr(fleet, "_package", package)
    monkeypatch.setattr(subprocess, "run", run)
    fleet.main(["--art", str(boat.art), "--approve-launch", "a" * 40])
    assert boat.deleted.is_set()
    assert "PROGRESS world=85 arm=example" in capsys.readouterr().out
    assert len(list(boat.art.glob("collected/world-*/records/*/meta.json"))) == 40
    assert calls == ["dragnet.confirm", "dragnet.confirm_recount", "dragnet.confirm_render"]
    for path in ("accounting.json", "COMPLETE.json", "scoring/agreement.json"):
        assert (boat.art / path).is_file()


@pytest.mark.parametrize("fault", ["series.npz", "frames.npz", "timing", "archive", "traversal"])
def test_failed_collection(boat, fault):
    boat.fault = fault
    with pytest.raises(B.OpsError):
        launch(boat)
    assert not boat.boxes
    assert not list(boat.art.rglob("escaped"))
    assert not list((boat.art / "collected").iterdir())


def test_gate(boat):
    boat.hours = 34.99
    with pytest.raises(B.OpsError, match="included plan"):
        launch(boat, fleet.WORLDS)
    assert not boat.files


def test_agreement():
    assert fleet._agree({"a": [0.]}, {"a": [1e-12]})
    assert not fleet._agree({"a": [300000.]}, {"a": [300000.000001]})
    assert not fleet._agree([True], [1])
    assert not fleet._agree({"a": []}, {"b": []})


def test_guest_syntax():
    subprocess.run(["bash", "-n", str(ROOT / "dragnet/guest_confirm.sh")], check=True)


def test_exhausted_offers(boat):
    boat.offers = ["wrong"] * 14
    with pytest.raises(B.OpsError, match="exhausted attempts"):
        launch(boat)
    assert len(boat.files) == 14 and not any(boat.files.values())
    assert not boat.boxes
    assert ("404", "box14") in boat.events


def test_disagreement_blocks_render(boat, monkeypatch):
    def run(cmd, **kwargs):
        assert cmd[3] in ("dragnet.confirm", "dragnet.confirm_recount")
        B.save(Path(cmd[-3]), {"core": {"rows": [cmd[3]]}})
        return reply({})

    monkeypatch.setattr(fleet, "_package", package)
    monkeypatch.setattr(subprocess, "run", run)
    with pytest.raises(B.OpsError, match="disagreement"):
        fleet.main(["--art", str(boat.art), "--approve-launch", "a" * 40, "--worlds", "81"])
    assert not json.loads((boat.art / "scoring/agreement.json").read_bytes())["agreed"]
    assert not (boat.art / "COMPLETE.json").exists()


def test_package(tmp_path, monkeypatch):
    head = "b" * 40
    source = fleet.source
    repo = tmp_path / "repo"
    dragnet = repo / "dragnet"
    dragnet.mkdir(parents=True)
    for name in ("boat_fleet.py", "sweep.py", "render.py", "guest_shard.sh",
                 "confirm_recount.py", "confirm_fleet.py", "guest_confirm.sh"):
        (dragnet / name).write_bytes((ROOT / "dragnet" / name).read_bytes())
    for name in ("confirm.py", "confirm_render.py"):
        (dragnet / name).write_bytes(b"# Stub for the integrated source tree.\n")

    def git(cmd, *args):
        if cmd == "ls-tree":
            assert args[-1] == head + ":dragnet"
            return b"\0".join(p.name.encode() for p in dragnet.iterdir())
        if cmd == "cat-file":
            return (repo / args[-1].split(":")[1]).read_bytes()
        if cmd == "rev-parse":
            return head.encode()
        assert cmd == "status"
        return b""

    monkeypatch.setattr(source, "_git", git)
    monkeypatch.setattr(source, "REPO", repo)
    monkeypatch.setattr(source, "_snapshot", lambda approved: ({"climate/run.py": b""}, b""))
    art = tmp_path / "art"
    art.mkdir()
    manifest = fleet._package(art, head)
    assert manifest["tarball_sha256"] == sha((art / "source.tar.gz").read_bytes())
    assert manifest["guest_sha256"] == sha((art / "guest_confirm.sh").read_bytes())
    with tarfile.open(art / "source.tar.gz") as archive:
        files = json.load(archive.extractfile("MANIFEST.json"))["files"]
        assert set(files) == {f"dragnet/{p.name}" for p in dragnet.iterdir()} | {"climate/run.py"}
        for path, info in files.items():
            assert sha(archive.extractfile(path).read()) == info["sha256"]


def test_short_schedule_and_effective_shutoff(tmp_path):
    for i, arm in enumerate(ARMS):
        folder = tmp_path / "world-81/records" / arm
        folder.mkdir(parents=True)
        files = record(81, i)
        with np.load(io.BytesIO(files["series.npz"])) as archive:
            series = {key: value[:5] for key, value in archive.items()}
        series["t"] = np.arange(0, 401, 100)
        meta = json.loads(files["meta.json"])
        meta.update(steps=400, recorded_steps=400)
        if i in (2, 3):
            meta["shutoff_step"] = 200
            series["mut_active"][3:] = 0
        if i == 2:
            series["mut_active"][2] = 0
        if i == 0:
            series["hist_8d"][3] = np.roll(series["hist_8d"][3], 1, axis=1)
        path = folder / "series.npz"
        np.savez(path, **series)
        meta["sha256"]["series.npz"] = sha(path.read_bytes())
        B.save(folder / "meta.json", meta)
    out = tmp_path / "score.json"
    assert recount.main([str(tmp_path), str(out), "--worlds", "81"]) == 2
    rows = json.loads(out.read_bytes())["core"]["rows"]
    assert [r["arm"] for r in rows if r["invalid"]] == [ARMS[2]]
    assert rows[0]["churn_mid"] == rows[0]["churn_late"] == .025


def test_dual_scorer_exact_agreement(tmp_path):
    from dragnet import confirm as primary
    for faults, exp_rc in [({}, 0), ({(82, 2): "schedule", (84, 7): "nonfinite"}, 2)]:
        root = tmp_path / f"case-{exp_rc}"
        collection(root, faults)
        out_p = root / "primary.json"
        out_r = root / "recount.json"
        rc_p = primary.score(root, out_p)
        rc_r = recount.main([str(root), str(out_r)])
        assert rc_p == rc_r == exp_rc
        cp = json.loads(out_p.read_text())["core"]
        cr = json.loads(out_r.read_text())["core"]
        assert fleet._agree(cp, cr)
        assert cp["verdicts"] == cr["verdicts"]
