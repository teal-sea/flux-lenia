# Reached-state transfer of the threshold-flow forecast (15 pairs, one step)

**Verdict: primary transfer PASS; added value over food-only and smooth weights PASS (by
the registered rule). All 27 gates held. No mechanism claim.** One freeze, one
measurement, no reruns.

## What was tested
The frozen pre-transport flow forecast from [threshold_flow](../threshold_flow/REPORT.md),
unchanged, applied to 30 archived full float64 OSCILLIS states at t = 300000 (seeds
51..65; X = history ended with sensing off, Y = ended with sensing on; archives
`39e9cbdc` reversal 51..55 control/switch, `da3a140e` pulse 56..60 never/always,
`288df9ec` density 61..65 normal_off/normal_on). Every file hash matched its archived
`SHA256SUMS` entry and every state hash matched its meta hash. Each state was used once.
For each state, one engine step with food sensing gain 10 and one with gain 0 from the
identical arrays, on the current engine and the seed 442 configuration of the
threshold-flow study. R = (eaten on − eaten off) / checkpoint food; gap g = R_Y − R_X.
Three weight maps on the same two displacement fields: threshold F·h′(a), food k·F,
smooth k·e^{−ka}·F. Protocol: [PROTOCOL.md](PROTOCOL.md).

## Chronology
| Step | Commit | Content |
| --- | --- | --- |
| 1 | `6a5ab401` | protocol, runner, tests, scorer, gates (tests ran on synthetic arrays and archive identities only) |
| 2 | `d986667c` | `frozen/predictions.json` (sha256 `28e93530...b4cf`), from a clean tree at `6a5ab401`, before any next step |
| 3 | `23237f8f` | `results/raw.json` (sha256 `6cbec5f9...250e`), the first and only measurement, run from clean `d986667c`, frozen file verified byte identical |

## Gates (all true)
Archive: 30 starts, SHA256SUMS and meta hashes, labels, unique states and files, order,
archive equal to the frozen record. Engine and config equal to the threshold-flow freeze
(cfg, food k = 0.05, θ = 0.3, gain 10 vs 0, per_channel, kappa 3, engine file hashes).
Forecast replay bit identical and all input and flow digests equal before the first step.
Device roundtrip, finite, positive totals, inputs unchanged by every step and after all
steps, on and off from the same archived state hash, eaten bounds, mass drift < 1e-12
(max 2.7e-16), repeat of 51 X on bit identical, zero food eats exactly 0. Noise
N = 8.67e-19 (shifts (1,0) and (1,1); repeat residual 0), margin M = 1e-12.

## Results (15 pairs, pp of checkpoint food)
| Predictor of g | MAE (pp) | Sign hits / 15 | Pairs where threshold is closer |
| --- | ---: | ---: | ---: |
| Threshold flow | 0.001724 | 15 | |
| Food flow k·F | 0.023048 | 0 | 15 |
| Smooth flow k·e^{−ka}·F | 0.023966 | 0 | 15 |
| Zero | 0.020551 | 0 | 15 |
| Equal-on −(Y_off − X_off) | 0.076899 | 9 | 15 |

All 15 gaps resolved (|g| > M), all positive. R was negative in all 15 X states and
positive in all 15 Y states. Per group, threshold MAE: reversal 0.001189, pulse 0.001987,
density 0.001997 pp (zero: 0.0203, 0.0205, 0.0209 pp). Per state level errors |R − R̂|:
threshold 0.000866 pp, zero 0.010275, food 0.011524, smooth 0.011983.

| Seed | R_X | R_Y | g | Threshold | Food | Smooth | Equal-on | Threshold error |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 51 | -0.021449 | 0.000690 | 0.022138 | 0.023492 | -0.002400 | -0.003064 | 0.178703 | 0.001354 |
| 52 | -0.020871 | 0.000713 | 0.021584 | 0.023020 | -0.002243 | -0.002842 | 0.152608 | 0.001436 |
| 53 | -0.018389 | 0.002791 | 0.021180 | 0.022733 | -0.001621 | -0.002378 | 0.048559 | 0.001554 |
| 54 | -0.014451 | 0.000649 | 0.015101 | 0.016059 | -0.001532 | -0.002002 | 0.129800 | 0.000958 |
| 55 | -0.018882 | 0.002629 | 0.021511 | 0.022156 | -0.001249 | -0.001841 | 0.091290 | 0.000645 |
| 56 | -0.013089 | 0.000180 | 0.013270 | 0.014451 | -0.002138 | -0.002758 | 0.027676 | 0.001181 |
| 57 | -0.022022 | 0.002942 | 0.024963 | 0.026685 | -0.002548 | -0.003718 | -0.010050 | 0.001721 |
| 58 | -0.012331 | 0.004408 | 0.016738 | 0.020365 | -0.003264 | -0.004328 | -0.196533 | 0.003626 |
| 59 | -0.020286 | 0.003238 | 0.023524 | 0.025504 | -0.002118 | -0.002982 | -0.032812 | 0.001980 |
| 60 | -0.022057 | 0.001882 | 0.023939 | 0.025365 | -0.003059 | -0.004105 | 0.002713 | 0.001426 |
| 61 | -0.020397 | 0.001163 | 0.021560 | 0.023505 | -0.003422 | -0.004834 | -0.007126 | 0.001945 |
| 62 | -0.021533 | 0.003170 | 0.024704 | 0.026750 | -0.002379 | -0.003300 | -0.009888 | 0.002047 |
| 63 | -0.022818 | 0.002358 | 0.025176 | 0.027645 | -0.002675 | -0.004027 | 0.037918 | 0.002469 |
| 64 | -0.021616 | 0.001373 | 0.022989 | 0.024554 | -0.003301 | -0.004734 | 0.008067 | 0.001566 |
| 65 | -0.009037 | 0.000849 | 0.009886 | 0.011845 | -0.003516 | -0.004315 | -0.212952 | 0.001959 |

## Coverage (frozen before outcomes)
Mass fraction with a in [0.15, 0.45]: 0.055 to 0.522 across states; mass above θ: 0.70
to 0.96; food CV 0.03 to 0.33; threshold weight takes 16384 distinct values per state
(CV 0.82 to 1.86), no negative weights. Unlike the two-state tiles, the weight is
continuous here.

## Limits and departures
- **The gap has one sign in every pair.** All 15 g are positive because the off-history
  states respond negatively and the on-history states near zero. Any positive constant
  gets 15/15 signs. Post hoc only (uses outcomes, not a registered baseline): the best
  constant, the mean g, has MAE 0.003628 pp, about twice the threshold error; Pearson
  correlation of forecast and g is 0.989 over 15 pairs, 0.999 over 30 state levels.
- **Systematic overshoot.** The threshold forecast exceeds g in all 15 pairs (ratio 1.03
  to 1.22); its MAE equals its mean bias.
- **Added value is narrow.** Food and smooth weights predict the wrong sign everywhere,
  so they are weak comparators. The test shows that a density dependent weight with the
  shape of h′ beats weights set by food alone. It does not show that the threshold
  itself, rather than some other rising density weight, is what matters. No other
  density shaped weight was tested.
- Counterfactual world: every state was stepped in the seed 442 world (zero light,
  current engine), not the per-seed worlds of the historical runs, as the contract fixed.
- 15 contrasts in three sets of 5, dependent within seed; pairs not matched. One step,
  one species, gain 10 vs 0. Units are fractions of the checkpoint food, not of spawn food.
- The forecast uses the engine's fixed brain and sensor weights (two forward passes per
  state); it is not a cheap statistic.
- Phase stdout, stderr and status logs are kept outside git with the runner artifacts.
  The tests ran on the runner code before commit 1 with no file changes in between
  except PROTOCOL.md.

## Replay
From a clean checkout of `d986667c`, with the pinned prefix in PROTOCOL.md:
`python -B study/reached_flow/run_reached.py --measure d986667c7f7febab3b6f973fa0a327fcb3ecc9c2`
(refuses if `results/raw.json` exists; move it aside in a scratch copy, never in place).
