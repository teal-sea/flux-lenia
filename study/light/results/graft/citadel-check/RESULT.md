# Graft lane — screen results

Valid plumbing: **False** (69/69 cases).

## Checks

| check | ok | detail |
|---|---|---|
| manifest_mode | True | screen |
| all_expected_present | True | 69/69 |
| pinned_inputs | True | manifest matches SPEC pins |
| mass_conservation | True | drift <= 1e-06 in 69 cases |
| dye_conservation | True | gated mass constant to 1e-09 |
| exact_dose_targets | True | every dose is the exact target fraction of total mass |
| lamp_fields | False | d000_pN; d000_pS; d000_pW; d001_core_pN; d001_core_pS; d001_core_pW |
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