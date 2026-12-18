This copy of the pre-observation rules adapts links and omits local revision and function references. The [hardware amendment](#execution-amendment-before-any-oscillis-observations) below precedes all measurements.

# Does A need local food readings to dominate?

Frozen before the new experiment. The [feeding comparison](../../../density/results/modal-61-65/README.md) changed the resource distribution as well as feeding efficiency. Here only the signal changes. This is a matched diagnostic on five known starts, not a population estimate or a test of navigation. The old controls are known, not new evidence. All controls run afresh.

## Design

Use the code and settings of the feeding study, unchanged founder construction, species SPECIES_001_OSCILLIS, genome SHA256 c5f81ab67ae9b646e0d21f51684a42d94e1bbe8c73a97fbdc7b68e9acaa2f3cb, W1f seed 610146212, treat, per_channel transport, repulsion 3, 128 by 128 periodic grid, no mutation. In all arms keep real food enabled, diffusion 0.1, loss 0.0005, uptake 0.05, feeding threshold 0.3. No replacement seeds, switching, extra arms, tuning or repetitions. One invocation with one five-wide batch per arm in this order, seeds 61 through 65. Within each start the three runs share the same initial state. Check its digest against the earlier archived start as well. Each trajectory evolves independently for 300,000 steps.

| Arm | Gain | Both lineages receive |
|---|---:|---|
| blind | 0 | No food input |
| local | 10 | The usual local food features |
| mean | 10 | The spatial mean of each extracted food feature, every step |

For mean, after ring convolution and nonlinear feature extraction, average each channel separately over the two map axes of that world, unweighted. Broadcast each value to every cell before W1f. Do not average across channels, time or worlds. Never replace the actual food map or change the feeding dynamics. The means can change over time and retain information about the distribution, not just total food. They need not equal the local run's later means as the worlds diverge. Removing spatial variation can change the range of input and the exposure of occupied cells. The test does not distinguish an advantage from accurately located signals from an advantage from varying signals in general.

## Score and decision order

Use the exact arithmetic mean of the 30 stored binary64 A body-mass shares at steps 271,000 to 300,000 inclusive before rounding. Let B, L and M denote those means in blind, local and mean, respectively. A wins above 1/2, lineage B below 1/2; ties count for neither. Dominance means at least 9/10, compared to the rational threshold. An eligible world has B < 1/2 and L >= 9/10. Retained dominance requires eligibility and M >= 9/10. A loss requires eligibility and M < 1/2. Count over all five worlds, not over all runs. Report B, L, M and paired L minus M and M minus B for every start. Report intermediate outcomes rather than calling a smaller win a loss.

1. Missing or invalid data: `invalid`, nonzero exit. No claim until provenance, complete receipt, endpoint validation, source and file hashes, paired starts and an independent offline recount agree.
2. Fewer than four eligible worlds: `baseline_missing`.
3. At least four retained: `mean_sufficient`. The map-wide signal was sufficient for A dominance on those starts.
4. At least four losses: `local_variation_matters`. Removing variation reversed A's win on those starts.
5. Otherwise: `mixed`.

The earlier any-arm habitat screen would fire on known blind controls. Preserve and report its flags as secondary diagnostics here, not as a veto on this new comparison. Flag a run if at least 24 of the closing 30 samples have cover >= 0.95 OR food_cv <= 0.05. Count a world once if any arm flags. Never omit a world. Changes in trajectories, lead timing and habitat are exploratory, not additional independent observations.

## Evidence and admission

Records follow [the metric inventory](../../METRICS.md). Use one A100-40GB, JAX 0.11.1, float64, no model or inference. Before study seeds require matching starts and distinct outcomes for each pair on five non-study probes, plus a warm and timed 1,000-step chunk per arm. Require remaining time >= 1.08 times 300 times the sum of those timed chunk seconds plus 20 seconds. No study on failed admission. No study seed generation in offline tests. Deadline checks before each chunk and before marking complete. One non-retrying ephemeral call, external stop scoped to this app, no unrelated work. The queue clock is separate from the work clock.

This text fixes the scientific comparison. The execution settings and time bounds are separate from the score. No new runs or publication follow automatically from a result.

# Execution amendment before any OSCILLIS observations

The initial provisioning requested A100-40GB. JAX reported one NVIDIA A100-SXM4-80GB and the 40GB-only device check exited before the probes, timing or study. The stopped app lasted 15 seconds. No starting world or trajectory was generated, no score or sample was seen. Keep that refusal intact. This is a hardware admission repair, not another experimental replicate.

Request the same base A100 service via Modal's `A100` selector. Allow exactly one full NVIDIA A100 with 40 GB or 80 GB, record the physical device, reject MIG, other accelerators and unknown kinds. Hold JAX 0.11.1 and float64 fixed. Reserve credit at the larger of the two live A100 rates. No overage. Verify the prior refusal and shutdown, and check workspace occupancy and balance again. Use a distinct output directory and app label `oscillis-locality-61-65-fit` to keep the empty provision separate. Allow one guarded provisioning repair only. No automatic retries. Keep the 1,460-second external stop and reserve 1,500 seconds total exposure including the initial 15 seconds. If the second provisioning fails, stop and retain the evidence.

This supersedes only the 40 GB restriction and the empty provisioning in the [original protocol](#does-a-need-local-food-readings-to-dominate). It does not change the five fixed starts, three readings, order, feeding, precision, duration, probe and timing tests, or any scoring, eligibility or reporting rule. No study may be repeated. Compare fresh blind and local trajectories and endpoint digests against the earlier feeding experiment as a reproducibility diagnostic. Report discrepancies without changing the registered verdict or omitting any start.
