"""Compare every verdict, decision boolean and per-world numerical value between score.json and independent-check.json.

    python -B study/moved_body_map/verification/compare_scores.py \
        study/moved_body_map/results/score.json \
        study/moved_body_map/verification/independent-check.json

World 56 is valid in score.json and marked invalid in independent-check.json (its south copy differs by
2.04e-9 against the 1e-9 genome replay bar at a single cell where channel-2 density is 6.7e-61 while total
density is 8.0e-6). Note that independent-check.json still stores the recomputed numerical copy values of
all 10 worlds in worlds[i]["copies"], so all 10 worlds x 6 copies can be compared numerically as well as
every study-level verdict and decision boolean.
"""
import json
import sys

S, C = (json.load(open(p)) for p in sys.argv[1:3])
R = C["recomputed_score"]
COPIES = ("home", "north", "east", "south", "west", "twin")
PLACES = ("home", "north", "east", "south", "west")
DIRS = ("north", "east", "south", "west")
worst, n, bad = 0.0, 0, []


def num(name, a, b):
    global worst, n
    n += 1
    gap = abs(a - b) / max(abs(a), abs(b), 1e-300)
    worst = max(worst, gap)
    if gap > 1e-12:
        bad.append((name, a, b))


def same(name, a, b):
    global n
    n += 1
    if a != b:
        bad.append((name, a, b))


# 1. Every study-level verdict, met boolean and reading
same("c1.met", S["controls"]["c1_home_anchor"]["met"], R["controls"]["c1_home_anchor"]["met"])
same("c2.met", S["controls"]["c2_noise"]["met"], R["controls"]["c2_noise"]["met"])
same("primary.verdict", S["primary"]["verdict"], R["primary"]["verdict"])
same("primary.met", S["primary"]["met"], R["primary"]["met"])
same("steers_and_feeds.verdict", S["steers_and_feeds"]["verdict"], R["steers_and_feeds"]["verdict"])
same("steers_and_feeds.met", S["steers_and_feeds"]["met"], R["steers_and_feeds"]["met"])
same("all_four_follow.met", S["all_four_follow"]["met"], R["all_four_follow"]["met"])
same("first20.met", S["first20"]["home_beats_all_shifts"]["met"], R["first20"]["home_beats_all_shifts"]["met"])
same("reading", S["reading"], R["reading"])
for d in DIRS:
    same(f"{d}.follows.met", S["by_direction"][d]["follows"]["met"], R["by_direction"][d]["follows"]["met"])
    same(f"{d}.steers_and_feeds.met", S["by_direction"][d]["steers_and_feeds"]["met"], R["by_direction"][d]["steers_and_feeds"]["met"])

# 2. All per-world flags on mutually valid worlds (57..65)
sw = {w["seed"]: w for w in S["worlds"]}
rw = {w["seed"]: w for w in R["worlds"]}
same("checker invalid seeds", [s for s, w in rw.items() if not w["valid"]], [56])
for s in range(57, 66):
    for k, v in sw[s].items():
        if k != "directions":
            same(f"world {s} {k}", v, rw[s][k])
    for d in DIRS:
        for k, v in sw[s]["directions"][d].items():
            if isinstance(v, float):
                num(f"world {s} {d} {k}", v, rw[s]["directions"][d][k])
            else:
                same(f"world {s} {d} {k}", v, rw[s]["directions"][d][k])

# 3. Every numerical value across ALL 10 worlds (56..65) and all 6 copies
cw = {w["seed"]: w["copies"] for w in C["worlds"]}
for v in S["values"]:
    s = v["seed"]
    for c in COPIES:
        a, b = v["copies"][c], cw[s][c]
        num(f"{s} {c} left", a["left"], b["left"])
        num(f"{s} {c} first20", a["first20"], b["first20"])
        for p in PLACES:
            num(f"{s} {c} match {p}", a["matches"][p], b["matches"][p])
        for t, q in a["course"].items():
            for fk in ("held_home", "held_target", "food"):
                num(f"{s} {c} {fk}@{t}", q[fk], b["course"][t][fk])

print(f"compared {n} values, flags and verdicts across all 10 worlds | disagreements {bad or 'none'} | largest relative gap {worst:.1e}")
sys.exit(1 if bad else 0)
