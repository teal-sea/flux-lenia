# Spatial response, sensor cues and body-map steering

This directory holds a **17-study OSCILLIS series** (`SPECIES_001_OSCILLIS`, discovered in world 442; total body plus food conserved up to rounding), plus separate [light-sensitivity studies](#light-studies-separate-from-the-oscillis-series). The OSCILLIS series splits into three parts:

1. **One-step spatial patterns and flow forecasts (7 studies):** what geometric features or pre-transport flow fields of a starting layout predict how switching on food sensing changes one step of feeding (`triple_response`, `marked_l`, `triple_law`, `pair_response`, `threshold_flow`, `reached_flow`, `response_law`).
2. **Sensor cues and body-map steering (9 studies):** what the food sensor actually responds to on 300,000-step reached checkpoints, whether an inverted map of the creature's own body replaces food coordinates, and whether shifting or sliding that frozen body map steers the creature, including round a square on worlds new to steering (`cue_accuracy`, `body_mirror`, `donor_mirror`, `scaled_donor`, `donor_total`, `live_body_map`, `moved_body_map`, `gradual_body_map`, `loop_body_map`).
3. **Material tracing (1 study):** whether the marked material that is in place at the end of the square tour was in place at every stop (`theseus`).

**Start with the square tour.** The picture given to the food sensor slides round a square while real food is left to diffuse and be eaten. After the final hold, all 20 tours met the final pattern criterion, but the study missed its bar: both directions were completed in 7 of 10 worlds, where 8 were needed. [Watch a recorded example](loop_body_map/visuals/tour.gif), see the [checkpoints](loop_body_map/visuals/waypoints.png) and [how they were drawn](loop_body_map/visuals/README.md), or read the [study guide](loop_body_map/README.md).

Offline verification from the repository root, without a new simulation. For byte-identical steering scores use Python 3.14.10 and NumPy 2.5.5. See the [one-command setup](../README.md#reproduce).

```sh
python3 -B study/verify_arc.py     # checksums, rescoring and index numbers for the 9 cue/steering studies
python3 -B study/replay.py         # exact-math spatial groups: ring, law, tiles (stdlib only)
```

---

<a id="part-ii-sensor-cues-and-body-map-steering-8-studies"></a>

## Part II: Sensor cues and body-map steering (9 studies)

The first eight studies below start from the 30 saved 300,000-step checkpoints verified in [`reached_flow/verification/archive-identities.json`](reached_flow/verification/archive-identities.json) across three 5-seed histories: `reversal` (seeds 51 to 55, where `Y` had sensing off for 150,000 steps then on for 150,000), `pulse` (56 to 60, `Y` had sensing on throughout), and `density` (61 to 65, `Y` had sensing on throughout). The ninth, `loop_body_map`, builds 10 new worlds (seeds 101 to 110). In all nine, edible food follows the normal physics and only the 128x128 map fed to the food sensor is varied.

### Summary of results

| Study | Horizon & states | Question | Result by its written rule | Reading guide & check |
| --- | --- | --- | --- | --- |
| [`cue_accuracy`](cue_accuracy/REPORT.md) | 1 step, 30 states | Does showing the true food map on an unfamiliar food pattern increase intake over mismatched maps? | **joint rule failed (`0/15`; `12` needed)**; separately, true map lost to the average wrong map in `14/15` on foreign food and beat it at home (`15/15`) | [`NOTES.md`](cue_accuracy/NOTES.md), [`independent/`](cue_accuracy/independent/README.md) |
| [`body_mirror`](body_mirror/README.md) | 1 step, 30 states | Can a fixed-range map in reverse order of starting body density replace the food map? | **missed overall (`10/15`; `12` needed)**: `0/5` in switched `reversal`, **`5/5` in `pulse` and `5/5` in `density`** (`13/15` with own food values) | [`REPORT.md`](body_mirror/REPORT.md), [`verification/`](body_mirror/verification/README.md) |
| [`donor_mirror`](donor_mirror/README.md) | 1 step, 30 states | Can a recipient use another seed's sorted food values laid out on the recipient's body? | **missed (`10/15` with `>= 3/4` donors; `12` needed)**: `0/5` `reversal`, `5/5` `pulse`, `5/5` `density` (`41/60` swaps) | [`REPORT.md`](donor_mirror/REPORT.md), [`verification/`](donor_mirror/verification/README.md) |
| [`scaled_donor`](scaled_donor/README.md) | 1 step, 30 states | Does rescaling each borrowed profile to the recipient's total food rescue the failed swaps? | **missed group bar (`12/15` overall, `2/5` `reversal` vs `3` needed)**; rescued `6/19` failed swaps (`47/60` passing) | [`REPORT.md`](scaled_donor/REPORT.md), [`verification/`](scaled_donor/verification/README.md) |
| [`donor_total`](donor_total/README.md) | 1 step, 30 states | Does borrowing only the donor's total while keeping the recipient's profile reproduce those 6 failures? | **failed (`1/6` returned; `6` predicted)**; in `5/6` it took borrowing both profile and total. Secondary also missed (`2/5` `reversal`) | [`CORRECTION.md`](donor_total/CORRECTION.md), [`verification/`](donor_total/verification/README.md) |
| [`live_body_map`](live_body_map/README.md) | 50,000 steps, 15 Y worlds x 6 copies | Can a live (step-updated) or frozen (step-0) body map replace food sensing over 50,000 steps? | **both missed (`5/15` live, `10/15` frozen; `12` needed)**; frozen stayed in place in all `15` and fed within `5%` in `10` (passed both in `9/10` lifelong, `1/5` switched) | [`REPORT.md`](live_body_map/REPORT.md), [`verification/`](live_body_map/verification/README.md) |
| [`moved_body_map`](moved_body_map/README.md) | 50,000 steps, 10 lifelong worlds x 6 copies | Does jumping the frozen starting body map 32 cells north, east, south or west steer the creature? | **steers (`10/10` worlds, `36/40` runs; `8` needed)**; independent check confirms 9 worlds, world 56 unknown; joint follow-and-feed rule (within `5%`) **missed (`2/10`, `+5.9%` median)** | [`REPORT.md`](moved_body_map/REPORT.md), [`verification/`](moved_body_map/verification/README.md) |
| [`gradual_body_map`](gradual_body_map/README.md) | 50,000 steps, 10 lifelong worlds x 6 copies | Does sliding the frozen map 1 cell per 500 steps across 32 cells eliminate the feeding cost? | **follows (`10/10` worlds, `39/40` runs)**; joint follow-and-feed rule (within `5%`) **missed (`7/10`, `8` needed)**; median `+1.6%` extra food left | [`REPORT.md`](gradual_body_map/REPORT.md), [`verification/`](gradual_body_map/verification/README.md) |
| [`loop_body_map`](loop_body_map/README.md) | 80,000 steps, 10 new worlds x 5 copies | Does the body follow the map round a 32-cell square, clockwise and counterclockwise, and return? | **missed (both directions in `7/10` worlds: `2/5`, `5/5`; `8` and 3 per group needed)** | [`REPORT.md`](loop_body_map/REPORT.md), [`verification/`](loop_body_map/verification/README.md) |

### What these nine studies show and where they stop

- **Moving the sensor's map moves the body.** On lifelong worlds `56` to `65`, a frozen body map held the body, and a jump or straight slide of the map was followed. In the slide, the best-matching body shift ended within `2.2` cells of the command in `40/40` runs (measured after scoring).
- **Square loop on worlds new to steering: missed.** `15/20` tours completed and `73/80` waypoints were hit; all `20` tours matched the home pattern after the hold. That is a pattern test, not an exact return (median circular center-of-mass offset `17.15` cells). In `6/10` worlds both loops were completed and each body left at most `5%` more food than with the unmoved map. The unmoved map held the body in `10/10` and stood in for real sensing in `7/10`. An independent replay found all `10` worlds valid and `881/881` score values equal; it replayed short windows, not the full runs. Seeds `101` to `110` had no earlier steering outcomes (seed 101's starting build was inspected at step 0 only).
- **The slide's leftover food cost is not explained.** Median extra uneaten food fell from `+7.1%` as the slide ended to `+1.6%` late. A trail of decayed body mass diffusing slowly is one possible reason; it was not tested.
- **Limits.** One species, an externally imposed path, local commit order rather than public preregistration. The two directions of a loop share a world. None of this shows navigation, planning or a body representation. The switched worlds `51` to `55` were not in the jump or slide tests; in `live_body_map` the frozen map stayed put there but fed within `5%` in only `1/5`.

### Evidence index for Part II

| Study | Protocol & frozen manifest | Raw data & score | Independent NumPy checker & receipts | Local commit sequence |
| --- | --- | --- | --- | --- |
| `cue_accuracy` | [PROTOCOL](cue_accuracy/PROTOCOL.md), [predictions](cue_accuracy/frozen/predictions.json) | [raw.json](cue_accuracy/results/raw.json), [score.json](cue_accuracy/results/score.json) | [independent/](cue_accuracy/independent/README.md), [NOTES](cue_accuracy/NOTES.md) | `1f2d3909` -> `8a124c6b` -> `346eb0a3` -> `83281062` |
| `body_mirror` | [PROTOCOL](body_mirror/PROTOCOL.md), [predictions](body_mirror/frozen/predictions.json) | [raw.json](body_mirror/results/raw.json), [score.json](body_mirror/results/score.json) | [independent/](body_mirror/independent/README.md), [verification/](body_mirror/verification/README.md) | `5c11ae96` -> `75ca3878` -> `b7d27635` -> `fe95bd50` |
| `donor_mirror` | [PROTOCOL](donor_mirror/PROTOCOL.md), [predictions](donor_mirror/frozen/predictions.json) | [raw.json](donor_mirror/results/raw.json), [score.json](donor_mirror/results/score.json) | [independent/](donor_mirror/independent/README.md), [verification/](donor_mirror/verification/README.md) | `dc8fd34d` -> `8ebb0d18` -> `41b36d30` -> `e0ba1817` |
| `scaled_donor` | [PROTOCOL](scaled_donor/PROTOCOL.md), [predictions](scaled_donor/frozen/predictions.json) | [raw.json](scaled_donor/results/raw.json), [score.json](scaled_donor/results/score.json) | [independent/](scaled_donor/independent/README.md), [verification/](scaled_donor/verification/README.md) | `352834ef` -> `7521df5d` -> `78cb62e8` -> `be63c0b2` |
| `donor_total` | [PROTOCOL](donor_total/PROTOCOL.md), [predictions](donor_total/frozen/predictions.json) | [raw.json](donor_total/results/raw.json), [score.json](donor_total/results/score.json) | [independent/](donor_total/independent/README.md), [verification/](donor_total/verification/README.md) | `cfdd8d5b` -> `609eea37` -> `09b0c67e` -> `2875bc41` |
| `live_body_map` | [PROTOCOL](live_body_map/PROTOCOL.md), [manifest](live_body_map/frozen/manifest.json) | [SHA256SUMS](live_body_map/results/SHA256SUMS), [score.json](live_body_map/results/score.json) | [independent/](live_body_map/independent/README.md), [verification/](live_body_map/verification/README.md) | `75b51e15` -> `11cc53e7` -> `2db45028` -> `fc31f1a3` |
| `moved_body_map` | [PROTOCOL](moved_body_map/PROTOCOL.md), [manifest](moved_body_map/frozen/manifest.json) | [SHA256SUMS](moved_body_map/results/SHA256SUMS), [score.json](moved_body_map/results/score.json) | [independent/](moved_body_map/independent/README.md), [verification/](moved_body_map/verification/README.md) | `3619283e` -> `ddfa28d0` -> `e897ed2f` -> `1baada17` |
| `gradual_body_map` | [PROTOCOL](gradual_body_map/PROTOCOL.md), [manifest](gradual_body_map/frozen/manifest.json) | [SHA256SUMS](gradual_body_map/results/SHA256SUMS), [score.json](gradual_body_map/results/score.json) | [independent/](gradual_body_map/independent/README.md), [verification/](gradual_body_map/verification/README.md) | `16051493` -> `704dda45` -> `c76b515d` -> `47537d63` |
| `loop_body_map` | [PROTOCOL](loop_body_map/PROTOCOL.md), [manifest](loop_body_map/frozen/manifest.json) | [SHA256SUMS](loop_body_map/results/SHA256SUMS), [score.json](loop_body_map/results/score.json) | [independent/](loop_body_map/independent/README.md), [verification/](loop_body_map/verification/README.md) | `275f16ef` -> `83534ec9` -> `2d0448ee` -> `c2319fe7` -> `323d4bd9` -> `c03b8e9f` |

---

## Part I: What predicts a one-step change in feeding? (7 studies)

In these earlier one-step studies, `R` is the response of one layout: the share of starting food eaten in one step with food sensing on, minus the share eaten with it off. A gap is the difference in `R` between the two layouts of a pair, in percentage points (`pp`) of starting food (`0.01 pp = 1e-4`).

### Results in brief

1. **Matching every pair or every triple does not fix the response.** Two layouts matched on every three-cell pattern at every spacing and orientation still responded differently to sensing (gap `0.00912 pp`). [Triple report](triple_response/REPORT.md).
2. **A four-cell L shape was a guess, and the guess failed.** A rule fitted to that one pair (`+0.0018233 pp` per extra L) predicted zero gap for a new pair with equal L counts (`70` vs `70`). The observed gap was `-0.008066 pp`. On a four-pair panel the fitted rule had a mean absolute error of `0.006551 pp`, worse than predicting zero (`0.004728 pp`), and got `2` of `4` signs right. [Marked-L report](marked_l/REPORT.md).
3. **In exact toy models the answer depends on the statistic.** On a binary ring with consecutive windows, width `4` is needed. With arbitrary offsets, equal triples at every offset still allow different `0111` counts.
4. **A frozen starting-state flow forecast predicted the gap on 12 new artificial pairs.** It beat both baselines and got `11` of `12` signs right. It does not identify a feeding threshold. Details below and in the [threshold-flow report](threshold_flow/REPORT.md).
5. **The same forecast worked on 30 states the simulator reached on its own.** Across `15` same-seed pairs, it cut the average absolute error in the one-step gap by `91.6%` compared with predicting no change (`0.001724` vs `0.020551 pp`). It beat all four preselected alternatives on every pair. All `15` gaps were positive and the forecast overestimated every gap. [Original report](reached_flow/REPORT.md) and [independent verification](reached_flow/verification/README.md).

**Start here for the two flow studies:** [FLOW_REPLAY.md](FLOW_REPLAY.md) gives the result and its limits together, separates the scored measurements from later replays and post hoc checks ([reached_flow/NOTES.md](reached_flow/NOTES.md), [threshold_flow/NOTES.md](threshold_flow/NOTES.md)), and provides offline rescoring commands that do not need original Git history.

### Threshold-flow forecast (12 constructed pairs) and reached-state transfer (15 pairs)

| Study | Predictor | MAE (pp) | Baselines (MAE, pp) | Signs right |
| --- | --- | ---: | --- | ---: |
| Constructed tiles (`12` pairs) | Frozen flow forecast | `0.000575` | zero gap `0.002694`; equal-on `0.002022` | `11/12` |
| Reached states (`15` pairs) | Frozen flow forecast | `0.001724` | zero gap `0.020551`; equal-on `0.076899`; food-only `0.023048`; smooth `0.023966` | `15/15` |

What it does not show: on binary constructed tiles the marginal-feeding weight takes only two values, so any feeding curve with the same two-point weights gives the same forecast ([derivation](threshold_flow/independent/README.md#limitation-of-the-pullback-estimator-in-binary-worlds-derivation)); on reached states all `15` gaps had the same sign and only the food-only weight ignored density.

### Evidence index for Part I

[PROVENANCE.md](PROVENANCE.md) maps the initial five studies' source revisions to their public commits.

| Study | Code and evidence | Result commits |
| --- | --- | --- |
| [OSCILLIS: every triple matched](triple_response/REPORT.md) | [Protocol](triple_response/PROTOCOL.md), [runner](triple_response/run_fixture.py), [raw measurements](triple_response/results/raw.json) | `35e0f398` |
| [OSCILLIS: marked-L prediction (negative)](marked_l/REPORT.md) | [Protocol](marked_l/PROTOCOL.md), [frozen inputs](marked_l/frozen/selection.json), [runner](marked_l/run_fixture.py), [tests](marked_l/test_marked_l.py), [raw measurements](marked_l/results/raw.json) | `9547b0d2` (precommit), `4859bde3` (results) |
| [Exact model: all offsets](triple_law/WRITEUP.md) | [Protocol](triple_law/PROTOCOL.md), [checker](triple_law/verify_tiles.py), [search](triple_law/search.py), [results](triple_law/evidence_search.json), [tests](triple_law/test_triple_law.py), [tie-break replay](verification/tie_break_replay.json) | `8270ea0b`, `9d6742ff` |
| [OSCILLIS: every pair matched](pair_response/REPORT.md) | [Protocol](pair_response/PROTOCOL.md), [runner](pair_response/run_fixture.py), [raw measurements](pair_response/results/raw.json) | `9c8b758e` |
| [OSCILLIS: threshold-flow forecast, 12 pairs](threshold_flow/REPORT.md) | [Protocol](threshold_flow/PROTOCOL.md), [runner](threshold_flow/run_fixture.py), [tests](threshold_flow/test_threshold_flow.py), [frozen predictions](threshold_flow/frozen/predictions.json), [raw](threshold_flow/results/raw.json), [independent](threshold_flow/independent/README.md), [notes](threshold_flow/NOTES.md) | `6ce81f71`, `44ee794b`, `986ab4da` |
| [OSCILLIS: reached-state transfer, 15 pairs](reached_flow/REPORT.md) | [Protocol](reached_flow/PROTOCOL.md), [runner](reached_flow/run_reached.py), [tests](reached_flow/test_reached_flow.py), [frozen predictions](reached_flow/frozen/predictions.json), [raw](reached_flow/results/raw.json), [independent](reached_flow/independent/README.md), [notes](reached_flow/NOTES.md) | `6a5ab401`, `d986667c`, `23237f8f` |
| [Simplified ring: consecutive windows](response_law/WRITEUP.md) | [Protocol](response_law/PROTOCOL.md), [enumeration](response_law/pair_response_law.py), [tests](response_law/test_pair_response_law.py), [counts](response_law/evidence.json) | `04dcd7a2` |

### Replay for Part I

```sh
python3 study/replay.py            # exact-math groups ring, law, tiles (stdlib only)
python3 study/replay.py --engine   # all groups, including simulator fixtures (needs jax and numpy)
python3 study/replay_flow.py       # regenerate threshold_flow and reached_flow forecasts and 1-step runs
```

---

## Part III: Did the same material make all four stops? (1 study)

The [Ship of Theseus study](theseus/README.md) repeated the square tour from the same ten starts, this time with virtual dye on one dense patch of each body. A pattern can match home even if most of the marked material missed a corner. We predicted that most worlds would not show a large advantage for the patch in both directions. None of the ten cleared the bar: more than one percentage point above each of three comparisons in both directions. The original square tour still missed its separate target.

The count assumes proportional mixing and only checks the patch at the stops. See [every result](theseus/REPORT.md), [the run record](theseus/verification/RUN.md), [the Lean proof](theseus/lean/README.md) and [the offline replay instructions](theseus/README.md#check-it-offline).

---

<a id="light-studies"></a>

## Light studies (separate from the OSCILLIS series)

Four studies ask what happens when only some of a simulated pattern, or all of it, senses a lamp. [Guide, recordings and figures](light/README.md).

- **Placement.** A one-start screen led to a held-out test on 12 matched starts. Edge sensing beat core sensing on whole-pattern approach in 11 of 12 (median +5.38 percentage points). Scattered sensing missed the rule for moving initially blind material (5 of 12, 10 required). No intact swimmer was demonstrated. [Held-out report](light/results/fable/FINDINGS.md), [offline replay](light/REPLAY.md).
- **Intact hosts.** Only 3 of 31 candidate types stayed intact on both dark starts. With 40% of the mass sensing light, 30 of 36 trials stayed intact and none met the steering rule. Full-body sensing also missed. [Follow-up findings](light/results/intact/FINDINGS.md), [recorded observations](light/visuals/intact/hosts.gif), [offline replay](light/REPLAY_INTACT.md).
- **Mirrored lamps.** 108 matched paths from 12 starts established none of four claims about moving away from a lamp or countersteering; 5 of 12 dark controls stayed healthy. A sensing minority moved differently from the rest, as a descriptive contrast. [Findings](light/results/retreat/FINDINGS.md), [material check](light/results/retreat/MATERIAL.md), [offline replay](light/results/retreat/FINDINGS.md#reproduce-the-results-without-running-a-simulation).
- **Vanished-lamp memory (`memory-v1`).** 328 records across 16 starts tested four prospective rules (memory readout with a uniform flash, recoil, sorting and delay). None passed (`0/8` memory, `4/8` complete; `0/8` recoil; `0/12` sorting; `0/4` delay N; `1/4` delay B miss). An exploratory pattern appeared in all four complete Bifida. The paired placement gap between opposite lamp histories was larger in magnitude at update 500 than at 400. Its sign split `2:2`. This gap is not the raw marked-to-unmarked separation in one body. The signed flash readout compares two copies and is not travel. `H`, the mean of its two direction-adjusted contrasts, was positive in `4/4` minority starts and negative in `4/4` dim controls. The directional prediction still failed. [Findings](light/results/memory/FINDINGS.md), [second opinion](light/results/memory/SECOND-OPINION.md), [offline replay](light/results/memory/FINDINGS.md#reproduce-the-results-offline).
