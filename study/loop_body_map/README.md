# Can a moving sensor map guide OSCILLIS around a square?

A frozen body map, given to the food sensor, is slid round a square loop and back.

**Frozen primary check: fail, 7 of 10 worlds where 8 were needed.** All 20 loop runs passed the frozen return check; 73 of 80 waypoints were hit.

A separate, exploratory look after scoring found the final body pattern lines up best with the start within 2 cells in all 20 loop runs, while the center of mass often ends much farther away.

- [PROTOCOL.md](PROTOCOL.md): rules fixed before the test.
- [REPORT.md](REPORT.md): results and post-hoc analysis.
- [results/score.json](results/score.json): frozen scorer output.
- [results/explore.txt](results/explore.txt), [explore.py](explore.py): exploratory numbers. NumPy and the standard library only.
- [figures/](figures/), [figures.py](figures.py): the figure.
- [verification/README.md](verification/README.md): independent replay and verification; [verification/check_report.py](verification/check_report.py) checks the stated numbers.

From the repository root:

    python -B study/loop_body_map/score.py --runs study/loop_body_map/results/runs --out study/loop_body_map/results/score.json --check
    python -B study/loop_body_map/explore.py --runs study/loop_body_map/results/runs
    python -B study/loop_body_map/figures.py --runs study/loop_body_map/results/runs
    python -B study/loop_body_map/verification/check_report.py
