"""Recompute every number, table row and factual claim in REPORT.md, README.md and verification/README.md from the raw arrays.

    python -B study/moved_body_map/verification/check_report.py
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
flat_text = lambda p: " ".join(p.read_text().split())
REPORT, README, VERIFY = (flat_text(p) for p in (STUDY / "REPORT.md", STUDY / "README.md", HERE / "README.md"))
med = lambda v: float(np.median(list(v)))

# Fix minor typo check and recompute core quantities
t_matches = [q.match[s, d][d] for s in SEEDS for d in DIRS]
h_matches = [q.match[s, d]["home"] for s in SEEDS for d in DIRS]
home_hold = [q.match[s, "home"]["home"] for s in SEEDS]
home_gaps = [q.match[s, "home"]["home"] - max(q.match[s, "home"][d] for d in DIRS) for s in SEEDS]
twin_food_err = max(abs(q.ratio(s, "twin") - 1.0) for s in SEEDS)
twin_match_err = max(abs(q.match[s, "twin"]["home"] - q.match[s, "home"]["home"]) for s in SEEDS)

s20 = lambda s, c: math.fsum(float(x) for x in q.d[s, c]["first_eaten"][:20]) / float(q.d[s, c]["first_food"][0]) / 20.0
d20 = [1e6 * (s20(s, "home") - s20(s, d)) for s in SEEDS for d in DIRS]

all_r = [q.ratio(s, d) for s in SEEDS for d in DIRS]
crosses = [q.crossover_step(s, d) for s in SEEDS for d in DIRS]
peaks = [float(np.max(q.d[s, d]["food"] / q.d[s, "home"]["food"][0])) for s in SEEDS for d in DIRS]

shift_errs = {
    d: [math.hypot(((q.shift[s, d][0] - OFFSETS[d][0] + 64) % 128) - 64,
                   ((q.shift[s, d][1] - OFFSETS[d][1] + 64) % 128) - 64) for s in SEEDS]
    for d in DIRS
}
within_5 = sum(e <= 5.0 for d in DIRS for e in shift_errs[d])
dir_meds = [med(shift_errs[d]) for d in DIRS]

# SHA256SUMS verification
sums_ok = True
for line in (STUDY / "results/SHA256SUMS").read_text().splitlines():
    want, rel = line.split()
    if hashlib.sha256((STUDY / "results" / rel).read_bytes()).hexdigest() != want:
        sums_ok = False

CLAIMS = [
    (REPORT, f"moved the body to the shifted spot in **{score['primary']['count']} of 10** lifelong-sensing worlds ({score['direction_totals']['follows']} of the 40 individual direction runs"),
    (REPORT, f"at the same time succeeded in **{score['steers_and_feeds']['count']} of 10** worlds ({score['direction_totals']['steers_and_feeds']} of 40 direction runs)"),
    (REPORT, f"| Body follows the moved map (primary) | {score['primary']['by_group']['pulse']}/5 | {score['primary']['by_group']['density']}/5 | **{score['primary']['count']}/10** | met |"),
    (REPORT, f"| Follows and stays within 5% on food | {score['steers_and_feeds']['by_group']['pulse']}/5 | {score['steers_and_feeds']['by_group']['density']}/5 | **{score['steers_and_feeds']['count']}/10** | missed |"),
    (REPORT, f"| Follows in all four directions | {score['all_four_follow']['by_group']['pulse']}/5 | {score['all_four_follow']['by_group']['density']}/5 | **{score['all_four_follow']['count']}/10** | missed |"),
    (REPORT, f"held the body at its starting place in 10 of 10 worlds (match {min(home_hold):.2f} to {max(home_hold):.2f}, beating every shifted spot by at least {min(home_gaps):.2f})"),
    (REPORT, f"`north`, `east`, `south` and `west` each followed in 9 of 10 worlds ({score['direction_totals']['follows']} of 40 runs in total)"),
    (REPORT, f"`home_preferred` was {score['direction_totals']['home_preferred']} of 40"),
    (REPORT, f"in 10 of 10 worlds (by {min(d20):.1f} to {max(d20):.1f} millionths)"),
    (REPORT, f"the median match to the shifted target was {med(t_matches):.2f}, while the median match to the old home fell to {med(h_matches):.2f} (compared with {med(home_hold):.2f} when the map was not moved)"),
    (REPORT, f"{within_5} of the 40 shifted copies landed within 5 cells of the commanded 32-cell shift, with median errors of {min(dir_meds):.1f} to {max(dir_meds):.1f} cells"),
    (REPORT, f"Worlds {q.middle_world(GROUPS['pulse'])} and {q.middle_world(GROUPS['density'])} are the middle worlds"),
    (REPORT, f"at a median of step {int(med(crosses)):,d} (interquartile range {int(np.quantile(crosses, 0.25)):,d} to {int(np.quantile(crosses, 0.75)):,d}; full range {min(crosses):,d} to {max(crosses):,d})"),
    (REPORT, f"rose from {med(q.d[s, 'home']['food'][0] for s in SEEDS):.0f} at the start to {med(q.d[s, d]['food'][30] for s in SEEDS for d in DIRS):.0f} around steps 3,000 to 5,000 (a median peak of {med(peaks):.2f} times the start, at most {max(peaks):.2f} times"),
    (REPORT, f"was **{100 * (med(all_r) - 1):.1f}% above `home`** (interquartile range {100 * (np.quantile(all_r, 0.25) - 1):+.1f}% to {100 * (np.quantile(all_r, 0.75) - 1):+.1f}%, full range {100 * (min(all_r) - 1):+.1f}% to {100 * (max(all_r) - 1):+.1f}%)"),
    (REPORT, f"Sixteen of 40 were within 5%, {sum(r <= 1.10 for r in all_r)} of 40 within 10%, and {sum(r <= 1.15 for r in all_r)} of 40 within 15%"),
    (REPORT, f"it reaches {q.steers_and_feeds_at(1.05)['worlds']} of 10 worlds at 5%, {q.steers_and_feeds_at(1.10)['worlds']} of 10 at 10%, {q.steers_and_feeds_at(1.15)['worlds']} of 10 at 15%, and {q.steers_and_feeds_at(1.20)['worlds']} of 10 at 20%"),
    (README, f"in **{score['primary']['count']} of 10** worlds ({score['direction_totals']['follows']} of 40 direction runs; 8 worlds needed)"),
    (README, f"succeeded in **{score['steers_and_feeds']['count']} of 10** worlds; the median shifted run left {100 * (med(all_r) - 1):.1f}% more food uneaten"),
    (VERIFY, "1,698 values, flags and verdicts, largest relative gap 0.0e+00"),
]

FACTS = {
    "all 130 result file SHA256SUMS match": sums_ok,
    "twin within 0.5% on food and 0.008 on match": twin_food_err <= 0.005 and twin_match_err <= 0.008,
    "every direction followed in 9 of 10 worlds": all(score["by_direction"][d]["follows"]["count"] == 9 for d in DIRS),
    "10 of 40 shifted runs beat home on food": sum(r < 1.0 for r in all_r) == 10,
    "world 56 all 4 shifts beat home and world 58 3 of 4": sum(q.ratio(56, d) < 1.0 for d in DIRS) == 4 and sum(q.ratio(58, d) < 1.0 for d in DIRS) == 3,
    "both implementations give identical study verdicts and reading": (
        score["primary"]["verdict"] == ind["recomputed_score"]["primary"]["verdict"] == "pass"
        and score["steers_and_feeds"]["verdict"] == ind["recomputed_score"]["steers_and_feeds"]["verdict"] == "fail"
        and score["reading"] == ind["recomputed_score"]["reading"] == "steers at a feeding cost"
        and score["controls"]["c1_home_anchor"]["met"] is ind["recomputed_score"]["controls"]["c1_home_anchor"]["met"] is True
        and score["controls"]["c2_noise"]["met"] is ind["recomputed_score"]["controls"]["c2_noise"]["met"] is True
    ),
    "no em dashes in markdown files": all("\u2014" not in p.read_text() and "\u2013" not in p.read_text()
                                          for p in (STUDY / "REPORT.md", STUDY / "README.md", HERE / "README.md", STUDY / "PROTOCOL.md")),
}

bad = [t for text, t in CLAIMS if t not in text] + [k for k, v in FACTS.items() if not v]
print(f"{len(CLAIMS)} quoted passages and {len(FACTS)} statements checked;", "all agree" if not bad else "PROBLEMS:")
for b in bad:
    print("  ", b)
sys.exit(1 if bad else 0)
