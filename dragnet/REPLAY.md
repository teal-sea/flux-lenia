# Genome turnover in OSCILLIS: results and replay

Can an OSCILLIS world keep changing its mix of genome vectors for 300,000
steps? In five new worlds, compared with matched runs without mutation:

- **Local food readings: five of five wins.**
- **A map-wide signal instead of local food: four of five.**
- **Two setups with mutation bursts ending at step 50,000: one of five and
  none of five.**

The local-food and map-wide setups combine a mutation rule that stays on with a
chase term in the motion rule. A win requires several genome clusters late in
the run, late churn (the rate of change in the genome mix) of at least 0.005,
and late churn strictly higher than in the matched control. The
[five-world report](results/boat-cpu-confirm-81-85/README.md) gives the full
rule, the numbers and one matched pair of animations.

The setups came from a [96-run search](results/boat-cpu-world78-96/README.md) in
one other world. By its original score, 31 runs passed, 36 were frozen and 29
were labelled `melted_soup`. Both border mutation setups had failed that score
and were chosen after a post hoc look at the results.

## Main limits

- **Mutation is engineered.** Every ten steps, the border rule adds smoothed
  Gaussian noise, weighted by how much nearby genomes differ. It does not
  detect collisions.
- **Churn also occurred without chase in these five worlds.** A control with the
  same mutation rule but no chase term churned in all five. Churn was higher
  with chase in four of five, using different random seeds. This does not show
  whether chase matters in other worlds.
- **The burst runs do not isolate stopping.** They had no border mutation, and
  no run continued bursts to step 300,000 for comparison.
- **The sample is small.** Each condition ran once in each of five worlds.
- **Clusters are not species.** They group similar genome vectors at one
  moment. The studies do not test predation, reproduction or lineages.

The [search specification](../docs/OSCILLIS-DRAGNET.md) and
[five-world protocol](../docs/OSCILLIS-CONFIRM.md) are the original local
documents. They were not publicly preregistered.

## Rescore the saved statistics

Use a clean checkout of the commit with LF line endings. From the repository
root, with Python 3.11 or newer and NumPy installed:

```bash
python3 -B -m dragnet.replay
```

This needs no network or Git history. It checks the file digests in both result
folders, rescores all 96 search runs and all 40 five-world runs from their saved
statistics, and compares the scores with the committed files. It also checks
that a deliberately corrupted file is rejected.

It also requires the source files listed in each `source-manifest.json` to be
unmodified, so local edits or converted line endings make it fail. Matching
these historical digests shows that the files agree with the manifests. It does
not certify where the files or results came from.

It does **not** run the simulator or regenerate any trajectory. Agreement means
the scores follow from the saved statistics, not that a new simulation would
give the same result.

## Optional engine checks

With JAX and SciPy also installed:

```bash
JAX_PLATFORMS=cpu JAX_ENABLE_X64=1 python3 -B -m dragnet.replay --engine
```

This adds the primary five-world scorer and short checks on a 16 by 16 grid:

- Mass is conserved under all four interaction rules.
- For both burst arms, short windows at and after the cutoff match the control
  bit for bit when both start from the same state.

These checks do not regenerate the 100,000-step or 300,000-step trajectories.

The reference environment is Linux on CPU with Python 3.13, NumPy 2.5.2,
JAX 0.11.1 and SciPy 1.18.1. Keep JAX pinned to 0.11.1 for the engine checks.
