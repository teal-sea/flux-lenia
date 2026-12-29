"""Closer look at the committed results. Written AFTER the score was known, so nothing here is a test.

    python -B study/live_body_map/explore.py --runs study/live_body_map/results/runs

NumPy and the standard library only. Reads the arrays directly, not score.json. The output is kept as
results/explore.txt. "Always sensing" is seeds 56 to 65, "switched" is seeds 51 to 55, whose creatures
lived 150,000 steps without the food sensor and then 150,000 with it.
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np

COPIES = ("food", "live", "frozen", "flat", "blind", "twin")
SETS = {"switched": range(51, 56), "always sensing": range(56, 66)}
GROUPS = {"reversal": range(51, 56), "pulse": range(56, 61), "density": range(61, 66)}
SEEDS = range(51, 66)
KEYS = ("t", "food", "held", "eaten", "first_eaten", "first_food")


def load(runs: Path) -> dict:
    out = {}
    for s in SEEDS:
        for c in COPIES:
            with np.load(runs / str(s) / f"{c}.npz", allow_pickle=False) as z:
                out[s, c] = {k: z[k] for k in KEYS}
    return out


def mean_food(d, lo, hi) -> float:
    keep = (d["t"] > lo) & (d["t"] <= hi)
    return math.fsum(d["food"][keep]) / int(keep.sum())


class Look:
    def __init__(self, runs: Path):
        self.d = load(runs)
        self.left = {k: mean_food(v, 40000, 50000) for k, v in self.d.items()}
        self.held = {k: float(v["held"][-1]) for k, v in self.d.items()}

    def ratio(self, s, c) -> float:
        return self.left[s, c] / self.left[s, "food"]

    def stands(self, copy, bar=1.05, lo=40000, hi=50000) -> dict:
        ok = {}
        for s in SEEDS:
            fed = mean_food(self.d[s, copy], lo, hi) <= bar * mean_food(self.d[s, "food"], lo, hi)
            ok[s] = fed and self.held[s, copy] >= (self.held[s, "food"] + self.held[s, "blind"]) / 2
        by = [sum(ok[s] for s in g) for g in GROUPS.values()]
        return {"worlds": sum(ok.values()), "by_group": by, "met": sum(ok.values()) >= 12 and min(by) >= 3}

    def middle_world(self, seeds) -> int:
        """The world with the (lower) median food ratio of the frozen copy; used to pick pictures."""
        order = sorted(seeds, key=lambda s: self.ratio(s, "frozen"))
        return order[(len(order) - 1) // 2]


def report(q: Look) -> list[str]:
    med = lambda v: float(np.median(list(v)))
    out = ["Exploratory numbers, computed after the score was known.", ""]
    out.append("1. Food left uneaten in the last fifth of the run, compared with real sensing (1.000 = same, higher = worse fed)")
    out.append("   seed   live  frozen   flat  blind   twin")
    for s in SEEDS:
        out.append(f"   {s}  " + "  ".join(f"{q.ratio(s, c):.3f}" for c in COPIES[1:]))
    for name, seeds in SETS.items():
        out.append(f"   median, {name}: " + ", ".join(f"{c} {med(q.ratio(s, c) for s in seeds):.3f}" for c in COPIES[1:]))
    out += ["", "2. Body pattern still matching the start after 50,000 steps (1 = unchanged)"]
    for name, seeds in SETS.items():
        out.append(f"   median, {name}: " + ", ".join(f"{c} {med(q.held[s, c] for s in seeds):.3f}" for c in COPIES[:5]))
    out.append("   frozen holds better than live in %d of 15 worlds" % sum(q.held[s, "frozen"] > q.held[s, "live"] for s in SEEDS))
    for name, seeds in SETS.items():
        out.append(f"   frozen holds better than real food, {name}: %d of {len(seeds)}" % sum(q.held[s, "frozen"] > q.held[s, "food"] for s in seeds))
    out += ["", "3. Worlds where a copy stands in, by food cutoff (written rule: 5%)"]
    for c in ("live", "frozen", "flat"):
        out.append(f"   {c}: " + "; ".join(f"{b}% {r['worlds']} {r['by_group']}{' MEETS' if r['met'] else ''}" for b in (0, 2, 5, 7.5, 10, 15, 20, 30) for r in [q.stands(c, 1 + b / 100)]))
    out += ["", "4. The same at 5%, averaging food over other stretches of the run"]
    for c in ("live", "frozen", "flat"):
        out.append(f"   {c}: " + "; ".join(f"{lo // 1000}k-{hi // 1000}k {r['worlds']} {r['by_group']}{' MEETS' if r['met'] else ''}" for lo, hi in ((10000, 20000), (20000, 30000), (30000, 40000), (40000, 50000), (10000, 50000)) for r in [q.stands(c, 1.05, lo, hi)]))
    out += ["", "5. Live against frozen, food left (above 1 = the updated map left more uneaten)"]
    lf = {s: q.left[s, "live"] / q.left[s, "frozen"] for s in SEEDS}
    out.append("   " + ", ".join(f"{s} {v:.3f}" for s, v in lf.items()))
    out.append(f"   live left more in {sum(v > 1 for v in lf.values())} of 15, by 5% or more in {sum(v >= 1.05 for v in lf.values())}; frozen left 5% or more above live in {sum(1 / v >= 1.05 for v in lf.values())}")
    out += ["", "6. Food left over time, median of the worlds in each set"]
    times = (0, 1000, 3000, 5000, 10000, 20000, 30000, 40000, 50000)
    out.append("   steps: " + " ".join(f"{t:>7d}" for t in times))
    for name, seeds in SETS.items():
        for c in COPIES[:5]:
            out.append(f"   {name:14s} {c:6s} " + " ".join(f"{med(q.d[s, c]['food'][t // 100] for s in seeds):7.0f}" for t in times))
    out += ["", "7. After the sensor is switched off (blind): most food left at any recorded step, against the start"]
    for s in SEEDS:
        f, t = q.d[s, "blind"]["food"], q.d[s, "blind"]["t"]
        out.append(f"   {s}: {f.max() / f[0]:.2f} times the start, at step {int(t[f.argmax()])}")
    for name, seeds in SETS.items():
        out.append(f"   blind left less than real sensing at the end, {name}: {sum(q.ratio(s, 'blind') < 1 for s in seeds)} of {len(seeds)}")
    out += ["", "8. First 20 meals, live minus real sensing (millionths of the food per meal)"]
    s20 = lambda s, c: math.fsum(q.d[s, c]["first_eaten"][:20]) / float(q.d[s, c]["first_food"][0]) / 20
    out.append("   " + ", ".join(f"{s} {1e6 * (s20(s, 'live') - s20(s, 'food')):+.1f}" for s in SEEDS))
    out.append("   largest gap between live and frozen: %.2f" % max(abs(1e6 * (s20(s, "live") - s20(s, "frozen"))) for s in SEEDS))
    out += ["", "9. Average food per cell at the start (the body map always averages %.4f)" % np.linspace(0.012, 0.021, 16384).mean()]
    out.append("   " + ", ".join(f"{s} {q.d[s, 'food']['food'][0] / 16384:.4f}" for s in SEEDS))
    out += ["", "10. Middle worlds used for the pictures: " + ", ".join(f"{name} {q.middle_world(seeds)}" for name, seeds in SETS.items())]
    return out


def main(argv) -> int:
    if len(argv) != 2 or argv[0] != "--runs":
        raise SystemExit(__doc__)
    print("\n".join(report(Look(Path(argv[1])))))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
