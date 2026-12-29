# Does the body-ordered food cue need this seed's own food values? Result

**The registered claim is not supported: 10 of 15 recipients, where 12 were needed, and 0 of 5 in the
reversal group, where 3 were needed.** Food values borrowed from other seeds, laid out in this body's
density order, passed the joint rule with at least 3 of 4 donors in all 10 pulse and density recipients
and in no reversal recipient.

**Compared with before.** These are the same ten seeds that passed with the fixed ladder of values. The
three that passed only with their own values, 51, 52 and 54, did not keep that status: they passed with 2,
1 and 2 of 4 donors. 53 and 55, which failed before, failed with every donor. No recipient was gained.

**What still held.** On the donor average, the aligned cue beat its average shifted copy in 15 of 15
sensing-on recipients, 13 beyond the floor (median +0.000409 percentage points, pp). It beat blind in all
60 readings.

This is a miss of a rule set in advance. It does not show that a seed's own food values are necessary.
All validity checks passed. One freeze, one capture, no repeats. Rules: [PROTOCOL.md](PROTOCOL.md).

## How to read it
Only the map given to the food sensor changes. Body, genome, controller and the food that is eaten are the
recipient's own. A *donor* is another seed of the same group at the same endpoint; only its sorted food
values are used.

- Y: history ended with sensing on. X: ended with it off. 15 recipients each, four donors each.
- *Aligned*: densest cell gets the least. *Shifted*: that map moved 32 cells north, east, south or west.
  *Mean signal*: the average of each sensor feature, no pattern. *Blind*: no food sensing.
- *Real map*, *own values* (same body order, the recipient's own food values) and *fixed values* come from
  the earlier record and were not measured again. Blind was, and all 30 results match exactly.
- Differences are pp of the food present. The floor p is 0.0001 pp. Counts read total
  (reversal/pulse/density).
- The four donor readings of a recipient share its body, and donors are reused. 60 readings are not 60
  independent tests.

## Registered answers

| Question | Result | Met |
| --- | --- | --- |
| **Primary: 3 of 4 donors pass all three parts, Y** | 10/15 (0/5/5) | **no** |
| Part 1 alone: J > p with 3 of 4 donors | 10/15 (0/5/5) | |
| Part 2 alone: aligned no more than p below the real map | 13/15 (3/5/5) | |
| Part 3 alone: shifted copies do not beat the mean signal by more than p | 15/15 (5/5/5) | |
| Secondary: movement forecast of aligned minus average shift, Y | 15/15 signs, mean error 0.000006 pp against 0.000373 for predicting zero | yes |

The forecast uses displacements that were already computed. It says those displacements account for the
meal contrast, not why the controller chose them.

## What else was seen
- **Where readings failed.** 41 of 60 Y readings passed: 5 of 20 in reversal, 16 of 20 in pulse, 20 of 20 in
  density. All 15 reversal failures missed part 1, and 9 of them also missed part 2.
- **The mean signal is the hard comparison.** It set J in 52 of 60 Y readings. In 53 and 55 the aligned cue
  did no better than its own mean signal with any donor, while still beating its average shifted copy.
- **One pulse donor.** All four pulse failures used donor 56, whose mean food was the highest in that group.
  Each affected recipient (57 to 60) passed with its other three donors, so the 3-of-4 rule absorbed it.
- **Similarity of values, seen afterwards.** In Y, 51, 52 and 54 have similar food values; 53 and 55 have
  lower ones. Among 51, 52 and 54, borrowing from each other passed in 4 of 6 readings and borrowing from 53
  or 55 passed in 1 of 6. This was not a planned test. It is not a clean rule either: 52 failed with donor
  54, whose values are among the closest, and 51 passed with 55, whose values are far off.
- **Against own values.** The aligned donor cue was within p of the own-value cue, or better, in 43 of 60 Y
  readings, and with at least 3 donors in 10 of 15 recipients. The median difference was -0.000045 pp. Only 6
  of 15 recipients had 3 donors that both passed and met this, so passing the rule and matching own values are
  different things.
- **Against the real map.** With at least 3 donors, the aligned cue beat it beyond p in 5 of 15 recipients. In 9
  of the 10 robust successes the real map itself helped beyond p; 58 is the exception, as before.
- **Packing and overlap.** Against the average shift, the aligned gain in Y is packing in 15 of 15 recipients;
  overlap with food goes the other way in 15 of 15. Against the real map it differs: overlap favors the aligned
  cue in 12 of 15 and packing splits 8 to 7.
- **X.** No reading passed. Every sensed arm did worse than blind, by a median of 0.019 pp for the aligned cue.

## Limits
- These are single meals from 30 saved states used in several earlier studies. The earlier results
  suggested this question. It is not a held-out test and says nothing about new seeds or later meals.
- These cues still resemble the recipient's real food: correlation +0.827 in the median over Y readings
  (+0.377 to +0.967). The study cannot separate body order from food resemblance.
- Donor values are often close to the recipient's own: the median gap between sorted values in Y is 0.0011,
  where food averages about 0.015 to 0.024. Success in pulse and density is therefore a mild substitution.
- Reversal differs from the other groups in history and in seeds, and its food values split into two clusters.
  Why it fails is not tested here.
- A supplied cue is not something the body worked out. Nothing here shows a learned body representation,
  navigation, indifference to food statistics, or lasting benefit. The passing readings are not a formal
  equivalence result, and the misses are not evidence that own values are required.

## Checks
750 of 750 rows in order. Every cue, feature and displacement hash and every forecast was recomputed bit for
bit at the freeze commit before anything moved. Largest relative mass error 4.4e-16; U + V = q within 3.5e-18.
All 30 blind arrivals and meals are identical to the earlier record. For both seed 51 states the 20 spatial cues
gave exactly the engine's ordinary sensing displacements. No reading was closer than 2.3e-6 pp to an edge of the
rule. The mean-signal arm is not an ordinary engine mode; it is covered by code review and made-up fields. The
displacements were computed in one process and used in the next, after hash comparison with the freeze.

```sh
python3 -B study/donor_mirror/score.py --check     # reproduces score.json byte for byte
python3 -B study/donor_mirror/score.py --tables    # prints everything below
```

Neither command recomputes a meal from the stored densities. The independent checker is separate.

## Tables

Recipients with at least 3 of 4 donors meeting each condition, total (reversal/pulse/density):

| Condition | Y | X |
| --- | ---: | ---: |
| **All three parts, same donor** | 10/15 (0/5/5) | 0/15 (0/0/0) |
| Part 1: J > p | 10/15 (0/5/5) | 0/15 (0/0/0) |
| Part 2: aligned - real map >= -p | 13/15 (3/5/5) | 12/15 (5/4/3) |
| Part 3: average shift - mean signal <= p | 15/15 (5/5/5) | 8/15 (3/3/2) |
| Aligned beats the real map by more than p | 5/15 (0/3/2) | 12/15 (5/4/3) |
| Aligned beats its best shift by more than p | 11/15 (1/5/5) | 13/15 (5/4/4) |
| Aligned - own values >= -p | 10/15 (4/4/2) | 6/15 (2/2/2) |
| All three parts and near own values, same donors | 6/15 (0/4/2) | 0/15 (0/0/0) |
| All three parts with all 4 donors | 6/15 (0/1/5) | 0/15 (0/0/0) |
| All three parts with any donor | 13/15 (3/5/5) | 0/15 (0/0/0) |
| Robust, and the real map helps beyond p | 9/15 (0/4/5) | 0/15 (0/0/0) |

Per recipient, Y. Each donor cell: parts 1, 2, 3 met (1) or not (0). Contrasts are donor means, pp.

| Seed | Donor cells | Passing | Own values before | Fixed values before | J, donor mean | J, donor range | aligned - real | aligned - own | Real map helps |
| ---: | --- | ---: | --- | --- | ---: | --- | ---: | ---: | --- |
| 51 | 52:111 53:011 54:001 55:111 | 2/4 | pass | miss | +0.000073 | -0.000008 to +0.000126 | -0.000051 | -0.000073 | yes |
| 52 | 51:111 53:011 54:011 55:011 | 1/4 | pass | miss | +0.000085 | +0.000030 to +0.000203 | -0.000029 | -0.000045 | yes |
| 53 | 51:001 52:001 54:001 55:001 | 0/4 | miss | miss | -0.000093 | -0.000260 to -0.000000 | -0.000336 | +0.000141 | yes |
| 54 | 51:111 52:111 53:011 55:011 | 2/4 | pass | miss | +0.000143 | +0.000022 to +0.000262 | +0.000028 | +0.000010 | yes |
| 55 | 51:001 52:001 53:001 54:001 | 0/4 | miss | miss | -0.000178 | -0.000226 to -0.000063 | -0.000254 | -0.000079 | no |
| 56 | 57:111 58:111 59:111 60:111 | 4/4 | pass | pass | +0.000438 | +0.000348 to +0.000518 | +0.000258 | +0.000134 | yes |
| 57 | 56:101 58:111 59:111 60:111 | 3/4 | pass | pass | +0.000405 | +0.000131 to +0.000565 | +0.000133 | +0.000025 | yes |
| 58 | 56:011 57:111 59:111 60:111 | 3/4 | pass | pass | +0.000170 | +0.000030 to +0.000267 | +0.000088 | -0.000130 | no |
| 59 | 56:101 57:111 58:111 60:111 | 3/4 | pass | pass | +0.000298 | +0.000151 to +0.000415 | -0.000004 | -0.000090 | yes |
| 60 | 56:101 57:111 58:111 59:111 | 3/4 | pass | pass | +0.000417 | +0.000174 to +0.000579 | +0.000125 | -0.000045 | yes |
| 61 | 62:111 63:111 64:111 65:111 | 4/4 | pass | pass | +0.000449 | +0.000365 to +0.000487 | +0.000234 | +0.000132 | yes |
| 62 | 61:111 63:111 64:111 65:111 | 4/4 | pass | pass | +0.000316 | +0.000225 to +0.000391 | +0.000150 | -0.000071 | yes |
| 63 | 61:111 62:111 64:111 65:111 | 4/4 | pass | pass | +0.000413 | +0.000320 to +0.000504 | +0.000106 | -0.000079 | yes |
| 64 | 61:111 62:111 63:111 65:111 | 4/4 | pass | pass | +0.000590 | +0.000460 to +0.000666 | +0.000269 | +0.000127 | yes |
| 65 | 61:111 62:111 63:111 64:111 | 4/4 | pass | pass | +0.000323 | +0.000222 to +0.000423 | +0.000073 | -0.000083 | yes |

Per recipient, X. Each donor cell: parts 1, 2, 3 met (1) or not (0). Contrasts are donor means, pp.

| Seed | Donor cells | Passing | Own values before | Fixed values before | J, donor mean | J, donor range | aligned - real | aligned - own | Real map helps |
| ---: | --- | ---: | --- | --- | ---: | --- | ---: | ---: | --- |
| 51 | 52:010 53:010 54:010 55:011 | 0/4 | miss | miss | -0.020841 | -0.021472 to -0.020587 | +0.000608 | +0.000141 | no |
| 52 | 51:011 53:011 54:011 55:001 | 0/4 | miss | miss | -0.020624 | -0.021012 to -0.020406 | +0.000247 | -0.000162 | no |
| 53 | 51:010 52:010 54:010 55:001 | 0/4 | miss | miss | -0.017850 | -0.018501 to -0.017419 | +0.000539 | -0.000347 | no |
| 54 | 51:011 52:011 53:011 55:011 | 0/4 | miss | miss | -0.014300 | -0.014544 to -0.014147 | +0.000152 | -0.000128 | no |
| 55 | 51:011 52:011 53:011 54:011 | 0/4 | miss | miss | -0.017896 | -0.018238 to -0.017735 | +0.000987 | +0.000950 | no |
| 56 | 57:001 58:011 59:011 60:011 | 0/4 | miss | miss | -0.012711 | -0.013232 to -0.011763 | +0.000378 | +0.000053 | no |
| 57 | 56:010 58:010 59:011 60:011 | 0/4 | miss | miss | -0.018775 | -0.020810 to -0.014007 | +0.003247 | +0.003179 | no |
| 58 | 56:001 57:001 59:001 60:001 | 0/4 | miss | miss | -0.012485 | -0.012539 to -0.012438 | -0.000154 | -0.000236 | no |
| 59 | 56:011 57:001 58:011 60:011 | 0/4 | miss | miss | -0.018577 | -0.020547 to -0.015028 | +0.001709 | +0.000890 | no |
| 60 | 56:010 57:001 58:010 59:010 | 0/4 | miss | miss | -0.019805 | -0.022297 to -0.015548 | +0.002252 | +0.001428 | no |
| 61 | 62:010 63:010 64:010 65:010 | 0/4 | miss | miss | -0.018058 | -0.020163 to -0.014013 | +0.002339 | +0.002153 | no |
| 62 | 61:001 63:011 64:001 65:010 | 0/4 | miss | miss | -0.020695 | -0.021784 to -0.017727 | +0.000838 | -0.000060 | no |
| 63 | 61:010 62:010 64:010 65:010 | 0/4 | miss | miss | -0.020484 | -0.022582 to -0.016058 | +0.002334 | +0.001607 | no |
| 64 | 61:010 62:010 63:010 65:010 | 0/4 | miss | miss | -0.019102 | -0.021464 to -0.014739 | +0.002514 | +0.002326 | no |
| 65 | 61:001 62:010 63:001 64:001 | 0/4 | miss | miss | -0.009481 | -0.009679 to -0.009049 | -0.000445 | -0.001603 | no |

| State | Compared with | Retained | Gained | Lost | Still missed |
| --- | --- | --- | --- | --- | --- |
| Y | own values | 56, 57, 58, 59, 60, 61, 62, 63, 64, 65 | none | 51, 52, 54 | 53, 55 |
| Y | fixed values | 56, 57, 58, 59, 60, 61, 62, 63, 64, 65 | none | none | 51, 52, 53, 54, 55 |
| X | own values | none | none | none | 51, 52, 53, 54, 55, 56, 57, 58, 59, 60, 61, 62, 63, 64, 65 |
| X | fixed values | none | none | none | 51, 52, 53, 54, 55, 56, 57, 58, 59, 60, 61, 62, 63, 64, 65 |

Donor means per recipient, then median and range over 15 recipients. Last columns count the 60 recipient-donor readings.

| State | Contrast | Median, pp | Range, pp | + / - / unresolved | Beyond p + / - | Group medians, pp | Readings + / - | Readings >= -p |
| --- | --- | ---: | --- | --- | --- | --- | --- | ---: |
| Y | J, smallest of the next three | +0.000316 | -0.000178 to +0.000590 | 13/2/0 | 11/1 | +0.000073 / +0.000405 / +0.000413 | 51/9 | 56/60 |
| Y | aligned - average shift | +0.000409 | +0.000088 to +0.000629 | 15/0/0 | 13/0 | +0.000132 / +0.000476 / +0.000492 | 59/1 | 60/60 |
| Y | aligned - its mean signal | +0.000316 | -0.000178 to +0.000590 | 13/2/0 | 11/1 | +0.000082 / +0.000405 / +0.000413 | 52/8 | 56/60 |
| Y | aligned - blind | +0.002007 | +0.000438 to +0.004496 | 15/0/0 | 15/0 | +0.000685 / +0.003075 / +0.001642 | 60/0 | 60/60 |
| Y | aligned - real map | +0.000088 | -0.000336 to +0.000269 | 10/5/0 | 7/2 | -0.000051 / +0.000125 / +0.000150 | 39/21 | 48/60 |
| Y | aligned - own values in body order | -0.000045 | -0.000130 to +0.000141 | 6/9/0 | 4/1 | -0.000045 / -0.000045 / -0.000071 | 27/33 | 43/60 |
| Y | (aligned - mean signal) - the same with own values | -0.000036 | -0.000133 to +0.000179 | 5/10/0 | 4/2 | -0.000022 / -0.000036 / -0.000071 | 26/34 | 44/60 |
| Y | average shift - mean signal | -0.000078 | -0.000544 to -0.000006 | 0/15/0 | 0/3 | -0.000012 / -0.000059 / -0.000086 | 4/56 | 45/60 |
| Y | average shift - blind | +0.001531 | -0.000179 to +0.004247 | 14/1/0 | 14/1 | +0.000591 / +0.002576 / +0.001013 | 56/4 | 56/60 |
| Y | mean signal - blind | +0.001589 | -0.000140 to +0.004325 | 14/1/0 | 14/1 | +0.000599 / +0.002670 / +0.001052 | 56/4 | 56/60 |
| Y | aligned - best shift | +0.000358 | +0.000035 to +0.000602 | 15/0/0 | 12/0 | +0.000087 / +0.000434 / +0.000390 | 58/2 | 60/60 |
| Y | best shift - mean signal | -0.000013 | -0.000462 to +0.000023 | 1/14/0 | 0/2 | -0.000004 / -0.000029 / -0.000012 | 13/47 | 52/60 |
| Y | aligned - north shift | +0.000383 | +0.000035 to +0.000642 | 15/0/0 | 13/0 | +0.000101 / +0.000463 / +0.000544 | 58/2 | 60/60 |
| Y | aligned - east shift | +0.000431 | +0.000090 to +0.000617 | 15/0/0 | 13/0 | +0.000155 / +0.000476 / +0.000448 | 59/1 | 60/60 |
| Y | aligned - south shift | +0.000406 | +0.000044 to +0.000656 | 15/0/0 | 12/0 | +0.000092 / +0.000467 / +0.000560 | 59/1 | 60/60 |
| Y | aligned - west shift | +0.000434 | +0.000087 to +0.000617 | 15/0/0 | 13/0 | +0.000160 / +0.000434 / +0.000448 | 59/1 | 60/60 |
| Y | real map - its mean signal | +0.000257 | +0.000020 to +0.000338 | 15/0/0 | 13/0 | +0.000129 / +0.000280 / +0.000267 | 60/0 | 60/60 |
| Y | real map - blind | +0.001882 | +0.000180 to +0.004408 | 15/0/0 | 15/0 | +0.000713 / +0.002942 / +0.001373 | 60/0 | 60/60 |
| X | J, smallest of the next three | -0.018577 | -0.020841 to -0.009481 | 0/15/0 | 0/15 | -0.017896 / -0.018577 / -0.019102 | 0/60 | 0/60 |
| X | aligned - average shift | +0.000982 | -0.000010 to +0.002639 | 14/1/0 | 14/0 | +0.000639 / +0.001740 / +0.001049 | 56/4 | 60/60 |
| X | aligned - its mean signal | +0.001091 | -0.000030 to +0.002774 | 14/1/0 | 14/0 | +0.000754 / +0.001743 / +0.002131 | 56/4 | 60/60 |
| X | aligned - blind | -0.018577 | -0.020841 to -0.009481 | 0/15/0 | 0/15 | -0.017896 / -0.018577 / -0.019102 | 0/60 | 0/60 |
| X | aligned - real map | +0.000838 | -0.000445 to +0.003247 | 13/2/0 | 13/2 | +0.000539 / +0.001709 / +0.002334 | 43/17 | 46/60 |
| X | aligned - own values in body order | +0.000141 | -0.001603 to +0.003179 | 9/6/0 | 8/5 | -0.000128 / +0.000890 / +0.001607 | 31/29 | 34/60 |
| X | (aligned - mean signal) - the same with own values | +0.000100 | -0.001120 to +0.002425 | 10/5/0 | 8/2 | -0.000096 / +0.000700 / +0.001034 | 35/25 | 39/60 |
| X | average shift - mean signal | +0.000111 | -0.000530 to +0.001081 | 11/4/0 | 8/1 | +0.000017 / +0.000004 / +0.000921 | 44/16 | 56/60 |
| X | average shift - blind | -0.020317 | -0.021678 to -0.009739 | 0/15/0 | 0/15 | -0.019516 / -0.020317 / -0.020653 | 0/60 | 0/60 |
| X | mean signal - blind | -0.020394 | -0.022614 to -0.009799 | 0/15/0 | 0/15 | -0.018986 / -0.020321 / -0.021574 | 0/60 | 0/60 |
| X | aligned - best shift | +0.000495 | -0.000027 to +0.002548 | 14/1/0 | 13/0 | +0.000495 / +0.001539 / +0.000291 | 56/4 | 60/60 |
| X | best shift - mean signal | +0.000205 | -0.000031 to +0.002069 | 13/2/0 | 9/0 | +0.000050 / +0.000205 / +0.001715 | 53/7 | 60/60 |
| X | aligned - north shift | +0.001056 | +0.000016 to +0.002548 | 15/0/0 | 14/0 | +0.000500 / +0.001539 / +0.002254 | 60/0 | 60/60 |
| X | aligned - east shift | +0.000758 | -0.000014 to +0.002679 | 14/1/0 | 13/0 | +0.000770 / +0.001889 / +0.000291 | 56/4 | 60/60 |
| X | aligned - south shift | +0.001108 | -0.000015 to +0.002636 | 14/1/0 | 14/0 | +0.000495 / +0.001570 / +0.001809 | 56/4 | 60/60 |
| X | aligned - west shift | +0.000728 | -0.000027 to +0.002693 | 14/1/0 | 13/0 | +0.000728 / +0.001911 / +0.000309 | 56/4 | 60/60 |
| X | real map - its mean signal | +0.000248 | -0.000209 to +0.000483 | 14/1/0 | 13/1 | +0.000188 / +0.000221 / +0.000368 | 56/4 | 56/60 |
| X | real map - blind | -0.020397 | -0.022818 to -0.009037 | 0/15/0 | 0/15 | -0.018882 / -0.020286 / -0.021533 | 0/60 | 0/60 |

| State | Contrast | Packing median, pp | + / - | Overlap median, pp | + / - |
| --- | --- | ---: | --- | ---: | --- |
| Y | aligned - average shift | +0.000538 | 15/0 | -0.000185 | 0/15 |
| Y | aligned - its mean signal | +0.000461 | 13/2 | -0.000163 | 0/15 |
| Y | aligned - real map | +0.000012 | 8/7 | +0.000061 | 12/3 |
| Y | aligned - own values in body order | -0.000050 | 5/10 | -0.000025 | 6/9 |
| X | aligned - average shift | +0.001079 | 15/0 | -0.000068 | 0/15 |
| X | aligned - its mean signal | +0.001121 | 15/0 | -0.000084 | 0/15 |
| X | aligned - real map | +0.000982 | 13/2 | -0.000090 | 2/13 |
| X | aligned - own values in body order | +0.000151 | 9/6 | -0.000016 | 6/9 |

| State | Movement forecast error, pp | Predicting zero, pp | Signs right |
| --- | ---: | ---: | ---: |
| Y | 0.000006 | 0.000373 | 15/15 |
| X | 0.000103 | 0.001036 | 14/15 |

Pearson correlation of the raw cue map, median (range) over 60 readings:

| State | With | aligned | north | east | south | west |
| --- | --- | --- | --- | --- | --- | --- |
| Y | body density | -0.936 (-0.997 to -0.610) | +0.151 (-0.813 to +0.419) | +0.108 (-0.601 to +0.414) | +0.148 (-0.814 to +0.414) | +0.107 (-0.588 to +0.430) |
| Y | recipient food | +0.827 (+0.377 to +0.967) | -0.107 (-0.386 to +0.522) | -0.104 (-0.378 to +0.228) | -0.103 (-0.378 to +0.522) | -0.116 (-0.401 to +0.229) |
| X | body density | -0.815 (-0.938 to -0.620) | -0.020 (-0.224 to +0.665) | -0.027 (-0.862 to +0.256) | -0.011 (-0.230 to +0.665) | -0.025 (-0.862 to +0.270) |
| X | recipient food | +0.263 (-0.117 to +0.636) | +0.009 (-0.562 to +0.217) | +0.020 (-0.177 to +0.295) | +0.017 (-0.566 to +0.095) | +0.022 (-0.295 to +0.323) |

Food values, before any cue. Gap: mean absolute difference between sorted donor and sorted recipient values.

| Seed | Y: own mean | Y: donor means | Y: gaps | X: own mean | X: donor means | X: gaps |
| ---: | ---: | --- | --- | ---: | --- | --- |
| 51 | 0.023448 | 0.023811 0.017791 0.024113 0.018607 | 0.000630 0.005948 0.001166 0.005015 | 0.016499 | 0.017024 0.016708 0.016922 0.016190 | 0.000535 0.000670 0.000617 0.000771 |
| 52 | 0.023811 | 0.023448 0.017791 0.024113 0.018607 | 0.000630 0.006208 0.000623 0.005293 | 0.017024 | 0.016499 0.016708 0.016922 0.016190 | 0.000535 0.000515 0.000401 0.001174 |
| 53 | 0.017791 | 0.023448 0.023811 0.024113 0.018607 | 0.005948 0.006208 0.006388 0.000993 | 0.016708 | 0.016499 0.017024 0.016922 0.016190 | 0.000670 0.000515 0.000373 0.001400 |
| 54 | 0.024113 | 0.023448 0.023811 0.017791 0.018607 | 0.001166 0.000623 0.006388 0.005518 | 0.016922 | 0.016499 0.017024 0.016708 0.016190 | 0.000617 0.000401 0.000373 0.001360 |
| 55 | 0.018607 | 0.023448 0.023811 0.017791 0.024113 | 0.005015 0.005293 0.000993 0.005518 | 0.016190 | 0.016499 0.017024 0.016708 0.016922 | 0.000771 0.001174 0.001400 0.001360 |
| 56 | 0.018637 | 0.015151 0.015612 0.015924 0.016495 | 0.003504 0.003026 0.002734 0.002142 | 0.017433 | 0.015424 0.020802 0.016863 0.016475 | 0.002177 0.004558 0.000672 0.001006 |
| 57 | 0.015151 | 0.018637 0.015612 0.015924 0.016495 | 0.003504 0.000785 0.000779 0.001372 | 0.015424 | 0.017433 0.020802 0.016863 0.016475 | 0.002177 0.006656 0.001508 0.001192 |
| 58 | 0.015612 | 0.018637 0.015151 0.015924 0.016495 | 0.003026 0.000785 0.000334 0.000893 | 0.020802 | 0.017433 0.015424 0.016863 0.016475 | 0.004558 0.006656 0.005208 0.005466 |
| 59 | 0.015924 | 0.018637 0.015151 0.015612 0.016495 | 0.002734 0.000779 0.000334 0.000618 | 0.016863 | 0.017433 0.015424 0.020802 0.016475 | 0.000672 0.001508 0.005208 0.000433 |
| 60 | 0.016495 | 0.018637 0.015151 0.015612 0.015924 | 0.002142 0.001372 0.000893 0.000618 | 0.016475 | 0.017433 0.015424 0.020802 0.016863 | 0.001006 0.001192 0.005466 0.000433 |
| 61 | 0.015080 | 0.016571 0.015738 0.015309 0.015367 | 0.001492 0.000713 0.000304 0.000613 | 0.015249 | 0.016927 0.015029 0.015179 0.020282 | 0.001699 0.000648 0.000074 0.005684 |
| 62 | 0.016571 | 0.015080 0.015738 0.015309 0.015367 | 0.001492 0.000833 0.001309 0.001204 | 0.016927 | 0.015249 0.015029 0.015179 0.020282 | 0.001699 0.001898 0.001758 0.004039 |
| 63 | 0.015738 | 0.015080 0.016571 0.015309 0.015367 | 0.000713 0.000833 0.000555 0.000389 | 0.015029 | 0.015249 0.016927 0.015179 0.020282 | 0.000648 0.001898 0.000595 0.005597 |
| 64 | 0.015309 | 0.015080 0.016571 0.015738 0.015367 | 0.000304 0.001309 0.000555 0.000455 | 0.015179 | 0.015249 0.016927 0.015029 0.020282 | 0.000074 0.001758 0.000595 0.005701 |
| 65 | 0.015367 | 0.015080 0.016571 0.015738 0.015309 | 0.000613 0.001204 0.000389 0.000455 | 0.020282 | 0.015249 0.016927 0.015029 0.015179 | 0.005684 0.004039 0.005597 0.005701 |
