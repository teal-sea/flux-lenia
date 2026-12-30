# Can a moving sensor map guide OSCILLIS around a square?

An inverted picture of the starting body (the frozen body map) is given to the food sensor and slid round a 32-cell square, clockwise and counterclockwise. Only the sensor receives the moving map. The actual food still diffuses and gets eaten. The controller was not trained for this route.

<img src="visuals/tour.gif" width="760" alt="Recorded clockwise and counterclockwise tours of an OSCILLIS body while the picture given to its food sensor slides round a square.">

*World 103, chosen after scoring for the near miss. Cyan outlines the moving sensor input. Amber shows recorded body density. At the far corner the clockwise copy passes and the counterclockwise copy falls just short. Both pass the return check.*

**Frozen primary check: fail, 7 of 10 worlds where 8 were needed.** All 20 loop runs passed the frozen return check; 73 of 80 waypoints were hit.

A separate, exploratory look after scoring found the final body pattern lines up best with the start within 2 cells in all 20 loop runs when we rank cells by density. On raw densities, only 14 of 20 runs lined up within that distance. Neither measure tracks where the original matter went.

## Checkpoints

The frozen rule compares rank correlations at steps 16,000, 32,000, 48,000 and 80,000. It does not test continuous rigid motion between them.

<img src="visuals/waypoints.png" width="760" alt="Static view of the square-loop checkpoints across the ten worlds in both directions, including missed checkpoints.">

## Read and check

- [Explore all ten worlds offline](viewer/README.md): play both directions beside the control and inspect any of the 80 decisions.
- [What came back?](WHAT_RETURNED.md) A thought experiment about shape, conservation and the history of the matter.
- [How the figures were drawn](visuals/README.md): recorded frames, scale and build commands.
- [Was the closest miss a rounding error?](verification/MARGINS.md) Recount the checkpoints with integer ranks and rational bounds.
- [PROTOCOL.md](PROTOCOL.md): rules fixed before the test.
- [REPORT.md](REPORT.md): results and post-hoc analysis.
- [results/score.json](results/score.json): frozen scorer output.
- [results/explore.txt](results/explore.txt), [explore.py](explore.py): exploratory numbers. NumPy and the standard library only.
- [figures/](figures/), [figures.py](figures.py): the post-scoring figure (regenerating it needs matplotlib).
- [verification/README.md](verification/README.md): independent replay and verification; [verification/check_report.py](verification/check_report.py) checks the stated numbers.

From the repository root, use Python 3.14.10 and NumPy 2.5.5 for the [byte-for-byte score check](../../README.md#reproduce). Other versions can round the center-of-mass distances differently.

    python -B study/loop_body_map/score.py --runs study/loop_body_map/results/runs --out study/loop_body_map/results/score.json --check
    python -B study/loop_body_map/explore.py --runs study/loop_body_map/results/runs
    python -B study/loop_body_map/figures.py --runs study/loop_body_map/results/runs
    python -B study/loop_body_map/verification/check_report.py
