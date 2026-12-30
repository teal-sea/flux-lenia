"""Offline check of the 9 sensor-cue and body-map steering studies and the two index READMEs.

    python3 -B study/verify_arc.py

Needs Python 3 and NumPy. No JAX, network or Git history. It runs no new simulation: scores are
recomputed from saved records, and "saved blind checker" lines compare score.json with a checker
output recorded earlier. For the loop study the saved independent replay receipt is compared with
score.json, and the study's own report check is run.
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
ONE_STEP = ("cue_accuracy", "body_mirror", "donor_mirror", "scaled_donor", "donor_total")
CHECKED_EARLIER = ("live_body_map", "moved_body_map", "gradual_body_map")
LOOP = "loop_body_map"


def run(args: list[str]) -> str:
    r = subprocess.run([*PY, *args], cwd=ROOT, capture_output=True, text=True)
    if r.returncode != 0:
        raise AssertionError(f"{' '.join(args)} exited {r.returncode}\n{r.stdout}{r.stderr}")
    return r.stdout.strip()


def require(ok, what: str) -> None:
    if not ok:
        raise AssertionError(what)


def load_score(study: str) -> dict:
    return json.loads((ROOT / "study" / study / "results/score.json").read_text())


def verify_sha256sums(folder: Path) -> int:
    lines = (folder / "SHA256SUMS").read_text().splitlines()
    require(lines, f"{folder}: empty SHA256SUMS")
    for line in lines:
        want, rel = line.split()
        got = hashlib.sha256((folder / rel).read_bytes()).hexdigest()
        require(got == want, f"{folder / rel}: sha256 mismatch")
    return len(lines)


def loop_layout() -> set[str]:
    names = ["meta.json", "start.meta.json", "start.npz"]
    names += [f"{c}{e}" for c in ("home", "cw", "ccw", "food", "twin") for e in (".npz", ".run.json")]
    return {f"runs/{seed}/{n}" for seed in range(101, 111) for n in names}


def check_loop_list(folder: Path) -> None:
    listed = [line.split()[1] for line in (folder / "SHA256SUMS").read_text().splitlines()]
    require(len(listed) == len(set(listed)), f"{folder}: duplicate checksum entries")
    require(set(listed) == loop_layout() and len(listed) == 130,
            f"{folder}: checksum list is not the 130 raw files")


def typed_leaves(x, path=()):
    if isinstance(x, dict) and x:
        for k in sorted(x):
            yield from typed_leaves(x[k], (*path, k))
    elif isinstance(x, list) and x:
        for i, v in enumerate(x):
            yield from typed_leaves(v, (*path, i))
    else:
        yield path, (type(x).__name__, x)


def check_receipt(receipt: dict, score: dict) -> str:
    """Compare the saved independent replay with score.json; its own 'agrees' flag is not used."""
    seeds = list(range(101, 111))
    require(receipt["practice"] is False, "receipt: practice run")
    require(receipt["invalid_seeds"] == [] and receipt["incomplete_seeds"] == [],
            "receipt: invalid or incomplete worlds")
    worlds = receipt["worlds"]
    require([w["seed"] for w in worlds] == seeds, "receipt: missing, extra or repeated worlds")
    require([w["seed"] for w in score["worlds"]] == seeds, "score: missing, extra or repeated worlds")
    for w in worlds:
        require(w["status"] == "valid" and w["failures"] == [], f"receipt: world {w['seed']} invalid")
        require(all(c["met"] is True for c in w["controls"].values()),
                f"receipt: world {w['seed']} has a failed control")
    windows = sum(len(w["replays"]) for w in worlds)
    controls = sum(len(w["controls"]) for w in worlds)
    require((windows, controls) == (150, 140), f"receipt: {windows} windows, {controls} controls")
    mine, theirs = dict(typed_leaves(score)), dict(typed_leaves(receipt["score"]))
    differ = [p for p in mine.keys() | theirs.keys() if mine.get(p) != theirs.get(p)]
    require(not differ, f"receipt and score.json differ at {len(differ)} values, e.g. {sorted(differ, key=str)[:3]}")
    values = sum(kind not in ("list", "dict") for kind, _ in mine.values())  # empty containers aside
    require(values == 881, f"score has {values} values, indexes say 881")
    return f"10 valid worlds, {windows} short windows, {controls} controls, {values}/{values} typed values equal"


def score_check(study: str) -> str:
    base = f"study/{study}"
    args = [f"{base}/score.py"]
    if study not in ONE_STEP:
        args += ["--runs", f"{base}/results/runs", "--out", f"{base}/results/score.json"]
    return run([*args, "--check"]).splitlines()[-1]


def core_figures() -> dict[str, list[str]]:
    """Text each index must contain, built from the saved scores."""
    c, b, dm, sd, dt = (load_score(s) for s in ONE_STEP)
    live, moved, grad = (load_score(s) for s in CHECKED_EARLIER)
    loop = load_score(LOOP)

    n = [s["primary"]["count"] for s in (c, b, dm, sd)]
    require(dt["primary"]["targets"]["count"] == 1, "donor_total: unexpected count of returned failures")
    require(grad["primary"]["verdict"] == "fail" and loop["primary"]["verdict"] == "fail",
            "a verdict the indexes call missed is not 'fail'")

    g = loop["primary"]["by_group"]
    t = loop["loop_totals"]
    end_hits = sum(int(w["loops"][d]["waypoints"]["end"]["hit"])
                   for w in loop["worlds"] for d in ("cw", "ccw"))
    loop_primary = f"`{loop['primary']['count']}/10`"
    groups = [f"`{g['batch_a']}/5`", f"`{g['batch_b']}/5`"]
    tours = f"`{t['completes_loop']}/{t['total_loops']}`"
    hits = f"`{t['waypoints_hit']}/{t['total_waypoints']}`"
    error = f"`{loop['aggregates']['median_final_pos_error_cells']:.2f}` cells"
    both_fed = f"`{loop['loops_and_feeds']['count']}/10`"
    stands = f"`{loop['home_stands_in']['count']}/10`"

    shared = [
        f"`{n[0]}/15`",
        f"`{n[1]}/15`",
        f"`{live['primary']['count']}/15`",
        f"`{live['frozen']['count']}/15`",
        f"`{moved['primary']['count']}/10`",
        f"`{moved['direction_totals']['follows']}/40`",
        f"`{moved['steers_and_feeds']['count']}/10`",
        f"`{grad['follows']['count']}/10`",
        f"`{grad['direction_totals']['follows']}/40`",
        f"`{grad['primary']['count']}/10`",
        loop_primary, *groups, tours, hits, error, both_fed, stands,
    ]
    return {
        "README.md": shared + [f"`{sd['primary']['count']}/15`",
                               f"| `{end_hits}/{t['total_loops']}` tours |"],
        "study/README.md": shared + [f"`{dm['primary']['count']}/15`", f"`{sd['primary']['count']}/15`",
                                     f"all `{end_hits}` tours matched the home pattern"],
    }


def check_figures(doc_root: Path) -> int:
    total = 0
    for name, wanted in core_figures().items():
        txt = (doc_root / name).read_text()
        for phrase in wanted:
            require(phrase in txt, f"{name}: saved scores give {phrase!r}, not found in the text")
        total += len(wanted)
    return total + check_loop_rows(doc_root)


def check_loop_rows(doc_root: Path) -> int:
    """Tie each loop count to its own row, so the same number elsewhere cannot satisfy it."""
    s = load_score(LOOP)
    t, g = s["loop_totals"], s["primary"]["by_group"]
    hits = [w["loops"][d]["waypoints"]["end"]["hit"] for w in s["worlds"] for d in ("cw", "ccw")]
    primary = f"`{s['primary']['count']}/10`"
    split = f"`{g['batch_a']}/5`", f"`{g['batch_b']}/5`"
    tours = f"`{t['completes_loop']}/{t['total_loops']}`"
    ways = f"`{t['waypoints_hit']}/{t['total_waypoints']}`"
    error = f"`{s['aggregates']['median_final_pos_error_cells']:.2f}` cells"
    fed, anchor, stands = (f"`{s[k]['count']}/10`" for k in ("loops_and_feeds", "c1_anchor", "home_stands_in"))
    rows = {
        "README.md": {
            "- **New: round a square": [f"completed in {primary} worlds ({split[0]} and {split[1]} by group)"],
            "| Square loop on": [f"**missed ({primary} worlds;"],
            "| Both directions completed": [f"| **{primary}** worlds ({split[0]}, {split[1]}): missed |"],
            "| Single tours completed": [f"| {tours} / {ways} |"],
            "| Final body pattern": [f"| `{sum(hits)}/{len(hits)}` tours |"],
            "| Both loops completed": [f"| {fed} worlds |"],
            "| Unmoved map held": [f"| {anchor} / {stands} worlds |"],
            "The final pattern hit": [f"offset was {error}"],
        },
        "study/README.md": {
            "| [`loop_body_map`]": [f"both directions in {primary} worlds: {split[0]}, {split[1]};"],
            "- **Square loop on": [f"{tours} tours completed and {ways} waypoints", f"all `{sum(hits)}` tours matched",
                                   f"offset {error}", f"In {fed} worlds both loops",
                                   f"held the body in {anchor} and stood in for real sensing in {stands}"],
        },
    }
    total = 0
    for name, wanted in rows.items():
        lines = (doc_root / name).read_text().splitlines()
        for start, phrases in wanted.items():
            found = [x for x in lines if x.startswith(start)]
            require(len(found) == 1, f"{name}: expected one line starting {start!r}, found {len(found)}")
            for phrase in phrases:
                require(phrase in found[0], f"{name}: line {start!r} should say {phrase!r}")
                total += 1
    return total


def tracked_paths() -> set[str]:
    """Paths in HEAD, so a sparse checkout can resolve unmaterialized links. Empty without Git."""
    git = ["git", "-c", "core.packedGitWindowSize=16m", "-c", "core.packedGitLimit=64m"]
    try:
        top = subprocess.run([*git, "rev-parse", "--show-toplevel"], cwd=ROOT,
                             capture_output=True, text=True)
        # An extracted archive may sit inside some other repository: ignore that one.
        if top.returncode != 0 or Path(top.stdout.strip()).resolve() != ROOT:
            return set()
        r = subprocess.run([*git, "ls-tree", "-r", "--name-only", "HEAD"], cwd=ROOT,
                           capture_output=True, text=True)
    except FileNotFoundError:
        return set()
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
    require("\u2014" not in txt and "\u2013" not in txt, f"{md_path}: contains em/en dash")
    root = md_path.parent if md_path.parent.name != "study" else md_path.parent.parent
    checked = 0
    for target in re.findall(r"\[[^\]]+\]\(([^)]+)\)", txt):
        if target.startswith(("http://", "https://", "#")):
            continue
        resolved = (md_path.parent / target.split("#", 1)[0]).resolve()
        try:
            repo_rel = resolved.relative_to(root.resolve()).as_posix()
        except ValueError:
            raise AssertionError(f"{md_path}: link escapes repo: {target}")
        require(resolved.exists() or repo_rel in git_paths,
                f"{md_path}: broken relative link {target} -> {repo_rel}")
        checked += 1
    return checked


def main() -> int:
    print(f"[ok] hero figure: {run(['scripts/make_readme_hero.py', '--check'])}")

    for st in ONE_STEP:
        print(f"[ok] {st}: rescored from saved observations | {score_check(st)}")

    for st in CHECKED_EARLIER:
        n_files = verify_sha256sums(ROOT / "study" / st / "results")
        s1 = score_check(st)
        s2 = run([f"study/{st}/verification/compare_scores.py",
                  f"study/{st}/results/score.json", f"study/{st}/verification/independent-check.json"])
        s3 = run([f"study/{st}/verification/check_report.py"])
        print(f"[ok] {st}: {n_files} files hashed | {s1} | {s3.splitlines()[-1]}")
        print(f"     saved blind checker vs score (no new replay): {s2.splitlines()[-1]}")
    saved = json.loads((ROOT / "study/moved_body_map/verification/independent-check.json").read_text())
    invalid = [w["seed"] for w in saved["recomputed_score"]["worlds"] if not w["valid"]]
    require(invalid == [56], f"moved_body_map: saved checker invalid seeds are {invalid}, indexes say 56")
    print("     moved_body_map world 56 is invalid in the blind checker: 9 worlds confirmed, 1 unknown")

    base = ROOT / "study" / LOOP
    check_loop_list(base / "results")
    n_files = verify_sha256sums(base / "results")
    print(f"[ok] {LOOP}: {n_files} files hashed | {score_check(LOOP)}")
    receipt = json.loads((base / "verification/independent-check.json").read_text())
    print(f"     saved independent replay vs score (not replayed now): {check_receipt(receipt, load_score(LOOP))}")
    report = run([f"study/{LOOP}/verification/check_report.py"])
    print(f"     report check: {report.splitlines()[-1] if report else 'exit 0'}")

    print(f"[ok] {check_figures(ROOT)} core figures in the two indexes agree with saved scores "
          "(presence of each figure, not every sentence)")

    git_paths = tracked_paths()
    n_root = check_markdown_doc(ROOT / "README.md", git_paths)
    n_study = check_markdown_doc(ROOT / "study/README.md", git_paths)
    print(f"[ok] README.md ({n_root} links) and study/README.md ({n_study} links): "
          "no em/en dashes, relative link targets exist (anchors and web links not checked)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
