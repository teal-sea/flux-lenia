# Which part of the pattern moved?

**The 40% dispersed configuration came closest. It did not pass.** We needed the center of the initially non-sensing material to close more than 5% of its starting distance to each static lamp within 400 steps. Five individual lamp tests out of 54 passed all checks, but no configuration passed all three directions. The three lamps are alternative conditions from one settled state, not independent samples.

## When the whole is misleading

The table gives percent reduction of distance. Positive is closer. Each dark comparison tracks the same would-be blind material using passive tracers, relative to the same target location with the lamp off. Whole includes the sensing part. The matched-dark distance is additional context; the frozen selective check compares projected displacement with that material in darkness.

| Initial sensing pattern | Lamp | Initially blind | Same material, dark | Whole | Result for this lamp |
|---|---|---:|---:|---:|---|
| 20% dispersed | North | +6.491% | -0.764% | +6.548% | Pass |
| 20% dispersed | South | +6.422% | +0.699% | +6.617% | Pass |
| 20% dispersed | West | +1.524% | -1.405% | +1.595% | Short |
| 40% dispersed | North | +7.906% | -1.004% | +8.470% | Pass |
| 40% dispersed | South | +10.485% | +0.926% | +10.437% | Pass |
| 40% dispersed | West | **+4.970%** | -1.802% | **+5.496%** | Short |
| 40% core | North | -10.962% | -2.717% | -7.429% | Farther |
| 40% edge | North | +10.346% | +0.860% | +9.344% | Too much spreading |

West is the critical distinction. The whole pattern passes the distance cutoff. The blind 60% went from 38.91744 to 36.98329 cells away, about 0.01173 cells short of the boundary. Its unrounded score was 0.0496986275, not a pass. It beat the matched controls. The 0.050 printed by the frozen report is rounded. We did not extend the clock or change the cutoff.

The north response switched sign between core and edge at 20% as well as 40%. The effect is visible in the whole-mass metric too, so selecting different subsets to track cannot by itself explain the sign change. Edge sensitivity made the pattern too diffuse: at 40% north the blind radius grew to 1.979 times its starting value, above the 1.5 ceiling. With 40% dispersed sensitivity the corresponding value was 1.436. The pattern already had two dense regions after settling; it ended with five or six in the dispersed cases. Even the fully blind control ended with seven. This is redistribution of simulated material, **not** an intact animal swimming to a light. The gate is carried and locally averaged as material mixes; the tracer measures provenance, not permanent optical isolation.

## Two verification notes

1. **Like for like, 100% and native are identical.** In `scored/RESULT.md` the generated “100% (intact) arm vs native” comparison uses different statistics. In `helpers.py:475-493,607-636,754-762` the untagged native arm uses the whole center while the all-sensing arm lacks a blind remainder and defaults to the largest dense region. The final state digests agree for each pair. The whole centers and the largest-region centers each agree across all 21 saved samples when compared to their own counterpart. For both arms, whole-mass approach N/S/W was +13.714%, +13.797%, +16.395%; largest-region approach was +52.042%, -28.214%, +28.258%. This corrects the display comparison, not the partial-dose test. The original report is preserved. The runner selected exact fractions of total mass, including a partial final cell; the old live-mass note at the end of the protocol is superseded by the exact selection rule and the recorded achieved fractions.
2. **The lamp mismatch was CPU-dependent rounding.** An original local replay failed its byte-level lamp check. Matching NumPy 2.5.2 versions produced different last bits in Gaussian evaluation. All 65 directional records match the saved lamp fields. The 128 × 128 arrays differed from local regeneration in 705, 709 and 705 entries respectively, by at most one floating-point step (1.11 × 10⁻¹⁶ absolute). Masking wider CPU dispatch on the original hardware reproduced all three local hashes. On matching hardware, the unchanged scorer passed all 69 records twice with identical output, and reproduced the original smoke score. No digest gate was relaxed. The [saved lamp arrays](guest-lamps.npz) and [comparison data](comparisons.json) document the mismatch.

The [north-lamp](north/reel.mp4) and [three-lamp](reversal/reel.mp4) clips use the recorded frames only. Colored rings denote centers, not discrete particles. The [comparison data](comparisons.json) contains the unrounded per-condition checks and the matched control audit. The original raw capture predates the post-run interpretation in the local chronology.

The [held-out placement test](../fable/FINDINGS.md) followed up on this single start. Moving sensitivity from the core to the edge improved whole-pattern approach in 11 of 12 matched starts (median +5.38 percentage points), but scattered sensitivity passed the initially blind-material rule in only 5 of 12 starts (10 required). The [replay guide](../../REPLAY.md) covers verification of the archives and rescoring of the held-out test.
