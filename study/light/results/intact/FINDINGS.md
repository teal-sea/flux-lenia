# Intact hosts, but no steering by a light-sensitive minority

**Three of 31 candidate types stayed intact in darkness on both starts.** When only a fixed 40% of their material could sense light, 30 of 36 trials stayed intact at every check, but **none met the steering rule**. The best intact trial closed **0.8914%** of the whole body's starting distance to the lamp. The test required **more than 5%**. Even with the whole body sensing the full lamp, the best was **0.5474%**. These maxima came from different trials. They do not measure an advantage for either treatment.

This completes the proposed follow-up to the [held-out placement study](../fable/FINDINGS.md). That study tracked *initially* blind material that could later receive a light signal where it mixed with sensing material. Here the blind material in the minority-sensing treatment never received light directly, even where the two types occupied the same cell. The earlier placement scores are unchanged.

## Which hosts passed in the dark?

The [pre-run protocol](../../intact/PROTOCOL.md) screened 30 catalogued species plus the SYNTH_001 reference, each with the same two fresh spawn seeds, 3101 and 3102. After 360 dark settling steps in a food-free periodic dish, the screen checked steps 0 through 400, every 20 steps. A start needed exactly one significant four-neighbor component (wrapping across dish edges) at every check. Its cells had to exceed 8% of the current peak density, its area had to be at least 12 cells, and it had to hold at least 80% of total mass. Both axes of the circular center needed a moment magnitude of at least 0.2.

| Dark outcome | Candidate types | Passing starts |
| --- | ---: | ---: |
| Both starts passed: TENDRIL, NODULUS, BIFIDA | 3 | 6 |
| One start passed: GLOBULA (3102), QUASARIA (3101), XENIA (3101) | 3 | 3 |
| Neither start passed | 25 | 0 |
| Total | 31 | 9 of 62 |

Of the 53 failed starts, 35 failed at cue-on and 18 failed at a later check. Only the three double-pass hosts qualified, so the three-host cap excluded no qualifier. The [complete dark-start outcome and failure list](scored/score.json) is the `screen` object: each of the 62 start IDs has a `pass_body` verdict and a `failure_steps` map giving **every failed step and its exact failed checks**. An empty map means all 21 checks passed. Dark survival was not a mobility screen.

## What the lamps did

The six admitted starts were reused unchanged. For each start, the same initial 40% sensing dose was assigned in two layouts, scattered and rim (`edge` in the archive). Each layout had its own matched split dark twin. Three fixed lamp directions (north, south, west) were crossed with four lit arms, for 144 lit records and 12 dark twins. Each material type kept its identity and was transported separately, but the two types shared the same total density, perception and density pressure. Starts are paired across arms; layouts and directions are repeated conditions, not independent samples.

| Arm | Light input | Intact trials | Best intact whole-body closure |
| --- | --- | ---: | ---: |
| Permanent minority (`immutable`) | Full lamp for the marked 40%; zero for the blind 60% | 30/36 | 0.8914% |
| Whole-body full (`full`) | Full lamp for both labels | 30/36 | 0.5474% |
| Whole-body dim (`dim`) | 40% lamp intensity for both labels | 32/36 | 0.6642% |
| Local fraction (`fractional`) | Both labels receive the lamp scaled by the local sighted mass share | 31/36 | 0.6987% |

The dark twin had zero light for both labels. In the comparator arms the label corresponding to the blind 60% identifies the same starting material, **not** an optically blind population. The local-fraction arm shares the earlier optical rule but uses separately transported masses to compute the fraction; it is not a literal replay of the held-out study.

**Intact is not the same as steered.** In a lit run and its split dark twin, the qualifying component also had to hold at least 80% of the tracked 60% mass at every sample, with well-conditioned centers for both the whole body and the tracked material. To count as steering, **each** center had to close more than 5% of its own starting distance, beat its own dark closure by more than 1 percentage point, and exceed 0.5 cells both in projection toward the lamp and in projected gain over dark. A layout/species result had to pass on both starts in all three directions. All 36 permanent-minority comparisons were evaluable; the six body failures each involved component count. Neither center ever cleared 5%, and the whole body never gained more than 1 percentage point over dark. The strongest permanent-minority approach was TENDRIL 3101, rim, west: **0.8914% whole** and **1.7188% blind**. These are endpoint closures, not gains over dark. The [full score](scored/score.json) gives body failures, geometry, closures, projections and matched control differences under `contrasts`.

**How much of that approach happened without light?** In that same TENDRIL trial, the dark twin closed **0.8636%** of the distance to the unlit target location. The whole-body gain from the lamp was just **0.0278 percentage points**. This example was chosen for its large endpoint approach, not for its gain over darkness.

<img src="../../visuals/intact/hosts.gif" width="760" alt="Five saved observations of Tendril, Nodulus and Bifida. The left column shows a permanent 40% sensing a south lamp. Both material types on the right are in darkness. Shapes change without demonstrated steering.">

*For display we chose the same condition for all three species after scoring: seed 3101, scattered layout, south lamp. These are not the maxima above. The images show total density in fixed coordinates at steps 0, 100, 200, 300 and 400. [Frame sources, measurements and rebuild instructions](../../visuals/intact/README.md).*

## What the diagnostics can establish

- The archive passed its integrity checks, including preset lamp and start matching, the 40% split, and relative mass conservation within `1e-10` for each material type and channel. Recorded input and one-step engine identities at steps 0, 200 and 400 were within `1e-12`. In the permanent-minority trials, the measured sighted-versus-blind velocity contrast was nonzero at cue-on in all 36 cases. A local velocity difference shows the light reached the controller, not that it generated directed travel. One-step checks do not certify every transition; the split dark path can drift from the native dark path (`dark_drift` in the score), which is why the behavior comparison uses its own split dark twin.
- The scorer rejects ambiguous tracks: a moment below 0.2, a start less than 8 cells from the lamp or within 1 cell of an antipodal coordinate, or a centroid jump of at least 32 cells between checks. An accepted centroid can still shift through deformation or redistribution, and checks every 20 steps cannot exclude transient breakup or mixing. Quantized frames illustrate the observations; the scores use the saved full-precision measurements.
- The full, dim and local-fraction arms all missed the whole-body approach threshold. That makes this an inconclusive test of whether permanent minority sensing is *specifically* the bottleneck, not evidence that minority steering is impossible. The supported conclusion is a miss on these three hosts, fixed lamps and 400 steps, with no independent replication claim.

## A discriminating next test (proposal only)

Qualify an intact host for **directional mobility under the same lamp geometry**, not just dark survival. On separate calibration starts, require a full-sensing copy to clear the whole-body approach and dark-gain thresholds in opposing directions while staying intact. Then freeze the host and lamp settings and compare full sensing, a permanent 40% minority and their split dark twins on fresh paired starts, keeping the whole and blind readouts separate. Full sensing passing while the minority misses would isolate a failure of the minority treatment under those conditions. If full sensing also misses on the fresh starts, the assay still has not shown that the host can be steered by the cue. This test has not been run.

## Evidence and replay

The [public pre-run source revision](https://github.com/teal-sea/flux-lenia/commit/6f54a143c4343649d262c8dc910cf23d5b5f9cb3) was published before launch. The [source manifest](raw/source-manifest.json) records `6c7b8dd5` as packaging provenance, not a public ref. The 50 study, engine and input blobs in the guest package match the public revision byte for byte; the additional [guest shell wrapper](raw/guest_run.sh) is preserved alongside the [packaged source](raw/source.tar.gz). The [raw collection archive](raw/collect.tar.gz), [collection receipt](raw/collection.json) and [hardware description](raw/hardware.json) accompany the scores. The short smoke run was a plumbing check and did not enter the reported results.

[Saved observations animation](../../visuals/intact/hosts.gif) · [Results overview](../../visuals/intact/overview.png) · [Replay instructions](../../REPLAY_INTACT.md)

From the repository root, run `python -B -m study.light.replay_intact` to verify and rescore saved observations offline. This does not rerun or independently certify the dynamics.
