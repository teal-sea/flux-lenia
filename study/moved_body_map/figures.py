"""Two pictures of the committed results (needs matplotlib and NumPy).

    python -B study/moved_body_map/figures.py --runs study/moved_body_map/results/runs --out study/moved_body_map/figures

bodies.png: the starting body and the five unperturbed copies (unmoved home plus north, east, south and
west) after 50,000 steps, for the middle world of each group (pulse 60 and density 65, chosen by the rule
in explore.py, not by eye). A faint cyan outline marks the top 15% of the starting body shifted to that
copy's sensor map, showing where the map told the creature to go.
transit.png: across all 10 worlds, how the shifted copies leave the old spot and form at the new spot
(left), and the temporary rise in uneaten food during the crossing (right).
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
    "north": "Moved north (-32, 0)",
    "east": "Moved east (0, +32)",
    "south": "Moved south (+32, 0)",
    "west": "Moved west (0, -32)",
}
COLORS = {
    "home": "#1b1b1b",
    "north": "#2e6fbb",
    "east": "#d1495b",
    "south": "#2a9d8f",
    "west": "#b07d12",
}
GROUP_LABEL = {
    "pulse": "Pulse group",
    "density": "Density group",
}


def _smooth_periodic(x: np.ndarray, sigma: float = 2.2) -> np.ndarray:
    idx = np.minimum(np.arange(x.shape[0]), x.shape[0] - np.arange(x.shape[0]))
    g = np.exp(-0.5 * (idx[:, None] ** 2 + idx[None, :] ** 2) / (sigma ** 2))
    g /= g.sum()
    return np.fft.irfft2(np.fft.rfft2(x) * np.fft.rfft2(g), s=x.shape)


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
                a.set_title(NAMES[c], fontsize=12.2, weight="bold",
                            color=COLORS.get(c, "#1b1b1b"), pad=7)
            if c == "start":
                a.set_xlabel(f"world {seed}\noutline = map spot", fontsize=10.2)
            elif c == "home":
                a.set_xlabel(f"spot match {q.match[seed, c]['home']:.2f}\nfood left: baseline", fontsize=10.2)
            else:
                extra = 100.0 * (q.ratio(seed, c) - 1.0)
                a.set_xlabel(f"spot match {q.match[seed, c][c]:.2f} (old {q.match[seed, c]['home']:.2f})\n"
                             f"food left {extra:+.0f}%", fontsize=9.8)
        row[0].set_ylabel(f"{GROUP_LABEL[gname]}\n(world {seed})", fontsize=11.2, weight="bold")
    fig.suptitle("Shifting the frozen body map 32 cells moves the creature 32 cells (after 50,000 steps)",
                 fontsize=15.0, weight="bold", y=0.98)
    fig.subplots_adjust(left=0.06, right=0.995, top=0.885, bottom=0.095)
    fig.savefig(out / "bodies.png", metadata={"Software": None})
    plt.close(fig)


def transit(q: Look, out: Path) -> None:
    fig, (ax0, ax1) = plt.subplots(1, 2, figsize=(13.4, 5.2), dpi=140)
    t = q.d[56, "home"]["t"][1:]

    # Left panel: pattern match over time
    home_hold = np.median([q.d[s, "home"]["held_home"][1:] for s in SEEDS], axis=0)
    old_spot = np.array([q.d[s, d]["held_home"][1:] for s in SEEDS for d in DIRS])
    new_spot = np.array([q.d[s, d]["held_target"][1:] for s in SEEDS for d in DIRS])

    ax0.plot(t, home_hold, color="#1b1b1b", lw=2.2, ls="--", label="Unmoved map: match to start")
    ax0.fill_between(t, np.quantile(old_spot, 0.25, axis=0), np.quantile(old_spot, 0.75, axis=0),
                     color="#8d99ae", alpha=0.22)
    ax0.plot(t, np.median(old_spot, axis=0), color="#6c757d", lw=2.3,
             label="Moved maps: match to old spot")
    ax0.fill_between(t, np.quantile(new_spot, 0.25, axis=0), np.quantile(new_spot, 0.75, axis=0),
                     color="#2e6fbb", alpha=0.20)
    ax0.plot(t, np.median(new_spot, axis=0), color="#2e6fbb", lw=2.7,
             label="Moved maps: match to shifted spot")
    ax0.axhline(0.0, color="#bbbbbb", lw=0.9, ls=":")
    ax0.set_xscale("log")
    ax0.set_xlim(100, 50000)
    ax0.set_ylim(-0.12, 1.03)
    ax0.set_xticks([100, 1000, 10000, 50000], ["100", "1,000", "10,000", "50,000"])
    ax0.minorticks_off()
    ax0.set_title("Body leaves the old spot and forms at the shifted spot", fontsize=12.3, weight="bold")
    ax0.set_xlabel("steps (log scale)", fontsize=11)
    ax0.set_ylabel("pattern match (rank correlation, median & IQR)", fontsize=11)
    ax0.grid(alpha=0.25)
    ax0.legend(frameon=False, fontsize=10.2, loc="center left")
    for side in ("top", "right"):
        ax0.spines[side].set_visible(False)

    # Right panel: food left uneaten over time
    food_home = np.median([q.d[s, "home"]["food"][1:] for s in SEEDS], axis=0)
    food_shift_all = np.array([q.d[s, d]["food"][1:] for s in SEEDS for d in DIRS])
    ax1.axvspan(40000, 50000, color="#eaeaea", alpha=0.7, label="Scoring window (40k to 50k)")
    for d in DIRS:
        yd = np.median([q.d[s, d]["food"][1:] for s in SEEDS], axis=0)
        ax1.plot(t, yd, color=COLORS[d], lw=1.25, alpha=0.55)
    ax1.fill_between(t, np.quantile(food_shift_all, 0.25, axis=0), np.quantile(food_shift_all, 0.75, axis=0),
                     color="#d1495b", alpha=0.16)
    ax1.plot(t, np.median(food_shift_all, axis=0), color="#d1495b", lw=2.7,
             label="Moved maps (40 runs, median & IQR)")
    ax1.plot(t, food_home, color="#1b1b1b", lw=2.5, label="Unmoved map (10 worlds, median)")
    ax1.set_xscale("log")
    ax1.set_xlim(100, 50000)
    ax1.set_xticks([100, 1000, 10000, 50000], ["100", "1,000", "10,000", "50,000"])
    ax1.minorticks_off()
    ax1.set_title("Uneaten food rises during the crossing, then mostly settles", fontsize=12.3, weight="bold")
    ax1.set_xlabel("steps (log scale)", fontsize=11)
    ax1.set_ylabel("food left uneaten (lower = better fed)", fontsize=11)
    ax1.grid(alpha=0.25)
    ax1.legend(frameon=False, fontsize=10.0, loc="upper left")
    for side in ("top", "right"):
        ax1.spines[side].set_visible(False)

    fig.tight_layout()
    fig.savefig(out / "transit.png", metadata={"Software": None})
    plt.close(fig)


def main(argv) -> int:
    opts = dict(zip(argv[::2], argv[1::2]))
    if set(opts) != {"--runs", "--out"}:
        raise SystemExit(__doc__)
    runs, out = Path(opts["--runs"]), Path(opts["--out"])
    out.mkdir(parents=True, exist_ok=True)
    q = Look(runs)
    bodies(q, runs, out)
    transit(q, out)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
