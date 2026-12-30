"""Figure for REPORT.md, drawn after the score was known.

    python -B study/loop_body_map/figures.py --runs study/loop_body_map/results/runs

Writes figures/return_vs_com.png. All numbers come from explore.py. The three worlds shown as images
were picked after looking, to show different cases; they are not a random or typical sample.
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import explore as E  # noqa: E402

SHOWN = {102: "World 102: unmoved copy's\nCOM moves as far", 103: "World 103: unmoved copy's\nCOM moves only 0.3",
         110: "World 110: loop copies'\nCOM moves farther"}
STYLE = {"home": ("unmoved map", "#666666", "o"), "cw": ("clockwise", "#0072B2", "^"),
         "ccw": ("counterclockwise", "#D55E00", "v")}
NAMES = {"start": "start", "home": "unmoved map, t=80,000", "cw": "clockwise, t=80,000",
         "ccw": "counterclockwise, t=80,000"}


def draw(a: dict, out: Path) -> None:
    L, W = a["loop"], a["worlds"]
    plt.rcParams.update({"font.size": 11})
    fig = plt.figure(figsize=(12, 15.5), layout="constrained")
    top, bottom = fig.subfigures(2, 1, height_ratios=(5.2, 10.3))

    axes = top.subplots(2, 1, sharex=True, sharey=True)
    for ax, value, title in (
            (axes[0], lambda r: r["com"], "Center of mass: distance from its starting place"),
            (axes[1], lambda r: math.hypot(*r["reg"]["shift"]),
             "Whole pattern: size of the shift of the start that best matches the final body (rank correlation)")):
        for j, (c, (label, color, mark)) in enumerate(STYLE.items()):
            ax.scatter([s + 0.2 * (j - 1) for s in E.SEEDS], [value(L[s, c]) for s in E.SEEDS],
                       color=color, marker=mark, s=55, label=label)
        ax.set_title(title, loc="left", fontsize=11.5)
        ax.set_ylabel("grid cells")
        ax.set_ylim(-1.5, 38)
        ax.grid(axis="y", alpha=0.3)
    top.legend(*axes[0].get_legend_handles_labels(), ncols=3, frameon=False, loc="outside upper center")
    axes[1].set_xticks(list(E.SEEDS))
    axes[1].set_xlabel("world")

    bottom.suptitle("Body density at matched times. + starting center of mass, × center of mass of the body shown",
                    fontsize=12)
    grid = bottom.subplots(len(SHOWN), 4)
    for row, s in zip(grid, SHOWN):
        B0 = W[s]["B0"]
        c0 = E.S.circular_com(B0)
        for ax, c in zip(row, NAMES):
            B = B0 if c == "start" else W[s][c]["B_end"]
            im = ax.imshow(B, cmap="magma", vmin=0, vmax=1.2, interpolation="nearest")
            com = E.S.circular_com(B)
            ax.plot(c0[1] % E.N, c0[0] % E.N, "+", color="white", ms=15, mew=2.5)
            if c != "start":
                ax.plot(com[1] % E.N, com[0] % E.N, "x", color="#35E0E0", ms=11, mew=2.5)
                r = L[s, c]
                ax.set_xlabel(f"COM {r['com']:.1f} cells away\nbest shift {math.hypot(*r['reg']['shift']):.1f} cells, "
                              f"match {r['reg']['best']:.2f}", fontsize=10)
            ax.set_xticks([])
            ax.set_yticks([])
            if s == min(SHOWN):
                ax.set_title(NAMES[c], fontsize=11)
        row[0].set_ylabel(SHOWN[s], fontsize=10.5)
    bottom.colorbar(im, ax=grid, shrink=0.5, label="body density (clipped at 1.2)")

    out.mkdir(exist_ok=True)
    fig.savefig(out / "return_vs_com.png", dpi=110, metadata={"Software": None})


def main(argv) -> int:
    if len(argv) != 2 or argv[0] != "--runs":
        raise SystemExit(__doc__)
    draw(E.analyse(Path(argv[1])), HERE / "figures")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
