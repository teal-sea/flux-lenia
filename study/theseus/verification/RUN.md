# Which runs entered the count?

All ten previously studied starts entered, both ways, with a stationary control for each. No measured run was repeated or discarded. This is a local record of the order of work, not an external timestamp or a fresh holdout.

## Order of work

| 2026-12-30 UTC | Local commit | Contents |
|---|---|---|
| 02:38:26 | `3f4b32807614c381973aa767928e45228c9029de` | [Question, prediction, controls and thresholds](../PROTOCOL.md) |
| 03:05:27 | `6cab8bb0ba186670e70ffc2fd7777951eeec421d` | [47 file digests](../frozen/manifest.json), including the ten starts, instrument and both readers |
| 05:03:43 | `d7340de87296a3788d66909ec66f72cc8bab950e` | [Unscored captures](../results/runs/) and their [checksums](../results/SHA256SUMS) |
| 05:06:57 | `16882ef3912ebb22477282050240aebbe90403ae` | [Score](../results/score.json), [second reading](independent-check.json) and [comparison](agreement.json) |

## Admission and exclusions

The rehearsal used start 99 only. It shortened the time per cell to 10 updates (1,600 updates per run). Each candidate that ran the rehearsal ran two copies of each of the three conditions in parallel. On the pilot and the five accepted machines, all copies of the same condition gave byte-identical rehearsal arrays in their NPZ files. The timing fields in their sidecars need not match. These rehearsals are not study observations.

Five machines each ran a pair of starts: 101/102, 103/104, 105/106, 107/108 and 109/110. Each ran all six conditions in parallel on an AMD EPYC CPU, family 26 model 2. Each condition used 500 updates per cell and ran for 80,000 updates. The 30 captures cover 2,400,000 updates. The reversed inspection order on a moving run is another reading of the same run, not another trajectory.

Four earlier machines (two for 101/102 and two for 107/108) failed the rehearsal time budget before the study began. We then restricted replacements for these two pairs to the CPU family and model of the successful pilot. Three candidates failed that check before upload. We retained the refusal records separately and changed neither the measurement code nor its limits. There were no incomplete or substituted worlds.

We checked the returned archives, identities, sidecars, source and payload digests before admitting the 30 pairs of NPZ and JSON files. The 60 files total 1,207,842,289 bytes. The local Git tree for `results/runs` is `f6c4d6b14a80a3a788a1c5623b5a61c5a0ea12fc`.

## What the two readers establish

The readers recount all 20 directional rows from the same captures. Comparing the 1,100 individual fields, including flags and identifiers, gave a largest absolute difference of `2.220446049250313e-16`. The two readers agreed exactly on the stored single visits, ordered visits, background, wrong order, stationary comparison and excess fractions. This is agreement between implementations, not a bound on error in the original dynamics.

The [independent reader](../independent/README.md) also reconstructed 150 individual updates, five per run, including the first update after each of the first four inspections. It checked the effect of deliberately sticking the map and skipping a filter at the first turn of each moving run. It did not re-execute the long stretches between inspections. The [Lean check](../lean/verification.json) applies to [the exact counting rule](../lean/README.md), not these floating-point states.

## Related work

[Plantec and colleagues](https://arxiv.org/abs/2212.07906) describe mass transport and localized parameters in Flow-Lenia. [Akhtyrchenko and colleagues](https://arxiv.org/html/2606.17091v2) use passive tracers in Flow-Lenia to study paths. Their tracer setup disables food and baseline decay. The dye here follows the gross exchange between body and food, and a separate counter tests passage at a sequence of inspections. Neither paper is a validation of these runs.

## File identity

SHA-256, with paths relative to `study/theseus`:

```text
52c2fad9e7bf246ecc81060f3c4e84c401bd8e211496dff8bf43389c625aa666  frozen/manifest.json
c2925419028cb71b0425d7974eddaae4b8a4a48cc2f4c57687b028c642d3f094  results/SHA256SUMS
a95bd382625bd11256ee13f4168ca6f1f39bf4f59f1c0ea3ee88aad764e8d5bd  results/score.json
7b45ca0dfc13cc8537d6916ce17d07a18df8bb393d664f6b1d71425c08e916f3  verification/independent-check.json
747051f51c949a11ab4342a1fd210a74f3f9ba6d4cc9d962e1c888093f2ad2bc  lean/Theseus.lean
```
