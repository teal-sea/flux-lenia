# What predicts a change in feeding?

This directory holds seven linked studies. Each asks whether a summary of a starting layout can predict how much turning on food sensing changes one OSCILLIS step of feeding. Four run the simulator on constructed pairs of layouts, one on states the simulator reached on its own; two are exact toy models.

In the simulator studies, R is the response of one layout: the share of the starting food eaten in one step with food sensing on, minus the share eaten with it off. A gap is the difference in R between the two layouts of a pair. Gaps are in percentage points (pp) of starting food, so 0.01 pp is 1e-4 as a fraction.

## Results in brief

1. **Matching every pair or every triple does not fix the response.** Two layouts matched on every three-cell pattern at every spacing and orientation still responded differently to sensing (gap 0.00912 percentage points). [Triple report](triple_response/REPORT.md).
2. **A four-cell L shape was a guess, and the guess failed.** A rule fitted to that one pair (+0.0018233 pp per extra L) predicted zero gap for a new pair with equal L counts (70 vs 70). The observed gap was −0.008066 pp. On a four-pair panel the fitted rule had a mean absolute error of 0.006551 pp, worse than predicting zero (0.004728 pp), and got 2 of 4 signs right. [Marked-L report](marked_l/REPORT.md).
3. **In exact toy models the answer depends on the statistic.** On a binary ring with consecutive windows, width 4 is needed. With arbitrary offsets, equal triples at every offset still allow different `0111` counts.
4. **A frozen starting-state flow forecast predicted the gap on 12 new artificial pairs.** It beat both baselines and got 11 of 12 signs right. It does not identify a feeding threshold. Details below and in the [threshold-flow report](threshold_flow/REPORT.md).
5. **The same forecast worked on 30 states the simulator reached on its own.** Across 15 same-seed pairs, it cut the average absolute error in the one-step gap by 91.6% compared with predicting no change (0.001724 vs 0.020551 pp). It beat all four preselected alternatives on every pair. But it overestimated every gap, and every gap was positive, so any positive guess would have got all the signs right. [Original report](reached_flow/REPORT.md) and [independent verification](reached_flow/verification/README.md).

**Was the forecast just picking up the sensing history?** Among seeds that followed the same sensing schedule in the same experiment, the forecast correctly ranked the responses in 57 of 60 comparisons. These comparisons overlap and reuse the original data, and the check was chosen after the outcomes were known. The [history check and corrections](reached_flow/NOTES.md) also explain why the best constant for absolute error is the median, why the smooth comparison already depends on density, and why this test does not identify a unique threshold mechanism. No result from fresh seeds is reported.

**Start here for the two flow studies:** [FLOW_REPLAY.md](FLOW_REPLAY.md) gives the result and its limits together, separates the first scored measurements from later replays and post hoc checks, lists the corrections, and gives a public replay and offline rescoring commands that do not need the original Git history.

## Threshold-flow forecast (12 new pairs)

What was tested. A frozen rule picked 12 new pairs of 16x16 tiles (Q⊗P vs Q⊗rot180 P), each pair matched on every triple at every offset, none congruent to each other or to any earlier layout. For each layout the forecast ran two engine flow evaluations on the starting state only, one with the sensor on and one with it off, stopping before any transport or feeding step. It weighed where each displacement sends mass by a fixed marginal-feeding map and predicted the gap as R̂_Y − R̂_X. The 12 forecasts were committed in local commit `44ee794b` before any outcome, including the sensor-off arms, was computed. The first measurement from that frozen revision supplied the results in local commit `986ab4da`. A second run of the same measurement, made before the report was committed and then discarded, departed from the protocol's literal no-reruns rule and did not add observations. Local commit IDs record the order of work, not public preregistration ([provenance](FLOW_REPLAY.md#provenance)).

What passed. Errors are mean absolute errors over the 12 gaps, in percentage points of starting food (fraction × 100):

| Predictor of the gap | MAE (pp) | MAE (fraction) |
| --- | ---: | ---: |
| Flow forecast | 0.000575 | 5.75e-06 |
| Zero gap | 0.002694 | 2.69e-05 |
| Equal feeding with sensor on, −(Y_off − X_off) | 0.002022 | 2.02e-05 |

The rule required beating each baseline by more than M = 1e-12; both margins held, and all gates held. Signs: 11 of 12 right. The miss is q49 p14474 (gap −9.75e-06, forecast +3.63e-06). The equal-feeding baseline uses sensor-off measurements the forecast never saw; its error is exactly the sensor-on difference |Y_on − X_on|.

What it does not show.
- **No threshold is identified.** Every site holds one of two fixed states, so the marginal-feeding weight takes only two values. The forecast then equals one constant, shared by all 24 layouts, times the change in mass the sensor moves onto the dense, low-food sites. The shape of the feeding curve near its threshold enters only through that constant. Any curve with the same two-point weights gives the same forecast. The test shows that this mass shift tracks the gap here; it does not show that a threshold mechanism drives it. See the [independent derivation](threshold_flow/independent/README.md#limitation-of-the-pullback-estimator-in-binary-worlds-derivation).
- The 12-pair test covers one step, one species, gain 10 vs 0, zero light and artificial periodic tiles from one construction family. The [separate transfer test](reached_flow/NOTES.md) covers naturally reached states, still only for one step and one species.
- The forecast is not cheap geometry. It uses the engine's fixed brain and sensor weights.

Chronology and record issues are listed, without changing any frozen file, in [threshold_flow/NOTES.md](threshold_flow/NOTES.md). In short: the protocol registered "no reruns", but the report also describes a separate replay of the measurement in a detached worktree; the reported noise rounds to 6.94e-18, not 6.9e-18; and one sentence in the report's limits claims more mechanism than the test shows.

## Reached-state transfer (15 pairs)

What was tested. The same frozen forecast, unchanged, on 30 full 300,000-step checkpoints from three earlier OSCILLIS experiments (seeds 51 to 65). Each pair is one seed: X ended its history with sensing off, Y with it on. Each state was stepped once with sensing on and once with it off, in the seed 442 world. The forecast was also computed with two simpler weights, food only and smooth saturation.

What passed. MAE over the 15 gaps: forecast 0.001724 pp, no gap 0.020551, equal-on 0.076899, food only 0.023048, smooth 0.023966. The forecast was closer than each alternative on every pair.

What it does not show. All 15 gaps were positive, so the 15 of 15 signs are easy. The forecast overshot every gap. The best constant chosen after the fact, the median gap, has MAE 0.003213 pp. Only the food-only weight ignores density, and no other density-dependent weight was tested, so the result does not single out the threshold. X and Y share different amounts of history in each experiment: 150,000 sensing-off steps for reversal, only the spawn state for pulse and density. Details, run labels and corrections: [FLOW_REPLAY.md](FLOW_REPLAY.md), [reached_flow/NOTES.md](reached_flow/NOTES.md).

## Two example simulator pairs

These are two of the seven earlier simulator pairs (one pair fixture, one triple fixture, five marked-L; the 12 threshold-flow pairs are separate). They are different, separately constructed pairs. Both match every triple histogram on a 16x16 tile; neither is a sample of ordinary simulation states.

| Pair | Source | Marked L per tile | Response gap R(Y) − R(X) |
| --- | --- | ---: | ---: |
| Triple fixture pair (X, Y) | [triple_response](triple_response/REPORT.md) | 66 vs 71 | +0.00912 pp |
| Marked-L primary pair (q=19, p=3) | [marked_l](marked_l/REPORT.md) | 70 vs 70 | −0.008066 pp |

For the triple fixture pair, sensing changed which world ate more:

| Share of starting food eaten | World X | World Y | Higher intake |
| --- | ---: | ---: | --- |
| Sensing off | 3.26886% | 3.26577% | X |
| Sensing on | 3.05417% | 3.06020% | Y |
| Effect of sensing | −0.21469 pp | −0.20557 pp | Both ate less |

The two pairs are not comparable as a dose series. Different layouts produce gaps of different sizes for reasons these studies do not isolate.

### Marked-L panel

The marked-L study froze the fitted rule ΔR = 1.8233e-05 × ΔL (fraction of initial food) before any engine call, then scored it on five new pairs from one construction family, all with q = 19. Values below are percentage points.

| Pair (q,p) | L_X / L_Y | Predicted gap | Observed gap | Sign right |
| --- | --- | ---: | ---: | --- |
| primary (19,3) | 70/70 | 0 | −0.008066 | n/a |
| panel (19,4) | 64/67 | +0.005470 | −0.003512 | no |
| panel (19,7) | 64/63 | −0.001823 | −0.003187 | yes |
| panel (19,11) | 60/57 | −0.005470 | −0.007341 | yes |
| panel (19,13) | 58/53 | −0.009116 | +0.004871 | no |

Every gap exceeded the precommitted margin (1e-12; the observed translation drift N was 0). A refuted zero prediction shows that all triples plus this L count do not *determine* the response exactly. It says nothing about the typical size of errors.

## What the simpler model missed

The independent checker was applied to the triple fixture tiles. Counting horizontal `0111` patterns, the rule that works in the toy model, gives **16 for both** per tile. The full 16-bin histograms of a horizontal line of four, a vertical line of four and a 2x2 square also match. The four-cell L below differs: placements with all four marked cells of type 1 occur **66 times in X and 71 in Y** per 16x16 tile. The marked-L study then showed that equal L counts do not give equal responses.

```text
###
#..
```

See [verification and interpretation](verification/README.md), [independent tile check](verification/engine_tiles_verified.json) and [four-cell counts](verification/four_site_counts.json).

## Evidence index

[PROVENANCE.md](PROVENANCE.md) maps the original five studies' private source revisions to their public commits and lists the privacy changes and editorial corrections. The two flow studies are outside that mapping; their provenance is in [FLOW_REPLAY.md](FLOW_REPLAY.md#provenance), and the commit IDs listed for them below are local IDs, not public commits. Notes and corrections do not change the original measurements.

| Study | Code and evidence | Result commits |
| --- | --- | --- |
| [OSCILLIS: every triple matched](triple_response/REPORT.md) | [Protocol](triple_response/PROTOCOL.md), [runner](triple_response/run_fixture.py), [raw measurements](triple_response/results/raw.json) | `35e0f398` |
| [OSCILLIS: marked-L prediction (negative)](marked_l/REPORT.md) | [Protocol](marked_l/PROTOCOL.md), [frozen inputs](marked_l/frozen/selection.json), [runner](marked_l/run_fixture.py), [tests](marked_l/test_marked_l.py), [raw measurements](marked_l/results/raw.json) | `9547b0d2` (precommit), `4859bde3` (results) |
| [Exact model: all offsets](triple_law/WRITEUP.md) | [Protocol](triple_law/PROTOCOL.md), [checker](triple_law/verify_tiles.py), [search](triple_law/search.py), [results](triple_law/evidence_search.json), [tests](triple_law/test_triple_law.py), [tie-break replay](verification/tie_break_replay.json) | `8270ea0b`, then `9d6742ff` (corrected example, same result) |
| [OSCILLIS: every pair matched](pair_response/REPORT.md) | [Protocol](pair_response/PROTOCOL.md), [runner](pair_response/run_fixture.py), [raw measurements](pair_response/results/raw.json) | `9c8b758e` |
| [OSCILLIS: threshold-flow forecast, 12 pairs (pass, limited)](threshold_flow/REPORT.md) | [Protocol](threshold_flow/PROTOCOL.md), [runner](threshold_flow/run_fixture.py), [tests](threshold_flow/test_threshold_flow.py), [frozen predictions](threshold_flow/frozen/predictions.json), [raw measurements](threshold_flow/results/raw.json), [independent geometry check and scorer](threshold_flow/independent/README.md), [notes](threshold_flow/NOTES.md) | `6ce81f71` (protocol), `44ee794b` (predictions), `986ab4da` (results) |
| [OSCILLIS: reached-state transfer, 15 pairs (pass, limited)](reached_flow/REPORT.md) | [Protocol](reached_flow/PROTOCOL.md), [runner](reached_flow/run_reached.py), [tests](reached_flow/test_reached_flow.py), [frozen predictions](reached_flow/frozen/predictions.json), [raw measurements](reached_flow/results/raw.json), [independent archive check and scorer](reached_flow/independent/README.md), [corrections and history check](reached_flow/NOTES.md), [diagnostics script](reached_flow/diagnostics.py) and [output](reached_flow/diagnostics.json) | `6a5ab401` (protocol), `d986667c` (predictions), `23237f8f` (results) |
| [Simplified ring: consecutive windows](response_law/WRITEUP.md) | [Protocol](response_law/PROTOCOL.md), [enumeration](response_law/pair_response_law.py), [tests](response_law/test_pair_response_law.py), [counts](response_law/evidence.json) | `04dcd7a2` |

### Scope of the two exact models

- **response_law** uses consecutive windows on a 1D binary ring. Its "all triples" and "all pair statistics" mean adjacent-window counts only. At n = 8 there are 940 unordered pairs of states inside pair-feature collision classes; 416 of them differ in R, and the `111` count separates 384 of those 416. Its triple witnesses are not equal at arbitrary offsets (`11110110` vs `11101110` differ on 45 of 64 offset pairs).
- **triple_law** matches triples at every offset. Its precommitted witness is the 1x32 ring (1D). The 2x32 and 4x32 tiles are lifts of it to two dimensions. None is a simulator layout.

## Replay

From the repository root:

```sh
python3 study/replay.py            # exact-math groups ring, law, tiles (stdlib only)
python3 study/replay.py --engine   # all groups, including engine (needs jax and numpy)
```

`python3 study/replay.py engine` runs only the engine group in a temporary copy: the pair and triple fixtures, then the marked_l tests, `run_fixture.py --check` and the marked_l fixture. A clean one-core command, the check order, what is compared and the recorded passing run at `3106ba20` are in [PROVENANCE.md](PROVENANCE.md#replay). Use `replay.py` from `8503f0b4` or later; the earlier script could not show regeneration ([history](PROVENANCE.md#replay-history)).

`replay.py` does not cover the two flow studies. For them, use [FLOW_REPLAY.md](FLOW_REPLAY.md):

- **Public replay:** `study/replay_flow.py` regenerates both studies' forecasts and one-step measurements from the tracked inputs and compares them with the tracked records. It needs the `git` program but not this repository's history. It does not rerun the 300,000-step histories. [Command and scope](FLOW_REPLAY.md#public-replay).
- **Offline rescoring:** the independent scorers, the post hoc diagnostics and an input digest check run from the tracked files, without Git or the engine. [Commands](FLOW_REPLAY.md#offline-rescoring-no-git-needed).
- The Replay sections of the two original reports and the reached checker's archive rebuild name local commits that are not in the public history. They are kept as recorded; [what needs them](FLOW_REPLAY.md#what-needs-the-original-local-history).

## Next question

On 30 reached states the frozen flow forecast tracked the one-step gap, beat food-only and smooth weights, and, in a post hoc same-data check, also ordered seeds that share a history. But every gap had the same sign, the forecast overshot every pair, the histories are mixed historical configurations, and the within-history check was chosen after the outcomes were known.

Next test (proposed in the notes; no fresh-seed result is part of this repository): fix one history, for example the density configuration with sensing on, and freeze the forecast for new checkpoints of that same history from fresh seeds before any of them is stepped. Register a within-history rule: the forecast must beat the median R of the existing five same-history states and order the new seeds by R. Details in [reached_flow/NOTES.md](reached_flow/NOTES.md#next-discriminating-test-proposed-not-run).
