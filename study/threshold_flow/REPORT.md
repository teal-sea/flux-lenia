# Threshold-flow forecast — REPORT

**Verdict: `pass`. All 21 measurement gates held for all 12 pairs.** The frozen
pre-transport forecast had a lower mean absolute error than both baselines, by far more
than the margin M = 1e-12 (noise N = 6.9e-18).

| predictor of g | MAE (pp) | MAE (fraction) |
| --- | ---: | ---: |
| **threshold-flow forecast R̂_Y − R̂_X** | **0.000575** | 5.752e-06 |
| zero gap (0) | 0.002694 | 2.694e-05 |
| equal treated feeding −(Y_off − X_off) | 0.002022 | 2.022e-05 |

g = (Y_on − Y_off) − (X_on − X_off), in fractions of initial food (× 100 = pp).
- **Sign hits: 11/12.** All 12 g were resolved (|g| > M). The miss is q49 p14474, where
  g = −9.75e-06 and the forecast was +3.63e-06.
- Pearson r(g, forecast) = 0.983 over the 12 pairs. This is descriptive only and was not
  precommitted.
- **9/12 g are negative.** **24/24 layouts have R = on − off < 0.**
- **The leader took the bigger hit in 9/12 pairs** (3 did not, 0 unresolved). The leader
  is the layout that eats more with the sensor off.
- **Rank reversals: 6/12**, meaning the off ordering flipped when the sensor was on.
- Historical 14/14, 7/7 and 3/7 were retrospective and were not tested. Here the leader
  pattern does not hold universally (q131, q185, q61), so equal-treated-feeding is not a
  law. Its MAE is worse than the forecast's.

| q, p | g | forecast | equal feeding | X_off | Y_off | hit |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| 148, 50712 | −5.786e-05 | −4.359e-05 | −1.923e-05 | 0.038365 | 0.038384 | yes |
| 157, 30811 | −2.669e-05 | −2.120e-05 | −1.478e-05 | 0.036406 | 0.036421 | yes |
| 35, 25908 | −1.630e-05 | −8.482e-06 | −9.308e-06 | 0.036656 | 0.036666 | yes |
| 131, 4269 | +1.100e-05 | +6.926e-06 | −2.408e-05 | 0.036605 | 0.036629 | yes |
| 188, 34059 | −4.701e-05 | −4.098e-05 | −3.081e-05 | 0.035545 | 0.035576 | yes |
| 103, 42346 | −3.216e-06 | −4.251e-06 | −2.253e-05 | 0.036462 | 0.036484 | yes |
| 49, 14474 | −9.752e-06 | +3.630e-06 | −2.224e-05 | 0.036217 | 0.036239 | **no** |
| 185, 2551 | +4.617e-05 | +5.010e-05 | −4.376e-06 | 0.037033 | 0.037037 | yes |
| 151, 61476 | −3.118e-05 | −3.187e-05 | −3.222e-05 | 0.035255 | 0.035287 | yes |
| 22, 40470 | +4.675e-05 | +4.710e-05 | +3.945e-05 | 0.036279 | 0.036240 | yes |
| 61, 60633 | −1.368e-05 | −1.379e-05 | +2.007e-05 | 0.036928 | 0.036908 | yes |
| 38, 29101 | −1.363e-05 | −1.779e-06 | −4.293e-06 | 0.036794 | 0.036798 | yes |

Full per-arm values, digests and per-pair flags are in `results/raw.json`. Look under
`rows`, `score.rows` and `measurements`.

## Descriptive, not precommitted (same data)
- **Per-layout levels.** R̂ underestimates the size of R by about 6% on average: mean R is
  −3.667e-03 and mean R̂ is −3.461e-03. The mean absolute error is 0.0206 pp, and
  r(R, R̂) = 0.990 over the 24 layouts. The contrast g is predicted much better than the
  level because the bias largely cancels between X and Y.
- **Decomposition.** The inputs take two values, so the following holds exactly:
  R̂ = factor × overlap_change. Here factor = (w_S1 − w_S0)/ΣF = −2.4642e-06, the same for
  all 24 layouts. overlap_change = Σ A [bil(B, s+d_on) − bil(B, s+d_off)] is the extra
  body mass that the sensor's displacement moves onto S1 (dense-body, low-food) sites.
  So, within this fixture, the forecast reduces to one fixed factor times one
  sensor-induced mass shift computed from the starting state. Per-layout factors and
  overlaps are stored in `frozen/predictions.json` under `decomp_X`/`decomp_Y`.

## Provenance (exact commits)
- `6ce81f711a7dfd5e13e2e0994fe8e6c4a5464f0c` — protocol, selector, forecast, scorer and
  tests. Before it, only geometry ran, plus a guarded forecast smoke test on the prior
  q19 p2 pair (values not inspected).
- `44ee794b80d0a339fe28043129a075aa40ffbec1` — `frozen/predictions.json`
  (sha256 `3431b95d…29aa9fd`). It was frozen from a clean tree at 6ce81f71, with transport,
  reaction, step and rollout replaced by functions that raise. No outcome had been
  computed at that point, including the off arms.
- `results/raw.json` comes from one `--measure 44ee794b…` invocation. It checked that HEAD
  was the frozen SHA, that the tree was clean and that the frozen file was byte-identical
  to the committed one. It ran 57 one-step arms plus 2 zero-food steps in 43.9 s on CPU 0
  (affinity [0]). Software: Python 3.14.10, jax/jaxlib 0.12.1, numpy 2.5.5, backend cpu,
  x64 on, `JAX_PLATFORMS=cpu`.
- Selection took 50 trials. Rejections: 37 symmetric Q, 1 symmetric P, 0 q19, 0 congruent,
  0 class collisions. The 14 prior layouts form 13 classes, because the pair_response tile
  and its complement are one class. The 12 pairs add 24 new classes (37 in total).

## Gates
Every gate held: selection reproduced; exact equality of all 65,536 ordered triple
histograms per tile including repeated positions, on all 12 pairs; 68 full-torus lift
spot checks per pair with 0 bad; noncongruence; 24 new classes disjoint from the prior
ones; density 1/2; checker controls (translation 0 mismatches, flipped-site control
fails); engine files unchanged; forecast replay bit-identical; input and flow digests
equal to the frozen ones before any step; on/off from identical inputs; inputs unchanged
by the step; finite; maximum drift < 1e-12; repeat bit-identical; translations
ΔR ≤ 6.9e-18; zero-food no-op ate exactly 0; eaten within bounds.

## Replay
From a clean checkout of the frozen commit (sparse paths `engine outputs/species scripts
study`), from the repository root:

```bash
git checkout --detach 44ee794b80d0a339fe28043129a075aa40ffbec1
env -u PYTHONPATH OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 JAX_PLATFORMS=cpu \
  timeout 150s taskset -c 0 uv run --offline --no-project --python 3.14.10 \
  --with 'jax==0.12.1' --with 'numpy==2.5.5' \
  python -B study/threshold_flow/run_fixture.py --measure 44ee794b80d0a339fe28043129a075aa40ffbec1
# tests (same prefix):  python -B study/threshold_flow/test_threshold_flow.py   (16 PASS)
```

The replay was done once, before this commit, in a fresh detached worktree of 44ee794b.
Its new `results/raw.json` equalled the tracked one in every field except wall-clock
times. That includes all eaten fractions, digests, gates, score and provenance. The
worktree was removed afterwards. `--measure` refuses to run in a tree that already
contains `results/raw.json`.

## Limits
- One step, one species (OSCILLIS seed 442), gain 10 vs 0, zero light, artificial
  two-valued periodic tiles. There are 12 contrasts from a single construction family
  (Q ⊗ P vs Q ⊗ rot180 P).
- The forecast is not cheap geometry. It uses the fixed engine's brain weights and
  food-sensor weights, and runs two full sensorimotor and flow evaluations per layout.
  It is a first-order (linear-response) pull-back of the starting-state marginal uptake
  map. Its success means one-step on−off differences in these fixtures are dominated by
  the first-order mass shift onto S1 sites. It does not show that this holds over
  multiple steps, for natural states or for other species.
- The equal-feeding baseline uses OFF measurements that the forecast never sees. The
  forecast still beat it.
- Per-layout levels have a systematic bias of about 6%. Only the pair contrast was
  scored.
- Deviations: none. The replay worktree tool call was interrupted by the tool runner, but
  the process completed on its own within the 150 s limit. Its output was compared and
  then discarded. It was not used for any result.
