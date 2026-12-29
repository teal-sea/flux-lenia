# Does an accurate food map help one meal? Result

**No, not on a new food map. The registered claim is not supported: 0 of 15 seeds.** With sensing
on, bodies that had lived with sensing (Y) ate no more when the map showed the food's true place
than when it was wrong. A map with no location in it did slightly better than the true one.

**Turning sensing on still helped every Y body, even with a wrong map.** On the new food pattern
the median gain over no sensing was +0.002448 percentage points (pp) with the true map and
+0.002522 pp with a wrong one. At this step the benefit comes from being driven by the signal, not
from the signal being right.

**At home the true map did win in Y (15 of 15 seeds over wrong maps, median +0.000312 pp), but not
by putting the body on the food.** The whole advantage is in how the body packs itself, a term that
ignores where food is. The placement term went the other way in all 15 seeds.

All validity checks passed. One forecast freeze, one measurement, no repeats. Rules:
[PROTOCOL.md](PROTOCOL.md). These are one-step meals from 30 saved states. They say nothing about
lasting benefit, learning, or new seeds, and a missed rule is not proof of equality.

## How to read it
One food field normally does two jobs: the body senses it and eats it. Here a **cue** map drives
sensing and movement, and a separate **edible** map is used for the meal. Sensing gain is 10 for
every map, right or wrong.

- X: history ended with sensing off. Y: ended with sensing on. 15 seeds, one X and one Y each.
- *home*: the body's own food in place. *own*: that food moved by 32 cells. *foreign*: the food of
  the other history of the same seed, rescaled to the same total, moved the same way.
- D = true map minus wrong maps. T-M = true map minus a location-free signal. T-B = true map minus
  no sensing. W-B = wrong maps minus no sensing. J = the smallest of D, T-M and T-B.
- Units: food eaten as a percentage of the food present, so differences are pp. The practical floor
  is 0.0001 pp. A result counts only if at least 12 of 15 seeds, and 3 of 5 in each group, are
  beyond it. Counts below read total (reversal/pulse/density).

## Registered answers

| Question | Result | Rule met |
| --- | --- | --- |
| **Primary: J > floor, Y, foreign** | 0/15 (0/0/0), median -0.000133 pp | **no** |
| Y, foreign: true map beats wrong maps | 1/15 beyond the floor; the sign is negative in 14/15 | no |
| Y, foreign: true map worse than wrong maps | 3/15 beyond the floor | no |
| Y, foreign: true map worse than location-free signal | 11/15 beyond the floor; negative in 15/15 | no (needs 12) |
| Y, own food moved: J > floor | 0/15; J < -floor in 13/15 (4/4/5) | no |
| Y, home: J > floor | 13/15 (4/4/5), median +0.000232 pp | yes |
| Y, foreign: wrong map still beats no sensing | 15/15, median +0.002522 pp | yes |
| X, home: sensing hurts even with the true map | 15/15, median -0.020397 pp | yes |
| X, foreign: J > floor | 0/15; sensing costs far more than accuracy returns | no |
| Wager: Y's gain over no sensing is larger at home than on its moved food | 1/15; smaller in 13/15 | no, lost |
| Movement forecast of D, Y foreign | 15/15 signs, mean error 0.000001 pp against 0.000094 for predicting zero | yes |

| State | Food pattern | Quantity | Median, pp | Range, pp | Above floor | Below minus floor |
| --- | --- | --- | ---: | --- | ---: | ---: |
| X | home | J | -0.020397 | -0.022818 to -0.009037 | 0/15 (0/0/0) | 15/15 (5/5/5) |
| X | home | D | +0.000161 | -0.000158 to +0.000363 | 12/15 (4/3/5) | 1/15 (0/1/0) |
| X | home | T_minus_M | +0.000248 | -0.000209 to +0.000483 | 13/15 (5/3/5) | 1/15 (0/1/0) |
| X | home | T_minus_B | -0.020397 | -0.022818 to -0.009037 | 0/15 (0/0/0) | 15/15 (5/5/5) |
| X | home | W_minus_B | -0.020628 | -0.022978 to -0.009247 | 0/15 (0/0/0) | 15/15 (5/5/5) |
| X | own | J | -0.022201 | -0.023964 to -0.013169 | 0/15 (0/0/0) | 15/15 (5/5/5) |
| X | own | D | +0.000034 | -0.000002 to +0.000145 | 1/15 (0/1/0) | 0/15 (0/0/0) |
| X | own | T_minus_M | +0.000114 | -0.000119 to +0.000230 | 9/15 (2/2/5) | 1/15 (1/0/0) |
| X | own | T_minus_B | -0.022201 | -0.023964 to -0.013169 | 0/15 (0/0/0) | 15/15 (5/5/5) |
| X | own | W_minus_B | -0.022256 | -0.023990 to -0.013229 | 0/15 (0/0/0) | 15/15 (5/5/5) |
| X | foreign | J | -0.022135 | -0.024812 to -0.012897 | 0/15 (0/0/0) | 15/15 (5/5/5) |
| X | foreign | D | +0.000030 | +0.000002 to +0.000113 | 1/15 (1/0/0) | 0/15 (0/0/0) |
| X | foreign | T_minus_M | +0.000151 | -0.000024 to +0.000355 | 12/15 (5/3/4) | 0/15 (0/0/0) |
| X | foreign | T_minus_B | -0.022135 | -0.024812 to -0.012897 | 0/15 (0/0/0) | 15/15 (5/5/5) |
| X | foreign | W_minus_B | -0.022186 | -0.024865 to -0.012901 | 0/15 (0/0/0) | 15/15 (5/5/5) |
| Y | home | J | +0.000232 | +0.000020 to +0.000338 | 13/15 (4/4/5) | 0/15 (0/0/0) |
| Y | home | D | +0.000312 | +0.000146 to +0.000582 | 15/15 (5/5/5) | 0/15 (0/0/0) |
| Y | home | T_minus_M | +0.000257 | +0.000020 to +0.000338 | 13/15 (4/4/5) | 0/15 (0/0/0) |
| Y | home | T_minus_B | +0.001882 | +0.000180 to +0.004408 | 15/15 (5/5/5) | 0/15 (0/0/0) |
| Y | home | W_minus_B | +0.001521 | -0.000201 to +0.004181 | 14/15 (5/4/5) | 1/15 (0/1/0) |
| Y | own | J | -0.000117 | -0.000396 to -0.000065 | 0/15 (0/0/0) | 13/15 (4/4/5) |
| Y | own | D | -0.000045 | -0.000143 to +0.000021 | 0/15 (0/0/0) | 1/15 (0/0/1) |
| Y | own | T_minus_M | -0.000117 | -0.000396 to -0.000065 | 0/15 (0/0/0) | 13/15 (4/4/5) |
| Y | own | T_minus_B | +0.002513 | +0.000356 to +0.005855 | 15/15 (5/5/5) | 0/15 (0/0/0) |
| Y | own | W_minus_B | +0.002571 | +0.000372 to +0.005834 | 15/15 (5/5/5) | 0/15 (0/0/0) |
| Y | foreign | J | -0.000133 | -0.000820 to -0.000039 | 0/15 (0/0/0) | 11/15 (4/4/3) |
| Y | foreign | D | -0.000083 | -0.000249 to +0.000145 | 1/15 (0/1/0) | 3/15 (0/1/2) |
| Y | foreign | T_minus_M | -0.000133 | -0.000820 to -0.000039 | 0/15 (0/0/0) | 11/15 (4/4/3) |
| Y | foreign | T_minus_B | +0.002448 | +0.000323 to +0.005713 | 15/15 (5/5/5) | 0/15 (0/0/0) |
| Y | foreign | W_minus_B | +0.002522 | +0.000468 to +0.005568 | 15/15 (5/5/5) | 0/15 (0/0/0) |

## What explains it
**Accuracy is a small part of the sensing effect.** In Y on the foreign pattern, D is about 3% of
the gain over no sensing, and usually of the opposite sign.

**Packing against placement.** Each meal splits exactly into packing (what the arrived body would
eat from perfectly even food) and overlap (the rest, due to where food is). On moved food the
design cancels packing out of D. At home it cannot, because the food has only one position there.
In Y at home, packing favors the true map in 15/15 seeds and overlap opposes it in 15/15. So the
home advantage means the aligned signal leaves the body packed slightly more favorably. It is not
evidence that the body uses the map to reach food, nor that learning, evolution or its own activity
created the alignment. The home comparison has one food position and no balance over cues.

| State | Food pattern | Contrast | Packing median, pp | Overlap median, pp |
| --- | --- | --- | ---: | ---: |
| X | home | D | +0.000152 | +0.000010 |
| X | home | T_minus_M | +0.000239 | -0.000001 |
| X | home | T_minus_B | -0.022115 | +0.001857 |
| X | home | W_minus_B | -0.022278 | +0.001828 |
| X | own | D | +0.000000 | +0.000034 |
| X | own | T_minus_M | +0.000064 | +0.000029 |
| X | own | T_minus_B | -0.022278 | -0.000042 |
| X | own | W_minus_B | -0.022278 | -0.000059 |
| X | foreign | D | +0.000000 | +0.000030 |
| X | foreign | T_minus_M | +0.000108 | +0.000039 |
| X | foreign | T_minus_B | -0.022192 | +0.000052 |
| X | foreign | W_minus_B | -0.022192 | +0.000007 |
| Y | home | D | +0.000637 | -0.000236 |
| Y | home | T_minus_M | +0.000491 | -0.000231 |
| Y | home | T_minus_B | +0.003249 | -0.001444 |
| Y | home | W_minus_B | +0.002492 | -0.001026 |
| Y | own | D | +0.000000 | -0.000045 |
| Y | own | T_minus_M | -0.000079 | -0.000038 |
| Y | own | T_minus_B | +0.002492 | -0.000020 |
| Y | own | W_minus_B | +0.002492 | +0.000019 |
| Y | foreign | D | +0.000000 | -0.000083 |
| Y | foreign | T_minus_M | -0.000029 | -0.000076 |
| Y | foreign | T_minus_B | +0.002528 | -0.000067 |
| Y | foreign | W_minus_B | +0.002528 | +0.000005 |

Medians of the two terms do not have to add up to the median of the total.

**Home against moved food.** In Y, D and J are higher at home than on the moved own pattern in 15/15
seeds (median +0.000360 and +0.000339 pp), but the gain over no sensing is lower at home in 13/15
(median -0.000715 pp). Alignment brings a small advantage over other maps, not a larger total gain.

**X and Y.** On moved food the two differ in the opposite direction to a "trained to use the map"
story: D is lower in Y than in X in 15/15 seeds on the own pattern, 14/15 on the foreign one, and
15/15 with the donor's food shape held fixed (median -0.000102 pp). At home it is higher in Y in
14/15. In X, D on the foreign pattern is positive in 15/15 but beyond the floor in 1/15.

| Seed | Y-X, home | Y-X, own | Y-X, foreign | Within donor |
| ---: | ---: | ---: | ---: | ---: |
| 51 | +0.000005 | -0.000100 | -0.000121 | -0.000110 |
| 52 | +0.000024 | -0.000096 | -0.000109 | -0.000102 |
| 53 | +0.000379 | -0.000085 | -0.000166 | -0.000126 |
| 54 | +0.000106 | -0.000064 | -0.000088 | -0.000076 |
| 55 | -0.000185 | -0.000087 | -0.000131 | -0.000109 |
| 56 | +0.000394 | -0.000050 | -0.000152 | -0.000101 |
| 57 | +0.000100 | -0.000048 | -0.000066 | -0.000057 |
| 58 | +0.000385 | -0.000123 | +0.000121 | -0.000001 |
| 59 | +0.000149 | -0.000077 | -0.000133 | -0.000105 |
| 60 | +0.000201 | -0.000087 | -0.000156 | -0.000122 |
| 61 | +0.000067 | -0.000057 | -0.000075 | -0.000066 |
| 62 | +0.000115 | -0.000059 | -0.000140 | -0.000099 |
| 63 | +0.000202 | -0.000060 | -0.000112 | -0.000086 |
| 64 | +0.000025 | -0.000141 | -0.000142 | -0.000142 |
| 65 | +0.000102 | -0.000114 | -0.000252 | -0.000183 |

**Forecast.** The frozen formula, using only pre-movement quantities, got the sign of D right in all
15 seeds for Y on the foreign pattern, with a mean error about 1.5% of the effect. Per cell its error
is larger relative to the change (about 15% in Y foreign), but most of that error is common to true and
wrong maps and drops out of D. Y is overpredicted, and in X the loss is overpredicted.

| State | Food pattern | Forecast MAE of D, pp | Predict zero, pp | Signs right |
| --- | --- | ---: | ---: | ---: |
| X | home | 0.000018 | 0.000183 | 15/15 |
| X | own | 0.000011 | 0.000039 | 13/15 |
| X | foreign | 0.000007 | 0.000040 | 15/15 |
| Y | home | 0.000008 | 0.000299 | 15/15 |
| Y | own | 0.000001 | 0.000050 | 15/15 |
| Y | foreign | 0.000001 | 0.000094 | 15/15 |

## Every seed

X, pp:

| Seed | D foreign | T-M foreign | T-B foreign | J foreign | forecast D foreign | D own | J own | D home | T-B home | J home |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 51 | +0.000051 | +0.000355 | -0.023131 | -0.023131 | +0.000058 | +0.000022 | -0.023297 | +0.000141 | -0.021449 | -0.021449 |
| 52 | +0.000024 | +0.000256 | -0.023254 | -0.023254 | +0.000026 | +0.000042 | -0.023721 | +0.000124 | -0.020871 | -0.020871 |
| 53 | +0.000077 | +0.000124 | -0.020593 | -0.020593 | +0.000084 | +0.000018 | -0.020756 | +0.000203 | -0.018389 | -0.018389 |
| 54 | +0.000003 | +0.000204 | -0.016623 | -0.016623 | +0.000004 | +0.000035 | -0.016805 | +0.000044 | -0.014451 | -0.014451 |
| 55 | +0.000113 | +0.000151 | -0.019741 | -0.019741 | +0.000118 | -0.000001 | -0.020202 | +0.000363 | -0.018882 | -0.018882 |
| 56 | +0.000007 | +0.000061 | -0.015079 | -0.015079 | +0.000008 | +0.000034 | -0.015783 | -0.000013 | -0.013089 | -0.013089 |
| 57 | +0.000030 | +0.000105 | -0.023032 | -0.023032 | +0.000035 | +0.000003 | -0.023134 | +0.000263 | -0.022022 | -0.022022 |
| 58 | +0.000025 | -0.000024 | -0.017247 | -0.017247 | +0.000049 | +0.000145 | -0.018376 | -0.000158 | -0.012331 | -0.012331 |
| 59 | +0.000050 | +0.000166 | -0.022135 | -0.022135 | +0.000058 | +0.000055 | -0.022201 | +0.000188 | -0.020286 | -0.020286 |
| 60 | +0.000066 | +0.000173 | -0.023972 | -0.023972 | +0.000076 | +0.000061 | -0.023885 | +0.000160 | -0.022057 | -0.022057 |
| 61 | +0.000002 | +0.000105 | -0.021704 | -0.021704 | +0.000008 | -0.000001 | -0.021487 | +0.000231 | -0.020397 | -0.020397 |
| 62 | +0.000072 | +0.000193 | -0.023723 | -0.023723 | +0.000085 | +0.000079 | -0.023745 | +0.000161 | -0.021533 | -0.021533 |
| 63 | +0.000053 | +0.000229 | -0.024812 | -0.024812 | +0.000058 | +0.000026 | -0.023964 | +0.000160 | -0.022818 | -0.022818 |
| 64 | +0.000024 | +0.000131 | -0.023197 | -0.023197 | +0.000031 | -0.000002 | -0.022907 | +0.000334 | -0.021616 | -0.021616 |
| 65 | +0.000003 | +0.000012 | -0.012897 | -0.012897 | +0.000013 | +0.000060 | -0.013169 | +0.000211 | -0.009037 | -0.009037 |

Y, pp:

| Seed | D foreign | T-M foreign | T-B foreign | J foreign | forecast D foreign | D own | J own | D home | T-B home | J home |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 51 | -0.000070 | -0.000089 | +0.001367 | -0.000089 | -0.000070 | -0.000077 | -0.000111 | +0.000146 | +0.000690 | +0.000145 |
| 52 | -0.000084 | -0.000116 | +0.001157 | -0.000116 | -0.000084 | -0.000053 | -0.000100 | +0.000148 | +0.000713 | +0.000129 |
| 53 | -0.000089 | -0.000820 | +0.001802 | -0.000820 | -0.000090 | -0.000068 | -0.000396 | +0.000582 | +0.002791 | +0.000257 |
| 54 | -0.000084 | -0.000104 | +0.000850 | -0.000104 | -0.000084 | -0.000028 | -0.000065 | +0.000150 | +0.000649 | +0.000126 |
| 55 | -0.000017 | -0.000380 | +0.002606 | -0.000380 | -0.000017 | -0.000088 | -0.000239 | +0.000178 | +0.002629 | +0.000020 |
| 56 | -0.000145 | -0.000140 | +0.000323 | -0.000145 | -0.000143 | -0.000015 | -0.000159 | +0.000381 | +0.000180 | +0.000180 |
| 57 | -0.000035 | -0.000039 | +0.003838 | -0.000039 | -0.000035 | -0.000045 | -0.000122 | +0.000363 | +0.002942 | +0.000280 |
| 58 | +0.000145 | -0.000458 | +0.005713 | -0.000458 | +0.000157 | +0.000021 | -0.000153 | +0.000227 | +0.004408 | +0.000085 |
| 59 | -0.000083 | -0.000146 | +0.003857 | -0.000146 | -0.000083 | -0.000022 | -0.000095 | +0.000337 | +0.003238 | +0.000286 |
| 60 | -0.000090 | -0.000116 | +0.002937 | -0.000116 | -0.000089 | -0.000026 | -0.000117 | +0.000361 | +0.001882 | +0.000284 |
| 61 | -0.000074 | -0.000086 | +0.002448 | -0.000086 | -0.000073 | -0.000058 | -0.000106 | +0.000298 | +0.001163 | +0.000232 |
| 62 | -0.000068 | -0.000086 | +0.004193 | -0.000086 | -0.000067 | +0.000020 | -0.000132 | +0.000275 | +0.003170 | +0.000166 |
| 63 | -0.000059 | -0.000133 | +0.003335 | -0.000133 | -0.000059 | -0.000034 | -0.000104 | +0.000363 | +0.002358 | +0.000302 |
| 64 | -0.000118 | -0.000148 | +0.002229 | -0.000148 | -0.000117 | -0.000143 | -0.000152 | +0.000359 | +0.001373 | +0.000338 |
| 65 | -0.000249 | -0.000342 | +0.001266 | -0.000342 | -0.000245 | -0.000054 | -0.000111 | +0.000312 | +0.000849 | +0.000267 |

Group means, pp:

| State | Food pattern | Quantity | reversal | pulse | density |
| --- | --- | --- | ---: | ---: | ---: |
| X | home | J | -0.018808 | -0.017957 | -0.019080 |
| X | home | D | +0.000175 | +0.000088 | +0.000219 |
| X | home | T_minus_B | -0.018808 | -0.017957 | -0.019080 |
| X | own | J | -0.020956 | -0.020676 | -0.021055 |
| X | own | D | +0.000023 | +0.000060 | +0.000032 |
| X | own | T_minus_B | -0.020956 | -0.020676 | -0.021055 |
| X | foreign | J | -0.020669 | -0.020293 | -0.021267 |
| X | foreign | D | +0.000054 | +0.000036 | +0.000031 |
| X | foreign | T_minus_B | -0.020669 | -0.020293 | -0.021267 |
| Y | home | J | +0.000135 | +0.000223 | +0.000261 |
| Y | home | D | +0.000241 | +0.000334 | +0.000321 |
| Y | home | T_minus_B | +0.001494 | +0.002530 | +0.001783 |
| Y | own | J | -0.000182 | -0.000129 | -0.000121 |
| Y | own | D | -0.000063 | -0.000017 | -0.000054 |
| Y | own | T_minus_B | +0.001709 | +0.003355 | +0.002709 |
| Y | foreign | J | -0.000302 | -0.000181 | -0.000159 |
| Y | foreign | D | -0.000069 | -0.000042 | -0.000113 |
| Y | foreign | T_minus_B | +0.001557 | +0.003334 | +0.002694 |

## Limits
- 15 seeds are the units. The 1650 cells, the four positions and the two histories are not
  independent samples. The three groups come from different earlier runs and share different pasts.
- Accuracy effects are tiny: at most six millionths of the food present in any state. The
  floor is a decision threshold, not a biological constant.
- Moved maps are not unrelated maps. The average correlation between mismatched maps is near zero
  (-0.13 to 0.28 per state), but single pairs reach 0.999 (food of seed 51 Y, nearly unchanged by a
  64-cell shift) and 0.84 (seed 63 X). There a "wrong" map is partly right, which shrinks D. Home
  reaches 0.87. Correlations are in the frozen file for every cell.
- Moving food also breaks its alignment with the body. Foreign food differs from own food in shape
  as well as origin. Totals were rescaled by 0.70 to 1.42.
- One displacement distance and one readout world (seed 442 settings) were used.
- Home cells with the true map and with no sensing were already published. They served as checks.

## Validity
All gates in `results/raw.json` are true. 60 home meals equal the published unrounded values exactly.
The split operator equals the native engine step on both seed 51 states (largest difference 3.5e-18,
in the food field). Largest relative mass drift 4.1e-16; largest packing + overlap residual 3.5e-18;
packing left in D on moved food 1.7e-18. Rolling body, genome, cue and food together, and repeating
a crossed meal, changed nothing. Empty food fed nobody.

## Chronology
Local commits, not a public preregistration.

| Step | Commit | Content |
| --- | --- | --- |
| 1 | `1f2d3909` | protocol, runner, scorer, 35 tests, before any forecast on the saved states |
| 2 | `8a124c6b` | `frozen/predictions.json`, sha256 `4f263a56...d5f2` |
| 3 | `346eb0a3` | `results/raw.json`, sha256 `0c0c044b...4e97`, unscored |
| 4 | this commit | `results/score.json`, this report |

Before step 1 the full pipeline was rehearsed on synthetic fields only. The first rehearsal hit the
time limit, so repeated work was removed from the forecast and the meal code. Tests require the
faster forecast to equal the published function bit for bit. No rule changed after step 1.

## Replay
Score and tables from the committed files, standard library only:

```sh
python3 -B study/cue_accuracy/score.py --check
python3 -B study/cue_accuracy/score.py --tables
```

Tests (synthetic fields and input identities; `$PY` as in [PROTOCOL.md](PROTOCOL.md#commands)):

```sh
$PY -m unittest discover -s study/cue_accuracy -p 'test_*.py' -v
```

Measurement, about 80 s on one CPU, in a disposable clone that has the freeze commit. It is a check
of the same bytes, not a new sample, and has not been run for this report:

```sh
git clone . /tmp/cue-replay && cd /tmp/cue-replay
git checkout --detach 8a124c6be5e072547cbdc0e0a8b9858033671baa
$PY study/cue_accuracy/run_cue.py --measure 8a124c6be5e072547cbdc0e0a8b9858033671baa \
  --stream /tmp/cue-replay-stream.jsonl
git show 346eb0a3:study/cue_accuracy/results/raw.json | python3 -c '
import json, sys
a, b = json.load(sys.stdin), json.load(open("study/cue_accuracy/results/raw.json"))
print({k: a[k] == b[k] for k in ("rows", "gates", "controls", "arrivals", "predictions_sha256")})'
```

`results/raw.json` has one row per cell with the digests of the body state and of the edible map.
`frozen/predictions.json` has the matching forecasts, map correlations and displacement digests.
