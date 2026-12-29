"""Do the two independently written pass rules agree? Made-up result sets only, many of them exactly on a cutoff."""
import importlib.util, sys
import numpy as np
def load(name, path):
    s = importlib.util.spec_from_file_location(name, path); m = importlib.util.module_from_spec(s); s.loader.exec_module(m); return m
S, C = load("score_a", sys.argv[1]), load("rules_b", sys.argv[2]); rng = np.random.default_rng(20261225)
group = lambda s: "reversal" if s <= 55 else "pulse" if s <= 60 else "density"
KEYS = {"live_better": "live_better_than_frozen", "frozen_better": "frozen_better_than_live", "only_live_stays": "only_live_stays", "only_frozen_stays": "only_frozen_stays"}
F20 = {"live_minus_food_ok": "first20_live_food", "live_minus_frozen_ok": "first20_live_frozen", "live_minus_blind_ok": "first20_live_blind"}
NAME = {"pass": "stands in", "fail": "does not stand in", "undetermined": "undetermined, invalid worlds"}
READ = {None: "not decided", "both": "a body map does the job and it need not be refreshed", "only frozen": "the creature needs an outside record that stays put, which the food provides",
        "only live": "it needs a current map", "neither": "real food carries something a body-shaped map does not"}
def case():
    good, inv = rng.choice([.6, .8, .9, .97]), rng.choice([0, 0, .05, .2]); worlds = []
    for s in range(51, 66):
        food = float(rng.uniform(240, 300)); hf = float(rng.choice([.9, .84, .95, .7])); hb = float(rng.choice([.5, .24, .7, hf - .2, hf - .1])) if rng.random() < .5 else float(rng.uniform(-.1, .5))
        c = {"food": (food, hf), "blind": (food * float(rng.choice([1, 1.05, .95, 1.3])), hb)}
        c["twin"] = (food * float(rng.choice([1, 1.05, .95, 1.001])) if rng.random() < .3 else food, hf - float(rng.choice([0, .5, .51, .1])) * (hf - hb))
        for n in ("live", "frozen", "flat"):
            ok = rng.random() < (good if n != "flat" else .5)
            c[n] = (float(rng.choice([1.05 * food, food, .95 * food, food * 1.02])) if ok else food * float(rng.choice([1.05 + 1e-12, 1.2, 1.4, 1.0])),
                    float(rng.choice([(hf + hb) / 2, hf, hf * .98])) if ok else float(rng.choice([(hf + hb) / 2 - 1e-12, hb, hf])))
        if rng.random() < .3: c["frozen"] = (1.05 * c["live"][0], c["frozen"][1])
        base = float(rng.uniform(.004, .009)); q = {n: base + float(rng.choice([0, 1e-6, -1e-6, 5e-6, -3e-5])) for n in c}
        worlds.append(dict(seed=s, group=group(s), valid=bool(rng.random() >= inv), copies={n: dict(left=v[0], held_end=v[1], first20=q[n], s20=q[n], course={}) for n, v in c.items()}))
    return worlds
bad, verdicts, n = 0, {}, int(sys.argv[3])
for i in range(n):
    w = case(); a, b = S.evaluate(w), C.summarize(w); m = []
    for k in ("live", "frozen", "flat"):
        r = a["primary"] if k == "live" else a[k]; t = b["counts"][f"{k}_stands_in"]
        m += [(NAME.get(r["verdict"], r["verdict"]), b["verdicts"][k]), (r["count"], t["count"]), (r["by_group"], {g: x["count"] for g, x in t["groups"].items()}), (r["fed"]["met"], b["counts"][f"{k}_fed"]["meets"])]
    m += [(a["controls"]["c1_pinning_visible"]["met"], b["controls"]["C1"]), (a["controls"]["c2_noise"]["met"], b["controls"]["C2"]), (a["primary"]["wording"], b["wording"]), (READ[a["reading"]], b["reading"]),
          (a["blindness"]["met"], b["counts"]["blind_worse_than_live"]["meets"])]
    m += [((a["updating"][x]["count"], a["updating"][x]["met"]), (b["counts"][y]["count"], b["counts"][y]["meets"])) for x, y in KEYS.items()] + [((a["first20"][x]["count"], a["first20"][x]["met"]), (b["counts"][y]["count"], b["counts"][y]["meets"])) for x, y in F20.items()]
    d = [(j, x, y) for j, (x, y) in enumerate(m) if x != y]; bad += bool(d); verdicts[b["verdicts"]["live"]] = verdicts.get(b["verdicts"]["live"], 0) + 1
    if d and bad <= 5: print("DIFFER", i, d[:4])
print("result sets", n, "disagreements", bad, "| live verdicts covered", verdicts)
sys.exit(1 if bad else 0)
