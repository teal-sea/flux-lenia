# Does matching the donor cue total to the recipient rescue failed swaps? Result

**It rescued 6 of the 19 failed swaps and broke none of the 41 that worked. The registered claim is still not
supported.** 12 of 15 recipients now pass with at least 3 of 4 donors, which meets the overall minimum of 12, but only
2 of 5 do in the reversal group, where 3 were needed.

| Sensing on, all pairs | Unscaled | Scaled | Rescued | Lost |
| --- | ---: | ---: | ---: | ---: |
| Reversal | 5/20 | 8/20 | 3 | 0 |
| Pulse | 16/20 | 19/20 | 3 | 0 |
| Density | 20/20 | 20/20 | 0 | 0 |
| **Total** | **41/60** | **47/60** | **6** | **0** |

Six rescues are fewer than the 10 fixed in advance for a gross majority (at least 10 of 19), and a net change
of +6 is less than the 10 fixed for a net majority improvement. Matching the total was enough to fix some of the
failures in this panel, not most of them.

All validity checks passed. One freeze, one capture, no repeats. Rules: [PROTOCOL.md](PROTOCOL.md).

## How to read it
Another seed's food values are laid out in this body's density order, densest cell gets the least, and given
to the food sensor. *Scaled* means all of them were first multiplied by one number, so that they add up to
the recipient's food total. The body, genome, controller and the food that is eaten are the recipient's own.

- Y: history ended with sensing on. X: ended with it off. 15 recipients each, four donors each.
- *Aligned*: the cue in place. *Shifted*: moved 32 cells north, east, south or west. *Mean signal*: the average
  of each sensor feature, no pattern. *Blind*: no food sensing.
- *Unscaled* readings come from the [preceding study](../donor_mirror/README.md), and *real map*, *own values*
  and *fixed values* from the [one before](../body_mirror/README.md). None was measured again. Their decisions
  were rebuilt from the raw fractions. Blind was measured, and all 30 results match exactly.
- A pair passes if the aligned cue beats its average shifted copy, its mean signal and blind, each by more than
  the floor p = 0.0001 percentage points (pp) of the food present; trails the real map by no more than p; and
  the average shifted copy does not beat the mean signal by more than p.
- The four readings of a recipient share its body, and donors are reused. 60 pairs are not 60 independent tests.

## Registered answers

| Question | Result | Met |
| --- | --- | --- |
| **Primary: 3 of 4 donors pass, Y; 12 of 15 and 3 of 5 in every group** | 12/15 (reversal 2, pulse 5, density 5) | **no** |
| Paired: gross majority rescue, at least 10 of 19 | 6 of 19 | no |
| Paired: net majority improvement, at least 10 of 60 | 6 rescued - 0 lost = 6 | no |
| Secondary: movement forecast of aligned minus average shift, Y | 15/15 signs, mean error 0.000006 pp against 0.000381 for predicting zero | yes |

The forecast uses displacements that were already computed. It does not say why the controller chose them.

## The six rescued pairs

| Recipient | Donor | Scale | Failed before | Aligned, change | Mean signal, change | J before | J now |
| ---: | ---: | ---: | --- | ---: | ---: | ---: | ---: |
| 51 | 53 | 1.318 | average shift, mean signal | +0.000016 | -0.000027 | +0.000070 | +0.000112 |
| 52 | 55 | 1.280 | average shift, mean signal | +0.000035 | -0.000027 | +0.000075 | +0.000136 |
| 54 | 55 | 1.296 | average shift, mean signal | +0.000040 | -0.000019 | +0.000051 | +0.000110 |
| 57 | 56 | 0.813 | real map | +0.000174 | +0.000012 | +0.000131 | +0.000293 |
| 58 | 56 | 0.838 | average shift, mean signal | +0.000104 | -0.000003 | +0.000030 | +0.000137 |
| 60 | 56 | 0.885 | real map | +0.000070 | +0.000000 | +0.000174 | +0.000244 |

pp. J is the smallest of the three required advantages and must exceed 0.0001.

- **Rescues came from both directions**: poorer donors scaled up in reversal, a richer donor scaled down in pulse.
- **The three reversal rescues are narrow.** They clear the floor by 0.000010 to 0.000036 pp. In these the aligned
  cue gained and its mean signal fell. In the pulse rescues nearly all of the change was in the aligned cue.
- **Donor 56 was mostly a matter of total.** Its values failed in all four other pulse recipients and now pass
  in three. In 59 they still trail the real map, by 0.000124 pp, less than the 0.000202 before. Recipient 56 passed with every donor before
  and still does.

## The 13 that still fail
- **Eight belong to 53 and 55**, which also failed with their own values. Every one still misses both the
  mean signal and the real map comparison. In 55, two pairs now also miss the comparison with the average shift.
- **Five belong to recipients that pass with their own values**: 51 with 54, 52 with 53, 52 with 54, 54 with 53, and
  59 with 56. Seen afterwards, not planned: in 51 and 52, donor 54's total was already within 3% of the recipient's, so matching it could
  hardly change anything. Something other than the total separates those cues from the recipients' own values;
  this study does not say what.

## Recipients
51 and 54 moved from 2 to 3 passing donors and are the two new robust successes. 52 moved from 1 to 2 and
misses. 57, 58 and 60 moved from 3 to 4. The number with at least one passing donor stayed at 13 of 15; those with
all four rose from 6 to 9. None got worse. Of the 13 that passed with their own values, only 52 falls short.

## Beyond pass and fail
- **Most readings moved a little.** The aligned result rose in 46 of 60 pairs, and aligned minus mean signal in
  50 of 60. On donor averages the latter rose in 15 of 15 recipients, by a median of only 0.000025 pp.
- **Against own values.** The aligned cue was within p of the own-value cue, or better, in 49 of 60 pairs, up from
  43. It passed the rule and met this with at least 3 donors in 9 of 15 recipients, up from 6.
- **Values became more alike.** The median gap between sorted donor and recipient values fell from 0.0052 to 0.0018
  in reversal, 0.0011 to 0.0005 in pulse and 0.0007 to 0.0005 in density. It rose slightly in 4 of 60 pairs,
  including 52 with 54. Scaling therefore changes similarity as well as the total, and the two are not separated here.
- **The meal, not only the signal.** Scaling changes only the signal; the edible food and the denominator are fixed.
  Aligned scaled minus aligned unscaled had no single route. In the three reversal rescues packing rose and overlap
  with food fell; in the three pulse rescues it was the other way round. On donor averages packing rose in 9 of 15 recipients, overlap with
  food in 8. Against the average shift the aligned gain is packing in 15 of 15 and overlap goes the other way in
  15 of 15. Against the real map, overlap favors the aligned cue in 15 of 15 and packing splits 7 to 8.
- **X.** No pair passed before or after. The aligned cue lost to blind in all 60. Scaling lowered the aligned
  result on the donor average in 10 of 15.

## Limits
- One meal from each of 30 saved states already used in several studies. All earlier outcomes were known. This is
  not a held-out test, and says nothing about new seeds or later meals.
- Matching the total matches the average of the raw map, not the size or spread of the sensor's nonlinear features.
  The rescues do not show that the controller reads a total. The remaining failures do not show that it reads
  shape, or that a seed's own values are required.
- The cues still resemble the recipient's real food: median correlation +0.827 over Y pairs. Multiplying a
  map by one number leaves this unchanged.
- The groups differ in history, in seeds and in how far apart their food values were. The misses are concentrated
  in reversal, but its history is not shown to be the reason.
- Nothing here shows a learned body representation, navigation, or lasting benefit. The passes are not a formal
  equivalence result.

## Checks
750 of 750 rows in order. Every cue equals the unscaled map of the same pair times its scale, bit for bit, and
those unscaled maps match the hashes recorded in the preceding study. Scaled totals equal the recipient's within 2.3e-16
relative. Every hash and forecast was recomputed bit for bit at the freeze commit before anything moved. Largest
relative mass error 4.1e-16; packing + overlap = meal within 3.5e-18. All 30 blind arrivals and meals are identical
to the earlier records. For both seed 51 states the 20 spatial cues gave exactly the engine's ordinary sensing
displacements. No Y reading was closer than 5.4e-6 pp to an edge of the rule. The mean-signal arm is not an ordinary
engine mode; it is covered by code review and made-up fields. Displacements were computed in one process and
used in the next, after hash comparison with the freeze.

```sh
python3 -B study/scaled_donor/score.py --check     # reproduces score.json byte for byte
python3 -B study/scaled_donor/score.py --tables    # prints everything below
```

Neither command recomputes a meal from the stored densities. The independent checker is separate.

## Tables

### Paired outcomes

Y, scaled against unscaled, same recipient and donor:

| Pairs | Of | Passed unscaled | Pass scaled | Still passing | Lost | Rescued | Still failing |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| All | 60 | 41 | 47 | 41 | 0 | 6 | 13 |
| reversal | 20 | 5 | 8 | 5 | 0 | 3 | 12 |
| pulse | 20 | 16 | 19 | 16 | 0 | 3 | 1 |
| density | 20 | 20 | 20 | 20 | 0 | 0 | 0 |
| Recipient passed with own values | 52 | 41 | 47 | 41 | 0 | 6 | 5 |
| Recipient failed with own values | 8 | 0 | 0 | 0 | 0 | 0 | 8 |
| Recipients 51, 52, 54 | 12 | 5 | 8 | 5 | 0 | 3 | 4 |
| Recipients 53, 55 | 8 | 0 | 0 | 0 | 0 | 0 | 8 |
| Donor 56 to recipients 57 to 60 | 4 | 0 | 3 | 0 | 0 | 3 | 1 |
| Recipient 56 | 4 | 4 | 4 | 4 | 0 | 0 | 0 |
| Recipient 51 | 4 | 2 | 3 | 2 | 0 | 1 | 1 |
| Recipient 52 | 4 | 1 | 2 | 1 | 0 | 1 | 2 |
| Recipient 53 | 4 | 0 | 0 | 0 | 0 | 0 | 4 |
| Recipient 54 | 4 | 2 | 3 | 2 | 0 | 1 | 1 |
| Recipient 55 | 4 | 0 | 0 | 0 | 0 | 0 | 4 |
| Recipient 56 | 4 | 4 | 4 | 4 | 0 | 0 | 0 |
| Recipient 57 | 4 | 3 | 4 | 3 | 0 | 1 | 0 |
| Recipient 58 | 4 | 3 | 4 | 3 | 0 | 1 | 0 |
| Recipient 59 | 4 | 3 | 3 | 3 | 0 | 0 | 1 |
| Recipient 60 | 4 | 3 | 4 | 3 | 0 | 1 | 0 |
| Recipient 61 | 4 | 4 | 4 | 4 | 0 | 0 | 0 |
| Recipient 62 | 4 | 4 | 4 | 4 | 0 | 0 | 0 |
| Recipient 63 | 4 | 4 | 4 | 4 | 0 | 0 | 0 |
| Recipient 64 | 4 | 4 | 4 | 4 | 0 | 0 | 0 |
| Recipient 65 | 4 | 4 | 4 | 4 | 0 | 0 | 0 |
| Values from 51 | 4 | 2 | 2 | 2 | 0 | 0 | 2 |
| Values from 52 | 4 | 2 | 2 | 2 | 0 | 0 | 2 |
| Values from 53 | 4 | 0 | 1 | 0 | 0 | 1 | 3 |
| Values from 54 | 4 | 0 | 0 | 0 | 0 | 0 | 4 |
| Values from 55 | 4 | 1 | 3 | 1 | 0 | 2 | 1 |
| Values from 56 | 4 | 0 | 3 | 0 | 0 | 3 | 1 |
| Values from 57 | 4 | 4 | 4 | 4 | 0 | 0 | 0 |
| Values from 58 | 4 | 4 | 4 | 4 | 0 | 0 | 0 |
| Values from 59 | 4 | 4 | 4 | 4 | 0 | 0 | 0 |
| Values from 60 | 4 | 4 | 4 | 4 | 0 | 0 | 0 |
| Values from 61 | 4 | 4 | 4 | 4 | 0 | 0 | 0 |
| Values from 62 | 4 | 4 | 4 | 4 | 0 | 0 | 0 |
| Values from 63 | 4 | 4 | 4 | 4 | 0 | 0 | 0 |
| Values from 64 | 4 | 4 | 4 | 4 | 0 | 0 | 0 |
| Values from 65 | 4 | 4 | 4 | 4 | 0 | 0 | 0 |

X, scaled against unscaled, same recipient and donor:

| Pairs | Of | Passed unscaled | Pass scaled | Still passing | Lost | Rescued | Still failing |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| All | 60 | 0 | 0 | 0 | 0 | 0 | 60 |
| reversal | 20 | 0 | 0 | 0 | 0 | 0 | 20 |
| pulse | 20 | 0 | 0 | 0 | 0 | 0 | 20 |
| density | 20 | 0 | 0 | 0 | 0 | 0 | 20 |
| Recipient passed with own values | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| Recipient failed with own values | 60 | 0 | 0 | 0 | 0 | 0 | 60 |
| Recipients 51, 52, 54 | 12 | 0 | 0 | 0 | 0 | 0 | 12 |
| Recipients 53, 55 | 8 | 0 | 0 | 0 | 0 | 0 | 8 |
| Donor 56 to recipients 57 to 60 | 4 | 0 | 0 | 0 | 0 | 0 | 4 |
| Recipient 56 | 4 | 0 | 0 | 0 | 0 | 0 | 4 |

Recipients, total (reversal/pulse/density):

| State | Donors passing | Unscaled | Scaled |
| --- | --- | --- | --- |
| Y | at least 1 | 13/15 (3/5/5) | 13/15 (3/5/5) |
| Y | at least 3 | 10/15 (0/5/5) | 12/15 (2/5/5) |
| Y | all 4 | 6/15 (0/1/5) | 9/15 (0/4/5) |
| X | at least 1 | 0/15 (0/0/0) | 0/15 (0/0/0) |
| X | at least 3 | 0/15 (0/0/0) | 0/15 (0/0/0) |
| X | all 4 | 0/15 (0/0/0) | 0/15 (0/0/0) |

Recipients with at least 3 passing donors now, against earlier decisions:

| State | Compared with | Retained | Gained | Lost | Still missed |
| --- | --- | --- | --- | --- | --- |
| Y | unscaled donors, 3 of 4 | 56, 57, 58, 59, 60, 61, 62, 63, 64, 65 | 51, 54 | none | 52, 53, 55 |
| Y | own values | 51, 54, 56, 57, 58, 59, 60, 61, 62, 63, 64, 65 | none | 52 | 53, 55 |
| Y | fixed values | 56, 57, 58, 59, 60, 61, 62, 63, 64, 65 | 51, 54 | none | 52, 53, 55 |
| X | unscaled donors, 3 of 4 | none | none | none | 51, 52, 53, 54, 55, 56, 57, 58, 59, 60, 61, 62, 63, 64, 65 |
| X | own values | none | none | none | 51, 52, 53, 54, 55, 56, 57, 58, 59, 60, 61, 62, 63, 64, 65 |
| X | fixed values | none | none | none | 51, 52, 53, 54, 55, 56, 57, 58, 59, 60, 61, 62, 63, 64, 65 |

### Every pair, Y

Failed: comparisons not met. d is scaled minus unscaled. pp.

| Recipient | Donor | Scale | Unscaled failed | Scaled failed | Outcome | J unscaled | J scaled | d aligned | d mean signal | d (aligned - mean) | d average shift |
| ---: | ---: | ---: | --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 51 | 52 | 0.984741 | none | none | still passing | +0.000104 | +0.000107 | +0.000003 | +0.000002 | +0.000001 | +0.000001 |
| 51 | 53 | 1.317947 | average shift, mean | none | **rescued** | +0.000070 | +0.000112 | +0.000016 | -0.000027 | +0.000042 | -0.000041 |
| 51 | 54 | 0.972415 | average shift, mean, real | average shift, mean, real | still failing | -0.000008 | +0.000000 | +0.000011 | +0.000004 | +0.000007 | +0.000002 |
| 51 | 55 | 1.260160 | none | none | still passing | +0.000126 | +0.000194 | +0.000044 | -0.000024 | +0.000068 | -0.000045 |
| 52 | 51 | 1.015496 | none | none | still passing | +0.000203 | +0.000206 | +0.000001 | -0.000002 | +0.000003 | -0.000003 |
| 52 | 53 | 1.338370 | average shift, mean | average shift, mean | still failing | +0.000030 | +0.000064 | +0.000005 | -0.000030 | +0.000035 | -0.000029 |
| 52 | 54 | 0.987483 | average shift, mean | average shift, mean | still failing | +0.000032 | +0.000034 | +0.000003 | +0.000002 | +0.000001 | +0.000002 |
| 52 | 55 | 1.279687 | average shift, mean | none | **rescued** | +0.000075 | +0.000136 | +0.000035 | -0.000027 | +0.000061 | -0.000028 |
| 53 | 51 | 0.758756 | mean, real | mean, real | still failing | -0.000069 | +0.000037 | +0.000088 | -0.000018 | +0.000106 | +0.000239 |
| 53 | 52 | 0.747178 | mean, real | mean, real | still failing | -0.000044 | +0.000035 | +0.000062 | -0.000017 | +0.000079 | +0.000250 |
| 53 | 54 | 0.737826 | mean, real | mean, real | still failing | -0.000000 | +0.000037 | +0.000021 | -0.000016 | +0.000038 | +0.000206 |
| 53 | 55 | 0.956154 | mean, real | mean, real | still failing | -0.000260 | -0.000241 | +0.000011 | -0.000008 | +0.000019 | +0.000033 |
| 54 | 51 | 1.028367 | none | none | still passing | +0.000262 | +0.000279 | +0.000014 | -0.000003 | +0.000017 | -0.000005 |
| 54 | 52 | 1.012675 | none | none | still passing | +0.000236 | +0.000242 | +0.000005 | -0.000001 | +0.000006 | -0.000002 |
| 54 | 53 | 1.355334 | average shift, mean | average shift, mean | still failing | +0.000022 | +0.000059 | +0.000016 | -0.000020 | +0.000037 | -0.000022 |
| 54 | 55 | 1.295908 | average shift, mean | none | **rescued** | +0.000051 | +0.000110 | +0.000040 | -0.000019 | +0.000059 | -0.000022 |
| 55 | 51 | 0.793550 | mean, real | average shift, mean, real | still failing | -0.000222 | -0.000212 | +0.000066 | +0.000055 | +0.000010 | +0.000139 |
| 55 | 52 | 0.781441 | mean, real | average shift, mean, real | still failing | -0.000200 | -0.000181 | +0.000087 | +0.000068 | +0.000019 | +0.000167 |
| 55 | 53 | 1.045857 | mean, real | mean, real | still failing | -0.000063 | -0.000104 | -0.000018 | +0.000023 | -0.000041 | -0.000028 |
| 55 | 54 | 0.771660 | average shift, mean, real | average shift, mean, real | still failing | -0.000226 | -0.000183 | +0.000121 | +0.000078 | +0.000043 | +0.000180 |
| 56 | 57 | 1.230125 | none | none | still passing | +0.000348 | +0.000467 | +0.000119 | +0.000055 | +0.000064 | +0.000045 |
| 56 | 58 | 1.193794 | none | none | still passing | +0.000422 | +0.000534 | +0.000113 | +0.000048 | +0.000065 | +0.000038 |
| 56 | 59 | 1.170351 | none | none | still passing | +0.000465 | +0.000560 | +0.000095 | +0.000042 | +0.000052 | +0.000031 |
| 56 | 60 | 1.129866 | none | none | still passing | +0.000518 | +0.000574 | +0.000056 | +0.000033 | +0.000022 | +0.000023 |
| 57 | 56 | 0.812926 | real | none | **rescued** | +0.000131 | +0.000293 | +0.000174 | +0.000012 | +0.000162 | +0.000022 |
| 57 | 58 | 0.970466 | none | none | still passing | +0.000565 | +0.000563 | -0.000012 | -0.000010 | -0.000002 | -0.000009 |
| 57 | 59 | 0.951408 | none | none | still passing | +0.000507 | +0.000506 | -0.000015 | -0.000015 | -0.000001 | -0.000016 |
| 57 | 60 | 0.918497 | none | none | still passing | +0.000418 | +0.000446 | +0.000008 | -0.000019 | +0.000028 | -0.000017 |
| 58 | 56 | 0.837665 | average shift, mean | none | **rescued** | +0.000030 | +0.000137 | +0.000104 | -0.000003 | +0.000107 | -0.000003 |
| 58 | 57 | 1.030433 | none | none | still passing | +0.000191 | +0.000189 | +0.000016 | +0.000018 | -0.000002 | +0.000019 |
| 58 | 59 | 0.980362 | none | none | still passing | +0.000267 | +0.000269 | -0.000008 | -0.000009 | +0.000002 | -0.000011 |
| 58 | 60 | 0.946450 | none | none | still passing | +0.000193 | +0.000212 | -0.000000 | -0.000019 | +0.000019 | -0.000022 |
| 59 | 56 | 0.854445 | real | real | still failing | +0.000151 | +0.000162 | +0.000078 | +0.000068 | +0.000010 | +0.000044 |
| 59 | 57 | 1.051074 | none | none | still passing | +0.000284 | +0.000309 | +0.000018 | -0.000007 | +0.000024 | +0.000003 |
| 59 | 58 | 1.020031 | none | none | still passing | +0.000415 | +0.000434 | +0.000016 | -0.000004 | +0.000019 | +0.000000 |
| 59 | 60 | 0.965408 | none | none | still passing | +0.000342 | +0.000326 | -0.000006 | +0.000009 | -0.000015 | +0.000002 |
| 60 | 56 | 0.885061 | real | none | **rescued** | +0.000174 | +0.000244 | +0.000070 | +0.000000 | +0.000070 | +0.000005 |
| 60 | 57 | 1.088735 | none | none | still passing | +0.000403 | +0.000413 | +0.000029 | +0.000019 | +0.000010 | +0.000019 |
| 60 | 58 | 1.056580 | none | none | still passing | +0.000579 | +0.000592 | +0.000024 | +0.000011 | +0.000013 | +0.000009 |
| 60 | 59 | 1.035831 | none | none | still passing | +0.000514 | +0.000518 | +0.000010 | +0.000006 | +0.000004 | +0.000006 |
| 61 | 62 | 0.909989 | none | none | still passing | +0.000460 | +0.000504 | +0.000008 | -0.000037 | +0.000045 | -0.000021 |
| 61 | 63 | 0.958162 | none | none | still passing | +0.000484 | +0.000497 | -0.000005 | -0.000018 | +0.000013 | -0.000010 |
| 61 | 64 | 0.985015 | none | none | still passing | +0.000365 | +0.000370 | -0.000001 | -0.000006 | +0.000005 | -0.000004 |
| 61 | 65 | 0.981281 | none | none | still passing | +0.000487 | +0.000493 | -0.000001 | -0.000008 | +0.000006 | -0.000005 |
| 62 | 61 | 1.098915 | none | none | still passing | +0.000225 | +0.000252 | +0.000030 | +0.000004 | +0.000026 | +0.000033 |
| 62 | 63 | 1.052938 | none | none | still passing | +0.000383 | +0.000412 | +0.000027 | -0.000003 | +0.000029 | +0.000019 |
| 62 | 64 | 1.082447 | none | none | still passing | +0.000265 | +0.000295 | +0.000030 | +0.000001 | +0.000030 | +0.000028 |
| 62 | 65 | 1.078344 | none | none | still passing | +0.000391 | +0.000439 | +0.000047 | -0.000000 | +0.000047 | +0.000029 |
| 63 | 61 | 1.043665 | none | none | still passing | +0.000320 | +0.000320 | +0.000014 | +0.000014 | -0.000000 | +0.000013 |
| 63 | 62 | 0.949723 | none | none | still passing | +0.000475 | +0.000473 | -0.000010 | -0.000009 | -0.000002 | -0.000012 |
| 63 | 64 | 1.028025 | none | none | still passing | +0.000352 | +0.000354 | +0.000010 | +0.000009 | +0.000001 | +0.000008 |
| 63 | 65 | 1.024129 | none | none | still passing | +0.000504 | +0.000509 | +0.000012 | +0.000007 | +0.000005 | +0.000007 |
| 64 | 61 | 1.015213 | none | none | still passing | +0.000460 | +0.000452 | +0.000003 | +0.000011 | -0.000008 | +0.000010 |
| 64 | 62 | 0.923833 | none | none | still passing | +0.000590 | +0.000658 | +0.000010 | -0.000058 | +0.000068 | -0.000045 |
| 64 | 63 | 0.972739 | none | none | still passing | +0.000643 | +0.000657 | -0.000007 | -0.000020 | +0.000014 | -0.000015 |
| 64 | 65 | 0.996210 | none | none | still passing | +0.000666 | +0.000668 | -0.000001 | -0.000003 | +0.000002 | -0.000002 |
| 65 | 61 | 1.019076 | none | none | still passing | +0.000222 | +0.000214 | +0.000008 | +0.000016 | -0.000008 | +0.000015 |
| 65 | 62 | 0.927348 | none | none | still passing | +0.000350 | +0.000393 | -0.000025 | -0.000068 | +0.000043 | -0.000055 |
| 65 | 63 | 0.976440 | none | none | still passing | +0.000423 | +0.000432 | -0.000012 | -0.000021 | +0.000009 | -0.000017 |
| 65 | 64 | 1.003805 | none | none | still passing | +0.000296 | +0.000295 | +0.000002 | +0.000003 | -0.000002 | +0.000003 |

Scaled contrasts for every pair, Y, pp (H is aligned):

| Recipient | Donor | H, % eaten | H - avg shift | H - mean | H - blind | H - real | H - own | avg shift - mean | H - best shift | H - north | H - east | H - south | H - west |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 51 | 52 | 0.372432 | +0.000107 | +0.000119 | +0.000664 | -0.000026 | -0.000049 | +0.000012 | +0.000104 | +0.000105 | +0.000109 | +0.000108 | +0.000104 |
| 51 | 53 | 0.372427 | +0.000150 | +0.000112 | +0.000659 | -0.000031 | -0.000054 | -0.000038 | +0.000148 | +0.000149 | +0.000152 | +0.000151 | +0.000148 |
| 51 | 54 | 0.372337 | +0.000000 | +0.000023 | +0.000568 | -0.000121 | -0.000144 | +0.000023 | -0.000001 | -0.000001 | +0.000001 | +0.000001 | -0.000001 |
| 51 | 55 | 0.372508 | +0.000254 | +0.000194 | +0.000739 | +0.000050 | +0.000027 | -0.000060 | +0.000252 | +0.000252 | +0.000256 | +0.000256 | +0.000252 |
| 52 | 51 | 0.329540 | +0.000224 | +0.000206 | +0.000791 | +0.000078 | +0.000061 | -0.000018 | +0.000223 | +0.000229 | +0.000223 | +0.000223 | +0.000223 |
| 52 | 53 | 0.329401 | +0.000064 | +0.000065 | +0.000651 | -0.000062 | -0.000078 | +0.000002 | +0.000055 | +0.000075 | +0.000067 | +0.000055 | +0.000058 |
| 52 | 54 | 0.329368 | +0.000047 | +0.000034 | +0.000619 | -0.000095 | -0.000111 | -0.000014 | +0.000035 | +0.000064 | +0.000037 | +0.000053 | +0.000035 |
| 52 | 55 | 0.329471 | +0.000141 | +0.000136 | +0.000722 | +0.000008 | -0.000008 | -0.000004 | +0.000125 | +0.000138 | +0.000155 | +0.000125 | +0.000145 |
| 53 | 51 | 0.647544 | +0.000414 | +0.000037 | +0.002570 | -0.000220 | +0.000256 | -0.000377 | +0.000366 | +0.000366 | +0.000481 | +0.000379 | +0.000430 |
| 53 | 52 | 0.647543 | +0.000376 | +0.000035 | +0.002568 | -0.000222 | +0.000254 | -0.000341 | +0.000336 | +0.000336 | +0.000442 | +0.000346 | +0.000380 |
| 53 | 54 | 0.647545 | +0.000275 | +0.000037 | +0.002571 | -0.000220 | +0.000257 | -0.000238 | +0.000248 | +0.000248 | +0.000304 | +0.000273 | +0.000275 |
| 53 | 55 | 0.647267 | +0.000194 | -0.000241 | +0.002293 | -0.000498 | -0.000021 | -0.000435 | +0.000122 | +0.000122 | +0.000253 | +0.000162 | +0.000237 |
| 54 | 51 | 0.254089 | +0.000304 | +0.000279 | +0.000802 | +0.000153 | +0.000135 | -0.000025 | +0.000286 | +0.000298 | +0.000313 | +0.000286 | +0.000319 |
| 54 | 52 | 0.254052 | +0.000267 | +0.000242 | +0.000766 | +0.000116 | +0.000098 | -0.000024 | +0.000257 | +0.000266 | +0.000267 | +0.000257 | +0.000275 |
| 54 | 53 | 0.253870 | +0.000060 | +0.000059 | +0.000583 | -0.000066 | -0.000084 | -0.000001 | +0.000044 | +0.000081 | +0.000044 | +0.000060 | +0.000057 |
| 54 | 55 | 0.253920 | +0.000114 | +0.000110 | +0.000633 | -0.000016 | -0.000034 | -0.000004 | +0.000108 | +0.000118 | +0.000114 | +0.000115 | +0.000108 |
| 55 | 51 | 0.542155 | +0.000066 | -0.000212 | +0.002396 | -0.000232 | -0.000057 | -0.000278 | +0.000028 | +0.000028 | +0.000120 | +0.000048 | +0.000069 |
| 55 | 52 | 0.542185 | +0.000052 | -0.000181 | +0.002427 | -0.000202 | -0.000026 | -0.000233 | +0.000022 | +0.000022 | +0.000099 | +0.000038 | +0.000049 |
| 55 | 53 | 0.542262 | +0.000193 | -0.000104 | +0.002503 | -0.000125 | +0.000050 | -0.000297 | +0.000083 | +0.000083 | +0.000270 | +0.000092 | +0.000325 |
| 55 | 54 | 0.542184 | +0.000015 | -0.000183 | +0.002425 | -0.000203 | -0.000028 | -0.000198 | +0.000001 | +0.000001 | +0.000047 | +0.000012 | +0.000002 |
| 56 | 57 | 0.351140 | +0.000611 | +0.000563 | +0.000467 | +0.000287 | +0.000163 | -0.000049 | +0.000585 | +0.000636 | +0.000605 | +0.000619 | +0.000585 |
| 56 | 58 | 0.351207 | +0.000659 | +0.000630 | +0.000534 | +0.000354 | +0.000231 | -0.000030 | +0.000609 | +0.000690 | +0.000665 | +0.000675 | +0.000609 |
| 56 | 59 | 0.351232 | +0.000704 | +0.000655 | +0.000560 | +0.000379 | +0.000256 | -0.000049 | +0.000668 | +0.000732 | +0.000704 | +0.000714 | +0.000668 |
| 56 | 60 | 0.351247 | +0.000740 | +0.000669 | +0.000574 | +0.000393 | +0.000270 | -0.000070 | +0.000704 | +0.000766 | +0.000732 | +0.000756 | +0.000704 |
| 57 | 56 | 0.696944 | +0.000377 | +0.000293 | +0.002955 | +0.000013 | -0.000095 | -0.000083 | +0.000302 | +0.000400 | +0.000375 | +0.000429 | +0.000302 |
| 57 | 58 | 0.697213 | +0.000663 | +0.000563 | +0.003224 | +0.000283 | +0.000175 | -0.000100 | +0.000607 | +0.000718 | +0.000655 | +0.000672 | +0.000607 |
| 57 | 59 | 0.697156 | +0.000590 | +0.000506 | +0.003167 | +0.000226 | +0.000118 | -0.000085 | +0.000535 | +0.000639 | +0.000583 | +0.000605 | +0.000535 |
| 57 | 60 | 0.697096 | +0.000541 | +0.000446 | +0.003107 | +0.000166 | +0.000058 | -0.000095 | +0.000475 | +0.000583 | +0.000536 | +0.000568 | +0.000475 |
| 58 | 56 | 0.760196 | +0.000204 | +0.000137 | +0.004459 | +0.000051 | -0.000167 | -0.000067 | +0.000169 | +0.000244 | +0.000169 | +0.000186 | +0.000217 |
| 58 | 57 | 0.760248 | +0.000246 | +0.000189 | +0.004511 | +0.000103 | -0.000115 | -0.000057 | +0.000199 | +0.000302 | +0.000199 | +0.000239 | +0.000244 |
| 58 | 59 | 0.760329 | +0.000362 | +0.000269 | +0.004592 | +0.000184 | -0.000035 | -0.000092 | +0.000302 | +0.000432 | +0.000302 | +0.000355 | +0.000358 |
| 58 | 60 | 0.760272 | +0.000311 | +0.000212 | +0.004535 | +0.000127 | -0.000092 | -0.000099 | +0.000250 | +0.000385 | +0.000250 | +0.000312 | +0.000298 |
| 59 | 56 | 0.603418 | +0.000216 | +0.000162 | +0.003114 | -0.000124 | -0.000210 | -0.000055 | +0.000185 | +0.000295 | +0.000186 | +0.000185 | +0.000200 |
| 59 | 57 | 0.603565 | +0.000336 | +0.000309 | +0.003261 | +0.000023 | -0.000063 | -0.000028 | +0.000309 | +0.000381 | +0.000327 | +0.000309 | +0.000329 |
| 59 | 58 | 0.603690 | +0.000504 | +0.000434 | +0.003386 | +0.000148 | +0.000062 | -0.000070 | +0.000471 | +0.000545 | +0.000506 | +0.000471 | +0.000496 |
| 59 | 60 | 0.603583 | +0.000390 | +0.000326 | +0.003279 | +0.000041 | -0.000045 | -0.000063 | +0.000366 | +0.000449 | +0.000374 | +0.000366 | +0.000370 |
| 60 | 56 | 0.605080 | +0.000297 | +0.000244 | +0.001842 | -0.000040 | -0.000210 | -0.000053 | +0.000279 | +0.000279 | +0.000296 | +0.000292 | +0.000323 |
| 60 | 57 | 0.605248 | +0.000459 | +0.000413 | +0.002011 | +0.000129 | -0.000041 | -0.000047 | +0.000449 | +0.000449 | +0.000459 | +0.000455 | +0.000475 |
| 60 | 58 | 0.605428 | +0.000661 | +0.000592 | +0.002190 | +0.000308 | +0.000139 | -0.000069 | +0.000649 | +0.000649 | +0.000659 | +0.000652 | +0.000683 |
| 60 | 59 | 0.605354 | +0.000580 | +0.000518 | +0.002116 | +0.000234 | +0.000065 | -0.000062 | +0.000567 | +0.000568 | +0.000585 | +0.000567 | +0.000601 |
| 61 | 62 | 0.748404 | +0.000607 | +0.000504 | +0.001435 | +0.000272 | +0.000170 | -0.000102 | +0.000595 | +0.000601 | +0.000617 | +0.000614 | +0.000595 |
| 61 | 63 | 0.748397 | +0.000596 | +0.000497 | +0.001428 | +0.000265 | +0.000163 | -0.000099 | +0.000580 | +0.000586 | +0.000605 | +0.000613 | +0.000580 |
| 61 | 64 | 0.748271 | +0.000445 | +0.000370 | +0.001301 | +0.000138 | +0.000036 | -0.000074 | +0.000436 | +0.000439 | +0.000454 | +0.000449 | +0.000436 |
| 61 | 65 | 0.748393 | +0.000591 | +0.000493 | +0.001424 | +0.000261 | +0.000159 | -0.000098 | +0.000580 | +0.000580 | +0.000600 | +0.000602 | +0.000582 |
| 62 | 61 | 0.571291 | +0.000306 | +0.000252 | +0.003257 | +0.000086 | -0.000135 | -0.000054 | +0.000260 | +0.000260 | +0.000318 | +0.000313 | +0.000332 |
| 62 | 63 | 0.571452 | +0.000481 | +0.000412 | +0.003417 | +0.000247 | +0.000025 | -0.000069 | +0.000409 | +0.000409 | +0.000511 | +0.000504 | +0.000500 |
| 62 | 64 | 0.571334 | +0.000345 | +0.000295 | +0.003300 | +0.000129 | -0.000092 | -0.000051 | +0.000289 | +0.000289 | +0.000362 | +0.000360 | +0.000370 |
| 62 | 65 | 0.571478 | +0.000513 | +0.000439 | +0.003444 | +0.000273 | +0.000052 | -0.000074 | +0.000447 | +0.000447 | +0.000534 | +0.000536 | +0.000534 |
| 63 | 61 | 0.699037 | +0.000385 | +0.000320 | +0.002377 | +0.000019 | -0.000166 | -0.000064 | +0.000302 | +0.000453 | +0.000328 | +0.000455 | +0.000302 |
| 63 | 62 | 0.699189 | +0.000570 | +0.000473 | +0.002529 | +0.000171 | -0.000014 | -0.000097 | +0.000450 | +0.000669 | +0.000472 | +0.000688 | +0.000450 |
| 63 | 64 | 0.699070 | +0.000423 | +0.000354 | +0.002410 | +0.000052 | -0.000133 | -0.000069 | +0.000328 | +0.000495 | +0.000358 | +0.000510 | +0.000328 |
| 63 | 65 | 0.699225 | +0.000602 | +0.000509 | +0.002565 | +0.000207 | +0.000022 | -0.000093 | +0.000487 | +0.000690 | +0.000512 | +0.000720 | +0.000487 |
| 64 | 61 | 0.736765 | +0.000468 | +0.000452 | +0.001487 | +0.000114 | -0.000028 | -0.000017 | +0.000448 | +0.000485 | +0.000448 | +0.000483 | +0.000458 |
| 64 | 62 | 0.736971 | +0.000698 | +0.000658 | +0.001692 | +0.000319 | +0.000177 | -0.000040 | +0.000672 | +0.000712 | +0.000672 | +0.000724 | +0.000683 |
| 64 | 63 | 0.736970 | +0.000698 | +0.000657 | +0.001691 | +0.000318 | +0.000176 | -0.000041 | +0.000671 | +0.000701 | +0.000671 | +0.000731 | +0.000689 |
| 64 | 65 | 0.736981 | +0.000708 | +0.000668 | +0.001703 | +0.000330 | +0.000188 | -0.000040 | +0.000675 | +0.000723 | +0.000675 | +0.000740 | +0.000693 |
| 65 | 61 | 0.832646 | +0.000279 | +0.000214 | +0.000796 | -0.000053 | -0.000209 | -0.000065 | +0.000255 | +0.000278 | +0.000292 | +0.000255 | +0.000290 |
| 65 | 62 | 0.832825 | +0.000490 | +0.000393 | +0.000975 | +0.000126 | -0.000031 | -0.000097 | +0.000430 | +0.000457 | +0.000537 | +0.000430 | +0.000535 |
| 65 | 63 | 0.832864 | +0.000530 | +0.000432 | +0.001014 | +0.000165 | +0.000008 | -0.000098 | +0.000456 | +0.000481 | +0.000589 | +0.000456 | +0.000593 |
| 65 | 64 | 0.832727 | +0.000366 | +0.000295 | +0.000877 | +0.000028 | -0.000129 | -0.000071 | +0.000323 | +0.000342 | +0.000401 | +0.000323 | +0.000399 |

### Every pair, X

Failed: comparisons not met. d is scaled minus unscaled. pp.

| Recipient | Donor | Scale | Unscaled failed | Scaled failed | Outcome | J unscaled | J scaled | d aligned | d mean signal | d (aligned - mean) | d average shift |
| ---: | ---: | ---: | --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 51 | 52 | 0.969122 | blind, shift over mean | blind, shift over mean | still failing | -0.020704 | -0.020860 | -0.000156 | -0.000104 | -0.000052 | -0.000109 |
| 51 | 53 | 0.987477 | blind, shift over mean | blind, shift over mean | still failing | -0.020587 | -0.020652 | -0.000065 | -0.000040 | -0.000025 | -0.000043 |
| 51 | 54 | 0.974967 | blind, shift over mean | blind, shift over mean | still failing | -0.020601 | -0.020732 | -0.000131 | -0.000083 | -0.000048 | -0.000088 |
| 51 | 55 | 1.019059 | blind | blind | still failing | -0.021472 | -0.021407 | +0.000065 | +0.000057 | +0.000009 | +0.000058 |
| 52 | 51 | 1.031862 | blind | blind | still failing | -0.020664 | -0.020555 | +0.000109 | +0.000077 | +0.000031 | +0.000072 |
| 52 | 53 | 1.018940 | blind | blind | still failing | -0.020412 | -0.020337 | +0.000076 | +0.000048 | +0.000028 | +0.000043 |
| 52 | 54 | 1.006032 | blind | blind | still failing | -0.020406 | -0.020382 | +0.000024 | +0.000016 | +0.000009 | +0.000014 |
| 52 | 55 | 1.051529 | blind, real | blind | still failing | -0.021012 | -0.020877 | +0.000135 | +0.000118 | +0.000017 | +0.000117 |
| 53 | 51 | 1.012682 | blind, shift over mean | blind, shift over mean | still failing | -0.017914 | -0.017854 | +0.000060 | +0.000041 | +0.000019 | +0.000043 |
| 53 | 52 | 0.981412 | blind, shift over mean | blind, shift over mean | still failing | -0.017567 | -0.017668 | -0.000101 | -0.000064 | -0.000037 | -0.000066 |
| 53 | 54 | 0.987332 | blind, shift over mean | blind, shift over mean | still failing | -0.017419 | -0.017491 | -0.000072 | -0.000043 | -0.000029 | -0.000045 |
| 53 | 55 | 1.031983 | blind, real | blind | still failing | -0.018501 | -0.018384 | +0.000117 | +0.000101 | +0.000016 | +0.000102 |
| 54 | 51 | 1.025676 | blind | blind | still failing | -0.014335 | -0.014281 | +0.000055 | +0.000042 | +0.000013 | +0.000040 |
| 54 | 52 | 0.994004 | blind | blind | still failing | -0.014172 | -0.014187 | -0.000015 | -0.000011 | -0.000004 | -0.000010 |
| 54 | 53 | 1.012831 | blind | blind | still failing | -0.014147 | -0.014115 | +0.000032 | +0.000022 | +0.000010 | +0.000020 |
| 54 | 55 | 1.045224 | average shift, mean, blind | blind | still failing | -0.014544 | -0.014467 | +0.000077 | +0.000069 | +0.000008 | +0.000069 |
| 55 | 51 | 0.981297 | blind | blind | still failing | -0.018238 | -0.018343 | -0.000105 | -0.000073 | -0.000033 | -0.000058 |
| 55 | 52 | 0.950996 | blind | blind | still failing | -0.017872 | -0.018182 | -0.000310 | -0.000199 | -0.000111 | -0.000148 |
| 55 | 53 | 0.969008 | blind | blind | still failing | -0.017736 | -0.017942 | -0.000206 | -0.000123 | -0.000083 | -0.000085 |
| 55 | 54 | 0.956732 | blind | blind | still failing | -0.017735 | -0.018022 | -0.000287 | -0.000174 | -0.000112 | -0.000122 |
| 56 | 57 | 1.130236 | average shift, mean, blind, real | average shift, mean, blind | still failing | -0.013232 | -0.013042 | +0.000190 | +0.000172 | +0.000018 | +0.000171 |
| 56 | 58 | 0.838030 | blind | blind, shift over mean | still failing | -0.011763 | -0.012518 | -0.000754 | -0.000398 | -0.000356 | -0.000277 |
| 56 | 59 | 1.033772 | blind | blind | still failing | -0.012902 | -0.012825 | +0.000077 | +0.000057 | +0.000021 | +0.000053 |
| 56 | 60 | 1.058136 | blind | blind | still failing | -0.012948 | -0.012820 | +0.000128 | +0.000092 | +0.000036 | +0.000087 |
| 57 | 56 | 0.884771 | blind, shift over mean | blind, shift over mean | still failing | -0.019834 | -0.020807 | -0.000973 | -0.000585 | -0.000388 | -0.000569 |
| 57 | 58 | 0.741465 | blind, shift over mean | blind, shift over mean | still failing | -0.014007 | -0.018570 | -0.004564 | -0.001711 | -0.002853 | -0.001474 |
| 57 | 59 | 0.914652 | blind | blind | still failing | -0.020449 | -0.021077 | -0.000628 | -0.000408 | -0.000220 | -0.000403 |
| 57 | 60 | 0.936208 | blind | blind | still failing | -0.020810 | -0.021243 | -0.000433 | -0.000292 | -0.000141 | -0.000285 |
| 58 | 56 | 1.193275 | average shift, mean, blind, real | average shift, mean, blind | still failing | -0.012438 | -0.012113 | +0.000324 | +0.000270 | +0.000054 | +0.000271 |
| 58 | 57 | 1.348682 | average shift, mean, blind, real | average shift, mean, blind | still failing | -0.012539 | -0.012117 | +0.000422 | +0.000407 | +0.000015 | +0.000410 |
| 58 | 59 | 1.233574 | average shift, mean, blind, real | average shift, mean, blind | still failing | -0.012469 | -0.012113 | +0.000357 | +0.000313 | +0.000044 | +0.000313 |
| 58 | 60 | 1.262647 | average shift, mean, blind, real | average shift, mean, blind | still failing | -0.012494 | -0.012106 | +0.000389 | +0.000340 | +0.000049 | +0.000341 |
| 59 | 56 | 0.967331 | blind | blind | still failing | -0.019034 | -0.019248 | -0.000214 | -0.000127 | -0.000087 | -0.000122 |
| 59 | 57 | 1.093312 | blind, real | blind | still failing | -0.020547 | -0.020222 | +0.000325 | +0.000279 | +0.000046 | +0.000278 |
| 59 | 58 | 0.810653 | blind | blind, shift over mean | still failing | -0.015028 | -0.017563 | -0.002535 | -0.000982 | -0.001553 | -0.000820 |
| 59 | 60 | 1.023568 | blind | blind | still failing | -0.019701 | -0.019577 | +0.000125 | +0.000082 | +0.000043 | +0.000080 |
| 60 | 56 | 0.945058 | blind, shift over mean | blind, shift over mean | still failing | -0.020409 | -0.020856 | -0.000447 | -0.000273 | -0.000174 | -0.000294 |
| 60 | 57 | 1.068139 | blind, real | blind | still failing | -0.022297 | -0.021981 | +0.000316 | +0.000275 | +0.000041 | +0.000281 |
| 60 | 58 | 0.791987 | blind, shift over mean | blind, shift over mean | still failing | -0.015548 | -0.018875 | -0.003326 | -0.001307 | -0.002020 | -0.001426 |
| 60 | 59 | 0.976975 | blind, shift over mean | blind, shift over mean | still failing | -0.020967 | -0.021131 | -0.000164 | -0.000109 | -0.000056 | -0.000116 |
| 61 | 62 | 0.900839 | blind, shift over mean | blind, shift over mean | still failing | -0.018405 | -0.019097 | -0.000693 | -0.000350 | -0.000343 | -0.000502 |
| 61 | 63 | 1.014601 | blind, shift over mean | blind, shift over mean | still failing | -0.019651 | -0.019587 | +0.000064 | +0.000035 | +0.000029 | +0.000049 |
| 61 | 64 | 1.004556 | blind, shift over mean | blind, shift over mean | still failing | -0.020163 | -0.020147 | +0.000016 | +0.000011 | +0.000005 | +0.000014 |
| 61 | 65 | 0.751847 | blind, shift over mean | blind, shift over mean | still failing | -0.014013 | -0.017414 | -0.003402 | -0.001275 | -0.002127 | -0.002140 |
| 62 | 61 | 1.110077 | blind, real | blind | still failing | -0.021784 | -0.021374 | +0.000409 | +0.000338 | +0.000071 | +0.000345 |
| 62 | 63 | 1.126285 | blind | blind, shift over mean | still failing | -0.021505 | -0.020966 | +0.000539 | +0.000375 | +0.000164 | +0.000389 |
| 62 | 64 | 1.115134 | blind, real | blind | still failing | -0.021766 | -0.021335 | +0.000431 | +0.000350 | +0.000081 | +0.000358 |
| 62 | 65 | 0.834608 | blind, shift over mean | blind, shift over mean | still failing | -0.017727 | -0.019552 | -0.001826 | -0.000860 | -0.000966 | -0.000890 |
| 63 | 61 | 0.985609 | blind, shift over mean | blind, shift over mean | still failing | -0.022582 | -0.022647 | -0.000065 | -0.000051 | -0.000013 | -0.000058 |
| 63 | 62 | 0.887875 | blind, shift over mean | blind, shift over mean | still failing | -0.020747 | -0.021652 | -0.000905 | -0.000524 | -0.000381 | -0.000708 |
| 63 | 64 | 0.990099 | blind, shift over mean | blind, shift over mean | still failing | -0.022548 | -0.022592 | -0.000045 | -0.000035 | -0.000010 | -0.000040 |
| 63 | 65 | 0.741027 | blind, shift over mean | blind, shift over mean | still failing | -0.016058 | -0.020065 | -0.004007 | -0.001676 | -0.002331 | -0.002693 |
| 64 | 61 | 0.995465 | blind, shift over mean | blind, shift over mean | still failing | -0.021464 | -0.021486 | -0.000023 | -0.000018 | -0.000005 | -0.000020 |
| 64 | 62 | 0.896753 | blind, shift over mean | blind, shift over mean | still failing | -0.019328 | -0.020222 | -0.000895 | -0.000502 | -0.000393 | -0.000658 |
| 64 | 63 | 1.010000 | blind, shift over mean | blind, shift over mean | still failing | -0.020878 | -0.020818 | +0.000059 | +0.000038 | +0.000022 | +0.000047 |
| 64 | 65 | 0.748437 | blind, shift over mean | blind, shift over mean | still failing | -0.014739 | -0.018621 | -0.003882 | -0.001607 | -0.002274 | -0.002318 |
| 65 | 61 | 1.330058 | blind, real | blind | still failing | -0.009679 | -0.009059 | +0.000620 | +0.000508 | +0.000112 | +0.000522 |
| 65 | 62 | 1.198167 | blind, shift over mean | blind, shift over mean | still failing | -0.009049 | -0.008456 | +0.000592 | +0.000351 | +0.000241 | +0.000374 |
| 65 | 63 | 1.349478 | blind, real | blind | still failing | -0.009523 | -0.008745 | +0.000778 | +0.000527 | +0.000252 | +0.000556 |
| 65 | 64 | 1.336117 | blind, real | blind | still failing | -0.009674 | -0.009036 | +0.000638 | +0.000513 | +0.000124 | +0.000529 |

Scaled contrasts for every pair, X, pp (H is aligned):

| Recipient | Donor | H, % eaten | H - avg shift | H - mean | H - blind | H - real | H - own | avg shift - mean | H - best shift | H - north | H - east | H - south | H - west |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 51 | 52 | 0.529612 | +0.000663 | +0.000778 | -0.020860 | +0.000589 | +0.000122 | +0.000115 | +0.000467 | +0.000513 | +0.000833 | +0.000467 | +0.000837 |
| 51 | 53 | 0.529819 | +0.000829 | +0.000985 | -0.020652 | +0.000796 | +0.000330 | +0.000156 | +0.000612 | +0.000643 | +0.001008 | +0.000612 | +0.001055 |
| 51 | 54 | 0.529739 | +0.000760 | +0.000905 | -0.020732 | +0.000717 | +0.000250 | +0.000145 | +0.000536 | +0.000592 | +0.000946 | +0.000536 | +0.000967 |
| 51 | 55 | 0.529064 | +0.000198 | +0.000233 | -0.021407 | +0.000042 | -0.000425 | +0.000034 | +0.000149 | +0.000155 | +0.000237 | +0.000149 | +0.000253 |
| 52 | 51 | 0.460803 | +0.000533 | +0.000468 | -0.020555 | +0.000316 | -0.000093 | -0.000065 | +0.000500 | +0.000507 | +0.000623 | +0.000500 | +0.000502 |
| 52 | 53 | 0.461021 | +0.000778 | +0.000686 | -0.020337 | +0.000534 | +0.000125 | -0.000092 | +0.000730 | +0.000732 | +0.000908 | +0.000730 | +0.000742 |
| 52 | 54 | 0.460976 | +0.000727 | +0.000640 | -0.020382 | +0.000489 | +0.000080 | -0.000087 | +0.000680 | +0.000690 | +0.000859 | +0.000680 | +0.000681 |
| 52 | 55 | 0.460481 | +0.000172 | +0.000147 | -0.020877 | -0.000006 | -0.000415 | -0.000025 | +0.000161 | +0.000163 | +0.000198 | +0.000161 | +0.000167 |
| 53 | 51 | 0.675680 | +0.000702 | +0.000811 | -0.017854 | +0.000535 | -0.000351 | +0.000110 | +0.000652 | +0.000676 | +0.000759 | +0.000652 | +0.000719 |
| 53 | 52 | 0.675866 | +0.000859 | +0.000997 | -0.017668 | +0.000722 | -0.000164 | +0.000138 | +0.000804 | +0.000833 | +0.000930 | +0.000804 | +0.000870 |
| 53 | 54 | 0.676043 | +0.001010 | +0.001173 | -0.017491 | +0.000898 | +0.000013 | +0.000163 | +0.000941 | +0.000974 | +0.001093 | +0.000941 | +0.001034 |
| 53 | 55 | 0.675150 | +0.000249 | +0.000283 | -0.018384 | +0.000006 | -0.000880 | +0.000034 | +0.000233 | +0.000239 | +0.000268 | +0.000233 | +0.000257 |
| 54 | 51 | 0.368806 | +0.000275 | +0.000287 | -0.014281 | +0.000171 | -0.000109 | +0.000012 | +0.000242 | +0.000275 | +0.000258 | +0.000324 | +0.000242 |
| 54 | 52 | 0.368899 | +0.000356 | +0.000380 | -0.014187 | +0.000264 | -0.000016 | +0.000024 | +0.000303 | +0.000368 | +0.000331 | +0.000422 | +0.000303 |
| 54 | 53 | 0.368971 | +0.000424 | +0.000451 | -0.014115 | +0.000336 | +0.000056 | +0.000027 | +0.000383 | +0.000426 | +0.000393 | +0.000493 | +0.000383 |
| 54 | 55 | 0.368620 | +0.000102 | +0.000102 | -0.014467 | -0.000015 | -0.000295 | +0.000000 | +0.000093 | +0.000103 | +0.000093 | +0.000116 | +0.000096 |
| 55 | 51 | 0.612705 | +0.001174 | +0.000786 | -0.018343 | +0.000539 | +0.000502 | -0.000388 | +0.000772 | +0.001562 | +0.000792 | +0.001569 | +0.000772 |
| 55 | 52 | 0.612867 | +0.001414 | +0.000946 | -0.018182 | +0.000700 | +0.000664 | -0.000468 | +0.000925 | +0.001887 | +0.000950 | +0.001895 | +0.000925 |
| 55 | 53 | 0.613107 | +0.001746 | +0.001186 | -0.017942 | +0.000940 | +0.000904 | -0.000560 | +0.001136 | +0.002338 | +0.001165 | +0.002343 | +0.001136 |
| 55 | 54 | 0.613027 | +0.001656 | +0.001106 | -0.018022 | +0.000860 | +0.000824 | -0.000550 | +0.001084 | +0.002214 | +0.001105 | +0.002222 | +0.001084 |
| 56 | 57 | 0.365307 | +0.000078 | +0.000076 | -0.013042 | +0.000047 | -0.000278 | -0.000002 | +0.000077 | +0.000077 | +0.000079 | +0.000078 | +0.000079 |
| 56 | 58 | 0.365831 | +0.000482 | +0.000591 | -0.012518 | +0.000572 | +0.000246 | +0.000109 | +0.000461 | +0.000467 | +0.000512 | +0.000461 | +0.000488 |
| 56 | 59 | 0.365524 | +0.000293 | +0.000292 | -0.012825 | +0.000265 | -0.000061 | -0.000001 | +0.000286 | +0.000290 | +0.000295 | +0.000286 | +0.000302 |
| 56 | 60 | 0.365529 | +0.000303 | +0.000297 | -0.012820 | +0.000270 | -0.000056 | -0.000006 | +0.000296 | +0.000296 | +0.000311 | +0.000301 | +0.000305 |
| 57 | 56 | 0.663132 | +0.001366 | +0.001493 | -0.020807 | +0.001215 | +0.001147 | +0.000127 | +0.001310 | +0.001310 | +0.001374 | +0.001388 | +0.001393 |
| 57 | 58 | 0.665368 | +0.003202 | +0.003718 | -0.018570 | +0.003452 | +0.003384 | +0.000517 | +0.003084 | +0.003084 | +0.003281 | +0.003166 | +0.003276 |
| 57 | 59 | 0.662862 | +0.001144 | +0.001224 | -0.021077 | +0.000945 | +0.000878 | +0.000080 | +0.001103 | +0.001103 | +0.001150 | +0.001158 | +0.001165 |
| 57 | 60 | 0.662696 | +0.000977 | +0.001058 | -0.021243 | +0.000779 | +0.000711 | +0.000081 | +0.000923 | +0.000923 | +0.000983 | +0.001000 | +0.001002 |
| 58 | 56 | 0.547090 | +0.000039 | +0.000009 | -0.012113 | +0.000217 | +0.000136 | -0.000030 | +0.000008 | +0.000078 | +0.000035 | +0.000034 | +0.000008 |
| 58 | 57 | 0.547087 | +0.000008 | +0.000007 | -0.012117 | +0.000214 | +0.000132 | -0.000001 | +0.000004 | +0.000013 | +0.000005 | +0.000009 | +0.000004 |
| 58 | 59 | 0.547091 | +0.000035 | +0.000010 | -0.012113 | +0.000218 | +0.000136 | -0.000025 | +0.000011 | +0.000063 | +0.000038 | +0.000027 | +0.000011 |
| 58 | 60 | 0.547098 | +0.000037 | +0.000017 | -0.012106 | +0.000225 | +0.000144 | -0.000019 | +0.000009 | +0.000072 | +0.000032 | +0.000034 | +0.000009 |
| 59 | 56 | 0.548243 | +0.001240 | +0.001262 | -0.019248 | +0.001038 | +0.000219 | +0.000021 | +0.001078 | +0.001078 | +0.001370 | +0.001149 | +0.001364 |
| 59 | 57 | 0.547270 | +0.000290 | +0.000291 | -0.020222 | +0.000064 | -0.000754 | +0.000001 | +0.000256 | +0.000256 | +0.000316 | +0.000271 | +0.000317 |
| 59 | 58 | 0.549929 | +0.002793 | +0.002934 | -0.017563 | +0.002723 | +0.001905 | +0.000141 | +0.002456 | +0.002456 | +0.003028 | +0.002604 | +0.003085 |
| 59 | 60 | 0.547915 | +0.000921 | +0.000935 | -0.019577 | +0.000710 | -0.000109 | +0.000014 | +0.000797 | +0.000797 | +0.001023 | +0.000851 | +0.001013 |
| 60 | 56 | 0.585095 | +0.001203 | +0.001461 | -0.020856 | +0.001202 | +0.000378 | +0.000258 | +0.001022 | +0.001056 | +0.001303 | +0.001022 | +0.001433 |
| 60 | 57 | 0.583970 | +0.000283 | +0.000339 | -0.021981 | +0.000077 | -0.000748 | +0.000056 | +0.000243 | +0.000248 | +0.000307 | +0.000243 | +0.000333 |
| 60 | 58 | 0.587076 | +0.002755 | +0.003428 | -0.018875 | +0.003182 | +0.002358 | +0.000673 | +0.002346 | +0.002402 | +0.003011 | +0.002346 | +0.003261 |
| 60 | 59 | 0.584819 | +0.000988 | +0.001186 | -0.021131 | +0.000926 | +0.000102 | +0.000198 | +0.000846 | +0.000863 | +0.001075 | +0.000846 | +0.001169 |
| 61 | 62 | 0.720746 | +0.000953 | +0.001691 | -0.019097 | +0.001299 | +0.001113 | +0.000738 | +0.000152 | +0.001759 | +0.000152 | +0.001720 | +0.000181 |
| 61 | 63 | 0.720257 | +0.000682 | +0.001203 | -0.019587 | +0.000810 | +0.000624 | +0.000520 | +0.000120 | +0.001244 | +0.000120 | +0.001227 | +0.000139 |
| 61 | 64 | 0.719696 | +0.000367 | +0.000643 | -0.020147 | +0.000250 | +0.000064 | +0.000276 | +0.000070 | +0.000662 | +0.000070 | +0.000656 | +0.000078 |
| 61 | 65 | 0.722429 | +0.001838 | +0.003371 | -0.017414 | +0.002982 | +0.002796 | +0.001533 | +0.000391 | +0.003288 | +0.000391 | +0.003247 | +0.000426 |
| 62 | 61 | 0.536772 | +0.000341 | +0.000391 | -0.021374 | +0.000159 | -0.000739 | +0.000049 | +0.000291 | +0.000367 | +0.000320 | +0.000387 | +0.000291 |
| 62 | 63 | 0.537180 | +0.000692 | +0.000797 | -0.020966 | +0.000567 | -0.000331 | +0.000105 | +0.000589 | +0.000738 | +0.000656 | +0.000787 | +0.000589 |
| 62 | 64 | 0.536811 | +0.000376 | +0.000430 | -0.021335 | +0.000198 | -0.000699 | +0.000054 | +0.000322 | +0.000407 | +0.000350 | +0.000424 | +0.000322 |
| 62 | 65 | 0.538594 | +0.001872 | +0.002204 | -0.019552 | +0.001981 | +0.001084 | +0.000332 | +0.001586 | +0.002019 | +0.001759 | +0.002124 | +0.001586 |
| 63 | 61 | 0.711932 | +0.000259 | +0.000541 | -0.022647 | +0.000171 | -0.000556 | +0.000282 | +0.000014 | +0.000557 | +0.000015 | +0.000451 | +0.000014 |
| 63 | 62 | 0.712927 | +0.000706 | +0.001534 | -0.021652 | +0.001166 | +0.000439 | +0.000827 | +0.000020 | +0.001574 | +0.000033 | +0.001199 | +0.000020 |
| 63 | 64 | 0.711986 | +0.000287 | +0.000596 | -0.022592 | +0.000226 | -0.000501 | +0.000308 | +0.000017 | +0.000612 | +0.000017 | +0.000503 | +0.000017 |
| 63 | 65 | 0.714514 | +0.001420 | +0.003116 | -0.020065 | +0.002753 | +0.002026 | +0.001696 | +0.000077 | +0.003005 | +0.000091 | +0.002508 | +0.000077 |
| 64 | 61 | 0.721860 | +0.000379 | +0.000613 | -0.021486 | +0.000130 | -0.000058 | +0.000234 | +0.000179 | +0.000565 | +0.000179 | +0.000587 | +0.000184 |
| 64 | 62 | 0.723123 | +0.001135 | +0.001874 | -0.020222 | +0.001394 | +0.001205 | +0.000740 | +0.000484 | +0.001734 | +0.000484 | +0.001817 | +0.000504 |
| 64 | 63 | 0.722527 | +0.000783 | +0.001280 | -0.020818 | +0.000798 | +0.000610 | +0.000497 | +0.000355 | +0.001181 | +0.000355 | +0.001229 | +0.000365 |
| 64 | 65 | 0.724725 | +0.002118 | +0.003471 | -0.018621 | +0.002995 | +0.002807 | +0.001353 | +0.001076 | +0.003093 | +0.001076 | +0.003201 | +0.001103 |
| 65 | 61 | 0.609839 | +0.000221 | +0.000266 | -0.009059 | -0.000023 | -0.001182 | +0.000045 | +0.000203 | +0.000203 | +0.000221 | +0.000234 | +0.000227 |
| 65 | 62 | 0.610442 | +0.000731 | +0.000866 | -0.008456 | +0.000580 | -0.000579 | +0.000136 | +0.000664 | +0.000664 | +0.000733 | +0.000783 | +0.000742 |
| 65 | 63 | 0.610153 | +0.000485 | +0.000580 | -0.008745 | +0.000292 | -0.000867 | +0.000094 | +0.000447 | +0.000447 | +0.000484 | +0.000514 | +0.000496 |
| 65 | 64 | 0.609862 | +0.000241 | +0.000289 | -0.009036 | +0.000001 | -0.001158 | +0.000049 | +0.000223 | +0.000223 | +0.000241 | +0.000252 | +0.000247 |

### Changes from unscaled to scaled

Averaged over donors first, then over 15 recipients, pp.

| State | Change in | Median | Range | + / - | Group medians |
| --- | --- | ---: | --- | --- | --- |
| Y | aligned | +0.000026 | -0.000007 to +0.000096 | 14/1 | +0.000019 / +0.000033 / +0.000001 |
| Y | its mean signal | -0.000008 | -0.000018 to +0.000056 | 6/9 | -0.000011 / +0.000009 / -0.000017 |
| Y | average shift | -0.000004 | -0.000021 to +0.000182 | 7/8 | -0.000013 / +0.000010 / -0.000010 |
| Y | aligned - mean signal | +0.000025 | +0.000001 to +0.000060 | 15/0 | +0.000030 / +0.000031 / +0.000017 |
| Y | aligned - average shift | +0.000014 | -0.000136 to +0.000061 | 13/2 | +0.000025 / +0.000032 / +0.000007 |
| Y | average shift - mean signal | +0.000001 | -0.000010 to +0.000197 | 8/7 | -0.000000 / -0.000001 / +0.000004 |
| Y | aligned - best shift | +0.000023 | -0.000100 to +0.000054 | 13/2 | +0.000023 / +0.000027 / +0.000013 |
| Y | aligned - west shift | +0.000018 | -0.000153 to +0.000054 | 12/3 | +0.000026 / +0.000028 / +0.000006 |
| Y | J | +0.000025 | +0.000001 to +0.000096 | 15/0 | +0.000030 / +0.000031 / +0.000017 |
| Y | aligned - real map (same as aligned) | +0.000026 | -0.000007 to +0.000096 | 14/1 | +0.000019 / +0.000033 / +0.000001 |
| X | aligned | -0.000112 | -0.001649 to +0.000657 | 5/10 | +0.000001 / -0.000575 / -0.001004 |
| X | its mean signal | -0.000043 | -0.000749 to +0.000475 | 6/9 | +0.000009 / -0.000187 / -0.000394 |
| X | average shift | -0.000046 | -0.000875 to +0.000495 | 7/8 | +0.000008 / -0.000146 / -0.000645 |
| X | aligned - mean signal | -0.000085 | -0.000900 to +0.000182 | 4/11 | -0.000007 / -0.000388 / -0.000609 |
| X | aligned - average shift | -0.000123 | -0.000966 to +0.000162 | 4/11 | -0.000007 / -0.000429 / -0.000359 |
| X | average shift - mean signal | -0.000000 | -0.000303 to +0.000066 | 6/9 | -0.000001 / +0.000028 / -0.000215 |
| X | aligned - best shift | -0.000085 | -0.000943 to +0.000149 | 4/11 | -0.000007 / -0.000392 / -0.000108 |
| X | aligned - west shift | -0.000085 | -0.000984 to +0.000168 | 4/11 | -0.000007 / -0.000466 / -0.000102 |
| X | J | -0.000112 | -0.001649 to +0.000657 | 5/10 | +0.000001 / -0.000575 / -0.001004 |
| X | aligned - real map (same as aligned) | -0.000112 | -0.001649 to +0.000657 | 5/10 | +0.000001 / -0.000575 / -0.001004 |

Packing and overlap, aligned scaled minus aligned unscaled:

| State | Packing median, pp | + / - | Overlap median, pp | + / - |
| --- | ---: | --- | ---: | --- |
| Y | +0.000019 | 9/6 | +0.000008 | 8/7 |
| X | -0.000124 | 5/10 | +0.000012 | 11/4 |

Mean absolute gap between sorted donor and sorted recipient values, before and after scaling, over 20 pairs:

| State | Group | Scale, median (range) | Gap before | Gap after |
| --- | --- | --- | --- | --- |
| Y | reversal | 1.000079 (0.737826 to 1.355334) | 0.005154 (0.000623 to 0.006388) | 0.001802 (0.000551 to 0.003177) |
| Y | pulse | 1.000197 (0.812926 to 1.230125) | 0.001132 (0.000334 to 0.003504) | 0.000487 (0.000281 to 0.001049) |
| Y | density | 1.000007 (0.909989 to 1.098915) | 0.000663 (0.000304 to 0.001492) | 0.000460 (0.000241 to 0.000764) |
| X | reversal | 1.000018 (0.950996 to 1.051529) | 0.000644 (0.000373 to 0.001400) | 0.000577 (0.000340 to 0.001396) |
| X | pulse | 1.000271 (0.741465 to 1.348682) | 0.001843 (0.000433 to 0.006656) | 0.001375 (0.000289 to 0.005199) |
| X | density | 1.000010 (0.741027 to 1.349478) | 0.001828 (0.000074 to 0.005701) | 0.001247 (0.000067 to 0.003243) |

| Recipient | Donor | Y: donor total | Y: recipient total | Y: scale | Y: gap before | Y: gap after | X: donor total | X: recipient total | X: scale | X: gap before | X: gap after |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 51 | 52 | 390.1262 | 384.1732 | 0.984741 | 0.000630 | 0.000551 | 278.9277 | 270.3149 | 0.969122 | 0.000535 | 0.000340 |
| 51 | 53 | 291.4936 | 384.1732 | 1.317947 | 0.005948 | 0.003177 | 273.7430 | 270.3149 | 0.987477 | 0.000670 | 0.000599 |
| 51 | 54 | 395.0711 | 384.1732 | 0.972415 | 0.001166 | 0.001114 | 277.2553 | 270.3149 | 0.974967 | 0.000617 | 0.000542 |
| 51 | 55 | 304.8605 | 384.1732 | 1.260160 | 0.005015 | 0.002698 | 265.2592 | 270.3149 | 1.019059 | 0.000771 | 0.000841 |
| 52 | 51 | 384.1732 | 390.1262 | 1.015496 | 0.000630 | 0.000560 | 270.3149 | 278.9277 | 1.031862 | 0.000535 | 0.000351 |
| 52 | 53 | 291.4936 | 390.1262 | 1.338370 | 0.006208 | 0.002767 | 273.7430 | 278.9277 | 1.018940 | 0.000515 | 0.000550 |
| 52 | 54 | 395.0711 | 390.1262 | 0.987483 | 0.000623 | 0.000721 | 277.2553 | 278.9277 | 1.006032 | 0.000401 | 0.000374 |
| 52 | 55 | 304.8605 | 390.1262 | 1.279687 | 0.005293 | 0.002316 | 265.2592 | 278.9277 | 1.051529 | 0.001174 | 0.001118 |
| 53 | 51 | 384.1732 | 291.4936 | 0.758756 | 0.005948 | 0.002410 | 270.3149 | 273.7430 | 1.012682 | 0.000670 | 0.000606 |
| 53 | 52 | 390.1262 | 291.4936 | 0.747178 | 0.006208 | 0.002067 | 278.9277 | 273.7430 | 0.981412 | 0.000515 | 0.000540 |
| 53 | 54 | 395.0711 | 291.4936 | 0.737826 | 0.006388 | 0.001794 | 277.2553 | 273.7430 | 0.987332 | 0.000373 | 0.000441 |
| 53 | 55 | 304.8605 | 291.4936 | 0.956154 | 0.000993 | 0.000719 | 265.2592 | 273.7430 | 1.031983 | 0.001400 | 0.001353 |
| 54 | 51 | 384.1732 | 395.0711 | 1.028367 | 0.001166 | 0.001146 | 270.3149 | 277.2553 | 1.025676 | 0.000617 | 0.000556 |
| 54 | 52 | 390.1262 | 395.0711 | 1.012675 | 0.000623 | 0.000730 | 278.9277 | 277.2553 | 0.994004 | 0.000401 | 0.000372 |
| 54 | 53 | 291.4936 | 395.0711 | 1.355334 | 0.006388 | 0.002432 | 273.7430 | 277.2553 | 1.012831 | 0.000373 | 0.000447 |
| 54 | 55 | 304.8605 | 395.0711 | 1.295908 | 0.005518 | 0.002191 | 265.2592 | 277.2553 | 1.045224 | 0.001360 | 0.001396 |
| 55 | 51 | 384.1732 | 304.8605 | 0.793550 | 0.005015 | 0.002141 | 270.3149 | 265.2592 | 0.981297 | 0.000771 | 0.000825 |
| 55 | 52 | 390.1262 | 304.8605 | 0.781441 | 0.005293 | 0.001810 | 278.9277 | 265.2592 | 0.950996 | 0.001174 | 0.001063 |
| 55 | 53 | 291.4936 | 304.8605 | 1.045857 | 0.000993 | 0.000752 | 273.7430 | 265.2592 | 0.969008 | 0.001400 | 0.001311 |
| 55 | 54 | 395.0711 | 304.8605 | 0.771660 | 0.005518 | 0.001690 | 277.2553 | 265.2592 | 0.956732 | 0.001360 | 0.001335 |
| 56 | 57 | 248.2276 | 305.3510 | 1.230125 | 0.003504 | 0.000505 | 252.7039 | 285.6150 | 1.130236 | 0.002177 | 0.001654 |
| 56 | 58 | 255.7819 | 305.3510 | 1.193794 | 0.003026 | 0.001049 | 340.8172 | 285.6150 | 0.838030 | 0.004558 | 0.002745 |
| 56 | 59 | 260.9056 | 305.3510 | 1.170351 | 0.002734 | 0.000889 | 276.2843 | 285.6150 | 1.033772 | 0.000672 | 0.000411 |
| 56 | 60 | 270.2541 | 305.3510 | 1.129866 | 0.002142 | 0.000658 | 269.9228 | 285.6150 | 1.058136 | 0.001006 | 0.000540 |
| 57 | 56 | 305.3510 | 248.2276 | 0.812926 | 0.003504 | 0.000411 | 285.6150 | 252.7039 | 0.884771 | 0.002177 | 0.001464 |
| 57 | 58 | 255.7819 | 248.2276 | 0.970466 | 0.000785 | 0.000617 | 340.8172 | 252.7039 | 0.741465 | 0.006656 | 0.003855 |
| 57 | 59 | 260.9056 | 248.2276 | 0.951408 | 0.000779 | 0.000475 | 276.2843 | 252.7039 | 0.914652 | 0.001508 | 0.001177 |
| 57 | 60 | 270.2541 | 248.2276 | 0.918497 | 0.001372 | 0.000407 | 269.9228 | 252.7039 | 0.936208 | 0.001192 | 0.001001 |
| 58 | 56 | 305.3510 | 255.7819 | 0.837665 | 0.003026 | 0.000879 | 285.6150 | 340.8172 | 1.193275 | 0.004558 | 0.003276 |
| 58 | 57 | 248.2276 | 255.7819 | 1.030433 | 0.000785 | 0.000636 | 252.7039 | 340.8172 | 1.348682 | 0.006656 | 0.005199 |
| 58 | 59 | 260.9056 | 255.7819 | 0.980362 | 0.000334 | 0.000281 | 276.2843 | 340.8172 | 1.233574 | 0.005208 | 0.003748 |
| 58 | 60 | 270.2541 | 255.7819 | 0.946450 | 0.000893 | 0.000360 | 269.9228 | 340.8172 | 1.262647 | 0.005466 | 0.003910 |
| 59 | 56 | 305.3510 | 260.9056 | 0.854445 | 0.002734 | 0.000760 | 285.6150 | 276.2843 | 0.967331 | 0.000672 | 0.000397 |
| 59 | 57 | 248.2276 | 260.9056 | 1.051074 | 0.000779 | 0.000499 | 252.7039 | 276.2843 | 1.093312 | 0.001508 | 0.001286 |
| 59 | 58 | 255.7819 | 260.9056 | 1.020031 | 0.000334 | 0.000287 | 340.8172 | 276.2843 | 0.810653 | 0.005208 | 0.003038 |
| 59 | 60 | 270.2541 | 260.9056 | 0.965408 | 0.000618 | 0.000307 | 269.9228 | 276.2843 | 1.023568 | 0.000433 | 0.000296 |
| 60 | 56 | 305.3510 | 270.2541 | 0.885061 | 0.002142 | 0.000583 | 285.6150 | 269.9228 | 0.945058 | 0.001006 | 0.000510 |
| 60 | 57 | 248.2276 | 270.2541 | 1.088735 | 0.001372 | 0.000444 | 252.7039 | 269.9228 | 1.068139 | 0.001192 | 0.001070 |
| 60 | 58 | 255.7819 | 270.2541 | 1.056580 | 0.000893 | 0.000380 | 340.8172 | 269.9228 | 0.791987 | 0.005466 | 0.003096 |
| 60 | 59 | 260.9056 | 270.2541 | 1.035831 | 0.000618 | 0.000318 | 276.2843 | 269.9228 | 0.976975 | 0.000433 | 0.000289 |
| 61 | 62 | 271.5028 | 247.0645 | 0.909989 | 0.001492 | 0.000663 | 277.3344 | 249.8335 | 0.900839 | 0.001699 | 0.001196 |
| 61 | 63 | 257.8526 | 247.0645 | 0.958162 | 0.000713 | 0.000732 | 246.2381 | 249.8335 | 1.014601 | 0.000648 | 0.000609 |
| 61 | 64 | 250.8232 | 247.0645 | 0.985015 | 0.000304 | 0.000284 | 248.7004 | 249.8335 | 1.004556 | 0.000074 | 0.000067 |
| 61 | 65 | 251.7775 | 247.0645 | 0.981281 | 0.000613 | 0.000568 | 332.2930 | 249.8335 | 0.751847 | 0.005684 | 0.002438 |
| 62 | 61 | 247.0645 | 271.5028 | 1.098915 | 0.001492 | 0.000728 | 249.8335 | 277.3344 | 1.110077 | 0.001699 | 0.001327 |
| 62 | 63 | 257.8526 | 271.5028 | 1.052938 | 0.000833 | 0.000403 | 246.2381 | 277.3344 | 1.126285 | 0.001898 | 0.000715 |
| 62 | 64 | 250.8232 | 271.5028 | 1.082447 | 0.001309 | 0.000575 | 248.7004 | 277.3344 | 1.115134 | 0.001758 | 0.001298 |
| 62 | 65 | 251.7775 | 271.5028 | 1.078344 | 0.001204 | 0.000260 | 332.2930 | 277.3344 | 0.834608 | 0.004039 | 0.001661 |
| 63 | 61 | 247.0645 | 257.8526 | 1.043665 | 0.000713 | 0.000764 | 249.8335 | 246.2381 | 0.985609 | 0.000648 | 0.000600 |
| 63 | 62 | 271.5028 | 257.8526 | 0.949723 | 0.000833 | 0.000383 | 277.3344 | 246.2381 | 0.887875 | 0.001898 | 0.000635 |
| 63 | 64 | 250.8232 | 257.8526 | 1.028025 | 0.000555 | 0.000506 | 248.7004 | 246.2381 | 0.990099 | 0.000595 | 0.000557 |
| 63 | 65 | 251.7775 | 257.8526 | 1.024129 | 0.000389 | 0.000326 | 332.2930 | 246.2381 | 0.741027 | 0.005597 | 0.001835 |
| 64 | 61 | 247.0645 | 250.8232 | 1.015213 | 0.000304 | 0.000289 | 249.8335 | 248.7004 | 0.995465 | 0.000074 | 0.000067 |
| 64 | 62 | 271.5028 | 250.8232 | 0.923833 | 0.001309 | 0.000531 | 277.3344 | 248.7004 | 0.896753 | 0.001758 | 0.001164 |
| 64 | 63 | 257.8526 | 250.8232 | 0.972739 | 0.000555 | 0.000492 | 246.2381 | 248.7004 | 1.010000 | 0.000595 | 0.000562 |
| 64 | 65 | 251.7775 | 250.8232 | 0.996210 | 0.000455 | 0.000427 | 332.2930 | 248.7004 | 0.748437 | 0.005701 | 0.002371 |
| 65 | 61 | 247.0645 | 251.7775 | 1.019076 | 0.000613 | 0.000579 | 249.8335 | 332.2930 | 1.330058 | 0.005684 | 0.003243 |
| 65 | 62 | 271.5028 | 251.7775 | 0.927348 | 0.001204 | 0.000241 | 277.3344 | 332.2930 | 1.198167 | 0.004039 | 0.001991 |
| 65 | 63 | 257.8526 | 251.7775 | 0.976440 | 0.000389 | 0.000318 | 246.2381 | 332.2930 | 1.349478 | 0.005597 | 0.002476 |
| 65 | 64 | 250.8232 | 251.7775 | 1.003805 | 0.000455 | 0.000429 | 248.7004 | 332.2930 | 1.336117 | 0.005701 | 0.003168 |

### The registered rule and scaled readings alone

Recipients with at least 3 of 4 donors meeting each condition, total (reversal/pulse/density):

| Condition | Y | X |
| --- | ---: | ---: |
| **All three parts, same donor** | 12/15 (2/5/5) | 0/15 (0/0/0) |
| Part 1: J > p | 12/15 (2/5/5) | 0/15 (0/0/0) |
| Part 2: aligned - real map >= -p | 13/15 (3/5/5) | 15/15 (5/5/5) |
| Part 3: average shift - mean signal <= p | 15/15 (5/5/5) | 7/15 (3/3/1) |
| Aligned beats the real map by more than p | 7/15 (0/4/3) | 14/15 (5/5/4) |
| Aligned beats its best shift by more than p | 13/15 (3/5/5) | 13/15 (5/4/4) |
| Aligned - own values >= -p | 12/15 (5/4/3) | 9/15 (3/4/2) |
| All three parts and near own values, same donors | 9/15 (2/4/3) | 0/15 (0/0/0) |
| All three parts with all 4 donors | 9/15 (0/4/5) | 0/15 (0/0/0) |
| All three parts with any donor | 13/15 (3/5/5) | 0/15 (0/0/0) |
| Robust, and the real map helps beyond p | 11/15 (2/4/5) | 0/15 (0/0/0) |

Per recipient, Y. Each donor cell: parts 1, 2, 3 met (1) or not (0). Contrasts are donor means, pp.

| Seed | Donor cells | Passing | Own values before | Fixed values before | J, donor mean | J, donor range | aligned - real | aligned - own | Real map helps |
| ---: | --- | ---: | --- | --- | ---: | --- | ---: | ---: | --- |
| 51 | 52:111 53:111 54:001 55:111 | 3/4 | pass | miss | +0.000103 | +0.000000 to +0.000194 | -0.000032 | -0.000055 | yes |
| 52 | 51:111 53:011 54:011 55:111 | 2/4 | pass | miss | +0.000110 | +0.000034 to +0.000206 | -0.000018 | -0.000034 | yes |
| 53 | 51:001 52:001 54:001 55:001 | 0/4 | miss | miss | -0.000033 | -0.000241 to +0.000037 | -0.000290 | +0.000186 | yes |
| 54 | 51:111 52:111 53:011 55:111 | 3/4 | pass | miss | +0.000173 | +0.000059 to +0.000279 | +0.000047 | +0.000029 | yes |
| 55 | 51:001 52:001 53:001 54:001 | 0/4 | miss | miss | -0.000170 | -0.000212 to -0.000104 | -0.000191 | -0.000015 | no |
| 56 | 57:111 58:111 59:111 60:111 | 4/4 | pass | pass | +0.000534 | +0.000467 to +0.000574 | +0.000353 | +0.000230 | yes |
| 57 | 56:111 58:111 59:111 60:111 | 4/4 | pass | pass | +0.000452 | +0.000293 to +0.000563 | +0.000172 | +0.000064 | yes |
| 58 | 56:111 57:111 59:111 60:111 | 4/4 | pass | pass | +0.000202 | +0.000137 to +0.000269 | +0.000116 | -0.000102 | no |
| 59 | 56:101 57:111 58:111 60:111 | 3/4 | pass | pass | +0.000308 | +0.000162 to +0.000434 | +0.000022 | -0.000064 | yes |
| 60 | 56:111 57:111 58:111 59:111 | 4/4 | pass | pass | +0.000442 | +0.000244 to +0.000592 | +0.000158 | -0.000012 | yes |
| 61 | 62:111 63:111 64:111 65:111 | 4/4 | pass | pass | +0.000466 | +0.000370 to +0.000504 | +0.000234 | +0.000132 | yes |
| 62 | 61:111 63:111 64:111 65:111 | 4/4 | pass | pass | +0.000349 | +0.000252 to +0.000439 | +0.000184 | -0.000037 | yes |
| 63 | 61:111 62:111 64:111 65:111 | 4/4 | pass | pass | +0.000414 | +0.000320 to +0.000509 | +0.000112 | -0.000073 | yes |
| 64 | 61:111 62:111 63:111 65:111 | 4/4 | pass | pass | +0.000609 | +0.000452 to +0.000668 | +0.000270 | +0.000128 | yes |
| 65 | 61:111 62:111 63:111 64:111 | 4/4 | pass | pass | +0.000334 | +0.000214 to +0.000432 | +0.000067 | -0.000090 | yes |

Per recipient, X. Each donor cell: parts 1, 2, 3 met (1) or not (0). Contrasts are donor means, pp.

| Seed | Donor cells | Passing | Own values before | Fixed values before | J, donor mean | J, donor range | aligned - real | aligned - own | Real map helps |
| ---: | --- | ---: | --- | --- | ---: | --- | ---: | ---: | --- |
| 51 | 52:010 53:010 54:010 55:011 | 0/4 | miss | miss | -0.020913 | -0.021407 to -0.020652 | +0.000536 | +0.000069 | no |
| 52 | 51:011 53:011 54:011 55:011 | 0/4 | miss | miss | -0.020538 | -0.020877 to -0.020337 | +0.000333 | -0.000076 | no |
| 53 | 51:010 52:010 54:010 55:011 | 0/4 | miss | miss | -0.017849 | -0.018384 to -0.017491 | +0.000540 | -0.000346 | no |
| 54 | 51:011 52:011 53:011 55:011 | 0/4 | miss | miss | -0.014263 | -0.014467 to -0.014115 | +0.000189 | -0.000091 | no |
| 55 | 51:011 52:011 53:011 54:011 | 0/4 | miss | miss | -0.018122 | -0.018343 to -0.017942 | +0.000760 | +0.000723 | no |
| 56 | 57:011 58:010 59:011 60:011 | 0/4 | miss | miss | -0.012801 | -0.013042 to -0.012518 | +0.000288 | -0.000037 | no |
| 57 | 56:010 58:010 59:011 60:011 | 0/4 | miss | miss | -0.020424 | -0.021243 to -0.018570 | +0.001598 | +0.001530 | no |
| 58 | 56:011 57:011 59:011 60:011 | 0/4 | miss | miss | -0.012112 | -0.012117 to -0.012106 | +0.000219 | +0.000137 | no |
| 59 | 56:011 57:011 58:010 60:011 | 0/4 | miss | miss | -0.019152 | -0.020222 to -0.017563 | +0.001134 | +0.000315 | no |
| 60 | 56:010 57:011 58:010 59:010 | 0/4 | miss | miss | -0.020711 | -0.021981 to -0.018875 | +0.001347 | +0.000523 | no |
| 61 | 62:010 63:010 64:010 65:010 | 0/4 | miss | miss | -0.019061 | -0.020147 to -0.017414 | +0.001335 | +0.001149 | no |
| 62 | 61:011 63:010 64:011 65:010 | 0/4 | miss | miss | -0.020807 | -0.021374 to -0.019552 | +0.000726 | -0.000171 | no |
| 63 | 61:010 62:010 64:010 65:010 | 0/4 | miss | miss | -0.021739 | -0.022647 to -0.020065 | +0.001079 | +0.000352 | no |
| 64 | 61:010 62:010 63:010 65:010 | 0/4 | miss | miss | -0.020287 | -0.021486 to -0.018621 | +0.001329 | +0.001141 | no |
| 65 | 61:011 62:010 63:011 64:011 | 0/4 | miss | miss | -0.008824 | -0.009059 to -0.008456 | +0.000212 | -0.000946 | no |

| State | Compared with | Retained | Gained | Lost | Still missed |
| --- | --- | --- | --- | --- | --- |
| Y | own values | 51, 54, 56, 57, 58, 59, 60, 61, 62, 63, 64, 65 | none | 52 | 53, 55 |
| Y | fixed values | 56, 57, 58, 59, 60, 61, 62, 63, 64, 65 | 51, 54 | none | 52, 53, 55 |
| X | own values | none | none | none | 51, 52, 53, 54, 55, 56, 57, 58, 59, 60, 61, 62, 63, 64, 65 |
| X | fixed values | none | none | none | 51, 52, 53, 54, 55, 56, 57, 58, 59, 60, 61, 62, 63, 64, 65 |

Donor means per recipient, then median and range over 15 recipients. Last columns count the 60 recipient-donor readings.

| State | Contrast | Median, pp | Range, pp | + / - / unresolved | Beyond p + / - | Group medians, pp | Readings + / - | Readings >= -p |
| --- | --- | ---: | --- | --- | --- | --- | --- | ---: |
| Y | J, smallest of the next three | +0.000334 | -0.000170 to +0.000609 | 13/2/0 | 13/1 | +0.000103 / +0.000442 / +0.000414 | 55/5 | 55/60 |
| Y | aligned - average shift | +0.000411 | +0.000082 to +0.000679 | 15/0/0 | 14/0 | +0.000128 / +0.000499 / +0.000495 | 60/0 | 60/60 |
| Y | aligned - its mean signal | +0.000334 | -0.000170 to +0.000629 | 13/2/0 | 13/1 | +0.000110 / +0.000442 / +0.000414 | 55/5 | 55/60 |
| Y | aligned - blind | +0.002040 | +0.000534 to +0.004524 | 15/0/0 | 15/0 | +0.000696 / +0.003113 / +0.001643 | 60/0 | 60/60 |
| Y | aligned - real map | +0.000112 | -0.000290 to +0.000353 | 11/4/0 | 8/2 | -0.000032 / +0.000158 / +0.000184 | 42/18 | 50/60 |
| Y | aligned - own values in body order | -0.000015 | -0.000102 to +0.000230 | 6/9/0 | 4/1 | -0.000015 / -0.000012 / -0.000037 | 29/31 | 49/60 |
| Y | (aligned - mean signal) - the same with own values | -0.000015 | -0.000102 to +0.000230 | 6/9/0 | 4/1 | -0.000015 / -0.000012 / -0.000038 | 29/31 | 49/60 |
| Y | average shift - mean signal | -0.000062 | -0.000348 to -0.000009 | 0/15/0 | 0/2 | -0.000016 / -0.000058 / -0.000081 | 3/57 | 50/60 |
| Y | average shift - blind | +0.001541 | -0.000145 to +0.004243 | 14/1/0 | 14/1 | +0.000577 / +0.002571 / +0.001000 | 56/4 | 56/60 |
| Y | mean signal - blind | +0.001598 | -0.000095 to +0.004322 | 14/1/0 | 14/0 | +0.000585 / +0.002662 / +0.001034 | 56/4 | 60/60 |
| Y | aligned - best shift | +0.000351 | +0.000033 to +0.000641 | 15/0/0 | 14/0 | +0.000126 / +0.000480 / +0.000392 | 59/1 | 60/60 |
| Y | best shift - mean signal | -0.000025 | -0.000301 to +0.000022 | 2/13/0 | 0/2 | -0.000014 / -0.000028 / -0.000008 | 14/46 | 52/60 |
| Y | aligned - north shift | +0.000390 | +0.000033 to +0.000706 | 15/0/0 | 14/0 | +0.000126 / +0.000486 / +0.000551 | 59/1 | 60/60 |
| Y | aligned - east shift | +0.000417 | +0.000120 to +0.000677 | 15/0/0 | 15/0 | +0.000134 / +0.000500 / +0.000455 | 60/0 | 60/60 |
| Y | aligned - south shift | +0.000366 | +0.000048 to +0.000691 | 15/0/0 | 14/0 | +0.000129 / +0.000492 / +0.000570 | 60/0 | 60/60 |
| Y | aligned - west shift | +0.000392 | +0.000111 to +0.000641 | 15/0/0 | 15/0 | +0.000126 / +0.000480 / +0.000454 | 59/1 | 60/60 |
| Y | real map - its mean signal | +0.000257 | +0.000020 to +0.000338 | 15/0/0 | 13/0 | +0.000129 / +0.000280 / +0.000267 | 60/0 | 60/60 |
| Y | real map - blind | +0.001882 | +0.000180 to +0.004408 | 15/0/0 | 15/0 | +0.000713 / +0.002942 / +0.001373 | 60/0 | 60/60 |
| X | J, smallest of the next three | -0.019152 | -0.021739 to -0.008824 | 0/15/0 | 0/15 | -0.018122 / -0.019152 / -0.020287 | 0/60 | 0/60 |
| X | aligned - average shift | +0.000705 | +0.000029 to +0.001672 | 15/0/0 | 14/0 | +0.000613 / +0.001307 / +0.000820 | 60/0 | 60/60 |
| X | aligned - its mean signal | +0.000955 | +0.000011 to +0.001873 | 15/0/0 | 14/0 | +0.000725 / +0.001355 / +0.001447 | 60/0 | 60/60 |
| X | aligned - blind | -0.019152 | -0.021739 to -0.008824 | 0/15/0 | 0/15 | -0.018122 / -0.019152 / -0.020287 | 0/60 | 0/60 |
| X | aligned - real map | +0.000726 | +0.000189 to +0.001598 | 15/0/0 | 15/0 | +0.000536 / +0.001134 / +0.001079 | 57/3 | 60/60 |
| X | aligned - own values in body order | +0.000137 | -0.000946 to +0.001530 | 9/6/0 | 8/3 | -0.000076 / +0.000315 / +0.000352 | 35/25 | 40/60 |
| X | (aligned - mean signal) - the same with own values | +0.000141 | -0.000937 to +0.001525 | 9/6/0 | 8/3 | -0.000075 / +0.000312 / +0.000351 | 35/25 | 40/60 |
| X | average shift - mean signal | +0.000111 | -0.000491 to +0.000778 | 12/3/0 | 8/1 | +0.000016 / +0.000044 / +0.000706 | 45/15 | 56/60 |
| X | average shift - blind | -0.020463 | -0.022407 to -0.009244 | 0/15/0 | 0/15 | -0.019620 / -0.020463 / -0.021390 | 0/60 | 0/60 |
| X | mean signal - blind | -0.020788 | -0.023186 to -0.009325 | 0/15/0 | 0/15 | -0.019128 / -0.020508 / -0.021762 | 0/60 | 0/60 |
| X | aligned - best shift | +0.000518 | +0.000008 to +0.001605 | 15/0/0 | 13/0 | +0.000518 / +0.001114 / +0.000384 | 60/0 | 60/60 |
| X | best shift - mean signal | +0.000209 | -0.000032 to +0.001544 | 14/1/0 | 10/0 | +0.000050 / +0.000209 / +0.001286 | 54/6 | 60/60 |
| X | aligned - north shift | +0.000883 | +0.000057 to +0.002000 | 15/0/0 | 14/0 | +0.000523 / +0.001142 / +0.001437 | 60/0 | 60/60 |
| X | aligned - east shift | +0.000647 | +0.000027 to +0.001697 | 15/0/0 | 13/0 | +0.000756 / +0.001424 / +0.000420 | 60/0 | 60/60 |
| X | aligned - south shift | +0.000931 | +0.000026 to +0.002007 | 15/0/0 | 14/0 | +0.000518 / +0.001114 / +0.001165 | 60/0 | 60/60 |
| X | aligned - west shift | +0.000539 | +0.000008 to +0.001709 | 15/0/0 | 13/0 | +0.000720 / +0.001445 / +0.000428 | 60/0 | 60/60 |
| X | real map - its mean signal | +0.000248 | -0.000209 to +0.000483 | 14/1/0 | 13/1 | +0.000188 / +0.000221 / +0.000368 | 56/4 | 56/60 |
| X | real map - blind | -0.020397 | -0.022818 to -0.009037 | 0/15/0 | 0/15 | -0.018882 / -0.020286 / -0.021533 | 0/60 | 0/60 |

| State | Contrast | Packing median, pp | + / - | Overlap median, pp | + / - |
| --- | --- | ---: | --- | ---: | --- |
| Y | aligned - average shift | +0.000547 | 15/0 | -0.000173 | 0/15 |
| Y | aligned - its mean signal | +0.000457 | 13/2 | -0.000140 | 2/13 |
| Y | aligned - real map | -0.000015 | 7/8 | +0.000074 | 15/0 |
| Y | aligned - own values in body order | -0.000050 | 5/10 | +0.000010 | 8/7 |
| X | aligned - average shift | +0.000775 | 15/0 | -0.000058 | 0/15 |
| X | aligned - its mean signal | +0.001035 | 15/0 | -0.000079 | 0/15 |
| X | aligned - real map | +0.000788 | 15/0 | -0.000068 | 0/15 |
| X | aligned - own values in body order | +0.000075 | 8/7 | -0.000005 | 7/8 |

| State | Movement forecast error, pp | Predicting zero, pp | Signs right |
| --- | ---: | ---: | ---: |
| Y | 0.000006 | 0.000381 | 15/15 |
| X | 0.000083 | 0.000816 | 15/15 |

Pearson correlation of the raw cue map, median (range) over 60 readings:

| State | With | aligned | north | east | south | west |
| --- | --- | --- | --- | --- | --- | --- |
| Y | body density | -0.936 (-0.997 to -0.610) | +0.151 (-0.813 to +0.419) | +0.108 (-0.601 to +0.414) | +0.148 (-0.814 to +0.414) | +0.107 (-0.588 to +0.430) |
| Y | recipient food | +0.827 (+0.377 to +0.967) | -0.107 (-0.386 to +0.522) | -0.104 (-0.378 to +0.228) | -0.103 (-0.378 to +0.522) | -0.116 (-0.401 to +0.229) |
| X | body density | -0.815 (-0.938 to -0.620) | -0.020 (-0.224 to +0.665) | -0.027 (-0.862 to +0.256) | -0.011 (-0.230 to +0.665) | -0.025 (-0.862 to +0.270) |
| X | recipient food | +0.263 (-0.117 to +0.636) | +0.009 (-0.562 to +0.217) | +0.020 (-0.177 to +0.295) | +0.017 (-0.566 to +0.095) | +0.022 (-0.295 to +0.323) |
