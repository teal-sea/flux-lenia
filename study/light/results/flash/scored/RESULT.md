# Flash lane RESULT (screen)

**Verdict:** `INVALID_STARTS+PAIR_NULL`

All arms are paired against the matched dark of the same start (identical initial arrays, verified by digest). Flash arms use identical uniform pulses; only timing differs. There is no directional lamp in this lane, so the 0.05 fractional distance-reduction benchmark does not apply.

## Per-start validity and turns

| start | dark disp | dark valid | max abs turn deg | valid arms |
|---|---|---|---|---|
| S1 | 0.23 | False | 82.28 | 0 |
| S2 | 0.63 | False | 141.6 | 0 |
| S3 | 0.05 | False | 71.09 | 0 |

Right-turn flash starts: [], left-turn flash starts: []; both signs within one start: [] (onset pairs [], timing pair differs: False).

## Sustained uniform light (reported separately, never a turn win)

| start | turn deg | class | final disp |
|---|---|---|---|
| S1 | -82.3 | dark_immobile | 0.53 |
| S2 | 141.6 | dark_immobile | 0.23 |
| S3 | 71.1 | dark_immobile | 0.06 |

## Early vs late flash timing (final displacement vs matched dark)

Median onset 192: early 12 arms, mean disp vs dark 0.01, mean turn 3.9 deg; late 12 arms, mean disp vs dark -0.01, mean turn 4.5 deg.

## Solitary arms

| case | disp | turn deg | shift rmsd | class | fission |
|---|---|---|---|---|---|
| S1_flash_t032 | 0.2 | 2.6 | 0.036 | dark_immobile | False |
| S1_flash_t072 | 0.2 | 2.2 | 0.033 | dark_immobile | False |
| S1_flash_t112 | 0.2 | 4.6 | 0.025 | dark_immobile | False |
| S1_flash_t152 | 0.2 | 3.7 | 0.023 | dark_immobile | False |
| S1_flash_t192 | 0.2 | 1.6 | 0.024 | dark_immobile | False |
| S1_flash_t232 | 0.2 | -0.5 | 0.022 | dark_immobile | False |
| S1_flash_t272 | 0.2 | -2.6 | 0.022 | dark_immobile | False |
| S1_flash_t312 | 0.2 | -1.0 | 0.02 | dark_immobile | False |
| S1_sustained | 0.5 | -82.3 | 0.274 | dark_immobile | False |
| S2_flash_t032 | 0.6 | 5.2 | 0.018 | dark_immobile | False |
| S2_flash_t072 | 0.7 | 6.4 | 0.045 | dark_immobile | False |
| S2_flash_t112 | 0.7 | 8.6 | 0.071 | dark_immobile | False |
| S2_flash_t152 | 0.6 | 8.4 | 0.06 | dark_immobile | False |
| S2_flash_t192 | 0.6 | 7.6 | 0.042 | dark_immobile | False |
| S2_flash_t232 | 0.6 | 8.7 | 0.041 | dark_immobile | False |
| S2_flash_t272 | 0.6 | 9.5 | 0.036 | dark_immobile | False |
| S2_flash_t312 | 0.6 | 8.2 | 0.027 | dark_immobile | False |
| S2_sustained | 0.2 | 141.6 | 0.563 | dark_immobile | False |
| S3_flash_t032 | 0.0 | 0.5 | 0.011 | fission | True |
| S3_flash_t072 | 0.1 | 1.8 | 0.008 | fission | True |
| S3_flash_t112 | 0.1 | 1.7 | 0.006 | fission | True |
| S3_flash_t152 | 0.1 | 1.2 | 0.007 | fission | True |
| S3_flash_t192 | 0.1 | 3.9 | 0.009 | fission | True |
| S3_flash_t232 | 0.1 | 8.1 | 0.009 | fission | True |
| S3_flash_t272 | 0.1 | 6.3 | 0.012 | fission | True |
| S3_flash_t312 | 0.0 | 4.5 | 0.005 | fission | True |
| S3_sustained | 0.1 | 71.1 | 0.102 | dark_immobile | False |

## Pair dish (shared field, neutral per-body labels)

| case | dsep final | dsep mean | class |
|---|---|---|---|
| PAIR_dark | None | None | pair_dark |
| PAIR_flash_t032 | 0.02 | 0.018 | null_effect |
| PAIR_flash_t096 | -0.001 | 0.005 | null_effect |
| PAIR_flash_t160 | 0.022 | 0.02 | null_effect |
| PAIR_flash_t224 | 0.029 | 0.022 | null_effect |

Pair verdict: `pair_null` (convergence arms: [], divergence arms: []).

## Interpretation rules (frozen in PROTOCOL.md)

- A signed turn needs displacement >= 8.0 cells over the final 64 steps, no fission, and best-aligned RMSD vs dark > 3.0 cells (else it is a time/phase shift).
- Only `flash` arms count; sustained-uniform arms are reported separately. Both signs >= 10.0 degrees must appear within the SAME start; `turns_both_directions_repeated` needs that in 2 distinct valid starts with the same right/left onset pair (a differing pair raises `timing_pair_differs`). Opposite signs only on different starts is `turns_split_across_starts`: a flag, not a win.
- Pair effects need |dsep| >= 8.0 cells vs the matched pair dark; both directions are reported even when null.

This is a discovery screen; nothing here replicates the historical static-lamp score.
