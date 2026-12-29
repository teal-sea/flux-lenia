"""Every number and verdict of the scorer against the independent checker's own values.

usage: python3 -I compare_scores.py score.json check-all.json
"""
import json
import sys

S, C = (json.load(open(p)) for p in sys.argv[1:3])
COPIES = ("food", "live", "frozen", "flat", "blind", "twin")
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


pw = C["per_world"]
pw = {int(k): v for k, v in pw.items()} if isinstance(pw, dict) else {int(w["seed"]): w for w in pw}
assert sorted(pw) == list(range(51, 66)) == [v["seed"] for v in S["values"]]
first = pw[51]
print("checker per-world keys:", list(first)[:12])
for v in S["values"]:
    w = pw[v["seed"]]
    for c in COPIES:
        a, b = v["copies"][c], (w["copies"][c] if "copies" in w else {k: w[k][c] for k in ("left", "held_end", "s20")})
        num(f"{v['seed']} {c} left", a["left"], b["left"])
        num(f"{v['seed']} {c} held_end", a["held_end"], b["held_end"])
        num(f"{v['seed']} {c} first20", a["first20"], b["s"])
        for t, q in a["course"].items():
            if "course" in b:
                num(f"{v['seed']} {c} held@{t}", q["held"], b["course"][t]["held"])
                num(f"{v['seed']} {c} food@{t}", q["food"], b["course"][t]["food"])
counts = C["summary"]["counts"]
for name, r in (("live", S["primary"]), ("frozen", S["frozen"]), ("flat", S["flat"])):
    k = counts[f"{name}_stands_in"]
    same(f"{name} count", r["count"], k["count"])
    same(f"{name} groups", r["by_group"], {g: x["count"] for g, x in k["groups"].items()})
    same(f"{name} fed", (r["fed"]["count"], r["fed"]["met"]), (counts[f"{name}_fed"]["count"], counts[f"{name}_fed"]["meets"]))
    same(f"{name} verdict", {"pass": "stands in", "fail": "does not stand in"}[r["verdict"]], C["summary"]["verdicts"][name])
for a, b in (("live_better", "live_better_than_frozen"), ("frozen_better", "frozen_better_than_live"), ("only_live_stays", "only_live_stays"), ("only_frozen_stays", "only_frozen_stays")):
    same(a, (S["updating"][a]["count"], S["updating"][a]["met"]), (counts[b]["count"], counts[b]["meets"]))
same("blindness", (S["blindness"]["count"], S["blindness"]["met"]), (counts["blind_worse_than_live"]["count"], counts["blind_worse_than_live"]["meets"]))
for a, b in (("live_minus_food_ok", "first20_live_food"), ("live_minus_frozen_ok", "first20_live_frozen"), ("live_minus_blind_ok", "first20_live_blind")):
    same(a, (S["first20"][a]["count"], S["first20"][a]["met"]), (counts[b]["count"], counts[b]["meets"]))
same("C1", (S["controls"]["c1_pinning_visible"]["count"], S["controls"]["c1_pinning_visible"]["met"]), (counts["C1"]["count"], C["summary"]["controls"]["C1"]))
same("C2", (S["controls"]["c2_noise"]["count"], S["controls"]["c2_noise"]["met"]), (counts["C2"]["count"], C["summary"]["controls"]["C2"]))
print("compared", n, "| disagreements", bad[:8] or "none", "| largest relative gap %.1e" % worst)
sys.exit(1 if bad else 0)
