# Sliding the frozen body map gradually steers the creature intact and cuts the feeding cost

**Question.** Jumping a creature's frozen starting body map 32 cells all at once steered the body in 10 of 10 worlds, at a +5.9% median late feeding cost (only 2 of 10 worlds stayed within 5% of the unmoved map). If the same map is slid 1 cell every 500 steps across those 32 cells on the same 10 creatures, does keeping the map just ahead of the body eliminate the feeding cost under the 5% rule?

**Answer.** It cuts the median late feeding cost from **+5.9% to +1.6%** and eliminates the early hunger spike in **40 of 40** runs, reaching **7 of 10** worlds under the strict 5% bar (28 of 40 direction runs, double the sudden jump's 14 of 40, missing the 8-world bar by one world and 0.7 percentage points in world 59). All **40 of 40** gradual runs stayed locked onto the moving map throughout the slide, settled within **2.2 cells** of the 32-cell target, and arrived with much crisper body fidelity (median target match **0.80 vs 0.59**; 9 of 10 worlds beat the sudden jump).

![Gradual slide compared with the sudden 32-cell jump](figures/comparison.png)

| File | What it is |
| --- | --- |
| [REPORT.md](REPORT.md) | Results, comparison against the sudden jump, limits and next test |
| [PROTOCOL.md](PROTOCOL.md) | Schedule, rule, controls and bets, written before the run |
| [frozen/manifest.json](frozen/manifest.json) | Hashes of code and starting states, fixed before the run |
| [results/](results/) | Raw files of all 60 copies, score and exploratory numbers |
| [independent/](independent/) | Blind second implementation in NumPy that replays and re-scores the files |
| [verification/](verification/README.md) | What was checked (10 of 10 worlds valid, 0 disagreements) |

## Reproduce

From the repository root, with Python 3.14 and numpy 2.5.5:

```sh
(cd study/gradual_body_map/results && sha256sum -c --quiet SHA256SUMS)
python -B study/gradual_body_map/score.py --runs study/gradual_body_map/results/runs --out study/gradual_body_map/results/score.json --check
python -B study/gradual_body_map/explore.py --runs study/gradual_body_map/results/runs | diff - study/gradual_body_map/results/explore.txt
python -B study/gradual_body_map/verification/check_report.py
python -B study/gradual_body_map/verification/compare_scores.py study/gradual_body_map/results/score.json study/gradual_body_map/verification/independent-check.json
```

Replaying steps 1 to 20 of all 60 copies, the 20-step schedule transition across step 15,500, and the last 20 steps in pure NumPy via `independent/check.py` takes about two and a half minutes on one core (`--seeds 56-60` and `--seeds 61-65`, then `--merge`). Running the full simulation again also needs jax 0.12.1; it ran in 45 minutes on two rented 8-core CPU machines.
