# Can one part of a simulated shape steer the rest?

**Light changed where the material ended up, but no intact body was steered.** Moving the same 40% light sensitivity from the core to the edge increased the fraction of the starting distance the whole pattern’s center closed toward the lamp. The edge won in 11 of 12 matched held-out starts, by a median **5.38 percentage points**. Scattered sensitivity passed the original rule for the initially blind material in **5 of 12 starts** (10 required). In all 36 edge lamp tests, the initially blind material spread too far to pass that rule. The [one-start discovery](../graft/READOUT.md) motivated this test but did not enter its scores.

## What the apparent success looked like

With the sensitive material scattered at random, the center of the initially blind 60% finished closer to the lamp than the same material in darkness in **108 of 108 comparisons**. That is three random arrangements and three lamp directions for each of 12 starts, not 108 independent experiments. The median gain across starts was 8.77 percentage points.

The distinction is that “initially blind” is a label for where material came from. Each location receives the lamp signal multiplied by its local fraction of sensitive material. That fraction moves and mixes with the material. The initially blind part does not necessarily stay out of the light signal.

**A check of the saved images explains why that distinction matters.** At the start, almost all locations were either fully sensitive or completely blind. By step 100, a median 73.1% of the mass in the scattered runs was in locations with 30% to 50% sensitivity. By step 400 that reached **94.2%**. The core and edge runs ended at 26.8% and 28.6% respectively. These are averages within each start, then medians over starts. The 30% to 50% band was chosen after scoring to describe mixing, not to decide success.

This looks more like spreading a weak signal through the pattern than a few sensors directing a blind body. The control supports that interpretation: when every location could sense a lamp at 40% brightness, the pattern’s center did better than scattered sensitivity under a full lamp in **10 of 12** starts. The comparison does not prove that the two mechanisms are identical.

## The four decisions set before the run

| Question | Observed | Decision |
|---|---|---|
| Does scattered sensitivity move the initially blind material reliably? | 85/108 lamp tests passed all six checks. Only 16/36 arrangements passed in all three directions. Only 5/12 starts passed with at least two of their three arrangements. | No. Required 10/12 starts. |
| Did it move as one intact body? | 11/12 starts failed the body definition before illumination. The one suitable start split by the first check at step 20, both in darkness and in every scattered run. | Unsuitable for a general test of intact movement. No intact success. |
| Does the edge beat the core on the whole pattern? | 11/12 positive; median +5.38 percentage points. | Yes. Required at least 10 positive and a median of at least +5 points. |
| Does scattering beat dimming on the whole pattern? | 2/12 positive; median −1.62 percentage points. | No. Required at least 10 positive and a median of at least +2 points. |

**Why the body test matters.** Nine starts already had multiple dense pieces. Two more had only one significant piece but less than 80% of the mass inside it. All 108 scattered trials ended in 3 to 9 pieces, with a median of 6; the largest held a median 37.9% of the mass. All 12 unlit controls also ended in multiple pieces. This setup cannot establish that light caused breakup, or that a stable swimmer could not be steered.

**Follow-up proposed at the time:** qualify a simulated shape that stays in one piece for the full dark trial, then give a marked minority a permanent light response tied to that material so it cannot be averaged into the blind majority. The proposal compared matched light, dim and dark conditions to test whether a sensing minority could pull the rest along without spreading the response. The [completed follow-up](../intact/FINDINGS.md) reports that separate test; it does not change the results here.

## Matched starts

For each new SYNTH_001 start, the same settled pattern saw the north, south and west lamps in separate runs. Numbers below are the percent of initial distance closed by the center of all material after 400 steps, averaged across directions. Scattered also averages three arrangements. Positive values mean closer. The differences are percentage points (pp), paired before taking medians. A north reversal means the core moved away and the edge moved closer for that lamp. This occurred in only 3 of 12 starts. The [comparison figure](audit/placement.png) shows start 2101 under the north lamp, a fixed example where the core beat the edge for that one lamp.

| Start | Core | Edge | Edge - core (pp) | North reversal | Dispersed | Dim lamp | Dispersed - dim (pp) | Full lamp | Dark |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 2101 | +4.069% | +6.211% | +2.143 | no | +7.717% | +9.402% | -1.685 | +16.056% | +0.413% |
| 2102 | -0.168% | +6.370% | +6.537 | yes | +9.782% | +11.439% | -1.657 | +11.482% | +0.266% |
| 2103 | -0.682% | +5.664% | +6.346 | no | +5.931% | +7.449% | -1.518 | +12.577% | -0.738% |
| 2104 | +9.025% | +9.453% | +0.427 | no | +18.104% | +20.851% | -2.747 | +21.293% | +3.032% |
| 2105 | +7.742% | +4.432% | -3.309 | no | +18.961% | +18.438% | +0.523 | +28.600% | -0.771% |
| 2106 | +1.811% | +7.387% | +5.577 | no | +8.024% | +9.985% | -1.961 | +15.430% | +0.841% |
| 2107 | +3.099% | +5.039% | +1.939 | no | +8.380% | +8.230% | +0.150 | +15.314% | -0.125% |
| 2108 | -3.389% | +8.070% | +11.460 | yes | +6.034% | +8.125% | -2.091 | +13.244% | -0.177% |
| 2109 | +13.999% | +24.847% | +10.849 | no | +20.384% | +20.584% | -0.199 | +29.874% | +1.152% |
| 2110 | +2.772% | +5.199% | +2.428 | yes | +6.755% | +8.398% | -1.643 | +13.898% | +0.120% |
| 2111 | +2.806% | +7.988% | +5.182 | no | +9.991% | +11.592% | -1.601 | +14.560% | +0.668% |
| 2112 | +13.245% | +19.061% | +5.816 | no | +20.221% | +21.344% | -1.123 | +29.678% | +0.333% |

The original test required the initially blind material to close **more than** 5% of the distance in every direction, outperform zero sensing and its own unlit projection, stay attached, avoid excessive spreading and clear a speed floor. It is stricter than ending closer than in darkness. The controls preserve the exact chosen material in the unlit copy. For intact movement, the dense region also had to remain a single connected piece holding at least 80% of total and initially blind mass at every check, with well-defined centers and both the whole and dense region closing more than 5% of the distance.

## What the additional checks do and do not say

- The edge advantage was already positive in all 12 starts at the first saved step after illumination, with a median of +0.58 points. The edge received more initial mass-weighted light than the core in only six starts; in five of the other six it still won. Where sensitivity starts changes which intensities are sampled. These comparisons do not isolate the later light history or prove a mechanical cause.
- The 108 matched-distance comparisons, mixing band, time course and piece distributions are descriptive checks on the archived trial, not extra pass criteria. Only the 12 fresh starts entered the decisions. The original discovery and 31 short validation records were excluded. No training, changes to engine physics, or extensions to the clock.
- The independent checker agreed on the material, placement and dimming decisions. Replacing the original speed measure with strict four-neighbor tracking changed one lamp result (2103, scattered arrangement 1, west) but no arrangement or start verdict. The frozen score stands. A separate recount of 720 stored frames differed from the full-precision time series once: 2112, arrangement 1, west, step 100. One value in the half-precision image lies within rounding distance of the density cutoff. This run failed the intact rule at step 0 and many other samples. The intact conclusion does not depend on that frame.

## Evidence and replay

The recorded local chronology is protocol freeze, execution, raw collection, then main scoring and independent audit. The [protocol](../../fable/PROTOCOL.md) and source stamps describe that local order, not public preregistration or an independently verifiable timestamp. All 372 main records passed integrity and control checks. Primary scores from the checkout and separately packaged source matched byte for byte. The independent analysis checks the saved observations, not a second simulation.

- [Complete scores and failures](scored/RESULT.md), with unrounded [start scores](scored/starts.json) and [trial scores](scored/trials.json).
- [Independent checks](audit/audit.json) and [descriptive diagnostics](audit/readout.json).
- [Canonical raw archive](raw/collect.tar.gz), [collection record](raw/collection.json), [hardware description](raw/hardware.json) and [source manifest](raw/source-manifest.json).

Run `python -B -m study.light.replay` from the repository root to verify four canonical raw archives and reproduce all 372 held-out scores offline. See [REPLAY.md](../../REPLAY.md) for prerequisites and what is checked. The `fable/` path is historical, not the name of a separate experiment.
