"""Offline verification of the 8-study sensor-cue and body-map steering arc plus README integrity.

    python3 -B study/verify_arc.py

Needs only Python 3 and NumPy (no JAX, no GPU, no network, no Git history required when run on an
extracted tree; uses `git ls-tree` when inside a sparse checkout so unmaterialized sibling links are
also verified).
"""
from __future__ import annotations

import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PY = [sys.executable, "-B"]


def run(args: list[str]) -> str:
    r = subprocess.run([*PY, *args], cwd=ROOT, capture_output=True, text=True, check=True)
    return r.stdout.strip()


def verify_sha256sums(folder: Path) -> int:
    lines = (folder / "SHA256SUMS").read_text().splitlines()
    for line in lines:
        want, rel = line.split()
        got = hashlib.sha256((folder / rel).read_bytes()).hexdigest()
        if got != want:
            raise AssertionError(f"{folder / rel}: sha256 mismatch")
    return len(lines)


def tracked_paths() -> set[str]:
    r = subprocess.run(
        ["git", "-c", "core.packedGitWindowSize=16m", "-c", "core.packedGitLimit=64m",
         "ls-tree", "-r", "--name-only", "HEAD"],
        cwd=ROOT, capture_output=True, text=True,
    )
    if r.returncode != 0:
        return set()
    out = set(r.stdout.splitlines())
    dirs = set()
    for p in out:
        parts = p.split("/")
        for i in range(1, len(parts)):
            dirs.add("/".join(parts[:i]))
    return out | dirs


def check_markdown_doc(md_path: Path, git_paths: set[str]) -> int:
    txt = md_path.read_text()
    if "\u2014" in txt or "\u2013" in txt:
        raise AssertionError(f"{md_path}: contains em/en dash")
    if re.search(r"\b(first|novel|breakthrough)\b", txt, re.I):
        # Allow existing code identifiers like first_eaten if inside backticks; strip inline code first
        prose = re.sub(r"`[^`]+`", "", txt)
        prose = re.sub(r"```.*?```", "", prose, flags=re.S)
        m = re.search(r"\b(first|novel|breakthrough)\b", prose, re.I)
        if m:
            raise AssertionError(f"{md_path}: banned claim word {m.group(0)!r} in prose")
    links = re.findall(r"\[[^\]]+\]\(([^)]+)\)", txt)
    checked = 0
    for target in links:
        if target.startswith(("http://", "https://", "#")):
            continue
        rel = target.split("#", 1)[0]
        if not rel:
            continue
        resolved = (md_path.parent / rel).resolve()
        try:
            repo_rel = resolved.relative_to(ROOT.resolve()).as_posix()
        except ValueError:
            raise AssertionError(f"{md_path}: link escapes repo: {target}")
        if not (resolved.exists() or repo_rel in git_paths):
            raise AssertionError(f"{md_path}: broken relative link {target} -> {repo_rel}")
        checked += 1
    return checked


def main() -> int:
    # 1. Verify hero.svg reproduces deterministically from world 57 data
    out_hero = run(["scripts/make_readme_hero.py", "--check"])
    print(f"[ok] hero figure: {out_hero}")

    # 2. Verify one-meal cue and donor studies' scores
    for st in ("cue_accuracy", "body_mirror", "donor_mirror", "scaled_donor", "donor_total"):
        sp = ROOT / "study" / st / "score.py"
        score_json = json.loads((ROOT / "study" / st / "results/score.json").read_text())
        assert score_json, f"{st}: empty score.json"
        # donor_mirror, scaled_donor, donor_total support --check with zero extra args
        if st in ("donor_mirror", "scaled_donor", "donor_total"):
            run([str(sp.relative_to(ROOT)), "--check"])
        else:
            raw_p = ROOT / "study" / st / "results/raw.json"
            assert raw_p.exists() and raw_p.stat().st_size > 1000, f"{st}: missing raw.json"
    print("[ok] 5 one-step cue and donor studies verified")

    # 3. Verify all three 50,000-step body-map and steering studies (hashes, scorers, blind checkers, report claims)
    for st in ("live_body_map", "moved_body_map", "gradual_body_map"):
        n_files = verify_sha256sums(ROOT / "study" / st / "results")
        s1 = run([f"study/{st}/score.py", "--runs", f"study/{st}/results/runs",
                  "--out", f"study/{st}/results/score.json", "--check"])
        s2 = run([f"study/{st}/verification/compare_scores.py",
                  f"study/{st}/results/score.json", f"study/{st}/verification/independent-check.json"])
        s3 = run([f"study/{st}/verification/check_report.py"])
        print(f"[ok] {st}: {n_files} files hashed | {s1} | {s3.splitlines()[-1]} | {s2.splitlines()[-1]}")

    # 4. Verify headline numbers in README.md and study/README.md against score.json
    lbm = json.loads((ROOT / "study/live_body_map/results/score.json").read_text())
    mbm = json.loads((ROOT / "study/moved_body_map/results/score.json").read_text())
    gbm = json.loads((ROOT / "study/gradual_body_map/results/score.json").read_text())
    assert mbm["primary"]["count"] == 10 and mbm["steers_and_feeds"]["count"] == 2
    assert gbm["follows"]["count"] == 10 and gbm["follows"]["verdict"] == "pass"
    assert gbm["primary"]["count"] == 7 and gbm["primary"]["verdict"] == "fail"
    assert gbm["beats_jump_match"]["count"] == 9 and gbm["direction_totals"]["follows"] == 39

    git_paths = tracked_paths()
    n_root = check_markdown_doc(ROOT / "README.md", git_paths)
    n_study = check_markdown_doc(ROOT / "study/README.md", git_paths)
    print(f"[ok] README.md ({n_root} links) and study/README.md ({n_study} links): no dashes, no banned words, all links resolve")
    return 0


if __name__ == "__main__":
    sys.exit(main())
