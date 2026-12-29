# Can a map made from the body replace the food map for one meal?

**Not reliably enough under the rule set before measurement.** The fixed body-only map passed in 10 of 15 paired starts. It needed 12, including at least 3 in each group of 5. All five misses came from the group that switched sensing on halfway through its history. Group and seed change together, so this does not establish that the switch caused the split.

This is a post-capture reading guide. The [original report](REPORT.md), [protocol](PROTOCOL.md), [forecasts](frozen/predictions.json), [raw measurements](results/raw.json) and [score](results/score.json) are unchanged. See the [verification record](verification/README.md) for what was checked independently.

## What changed

For each of 30 saved states we kept the body, genome, controller and **edible food** fixed. The body already supplies inputs to the controller. We changed what its *food sensor* saw and measured the fraction of the existing food eaten after one movement. There were 17 conditions per state, not 510 independent worlds. Each seed supplies a pair of histories. Y ended with sensing on; X ended with it off.

For the primary cue, denser parts of the body saw less apparent food. The same fixed range of evenly spaced values was used every time. Its scale was chosen after looking at archived input ranges, not at these outcomes. Generating this cue takes no values or coordinates from the individual food field. Shifting it by 32 cells in four directions keeps its values but breaks its exact alignment with the body. The flat control sends the spatial average of each extracted sensor feature, not a blank input. Blind turns food sensing off.

The aligned cue had to beat the average shift, its own flat control and blind by more than **0.0001 percentage points** of available food. It also had to come within that margin of the real map or do better, and the average shift could not beat the flat control by more than the margin. All requirements apply together in each seed. The report's shorthand “no worse” allows this small shortfall. This is a decision threshold, not a test of statistical equivalence.

| Sensing-on history | Fixed values, body order (primary) | Real food values, body order (secondary) |
| --- | ---: | ---: |
| Reversal, 51 to 55 | 0/5 | 3/5 |
| Pulse, 56 to 60 | 5/5 | 5/5 |
| Density, 61 to 65 | 5/5 | 5/5 |
| Total | **10/15** | **13/15** |

## Why beating every shift was not enough

- **Placement mattered.** In all 15 Y starts, the aligned body-only cue beat even the best of its four shifts. It cleared the margin against the best in 12, against the average in 13. The median gain over the average was **0.000496 percentage points**. The average shift was below the flat control in all 15 by sign, but only 4 by more than the margin.
- **A shift can make things worse even if alignment adds little.** In seeds 51, 52 and 54 the aligned cue beat its flat control by less than the margin. In 53 and 55 it lost to that control. In the latter two there was no advantage over the flat signal to lose. In 14 of 15 starts the flat signal alone delivered over half the aligned gain over blind. Seed 56 was the exception: the flat signal and the average shift both lost to blind.
- **The values matter too.** Keeping the same density ordering but assigning the sorted values of that state's real food instead of the fixed ladder changed exactly 51, 52 and 54 from misses to passes. This version (`hist`) discards food coordinates but keeps the full distribution of food values. It cannot replace the primary result. Its median lead over the real map was smaller, not larger: 0.000108 versus 0.000265 percentage points.
- **What helped depends on the comparison.** Compared with the average shift, the aligned cue improved the body's average uptake capacity in all 15. This is the packing term, calculated without regard to where the food sits. Spatial overlap with food contributed negatively in 11 of those 15. Compared with the real cue, by contrast, overlap favored the mirror in all 15 and packing split 8 to 7. These are components of the meal, not evidence of navigation.
- **The real map was not always beneficial by the same standard.** The fixed cue beat the real map by more than the margin in exactly the ten primary successes. Only nine of those ten also had a real map that beat both its own flat control and blind by that margin. Seed 58 was the exception. In the X histories, every sensed condition lost to blind, and both versions passed in 0 of 15.

## What this leaves open

The fixed mirror already resembled the actual food map (median Pearson correlation **+0.742** across Y). Reversing the density ordering also reverses that resemblance, so the opposite-order control cannot separate the two explanations. The observed association of dense body with less food does not by itself show what caused it. “Lived with sensing” in the protocol means sensing was on **at the endpoint**; reversal Y spent its first 150,000 steps with it off.

A cue we supplied can change feeding. That is not evidence that the controller learned a model of its own body, that it normally uses this proxy, or that it would benefit across later meals. The pre-transport movement forecast got the sign of the aligned-minus-average-shift difference right in all 15 Y starts. It used the cue-driven displacements, so it predicts a meal contrast, not how the controller chose its motion.

A next test, not run here: keep each body's density ordering but borrow the sorted food values of another seed, with the donor assignment fixed in advance. That would ask whether the improvement depends on this particular state's food values. It would not by itself separate body alignment from food resemblance.
