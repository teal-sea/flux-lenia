# Intact hosts and immutable optical response: discovery run sheet

This exploratory study follows the [held-out placement test](../results/fable/FINDINGS.md). It does not rescore that experiment. Freeze this directory and the listed inputs before the scored starts. Do not select or change parameters from any lit trajectory. If no host survives the unlit screen, the optical hypothesis is **not tested**, not rejected.

## Stage 1: unlit hosts

- Exact roster: `SPECIES_001_OSCILLIS` through `SPECIES_030_CATENA` in source order (`common.SPECIES`), then the `SYNTH_001` reference (`study/light/inputs/SPECIES_901_SYNTH001_genome.json`). Two new centered starts per species, seeds **3101 and 3102**. Same seeds and engine spawn noise recipe for all species. Spawn at `(64,64)` on the 128² torus with zero functional genome and the radius/peak saved in each species' JSON, not its historical seed. Keep native controller, kernels, channels, alpha and flux parameters, CPU binary64, no food, no genome advection or repulsion. Use no landscape/light until the assay begins.
- Settle **360** steps in the dark. Cue-on state is `t=0`. Give each start **400 more unlit steps** only. Measure body at `0,20,…,400`: strict `density > 0.08 × peak`, true four-neighbor components with toroidal seams, significant area `>=12` cells; require **exactly one** such component containing `>=80%` of total mass; magnitude of first circular moment on **both** axes `>=0.2`. Use the Fable definition without its light behavior tests. A start passes only if all 21 checks pass. This does not screen on motion, morphology outside the definition, lamp response, or split behavior.
- Both starts must pass. Admit at most **three** hosts, in numerical species ID order, SYNTH last. Publish every screen row and failing step, even with no admitted hosts; report qualifiers beyond the cap separately. Retain all screen observations and five visualization frames per start.

## Stage 2: matched optical assay (only admitted hosts)

Use the same settled native states, no reseed. Split each channel pointwise into sighted and residual blind material at **40% of total initial mass**, with a fractional final cell. Two separately matched layouts: one scattered (the original dispersed cell-order algorithm with seed `9876000+spawn`) and one rim (original edge algorithm). Do not redraw or reapply masks after `t=0`. No matter switches type; no mass conversion, growth or uptake. Nonlocal perception, local density and density-pressure terms read **the sum** of both types per channel. Both call the same native sensorimotor and flow functions; their only possible immediate input difference is the optical field. Advect each type's per-channel mass via its own native conservative bilinear transport. This allows indirect influence through the shared physical field, not transfer of the optical signal to blind material.

For **each layout**: one split dark twin (both fields zero) and four arms for each of the held `pN`, `pS`, `pW` lamp arrays from `study/light/results/graft/guest-lamps.npz`. Hold the registered field from the update `0→1` through `399→400`. `t=0` is untouched and records the intended first-update field.

| Arm | Effective light to sighted / blind labels |
|---|---|
| `immutable` | full lamp / zero everywhere, including at locally mixed sites |
| `full` | full lamp / full lamp (both sense; labels are passive here) |
| `dim` | 0.4 × lamp / 0.4 × lamp (both sense weakly) |
| `fractional` | both sense lamp × local sighted mass share, zero share at vacuum |

`fractional` is the old optical rule with better material bookkeeping for this comparison: the share is recovered from the per-channel passively transported masses. This is not a literal replay of Fable's cellwise scalar-gate advection. No contrast treats labels in `full`, `dim`, or `fractional` as optically blind. Inspect those as comparators, not discovery requirements that the immutable minority must outperform full or dim light.

### Integrity gates (not behaviors)

Exact full archive roster reconstructed offline from unlit observations, including any starts with zero trials; exact offered N/S/W lamp bytes; same starting full-precision field and derived split for all arms at that layout; exact 40% to `1e-10` fractional tolerance; total and each type/channel conserved within relative `1e-10` of its initial mass (min/max from each update, including interval boundaries). No NaN, negative mass, or wrong sample time. At matched live states `t=0,200,400`, compare effective fields to the arm specification, and compare next-step velocities and transported submasses to the engine reference using each label's specified field at the same total state. For common-input controls also check the summed next-step mass against the native update. Absolute max error `<=1e-12` in array units. These are one-step identities, not claims that chaotic floating-point paths stay identical hundreds of steps apart. Report whole first-moment drift of the split dark path versus the corresponding intact native unlit path; do not score it as a lighting effect. Invalid or incomplete archives produce no scientific verdict.

### Exploratory readout (not a replication claim)

At `t=0,20,…,400` require the same single body definition for the intact call, and it must also contain `>=80%` of blind-label mass; check both axes of both whole and blind circular moments. Apply to treatment and own split dark twin. For every arm, report whole and blind endpoint fractional toroidal closure and gain against its split dark twin for the same layout and cue. Also report immutable minus dim, full, and fractional closure, not just the most favorable direction. Compute signed projection from the sum of wrapped between-sample shifts along the initial shortest vector to the lamp. Refuse an interpretation for a track with a moment below `0.2`, initial distance `<8` cells, either initial delta within `1` cell of the antipodal component, or any single sampled centroid shift `>=32` cells. Compare two paths, not headings of nearly stationary controls. Report body failures, conditioning, and counts; centroid movement alone is not evidence that a body moved intact.

For a descriptive intact signal, **both** whole and blind must close `>5%`, beat their dark twin by `>1` percentage point, and have positive projected travel and projected gain over dark, both `>0.5` cells. Require intactness across the whole sampled path. Mark a layout/species consistent only if both matched starts clear all checks for **all three** lamp directions. Directions are orientation challenges, not independent replicates. No multiplicity-adjusted inference or claim of general absence from a discovery miss. An executed but uninformative comparison is also distinct from no admitted host. Concentration diffusion and shape change below sample cadence are not excluded by this assay.

## Guest, files, offline replay

```sh
python -B -m study.light.intact.run --mode smoke --out /fresh/smoke --workers 6
python -B -m study.light.intact.score --input /fresh/smoke --out /fresh/smoke-scored
python -B -m study.light.intact.run --mode screen --out /fresh/screen --workers 6
python -B -m study.light.intact.score --input /fresh/screen --out /fresh/screen-scored
```

Smoke uses only `SYNTH_001`, outside seed **3199**, 20 settle steps, then 40 steps with samples and identities at `0,20,40`; runs every assay arm regardless of body eligibility. In each immutable smoke arm the occupied sighted support must have a sighted-vs-blind velocity contrast greater than `1e-8` cells/update at `t=0` to demonstrate the lamp reaches the controller. It gates on plumbing and integrity only; reports no behavior outcome. Raw: manifest and completion payload digest, per-record JSON with sampled full-precision mass/component/moment measurements, per-record compressed NPZ (`steps`, `grids` [sample, whole or whole+blind, y, x]). Visualization grids are uint8, linearly mapped from zero to the stored per-frame/field peak (never the source of the body gate). `starts/*.npz` preserves exact float64 per-channel cue-on snapshots only for actually assayed starts. Scorer compares frame hashes, schedule, shape, approximate mass/moments, and exact admitted starts; it does not rerun or certify dynamics from visual data. Derived `score.json` is deterministic and one cannot use a valid smoke output as screen evidence.

One 8-vCPU guest, six CPU-affined workers, pinned Python/JAX/NumPy as in the original guest setup (`jax==0.11.1`, `numpy==2.5.2`), CPU/x64. Kernel banks and brain weights are dynamic JIT arguments; specialize by native config and native/split/segment length only, never by seed, arm, direction or layout. Bound: 62 unlit records, 26 assay records per admitted start, at most **218** records in the screen archive including the 156 assay records. Screen ~109k native/split steps at the cap; smoke 1,100 steps (not counting fixed-state identity probes). Raw limit `<40,000,000` bytes before any outer compression. Use the existing guest deadline (one box, 3000 s including setup and smoke); budget/timing must be confirmed by actual guest smoke, not inferred from fixtures.

Runtime source and input allowlist is `common.RELS`; scorer is NumPy + stdlib and includes no engine import. Offline tests: `OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 python -B -m unittest study.light.intact.test_intact`. No scored starts are executed by these tests.
