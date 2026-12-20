# Reached-state flow forecast transfer, precommitted protocol

Branch `study/reached-flow`, base `288df9ec2f94af9441f4ea3e760d3b6f2fbce59e`. This file,
`run_reached.py` and `test_reached_flow.py` (archive selector, forecast, guard, scorer,
gates) are committed BEFORE any forecast on the reached states and before any new
outcome. Before this commit only the tests ran (synthetic arrays plus archive identity
checks: git show, SHA256SUMS, meta state hashes; no engine flow and no step on any
archived state). Author: Claude Opus 5.5, scientist role. One CPU (taskset -c 0), JAX
CPU float64, pinned offline command below.

## Question
Does the frozen threshold-flow forecast from `study/threshold_flow` (one engine step,
passed on 12 artificial two-state pairs) transfer to states the simulator reached on its
own, where density varies continuously across the feeding threshold? And if so, does the
threshold-shaped weight add anything over food-only and smooth-saturation weights?

## Fixed inputs (closed list, no selection on results)
30 full float64 checkpoints at t = 300000, 15 same-seed pairs, X = history ended with
sensing off, Y = history ended with sensing on, read with `git show <commit>:<path>`:

| Seeds | Archive commit | Root | X | Y | Meta state hash |
| --- | --- | --- | --- | --- | --- |
| 51..55 | `39e9cbdc6f8241bb3a1377443e13842d97ce3b61` | reversal/results/modal-51-55 | control | switch (at 150k) | end_sha256[0], [1] |
| 56..60 | `da3a140e24dab98c7e59b884ca49c6615e406f5a` | pulse/results/modal-56-60 | never | always | sha256[arm] |
| 61..65 | `288df9ec2f94af9441f4ea3e760d3b6f2fbce59e` | density/results/modal-61-65 | normal_off | normal_on | sha256[arm] |

Gates (fail closed): npz file hash equals the archived `SHA256SUMS` entry; meta.json in
`SHA256SUMS`; state hash (sha256 of C-order little-endian float64 A, G, F concatenated)
equals the meta hash; fields exactly A (3,128,128), G (9,128,128), F (128,128) float64
finite; meta seed, species, genome sha256, steps = 300000 and history labels (gains,
fork step, thresholds 0.3); 30 distinct states and files; order 51..65, X then Y.
Pairs are dependent within seed; 15 contrasts from three sets of 5, not 30 independent
pairs. Not triple matched. Each archived state is used once (no double counting); the
repeat and shift controls are not samples.

Engine: current unchanged engine with the seed 442 configuration of
`study/threshold_flow/run_fixture.py` (`TF.setup_engine`, imported unchanged): OSCILLIS,
per_channel transport, kappa 3, zero light of the seed 442 world, uptake k = 0.05,
threshold 0.3, gain 10 (on) vs 0 (off). Gates: cfg and food parameters equal those in the
threshold-flow frozen file, engine file hashes equal its frozen hashes. Archived arrays
used as is (no reset, scaling, clipping, regeneration or historical replay). Departure
noted up front: the historical runs used per-seed worlds (seeds 51..65); the new
counterfactual step uses the seed 442 world for every state, as the contract requires.

## Forecasts (frozen estimator, no fit)
For each state, the two pre-transport displacement fields d_on, d_off (perceive,
food_features, sensorimotor, flow_field only), then for weight map w:
R̂_w = Σ_{s,c} A_sc [bil(w, s + d_on) − bil(w, s + d_off)] / Σ F, a = Σ_c A_c:
- threshold: w = F·h′(a), h(a) = (1 − e^{−ka}) a²/(a² + θ²) (TF.forecast, asserted equal)
- food: w = k·F
- smooth: w = k·e^{−ka}·F
Predicted pair gap = R̂_Y − R̂_X for each model. During `--freeze` all reintegrate,
step, rollout, react, react_stats, diffuse, _step_core and rollout_logged entry points
raise. Coverage recorded per state before any outcome: site and mass fractions below and
above θ, mass with a in [0.15, 0.45], food mean, sd, min, max, CV, threshold weight
unique values, CV, range, negative sites. Digests of A, G, F, both flow fields,
device roundtrip (numpy to JAX to numpy bit identical).

## Commits
1. This protocol, runner, tests. 2. `frozen/predictions.json` from a clean tree
(`--freeze`), before ANY next step including off arms. 3. `results/raw.json` from
`--measure <frozen SHA>` (refuses unless HEAD = frozen SHA, clean tree, frozen file byte
identical to that commit, output absent), committed immediately. 4. Report and study
index. Corrections go in separate files, never edits to frozen or raw files.

## Measurement and gates
For each state, on and off arms each run one `nutrient.rollout_logged` step from the
identical full arrays. Eaten fraction = eaten in one step / checkpoint food total.
R = on − off. Pair target g = R_Y − R_X. Gates before any step: archive gates,
archive equals frozen record, engine and config unchanged, forecast replay bit identical
and input/flow digests equal to frozen. After: finite, positive totals, inputs unchanged
by each step and after all steps, on/off from the same state hash equal to the archive,
eaten in [0, food total], relative total mass drift < 1e-12, repeat of first X on
(seed 51 control) bit identical, shifts (1,0), (0,1), (1,1), (2,3) of first X on and
off, zero food eats exactly 0. Noise N = max(|ΔR| over shifts, repeat residual);
margin M = max(1e-12, 20 N).

## Scoring (frozen `score()`)
Models: threshold, food, smooth, zero (predicts 0), equal-on −(Y_off − X_off) (uses the
observed off controls). All 15 pairs scored; ties, near-zero gaps, misses and failed
cases are never dropped. **Primary transfer success iff all gates pass, 15 pairs, and
MAE(threshold) < MAE(zero) − M and < MAE(equal-on) − M** (strict, fractions).
**Added predictive value of the threshold weight iff primary success AND MAE(threshold)
< MAE(food) − M and < MAE(smooth) − M.** No mechanism claim either way. Reported: MAEs
in pp, sign hits (resolved |g| > M with the same nonzero sign; denominator 15), g
misses, per-pair errors, per-pair wins, per-group results, counts of negative and
positive R and g, per-state level errors |R − R̂| vs |R|.

One freeze, one measurement invocation, no reruns, no tuning, no substitutions. At most
one optional verification replay after the raw commit, by the coordinator, not an extra
sample.

## Command
From the repository root:
`env -u PYTHONPATH OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 JAX_PLATFORMS=cpu timeout 150s taskset -c 0 uv run --offline --no-project --python 3.14.10 --with 'jax==0.12.1' --with 'numpy==2.5.5' python -B study/reached_flow/run_reached.py --freeze`
(then `--measure <frozen SHA>`; tests: `python -B study/reached_flow/test_reached_flow.py`).
