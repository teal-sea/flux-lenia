# A body map instead of a food sensor, over 50,000 steps

**Question.** A creature normally senses the food around it. If its food sensor is given a map of its own body instead, does it stay fed and keep its shape over a long run? Does that map have to be kept up to date?

**Answer.** Not reliably, and updating showed no benefit. The updated map stood in for real sensing in 5 of 15 worlds and the frozen one in 10. The rule written beforehand needed 12.

![Bodies after 50,000 steps](figures/bodies.png)

What we noticed afterwards, without testing it:

- In creatures that had the food sensor all their lives, the frozen map worked in 9 of 10 worlds.
- In creatures that got the sensor halfway through life, it worked in 1 of 5. Those five fed better with no sensing at all.

| File | What it is |
| --- | --- |
| [REPORT.md](REPORT.md) | Results, limits and the next test |
| [PROTOCOL.md](PROTOCOL.md) | Question, rule, controls and bets, written before the run |
| [frozen/manifest.json](frozen/manifest.json) | Hashes of code and starting states, fixed before the run |
| [results/](results/) | Raw files of all 90 copies, score and exploratory numbers |
| [independent/](independent/) | A second implementation that replays and re-scores the files |
| [verification/](verification/README.md) | What was checked, and two false starts |

## Reproduce

From the repository root, with Python 3.14 and numpy 2.5.5:

```sh
(cd study/live_body_map/results && sha256sum -c --quiet SHA256SUMS)
python -B study/live_body_map/score.py --runs study/live_body_map/results/runs --out study/live_body_map/results/score.json --check
python -B study/live_body_map/explore.py --runs study/live_body_map/results/runs | diff - study/live_body_map/results/explore.txt
python -B study/live_body_map/verification/check_report.py
python -B study/live_body_map/independent/check.py --repo . --runs study/live_body_map/results/runs --out /tmp/check.json --score study/live_body_map/results/score.json
```

The last command replays the first 20 steps of every copy, and the last 20 where they were stored. It takes about four and a half minutes on one core. Running the study again also needs jax 0.12.1; see the protocol. It took about one hour on three rented 8-core machines.
