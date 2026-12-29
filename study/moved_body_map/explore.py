"""Closer look at the committed results. Written AFTER the score was known, so nothing here is a test.

    python -B study/moved_body_map/explore.py --runs study/moved_body_map/results/runs

NumPy and the standard library only. Reads the raw arrays directly, not score.json. Its output is saved as
results/explore.txt. Seeds 56 to 60 are the pulse worlds and seeds 61 to 65 are the density worlds; all ten
had the food sensor switched on throughout their 300,000-step history.
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np

COPIES = ("home", "north", "east", "south", "west", "twin")
DIRS = ("north", "east", "south", "west")
PLACES = ("home", "north", "east", "south", "west")
OFFSETS = {"home": (0, 0), "north": (-32, 0), "east": (0, 32), "south": (32, 0), "west": (0, -32), "twin": (0, 0)}
GROUPS = {"pulse": range(56, 61), "density": range(61, 66)}
SEEDS = range(56, 66)
KEYS = ("t", "food", "held_home", "held_target", "first_eaten", "first_food", "A_end", "frames")


def average_ranks(x) -> np.ndarray:
    _, inv, cnt = np.unique(np.ravel(x), return_inverse=True, return_counts=True)
    return (np.cumsum(cnt) - (cnt - 1) / 2.0)[inv.ravel()]


def rank_corr(x, y) -> float:
    a, b = average_ranks(x), average_ranks(y)
    a, b = a - a.mean(), b - b.mean()
    return float(a @ b) / math.sqrt(float(a @ a) * float(b @ b))


def start_body(repo: Path, seed: int) -> np.ndarray:
    base, arm = ((repo / "study/reached_flow/inputs/pulse/results/modal-56-60", "always")
                 if seed <= 60 else (repo / "density/results/modal-61-65", "normal_on"))
    with np.load(base / "records" / str(seed) / f"{arm}.npz", allow_pickle=False) as z:
        return np.asarray(z["A"], dtype="<f8").sum(axis=0)


def mean_food(d, lo, hi) -> float:
    keep = (d["t"] > lo) & (d["t"] <= hi)
    return math.fsum(d["food"][keep]) / int(keep.sum())


def best_rank_shift(body_end: np.ndarray, b0: np.ndarray) -> tuple[int, int, float]:
    """Grid shift (dy, dx) in [-64, 63]^2 maximizing rank correlation of body_end with roll(b0, (dy, dx))."""
    r0 = average_ranks(b0).reshape(b0.shape)
    r1 = average_ranks(body_end).reshape(body_end.shape)
    r0, r1 = r0 - r0.mean(), r1 - r1.mean()
    denom = math.sqrt(float((r0 * r0).sum()) * float((r1 * r1).sum()))
    cc = np.fft.irfft2(np.fft.rfft2(r1) * np.conj(np.fft.rfft2(r0)), s=b0.shape) / denom
    by, bx = np.unravel_index(int(np.argmax(cc)), cc.shape)
    sy = int(by) if by < 64 else int(by) - 128
    sx = int(bx) if bx < 64 else int(bx) - 128
    return sy, sx, float(cc[by, bx])


class Look:
    def __init__(self, runs: Path):
        repo = Path(__file__).resolve().parents[2]
        self.d = {}
        self.b0 = {s: start_body(repo, s) for s in SEEDS}
        for s in SEEDS:
            for c in COPIES:
                with np.load(runs / str(s) / f"{c}.npz", allow_pickle=False) as z:
                    self.d[s, c] = {k: z[k] for k in KEYS}
        self.left = {k: mean_food(v, 40000, 50000) for k, v in self.d.items()}
        self.match = {(s, c): {p: rank_corr(self.d[s, c]["A_end"].sum(axis=0),
                                            np.roll(self.b0[s], OFFSETS[p], axis=(0, 1)))
                               for p in PLACES}
                      for s in SEEDS for c in COPIES}
        self.shift = {(s, c): best_rank_shift(self.d[s, c]["A_end"].sum(axis=0), self.b0[s])
                      for s in SEEDS for c in COPIES}

    def ratio(self, s: int, c: str, lo: int = 40000, hi: int = 50000) -> float:
        return mean_food(self.d[s, c], lo, hi) / mean_food(self.d[s, "home"], lo, hi)

    def follows_dir(self, s: int, d: str) -> bool:
        m = self.match[s, d]
        hm = self.match[s, "home"]["home"]
        other = max(m[o] for o in DIRS if o != d)
        return (m[d] - m["home"] >= 0.20) and (m[d] - other >= 0.10) and (m[d] >= 0.5 * hm)

    def steers_and_feeds_at(self, bar: float = 1.05, lo: int = 40000, hi: int = 50000) -> dict:
        ok_w = {}
        ok_runs = 0
        for s in SEEDS:
            n = sum(self.follows_dir(s, d) and self.ratio(s, d, lo, hi) <= bar for d in DIRS)
            ok_runs += n
            ok_w[s] = n >= 3
        by = {g: sum(ok_w[s] for s in seeds) for g, seeds in GROUPS.items()}
        tot = sum(ok_w.values())
        return {"worlds": tot, "runs": ok_runs, "by_group": by,
                "met": tot >= 8 and all(v >= 3 for v in by.values())}

    def crossover_step(self, s: int, d: str) -> int | None:
        """First recorded step t where held_target > held_home and stays above at T."""
        v = self.d[s, d]
        if v["held_target"][-1] <= v["held_home"][-1]:
            return None
        for t, hh, ht in zip(v["t"], v["held_home"], v["held_target"]):
            if ht > hh:
                return int(t)
        return None

    def middle_world(self, seeds) -> int:
        """Lower-median world ranked by mean shifted-copy food ratio; picks figure worlds without looking."""
        order = sorted(seeds, key=lambda s: sum(self.ratio(s, d) for d in DIRS) / 4.0)
        return order[(len(order) - 1) // 2]


def report(q: Look) -> list[str]:
    med = lambda v: float(np.median(list(v)))
    out = ["Exploratory numbers, computed after the score was known.", ""]

    out.append("1. Match to the shifted map vs match to the old home after 50,000 steps (40 shifted runs)")
    t_matches = [q.match[s, d][d] for s in SEEDS for d in DIRS]
    h_matches = [q.match[s, d]["home"] for s in SEEDS for d in DIRS]
    home_hold = [q.match[s, "home"]["home"] for s in SEEDS]
    out.append(f"   unmoved home match to start: median {med(home_hold):.3f} (range {min(home_hold):.3f} to {max(home_hold):.3f})")
    out.append(f"   shifted copies match to their own target: median {med(t_matches):.3f} (range {min(t_matches):.3f} to {max(t_matches):.3f})")
    out.append(f"   shifted copies match to old home: median {med(h_matches):.3f} (range {min(h_matches):.3f} to {max(h_matches):.3f})")
    out.append(f"   target match exceeds home match in {sum(tm > hm for tm, hm in zip(t_matches, h_matches))} of 40 shifted runs")

    out += ["", "2. The 4 shifted runs (out of 40) that missed the written 'follows' rule"]
    for s in SEEDS:
        for d in DIRS:
            if not q.follows_dir(s, d):
                m = q.match[s, d]
                hm = q.match[s, "home"]["home"]
                other_d = max((o for o in DIRS if o != d), key=lambda o: m[o])
                out.append(f"   world {s} {d:5s}: target {m[d]:.3f}, home {m[ 'home']:.3f} (gap {m[d]-m['home']:+.3f}), "
                           f"nearest other {other_d} {m[other_d]:.3f} (gap {m[d]-m[other_d]:+.3f}), half home {0.5*hm:.3f}")

    out += ["", "3. Best 2D rank-correlation grid shift (dy, dx) of final body vs starting body"]
    for c in COPIES:
        ty, tx = OFFSETS[c]
        errs = [math.hypot(((q.shift[s, c][0] - ty + 64) % 128) - 64,
                           ((q.shift[s, c][1] - tx + 64) % 128) - 64) for s in SEEDS]
        out.append(f"   {c:5s} target ({ty:+3d},{tx:+3d}): median error {med(errs):.1f} cells, "
                   f"within 5 cells in {sum(e <= 5 for e in errs)} of 10 worlds (max {max(errs):.1f})")

    out += ["", "4. Crossover time (first step where match to shifted map overtakes match to old home)"]
    crosses = [q.crossover_step(s, d) for s in SEEDS for d in DIRS]
    valid_c = [c for c in crosses if c is not None]
    out.append(f"   crossed over in {len(valid_c)} of 40 shifted runs: median step {int(med(valid_c))}, "
               f"interquartile {int(np.quantile(valid_c, 0.25))} to {int(np.quantile(valid_c, 0.75))}, "
               f"range {min(valid_c)} to {max(valid_c)}")

    out += ["", "5. Food left uneaten in the last fifth (40,100 to 50,000), divided by unmoved home (1.000 = same)"]
    out.append("   seed   north   east  south   west   twin   mean_shift")
    for s in SEEDS:
        rs = [q.ratio(s, d) for d in DIRS]
        out.append(f"   {s}   " + "  ".join(f"{r:.3f}" for r in rs) + f"  {q.ratio(s, 'twin'):.3f}     {sum(rs)/4:.3f}")
    all_r = [q.ratio(s, d) for s in SEEDS for d in DIRS]
    out.append(f"   40 shifted runs: median {med(all_r):.4f} ({100*(med(all_r)-1):+.1f}%), "
               f"IQR {np.quantile(all_r, 0.25):.4f} to {np.quantile(all_r, 0.75):.4f}, "
               f"range {min(all_r):.4f} to {max(all_r):.4f}")
    out.append(f"   better fed than home (<1.00): {sum(r < 1.0 for r in all_r)} of 40; "
               f"within 5%: {sum(r <= 1.05 for r in all_r)} of 40; within 10%: {sum(r <= 1.10 for r in all_r)} of 40; "
               f"within 15%: {sum(r <= 1.15 for r in all_r)} of 40")

    out += ["", "6. Sensitivity of 'steers and feeds' to the food cutoff and averaging window"]
    out.append("   by food cutoff (40k-50k): " + "; ".join(
        f"{p}% {r['worlds']}/10 ({r['runs']}/40){' MEETS' if r['met'] else ''}"
        for p in (2, 5, 7.5, 10, 12.5, 15, 20) for r in [q.steers_and_feeds_at(1 + p / 100)]))
    out.append("   at 5% across windows: " + "; ".join(
        f"{lo//1000}k-{hi//1000}k {r['worlds']}/10 ({r['runs']}/40){' MEETS' if r['met'] else ''}"
        for lo, hi in ((0, 10000), (10000, 20000), (20000, 30000), (30000, 40000), (40000, 50000))
        for r in [q.steers_and_feeds_at(1.05, lo, hi)]))

    out += ["", "7. Food bump during transit vs after arrival (median food left across all 10 worlds)"]
    times = (0, 1000, 3000, 5000, 10000, 20000, 30000, 40000, 50000)
    out.append("   steps:  " + " ".join(f"{t:>7d}" for t in times))
    out.append("   home:   " + " ".join(f"{med(q.d[s, 'home']['food'][t // 100] for s in SEEDS):7.1f}" for t in times))
    out.append("   shifts: " + " ".join(
        f"{med(q.d[s, d]['food'][t // 100] for s in SEEDS for d in DIRS):7.1f}" for t in times))
    peaks = [max(q.d[s, d]["food"] / q.d[s, "home"]["food"][0]) for s in SEEDS for d in DIRS]
    out.append(f"   peak food during run vs start: shifted median {med(peaks):.2f}x (max {max(peaks):.2f}x)")

    # Relationship between crispness of arrival and feeding cost across the 40 runs
    corr_mf = np.corrcoef(t_matches, all_r)[0, 1]
    out += ["", f"8. Correlation across the 40 shifted runs between target match and food ratio: r = {corr_mf:+.3f}"]
    out.append("   Middle worlds picked for figures: " +
               ", ".join(f"{g} {q.middle_world(seeds)}" for g, seeds in GROUPS.items()))
    return out


def main(argv) -> int:
    if len(argv) != 2 or argv[0] != "--runs":
        raise SystemExit(__doc__)
    print("\n".join(report(Look(Path(argv[1])))))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
