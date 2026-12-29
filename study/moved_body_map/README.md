# Moving the frozen body map steers the creature across the dish

**Question.** In creatures that had a food sensor all their lives, an unmoved frozen map of the starting body holds the creature in place over 50,000 steps. If that frozen map is shifted 32 cells north, east, south or west (a quarter of the 128-cell dish), does the body leave its old spot and settle where the map says, or stay put?

**Answer.** It follows the moved map, at a modest feeding cost. Across 10 lifelong-sensing worlds, the body relocated to the shifted spot in **10 of 10** worlds (36 of 40 direction runs; 8 worlds needed). Keeping late uneaten food within 5% of the unmoved map at the same time succeeded in **2 of 10** worlds; the median shifted run left 5.9% more food uneaten over the last fifth of the run after a larger bump during the crossing.

![Bodies after 50,000 steps](figures/bodies.png)

| File | What it is |
| --- | --- |
| [REPORT.md](REPORT.md) | Results, transit curves, limits and the next test |
| [PROTOCOL.md](PROTOCOL.md) | Question, rule, controls and bets, written before the run |
| [frozen/manifest.json](frozen/manifest.json) | Hashes of code and starting states, fixed before the run |
| [results/](results/) | Raw files of all 60 copies, score and exploratory numbers |
| [independent/](independent/) | A second implementation in NumPy that replays and re-scores the files |
| [verification/](verification/README.md) | What was checked, and one single-cell genome replay note |

## Reproduce

From the repository root, with Python 3.14 and numpy 2.5.5:

```sh
(cd study/moved_body_map/results && sha256sum -c --quiet SHA256SUMS)
python -B study/moved_body_map/score.py --runs study/moved_body_map/results/runs --out study/moved_body_map/results/score.json --check
python -B study/moved_body_map/explore.py --runs study/moved_body_map/results/runs | diff - study/moved_body_map/results/explore.txt
python -B study/moved_body_map/verification/check_report.py
python -B study/moved_body_map/verification/compare_scores.py study/moved_body_map/results/score.json study/moved_body_map/verification/independent-check.json
```

Replaying the first 20 steps of every copy and the stored late 20 steps via `independent/check.py` takes about two and a half minutes on one core (`--seeds 56-60` and `--seeds 61-65`, then `--merge`). Running the full simulation again also needs jax 0.12.1; see the protocol. It ran in 46 minutes on two rented 8-core CPU machines.
