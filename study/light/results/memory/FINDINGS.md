# The lamp left a physical trace. The flash did not reliably read it.

**Flux Lenia · 30 December 2026**

None of the eight starts passed the directional memory test. Only four had all the comparisons needed to interpret the response. In those four Bifida starts, the placement of light-sensitive material still differed after 100 updates in darkness depending on which side the lamp had been on, and changing it changed what the flash did. **The study did not show that the body could read out lamp direction from that trace.** The paired placement gap we checked split evenly in sign across starts. No complete start reached the required signed flash readout in even one direction. That readout is a difference between responses, not travel. The trace and the averaged interaction below are exploratory observations, not a memory pass.

[See every start and both lamp directions](full/figures/outcome.png) · [Independent second opinion (Fable 5.2, Gemini 4 Carbon, Opus 5.6)](SECOND-OPINION.md) · [Frozen rules](../../memory/PROTOCOL.md) · [All test counts](full/scored/summary.txt) · [Per-start measurements](full/scored/score.json)

## What the twins isolate

We shone a lamp from the north or south for 400 updates, then turned it off for 100. In the main condition only 40% of the material sensed light. In the dim control all material sensed it at 40% strength. At the end of darkness, we kept the placement of the marked material in one copy and remixed it within each channel in another, preserving the total at every location and both classes' channel masses. Each copy then received either the same spatially uniform flash or another 200 updates in darkness.

In the [Bifida 3107 image](full/figures/example_bifida_3107.png), compare the two leftmost columns. The visible totals in the top row agree closely. Their largest per-cell difference is about 3.3 × 10⁻¹⁶. In the row below, 5.7% of the marked mass for the north history and 6.2% for the south history sits elsewhere after remixing. The percentages are half the absolute difference summed over the two normalized marked maps. The [Nodulus 3107 example](full/figures/example_nodulus_3107.png) shows why a later frame that looks intact cannot rescue a failed earlier history. We chose both examples before seeing results.

For each layout we subtracted travel in darkness from travel under the flash. We then subtracted the remixed response from the kept response, signing the result so positive means away from the original lamp. This is a **difference in responses**, not how far the body moved. In each direction, this signed contrast (`s·J`) had to reach **0.05 grid cells**, beat the absolute dim-write contrast, and have a positive corresponding center contrast. Support required six of the eight starts. The stronger claim that remixing erases a readable response also failed, 0 of 8.

| Bifida start | After north lamp | After south lamp | What limited the result |
|---|---:|---:|---|
| 3107 | −0.002494 | +0.002734 | The north contrast had the wrong sign. |
| 3108 | +0.029813 | −0.001202 | The strongest single response did not reverse correctly. |
| 3109 | +0.001938 | +0.003771 | The dim control was larger in magnitude in the north case. |
| 3110 | +0.014827 | +0.009920 | Both directions beat dim and had the right center sign, but both were too small. |

Bifida 3110 had the strongest **weaker** direction (`+0.009920`, `19.84%` of the required `0.05`). Its keep-minus-remix contrast relative to darkness (`s·J`) had the predicted sign at all ten nonzero read samples on both sides. This describes a difference in responses, not travel. At the end of the flash, net travel of the kept copy's material was northward after both lamp histories (`-0.045541` after north, `-0.007344` after south; south is positive). It was not northward throughout. After the south lamp it was `+0.005476` (south) at read update 20 and ended north at update 200. Across the four complete starts, no sampled `s·J` between updates 20 and 200 reached `0.05`. These time-course checks are descriptive. The samples are not extra trials, and the endpoint is unchanged.

| Bifida 3110 old lamp | Kept copy raw travel (south +) | Flash minus dark, signed away | Keep minus remix, signed away (`s·J`) |
|---|---:|---:|---:|
| North | −0.045541 | +0.024661 | +0.014827 |
| South | −0.007344 | +0.002190 | +0.009920 |

After independent review ([SECOND-OPINION.md](SECOND-OPINION.md)), one protocol-reported average stood out as an exploratory pattern. `H = (J_N - J_S)/2` is the mean of the two direction-adjusted contrasts. It does not replace either one. `H` was positive in all four complete Bifida minority starts and negative in all four dim counterparts. It is small, unregistered as a pass rule, nearly cancels in 3107, and is driven mainly by one side in 3108, so it does not rescue the two-sided prediction.

In this table, the gap is the paired change between opposite lamp histories, defined in the exploratory check below. It is not the raw separation of marked and unmarked material in one body. TV means total variation distance. It is half the sum of absolute differences between two normalized maps. Summed TV collapses the three channels before comparing. Per-channel joint TV keeps them separate.

| Bifida start | Minority `H` | Dim `H` | Change in gap magnitude, step 400 to 500 | Visible N vs S summed TV (min / dim) |
|---|---:|---:|---:|---:|
| 3107 | +0.000120 | −0.005420 | +4.32% | 6.16% / 6.32% |
| 3108 | +0.014305 | −0.007805 | +51.98% | 6.63% / 6.91% |
| 3109 | +0.002855 | −0.002054 | +0.82% | 5.51% / 5.57% |
| 3110 | +0.012373 | −0.000327 | +62.40% | 6.80% / 6.93% |

At the fork (update 500), kept and remixed copies matched in visible total density within each history. Across the four complete Bifida starts, minority and dim, the largest per-cell difference was less than `4.5 × 10⁻¹⁶`. But north and south histories already differed visibly by `5.51%` to `6.80%` normalized summed-density TV (`25.0%` to `37.0%` per-channel joint TV), comparable to the dim controls (`5.57%` to `6.93%` summed TV; `24.4%` to `37.9%` per-channel joint TV). The magnitude of the paired placement contrast was also larger at update 500 than at 400 in all four starts. This does not mean it rose monotonically. It is an exploratory pattern, as is `H`.

**Why only four?** Nodulus 3107, 3109 and 3110 failed the component-count rule during their required histories. Nodulus 3108 stayed physically healthy, but two independent dark comparisons exceeded the 10⁻⁸ density tolerance (1.1464 × 10⁻⁸ and 1.0370 × 10⁻⁸). Five starts were physically healthy; four passed the additional comparison checks. All four were Bifida. Their maximum dark-copy differences were below 9.3 × 10⁻¹¹ in density and 8.8 × 10⁻¹⁴ cells in travel. The other four count against the registered target, but they are not four measurements of zero response.

## What survived the dark interval? Exploratory check

We used the saved circular positions of marked and unmarked material. For each lamp, subtract the initial marked-minus-unmarked north-south separation from the separation at the time of interest. Take half the north-history change minus half the south-history change. This paired contrast, in grid cells, measures how much the **relative placement** depended on the old lamp. It is not the travel measure above. Positive and negative indicate opposite orderings of the two histories.

| Bifida start | Lamp just off | After 100 dark updates | Dim control after darkness | After remixing at the same instant |
|---|---:|---:|---:|---:|
| 3107 | +0.418320 | +0.436402 | −0.015554 | +0.001982 |
| 3108 | −0.131078 | −0.199214 | +0.001968 | −0.000466 |
| 3109 | +0.294622 | +0.297046 | +0.001812 | −0.000320 |
| 3110 | −0.067247 | −0.109210 | −0.002561 | −0.001348 |

In all four starts the contrast retained its own sign and exceeded the matched dim contrast in magnitude at each of the six samples from 400 through 500. At 500 its smallest magnitude was 0.109210, versus a maximum of 0.015554 for dim and 0.001982 after remixing. But two starts had each sign. One fixed sign rule would interpret half of these pairs backwards. And the largest remaining separation, in 3107, did not give the strongest flash response.

Restricting the final measurement to the largest connected part of the body preserved all four signs. That check uses the unrounded state at the fork, four-neighbor connectivity across the periodic edges and the same 8%-of-peak density cutoff as the body test.

This comparison uses both lamp histories. It does **not** show that an observer could identify the old lamp from one body, that all information was in the marked material, or that the body could use it. The north and south histories can differ visibly. Only the kept and remixed copies *within* a history were required to look the same at the start of the read.

The [recount](recount.py) uses the frozen score only for eligibility, center readout and cross-checks. It reconstructs the marked circular moment from the mass-weighted whole and unmarked moments, checks the fork against the kept copy, and recomputes 16 final travel contrasts from all six original mass bands. Each agrees with the scorer to less than 10⁻¹² cells. The minimum class moment magnitude was 0.422127 and the maximum absolute separation was 2.000221 cells on a 128-cell circumference, far from a half-turn ambiguity. [Exact output](RECOUNT.txt)

## Three other predictions

| Test | Result | Interpretation |
|---|---|---|
| Switching the lamp drives opposing flows | 0 of 8 Nodulus starts passed; 6 required. | Only 3111 retained every required control. Its unmarked material moved south under both switch directions, by 0.768 and 0.640 cells. No start passed even the unmarked-only rule. Too few intact cases for a general conclusion. |
| The classes exchange places without comparable body motion | 0 of 12 passed either the recoil or the stronger in-place rule. | Only 6 dark controls remained healthy through 1500; 8 were required. Four starts had all matched paths. No dim path mimicked the prediction. The eligibility requirement failed. |
| The unmarked material responds later, or stays nearly still relative to darkness | Nodulus: 0 of 4 fully healthy, inconclusive. Bifida: 1 of 4 passed with all 4 healthy; 3 required. | The Bifida prediction genuinely missed. Only 3109 combined marked departures above 0.2 with unmarked departures below 0.05 in magnitude under both lamps at 1000. Neither species had a dim mimic. These thresholds do not measure transmission speed. |

No test established steering. The split in the sign of this separation measure across starts does not rule out a different representation, such as a body-relative layout or a higher-order spatial pattern. A pilot check on the saved float64 states would test one unambiguous, physically defined single-layout rule (holding out each start whole and comparing against visible-only and dim controls), though four starts provide limited power and any external decoder still would not prove the body reads out the trace.

## Reproduce the results offline

There were 16 distinct species-and-seed starts, 144 jobs with shared prefixes, 328 records, 14,188 recorded samples and 258,160 updates. Related trajectories are not independent replications. A separate 75-record calibration checked the machinery, not the hypotheses. The run used 1.13 included weighted VM-hours, with no incremental charge. The box was released. The original engine, species, lamp inputs and earlier results were unchanged.

The protocol and scorer were frozen locally before the run. Raw measurements were archived before screen scoring. This directory contains the screen, pinned sources, scores, figures, recount and independent second opinion, not the private controller, launch history or calibration. Its timestamps are not independent evidence of public preregistration. Replaying the saved data checks the numerical results, not the simulation itself.

Run the following from the extracted root with a fresh output directory. Reference environment: Linux x86-64, Python 3.13.5, NumPy 2.5.2, SciPy 1.18.1 and Pillow 13.0.0. The simulator used JAX 0.11.1; no simulation is needed for this replay. `python` should point to the reference environment. Differences in image libraries can affect PNG bytes.

```bash
set -eu
export OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1
M=study/light/results/memory
D=$M/full
mkdir replay
python -EsB -m study.light.memory.score --input "$D/screen" --out replay/scored > replay/stdout.txt
cmp "$D/scored/summary.txt" replay/stdout.txt
diff -rq "$D/scored" replay/scored
python -EsB -m study.light.results.memory.recount > replay/recount.txt
cmp "$M/RECOUNT.txt" replay/recount.txt
python -EsB -m study.light.visuals.memory.render --input "$D/screen" --score replay/scored/score.json --out replay/figures
diff -rq "$D/figures" replay/figures
```
