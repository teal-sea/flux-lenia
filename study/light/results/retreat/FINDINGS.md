# Light changed the balance of motion inside Flux Lenia bodies

**The 108 paths from 12 starts did not establish that light can steer an intact body away.** At step 1,000, the strongest whole-body response to full light, measured as half the difference in travel between opposite lamps, was 0.714 grid cells. The target was one cell. This is true even if we count broken bodies. Only five of the twelve unlit controls passed the full run, so there were too few intact comparisons to establish any of the four claims.

The lead is a difference **within** the material. When only a fixed 40% could sense the lamp, its signed response exceeded the remaining 60%'s in 11 of 12 starts. The comparison is a dim lamp at 40% strength for everyone, which matches the nominal average sensitivity but not necessarily the light each piece of material receives. The median gap was **+0.429 cells**, compared with **+0.001** when all the material could sense a uniformly dimmer lamp. Only three starts passed every health check needed for this particular comparison. Two showed a larger gap under minority sensing; one did not. This is a reason to test whether we can control the relative motion, not proof we can.

[All 12 starts](full/figures/overview.png) · [Light off versus light switched](full/figures/switch.gif) · [Frozen protocol](../../retreat/PROTOCOL.md) · [Original score](full/scored/summary.txt) · [Independent readout](full/diagnostic/summary.txt) · [Class-by-class check](MATERIAL.md)

The protocol calls for comparing the fixed-minority and dim responses. Reading the gap between the two groups as a lead is exploratory, not a fifth decision, and it does not turn any of the four claims into a pass. The model can give sensing and blind material different velocities directly, so a gap alone is not proof of cooperation.

<img src="full/figures/switch.gif" width="760" alt="Saved frames and travel charts for seed 3103 of Tendril, Nodulus and Bifida. The north lamp is on for the first 1,000 steps. In one column it then goes off, and in the other the south lamp turns on. All three examples failed a dark-control body check.">

*A fixed illustration, chosen before scoring: seed 3103, first lamp north, all three species. All material could sense the lamp, so this is not the minority comparison. All three examples failed a dark-control check, so none of them shows successful steering.*

## What the experiment could decide

Tendril, Nodulus and Bifida each used the same four new seed numbers, 3103 through 3106. The unit is a species and starting state, not a path. Each of the 12 starts settled in darkness for 360 updates. The nine paths per start shared the same initial physical state. One stayed dark. For each of two opposite lamps, three paths received light for 1,000 updates and then darkness for 1,000: everyone at full strength, everyone at 40% strength, or just the fixed 40% at full strength. A fourth path per direction shared the full-strength history through step 1,000 and then switched to the opposite lamp. Food was off. No training or changes to the engine, genomes or lamp inputs were involved.

| Frozen question | Starts passing, out of 12 | Why the distinction matters |
| --- | ---: | --- |
| Did both lamps bias motion away relative to the same unlit start? | 2 | Slowing an approach can pass this test. |
| Did the material retreat together, then retain the displacement? | 0 | No full-sensing response reached one cell. |
| Did the light-sensitive minority carry the blind mass along? | 0 | This required the preceding test to pass, so it is not an independent rejection of coupling. |
| Did moving the lamp redirect the whole body and each of its three original bands? | 0 | Even ignoring health, no start had all three bands respond the right way relative to switching off for both lamp histories. |

Each question needed 10 of 12. Seven dark controls became untestable and stayed in the denominator. Five first failed the component-count rule, one failed the fraction-of-mass-in-body rule and one lost a reliable center for the unmarked mass. No starts were replaced. Only Nodulus 3105 and Bifida 3104 passed all nine paths' health checks at all 101 sample times. These engineering criteria are not significance tests. A small or inconsistent response in these hosts says nothing universal about all possible hosts, and the earlier forward-steering test stands unchanged.

## Why a turn can be misleading

The primary quantity is the signed **travel of the material**, not the center of the image. With south positive, let `Y_N`, `Y_S` and `Y_dark` be cumulative mass-weighted vertical travel under a north lamp, a south lamp and darkness. The two away responses are `Y_N - Y_dark` and `Y_dark - Y_S`. Their average `R = (Y_N - Y_S) / 2` cancels the shared dark term. Positive `R` alone does not establish motion away under either particular lamp. The dark run still matters for each sign and for body health.

At step 1,000 with full sensing, 8 of 12 starts moved away in world coordinates under both lamps, 7 of 12 improved in both directions relative to darkness, and 6 did both before screening for health. Across all starts the median `R` was +0.140, +0.360 and +0.286 cells at steps 400, 1,000 and 2,000. These are separate medians, not retention estimates. The largest step-1,000 response came from Tendril 3105, which failed its dark check at time zero. Among starts healthy in darkness and under both full-light paths, the largest response was +0.402. Nodulus 3105 moved north under **both** lamps: 0.145 cells north with the north lamp, 0.949 north with the south lamp and 0.327 north without light. It passed directional bias but did not retreat both ways.

All 24 matched switch and release pairs agreed through the branch point. Over the next 1,000 steps, 6 of 12 starts reversed the sign of their net vertical travel for both initial lamp directions when the lamp changed sides. **Two of those six also reversed when the light simply went out.** Four reversed only on a switch, none only on release and six did neither. These are signs of half-run totals, not instantaneous U-turns. These literal reversals are descriptive only. The number of starts that passed the coordinated countersteer rule was 0. Eight had extra travel in the desired direction relative to release in both comparisons, but none had it in all three separately tracked bands for both comparisons.

**Bifida 3104 shows exactly where coordination failed.** It stayed healthy throughout. After starting with the north lamp, it moved 0.044 cells north when the light moved south, versus 0.063 cells south when the light went out. Yet the material that began in the northern third moved 0.043 cells *less far north* than its released twin. The whole-body mean hid that disagreement. This example was examined after scoring, not selected as the display case.

In the [animation](full/figures/switch.gif), the two columns diverge after step 1,000: the left goes dark and the right receives light from the south. The charts show actual travel, not the difference from darkness. The [overview](full/figures/overview.png) includes every start.

## What the whole-body average hid

At step 1,000, when only the marked 40% could sense light, the marked response was positive and the blind response negative in **7 of 12** starts. With the same labels and uniform 40% sensitivity, **0 of 12** had that ordering; one showed the opposite ordering. These are opposite **responses to changing lamp side**, not necessarily two groups traveling in opposite directions in a single world. The nominal mean sensitivity matched; the actual light at every piece of material need not match.

| Start healthy in darkness and both directions of both compared treatments | Marked only: marked / blind `R` | Uniform dim: same two labels' `R` |
| --- | ---: | ---: |
| Nodulus 3105 | +0.788 / −0.331 | +0.532 / +0.607 |
| Bifida 3104 | +0.249 / −0.022 | +0.367 / +0.336 |
| Bifida 3105 | +0.060 / +0.083 | +0.066 / +0.055 |

Nodulus 3105 is the clearest example: weighting +0.788 by 40% and −0.331 by 60% leaves only +0.116 cells for the whole. Across the 12 starts the median whole responses were +0.101 with the sensing minority and +0.111 with uniform dimming. Each treatment had the larger whole response in six starts. The within-start difference in the **class gap** favored minority sensing in 10 of 12. Its median was +0.175 at step 400, +0.414 at 1,000 and +0.392 at 2,000, after 1,000 updates without light.

A [post-hoc check using the saved class positions](MATERIAL.md) instead of cumulative travel also gave a positive directional separation in 10 of 12 starts with minority sensing. At step 1,000, the travel gap beat uniform dimming in 10 of 12 starts and so did the position gap, but not in exactly the same starts: both beat it in **9 of 12**, including only **2 of the 3** fully matched healthy starts. It is the same experiment and not an independent replication. Deformation and disintegration remain possible explanations in the full set.

The full-strength switch in this experiment lit all the material, so it does not show whether a sensing minority can be countersteered.

## A question for a future experiment

This has not been run, and it is neither a result nor a registration. Can a directional light leave a hidden arrangement of sensing material that changes how the whole body later responds to a uniform flash? One could write with a north or south lamp, wait in darkness, then compare an unchanged copy with a remixed one. The remix would spread light sensitivity uniformly within each channel while keeping each cell's total density and each channel's sensing mass fixed. Both copies would get the same spatially uniform flash, each with a paired dark twin. The measure would be actual whole-material travel after opposite writes. It would be interesting if a difference between writes vanished on remixing and was not explained by the dark twins drifting apart. Separation of the material alone would not count.

## Reproduce the results without running a simulation

The [screen](full/screen/) holds 12 settled states, 108 time series, 108 frame sets, a source manifest and a completion receipt. The [primary result](full/scored/score.json) and the [second reader](full/diagnostic/readout.json) agree on 9,900 numbers with a maximum absolute difference of 8.88 × 10⁻¹⁶ (rounded). The reader recomputes contrasts from the same observations. Neither tool reconstructs the physical evolution, and neither can independently attest the measured travel. The periodic-grid direction check found no whole or unmarked center outside the relevant sector in 10,908 samples each. Four unmarked observations had low but nonzero moment magnitudes.

From the root of a clone, use Python 3.13.5, NumPy 2.5.2, SciPy 1.18.1, Pillow 13.0.0 and the DejaVu Sans and Sans Mono fonts. Exact image bytes can depend on the font and rendering libraries. The commands write to fresh directories, do not use JAX, and compare the results with the included files.

```sh
set -eu
unset PYTHONPATH PYTHONHOME
export OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1
R=study/light/results/retreat/full
work=$(mktemp -d)
python -EsB -m study.light.retreat.score --input "$R/screen" --out "$work/scored"
diff -qr "$R/scored" "$work/scored"
python -EsB -m study.light.retreat_check.readout --input "$R/screen" --score "$work/scored/score.json" --out "$work/diagnostic"
diff -qr "$R/diagnostic" "$work/diagnostic"
python -EsB -m study.light.visuals.retreat.render --input "$R/screen" --score "$work/scored/score.json" --out "$work/figures"
diff -qr "$R/figures" "$work/figures"
printf 'Scores, independent readout and figures match. No simulation was run.\n'
```

## Provenance

The protocol and sources were frozen privately before the screen, and the observations were committed privately before scoring. There was no public preregistration, and the commit order in this repository is not evidence of when things happened. The [protocol](../../retreat/PROTOCOL.md) is left as frozen. Its "no publication" condition applied to collecting the data; this release was authorized separately afterwards. This repository holds the scientific observations, source files and results, not the private history or machine records. Separate engineering rehearsals used seed 3198 and contribute no scientific observations.
