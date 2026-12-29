# What could light control in Flux Lenia?

29 December 2026 | SYNTH_001 and OSCILLIS | 296 screen records, including controls and saved starting states. The 58 smoke checks are separate. These counts are not independent replications.

**Where the sensitivity began changed which way the material moved.** With one settled start, the same lamp and the same 40% of mass made light-sensitive, the initially blind remainder ended up 10.96% farther from the lamp when the sensitivity was in the core, but 10.35% closer when it was on the edge. The edge case spread too far to count as steering. Scattered sensitivity came closest to passing in all three directions. The [held-out follow-up](fable/FINDINGS.md) tested the placement effect and scattered sensitivity on fresh starts. No experiment demonstrated reliable control of an intact swimmer.

## Watch the actual recordings

[The discovery film](flux-light.mp4) is 49 seconds. The panels hold each saved image until the next sample. Lines connect measured centers. The renderer does not invent intermediate states. The dish has periodic edges. A lamp marker denotes a fixed location, not a moving target.

| Time | What to watch |
|---|---|
| 0:00 | Same north lamp, same 40% dose. Compare the core, edge and scattered arrangements. |
| 0:08 | Keep the scattered arrangement. Move the lamp from north to south to west in three copies of the initial state. |
| 0:16 | Two colors show the origins of the simulated material. The patterns touch, but the colors remain mostly separate. |
| 0:24 | Compare the first two panels. The two rings hardly move, despite a large apparent shift in the combined center. |
| 0:32 | One start ends in five significant regions in darkness and after a short flash, but one connected, lobed region under sustained light. |
| 0:41 | Two copies share one field. An early or late flash hardly changes their final spacing. |

## 1. Sensitivity scattered through the pattern nearly passed

The simulator uses shared neural weights. This test varied **which material could sense light**, not which material carried a different neural controller. A local sensitivity fraction was transported with the mass. A tracer recorded where the initially non-sensing portion went. As material mixes, origin is not the same as continuing optical isolation.

The score is the reduction in the distance from that portion's center to the lamp, divided by its starting distance. The frozen test required **more than 5% in every direction** after 400 steps, plus motion, attachment, limited spreading and superiority to both the blind control and the corresponding material tracked in the dark. All layouts used one settled starting state. Changing lamp placement is a control, not a new independent start.

| Fraction sensitive, scattered | North | South | West | Passed all three? |
|---|---:|---:|---:|---|
| 20% | 6.491% | 6.422% | 1.524% | No |
| 40% | 7.906% | 10.485% | **4.970%** | No |

The interesting miss is west. Counting **all** material gives 5.496%. Counting only the originally blind 60% gives 4.96986%, about 0.012 grid cells short. The same material in darkness moved 1.802% farther away. The response is worth checking, but the apparent pass depends on what you measure. None of the 18 partial configurations cleared all three lamps. The pattern split into several dense regions even in the dark; a shift in the center does not prove that one body swam.

At 20% under the north lamp, the core again moved the blind portion farther away and the edge brought it closer. That is a useful internal comparison, not independent replication. See the [sensitivity readout](graft/READOUT.md) and [comparison data](graft/comparisons.json) for the unrounded scores, matched dark comparisons and a correction to the automated 100% control display. Comparing the same quantity on both sides, the fully sensing and native controls were identical.

## 2. The pairs touched. None mixed enough to test strong fusion

Five pairs of OSCILLIS patterns carried archived eight-number vectors under a shared controller. A neutral tag followed each source. Positions after 600 dark steps were used to assess contact, mixing and movement; copies of each state then ran under darkness and three static lamps for another 400 steps. Controls included each parent alone, both bodies with the same vector, a uniform intermediate vector, a local weighted average of parental velocities, and a widely separated pair.

All five pairs crossed the low contact indicator of 0.005. The frozen `null_no_contact` label groups **insufficient mixing** with no contact. Here, all five had intermediate material but none reached the required 0.10 overlap. Overlap is the mass-weighted product of the two source fractions, from zero when separate to 0.25 for an equal, fully blended pair. In every pair, at least one source center moved less than the required two cells. No tested close pair met even the single-lamp 5% approach threshold; the best was 4.486%.

| Pair | Overlap | Intermediate mass | Net movement A / B, cells | Radius A / B, cells | Separation, cells |
|---|---:|---:|---:|---:|---:|
| leadsAB | 0.02394 | 8.81% | 1.26 / 0.15 | 19.97 / 17.83 | 39.87 |
| g0924ME | 0.03695 | 12.00% | 1.35 / 0.86 | 20.43 / 20.85 | 39.22 |
| g0926LM | 0.03468 | 13.23% | 0.76 / 2.11 | 22.29 / 20.59 | 41.09 |
| g0928LE | 0.02922 | 9.79% | 0.34 / 1.21 | 21.73 / 18.89 | 41.00 |
| founder01 | 0.03027 | 12.19% | 2.08 / 0.77 | 18.48 / 20.33 | 38.54 |

The table is at the dark-to-light transition. Even the largest overlap at the end of the lamp trials was only 0.0551. These runs do not establish whether substantially stronger mixing could produce a new ability.

### Why two controls looked like successes

The far-apart LM and LE controls passed the combined-center test in all three directions. That was misleading. The two starting positions were half a world apart on each axis. In a wraparound world their contributions to the circular mean nearly cancel, so small changes in the patterns can send the calculated center across the dish.

For LM under the south lamp, the pooled center shifted **51.14 cells** and appeared to get **69.73% closer**. The orange and blue source centers shifted only **0.86 and 1.14 cells**, getting 1.00% and 3.00% closer. The mean of their two distances decreased by 1.63%. The pooled horizontal circular-moment magnitude dropped from 0.0276 to 0.0047, close to the zero at which the center becomes undefined. Each source separately stayed above 0.68 on both axes at the recorded frames. This is a measurement artifact, not evidence that the two bodies traveled together.

The sensitivity test was checked for the same failure mode. In all 54 partial cases, the whole and blind centers had magnitudes above 0.60 on both axes at every saved frame. That rules out near-cancellation of this kind at those samples, not fragmentation. See the [fusion](fusion/centers.json) and [sensitivity](graft/center-strength.json) center diagnostics. These are additional checks, not changes to the scoring criteria.

## 3. A short flash did not steer. Sustained light changed one shape

The three dark starts moved 0.23, 0.63 and 0.05 cells in the final 64 steps, far below the six-cell minimum for a meaningful heading. An angle measured from almost zero motion is not evidence of steering. This rules out using these starts for timing control, not the idea in a genuinely swimming pattern.

The two-body test still ran. One copy started 96 steps earlier and both then shared the same dish. Across four pulse times, the largest final separation change relative to darkness was **0.0293 cells**, against eight required. No crowd run was warranted.

At step 384, start S3 showed five significant regions in the dark and after each of eight pulse timings, versus one connected region with several lobes when the uniform light stayed on from step 32. The other starts did not show that contrast. This is a one-start observation at a fixed image threshold, not a count of creatures or evidence of permanent prevention of splitting. See the [region counts](flash/regions.json).

## What the held-out follow-up found

The [held-out placement test](fable/FINDINGS.md) repeated **40% scattered** sensitivity on fresh starts and arrangements with the same three lamps, endpoint, matched dark controls and 5% cutoff. Scattered sensitivity passed the initially blind-material rule in 5 of 12 starts, short of the required 10. Edge sensing beat core sensing on whole-pattern approach in 11 of 12 matched starts, with a median difference of +5.38 percentage points. The held-out panel did not demonstrate intact steering.

## Verification and replay

- Flash 35, sensitivity 69, fusion 192. In the local study chronology, the three raw archives were checksum-verified before scoring. The flash score reproduced byte for byte. The fusion replay matched except for the scoring timestamp. The original sensitivity scorer matched twice on the same CPU family. On a different CPU, Gaussian field generation differed by at most one floating-point step. See the [sensitivity verification notes](graft/READOUT.md) for the mismatch and archived lamp arrays. No integrity check or threshold was relaxed. Smoke records are separate and do not enter the screen scores.
- The [film metadata](video.json) records chapter times, checksums and stream properties. The full H.264 file decoded successfully. The [sequence file](sequence.ffconcat) and per-clip provenance identify the raw recordings. In a clip's `input` field, each `!` descends into a nested archive or the directory inside it; the outer path is relative to the repository root.
- See the [study README](../README.md) for the visual guide and [offline replay instructions](../REPLAY.md). `python -B -m study.light.replay` verifies four raw archives and recomputes the discovery and held-out scores from stored observations. The sensitivity screen checks saved lamp fields separately if local regeneration differs. This does not rerun the simulations. Archived protocol and source stamps describe local chronology, not a public preregistration or independently verifiable timestamps.
