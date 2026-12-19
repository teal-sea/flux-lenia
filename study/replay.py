#!/usr/bin/env python3
"""Replay the spatial response studies from the repository root.

    python3 study/replay.py              # exact-math checks: ring, law, tiles (stdlib only)
    python3 study/replay.py law          # one group only: ring, law, tiles or engine
    python3 study/replay.py --engine     # exact-math checks plus all three OSCILLIS fixtures
    python3 study/replay.py engine       # only the fixtures: pair_response, triple_response, marked_l

The engine group needs jax and numpy; see the fixture docstrings for the pinned
offline command. Every program runs in a temporary copy of study/, so the
tracked evidence is never overwritten. Before anything runs, every record the
programs generate is deleted from that copy, so a check passes only if the
program really wrote its record again. A missing or failed regeneration is a
FAIL, never a skipped comparison. Each regenerated record is compared with the
tracked one. Ignored fields: CPU and wall timings and, in the engine records,
the `meta` block except `backend` and `x64` (host, CPU affinity, git state,
versions and wall time). Measurement digests are compared exactly. The
marked_l fixture runs its tests and `--check` against its frozen selection
first, with the tracked triple_response record as its frozen prior input.
Exit 0 only if every check passes, 2 on a usage error.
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
META_KEPT = ("backend", "x64")
GENOME = "outputs/species/SPECIES_001_OSCILLIS_genome.json"
ENGINE_STUDIES = ("pair_response", "triple_response", "marked_l")
# Every record a replayed program writes, relative to the repository root.
GENERATED = (
    "study/response_law/evidence.json",
    "study/triple_law/evidence_search.json",
    "study/triple_law/evidence_tests.json",
    *(f"study/{s}/results/raw.json" for s in ENGINE_STUDIES),
)
# The four-cell shapes of verification/four_site_counts.json, (row, col) offsets.
FOUR_SITE_SHAPES = {
    "L": [[0, 0], [0, 1], [0, 2], [1, 0]],
    "horizontal": [[0, 0], [0, 1], [0, 2], [0, 3]],
    "vertical": [[0, 0], [1, 0], [2, 0], [3, 0]],
    "square": [[0, 0], [0, 1], [1, 0], [1, 1]],
}
MOTIFS = {"hline4": FOUR_SITE_SHAPES["horizontal"], "vline4": FOUR_SITE_SHAPES["vertical"],
          "square2x2": FOUR_SITE_SHAPES["square"]}
INDEPENDENT_KEYS = ("triple_offset_pairs_checked", "triple_bins_checked", "triple_mismatches",
                    "triples_equal", "pairs_equal", "congruences", "noncongruent")
failures: list[str] = []


def check(name: str, ok: bool, detail: str = "") -> bool:
    ok = bool(ok)
    print(("PASS " if ok else "FAIL ") + name + (f"  ({detail})" if detail and not ok else ""), flush=True)
    if not ok:
        failures.append(name)
    return ok


def strip(o, drop=TIMING_KEYS):
    if isinstance(o, dict):
        return {k: strip(v, drop) for k, v in o.items() if k not in drop}
    if isinstance(o, list):
        return [strip(v, drop) for v in o]
    return o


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
    return "" if a == b and type(a) is type(b) else f"{path}: {a!r} != {b!r}"


def load(p: Path):
    return json.loads(p.read_text())


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def run(args, cwd, env=None, timeout=120):
    e = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    e.pop("PYTHONPATH", None)
    e.update(env or {})
    try:
        return subprocess.run([sys.executable, "-B", *args], cwd=cwd, env=e, timeout=timeout,
                              capture_output=True, text=True)
    except subprocess.TimeoutExpired as exc:
        return subprocess.CompletedProcess(exc.cmd, -1, "", f"timeout after {timeout}s")


def produce(label: str, args, cwd: Path, out: Path, env=None, timeout=120):
    """Run a program that must write `out` afresh. Returns the new record or None."""
    if not check(f"{label}: no stale record before run", not out.exists(), str(out.name)):
        return None
    r = run(args, cwd, env=env, timeout=timeout)
    ok = check(f"{label} exit 0", r.returncode == 0, f"exit {r.returncode}: " + r.stderr[-500:])
    made = check(f"{label} wrote {out.name}", out.exists(), "no record written")
    return load(out) if ok and made else None


def compare(label: str, new, old, ignore_meta: bool = False) -> bool:
    if new is None:
        return check(label, False, "record not regenerated")
    if ignore_meta:
        nm, om = new.get("meta", {}), old.get("meta", {})
        new = dict(new, meta={k: nm.get(k) for k in META_KEPT})
        old = dict(old, meta={k: om.get(k) for k in META_KEPT})
    a, b = strip(new), strip(old)
    return check(label, a == b, first_diff(a, b))


def inventory() -> dict:
    files = [p for p in sorted(STUDY.rglob("*")) if p.is_file() and "__pycache__" not in p.parts]
    files.append(ROOT / GENOME)
    return {str(p.relative_to(ROOT)): sha(p) for p in files if p.exists()}


def prepare(tmp: Path) -> None:
    """Copy study/ into tmp and delete every generated record from the copy."""
    shutil.copytree(STUDY, tmp / "study", ignore=shutil.ignore_patterns("__pycache__"))
    for rel in GENERATED:
        (tmp / rel).unlink(missing_ok=True)


def ring(tmp: Path) -> None:
    d = tmp / "study" / "response_law"
    r = run(["test_pair_response_law.py"], d)
    check("response_law tests exit 0", r.returncode == 0, r.stdout[-300:] + r.stderr[-300:])
    new = produce("response_law enumeration", ["pair_response_law.py"], d, d / "evidence.json")
    compare("response_law evidence.json matches (timings ignored)", new,
            load(STUDY / "response_law/evidence.json"))


def law(tmp: Path) -> None:
    d = tmp / "study" / "triple_law"
    new = produce("triple_law search", ["search.py"], d, d / "evidence_search.json")
    compare("triple_law evidence_search.json matches (timings ignored)", new,
            load(STUDY / "triple_law/evidence_search.json"))
    out = d / "evidence_tests.json"
    check("triple_law tests: no stale record before run", not out.exists())
    r = run(["test_triple_law.py"], d)
    check("triple_law tests exit 0", r.returncode == 0, r.stdout[-300:] + r.stderr[-300:])
    n = sum(1 for line in r.stdout.splitlines() if line.startswith("PASS"))
    check("triple_law 22 checks passed in stdout", n == 22, f"counted {n}")
    compare("triple_law evidence_tests.json matches", load(out) if out.exists() else None,
            load(STUDY / "triple_law/evidence_tests.json"))
    r = run(["verify_tiles.py", "@witness_X_2x32.txt", "@witness_Y_2x32.txt", "--json"], d)
    check("triple_law 2x32 verifier exit 0", r.returncode == 0, r.stderr[-300:])
    try:
        rep = json.loads(r.stdout)
    except ValueError:
        rep = None
    compare("triple_law 2x32 verifier matches evidence_verifier_2x32.json", rep,
            load(STUDY / "triple_law/evidence_verifier_2x32.json"))


def window_codes(t, offsets) -> list[int]:
    """16-bin histogram of the 4-cell pattern at `offsets`, cyclic on the tile."""
    h, w = len(t), len(t[0])
    counts = [0] * 16
    for i in range(h):
        for j in range(w):
            v = 0
            for di, dj in offsets:
                v = 2 * v + t[(i + di) % h][(j + dj) % w]
            counts[v] += 1
    return counts


def rows_arg(t) -> str:
    return "/".join("".join(map(str, row)) for row in t)


def four_site_ok(four: dict, tiles: dict) -> tuple[bool, str]:
    shapes = four.get("shapes", {})
    if set(shapes) != set(FOUR_SITE_SHAPES):
        return False, f"shape inventory {sorted(shapes)} != {sorted(FOUR_SITE_SHAPES)}"
    for name, shape in shapes.items():
        if shape.get("offsets") != FOUR_SITE_SHAPES[name]:
            return False, f"{name} offsets {shape.get('offsets')}"
        for k in "XY":
            got = window_codes(tiles[k], shape["offsets"])
            if got != shape.get("counts_" + k):
                return False, f"{name} counts_{k} {shape.get('counts_' + k)} != {got}"
        if shape.get("equal") is not (shape["counts_X"] == shape["counts_Y"]):
            return False, f"{name} equal flag"
    l1111 = (shapes["L"]["counts_X"][15], shapes["L"]["counts_Y"][15])
    if l1111 != (66, 71):
        return False, f"marked L 1111 counts {l1111} != (66, 71)"
    return True, ""


def marked_l_ok(frozen: dict, prior: dict) -> tuple[bool, str]:
    """Pure-Python check of the frozen marked-L selection and its predictions."""
    lshape = FOUR_SITE_SHAPES["L"]
    if frozen.get("L_shape") != lshape:
        return False, f"L_shape {frozen.get('L_shape')}"
    rx, ry = prior["response"]["RX"], prior["response"]["RY"]
    slope = (ry - rx) / 5
    fr = frozen.get("fitted_rule", {})
    if (fr.get("RX_prior"), fr.get("RY_prior"), fr.get("dL_prior"), fr.get("slope_frac_per_L")) \
            != (rx, ry, 5, slope):
        return False, "fitted_rule differs from the tracked triple_response record"
    pairs = frozen.get("pairs", [])
    roles = [d.get("role") for d in pairs]
    if roles != ["primary", "panel1", "panel2", "panel3", "panel4"]:
        return False, f"roles {roles}"
    for d in pairs:
        lx = window_codes(d["X_tile"], lshape)[15]
        ly = window_codes(d["Y_tile"], lshape)[15]
        if (lx, ly, ly - lx) != (d["L_X"], d["L_Y"], d["dL"]):
            return False, f"{d['role']} L counts ({lx}, {ly}) != ({d['L_X']}, {d['L_Y']})"
        for k, cells in MOTIFS.items():
            for side in "XY":
                if window_codes(d[f"{side}_tile"], cells) != d[f"motifs_{side}"][k]:
                    return False, f"{d['role']} motifs_{side} {k}"
        if d["predicted_dR_fitted"] != slope * d["dL"] or d["predicted_dR_zero"] != 0.0:
            return False, f"{d['role']} prediction"
    if pairs[0]["dL"] != 0 or any(d["dL"] == 0 for d in pairs[1:]):
        return False, "primary must have dL == 0 and every panel pair dL != 0"
    if frozen.get("primary_kind") == "primary_full" and any(
            pairs[0]["motifs_X"][k] != pairs[0]["motifs_Y"][k] for k in MOTIFS):
        return False, "primary_full but line and square motifs differ"
    return True, ""


def tiles_check(tmp: Path) -> None:
    s = tmp / "study"
    prior = load(STUDY / "triple_response/results/raw.json")
    z = prior["triple_statistics"]
    tiles = {k: z[k + "_tile"] for k in "XY"}
    r = run(["triple_law/verify_tiles.py", rows_arg(tiles["X"]), rows_arg(tiles["Y"]), "--json"], s)
    check("simulator tiles checker matches verification/engine_tiles_verified.json",
          r.returncode == 0 and json.loads(r.stdout) == load(STUDY / "verification/engine_tiles_verified.json"),
          r.stderr[-300:])
    ok, why = four_site_ok(load(STUDY / "verification/four_site_counts.json"), tiles)
    check("four-cell counts match verification/four_site_counts.json (all four shapes)", ok, why)
    frozen = load(STUDY / "marked_l/frozen/selection.json")
    ok, why = marked_l_ok(frozen, prior)
    check("marked_l frozen selection: L counts, motifs and predictions recomputed", ok, why)
    p = frozen["pairs"][0]
    r = run(["triple_law/verify_tiles.py", rows_arg(p["X_tile"]), rows_arg(p["Y_tile"]), "--json"], s)
    try:
        rep = json.loads(r.stdout)
        rep = {k: rep[k] for k in INDEPENDENT_KEYS}
    except (ValueError, KeyError):
        rep = None
    ind = frozen["independent_verify_tiles_primary"]
    check("marked_l primary pair independently verified (triples equal, noncongruent)",
          r.returncode == 0 and rep == ind and ind["triples_equal"] and ind["noncongruent"],
          f"exit {r.returncode}: {rep}")


def engine_inputs(tmp: Path) -> bool:
    for sub in ("engine", "scripts"):
        shutil.copytree(ROOT / sub, tmp / sub, ignore=shutil.ignore_patterns("__pycache__"))
    src, dst = ROOT / GENOME, tmp / GENOME
    if not check(f"{GENOME} present", src.exists()):
        return False
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dst)
    return check(f"{GENOME} copied unchanged", sha(dst) == sha(src))


def engine(tmp: Path) -> None:
    env = {"OPENBLAS_NUM_THREADS": "1", "OMP_NUM_THREADS": "1", "JAX_PLATFORMS": "cpu"}
    engine_inputs(tmp)
    s = tmp / "study"
    for study in ("pair_response", "triple_response"):
        new = produce(f"{study} fixture", [f"study/{study}/run_fixture.py"], tmp,
                      s / study / "results/raw.json", env=env, timeout=600)
        compare(f"{study} raw.json matches (meta and wall times ignored, digests exact)",
                new, load(STUDY / study / "results/raw.json"), ignore_meta=True)
    # marked_l: frozen inputs are the selection and the tracked prior record.
    prior = s / "triple_response/results/raw.json"
    prior.unlink(missing_ok=True)
    shutil.copy2(STUDY / "triple_response/results/raw.json", prior)
    sel = s / "marked_l/frozen/selection.json"
    before = sha(sel)
    test = s / "marked_l/test_marked_l.py"
    want = {ln.split("(")[0][4:] for ln in test.read_text().splitlines() if ln.startswith("def test_")}
    r = run(["study/marked_l/test_marked_l.py"], tmp, env=env, timeout=600)
    got = {ln[5:].strip() for ln in r.stdout.splitlines() if ln.startswith("PASS test_")}
    check(f"marked_l tests exit 0, all {len(want)} passed", r.returncode == 0 and bool(want) and got == want,
          f"exit {r.returncode}, passed {sorted(got)}: " + r.stderr[-500:])
    r = run(["study/marked_l/run_fixture.py", "--check"], tmp, env=env, timeout=600)
    check("marked_l --check reproduces the frozen selection",
          r.returncode == 0 and "frozen selection reproduced: True" in r.stdout,
          r.stdout[-300:] + r.stderr[-500:])
    check("marked_l frozen inputs unchanged",
          sha(sel) == before == sha(STUDY / "marked_l/frozen/selection.json")
          and sha(prior) == sha(STUDY / "triple_response/results/raw.json"))
    new = produce("marked_l fixture", ["study/marked_l/run_fixture.py"], tmp,
                  s / "marked_l/results/raw.json", env=env, timeout=600)
    compare("marked_l raw.json matches (meta and wall times ignored, digests exact)",
            new, load(STUDY / "marked_l/results/raw.json"), ignore_meta=True)


GROUPS = {"ring": ring, "law": law, "tiles": tiles_check, "engine": engine}


def parse(args) -> list[str] | None:
    unknown = [a for a in args if a not in GROUPS and a != "--engine"]
    if unknown:
        print(f"unknown argument(s): {unknown}; use ring, law, tiles, engine or --engine")
        return None
    chosen = [g for g in GROUPS if g in args] or ["ring", "law", "tiles"]
    if "--engine" in args and "engine" not in chosen:
        chosen.append("engine")
    return chosen


def main(argv=None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if "-h" in args or "--help" in args:
        print(__doc__)
        return 0
    chosen = parse(args)
    if chosen is None:
        return 2
    before = inventory()
    with tempfile.TemporaryDirectory(prefix="flux-study-replay-") as t:
        tmp = Path(t)
        prepare(tmp)
        for g in chosen:
            print(f"== {g}", flush=True)
            GROUPS[g](tmp)
    check("tracked study/ files and genome unchanged", inventory() == before)
    print(f"{'FAILED' if failures else 'OK'}: {len(failures)} failing check(s)")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
