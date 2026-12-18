# Does A need an updated food reading to dominate?

Frozen before collecting the 15 trajectories. Earlier experiments motivated this test: A dominated with either a local or a map-wide reading on five fresh starts, but their regenerated states did not match the published feeding archive. That return remains rejected. This experiment loads the [feeding archive](../density/results/modal-61-65/README.md) directly. These are five known worlds, not a population sample. No past outcomes enter the primary score.

## What changes

One five-wide batch per condition in the order below. Load the exact initial A, G and F arrays for worlds 61 through 65 from `density/results/modal-61-65/records/{seed}/initial.npz` as published at 2d31b5413c8f0ad16f8a0cef00dd5a065cbbe436. Check the five pinned file hashes and state digests, including a device round trip of all five before any study step. Start each arm from those same arrays. Do not initialize any study world from a random seed. The usual non-study probe configuration supplies identical non-state inputs.

| Condition | Gain | Input to both lineages |
|---|---:|---|
| blind | 0 | No food reading |
| live | 10 | The current map-wide mean of each extracted food channel |
| fixed | 10 | The same vector computed at step zero, held unchanged for the full run |

For both sensing conditions, apply the ring filters and nonlinear transformations before averaging over the two map axes. Each world has its own unweighted vector, broadcast to every cell before W1f. Use the same rule for the initial reading. Do not pool across worlds or channels. Real food still changes in all conditions. Movement, uptake, loss and diffusion proceed as usual. The initial food fields are spatially uniform but their levels differ across worlds. A fixed input can still encode initial conditions and shift the controller's response. Winning with it does not mean food is irrelevant. Losing with it does not show that the controller uses feedback intelligently: level, timing and the food distribution may all matter.

SPECIES_001_OSCILLIS, genome SHA256 c5f81ab67ae9b646e0d21f51684a42d94e1bbe8c73a97fbdc7b68e9acaa2f3cb, W1f seed 610146212, treat, per_channel transport, repulsion 3, 128 by 128 periodic grid, no mutation. Keep food enabled, diffusion 0.1, loss 0.0005, uptake 0.05, feeding threshold 0.3. All 15 runs last 300,000 steps. No additional arms, seeds, switching, repeats or tuning.

## Primary decision

Compute A's mean body-mass share over the 30 stored samples at steps 271,000 through 300,000, inclusive. Use exact arithmetic on the binary64 observations before rounding. Let B, L and F denote that score under blind, live and fixed. A wins strictly above 1/2, the other lineage wins strictly below, and a tie counts for neither. Dominance means at least 9/10. A world is eligible when B < 1/2 and L >= 9/10. Among eligible worlds, retained means F >= 9/10 and lost means F < 1/2. Count across all five starts. Report the three means and paired L minus F and F minus B for each. An intermediate win is not a loss.

Apply in order:

1. `invalid`: any failure of provenance, completeness, starts, probes, endpoint checks, integrity, or agreement with independent recount. No formal outcome on that return.
2. `baseline_missing`: fewer than four eligible worlds.
3. `fixed_sufficient`: at least four retained. Updating was not necessary for dominance on those starts.
4. `updates_matter`: at least four lost. Replacing the live reading with its initial value reversed the winner on those starts.
5. `mixed`: anything else.

Report separately whether the new blind arm matches the archive's normal_off control, including final state digests, share curves, closing differences and winners. Exact starting states are mandatory. Identical control trajectories are not assumed across builds. If they differ, report the discrepancy before interpretation, do not claim exact trajectory replication, and use only the contemporary matched arms for the decision. Report when A reaches 90% in the stored samples (including never), closing habitat flags and signal changes as exploratory diagnostics. Time points are not additional replicates.

## Execution

Use [the metric inventory](../fixed/METRICS.md). One ephemeral Modal call, one full A100 (40 or 80 GB, record actual kind), JAX 0.11.1 float64. No MIG. Require all five non-study probes 902 to 906 to start paired and end distinct across conditions. Warm and time a 1,000-step production chunk per condition; require remaining work time >= 1.08 times 300 times summed timed chunk seconds plus 20 seconds. Check deadlines before chunks and completion. The previous comparable call took 709 seconds. Reserve 1,500 seconds total exposure, separate from the queue. No concurrent Euler job, no paid overage, no automatic retry. Keep failed observations. Require independent prelaunch review and validate the returned raw files offline. This study does not authorize another run or publication of its results.
