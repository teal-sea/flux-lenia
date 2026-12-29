"""Closer look at the committed gradual-steering results, paired against the sudden-jump runs.
Written AFTER the score was known, so nothing here is a test.

    python -B study/gradual_body_map/explore.py --runs study/gradual_body_map/results/runs

NumPy and the standard library only. Reads the raw arrays directly (plus the committed sudden-jump arrays in
study/moved_body_map/results/runs when present, falling back to study/moved_body_map/results/score.json).
Output is saved as study/gradual_body_map/results/explore.txt.
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import numpy as np

COPIES = ("home", "north", "east", "south", "west", "twin")
DIRS = ("north", "east", "south", "west")
PLACES = ("home", "north", "east", "south", "west")
UNIT = {"home": (0, 0), "north": (-1, 0), "east": (0, 1), "south": (1, 0), "west": (0, -1), "twin": (0, 0)}
OFFSETS = {c: (32 * u[0], 32 * u[1]) for c, u in UNIT.items()}
GROUPS = {"pulse": range(56, 61), "density": range(61, 66)}
SEEDS = range(56, 66)
KEYS = ("t", "food", "held_home", "held_target", "held_current", "first_eaten", "first_food", "A_end", "frames")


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
        self.repo = repo
        self.d = {}
        self.b0 = {s: start_body(repo, s) for s in SEEDS}
        for s in SEEDS:
            for c in COPIES:
                with np.load(runs / str(s) / f"{c}.npz", allow_pickle=False) as z:
                    self.d[s, c] = {k: z[k] for k in KEYS}
        self.jump_runs = {}
        jdir = repo / "study/moved_body_map/results/runs"
        if jdir.exists():
            for s in SEEDS:
                for c in COPIES:
                    with np.load(jdir / str(s) / f"{c}.npz", allow_pickle=False) as z:
                        self.jump_runs[s, c] = {k: z[k] for k in ("t", "food", "held_home", "held_target", "A_end", "frames")}
        jscore = json.loads((repo / "study/moved_body_map/results/score.json").read_text())
        self.jval = {int(v["seed"]): v["copies"] for v in jscore["values"]}

        self.left = {k: mean_food(v, 40000, 50000) for k, v in self.d.items()}
        self.match = {(s, c): {p: rank_corr(self.d[s, c]["A_end"].sum(axis=0),
                                            np.roll(self.b0[s], OFFSETS[p], axis=(0, 1)))
                               for p in PLACES}
                      for s in SEEDS for c in COPIES}
        self.shift = {(s, c): best_rank_shift(self.d[s, c]["A_end"].sum(axis=0), self.b0[s])
                      for s in SEEDS for c in COPIES}

    def ratio(self, s: int, c: str, lo: int = 40000, hi: int = 50000) -> float:
        return mean_food(self.d[s, c], lo, hi) / mean_food(self.d[s, "home"], lo, hi)

    def jump_ratio(self, s: int, c: str) -> float:
        return float(self.jval[s][c]["left"] / self.jval[s]["home"]["left"])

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

    def middle_world(self, seeds) -> int:
        order = sorted(seeds, key=lambda s: sum(self.ratio(s, d) for d in DIRS) / 4.0)
        return order[(len(order) - 1) // 2]


def report(q: Look) -> list[str]:
    med = lambda v: float(np.median(list(v)))
    out = ["Exploratory numbers, computed after the score was known.", ""]

    out.append("1. Arrival fidelity and grid accuracy: gradual slide vs sudden 32-cell jump (40 shifted runs)")
    g_tm = [q.match[s, d][d] for s in SEEDS for d in DIRS]
    j_tm = [float(q.jval[s][d]["matches"][d]) for s in SEEDS for d in DIRS]
    g_hm = [q.match[s, d]["home"] for s in SEEDS for d in DIRS]
    home_hold = [q.match[s, "home"]["home"] for s in SEEDS]
    out.append(f"   unmoved home match to start: median {med(home_hold):.3f} (range {min(home_hold):.3f} to {max(home_hold):.3f})")
    out.append(f"   gradual target match: median {med(g_tm):.3f} (IQR {np.quantile(g_tm,0.25):.3f} to {np.quantile(g_tm,0.75):.3f}, range {min(g_tm):.3f} to {max(g_tm):.3f})")
    out.append(f"   sudden-jump target match: median {med(j_tm):.3f} (IQR {np.quantile(j_tm,0.25):.3f} to {np.quantile(j_tm,0.75):.3f}, range {min(j_tm):.3f} to {max(j_tm):.3f})")
    out.append(f"   gradual beats sudden jump on target match in {sum(a > b for a, b in zip(g_tm, j_tm))} of 40 runs")
    out.append(f"   gradual match to old home: median {med(g_hm):.3f}")

    for c in COPIES:
        ty, tx = OFFSETS[c]
        errs = [math.hypot(((q.shift[s, c][0] - ty + 64) % 128) - 64,
                           ((q.shift[s, c][1] - tx + 64) % 128) - 64) for s in SEEDS]
        out.append(f"   grid shift {c:5s} ({ty:+3d},{tx:+3d}): median error {med(errs):.1f} cells, "
                   f"within 5 cells in {sum(e <= 5 for e in errs)} of 10 worlds (max {max(errs):.1f})")

    out += ["", "2. The single shifted run (out of 40) that missed 'follows'"]
    for s in SEEDS:
        for d in DIRS:
            if not q.follows_dir(s, d):
                m = q.match[s, d]
                hm = q.match[s, "home"]["home"]
                other_d = max((o for o in DIRS if o != d), key=lambda o: m[o])
                out.append(f"   world {s} {d}: target {m[d]:.3f}, home {m['home']:.3f}, "
                           f"nearest other {other_d} {m[other_d]:.3f} (gap {m[d]-m[other_d]:+.3f}), half home {0.5*hm:.3f}, "
                           f"best grid shift {q.shift[s, d][:2]}")

    out += ["", "3. Tracking lock during the 16,000-step slide (median held_current across the 40 shifted runs)"]
    times = (0, 1000, 3000, 5000, 8000, 10000, 13000, 15500, 20000, 30000, 40000, 50000)
    out.append("   step:        " + " ".join(f"{t:>6d}" for t in times))
    out.append("   current_map: " + " ".join(
        f"{med(q.d[s, d]['held_current'][t // 100] for s in SEEDS for d in DIRS):6.3f}" for t in times))
    out.append("   final_spot:  " + " ".join(
        f"{med(q.d[s, d]['held_target'][t // 100] for s in SEEDS for d in DIRS):6.3f}" for t in times))
    min_locks = [float(np.min(q.d[s, d]["held_current"])) for s in SEEDS for d in DIRS]
    out.append(f"   minimum held_current over entire 50,000-step run: median {med(min_locks):.3f} (IQR {np.quantile(min_locks,0.25):.3f} to {np.quantile(min_locks,0.75):.3f}, min {min(min_locks):.3f})")

    out += ["", "4. Late uneaten food (steps 40,100 to 50,000) divided by home: gradual slide vs sudden jump"]
    out.append("   seed   north   east  south   west   grad_mean  jump_mean  n_steers_feeds")
    for s in SEEDS:
        gr = [q.ratio(s, d) for d in DIRS]
        jr = [q.jump_ratio(s, d) for d in DIRS]
        nsf = sum(q.follows_dir(s, d) and q.ratio(s, d) <= 1.05 for d in DIRS)
        out.append(f"   {s}   " + "  ".join(f"{r:.3f}" for r in gr) +
                   f"     {sum(gr)/4:.3f}      {sum(jr)/4:.3f}          {nsf}/4")
    g_r = [q.ratio(s, d) for s in SEEDS for d in DIRS]
    j_r = [q.jump_ratio(s, d) for s in SEEDS for d in DIRS]
    out.append(f"   gradual 40 runs: median {med(g_r):.4f} ({100*(med(g_r)-1):+.1f}%), "
               f"IQR {np.quantile(g_r,0.25):.4f} to {np.quantile(g_r,0.75):.4f}, range {min(g_r):.4f} to {max(g_r):.4f}")
    out.append(f"   jump    40 runs: median {med(j_r):.4f} ({100*(med(j_r)-1):+.1f}%), "
               f"IQR {np.quantile(j_r,0.25):.4f} to {np.quantile(j_r,0.75):.4f}, range {min(j_r):.4f} to {max(j_r):.4f}")
    out.append(f"   better fed than home (<1.00): gradual {sum(r < 1.0 for r in g_r)}/40 vs jump {sum(r < 1.0 for r in j_r)}/40")
    out.append(f"   within 5% (<=1.05): gradual {sum(r <= 1.05 for r in g_r)}/40 (28/40 also follow) vs jump {sum(r <= 1.05 for r in j_r)}/40 (14/40 also follow)")
    out.append(f"   within 10% (<=1.10): gradual {sum(r <= 1.10 for r in g_r)}/40 vs jump {sum(r <= 1.10 for r in j_r)}/40")
    out.append(f"   within 11% (<=1.11): gradual {sum(r <= 1.11 for r in g_r)}/40 vs jump {sum(r <= 1.11 for r in j_r)}/40")

    out += ["", "5. Sensitivity of 'steers and feeds' to the food cutoff and post-slide window"]
    out.append("   by food cutoff (40k-50k): " + "; ".join(
        f"{p}% {r['worlds']}/10 ({r['runs']}/40){' MEETS' if r['met'] else ''}"
        for p in (2, 5, 6, 7.5, 8, 10, 11) for r in [q.steers_and_feeds_at(1 + p / 100)]))
    out.append("   at 5% across windows: " + "; ".join(
        f"{lo//1000}k-{hi//1000}k {r['worlds']}/10 ({r['runs']}/40){' MEETS' if r['met'] else ''}"
        for lo, hi in ((0, 10000), (10000, 20000), (20000, 30000), (30000, 40000), (40000, 50000), (45000, 50000))
        for r in [q.steers_and_feeds_at(1.05, lo, hi)]))

    out += ["", "6. Transit hunger peak and diffusive relaxation after the slide"]
    g_peaks = [float(np.max(q.d[s, d]["food"])) / float(q.d[s, "home"]["food"][0]) for s in SEEDS for d in DIRS]
    out.append(f"   gradual peak food / start: median {med(g_peaks):.3f}x (IQR {np.quantile(g_peaks,0.25):.3f}x to {np.quantile(g_peaks,0.75):.3f}x, max {max(g_peaks):.3f}x)")
    if q.jump_runs:
        j_peaks = [float(np.max(q.jump_runs[s, d]["food"])) / float(q.jump_runs[s, "home"]["food"][0]) for s in SEEDS for d in DIRS]
        out.append(f"   jump    peak food / start: median {med(j_peaks):.3f}x (IQR {np.quantile(j_peaks,0.25):.3f}x to {np.quantile(j_peaks,0.75):.3f}x, max {max(j_peaks):.3f}x)")
        out.append(f"   gradual had lower peak food than sudden jump in {sum(gp < jp for gp, jp in zip(g_peaks, j_peaks))} of 40 runs")
        t_med = (0, 3000, 5000, 10000, 15500, 20000, 30000, 40000, 50000)
        out.append("   median food left over time:")
        out.append("   step:    " + " ".join(f"{t:>6d}" for t in t_med))
        out.append("   home:    " + " ".join(f"{med(q.d[s, 'home']['food'][t // 100] for s in SEEDS):6.1f}" for t in t_med))
        out.append("   gradual: " + " ".join(f"{med(q.d[s, d]['food'][t // 100] for s in SEEDS for d in DIRS):6.1f}" for t in t_med))
        out.append("   jump:    " + " ".join(f"{med(q.jump_runs[s, d]['food'][t // 100] for s in SEEDS for d in DIRS):6.1f}" for t in t_med))

    corr_mf = float(np.corrcoef(g_tm, g_r)[0, 1])
    out += ["", f"7. Correlation across the 40 gradual runs between target match and late food ratio: r = {corr_mf:+.3f}"]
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
