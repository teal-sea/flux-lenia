"""Freeze reviewed inputs and guest script. Use the same snapshot for scoring."""
import gzip
import hashlib
import io
import json
from pathlib import Path
import subprocess
import tarfile

OPS = Path(__file__).resolve().parent
REPO = OPS.parents[1]
SIGNAL_FILE_SHA = "200e19d610c5856c32b69926999e60837ffbd385b69ab4165b2c476972991569"
GENOME = "outputs/species/SPECIES_001_OSCILLIS_genome.json"
GENOME_SHA = "c5f81ab67ae9b646e0d21f51684a42d94e1bbe8c73a97fbdc7b68e9acaa2f3cb"


class MissingFiles(RuntimeError):
    pass


def sha(data):
    return hashlib.sha256(data).hexdigest()


def _git(*args):
    return subprocess.run(["git", "--no-optional-locks", "-C", str(REPO), *args],
                          capture_output=True, check=True, timeout=30).stdout


def clean_head(approved):
    head = _git("rev-parse", "HEAD").decode().strip()
    if approved != head or _git("status", "--porcelain", "--untracked-files=all"):
        raise ValueError("reviewed clean HEAD required")
    return head


def _snapshot(approved):
    head = clean_head(approved)
    spec = json.loads((OPS / "source-files.json").read_bytes())
    names = set(spec["required"])
    names.update(str(p.relative_to(REPO)) for p in (REPO / "climate").glob("*.py"))
    names.update(("climate/__init__.py", "climate/run.py", "climate/audit.py",
                  "climate/recount.py"))
    controls = {str(p.relative_to(REPO)) for p in OPS.iterdir()
                if p.suffix in (".py", ".json", ".sh")}
    tree = _git("ls-tree", "-r", "--name-only", "-z", head, "climate").decode().split("\0")
    names.update(p for p in tree if p.count("/") == 1 and p.endswith(".py"))
    files = {}
    for name in sorted(names | controls):
        path = REPO / name
        if not path.is_file() or path.is_symlink() or not path.resolve().is_relative_to(REPO):
            raise MissingFiles("missing regular file")
        data = _git("cat-file", "blob", f"{head}:{name}")
        if path.read_bytes() != data:
            raise ValueError("source diverges from HEAD")
        if name.endswith(".py"):
            compile(data, name, "exec")
        files[name] = data
    if sha(files["unseen/inputs.json"]) != SIGNAL_FILE_SHA:
        raise ValueError("wrong held input")
    if sha(files[GENOME]) != GENOME_SHA:
        raise ValueError("wrong species genome")
    guest = files["climate/ops/guest_run.sh"]
    subprocess.run(["bash", "-n"], input=guest, check=True, capture_output=True)
    clean_head(head)
    return {n: files[n] for n in sorted(names)}, guest


def build(art, approved, *, variant="climate"):
    files, guest = _snapshot(approved)
    manifest = dict(commit=approved, guest_sha256=sha(guest),
                    files={n: dict(bytes=len(data), sha256=sha(data)) for n, data in files.items()})
    if variant == "local":
        if not {"climate/local.py", "climate/compare.py"} <= files.keys():
            raise MissingFiles("local runner and comparison required")
        manifest["variant"] = variant
    elif variant != "climate":
        raise ValueError("unknown variant")
    raw = io.BytesIO()
    snapshot = art / "source"
    snapshot.mkdir()
    with tarfile.open(fileobj=raw, mode="w") as tf:
        for name, data in {"MANIFEST.json": json.dumps(manifest, sort_keys=True).encode(),
                           **files}.items():
            info = tarfile.TarInfo(name)
            info.size = len(data)
            tf.addfile(info, io.BytesIO(data))
            path = snapshot / name
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("xb") as f:
                f.write(data)
    blob = gzip.compress(raw.getvalue(), mtime=0)
    manifest.update(tarball_sha256=sha(blob), tarball_bytes=len(blob), file_count=len(files))
    for name, data in (("source.tar.gz", blob), ("guest_run.sh", guest),
                       ("source-manifest.json", json.dumps(manifest, indent=2).encode())):
        with (art / name).open("xb") as f:
            f.write(data)
    return manifest
