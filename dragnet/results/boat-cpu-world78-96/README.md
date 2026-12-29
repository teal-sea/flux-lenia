# A 96-setup search in one world

This search chose setups for the
[five-world test](../boat-cpu-confirm-81-85/README.md). It ran 96 combinations
of eight mutation rules, four interaction rules and three sensing rules, once
each, for 100,000 steps in world 78. It is exploratory: one world and one run
per setup cannot show that a rule works in general.

## Official result

| Label from the original scorer | Runs |
| --- | ---: |
| Passed | 31 |
| `frozen` | 36 |
| `melted_soup` | 29 |
| Dead or invalid | 0 |

A run was labelled `melted_soup` if it ended with fewer than two qualifying
genome clusters or genome variance below 0.04. A qualifying cluster held at
least 3% of tissue mass. Of the rest, a run was `frozen` if its churn from step
60,000 onward was below 0.0025.

This churn compares samples 2,000 steps apart. The five-world test used 5,000
steps, so the two sets of values should not be compared directly.

## Twelve labels that need care

After seeing the results, we flagged 12 of the 29 `melted_soup` runs. They
ended with high genome variance (1.65 to 3.60) and 84 to 170 bodies, so they
had not blended to one genome. They failed because ten had no cluster above the
3% floor and two had only one.

The flag is post hoc and changes no label. The official count remains
**31 passes, not 43**. The other 17 `melted_soup` runs ended with variance below
0.04.

This matters for the follow-up. Nine of the 12 used the stronger border
mutation rule, `border_high`, which had no official passes in 12 runs. Two of
them, `c069` and `c070`, are the setups that became `border_chase_forage` and
`border_chase_climate`. They were chosen despite failing the original score.
The five-world protocol then used a 1% floor, set before those worlds ran.

## Other observations

- The burst rules passed in 21 of 24 runs. Bursts continued throughout, so this
  does not show that change would persist without them.
- With local food readings, 20 of 32 runs were labelled `melted_soup`,
  including some of the 12 flagged above.

These are counts from one world, not estimates of each rule's effect.

## Figures

The images are kept as originally drawn. "Species", "kinds" and "new recipes" are
informal labels for genome clusters and for tissue far from the three founder
genomes. The `showcase` images are an informal selection. Their body counts use
a different connectivity rule from the scorer, so they do not match
`leaderboard.json`; use the leaderboard. Phrases there such as "hunting" and
"self-driven" are not findings.

## Records

The [original specification](../../../docs/OSCILLIS-DRAGNET.md) was fixed
locally before the runs and was not publicly preregistered.
[source-manifest.json](source-manifest.json) lists the source file digests and
keeps the identifiers of the archived run package as local provenance. Every
score is in [leaderboard.json](leaderboard.json). To rescore the saved
statistics, see [the replay guide](../../REPLAY.md).
