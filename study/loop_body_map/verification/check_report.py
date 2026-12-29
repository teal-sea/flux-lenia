"""Check the numbers and verdicts stated in README.md, REPORT.md and verification/README.md.

    python -B study/loop_body_map/verification/check_report.py

Standard library only. Reads results/score.json, results/explore.txt, verification/independent-check.json,
the calibration files, the guest logs and the frozen manifest. Every claim below is built from those
files and must appear word for word (line breaks and runs of spaces aside) in the document named.
It replays nothing and does not read the raw arrays. Exits 1 on any mismatch.
"""
from __future__ import annotations

import hashlib
import json
import math
import re
import statistics
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
STUDY = HERE.parent
ROOT = STUDY.parent.parent
SEEDS = list(range(101, 111))
LOOPS = ("cw", "ccw")
TAGS = ("w1", "w2", "w3", "end")

failures: list = []
passed = 0


def check(ok, what) -> None:
    global passed
    if ok:
        passed += 1
    else:
        failures.append(what)


def same(a, b) -> bool:
    """Recursive equality in which types must match too: 1, 1.0 and True are all different."""
    if type(a) is not type(b):
        return False
    if isinstance(a, dict):
        return a.keys() == b.keys() and all(same(a[k], b[k]) for k in a)
    if isinstance(a, list):
        return len(a) == len(b) and all(map(same, a, b))
    return a == b


def leaves(x) -> int:
    if isinstance(x, dict):
        return sum(map(leaves, x.values()))
    return sum(map(leaves, x)) if isinstance(x, list) else 1


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def squash(text: str) -> str:
    return " ".join(text.split())


def grab(text: str, pattern: str) -> tuple:
    """The groups of the one match of a pattern in explore.txt."""
    found = re.findall(pattern, text, re.M)
    if len(found) != 1:
        raise SystemExit(f"explore.txt: {len(found)} matches for {pattern!r}")
    return found[0] if isinstance(found[0], tuple) else (found[0],)


score = json.loads(read(STUDY / "results" / "score.json"))
ind = json.loads(read(HERE / "independent-check.json"))
ex = read(STUDY / "results" / "explore.txt")
worlds = {w["seed"]: w for w in score["worlds"]}

# ---- the frozen score, recounted from its own world entries
check(sorted(worlds) == SEEDS and score["world_count"] == 10 and score["complete"] is True
      and score["practice"] is False, "score: ten complete non-practice worlds")
check(same(score["invalid_seeds"], []) and same(score["incomplete_seeds"], []), "score: invalid and incomplete lists empty")
RULES = {"primary": "both_complete_loop", "loops_and_feeds": "both_loop_and_feed",
         "home_stands_in": "home_stands_in", "c1_anchor": "c1_pass"}
for name, key in RULES.items():
    r = score[name]
    a, b = (sum(worlds[s][key] for s in SEEDS[i:i + 5]) for i in (0, 5))
    check(r["by_group"] == {"batch_a": a, "batch_b": b} and r["count"] == a + b and r["total"] == 10
          and r["needed"] == {"total": 8, "per_group": 3}
          and r["verdict"] == ("pass" if a + b >= 8 and min(a, b) >= 3 else "fail"), f"score: {name} recount")
for s, w in worlds.items():
    near = w["home_vs_food_ratio"] <= 1.05
    check(w["home_within_5pct_of_food"] == near and w["home_stands_in"] == (w["c1_pass"] and near),
          f"score {s}: stands in = anchor and one-sided 5%")
    for c in LOOPS:
        q = w["loops"][c]
        check(q["completes_loop"] == all(q["waypoints"][t]["hit"] for t in TAGS)
              and q["feeds_within_5pct"] == (q["food_ratio_vs_home"] <= 1.05), f"score {s} {c}: loop flags")
loops = {(s, c): worlds[s]["loops"][c] for s in SEEDS for c in LOOPS}
hits = {(s, c, t): q["waypoints"][t]["hit"] for (s, c), q in loops.items() for t in TAGS}
done = sum(q["completes_loop"] for q in loops.values())
fed = sum(q["feeds_within_5pct"] for q in loops.values())
both = sum(q["loops_and_feeds"] for q in loops.values())
nhit = sum(hits.values())
returns = sum(hits[s, c, "end"] for s, c in loops)
check(score["loop_totals"] == {"total_loops": 20, "completes_loop": done, "feeds_within_5pct": fed,
                               "loops_and_feeds": both, "waypoints_hit": nhit, "total_waypoints": 80},
      "score: loop totals recount")

# ---- the independent check
check(ind["schema"] == "loop-body-map-check/1" and ind["practice"] is False and ind["numpy"] == "2.5.5",
      "independent: schema, mode, numpy")
check(same(ind["expected_seeds"], SEEDS) and [w["seed"] for w in ind["worlds"]] == SEEDS, "independent: seeds")
check(same(ind["invalid_seeds"], []) and same(ind["incomplete_seeds"], []), "independent: invalid and incomplete lists empty")
check(same(ind["score"], score), "independent: score equals results/score.json, types included")
cmp_ = ind["score_comparison"]
check(same(cmp_, {"supplied": True, "agrees": True, "scope": "full", "differences": [], "difference_count": 0}),
      "independent: full score comparison with no differences")
windows = controls = 0
for w in ind["worlds"]:
    s = w["seed"]
    check(w["status"] == "valid" and w["failures"] == [] and w["notes"] == [], f"independent {s}: valid")
    check(same(w["score"], worlds[s]), f"independent {s}: world score equal")
    check(len(w["replays"]) == 15, f"independent {s}: 15 windows")
    for name, e in w["replays"].items():
        windows += 1
        check(set(e) == {"A", "F", "G"} and 0 <= e["A"] <= 1e-9 and 0 <= e["F"] <= 1e-9 and 0 <= e["G"] <= 5e-8,
              f"independent {s} {name}: replay bounds")
    check(len(w["controls"]) == 14, f"independent {s}: 14 controls")
    for name, c in w["controls"].items():
        controls += 1
        check(c["met"] is True and c["diff"] >= c["threshold"] > 0, f"independent {s} {name}: control")
check(windows == 150 and controls == 140 and leaves(score) == 881, "independent: 150 windows, 140 controls, 881 leaves")
digest = hashlib.sha256((HERE / "independent-check.json").read_bytes()).hexdigest()

# ---- guests, calibration, frozen sources
cals = [(HERE / f"calibration-b{i}.json").read_bytes() for i in range(1, 6)]
check(len(set(cals)) == 1, "calibration: five identical files")
cal = json.loads(cals[0])
check(len(cal["checks"]) > 0 and all(v is True for v in cal["checks"].values()), "calibration: all checks true")
for i in range(1, 6):
    lines = read(HERE / f"guest-b{i}.txt").splitlines()
    check("py= 3.14.10 jax= 0.12.1 numpy= 2.5.5" in lines and "sources match the frozen manifest" in lines
          and sum(x.startswith("RUN exit 0 ") for x in lines) == 1, f"guest b{i}: versions, sources, exit 0")
manifest = json.loads(read(STUDY / "frozen" / "manifest.json"))["source_sha256"]
check(len(manifest) == 9, "manifest: nine sources")
for name, want in manifest.items():
    check(hashlib.sha256((ROOT / name).read_bytes()).hexdigest() == want, f"manifest: {name} unchanged")

# ---- explore.txt: its frozen counts and margins must agree with the score
p = score["primary"]
check(f"primary (both loops complete): {p['count']}/10 worlds" in ex
      and f"loops complete {done}/20, feed within 5% {fed}/20, both {both}/20, waypoints {nhit}/80" in ex,
      "explore: section 1 matches score")
by_tag = {(c, t): sum(hits[s, c, t] for s in SEEDS) for c in LOOPS for t in TAGS}
for t in TAGS:
    check(re.search(rf"^   {t:3s}: cw \(\w+\) {by_tag['cw', t]}/10  ccw \(\w+\) {by_tag['ccw', t]}/10", ex, re.M),
          f"explore: hits at {t}")
ratios = [q["food_ratio_vs_home"] for q in loops.values()]
com = [q["final_pos_error_cells"] for q in loops.values()]
check(f"median {statistics.median(ratios):.3f}, range {min(ratios):.3f} to {max(ratios):.3f}" in ex, "explore: food ratios")
check(f"loops (20): COM median {statistics.median(com):.1f}," in ex, "explore: COM median")

# ---- explore.txt values used in prose
shift = grab(ex, r"loops \(20\): COM.*\n +\|best shift\| median ([\d.]+), range [\d.]+ to ([\d.]+); <=2 cells in (\d+)/20"
                 r"\n +best correlation median ([\d.]+),.*\n +best minus far peak median ([\d.]+), range ([\d.]+) to [\d.]+; near-tie radius max ([\d.]+)")
home = grab(ex, r"unmoved \(10\): COM median ([\d.]+), range [\d.]+ to ([\d.]+)\n.*\n +best correlation median ([\d.]+),")
vs_home = grab(ex, r"loop COM to unmoved COM, same world and step: median ([\d.]+),")[0]
farther = grab(ex, r"farther from start than unmoved COM: (\d+)/20")[0]
pinned = grab(ex, r"loops with COM > 10 cells: (\d+)/20; of those, both R >= 0.2: (\d+)")
empty = float(grab(ex, r"cells below density 0.001: median ([\d.]+),")[0])
raw = grab(ex, r"raw densities.*\n +loops: best correlation median ([\d.]+),.*\n.*<=2 cells in (\d+)/20"
               r"\n +unmoved: best correlation median ([\d.]+),.*\n.*<=2 cells in (\d+)/10")
far_raw = grab(ex, r"108 cw \(4, -8\) best ([\d.]+)")[0]
split = grab(ex, r"loops: share only median ([\d.]+),.*\n +inside only median ([\d.]+),.*\n +share only farther than inside only in (\d+)/20")
r102 = grab(ex, r"^   102 home +([\d.]+) +[\d.]+ +([\d.]+) ([\d.]+) +\( \+0, \+0\)")
h64, h80 = (grab(ex, rf"loops: H at 64,000 median ([\d.]+),.*\n +H at 80,000 median ([\d.]+),")[i] for i in (0, 1))
h76 = grab(ex, r"20 loops by step:.*76k ([\d.]+)")[0]
home_h = grab(ex, r"unmoved: H at 64,000 median ([\d.]+),.*\n +H at 80,000 median ([\d.]+),")
moved = grab(ex, r"loops: H at 64,000(?:.*\n){4} +COM movement 64,000 to 80,000 median ([\d.]+),")[0]
home_moved = grab(ex, r"unmoved: H at 64,000(?:.*\n){4} +COM movement 64,000 to 80,000 median ([\d.]+), range [\d.]+ to ([\d.]+)")
shift64 = grab(ex, r"loops: H at 64,000.*\n.*\n +\|best shift\| at 64,000 median ([\d.]+),")[0]
ends = grab(ex, r"value at step 80,000 only: median ([\d.]+),.*<=1.05 in (\d+)/20")
starts = grab(ex, r"value at step 64,000 only: median ([\d.]+),.*<=1.05 in (\d+)/20")
half1 = grab(ex, r"mean over \(64000, 72000\]: median ratio ([\d.]+)")[0]
half2 = grab(ex, r"mean over \(72000, 80000\]: median ratio ([\d.]+)")[0]
twins = grab(ex, r"twin / home, scored window:.*within 0.5% in (\d+)/10")[0]
w108 = grab(ex, r"unmoved ([\d.]+), twin ([\d.]+); mean food twin/unmoved over steps 64,100 to 80,000 ([\d.]+), "
                r"at step 80,000 only ([\d.]+); COM twin to unmoved ([\d.]+) cells")
w103 = grab(ex, r"world 103: (-[\d.]+) \(ccw w2 formed\), 1 missed")[0]
w101 = grab(ex, r"world 101: (-[\d.]+) \(ccw w2 left_home\), 2 missed")[0]
w104 = grab(ex, r"world 104: (-[\d.]+) \(ccw w2 over_others\), 4 missed")[0]
shift_med, shift_max, within, match, far_med, far_min, tie = shift

com_med = f"{statistics.median(com):.1f}"
misses = 80 - nhit
food_med = f"{statistics.median(ratios):.3f}"
g = {k: score[k] for k in RULES}


def row(label, r):
    return (f"| {label} | {r['by_group']['batch_a']}/5 | {r['by_group']['batch_b']}/5 | "
            f"**{r['count']}/10** | {r['verdict']} |")


report = [
    "# Can a moving sensor map guide OSCILLIS around a square? Report",
    f"**The frozen primary check failed: both loops were completed in {p['count']} of 10 worlds, where {p['needed']['total']} were needed.** "
    f"It was {p['by_group']['batch_a']} of 5 in `batch_a` and {p['by_group']['batch_b']} of 5 in `batch_b`",
    f"All {returns} loop runs passed the return check, and {nhit} of 80 waypoints were hit.",
    f"A separate look made after scoring (not the frozen return check) found that in all {within} loop runs",
    f"within {shift_max.rstrip('0').rstrip('.')} cells of where it began (median {float(shift_med):.1f} cell)",
    f"the median distance between the final and starting COM is {com_med} cells",
    row("Both loops completed (primary)", g["primary"]),
    row("Both loops completed and both fed within 5% of `home`", g["loops_and_feeds"]),
    row("Unmoved map stands in for live food sensing", g["home_stands_in"]),
    row("Unmoved map held the pattern in place (anchor)", g["c1_anchor"]),
    '"Stands in" needs the anchor to pass and the unmoved copy to leave at most 1.05 times the food',
    '"Within 5%" is one-sided throughout: leaving less food also passes.',
    f"Over single loop runs, {done} of 20 completed, {fed} of 20 fed within 5%, and {both} of 20 did both.",
    *(f"| {label} | {by_tag['cw', t]}/10 | {by_tag['ccw', t]}/10 |" for label, t in (
        ("First corner (16,000)", "w1"), ("Far corner (32,000)", "w2"),
        ("Third corner (48,000)", "w3"), ("Return (80,000)", "end"))),
    f"All {misses} misses happened on the way round, none at the return.",
    f"| 103 | `ccw` far corner | {w103} |",
    f"| 101 | far corner, both directions | {w101} |",
    f"| 104 | `cw` first corner; `ccw` all three corners | {w104} |",
    f"short on one condition by {w103[1:]}.",
    f"| Mean over steps 64,100 to 80,000 (the frozen measure) | {food_med} | {fed}/20 |",
    f"| Value at step 80,000 only | {ends[0]} | {ends[1]}/20 |",
    f"| Value at step 64,000 only | {starts[0]} | {starts[1]}/20 |",
    f"the first half of the hold was {half1} and over the second half {half2}. The scored ratios range from {min(ratios):.3f} to {max(ratios):.3f}.",
    f"on food in {twins} of 10 worlds.",
    f"the `twin` over `home` mean food ratio in the scored window was {w108[2]} ({w108[3]} at step 80,000 alone). "
    f"The `twin` ended with a match to start of {w108[1]} against {w108[0]} for `home`, and a COM {w108[4]} cells from `home`'s.",
    f"The median best correlation is {match} for loop runs and {home[2]} for `home`.",
    f"score lower by a median of {far_med} (at least {far_min}). Positions within 0.02 of the best lie up to {tie} cells from it",
    f"a median of {100 * empty:.1f}% of starting cells are nearly empty (below 0.001).",
    f"within 2 cells in {raw[1]} of 20 loop runs ({raw[3]} of 10 for `home`), with a median best correlation of {raw[0]} against {raw[2]} for `home`.",
    f"world 108 `cw`, {math.hypot(4, -8):.1f} cells away with a weak match of {far_raw}.",
    f"`home`'s COM ends a median of {home[0]} cells from its start, and as far as {home[1]}. "
    f"Loop copies end farther than `home` in {farther} of 20 runs, and a median of {vs_home} cells from `home`'s COM. So part of the {com_med}",
    f"moves the loop copies' COM a median of {split[0]} cells.",
    f"moves it {split[1]}. This varies by world (the share change is larger in {split[2]} of 20 runs)",
    "These rescalings describe the bodies; they do not show what caused the movement.",
    f"that length is about {float(r102[1]):.2f} and {float(r102[2]):.2f}, and `home` moves {r102[0]} cells",
    f"{pinned[1]} of the {pinned[0]} loop runs that moved more than 10 cells",
    f"still rising at the end: {h64} at step 64,000, {h76} at 76,000 and {h80} at 80,000. `home` was at {home_h[0]} and {home_h[1]}",
    f"COM moved a median of {moved} cells, against {home_moved[0]} for `home` (though one `home` moved {home_moved[1]}).",
    f"went from {shift64} cells at step 64,000 to {float(shift_med):.1f} at the end.",
    "seed 101's initialization alone (no evolution) was inspected before the freeze and again before the long runs. The shortened practice run used seed 99.",
    "20 loop runs are not 20 independent replicates.",
    "Independent replay and verification are recorded separately in [verification/README.md](verification/README.md).",
]
readme = [
    "# Can a moving sensor map guide OSCILLIS around a square?",
    f"**Frozen primary check: {p['verdict']}, {p['count']} of 10 worlds where {p['needed']['total']} were needed.** "
    f"All {returns} loop runs passed the frozen return check; {nhit} of 80 waypoints were hit.",
    f"A separate, exploratory look after scoring found the final body pattern lines up best with the start within 2 cells in all {within} loop runs",
]
verification = [
    f"all 10 worlds valid, no invalid and no incomplete worlds, and exact equality for all {leaves(score)} score leaves.",
    f"The frozen primary verdict is **{p['verdict']}** ({p['count']} of 10 worlds, {p['needed']['total']} needed).",
    f"Replay: {windows} short windows of 20 steps (15 per world), zero mismatches. Body and food agree within 1e-9, the genome field within 5e-8.",
    f"Negative controls (wrong map or schedule): {controls} of {controls} told apart.",
    f"SHA-256 `{digest}`.",
    "all five exited 0. The outer shell then returned status 1 after reporting success, for reasons not established. "
    "Only the merge was repeated: it exited 0 and its output was byte identical.",
    "All five exited 0 with Python 3.14.10, jax 0.12.1 and numpy 2.5.5",
    "the nine source files in the manifest",
    "its initialization alone (no evolution) was inspected before the freeze and again before the long runs. A shortened practice run on seed 99 followed the freeze.",
    "No public timestamp from before the runs is claimed.",
]
documents = {"README.md": (STUDY / "README.md", readme), "REPORT.md": (STUDY / "REPORT.md", report),
             "verification/README.md": (HERE / "README.md", verification)}
for name, (path, claims) in documents.items():
    text = squash(read(path))
    for claim in claims:
        check(squash(claim) in text, f"{name}: missing claim: {claim}")
    check(not re.search("[\u2013\u2014]", text), f"{name}: no en or em dashes")
    check(not re.search(r"(?:^|\s|`)/(?:home|root|tmp|Users)/", text), f"{name}: no absolute paths")

for f in failures:
    print("FAIL", f)
claims = sum(len(c) for _, c in documents.values())
print(f"{passed} checks passed, {len(failures)} failed ({claims} document claims; "
      f"{windows} replay windows, {controls} controls, {leaves(score)} score leaves)")
sys.exit(1 if failures else 0)
