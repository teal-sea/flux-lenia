#!/usr/bin/env python3
"""Replay the spatial response studies from the repository root.

    python3 study/replay.py              # exact-math checks: ring, law, tiles (stdlib only)
    python3 study/replay.py law          # one group only: ring, law, tiles or engine
    python3 study/replay.py --engine     # exact-math checks plus both OSCILLIS fixtures (jax, numpy)

Every program runs in a temporary copy, so the tracked evidence in study/ is
never overwritten. Each regenerated record is compared with the tracked one.
Ignored fields: CPU and wall timings, and the `meta` block of the engine
records (host, git state, versions, wall time). Exit 0 only if every check passes.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

STUDY = Path(__file__).resolve().parent
ROOT = STUDY.parent
TIMING_KEYS = {"cpu_seconds", "cpu_s", "wall", "wall_seconds"}
failures: list[str] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    print(("PASS " if ok else "FAIL ") + name + (f"  ({detail})" if detail and not ok else ""), flush=True)
    if not ok:
        failures.append(name)


def strip(o, drop=TIMING_KEYS):
    if isinstance(o, dict):
        return {k: strip(v, drop) for k, v in o.items() if k not in drop}
    if isinstance(o, list):
        return [strip(v, drop) for v in o]
    return o


def load(p: Path):
    return json.loads(p.read_text())


def run(args, cwd, env=None, timeout=120):
    e = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    e.pop("PYTHONPATH", None)
    e.update(env or {})
    return subprocess.run([sys.executable, "-B", *args], cwd=cwd, env=e, timeout=timeout,
                          capture_output=True, text=True)


def inventory() -> dict:
    return {str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(STUDY.rglob("*")) if p.is_file() and "__pycache__" not in p.parts}


def ring(tmp: Path) -> None:
    d = tmp / "study" / "response_law"
    r = run(["test_pair_response_law.py"], d)
    check("response_law tests exit 0", r.returncode == 0, r.stdout[-300:] + r.stderr[-300:])
    r = run(["pair_response_law.py"], d)
    check("response_law enumeration exit 0", r.returncode == 0, r.stderr[-300:])
    check("response_law evidence.json matches (timings ignored)",
          strip(load(d / "evidence.json")) == strip(load(STUDY / "response_law/evidence.json")))


def law(tmp: Path) -> None:
    d = tmp / "study" / "triple_law"
    r = run(["search.py"], d)
    check("triple_law search exit 0", r.returncode == 0, r.stderr[-300:])
    check("triple_law evidence_search.json matches (timings ignored)",
          strip(load(d / "evidence_search.json")) == strip(load(STUDY / "triple_law/evidence_search.json")))
    r = run(["test_triple_law.py"], d)
    tests = load(d / "evidence_tests.json")
    check("triple_law tests exit 0", r.returncode == 0, r.stdout[-300:])
    check("triple_law evidence_tests.json matches", tests == load(STUDY / "triple_law/evidence_tests.json"))
    n = sum(1 for line in r.stdout.splitlines() if line.startswith("PASS"))
    check("triple_law 22 checks passed in stdout", n == 22, f"counted {n}")
    r = run(["verify_tiles.py", "@witness_X_2x32.txt", "@witness_Y_2x32.txt", "--json"], d)
    check("triple_law 2x32 verifier matches evidence_verifier_2x32.json",
          r.returncode == 0 and json.loads(r.stdout) == load(STUDY / "triple_law/evidence_verifier_2x32.json"))


def tiles_check(tmp: Path) -> None:
    s = tmp / "study"
    z = load(STUDY / "triple_response/results/raw.json")["triple_statistics"]
    tiles = {k: z[k + "_tile"] for k in "XY"}
    rows = ["/".join("".join(map(str, row)) for row in tiles[k]) for k in "XY"]
    r = run(["triple_law/verify_tiles.py", *rows, "--json"], s)
    check("simulator tiles checker matches verification/engine_tiles_verified.json",
          r.returncode == 0 and json.loads(r.stdout) == load(STUDY / "verification/engine_tiles_verified.json"))
    four = load(STUDY / "verification/four_site_counts.json")
    ok = True
    for name, shape in four["shapes"].items():
        for k in "XY":
            t = tiles[k]
            h, w = len(t), len(t[0])
            counts = [0] * 16
            for i in range(h):
                for j in range(w):
                    v = 0
                    for di, dj in shape["offsets"]:
                        v = 2 * v + t[(i + di) % h][(j + dj) % w]
                    counts[v] += 1
            ok &= counts == shape["counts_" + k]
        ok &= shape["equal"] == (shape["counts_X"] == shape["counts_Y"])
    check("four-cell counts match verification/four_site_counts.json", ok)


def engine(tmp: Path) -> None:
    for sub in ("engine", "scripts"):
        shutil.copytree(ROOT / sub, tmp / sub, ignore=shutil.ignore_patterns("__pycache__"))
    env = {"OPENBLAS_NUM_THREADS": "1", "OMP_NUM_THREADS": "1", "JAX_PLATFORMS": "cpu"}
    for study in ("pair_response", "triple_response"):
        r = run([f"study/{study}/run_fixture.py"], tmp, env=env, timeout=600)
        check(f"{study} fixture exit 0", r.returncode == 0, r.stderr[-500:])
        new = tmp / "study" / study / "results/raw.json"
        if new.exists():
            a = strip({k: v for k, v in load(new).items() if k != "meta"})
            b = strip({k: v for k, v in load(STUDY / study / "results/raw.json").items() if k != "meta"})
            check(f"{study} raw.json matches apart from meta and wall times", a == b)


def main() -> int:
    before = inventory()
    with tempfile.TemporaryDirectory(prefix="flux-study-replay-") as t:
        tmp = Path(t)
        shutil.copytree(STUDY, tmp / "study", ignore=shutil.ignore_patterns("__pycache__"))
        groups = {"ring": ring, "law": law, "tiles": tiles_check, "engine": engine}
        args = sys.argv[1:]
        chosen = [a for a in args if a in groups] or ["ring", "law", "tiles"]
        if "--engine" in args and "engine" not in chosen:
            chosen.append("engine")
        unknown = [a for a in args if a not in groups and a != "--engine"]
        if unknown:
            print(f"unknown argument(s): {unknown}; use ring, law, tiles, engine or --engine")
            return 2
        for g in chosen:
            print(f"== {g}", flush=True)
            groups[g](tmp)
    check("tracked study/ files unchanged", inventory() == before)
    print(f"{'FAILED' if failures else 'OK'}: {len(failures)} failing check(s)")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
