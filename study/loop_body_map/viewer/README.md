# Evidence viewer for the square loop study

On GitHub, open [index.html](index.html), click **Download raw file**, then open the saved file in your browser. The replay works offline. You only need that one file.

It opens on world 103 at step 32,000, where the counterclockwise body misses the far corner by 0.0017. Choose any of the ten worlds, play or scrub the 21 saved pictures, or select any of the 80 checkpoint decisions.

- **Cyan is the command:** the outline of the starting body, moved by the map offset scheduled in [PROTOCOL.md](../PROTOCOL.md). It is drawn at density 0.2.
- **Amber is the measurement:** total body density saved every 4,000 steps. Nothing is drawn between samples. The four numbers around the small square are the recorded matches to the four corners.
- **The conditions** are the written pass rules. Matches come from [score.json](../results/score.json); the control's match at the same step comes from its own run file.

All pictures share one linear scale, 0 to 1.2, stored in 8 bits. Densities above 1.2 take the brightest color. This is the clipping used in the report's figure.

The primary check failed: both loops were completed in 7 of 10 worlds, where 8 were needed. All 20 returns passed, but 5 of those runs had missed an earlier checkpoint. See [REPORT.md](../REPORT.md) for limits.

## Rebuild

From the repository root, with Python 3.14, NumPy 2.5.5 and Pillow 13:

    python -B study/loop_body_map/viewer/build.py --out study/loop_body_map/viewer/index.html

Edit the page inside `build.py`, not `index.html`. The build stops if a stored match, a pass or miss, or a stated total disagrees with the frozen score.

Keys: Space plays, left and right step, 1 to 4 choose a checkpoint, [ and ] change world.
