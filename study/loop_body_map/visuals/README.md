# The square tour, seen

![Animation of world 103, two copies from one start, steps 0 to 80,000. A cyan outline marks the sensor input as it is moved round a square, clockwise on the left and counterclockwise on the right. Amber body density stretches and follows. The clockwise copy hits all four scored points. The counterclockwise copy misses the far corner, with a match of 0.4274 where 0.4291 was needed, then passes the return check after the hold.](tour.gif)

*World 103, a near miss chosen after scoring. Cyan is the outline of the input we moved; amber is the simulated body. Both tours pass the return check, but the counterclockwise one missed the far corner by 0.0017. The path is imposed from outside.*

![Grid of body density for 10 worlds, two directions and four scored points. All 20 tours pass the return check after the hold, 15 of 20 also hit all three corners, and 7 of 10 worlds do so in both directions, where 8 were needed. The seven misses are framed and marked with a cross: 101 far corner both ways, 103 far corner counterclockwise, 104 first corner clockwise, and 104 all three corners counterclockwise.](waypoints.png)

*Every scored point of all 20 tours. Every ending passed after the hold; all seven misses were at corners on the way. The study needed 8 of 10 worlds to complete both directions, with at least 3 in each group. It got 7, split 2 and 5.*

## How to read them

**Amber is saved data.** It is total body density on the 128 by 128 grid, one block of pixels per cell. Color is linear from 0 (black) to 1.2 (ivory) and flat above that, the same for every panel in both figures. There is no smoothing, no gamma and no per-panel scaling. Cells above 1.2 are at most 0.01% of those shown in the animation and at most 1.3% in any world of the grid.

**Cyan is the command.** The line follows density 0.1 of the starting body, moved by the exact shift given to the food sensor at that step. The sensor map ranks cells by starting density, so this is also a level line of the sensor input. Islands and holes smaller than 30 cells are left out. The small square shows where the input has been sent. It is not a track of the body.

**The dish wraps.** Matter or outline leaving one edge returns at the opposite edge.

**The animation** uses all 21 saved frames of each copy, 4,000 steps apart, with nothing drawn in between. During the four legs the input moves 8 cells per frame, so the outline jumps. During the final hold it stays put. The [interactive viewer](../viewer/README.md) draws its outline at density 0.2 instead of 0.1 for legibility. Neither line enters the score. It pauses longer at scored steps and at the end; the step counter is the true clock. A blank frame marks the reset to step 0.

**The scores** come from [score.json](../results/score.json). Corners are scored at steps 16,000, 32,000 and 48,000. The return is scored at step 80,000, after a 16,000-step hold, not when the input gets home. In the grid, the number beside a cross is how far the tour fell short on its worst condition, in units of rank correlation. Groups A and B are `batch_a` and `batch_b`.

## What not to read into them

- A return hit means the arrangement of dense and thin regions resembles the start by the written rule. It does not mean all the mass came back. In the last frame of the counterclockwise tour, the ring at lower right is almost empty.
- World 103 is not typical or random. It was picked because one direction passed and the other missed once, narrowly. The grid shows every world.
- The two tours in a world share a start, so 20 tours are not 20 independent trials.
- Overlap by eye is not the score. The score compares ranks over the whole dish, including where the body is absent.
- Nothing here is trained, and following a moved input is not evidence of navigation or choice.

The rules are in [PROTOCOL.md](../PROTOCOL.md) and the full results in [REPORT.md](../REPORT.md).

## Redraw

From the repository root, into any folder:

    python -B study/loop_body_map/visuals/render.py --out DIR

This runs no simulation. It needs NumPy and Pillow; these files were made with Python 3.14.10, NumPy 2.5.5 and Pillow 13.0.0, and two renders with those versions were byte-identical. The type is Manrope, read from the copy already in [hero.svg](../../../docs/figures/hero.svg), so no font needs installing. Before drawing, the script recomputes all 80 waypoint matches from the saved bodies, applies the written rule, and stops if any hit or count differs from `score.json`.
