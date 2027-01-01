# Where light sensitivity starts

Turn on light sensitivity in the middle or at the edge of the same simulated shape, and its material can move in different directions. In Flux Lenia, putting the same 40% of light-sensitive mass at the edge improved whole-pattern approach in **11 of 12 matched held-out starts**, by a median **5.38 percentage points**. Scattering that sensitivity passed the rule for moving initially blind material in **5 of 12 starts** (10 required). Neither result shows an intact swimmer being steered.

![Five saved steps for held-out start 2101 under a north lamp. Blue is zero local sensitivity, amber is full sensitivity and pale is 40%. The scattered copy turns pale while the core and edge copies keep distinct regions.](visuals/placement.gif)

*Held-out start 2101, one fixed north lamp, three placements. The core beat the edge for this particular lamp. The animation holds recorded frames without interpolation. [How to read and rebuild the figures](visuals/README.md).*

[Full discovery film (49 s)](results/flux-light.mp4) · [Discovery dose-response graph](results/graft/scored/figure.png) · [Held-out comparison figure](results/fable/audit/placement.png)

## From one start to 12 held-out starts

**Discovery.** With the north lamp and 40% of the mass initially sensitive, the center of the initially blind material ended **10.96% farther** from the lamp with core sensing and **10.35% closer** with edge sensing. The edge spread too much to pass. Scattered sensitivity came closest to passing in all three lamp directions, but the west lamp missed: the whole pattern closed **5.496%** of its starting distance, while the initially blind material closed **4.970%**, below the strict **more than 5%** cutoff. The lamps were conditions on one settled start, not independent samples. See the [one-start sensitivity readout](results/graft/READOUT.md) and [full discovery report](results/FINDINGS.md), which also covers timed flashes and contact between patterns.

**Held-out test.** Each of 12 fresh starts supplied matched copies for three fixed lamps (north, south and west), core and edge placements, three scattered arrangements and the controls. The placement score measures the fraction of starting distance to the lamp closed by the center of **all** material at step 400, averaged over the three lamps within each start. The edge advantage met the rule of at least 10 positive paired differences and a median gain of at least 5 percentage points. For the north lamp, the center of **all** material moved away with core sensing and closer with edge sensing in only 3/12 starts. This whole-pattern measure is distinct from tracking the initially blind material in the discovery example.

**Closer is not the same as passing.** All 108 scattered comparisons ended closer than their matched dark controls, but those comparisons are nested (3 arrangements × 3 lamps within each of 12 starts), not 108 independent experiments. For a start to pass, at least two of its three arrangements had to clear all six checks under all three lamps, including enough approach, attachment and limited spreading. Only 5/12 starts did. See the [held-out findings](results/fable/FINDINGS.md) and [complete scores and failures](results/fable/scored/RESULT.md).

**No stable swimmer.** Eleven of the 12 starts already failed the intact-body definition before illumination. The one qualifying start split by step 20, both in darkness and in every scattered trial. A center can move when pieces redistribute, so these runs cannot establish intact steering or tell us how a stable swimmer would respond.

## The initially blind material did not stay optically isolated

<img src="visuals/mixing.png" width="760" alt="Core, edge and scattered sensing in matched copies of start 2101 at steps 0, 100 and 400. Across all 12 starts, median mass at locations with 30 to 50% sensitivity at step 400 is 26.8% for core, 28.6% for edge and 94.2% for scattered.">

A passive tracer followed material that was blind at the start; it did not prevent that material from responding later where it mixed with sensing material. By step 400, a median **94.2%** of the mass in scattered runs was in locations with **30% to 50%** local sensitivity. That band was chosen **post hoc** to describe the saved frames, not to decide success. In 10/12 starts, the whole pattern approached more under a lamp dimmed to 40% with all material sensing than with scattered sensitivity under the full lamp. That is consistent with spreading a weaker signal through the pattern; it does not establish that scattering and dimming are equivalent.

## Completed follow-up: intact hosts, no steering

The dark screen tested two starts for each of 31 candidate types: **9 of 62** starts passed, and only **TENDRIL, NODULUS and BIFIDA** passed on both starts. The follow-up gave a fixed 40% of material a permanent light response without passing that response to the blind 60%. Across the six admitted starts, two layouts and three lamp directions, **30 of 36** permanent-minority trials stayed intact, but **none met the steering rule**. Layouts and directions reuse the same starts.

The best intact whole-body approach closed **0.8914%** of the starting distance; the blind material in that trial closed **1.7188%** of its own starting distance. Both had to exceed **5%** as well as beat matched darkness. Even full-body sensing reached only **0.5474%** whole-body approach at best. Dark stability did not establish mobility under these lamps, so this miss does not isolate a limitation of minority sensing.

<img src="visuals/intact/overview.png" width="760" alt="Tendril, Nodulus and Bifida at lamp onset. Thirty of 36 trials with 40% sensing stayed intact; none passed the steering test. The best approaches were 0.8914% with minority sensing and 0.5474% with full sensing, from different trials, both below the 5% mark.">

[Full findings and all dark failures](results/intact/FINDINGS.md) · [Recorded observations](visuals/intact/hosts.gif) · [Offline replay](REPLAY_INTACT.md)

## Mirrored lamps: release or switch

The third study asked whether opposite lamps push a body **away**, and whether moving the lamp turns it around. It used 12 new starts, each with nine matched paths including darkness. **None of the four claims was established**, with only 5 of 12 dark controls healthy. Six of 12 starts literally reversed their net travel for both lamp directions after a switch (two also did so on release), but 0 passed the coordinated countersteer rule. With only 40% of the mass sensing, the travel and position gaps between that material and the rest both beat a uniformly dimmed twin in the same 9 of 12 starts, and in 2 of the 3 matched healthy ones. That contrast is descriptive. The earlier forward-steering result is unchanged.

<img src="results/retreat/full/figures/overview.png" width="760" alt="All 12 mirrored-lamp starts: decision counts, travel charts, final densities and a per-start table.">

*All 12 starts, including those with failed body checks. The pictured densities and travel charts are only the seed 3103 starts, with all material sensing and the first lamp north.*

[Findings](results/retreat/FINDINGS.md) · [Material check](results/retreat/MATERIAL.md) · [Animation](results/retreat/full/figures/switch.gif) · [Protocol](retreat/PROTOCOL.md) · [Offline replay](results/retreat/FINDINGS.md#reproduce-the-results-without-running-a-simulation)

## Vanished-lamp memory (`memory-v1`)

The fourth study wrote with a north or south lamp for 400 updates, waited 100 updates in darkness, then forked into an unchanged copy and a within-channel remixed copy (same visible density to rounding within each history). Both got the same uniform flash or darkness. **None of the four prospective screens passed:** `0/8` memory (`4/8` complete, all Bifida), `0/8` recoil (`1/8` healthy), `0/12` sorting (`6/12` eligible dark vs `8` needed), `0/4` delay N (inconclusive), and `1/4` delay B (all healthy, genuine miss). The four complete Bifida starts showed an exploratory pattern. The paired placement gap between opposite lamp histories was larger in magnitude at update 500 than at 400 (`+0.8%` to `+62.4%`). Its sign split `2:2`. This gap is not the raw marked-to-unmarked separation in one body. The signed flash readout compares two copies and is not travel. The protocol-reported `H = (J_N - J_S)/2` is the mean of its two direction-adjusted contrasts. `H` was positive in `4/4` minority starts and negative in `4/4` dim controls. It is small and does not rescue the failed directional prediction.

<img src="results/memory/full/figures/outcome.png" width="760" alt="All 8 core starts of the vanished-lamp memory screen, showing signed keep-minus-remix flash contrasts, dim-write bars, center signs, erasure status, secondary screen counts, and exclusion flags.">

*All eight core starts, including excluded Nodulus runs and the missed Bifida runs.*

[Findings](results/memory/FINDINGS.md) · [Independent second opinion](results/memory/SECOND-OPINION.md) · [Recount](results/memory/RECOUNT.txt) · [Protocol](memory/PROTOCOL.md) · [Bifida 3107 example](results/memory/full/figures/example_bifida_3107.png) · [Offline replay](results/memory/FINDINGS.md#reproduce-the-results-offline)

## Methods and offline replay

From the repository root, follow the prerequisites in [REPLAY.md](REPLAY.md):

```sh
python -B -m study.light.replay
```

This verifies four canonical raw archives and reproduces all 372 held-out scores offline from saved observations. It does not rerun the simulations. The discovery protocols for [sensitivity placement](graft/PROTOCOL.md), [contact and mixing](fusion/PROTOCOL.md) and [timed flashes](flash/PROTOCOL.md), and the [held-out protocol](fable/PROTOCOL.md) document the design. Collection records, hardware descriptions and source manifests accompany the raw archives. Local freeze and capture stamps describe the order recorded during those earlier runs, not independently verifiable timestamps or public preregistration. `fable/` and `results/fable/` are historical paths for the held-out placement test.

For the [intact-host follow-up](REPLAY_INTACT.md), run `python -B -m study.light.replay_intact` to verify and rescore the 62 dark-screen and 156 assay records offline. The [pre-run protocol](intact/PROTOCOL.md) gives the qualification and steering rules.

For the mirrored-lamp study, follow its [offline replay commands](results/retreat/FINDINGS.md#reproduce-the-results-without-running-a-simulation) to rescore the saved observations and rebuild its figures.

For the vanished-lamp memory study, follow its [offline replay commands](results/memory/FINDINGS.md#reproduce-the-results-offline) to rescore the 328 saved records, reproduce the post-hoc recount, and rebuild its figures.

[Back to the study index](../README.md)
