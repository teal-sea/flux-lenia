# Can the last food reading support dominance without updates?

Frozen before collecting the new trajectories. The previous experiment on these five known OSCILLIS worlds gave five dominant A finishes with a changing map-wide reading but only two with the initial reading held constant. The earlier failed locality replay remains rejected. This is a new paired intervention, not an independent sample, forecast or replication. Each late constant comes from a known previous live outcome. We ask about sufficiency of this choice, not whether an organism can know its future.

## Intervention

Use the exact five [pinned states](../late/starts.json) from `density/results/modal-61-65/records/{seed}/initial.npz` at 2d31b5413c8f0ad16f8a0cef00dd5a065cbbe436. Check file and state hashes, then all five device round trips before study evolution. Do not regenerate study states. Use probe 902 for non-state configuration. Five-wide batches in this order, starting from the same states each time:

1. `live`: spatial mean of each of the 32 extracted food features at each step, separately for each world.
2. `fixed`: the same reading computed once from the starting field and held constant on every update.
3. `late`: each world's previously recorded `live_end` vector supplied unchanged from the first update through the last. No normalization or averaging across worlds. Do not use any new live outcome to choose it.

The [inputs](../late/inputs.json) are the exact JSON numbers decoded as binary64 from `signals[world].live_end` in `fixed/results/modal-61-65/check.json` at 4510bd663b09f96ca7a9f1481c48c5f5ad86fa5c (file SHA256 749606f7bd573bd820e8e60f590951fdbe6f17a8a5584d601a1d1e83641959bc). The input file SHA256 is 8e86539c6fe74df8dd8a49025c767601af8a5e3af1d6b6041e8b0bd832e0a85b. Check the five vectors on device before evolution. The older `live_end` is a reading of the final field, not the last input used to reach that field. It differs from the initial vector in direction and magnitude. This comparison does not isolate strength, establish feedback, or test whether any fixed vector can succeed.

Apply gain 10 for all conditions. Both lineages receive the same broadcast input before W1f, after the ring filters and nonlinearities. Only the supplied reading changes. Food, movement, uptake, diffusion, loss and all controller weights stay active as in the fixed study. SPECIES_001_OSCILLIS, genome SHA256 c5f81ab67ae9b646e0d21f51684a42d94e1bbe8c73a97fbdc7b68e9acaa2f3cb, W1f seed 610146212, treat, per_channel transport, repulsion 3, 128 by 128 periodic grid, no mutation. Food diffusion 0.1, loss 0.0005, uptake 0.05, feeding threshold 0.3. All 15 runs last 300,000 steps. No extra arms, seeds, switching, repeats or tuning.

## Decision

Use only contemporary scores. For each condition take the exact mean of A's body-mass share over the 30 stored samples at steps 271,000 through 300,000. A wins above 1/2, B below, ties neither. Dominance means at least 9/10. Use exact arithmetic on the saved binary64 values before rounding. Let L, F, T be dominance under live, fixed and late respectively. Count over all five worlds. Report all overlaps, especially the worlds with L and T but not F (rescues), and L and F but not T (regressions). Apply in order:

1. `invalid`: any failure of provenance, completeness, starts, inputs, probes, endpoint checks, integrity or agreement with independent recount. No formal outcome.
2. `baseline_missing`: fewer than four L.
3. `both_constants`: at least four T and at least four F.
4. `late_sufficient`: at least four T, fewer than four F.
5. `initial_only`: at least four F, fewer than four T.
6. `live_only`: neither constant reached four dominant finishes.

These are thresholds, not tests of equality. If T and L both reach four but on different worlds, give the intersection explicitly. A label does not imply a paired improvement or that timing is necessary. Report any historical drift in live and fixed samples and endpoint hashes separately, before interpretation. Historical trajectories are not controls. Report paired closing differences, wins, crossing times, habitat flags and vector changes as diagnostics. Repeated samples are not independent observations.

## Execution

[Measurements](../late/METRICS.md). One ephemeral Modal call on one full A100 (40 or 80 GB, record actual kind), JAX 0.11.1 float64, no MIG. Before study evolution, use probes 902 through 906 with the same per-position late vectors, verify paired starts and pairwise distinct ends in every probe, then warm and time one full 1,000-step production chunk per condition. Require remaining work time >= 1.08 times 300 times summed timed chunk seconds plus 20 seconds. Check deadlines before chunks and completion. Comparable calls took 687 and 709 seconds overall. The last timed chunks project 628 seconds of evolution with the new mix. Reserve 1,200 seconds total exposure with an independent stop and a pre-observation throughput check. Included credit only, no concurrent Euler job, no automatic retry. Keep failed observations. Require independent prelaunch review and validate the raw return offline. No further runs authorized by this protocol.
