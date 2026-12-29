"""Two pictures of the committed gradual-steering results, paired against the sudden 32-cell jump.

    python -B study/gradual_body_map/figures.py --runs study/gradual_body_map/results/runs --out study/gradual_body_map/figures

comparison.png: three panels across all 10 worlds (40 shifted runs per method):
  (left) pattern lock during the 15,500-step slide and final arrival fidelity vs the sudden jump,
  (middle) uneaten food over time (eliminating the step-3,000 shock, leaving a smaller diffusive wake),
  (right) late uneaten food relative to the unmoved map across all 40 runs against the +5% bar.
bodies.png: starting body and the five unperturbed copies after 50,000 steps for the middle world of each
group (pulse 57 and density 65, chosen by the rule in explore.py, not by eye), with smooth cyan target outlines.
"""
from __future__ import annotations

import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from explore import DIRS, GROUPS, OFFSETS, SEEDS, Look

SHOW = ("home", "north", "east", "south", "west")
NAMES = {
    "start": "Start (step 0)",
    "home": "Unmoved map",
    "north": "Slid north (-32, 0)",
    "east": "Slid east (0, +32)",
    "south": "Slid south (+32, 0)",
    "west": "Slid west (0, -32)",
}
COLORS = {
    "home": "#1b1b1b",
    "north": "#2e6fbb",
    "east": "#d1495b",
    "south": "#2a9d8f",
    "west": "#b07d12",
}
GROUP_LABEL = {"pulse": "Pulse group", "density": "Density group"}


def _smooth_periodic(x: np.ndarray, sigma: float = 2.2) -> np.ndarray:
    idx = np.minimum(np.arange(x.shape[0]), x.shape[0] - np.arange(x.shape[0]))
    g = np.exp(-0.5 * (idx[:, None] ** 2 + idx[None, :] ** 2) / (sigma ** 2))
    g /= g.sum()
    return np.fft.irfft2(np.fft.rfft2(x) * np.fft.rfft2(g), s=x.shape)


def comparison(q: Look, out: Path) -> None:
    fig, (ax0, ax1, ax2) = plt.subplots(1, 3, figsize=(16.2, 5.1), dpi=140,
                                        gridspec_kw={"width_ratios": [1.12, 1.15, 0.90]})
    t = q.d[56, "home"]["t"][1:]

    # Panel 1: Lock to current sliding map & match to 32-cell target
    g_curr = np.array([q.d[s, d]["held_current"][1:] for s in SEEDS for d in DIRS])
    g_targ = np.array([q.d[s, d]["held_target"][1:] for s in SEEDS for d in DIRS])
    j_targ = np.array([q.jump_runs[s, d]["held_target"][1:] for s in SEEDS for d in DIRS])

    ax0.axvline(15500, color="#777777", lw=1.0, ls=":", label="Slide reaches 32 cells (15.5k)")
    ax0.fill_between(t, np.quantile(g_curr, 0.25, axis=0), np.quantile(g_curr, 0.75, axis=0),
                     color="#2a9d8f", alpha=0.18)
    ax0.plot(t, np.median(g_curr, axis=0), color="#2a9d8f", lw=2.5,
             label="Gradual: match to moving map")
    ax0.fill_between(t, np.quantile(g_targ, 0.25, axis=0), np.quantile(g_targ, 0.75, axis=0),
                     color="#2e6fbb", alpha=0.18)
    ax0.plot(t, np.median(g_targ, axis=0), color="#2e6fbb", lw=2.6,
             label="Gradual: match to 32-cell spot (0.80)")
    ax0.plot(t, np.median(j_targ, axis=0), color="#d1495b", lw=2.2, ls="--",
             label="Sudden jump: match to 32-cell spot (0.59)")
    ax0.set_xscale("log")
    ax0.set_xlim(100, 50000)
    ax0.set_ylim(-0.10, 1.03)
    ax0.set_xticks([100, 1000, 10000, 50000], ["100", "1,000", "10,000", "50,000"])
    ax0.minorticks_off()
    ax0.set_title("Body stays locked and arrives crisper", fontsize=12.0, weight="bold")
    ax0.set_xlabel("steps (log scale)", fontsize=10.8)
    ax0.set_ylabel("pattern match (rank correlation, median & IQR)", fontsize=10.8)
    ax0.grid(alpha=0.25)
    ax0.legend(frameon=True, facecolor="white", framealpha=0.88, edgecolor="none",
               fontsize=9.2, loc=(0.02, 0.38))
    for side in ("top", "right"):
        ax0.spines[side].set_visible(False)

    # Panel 2: Food left uneaten over time
    f_home = np.median([q.d[s, "home"]["food"][1:] for s in SEEDS], axis=0)
    f_grad = np.array([q.d[s, d]["food"][1:] for s in SEEDS for d in DIRS])
    f_jump = np.array([q.jump_runs[s, d]["food"][1:] for s in SEEDS for d in DIRS])

    ax1.axvspan(40000, 50000, color="#e8e8e8", alpha=0.75, label="Scoring window (40k to 50k)")
    ax1.axvline(15500, color="#777777", lw=1.0, ls=":")
    ax1.fill_between(t, np.quantile(f_jump, 0.25, axis=0), np.quantile(f_jump, 0.75, axis=0),
                     color="#d1495b", alpha=0.14)
    ax1.plot(t, np.median(f_jump, axis=0), color="#d1495b", lw=2.3, ls="--",
             label="Sudden 32-cell jump (median & IQR)")
    ax1.fill_between(t, np.quantile(f_grad, 0.25, axis=0), np.quantile(f_grad, 0.75, axis=0),
                     color="#2e6fbb", alpha=0.18)
    ax1.plot(t, np.median(f_grad, axis=0), color="#2e6fbb", lw=2.7,
             label="Gradual slide (1 cell / 500 steps)")
    ax1.plot(t, f_home, color="#1b1b1b", lw=2.3, label="Unmoved map (baseline)")
    ax1.set_xscale("log")
    ax1.set_xlim(100, 50000)
    ax1.set_xticks([100, 1000, 10000, 50000], ["100", "1,000", "10,000", "50,000"])
    ax1.minorticks_off()
    ax1.set_title("Early hunger spike gone; mild wake relaxes", fontsize=12.0, weight="bold")
    ax1.set_xlabel("steps (log scale)", fontsize=10.8)
    ax1.set_ylabel("food left uneaten (lower = better fed)", fontsize=10.8)
    ax1.grid(alpha=0.25)
    ax1.legend(frameon=False, fontsize=9.2, loc="upper left")
    for side in ("top", "right"):
        ax1.spines[side].set_visible(False)

    # Panel 3: Paired late food change (%) across all 40 runs
    rng = np.random.default_rng(42)
    j_pct = np.array([100.0 * (q.jump_ratio(s, d) - 1.0) for s in SEEDS for d in DIRS])
    g_pct = np.array([100.0 * (q.ratio(s, d) - 1.0) for s in SEEDS for d in DIRS])
    jit = rng.uniform(-0.09, 0.09, size=len(j_pct))

    for jp, gp, dj in zip(j_pct, g_pct, jit):
        ax2.plot([0 + dj, 1 + dj], [jp, gp], color="#adb5bd", lw=0.75, alpha=0.55, zorder=1)
    ax2.scatter(np.zeros_like(j_pct) + jit, j_pct, color="#d1495b", s=26, alpha=0.82, zorder=3)
    ax2.scatter(np.ones_like(g_pct) + jit, g_pct, color="#2e6fbb", s=26, alpha=0.85, zorder=3)
    ax2.hlines([np.median(j_pct), np.median(g_pct)], [-0.24, 0.76], [0.24, 1.24],
               colors=["#8c1d2c", "#16467e"], lw=3.0, zorder=4)
    ax2.axhline(5.0, color="#b07d12", lw=1.4, ls="--", label="+5% protocol bar")
    ax2.axhline(0.0, color="#555555", lw=1.0, ls=":", label="0% (same as unmoved)")
    ax2.set_xlim(-0.42, 1.42)
    ax2.set_xticks([0, 1], ["Sudden jump\n(median +5.9%\n2/10 worlds pass)", "Gradual slide\n(median +1.6%\n7/10 worlds pass)"],
                   fontsize=9.8)
    ax2.set_ylabel("late uneaten food vs unmoved (%)", fontsize=10.8)
    ax2.set_title("Late food cost (40 runs each)", fontsize=12.0, weight="bold")
    ax2.grid(axis="y", alpha=0.25)
    ax2.legend(frameon=False, fontsize=9.2, loc="upper right")
    for side in ("top", "right"):
        ax2.spines[side].set_visible(False)

    fig.tight_layout()
    fig.savefig(out / "comparison.png", metadata={"Software": None})
    plt.close(fig)


def bodies(q: Look, runs: Path, out: Path) -> None:
    fig, ax = plt.subplots(2, 6, figsize=(15.4, 6.9), dpi=140,
                           gridspec_kw={"hspace": 0.28, "wspace": 0.06})
    for i, (row, gname) in enumerate(zip(ax, ("pulse", "density"))):
        seed = q.middle_world(GROUPS[gname])
        pics = {}
        for c in SHOW:
            with np.load(runs / str(seed) / f"{c}.npz", allow_pickle=False) as z:
                pics[c], start = z["frames"][-1], z["frames"][0]
        top = float(np.quantile(start, 0.995))
        smooth_start = _smooth_periodic(start.astype(np.float64))
        level = float(np.quantile(smooth_start, 0.82))
        cols = [("start", start), *[(c, pics[c]) for c in SHOW]]
        for a, (c, img) in zip(row, cols):
            a.imshow(img, cmap="magma", vmin=0, vmax=top, interpolation="nearest")
            target_outline = np.roll(smooth_start, (0, 0) if c == "start" else OFFSETS[c], axis=(0, 1))
            a.contour(target_outline, levels=[level], colors=["#5ce1e6"], linewidths=1.05, alpha=0.88)
            a.set_xticks([])
            a.set_yticks([])
            if i == 0:
                a.set_title(NAMES[c], fontsize=12.0, weight="bold",
                            color=COLORS.get(c, "#1b1b1b"), pad=7)
            if c == "start":
                a.set_xlabel(f"world {seed}\noutline = 32-cell spot", fontsize=10.0)
            elif c == "home":
                a.set_xlabel(f"spot match {q.match[seed, c]['home']:.2f}\nfood left: baseline", fontsize=10.0)
            else:
                extra = 100.0 * (q.ratio(seed, c) - 1.0)
                a.set_xlabel(f"spot match {q.match[seed, c][c]:.2f} (jump {q.jval[seed][c]['matches'][c]:.2f})\n"
                             f"food left {extra:+.1f}%", fontsize=9.5)
        row[0].set_ylabel(f"{GROUP_LABEL[gname]}\n(world {seed})", fontsize=11.2, weight="bold")
    fig.suptitle("Sliding the frozen map 1 cell every 500 steps brings the body intact to all four targets",
                 fontsize=14.6, weight="bold", y=0.98)
    fig.subplots_adjust(left=0.06, right=0.995, top=0.885, bottom=0.095)
    fig.savefig(out / "bodies.png", metadata={"Software": None})
    plt.close(fig)


def main(argv) -> int:
    opts = dict(zip(argv[::2], argv[1::2]))
    if set(opts) != {"--runs", "--out"}:
        raise SystemExit(__doc__)
    runs, out = Path(opts["--runs"]), Path(opts["--out"])
    out.mkdir(parents=True, exist_ok=True)
    q = Look(runs)
    comparison(q, out)
    bodies(q, runs, out)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
