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

**Separate proposed test.** Qualify a pattern that stays intact throughout a dark trial. Then compare a fixed minority whose light response remains tied to that material, rather than averaging into its blind neighbors, with matched dim-light and dark controls. This would test whether the minority can pull the rest along without spreading the light response. It is not part of the results here.

## Methods and offline replay

From the repository root, follow the prerequisites in [REPLAY.md](REPLAY.md):

```sh
python -B -m study.light.replay
```

This verifies four canonical raw archives and reproduces all 372 held-out scores offline from saved observations. It does not rerun the simulations. The discovery protocols for [sensitivity placement](graft/PROTOCOL.md), [contact and mixing](fusion/PROTOCOL.md) and [timed flashes](flash/PROTOCOL.md), and the [held-out protocol](fable/PROTOCOL.md) document the design. Collection records, hardware descriptions and source manifests accompany the raw archives. Local freeze and capture stamps describe the order recorded during the study, not independently verifiable timestamps or public preregistration. `fable/` and `results/fable/` are historical paths for the held-out placement test.

[Back to the study index](../README.md)
