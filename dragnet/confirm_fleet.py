"""Launch and collect a reviewed confirmation study on included Boat hours."""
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
from dragnet.boat_fleet import Attempt, STATUS, _hours, _matches, _delete, _reap

TTL = 14400
SPACING = 7.0
POLL = 45
MAX_ATTEMPTS = 14

WORLDS = (81, 82, 83, 84, 85)
ARMS = ("border_chase_forage", "border_chase_climate", "shutoff_chase_climate",
        "shutoff_fusion_fixed69", "ctrl_chase_forage", "ctrl_chase_climate",
        "ctrl_fusion_fixed69", "ctrl_border_push_forage")


@dataclass(frozen=True)
class Study:
    worlds: tuple[int, ...] = WORLDS
    steps: int = 300_000


def _package(art, approved):
    files, _ = source._snapshot(approved)
    guest = "dragnet/guest_confirm.sh"
    names = source._git("ls-tree", "-z", "--name-only", f"{approved}:dragnet")
    for item in names.decode().split("\0"):
        name = f"dragnet/{item}"
        if not item.endswith(".py") and name not in (guest, "dragnet/guest_shard.sh"):
            continue
        path = source.REPO / name
        data = source._git("cat-file", "blob", f"{approved}:{name}")
        if path.is_symlink() or path.read_bytes() != data:
            raise ValueError("dragnet source diverges from HEAD")
        if item.endswith(".py"):
            compile(data, name, "exec")
        files[name] = data
    required = {guest, "dragnet/sweep.py", "dragnet/render.py", "dragnet/guest_shard.sh",
                "dragnet/confirm.py", "dragnet/confirm_render.py", "dragnet/confirm_recount.py",
                "dragnet/confirm_fleet.py"}
    if not required <= files.keys():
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
    with (art / "guest_confirm.sh").open("xb") as f:
        f.write(files[guest])
    manifest["tarball_sha256"] = source.sha(archive.read_bytes())
    B.save(art / "source-manifest.json", manifest)
    return manifest


def _gate(study):
    limits = B.retry(B.limits)
    hours = _hours(limits)
    price = limits.get("nextStartDollars")
    extra = limits.get("keepGoing")
    if (limits.get("canStart") is not True or not B.number(price) or price != 0
            or not isinstance(extra, dict) or extra.get("enabled") is not False
            or hours < 7.0 * len(study.worlds)):
        raise B.OpsError("included plan gate refused")
    return hours


def _unpack(archive, target, world, study):
    dirs = {f"records/{arm}" for arm in ARMS}
    arrays = ("series.npz", "frames.npz")
    files = {f"{d}/{n}" for d in dirs for n in (*arrays, "meta.json")}
    files.add("world_check.json")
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
            cap = (8 + study.steps // 10_000) * 1024**2
            if not member.isfile() or name not in files or not 0 < member.size <= cap:
                raise B.OpsError("invalid result member")
            path = target / name
            path.parent.mkdir(parents=True, exist_ok=True)
            with tf.extractfile(member) as src, path.open("xb") as dst:
                shutil.copyfileobj(src, dst)
    if not files <= seen:
        raise B.OpsError("missing world records")

    check = B.decode((target / "world_check.json").read_bytes())
    expected = dict(world=world, steps=study.steps)
    if (not isinstance(check, dict)
            or any(check.get(k) is not True for k in ("timing_passed", "passed", "completed", "x64"))
            or not B.number(check.get("timing_sec_per_1k"))
            or not 0 < check["timing_sec_per_1k"] <= 38.0
            or check.get("arms") != list(ARMS)
            or any(type(check.get(k)) is not int or check[k] != v for k, v in expected.items())):
        raise B.OpsError("failed world checks")
    for index, arm in enumerate(ARMS):
        folder = target / "records" / arm
        meta = B.decode((folder / "meta.json").read_bytes())
        fields = dict(expected, arm_idx=index, recorded_steps=study.steps)
        if (not isinstance(meta, dict) or meta.get("arm") != arm
                or meta.get("invalid") is not False
                or any(type(meta.get(k)) is not int or meta[k] != v for k, v in fields.items())):
            raise B.OpsError("invalid arm metadata")
        if meta.get("sha256") != {n: source.sha((folder / n).read_bytes()) for n in arrays}:
            raise B.OpsError("arm checksum mismatch")


def _collect(bid, folder, world, study):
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
    _unpack(folder / "results.tar.gz", staging, world, study)
    staging.rename(folder.parent.parent / "collected" / folder.parent.name)
    B.save(folder / "collection.json", dict(box_id=bid, sha256=digest))


def _stage(bid, name, path, manifest, world, study):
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
    probe = "nproc && LC_ALL=C lscpu"
    lines = B.retry(lambda: B.exec_box(bid, probe)).splitlines()
    count = int(lines[0]) if lines and lines[0].strip().isdecimal() else None

    def field(key):
        matches = [line.partition(":")[2].strip() for line in lines[1:]
                   if line.partition(":")[0].strip() == key]
        return int(matches[0]) if len(matches) == 1 and matches[0].isdecimal() else None

    family, model = field("CPU family"), field("Model")
    accepted = (count, family, model) == (8, 26, 2)
    B.save(path / "hardware.json", dict(nproc=count, family=family, model=model, archive=archive,
                                        cpu_accepted=accepted, rejected_cpu=not accepted))
    if not accepted:
        return None
    B.exec_box(bid, 'set -e; test "$HOME" = /home/user; test ! -L "$HOME/work"; '
               'mkdir -p "$HOME/work"; shopt -s nullglob dotglob; '
               'items=("$HOME"/work/*); (( ${#items[@]} == 0 ))')
    expected = []
    for filename, key in (("source.tar.gz", "tarball_sha256"), ("guest_confirm.sh", "guest_sha256")):
        local = path.parent.parent / filename
        remote = f"{B.WORK}/{filename}"
        if source.sha(local.read_bytes()) != manifest[key]:
            raise B.OpsError("upload changed")
        if B._run(["scp", str(local), f"{bid}:{remote}"], timeout=240).returncode:
            raise B.OpsError("upload failed")
        expected.append(f"{manifest[key]}  {remote}")
    command = f"sha256sum {B.WORK}/source.tar.gz {B.WORK}/guest_confirm.sh"
    if B.retry(lambda: B.exec_box(bid, command)).splitlines() != expected:
        raise B.OpsError("remote checksum mismatch")

    deadline = archive - 600
    if time.time() >= deadline:
        raise B.OpsError("expired detach")
    command = (f"EXPECTED_TAR_SHA={manifest['tarball_sha256']} DEADLINE_UNIX={deadline} "
               f"bash {B.WORK}/guest_confirm.sh {world} {study.steps}")
    try:
        p = B._run(["exec", bid, "--detach", "--json", "--", "bash", "-lc", command])
        ack = p.returncode == 0
    except B.OpsError:
        ack = False  # Never repeat a detach. Poll the exit file even if the reply was lost.
    B.save(path / "detach.json", dict(acknowledged=ack, deadline=deadline))
    print(f"LAUNCH name={name} ack={ack}", flush=True)
    return deadline + 180


class Fleet:
    def __init__(self, art, manifest, study):
        self.art = art
        self.manifest = manifest
        self.study = study
        self.attempts = {}
        self.lock = threading.Lock()
        self.stop = threading.Event()
        self.next_create = 0.0

    def _create(self, world, path):
        name = f"confirm-w{world}-{uuid.uuid4().hex[:10]}"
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

    def _poll(self, bid, cutoff, world):
        while not self.stop.is_set():
            try:
                output = B.exec_box(bid, STATUS).strip()
            except B.OpsError:
                output = ""
            m = re.fullmatch(r"(?:EXIT:)?(0|[1-9][0-9]{0,2})", output)
            if m:
                return int(m.group(1))
            if output.startswith("RUNNING:"):
                prog = output[8:].strip().removeprefix(f"world={world} ")
                print(f"PROGRESS world={world} {prog}", flush=True)
            remaining = cutoff - time.time()
            if remaining <= 0:
                raise B.OpsError("missing guest exit")
            self.stop.wait(min(POLL, remaining))
        raise B.OpsError("fleet stopped")

    def worker(self, world):
        folder = self.art / f"world-{world}"
        folder.mkdir()
        retried_setup = False
        for number in range(1, MAX_ATTEMPTS + 1):
            path = folder / f"attempt-{number}"
            path.mkdir()
            attempt = self._create(world, path)
            if attempt is None:
                continue
            try:
                bid = attempt.bid
                B.save(path / "candidate.json", dict(box_id=bid, name=attempt.name))
                cutoff = _stage(bid, attempt.name, path, self.manifest, world, self.study)
                if cutoff is None:
                    print(f"REJECTED_CPU world={world} attempt={number}", flush=True)
                    continue
                rc = self._poll(bid, cutoff, world=world)
                B.save(path / "exit.json", dict(guest_exit=rc))
                if rc == 75:
                    print(f"SLOW world={world} attempt={number} replacing", flush=True)
                    continue
                if rc:
                    print(f"GUEST_FAIL world={world} attempt={number} rc={rc}", flush=True)
                    if not retried_setup:
                        retried_setup = True
                        continue
                    raise B.OpsError(f"world {world} guest exit {rc}")
                _collect(bid, path, world, self.study)
                print(f"COLLECTED world={world} box={bid}", flush=True)
                return
            finally:
                attempt.release()
        raise B.OpsError(f"world {world} exhausted attempts")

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
        count = len(self.study.worlds)
        try:
            errors = []
            with ThreadPoolExecutor(max_workers=count) as pool:
                try:
                    jobs = {pool.submit(self.worker, i): i for i in self.study.worlds}
                    for job in as_completed(jobs):
                        try:
                            job.result()
                        except Exception as exc:
                            errors.append(f"world {jobs[job]}: {exc}")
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


def _agree(left, right):
    if isinstance(left, dict):
        return (isinstance(right, dict) and left.keys() == right.keys()
                and all(_agree(left[k], right[k]) for k in left))
    if isinstance(left, list):
        return (isinstance(right, list) and len(left) == len(right)
                and all(_agree(a, b) for a, b in zip(left, right)))
    if B.number(left) and B.number(right):
        return abs(left - right) <= 1e-12
    return type(left) is type(right) and left == right


def _score(art, manifest, worlds=WORLDS):
    snapshot = art / "source"
    for name, info in manifest["files"].items():
        if source.sha((snapshot / name).read_bytes()) != info["sha256"]:
            raise B.OpsError("scoring source changed")
    env = dict(os.environ, JAX_PLATFORMS="cpu", JAX_ENABLE_X64="1")
    env.pop("PYTHONPATH", None)
    cmd = [sys.executable, "-B", "-m"]
    scoring = art / "scoring"
    scoring.mkdir()
    collected = str(art / "collected")
    primary = scoring / "confirm.json"
    recount = scoring / "recount.json"
    selection = ["--worlds", ",".join(map(str, worlds))]
    exits = []
    for runner, output in ((["dragnet.confirm", "score"], primary),
                           (["dragnet.confirm_recount"], recount)):
        result = subprocess.run([*cmd, *runner, collected, str(output), *selection],
                                cwd=snapshot, env=env)
        exits.append(result.returncode)
    if any(code not in (0, 2) for code in exits):
        raise B.OpsError("scoring failed")
    left, right = (B.decode(p.read_bytes())["core"] for p in (primary, recount))
    agreed = _agree(left, right)
    B.save(scoring / "agreement.json", dict(agreed=agreed, atol=1e-12, rtol=0, exit_codes=exits))
    if not agreed or any(exits):
        raise B.OpsError("invalid records or scoring disagreement")
    subprocess.run([*cmd, "dragnet.confirm_render", collected, str(primary), str(art / "figures")],
                   cwd=snapshot, env=env, check=True)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--art", type=Path, required=True)
    parser.add_argument("--approve-launch", required=True)
    parser.add_argument("--worlds", type=lambda s: tuple(map(int, s.split(","))), default=WORLDS)
    parser.add_argument("--steps", type=int, default=300_000)
    args = parser.parse_args(argv)
    study = Study(args.worlds, args.steps)
    if (study.steps <= 0 or len(set(study.worlds)) != len(study.worlds)
            or not set(study.worlds) <= set(WORLDS)):
        parser.error("expected distinct study worlds and positive steps")
    art = args.art.resolve()
    art.mkdir(mode=0o700, parents=True, exist_ok=True)
    if any(art.iterdir()):
        parser.error("expected a new or empty artifact directory")
    manifest = _package(art, args.approve_launch)
    Fleet(art, manifest, study).run()
    _score(art, manifest, study.worlds)
    B.save(art / "COMPLETE.json", dict(finished_at=int(time.time()), commit=args.approve_launch,
                                      source_tar_sha256=manifest["tarball_sha256"], **vars(study)))


if __name__ == "__main__":
    main()
