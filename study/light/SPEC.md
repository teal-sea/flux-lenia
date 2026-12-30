# Steering with light: three discovery screens

Flux Lenia, numerical continuous cellular automaton only. No training, modifying the main engine, publishing or changing original inputs. Freeze a short PROTOCOL.md in each lane with arms, exact selection/win and invalidation rules, starts, horizon, timing and controls before running. Report negatives as well as positive cases and distinguish discovery from replication. All directions are paired conditions, not independent samples. Use x64 on CPU, food off and normal engine physics. Test deterministic matched states, neutral label invariance, finite values, initial and per-run mass and (where used) per-channel dye conservation. Track toroidal position unambiguously, displacement and internal cohesion alongside centroid movement. Document all deliberate deviations.

## Immutable inputs

* Flux Lenia 6fe4a90cb805b3025284f09fa007274611f13f6e: engine/neural_field.py (sensorimotor, velocity, reintegrate, step, World), engine/novelty_oracle.py (static lamp assay), outputs/species/SPECIES_001_OSCILLIS_genome.json.
* inputs/SPECIES_901_SYNTH001_genome.json: weight-space-workbench 59b2626980432c613bc97f58ec920b441d12e066, runs/shot1-cold/outputs, SHA256 b9f727129f10419652352e8028ebf30f13340bbef32f6877c3bffa2f30a55e5e. Do not assume the short historical period flag proves a gait or that the old light score replicates.
* inputs/roster.json: flux-lenia 134bc0d874ad04d02cbf8147173712baabaa5c68:timeleague/roster.json, SHA256 e70046b90eb13cfd948b8f3dcbf59f2bbfabdac5bc0ff19c3c51364d9e04b36f.

## Questions

1. flash: can identical uniform illumination with timing alone produce both persistent left and right changes in SYNTH_001? Same initial arrays, dark vs many flash times, no directional field. Require evidence of motion and opposite signed turns (target at least 10 degrees each), not just a time shift along an existing orbit, transient wobble, speed or fission. Test two copies at different motion states together in one dish even if solitary timing fails. Compare their individual tracks and separation versus matched dark and look for timing-controlled convergence AND separation. No claim of orchestration or scaling to a crowd before a reliable repeat on distinct starts.
2. fusion: do initially separate OSCILLIS patterns carrying two archived vectors, neither of which reliably approaches static lamps alone, approach after actual contact and mixing? One shared controller; advect functional G and neutral tags per channel. Include 85:92034 g0924..0929 examples if present and other pairs. Test parents independently, pure same-geometry controls, spatially uniform intermediate G, and the actual local fraction-weighted mean of the two parental velocities evaluated on the same state. Test light after contact; reversal and dark controls. Report how much mixed, coherence and movement for each origin. Separate evidence for the joint ability from evidence that nonlinear mixing specifically caused it.
3. graft: how small a light-responsive region steers an otherwise blind SYNTH_001? Engineer a gate on the local light response carried with mass, not a fictional genome transplant. Test 0/1/2/5/10/20/40/100% of actual mass, compact core vs edge and dispersed equal doses, at least three lamp placements including reversal, matched blind and nondirectional controls. Verify 0% dark, 100% intact. Track original blind mass separately, dense body motion, detachment and dispersion. At 100% no blind host remains. Compare across doses, do not assume monotonicity.

For both lamp screens record the established fractional distance reduction (0.05 benchmark separately for each static lamp), and the contrast with matched controls. This does not test following a moving light.

## Interface and bounds

Each lane is independent, confined to study/light/{flash,fusion,graft,ops} respectively. No imports from other lanes. From an extracted archive root with engine, inputs and species JSON, standard library plus Python 3.13, JAX CPU 0.11.1, NumPy 2.5.2, SciPy 1.18.1, Pillow and pytest:

```
python -m study.light.LANE.run --mode smoke --out DIR --workers 6
python -m study.light.LANE.score --input DIR --out NEWDIR
python -m study.light.LANE.run --mode screen --out OTHERDIR --workers 6
```

All dirs fresh. Smoke is a short representative rehearsal of every mechanism, scored and rendered on guest. On successful smoke, run a compact screen on the same guest. Run writes raw records only, flushed progress, expected case IDs and completed records with initial state/parameters or digests and seeds, interventions, time series, mass/label checks and compressed actual frames for offline scoring and display. Aim under 100 MB compressed per lane. Score runs separately without JAX (NumPy/SciPy/Pillow), checks completeness and inputs, emits summary.json (include mode, counts and verdict), RESULT.md and a legible figure.png of saved frames and trajectories. Exit 0 for a valid null, nonzero for broken plumbing, missing or invalid data. Smoke is excluded from all results. Use focused tests and provide replay commands.

Budget: 1 private large guest per lane except ops, 8 cores/16 GiB each. Pin up to six workers before JAX import, one thread/worker, reuse compiled functions, no per-case recompilation. Target screen under 900s, conservative ceiling 2400s including smoke and setup. Allow time for transfer under a 3300s guest expiry. No local simulation sweeps. Ops must package only committed allowed sources, verify both transfers, bound guest and host work, preserve failures and stop own guests safely. Offline smoke tests for the provider controller only in development. Actual execution from a clean freeze by the coordinator. Raw returns land before screen scores.
