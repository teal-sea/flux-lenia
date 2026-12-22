# Can a cue made from the body stand in for the home food map? Result

**Not by the rule set in advance. The registered claim is not supported: 10 of 15 seeds, where 12 were
needed, and 0 of 5 in one group, where 3 were needed.** All 10 seeds that passed are the pulse and
density groups, 5 of 5 in each. None of the 5 reversal seeds passed.

**What the 15 seeds do show.** A map built only from the body's own density, dense places marked as
poor in food, fed Y bodies more when it was lined up with the body than when it was moved: 15 of 15
seeds by sign, 13 beyond the floor, median +0.000496 percentage points (pp). It did at least as well as
the real food map, within the floor, in 13 seeds, and beat it beyond the floor in 10 (median +0.000265
pp). Moved copies lost that benefit on average in all 15.

**Where it failed.** In reversal seeds 51, 52 and 54 the aligned cue beat its mean signal by only
0.000042 to 0.000092 pp, under the 0.0001 pp floor. In 53 and 55 it did worse than its own mean
signal and worse than the real map. These bodies spent their first 150000 steps with sensing off. This
study does not test whether that is the reason.

**As at home before, the gain over moved copies is in packing, not in reaching food.** Packing favors
the aligned mirror in 15 of 15 Y seeds. The placement term (overlap) goes the other way in 11 of 15.

All validity checks passed. One forecast freeze, one measurement, no repeats. Rules:
[PROTOCOL.md](PROTOCOL.md). These are single meals from 30 saved states used in earlier studies.

## How to read it
The food that is eaten never moves. Only the map given to the food sensor changes.

- X: history ended with sensing off. Y: ended with sensing on. 15 seeds, one X and one Y each.
- *mirror*: 16384 fixed values from 0.012 to 0.021, given out by density rank, densest gets the lowest.
  *hist*: the same with the sorted values of the real food map. *same-direction* (`direct`): the
  fixed values with densest highest. *shifted*: the cue moved by 32 cells north, east, south or west.
  *mean signal*: the average of each sensor feature, no pattern. *blind*: no food sensing.
- J is the smallest of three gains for the aligned cue: over its average shifted copy, over its mean
  signal, over blind.
- Differences are pp of the food present. The floor is 0.0001 pp. Counts read total
  (reversal/pulse/density). The rule asks for 12 of 15 and 3 of 5 in each group.

## Registered answers

| Question | Result | Rule met |
| --- | --- | --- |
| **Primary: all three parts together, Y, mirror** | 10/15 (0/5/5) | **no** |
| Part 1: J > floor | 10/15 (0/5/5), median +0.000430 pp; J is positive in 13 | no |
| Part 2: no more than the floor below the real map | 13/15 (3/5/5) | yes |
| Part 3: shifted copies do not beat the mean signal beyond the floor | 15/15 (5/5/5) | yes |
| Primary successes where the real map also helps beyond the floor | 9/15 (0/4/5) | no |
| Same rule, Y, hist (sensitivity check) | 13/15 (3/5/5) | yes, but it is not the primary |
| Same rule, X, mirror and hist | 0/15 and 0/15: every sensed arm does far worse than blind | no |
| Wager: aligned mirror beats its average shifted copy, Y | 15/15 by sign, 13/15 (3/5/5) beyond the floor | direction as wagered |
| Movement forecast of aligned minus shifted, Y, mirror | 15/15 signs, mean error 0.000005 pp against 0.000441 for predicting zero | yes |

The hist result cannot rescue the primary. That cue is given the full list of real food values, so it
is not made from the body alone, and it was registered as a sensitivity check.

## What else was seen
- **Medians over blind in Y:** aligned mirror +0.002171 pp, real map +0.001882, mean signal of the
  mirror +0.001598, average shifted mirror +0.001533, same-direction map +0.000817. Most of the
  sensing gain comes without a correctly placed pattern.
- **Polarity.** The same values placed the other way round did worse than their own mean signal in 15
  of 15 Y seeds, 12 beyond the floor. The aligned mirror beat that map in 15 of 15. So a strong signal
  locked to the body is not enough; direction matters for this pair of maps. No other body-locked
  pattern was tried.
- **Best of four shifts.** The aligned mirror also beat the best single shifted copy in 15 of 15 Y
  seeds, 12 beyond the floor.
- **Against the real map.** Overlap favors the mirror in 15 of 15 Y seeds; packing splits 8 to 7.
- **X.** The aligned mirror beat its shifted copies in 14 of 15 X seeds and the real map in 14 of 15,
  and still lost to blind in all 15, by a median of 0.019071 pp.

## Limits
- **The mirror looks like the real food.** Its correlation with the real food map in Y is +0.742 in the
  median (+0.498 to +0.855). The results cannot separate "the body's density is the useful signal" from
  "a map shaped like the real food is the useful signal". No claim of independent location information.
- **Shifted copies are not always unlike the original.** In some seeds a shifted copy still correlates
  strongly with the body density (as far as -0.767 in Y) or with the real food (up to +0.534 in Y).
- A cue supplied from outside is not something the body worked out. Bodies already receive their own
  density through other inputs. This shows nothing about a learned body representation, self-knowledge,
  navigation, a necessary mechanism, how these states arose, lasting benefit, or new seeds.
- Missing the bar is not evidence that a body cue cannot work, or that two arms are equal. Passing
  part 2 is not a formal equivalence test.
- The group split was in the rule, but why reversal differs is not tested here. The groups differ in
  history and in seeds.
- The cue range was chosen after looking at the scale of the saved food maps, and the home results of
  the earlier study were known. This is not a new independent panel.
- The forecast starts from displacements the engine has already computed. It shows the formula turns
  known movements into meal differences, not that movement was predicted.
- The evidence that the rules and forecasts came first is the local commit order, not a public
  preregistration.

## Checks
- 510 of 510 registered rows. Every cue, feature and displacement hash and every forecast was recomputed
  bit for bit before the first arrival. Each cue also matched a second, separately written recipe.
- All 90 known home values reproduced exactly (difference 0). They are calibration, not new evidence.
- Largest relative mass error 4.1e-16. Largest packing plus overlap error 3.5e-18.
- Seed 51, X and Y: displacements for every spatial cue equal the engine's ordinary sensing path
  (difference 0), and the real-map and blind meals equal the native engine step (largest difference in
  any field 3.5e-18).
- 51 X, mirror moved north: rolling everything by (2, 3) changed the meal by 0, a repeat by 0, and
  empty food fed nobody.
- `results/arrivals/` holds the arrived total density of every row, so each meal, packing and overlap
  value can be recomputed without the engine.

Order of commits: protocol and code `5c11ae96`, forecasts `75ca3878`, unscored
measurement `b7d27635`, then this report and the score.

```sh
python3 -B study/body_mirror/score.py --check     # recompute the score, compare byte for byte
python3 -B study/body_mirror/score.py --tables    # the tables below
```

## Tables

| State | Cue family | J > floor | No worse than real map | Shifts no better than mean | All three | and real map helps |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| X | mirror | 0/15 (0/0/0) | 14/15 (5/4/5) | 6/15 (3/3/0) | 0/15 (0/0/0) | 0/15 (0/0/0) |
| X | hist | 0/15 (0/0/0) | 15/15 (5/5/5) | 7/15 (3/4/0) | 0/15 (0/0/0) | 0/15 (0/0/0) |
| Y | mirror | 10/15 (0/5/5) | 13/15 (3/5/5) | 15/15 (5/5/5) | 10/15 (0/5/5) | 9/15 (0/4/5) |
| Y | hist | 13/15 (3/5/5) | 13/15 (3/5/5) | 15/15 (5/5/5) | 13/15 (3/5/5) | 12/15 (3/4/5) |

| State | Cue family | Contrast | Median, pp | Range, pp | + / - / unresolved | Beyond floor + / - | Group medians, pp |
| --- | --- | --- | ---: | --- | --- | --- | --- |
| X | mirror | J, smallest of the next three | -0.019071 | -0.020598 to -0.009031 | 0/15/0 | 0/15 | -0.017578 / -0.019192 / -0.019071 |
| X | mirror | aligned - average shifted | +0.001184 | -0.000069 to +0.002190 | 14/1/0 | 14/0 | +0.000944 / +0.001361 / +0.001184 |
| X | mirror | aligned - its mean signal | +0.001394 | -0.000103 to +0.002653 | 14/1/0 | 14/1 | +0.001127 / +0.001394 / +0.002368 |
| X | mirror | aligned - blind | -0.019071 | -0.020598 to -0.009031 | 0/15/0 | 0/15 | -0.017578 / -0.019192 / -0.019071 |
| X | mirror | aligned - real map | +0.001094 | -0.000234 to +0.002545 | 14/1/0 | 13/1 | +0.000939 / +0.001094 / +0.002394 |
| X | mirror | average shifted - mean signal | +0.000135 | -0.000714 to +0.001212 | 12/3/0 | 9/1 | +0.000042 / +0.000033 / +0.001028 |
| X | mirror | average shifted - blind | -0.020553 | -0.022006 to -0.009582 | 0/15/0 | 0/15 | -0.019768 / -0.020553 / -0.020697 |
| X | mirror | real map - its mean signal | +0.000248 | -0.000209 to +0.000483 | 14/1/0 | 13/1 | +0.000188 / +0.000221 / +0.000368 |
| X | mirror | real map - blind | -0.020397 | -0.022818 to -0.009037 | 0/15/0 | 0/15 | -0.018882 / -0.020286 / -0.021533 |
| X | mirror | aligned - same-direction map | +0.002798 | -0.000094 to +0.005258 | 14/1/0 | 14/0 | +0.002299 / +0.002798 / +0.004635 |
| X | mirror | same-direction map - its mean signal | -0.001404 | -0.002605 to -0.000010 | 0/15/0 | 0/14 | -0.001172 / -0.001404 / -0.002267 |
| X | mirror | polarity difference | +0.002798 | -0.000094 to +0.005258 | 14/1/0 | 14/0 | +0.002299 / +0.002798 / +0.004635 |
| X | mirror | aligned - best shift | +0.000687 | -0.000090 to +0.001917 | 14/1/0 | 13/0 | +0.000687 / +0.001203 / +0.000518 |
| X | mirror | best shift - mean signal | +0.000191 | -0.000025 to +0.002291 | 13/2/0 | 10/0 | +0.000088 / +0.000171 / +0.001874 |
| X | mirror | best shift - average shifted | +0.000157 | +0.000009 to +0.001129 | 15/0/0 | 8/0 | +0.000082 / +0.000035 / +0.000847 |
| X | hist | J, smallest of the next three | -0.020211 | -0.022091 to -0.007878 | 0/15/0 | 0/15 | -0.018846 / -0.019468 / -0.020636 |
| X | hist | aligned - average shifted | +0.000521 | -0.000014 to +0.001187 | 14/1/0 | 14/0 | +0.000554 / +0.000352 / +0.000521 |
| X | hist | aligned - its mean signal | +0.000657 | -0.000130 to +0.001438 | 14/1/0 | 14/1 | +0.000561 / +0.000352 / +0.001096 |
| X | hist | aligned - blind | -0.020211 | -0.022091 to -0.007878 | 0/15/0 | 0/15 | -0.018846 / -0.019468 / -0.020636 |
| X | hist | aligned - real map | +0.000409 | +0.000037 to +0.001159 | 15/0/0 | 12/0 | +0.000409 / +0.000325 / +0.000727 |
| X | hist | average shifted - mean signal | +0.000103 | -0.000135 to +0.000575 | 12/3/0 | 8/2 | +0.000026 / +0.000016 / +0.000251 |
| X | hist | average shifted - blind | -0.020543 | -0.022613 to -0.009065 | 0/15/0 | 0/15 | -0.019265 / -0.020495 / -0.021598 |
| X | hist | real map - its mean signal | +0.000248 | -0.000209 to +0.000483 | 14/1/0 | 13/1 | +0.000188 / +0.000221 / +0.000368 |
| X | hist | real map - blind | -0.020397 | -0.022818 to -0.009037 | 0/15/0 | 0/15 | -0.018882 / -0.020286 / -0.021533 |
| X | hist | aligned - same-direction map | +0.002522 | +0.000222 to +0.002968 | 15/0/0 | 15/0 | +0.001698 / +0.002073 / +0.002812 |
| X | hist | same-direction map - its mean signal | -0.001404 | -0.002605 to -0.000010 | 0/15/0 | 0/14 | -0.001172 / -0.001404 / -0.002267 |
| X | hist | polarity difference | +0.002376 | -0.000120 to +0.003363 | 14/1/0 | 14/1 | +0.001774 / +0.002376 / +0.003065 |
| X | hist | aligned - best shift | +0.000347 | -0.000096 to +0.001103 | 14/1/0 | 12/0 | +0.000400 / +0.000347 / +0.000202 |
| X | hist | best shift - mean signal | +0.000235 | -0.000034 to +0.001071 | 13/2/0 | 9/0 | +0.000076 / +0.000021 / +0.000469 |
| X | hist | best shift - average shifted | +0.000128 | +0.000005 to +0.000496 | 15/0/0 | 8/0 | +0.000062 / +0.000082 / +0.000214 |
| Y | mirror | J, smallest of the next three | +0.000430 | -0.000095 to +0.000723 | 13/2/0 | 10/0 | +0.000042 / +0.000430 / +0.000560 |
| Y | mirror | aligned - average shifted | +0.000496 | +0.000044 to +0.000799 | 15/0/0 | 13/0 | +0.000117 / +0.000531 / +0.000676 |
| Y | mirror | aligned - its mean signal | +0.000430 | -0.000095 to +0.000723 | 13/2/0 | 10/0 | +0.000042 / +0.000512 / +0.000560 |
| Y | mirror | aligned - blind | +0.002171 | +0.000383 to +0.004696 | 15/0/0 | 15/0 | +0.000678 / +0.003304 / +0.001812 |
| Y | mirror | aligned - real map | +0.000265 | -0.000370 to +0.000439 | 10/5/0 | 10/2 | -0.000061 / +0.000288 / +0.000357 |
| Y | mirror | average shifted - mean signal | -0.000076 | -0.000261 to -0.000003 | 0/15/0 | 0/4 | -0.000025 / -0.000066 / -0.000077 |
| Y | mirror | average shifted - blind | +0.001533 | -0.000148 to +0.004248 | 14/1/0 | 14/1 | +0.000616 / +0.002595 / +0.001013 |
| Y | mirror | real map - its mean signal | +0.000257 | +0.000020 to +0.000338 | 15/0/0 | 13/0 | +0.000129 / +0.000280 / +0.000267 |
| Y | mirror | real map - blind | +0.001882 | +0.000180 to +0.004408 | 15/0/0 | 15/0 | +0.000713 / +0.002942 / +0.001373 |
| Y | mirror | aligned - same-direction map | +0.001016 | +0.000088 to +0.001821 | 15/0/0 | 13/0 | +0.000111 / +0.001066 / +0.001402 |
| Y | mirror | same-direction map - its mean signal | -0.000549 | -0.001098 to -0.000052 | 0/15/0 | 0/12 | -0.000073 / -0.000636 / -0.000840 |
| Y | mirror | polarity difference | +0.001016 | +0.000088 to +0.001821 | 15/0/0 | 13/0 | +0.000111 / +0.001066 / +0.001402 |
| Y | mirror | aligned - best shift | +0.000448 | +0.000041 to +0.000768 | 15/0/0 | 12/0 | +0.000058 / +0.000500 / +0.000563 |
| Y | mirror | best shift - mean signal | -0.000024 | -0.000208 to +0.000045 | 4/11/0 | 0/1 | -0.000024 / -0.000041 / -0.000003 |
| Y | mirror | best shift - average shifted | +0.000037 | +0.000001 to +0.000122 | 15/0/0 | 2/0 | +0.000004 / +0.000037 / +0.000058 |
| Y | hist | J, smallest of the next three | +0.000334 | -0.000219 to +0.000487 | 13/2/0 | 13/2 | +0.000144 / +0.000372 / +0.000424 |
| Y | hist | aligned - average shifted | +0.000427 | +0.000162 to +0.000576 | 15/0/0 | 15/0 | +0.000165 / +0.000452 / +0.000502 |
| Y | hist | aligned - its mean signal | +0.000372 | -0.000219 to +0.000487 | 13/2/0 | 13/2 | +0.000144 / +0.000388 / +0.000424 |
| Y | hist | aligned - blind | +0.002052 | +0.000304 to +0.004626 | 15/0/0 | 15/0 | +0.000730 / +0.003050 / +0.001515 |
| Y | hist | aligned - real map | +0.000108 | -0.000477 to +0.000221 | 13/2/0 | 9/2 | +0.000016 / +0.000123 / +0.000157 |
| Y | hist | average shifted - mean signal | -0.000070 | -0.000384 to +0.000005 | 1/14/0 | 0/4 | -0.000022 / -0.000070 / -0.000086 |
| Y | hist | average shifted - blind | +0.001529 | -0.000200 to +0.004208 | 14/1/0 | 14/1 | +0.000567 / +0.002598 / +0.001013 |
| Y | hist | real map - its mean signal | +0.000257 | +0.000020 to +0.000338 | 15/0/0 | 13/0 | +0.000129 / +0.000280 / +0.000267 |
| Y | hist | real map - blind | +0.001882 | +0.000180 to +0.004408 | 15/0/0 | 15/0 | +0.000713 / +0.002942 / +0.001373 |
| Y | hist | aligned - same-direction map | +0.000937 | -0.000018 to +0.001524 | 14/1/0 | 13/0 | +0.000162 / +0.001017 / +0.001228 |
| Y | hist | same-direction map - its mean signal | -0.000549 | -0.001098 to -0.000052 | 0/15/0 | 0/12 | -0.000073 / -0.000636 / -0.000840 |
| Y | hist | polarity difference | +0.000936 | -0.000036 to +0.001578 | 13/2/0 | 13/0 | +0.000197 / +0.001008 / +0.001292 |
| Y | hist | aligned - best shift | +0.000397 | +0.000109 to +0.000506 | 15/0/0 | 15/0 | +0.000151 / +0.000405 / +0.000459 |
| Y | hist | best shift - mean signal | -0.000024 | -0.000330 to +0.000028 | 2/13/0 | 0/2 | -0.000013 / -0.000051 / -0.000014 |
| Y | hist | best shift - average shifted | +0.000031 | +0.000001 to +0.000118 | 15/0/0 | 1/0 | +0.000011 / +0.000031 / +0.000051 |

Per seed, Y, mirror, pp:

| Seed | A0-W | A0-M | A0-B | J | A0-T | W-M | T-R | T-B | forecast A0-W | Parts met | N | E | S | W |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 51 | +0.000117 | +0.000092 | +0.000670 | +0.000092 | -0.000020 | -0.000025 | +0.000145 | +0.000690 | +0.000117 | 011 | +0.000116 | +0.000118 | +0.000117 | +0.000116 |
| 52 | +0.000062 | +0.000059 | +0.000678 | +0.000059 | -0.000035 | -0.000004 | +0.000129 | +0.000713 | +0.000062 | 011 | +0.000062 | +0.000066 | +0.000058 | +0.000063 |
| 53 | +0.000166 | -0.000095 | +0.002421 | -0.000095 | -0.000370 | -0.000261 | +0.000257 | +0.002791 | +0.000167 | 001 | +0.000113 | +0.000205 | +0.000148 | +0.000199 |
| 54 | +0.000044 | +0.000042 | +0.000588 | +0.000042 | -0.000061 | -0.000003 | +0.000126 | +0.000649 | +0.000044 | 011 | +0.000046 | +0.000046 | +0.000041 | +0.000045 |
| 55 | +0.000122 | -0.000024 | +0.002524 | -0.000024 | -0.000104 | -0.000146 | +0.000020 | +0.002629 | +0.000123 | 001 | +0.000051 | +0.000187 | +0.000066 | +0.000184 |
| 56 | +0.000531 | +0.000512 | +0.000383 | +0.000383 | +0.000203 | -0.000019 | +0.000276 | +0.000180 | +0.000526 | 111 | +0.000555 | +0.000542 | +0.000525 | +0.000500 |
| 57 | +0.000709 | +0.000623 | +0.003304 | +0.000623 | +0.000362 | -0.000085 | +0.000280 | +0.002942 | +0.000722 | 111 | +0.000746 | +0.000712 | +0.000712 | +0.000665 |
| 58 | +0.000447 | +0.000354 | +0.004696 | +0.000354 | +0.000288 | -0.000094 | +0.000085 | +0.004408 | +0.000439 | 111 | +0.000491 | +0.000410 | +0.000421 | +0.000467 |
| 59 | +0.000496 | +0.000430 | +0.003372 | +0.000430 | +0.000135 | -0.000066 | +0.000286 | +0.003238 | +0.000506 | 111 | +0.000525 | +0.000538 | +0.000448 | +0.000473 |
| 60 | +0.000638 | +0.000573 | +0.002171 | +0.000573 | +0.000289 | -0.000065 | +0.000284 | +0.001882 | +0.000635 | 111 | +0.000624 | +0.000645 | +0.000627 | +0.000656 |
| 61 | +0.000676 | +0.000558 | +0.001524 | +0.000558 | +0.000361 | -0.000118 | +0.000232 | +0.001163 | +0.000681 | 111 | +0.000674 | +0.000684 | +0.000700 | +0.000647 |
| 62 | +0.000491 | +0.000430 | +0.003435 | +0.000430 | +0.000265 | -0.000061 | +0.000166 | +0.003170 | +0.000490 | 111 | +0.000433 | +0.000521 | +0.000515 | +0.000496 |
| 63 | +0.000639 | +0.000562 | +0.002626 | +0.000562 | +0.000268 | -0.000077 | +0.000302 | +0.002358 | +0.000659 | 111 | +0.000730 | +0.000534 | +0.000777 | +0.000517 |
| 64 | +0.000799 | +0.000723 | +0.001812 | +0.000723 | +0.000439 | -0.000076 | +0.000338 | +0.001373 | +0.000803 | 111 | +0.000790 | +0.000768 | +0.000846 | +0.000792 |
| 65 | +0.000678 | +0.000560 | +0.001206 | +0.000560 | +0.000357 | -0.000118 | +0.000267 | +0.000849 | +0.000679 | 111 | +0.000597 | +0.000769 | +0.000563 | +0.000785 |

Per seed, Y, hist, pp:

| Seed | A0-W | A0-M | A0-B | J | A0-T | W-M | T-R | T-B | forecast A0-W | Parts met | N | E | S | W |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 51 | +0.000163 | +0.000168 | +0.000712 | +0.000163 | +0.000023 | +0.000005 | +0.000145 | +0.000690 | +0.000165 | 111 | +0.000163 | +0.000164 | +0.000163 | +0.000162 |
| 52 | +0.000162 | +0.000145 | +0.000730 | +0.000145 | +0.000016 | -0.000017 | +0.000129 | +0.000713 | +0.000164 | 111 | +0.000175 | +0.000157 | +0.000165 | +0.000151 |
| 53 | +0.000165 | -0.000219 | +0.002314 | -0.000219 | -0.000477 | -0.000384 | +0.000257 | +0.002791 | +0.000167 | 001 | +0.000111 | +0.000225 | +0.000142 | +0.000182 |
| 54 | +0.000166 | +0.000144 | +0.000667 | +0.000144 | +0.000018 | -0.000022 | +0.000126 | +0.000649 | +0.000167 | 111 | +0.000175 | +0.000157 | +0.000164 | +0.000166 |
| 55 | +0.000197 | -0.000155 | +0.002453 | -0.000155 | -0.000176 | -0.000353 | +0.000020 | +0.002629 | +0.000199 | 001 | +0.000109 | +0.000267 | +0.000119 | +0.000295 |
| 56 | +0.000504 | +0.000399 | +0.000304 | +0.000304 | +0.000123 | -0.000105 | +0.000276 | +0.000180 | +0.000509 | 111 | +0.000521 | +0.000496 | +0.000512 | +0.000487 |
| 57 | +0.000452 | +0.000388 | +0.003050 | +0.000388 | +0.000108 | -0.000064 | +0.000280 | +0.002942 | +0.000467 | 111 | +0.000487 | +0.000444 | +0.000471 | +0.000405 |
| 58 | +0.000418 | +0.000304 | +0.004626 | +0.000304 | +0.000219 | -0.000114 | +0.000085 | +0.004408 | +0.000418 | 111 | +0.000492 | +0.000354 | +0.000413 | +0.000413 |
| 59 | +0.000427 | +0.000372 | +0.003324 | +0.000372 | +0.000086 | -0.000055 | +0.000286 | +0.003238 | +0.000438 | 111 | +0.000473 | +0.000428 | +0.000396 | +0.000409 |
| 60 | +0.000523 | +0.000454 | +0.002052 | +0.000454 | +0.000170 | -0.000070 | +0.000284 | +0.001882 | +0.000525 | 111 | +0.000506 | +0.000522 | +0.000506 | +0.000558 |
| 61 | +0.000401 | +0.000334 | +0.001265 | +0.000334 | +0.000102 | -0.000067 | +0.000232 | +0.001163 | +0.000411 | 111 | +0.000401 | +0.000408 | +0.000398 | +0.000397 |
| 62 | +0.000483 | +0.000387 | +0.003392 | +0.000387 | +0.000221 | -0.000096 | +0.000166 | +0.003170 | +0.000487 | 111 | +0.000401 | +0.000515 | +0.000501 | +0.000516 |
| 63 | +0.000576 | +0.000487 | +0.002543 | +0.000487 | +0.000185 | -0.000090 | +0.000302 | +0.002358 | +0.000597 | 111 | +0.000663 | +0.000479 | +0.000704 | +0.000459 |
| 64 | +0.000502 | +0.000480 | +0.001515 | +0.000480 | +0.000142 | -0.000021 | +0.000338 | +0.001373 | +0.000511 | 111 | +0.000510 | +0.000482 | +0.000523 | +0.000491 |
| 65 | +0.000510 | +0.000424 | +0.001006 | +0.000424 | +0.000157 | -0.000086 | +0.000267 | +0.000849 | +0.000516 | 111 | +0.000476 | +0.000553 | +0.000459 | +0.000552 |

Per seed, X, mirror, pp:

| Seed | A0-W | A0-M | A0-B | J | A0-T | W-M | T-R | T-B | forecast A0-W | Parts met | N | E | S | W |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 51 | +0.000944 | +0.001127 | -0.020509 | -0.020509 | +0.000939 | +0.000184 | +0.000188 | -0.021449 | +0.001029 | 010 | +0.000731 | +0.001141 | +0.000687 | +0.001215 |
| 52 | +0.000743 | +0.000660 | -0.020439 | -0.020439 | +0.000432 | -0.000083 | +0.000150 | -0.020871 | +0.000788 | 011 | +0.000698 | +0.000872 | +0.000685 | +0.000716 |
| 53 | +0.001234 | +0.001441 | -0.017263 | -0.017263 | +0.001126 | +0.000207 | +0.000271 | -0.018389 | +0.001373 | 010 | +0.001180 | +0.001330 | +0.001152 | +0.001275 |
| 54 | +0.000375 | +0.000418 | -0.014190 | -0.014190 | +0.000262 | +0.000042 | +0.000113 | -0.014451 | +0.000403 | 011 | +0.000375 | +0.000330 | +0.000455 | +0.000342 |
| 55 | +0.002190 | +0.001476 | -0.017578 | -0.017578 | +0.001304 | -0.000714 | +0.000248 | -0.018882 | +0.002320 | 011 | +0.002934 | +0.001449 | +0.002941 | +0.001436 |
| 56 | +0.000231 | +0.000255 | -0.012952 | -0.012952 | +0.000138 | +0.000024 | +0.000026 | -0.013089 | +0.000257 | 011 | +0.000229 | +0.000241 | +0.000221 | +0.000231 |
| 57 | +0.001953 | +0.002088 | -0.019912 | -0.019912 | +0.002110 | +0.000135 | +0.000281 | -0.022022 | +0.002149 | 010 | +0.001917 | +0.001980 | +0.001939 | +0.001974 |
| 58 | -0.000069 | -0.000103 | -0.012565 | -0.012565 | -0.000234 | -0.000035 | -0.000209 | -0.012331 | -0.000035 | 001 | -0.000036 | -0.000075 | -0.000073 | -0.000090 |
| 59 | +0.001361 | +0.001394 | -0.019192 | -0.019192 | +0.001094 | +0.000033 | +0.000221 | -0.020286 | +0.001492 | 011 | +0.001203 | +0.001469 | +0.001275 | +0.001495 |
| 60 | +0.001408 | +0.001711 | -0.020598 | -0.020598 | +0.001459 | +0.000303 | +0.000256 | -0.022057 | +0.001553 | 010 | +0.001225 | +0.001534 | +0.001216 | +0.001656 |
| 61 | +0.001416 | +0.002572 | -0.017966 | -0.017966 | +0.002431 | +0.001156 | +0.000393 | -0.020397 | +0.001560 | 010 | +0.002548 | +0.000287 | +0.002521 | +0.000307 |
| 62 | +0.001184 | +0.001375 | -0.020482 | -0.020482 | +0.001052 | +0.000190 | +0.000223 | -0.021533 | +0.001315 | 010 | +0.001283 | +0.001105 | +0.001335 | +0.001014 |
| 63 | +0.001156 | +0.002368 | -0.020424 | -0.020424 | +0.002394 | +0.001212 | +0.000368 | -0.022818 | +0.001314 | 010 | +0.002418 | +0.000082 | +0.002045 | +0.000077 |
| 64 | +0.001626 | +0.002653 | -0.019071 | -0.019071 | +0.002545 | +0.001028 | +0.000483 | -0.021616 | +0.001801 | 010 | +0.002442 | +0.000779 | +0.002501 | +0.000782 |
| 65 | +0.000551 | +0.000685 | -0.009031 | -0.009031 | +0.000006 | +0.000134 | +0.000273 | -0.009037 | +0.000633 | 010 | +0.000518 | +0.000555 | +0.000574 | +0.000558 |

Per seed, X, hist, pp:

| Seed | A0-W | A0-M | A0-B | J | A0-T | W-M | T-R | T-B | forecast A0-W | Parts met | N | E | S | W |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 51 | +0.000554 | +0.000657 | -0.020982 | -0.020982 | +0.000467 | +0.000103 | +0.000188 | -0.021449 | +0.000603 | 010 | +0.000434 | +0.000679 | +0.000400 | +0.000703 |
| 52 | +0.000645 | +0.000561 | -0.020462 | -0.020462 | +0.000409 | -0.000084 | +0.000150 | -0.020871 | +0.000688 | 011 | +0.000610 | +0.000771 | +0.000612 | +0.000586 |
| 53 | +0.000986 | +0.001160 | -0.017503 | -0.017503 | +0.000886 | +0.000174 | +0.000271 | -0.018389 | +0.001108 | 010 | +0.000941 | +0.001065 | +0.000924 | +0.001013 |
| 54 | +0.000369 | +0.000395 | -0.014172 | -0.014172 | +0.000280 | +0.000026 | +0.000113 | -0.014451 | +0.000397 | 011 | +0.000372 | +0.000342 | +0.000444 | +0.000319 |
| 55 | +0.000419 | +0.000285 | -0.018846 | -0.018846 | +0.000037 | -0.000135 | +0.000248 | -0.018882 | +0.000444 | 011 | +0.000555 | +0.000285 | +0.000557 | +0.000280 |
| 56 | +0.000352 | +0.000352 | -0.012764 | -0.012764 | +0.000325 | +0.000000 | +0.000026 | -0.013089 | +0.000391 | 011 | +0.000352 | +0.000356 | +0.000347 | +0.000355 |
| 57 | +0.000333 | +0.000348 | -0.021954 | -0.021954 | +0.000067 | +0.000016 | +0.000281 | -0.022022 | +0.000367 | 011 | +0.000327 | +0.000333 | +0.000337 | +0.000334 |
| 58 | -0.000014 | -0.000130 | -0.012249 | -0.012249 | +0.000082 | -0.000115 | -0.000209 | -0.012331 | -0.000004 | 011 | +0.000064 | -0.000020 | -0.000006 | -0.000096 |
| 59 | +0.001028 | +0.001044 | -0.019468 | -0.019468 | +0.000819 | +0.000016 | +0.000221 | -0.020286 | +0.001126 | 011 | +0.000900 | +0.001122 | +0.000961 | +0.001128 |
| 60 | +0.000903 | +0.001085 | -0.021233 | -0.021233 | +0.000824 | +0.000181 | +0.000256 | -0.022057 | +0.000997 | 010 | +0.000796 | +0.000979 | +0.000763 | +0.001076 |
| 61 | +0.000332 | +0.000579 | -0.020211 | -0.020211 | +0.000186 | +0.000247 | +0.000393 | -0.020397 | +0.000365 | 010 | +0.000603 | +0.000059 | +0.000597 | +0.000068 |
| 62 | +0.000963 | +0.001126 | -0.020636 | -0.020636 | +0.000898 | +0.000164 | +0.000223 | -0.021533 | +0.001069 | 010 | +0.000996 | +0.000931 | +0.001104 | +0.000819 |
| 63 | +0.000521 | +0.001096 | -0.022091 | -0.022091 | +0.000727 | +0.000575 | +0.000368 | -0.022818 | +0.000600 | 010 | +0.001123 | +0.000030 | +0.000908 | +0.000025 |
| 64 | +0.000416 | +0.000671 | -0.021428 | -0.021428 | +0.000188 | +0.000255 | +0.000483 | -0.021616 | +0.000461 | 010 | +0.000619 | +0.000202 | +0.000638 | +0.000205 |
| 65 | +0.001187 | +0.001438 | -0.007878 | -0.007878 | +0.001159 | +0.000251 | +0.000273 | -0.009037 | +0.001330 | 010 | +0.001103 | +0.001192 | +0.001240 | +0.001214 |

Columns N, E, S, W: aligned minus that shifted copy.

| State | Cue family | Contrast | Packing median, pp | + / - | Overlap median, pp | + / - |
| --- | --- | --- | ---: | --- | ---: | --- |
| X | mirror | aligned - average shifted | +0.001315 | 14/1 | -0.000073 | 0/15 |
| X | mirror | aligned - its mean signal | +0.001528 | 14/1 | -0.000095 | 0/15 |
| X | mirror | aligned - blind | -0.020187 | 0/15 | +0.001690 | 15/0 |
| X | mirror | aligned - real map | +0.001252 | 14/1 | -0.000094 | 1/14 |
| X | mirror | average shifted - mean signal | +0.000176 | 12/3 | -0.000023 | 2/13 |
| X | mirror | average shifted - blind | -0.021883 | 0/15 | +0.001811 | 15/0 |
| X | mirror | real map - its mean signal | +0.000239 | 14/1 | -0.000001 | 7/8 |
| X | mirror | real map - blind | -0.022115 | 0/15 | +0.001857 | 15/0 |
| X | mirror | aligned - same-direction map | +0.003072 | 15/0 | -0.000189 | 0/15 |
| X | mirror | same-direction map - its mean signal | -0.001542 | 0/15 | +0.000098 | 15/0 |
| X | mirror | polarity difference | +0.003072 | 15/0 | -0.000189 | 0/15 |
| X | hist | aligned - average shifted | +0.000560 | 15/0 | -0.000069 | 0/15 |
| X | hist | aligned - its mean signal | +0.000695 | 15/0 | -0.000089 | 0/15 |
| X | hist | aligned - blind | -0.021259 | 0/15 | +0.001747 | 15/0 |
| X | hist | aligned - real map | +0.000485 | 15/0 | -0.000094 | 0/15 |
| X | hist | average shifted - mean signal | +0.000114 | 12/3 | -0.000007 | 2/13 |
| X | hist | average shifted - blind | -0.022293 | 0/15 | +0.001824 | 15/0 |
| X | hist | real map - its mean signal | +0.000239 | 14/1 | -0.000001 | 7/8 |
| X | hist | real map - blind | -0.022115 | 0/15 | +0.001857 | 15/0 |
| X | hist | aligned - same-direction map | +0.002773 | 15/0 | -0.000194 | 0/15 |
| X | hist | same-direction map - its mean signal | -0.001542 | 0/15 | +0.000098 | 15/0 |
| X | hist | polarity difference | +0.002668 | 15/0 | -0.000178 | 0/15 |
| Y | mirror | aligned - average shifted | +0.000542 | 15/0 | -0.000066 | 4/11 |
| Y | mirror | aligned - its mean signal | +0.000448 | 12/3 | -0.000022 | 6/9 |
| Y | mirror | aligned - blind | +0.003433 | 15/0 | -0.001267 | 0/15 |
| Y | mirror | aligned - real map | +0.000080 | 8/7 | +0.000177 | 15/0 |
| Y | mirror | average shifted - mean signal | -0.000099 | 0/15 | +0.000020 | 13/2 |
| Y | mirror | average shifted - blind | +0.002552 | 15/0 | -0.001024 | 0/15 |
| Y | mirror | real map - its mean signal | +0.000491 | 15/0 | -0.000231 | 0/15 |
| Y | mirror | real map - blind | +0.003249 | 15/0 | -0.001444 | 0/15 |
| Y | mirror | aligned - same-direction map | +0.001102 | 15/0 | -0.000092 | 6/9 |
| Y | mirror | same-direction map - its mean signal | -0.000613 | 0/15 | +0.000065 | 14/1 |
| Y | mirror | polarity difference | +0.001102 | 15/0 | -0.000092 | 6/9 |
| Y | hist | aligned - average shifted | +0.000650 | 15/0 | -0.000259 | 1/14 |
| Y | hist | aligned - its mean signal | +0.000499 | 13/2 | -0.000261 | 2/13 |
| Y | hist | aligned - blind | +0.003265 | 15/0 | -0.001373 | 0/15 |
| Y | hist | aligned - real map | +0.000054 | 12/3 | +0.000057 | 14/1 |
| Y | hist | average shifted - mean signal | -0.000092 | 0/15 | +0.000028 | 12/3 |
| Y | hist | average shifted - blind | +0.002495 | 15/0 | -0.001016 | 0/15 |
| Y | hist | real map - its mean signal | +0.000491 | 15/0 | -0.000231 | 0/15 |
| Y | hist | real map - blind | +0.003249 | 15/0 | -0.001444 | 0/15 |
| Y | hist | aligned - same-direction map | +0.001174 | 13/2 | -0.000273 | 2/13 |
| Y | hist | same-direction map - its mean signal | -0.000613 | 0/15 | +0.000065 | 14/1 |
| Y | hist | polarity difference | +0.001182 | 13/2 | -0.000256 | 2/13 |

| State | Cue family | Forecast error, pp | Predicting zero, pp | Signs right |
| --- | --- | ---: | ---: | ---: |
| X | mirror | 0.000110 | 0.001096 | 15/15 |
| X | hist | 0.000063 | 0.000601 | 15/15 |
| Y | mirror | 0.000005 | 0.000441 | 15/15 |
| Y | hist | 0.000006 | 0.000377 | 15/15 |

| State | Cue family | Correlation with | aligned | N | E | S | W |
| --- | --- | --- | --- | --- | --- | --- | --- |
| X | mirror | body density | -0.869 (-0.923 to -0.780) | -0.004 (-0.229 to +0.727) | -0.022 (-0.821 to +0.228) | -0.005 (-0.226 to +0.727) | -0.012 (-0.822 to +0.271) |
| X | mirror | real food | +0.285 (-0.038 to +0.651) | -0.002 (-0.625 to +0.126) | +0.019 (-0.136 to +0.323) | +0.005 (-0.627 to +0.093) | +0.007 (-0.286 to +0.332) |
| X | hist | body density | -0.784 (-0.964 to -0.664) | -0.010 (-0.188 to +0.699) | -0.025 (-0.775 to +0.248) | +0.001 (-0.204 to +0.699) | -0.008 (-0.775 to +0.277) |
| X | hist | real food | +0.222 (-0.073 to +0.670) | +0.012 (-0.589 to +0.126) | +0.006 (-0.156 to +0.284) | +0.007 (-0.592 to +0.109) | +0.005 (-0.284 to +0.315) |
| Y | mirror | body density | -0.828 (-0.934 to -0.673) | +0.136 (-0.767 to +0.421) | +0.082 (-0.445 to +0.417) | +0.107 (-0.767 to +0.417) | +0.094 (-0.458 to +0.428) |
| Y | mirror | real food | +0.742 (+0.498 to +0.855) | -0.077 (-0.390 to +0.534) | -0.027 (-0.380 to +0.192) | -0.097 (-0.384 to +0.534) | -0.077 (-0.389 to +0.210) |
| Y | hist | body density | -0.948 (-0.994 to -0.749) | +0.134 (-0.701 to +0.362) | +0.100 (-0.272 to +0.365) | +0.143 (-0.701 to +0.359) | +0.116 (-0.302 to +0.376) |
| Y | hist | real food | +0.863 (+0.546 to +0.986) | -0.101 (-0.350 to +0.546) | -0.112 (-0.324 to +0.216) | -0.116 (-0.349 to +0.546) | -0.119 (-0.333 to +0.221) |
