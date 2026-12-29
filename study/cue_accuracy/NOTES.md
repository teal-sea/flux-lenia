# Reader notes, added after the measurement

These notes narrow some wording in [REPORT.md](REPORT.md). The protocol, code, forecasts, raw data,
scores and report are unchanged. So is the answer: **the registered claim is not supported (0 of 15
seeds)**. The notes come from reading the code and the committed results. The engine was not rerun
for them, and they add no new measurement.

All values are percentage points (pp) of the food present. "Beyond the floor" means by more than
0.0001 pp. Y is the state whose history ended with sensing on.

## Read these sentences more narrowly

**"Y ate no more when the map showed the food's true place" has one exception.** On the foreign
pattern the true map lost to the average wrong map in 14 of 15 seeds. In seed 58 it won by
0.000145 pp, but it lost to the location-free signal by 0.000458 pp, so it also misses the
registered test. The location-free signal beat the true map in all 15 seeds, beyond the floor in 11.
That is one short of the 12 the rule needs.

**"Helped every Y body, even with a wrong map" is about seed averages on moved food.** For each
seed, the 12 wrong pairings are averaged and compared with no sensing. That average was positive in
15 of 15 on both the foreign and own moved patterns. It does not say that every single wrong pairing
helped. At home it was not universal: in seed 56 the average wrong map did worse than no sensing, by
0.000201 pp.

**"Lived with sensing" means sensing was on at the end.** The Y states of seeds 51 to 55 spent their
first 150000 steps with sensing off.

**"Location-free" does not mean empty.** That signal keeps the average of each food feature and the
same sensing gain. Only the spatial pattern is removed.

**"D is about 3% of the gain" is a ratio of two medians.** By seed, the size of D on the Y foreign
pattern runs from under 1% of the gain over no sensing (seed 55) to about 45% (seed 56).

## The home result

- The true map beat the average wrong map in 15 of 15 Y seeds, all beyond the floor. The stricter
  joint test, which must also beat the location-free signal and no sensing, clears the floor in 13.
- The gain over no sensing was larger at home than on the body's own moved food in 2 seeds (53 and
  55), beyond the floor only in seed 53. It was smaller in the other 13. The "1/15" in the report
  counts only gains beyond the floor.
- Packing ignores where the **edible** food is, but it still depends on the **sensed** map, because
  that map moved the body. So the home advantage is an effect of the sensed map on how the body is
  packed. It does not show the body reaching food better.
- Home has one food position. Its wrong maps are not balanced the way the moved-food table is.

## Similar maps

The report says the 0.999 correlation comes from a 64-cell shift. It is a diagonal offset: (+32, -32)
or (-32, +32) cells between cue and food, as in cue W with food N. It occurs in seed 51 Y's **own**
pattern, and in 51 X's foreign pattern, which is the same food rescaled.

It is not in the primary comparison. The highest mismatched correlation there (Y, foreign) is
0.837593, in seed 63, between the E and W positions.

The report also says such similarity shrinks D. That was not tested. A high map correlation makes a
"wrong" map less distinct, but does not by itself show how much, or in which direction, D changed.

## What the forecast knew

The forecast is made **after** sensing and after the engine has computed each displacement, but
**before** any mass moves, arrives or eats. It uses those displacements, the starting body and the
edible map. Its success shows that the formula turns known displacements into meal differences well.
It does not show that movement can be predicted without running the sensing step.

## Does the code separate sensing from eating?

By inspection, yes. No defect was found that changes a result.

| Point | Where in `run_cue.py` |
| --- | --- |
| The cue map alone supplies the food signal that sets the displacements | `cue_features`, `state_flows` (207 to 223) |
| The edible map enters only the meal, after arrival | `measure_state`, `meal_record` (325 to 354) |
| Forecasts pair the cue's displacements with the edible map's weights | `forecast_state` (247 to 268) |
| Arrival and meal functions raise an error during forecasting | `forecast_only` (182 to 199) |
| Forecasts and displacements must match the frozen ones before the first arrival | `measure` (494 to 518) |

On moved food, each cue appears once among the 4 matches and three times among the 12 mismatches.
Packing depends only on the cue, so it cancels from D. It does not cancel from the comparisons with
the location-free signal or with no sensing.

**One limit of the raw table.** Each row stores a digest of the edible map, but only a label for the
cue. A scorer reading those rows alone could not detect cues that were swapped consistently. The
protection comes from elsewhere:

- the synthetic tests check the four offsets directly, and check crossed meals against a separate
  arrival calculation;
- on both seed 51 states, every moved cue gave the same displacements as the engine's ordinary
  sensing path (recorded difference 0);
- on all 30 states, the home meal with the true map equals the published value.

The direct check of moved cues on saved states therefore covers seed 51 only. The other 28 states
use the same code, with no seed-specific branch in the cue path.

The evidence that forecasts came first is the local commit order, not a public preregistration.
