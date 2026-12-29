# Does sliding the frozen body map gradually eliminate the feeding cost of steering? Report

**It cuts the median feeding cost by nearly three-quarters (from +5.9% to +1.6%), reaching 7 of 10 worlds under the strict 5% bar where 8 were needed.** In the [sudden-jump study](../moved_body_map/REPORT.md), jumping the frozen starting body map 32 cells all at once moved the creature to the shifted spot in 10 of 10 worlds, while only **2 of 10** worlds (14 of 40 direction runs) stayed within 5% of the unmoved map on late uneaten food. Sliding the same map 1 cell every 500 steps across 32 cells (reaching 32 cells at step 15,501 and holding it there through step 50,000) raised that count to **7 of 10** worlds (**28 of 40** direction runs: 4 of 5 in `pulse` and 3 of 5 in `density`). Because the rule written before the run required 8 of 10 worlds, the primary 5% check missed by one world.

The same 10 lifelong-sensing creatures (seeds 56 to 65) were copied six times (`home`, `north`, `east`, `south`, `west` and perturbed `twin`) and run for 50,000 steps. Every copy ate its own real food. The `home` and `twin` copies kept the unmoved map; the four directional copies stepped their sensor map 1 cell every 500 steps toward the same 32-cell targets tested in the sudden-jump study.

A shifted copy *follows* its map under the exact thresholds of the earlier study (pattern match to its 32-cell target beats `home` by at least 0.20, beats the other three targets by at least 0.10, and reaches at least half of `home`'s match to start). It *steers and feeds* (the primary check here) if it follows and leaves at most 5% more food uneaten than `home` over steps 40,100 to 50,000. A world passes when at least 3 of its 4 directions pass.

The [protocol](PROTOCOL.md) fixed the schedule, thresholds, controls, paired comparisons and bets before any long run. The numbers below are from [results/score.json](results/score.json).

## Result of the written rule

| Question | Pulse, 56 to 60 | Density, 61 to 65 | Total | 8 needed (and 3 per group) |
| --- | ---: | ---: | ---: | --- |
| Steers and stays within 5% on food (primary) | 4/5 | 3/5 | **7/10** | missed (by 1 world) |
| Body follows the slid map to 32 cells | 5/5 | 5/5 | **10/10** | met |
| Arrives with higher target match than sudden jump | 5/5 | 4/5 | **9/10** | met |
| Leaves less late food than sudden jump | 3/5 | 3/5 | **6/10** | missed |
| Follows in all four directions | 4/5 | 5/5 | **9/10** | met |

Both controls passed in all 10 worlds, and all 10 worlds passed every independent replay check:

- **Home anchor (C1):** the unmoved map held the body at its starting place in 10 of 10 worlds (match 0.56 to 0.94).
- **Noise (C2):** the `twin` stayed within 0.5% of `home` on food and within 0.008 on pattern match in 10 of 10 worlds.

By the reading fixed in the protocol, when `follows` passes and the 5% `steers and feeds` check misses, **sliding the frozen map steers at a feeding cost**, though a much smaller one than jumping all at once.

Reported alongside, as promised:

- **Each direction on its own.** `north`, `east` and `west` each followed in 10 of 10 worlds and `south` in 9 of 10 (**39 of 40** runs; `home_preferred` was 0 of 40). On the 5% `steers and feeds` check, **`north` (8 of 10) and `east` (8 of 10) met the 8-world bar on their own**, while `south` and `west` each reached 6 of 10 (28 of 40 runs in total, double the 14 of 40 of the sudden jump).
- **Bets.** Three of four were right: that `follows` would pass (85%, got 10 of 10), that `beats_jump_match` would pass (75%, got 9 of 10, 37 of 40 runs), and that median peak uneaten food during the run would be lower than under the sudden jump (85%, got 1.14x vs 1.26x, lower in **40 of 40** runs). One was wrong: that `primary` would reach 8 of 10 at the 5% food cutoff (60%, got 7 of 10).

## What the runs look like

Everything in this section was explored after the score was known. It describes these runs and tests nothing. The numbers are in [results/explore.txt](results/explore.txt).

![Gradual slide compared with the sudden 32-cell jump](figures/comparison.png)

**Continuous lock and crisp arrival.** Across all 40 gradual runs, the body never lost lock on the moving map: the lowest correlation with the current map position anywhere in the 50,000-step run had a median of 0.69 and never fell below 0.51 in any run. Final pattern match to the 32-cell target rose from a median of **0.59** under the sudden jump to **0.80** under gradual sliding (compared with 0.89 when unmoved), beating the sudden jump in 38 of 40 runs. In best 2D rank-correlation shift, **all 40 of 40** gradual runs settled within **2.2 cells** of the commanded 32-cell offset, with median error of **0.5 to 1.0 cells** across directions (the lone `follows` miss, world 56 south, landed at exact shift `(+32, 0)` and missed the 0.10 margin over north by 0.035).

![Bodies after 50,000 steps under gradual sliding](figures/bodies.png)

*Cyan outlines mark the densest part of the starting body shifted 32 cells to each copy's final map. Worlds 57 and 65 are the middle worlds of their groups, picked by the rule in explore.py and not by eye.*

**The early crossing shock is gone; what remains is a mild diffusive wake.** Under the sudden jump, median uneaten food surged from 257 to 310 by step 3,000 (+18% above `home`). Under gradual sliding, median food at step 3,000 was 264 against 262 for `home` (+0.5%), and peak food over the entire run was smaller than the sudden jump's peak in **40 of 40** runs. Instead of an early shock, towing a creature in a closed dish leaves shed body decay behind it along the 32-cell path (food diffuses at `D = 0.1`, whose slowest dish-wide mode relaxes on a ~4,150-step scale): median uneaten food rose gently to 286 by the end of the slide at step 15,500 (+7.1% above `home`), then relaxed back down to **276 against 274 for `home` (+0.8%)** by step 50,000.

**Why 7 of 10 missed 8 of 10 by a hair.** Over steps 40,100 to 50,000, median uneaten food across the 40 gradual runs was **+1.6% above `home`** (interquartile range -1.0% to +5.7%, full range -4.5% to +10.9%, compared with -8.0% to +23.3% for the sudden jump). Fifteen of 40 runs ended better fed than `home`, 29 of 40 within 5%, 36 of 40 within 10%, and **all 40 of 40 within 10.9%**. World 59 missed becoming the 8th passing world by 0.7 percentage points on `59 east` (+5.7% vs +5.0%): at a 6% food bar 8 of 10 worlds pass, at 8% 9 of 10 pass, and at 11% all 10 of 10 pass (and even at 5%, steps 30,000 to 40,000 reached 8 of 10 worlds). Only worlds 61 (+8.9% mean) and 63 (+6.4% mean) showed a clear positive offset across directions.

## Limits

- Same 10 lifelong-sensing worlds, one species, one slide speed (1 cell per 500 steps), and one 50,000-step horizon. Reusing seeds 56 to 65 was disclosed before the run so every trajectory is paired against the sudden jump; it is not an independent sample of new worlds.
- Only the sensor map was moved while the background food field evolved by its own local decay and `D = 0.1` diffusion. Whether a longer post-arrival window or slower slide brings worlds 61 and 63 inside 5% was not tested.
- Smooth tracking of a moving sensor pattern shows tight physical entrainment to the sensory field, not planning, navigation or goal representation.

## A next test, not run

Slide the frozen map around a closed loop (for example 32 cells north, 32 east, 32 south, 32 west, or a continuous circular orbit) on unseen lifelong-sensing worlds (seeds 66 and above) to test whether continuous closed-loop towing can carry an unseen creature along arbitrary paths without breaking body integrity.
