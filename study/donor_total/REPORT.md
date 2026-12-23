# Do borrowed totals alone break the six previously rescued swaps? Result

**No. One of the six fails again; five still pass.** The registered claim needed all six. Giving a recipient its own
food values at the donor's total broke 54<-55 and left 51<-53, 52<-55, 57<-56, 58<-56 and 60<-56 passing. Two of the
other 46 pairs also broke. (Written recipient<-donor.)

| Sensing on, pairs that passed with own values at the own total | Lost at the donor's total | Of |
| --- | ---: | ---: |
| **The six fixed pairs** | **1** (54<-55) | 6 |
| - three reversal pairs | 1 | 3 |
| - three pulse pairs, all with donor 56 | 0 | 3 |
| **All other pairs** | **2** (52<-53, 54<-53) | 46 |
| - the same six recipients, their other donors | 2 | 18 |
| - pairs that passed in both donor-value cells | 0 | 41 |
| - pairs that failed in both donor-value cells | 2 | 5 |

This is partial recurrence, which misses the claim. All validity checks passed. One freeze, one capture, no repeats.
Rules: [PROTOCOL.md](PROTOCOL.md).

## How to read it
Food values are laid out in the recipient's body density order, densest cell gets the least, and given to the food
sensor. Two things vary: whose values, and whose total they add up to. O is the recipient, D the donor.

| Cell | Values | Total | Sensing-on pairs passing | Source |
| --- | --- | --- | ---: | --- |
| OO | own | own | 52/60 (13 readings, each used four times) | [body mirror](../body_mirror/README.md) |
| **OD** | **own** | **donor** | **49/60** | **this study** |
| DD | donor | donor | 41/60 | [donor mirror](../donor_mirror/README.md) |
| DO | donor | own | 47/60 | [scaled donor](../scaled_donor/README.md) |

- Y: history ended with sensing on. X: ended with it off. 15 recipients each, four donors each.
- *Aligned*: the cue in place. *Shifted*: moved 32 cells north, east, south or west. *Mean signal*: the average of each
  sensor feature, no pattern. *Blind*: no food sensing. *Real map*: the recipient's actual food as the cue.
- A pair passes if the aligned cue beats its average shifted copy, its mean signal and blind, each by more than the
  floor p = 0.0001 percentage points (pp) of the food present; trails the real map by no more than p; and the average
  shifted copy does not beat the mean signal by more than p. J is the smallest of the first three advantages.
- The food that is eaten, the body, genome and controller are always the recipient's own.
- Only OD is new. The other cells and the six cases were known, and the six were chosen for their outcomes. Donors and
  recipients recur, so 60 pairs are not 60 independent tests.

## The six fixed pairs

| Pair | Donor total / own | OO | OD | DD | DO | J: OO | J: OD | J: DD | J: DO |
| --- | ---: | --- | --- | --- | --- | ---: | ---: | ---: | ---: |
| 51<-53 | 0.759 | pass | pass | fail: average shift, mean | pass | 0.000163 | 0.000137 | 0.000070 | 0.000112 |
| 52<-55 | 0.781 | pass | pass | fail: average shift, mean | pass | 0.000145 | 0.000102 | 0.000075 | 0.000136 |
| 54<-55 | 0.772 | pass | **fail: average shift, mean** | fail: average shift, mean | pass | 0.000144 | 0.000084 | 0.000051 | 0.000110 |
| 57<-56 | 1.230 | pass | pass | fail: real map | pass | 0.000388 | 0.000371 | 0.000131 | 0.000293 |
| 58<-56 | 1.194 | pass | pass | fail: average shift, mean | pass | 0.000304 | 0.000288 | 0.000030 | 0.000137 |
| 60<-56 | 1.130 | pass | pass | fail: real map | pass | 0.000454 | 0.000431 | 0.000174 | 0.000244 |

pp; J must exceed 0.0001.

- **54<-55 fails the same two comparisons as with the donor's own values**: average shift and mean signal.
- **52<-55 passes by 0.000002 pp**, the closest sensing-on reading to an edge. A slightly larger floor would make it two of
  six, still not all.
- **The three pulse pairs were not close.** Each clears all five conditions by at least 0.00016 pp.

## Same direction, different size
Going from the donor's total back to the recipient's raised the aligned meal, its advantage over the mean signal and its
advantage over the average shift in **all six pairs, with either set of values**. The size differed:

| Pair | J, own values (OO - OD) | J, donor values (DO - DD) | Own minus donor |
| --- | ---: | ---: | ---: |
| 51<-53 | +0.000026 | +0.000042 | -0.000017 |
| 52<-55 | +0.000043 | +0.000061 | -0.000018 |
| 54<-55 | +0.000060 | +0.000059 | +0.000001 |
| 57<-56 | +0.000017 | +0.000162 | -0.000146 |
| 58<-56 | +0.000015 | +0.000107 | -0.000091 |
| 60<-56 | +0.000023 | +0.000070 | -0.000047 |

- With donor 56, moving the total mattered a third as much or less with the recipient's own values as with the
  donor's. In 54<-55 the two were nearly equal. The effect of the total depended on whose values carried it.
- Among the other 46 pairs the two changes in J agreed in sign in 34 and disagreed in 12, with medians of +0.000003 (own)
  and +0.000010 pp (donor).
- **Starting room matters too** (arithmetic done after scoring, exploratory). Own values began further from the edges than
  the donor's did. Subtracting the *donor-value* change from the OO margins would leave five of the six passing, two of
  them by only 0.000004 to 0.000006 pp. So few new failures do not by themselves mean the total had little effect.

## The other losses
52<-53 fails only against the mean signal, by 0.000005 pp. 54<-53 fails against the mean signal and the average shift. Both pairs
also failed in both donor-value cells, so neither had been rescued by the recipient's total. None of the 41 pairs that
passed in both donor-value cells was lost. 59<-56 and all four pairs of recipient 56 pass. Recipients 53 and 55 still fail
with every donor: no gains among those 8.

Seen after scoring, exploratory: all three losses are in recipients 52 and 54 with a donor total 23 to 26% below their
own. Six reversal pairs that passed OO had donor totals 21 to 26% lower; three were lost and three were not.

## Secondary results

| Question | Result | Met |
| --- | --- | --- |
| OD robust: 3 of 4 donors, 12 of 15 recipients and 3 of 5 in every group | 12/15 (reversal 2, pulse 5, density 5) | no |
| Movement forecast of aligned minus average shift, Y | 15/15 signs, mean error 0.000007 pp against 0.000382 for predicting zero | yes |

- The robust count equals that of DO, but the reversal recipients differ: 51 and 52 here, 51 and 54 there.
  All four donors pass for 11 recipients (OO 13, DD 6, DO 9).
- The forecast uses displacements that were already computed. It does not say why the controller chose them.
- **X.** No pair passes in any cell. The aligned OD cue lost to blind in all 60.
- **Packing and overlap.** Returning to the own total raised the aligned meal's packing and lowered its overlap with food in the
  three reversal pairs, and did the opposite in the three pulse pairs, with either set of values. On donor averages OD
  packs better than its average shift in 15 of 15 recipients, with lower overlap in 14. Against the real map, overlap
  favors OD in 13 of 15 and packing splits 8 to 7. Against the OO cue, packing is higher in 6 and overlap in 9.

## What this does and does not show
- For these readings a borrowed total was not enough to recreate the six failures with the recipient's own values, though it did
  recreate one. Together with the earlier rescue, the outcome in these cases depended on
  the combination of values and total, and on how close a pair started to an edge.
- It does not show that the total is unimportant, that the values are the cause, or that the controller computes a sum or
  reads a distribution. Scaling changes every local feature of a nonlinear sensor, not only the total.
- A lost pass is a crossed threshold, not a lost meal. With own values, the largest change in J among the six is
  0.00006 pp of the food.
- Cues keep the recipient's own pattern and still resemble its real food: median correlation +0.863 over Y pairs.
  Passing does not show a body representation, navigation or lasting benefit.
- One meal from each of 30 saved states used in several earlier studies. The groups differ in history, seeds and size of the
  total change. The reversal and pulse split is not shown to come from history.

## Checks
750 of 750 rows in order. Every cue equals the recorded own-value map of its state times the direct ratio of totals, bit for
bit. Scaled totals equal the donor's within 2.3e-16 relative. All hashes and forecasts were recomputed bit for bit at the freeze
commit before anything moved. Largest relative mass error 4.1e-16; packing + overlap = meal within 3.5e-18. All 30 blind arrivals
and meals are identical to the earlier records. For both seed 51 states the 20 spatial cues gave exactly the engine's
ordinary sensing displacements. The earlier counts (52, 41 and 47 pairs; six rescued, none lost; X zero) were rebuilt from
raw fractions. No two arms of a state shared a cue, feature, displacement or arrival hash, apart from the raw map that `H`
and `mean` share by design. The mean-signal arm is not an ordinary engine mode; it is covered by code review and made-up fields.
Displacements were computed in one process and used in the next, after comparison with the freeze.

```sh
python3 -B study/donor_total/score.py --check     # reproduces score.json byte for byte
python3 -B study/donor_total/score.py --tables    # prints everything below
```

Neither command recomputes a meal from the stored densities. The independent checker is separate.

## Tables

### The six fixed pairs

First letter: whose values. Second: whose total. O recipient, D donor.

| Recipient | Donor | Donor total / own | OO | OD | DD | DO | OD failures against DD |
| ---: | ---: | ---: | --- | --- | --- | --- | --- |
| 51 | 53 | 0.758756 | pass | pass | fail: average shift, mean | pass | OD passes |
| 52 | 55 | 0.781441 | pass | pass | fail: average shift, mean | pass | OD passes |
| 54 | 55 | 0.771660 | pass | fail: average shift, mean | fail: average shift, mean | pass | same |
| 57 | 56 | 1.230125 | pass | pass | fail: real | pass | OD passes |
| 58 | 56 | 1.193794 | pass | pass | fail: average shift, mean | pass | OD passes |
| 60 | 56 | 1.129866 | pass | pass | fail: real | pass | OD passes |

Margins to the five inequalities, pp; negative means not met:

| Pair | Cell | beats average shift | beats mean | beats blind | keeps up with real | shift not over mean | J |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 51<-53 | OO | +0.000063 | +0.000068 | +0.000612 | +0.000123 | +0.000095 | +0.000163 |
| 51<-53 | OD | +0.000046 | +0.000037 | +0.000610 | +0.000120 | +0.000109 | +0.000137 |
| 51<-53 | DD | -0.000007 | -0.000030 | +0.000543 | +0.000053 | +0.000123 | +0.000070 |
| 51<-53 | DO | +0.000050 | +0.000012 | +0.000559 | +0.000069 | +0.000138 | +0.000112 |
| 52<-55 | OO | +0.000062 | +0.000045 | +0.000630 | +0.000116 | +0.000117 | +0.000145 |
| 52<-55 | OD | +0.000013 | +0.000002 | +0.000613 | +0.000100 | +0.000111 | +0.000102 |
| 52<-55 | DD | -0.000021 | -0.000025 | +0.000587 | +0.000074 | +0.000103 | +0.000075 |
| 52<-55 | DO | +0.000041 | +0.000036 | +0.000622 | +0.000108 | +0.000104 | +0.000136 |
| 54<-55 | OO | +0.000066 | +0.000044 | +0.000567 | +0.000118 | +0.000122 | +0.000144 |
| 54<-55 | OD | -0.000006 | -0.000016 | +0.000527 | +0.000077 | +0.000110 | +0.000084 |
| 54<-55 | DD | -0.000048 | -0.000049 | +0.000494 | +0.000044 | +0.000101 | +0.000051 |
| 54<-55 | DO | +0.000014 | +0.000010 | +0.000533 | +0.000084 | +0.000104 | +0.000110 |
| 57<-56 | OO | +0.000352 | +0.000288 | +0.002950 | +0.000208 | +0.000164 | +0.000388 |
| 57<-56 | OD | +0.000333 | +0.000271 | +0.002921 | +0.000180 | +0.000162 | +0.000371 |
| 57<-56 | DD | +0.000125 | +0.000031 | +0.002681 | -0.000061 | +0.000194 | +0.000131 |
| 57<-56 | DO | +0.000277 | +0.000193 | +0.002855 | +0.000113 | +0.000183 | +0.000293 |
| 58<-56 | OO | +0.000318 | +0.000204 | +0.004526 | +0.000319 | +0.000214 | +0.000304 |
| 58<-56 | OD | +0.000278 | +0.000188 | +0.004513 | +0.000306 | +0.000190 | +0.000288 |
| 58<-56 | DD | -0.000003 | -0.000070 | +0.004255 | +0.000047 | +0.000167 | +0.000030 |
| 58<-56 | DO | +0.000104 | +0.000037 | +0.004359 | +0.000151 | +0.000167 | +0.000137 |
| 60<-56 | OO | +0.000423 | +0.000354 | +0.001952 | +0.000270 | +0.000170 | +0.000454 |
| 60<-56 | OD | +0.000404 | +0.000331 | +0.001929 | +0.000247 | +0.000174 | +0.000431 |
| 60<-56 | DD | +0.000132 | +0.000074 | +0.001672 | -0.000010 | +0.000158 | +0.000174 |
| 60<-56 | DO | +0.000197 | +0.000144 | +0.001742 | +0.000060 | +0.000153 | +0.000244 |

Levels, % of the food eaten:

| Pair | Cell | aligned | north | east | south | west | average shift | mean signal | blind |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 51<-53 | OO | 0.372480 | 0.372318 | 0.372317 | 0.372317 | 0.372318 | 0.372317 | 0.372313 | 0.371768 |
| 51<-53 | OD | 0.372478 | 0.372332 | 0.372331 | 0.372331 | 0.372332 | 0.372332 | 0.372340 | 0.371768 |
| 51<-53 | DD | 0.372411 | 0.372319 | 0.372317 | 0.372317 | 0.372319 | 0.372318 | 0.372341 | 0.371768 |
| 51<-53 | DO | 0.372427 | 0.372278 | 0.372275 | 0.372275 | 0.372279 | 0.372277 | 0.372314 | 0.371768 |
| 52<-55 | OO | 0.329479 | 0.329304 | 0.329322 | 0.329315 | 0.329328 | 0.329317 | 0.329334 | 0.328750 |
| 52<-55 | OD | 0.329463 | 0.329342 | 0.329352 | 0.329350 | 0.329356 | 0.329350 | 0.329361 | 0.328750 |
| 52<-55 | DD | 0.329437 | 0.329358 | 0.329351 | 0.329367 | 0.329357 | 0.329358 | 0.329361 | 0.328750 |
| 52<-55 | DO | 0.329471 | 0.329333 | 0.329316 | 0.329346 | 0.329326 | 0.329330 | 0.329335 | 0.328750 |
| 54<-55 | OO | 0.253954 | 0.253778 | 0.253797 | 0.253790 | 0.253787 | 0.253788 | 0.253810 | 0.253286 |
| 54<-55 | OD | 0.253913 | 0.253814 | 0.253824 | 0.253822 | 0.253816 | 0.253819 | 0.253829 | 0.253286 |
| 54<-55 | DD | 0.253880 | 0.253825 | 0.253827 | 0.253829 | 0.253831 | 0.253828 | 0.253829 | 0.253286 |
| 54<-55 | DO | 0.253920 | 0.253802 | 0.253806 | 0.253805 | 0.253812 | 0.253806 | 0.253810 | 0.253286 |
| 57<-56 | OO | 0.697039 | 0.696551 | 0.696594 | 0.696568 | 0.696634 | 0.696587 | 0.696651 | 0.693989 |
| 57<-56 | OD | 0.697011 | 0.696540 | 0.696580 | 0.696562 | 0.696627 | 0.696577 | 0.696639 | 0.693989 |
| 57<-56 | DD | 0.696770 | 0.696518 | 0.696541 | 0.696492 | 0.696630 | 0.696545 | 0.696639 | 0.693989 |
| 57<-56 | DO | 0.696944 | 0.696544 | 0.696569 | 0.696514 | 0.696642 | 0.696567 | 0.696651 | 0.693989 |
| 58<-56 | OO | 0.760363 | 0.759872 | 0.760009 | 0.759950 | 0.759950 | 0.759945 | 0.760060 | 0.755737 |
| 58<-56 | OD | 0.760350 | 0.759948 | 0.759982 | 0.759998 | 0.759960 | 0.759972 | 0.760062 | 0.755737 |
| 58<-56 | DD | 0.760092 | 0.759985 | 0.759998 | 0.760022 | 0.759972 | 0.759994 | 0.760062 | 0.755737 |
| 58<-56 | DO | 0.760196 | 0.759952 | 0.760027 | 0.760010 | 0.759979 | 0.759992 | 0.760059 | 0.755737 |
| 60<-56 | OO | 0.605289 | 0.604784 | 0.604767 | 0.604783 | 0.604731 | 0.604766 | 0.604836 | 0.603237 |
| 60<-56 | OD | 0.605266 | 0.604778 | 0.604758 | 0.604774 | 0.604737 | 0.604762 | 0.604835 | 0.603237 |
| 60<-56 | DD | 0.605009 | 0.604797 | 0.604775 | 0.604777 | 0.604760 | 0.604777 | 0.604835 | 0.603237 |
| 60<-56 | DO | 0.605080 | 0.604801 | 0.604784 | 0.604787 | 0.604757 | 0.604782 | 0.604836 | 0.603237 |

Return to the recipient's total: own values OO - OD, donor values DO - DD, and own minus donor. pp.

| Pair | Quantity | Own values | Donor values | Own minus donor |
| --- | --- | ---: | ---: | ---: |
| 51<-53 | aligned | +0.000003 | +0.000016 | -0.000013 |
| 51<-53 | its mean signal | -0.000027 | -0.000027 | -0.000001 |
| 51<-53 | average shift | -0.000014 | -0.000041 | +0.000027 |
| 51<-53 | aligned - average shift | +0.000017 | +0.000057 | -0.000040 |
| 51<-53 | aligned - mean signal | +0.000030 | +0.000042 | -0.000012 |
| 51<-53 | aligned - blind | +0.000003 | +0.000016 | -0.000013 |
| 51<-53 | aligned - real map | +0.000003 | +0.000016 | -0.000013 |
| 51<-53 | average shift - mean signal | +0.000013 | -0.000015 | +0.000028 |
| 51<-53 | J | +0.000026 | +0.000042 | -0.000017 |
| 51<-53 | aligned - best shift | +0.000017 | +0.000056 | -0.000039 |
| 51<-53 | aligned - west shift | +0.000017 | +0.000056 | -0.000039 |
| 52<-55 | aligned | +0.000016 | +0.000035 | -0.000018 |
| 52<-55 | its mean signal | -0.000027 | -0.000027 | -0.000000 |
| 52<-55 | average shift | -0.000033 | -0.000028 | -0.000005 |
| 52<-55 | aligned - average shift | +0.000049 | +0.000062 | -0.000013 |
| 52<-55 | aligned - mean signal | +0.000043 | +0.000061 | -0.000018 |
| 52<-55 | aligned - blind | +0.000016 | +0.000035 | -0.000018 |
| 52<-55 | aligned - real map | +0.000016 | +0.000035 | -0.000018 |
| 52<-55 | average shift - mean signal | -0.000006 | -0.000001 | -0.000005 |
| 52<-55 | J | +0.000043 | +0.000061 | -0.000018 |
| 52<-55 | aligned - best shift | +0.000045 | +0.000055 | -0.000010 |
| 52<-55 | aligned - west shift | +0.000045 | +0.000065 | -0.000021 |
| 54<-55 | aligned | +0.000041 | +0.000040 | +0.000001 |
| 54<-55 | its mean signal | -0.000019 | -0.000019 | -0.000000 |
| 54<-55 | average shift | -0.000031 | -0.000022 | -0.000009 |
| 54<-55 | aligned - average shift | +0.000071 | +0.000062 | +0.000010 |
| 54<-55 | aligned - mean signal | +0.000060 | +0.000059 | +0.000001 |
| 54<-55 | aligned - blind | +0.000041 | +0.000040 | +0.000001 |
| 54<-55 | aligned - real map | +0.000041 | +0.000040 | +0.000001 |
| 54<-55 | average shift - mean signal | -0.000012 | -0.000003 | -0.000009 |
| 54<-55 | J | +0.000060 | +0.000059 | +0.000001 |
| 54<-55 | aligned - best shift | +0.000068 | +0.000058 | +0.000010 |
| 54<-55 | aligned - west shift | +0.000069 | +0.000058 | +0.000011 |
| 57<-56 | aligned | +0.000028 | +0.000174 | -0.000146 |
| 57<-56 | its mean signal | +0.000012 | +0.000012 | -0.000000 |
| 57<-56 | average shift | +0.000009 | +0.000022 | -0.000013 |
| 57<-56 | aligned - average shift | +0.000019 | +0.000152 | -0.000133 |
| 57<-56 | aligned - mean signal | +0.000017 | +0.000162 | -0.000146 |
| 57<-56 | aligned - blind | +0.000028 | +0.000174 | -0.000146 |
| 57<-56 | aligned - real map | +0.000028 | +0.000174 | -0.000146 |
| 57<-56 | average shift - mean signal | -0.000002 | +0.000010 | -0.000013 |
| 57<-56 | J | +0.000017 | +0.000162 | -0.000146 |
| 57<-56 | aligned - best shift | +0.000022 | +0.000161 | -0.000140 |
| 57<-56 | aligned - west shift | +0.000022 | +0.000161 | -0.000140 |
| 58<-56 | aligned | +0.000013 | +0.000104 | -0.000091 |
| 58<-56 | its mean signal | -0.000002 | -0.000003 | +0.000000 |
| 58<-56 | average shift | -0.000027 | -0.000003 | -0.000024 |
| 58<-56 | aligned - average shift | +0.000040 | +0.000107 | -0.000067 |
| 58<-56 | aligned - mean signal | +0.000015 | +0.000107 | -0.000091 |
| 58<-56 | aligned - blind | +0.000013 | +0.000104 | -0.000091 |
| 58<-56 | aligned - real map | +0.000013 | +0.000104 | -0.000091 |
| 58<-56 | average shift - mean signal | -0.000025 | +0.000000 | -0.000025 |
| 58<-56 | J | +0.000015 | +0.000107 | -0.000091 |
| 58<-56 | aligned - best shift | +0.000002 | +0.000099 | -0.000097 |
| 58<-56 | aligned - west shift | +0.000023 | +0.000098 | -0.000075 |
| 60<-56 | aligned | +0.000023 | +0.000070 | -0.000047 |
| 60<-56 | its mean signal | +0.000000 | +0.000000 | +0.000000 |
| 60<-56 | average shift | +0.000004 | +0.000005 | -0.000001 |
| 60<-56 | aligned - average shift | +0.000019 | +0.000066 | -0.000047 |
| 60<-56 | aligned - mean signal | +0.000023 | +0.000070 | -0.000047 |
| 60<-56 | aligned - blind | +0.000023 | +0.000070 | -0.000047 |
| 60<-56 | aligned - real map | +0.000023 | +0.000070 | -0.000047 |
| 60<-56 | average shift - mean signal | +0.000004 | +0.000005 | -0.000001 |
| 60<-56 | J | +0.000023 | +0.000070 | -0.000047 |
| 60<-56 | aligned - best shift | +0.000017 | +0.000066 | -0.000049 |
| 60<-56 | aligned - west shift | +0.000029 | +0.000073 | -0.000044 |

The same for packing and overlap:

| Pair | Part | Quantity | Own values | Donor values | Own minus donor |
| --- | --- | --- | ---: | ---: | ---: |
| 51<-53 | packing | aligned | +0.000212 | +0.000032 | +0.000181 |
| 51<-53 | packing | aligned - average shift | +0.000253 | +0.000132 | +0.000121 |
| 51<-53 | packing | aligned - mean signal | +0.000233 | +0.000050 | +0.000183 |
| 51<-53 | overlap | aligned | -0.000210 | -0.000016 | -0.000194 |
| 51<-53 | overlap | aligned - average shift | -0.000237 | -0.000075 | -0.000161 |
| 51<-53 | overlap | aligned - mean signal | -0.000203 | -0.000008 | -0.000195 |
| 52<-55 | packing | aligned | +0.000165 | +0.000047 | +0.000119 |
| 52<-55 | packing | aligned - average shift | +0.000233 | +0.000120 | +0.000113 |
| 52<-55 | packing | aligned - mean signal | +0.000197 | +0.000077 | +0.000120 |
| 52<-55 | overlap | aligned | -0.000149 | -0.000012 | -0.000137 |
| 52<-55 | overlap | aligned - average shift | -0.000184 | -0.000058 | -0.000126 |
| 52<-55 | overlap | aligned - mean signal | -0.000153 | -0.000016 | -0.000137 |
| 54<-55 | packing | aligned | +0.000167 | +0.000042 | +0.000125 |
| 54<-55 | packing | aligned - average shift | +0.000228 | +0.000105 | +0.000124 |
| 54<-55 | packing | aligned - mean signal | +0.000193 | +0.000068 | +0.000125 |
| 54<-55 | overlap | aligned | -0.000126 | -0.000002 | -0.000124 |
| 54<-55 | overlap | aligned - average shift | -0.000157 | -0.000043 | -0.000114 |
| 54<-55 | overlap | aligned - mean signal | -0.000133 | -0.000009 | -0.000124 |
| 57<-56 | packing | aligned | -0.000260 | -0.000166 | -0.000094 |
| 57<-56 | packing | aligned - average shift | -0.000105 | -0.000025 | -0.000080 |
| 57<-56 | packing | aligned - mean signal | -0.000097 | -0.000004 | -0.000093 |
| 57<-56 | overlap | aligned | +0.000288 | +0.000340 | -0.000052 |
| 57<-56 | overlap | aligned - average shift | +0.000124 | +0.000177 | -0.000053 |
| 57<-56 | overlap | aligned - mean signal | +0.000113 | +0.000166 | -0.000052 |
| 58<-56 | packing | aligned | -0.000173 | -0.000095 | -0.000078 |
| 58<-56 | packing | aligned - average shift | -0.000034 | +0.000021 | -0.000055 |
| 58<-56 | packing | aligned - mean signal | -0.000054 | +0.000025 | -0.000079 |
| 58<-56 | overlap | aligned | +0.000186 | +0.000199 | -0.000013 |
| 58<-56 | overlap | aligned - average shift | +0.000074 | +0.000086 | -0.000012 |
| 58<-56 | overlap | aligned - mean signal | +0.000069 | +0.000082 | -0.000013 |
| 60<-56 | packing | aligned | -0.000152 | -0.000115 | -0.000037 |
| 60<-56 | packing | aligned - average shift | -0.000061 | -0.000022 | -0.000039 |
| 60<-56 | packing | aligned - mean signal | -0.000046 | -0.000009 | -0.000037 |
| 60<-56 | overlap | aligned | +0.000175 | +0.000186 | -0.000010 |
| 60<-56 | overlap | aligned - average shift | +0.000079 | +0.000087 | -0.000008 |
| 60<-56 | overlap | aligned - mean signal | +0.000069 | +0.000079 | -0.000010 |

### Losses elsewhere

| Sensing-on pairs | Lost or gained | Of | Which |
| --- | --- | ---: | --- |
| **The six fixed pairs** | 1 lost | 6 | 54<-55 |
| - three reversal pairs | 1 lost | 3 | 54<-55 |
| - three pulse pairs, donor 56 | 0 lost | 3 | none |
| **The other pairs that passed OO** | 2 lost | 46 | 52<-53, 54<-53 |
| - the six recipients with their other donors | 2 lost | 18 | 52<-53, 54<-53 |
| - DD and DO both passed | 0 lost | 41 | none |
| - DD and DO both failed | 2 lost | 5 | 52<-53, 54<-53 |
| - 59 with donor 56 | 0 lost | 1 | none |
| - recipient 56, all donors | 0 lost | 4 | none |
| Pairs that failed OO (53, 55) | 0 gained | 8 | none |

### All pairs, OO to OD

| Pairs | Of | OO passed | OD passes | Still passing | Lost | Gained | Still failing |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Y, all | 60 | 52 | 49 | 49 | 3 | 0 | 8 |
| Y, reversal | 20 | 12 | 9 | 9 | 3 | 0 | 8 |
| Y, pulse | 20 | 20 | 20 | 20 | 0 | 0 | 0 |
| Y, density | 20 | 20 | 20 | 20 | 0 | 0 | 0 |
| X, all | 60 | 0 | 0 | 0 | 0 | 0 | 60 |
| X, reversal | 20 | 0 | 0 | 0 | 0 | 0 | 20 |
| X, pulse | 20 | 0 | 0 | 0 | 0 | 0 | 20 |
| X, density | 20 | 0 | 0 | 0 | 0 | 0 | 20 |
| Y, recipient 51 | 4 | 4 | 4 | 4 | 0 | 0 | 0 |
| Y, recipient 52 | 4 | 4 | 3 | 3 | 1 | 0 | 0 |
| Y, recipient 53 | 4 | 0 | 0 | 0 | 0 | 0 | 4 |
| Y, recipient 54 | 4 | 4 | 2 | 2 | 2 | 0 | 0 |
| Y, recipient 55 | 4 | 0 | 0 | 0 | 0 | 0 | 4 |
| Y, recipient 56 | 4 | 4 | 4 | 4 | 0 | 0 | 0 |
| Y, recipient 57 | 4 | 4 | 4 | 4 | 0 | 0 | 0 |
| Y, recipient 58 | 4 | 4 | 4 | 4 | 0 | 0 | 0 |
| Y, recipient 59 | 4 | 4 | 4 | 4 | 0 | 0 | 0 |
| Y, recipient 60 | 4 | 4 | 4 | 4 | 0 | 0 | 0 |
| Y, recipient 61 | 4 | 4 | 4 | 4 | 0 | 0 | 0 |
| Y, recipient 62 | 4 | 4 | 4 | 4 | 0 | 0 | 0 |
| Y, recipient 63 | 4 | 4 | 4 | 4 | 0 | 0 | 0 |
| Y, recipient 64 | 4 | 4 | 4 | 4 | 0 | 0 | 0 |
| Y, recipient 65 | 4 | 4 | 4 | 4 | 0 | 0 | 0 |
| Y, total from 51 | 4 | 2 | 2 | 2 | 0 | 0 | 2 |
| Y, total from 52 | 4 | 2 | 2 | 2 | 0 | 0 | 2 |
| Y, total from 53 | 4 | 3 | 1 | 1 | 2 | 0 | 1 |
| Y, total from 54 | 4 | 2 | 2 | 2 | 0 | 0 | 2 |
| Y, total from 55 | 4 | 3 | 2 | 2 | 1 | 0 | 1 |
| Y, total from 56 | 4 | 4 | 4 | 4 | 0 | 0 | 0 |
| Y, total from 57 | 4 | 4 | 4 | 4 | 0 | 0 | 0 |
| Y, total from 58 | 4 | 4 | 4 | 4 | 0 | 0 | 0 |
| Y, total from 59 | 4 | 4 | 4 | 4 | 0 | 0 | 0 |
| Y, total from 60 | 4 | 4 | 4 | 4 | 0 | 0 | 0 |
| Y, total from 61 | 4 | 4 | 4 | 4 | 0 | 0 | 0 |
| Y, total from 62 | 4 | 4 | 4 | 4 | 0 | 0 | 0 |
| Y, total from 63 | 4 | 4 | 4 | 4 | 0 | 0 | 0 |
| Y, total from 64 | 4 | 4 | 4 | 4 | 0 | 0 | 0 |
| Y, total from 65 | 4 | 4 | 4 | 4 | 0 | 0 | 0 |

| State | Outcome in the four cells | Pairs | Which |
| --- | --- | ---: | --- |
| Y | OO:fail OD:fail DD:fail DO:fail | 8 | 53<-51, 53<-52, 53<-54, 53<-55, 55<-51, 55<-52, 55<-53, 55<-54 |
| Y | OO:pass OD:fail DD:fail DO:fail | 2 | 52<-53, 54<-53 |
| Y | OO:pass OD:fail DD:fail DO:pass | 1 | 54<-55 |
| Y | OO:pass OD:pass DD:fail DO:fail | 3 | 51<-54, 52<-54, 59<-56 |
| Y | OO:pass OD:pass DD:fail DO:pass | 5 | 51<-53, 52<-55, 57<-56, 58<-56, 60<-56 |
| Y | OO:pass OD:pass DD:pass DO:pass | 41 | see below |
| X | OO:fail OD:fail DD:fail DO:fail | 60 | see below |

Recipients by number of passing donors, total (reversal/pulse/density):

| State | Donors | OO | OD | DD | DO |
| --- | --- | --- | --- | --- | --- |
| Y | at least 1 | 13/15 (3/5/5) | 13/15 (3/5/5) | 13/15 (3/5/5) | 13/15 (3/5/5) |
| Y | at least 3 | 13/15 (3/5/5) | 12/15 (2/5/5) | 10/15 (0/5/5) | 12/15 (2/5/5) |
| Y | all 4 | 13/15 (3/5/5) | 11/15 (1/5/5) | 6/15 (0/1/5) | 9/15 (0/4/5) |
| X | at least 1 | 0/15 (0/0/0) | 0/15 (0/0/0) | 0/15 (0/0/0) | 0/15 (0/0/0) |
| X | at least 3 | 0/15 (0/0/0) | 0/15 (0/0/0) | 0/15 (0/0/0) | 0/15 (0/0/0) |
| X | all 4 | 0/15 (0/0/0) | 0/15 (0/0/0) | 0/15 (0/0/0) | 0/15 (0/0/0) |

| Recipient | Y: passing donors OO / OD / DD / DO | Y: OD passes with | Y: J, OD donor mean, pp | X: passing OO / OD / DD / DO | X: J, OD donor mean, pp |
| ---: | --- | --- | ---: | --- | ---: |
| 51 | 4 / 4 / 2 / 3 | 52, 53, 54, 55 | +0.000151 | 0 / 0 / 0 / 0 | -0.020922 |
| 52 | 4 / 3 / 1 / 2 | 51, 54, 55 | +0.000122 | 0 / 0 / 0 / 0 | -0.020559 |
| 53 | 0 / 0 / 0 / 0 | none | -0.000317 | 0 / 0 / 0 / 0 | -0.017518 |
| 54 | 4 / 2 / 2 / 3 | 51, 52 | +0.000110 | 0 / 0 / 0 / 0 | -0.014216 |
| 55 | 0 / 0 / 0 / 0 | none | -0.000197 | 0 / 0 / 0 / 0 | -0.018680 |
| 56 | 4 / 4 / 4 / 4 | 57, 58, 59, 60 | +0.000317 | 0 / 0 / 0 / 0 | -0.012732 |
| 57 | 4 / 4 / 3 / 4 | 56, 58, 59, 60 | +0.000381 | 0 / 0 / 0 / 0 | -0.021093 |
| 58 | 4 / 4 / 3 / 4 | 56, 57, 59, 60 | +0.000299 | 0 / 0 / 0 / 0 | -0.012707 |
| 59 | 4 / 4 / 3 / 3 | 56, 57, 58, 60 | +0.000383 | 0 / 0 / 0 / 0 | -0.019179 |
| 60 | 4 / 4 / 3 / 4 | 56, 57, 58, 59 | +0.000450 | 0 / 0 / 0 / 0 | -0.020710 |
| 61 | 4 / 4 / 4 / 4 | 62, 63, 64, 65 | +0.000316 | 0 / 0 / 0 / 0 | -0.019702 |
| 62 | 4 / 4 / 4 / 4 | 61, 63, 64, 65 | +0.000346 | 0 / 0 / 0 / 0 | -0.020726 |
| 63 | 4 / 4 / 4 / 4 | 61, 62, 64, 65 | +0.000484 | 0 / 0 / 0 / 0 | -0.021229 |
| 64 | 4 / 4 / 4 / 4 | 61, 62, 63, 65 | +0.000465 | 0 / 0 / 0 / 0 | -0.020763 |
| 65 | 4 / 4 / 4 / 4 | 61, 62, 63, 64 | +0.000414 | 0 / 0 / 0 / 0 | -0.008938 |

### Every pair, Y

Failed inequalities in each cell; J in pp.

| Recipient | Donor | Donor total / own | OO | OD | DD | DO | OO to OD | J OO | J OD | J DD | J DO |
| ---: | ---: | ---: | --- | --- | --- | --- | --- | ---: | ---: | ---: | ---: |
| 51 | 52 | 1.015496 | pass | pass | pass | pass | still passing | +0.000163 | +0.000161 | +0.000104 | +0.000107 |
| 51 | 53 | 0.758756 | pass | pass | fail: average shift, mean | pass | still passing | +0.000163 | +0.000137 | +0.000070 | +0.000112 |
| 51 | 54 | 1.028367 | pass | pass | fail: average shift, mean, real | fail: average shift, mean, real | still passing | +0.000163 | +0.000160 | -0.000008 | +0.000000 |
| 51 | 55 | 0.793550 | pass | pass | pass | pass | still passing | +0.000163 | +0.000145 | +0.000126 | +0.000194 |
| 52 | 51 | 0.984741 | pass | pass | pass | pass | still passing | +0.000145 | +0.000143 | +0.000203 | +0.000206 |
| 52 | 53 | 0.747178 | pass | fail: mean | fail: average shift, mean | fail: average shift, mean | lost | +0.000145 | +0.000095 | +0.000030 | +0.000064 |
| 52 | 54 | 1.012675 | pass | pass | fail: average shift, mean | fail: average shift, mean | still passing | +0.000145 | +0.000146 | +0.000032 | +0.000034 |
| 52 | 55 | 0.781441 | pass | pass | fail: average shift, mean | pass | still passing | +0.000145 | +0.000102 | +0.000075 | +0.000136 |
| 53 | 51 | 1.317947 | fail: mean, real | fail: mean, real | fail: mean, real | fail: mean, real | still failing | -0.000219 | -0.000337 | -0.000069 | +0.000037 |
| 53 | 52 | 1.338370 | fail: mean, real | fail: mean, real | fail: mean, real | fail: mean, real | still failing | -0.000219 | -0.000344 | -0.000044 | +0.000035 |
| 53 | 54 | 1.355334 | fail: mean, real | fail: mean, real | fail: mean, real | fail: mean, real | still failing | -0.000219 | -0.000350 | -0.000000 | +0.000037 |
| 53 | 55 | 1.045857 | fail: mean, real | fail: mean, real | fail: mean, real | fail: mean, real | still failing | -0.000219 | -0.000236 | -0.000260 | -0.000241 |
| 54 | 51 | 0.972415 | pass | pass | pass | pass | still passing | +0.000144 | +0.000137 | +0.000262 | +0.000279 |
| 54 | 52 | 0.987483 | pass | pass | pass | pass | still passing | +0.000144 | +0.000141 | +0.000236 | +0.000242 |
| 54 | 53 | 0.737826 | pass | fail: average shift, mean | fail: average shift, mean | fail: average shift, mean | lost | +0.000144 | +0.000076 | +0.000022 | +0.000059 |
| 54 | 55 | 0.771660 | pass | fail: average shift, mean | fail: average shift, mean | pass | lost | +0.000144 | +0.000084 | +0.000051 | +0.000110 |
| 55 | 51 | 1.260160 | fail: mean, real | fail: mean, real | fail: mean, real | fail: average shift, mean, real | still failing | -0.000155 | -0.000230 | -0.000222 | -0.000212 |
| 55 | 52 | 1.279687 | fail: mean, real | fail: mean, real | fail: mean, real | fail: average shift, mean, real | still failing | -0.000155 | -0.000227 | -0.000200 | -0.000181 |
| 55 | 53 | 0.956154 | fail: mean, real | fail: mean, real | fail: mean, real | fail: mean, real | still failing | -0.000155 | -0.000110 | -0.000063 | -0.000104 |
| 55 | 54 | 1.295908 | fail: mean, real | fail: mean, real | fail: average shift, mean, real | fail: average shift, mean, real | still failing | -0.000155 | -0.000224 | -0.000226 | -0.000183 |
| 56 | 57 | 0.812926 | pass | pass | pass | pass | still passing | +0.000304 | +0.000314 | +0.000348 | +0.000467 |
| 56 | 58 | 0.837665 | pass | pass | pass | pass | still passing | +0.000304 | +0.000317 | +0.000422 | +0.000534 |
| 56 | 59 | 0.854445 | pass | pass | pass | pass | still passing | +0.000304 | +0.000319 | +0.000465 | +0.000560 |
| 56 | 60 | 0.885061 | pass | pass | pass | pass | still passing | +0.000304 | +0.000319 | +0.000518 | +0.000574 |
| 57 | 56 | 1.230125 | pass | pass | fail: real | pass | still passing | +0.000388 | +0.000371 | +0.000131 | +0.000293 |
| 57 | 58 | 1.030433 | pass | pass | pass | pass | still passing | +0.000388 | +0.000386 | +0.000565 | +0.000563 |
| 57 | 59 | 1.051074 | pass | pass | pass | pass | still passing | +0.000388 | +0.000385 | +0.000507 | +0.000506 |
| 57 | 60 | 1.088735 | pass | pass | pass | pass | still passing | +0.000388 | +0.000381 | +0.000418 | +0.000446 |
| 58 | 56 | 1.193794 | pass | pass | fail: average shift, mean | pass | still passing | +0.000304 | +0.000288 | +0.000030 | +0.000137 |
| 58 | 57 | 0.970466 | pass | pass | pass | pass | still passing | +0.000304 | +0.000304 | +0.000191 | +0.000189 |
| 58 | 59 | 1.020031 | pass | pass | pass | pass | still passing | +0.000304 | +0.000303 | +0.000267 | +0.000269 |
| 58 | 60 | 1.056580 | pass | pass | pass | pass | still passing | +0.000304 | +0.000301 | +0.000193 | +0.000212 |
| 59 | 56 | 1.170351 | pass | pass | fail: real | fail: real | still passing | +0.000372 | +0.000447 | +0.000151 | +0.000162 |
| 59 | 57 | 0.951408 | pass | pass | pass | pass | still passing | +0.000372 | +0.000333 | +0.000284 | +0.000309 |
| 59 | 58 | 0.980362 | pass | pass | pass | pass | still passing | +0.000372 | +0.000358 | +0.000415 | +0.000434 |
| 59 | 60 | 1.035831 | pass | pass | pass | pass | still passing | +0.000372 | +0.000394 | +0.000342 | +0.000326 |
| 60 | 56 | 1.129866 | pass | pass | fail: real | pass | still passing | +0.000454 | +0.000431 | +0.000174 | +0.000244 |
| 60 | 57 | 0.918497 | pass | pass | pass | pass | still passing | +0.000454 | +0.000457 | +0.000403 | +0.000413 |
| 60 | 58 | 0.946450 | pass | pass | pass | pass | still passing | +0.000454 | +0.000457 | +0.000579 | +0.000592 |
| 60 | 59 | 0.965408 | pass | pass | pass | pass | still passing | +0.000454 | +0.000456 | +0.000514 | +0.000518 |
| 61 | 62 | 1.098915 | pass | pass | pass | pass | still passing | +0.000334 | +0.000289 | +0.000460 | +0.000504 |
| 61 | 63 | 1.043665 | pass | pass | pass | pass | still passing | +0.000334 | +0.000317 | +0.000484 | +0.000497 |
| 61 | 64 | 1.015213 | pass | pass | pass | pass | still passing | +0.000334 | +0.000329 | +0.000365 | +0.000370 |
| 61 | 65 | 1.019076 | pass | pass | pass | pass | still passing | +0.000334 | +0.000327 | +0.000487 | +0.000493 |
| 62 | 61 | 0.909989 | pass | pass | pass | pass | still passing | +0.000387 | +0.000333 | +0.000225 | +0.000252 |
| 62 | 63 | 0.949723 | pass | pass | pass | pass | still passing | +0.000387 | +0.000360 | +0.000383 | +0.000412 |
| 62 | 64 | 0.923833 | pass | pass | pass | pass | still passing | +0.000387 | +0.000343 | +0.000265 | +0.000295 |
| 62 | 65 | 0.927348 | pass | pass | pass | pass | still passing | +0.000387 | +0.000346 | +0.000391 | +0.000439 |
| 63 | 61 | 0.958162 | pass | pass | pass | pass | still passing | +0.000487 | +0.000477 | +0.000320 | +0.000320 |
| 63 | 62 | 1.052938 | pass | pass | pass | pass | still passing | +0.000487 | +0.000497 | +0.000475 | +0.000473 |
| 63 | 64 | 0.972739 | pass | pass | pass | pass | still passing | +0.000487 | +0.000481 | +0.000352 | +0.000354 |
| 63 | 65 | 0.976440 | pass | pass | pass | pass | still passing | +0.000487 | +0.000482 | +0.000504 | +0.000509 |
| 64 | 61 | 0.985015 | pass | pass | pass | pass | still passing | +0.000480 | +0.000488 | +0.000460 | +0.000452 |
| 64 | 62 | 1.082447 | pass | pass | pass | pass | still passing | +0.000480 | +0.000429 | +0.000590 | +0.000658 |
| 64 | 63 | 1.028025 | pass | pass | pass | pass | still passing | +0.000480 | +0.000465 | +0.000643 | +0.000657 |
| 64 | 65 | 1.003805 | pass | pass | pass | pass | still passing | +0.000480 | +0.000478 | +0.000666 | +0.000668 |
| 65 | 61 | 0.981281 | pass | pass | pass | pass | still passing | +0.000424 | +0.000432 | +0.000222 | +0.000214 |
| 65 | 62 | 1.078344 | pass | pass | pass | pass | still passing | +0.000424 | +0.000386 | +0.000350 | +0.000393 |
| 65 | 63 | 1.024129 | pass | pass | pass | pass | still passing | +0.000424 | +0.000413 | +0.000423 | +0.000432 |
| 65 | 64 | 0.996210 | pass | pass | pass | pass | still passing | +0.000424 | +0.000426 | +0.000296 | +0.000295 |

OD contrasts for every pair, Y, pp (H is aligned):

| Recipient | Donor | H, % eaten | H - avg shift | H - mean | H - blind | H - real | avg shift - mean | H - best shift | H - north | H - east | H - south | H - west |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 51 | 52 | 0.372478 | +0.000161 | +0.000167 | +0.000709 | +0.000020 | +0.000006 | +0.000161 | +0.000161 | +0.000162 | +0.000162 | +0.000161 |
| 51 | 53 | 0.372478 | +0.000146 | +0.000137 | +0.000710 | +0.000020 | -0.000009 | +0.000146 | +0.000146 | +0.000147 | +0.000147 | +0.000146 |
| 51 | 54 | 0.372475 | +0.000160 | +0.000166 | +0.000707 | +0.000017 | +0.000006 | +0.000159 | +0.000159 | +0.000160 | +0.000160 | +0.000159 |
| 51 | 55 | 0.372482 | +0.000152 | +0.000145 | +0.000714 | +0.000024 | -0.000007 | +0.000151 | +0.000151 | +0.000152 | +0.000152 | +0.000151 |
| 52 | 51 | 0.329479 | +0.000160 | +0.000143 | +0.000730 | +0.000017 | -0.000016 | +0.000149 | +0.000173 | +0.000155 | +0.000162 | +0.000149 |
| 52 | 53 | 0.329459 | +0.000105 | +0.000095 | +0.000710 | -0.000004 | -0.000011 | +0.000100 | +0.000112 | +0.000103 | +0.000106 | +0.000100 |
| 52 | 54 | 0.329479 | +0.000164 | +0.000146 | +0.000729 | +0.000016 | -0.000017 | +0.000153 | +0.000178 | +0.000159 | +0.000167 | +0.000153 |
| 52 | 55 | 0.329463 | +0.000113 | +0.000102 | +0.000713 | -0.000000 | -0.000011 | +0.000107 | +0.000120 | +0.000110 | +0.000113 | +0.000107 |
| 53 | 51 | 0.647188 | +0.000296 | -0.000337 | +0.002214 | -0.000576 | -0.000633 | +0.000194 | +0.000194 | +0.000405 | +0.000241 | +0.000343 |
| 53 | 52 | 0.647180 | +0.000304 | -0.000344 | +0.002206 | -0.000585 | -0.000649 | +0.000200 | +0.000200 | +0.000417 | +0.000247 | +0.000354 |
| 53 | 54 | 0.647173 | +0.000312 | -0.000350 | +0.002199 | -0.000591 | -0.000662 | +0.000204 | +0.000204 | +0.000427 | +0.000252 | +0.000362 |
| 53 | 55 | 0.647279 | +0.000184 | -0.000236 | +0.002305 | -0.000485 | -0.000420 | +0.000122 | +0.000122 | +0.000250 | +0.000157 | +0.000205 |
| 54 | 51 | 0.253950 | +0.000157 | +0.000137 | +0.000664 | +0.000014 | -0.000020 | +0.000149 | +0.000166 | +0.000149 | +0.000155 | +0.000158 |
| 54 | 52 | 0.253952 | +0.000162 | +0.000141 | +0.000666 | +0.000016 | -0.000021 | +0.000154 | +0.000171 | +0.000154 | +0.000160 | +0.000163 |
| 54 | 53 | 0.253907 | +0.000085 | +0.000076 | +0.000621 | -0.000029 | -0.000009 | +0.000081 | +0.000089 | +0.000081 | +0.000082 | +0.000088 |
| 54 | 55 | 0.253913 | +0.000094 | +0.000084 | +0.000627 | -0.000023 | -0.000010 | +0.000089 | +0.000099 | +0.000089 | +0.000092 | +0.000097 |
| 55 | 51 | 0.542081 | +0.000295 | -0.000230 | +0.002323 | -0.000306 | -0.000525 | +0.000185 | +0.000185 | +0.000374 | +0.000196 | +0.000425 |
| 55 | 52 | 0.542072 | +0.000304 | -0.000227 | +0.002313 | -0.000315 | -0.000530 | +0.000191 | +0.000191 | +0.000385 | +0.000202 | +0.000437 |
| 55 | 53 | 0.542234 | +0.000186 | -0.000110 | +0.002475 | -0.000153 | -0.000296 | +0.000096 | +0.000096 | +0.000259 | +0.000106 | +0.000284 |
| 55 | 54 | 0.542064 | +0.000311 | -0.000224 | +0.002306 | -0.000323 | -0.000535 | +0.000195 | +0.000195 | +0.000394 | +0.000206 | +0.000447 |
| 56 | 57 | 0.350987 | +0.000549 | +0.000464 | +0.000314 | +0.000133 | -0.000085 | +0.000536 | +0.000564 | +0.000542 | +0.000554 | +0.000536 |
| 56 | 58 | 0.350990 | +0.000547 | +0.000460 | +0.000317 | +0.000137 | -0.000087 | +0.000534 | +0.000563 | +0.000540 | +0.000553 | +0.000534 |
| 56 | 59 | 0.350991 | +0.000545 | +0.000456 | +0.000319 | +0.000138 | -0.000089 | +0.000532 | +0.000561 | +0.000538 | +0.000551 | +0.000532 |
| 56 | 60 | 0.350991 | +0.000540 | +0.000447 | +0.000319 | +0.000138 | -0.000092 | +0.000526 | +0.000555 | +0.000532 | +0.000546 | +0.000526 |
| 57 | 56 | 0.697011 | +0.000433 | +0.000371 | +0.003021 | +0.000080 | -0.000062 | +0.000383 | +0.000471 | +0.000430 | +0.000449 | +0.000383 |
| 57 | 58 | 0.697047 | +0.000450 | +0.000386 | +0.003058 | +0.000116 | -0.000064 | +0.000401 | +0.000485 | +0.000444 | +0.000469 | +0.000401 |
| 57 | 59 | 0.697050 | +0.000448 | +0.000385 | +0.003061 | +0.000120 | -0.000063 | +0.000399 | +0.000484 | +0.000443 | +0.000467 | +0.000399 |
| 57 | 60 | 0.697051 | +0.000445 | +0.000381 | +0.003062 | +0.000121 | -0.000064 | +0.000395 | +0.000481 | +0.000441 | +0.000464 | +0.000395 |
| 58 | 56 | 0.760350 | +0.000378 | +0.000288 | +0.004613 | +0.000206 | -0.000090 | +0.000352 | +0.000402 | +0.000368 | +0.000352 | +0.000390 |
| 58 | 57 | 0.760346 | +0.000423 | +0.000304 | +0.004609 | +0.000201 | -0.000118 | +0.000352 | +0.000503 | +0.000352 | +0.000424 | +0.000412 |
| 58 | 59 | 0.760372 | +0.000415 | +0.000303 | +0.004635 | +0.000227 | -0.000112 | +0.000356 | +0.000483 | +0.000356 | +0.000407 | +0.000413 |
| 58 | 60 | 0.760380 | +0.000409 | +0.000301 | +0.004643 | +0.000235 | -0.000108 | +0.000359 | +0.000467 | +0.000359 | +0.000397 | +0.000413 |
| 59 | 56 | 0.603635 | +0.000476 | +0.000447 | +0.003331 | +0.000093 | -0.000029 | +0.000420 | +0.000513 | +0.000520 | +0.000420 | +0.000451 |
| 59 | 57 | 0.603596 | +0.000398 | +0.000333 | +0.003292 | +0.000054 | -0.000065 | +0.000378 | +0.000444 | +0.000387 | +0.000381 | +0.000378 |
| 59 | 58 | 0.603617 | +0.000416 | +0.000358 | +0.003313 | +0.000075 | -0.000059 | +0.000391 | +0.000463 | +0.000413 | +0.000391 | +0.000398 |
| 59 | 60 | 0.603641 | +0.000441 | +0.000394 | +0.003337 | +0.000099 | -0.000048 | +0.000402 | +0.000487 | +0.000452 | +0.000402 | +0.000424 |
| 60 | 56 | 0.605266 | +0.000504 | +0.000431 | +0.002029 | +0.000147 | -0.000074 | +0.000488 | +0.000488 | +0.000508 | +0.000492 | +0.000529 |
| 60 | 57 | 0.605273 | +0.000525 | +0.000457 | +0.002036 | +0.000154 | -0.000069 | +0.000505 | +0.000508 | +0.000522 | +0.000505 | +0.000565 |
| 60 | 58 | 0.605282 | +0.000526 | +0.000457 | +0.002045 | +0.000163 | -0.000069 | +0.000507 | +0.000508 | +0.000524 | +0.000507 | +0.000565 |
| 60 | 59 | 0.605286 | +0.000525 | +0.000456 | +0.002049 | +0.000167 | -0.000069 | +0.000507 | +0.000508 | +0.000524 | +0.000507 | +0.000563 |
| 61 | 62 | 0.748227 | +0.000366 | +0.000289 | +0.001258 | +0.000095 | -0.000077 | +0.000357 | +0.000370 | +0.000373 | +0.000365 | +0.000357 |
| 61 | 63 | 0.748235 | +0.000389 | +0.000317 | +0.001265 | +0.000102 | -0.000072 | +0.000382 | +0.000390 | +0.000396 | +0.000386 | +0.000382 |
| 61 | 64 | 0.748235 | +0.000397 | +0.000329 | +0.001266 | +0.000103 | -0.000069 | +0.000392 | +0.000398 | +0.000405 | +0.000395 | +0.000392 |
| 61 | 65 | 0.748235 | +0.000396 | +0.000327 | +0.001266 | +0.000103 | -0.000069 | +0.000391 | +0.000397 | +0.000404 | +0.000394 | +0.000391 |
| 62 | 61 | 0.571370 | +0.000465 | +0.000333 | +0.003335 | +0.000164 | -0.000131 | +0.000360 | +0.000360 | +0.000503 | +0.000485 | +0.000510 |
| 62 | 63 | 0.571402 | +0.000477 | +0.000360 | +0.003368 | +0.000197 | -0.000117 | +0.000383 | +0.000383 | +0.000513 | +0.000495 | +0.000518 |
| 62 | 64 | 0.571383 | +0.000470 | +0.000343 | +0.003348 | +0.000177 | -0.000127 | +0.000369 | +0.000369 | +0.000507 | +0.000489 | +0.000514 |
| 62 | 65 | 0.571386 | +0.000471 | +0.000346 | +0.003351 | +0.000180 | -0.000126 | +0.000371 | +0.000371 | +0.000508 | +0.000490 | +0.000515 |
| 63 | 61 | 0.699179 | +0.000566 | +0.000477 | +0.002519 | +0.000161 | -0.000089 | +0.000451 | +0.000653 | +0.000471 | +0.000690 | +0.000451 |
| 63 | 62 | 0.699222 | +0.000583 | +0.000497 | +0.002561 | +0.000204 | -0.000086 | +0.000462 | +0.000672 | +0.000484 | +0.000715 | +0.000462 |
| 63 | 64 | 0.699189 | +0.000570 | +0.000481 | +0.002529 | +0.000171 | -0.000089 | +0.000454 | +0.000657 | +0.000474 | +0.000696 | +0.000454 |
| 63 | 65 | 0.699191 | +0.000571 | +0.000482 | +0.002531 | +0.000173 | -0.000089 | +0.000455 | +0.000658 | +0.000475 | +0.000697 | +0.000455 |
| 64 | 61 | 0.736790 | +0.000508 | +0.000488 | +0.001512 | +0.000139 | -0.000019 | +0.000488 | +0.000516 | +0.000488 | +0.000530 | +0.000498 |
| 64 | 62 | 0.736800 | +0.000459 | +0.000429 | +0.001521 | +0.000149 | -0.000030 | +0.000439 | +0.000466 | +0.000439 | +0.000481 | +0.000449 |
| 64 | 63 | 0.736798 | +0.000489 | +0.000465 | +0.001520 | +0.000147 | -0.000024 | +0.000469 | +0.000497 | +0.000469 | +0.000511 | +0.000479 |
| 64 | 65 | 0.736794 | +0.000500 | +0.000478 | +0.001516 | +0.000143 | -0.000022 | +0.000480 | +0.000508 | +0.000480 | +0.000522 | +0.000490 |
| 65 | 61 | 0.832848 | +0.000516 | +0.000432 | +0.000998 | +0.000149 | -0.000084 | +0.000466 | +0.000482 | +0.000559 | +0.000466 | +0.000557 |
| 65 | 62 | 0.832886 | +0.000484 | +0.000386 | +0.001036 | +0.000187 | -0.000098 | +0.000429 | +0.000451 | +0.000528 | +0.000429 | +0.000526 |
| 65 | 63 | 0.832866 | +0.000502 | +0.000413 | +0.001016 | +0.000167 | -0.000090 | +0.000450 | +0.000469 | +0.000546 | +0.000450 | +0.000544 |
| 65 | 64 | 0.832854 | +0.000511 | +0.000426 | +0.001004 | +0.000155 | -0.000086 | +0.000460 | +0.000477 | +0.000555 | +0.000460 | +0.000553 |

Return to the recipient's total, Y, own values (OO - OD) / donor values (DO - DD), pp:

| Recipient | Donor | aligned | mean signal | aligned - average shift | aligned - mean signal | J | J, own minus donor |
| ---: | ---: | --- | --- | --- | --- | --- | ---: |
| 51 | 52 | +0.000003 / +0.000003 | +0.000002 / +0.000002 | +0.000002 / +0.000002 | +0.000001 / +0.000001 | +0.000002 / +0.000002 | -0.000001 |
| 51 | 53 | +0.000003 / +0.000016 | -0.000027 / -0.000027 | +0.000017 / +0.000057 | +0.000030 / +0.000042 | +0.000026 / +0.000042 | -0.000017 |
| 51 | 54 | +0.000006 / +0.000011 | +0.000004 / +0.000004 | +0.000004 / +0.000008 | +0.000002 / +0.000007 | +0.000004 / +0.000008 | -0.000005 |
| 51 | 55 | -0.000001 / +0.000044 | -0.000024 / -0.000024 | +0.000011 / +0.000090 | +0.000023 / +0.000068 | +0.000018 / +0.000068 | -0.000050 |
| 52 | 51 | -0.000000 / +0.000001 | -0.000002 / -0.000002 | +0.000002 / +0.000004 | +0.000002 / +0.000003 | +0.000002 / +0.000003 | -0.000001 |
| 52 | 53 | +0.000020 / +0.000005 | -0.000030 / -0.000030 | +0.000057 / +0.000034 | +0.000050 / +0.000035 | +0.000050 / +0.000034 | +0.000016 |
| 52 | 54 | +0.000000 / +0.000003 | +0.000002 / +0.000002 | -0.000002 / +0.000001 | -0.000001 / +0.000001 | -0.000001 / +0.000001 | -0.000003 |
| 52 | 55 | +0.000016 / +0.000035 | -0.000027 / -0.000027 | +0.000049 / +0.000062 | +0.000043 / +0.000061 | +0.000043 / +0.000061 | -0.000018 |
| 53 | 51 | +0.000100 / +0.000088 | -0.000018 / -0.000018 | -0.000131 / -0.000151 | +0.000118 / +0.000106 | +0.000118 / +0.000106 | +0.000012 |
| 53 | 52 | +0.000108 / +0.000062 | -0.000017 / -0.000017 | -0.000139 / -0.000188 | +0.000125 / +0.000079 | +0.000125 / +0.000079 | +0.000046 |
| 53 | 54 | +0.000115 / +0.000021 | -0.000016 / -0.000016 | -0.000146 / -0.000185 | +0.000131 / +0.000038 | +0.000131 / +0.000038 | +0.000093 |
| 53 | 55 | +0.000009 / +0.000011 | -0.000008 / -0.000008 | -0.000018 / -0.000022 | +0.000017 / +0.000019 | +0.000017 / +0.000019 | -0.000002 |
| 54 | 51 | +0.000004 / +0.000014 | -0.000003 / -0.000003 | +0.000008 / +0.000019 | +0.000007 / +0.000017 | +0.000007 / +0.000017 | -0.000010 |
| 54 | 52 | +0.000002 / +0.000005 | -0.000001 / -0.000001 | +0.000004 / +0.000007 | +0.000003 / +0.000006 | +0.000003 / +0.000006 | -0.000003 |
| 54 | 53 | +0.000047 / +0.000016 | -0.000021 / -0.000020 | +0.000081 / +0.000038 | +0.000067 / +0.000037 | +0.000067 / +0.000037 | +0.000031 |
| 54 | 55 | +0.000041 / +0.000040 | -0.000019 / -0.000019 | +0.000071 / +0.000062 | +0.000060 / +0.000059 | +0.000060 / +0.000059 | +0.000001 |
| 55 | 51 | +0.000130 / +0.000066 | +0.000056 / +0.000055 | -0.000097 / -0.000073 | +0.000075 / +0.000010 | +0.000075 / +0.000010 | +0.000064 |
| 55 | 52 | +0.000140 / +0.000087 | +0.000068 / +0.000068 | -0.000106 / -0.000080 | +0.000071 / +0.000019 | +0.000071 / +0.000019 | +0.000053 |
| 55 | 53 | -0.000022 / -0.000018 | +0.000023 / +0.000023 | +0.000011 / +0.000010 | -0.000046 / -0.000041 | -0.000046 / -0.000041 | -0.000004 |
| 55 | 54 | +0.000147 / +0.000121 | +0.000079 / +0.000078 | -0.000113 / -0.000060 | +0.000069 / +0.000043 | +0.000069 / +0.000043 | +0.000025 |
| 56 | 57 | -0.000010 / +0.000119 | +0.000055 / +0.000055 | -0.000045 / +0.000074 | -0.000065 / +0.000064 | -0.000010 / +0.000119 | -0.000129 |
| 56 | 58 | -0.000013 / +0.000113 | +0.000048 / +0.000048 | -0.000043 / +0.000075 | -0.000061 / +0.000065 | -0.000013 / +0.000113 | -0.000126 |
| 56 | 59 | -0.000015 / +0.000095 | +0.000042 / +0.000042 | -0.000041 / +0.000064 | -0.000057 / +0.000052 | -0.000015 / +0.000095 | -0.000110 |
| 56 | 60 | -0.000015 / +0.000056 | +0.000033 / +0.000033 | -0.000036 / +0.000033 | -0.000048 / +0.000022 | -0.000015 / +0.000056 | -0.000070 |
| 57 | 56 | +0.000028 / +0.000174 | +0.000012 / +0.000012 | +0.000019 / +0.000152 | +0.000017 / +0.000162 | +0.000017 / +0.000162 | -0.000146 |
| 57 | 58 | -0.000008 / -0.000012 | -0.000010 / -0.000010 | +0.000002 / -0.000003 | +0.000002 / -0.000002 | +0.000002 / -0.000002 | +0.000004 |
| 57 | 59 | -0.000012 / -0.000015 | -0.000015 / -0.000015 | +0.000004 / +0.000000 | +0.000003 / -0.000001 | +0.000003 / -0.000001 | +0.000004 |
| 57 | 60 | -0.000013 / +0.000008 | -0.000019 / -0.000019 | +0.000006 / +0.000025 | +0.000007 / +0.000028 | +0.000007 / +0.000028 | -0.000021 |
| 58 | 56 | +0.000013 / +0.000104 | -0.000002 / -0.000003 | +0.000040 / +0.000107 | +0.000015 / +0.000107 | +0.000015 / +0.000107 | -0.000091 |
| 58 | 57 | +0.000017 / +0.000016 | +0.000018 / +0.000018 | -0.000005 / -0.000003 | -0.000001 / -0.000002 | -0.000001 / -0.000002 | +0.000001 |
| 58 | 59 | -0.000008 / -0.000008 | -0.000009 / -0.000009 | +0.000003 / +0.000003 | +0.000001 / +0.000002 | +0.000001 / +0.000002 | -0.000001 |
| 58 | 60 | -0.000016 / -0.000000 | -0.000019 / -0.000019 | +0.000009 / +0.000022 | +0.000003 / +0.000019 | +0.000003 / +0.000019 | -0.000016 |
| 59 | 56 | -0.000008 / +0.000078 | +0.000068 / +0.000068 | -0.000050 / +0.000035 | -0.000076 / +0.000010 | -0.000076 / +0.000010 | -0.000086 |
| 59 | 57 | +0.000032 / +0.000018 | -0.000007 / -0.000007 | +0.000029 / +0.000014 | +0.000039 / +0.000024 | +0.000039 / +0.000024 | +0.000014 |
| 59 | 58 | +0.000011 / +0.000016 | -0.000004 / -0.000004 | +0.000010 / +0.000016 | +0.000014 / +0.000019 | +0.000014 / +0.000019 | -0.000005 |
| 59 | 60 | -0.000013 / -0.000006 | +0.000009 / +0.000009 | -0.000015 / -0.000008 | -0.000022 / -0.000015 | -0.000022 / -0.000015 | -0.000007 |
| 60 | 56 | +0.000023 / +0.000070 | +0.000000 / +0.000000 | +0.000019 / +0.000066 | +0.000023 / +0.000070 | +0.000023 / +0.000070 | -0.000047 |
| 60 | 57 | +0.000016 / +0.000029 | +0.000019 / +0.000019 | -0.000002 / +0.000010 | -0.000003 / +0.000010 | -0.000003 / +0.000010 | -0.000013 |
| 60 | 58 | +0.000007 / +0.000024 | +0.000011 / +0.000011 | -0.000003 / +0.000014 | -0.000004 / +0.000013 | -0.000004 / +0.000013 | -0.000017 |
| 60 | 59 | +0.000003 / +0.000010 | +0.000006 / +0.000006 | -0.000002 / +0.000004 | -0.000003 / +0.000004 | -0.000003 / +0.000004 | -0.000007 |
| 61 | 62 | +0.000007 / +0.000008 | -0.000037 / -0.000037 | +0.000035 / +0.000029 | +0.000045 / +0.000045 | +0.000045 / +0.000045 | -0.000000 |
| 61 | 63 | -0.000000 / -0.000005 | -0.000018 / -0.000018 | +0.000012 / +0.000006 | +0.000017 / +0.000013 | +0.000017 / +0.000013 | +0.000004 |
| 61 | 64 | -0.000001 / -0.000001 | -0.000006 / -0.000006 | +0.000004 / +0.000003 | +0.000005 / +0.000005 | +0.000005 / +0.000005 | +0.000000 |
| 61 | 65 | -0.000001 / -0.000001 | -0.000008 / -0.000008 | +0.000005 / +0.000003 | +0.000007 / +0.000006 | +0.000007 / +0.000006 | +0.000001 |
| 62 | 61 | +0.000057 / +0.000030 | +0.000003 / +0.000004 | +0.000018 / -0.000003 | +0.000053 / +0.000026 | +0.000053 / +0.000026 | +0.000027 |
| 62 | 63 | +0.000024 / +0.000027 | -0.000003 / -0.000003 | +0.000006 / +0.000007 | +0.000027 / +0.000029 | +0.000027 / +0.000029 | -0.000003 |
| 62 | 64 | +0.000044 / +0.000030 | +0.000000 / +0.000001 | +0.000013 / +0.000002 | +0.000044 / +0.000030 | +0.000044 / +0.000030 | +0.000014 |
| 62 | 65 | +0.000041 / +0.000047 | -0.000000 / -0.000000 | +0.000012 / +0.000018 | +0.000041 / +0.000047 | +0.000041 / +0.000047 | -0.000006 |
| 63 | 61 | +0.000024 / +0.000014 | +0.000014 / +0.000014 | +0.000010 / +0.000001 | +0.000009 / -0.000000 | +0.000009 / -0.000000 | +0.000009 |
| 63 | 62 | -0.000019 / -0.000010 | -0.000009 / -0.000009 | -0.000007 / +0.000002 | -0.000010 / -0.000002 | -0.000010 / -0.000002 | -0.000008 |
| 63 | 64 | +0.000014 / +0.000010 | +0.000009 / +0.000009 | +0.000006 / +0.000002 | +0.000005 / +0.000001 | +0.000005 / +0.000001 | +0.000004 |
| 63 | 65 | +0.000012 / +0.000012 | +0.000007 / +0.000007 | +0.000005 / +0.000005 | +0.000005 / +0.000005 | +0.000005 / +0.000005 | -0.000000 |
| 64 | 61 | +0.000003 / +0.000003 | +0.000011 / +0.000011 | -0.000006 / -0.000007 | -0.000008 / -0.000008 | -0.000008 / -0.000008 | +0.000000 |
| 64 | 62 | -0.000006 / +0.000010 | -0.000058 / -0.000058 | +0.000043 / +0.000054 | +0.000052 / +0.000068 | +0.000052 / +0.000068 | -0.000016 |
| 64 | 63 | -0.000005 / -0.000007 | -0.000020 / -0.000020 | +0.000013 / +0.000009 | +0.000016 / +0.000014 | +0.000016 / +0.000014 | +0.000002 |
| 64 | 65 | -0.000001 / -0.000001 | -0.000003 / -0.000003 | +0.000002 / +0.000001 | +0.000002 / +0.000002 | +0.000002 / +0.000002 | +0.000000 |
| 65 | 61 | +0.000008 / +0.000008 | +0.000016 / +0.000016 | -0.000006 / -0.000006 | -0.000009 / -0.000008 | -0.000009 / -0.000008 | -0.000001 |
| 65 | 62 | -0.000030 / -0.000025 | -0.000068 / -0.000068 | +0.000026 / +0.000031 | +0.000038 / +0.000043 | +0.000038 / +0.000043 | -0.000005 |
| 65 | 63 | -0.000010 / -0.000012 | -0.000021 / -0.000021 | +0.000008 / +0.000005 | +0.000011 / +0.000009 | +0.000011 / +0.000009 | +0.000002 |
| 65 | 64 | +0.000002 / +0.000002 | +0.000003 / +0.000003 | -0.000001 / -0.000001 | -0.000002 / -0.000002 | -0.000002 / -0.000002 | -0.000000 |

### Every pair, X

Failed inequalities in each cell; J in pp.

| Recipient | Donor | Donor total / own | OO | OD | DD | DO | OO to OD | J OO | J OD | J DD | J DO |
| ---: | ---: | ---: | --- | --- | --- | --- | --- | ---: | ---: | ---: | ---: |
| 51 | 52 | 1.031862 | fail: blind, shift over mean | fail: blind, shift over mean | fail: blind, shift over mean | fail: blind, shift over mean | still failing | -0.020982 | -0.020835 | -0.020704 | -0.020860 |
| 51 | 53 | 1.012682 | fail: blind, shift over mean | fail: blind, shift over mean | fail: blind, shift over mean | fail: blind, shift over mean | still failing | -0.020982 | -0.020924 | -0.020587 | -0.020652 |
| 51 | 54 | 1.025676 | fail: blind, shift over mean | fail: blind, shift over mean | fail: blind, shift over mean | fail: blind, shift over mean | still failing | -0.020982 | -0.020864 | -0.020601 | -0.020732 |
| 51 | 55 | 0.981297 | fail: blind, shift over mean | fail: blind | fail: blind | fail: blind | still failing | -0.020982 | -0.021063 | -0.021472 | -0.021407 |
| 52 | 51 | 0.969122 | fail: blind | fail: blind | fail: blind | fail: blind | still failing | -0.020462 | -0.020577 | -0.020664 | -0.020555 |
| 52 | 53 | 0.981412 | fail: blind | fail: blind | fail: blind | fail: blind | still failing | -0.020462 | -0.020533 | -0.020412 | -0.020337 |
| 52 | 54 | 0.994004 | fail: blind | fail: blind | fail: blind | fail: blind | still failing | -0.020462 | -0.020485 | -0.020406 | -0.020382 |
| 52 | 55 | 0.950996 | fail: blind | fail: blind | fail: blind, real | fail: blind | still failing | -0.020462 | -0.020639 | -0.021012 | -0.020877 |
| 53 | 51 | 0.987477 | fail: blind, shift over mean | fail: blind, shift over mean | fail: blind, shift over mean | fail: blind, shift over mean | still failing | -0.017503 | -0.017572 | -0.017914 | -0.017854 |
| 53 | 52 | 1.018940 | fail: blind, shift over mean | fail: blind, shift over mean | fail: blind, shift over mean | fail: blind, shift over mean | still failing | -0.017503 | -0.017397 | -0.017567 | -0.017668 |
| 53 | 54 | 1.012831 | fail: blind, shift over mean | fail: blind, shift over mean | fail: blind, shift over mean | fail: blind, shift over mean | still failing | -0.017503 | -0.017432 | -0.017419 | -0.017491 |
| 53 | 55 | 0.969008 | fail: blind, shift over mean | fail: blind, shift over mean | fail: blind, real | fail: blind | still failing | -0.017503 | -0.017672 | -0.018501 | -0.018384 |
| 54 | 51 | 0.974967 | fail: blind | fail: blind | fail: blind | fail: blind | still failing | -0.014172 | -0.014232 | -0.014335 | -0.014281 |
| 54 | 52 | 1.006032 | fail: blind | fail: blind | fail: blind | fail: blind | still failing | -0.014172 | -0.014156 | -0.014172 | -0.014187 |
| 54 | 53 | 0.987332 | fail: blind | fail: blind | fail: blind | fail: blind | still failing | -0.014172 | -0.014203 | -0.014147 | -0.014115 |
| 54 | 55 | 0.956732 | fail: blind | fail: blind | fail: average shift, mean, blind | fail: blind | still failing | -0.014172 | -0.014271 | -0.014544 | -0.014467 |
| 55 | 51 | 1.019059 | fail: blind | fail: blind | fail: blind | fail: blind | still failing | -0.018846 | -0.018761 | -0.018238 | -0.018343 |
| 55 | 52 | 1.051529 | fail: blind | fail: blind | fail: blind | fail: blind | still failing | -0.018846 | -0.018614 | -0.017872 | -0.018182 |
| 55 | 53 | 1.031983 | fail: blind | fail: blind | fail: blind | fail: blind | still failing | -0.018846 | -0.018703 | -0.017736 | -0.017942 |
| 55 | 54 | 1.045224 | fail: blind | fail: blind | fail: blind | fail: blind | still failing | -0.018846 | -0.018643 | -0.017735 | -0.018022 |
| 56 | 57 | 0.884771 | fail: blind | fail: blind | fail: average shift, mean, blind, real | fail: average shift, mean, blind | still failing | -0.012764 | -0.013017 | -0.013232 | -0.013042 |
| 56 | 58 | 1.193275 | fail: blind | fail: blind | fail: blind | fail: blind, shift over mean | still failing | -0.012764 | -0.012164 | -0.011763 | -0.012518 |
| 56 | 59 | 0.967331 | fail: blind | fail: blind | fail: blind | fail: blind | still failing | -0.012764 | -0.012847 | -0.012902 | -0.012825 |
| 56 | 60 | 0.945058 | fail: blind | fail: blind | fail: blind | fail: blind | still failing | -0.012764 | -0.012899 | -0.012948 | -0.012820 |
| 57 | 56 | 1.130236 | fail: blind | fail: blind | fail: blind, shift over mean | fail: blind, shift over mean | still failing | -0.021954 | -0.021280 | -0.019834 | -0.020807 |
| 57 | 58 | 1.348682 | fail: blind | fail: blind | fail: blind, shift over mean | fail: blind, shift over mean | still failing | -0.021954 | -0.019990 | -0.014007 | -0.018570 |
| 57 | 59 | 1.093312 | fail: blind | fail: blind | fail: blind | fail: blind | still failing | -0.021954 | -0.021484 | -0.020449 | -0.021077 |
| 57 | 60 | 1.068139 | fail: blind | fail: blind | fail: blind | fail: blind | still failing | -0.021954 | -0.021618 | -0.020810 | -0.021243 |
| 58 | 56 | 0.838030 | fail: average shift, mean, blind | fail: average shift, mean, blind, real | fail: average shift, mean, blind, real | fail: average shift, mean, blind | still failing | -0.012249 | -0.012630 | -0.012438 | -0.012113 |
| 58 | 57 | 0.741465 | fail: average shift, mean, blind | fail: average shift, mean, blind, real | fail: average shift, mean, blind, real | fail: average shift, mean, blind | still failing | -0.012249 | -0.012796 | -0.012539 | -0.012117 |
| 58 | 59 | 0.810653 | fail: average shift, mean, blind | fail: average shift, mean, blind, real | fail: average shift, mean, blind, real | fail: average shift, mean, blind | still failing | -0.012249 | -0.012685 | -0.012469 | -0.012113 |
| 58 | 60 | 0.791987 | fail: average shift, mean, blind | fail: average shift, mean, blind, real | fail: average shift, mean, blind, real | fail: average shift, mean, blind | still failing | -0.012249 | -0.012719 | -0.012494 | -0.012106 |
| 59 | 56 | 1.033772 | fail: blind | fail: blind | fail: blind | fail: blind | still failing | -0.019468 | -0.019269 | -0.019034 | -0.019248 |
| 59 | 57 | 0.914652 | fail: blind | fail: blind | fail: blind, real | fail: blind | still failing | -0.019468 | -0.019912 | -0.020547 | -0.020222 |
| 59 | 58 | 1.233574 | fail: blind | fail: blind | fail: blind | fail: blind, shift over mean | still failing | -0.019468 | -0.017939 | -0.015028 | -0.017563 |
| 59 | 60 | 0.976975 | fail: blind | fail: blind | fail: blind | fail: blind | still failing | -0.019468 | -0.019597 | -0.019701 | -0.019577 |
| 60 | 56 | 1.058136 | fail: blind, shift over mean | fail: blind, shift over mean | fail: blind, shift over mean | fail: blind, shift over mean | still failing | -0.021233 | -0.020831 | -0.020409 | -0.020856 |
| 60 | 57 | 0.936208 | fail: blind, shift over mean | fail: blind, shift over mean | fail: blind, real | fail: blind | still failing | -0.021233 | -0.021640 | -0.022297 | -0.021981 |
| 60 | 58 | 1.262647 | fail: blind, shift over mean | fail: blind, shift over mean | fail: blind, shift over mean | fail: blind, shift over mean | still failing | -0.021233 | -0.019294 | -0.015548 | -0.018875 |
| 60 | 59 | 1.023568 | fail: blind, shift over mean | fail: blind, shift over mean | fail: blind, shift over mean | fail: blind, shift over mean | still failing | -0.021233 | -0.021073 | -0.020967 | -0.021131 |
| 61 | 62 | 1.110077 | fail: blind, shift over mean | fail: blind, shift over mean | fail: blind, shift over mean | fail: blind, shift over mean | still failing | -0.020211 | -0.019749 | -0.018405 | -0.019097 |
| 61 | 63 | 0.985609 | fail: blind, shift over mean | fail: blind, shift over mean | fail: blind, shift over mean | fail: blind, shift over mean | still failing | -0.020211 | -0.020259 | -0.019651 | -0.019587 |
| 61 | 64 | 0.995465 | fail: blind, shift over mean | fail: blind, shift over mean | fail: blind, shift over mean | fail: blind, shift over mean | still failing | -0.020211 | -0.020226 | -0.020163 | -0.020147 |
| 61 | 65 | 1.330058 | fail: blind, shift over mean | fail: blind, shift over mean | fail: blind, shift over mean | fail: blind, shift over mean | still failing | -0.020211 | -0.018572 | -0.014013 | -0.017414 |
| 62 | 61 | 0.900839 | fail: blind, shift over mean | fail: blind, shift over mean | fail: blind, real | fail: blind | still failing | -0.020636 | -0.021183 | -0.021784 | -0.021374 |
| 62 | 63 | 0.887875 | fail: blind, shift over mean | fail: blind, shift over mean | fail: blind | fail: blind, shift over mean | still failing | -0.020636 | -0.021243 | -0.021505 | -0.020966 |
| 62 | 64 | 0.896753 | fail: blind, shift over mean | fail: blind, shift over mean | fail: blind, real | fail: blind | still failing | -0.020636 | -0.021202 | -0.021766 | -0.021335 |
| 62 | 65 | 1.198167 | fail: blind, shift over mean | fail: blind, shift over mean | fail: blind, shift over mean | fail: blind, shift over mean | still failing | -0.020636 | -0.019277 | -0.017727 | -0.019552 |
| 63 | 61 | 1.014601 | fail: blind, shift over mean | fail: blind, shift over mean | fail: blind, shift over mean | fail: blind, shift over mean | still failing | -0.022091 | -0.022012 | -0.022582 | -0.022647 |
| 63 | 62 | 1.126285 | fail: blind, shift over mean | fail: blind, shift over mean | fail: blind, shift over mean | fail: blind, shift over mean | still failing | -0.022091 | -0.021300 | -0.020747 | -0.021652 |
| 63 | 64 | 1.010000 | fail: blind, shift over mean | fail: blind, shift over mean | fail: blind, shift over mean | fail: blind, shift over mean | still failing | -0.022091 | -0.022037 | -0.022548 | -0.022592 |
| 63 | 65 | 1.349478 | fail: blind, shift over mean | fail: blind, shift over mean | fail: blind, shift over mean | fail: blind, shift over mean | still failing | -0.022091 | -0.019566 | -0.016058 | -0.020065 |
| 64 | 61 | 1.004556 | fail: blind, shift over mean | fail: blind, shift over mean | fail: blind, shift over mean | fail: blind, shift over mean | still failing | -0.021428 | -0.021405 | -0.021464 | -0.021486 |
| 64 | 62 | 1.115134 | fail: blind, shift over mean | fail: blind, shift over mean | fail: blind, shift over mean | fail: blind, shift over mean | still failing | -0.021428 | -0.020786 | -0.019328 | -0.020222 |
| 64 | 63 | 0.990099 | fail: blind, shift over mean | fail: blind, shift over mean | fail: blind, shift over mean | fail: blind, shift over mean | still failing | -0.021428 | -0.021477 | -0.020878 | -0.020818 |
| 64 | 65 | 1.336117 | fail: blind, shift over mean | fail: blind, shift over mean | fail: blind, shift over mean | fail: blind, shift over mean | still failing | -0.021428 | -0.019383 | -0.014739 | -0.018621 |
| 65 | 61 | 0.751847 | fail: blind, shift over mean | fail: blind, shift over mean | fail: blind, real | fail: blind | still failing | -0.007878 | -0.009014 | -0.009679 | -0.009059 |
| 65 | 62 | 0.834608 | fail: blind, shift over mean | fail: blind, shift over mean | fail: blind, shift over mean | fail: blind, shift over mean | still failing | -0.007878 | -0.008656 | -0.009049 | -0.008456 |
| 65 | 63 | 0.741027 | fail: blind, shift over mean | fail: blind, shift over mean | fail: blind, real | fail: blind | still failing | -0.007878 | -0.009057 | -0.009523 | -0.008745 |
| 65 | 64 | 0.748437 | fail: blind, shift over mean | fail: blind, shift over mean | fail: blind, real | fail: blind | still failing | -0.007878 | -0.009027 | -0.009674 | -0.009036 |

OD contrasts for every pair, X, pp (H is aligned):

| Recipient | Donor | H, % eaten | H - avg shift | H - mean | H - blind | H - real | avg shift - mean | H - best shift | H - north | H - east | H - south | H - west |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 51 | 52 | 0.529637 | +0.000592 | +0.000700 | -0.020835 | +0.000614 | +0.000108 | +0.000428 | +0.000465 | +0.000727 | +0.000428 | +0.000749 |
| 51 | 53 | 0.529547 | +0.000569 | +0.000674 | -0.020924 | +0.000524 | +0.000105 | +0.000411 | +0.000446 | +0.000698 | +0.000411 | +0.000721 |
| 51 | 54 | 0.529607 | +0.000585 | +0.000692 | -0.020864 | +0.000585 | +0.000107 | +0.000423 | +0.000459 | +0.000718 | +0.000423 | +0.000740 |
| 51 | 55 | 0.529408 | +0.000532 | +0.000632 | -0.021063 | +0.000385 | +0.000100 | +0.000384 | +0.000416 | +0.000652 | +0.000384 | +0.000677 |
| 52 | 51 | 0.460780 | +0.000599 | +0.000523 | -0.020577 | +0.000293 | -0.000077 | +0.000542 | +0.000568 | +0.000718 | +0.000570 | +0.000542 |
| 52 | 53 | 0.460825 | +0.000617 | +0.000538 | -0.020533 | +0.000338 | -0.000079 | +0.000559 | +0.000584 | +0.000739 | +0.000586 | +0.000559 |
| 52 | 54 | 0.460873 | +0.000636 | +0.000553 | -0.020485 | +0.000386 | -0.000082 | +0.000577 | +0.000601 | +0.000760 | +0.000604 | +0.000577 |
| 52 | 55 | 0.460718 | +0.000575 | +0.000502 | -0.020639 | +0.000231 | -0.000073 | +0.000518 | +0.000545 | +0.000689 | +0.000547 | +0.000518 |
| 53 | 51 | 0.675961 | +0.000960 | +0.001132 | -0.017572 | +0.000817 | +0.000173 | +0.000900 | +0.000915 | +0.001037 | +0.000900 | +0.000986 |
| 53 | 52 | 0.676137 | +0.001026 | +0.001202 | -0.017397 | +0.000992 | +0.000176 | +0.000962 | +0.000979 | +0.001108 | +0.000962 | +0.001055 |
| 53 | 54 | 0.676102 | +0.001013 | +0.001189 | -0.017432 | +0.000958 | +0.000175 | +0.000950 | +0.000967 | +0.001094 | +0.000950 | +0.001042 |
| 53 | 55 | 0.675862 | +0.000922 | +0.001092 | -0.017672 | +0.000717 | +0.000170 | +0.000864 | +0.000879 | +0.000997 | +0.000864 | +0.000947 |
| 54 | 51 | 0.368855 | +0.000348 | +0.000377 | -0.014232 | +0.000220 | +0.000029 | +0.000300 | +0.000349 | +0.000323 | +0.000419 | +0.000300 |
| 54 | 52 | 0.368930 | +0.000375 | +0.000400 | -0.014156 | +0.000295 | +0.000025 | +0.000323 | +0.000378 | +0.000346 | +0.000451 | +0.000323 |
| 54 | 53 | 0.368884 | +0.000358 | +0.000386 | -0.014203 | +0.000249 | +0.000027 | +0.000309 | +0.000360 | +0.000332 | +0.000431 | +0.000309 |
| 54 | 55 | 0.368815 | +0.000334 | +0.000365 | -0.014271 | +0.000180 | +0.000031 | +0.000288 | +0.000334 | +0.000311 | +0.000402 | +0.000288 |
| 55 | 51 | 0.612287 | +0.000437 | +0.000297 | -0.018761 | +0.000121 | -0.000140 | +0.000292 | +0.000578 | +0.000297 | +0.000579 | +0.000292 |
| 55 | 52 | 0.612434 | +0.000467 | +0.000317 | -0.018614 | +0.000268 | -0.000149 | +0.000313 | +0.000617 | +0.000319 | +0.000618 | +0.000313 |
| 55 | 53 | 0.612345 | +0.000448 | +0.000305 | -0.018703 | +0.000179 | -0.000144 | +0.000300 | +0.000593 | +0.000306 | +0.000595 | +0.000300 |
| 55 | 54 | 0.612406 | +0.000461 | +0.000313 | -0.018643 | +0.000239 | -0.000147 | +0.000309 | +0.000609 | +0.000315 | +0.000610 | +0.000309 |
| 56 | 57 | 0.365332 | +0.000256 | +0.000272 | -0.013017 | +0.000073 | +0.000016 | +0.000249 | +0.000250 | +0.000266 | +0.000249 | +0.000260 |
| 56 | 58 | 0.366185 | +0.000587 | +0.000560 | -0.012164 | +0.000926 | -0.000027 | +0.000583 | +0.000588 | +0.000585 | +0.000583 | +0.000592 |
| 56 | 59 | 0.365502 | +0.000322 | +0.000326 | -0.012847 | +0.000243 | +0.000005 | +0.000316 | +0.000320 | +0.000326 | +0.000316 | +0.000324 |
| 56 | 60 | 0.365450 | +0.000302 | +0.000310 | -0.012899 | +0.000191 | +0.000008 | +0.000296 | +0.000300 | +0.000308 | +0.000296 | +0.000305 |
| 57 | 56 | 0.662659 | +0.000425 | +0.000438 | -0.021280 | +0.000742 | +0.000013 | +0.000418 | +0.000418 | +0.000427 | +0.000429 | +0.000427 |
| 57 | 58 | 0.663948 | +0.000608 | +0.000617 | -0.019990 | +0.002031 | +0.000009 | +0.000597 | +0.000597 | +0.000611 | +0.000611 | +0.000612 |
| 57 | 59 | 0.662455 | +0.000397 | +0.000411 | -0.021484 | +0.000538 | +0.000014 | +0.000390 | +0.000390 | +0.000399 | +0.000401 | +0.000399 |
| 57 | 60 | 0.662321 | +0.000379 | +0.000393 | -0.021618 | +0.000404 | +0.000014 | +0.000373 | +0.000373 | +0.000380 | +0.000383 | +0.000381 |
| 58 | 56 | 0.546574 | -0.000147 | -0.000237 | -0.012630 | -0.000299 | -0.000090 | -0.000210 | -0.000080 | -0.000145 | -0.000155 | -0.000210 |
| 58 | 57 | 0.546407 | -0.000201 | -0.000265 | -0.012796 | -0.000465 | -0.000063 | -0.000248 | -0.000142 | -0.000199 | -0.000216 | -0.000248 |
| 58 | 59 | 0.546519 | -0.000166 | -0.000249 | -0.012685 | -0.000354 | -0.000083 | -0.000224 | -0.000100 | -0.000163 | -0.000175 | -0.000224 |
| 58 | 60 | 0.546484 | -0.000177 | -0.000256 | -0.012719 | -0.000388 | -0.000079 | -0.000232 | -0.000113 | -0.000174 | -0.000188 | -0.000232 |
| 59 | 56 | 0.548223 | +0.001103 | +0.001115 | -0.019269 | +0.001017 | +0.000013 | +0.000966 | +0.000966 | +0.001204 | +0.001031 | +0.001211 |
| 59 | 57 | 0.547579 | +0.000854 | +0.000878 | -0.019912 | +0.000374 | +0.000024 | +0.000746 | +0.000746 | +0.000933 | +0.000799 | +0.000938 |
| 59 | 58 | 0.549553 | +0.001610 | +0.001600 | -0.017939 | +0.002348 | -0.000010 | +0.001421 | +0.001421 | +0.001750 | +0.001503 | +0.001766 |
| 59 | 60 | 0.547895 | +0.000978 | +0.000996 | -0.019597 | +0.000689 | +0.000018 | +0.000856 | +0.000856 | +0.001069 | +0.000915 | +0.001074 |
| 60 | 56 | 0.585120 | +0.001017 | +0.001214 | -0.020831 | +0.001226 | +0.000197 | +0.000861 | +0.000895 | +0.001103 | +0.000861 | +0.001208 |
| 60 | 57 | 0.584311 | +0.000789 | +0.000954 | -0.021640 | +0.000418 | +0.000165 | +0.000663 | +0.000695 | +0.000854 | +0.000663 | +0.000943 |
| 60 | 58 | 0.586657 | +0.001470 | +0.001727 | -0.019294 | +0.002763 | +0.000258 | +0.001253 | +0.001291 | +0.001601 | +0.001253 | +0.001733 |
| 60 | 59 | 0.584878 | +0.000948 | +0.001136 | -0.021073 | +0.000984 | +0.000188 | +0.000801 | +0.000835 | +0.001028 | +0.000801 | +0.001129 |
| 61 | 62 | 0.720095 | +0.000392 | +0.000692 | -0.019749 | +0.000648 | +0.000300 | +0.000069 | +0.000715 | +0.000069 | +0.000706 | +0.000079 |
| 61 | 63 | 0.719584 | +0.000325 | +0.000566 | -0.020259 | +0.000137 | +0.000241 | +0.000059 | +0.000589 | +0.000059 | +0.000583 | +0.000067 |
| 61 | 64 | 0.719617 | +0.000330 | +0.000575 | -0.020226 | +0.000170 | +0.000245 | +0.000059 | +0.000599 | +0.000059 | +0.000592 | +0.000068 |
| 61 | 65 | 0.721271 | +0.000534 | +0.000951 | -0.018572 | +0.001825 | +0.000417 | +0.000098 | +0.000971 | +0.000098 | +0.000958 | +0.000109 |
| 62 | 61 | 0.536964 | +0.000770 | +0.000919 | -0.021183 | +0.000351 | +0.000149 | +0.000651 | +0.000796 | +0.000745 | +0.000886 | +0.000651 |
| 62 | 63 | 0.536903 | +0.000747 | +0.000894 | -0.021243 | +0.000290 | +0.000147 | +0.000631 | +0.000773 | +0.000724 | +0.000861 | +0.000631 |
| 62 | 64 | 0.536944 | +0.000762 | +0.000911 | -0.021202 | +0.000331 | +0.000148 | +0.000645 | +0.000788 | +0.000739 | +0.000878 | +0.000645 |
| 62 | 65 | 0.538869 | +0.001433 | +0.001629 | -0.019277 | +0.002256 | +0.000196 | +0.001233 | +0.001488 | +0.001383 | +0.001629 | +0.001233 |
| 63 | 61 | 0.712567 | +0.000536 | +0.001124 | -0.022012 | +0.000806 | +0.000588 | +0.000026 | +0.001156 | +0.000031 | +0.000930 | +0.000026 |
| 63 | 62 | 0.713278 | +0.000660 | +0.001364 | -0.021300 | +0.001518 | +0.000704 | +0.000033 | +0.001435 | +0.000038 | +0.001133 | +0.000033 |
| 63 | 64 | 0.712541 | +0.000531 | +0.001115 | -0.022037 | +0.000781 | +0.000584 | +0.000026 | +0.001145 | +0.000030 | +0.000923 | +0.000026 |
| 63 | 65 | 0.715013 | +0.000971 | +0.001954 | -0.019566 | +0.003252 | +0.000983 | +0.000050 | +0.002113 | +0.000056 | +0.001666 | +0.000050 |
| 64 | 61 | 0.721941 | +0.000419 | +0.000676 | -0.021405 | +0.000211 | +0.000257 | +0.000203 | +0.000623 | +0.000203 | +0.000643 | +0.000206 |
| 64 | 62 | 0.722559 | +0.000499 | +0.000811 | -0.020786 | +0.000830 | +0.000313 | +0.000236 | +0.000748 | +0.000236 | +0.000773 | +0.000238 |
| 64 | 63 | 0.721869 | +0.000409 | +0.000660 | -0.021477 | +0.000139 | +0.000250 | +0.000199 | +0.000608 | +0.000199 | +0.000627 | +0.000202 |
| 64 | 65 | 0.723963 | +0.000686 | +0.001116 | -0.019383 | +0.002233 | +0.000430 | +0.000320 | +0.001031 | +0.000320 | +0.001068 | +0.000324 |
| 65 | 61 | 0.609885 | +0.000594 | +0.000815 | -0.009014 | +0.000023 | +0.000221 | +0.000551 | +0.000551 | +0.000602 | +0.000630 | +0.000592 |
| 65 | 62 | 0.610242 | +0.000782 | +0.001013 | -0.008656 | +0.000381 | +0.000231 | +0.000724 | +0.000724 | +0.000789 | +0.000824 | +0.000793 |
| 65 | 63 | 0.609841 | +0.000570 | +0.000790 | -0.009057 | -0.000021 | +0.000219 | +0.000529 | +0.000529 | +0.000579 | +0.000606 | +0.000567 |
| 65 | 64 | 0.609871 | +0.000586 | +0.000807 | -0.009027 | +0.000009 | +0.000220 | +0.000544 | +0.000544 | +0.000595 | +0.000622 | +0.000584 |

Return to the recipient's total, X, own values (OO - OD) / donor values (DO - DD), pp:

| Recipient | Donor | aligned | mean signal | aligned - average shift | aligned - mean signal | J | J, own minus donor |
| ---: | ---: | --- | --- | --- | --- | --- | ---: |
| 51 | 52 | -0.000147 / -0.000156 | -0.000104 / -0.000104 | -0.000038 / -0.000047 | -0.000043 / -0.000052 | -0.000147 / -0.000156 | +0.000009 |
| 51 | 53 | -0.000058 / -0.000065 | -0.000040 / -0.000040 | -0.000015 / -0.000022 | -0.000017 / -0.000025 | -0.000058 / -0.000065 | +0.000007 |
| 51 | 54 | -0.000118 / -0.000131 | -0.000083 / -0.000083 | -0.000031 / -0.000043 | -0.000035 / -0.000048 | -0.000118 / -0.000131 | +0.000013 |
| 51 | 55 | +0.000082 / +0.000065 | +0.000057 / +0.000057 | +0.000022 / +0.000007 | +0.000025 / +0.000009 | +0.000082 / +0.000065 | +0.000016 |
| 52 | 51 | +0.000116 / +0.000109 | +0.000078 / +0.000077 | +0.000045 / +0.000036 | +0.000038 / +0.000031 | +0.000116 / +0.000109 | +0.000007 |
| 52 | 53 | +0.000071 / +0.000076 | +0.000048 / +0.000048 | +0.000028 / +0.000033 | +0.000023 / +0.000028 | +0.000071 / +0.000076 | -0.000005 |
| 52 | 54 | +0.000023 / +0.000024 | +0.000016 / +0.000016 | +0.000009 / +0.000010 | +0.000008 / +0.000009 | +0.000023 / +0.000024 | -0.000001 |
| 52 | 55 | +0.000178 / +0.000135 | +0.000119 / +0.000118 | +0.000070 / +0.000018 | +0.000059 / +0.000017 | +0.000178 / +0.000135 | +0.000043 |
| 53 | 51 | +0.000069 / +0.000060 | +0.000041 / +0.000041 | +0.000026 / +0.000018 | +0.000028 / +0.000019 | +0.000069 / +0.000060 | +0.000009 |
| 53 | 52 | -0.000107 / -0.000101 | -0.000064 / -0.000064 | -0.000040 / -0.000035 | -0.000042 / -0.000037 | -0.000107 / -0.000101 | -0.000006 |
| 53 | 54 | -0.000072 / -0.000072 | -0.000043 / -0.000043 | -0.000027 / -0.000027 | -0.000029 / -0.000029 | -0.000072 / -0.000072 | +0.000000 |
| 53 | 55 | +0.000169 / +0.000117 | +0.000101 / +0.000101 | +0.000064 / +0.000015 | +0.000068 / +0.000016 | +0.000169 / +0.000117 | +0.000052 |
| 54 | 51 | +0.000060 / +0.000055 | +0.000042 / +0.000042 | +0.000021 / +0.000015 | +0.000018 / +0.000013 | +0.000060 / +0.000055 | +0.000005 |
| 54 | 52 | -0.000015 / -0.000015 | -0.000011 / -0.000011 | -0.000005 / -0.000005 | -0.000005 / -0.000004 | -0.000015 / -0.000015 | -0.000000 |
| 54 | 53 | +0.000031 / +0.000032 | +0.000022 / +0.000022 | +0.000011 / +0.000011 | +0.000009 / +0.000010 | +0.000031 / +0.000032 | -0.000000 |
| 54 | 55 | +0.000100 / +0.000077 | +0.000070 / +0.000069 | +0.000036 / +0.000008 | +0.000030 / +0.000008 | +0.000100 / +0.000077 | +0.000023 |
| 55 | 51 | -0.000084 / -0.000105 | -0.000073 / -0.000073 | -0.000017 / -0.000048 | -0.000012 / -0.000033 | -0.000084 / -0.000105 | +0.000021 |
| 55 | 52 | -0.000231 / -0.000310 | -0.000199 / -0.000199 | -0.000047 / -0.000161 | -0.000033 / -0.000111 | -0.000231 / -0.000310 | +0.000078 |
| 55 | 53 | -0.000143 / -0.000206 | -0.000122 / -0.000123 | -0.000029 / -0.000120 | -0.000020 / -0.000083 | -0.000143 / -0.000206 | +0.000063 |
| 55 | 54 | -0.000203 / -0.000287 | -0.000174 / -0.000174 | -0.000041 / -0.000164 | -0.000028 / -0.000112 | -0.000203 / -0.000287 | +0.000084 |
| 56 | 57 | +0.000253 / +0.000190 | +0.000173 / +0.000172 | +0.000096 / +0.000019 | +0.000080 / +0.000018 | +0.000253 / +0.000190 | +0.000063 |
| 56 | 58 | -0.000600 / -0.000754 | -0.000393 / -0.000398 | -0.000235 / -0.000477 | -0.000207 / -0.000356 | -0.000600 / -0.000754 | +0.000154 |
| 56 | 59 | +0.000083 / +0.000077 | +0.000057 / +0.000057 | +0.000031 / +0.000024 | +0.000026 / +0.000021 | +0.000083 / +0.000077 | +0.000005 |
| 56 | 60 | +0.000135 / +0.000128 | +0.000092 / +0.000092 | +0.000050 / +0.000041 | +0.000042 / +0.000036 | +0.000135 / +0.000128 | +0.000007 |
| 57 | 56 | -0.000674 / -0.000973 | -0.000584 / -0.000585 | -0.000092 / -0.000404 | -0.000090 / -0.000388 | -0.000674 / -0.000973 | +0.000299 |
| 57 | 58 | -0.001964 / -0.004564 | -0.001696 / -0.001711 | -0.000275 / -0.003089 | -0.000268 / -0.002853 | -0.001964 / -0.004564 | +0.002600 |
| 57 | 59 | -0.000471 / -0.000628 | -0.000408 / -0.000408 | -0.000065 / -0.000225 | -0.000063 / -0.000220 | -0.000471 / -0.000628 | +0.000157 |
| 57 | 60 | -0.000337 / -0.000433 | -0.000291 / -0.000292 | -0.000046 / -0.000148 | -0.000045 / -0.000141 | -0.000337 / -0.000433 | +0.000096 |
| 58 | 56 | +0.000381 / +0.000324 | +0.000273 / +0.000270 | +0.000133 / +0.000053 | +0.000107 / +0.000054 | +0.000381 / +0.000324 | +0.000056 |
| 58 | 57 | +0.000547 / +0.000422 | +0.000412 / +0.000407 | +0.000187 / +0.000012 | +0.000135 / +0.000015 | +0.000547 / +0.000422 | +0.000125 |
| 58 | 59 | +0.000436 / +0.000357 | +0.000316 / +0.000313 | +0.000151 / +0.000044 | +0.000119 / +0.000044 | +0.000436 / +0.000357 | +0.000079 |
| 58 | 60 | +0.000470 / +0.000389 | +0.000345 / +0.000340 | +0.000162 / +0.000048 | +0.000126 / +0.000049 | +0.000470 / +0.000389 | +0.000081 |
| 59 | 56 | -0.000199 / -0.000214 | -0.000127 / -0.000127 | -0.000075 / -0.000092 | -0.000072 / -0.000087 | -0.000199 / -0.000214 | +0.000016 |
| 59 | 57 | +0.000445 / +0.000325 | +0.000279 / +0.000279 | +0.000174 / +0.000047 | +0.000165 / +0.000046 | +0.000445 / +0.000325 | +0.000120 |
| 59 | 58 | -0.001529 / -0.002535 | -0.000972 / -0.000982 | -0.000582 / -0.001715 | -0.000557 / -0.001553 | -0.001529 / -0.002535 | +0.001006 |
| 59 | 60 | +0.000129 / +0.000125 | +0.000082 / +0.000082 | +0.000049 / +0.000045 | +0.000047 / +0.000043 | +0.000129 / +0.000125 | +0.000005 |
| 60 | 56 | -0.000402 / -0.000447 | -0.000273 / -0.000273 | -0.000113 / -0.000153 | -0.000129 / -0.000174 | -0.000402 / -0.000447 | +0.000045 |
| 60 | 57 | +0.000406 / +0.000316 | +0.000275 / +0.000275 | +0.000115 / +0.000034 | +0.000131 / +0.000041 | +0.000406 / +0.000316 | +0.000091 |
| 60 | 58 | -0.001939 / -0.003326 | -0.001297 / -0.001307 | -0.000566 / -0.001901 | -0.000642 / -0.002020 | -0.001939 / -0.003326 | +0.001387 |
| 60 | 59 | -0.000160 / -0.000164 | -0.000109 / -0.000109 | -0.000045 / -0.000049 | -0.000051 / -0.000056 | -0.000160 / -0.000164 | +0.000004 |
| 61 | 62 | -0.000462 / -0.000693 | -0.000349 / -0.000350 | -0.000060 / -0.000191 | -0.000113 / -0.000343 | -0.000462 / -0.000693 | +0.000231 |
| 61 | 63 | +0.000049 / +0.000064 | +0.000035 / +0.000035 | +0.000007 / +0.000015 | +0.000014 / +0.000029 | +0.000049 / +0.000064 | -0.000015 |
| 61 | 64 | +0.000016 / +0.000016 | +0.000011 / +0.000011 | +0.000002 / +0.000003 | +0.000004 / +0.000005 | +0.000016 / +0.000016 | -0.000000 |
| 61 | 65 | -0.001639 / -0.003402 | -0.001267 / -0.001275 | -0.000202 / -0.001261 | -0.000372 / -0.002127 | -0.001639 / -0.003402 | +0.001763 |
| 62 | 61 | +0.000547 / +0.000409 | +0.000339 / +0.000338 | +0.000193 / +0.000064 | +0.000208 / +0.000071 | +0.000547 / +0.000409 | +0.000137 |
| 62 | 63 | +0.000607 / +0.000539 | +0.000375 / +0.000375 | +0.000215 / +0.000150 | +0.000232 / +0.000164 | +0.000607 / +0.000539 | +0.000068 |
| 62 | 64 | +0.000566 / +0.000431 | +0.000351 / +0.000350 | +0.000200 / +0.000073 | +0.000216 / +0.000081 | +0.000566 / +0.000431 | +0.000135 |
| 62 | 65 | -0.001359 / -0.001826 | -0.000856 / -0.000860 | -0.000471 / -0.000935 | -0.000503 / -0.000966 | -0.001359 / -0.001826 | +0.000467 |
| 63 | 61 | -0.000079 / -0.000065 | -0.000051 / -0.000051 | -0.000014 / -0.000007 | -0.000028 / -0.000013 | -0.000079 / -0.000065 | -0.000015 |
| 63 | 62 | -0.000791 / -0.000905 | -0.000523 / -0.000524 | -0.000138 / -0.000197 | -0.000268 / -0.000381 | -0.000791 / -0.000905 | +0.000114 |
| 63 | 64 | -0.000054 / -0.000045 | -0.000035 / -0.000035 | -0.000010 / -0.000005 | -0.000019 / -0.000010 | -0.000054 / -0.000045 | -0.000009 |
| 63 | 65 | -0.002526 / -0.004007 | -0.001668 / -0.001676 | -0.000450 / -0.001314 | -0.000858 / -0.002331 | -0.002526 / -0.004007 | +0.001481 |
| 64 | 61 | -0.000023 / -0.000023 | -0.000018 / -0.000018 | -0.000003 / -0.000003 | -0.000005 / -0.000005 | -0.000023 / -0.000023 | -0.000000 |
| 64 | 62 | -0.000641 / -0.000895 | -0.000501 / -0.000502 | -0.000083 / -0.000237 | -0.000140 / -0.000393 | -0.000641 / -0.000895 | +0.000253 |
| 64 | 63 | +0.000049 / +0.000059 | +0.000038 / +0.000038 | +0.000007 / +0.000013 | +0.000011 / +0.000022 | +0.000049 / +0.000059 | -0.000010 |
| 64 | 65 | -0.002045 / -0.003882 | -0.001600 / -0.001607 | -0.000270 / -0.001563 | -0.000445 / -0.002274 | -0.002045 / -0.003882 | +0.001836 |
| 65 | 61 | +0.001136 / +0.000620 | +0.000512 / +0.000508 | +0.000594 / +0.000097 | +0.000623 / +0.000112 | +0.001136 / +0.000620 | +0.000516 |
| 65 | 62 | +0.000778 / +0.000592 | +0.000353 / +0.000351 | +0.000405 / +0.000218 | +0.000424 / +0.000241 | +0.000778 / +0.000592 | +0.000186 |
| 65 | 63 | +0.001179 / +0.000778 | +0.000531 / +0.000527 | +0.000617 / +0.000223 | +0.000648 / +0.000252 | +0.001179 / +0.000778 | +0.000401 |
| 65 | 64 | +0.001150 / +0.000638 | +0.000518 / +0.000513 | +0.000601 / +0.000108 | +0.000631 / +0.000124 | +0.001150 / +0.000638 | +0.000512 |

### Direction and size of the return to the recipient's total

Pairs whose two effects have the same or opposite sign (beyond 1e-12), and medians in pp.

| State | Pairs | Quantity | Both up | Both down | Opposite | Unresolved | Median own | Median donor | Median difference |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Y | the six | aligned | 6 | 0 | 0 | 0 | +0.000020 | +0.000055 | -0.000033 |
| Y | the six | its mean signal | 2 | 4 | 0 | 0 | -0.000011 | -0.000011 | -0.000000 |
| Y | the six | average shift | 2 | 4 | 0 | 0 | -0.000020 | -0.000012 | -0.000007 |
| Y | the six | aligned - average shift | 6 | 0 | 0 | 0 | +0.000029 | +0.000064 | -0.000043 |
| Y | the six | aligned - mean signal | 6 | 0 | 0 | 0 | +0.000026 | +0.000066 | -0.000033 |
| Y | the six | aligned - blind | 6 | 0 | 0 | 0 | +0.000020 | +0.000055 | -0.000033 |
| Y | the six | aligned - real map | 6 | 0 | 0 | 0 | +0.000020 | +0.000055 | -0.000033 |
| Y | the six | average shift - mean signal | 1 | 2 | 3 | 0 | -0.000004 | -0.000001 | -0.000007 |
| Y | the six | J | 6 | 0 | 0 | 0 | +0.000024 | +0.000066 | -0.000033 |
| Y | the six | aligned - best shift | 6 | 0 | 0 | 0 | +0.000019 | +0.000062 | -0.000044 |
| Y | the six | aligned - west shift | 6 | 0 | 0 | 0 | +0.000026 | +0.000069 | -0.000042 |
| Y | other 46 | aligned | 24 | 13 | 9 | 0 | +0.000001 | +0.000009 | -0.000001 |
| Y | other 46 | its mean signal | 21 | 25 | 0 | 0 | -0.000002 | -0.000002 | -0.000000 |
| Y | other 46 | average shift | 25 | 21 | 0 | 0 | +0.000001 | +0.000001 | -0.000000 |
| Y | other 46 | aligned - average shift | 29 | 5 | 12 | 0 | +0.000004 | +0.000006 | -0.000001 |
| Y | other 46 | aligned - mean signal | 28 | 6 | 12 | 0 | +0.000003 | +0.000010 | -0.000001 |
| Y | other 46 | aligned - blind | 24 | 13 | 9 | 0 | +0.000001 | +0.000009 | -0.000001 |
| Y | other 46 | aligned - real map | 24 | 13 | 9 | 0 | +0.000001 | +0.000009 | -0.000001 |
| Y | other 46 | average shift - mean signal | 18 | 24 | 4 | 0 | -0.000000 | -0.000000 | -0.000000 |
| Y | other 46 | J | 28 | 6 | 12 | 0 | +0.000003 | +0.000010 | -0.000001 |
| Y | other 46 | aligned - best shift | 27 | 4 | 15 | 0 | +0.000004 | +0.000008 | -0.000001 |
| Y | other 46 | aligned - west shift | 23 | 6 | 17 | 0 | +0.000003 | +0.000005 | -0.000001 |
| Y | 8 with failed OO | aligned | 7 | 1 | 0 | 0 | +0.000111 | +0.000064 | +0.000036 |
| Y | 8 with failed OO | its mean signal | 4 | 4 | 0 | 0 | +0.000008 | +0.000008 | +0.000000 |
| Y | 8 with failed OO | average shift | 7 | 1 | 0 | 0 | +0.000238 | +0.000173 | +0.000026 |
| Y | 8 with failed OO | aligned - average shift | 1 | 7 | 0 | 0 | -0.000110 | -0.000076 | +0.000002 |
| Y | 8 with failed OO | aligned - mean signal | 7 | 1 | 0 | 0 | +0.000073 | +0.000028 | +0.000036 |
| Y | 8 with failed OO | aligned - blind | 7 | 1 | 0 | 0 | +0.000111 | +0.000064 | +0.000036 |
| Y | 8 with failed OO | aligned - real map | 7 | 1 | 0 | 0 | +0.000111 | +0.000064 | +0.000036 |
| Y | 8 with failed OO | average shift - mean signal | 7 | 1 | 0 | 0 | +0.000180 | +0.000101 | +0.000026 |
| Y | 8 with failed OO | J | 7 | 1 | 0 | 0 | +0.000073 | +0.000028 | +0.000036 |
| Y | 8 with failed OO | aligned - best shift | 1 | 6 | 1 | 0 | -0.000082 | -0.000014 | +0.000003 |
| Y | 8 with failed OO | aligned - west shift | 1 | 7 | 0 | 0 | -0.000146 | -0.000161 | +0.000016 |
| Y | all 60 | aligned | 37 | 14 | 9 | 0 | +0.000004 | +0.000013 | -0.000001 |
| Y | all 60 | its mean signal | 27 | 33 | 0 | 0 | -0.000002 | -0.000002 | -0.000000 |
| Y | all 60 | average shift | 34 | 26 | 0 | 0 | +0.000002 | +0.000002 | -0.000001 |
| Y | all 60 | aligned - average shift | 36 | 12 | 12 | 0 | +0.000004 | +0.000006 | -0.000002 |
| Y | all 60 | aligned - mean signal | 41 | 7 | 12 | 0 | +0.000007 | +0.000018 | -0.000001 |
| Y | all 60 | aligned - blind | 37 | 14 | 9 | 0 | +0.000004 | +0.000013 | -0.000001 |
| Y | all 60 | aligned - real map | 37 | 14 | 9 | 0 | +0.000004 | +0.000013 | -0.000001 |
| Y | all 60 | average shift - mean signal | 26 | 27 | 7 | 0 | -0.000000 | +0.000000 | -0.000001 |
| Y | all 60 | J | 41 | 7 | 12 | 0 | +0.000007 | +0.000018 | -0.000001 |
| Y | all 60 | aligned - best shift | 34 | 10 | 16 | 0 | +0.000003 | +0.000008 | -0.000002 |
| Y | all 60 | aligned - west shift | 30 | 13 | 17 | 0 | +0.000003 | +0.000005 | -0.000001 |
| X | all 60 | aligned | 30 | 30 | 0 | 0 | +0.000000 | +0.000000 | +0.000060 |
| X | all 60 | its mean signal | 30 | 30 | 0 | 0 | +0.000000 | +0.000000 | +0.000000 |
| X | all 60 | average shift | 30 | 30 | 0 | 0 | +0.000002 | +0.000002 | -0.000000 |
| X | all 60 | aligned - average shift | 30 | 30 | 0 | 0 | -0.000000 | -0.000000 | +0.000062 |
| X | all 60 | aligned - mean signal | 30 | 30 | 0 | 0 | -0.000000 | +0.000000 | +0.000058 |
| X | all 60 | aligned - blind | 30 | 30 | 0 | 0 | +0.000000 | +0.000000 | +0.000060 |
| X | all 60 | aligned - real map | 30 | 30 | 0 | 0 | +0.000000 | +0.000000 | +0.000060 |
| X | all 60 | average shift - mean signal | 26 | 30 | 4 | 0 | -0.000002 | -0.000000 | -0.000000 |
| X | all 60 | J | 30 | 30 | 0 | 0 | +0.000000 | +0.000000 | +0.000060 |
| X | all 60 | aligned - best shift | 30 | 30 | 0 | 0 | -0.000000 | +0.000000 | +0.000049 |
| X | all 60 | aligned - west shift | 30 | 30 | 0 | 0 | -0.000000 | +0.000000 | +0.000050 |

Averaged over donors first, then over 15 recipients, pp:

| State | Part | Quantity | Effect | Median | Range | + / - | Group medians |
| --- | --- | --- | --- | ---: | --- | --- | --- |
| Y | fraction | aligned | own values | +0.000005 | -0.000013 to +0.000099 | 11/4 | +0.000023 / +0.000001 / +0.000001 |
| Y | fraction | aligned | donor values | +0.000026 | -0.000007 to +0.000096 | 14/1 | +0.000019 / +0.000033 / +0.000001 |
| Y | fraction | aligned | own minus donor | -0.000002 | -0.000109 to +0.000037 | 6/9 | +0.000004 / -0.000027 / +0.000001 |
| Y | fraction | its mean signal | own values | -0.000008 | -0.000018 to +0.000056 | 6/9 | -0.000011 / +0.000009 / -0.000017 |
| Y | fraction | its mean signal | donor values | -0.000008 | -0.000018 to +0.000056 | 6/9 | -0.000011 / +0.000009 / -0.000017 |
| Y | fraction | its mean signal | own minus donor | -0.000000 | -0.000000 to +0.000000 | 6/9 | -0.000000 / +0.000000 / -0.000000 |
| Y | fraction | average shift | own values | -0.000006 | -0.000018 to +0.000192 | 7/8 | -0.000006 / +0.000009 / -0.000013 |
| Y | fraction | average shift | donor values | -0.000004 | -0.000021 to +0.000182 | 7/8 | -0.000013 / +0.000010 / -0.000010 |
| Y | fraction | average shift | own minus donor | -0.000001 | -0.000006 to +0.000061 | 5/10 | +0.000010 / -0.000004 / -0.000001 |
| Y | fraction | aligned - average shift | own values | +0.000008 | -0.000109 to +0.000041 | 11/4 | +0.000008 / +0.000003 / +0.000012 |
| Y | fraction | aligned - average shift | donor values | +0.000014 | -0.000136 to +0.000061 | 13/2 | +0.000025 / +0.000032 / +0.000007 |
| Y | fraction | aligned - average shift | own minus donor | -0.000002 | -0.000103 to +0.000028 | 6/9 | +0.000001 / -0.000021 / +0.000001 |
| Y | fraction | aligned - mean signal | own values | +0.000014 | -0.000058 to +0.000098 | 13/2 | +0.000034 / +0.000003 / +0.000015 |
| Y | fraction | aligned - mean signal | donor values | +0.000025 | +0.000001 to +0.000060 | 15/0 | +0.000030 / +0.000031 / +0.000017 |
| Y | fraction | aligned - mean signal | own minus donor | -0.000002 | -0.000109 to +0.000037 | 6/9 | +0.000005 / -0.000027 / +0.000001 |
| Y | fraction | aligned - blind | own values | +0.000005 | -0.000013 to +0.000099 | 11/4 | +0.000023 / +0.000001 / +0.000001 |
| Y | fraction | aligned - blind | donor values | +0.000026 | -0.000007 to +0.000096 | 14/1 | +0.000019 / +0.000033 / +0.000001 |
| Y | fraction | aligned - blind | own minus donor | -0.000002 | -0.000109 to +0.000037 | 6/9 | +0.000004 / -0.000027 / +0.000001 |
| Y | fraction | aligned - real map | own values | +0.000005 | -0.000013 to +0.000099 | 11/4 | +0.000023 / +0.000001 / +0.000001 |
| Y | fraction | aligned - real map | donor values | +0.000026 | -0.000007 to +0.000096 | 14/1 | +0.000019 / +0.000033 / +0.000001 |
| Y | fraction | aligned - real map | own minus donor | -0.000002 | -0.000109 to +0.000037 | 6/9 | +0.000004 / -0.000027 / +0.000001 |
| Y | fraction | average shift - mean signal | own values | +0.000000 | -0.000016 to +0.000206 | 8/7 | +0.000006 / -0.000005 / +0.000003 |
| Y | fraction | average shift - mean signal | donor values | +0.000001 | -0.000010 to +0.000197 | 8/7 | -0.000000 / -0.000001 / +0.000004 |
| Y | fraction | average shift - mean signal | own minus donor | -0.000001 | -0.000007 to +0.000060 | 5/10 | +0.000010 / -0.000004 / -0.000001 |
| Y | fraction | J | own values | +0.000012 | -0.000013 to +0.000098 | 13/2 | +0.000034 / +0.000003 / +0.000015 |
| Y | fraction | J | donor values | +0.000025 | +0.000001 to +0.000096 | 15/0 | +0.000030 / +0.000031 / +0.000017 |
| Y | fraction | J | own minus donor | -0.000001 | -0.000109 to +0.000037 | 6/9 | +0.000005 / -0.000027 / +0.000001 |
| Y | fraction | aligned - best shift | own values | +0.000007 | -0.000069 to +0.000039 | 10/5 | +0.000008 / -0.000000 / +0.000013 |
| Y | fraction | aligned - best shift | donor values | +0.000023 | -0.000100 to +0.000054 | 13/2 | +0.000023 / +0.000027 / +0.000013 |
| Y | fraction | aligned - best shift | own minus donor | -0.000002 | -0.000099 to +0.000031 | 6/9 | +0.000002 / -0.000028 / +0.000001 |
| Y | fraction | aligned - west shift | own values | +0.000006 | -0.000134 to +0.000040 | 11/4 | +0.000008 / +0.000003 / +0.000007 |
| Y | fraction | aligned - west shift | donor values | +0.000018 | -0.000153 to +0.000054 | 12/3 | +0.000026 / +0.000028 / +0.000006 |
| Y | fraction | aligned - west shift | own minus donor | -0.000001 | -0.000099 to +0.000019 | 7/8 | +0.000010 / -0.000022 / +0.000001 |
| Y | packing | aligned | own values | +0.000032 | -0.000132 to +0.000209 | 9/6 | +0.000090 / -0.000017 / -0.000027 |
| Y | packing | aligned | donor values | +0.000019 | -0.000110 to +0.000245 | 9/6 | +0.000025 / -0.000000 / -0.000027 |
| Y | packing | aligned | own minus donor | +0.000003 | -0.000036 to +0.000083 | 9/6 | +0.000072 / -0.000022 / +0.000003 |
| Y | packing | aligned - average shift | own values | -0.000007 | -0.000122 to +0.000132 | 7/8 | +0.000107 / -0.000011 / -0.000007 |
| Y | packing | aligned - average shift | donor values | +0.000005 | -0.000160 to +0.000126 | 9/6 | +0.000054 / +0.000005 / -0.000008 |
| Y | packing | aligned - average shift | own minus donor | +0.000004 | -0.000035 to +0.000073 | 10/5 | +0.000043 / -0.000016 / +0.000004 |
| Y | packing | aligned - mean signal | own values | +0.000010 | -0.000043 to +0.000112 | 9/6 | +0.000099 / -0.000017 / -0.000003 |
| Y | packing | aligned - mean signal | donor values | +0.000006 | -0.000022 to +0.000095 | 9/6 | +0.000033 / +0.000006 / -0.000003 |
| Y | packing | aligned - mean signal | own minus donor | +0.000003 | -0.000036 to +0.000083 | 9/6 | +0.000072 / -0.000022 / +0.000003 |
| Y | overlap | aligned | own values | -0.000016 | -0.000223 to +0.000131 | 6/9 | -0.000074 / +0.000023 / +0.000019 |
| Y | overlap | aligned | donor values | +0.000008 | -0.000149 to +0.000149 | 8/7 | -0.000000 / +0.000026 / +0.000020 |
| Y | overlap | aligned | own minus donor | -0.000008 | -0.000087 to -0.000001 | 0/15 | -0.000067 / -0.000008 / -0.000004 |
| Y | overlap | aligned - average shift | own values | -0.000007 | -0.000132 to +0.000054 | 7/8 | -0.000091 / +0.000010 / +0.000014 |
| Y | overlap | aligned - average shift | donor values | +0.000014 | -0.000065 to +0.000073 | 9/6 | -0.000024 / +0.000014 / +0.000015 |
| Y | overlap | aligned - average shift | own minus donor | -0.000008 | -0.000074 to -0.000001 | 0/15 | -0.000063 / -0.000008 / -0.000005 |
| Y | overlap | aligned - mean signal | own values | -0.000007 | -0.000118 to +0.000050 | 6/9 | -0.000077 / +0.000010 / +0.000013 |
| Y | overlap | aligned - mean signal | donor values | +0.000008 | -0.000044 to +0.000068 | 10/5 | +0.000003 / +0.000014 / +0.000014 |
| Y | overlap | aligned - mean signal | own minus donor | -0.000008 | -0.000088 to -0.000001 | 0/15 | -0.000068 / -0.000008 / -0.000005 |
| X | fraction | aligned | own values | -0.000060 | -0.000862 to +0.001061 | 6/9 | +0.000015 / -0.000289 / -0.000509 |
| X | fraction | aligned | donor values | -0.000112 | -0.001649 to +0.000657 | 5/10 | +0.000001 / -0.000575 / -0.001004 |
| X | fraction | aligned | own minus donor | +0.000202 | +0.000007 to +0.000788 | 15/0 | +0.000011 / +0.000286 / +0.000404 |
| X | fraction | its mean signal | own values | -0.000043 | -0.000745 to +0.000479 | 6/9 | +0.000009 / -0.000185 / -0.000392 |
| X | fraction | its mean signal | donor values | -0.000043 | -0.000749 to +0.000475 | 6/9 | +0.000009 / -0.000187 / -0.000394 |
| X | fraction | its mean signal | own minus donor | +0.000002 | +0.000000 to +0.000004 | 15/0 | +0.000000 / +0.000003 / +0.000002 |
| X | fraction | average shift | own values | -0.000045 | -0.000742 to +0.000507 | 6/9 | +0.000009 / -0.000180 / -0.000446 |
| X | fraction | average shift | donor values | -0.000046 | -0.000875 to +0.000495 | 7/8 | +0.000008 / -0.000146 / -0.000645 |
| X | fraction | average shift | own minus donor | +0.000001 | -0.000059 to +0.000199 | 8/7 | -0.000001 / -0.000034 / +0.000160 |
| X | fraction | aligned - average shift | own values | -0.000016 | -0.000153 to +0.000554 | 6/9 | +0.000006 / -0.000109 / -0.000063 |
| X | fraction | aligned - average shift | donor values | -0.000123 | -0.000966 to +0.000162 | 4/11 | -0.000007 / -0.000429 / -0.000359 |
| X | fraction | aligned - average shift | own minus donor | +0.000196 | +0.000008 to +0.000847 | 15/0 | +0.000013 / +0.000320 / +0.000295 |
| X | fraction | aligned - mean signal | own values | -0.000018 | -0.000293 to +0.000582 | 6/9 | +0.000006 / -0.000104 / -0.000117 |
| X | fraction | aligned - mean signal | donor values | -0.000085 | -0.000900 to +0.000182 | 4/11 | -0.000007 / -0.000388 / -0.000609 |
| X | fraction | aligned - mean signal | own minus donor | +0.000200 | +0.000007 to +0.000784 | 15/0 | +0.000011 / +0.000284 / +0.000399 |
| X | fraction | aligned - blind | own values | -0.000060 | -0.000862 to +0.001061 | 6/9 | +0.000015 / -0.000289 / -0.000509 |
| X | fraction | aligned - blind | donor values | -0.000112 | -0.001649 to +0.000657 | 5/10 | +0.000001 / -0.000575 / -0.001004 |
| X | fraction | aligned - blind | own minus donor | +0.000202 | +0.000007 to +0.000788 | 15/0 | +0.000011 / +0.000286 / +0.000404 |
| X | fraction | aligned - real map | own values | -0.000060 | -0.000862 to +0.001061 | 6/9 | +0.000015 / -0.000289 / -0.000509 |
| X | fraction | aligned - real map | donor values | -0.000112 | -0.001649 to +0.000657 | 5/10 | +0.000001 / -0.000575 / -0.001004 |
| X | fraction | aligned - real map | own minus donor | +0.000202 | +0.000007 to +0.000788 | 15/0 | +0.000011 / +0.000286 / +0.000404 |
| X | fraction | average shift - mean signal | own values | -0.000002 | -0.000140 to +0.000028 | 6/9 | -0.000002 / -0.000000 / -0.000053 |
| X | fraction | average shift - mean signal | donor values | -0.000000 | -0.000303 to +0.000066 | 6/9 | -0.000001 / +0.000028 / -0.000215 |
| X | fraction | average shift - mean signal | own minus donor | +0.000001 | -0.000063 to +0.000197 | 8/7 | -0.000002 / -0.000036 / +0.000158 |
| X | fraction | J | own values | -0.000060 | -0.000862 to +0.001061 | 6/9 | +0.000015 / -0.000289 / -0.000509 |
| X | fraction | J | donor values | -0.000112 | -0.001649 to +0.000657 | 5/10 | +0.000001 / -0.000575 / -0.001004 |
| X | fraction | J | own minus donor | +0.000202 | +0.000007 to +0.000788 | 15/0 | +0.000011 / +0.000286 / +0.000404 |
| X | fraction | aligned - best shift | own values | -0.000012 | -0.000132 to +0.000516 | 6/9 | +0.000005 / -0.000098 / -0.000008 |
| X | fraction | aligned - best shift | donor values | -0.000085 | -0.000943 to +0.000149 | 4/11 | -0.000007 / -0.000392 / -0.000108 |
| X | fraction | aligned - best shift | own minus donor | +0.000097 | +0.000007 to +0.000826 | 15/0 | +0.000012 / +0.000294 / +0.000174 |
| X | fraction | aligned - west shift | own values | -0.000012 | -0.000177 to +0.000581 | 6/9 | +0.000006 / -0.000119 / -0.000008 |
| X | fraction | aligned - west shift | donor values | -0.000085 | -0.000984 to +0.000168 | 4/11 | -0.000007 / -0.000466 / -0.000102 |
| X | fraction | aligned - west shift | own minus donor | +0.000090 | +0.000007 to +0.000863 | 15/0 | +0.000012 / +0.000347 / +0.000174 |
| X | packing | aligned | own values | -0.000064 | -0.000917 to +0.001171 | 6/9 | +0.000015 / -0.000314 / -0.000531 |
| X | packing | aligned | donor values | -0.000124 | -0.001701 to +0.000735 | 5/10 | +0.000001 / -0.000620 / -0.001039 |
| X | packing | aligned | own minus donor | +0.000218 | +0.000007 to +0.000811 | 15/0 | +0.000012 / +0.000306 / +0.000436 |
| X | packing | aligned - average shift | own values | -0.000017 | -0.000165 to +0.000576 | 6/9 | +0.000006 / -0.000118 / -0.000066 |
| X | packing | aligned - average shift | donor values | -0.000127 | -0.001001 to +0.000172 | 4/11 | -0.000008 / -0.000461 / -0.000371 |
| X | packing | aligned - average shift | own minus donor | +0.000211 | +0.000009 to +0.000877 | 15/0 | +0.000014 / +0.000343 / +0.000305 |
| X | packing | aligned - mean signal | own values | -0.000019 | -0.000316 to +0.000634 | 6/9 | +0.000006 / -0.000113 / -0.000120 |
| X | packing | aligned - mean signal | donor values | -0.000087 | -0.000927 to +0.000204 | 4/11 | -0.000008 / -0.000416 / -0.000626 |
| X | packing | aligned - mean signal | own minus donor | +0.000216 | +0.000007 to +0.000806 | 15/0 | +0.000012 / +0.000304 / +0.000430 |
| X | overlap | aligned | own values | +0.000004 | -0.000111 to +0.000054 | 9/6 | -0.000001 / +0.000025 / +0.000022 |
| X | overlap | aligned | donor values | +0.000012 | -0.000095 to +0.000087 | 11/4 | +0.000000 / +0.000045 / +0.000036 |
| X | overlap | aligned | own minus donor | -0.000013 | -0.000033 to +0.000003 | 1/14 | -0.000001 / -0.000020 / -0.000016 |
| X | overlap | aligned - average shift | own values | +0.000001 | -0.000022 to +0.000012 | 9/6 | -0.000000 / +0.000004 / +0.000002 |
| X | overlap | aligned - average shift | donor values | +0.000012 | -0.000010 to +0.000038 | 11/4 | +0.000001 / +0.000032 / +0.000013 |
| X | overlap | aligned - average shift | own minus donor | -0.000010 | -0.000031 to -0.000001 | 0/15 | -0.000001 / -0.000023 / -0.000012 |
| X | overlap | aligned - mean signal | own values | +0.000001 | -0.000052 to +0.000023 | 9/6 | -0.000000 / +0.000004 / +0.000003 |
| X | overlap | aligned - mean signal | donor values | +0.000012 | -0.000022 to +0.000056 | 11/4 | +0.000001 / +0.000027 / +0.000017 |
| X | overlap | aligned - mean signal | own minus donor | -0.000013 | -0.000033 to +0.000008 | 1/14 | -0.000001 / -0.000020 / -0.000016 |

### OD levels, contrasts and components

Donor averages, then 15 recipients, pp.

| State | Quantity | Median | Range | + / - | Group medians |
| --- | --- | ---: | --- | --- | --- |
| Y | aligned | +0.605277 | +0.253931 to +0.832864 | 15/0 | +0.372478 / +0.605277 / +0.736796 |
| Y | its mean signal | +0.604827 | +0.253821 to +0.832449 | 15/0 | +0.372324 / +0.604827 / +0.736331 |
| Y | average shift | +0.604757 | +0.253806 to +0.832360 | 15/0 | +0.372323 / +0.604757 / +0.736307 |
| Y | aligned - average shift | +0.000433 | +0.000125 to +0.000573 | 15/0 | +0.000155 / +0.000444 / +0.000489 |
| Y | aligned - mean signal | +0.000346 | -0.000317 to +0.000484 | 13/2 | +0.000110 / +0.000383 / +0.000414 |
| Y | aligned - blind | +0.002039 | +0.000317 to +0.004625 | 15/0 | +0.000720 / +0.003051 / +0.001517 |
| Y | aligned - real map | +0.000109 | -0.000559 to +0.000217 | 12/3 | -0.000005 / +0.000137 / +0.000165 |
| Y | average shift - mean signal | -0.000072 | -0.000591 to -0.000001 | 0/15 | -0.000015 / -0.000070 / -0.000089 |
| Y | J | +0.000317 | -0.000317 to +0.000484 | 13/2 | +0.000110 / +0.000381 / +0.000414 |
| Y | aligned - best shift | +0.000380 | +0.000118 to +0.000532 | 15/0 | +0.000154 / +0.000398 / +0.000451 |
| Y | aligned - west shift | +0.000407 | +0.000127 to +0.000555 | 15/0 | +0.000154 / +0.000413 / +0.000479 |
| X | aligned | +0.585241 | +0.365617 to +0.722583 | 15/0 | +0.529550 / +0.548313 / +0.713350 |
| X | its mean signal | +0.583983 | +0.365250 to +0.721767 | 15/0 | +0.528875 / +0.547165 / +0.711961 |
| X | average shift | +0.584185 | +0.365251 to +0.722080 | 15/0 | +0.528980 / +0.547176 / +0.712675 |
| X | aligned - average shift | +0.000570 | -0.000173 to +0.001136 | 14/1 | +0.000570 / +0.000452 / +0.000633 |
| X | aligned - mean signal | +0.000696 | -0.000252 to +0.001389 | 14/1 | +0.000529 / +0.000465 / +0.000856 |
| X | aligned - blind | -0.019702 | -0.021229 to -0.008938 | 0/15 | -0.018680 / -0.019179 / -0.020726 |
| X | aligned - real map | +0.000695 | -0.000377 to +0.001589 | 14/1 | +0.000312 / +0.000929 / +0.000807 |
| X | average shift - mean signal | +0.000105 | -0.000145 to +0.000715 | 12/3 | +0.000028 / +0.000011 / +0.000301 |
| X | J | -0.019702 | -0.021229 to -0.008938 | 0/15 | -0.018680 / -0.019179 / -0.020726 |
| X | aligned - best shift | +0.000412 | -0.000228 to +0.000997 | 14/1 | +0.000412 / +0.000444 / +0.000240 |
| X | aligned - west shift | +0.000455 | -0.000228 to +0.001253 | 14/1 | +0.000549 / +0.000455 / +0.000242 |

OD aligned reading against six references, packing and overlap:

| State | Against | Packing median, pp | + / - | Overlap median, pp | + / - |
| --- | --- | ---: | --- | ---: | --- |
| Y | average shift | +0.000614 | 15/0 | -0.000180 | 1/14 |
| Y | mean signal | +0.000494 | 13/2 | -0.000177 | 2/13 |
| Y | real map | +0.000053 | 8/7 | +0.000057 | 13/2 |
| Y | OO aligned | -0.000032 | 6/9 | +0.000016 | 9/6 |
| Y | DD aligned | +0.000041 | 10/5 | -0.000009 | 7/8 |
| Y | DO aligned | +0.000021 | 10/5 | -0.000026 | 5/10 |
| X | average shift | +0.000619 | 14/1 | -0.000066 | 0/15 |
| X | mean signal | +0.000735 | 14/1 | -0.000092 | 0/15 |
| X | real map | +0.000731 | 14/1 | -0.000102 | 0/15 |
| X | OO aligned | +0.000064 | 9/6 | -0.000004 | 6/9 |
| X | DD aligned | -0.000087 | 4/11 | +0.000008 | 9/6 |
| X | DO aligned | -0.000010 | 6/9 | +0.000000 | 8/7 |

| State | Movement forecast error, pp | Predicting zero, pp | Signs right |
| --- | ---: | ---: | ---: |
| Y | 0.000007 | 0.000382 | 15/15 |
| X | 0.000067 | 0.000619 | 15/15 |

### Totals and similarity

Gap: mean absolute difference between sorted OD and sorted OO cue values. Correlations: aligned OD cue.

| Recipient | Donor | Y: own total | Y: donor total | Y: scale | Y: gap | Y: r body | Y: r food | X: own total | X: donor total | X: scale | X: gap | X: r body | X: r food |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 51 | 52 | 384.1732 | 390.1262 | 1.015496 | 0.000363 | -0.994 | +0.986 | 270.3149 | 278.9277 | 1.031862 | 0.000526 | -0.784 | +0.218 |
| 51 | 53 | 384.1732 | 291.4936 | 0.758756 | 0.005657 | -0.994 | +0.986 | 270.3149 | 273.7430 | 1.012682 | 0.000209 | -0.784 | +0.218 |
| 51 | 54 | 384.1732 | 395.0711 | 1.028367 | 0.000665 | -0.994 | +0.986 | 270.3149 | 277.2553 | 1.025676 | 0.000424 | -0.784 | +0.218 |
| 51 | 55 | 384.1732 | 304.8605 | 0.793550 | 0.004841 | -0.994 | +0.986 | 270.3149 | 265.2592 | 0.981297 | 0.000309 | -0.784 | +0.218 |
| 52 | 51 | 390.1262 | 384.1732 | 0.984741 | 0.000363 | -0.984 | +0.939 | 278.9277 | 270.3149 | 0.969122 | 0.000526 | -0.691 | +0.222 |
| 52 | 53 | 390.1262 | 291.4936 | 0.747178 | 0.006020 | -0.984 | +0.939 | 278.9277 | 273.7430 | 0.981412 | 0.000316 | -0.691 | +0.222 |
| 52 | 54 | 390.1262 | 395.0711 | 1.012675 | 0.000302 | -0.984 | +0.939 | 278.9277 | 277.2553 | 0.994004 | 0.000102 | -0.691 | +0.222 |
| 52 | 55 | 390.1262 | 304.8605 | 0.781441 | 0.005204 | -0.984 | +0.939 | 278.9277 | 265.2592 | 0.950996 | 0.000834 | -0.691 | +0.222 |
| 53 | 51 | 291.4936 | 384.1732 | 1.317947 | 0.005657 | -0.749 | +0.546 | 273.7430 | 270.3149 | 0.987477 | 0.000209 | -0.877 | +0.375 |
| 53 | 52 | 291.4936 | 390.1262 | 1.338370 | 0.006020 | -0.749 | +0.546 | 273.7430 | 278.9277 | 1.018940 | 0.000316 | -0.877 | +0.375 |
| 53 | 54 | 291.4936 | 395.0711 | 1.355334 | 0.006322 | -0.749 | +0.546 | 273.7430 | 277.2553 | 1.012831 | 0.000214 | -0.877 | +0.375 |
| 53 | 55 | 291.4936 | 304.8605 | 1.045857 | 0.000816 | -0.749 | +0.546 | 273.7430 | 265.2592 | 0.969008 | 0.000518 | -0.877 | +0.375 |
| 54 | 51 | 395.0711 | 384.1732 | 0.972415 | 0.000665 | -0.967 | +0.873 | 277.2553 | 270.3149 | 0.974967 | 0.000424 | -0.664 | +0.025 |
| 54 | 52 | 395.0711 | 390.1262 | 0.987483 | 0.000302 | -0.967 | +0.873 | 277.2553 | 278.9277 | 1.006032 | 0.000102 | -0.664 | +0.025 |
| 54 | 53 | 395.0711 | 291.4936 | 0.737826 | 0.006322 | -0.967 | +0.873 | 277.2553 | 273.7430 | 0.987332 | 0.000214 | -0.664 | +0.025 |
| 54 | 55 | 395.0711 | 304.8605 | 0.771660 | 0.005506 | -0.967 | +0.873 | 277.2553 | 265.2592 | 0.956732 | 0.000732 | -0.664 | +0.025 |
| 55 | 51 | 304.8605 | 384.1732 | 1.260160 | 0.004841 | -0.858 | +0.696 | 265.2592 | 270.3149 | 1.019059 | 0.000309 | -0.964 | +0.670 |
| 55 | 52 | 304.8605 | 390.1262 | 1.279687 | 0.005204 | -0.858 | +0.696 | 265.2592 | 278.9277 | 1.051529 | 0.000834 | -0.964 | +0.670 |
| 55 | 53 | 304.8605 | 291.4936 | 0.956154 | 0.000816 | -0.858 | +0.696 | 265.2592 | 273.7430 | 1.031983 | 0.000518 | -0.964 | +0.670 |
| 55 | 54 | 304.8605 | 395.0711 | 1.295908 | 0.005506 | -0.858 | +0.696 | 265.2592 | 277.2553 | 1.045224 | 0.000732 | -0.964 | +0.670 |
| 56 | 57 | 305.3510 | 248.2276 | 0.812926 | 0.003487 | -0.956 | +0.891 | 285.6150 | 252.7039 | 0.884771 | 0.002009 | -0.674 | -0.073 |
| 56 | 58 | 305.3510 | 255.7819 | 0.837665 | 0.003025 | -0.956 | +0.891 | 285.6150 | 340.8172 | 1.193275 | 0.003369 | -0.674 | -0.073 |
| 56 | 59 | 305.3510 | 260.9056 | 0.854445 | 0.002713 | -0.956 | +0.891 | 285.6150 | 276.2843 | 0.967331 | 0.000570 | -0.674 | -0.073 |
| 56 | 60 | 305.3510 | 270.2541 | 0.885061 | 0.002142 | -0.956 | +0.891 | 285.6150 | 269.9228 | 0.945058 | 0.000958 | -0.674 | -0.073 |
| 57 | 56 | 248.2276 | 305.3510 | 1.230125 | 0.003487 | -0.948 | +0.886 | 252.7039 | 285.6150 | 1.130236 | 0.002009 | -0.888 | +0.566 |
| 57 | 58 | 248.2276 | 255.7819 | 1.030433 | 0.000461 | -0.948 | +0.886 | 252.7039 | 340.8172 | 1.348682 | 0.005378 | -0.888 | +0.566 |
| 57 | 59 | 248.2276 | 260.9056 | 1.051074 | 0.000774 | -0.948 | +0.886 | 252.7039 | 276.2843 | 1.093312 | 0.001439 | -0.888 | +0.566 |
| 57 | 60 | 248.2276 | 270.2541 | 1.088735 | 0.001344 | -0.948 | +0.886 | 252.7039 | 269.9228 | 1.068139 | 0.001051 | -0.888 | +0.566 |
| 58 | 56 | 255.7819 | 305.3510 | 1.193794 | 0.003025 | -0.934 | +0.863 | 340.8172 | 285.6150 | 0.838030 | 0.003369 | -0.768 | +0.348 |
| 58 | 57 | 255.7819 | 248.2276 | 0.970466 | 0.000461 | -0.934 | +0.863 | 340.8172 | 252.7039 | 0.741465 | 0.005378 | -0.768 | +0.348 |
| 58 | 59 | 255.7819 | 260.9056 | 1.020031 | 0.000313 | -0.934 | +0.863 | 340.8172 | 276.2843 | 0.810653 | 0.003939 | -0.768 | +0.348 |
| 58 | 60 | 255.7819 | 270.2541 | 1.056580 | 0.000883 | -0.934 | +0.863 | 340.8172 | 269.9228 | 0.791987 | 0.004327 | -0.768 | +0.348 |
| 59 | 56 | 260.9056 | 305.3510 | 1.170351 | 0.002713 | -0.904 | +0.827 | 276.2843 | 285.6150 | 1.033772 | 0.000570 | -0.748 | +0.195 |
| 59 | 57 | 260.9056 | 248.2276 | 0.951408 | 0.000774 | -0.904 | +0.827 | 276.2843 | 252.7039 | 0.914652 | 0.001439 | -0.748 | +0.195 |
| 59 | 58 | 260.9056 | 255.7819 | 0.980362 | 0.000313 | -0.904 | +0.827 | 276.2843 | 340.8172 | 1.233574 | 0.003939 | -0.748 | +0.195 |
| 59 | 60 | 260.9056 | 270.2541 | 1.035831 | 0.000571 | -0.904 | +0.827 | 276.2843 | 269.9228 | 0.976975 | 0.000388 | -0.748 | +0.195 |
| 60 | 56 | 270.2541 | 305.3510 | 1.129866 | 0.002142 | -0.948 | +0.856 | 269.9228 | 285.6150 | 1.058136 | 0.000958 | -0.722 | +0.204 |
| 60 | 57 | 270.2541 | 248.2276 | 0.918497 | 0.001344 | -0.948 | +0.856 | 269.9228 | 252.7039 | 0.936208 | 0.001051 | -0.722 | +0.204 |
| 60 | 58 | 270.2541 | 255.7819 | 0.946450 | 0.000883 | -0.948 | +0.856 | 269.9228 | 340.8172 | 1.262647 | 0.004327 | -0.722 | +0.204 |
| 60 | 59 | 270.2541 | 260.9056 | 0.965408 | 0.000571 | -0.948 | +0.856 | 269.9228 | 276.2843 | 1.023568 | 0.000388 | -0.722 | +0.204 |
| 61 | 62 | 247.0645 | 271.5028 | 1.098915 | 0.001492 | -0.982 | +0.943 | 249.8335 | 277.3344 | 1.110077 | 0.001679 | -0.897 | +0.492 |
| 61 | 63 | 247.0645 | 257.8526 | 1.043665 | 0.000658 | -0.982 | +0.943 | 249.8335 | 246.2381 | 0.985609 | 0.000219 | -0.897 | +0.492 |
| 61 | 64 | 247.0645 | 250.8232 | 1.015213 | 0.000229 | -0.982 | +0.943 | 249.8335 | 248.7004 | 0.995465 | 0.000069 | -0.897 | +0.492 |
| 61 | 65 | 247.0645 | 251.7775 | 1.019076 | 0.000288 | -0.982 | +0.943 | 249.8335 | 332.2930 | 1.330058 | 0.005033 | -0.897 | +0.492 |
| 62 | 61 | 271.5028 | 247.0645 | 0.909989 | 0.001492 | -0.947 | +0.875 | 277.3344 | 249.8335 | 0.900839 | 0.001679 | -0.691 | +0.156 |
| 62 | 63 | 271.5028 | 257.8526 | 0.949723 | 0.000833 | -0.947 | +0.875 | 277.3344 | 246.2381 | 0.887875 | 0.001898 | -0.691 | +0.156 |
| 62 | 64 | 271.5028 | 250.8232 | 0.923833 | 0.001262 | -0.947 | +0.875 | 277.3344 | 248.7004 | 0.896753 | 0.001748 | -0.691 | +0.156 |
| 62 | 65 | 271.5028 | 251.7775 | 0.927348 | 0.001204 | -0.947 | +0.875 | 277.3344 | 332.2930 | 1.198167 | 0.003354 | -0.691 | +0.156 |
| 63 | 61 | 257.8526 | 247.0645 | 0.958162 | 0.000658 | -0.896 | +0.763 | 246.2381 | 249.8335 | 1.014601 | 0.000219 | -0.807 | +0.116 |
| 63 | 62 | 257.8526 | 271.5028 | 1.052938 | 0.000833 | -0.896 | +0.763 | 246.2381 | 277.3344 | 1.126285 | 0.001898 | -0.807 | +0.116 |
| 63 | 64 | 257.8526 | 250.8232 | 0.972739 | 0.000429 | -0.896 | +0.763 | 246.2381 | 248.7004 | 1.010000 | 0.000150 | -0.807 | +0.116 |
| 63 | 65 | 257.8526 | 251.7775 | 0.976440 | 0.000371 | -0.896 | +0.763 | 246.2381 | 332.2930 | 1.349478 | 0.005252 | -0.807 | +0.116 |
| 64 | 61 | 250.8232 | 247.0645 | 0.985015 | 0.000229 | -0.955 | +0.841 | 248.7004 | 249.8335 | 1.004556 | 0.000069 | -0.912 | +0.487 |
| 64 | 62 | 250.8232 | 271.5028 | 1.082447 | 0.001262 | -0.955 | +0.841 | 248.7004 | 277.3344 | 1.115134 | 0.001748 | -0.912 | +0.487 |
| 64 | 63 | 250.8232 | 257.8526 | 1.028025 | 0.000429 | -0.955 | +0.841 | 248.7004 | 246.2381 | 0.990099 | 0.000150 | -0.912 | +0.487 |
| 64 | 65 | 250.8232 | 251.7775 | 1.003805 | 0.000058 | -0.955 | +0.841 | 248.7004 | 332.2930 | 1.336117 | 0.005102 | -0.912 | +0.487 |
| 65 | 61 | 251.7775 | 247.0645 | 0.981281 | 0.000288 | -0.952 | +0.861 | 332.2930 | 249.8335 | 0.751847 | 0.005033 | -0.909 | +0.525 |
| 65 | 62 | 251.7775 | 271.5028 | 1.078344 | 0.001204 | -0.952 | +0.861 | 332.2930 | 277.3344 | 0.834608 | 0.003354 | -0.909 | +0.525 |
| 65 | 63 | 251.7775 | 257.8526 | 1.024129 | 0.000371 | -0.952 | +0.861 | 332.2930 | 246.2381 | 0.741027 | 0.005252 | -0.909 | +0.525 |
| 65 | 64 | 251.7775 | 250.8232 | 0.996210 | 0.000058 | -0.952 | +0.861 | 332.2930 | 248.7004 | 0.748437 | 0.005102 | -0.909 | +0.525 |
