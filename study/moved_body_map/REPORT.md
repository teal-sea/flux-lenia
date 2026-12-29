# Does moving the frozen body map steer the creature across the dish? Report

**Yes, at a modest feeding cost.** Shifting a creature's frozen starting body map 32 cells north, east, south or west moved the body to the shifted spot in **10 of 10** lifelong-sensing worlds (36 of the 40 individual direction runs, and at least 3 of 4 directions in every world). The rule written before the run needed 8 of 10 worlds. Keeping food left uneaten within 5% of the unmoved map at the same time succeeded in **2 of 10** worlds (14 of 40 direction runs), missing the 8-world bar.

Ten saved creatures that had sensed food throughout their 300,000-step lives (seeds 56 to 65) were each copied six times and run for 50,000 steps. Every copy ate its own real food. Five copies differed only in the constant picture fed into their food sensor: the unmoved starting body map (`home`), or the same map shifted 32 of 128 cells `north`, `east`, `south` or `west`. The sixth copy, `twin`, received the unmoved map from a start changed by one part in a billion.

A shifted copy *follows* its map if after 50,000 steps its body pattern matches the shifted starting body by at least 0.20 more than it matches the old home, by at least 0.10 more than any of the other three shifted spots, and at least half as well as the unmoved copy still matches the start. It *steers and feeds* if it follows and also leaves at most 5% more food uneaten than `home` over the last fifth of the run. A world passes a check when at least 3 of its 4 shifted copies pass.

The [protocol](PROTOCOL.md) fixed this rule, the controls and the bets before any long run. The numbers below are from [results/score.json](results/score.json).

## Result of the written rule

| Question | Pulse, 56 to 60 | Density, 61 to 65 | Total | 8 needed (and 3 per group) |
| --- | ---: | ---: | ---: | --- |
| Body follows the moved map (primary) | 5/5 | 5/5 | **10/10** | met |
| Follows and stays within 5% on food | 2/5 | 0/5 | **2/10** | missed |
| Follows in all four directions | 3/5 | 3/5 | **6/10** | missed |

Both controls passed in all 10 worlds, so the questions could be judged:

- **Home anchor (C1):** the unmoved map held the body at its starting place in 10 of 10 worlds (match 0.56 to 0.94, beating every shifted spot by at least 0.59).
- **Noise (C2):** the `twin` stayed within 0.5% of `home` on food and within 0.008 on pattern match in 10 of 10 worlds, and never moved toward a shifted spot.

By the reading fixed in the protocol, when the primary passes and the 5% feeding check misses, **moving the frozen map steers the body at a feeding cost**.

Reported alongside, as promised:

- **Each direction on its own.** `north`, `east`, `south` and `west` each followed in 9 of 10 worlds (36 of 40 runs in total). In all 40 runs, the final body matched its own shifted target better than the old home (`home_preferred` was 0 of 40).
- **The first 20 meals.** Before the body had time to move, the unmoved map ate more than all four shifted maps by at least one millionth of the food per meal in 10 of 10 worlds (by 27.6 to 68.0 millionths). That matches the [one-meal study](../body_mirror/README.md).
- **Bets.** Three of four were right: that `world_follows` would pass (75%), that all four directions would follow in at least 6 of 10 worlds (60%, got 6), and that `home` would beat every shift over the first 20 meals in at least 8 of 10 worlds (80%, got 10). One was wrong: that `world_steers_and_feeds` would pass at the 5% food cutoff (65%, got 2).

## What the runs look like

Everything in this section was explored after the score was known. It describes these runs and tests nothing. The numbers are in [results/explore.txt](results/explore.txt).

![Bodies after 50,000 steps](figures/bodies.png)

*Cyan outlines mark the densest part of the starting body shifted to each copy's sensor map. Worlds 60 and 65 are the middle worlds of their groups, picked by a rule in explore.py and not by eye.*

**The body lands within a few cells of the target.** Across the 40 shifted runs, the median match to the shifted target was 0.59, while the median match to the old home fell to 0.04 (compared with 0.89 when the map was not moved). Looking for the single grid translation of the starting body that best matches the final body in rank correlation, 39 of the 40 shifted copies landed within 5 cells of the commanded 32-cell shift, with median errors of 1.0 to 1.7 cells across the four directions. The four misses on the written `follows` rule were narrow: world 60 west reached 0.43 against a half-home bar of 0.47; world 62 north beat home by 0.17 against a 0.20 bar; world 64 south beat north by 0.100 (0.0999 before rounding); and world 59 east (0.44) overlapped its south shift (0.47).

![Crossing to the shifted spot and food over time](figures/transit.png)

**Crossing takes several thousand steps and creates a temporary hunger bump.** Match to the shifted spot overtook match to the old home in all 40 runs, at a median of step 6,600 (interquartile range 4,800 to 9,750; full range 2,400 to 20,400). While the body was partway across, its sensor map still pointed ahead of where the body sat: median uneaten food rose from 257 at the start to 310 around steps 3,000 to 5,000 (a median peak of 1.26 times the start, at most 1.75 times, far milder than the 2.2 to 5.8 times crisis seen without sensing in the [earlier study](../live_body_map/REPORT.md)).

**After arrival, feeding comes most of the way back.** Over the last fifth of the run (steps 40,100 to 50,000), median uneaten food across the 40 shifted runs was **5.9% above `home`** (interquartile range +1.1% to +10.5%, full range -8.0% to +23.3%). Ten of the 40 shifted runs left less food uneaten than `home`, including all four directions in world 56 and three of four in world 58. Sixteen of 40 were within 5%, 28 of 40 within 10%, and 32 of 40 within 15%. Because 5.9% sits just above the 5% cutoff, `world_steers_and_feeds` is sensitive to that bar: it reaches 2 of 10 worlds at 5%, 4 of 10 at 10%, 6 of 10 at 15%, and 10 of 10 at 20%.

**Reproducibility across campaigns.** On the same processor model and software bundle, all 10 `home` copies matched the `frozen` copies of the [previous study](../live_body_map/README.md) bit-for-bit after 50,000 steps.

## Limits

- Ten lifelong-sensing worlds, one species, one 32-cell jump distance, and one run length, on starting states already examined in earlier studies. Selecting the 10 lifelong worlds after seeing that an unmoved map anchored them (unlike 4 of the 5 switched worlds) was disclosed before the run; this result does not apply to the switched worlds.
- Moving a map all at once by 32 cells forces the body to cross an unaligned gap for several thousand steps. Whether sliding the map gradually avoids the 5.9% late feeding cost was not tested.
- Following a shifted sensor input shows that the frozen pattern's position is a physical setpoint for where the body settles. It does not show that the creature plans, navigates or represents a goal.

## A next test, not run

Slide the same frozen map 32 cells gradually (for example one cell every 500 steps over the first 16,000 steps) instead of jumping 32 cells at step 0. If the feeding cost comes from breaking the body's shape during a sudden 32-cell crossing, gradual steering should arrive with higher pattern fidelity and bring late food within 5% of `home`.
