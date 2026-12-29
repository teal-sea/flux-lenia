"""Two pictures of the committed results (needs matplotlib as well as NumPy).

    python -B study/live_body_map/figures.py --runs study/live_body_map/results/runs --out study/live_body_map/figures

bodies.png: the starting body and each copy after 50,000 steps, for the middle world of each set. The
world is picked by a rule (median food ratio of the frozen copy, see explore.py), not by eye.
food.png: food left uneaten over time, median of the worlds in each set.
"""
from __future__ import annotations

import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from explore import SETS, Look

NAMES = {"food": "Real food", "live": "Updated body map", "frozen": "Frozen body map",
         "flat": "Flat signal", "blind": "No sensing"}
COLORS = {"food": "#1b1b1b", "live": "#d1495b", "frozen": "#2e6fbb", "flat": "#b08900", "blind": "#8d8d8d"}
WORDS = {"always sensing": "Always had the food sensor", "switched": "Got the food sensor halfway through life"}


def bodies(q: Look, runs: Path, out: Path) -> None:
    fig, ax = plt.subplots(2, 6, figsize=(15, 6.7), dpi=130, gridspec_kw={"hspace": 0.24, "wspace": 0.06})
    for i, (row, name) in enumerate(zip(ax, ("always sensing", "switched"))):
        seed = q.middle_world(SETS[name])
        pics = {}
        for c in NAMES:
            with np.load(runs / str(seed) / f"{c}.npz", allow_pickle=False) as z:
                pics[c], start = z["frames"][-1], z["frames"][0]
        top = float(np.quantile(start, 0.995))
        for a, (c, img) in zip(row, [("start", start), *pics.items()]):
            a.imshow(img, cmap="magma", vmin=0, vmax=top, interpolation="nearest")
            a.set_xticks([])
            a.set_yticks([])
            if i == 0:                                  # one row of titles serves both rows
                a.set_title(NAMES.get(c, "Start"), fontsize=13.5, weight="bold", color=COLORS.get(c, "black"))
            if c == "start":
                a.set_xlabel(f"world {seed}", fontsize=11)
            else:
                extra = 100 * (q.ratio(seed, c) - 1)
                a.set_xlabel(f"match {q.held[seed, c]:.2f}\nfood left {'same' if c == 'food' else f'{extra:+.0f}%'}", fontsize=11)
        row[0].set_ylabel(WORDS[name].replace(" sensor", "\nsensor"), fontsize=11.5)
    fig.suptitle("The same creature after 50,000 steps, by what its food sensor was shown", fontsize=15.5, y=0.985)
    fig.subplots_adjust(left=0.045, right=0.995, top=0.895, bottom=0.075)
    fig.savefig(out / "bodies.png", metadata={"Software": None})
    plt.close(fig)


def food(q: Look, out: Path) -> None:
    fig, ax = plt.subplots(1, 2, figsize=(13, 5.2), dpi=130, sharey=True)
    for a, name in zip(ax, ("always sensing", "switched")):
        for c in NAMES:
            t = q.d[51, c]["t"][1:]
            y = np.median([q.d[s, c]["food"][1:] for s in SETS[name]], axis=0)
            a.plot(t, y, color=COLORS[c], lw=2.6 if c in ("food", "frozen", "live") else 2.0, label=NAMES[c])
        a.set_xscale("log")
        a.set_xlim(100, 50000)
        a.set_xticks([100, 1000, 10000, 50000], ["100", "1,000", "10,000", "50,000"])
        a.minorticks_off()
        a.set_title(f"{WORDS[name]} ({len(SETS[name])} worlds)", fontsize=12.5)
        a.set_xlabel("steps", fontsize=11)
        a.grid(alpha=0.25)
        for side in ("top", "right"):
            a.spines[side].set_visible(False)
    ax[0].set_ylim(200, None)
    ax[0].set_ylabel("food left uneaten, median (lower = better fed)", fontsize=11)
    ax[0].legend(frameon=False, fontsize=11, loc="upper left")
    fig.tight_layout()
    fig.savefig(out / "food.png", metadata={"Software": None})
    plt.close(fig)


def main(argv) -> int:
    opts = dict(zip(argv[::2], argv[1::2]))
    if set(opts) != {"--runs", "--out"}:
        raise SystemExit(__doc__)
    runs, out = Path(opts["--runs"]), Path(opts["--out"])
    out.mkdir(parents=True, exist_ok=True)
    q = Look(runs)
    bodies(q, runs, out)
    food(q, out)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
