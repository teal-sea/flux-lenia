# Can one seed use another seed’s food values?

**Yes for some swaps, but the test for reliable substitution failed.** Of the 15 saved states that ended with sensing on, the same 13 that passed with their own values also passed with at least one other seed’s values. Only **10 of 15** passed with at least three donors. The [rule set before measurement](PROTOCOL.md) required 12 overall and at least three in each group. None of the five reversal recipients reached three.

Only the signal changed. We took the food values from each of four other seeds in the same group, discarded their locations, and assigned them in reverse order of the recipient’s body density. The densest cell got the least. The food the recipient could actually eat stayed exactly where it was. We tested one meal from each saved state.

| Sensing-on group | Own values passed earlier | At least one donor passed | At least three donors passed | All four donors passed | Passing swaps |
| --- | ---: | ---: | ---: | ---: | ---: |
| Reversal | 3/5 | 3/5 | **0/5** | 0/5 | 5/20 |
| Pulse | 5/5 | 5/5 | **5/5** | 1/5 | 16/20 |
| Density | 5/5 | 5/5 | **5/5** | 5/5 | 20/20 |
| Total | 13/15 | 13/15 | **10/15** | 6/15 | 41/60 |

## Which swaps worked?

These are all the sensing-on recipients. The four possible donors for each are the other four seeds in that group. Each row describes a different recipient, not four independent replicates.

| Recipient | Donors that passed the entire rule | Count |
| ---: | --- | ---: |
| 51 | 52, 55 | 2/4 |
| 52 | 51 | 1/4 |
| 53 | None | 0/4 |
| 54 | 51, 52 | 2/4 |
| 55 | None | 0/4 |
| 56 | 57, 58, 59, 60 | 4/4 |
| 57 | 58, 59, 60 | 3/4 |
| 58 | 57, 59, 60 | 3/4 |
| 59 | 57, 58, 60 | 3/4 |
| 60 | 57, 58, 59 | 3/4 |
| 61 | 62, 63, 64, 65 | 4/4 |
| 62 | 61, 63, 64, 65 | 4/4 |
| 63 | 61, 62, 64, 65 | 4/4 |
| 64 | 61, 62, 63, 65 | 4/4 |
| 65 | 61, 62, 63, 64 | 4/4 |

**The swaps need not work both ways.** Seed 56 passed with all four other seeds’ values. None of those four passed with 56’s values. This accounts for every pulse failure. Seeds 53 and 54 also went 0/4 as donors. These patterns, including the observation about 56 in the [original report](REPORT.md), were noticed after scoring.

**The three cases that changed the earlier result were not locked to their own values.** Seeds 51, 52 and 54 each passed with at least one donor, but only two, one and two donors respectively. The ten consistent successes were the very same ten that passed with a fixed ladder of values in the [earlier study](../body_mirror/README.md).

## Three different comparisons

- **Passing a swap.** In one donor reading the aligned signal had to beat its average shifted copy, its location-free signal and blind operation, each by more than 0.0001 percentage points of the food present. It could not trail the real food map by more than that amount. The average shifted copy could not beat the location-free signal by more than that amount either. All conditions had to hold for the same donor. Applying the conditions *after* averaging across donors would also count 54, but that is not the rule.
- **Matching the earlier own-value result.** The aligned donor cue came within that margin of the earlier own-value cue or did better in 43/60 readings. Of those, 34 also passed the full rule. Only six recipients (56, 57, 59, 60, 61, 64) did both with at least three donors. This is a different set from the six that passed with all four donors.
- **Beating a shifted copy.** The aligned cue beat the average of four shifts in 59/60 readings. Averaged over donors first, it did so for all 15 recipients, with a median gain of 0.000409 percentage points. Across those 15 averages, the way the body packed together improved uptake, while its overlap with food contributed less. That breakdown is for the comparison with the shifts, not with the real map. Beating the shifted copies alone does not establish a useful spatial signal: all 15 failed reversal swaps missed the required gain over the location-free signal.

## What the group split cannot tell us

The substitutions differed in size. For each pair, the gap is the mean absolute difference between the two sorted lists of food values, in raw food units. The median over 20 directed pairs was **0.00515 in reversal, 0.00113 in pulse and 0.00066 in density**. The pooled 0.0011 in the report hides that difference. This group breakdown is descriptive. History, seed and the size of the change are mixed together. Similarity alone did not guarantee a pass: 52 failed with 54, while 51 passed with the more distant 55.

This is a new intervention on familiar checkpoints. The 60 donor readings reuse recipients and donors. The other 15 states ended with sensing off; none of their 60 swaps passed, and all their sensed conditions lost to blind operation. The synthetic maps can still resemble the real food. These data do not establish that an organism learned to read its own body, that it needs a particular food distribution, or that the effect lasts beyond the next meal.

## Check the records

From the root of the checkout or extracted study package:

```sh
python3 -B study/donor_mirror/score.py --check
python3 -B study/donor_mirror/score.py --tables
```

The first command checks the saved inputs and reproduces the score byte for byte. The second prints the report tables, including the full paired results for both histories. See the [verification record](verification/README.md) for what was independently rebuilt from the stored arrivals. This guide was added after review. The original protocol, forecasts, observations, score and report are unchanged.
