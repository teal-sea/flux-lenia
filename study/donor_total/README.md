# Does changing the sensory total alone bring back the six failures?

**One of six failures returned.** We predicted that all six would return. In five cases the feeding test passed with either a borrowed profile of values or a borrowed total alone, and failed only when both were borrowed. In the sixth, recipient 54 failed with donor 55's total even when the profile was its own.

[Correction to the original report](CORRECTION.md): five **measured** pairs passed, but only four would pass in a separate, exploratory calculation. The correction does not change any score. Read this note alongside the [unchanged report and tables](REPORT.md).

## What the organism could sense

Only the map shown to the food sensor changed. The actual edible food, body, genome and controller stayed with the recipient. We sorted the food values and laid them out using the recipient's body density, with the smallest food value where the body was densest. A *profile* is the relative size of those sorted values, not the original locations. To change only the total, we multiplied every value in the recipient's map by the same number: the donor's food total divided by the recipient's. No donor coordinates entered the map.

We used the same 30 saved states, one meal each per condition. For each state, the donors were the four other seeds in the same group with the same end-of-history sensing setting. Y ended with sensing on; X ended with sensing off. Only the own-profile, borrowed-total condition is new. The other three comparisons come from earlier raw records.

| Sensory profile | Sensory total | Six previously rescued pairs passing, Y | All pairs passing, Y | Source |
| --- | --- | ---: | ---: | --- |
| Own | Own | 6/6 | 52/60 | [Body mirror](../body_mirror/README.md), OO |
| Own | Borrowed | **5/6** | **49/60** | [This measurement](results/raw.json), OD |
| Borrowed | Own | 6/6 | 47/60 | [Scaled donor](../scaled_donor/README.md), DO |
| Borrowed | Borrowed | 0/6 | 41/60 | [Donor mirror](../donor_mirror/README.md), DD |

The six were fixed before this measurement because changing the borrowed total back to the recipient's had made a failing borrowed profile pass. Those six are not a fresh sample. The own/own count is 13 of 15 recipients, with each reading used for four comparisons. Donors and recipients recur. The 60 comparisons are not independent trials.

## What counted as a failure

The [protocol](PROTOCOL.md) compares the share of real food eaten after one step. The aligned cue must beat each of three controls by more than **0.0001 percentage points**: the average of four shifts, the location-free mean signal, and blind sensing. It also must come within that tolerance of the real cue or beat it. The shifts on average may beat the mean signal by no more than that tolerance. Shifts move the map 32 cells before sensing. The mean signal averages each feature *after* sensing. A failure means a comparison missed a cutoff, not that the organism stopped eating.

- **Six targets:** only 54 ← 55 failed, against both the shifts and the mean signal, as it had with the full borrowed profile and total. The five that passed were 51 ← 53, 52 ← 55, 57 ← 56, 58 ← 56 and 60 ← 56. The closest pass was 52 ← 55, just 0.0000017 percentage points over the mean-signal cutoff. The registered all-six claim missed.
- **Other pairs:** 2 of 46 other eligible pairs lost a pass, 52 ← 53 and 54 ← 53. Both are among the 18 other comparisons for those same six recipients. Both belonged to the five that failed with a borrowed profile at either total. None of the 41 that passed with a borrowed profile at both totals lost a pass. None of the eight that failed with their own profile and total gained one.
- **Secondary test:** 12 of 15 recipients passed with at least three donors, meeting the overall requirement. Reversal had 2 of 5 and needed 3. Pulse and density each had 5 of 5. This test also missed. No X pair passed under any of the four conditions.
- **Separate forecast:** all 15 predicted signs of the donor-averaged aligned advantage over shifts were right. Mean absolute error was about 0.000007 percentage points, versus 0.000382 for predicting zero. This uses already computed displacements; it does not predict which movement the controller chooses.

## Why the total still matters

Returning to the recipient's total increased the aligned meal in all six cases with either profile. It also raised the smallest of the three advantages over controls. For recipients 57, 58 and 60 with donor 56, the increase in that smallest advantage on their own profiles was only about 10%, 14% and 32% of the increase on the borrowed profile. In 54 ← 55 the two increases were nearly equal. Both the size of the change and the starting distance from a cutoff matter.

This compares fixed states, not histories in isolation. Scaling changes local signals in a nonlinear sensor. It does not show that the controller computes a sum, represents its body or would benefit over many meals. The packing and food-overlap split in the six is exploratory.

## Check the records

From the repository or extracted archive root with Python 3.13 or 3.14, standard library only:

```sh
python3 -B study/donor_total/score.py --check
python3 -B study/donor_total/score.py --tables
python3 -B study/donor_total/verification/correct-starting-room.py
```

The scorer reproduces [score.json](results/score.json) from saved observations and checks bindings to [predictions](frozen/predictions.json) and arrival files. It does not rebuild meals. The [independent check and review](verification/README.md) rebuilt meals using recorded arrivals and unchanged edible food, without regenerating the controller's motion. The Git history records local sequencing, not public preregistration.
