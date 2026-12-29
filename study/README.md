# Spatial response, sensor cues and body-map steering

The **15-study OSCILLIS arc** (`SPECIES_001_OSCILLIS`, seed 442 world, exact mass-and-nutrient conservation) splits into two parts:

1. **One-step spatial patterns and flow forecasts (7 studies):** what geometric features or pre-transport flow fields of a starting layout predict how switching on food sensing changes one step of feeding (`triple_response`, `marked_l`, `triple_law`, `pair_response`, `threshold_flow`, `reached_flow`, `response_law`).
2. **Sensor cues and 50,000-step body-map steering (8 studies):** what the food sensor actually responds to on 300,000-step reached checkpoints, whether an inverted map of the creature's own body replaces food coordinates, and whether shifting or sliding that frozen body map steers the creature across the dish (`cue_accuracy`, `body_mirror`, `donor_mirror`, `scaled_donor`, `donor_total`, `live_body_map`, `moved_body_map`, `gradual_body_map`).

**Separate study: [Where light sensitivity starts](light/README.md).** A one-start screen led to a held-out test on 12 matched starts. Edge sensing beat core sensing on whole-pattern approach in 11 of 12 (median +5.38 percentage points), but scattered sensing missed the initially blind-material rule (5 of 12, 10 required). The study did not demonstrate an intact swimmer. See the [recordings and results](light/README.md) and [offline replay](light/REPLAY.md).

Offline verification for the OSCILLIS arc, from the repository root (needs only Python 3 and NumPy; runs no simulation):

```sh
python3 -B study/verify_arc.py     # checksums, blind NumPy comparisons & report claims for the 8-study cue/steering arc
python3 -B study/replay.py         # exact-math spatial groups: ring, law, tiles (stdlib only)
```

---

## Part II: Sensor cues and body-map steering (8 studies)

All eight studies below start from the 30 saved 300,000-step checkpoints verified in [`reached_flow/verification/archive-identities.json`](reached_flow/verification/archive-identities.json) across three 5-seed histories: `reversal` (seeds 51 to 55, where `Y` had sensing off for 150,000 steps then on for 150,000), `pulse` (56 to 60, `Y` had sensing on throughout), and `density` (61 to 65, `Y` had sensing on throughout). In every study, edible food evolves by the normal physics while **only the 128x128 map fed into the food sensor** is varied.

### Summary of results

| Study | Horizon & states | Question | Result by its written rule | Reading guide & check |
| --- | --- | --- | --- | --- |
| [`cue_accuracy`](cue_accuracy/REPORT.md) | 1 step, 30 states | Does showing the true food map on an unfamiliar food pattern increase intake over mismatched maps? | **failed (`0/15` Y seeds; `12` needed)**; true map lost to mismatched average in `14/15` on foreign food, won at home (`15/15`) | [`NOTES.md`](cue_accuracy/NOTES.md), [`independent/`](cue_accuracy/independent/README.md) |
| [`body_mirror`](body_mirror/README.md) | 1 step, 30 states | Can a fixed-range map in reverse order of starting body density replace the food map? | **missed overall (`10/15`; `12` needed)**: `0/5` in switched `reversal`, **`5/5` in `pulse` and `5/5` in `density`** (`13/15` with own food values) | [`REPORT.md`](body_mirror/REPORT.md), [`verification/`](body_mirror/verification/README.md) |
| [`donor_mirror`](donor_mirror/README.md) | 1 step, 30 states | Can a recipient use another seed's sorted food values laid out on the recipient's body? | **missed (`10/15` with `>= 3/4` donors; `12` needed)**: `0/5` `reversal`, `5/5` `pulse`, `5/5` `density` (`41/60` swaps) | [`REPORT.md`](donor_mirror/REPORT.md), [`verification/`](donor_mirror/verification/README.md) |
| [`scaled_donor`](scaled_donor/README.md) | 1 step, 30 states | Does rescaling each borrowed profile to the recipient's total food rescue the failed swaps? | **missed group bar (`12/15` overall, `2/5` `reversal` vs `3` needed)**; rescued `6/19` failed swaps (`47/60` passing) | [`REPORT.md`](scaled_donor/REPORT.md), [`verification/`](scaled_donor/verification/README.md) |
| [`donor_total`](donor_total/README.md) | 1 step, 30 states | Does borrowing only the donor's total while keeping the recipient's profile reproduce those 6 failures? | **failed (`1/6` returned; all `6` predicted)**; failure required borrowing both profile and total in `5/6` | [`CORRECTION.md`](donor_total/CORRECTION.md), [`verification/`](donor_total/verification/README.md) |
| [`live_body_map`](live_body_map/README.md) | 50,000 steps, 15 Y worlds x 6 copies | Can a live (step-updated) or frozen (step-0) body map replace food sensing over 50,000 steps? | **failed overall (`6/15` live, `10/15` frozen; `12` needed)**; live map caused drift; frozen map held **`10/10` lifelong worlds in place** (`9/10` within `5%` on food) | [`REPORT.md`](live_body_map/REPORT.md), [`verification/`](live_body_map/verification/README.md) |
| [`moved_body_map`](moved_body_map/README.md) | 50,000 steps, 10 lifelong worlds x 6 copies | Does jumping the frozen starting body map 32 cells north, east, south or west steer the creature? | **steers (`10/10` worlds, `36/40` runs; `8` needed)**; `5%` food bar **missed (`2/10` worlds, `+5.9%` median food left)** | [`REPORT.md`](moved_body_map/REPORT.md), [`verification/`](moved_body_map/verification/README.md) |
| [`gradual_body_map`](gradual_body_map/README.md) | 50,000 steps, 10 lifelong worlds x 6 copies | Does sliding the frozen map 1 cell per 500 steps across 32 cells eliminate the feeding cost? | **steers (`10/10`, `39/40`, `40/40` within `2.2` cells)**; target match **`0.80` vs `0.59` (`9/10` pass)**; food cost cut to **`+1.6%` median**, **`7/10` at `5%` bar** (missed `8/10` by 1 world) | [`REPORT.md`](gradual_body_map/REPORT.md), [`verification/`](gradual_body_map/verification/README.md) |

### What these eight studies establish and where they stop

- **Spatial setpoint in lifelong-sensing histories.** In seeds `56` to `65`, feeding the food sensor a low-at-body, high-outside pattern acts as a physical anchor: keeping that pattern fixed holds the body at `(0, 0)`, jumping it 32 cells pulls the body across the dish with a temporary crossing shock (`1.26x` median peak food), and sliding it 1 cell every 500 steps tows the body smoothly (`40/40` runs never drop below `0.51` correlation with the moving map and land within `2.2` cells of the target).
- **Why a mild `+1.6%` median late food gap remained under gradual sliding.** In a closed dish (`body + food` conserved to `<= 7.9e-15`), food comes only from body decay (`5e-4` per step) and spreads by periodic diffusion (`D = 0.1`, slowest dish-scale mode `~4,150` steps). Towing the body 32 cells over `15,500` steps leaves a mild diffusive wake (`+7.1%` uneaten food at step `15,500`) that relaxes down to `+1.6%` median over steps `40,100` to `50,000` (`+0.8%` at step `50,000`; `15/40` runs finish better fed than unmoved `home`, and `8/10` worlds pass at a `6%` cutoff).
- **Limits.** One species (`OSCILLIS`), fixed checkpoints reused across the sequence so trajectories pair world for world, and local commit order rather than public preregistration. Selecting the 10 lifelong worlds (`56` to `65`) after `live_body_map` showed `4/5` switched worlds (`51` to `55`) did not anchor was disclosed before `moved_body_map` ran; steering claims do not apply to the switched histories and have not yet been tested on unseen seeds (`66` and above).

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
