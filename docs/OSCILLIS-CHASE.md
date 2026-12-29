# OSCILLIS: does changing which side chases change who wins?

Yes, in these matchups. Reversing the chase rule changed the winner in 51 of 80, and in 49 of them the win went to the side newly assigned to move away. See the [findings](../chase/results/boat-cpu-92001-92040/README.md).

This page is a plain-English public version of the protocol. The question, game list, scoring and pass marks were fixed on 29 December 2026 UTC, before any of the new games. They did not change. The [run itself did](#what-changed-during-the-run).

**On timing:** the order of events comes from our own local records. There is no independent public timestamp, so this is not a public preregistration.

## Why we asked

An earlier look back at finished contests suggested that the side pushed away by the chase rule tended to win. A pattern found afterward cannot show cause, so this study changed the rule directly. Half of the matchups reuse pairings from that earlier work. Only the opponents in the other half are new.

## What was changed

The chase rule adds a velocity that pushes one side away from its opponent and pulls the other toward it. We multiplied that velocity by one of three values, just before the program's usual speed limit:

| Version | Multiplier | Chase coefficient |
| --- | ---: | ---: |
| Normal | +1 | +6 |
| Off | 0 | 0 |
| Reversed | -1 | -6 |

Food seeking, crowding, mixing and every other rule stayed the same. Mutation was off. Each game was reset to the same saved goo, food and positions for its matchup.

## The games

There are 40 layouts, eight from each of five source histories (81 to 85). Each layout has two matchups:

- **Late versus early** (`LE`): recipes sampled at steps 300,000 and 50,000 of the same history. All 40 pairings had been played before and were included regardless of who had won.
- **New opponents** (`MR`): the step 150,000 recipe against a new random recipe, drawn once with a fixed seed. These are fresh opponents, not fresh layouts or histories.

| Games | Count |
| --- | ---: |
| 80 matchups x 3 versions x 2 starting positions | 480 |
| A recipe against itself, 40 layouts x 3 versions | 120 |
| Exact repeats of a normal late versus early game | 40 |
| **Total** | **640** |

The complete list, with every recipe, is in [`chase/roster.json`](../chase/roster.json). The starting goo and food are in [`guest-fields.npz`](../timeleague/results/boat-cpu-92001-92040/starts/guest-fields.npz).

## Which side is followed

Each recipe is eight numbers. For recipes `a` and `b`:

```text
z = sum over i = 0, 2, 4, 6 of  a[i]*b[i+1] - a[i+1]*b[i]
```

If `z` is negative, the normal rule pushes `a` away. If positive, it pushes `b` away. That **original side** is fixed for the matchup and scored in all three versions, including when the rule is off or reversed.

This describes one term, calculated from the starting recipes. It does not describe where the goo actually went.

## Score

A neutral label tracks the share of living material that came from each side. It was recorded every 1,000 steps from 0 to 30,000. The score averages the share at steps 25,000 to 30,000 inclusive, then averages the two starting positions equally. A win is strictly above 0.5. Exactly 0.5 is a tie, counted as neither.

Call the original side's scores **N** (normal), **O** (off) and **R** (reversed).

## The two criteria chosen beforehand

**1. Direction of the effect.** A source history passes if its average scores over all 16 matchups satisfy both `N > O > R` and `N - R >= 0.02`. The effect is:

- **supported** if at least four of the five histories pass and, in each of the two groups separately, the average `N - O` and the average `O - R` are both at least 0.01;
- otherwise **mixed** if the overall average `N - R` is positive;
- otherwise **not supported**.

**2. Winners follow the role.** A predicted switch means `N > 0.5` and `R < 0.5`. The claim is confirmed only if there are **more than 20 predicted switches among the 40 matchups in each group**. Opposite switches (`N < 0.5` and `R > 0.5`), unchanged winners and ties are counted separately.

These are practical pass marks, not significance tests. The two are separate because a share can shift without changing the winner.

Everything else is descriptive. That includes the two exploratory readings in the findings, by sample age and by chase strength. They have no pass mark.

## Conditions for scoring at all

No result would be reported unless all 640 games were present and valid, with the planned starting fields. Repeats had to match within `1e-12`. The [first scorer](../chase/score.py) and the separately written [second scorer](../chase/recount.py) had to agree exactly on every decision and count, and within `1e-10` on every effect. A short practice run on a separate layout tested the setup and was never scored.

## What changed during the run

The games ran in two halves of 320, split by even and odd layout blocks.

1. **The first half finished as planned.** It was kept unchanged.
2. **The second half started late.** Early setups failed a required speed check before playing any games, and then there was no room to run it alongside the first half. A dated note recorded the delay before any of its games began.
3. **The second half was then interrupted.** The computer controlling it restarted, and the run stopped before its final checks. We recovered 201 finished game files.
4. **We replaced the whole second half.** The original protocol did not allow a started run to be replayed and capped the number of setup attempts. A dated amendment made one exception to both. It was written before the replacement began and before any study game was scored. The recovered files had been checked for completeness and consistency, but not for winners.

The amendment required all 320 replacement games to be used and all 201 recovered files to be excluded, however they compared. It allowed no mixing of the two runs and no second replacement. Game settings, scoring and pass marks stayed the same.

The [201 excluded files](../chase/results/boat-cpu-92001-92040/interruption/records) are published. Each is byte for byte the same as its replacement, so the choice between them could not have affected those games. The other 119 games have no finished file from the interrupted run to compare.

## Limits

- **Five source histories.** The 640 games share histories, layouts and recipes. They are not 640 independent replicates, and the 80 matchups are not 80 independent histories.
- **Exact repeats are not new evidence.** The 40 repeats and the 80 normal games that match earlier runs show that the program is repeatable. They do not make the finding more general.
- **Both sides change together.** Reversal swaps the push and the pull at once, so it cannot separate the effect of being pushed away from that of chasing.
- **One simulated species and one rule set.** The study does not show learned escape, intelligence, a general advantage for later goo or continuing evolution.
- **Shared inputs.** Both scorers read the same saved measurements. Their agreement cannot reveal an error in the simulation or in the label it records.

## What is included

- [All 640 scored games](../chase/results/boat-cpu-92001-92040/union/collected), [scores](../chase/results/boat-cpu-92001-92040/union/scoring/score.json), [second scores](../chase/results/boat-cpu-92001-92040/union/scoring/recount.json) and a [table of matchups](../chase/results/boat-cpu-92001-92040/comparisons.csv)
- [Descriptive measurements](../chase/results/boat-cpu-92001-92040/union/diagnostics.json) and the [code behind them](../scripts/chase_diagnostics.py)
- The [practice games](../chase/results/boat-cpu-92001-92040/pilot/collected) and the 201 excluded files
- The [80 earlier normal games](../timeleague/results/boat-cpu-92001-92040/union/collected) used for the repeatability check. This is not the full earlier study.
- The [simulation code](../chase/game.py)

Setup logs and the original dated notes are not included, so readers cannot independently confirm the order of events above.

To recalculate the scores from the saved games, run this from the repository root with Python 3.13.5 and NumPy 2.5.2:

```bash
python3 -B -m chase.replay
```

This writes no files and does not rerun the simulation. The [findings page](../chase/results/boat-cpu-92001-92040/README.md#check-it-yourself) also has the checksum command.
