# Switching who chases changed who won

**OSCILLIS simulation, 29 December 2026.** Two blobs of simulated goo compete for food in one dish. One rule in the program pushes one side away from its opponent and pulls the other side toward it. When we reversed that rule, the winner changed in 51 of 80 matchups. In 49 of those, the win went to the side newly assigned to move away. In 2 it went the other way. The other 29 kept the same winner, and there were no ties.

In each matchup we marked the side that the normal rule pushes away, and followed **that same original side** in every version. We never relabeled it when the rule changed.

| Chase rule | Wins for the original side | Its average share of the living goo |
| --- | ---: | ---: |
| Normal: it is pushed away | 63/80 | 54.31% |
| Off | 37/80 | 49.67% |
| Reversed: it is pulled toward the opponent | 16/80 | 45.13% |

Within a matchup, all three versions began from identical goo, food and positions. Only the chase rule differed, so in these matchups its direction caused the shift.

**One example.** In layout 92005, a sample from step 150,000 met a new random opponent. The sample was the side pushed away under the normal rule.

| Chase rule | Sample's share, first position | Positions swapped | Average | Result |
| --- | ---: | ---: | ---: | --- |
| Normal | 55.1% | 53.6% | 54.3% | wins |
| Off | 39.9% | 45.3% | 42.6% | loses |
| Reversed | 36.1% | 38.9% | 37.5% | loses |

This is the lowest-numbered new-opponent layout where the switch happened from both positions. It is an illustration, not a typical effect size.

[All 80 matchups](comparisons.csv) · [Scores](union/scoring/score.json) · [More measurements](union/diagnostics.json) · [Protocol, changes and limits](../../../docs/OSCILLIS-CHASE.md)

## How a win was counted

The goo mixes, so counting separate blobs would mislead. A neutral label that does not affect the dynamics tracks how much living material came from each side. A side's score is its share of living material averaged over steps 25,000 to 30,000, then over both starting positions. Above 50% is a win. Mutation was off.

The 80 matchups come in two groups of 40:

- **Late versus early** (`LE` in the data): samples from steps 300,000 and 50,000 of the same history. These pairings had been played before.
- **New opponents** (`MR`): a sample from step 150,000 against a newly drawn random opponent. The opponents are new. The layouts and source histories are not.

## Two predictions, both chosen before the games

**1. Reversing the rule shifts the original side's share: supported.** At least four of five source histories had to fall in order from normal to off to reversed, with a total drop of at least 2 percentage points. In each group of matchups, both steps of the drop also had to average at least 1 point. All five histories passed, and the smallest group step was 3.49 points.

| Source history | Normal | Off | Reversed | Total drop, points | Predicted switches |
| --- | ---: | ---: | ---: | ---: | ---: |
| 81 | 53.05% | 49.85% | 46.71% | 6.33 | 6/16 |
| 82 | 54.75% | 49.52% | 44.99% | 9.76 | 11/16 |
| 83 | 54.07% | 48.98% | 44.34% | 9.73 | 10/16 |
| 84 | 54.37% | 50.15% | 45.77% | 8.60 | 12/16 |
| 85 | 55.30% | 49.84% | 43.82% | 11.48 | 10/16 |

| Group | Normal | Off | Reversed | Normal to off, points | Off to reversed, points |
| --- | ---: | ---: | ---: | ---: | ---: |
| Late versus early | 56.05% | 50.64% | 45.04% | 5.41 | 5.60 |
| New opponents | 52.57% | 48.70% | 45.21% | 3.87 | 3.49 |

**2. The winner usually follows the role: supported.** More than 20 of 40 matchups in **each** group had to go from a win for the original side under the normal rule to a loss under the reversed rule. The new-opponent group passed narrowly.

| Group | Predicted switch | Opposite switch | Original side won both | Opponent won both | Predicted switch from both positions |
| --- | ---: | ---: | ---: | ---: | ---: |
| Late versus early | 27/40 | 1 | 6 | 6 | 25/40 |
| New opponents | 22/40 | 1 | 8 | 9 | 20/40 |
| Together | 49/80 | 2 | 14 | 15 | 45/80 |

The last column is a stricter reading that was not part of the rule. By that reading the new-opponent group reaches exactly half, not a majority.

## When the gap opened

The gap was visible by step 5,000, and most of it was there by step 15,000. Each entry is the original side's average share at that step, with its wins out of 80.

| Step | Normal | Off | Reversed |
| ---: | ---: | ---: | ---: |
| 5,000 | 51.23% (57) | 49.80% (42) | 48.40% (24) |
| 15,000 | 53.34% (61) | 49.60% (37) | 45.84% (10) |
| 30,000 | 54.35% (62) | 49.69% (37) | 45.13% (17) |

The original side also lost living material in absolute terms: 1,659.5 units under the normal rule, 1,528.1 with it off and 1,383.0 reversed. The total in the dish barely changed (3,066.2, 3,075.5 and 3,064.2).

## Exploratory readings

We made these from the same results. They were not predictions and have no pass mark.

- **Age did not give a consistent advantage.** The later sample won 17/40 with the normal rule, 19/40 with it off and 23/40 reversed.
- **Stronger pairings switched more often.** We split the 80 matchups in half by the size of the starting pair's chase coefficient. The stronger half had 35/40 predicted switches, the weaker half 14/40. These halves contain different matchups, so this does not show what changing the strength within one matchup would do.

## What this does not show

- **Roles are not tracked movement.** "Pushed away" is the sign of one term calculated from the two starting recipes. We did not measure paths, and other forces also move the goo. This is not evidence that it learned to flee.
- **There are five source histories, not 640 independent results.** The 640 games are 480 matchup games, 120 games of a sample against itself and 40 exact repeats. Layouts, recipes and histories are reused.
- **Reversal changes both sides at once.** It cannot tell us whether being pushed away helps, chasing hurts, or both.
- It says nothing about whether later goo is better in general, or about other species or rules.

## Checks and excluded games

- Two separately written scorers give the same result. All 40 repeats matched exactly.
- The 80 normal-rule games for late versus early matched their earlier runs exactly at every saved step.
- The second half of the study was interrupted. We replaced that whole half under a [dated amendment](../../../docs/OSCILLIS-CHASE.md#what-changed-during-the-run) written before scoring. The [201 finished files](interruption/records) saved from the interrupted run are excluded from every score. Each is byte for byte the same as its replacement.
- A 16-game [practice run](pilot/collected) is included for inspection and is also not scored.

## Check it yourself

From the repository root, with Python 3.13.5 and NumPy 2.5.2:

```bash
D=chase/results/boat-cpu-92001-92040
(cd "$D" && sha256sum --quiet -c SHA256SUMS)
python3 -B -m chase.replay
```

The checksum command prints nothing when every file matches. It covers everything in this folder except this page and the checksum list itself. The [replay](../../replay.py) recalculates the scores from the saved games and writes no files. It does **not** rerun the simulation, so it can catch a scoring error but not a mistake in the simulation that produced the games. The [simulation code](../../game.py) is included for inspection.
