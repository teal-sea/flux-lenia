# OSCILLIS: different futures, no opposite turns to exchange

[Replay the experiment](replay/index.html) · [See the initial edit](viewer/inside.html) · [Read the protocol](PROTOCOL.md) · [Download the comparisons](results/exploratory/comparisons.csv)

**The fork failed to elicit opposite turns before we changed anything.** In two worlds, 102 and 110, each body could follow either target when presented alone. When the targets appeared together, neither body took a sustained exit. In the other eight worlds at least one single-target test failed. The result is **two misses, eight inconclusive worlds, no transfer candidate**. We did not observe a pair of opposed choices that could tell us whether the exchange would reverse them.

## What was tested

Each world supplied two returns from a previous simulation: the same initial state had gone around a loop clockwise and counterclockwise. For each return we ran the original and a version with some internal channel composition exchanged with its partner. At each site the bodies traded equal amounts, limited by the smaller amount present. Each recipient retained its own food, traits and total density image. Every displayed starting pixel matched; the float64 totals agreed up to rounding.

A fork was the equal average of two sensor maps shifted 12 cells in opposite diagonal directions. We asked whether the unedited returns would take **opposite** exits, then **trade** those exits after the exchange, with the same calls under tiny perturbations. An exit had to meet all five conditions at all five saved times from 10,000 to 12,000 updates. A lean or a momentary approach did not count. A failed control made the world unreadable; that is different from an invalid data file. All 320 trajectories were accepted.

### Fixed test

| Test | Result |
|---|---|
| Centered map, unedited | All 20 took neither exit. |
| One target at a time, unedited | 9 of 20 followed plus and 10 of 20 followed minus. None reached the wrong exit. Only 102 and 110 passed all controls for both returns. |
| Both targets, unedited | 0 of 20 took a sustained exit. |
| Both targets, exchanged | 0 of 20 took a sustained exit. |
| Both targets, uniform mix or either tiny perturbation | 0 of 60 took a sustained exit. Agreement with the tiny controls cannot establish a stable preference when there is no exit. |

We counted ten previously studied worlds, not 320 independent chances. The two strongest exchanges, in worlds 106 and 105, were both inconclusive. In 106 both returns followed plus but failed the minus control. In 105 only the clockwise return passed a single-target test, at plus. In 102, the preselected contrast, the controls worked as predicted.

In 102 and 110 all eight original and exchanged main-fork runs missed the required lead over the other locations, the single-copy fit, the local-window agreement and the gain beyond the centered control on at least one late sample each. This was not a failure of just one cutoff. The [separate comparison using each returned shape](results/translation.json) changed ten single-target calls, but still detected no main-fork exit. It was not used to reclassify worlds.

### Other cues, kept separate

- Introducing the fork gradually gave no sustained exits. On the other diagonal in **110**, both unedited returns went to the **same** exit, up and right. After exchange both still leaned that way. Only the single-copy fit prevented those two exit calls. The clockwise score at the last sample was 0.79999736 against a required 0.80; the counterclockwise score fell short at 10,000 and 10,500. This is a threshold-sensitive change in classification, not a reversed turn.
- Back on live food, only the clockwise return in 106 met an exit threshold, in the same direction with and without the exchange. This is not a two-target test.

## What the pictures reveal after scoring

These two comparisons are exploratory. They use the saved states, not the grayscale pixels, and do not change the [primary score](results/score.json).

**The same visible start can lead to different pictures.** In the [replay](replay/index.html) select world **106**, bottom row. Read across that row to compare the counterclockwise return with and without an exchange that reassigned 12.79% of its starting mass between channels.

| Update | Density difference | Original side | Exchanged side |
|---:|---:|---:|---:|
| 0 | 0.0% | +0.106 | +0.106 |
| 500 | 11.4% | +0.108 | +0.071 |
| 6,000 | 37.7% | +0.129 | +0.279 |
| 12,000 | 33.3% | +0.168 | +0.346 |

`side` is the difference between the two rank correlations, positive when the picture resembles the plus target more. Both versions leaned toward plus at 6,000 and over the late window. The density difference is half the sum of absolute differences between the two pictures after normalizing each to unit mass. Equivalently, it is one minus their common mass at the same sites. It measures neither distance traveled nor the percentage of particles that moved.

Across all 20 returns the median difference was 2.56% at 500 and 2.21% at 12,000. At those times, respectively, 20 and 17 differences exceeded both tiny comparisons. The tiny changes were far smaller than the exchange. In 106 counterclockwise, the centered control also diverged by 20.59% at 12,000. This comparison shows sensitivity to the edit, not a fork-specific mechanism or a memory of the trip.

**With both targets present, the result looked more like a mixture than a choice.** We compared each unedited fork picture to four alternatives from the same return at the same update: plus alone, minus alone, the centered map, and the equal average of the two single-target *responses*. In both readable worlds, the average was closer than all three other alternatives at every one of the last five samples. The table gives mean density differences across those samples. Smaller is closer.

| World and return | Plus alone | Minus alone | Centered | Average response |
|---|---:|---:|---:|---:|
| 102 clockwise | 48.08% | 54.81% | 67.22% | **42.03%** |
| 102 counterclockwise | 48.13% | 54.66% | 67.14% | **42.11%** |
| 110 clockwise | 38.47% | 30.67% | 72.42% | **26.20%** |
| 110 counterclockwise | 37.20% | 30.79% | 75.51% | **25.66%** |

Across all ten worlds, the average beat both single responses at every late sample for 14 of 20 returns. It also beat the centered response for 11 of 20. The average is still far from an exact fit, and averaging can smooth away local differences. This does not show two literal copies, linear dynamics, learning or intent.

**The next discriminating test** would be to vary the relative target weights slightly in 102 and 110, without exchanging anything. Compare 45:55 and 55:45 against the recorded 50:50 fork. Does the response shift gradually or switch sharply? Look for two unedited returns that pick opposite sides at the same weight before trying to exchange a preference. That test has not been run.

## Evidence and reproduction

The [fixed protocol](PROTOCOL.md), constructor and readers were committed before the rehearsal at `cbbf31d3`. The real rehearsal used seed 99, outside the panel. Five machines each completed two worlds. Six other machines were rejected for speed before any study step. Unused pre-study timing attempts were reassigned to the two unstarted groups before examining outcomes; nothing that entered the study was repeated. [Origins](results/origins.json) identifies the two controller versions and the same payload. There were 32 trajectories per world, 12,000 updates each, 3,840,000 study updates in total. The replay shows four fork trajectories per world, each with 25 saved frames 500 updates apart.

The 640 original files were checked against the five producer lists. The [independent reader](independent/check.py) reconstructed the starts, checked the cues, replayed update 1 and checked conservation at saved samples. The [combined audit](results/complete-audit.json) reports maximum first-update error 5.78 × 10⁻¹⁵ or less and maximum sampled drift below 1.88 × 10⁻¹⁵. This is not an independent rerun of all 12,000 updates. Original checksums detect changes after capture, not errors in the original computation. Raw data and audits were committed locally at `c9ddcc51` before the score at `76ace9a2`.

Run from the repository root with Python 3.14.10 and NumPy 2.5.5. A sparse export needs the two earlier studies' recorded inputs and manifests, including `study/loop_body_map/independent/engine_constants.npz` beside `replay.py`. Use fresh output paths. These are archive reads and first-update checks, not new trials.

```sh
set -eu
D=study/turn/results
(cd "$D/runs" && sha256sum --strict --quiet -c ../reader-manifest.sha256)
for seed in $(seq 101 110); do
    python -B study/turn/independent/check.py captures --root . --runs "$D/runs" --seeds "$seed" --out "audit-$seed.json"
    cmp "audit-$seed.json" "$D/audits/$seed.json"
done
python -B study/turn/score.py --runs "$D/runs" --out "$D/score.json" --check
python -B study/turn/verification/translation.py read --runs "$D/runs" --out secondary.json
cmp secondary.json "$D/translation.json"
```

[The CSV](results/exploratory/comparisons.csv) has one row per world, return and saved update. Columns ending in `_pct` are normalized density differences on a 0 to 100 scale. The tiny columns compare each fork to its own noisy version. `centered_exchange_gap_pct` compares unedited and exchanged holds. `fork_to_*` compares the unedited fork to its own controls. `original_side` and `exchanged_side` come from the frozen score, not a percentage. `primary_world_status` applies to the whole world, not a frame.

To reproduce any difference, take `body[i]` from each relevant [NPZ](results/runs/) at `i = update // 500`. Divide each picture by its own sum, form any equal average **after** normalization, and compute `100 * (1 - minimum(p, q).sum())` using the elementwise minimum. See the [direct differences](results/exploratory/visible-exploratory.json), [overlap check including update 1](results/exploratory/overlap-check.json), [single-target comparisons](results/exploratory/single-target-blend.json) and [replay build notes](replay/README.md).
