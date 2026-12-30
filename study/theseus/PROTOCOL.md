# Did the same material make all four stops?

**A planned measurement on ten previously studied simulations, not a new holdout.** The [square study](../loop_body_map/README.md) measured a pattern, not what carried it. All 20 final pattern checks passed, but only 15 tours met the full rule and 7 of 10 worlds passed in both directions. That missed the required eight. Nothing here changes that score.

## Why a movie can get this wrong

Imagine a stadium wave. A different section can stand up at every corner. Or mix dye evenly through the entire dish: the dyed body would trace the shape perfectly even with no information left about the dye's origin. Conversely, [erasing the mark on first decay](../loop_body_map/WHAT_RETURNED.md) would guarantee near disappearance even with the guide parked. Instead follow an indelible mark through the food, and keep a separate count of histories that meet **every** inspection so far.

In the old saved densities we inspected positions, initial patches and the capacity of the four stops before this study. At radius eight the patch contains 2.0% to 7.6% of initial body mass. Only worlds 102 and 107 had enough body in every target disk, both ways, even to accommodate half the marked mass. Two to three worlds had room by that test for radii 6, 8, 10, 12 and 15. These are upper bounds for those old runs, not dye measurements. We choose eight, a quarter of the side, with disjoint neighboring disks. This deliberately asks about one dense patch, not the whole shape. The new trajectories need not duplicate the old ones.

## Matched trials

Use the archived mature `A, G, F` in `../loop_body_map/results/runs/{101..110}/start.npz`, checking the historical inputs against their hashes. No new maturation, selection, training or tuning. Three copies per start: `cw`, `ccw`, `home`, same execution layout on the same machine per world. Use the original OSCILLIS parameters, no mutation or light, per-channel transport, CPU float64, Python 3.14.10, JAX 0.12.1, NumPy 2.5.5. Only the food sensor reads the imposed inverted rank map, made once from the starting body. Actual food still diffuses and is eaten. The controller does not read the labels.

Use the [original clock](../loop_body_map/run_loop.py) exactly. Step 1 already uses the first one-cell displacement. Every 500 updates the cue takes the next unit step on a 32-cell square on the 128 by 128 torus. It first comes home on update 63,501. `home` keeps the map at offset zero. Inspect **after** each listed update. Apply both sets of inspection masks to every copy, even `home`.

| Update | Clockwise disk offset (row, column) | Counterclockwise disk offset | Use |
|---:|---|---|---|
| 16,000 | (-32, 0) | (0, 32) | First corner |
| 32,000 | (-32, 32) | (-32, 32) | Far corner |
| 48,000 | (0, 32) | (-32, 0) | Third corner |
| 64,000 | (0, 0) | (0, 0) | Fourth inspection, primary |
| 80,000 | (0, 0) | (0, 0) | After the hold, secondary fifth inspection |

## What counts as the same material

`P` starts as all body mass in the closed radius-eight Euclidean disk about the row-major first maximum of the float64 channel sum at time zero. Use shortest wrapped distances. `Q` is all other mass, including all initial food. Let `P0` and `Q0` be their respective positive starting totals. Each label is an **amount**, separately in each body channel and in food, not a concentration or genome entry. Track both explicitly, not one by subtraction. P and Q together should reconstruct the physical mass at each location and in each reservoir.

Adopt proportional splitting within each source compartment, including simultaneous gross food exchange. First move a body's labels with its own channel's periodic bilinear weights, using the same displacements as the physical field. A fraction 0.0005 of each transported body amount, labels included, returns to food. Each channel's gain takes the **old** food's marked fraction (zero at zero food) times that channel's actual gross uptake. Only then diffuse the resulting food labels, 0.1 to each of four neighbors, keeping 0.6. No clipping, re-dyeing, renormalization or label feedback. This is a declared model of mixing. A simulation of total density does not uniquely dictate which constituents leave a mixed cell. The experiment is not tracking literal atoms.

Keep the original P and Q unfiltered for the full run. Also start two more copies of that pair as counters, one per inspection order. After propagation to each inspection, record the arriving fields **before** filtering. In each counter keep only body mass in that order's target disk. Set the rest of that counter, including its whole food part, to zero. A fraction discarded from a counter cannot qualify later. Between inspections the retained fraction can become food, diffuse and be eaten again. Counters do not change the original labels or the physical state. This measures a sequence of visits, not continuous embodiment, a particular route between inspections or individual identity.

## Score fixed before the new runs

For each prefix and each inspection order, divide the retained marked mass by `P0` (carry, C) and the retained background mass by `Q0` (background, B). Use the same denominators for individual visits from the unfiltered pair. Report those visits too, and the capacity bound `min(1, smallest body mass in any disk so far / P0)`. Report fractions, including tiny values, not just ratios or counts of nonzero values.

**Primary:** fraction C through four inspections on the commanded route, at 64,000. For direction d, compute the absolute advantage

`C(d,d) - max(B(d,d), C(d,opposite), C(home,d))`,

where the first argument is the actual drive and the second the scoring order. Report each term and the separate contrasts. B is a per-unit source comparison with the rest of the same dish, not a randomized treatment. The opposite order is scored on the same trajectory, and the stationary drive uses the same moving disks. Also report the total fraction of all starting matter making the visits, `(P0*C + Q0*B)/(P0+Q0)`. Do not condition on past or present pattern success.

**Prediction:** most worlds will not show a practically large advantage both ways. Define large as strictly more than 0.01 (one percentage point of the marked patch beyond every comparison), a descriptive yardstick, not a natural constant or a statistical test. Use the lesser of the two advantages per world. Six or more worlds above the bar contradict the prediction; six or more at or below it support it; otherwise mixed. Report every world, both directions, the count, median and range of the world minima and the distribution of C. Ten paired worlds, not twenty independent replicates. No panel verdict with missing or invalid worlds. No claim of zero motion follows from a small fraction.

**Secondary:** the fifth inspection after the hold; how early the advantage disappears; the unfiltered marked body and food fractions and single visits. At time zero and every 500 steps, record the total variation distance `0.5 * sum(abs(P/P0 - Q/Q0))` over all cells, three body channels and food. This measures how well location and reservoir together can still separate the sources. Under the specified splitting it cannot increase in exact arithmetic. Its value just before the first filter bounds the absolute difference in normalized rates for *any* common sequence of present and future inspections. It cannot retroactively bound events that already depended on past visits. Report it at the first corner and after the hold. Do not equate loss of source information with the absence of a mass current.

Separately score shape on the new trajectories using the previous anchor and rank rules (`anchor`, `away_waypoint`, `return_waypoint` in `../loop_body_map/score.py`), with each new matched home at the corresponding time. Count the original three away inspections and the held return at **80,000** with the anchor for a completed tour. Also show the unheld return at 64,000 separately. This diagnoses whether the visible effect is present. It is not a new pass at the old experiment.

## What would invalidate the measurement

Before production: demonstrate a known translated positive, immobile negative, a uniformly split null with equal normalized passage, and different crowds seen at different visits with zero joint passage. Show actual decay into food and later uptake of a mark. Require physical state invariance when the unread labels are swapped within the same compiled layout. Compare short dynamics against the original unlabelled engine and an independent NumPy implementation, including a scheduled turn and a filter. Exercise wrong-map and broken-filter controls. Rehearse on outside start 99 only. Time the loaded guest before admitting a full run. Freeze the protocol, program, reader, checks and input digests before taking any new measurement on 101 to 110. This is local chronology, not a public timestamp.

Require verified starts, source and payload hashes, correct time and arm identity, nonempty denominators, finite records and matched execution. At sampled states require physical and unfiltered label total relative errors at most 1e-8, pointwise reconstruction and subset violations at most 1e-8, and no amount below -1e-10. No increase in TV or in prefix fractions by more than 1e-8; check the capacity, single-visit and pre-first-filter TV bounds to 1e-8. Check short replay errors on body, food and labels to 1e-8 maximum absolute, and genome to 1e-8 on sites with summed body above 1e-4. These are numerical checks, not interval certificates. Record all discrepancies, including old versus new pattern decisions. A failed gate invalidates that world. Keep the original data; do not loosen a gate or rerun a world to improve it. Commit the unscored captures before reading the panel score. Any later analysis is exploratory.

The companion Lean project concerns exact transfer and filtering rules. It does not certify the floating-point executable, the particular percentages, navigation or consciousness.
