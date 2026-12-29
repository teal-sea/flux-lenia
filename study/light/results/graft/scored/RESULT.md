# Graft lane — screen results

Valid plumbing: **True** (69/69 cases).

## Checks

| check | ok | detail |
|---|---|---|
| manifest_mode | True | screen |
| all_expected_present | True | 69/69 |
| pinned_inputs | True | manifest matches SPEC pins |
| input_files_rehashed | True | archive files match manifest digests |
| mass_conservation | True | drift <= 1e-06 in 69 cases |
| dye_conservation | True | gated mass constant to 1e-09 |
| exact_dose_targets | True | every dose is the exact target fraction of total mass |
| lamp_fields | True | recomputed light fields match recorded digests |
| finite_values | True | ok |
| matched_start_states | True | 1 distinct initial digests (all cases share one settled start) |
| matched_t0_metrics | True | identical t=0 mass and centroid |
| consistent_versions | True | {'{"jax": "0.11.1", "numpy": "2.5.2"}'} |
| identity_0pct_is_dark | True |  |
| identity_100pct_is_native | True |  |

## Control identities (0% dark / 100% intact)

| pair | max abs diff | ok |
|---|---|---|
| dark == d000_pN | 0.000e+00 | True |
| d000_pN == d000_pS | 0.000e+00 | True |
| d000_pN == d000_pW | 0.000e+00 | True |
| sham == dark | 0.000e+00 | True |
| paireddark == dark | 0.000e+00 | True |
| d100_pN == native_pN | 0.000e+00 | True |
| d100_pS == native_pS | 0.000e+00 | True |
| d100_pW == native_pW | 0.000e+00 | True |

## Dose response (steer metric per placement)

| dose | layout | pN | pS | pW | established |
|---|---|---|---|---|---|
| 0.01 | core | -0.008 | +0.009 | -0.016 | False |
| 0.01 | edge | -0.008 | +0.009 | -0.010 | False |
| 0.01 | dispersed | -0.006 | +0.013 | -0.011 | False |
| 0.02 | core | -0.007 | +0.012 | -0.020 | False |
| 0.02 | edge | -0.011 | +0.012 | -0.007 | False |
| 0.02 | dispersed | -0.008 | +0.015 | -0.013 | False |
| 0.05 | core | +0.013 | +0.023 | -0.021 | False |
| 0.05 | edge | -0.013 | +0.007 | -0.007 | False |
| 0.05 | dispersed | +0.002 | +0.023 | -0.012 | False |
| 0.10 | core | +0.033 | +0.054 | -0.024 | False |
| 0.10 | edge | -0.007 | +0.005 | -0.013 | False |
| 0.10 | dispersed | +0.020 | +0.037 | -0.012 | False |
| 0.20 | core | -0.076 | +0.006 | -0.023 | False |
| 0.20 | edge | +0.078 | +0.044 | +0.015 | False |
| 0.20 | dispersed | +0.065 | +0.064 | +0.015 | False |
| 0.40 | core | -0.110 | -0.036 | -0.014 | False |
| 0.40 | edge | +0.103 | +0.039 | +0.059 | False |
| 0.40 | dispersed | +0.079 | +0.105 | +0.050 | False |

Benchmark: fractional distance reduction > 0.05 for **every** placement (matched blind control beaten, graft attached, no spreading, dense body speed > 0.02 cells/frame).

**Smallest steering dose: None** (no dose/layout clears the bar — a valid null)

## 100% (intact) arm vs native

- pN: approach +0.520 (native +0.137)
- pS: approach -0.282 (native +0.138)
- pW: approach +0.283 (native +0.164)

## Key controls

- d000_pN: steer -0.008, detached None, spread False
- d000_pS: steer +0.008, detached None, spread False
- d000_pW: steer -0.012, detached None, spread False
- dark: steer n/a, detached None, spread False
- frozen_d020_core_pN: steer -0.205, detached False, spread False
- nodir_d020_core: steer n/a, detached False, spread False
- nodir_d100: steer n/a, detached None, spread True
- sham_d020_core_pN: steer -0.008, detached None, spread False

Dose values are not assumed monotone; read the table as a grid, not a curve.

## Replay

```
python -m study.light.graft.run --mode screen --out RUNDIR --workers 6
python -m study.light.graft.score --input RUNDIR --out SCOREDIR
```
