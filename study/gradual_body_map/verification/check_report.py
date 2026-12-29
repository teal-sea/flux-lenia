"""Recompute every number, table row and factual claim in REPORT.md, README.md and verification/README.md from the raw arrays.

    python -B study/gradual_body_map/verification/check_report.py
"""
from __future__ import annotations

import hashlib
import json
import math
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
STUDY = HERE.parent
REPO = STUDY.parents[1]
sys.path.insert(0, str(STUDY))
from explore import COPIES, DIRS, GROUPS, OFFSETS, SEEDS, Look  # noqa: E402

q = Look(STUDY / "results/runs")
score = json.loads((STUDY / "results/score.json").read_text())
ind = json.loads((HERE / "independent-check.json").read_text())
cmp_txt = (HERE / "comparison.txt").read_text().strip()
flat_text = lambda p: " ".join(p.read_text().split())
REPORT, README, VERIFY = (flat_text(p) for p in (STUDY / "REPORT.md", STUDY / "README.md", HERE / "README.md"))
med = lambda v: float(np.median(list(v)))

g_tm = [q.match[s, d][d] for s in SEEDS for d in DIRS]
j_tm = [float(q.jval[s][d]["matches"][d]) for s in SEEDS for d in DIRS]
home_hold = [q.match[s, "home"]["home"] for s in SEEDS]
twin_food_err = max(abs(q.ratio(s, "twin") - 1.0) for s in SEEDS)
twin_match_err = max(abs(q.match[s, "twin"]["home"] - q.match[s, "home"]["home"]) for s in SEEDS)

g_r = [q.ratio(s, d) for s in SEEDS for d in DIRS]
j_r = [q.jump_ratio(s, d) for s in SEEDS for d in DIRS]
min_locks = [float(np.min(q.d[s, d]["held_current"])) for s in SEEDS for d in DIRS]

shift_errs = {
    d: [math.hypot(((q.shift[s, d][0] - OFFSETS[d][0] + 64) % 128) - 64,
                   ((q.shift[s, d][1] - OFFSETS[d][1] + 64) % 128) - 64) for s in SEEDS]
    for d in DIRS
}
max_err_all = max(e for d in DIRS for e in shift_errs[d])
dir_meds = [med(shift_errs[d]) for d in DIRS]

g_peaks = [float(np.max(q.d[s, d]["food"])) / float(q.d[s, "home"]["food"][0]) for s in SEEDS for d in DIRS]
j_peaks = [float(np.max(q.jump_runs[s, d]["food"])) / float(q.jump_runs[s, "home"]["food"][0]) for s in SEEDS for d in DIRS]

sums_ok = True
for line in (STUDY / "results/SHA256SUMS").read_text().splitlines():
    want, rel = line.split()
    if hashlib.sha256((STUDY / "results" / rel).read_bytes()).hexdigest() != want:
        sums_ok = False

pure_same = sum(
    np.array_equal(q.d[s, "home"]["A_end"], q.jump_runs[s, "home"]["A_end"])
    for s in (57, 58, 59, 60, 62, 63, 64, 65)
)

CLAIMS = [
    (REPORT, f"raised that count to **{score['primary']['count']} of 10** worlds (**{score['direction_totals']['steers_and_feeds']} of 40** direction runs: {score['primary']['by_group']['pulse']} of 5 in `pulse` and {score['primary']['by_group']['density']} of 5 in `density`)"),
    (REPORT, f"| Steers and stays within 5% on food (primary) | {score['primary']['by_group']['pulse']}/5 | {score['primary']['by_group']['density']}/5 | **{score['primary']['count']}/10** | missed (by 1 world) |"),
    (REPORT, f"| Body follows the slid map to 32 cells | {score['follows']['by_group']['pulse']}/5 | {score['follows']['by_group']['density']}/5 | **{score['follows']['count']}/10** | met |"),
    (REPORT, f"| Arrives with higher target match than sudden jump | {score['beats_jump_match']['by_group']['pulse']}/5 | {score['beats_jump_match']['by_group']['density']}/5 | **{score['beats_jump_match']['count']}/10** | met |"),
    (REPORT, f"| Leaves less late food than sudden jump | {score['beats_jump_food']['by_group']['pulse']}/5 | {score['beats_jump_food']['by_group']['density']}/5 | **{score['beats_jump_food']['count']}/10** | missed |"),
    (REPORT, f"| Follows in all four directions | {score['all_four_follow']['by_group']['pulse']}/5 | {score['all_four_follow']['by_group']['density']}/5 | **{score['all_four_follow']['count']}/10** | met |"),
    (REPORT, f"**{score['direction_totals']['follows']} of 40** runs; `home_preferred` was {score['direction_totals']['home_preferred']} of 40"),
    (REPORT, f"**`north` ({score['by_direction']['north']['steers_and_feeds']['count']} of 10) and `east` ({score['by_direction']['east']['steers_and_feeds']['count']} of 10) met the 8-world bar on their own**"),
    (REPORT, f"got {med(g_peaks):.2f}x vs {med(j_peaks):.2f}x, lower in **{sum(a < b for a, b in zip(g_peaks, j_peaks))} of 40** runs"),
    (REPORT, f"had a median of {med(min_locks):.2f} and never fell below {min(min_locks):.2f} in any run"),
    (REPORT, f"from a median of **{med(j_tm):.2f}** under the sudden jump to **{med(g_tm):.2f}** under gradual sliding (compared with {med(home_hold):.2f} when unmoved), beating the sudden jump in {sum(a > b for a, b in zip(g_tm, j_tm))} of 40 runs"),
    (REPORT, f"**all 40 of 40** gradual runs settled within **{max_err_all:.1f} cells** of the commanded 32-cell offset, with median error of **{min(dir_meds):.1f} to {max(dir_meds):.1f} cells**"),
    (REPORT, f"Worlds {q.middle_world(GROUPS['pulse'])} and {q.middle_world(GROUPS['density'])} are the middle worlds"),
    (REPORT, f"was **{100 * (med(g_r) - 1):+.1f}% above `home`** (interquartile range {100 * (np.quantile(g_r, 0.25) - 1):+.1f}% to {100 * (np.quantile(g_r, 0.75) - 1):+.1f}%, full range {100 * (min(g_r) - 1):+.1f}% to {100 * (max(g_r) - 1):+.1f}%"),
    (REPORT, f"Fifteen of 40 runs ended better fed than `home`, {sum(r <= 1.05 for r in g_r)} of 40 within 5%, {sum(r <= 1.10 for r in g_r)} of 40 within 10%, and **all 40 of 40 within {100 * (max(g_r) - 1):.1f}%**"),
    (REPORT, f"at a 6% food bar {q.steers_and_feeds_at(1.06)['worlds']} of 10 worlds pass, at 8% {q.steers_and_feeds_at(1.08)['worlds']} of 10 pass, and at 11% all {q.steers_and_feeds_at(1.11)['worlds']} of 10 pass"),
    (README, f"from **+{100 * (med(j_r) - 1):.1f}% to +{100 * (med(g_r) - 1):.1f}%** and eliminates the early hunger spike in **{sum(a < b for a, b in zip(g_peaks, j_peaks))} of 40** runs, reaching **{score['primary']['count']} of 10** worlds"),
]

FACTS = {
    "all 130 result file SHA256SUMS match": sums_ok,
    "10 of 10 worlds valid in independent-check.json": all(w["valid"] for w in ind["worlds"]) and len(ind["worlds"]) == 10 and ind["score_comparison"]["match"] is True,
    "8 of 8 pure-chunk home runs bit-for-bit identical to moved_body_map": pure_same == 8,
    "twin within 0.5% on food and 0.008 on match": twin_food_err <= 0.005 and twin_match_err <= 0.008,
    "15 of 40 gradual runs beat home on food": sum(r < 1.0 for r in g_r) == 15,
    "comparison.txt count appears in verification README": f"{int(cmp_txt.split()[1]):,d} values, flags and verdicts" in VERIFY,
    "no em dashes in markdown files": all("\u2014" not in p.read_text() and "\u2013" not in p.read_text()
                                          for p in (STUDY / "REPORT.md", STUDY / "README.md", HERE / "README.md", STUDY / "PROTOCOL.md")),
}

bad = [t for text, t in CLAIMS if t not in text] + [k for k, v in FACTS.items() if not v]
print(f"{len(CLAIMS)} quoted passages and {len(FACTS)} statements checked;", "all agree" if not bad else "PROBLEMS:")
for b in bad:
    print("  ", b)
sys.exit(1 if bad else 0)
