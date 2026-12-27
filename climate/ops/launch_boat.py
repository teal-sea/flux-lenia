"""Serial reservation and staging, followed by one detach per staged world."""
from dataclasses import dataclass
from pathlib import Path
import re
import time
import uuid

from climate.ops import boatlib as B
from climate.ops.build_source import sha

MAX_ATTEMPTS = 12  # including the first large instance
ATTEMPTED = []  # (name, seed, attempt path) for every create this process issued
REAP_POLLS = 4
REAP_WAIT = 15
MARGIN = 900
READY_STATES = ("idle", "ready", "running", "started")


def _sandbox_id(text):
    ids = set()
    for line in text.splitlines():
        obj = B.last_json(line)
        box = obj.get("sandbox", obj)
        if isinstance(box, dict) and "id" in box:
            bid = box["id"]
            if not isinstance(bid, str) or not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,127}", bid):
                return None
            ids.add(bid)
    return ids.pop() if len(ids) == 1 else None


@dataclass
class Box:
    seed: int
    bid: str
    name: str
    path: Path
    archive: int = 0
    started: bool = False
    released: bool = False
    variant: str = "climate"

    def info(self):
        if self.variant == "local" and not self.name.startswith(f"local-{self.seed}-"):
            raise B.OpsError("ownership unconfirmed")
        info = B.box_info(self.bid)
        if not info or info.get("name") != self.name:
            raise B.OpsError("ownership unconfirmed")
        return info

    def ready(self):
        info = self.info()
        # The live CLI reports a booted box with no foreground command as "idle"
        # (unseen 66-70 watch logs); creation events end in "ready".
        if str(info.get("state")).lower() not in READY_STATES:
            raise B.OpsError("host not ready")
        if (info.get("type") != "large" or info.get("vcpu") != 8
                or info.get("billingMultiplier") != B.LARGE_MULT):
            raise B.OpsError("unexpected machine specification")
        try:
            archive = int(B.timestamp(info["archiveAfter"]))
        except (KeyError, AttributeError, ValueError, TypeError, OverflowError):
            raise B.OpsError("missing archive timer") from None
        if (not MARGIN < archive - time.time() <= B.TTL_SECONDS + 180
                or self.archive and self.archive != archive):
            raise B.OpsError("invalid archive timer")
        self.archive = archive

    def teardown(self):
        result = dict(box_id=self.bid, delete_rc=None, info_after_absent=False,
                      list_after_absent=False, absence_confirmed=False)
        try:
            B.retry(self.info)
            try:
                result["delete_rc"] = B._run(["delete", "--yes", self.bid], 90).returncode
            except B.OpsError:
                pass  # response lost, still check both views

            def confirm():
                result["info_after_absent"] = B.box_info(self.bid) is None
                result["list_after_absent"] = all(b["id"] != self.bid for b in B.machines())
                if not (result["info_after_absent"] and result["list_after_absent"]):
                    raise B.OpsError("absence not confirmed")

            B.retry(confirm, attempts=4, wait=5)
            self.released = result["absence_confirmed"] = True
        except B.OpsError:
            pass
        B.save(self.path / "teardown.json", result)
        print(f"TEARDOWN seed={self.seed} absent={self.released}", flush=True)
        return result


def _cpu(box):
    output = B.exec_box(box.bid, "LC_ALL=C lscpu | grep -E '^[[:space:]]*(CPU family|Model):'; nproc")
    match = re.fullmatch(r"CPU family:\s*(\d+)\s+Model:\s*(\d+)\s+(\d+)\s*", output.strip())
    if not match:
        raise B.OpsError("hardware probe unavailable")
    return tuple(map(int, match.groups()))


def _upload(box, art, manifest):
    B.exec_box(box.bid, 'set -e; test "$HOME" = /home/user; test ! -L "$HOME/work"; '
               'mkdir -p "$HOME/work"; shopt -s nullglob dotglob; '
               'items=("$HOME"/work/*); (( ${#items[@]} == 0 ))')
    expected = []
    for name, key in (("source.tar.gz", "tarball_sha256"), ("guest_run.sh", "guest_sha256")):
        local = art / name
        remote = f"{B.WORK}/{name}"
        if sha(local.read_bytes()) != manifest[key]:
            raise B.OpsError("local upload changed")
        p = B._run(["scp", str(local), f"{box.bid}:{remote}"], timeout=240)
        if p.returncode:
            raise B.OpsError("upload failed")
        expected.append(f"{manifest[key]}  {remote}")
    out = B.retry(lambda: B.exec_box(
        box.bid, f"sha256sum {B.WORK}/source.tar.gz {B.WORK}/guest_run.sh"))
    if out.splitlines() != expected:
        raise B.OpsError("remote upload mismatch")


def _reap(seed, name, path, owned, variant):
    """After an uncertain create, delete any box that carries this attempt's unique name."""
    found = {}
    for i in range(REAP_POLLS):
        for b in B.active(B.retry(B.machines)):
            if b.get("name") == name and b["id"] not in owned:
                found[b["id"]] = b
        if found:
            break
        if i < REAP_POLLS - 1:
            time.sleep(REAP_WAIT)
    results = []
    for bid in sorted(found):
        orphan = path / f"orphan-{bid}"
        orphan.mkdir()
        results.append(Box(seed, bid, name, orphan, variant=variant).teardown())
    B.save(path / "uncertain-create.json", dict(name=name, found=sorted(found),
                                                 deleted=[r["absence_confirmed"] for r in results]))
    if not all(r["absence_confirmed"] for r in results):
        raise B.OpsError("uncertain create, orphan deletion unconfirmed")


def sweep(owned, variant):
    """Delete live boxes named by this process's creates that it never came to hold."""
    names = {name: (seed, path) for name, seed, path in ATTEMPTED}
    swept = []
    for b in B.active(B.retry(B.machines)):
        if b.get("name") in names and b["id"] not in owned:
            seed, path = names[b["name"]]
            orphan = path / f"orphan-{b['id']}"
            orphan.mkdir(exist_ok=True)
            result = Box(seed, b["id"], b["name"], orphan, variant=variant).teardown()
            swept.append(result)
            if not result["absence_confirmed"]:
                raise B.OpsError("orphan deletion unconfirmed")
    return swept


def stage(seed, art, manifest, owned):
    variant = manifest.get("variant", "climate")
    if variant not in B.ARM_ORDERS:
        raise B.OpsError("unknown variant")
    if type(seed) is not int or seed not in (*B.SEEDS, B.PROBE):
        raise B.OpsError("unknown climate world")
    world = art / f"world-{seed}"
    world.mkdir()
    for attempt in range(1, MAX_ATTEMPTS + 1):
        path = world / f"attempt-{attempt}"
        path.mkdir()
        name = f"{variant}-{seed}-{uuid.uuid4().hex[:12]}"
        boxes = B.retry(B.inventory)
        lim = B.retry(B.limits)
        gate = B.check_allowance(lim, boxes, pilot=seed == B.PROBE)
        gate["capacity"] = B.check_capacity(lim)["ok"]
        active = {b["id"]: b for b in B.active(boxes)}
        staged = [b for b in owned.values() if not b.released]
        gate["inventory"] = gate["ok"] and all(
            b.bid in active and active[b.bid].get("billingMultiplier") == B.LARGE_MULT
            and int(B.timestamp(active[b.bid]["archiveAfter"])) == b.archive for b in staged)
        # Refuse an overlapping batch of this variant, even in a different ART.
        if any(b["id"] not in owned and str(b.get("name")).startswith(f"{variant}-")
               for b in active.values()):
            gate["inventory"] = False
        B.save(path / "reservation.json", dict(gate, name=name))
        if not (gate["ok"] and gate["capacity"] and gate["inventory"]):
            raise B.OpsError("allowance or capacity refused")
        print(f"STAGE seed={seed} attempt={attempt} reserved={gate['required']:.2f}", flush=True)
        ATTEMPTED.append((name, seed, path))
        try:
            p = B._run(["new", "--type", "large", "--ttl", str(B.TTL_SECONDS), "--name", name,
                        "--no-env", "--json"], timeout=300)
        except B.OpsError:
            p = None  # the request may still have created a box
        bid = _sandbox_id(p.stdout) if p is not None else None
        if bid and (bid in owned or any(b["id"] == bid for b in boxes)):
            raise B.OpsError("creation uncertain, inspect reservation")
        if p is None or p.returncode or not bid:
            # A lost or failed reply can still leave a running box. Find it by name and delete it.
            _reap(seed, name, path, owned, variant)
            print(f"UNCERTAIN seed={seed} attempt={attempt} cleaned", flush=True)
            continue
        B.save(path / "candidate.json", dict(box_id=bid, name=name))
        box = Box(seed, bid, name, path, variant=variant)
        B.retry(box.info)
        owned[bid] = box
        B.retry(box.ready, attempts=6, wait=10)
        hardware = B.retry(lambda: _cpu(box))
        B.save(path / "hardware.json", dict(cpu=hardware, archive=box.archive))
        if hardware != (*B.FAST_CPU, 8):
            if not box.teardown()["absence_confirmed"]:
                raise B.OpsError("rejected host deletion unconfirmed")
            continue
        _upload(box, art, manifest)
        print(f"STAGED seed={seed} box={bid} cpu=26/2 cores=8", flush=True)
        return box
    raise B.OpsError("hardware attempts exhausted")


def detach(box, manifest):
    # Mark before the irreversible call. Even a timeout can mean the guest started.
    deadline = box.archive - MARGIN
    if box.started or box.released or time.time() >= deadline:
        raise B.OpsError("refusing duplicate or expired detach")
    receipt = dict(seed=box.seed, box_id=box.bid, name=box.name, archive_after_unix=box.archive,
                   study_deadline_unix=deadline, source_commit=manifest["commit"],
                   source_tar_sha256=manifest["tarball_sha256"], guest_sha256=manifest["guest_sha256"],
                   cpu_family_model=B.FAST_CPU, launched_at=int(time.time()))
    B.save(box.path.parent / "launch.json", receipt)
    command = (f"EXPECTED_TAR_SHA={manifest['tarball_sha256']} CLIMATE_SEED={box.seed} "
               f"DEADLINE_UNIX={deadline} bash {B.WORK}/guest_run.sh")
    if box.variant == "local":
        command = "OSCILLIS_VARIANT=local " + command
    box.started = True
    try:
        p = B._run(["exec", box.bid, "--detach", "--json", "--", "bash", "-lc", command])
        acknowledged = p.returncode == 0
    except B.OpsError:
        acknowledged = False
    print(f"LAUNCH seed={box.seed} box={box.bid} deadline={deadline} ack={acknowledged}", flush=True)
    B.save(box.path / "detach.json", dict(acknowledged=acknowledged))
    return acknowledged
