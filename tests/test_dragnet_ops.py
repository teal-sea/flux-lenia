"""Exercise the fleet offline with a fake Boat transport and small synthetic records."""
from datetime import datetime, timezone
import io
import json
from pathlib import Path
import re
import subprocess
import tarfile
import threading
import time

import pytest

from dragnet import boat_fleet as fleet

B = fleet.B
sha = fleet.source.sha
ROOT = Path(__file__).resolve().parents[1]


def results(shard, study, fault=None):
    raw = io.BytesIO()
    with tarfile.open(fileobj=raw, mode="w:gz") as tf:
        def add(name, data):
            info = tarfile.TarInfo(name)
            info.size = len(data)
            tf.addfile(info, io.BytesIO(data))

        if fault == "traversal":
            add("../escaped", b"bad")
        if fault == "link":
            link = tarfile.TarInfo("shard_check.json")
            link.type = tarfile.SYMTYPE
            link.linkname = "../escaped"
            tf.addfile(link)
        check = dict(shard=shard, timing_passed=True, passed=True, completed=True,
                     timing_sec_per_1k=51.0 if fault == "timing" else 22.0,
                     combos=[f"c{i:03d}" for i in range(shard, 96, study.num_shards)], **vars(study))
        add("shard_check.json", json.dumps(check).encode())
        for i in range(shard, 96, study.num_shards):
            code = f"c{i:03d}"
            base = f"records/{code}/"
            hashes = {}
            for name in ("series.npz", "frames.npz"):
                data = (code + name).encode()
                add(base + name, data)
                hashes[name] = sha(data if fault != "digest" else b"wrong")
            meta = dict(combo_code=code, combo_id=i, world=study.world, steps=study.steps,
                        invalid=False, sha256=hashes)
            add(base + "meta.json", json.dumps(meta).encode())
    return raw.getvalue()


def reply(obj, rc=0):
    return subprocess.CompletedProcess([], rc, "notice\n" + json.dumps(obj), "")


class Boat:
    def __init__(self, art, study, fault=None):
        self.art = art
        self.study = study
        self.fault = fault
        self.boxes = {}
        self.files = {}
        self.events = []
        self.starts = []
        self.slow_poll = threading.Event()
        self.fast_deleted = threading.Event()
        self.hours = 54.0

    def __call__(self, args, timeout=120):
        cmd = args[0]
        if cmd == "limits":
            assert args == ["limits", "--json"]
            self.events.append("limits")
            return reply(dict(canStart=True, nextStartDollars=0, keepGoing=dict(enabled=False),
                              planIncluded=dict(vmHoursRemaining=self.hours)))
        if cmd == "new":
            name = args[6]
            assert args == ["new", "--type", "large", "--ttl", "7200", "--name", name,
                            "--no-env", "--json"]
            assert re.fullmatch(r"dragnet-s\d{2}-[0-9a-f]{10}", name)
            shard = int(name[9:11])
            reservations = self.art.glob(f"shard-{shard:02d}/attempt-*/reservation.json")
            assert any(json.loads(p.read_bytes())["name"] == name for p in reservations)
            self.starts.append(time.monotonic())
            bid = f"box{len(self.starts)}"
            self.events.append("new " + bid)
            archive = datetime.fromtimestamp(time.time() + 7200, timezone.utc).isoformat()
            box = dict(id=bid, name=name, type="large", state="idle", archiveAfter=archive)
            self.boxes[bid] = box
            self.files[bid] = {}
            if bid == "box1" and self.fault in ("timeout", "nonzero", "missing"):
                self.boxes["other"] = dict(box, id="other", name=name + "x")
                if self.fault == "timeout":
                    raise B.OpsError("transport failure")
                if self.fault == "missing":
                    return reply({})
                return reply(dict(sandbox=box), 1)
            return reply(dict(sandbox=box))
        if cmd == "list":
            assert args == ["list", "--all", "--json"]
            self.events.append("list")
            return reply(dict(sandboxes=list(self.boxes.values()), pageInfo={}))
        if cmd == "info":
            bid = args[1]
            if bid not in self.boxes:
                self.events.append("404 " + bid)
                return reply(dict(status=404), 1)
            self.events.append("info " + bid)
            return reply(dict(sandbox=self.boxes[bid]))
        if cmd == "delete":
            assert args[1] == "--yes"
            bid = args[2]
            assert "info " + bid in self.events
            self.events.append("delete " + bid)
            box = self.boxes.pop(bid)
            if self.fault == "late" and bid == "box1":
                self.boxes["orphan"] = dict(box, id="orphan")
            if self.fault == "parallel" and box["name"].startswith("dragnet-s00-"):
                assert (self.art / "collected/shard-00/shard_check.json").is_file()
                assert self.slow_poll.is_set()
                self.fast_deleted.set()
            return reply({})
        if cmd == "scp":
            if ":" in args[1]:
                bid, remote = args[1].split(":")
                Path(args[2]).write_bytes(self.files[bid][remote])
            else:
                bid, remote = args[2].split(":")
                self.files[bid][remote] = Path(args[1]).read_bytes()
            return reply({})
        assert cmd == "exec"
        command = args[-1]
        if "--detach" in args:
            bid = args[1]
            assert args[2:-1] == ["--detach", "--json", "--", "bash", "-lc"]
            shard = int(self.boxes[bid]["name"][9:11])
            assert command.endswith(f"guest_shard.sh {shard} {self.study.num_shards} 200 78")
            self.events.append("detach " + bid)
            blob = results(shard, self.study, self.fault)
            self.files[bid][B.WORK + "/results.tar.gz"] = blob
            digest = sha(blob) if self.fault != "archive" else "0" * 64
            self.files[bid][B.WORK + "/results.tar.gz.sha256"] = f"{digest}  results.tar.gz\n".encode()
            return reply({})
        bid = args[3]
        if "lscpu" in command:
            out = "8\nCPU family: 6\nModel: 42\nModel name: Unknown\n"
        elif "mkdir" in command:
            out = ""
        elif command.startswith("sha256sum"):
            out = "".join(f"{sha(self.files[bid][p])}  {p}\n" for p in command.split()[1:])
        else:
            assert "logs/run.exit" in command and "--status" not in command
            assert "detach " + bid in self.events
            shard = int(self.boxes[bid]["name"][9:11])
            out = "0\n"
            if self.fault == "parallel" and shard == 11:
                if not self.slow_poll.is_set():
                    self.slow_poll.set()
                    out = "RUNNING\n"
                else:
                    assert self.fast_deleted.wait(5)
            if self.fault == "parallel" and shard == 0:
                assert self.slow_poll.wait(5)
            if self.fault == "twice" or (self.fault == "slow" and bid == "box1"):
                out = "75\n"
        return reply(dict(stdout=out, exitCode=0))


@pytest.fixture
def launch(tmp_path, monkeypatch):
    monkeypatch.setattr(fleet, "SPACING", 0.01)
    monkeypatch.setattr(fleet, "POLL", 0.01)
    monkeypatch.setattr(B, "retry", lambda operation, **kw: operation())

    def setup(fault, count=1):
        study = fleet.Study(count, 200)
        boat = Boat(tmp_path, study, fault)
        monkeypatch.setattr(B, "_run", boat)
        manifest = {}
        for filename, key in (("source.tar.gz", "tarball_sha256"), ("guest_shard.sh", "guest_sha256")):
            (tmp_path / filename).write_bytes(filename.encode())
            manifest[key] = sha(filename.encode())
        return boat, fleet.Fleet(tmp_path, manifest, study)

    return setup


def test_parallel_collection(launch, tmp_path, monkeypatch):
    boat, controller = launch("parallel", 12)
    calls = []

    def score(art, manifest):
        assert not boat.boxes
        calls.append(art)

    monkeypatch.setattr(fleet, "_score", score)
    # Use a fresh artifact path for the CLI and stage the simulated uploads there.
    art = tmp_path / "run"
    boat.art = art

    def package(folder, approved):
        for filename in ("source.tar.gz", "guest_shard.sh"):
            (tmp_path / filename).rename(folder / filename)
        return controller.manifest

    monkeypatch.setattr(fleet, "_package", package)
    fleet.main(["--art", str(art), "--approve-launch", "a" * 40, "--steps", "200"])
    assert calls == [art]
    assert boat.fast_deleted.is_set()
    assert len(boat.starts) == 12
    assert all(b - a >= 0.009 for a, b in zip(boat.starts, boat.starts[1:]))
    assert boat.events.count("limits") == 14
    assert sum(e.startswith("404 ") for e in boat.events) == 12
    assert len(list(art.glob("collected/shard-*/records/c*/meta.json"))) == 96
    assert len(list(art.glob("shard-*/attempt-1/hardware.json"))) == 12
    assert (art / "accounting.json").is_file() and (art / "COMPLETE.json").is_file()


@pytest.mark.parametrize("fault", ["timeout", "nonzero", "missing", "slow"])
def test_reap_before_replacement(launch, fault):
    boat, controller = launch(fault)
    controller.run()
    assert len(boat.starts) == 2
    assert set(boat.boxes) == (set() if fault == "slow" else {"other"})
    events = boat.events
    assert events.index("delete box1") < events.index("404 box1") < events.index("new box2")
    assert "list" in events[events.index("404 box1"):events.index("new box2")]


def test_final_name_sweep(launch):
    boat, controller = launch("late")
    controller.run()
    assert "404 orphan" in boat.events and not boat.boxes


@pytest.mark.parametrize("fault", ["twice", "archive", "digest", "timing", "traversal", "link"])
def test_failed_shard_never_promoted(launch, tmp_path, fault):
    boat, controller = launch(fault)
    with pytest.raises(B.OpsError):
        controller.run()
    assert not boat.boxes
    assert len(boat.starts) == (fleet.MAX_ATTEMPTS if fault == "twice" else 1)
    assert not (tmp_path / "shard-00/escaped").exists()
    assert not any((tmp_path / "collected").iterdir())


def test_gate_rechecked(launch, monkeypatch):
    boat, controller = launch(None, 12)
    original = B.limits

    def limits():
        data = original()
        boat.hours = 53.99
        return data

    monkeypatch.setattr(B, "limits", limits)
    with pytest.raises(B.OpsError, match="included plan"):
        controller.run()
    assert not boat.starts


def test_guest_syntax():
    subprocess.run(["bash", "-n", str(ROOT / "dragnet/guest_shard.sh")], check=True)


def test_package_and_postprocess(tmp_path, monkeypatch):
    # Simulate the integrated tree before the sibling modules land.
    source = fleet.source
    head = "b" * 40
    repo = tmp_path / "repo"
    art = tmp_path / "art"
    art.mkdir()
    required = json.loads((source.OPS / "source-files.json").read_bytes())["required"]
    paths = [ROOT / n for n in required] + list((ROOT / "climate").glob("*.py"))
    paths += [p for p in source.OPS.iterdir() if p.suffix in (".json", ".sh", ".py")]
    paths += list((ROOT / "dragnet").glob("*.py")) + [ROOT / "dragnet/guest_shard.sh"]
    for path in paths:
        dst = repo / path.relative_to(ROOT)
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_bytes(path.read_bytes())
    for module in ("sweep", "render"):
        (repo / f"dragnet/{module}.py").write_bytes(b"# stub\n")

    def git(cmd, *args):
        if cmd == "rev-parse":
            return head.encode()
        if cmd == "status":
            return b""
        if cmd == "ls-tree":
            if args[-1] == "climate":
                return b""
            assert args[-1] == head + ":dragnet"
            return b"\0".join(p.name.encode() for p in (repo / "dragnet").iterdir())
        assert cmd == "cat-file"
        return (repo / args[-1].split(":")[1]).read_bytes()

    monkeypatch.setattr(source, "REPO", repo)
    monkeypatch.setattr(source, "OPS", repo / "climate/ops")
    monkeypatch.setattr(source, "_git", git)
    with pytest.raises(ValueError, match="clean HEAD"):
        fleet._package(art, "a" * 40)
    manifest = fleet._package(art, head)
    with tarfile.open(art / "source.tar.gz") as tf:
        files = json.load(tf.extractfile("MANIFEST.json"))["files"]
        assert set(required) | {"dragnet/sweep.py", "dragnet/render.py", "dragnet/guest_shard.sh",
                                "climate/run.py", "dragnet/boat_fleet.py"} <= files.keys()
        for name, info in files.items():
            assert sha(tf.extractfile(name).read()) == info["sha256"]
    calls = []

    def record(cmd, **kwargs):
        assert kwargs["cwd"] == art / "source" and kwargs["check"]
        calls.append(cmd[3:])

    monkeypatch.setattr(subprocess, "run", record)
    fleet._score(art, manifest)
    paths = [str(art / "collected"), str(art / "leaderboard.json")]
    assert calls == [["dragnet.sweep", "score", *paths],
                     ["dragnet.render", *paths, str(art / "figures"), "--top", "6"]]
