#!/usr/bin/env python3
"""Regenerate the two flow studies, frozen forecast first, then the one-step measurement.

    python -B study/replay_flow.py              # threshold_flow, then reached_flow
    python -B study/replay_flow.py reached      # one study only: threshold or reached

Run from the root of the exported snapshot with the pinned offline interpreter (the
`git` executable must be on PATH; the snapshot itself needs no Git history):

    env -u PYTHONPATH uv run --offline --no-project --python 3.14.10 \\
        --with 'jax==0.12.1' --with 'numpy==2.5.5' python -B study/replay_flow.py

For each study, in its own disposable temporary directory:
 1. The original frozen forecast and measured record (and, for reached_flow, the
    threshold_flow forecast it reads) must match SHA-256 values pinned in this file.
 2. Only the runner's inputs are copied (engine/, scripts/, the OSCILLIS genome, the study
    programs it imports, the pair_response record; for reached_flow also the authentic
    threshold_flow forecast) into a new Git repository and committed. The study's own
    forecast and outcome are absent, so the freeze cannot see either.
 3. The unmodified runner runs `--freeze`. It must exit 0, write the forecast afresh and
    change nothing else. The forecast must equal the original (rules below).
 4. The regenerated file is replaced by the original bytes and committed. The runner runs
    `--measure <that commit>`, so its own HEAD, clean-tree and frozen-blob checks run on
    real Git. It must exit 0, write only results/raw.json, and equal the original record.

Archival provenance vs recomputed science. reached_flow reads its 30 checkpoints with
`git show <archive commit>:<path>`; those historical commits are not in the replay
repository. Only those reads are served from bundled files: reversal and pulse from
study/reached_flow/inputs/<root>/ (SHA256SUMS holding the selected lines), density at its
repository path <root>/. Any other archive path is refused. Every other Git call (HEAD,
status, the frozen blob) goes to the real replay repository. The runner still checks
every file against SHA256SUMS and meta.json, and its archive table, including the
historical commit ids, must equal the original.

Comparison: every field, value and JSON type, including digests, controls, score and
gates. Excluded only after validation: timings (finite, non-negative numbers),
provenance.affinity (non-empty list of distinct non-negative integers), and Git head
metadata: the regenerated forecast's git.head must be the replay HEAD at freeze time and
the measurement's frozen_sha the replay frozen commit; in the originals they must be the
pinned historical commits. git.dirty, backend, x64, devices, Python and package versions
and the thread settings are compared. Child processes run without PYTHONPATH, XLA_FLAGS,
GIT_* or user Git config, with JAX_PLATFORMS=cpu, OMP_NUM_THREADS=1 and
OPENBLAS_NUM_THREADS=1, as recorded in the originals.

Exit 0 only if every check passes, 1 on any failure, 2 on a usage error.
"""
from __future__ import annotations

import copy
import hashlib
import importlib.util
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

THIS = Path(__file__).resolve()
ROOT = THIS.parents[1]
INPUTS = "study/reached_flow/inputs"
AT_REPO_PATH = ("density/results/modal-61-65",)  # bundled at its own repository path
GENERATED = {"frozen": "frozen/predictions.json", "raw": "results/raw.json"}
GENOME = "outputs/species/SPECIES_001_OSCILLIS_genome.json"
TIMEOUT = 3600
TF_FROZEN = "study/threshold_flow/frozen/predictions.json"
TF_FROZEN_SHA256 = "3431b95d255c99447c99f6ff3499e5a14b8bf1e55c35a34291bb6064b29aa9fd"
COMMON = ("engine", "scripts", GENOME, "study/triple_law/verify_tiles.py",
          "study/triple_response/run_fixture.py", "study/marked_l/run_fixture.py",
          "study/pair_response/results/raw.json", "study/threshold_flow/run_fixture.py")
AFFINITY = {("provenance", "affinity"): "affinity"}
FREEZE_RULES = {("wall_seconds",): "timing", ("git", "head"): "head", **AFFINITY}
STUDIES = {
    "threshold": {
        "dir": "study/threshold_flow", "runner": "study/threshold_flow/run_fixture.py",
        "routed": False, "tree": COMMON, "pinned_inputs": {},
        "frozen_sha256": TF_FROZEN_SHA256,
        "raw_sha256": "b13a2065e1123dbd17f1b551940a70ba4701193995ee6f9bc9492f2fa4146045",
        "freeze_head": "6ce81f711a7dfd5e13e2e0994fe8e6c4a5464f0c",
        "frozen_commit": "44ee794b80d0a339fe28043129a075aa40ffbec1",
        "rules": {"frozen": FREEZE_RULES,
                  "raw": {("wall_seconds",): "timing", ("measurements", "*", "wall"): "timing",
                          ("frozen_sha",): "head", **AFFINITY}}},
    "reached": {
        "dir": "study/reached_flow", "runner": "study/reached_flow/run_reached.py",
        "routed": True, "tree": COMMON + ("study/reached_flow/run_reached.py", TF_FROZEN),
        "pinned_inputs": {TF_FROZEN: TF_FROZEN_SHA256},
        "frozen_sha256": "28e93530414cf2c80e58eb969bff3afb51dd978163657d2513df8a44b5adb4cf",
        "raw_sha256": "6cbec5f9eda49eed33516c2c51099d57356166c8e855d68c274dcef2a752250e",
        "freeze_head": "6a5ab401a4c18f9f54c8d64df0c97068d4853311",
        "frozen_commit": "d986667c7f7febab3b6f973fa0a327fcb3ecc9c2",
        "rules": {"frozen": FREEZE_RULES,
                  "raw": {("timing", "wall_seconds"): "timing",
                          ("timing", "seconds_before_first_step"): "timing",
                          ("controls", "measurements", "*", "wall"): "timing",
                          ("controls", "repeat_first_X_on", "wall"): "timing",
                          ("frozen_sha",): "head", **AFFINITY}}},
}
failures: list[str] = []


def check(name: str, ok: bool, detail: str = "") -> bool:
    ok = bool(ok)
    print(("PASS " if ok else "FAIL ") + name + (f"  ({detail})" if detail and not ok else ""),
          flush=True)
    if not ok:
        failures.append(name)
    return ok


def sha_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def sha(p: Path) -> str:
    return sha_bytes(p.read_bytes())


def _no_constant(name):
    raise ValueError(f"non-finite JSON constant {name}")


def load(p: Path):
    return json.loads(p.read_text(), parse_constant=_no_constant)


# ------------------------------- comparison -------------------------------
def matches(rec, path) -> list:
    """(parent, key) pairs addressed by path; '*' spans every dict key or list index."""
    nodes = [rec]
    for i, seg in enumerate(path):
        last, nxt = i == len(path) - 1, []
        for n in nodes:
            keys = (n.keys() if isinstance(n, dict) else range(len(n)) if isinstance(n, list)
                    else ()) if seg == "*" else ([seg] if isinstance(n, dict) and seg in n else [])
            nxt += [(n, k) for k in keys] if last else [n[k] for k in keys]
        if last:
            return nxt
        nodes = nxt
    return []


def _timing(v, _):
    return type(v) in (int, float) and math.isfinite(v) and v >= 0


def _affinity(v, _):
    return (type(v) is list and bool(v) and all(type(c) is int and c >= 0 for c in v)
            and len(set(v)) == len(v))


def _head(v, head):
    return type(v) is str and re.fullmatch(r"[0-9a-f]{40}", v) is not None and v == head


VALID = {"timing": _timing, "affinity": _affinity, "head": _head}


def normalize(rec, rules, head):
    rec, problems = copy.deepcopy(rec), []
    for path, kind in rules.items():
        hits = matches(rec, path)
        if not hits:
            problems.append(f"{'/'.join(path)} missing")
        for parent, key in hits:
            if not VALID[kind](parent[key], head):
                problems.append(f"{'/'.join(path)}={parent[key]!r} is not a valid {kind}"
                                + (f" (expected {head})" if kind == "head" else ""))
            parent[key] = f"<{kind}>"
    return rec, problems


def first_diff(a, b, path="") -> str:
    if isinstance(a, dict) and isinstance(b, dict):
        for k in sorted(set(a) | set(b)):
            if k not in a or k not in b:
                return f"{path}/{k} present on one side only"
            d = first_diff(a[k], b[k], f"{path}/{k}")
            if d:
                return d
        return ""
    if isinstance(a, list) and isinstance(b, list):
        if len(a) != len(b):
            return f"{path} length {len(a)} != {len(b)}"
        for i, (x, y) in enumerate(zip(a, b)):
            d = first_diff(x, y, f"{path}[{i}]")
            if d:
                return d
        return ""
    return "" if type(a) is type(b) and a == b else f"{path}: {a!r} != {b!r}"


def same(label, fresh, orig, rules, fresh_head, orig_head) -> bool:
    a, pa = normalize(fresh, rules, fresh_head)
    b, pb = normalize(orig, rules, orig_head)
    problems = [f"regenerated {p}" for p in pa] + [f"original {p}" for p in pb]
    return check(label, not problems and not first_diff(a, b),
                 "; ".join(problems) or first_diff(a, b))


# ------------------------------- references -------------------------------
def pinned(names) -> dict:
    out = {}
    for n in names:
        s = STUDIES[n]
        out.update(s["pinned_inputs"])
        out[f"{s['dir']}/{GENERATED['frozen']}"] = s["frozen_sha256"]
        out[f"{s['dir']}/{GENERATED['raw']}"] = s["raw_sha256"]
    return out


def reference_problems(root: Path, names) -> list[str]:
    probs = []
    for rel, want in pinned(names).items():
        p = root / rel
        if not p.is_file():
            probs.append(f"{rel} missing")
        elif sha(p) != want:
            probs.append(f"{rel} sha256 {sha(p)} != pinned {want}")
    return probs


def source_hashes(root: Path, names) -> dict:
    out = {}
    for n in names:
        for rel in STUDIES[n]["tree"] + tuple(pinned([n])):
            p = root / rel
            files = sorted(p.rglob("*")) if p.is_dir() else [p]
            out.update({str(f): sha(f) for f in files if f.is_file() and "__pycache__" not in f.parts})
    return out


# ------------------------------- replay repository -------------------------------
def clean_env() -> dict:
    e = {k: v for k, v in os.environ.items()
         if not k.startswith("GIT_") and k not in ("PYTHONPATH", "XLA_FLAGS")}
    e.update(PYTHONDONTWRITEBYTECODE="1", JAX_PLATFORMS="cpu", OMP_NUM_THREADS="1",
             OPENBLAS_NUM_THREADS="1", GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")
    return e


def git(tree: Path, *args) -> str:
    return subprocess.run(["git", "-c", "user.name=flow-replay", "-c", "user.email=flow-replay@localhost",
                           *args], cwd=tree, env=clean_env(), capture_output=True, text=True,
                          check=True).stdout.strip()


def status(tree: Path) -> list[str]:
    return git(tree, "status", "--porcelain", "--untracked-files=all").splitlines()


def build_tree(root: Path, spec: dict, tree: Path) -> str:
    """Copy the runner's inputs into a new Git repository, commit, return HEAD."""
    tree.mkdir(parents=True)
    for rel in spec["tree"]:
        src, dst = root / rel, tree / rel
        if src.is_dir():
            shutil.copytree(src, dst, ignore=shutil.ignore_patterns("__pycache__"))
        else:
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(src, dst)
    for rel, want in spec["pinned_inputs"].items():
        if sha(tree / rel) != want:
            raise RuntimeError(f"{rel} is not the pinned original")
    for k in GENERATED.values():
        if (tree / spec["dir"] / k).exists():
            raise RuntimeError(f"{spec['dir']}/{k} present before the freeze")
    git(tree, "init", "-q", "-b", "replay")
    git(tree, "add", "-A")
    git(tree, "commit", "-q", "-m", "replay inputs")
    if status(tree):
        raise RuntimeError("replay repository not clean after commit")
    return git(tree, "rev-parse", "HEAD")


def commit_frozen(root: Path, spec: dict, tree: Path) -> str:
    """Put the original frozen bytes in place of the regenerated file and commit them."""
    rel = f"{spec['dir']}/{GENERATED['frozen']}"
    data = (root / rel).read_bytes()
    if sha_bytes(data) != spec["frozen_sha256"]:
        raise RuntimeError(f"{rel} is not the pinned original")
    (tree / rel).write_bytes(data)
    git(tree, "add", rel)
    git(tree, "commit", "-q", "-m", "frozen forecast (original bytes)")
    if status(tree):
        raise RuntimeError("replay repository not clean after the frozen commit")
    return git(tree, "rev-parse", "HEAD")


def produce(label: str, cmd, cwd: Path, out: Path, timeout: int = TIMEOUT):
    """Run a program that must exit 0 and write `out` afresh. Returns the record or None."""
    if not check(f"{label}: no stale output", not out.exists(), str(out)):
        return None
    try:
        r = subprocess.run(cmd, cwd=cwd, env=clean_env(), capture_output=True, text=True,
                           timeout=timeout)
    except subprocess.TimeoutExpired:
        r = subprocess.CompletedProcess(cmd, -1, "", f"timeout after {timeout}s")
    ok = check(f"{label} exit 0", r.returncode == 0,
               f"exit {r.returncode}: " + (r.stderr.strip() or r.stdout.strip())[-1200:])
    made = check(f"{label} wrote {out.name}", out.exists(), "nothing written")
    if not (ok and made):
        return None
    try:
        return load(out)
    except ValueError as e:
        check(f"{label} wrote valid JSON", False, str(e))
        return None


def runner_cmd(spec: dict, root: Path, tree: Path, args) -> list[str]:
    if spec["routed"]:
        return [sys.executable, "-B", str(THIS), "--routed-reached", str(tree), str(root), "--", *args]
    return [sys.executable, "-B", spec["runner"], *args]


def replay_study(name: str, root: Path = ROOT, spec: dict | None = None) -> None:
    spec = spec or STUDIES[name]
    print(f"== {name}", flush=True)
    with tempfile.TemporaryDirectory(prefix=f"flow-replay-{name}-") as t:
        tree = Path(t) / "repo"
        try:
            base = build_tree(root, spec, tree)
        except (OSError, RuntimeError, subprocess.CalledProcessError) as e:
            check(f"{name}: inputs committed to a clean replay repository", False, str(e))
            return
        check(f"{name}: inputs committed to a clean replay repository", True)
        out = {k: tree / spec["dir"] / v for k, v in GENERATED.items()}
        fresh = produce(f"{name}: freeze", runner_cmd(spec, root, tree, ["--freeze"]), tree,
                        out["frozen"])
        if fresh is None:
            return
        rel = f"{spec['dir']}/{GENERATED['frozen']}"
        if not check(f"{name}: freeze wrote only its forecast", status(tree) == [f"?? {rel}"],
                     str(status(tree))):
            return
        if not same(f"{name}: regenerated forecast matches", fresh,
                    load(root / rel), spec["rules"]["frozen"], base, spec["freeze_head"]):
            return
        try:
            frozen = commit_frozen(root, spec, tree)
        except (OSError, RuntimeError, subprocess.CalledProcessError) as e:
            check(f"{name}: original forecast committed", False, str(e))
            return
        raw = produce(f"{name}: measure", runner_cmd(spec, root, tree, ["--measure", frozen]),
                      tree, out["raw"])
        if raw is None:
            return
        rel = f"{spec['dir']}/{GENERATED['raw']}"
        check(f"{name}: measure wrote only its record", status(tree) == [f"?? {rel}"],
              str(status(tree)))
        same(f"{name}: measured record matches", raw, load(root / rel),
             spec["rules"]["raw"], frozen, spec["frozen_commit"])


# ------------------------------- archive routing -------------------------------
def archive_path(bundle: Path, archive, commit: str, path: str) -> Path:
    """Bundled file for one historical `git show commit:path` read of the closed list."""
    for g in archive:
        if g["commit"] != commit:
            continue
        rels = ["SHA256SUMS"] + [f"records/{s}/{n}" for s in g["seeds"]
                                 for n in ("meta.json", f"{g['X']}.npz", f"{g['Y']}.npz")]
        for rel in rels:
            if path == f"{g['root']}/{rel}":
                base = bundle if g["root"] in AT_REPO_PATH else bundle / INPUTS
                return base / g["root"] / rel
    raise LookupError(f"not a routed archive file: {commit}:{path}")


def load_runner(path: Path, name: str = "run_reached"):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def routed_runner(path: Path, bundle: Path):
    """The real reached-flow runner, with only its archive-commit reads served from bundle."""
    mod = load_runner(path)
    real, commits = mod.git_bytes, {g["commit"] for g in mod.ARCHIVE}

    def git_bytes(commit: str, p: str) -> bytes:
        if commit not in commits:
            return real(commit, p)
        f = archive_path(bundle, mod.ARCHIVE, commit, p)
        if not f.is_file():
            raise RuntimeError(f"bundled archive file missing: {f}")
        return f.read_bytes()

    mod.git_bytes = git_bytes
    return mod


# ------------------------------- command line -------------------------------
def parse(args) -> list[str] | None:
    if any(a not in STUDIES for a in args):
        return None
    return [n for n in STUDIES if n in args] or list(STUDIES)


def main(argv=None, root: Path = ROOT) -> int:
    args = sys.argv[1:] if argv is None else list(argv)
    if "-h" in args or "--help" in args:
        print(__doc__)
        return 0
    if args[:1] == ["--routed-reached"]:
        if len(args) < 4 or args[3] != "--":
            print("usage: replay_flow.py --routed-reached TREE BUNDLE -- RUNNER_ARGS...")
            return 2
        tree, bundle = Path(args[1]), Path(args[2])
        return routed_runner(tree / STUDIES["reached"]["runner"], bundle).main(args[4:])
    chosen = parse(args)
    if chosen is None:
        print(f"unknown argument(s) {args}; use any of {', '.join(STUDIES)} (default: all)")
        return 2
    probs = reference_problems(root, chosen)
    for p in probs:
        check(f"reference {p}", False)
    if not probs:
        check("pinned original references", True)
        if check("git executable on PATH", shutil.which("git") is not None):
            before = source_hashes(root, chosen)
            for name in chosen:
                replay_study(name, root)
            check("snapshot inputs and references unchanged", source_hashes(root, chosen) == before)
    print(f"{'FAILED' if failures else 'OK'}: {len(failures)} failing check(s)")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
