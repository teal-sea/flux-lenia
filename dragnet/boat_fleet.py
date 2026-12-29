"""Launch and collect a reviewed dragnet sweep on included Boat hours."""
import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
import hashlib
import io
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tarfile
import threading
import time
import uuid

from climate.ops import boatlib as B
from climate.ops import build_source as source
from climate.ops.launch_boat import READY_STATES, _sandbox_id

TTL = 7200
SPACING = 7.0
POLL = 45
MAX_ATTEMPTS = 4
STATUS = (f"cd {B.WORK} && if test -f logs/run.exit; then printf 'EXIT:%s\\n' \"$(cat logs/run.exit)\"; "
          "else printf 'RUNNING:%s\\n' \"$(tail -n 1 logs/guest.log 2>/dev/null || true)\"; fi")


@dataclass(frozen=True)
class Study:
    num_shards: int = 12
    steps: int = 100_000
    world: int = 78


def _package(art, approved):
    files, _ = source._snapshot(approved)
    guest = "dragnet/guest_shard.sh"
    names = source._git("ls-tree", "-z", "--name-only", f"{approved}:dragnet")
    for item in names.decode().split("\0"):
        name = f"dragnet/{item}"
        if not item.endswith(".py") and name != guest:
            continue
        path = source.REPO / name
        data = source._git("cat-file", "blob", f"{approved}:{name}")
        if path.is_symlink() or path.read_bytes() != data:
            raise ValueError("dragnet source diverges from HEAD")
        if item.endswith(".py"):
            compile(data, name, "exec")
        files[name] = data
    if "dragnet/sweep.py" not in files or guest not in files:
        raise source.MissingFiles("missing dragnet runner")
    subprocess.run(["bash", "-n"], input=files[guest], check=True)
    source.clean_head(approved)

    manifest = dict(commit=approved, guest_sha256=source.sha(files[guest]),
                    files={n: dict(bytes=len(d), sha256=source.sha(d)) for n, d in files.items()})
    snapshot = art / "source"
    snapshot.mkdir()
    files["MANIFEST.json"] = json.dumps(manifest, sort_keys=True).encode()
    archive = art / "source.tar.gz"
    with tarfile.open(archive, "x:gz") as tf:
        for name, data in files.items():
            entry = tarfile.TarInfo(name)
            entry.size = len(data)
            tf.addfile(entry, io.BytesIO(data))
            path = snapshot / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
    with (art / "guest_shard.sh").open("xb") as f:
        f.write(files[guest])
    manifest["tarball_sha256"] = source.sha(archive.read_bytes())
    B.save(art / "source-manifest.json", manifest)
    return manifest


def _hours(limits):
    plan = limits.get("planIncluded")
    hours = plan.get("vmHoursRemaining") if isinstance(plan, dict) else None
    if not B.number(hours):
        raise B.OpsError("missing included hours")
    return hours


def _gate(study):
    limits = B.retry(B.limits)
    hours = _hours(limits)
    price = limits.get("nextStartDollars")
    extra = limits.get("keepGoing")
    if (limits.get("canStart") is not True or not B.number(price) or price != 0
            or not isinstance(extra, dict) or extra.get("enabled") is not False
            or hours < 4.5 * study.num_shards):
        raise B.OpsError("included plan gate refused")
    return hours


def _unpack(archive, target, shard, study):
    """Only copy the exact strided record set into a fresh staging directory."""
    combos = range(shard, 96, study.num_shards)
    dirs = {f"records/c{i:03d}" for i in combos}
    arrays = ("series.npz", "frames.npz")
    files = {f"{d}/{n}" for d in dirs for n in (*arrays, "meta.json")}
    files.add("shard_check.json")
    dirs.add("records")
    seen = set()
    target.mkdir()
    with tarfile.open(archive, "r:gz") as tf:
        for member in tf:
            name = member.name
            if name in seen or member.linkname:
                raise B.OpsError("duplicate or linked member")
            seen.add(name)
            if member.isdir() and name in dirs:
                continue
            # A full set of 11 float16 frames takes just over 4 MiB.
            cap = (8 + study.steps // 10_000) * 1024**2
            if not member.isfile() or name not in files or not 0 < member.size <= cap:
                raise B.OpsError("invalid result member")
            path = target / name
            path.parent.mkdir(parents=True, exist_ok=True)
            with tf.extractfile(member) as src, path.open("xb") as dst:
                shutil.copyfileobj(src, dst)
    if not files <= seen:
        raise B.OpsError("missing shard records")

    check = B.decode((target / "shard_check.json").read_bytes())
    expected = dict(shard=shard, num_shards=study.num_shards, steps=study.steps, world=study.world)
    if (not isinstance(check, dict)
            or any(check.get(k) is not True for k in ("timing_passed", "passed", "completed"))
            or not B.number(check.get("timing_sec_per_1k")) or not 0 < check["timing_sec_per_1k"] <= 50
            or check.get("combos") != [f"c{i:03d}" for i in combos]
            or check.get("poc", False) is not False
            or any(type(check.get(k)) is not int or check[k] != v for k, v in expected.items())):
        raise B.OpsError("failed shard checks")
    for i in combos:
        folder = target / f"records/c{i:03d}"
        meta = B.decode((folder / "meta.json").read_bytes())
        if (not isinstance(meta, dict) or type(meta.get("combo_id")) is not int
                or meta["combo_id"] != i or meta.get("combo_code") != folder.name
                or type(meta.get("world")) is not int or meta["world"] != study.world
                or type(meta.get("invalid")) is not bool
                or type(meta.get("steps")) is not int or not 0 <= meta["steps"] <= study.steps
                or (not meta["invalid"] and meta["steps"] != study.steps)):
            raise B.OpsError("invalid combo metadata")
        if meta.get("sha256") != {n: source.sha((folder / n).read_bytes()) for n in arrays}:
            raise B.OpsError("combo checksum mismatch")


def _collect(bid, folder, shard, study):
    def pull():
        for name in ("results.tar.gz.sha256", "results.tar.gz"):
            tmp = folder / (name + ".part")
            tmp.unlink(missing_ok=True)
            p = B._run(["scp", f"{bid}:{B.WORK}/{name}", str(tmp)], timeout=360)
            if p.returncode or tmp.is_symlink() or not tmp.is_file():
                raise B.OpsError("download failed")
            tmp.rename(folder / name)
        with (folder / "results.tar.gz").open("rb") as f:
            digest = hashlib.file_digest(f, "sha256").hexdigest()
        if (folder / "results.tar.gz.sha256").read_bytes() != f"{digest}  results.tar.gz\n".encode():
            raise B.OpsError("archive checksum mismatch")
        return digest

    digest = B.retry(pull)
    staging = folder / "unpacked"
    _unpack(folder / "results.tar.gz", staging, shard, study)
    staging.rename(folder.parent / "collected" / folder.name)
    B.save(folder / "collection.json", dict(box_id=bid, sha256=digest))


def _delete(bid, name):
    info = B.retry(lambda: B.box_info(bid))
    if info is not None:
        if info.get("name") != name:
            raise B.OpsError("ownership unconfirmed")
        try:
            B._run(["delete", "--yes", bid], 90)
        except B.OpsError:
            pass  # The response may be lost even after a successful deletion.

    def confirm():
        if B.box_info(bid) is not None or any(b["id"] == bid for b in B.machines()):
            raise B.OpsError("absence unconfirmed")

    B.retry(confirm, attempts=4, wait=5)
    print(f"TEARDOWN name={name} absent=True", flush=True)


def _matches(names):
    return [b for b in B.active(B.retry(B.machines)) if b.get("name") in names]


def _reap(name, path):
    for poll in range(4):
        found = _matches({name})
        if found or poll == 3:
            break
        time.sleep(15)
    for box in found:
        _delete(box["id"], name)
    B.save(path / "uncertain-create.json", dict(name=name, reaped=[b["id"] for b in found]))


def _stage(bid, name, path, manifest, shard, study):
    def ready():
        info = B.box_info(bid)
        if (not info or info.get("name") != name or info.get("type") != "large"
                or str(info.get("state")).lower() not in READY_STATES
                or info.get("billingMultiplier", 2) != 2):
            raise B.OpsError("unexpected host or not ready")
        return int(B.timestamp(info["archiveAfter"]))

    archive = B.retry(ready, attempts=6, wait=10)
    if not 600 < archive - time.time() <= TTL + 180:
        raise B.OpsError("invalid archive timer")
    probe = ("nproc; LC_ALL=C lscpu | grep -E '^[[:space:]]*(CPU family|Model|Model name):' || true")
    hardware = B.retry(lambda: B.exec_box(bid, probe)).splitlines()
    if not hardware or hardware[0].strip() != "8":
        raise B.OpsError("expected eight CPUs")
    B.save(path / "hardware.json", dict(nproc=8, lscpu=hardware[1:], archive=archive))
    B.exec_box(bid, 'set -e; test "$HOME" = /home/user; test ! -L "$HOME/work"; '
               'mkdir -p "$HOME/work"; shopt -s nullglob dotglob; '
               'items=("$HOME"/work/*); (( ${#items[@]} == 0 ))')
    expected = []
    for filename, key in (("source.tar.gz", "tarball_sha256"), ("guest_shard.sh", "guest_sha256")):
        local = path.parent.parent / filename
        remote = f"{B.WORK}/{filename}"
        if source.sha(local.read_bytes()) != manifest[key]:
            raise B.OpsError("upload changed")
        if B._run(["scp", str(local), f"{bid}:{remote}"], timeout=240).returncode:
            raise B.OpsError("upload failed")
        expected.append(f"{manifest[key]}  {remote}")
    command = f"sha256sum {B.WORK}/source.tar.gz {B.WORK}/guest_shard.sh"
    if B.retry(lambda: B.exec_box(bid, command)).splitlines() != expected:
        raise B.OpsError("remote checksum mismatch")

    deadline = archive - 600
    if time.time() >= deadline:
        raise B.OpsError("expired detach")
    command = (f"EXPECTED_TAR_SHA={manifest['tarball_sha256']} DEADLINE_UNIX={deadline} "
               f"bash {B.WORK}/guest_shard.sh {shard} {study.num_shards} {study.steps} {study.world}")
    try:
        p = B._run(["exec", bid, "--detach", "--json", "--", "bash", "-lc", command])
        ack = p.returncode == 0
    except B.OpsError:
        ack = False  # Never repeat a detach. Poll the exit file even if the reply was lost.
    B.save(path / "detach.json", dict(acknowledged=ack, deadline=deadline))
    print(f"LAUNCH name={name} ack={ack}", flush=True)
    return deadline + 180


@dataclass
class Attempt:
    name: str
    path: Path
    bid: str = ""
    released: bool = False

    def release(self):
        if self.bid and not self.released:
            _delete(self.bid, self.name)
            self.released = True
            B.save(self.path / "teardown.json", dict(box_id=self.bid, absence_confirmed=True))


class Fleet:
    def __init__(self, art, manifest, study):
        self.art = art
        self.manifest = manifest
        self.study = study
        self.attempts = {}
        self.lock = threading.Lock()
        self.stop = threading.Event()
        self.next_create = 0.0

    def _create(self, shard, path):
        name = f"dragnet-s{shard:02d}-{uuid.uuid4().hex[:10]}"
        attempt = Attempt(name, path)
        with self.lock:
            if self.stop.wait(max(0, self.next_create - time.monotonic())):
                raise B.OpsError("fleet stopped")
            hours = _gate(self.study)
            B.save(path / "reservation.json", dict(name=name, included_hours=hours))
            self.attempts[name] = attempt
            try:
                p = B._run(["new", "--type", "large", "--ttl", str(TTL), "--name", name,
                            "--no-env", "--json"], timeout=300)
            except B.OpsError:
                p = None
            finally:
                self.next_create = time.monotonic() + SPACING
        bid = _sandbox_id(p.stdout) if p is not None and not p.returncode else None
        if not bid:
            _reap(name, path)
            return None
        attempt.bid = bid
        return attempt

    def _poll(self, bid, cutoff, shard=None):
        last_line = ""
        while not self.stop.is_set():
            try:
                output = B.exec_box(bid, STATUS).strip()
            except B.OpsError:
                output = ""
            m = re.fullmatch(r"(?:EXIT:)?(0|[1-9][0-9]{0,2})", output)
            if m:
                return int(m.group(1))
            if output.startswith("RUNNING:"):
                prog = output[8:].strip()
                if prog and prog != last_line:
                    last_line = prog
                    print(f"PROGRESS shard={shard} {prog}", flush=True)
            remaining = cutoff - time.time()
            if remaining <= 0:
                raise B.OpsError("missing guest exit")
            self.stop.wait(min(POLL, remaining))
        raise B.OpsError("fleet stopped")

    def worker(self, shard):
        folder = self.art / f"shard-{shard:02d}"
        folder.mkdir()
        for number in range(1, MAX_ATTEMPTS + 1):
            path = folder / f"attempt-{number}"
            path.mkdir()
            attempt = self._create(shard, path)
            if attempt is None:
                continue
            try:
                bid = attempt.bid
                B.save(path / "candidate.json", dict(box_id=bid, name=attempt.name))
                cutoff = _stage(bid, attempt.name, path, self.manifest, shard, self.study)
                rc = self._poll(bid, cutoff, shard=shard)
                B.save(path / "exit.json", dict(guest_exit=rc))
                if rc == 75:
                    print(f"SLOW shard={shard} attempt={number} replacing", flush=True)
                    continue
                if rc:
                    print(f"GUEST_FAIL shard={shard} attempt={number} rc={rc}", flush=True)
                    if number < 2:
                        continue
                    raise B.OpsError(f"shard {shard} guest exit {rc}")
                _collect(bid, folder, shard, self.study)
                print(f"COLLECTED shard={shard:02d} box={bid}", flush=True)
                return
            finally:
                attempt.release()
        raise B.OpsError(f"shard {shard} exhausted attempts")

    def cleanup(self):
        # Even if one deletion fails, try every other ID and the final name sweep.
        unconfirmed = set()
        for attempt in self.attempts.values():
            try:
                attempt.release()
            except Exception:
                unconfirmed.add(attempt.bid)
        for box in _matches(self.attempts):
            try:
                _delete(box["id"], box["name"])
                unconfirmed.discard(box["id"])
            except Exception:
                unconfirmed.add(box["id"])
        ids = {a.bid for a in self.attempts.values() if a.bid}
        if unconfirmed or any(b["id"] in ids or b.get("name") in self.attempts
                              for b in B.active(B.retry(B.machines))):
            raise B.OpsError("fleet cleanup unconfirmed")

    def run(self):
        before = _gate(self.study)
        (self.art / "collected").mkdir()
        count = self.study.num_shards
        try:
            errors = []
            with ThreadPoolExecutor(max_workers=count) as pool:
                try:
                    jobs = {pool.submit(self.worker, i): i for i in range(count)}
                    for job in as_completed(jobs):
                        try:
                            job.result()
                        except Exception as exc:
                            errors.append(f"shard {jobs[job]}: {exc}")
                finally:
                    self.stop.set()
            if errors:
                raise B.OpsError("; ".join(errors))
        finally:
            self.cleanup()
        after = _hours(B.retry(B.limits))
        B.save(self.art / "accounting.json", dict(
            included_hours_before=before, included_hours_after=after,
            measured_used_hours=before - after, attempted_names=list(self.attempts),
            owned_boxes_still_active=[]))


def _score(art, manifest):
    snapshot = art / "source"
    for name, info in manifest["files"].items():
        if source.sha((snapshot / name).read_bytes()) != info["sha256"]:
            raise B.OpsError("scoring source changed")
    env = dict(os.environ, JAX_PLATFORMS="cpu", JAX_ENABLE_X64="1")
    env.pop("PYTHONPATH", None)
    cmd = [sys.executable, "-B", "-m"]
    paths = [str(art / "collected"), str(art / "leaderboard.json")]
    subprocess.run([*cmd, "dragnet.sweep", "score", *paths], cwd=snapshot, env=env, check=True)
    if "dragnet/render.py" in manifest["files"]:
        subprocess.run([*cmd, "dragnet.render", *paths, str(art / "figures"), "--top", "6"],
                       cwd=snapshot, env=env, check=True)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--art", type=Path, required=True)
    parser.add_argument("--approve-launch", required=True)
    parser.add_argument("--num-shards", type=int, default=12)
    parser.add_argument("--steps", type=int, default=100_000)
    parser.add_argument("--world", type=int, default=78)
    args = parser.parse_args(argv)
    study = Study(args.num_shards, args.steps, args.world)
    if not 1 <= study.num_shards <= 96 or study.steps <= 0 or study.world < 0:
        parser.error("invalid shard count, steps or world")
    art = args.art.resolve()
    art.mkdir(mode=0o700, parents=True, exist_ok=True)
    if any(art.iterdir()):
        parser.error("expected a new or empty artifact directory")
    manifest = _package(art, args.approve_launch)
    Fleet(art, manifest, study).run()
    _score(art, manifest)
    B.save(art / "COMPLETE.json", dict(finished_at=int(time.time()), commit=args.approve_launch,
                                      source_tar_sha256=manifest["tarball_sha256"], **vars(study)))


if __name__ == "__main__":
    main()
