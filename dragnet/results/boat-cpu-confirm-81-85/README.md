# Genome turnover over 300,000 steps in five worlds

With local food readings, the tested setup won in **five of five** new worlds.
With a map-wide signal instead, it won in **four of five**. Two setups whose
mutation bursts ended at step 50,000 won in **one of five** and **none of five**.

Eight conditions ran once each in worlds 81 to 85, 40 runs in all. Within a
world, all eight started from the same state. No run was invalid.

## Results

| Condition | Matched run without mutation | Wins | Mean late churn | Control late churn | Mean end clusters |
| --- | --- | ---: | ---: | ---: | ---: |
| `border_chase_forage` (local food) | `ctrl_chase_forage` | 5 of 5 | 0.02804 | 0.00000 | 34.4 |
| `border_chase_climate` (map-wide signal) | `ctrl_chase_climate` | 4 of 5 | 0.00945 | 0.00026 | 30.4 |
| `shutoff_chase_climate` (bursts end at 50,000) | `ctrl_chase_climate` | 1 of 5 | 0.00313 | 0.00026 | 3.8 |
| `shutoff_fusion_fixed69` (bursts end at 50,000) | `ctrl_fusion_fixed69` | 0 of 5 | 0.00137 | 0.00141 | 3.2 |

The protocol calls four or more wins "confirmed" and fewer than two "refuted".
Those words apply to its rule in these five worlds only. The map-wide setup
lost world 85, where late churn was 0.00328.

## What the measures mean

**Late churn** measures how much the mix of genome values changes between
samples. Each sample has a mass-weighted histogram for each of the eight genome
numbers. Churn is the mean absolute difference between the cumulative
histograms of consecutive samples, taken every 5,000 steps from 200,000 to
300,000. It does not say why the mix changed or follow any body through time.

**A win** requires all of the following:

- At least 200 units of body mass at the end.
- Genome variance of at least 0.04 at the end, a late mean of at least two
  tissue clusters and at least two body clusters at the end. A cluster counts
  if it holds at least 1% of the relevant mass.
- Late churn of at least 0.005 (>= 0.005), and strictly higher (>) than in the
  matched control.
- Either more late tissue clusters than the control, or at least half of the
  final tissue mass classed as far from all three founder genomes.

**End clusters** are groups of bodies with similar average genome vectors
(within 0.38 of a group's center) at step 300,000. The 34.4 is the mean count
over five worlds. These are not stable species: the count is one snapshot, and
no cluster was followed through time.

## The mutation rule

`border_high` adds spatially smoothed Gaussian noise to the genome field every
ten steps. The noise is scaled by `foreign_mass_field`, which multiplies nearby
mass by the variance of nearby genomes. It is zero where the neighborhood
shares one genome and grows where genomes differ. It does not detect
collisions or identify bodies, and it can act on differences inside one body.
This is an engineered source of variation that stays on for the whole run.

## Churn without the chase term in these five worlds

`ctrl_border_push_forage` keeps the mutation and local food but drops the chase
term, leaving the ordinary push between unlike genomes. It also churned in
five of five worlds:

| World | With chase | Push only |
| --- | ---: | ---: |
| 81 | 0.01885 | 0.01968 |
| 82 | 0.03891 | 0.02179 |
| 83 | 0.03684 | 0.02162 |
| 84 | 0.02167 | 0.01826 |
| 85 | 0.02392 | 0.01318 |
| Mean | 0.02804 | 0.01891 |

Late churn was higher with chase in four of five. The two conditions used
different random seeds for mutation and ran once per world, so this does not
isolate the effect of chase.

## What the burst runs do not show

The two burst conditions never had the border mutation rule. No run continued
bursts to step 300,000, so the low win counts cannot be pinned on stopping the
bursts. They say only that these setups, with bursts ending at 50,000, rarely
met the rule late in the run.

## One matched pair

World 85, with local food and chase in both. It had the median late churn of
the five `border_chase_forage` runs.

| With mutation | Without mutation |
| --- | --- |
| ![World 85 with border mutation, chase and local food](figures/world-85-border_chase_forage.gif) | ![World 85 with chase and local food but no mutation](figures/world-85-ctrl_chase_forage.gif) |

Red, green and blue mark the three founder genomes. Grey marks genomes near
zero, as when founders average out. Gold, cyan and magenta mark directions
outside the plane the founders span. Brightness shows mass. Similar colors do
not prove similar genomes.

The other figures are kept as originally drawn, with labels to read carefully:

- "Species" means the end clusters defined above.
- "New recipes" means the share of tissue far from every founder. Blending can
  also produce it: the map-wide control in world 85 reached 40.4% without
  mutation.
- "SHUTOFF" marks frames from step 50,000 onward in the burst conditions.
- In `confirm-overview.png` and the world strips, treatment badges give the
  five-world verdict, but control badges give that world's status. World 85 is
  therefore marked "confirmed" for the map-wide setup although it lost there.

## Limits

- Five worlds and one run per condition do not support a claim about worlds in
  general.
- All runs share one fixed OSCILLIS controller and the same feeding constants.
- Nothing here tests predation, reproduction, lineages or speciation. "Chase"
  names a velocity term, not observed hunting.

## Records

The [protocol](../../../docs/OSCILLIS-CONFIRM.md) was fixed locally before the
runs. It was not publicly preregistered, though its text says "pre-registered".
[source-manifest.json](source-manifest.json) lists the source file digests and
keeps the identifiers of the archived run package as local provenance.

Two scoring programs read the same saved statistics and
[agree within 1e-12](scoring/agreement.json). To rescore them, see
[the replay guide](../../REPLAY.md).
