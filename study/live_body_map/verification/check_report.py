"""Recompute the numbers quoted in REPORT.md and README.md from the raw arrays and require the same text.

    python -B study/live_body_map/verification/check_report.py

NumPy and the standard library only. Each line pairs a sentence fragment with values computed here.
"""
import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
STUDY = HERE.parent
sys.path.insert(0, str(STUDY))
from explore import SEEDS, SETS, Look  # noqa: E402

q = Look(STUDY / "results/runs")
score = json.loads((STUDY / "results/score.json").read_text())
flat_text = lambda p: " ".join(p.read_text().split())
REPORT, README, VERIFY = (flat_text(p) for p in (STUDY / "REPORT.md", STUDY / "README.md", HERE / "README.md"))
always, switched = SETS["always sensing"], SETS["switched"]
R, H = q.ratio, q.held
med = lambda v: float(np.median(list(v)))
stays = lambda c: sum(H[s, c] >= (H[s, "food"] + H[s, "blind"]) / 2 for s in SEEDS)
fed = lambda c: sum(R(s, c) <= 1.05 for s in SEEDS)
stand = {c: q.stands(c) for c in ("live", "frozen", "flat")}
ok = lambda c, seeds: sum(R(s, c) <= 1.05 and H[s, c] >= (H[s, "food"] + H[s, "blind"]) / 2 for s in seeds)
row = lambda c: " | ".join(f"{n}/5" for n in stand[c]["by_group"]) + f" | **{stand[c]['worlds']}/15** | " + ("met" if stand[c]["met"] else "missed")
L = q.left
live_better = [s for s in SEEDS if L[s, "frozen"] >= 1.05 * L[s, "live"]]
frozen_better = [s for s in SEEDS if L[s, "live"] >= 1.05 * L[s, "frozen"]]
s20 = lambda s, c: float(sum(q.d[s, c]["first_eaten"][:20])) / float(q.d[s, c]["first_food"][0]) / 20
d20 = {(s, c): 1e6 * (s20(s, "live") - s20(s, c)) for s in SEEDS for c in ("food", "frozen", "blind")}
peak = {s: float(q.d[s, "blind"]["food"].max() / q.d[s, "blind"]["food"][0]) for s in SEEDS}
start = {s: q.d[s, "food"]["food"][0] / 16384 for s in SEEDS}
gap = {s: H[s, "food"] - H[s, "blind"] for s in SEEDS}
no_pin = [s for s in SEEDS if gap[s] < 0.2]
twin_off = [s for s in SEEDS if abs(R(s, "twin") - 1) > 0.05 or abs(H[s, "twin"] - H[s, "food"]) > gap[s] / 2]
windows = [q.stands("frozen", 1.05, lo, hi) for lo, hi in ((10000, 20000), (20000, 30000), (30000, 40000), (40000, 50000), (10000, 50000))]
ten = q.stands("frozen", 1.10)
word = {1: "one", 4: "four", 10: "ten"}

CLAIMS = [
    (REPORT, f"stood in for real food sensing in {stand['live']['worlds']} of 15 worlds"),
    (REPORT, f"frozen at the start did better, {stand['frozen']['worlds']} of 15, and also missed"),
    (REPORT, f"| Body map updated every step (primary) | {row('live')} |"),
    (REPORT, f"| Body map frozen at the start | {row('frozen')} |"),
    (REPORT, f"| Flat signal without a pattern | {row('flat')} |"),
    (REPORT, f"held the body in place in {15 - len(no_pin)} of 15 worlds. Worlds {no_pin[0]} and {no_pin[1]} did not show it"),
    (REPORT, f"The twin stayed close to the real-sensing copy in {15 - len(twin_off)} of 15. In world {twin_off[0]} the twin left {100 * (1 - R(twin_off[0], 'twin')):.1f}% less food"),
    (REPORT, f"It stayed in {stays('live')} worlds but was fed in only {fed('live')}. The frozen map stayed in all {stays('frozen')} and was fed in {fed('frozen')}"),
    (REPORT, f"than the frozen one in {word[len(live_better)]} world ({live_better[0]}) and at least 5% more in {word[len(frozen_better)]} ({', '.join(map(str, frozen_better[:-1]))} and {frozen_better[-1]}). The other {word[15 - len(live_better) - len(frozen_better)]} were within 5%"),
    (REPORT, f"left at least 5% more food than the updated map in {sum(L[s, 'blind'] >= 1.05 * L[s, 'live'] for s in SEEDS)} of 15 worlds"),
    (REPORT, f"per meal in {sum(d20[s, 'blind'] > 1 for s in SEEDS)} of 15 worlds. It kept up with real food in {sum(d20[s, 'food'] >= -1 for s in SEEDS)} of 15, all but 51 to 55"),
    (REPORT, f"differed from the frozen map by more than {max(abs(d20[s, 'frozen']) for s in SEEDS):.2f} millionths"),
    (REPORT, f"the frozen map passed in {ok('frozen', always)} of 10, and its median was {100 * (med(R(s, 'frozen') for s in always) - 1):.1f}% more food left"),
    (REPORT, f"world 58, was at {100 * (R(58, 'frozen') - 1):.1f}% against a limit of 5%"),
    (REPORT, f"There it passed in {ok('frozen', switched)} of 5"),
    (REPORT, f"the median match was {med(H[s, 'blind'] for s in always):.2f} in the always-sensing worlds and {med(H[s, 'blind'] for s in switched):.2f} in the switched ones"),
    (REPORT, f"between {min(peak[s] for s in always):.1f} and {max(peak[s] for s in always):.1f} times its starting level"),
    (REPORT, f"no such crisis (at most {max(peak[s] for s in switched):.2f} times)"),
    (REPORT, f"with a median of {100 * (1 - med(R(s, 'blind') for s in switched)):.0f}% less food left"),
    (REPORT, f"better than the updated one** in {sum(H[s, 'frozen'] > H[s, 'live'] for s in SEEDS)} of 15 worlds"),
    (REPORT, f"held better than real food in {sum(H[s, 'frozen'] > H[s, 'food'] for s in always)} of 10, with a median match of {med(H[s, 'frozen'] for s in always):.2f} against {med(H[s, 'food'] for s in always):.2f}"),
    (REPORT, f"with a 10% cutoff it would pass, in {ten['worlds']} of 15 worlds"),
    (REPORT, f"with {min(w['worlds'] for w in windows)} to {max(w['worlds'] for w in windows)} worlds"),
    (REPORT, f"always averages {np.linspace(0.012, 0.021, 16384).mean():.4f} per cell. Real food at the start averaged {min(start[s] for s in (51, 52, 54)):.3f} to {max(start[s] for s in (51, 52, 54)):.3f} in worlds 51, 52 and 54"),
    (REPORT, f"Worlds {q.middle_world(always)} and {q.middle_world(switched)} are the middle worlds"),
    (README, f"in {stand['live']['worlds']} of 15 worlds and the frozen one in {stand['frozen']['worlds']}. The rule"),
    (README, f"the frozen map worked in {ok('frozen', always)} of 10 worlds"),
    (README, f"it worked in {ok('frozen', switched)} of 5"),
]
FACTS = {
    "score.json has the same counts": all(score[k]["count"] == stand[c]["worlds"] for k, c in (("primary", "live"), ("frozen", "frozen"), ("flat", "flat"))),
    "score.json verdicts are misses": {score[k]["verdict"] for k in ("primary", "frozen", "flat")} == {"fail"},
    "updated map misses at every cutoff up to 20%": not any(q.stands("live", 1 + b / 100)["met"] for b in (0, 1, 2, 3, 4, 5, 6, 7, 7.5, 8, 9, 10, 12, 15, 18, 20)),
    "frozen map meets the rule at 10%": ten["met"],
    "frozen map misses at 5% in every window": not any(w["met"] for w in windows),
    "blind better fed in all switched worlds": all(R(s, "blind") < 1 for s in switched),
    "world 59 is one of two always-sensing worlds with blind better fed": [s for s in always if R(s, "blind") < 1] == [59, 62],
    "kept up in the first 20 meals exactly outside 51 to 55": [s for s in SEEDS if d20[s, "food"] >= -1] == list(always),
    "no verdict depends on world 51": all(stand[c]["worlds"] + (1 if not ok(c, [51]) else 0) < 12 for c in ("live", "frozen")),
    "both controls pass without world 51": all(sum(s not in off for s in SEEDS if s != 51) >= 12 for off in (no_pin, twin_off)),
    "two bets wrong and two right, as stated": not stand["frozen"]["met"] and not stand["live"]["met"] and not stand["flat"]["met"] and max(abs(d20[s, "frozen"]) for s in SEEDS) < 1,
    "verification record names 15 valid worlds": "All 15 worlds are valid" in VERIFY and all(v["valid"] for v in score["worlds"]),
}
bad = [t for text, t in CLAIMS if t not in text] + [k for k, v in FACTS.items() if not v]
print(f"{len(CLAIMS)} quoted passages and {len(FACTS)} statements checked;", "all agree" if not bad else "PROBLEMS:")
for b in bad:
    print("  ", b)
sys.exit(1 if bad else 0)
