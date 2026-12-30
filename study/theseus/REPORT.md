# Did the same material make all four stops? Report

**The shape came back in 20 of 20 driven runs at update 64,000 and in 20 of 20 at update 80,000. A marked patch mostly did not make every stop.** 15 of 20 runs completed the shape tour, and 7 of 10 worlds completed it both ways. 0 of 10 worlds showed a large passage advantage both ways, so the prediction is **supported**.

## The contrast

World 102, clockwise, at update 64,000: 12.73% of the original marked mass was in the right place. Only 0.154% had been in the right place at all four stops. 93.45% was still somewhere in the body.

| World 102, clockwise, four stops | Share that passed |
|---|---:|
| Marked patch, the commanded order | 0.154% |
| All other starting matter, same run | 0.0288% |
| Marked patch, the wrong order, same run | 1.15e-06% |
| Marked patch, the map never moved | 1.28e-08% |

World 102 was picked for the viewer before any dye was read, from the old geometry: it is one of only two worlds, with 107, where every ring had room for half the patch both ways. It is an illustration, not a typical world.

![For every world and direction, the share of the marked patch in the ring at stop four, and the far smaller share that had been in the ring at all four stops.](visuals/passage.svg)

## What was measured

Ten mature starts from the [square study](../loop_body_map/README.md) were each copied three times: the sensor map slid clockwise, slid counterclockwise, or left in place. The mark is all body material in a disk of radius eight cells about the densest cell at the start. Everything else, including food, is the rest of the dish. Marks split in proportion with every flow and never change the physics.

A counter keeps only what is inside the ring at each inspection and discards the rest from that count. The primary advantage is the marked share that made all four stops, minus the largest of three comparisons: the rest of the dish in the same run, the wrong stop order in the same run, and the matched run whose map never moved. The [rules](PROTOCOL.md) call it large only if it is strictly more than 1 percentage point of the patch, a descriptive yardstick. Six or more worlds at or below that bar, using the weaker direction of each, supports the prediction that most would not show a large advantage both ways.

## Result

The lesser of a world's two advantages had median +0.000104, range -0.000997 to +0.125 percentage points. The bar was more than 1. The 10 worlds are the units. The two directions share a start, so 20 runs are not 20 independent trials.

The rule resolves only whether an advantage exceeds 1 percentage point. It does not say the advantage is zero. Taking the lesser direction, worlds 102, 105, 107, 108, 110 keep a positive difference above 0.0001 percentage points, the largest +0.125 points. In world 109 it is negative at that size: a comparison passed more than the commanded patch. In worlds 101, 103, 104, 106 it is smaller still. The table keeps their signs, but the study's numerical gates are of order 1e-8 as fractions, so do not read a sign that small as a preference.

**The verdict was already fixed by the third stop.** No driven run had even 1% of its patch left in its ordered counter then. The largest was 0.65655%. In the model, an ordered count cannot rise and the comparisons cannot be negative, so the final advantage cannot exceed that count. It could not clear 1 percentage point.

This follows from the exact counting rule and nonnegative amounts. The check confirms it in the saved floating point rows, within the study's tolerance. The [Lean project](lean/README.md) proves the counting rule; it does not prove anything about the floating point simulation.

## Every world

Shares are percentages. "Patch", "wrong order" and "map unmoved" are shares of the marked patch; "rest" is a share of all other starting matter. "cw" is clockwise and "ccw" counterclockwise. Advantages are percentage points.

| World | Way | Shape tour | Here at stop 4 | All four: patch | rest | wrong order | map unmoved | Advantage, points | After hold, points |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|
| 101 | cw | no | 4.6% | 4.96e-10% | 5.25e-10% | 1.68e-06% | 2.16e-27% | -1.68e-06 | -1.5e-07 |
| 101 | ccw | no | 4.6% | 1.05e-14% | 4.26e-15% | 1.14e-11% | 6.78e-38% | -1.14e-11 | -6.4e-13 |
| 102 | cw | yes | 12.7% | 0.154% | 0.0288% | 1.15e-06% | 1.28e-08% | +0.125 | +0.0285 |
| 102 | ccw | yes | 13.2% | 0.158% | 0.0292% | 1.07e-06% | 5.98e-09% | +0.129 | +0.0292 |
| 103 | cw | yes | 3.04% | 4.62e-08% | 2.46e-08% | 1.92e-07% | 8.95e-19% | -1.46e-07 | -8.39e-09 |
| 103 | ccw | no | 4.72% | 1.17e-16% | 7.6e-17% | 3.38e-11% | 4.24e-22% | -3.38e-11 | -1.81e-12 |
| 104 | cw | no | 3.88% | 8.9e-08% | 5.95e-08% | 9.21e-08% | 3.82e-31% | -3.1e-09 | +5.22e-12 |
| 104 | ccw | no | 3.77% | 5.06e-10% | 2.68e-10% | 7.14e-10% | 5.03e-09% | -4.53e-09 | -1.04e-10 |
| 105 | cw | yes | 6.17% | 0.0302% | 0.00531% | 7.1e-09% | 2.52e-08% | +0.0249 | +0.00365 |
| 105 | ccw | yes | 3.27% | 0.0224% | 0.00425% | 4.92e-09% | 4.37e-09% | +0.0181 | +0.00276 |
| 106 | cw | yes | 1.51% | 8.37e-06% | 4.15e-06% | 1.92e-10% | 9.84e-11% | +4.22e-06 | +1.63e-07 |
| 106 | ccw | yes | 2.56% | 0.0352% | 0.0109% | 1.92e-08% | 1.04e-10% | +0.0244 | +0.00197 |
| 107 | cw | yes | 6.55% | 0.0379% | 0.00732% | 3.35e-12% | 1.4e-10% | +0.0305 | +0.00507 |
| 107 | ccw | yes | 5.37% | 0.0309% | 0.0064% | 7.96e-10% | 3.56e-10% | +0.0245 | +0.00376 |
| 108 | cw | yes | 8.03% | 0.000305% | 0.000101% | 3.7e-08% | 4.18e-37% | +0.000204 | +1.6e-06 |
| 108 | ccw | yes | 4.88% | 0.000372% | 0.000143% | 9.53e-19% | 1.04e-24% | +0.000229 | +3.59e-05 |
| 109 | cw | yes | 0.0172% | 1.36e-06% | 7.84e-07% | 3.22e-08% | 0.000998% | -0.000997 | -5.45e-05 |
| 109 | ccw | yes | 0.0516% | 6.7e-08% | 3.53e-08% | 4.84e-14% | 0.000683% | -0.000683 | -3.73e-05 |
| 110 | cw | yes | 3.39% | 0.0225% | 0.00556% | 2.32e-05% | 4.07e-28% | +0.017 | +0.00184 |
| 110 | ccw | yes | 3.97% | 0.00677% | 0.00169% | 5.63e-05% | 1.49e-30% | +0.00508 | +0.000452 |

## Here now against every stop

| At update 64,000, share of the patch | In the right place now | Made all four stops |
|---|---|---|
| All 20 driven runs | median 4.28%, range 0.0172% to 13.2% | median 0.000339%, range 1.17e-16% to 0.158% |
| The 15 completed shape tours (chosen after scoring) | median 3.97%, range 0.0172% to 13.2% | median 0.0224%, range 4.62e-08% to 0.158% |

The second row looks only at runs that passed the shape rule. That selection was made after scoring and is exploratory. It does not change the verdict.

Counting all starting matter together, the share making all four visits had median 0.000137%, range 7.7e-17% to 0.0356%. Visits and capacity bounds at every stop are in the [saved scores](results/score.json).

## Secondary measurements

| After | Made every stop so far, 20 driven runs |
|---|---|
| Stop 1, update 16,000 | median 6.26%, range 2.45e-08% to 17.8% |
| Stop 2, update 32,000 | median 0.364%, range 7.72e-12% to 2.96% |
| Stop 3, update 48,000 | median 0.00387%, range 4.54e-15% to 0.657% |
| Stop 4, update 64,000 (primary) | median 0.000339%, range 1.17e-16% to 0.158% |
| Held fifth inspection, update 80,000 | median 3.04e-05%, range 6.26e-18% to 0.0358% |

At stop 1 the advantage was still above 1 point in 13 of 20 runs. It was already at or below 1 point at stop 1 in 7 runs, first fell there at stop 2 in 5, and at stop 3 in 8. The hold kept a median 8.48%, range 0.519% to 22.7% of each run's stop 4 count. After it, the largest advantage in any run was +0.0292 points.

| Unfiltered patch, 20 driven runs | Update 16,000 | Update 80,000 |
|---|---|---|
| Still in the body | median 92.6%, range 86.1% to 94.6% | median 92.8%, range 89.1% to 94.4% |
| In food | median 7.45%, range 5.44% to 13.9% | median 7.17%, range 5.59% to 10.9% |
| Source separation (total variation, 0 to 1) | median 0.469, range 0.210 to 0.663 | median 0.104, range 0.006 to 0.233 |

Much of the marked material stays in the body while little of it keeps the appointments. Source separation measures how well place and reservoir still tell the patch from the rest. It cannot rise under this mixing rule. It was still large at the first stop in some worlds, so on its own it does not explain the small counts.

## Shape on the new runs

The new runs reproduce the earlier study's decisions. 110 anchor, waypoint and tour decisions were compared and 0 differ. That is 73 of 80 waypoints, 15 of 20 tours and 7 of 10 worlds here, against 15 of 20 tours and 7 of 10 worlds before. The earlier study needed 8 worlds and still misses. The return at update 64,000 has no earlier counterpart and is left out of this comparison. Counting it instead of the held return gives 15 of 20 unheld tours.

The shape rule compares ranks of density at the inspections. A matching shape does not identify the material in it.

## Limits

* The mixing rule is a declared model. Total density does not say which constituents leave a mixed cell.
* The patch is a small part of the organism. These counts do not describe what happened to all of it.
* Stops are instants. Material may leave and return between them.
* The starts had been studied before. This is not a test on new worlds.
* The comparisons are real paired controls, but they compare matched computer runs, not random treatments, and no statistical test was applied.

## Record and checks

The rules were committed first, then the program and checks were frozen, then the raw runs were saved without scores, then they were scored. That is local history, not a public timestamp. Before any study step on those machines, four were refused by a timing test under load and three were rejected for their processor before upload. No scientific run was repeated. All matched runs used AMD processors of family 26, model 2.

A second program recounted all 20 rows from 30 saved runs. The 1,100 compared entries agree, with a largest numerical gap of 2.22e-16. It also replayed 150 single updates, five per run. The replay covers single updates only. The long stretches between inspections rest on conservation and bounds. The second program shares the published replay of the unlabelled step, its constants and the shape rules, so it is not an independent simulation. See [its limits](independent/README.md).

The [run record](verification/RUN.md) lists the inputs, the timing refusals and the order in which the data and scores were saved. To reproduce the scores, the recount and the viewer offline, follow [these commands](README.md#check-it-offline).
