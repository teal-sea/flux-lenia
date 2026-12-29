# What changes when the borrowed cue adds up to the right amount?

**Six of 19 failed swaps now pass. All 41 earlier passes hold.** That takes the sensing-on group from 41 to 47 passing pairs out of 60. The [pre-set test](PROTOCOL.md) still misses: 12 of 15 recipients passed with at least three donors, but the reversal group had two such recipients and needed three.

| Sensing on at the end of the history (Y) | Pairs before | Pairs after | Recipients with at least 3 of 4 donors before | After |
| --- | ---: | ---: | ---: | ---: |
| Reversal | 5/20 | 8/20 | 0/5 | 2/5 |
| Pulse | 16/20 | 19/20 | 5/5 | 5/5 |
| Density | 20/20 | 20/20 | 5/5 | 5/5 |
| All | 41/60 | 47/60 | 10/15 | 12/15 |

## What changed

For each saved OSCILLIS state we borrowed the food values of each of the four other seeds on the same side of the same group. We discarded their locations and assigned the smallest values to the densest parts of the recipient's body. This was the [earlier test](../donor_mirror/README.md). Here we multiplied each borrowed set by a single factor so its sum matched the recipient's food total. **Only the sensory map changed.** The food available to eat, the body, the controller and the scoring denominator stayed the same.

A pair passes only when that donor clears every comparison. The aligned cue must beat its four shifted copies on average, the spatial mean of its sensor features, and no sensing, each by more than 0.0001 percentage points of food eaten. It must also come within that margin of the real cue or do better, and the shifted average cannot beat the feature mean by more than that margin. The primary requires 12 of 15 recipients overall and at least 3 of 5 in each group. The two separate majority checks needed 10 recoveries and a net gain of 10 respectively. Both got six.

## Which failures changed?

- **When the recipient's [own values in body order](../body_mirror/README.md) worked**, 6 of 11 failed swaps recovered. Recipients 51 and 54 went from two passing donors to three. Recipient 52 went from one to two. The three reversal recoveries cleared the minimum advantage by only about 0.000010 to 0.000036 percentage points.
- **When even the recipient's own values failed**, none of the eight swaps recovered. All eight belong to recipients 53 and 55. The number of recipients helped by at least one donor stayed at 13; the number passing with all four rose from six to nine.
- In reversal, scaling up rescued 51 with donor 53, and 52 and 54 with donor 55. In pulse, scaling down donor 56 rescued 57, 58 and 60, but not 59. As a *recipient*, 56 passed with every donor both times.
- No pair passed on the sensing-off side (X), before or after scaling. The separate movement forecast got the sign of the donor-averaged aligned advantage over shifts right for all 15 Y recipients. It used the controller's displacements, not a prediction of which displacements it would choose.

## How to read the original report

The [report and full tables](REPORT.md) are preserved as scored. Three qualifications from the [review](verification/REVIEW.md) matter:

1. Matching the total was enough to recover three of donor 56's four failures. That does **not** show the controller reads a total. Scaling also brought the sorted values closer to the recipient's in 56 of 60 Y pairs, and the sensor is nonlinear. Matching the raw total does not match the strength of the computed features.
2. “None got worse” refers to the count of passing donors per recipient. The smallest required advantage, J, fell in 10 of 60 Y pairs. The aligned advantage over shifts, averaged over donors, fell for 53 and 55.
3. The packing and food-overlap split among the six recoveries was noticed **after scoring**. It is exploratory, not a pre-set prediction.

These are one-meal comparisons on 30 previously studied states, not 60 independent trials per side. The differences do not establish a cause for the group pattern or predict longer-term performance.

## Recheck the score

From the root of the checkout or the standalone archive, using Python 3 and its standard library:

```sh
python3 -B study/scaled_donor/score.py --check
python3 -B study/scaled_donor/score.py --tables
```

The first command verifies the recorded inputs and reproduces [score.json](results/score.json) byte for byte. The second prints the report's closing tables (the heading levels differ). Neither runs the simulation. See [verification](verification/README.md) for what was independently reconstructed from the arrivals and what was checked by code review.
