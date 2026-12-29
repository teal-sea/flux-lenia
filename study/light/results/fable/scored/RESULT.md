# Where sensing starts: held-out SYNTH_001, screen

Data valid: **True** (372 of 372 records).

| Question | Answer | Evidence |
|---|---|---|
| Original material test repeats | **No** | 5 of 12 starts (10 needed), 16 of 36 masks |
| Intact movement | **Unsuitable starts** | 0 of 12 starts; 11 starts unsuitable at step 0 |
| Edge beats core by 5 points | **Yes** | 11 of 12 positive, median +5.379% |
| Dispersed beats a dim lamp by 2 points | **No** | 2 of 12 positive, median -1.622% |

These are operational consistency thresholds, not p-values. A missed advantage is not evidence of equivalence. Placement changes how much light is sampled; the initial input per condition is in `trials.json`.

Prior north sign reversal (core < 0 < edge): 3 of 12 starts.
Intact checks over 108 dispersed trials after step 0: 108 were not one component, 0 had a low circular moment, 108 had too little mass in the body.

## Paired whole-pattern distance reduction

Means over the three lamps. Differences are percentage points.

| Start | Core | Edge | Edge - core | North reversal | Dispersed | Dim lamp | Dispersed - dim | Full lamp | Dark |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 2101 | +4.069% | +6.211% | +2.143% | no | +7.717% | +9.402% | -1.685% | +16.056% | +0.413% |
| 2102 | -0.168% | +6.370% | +6.537% | yes | +9.782% | +11.439% | -1.657% | +11.482% | +0.266% |
| 2103 | -0.682% | +5.664% | +6.346% | no | +5.931% | +7.449% | -1.518% | +12.577% | -0.738% |
| 2104 | +9.025% | +9.453% | +0.427% | no | +18.104% | +20.851% | -2.747% | +21.293% | +3.032% |
| 2105 | +7.742% | +4.432% | -3.309% | no | +18.961% | +18.438% | +0.523% | +28.600% | -0.771% |
| 2106 | +1.811% | +7.387% | +5.577% | no | +8.024% | +9.985% | -1.961% | +15.430% | +0.841% |
| 2107 | +3.099% | +5.039% | +1.939% | no | +8.380% | +8.230% | +0.150% | +15.314% | -0.125% |
| 2108 | -3.389% | +8.070% | +11.460% | yes | +6.034% | +8.125% | -2.091% | +13.244% | -0.177% |
| 2109 | +13.999% | +24.847% | +10.849% | no | +20.384% | +20.584% | -0.199% | +29.874% | +1.152% |
| 2110 | +2.772% | +5.199% | +2.428% | yes | +6.755% | +8.398% | -1.643% | +13.898% | +0.120% |
| 2111 | +2.806% | +7.988% | +5.182% | no | +9.991% | +11.592% | -1.601% | +14.560% | +0.668% |
| 2112 | +13.245% | +19.061% | +5.816% | no | +20.221% | +21.344% | -1.123% | +29.678% | +0.333% |

## Every region, every lamp

Blind is the initially non-sensing material; its dark column is the same material under no light. Core and edge are reported but do not count toward the material or intact verdicts.

| Start | Region | Lamp | Blind | Same, dark | Whole | Material: failed checks | Intact: failed checks |
|---|---|---|---:|---:|---:|---|---|
| 2101 | core | N | -0.186% | -4.622% | +8.001% | not_over_5pct | component_count (21 samples), mass_in_body (21 samples), blind_mass_in_body (21 samples), body not over 5% |
| 2101 | core | S | -4.275% | +2.878% | +2.195% | not_over_5pct, not_over_zero_sensing, not_over_own_dark_projection | component_count (21 samples), mass_in_body (21 samples), blind_mass_in_body (21 samples), whole not over 5%, body not over 5% |
| 2101 | core | W | -1.732% | +7.291% | +2.010% | not_over_5pct, not_over_zero_sensing, not_over_own_dark_projection | component_count (21 samples), mass_in_body (19 samples), blind_mass_in_body (19 samples), whole not over 5%, body not over 5% |
| 2101 | edge | N | -0.009% | -3.569% | +2.317% | not_over_5pct, spread | component_count (21 samples), mass_in_body (21 samples), blind_mass_in_body (21 samples), whole not over 5%, body not over 5% |
| 2101 | edge | S | +5.918% | +2.891% | +6.187% | spread | component_count (21 samples), mass_in_body (21 samples), blind_mass_in_body (21 samples), body not over 5% |
| 2101 | edge | W | +0.416% | -3.954% | +10.130% | not_over_5pct, not_over_zero_sensing, spread | component_count (21 samples), mass_in_body (21 samples), blind_mass_in_body (21 samples), body not over 5% |
| 2101 | disp0 | N | +2.830% | -3.751% | +4.113% | not_over_5pct | component_count (21 samples), mass_in_body (21 samples), blind_mass_in_body (21 samples), whole not over 5%, body not over 5% |
| 2101 | disp0 | S | +10.525% | +3.940% | +9.294% | pass | component_count (21 samples), mass_in_body (21 samples), blind_mass_in_body (21 samples), body not over 5% |
| 2101 | disp0 | W | +6.637% | -0.228% | +8.545% | pass | component_count (21 samples), mass_in_body (21 samples), blind_mass_in_body (21 samples), body not over 5% |
| 2101 | disp1 | N | +3.909% | -3.360% | +3.937% | not_over_5pct | component_count (21 samples), mass_in_body (21 samples), blind_mass_in_body (21 samples), whole not over 5%, body not over 5% |
| 2101 | disp1 | S | +10.828% | +3.280% | +10.819% | pass | component_count (21 samples), mass_in_body (21 samples), blind_mass_in_body (21 samples), body not over 5% |
| 2101 | disp1 | W | +8.866% | +1.252% | +8.886% | pass | component_count (21 samples), mass_in_body (21 samples), blind_mass_in_body (21 samples), body not over 5% |
| 2101 | disp2 | N | +4.374% | -2.755% | +4.267% | not_over_5pct | component_count (21 samples), mass_in_body (21 samples), blind_mass_in_body (21 samples), whole not over 5%, body not over 5% |
| 2101 | disp2 | S | +8.903% | +2.721% | +8.968% | pass | component_count (21 samples), mass_in_body (21 samples), blind_mass_in_body (21 samples), body not over 5% |
| 2101 | disp2 | W | +9.928% | +1.105% | +10.623% | pass | component_count (21 samples), mass_in_body (21 samples), blind_mass_in_body (21 samples), body not over 5% |
| 2102 | core | N | -4.263% | +0.671% | -2.549% | not_over_5pct, not_over_zero_sensing, not_over_own_dark_projection | component_count (21 samples), mass_in_body (21 samples), blind_mass_in_body (21 samples), whole not over 5%, body not over 5% |
| 2102 | core | S | +0.173% | -0.650% | +0.916% | not_over_5pct | component_count (21 samples), mass_in_body (21 samples), blind_mass_in_body (21 samples), whole not over 5%, body not over 5% |
| 2102 | core | W | -1.790% | +1.154% | +1.130% | not_over_5pct, not_over_zero_sensing, not_over_own_dark_projection | component_count (21 samples), mass_in_body (21 samples), blind_mass_in_body (21 samples), whole not over 5%, body not over 5% |
| 2102 | edge | N | +3.801% | +1.346% | +3.516% | not_over_5pct, spread | component_count (21 samples), mass_in_body (21 samples), blind_mass_in_body (21 samples), whole not over 5%, body not over 5% |
| 2102 | edge | S | +2.115% | -1.297% | +1.976% | not_over_5pct, spread | component_count (21 samples), mass_in_body (21 samples), blind_mass_in_body (21 samples), whole not over 5%, body not over 5% |
| 2102 | edge | W | +11.835% | +0.202% | +13.618% | spread | component_count (21 samples), mass_in_body (21 samples), blind_mass_in_body (21 samples), body not over 5% |
| 2102 | disp0 | N | +7.753% | +0.825% | +7.998% | pass | component_count (21 samples), mass_in_body (21 samples), blind_mass_in_body (21 samples), body not over 5% |
| 2102 | disp0 | S | +6.724% | -0.793% | +6.347% | too_slow | component_count (21 samples), mass_in_body (21 samples), blind_mass_in_body (21 samples), body not over 5% |
| 2102 | disp0 | W | +14.397% | +0.931% | +14.637% | pass | component_count (21 samples), mass_in_body (21 samples), blind_mass_in_body (21 samples), body not over 5% |
| 2102 | disp1 | N | +10.364% | +1.700% | +10.326% | pass | component_count (21 samples), mass_in_body (21 samples), blind_mass_in_body (21 samples), body not over 5% |
| 2102 | disp1 | S | +5.955% | -1.661% | +6.476% | pass | component_count (21 samples), mass_in_body (21 samples), blind_mass_in_body (21 samples), body not over 5% |
| 2102 | disp1 | W | +14.691% | +0.556% | +14.862% | pass | component_count (21 samples), mass_in_body (21 samples), blind_mass_in_body (21 samples), body not over 5% |
| 2102 | disp2 | N | +8.674% | +1.755% | +7.127% | pass | component_count (21 samples), mass_in_body (21 samples), blind_mass_in_body (21 samples), body not over 5% |
| 2102 | disp2 | S | +5.643% | -1.698% | +6.937% | pass | component_count (21 samples), mass_in_body (21 samples), blind_mass_in_body (21 samples), body not over 5% |
| 2102 | disp2 | W | +14.754% | +1.185% | +13.330% | pass | component_count (21 samples), mass_in_body (21 samples), blind_mass_in_body (21 samples), body not over 5% |
| 2103 | core | N | -6.053% | -1.226% | +1.477% | not_over_5pct, not_over_zero_sensing, not_over_own_dark_projection | component_count (21 samples), mass_in_body (21 samples), blind_mass_in_body (21 samples), whole not over 5%, body not over 5% |
| 2103 | core | S | -0.799% | +1.039% | -1.999% | not_over_5pct, not_over_own_dark_projection | component_count (21 samples), mass_in_body (21 samples), blind_mass_in_body (21 samples), whole not over 5%, body not over 5% |
| 2103 | core | W | -2.536% | +1.291% | -1.524% | not_over_5pct, not_over_zero_sensing, not_over_own_dark_projection | component_count (21 samples), mass_in_body (21 samples), blind_mass_in_body (21 samples), whole not over 5%, body not over 5% |
| 2103 | edge | N | +11.435% | +3.762% | +11.591% | spread | component_count (21 samples), mass_in_body (21 samples), blind_mass_in_body (21 samples), body not over 5% |
| 2103 | edge | S | +0.124% | -4.418% | +2.928% | not_over_5pct, spread | component_count (21 samples), mass_in_body (21 samples), blind_mass_in_body (21 samples), whole not over 5%, body not over 5% |
| 2103 | edge | W | -1.470% | -4.147% | +2.472% | not_over_5pct, spread | component_count (21 samples), mass_in_body (21 samples), blind_mass_in_body (21 samples), whole not over 5%, body not over 5% |
| 2103 | disp0 | N | +9.429% | +1.106% | +9.361% | pass | component_count (21 samples), mass_in_body (21 samples), blind_mass_in_body (21 samples), body not over 5% |
| 2103 | disp0 | S | +5.194% | -1.075% | +5.297% | pass | component_count (21 samples), mass_in_body (21 samples), blind_mass_in_body (21 samples), body not over 5% |
| 2103 | disp0 | W | +1.701% | -2.429% | +2.044% | not_over_5pct | component_count (21 samples), mass_in_body (21 samples), blind_mass_in_body (21 samples), whole not over 5%, body not over 5% |
| 2103 | disp1 | N | +8.631% | +1.126% | +8.887% | pass | component_count (21 samples), mass_in_body (21 samples), blind_mass_in_body (21 samples), body not over 5% |
| 2103 | disp1 | S | +4.887% | -1.076% | +4.734% | not_over_5pct | component_count (21 samples), mass_in_body (21 samples), blind_mass_in_body (21 samples), whole not over 5%, body not over 5% |
| 2103 | disp1 | W | +5.739% | -1.348% | +4.576% | pass | component_count (21 samples), mass_in_body (21 samples), blind_mass_in_body (21 samples), whole not over 5%, body not over 5% |
| 2103 | disp2 | N | +11.129% | +1.139% | +11.685% | pass | component_count (21 samples), mass_in_body (21 samples), blind_mass_in_body (21 samples), body not over 5% |
| 2103 | disp2 | S | +2.591% | -1.186% | +2.441% | not_over_5pct | component_count (21 samples), mass_in_body (21 samples), blind_mass_in_body (21 samples), whole not over 5%, body not over 5% |
| 2103 | disp2 | W | +4.263% | -2.254% | +4.355% | not_over_5pct | component_count (21 samples), mass_in_body (21 samples), blind_mass_in_body (21 samples), whole not over 5%, body not over 5% |
| 2104 | core | N | +7.966% | +1.288% | +7.302% | too_slow | component_count (21 samples), blind_mass_in_body (21 samples), mass_in_body (18 samples), body not over 5% |
| 2104 | core | S | +5.056% | -2.494% | +9.699% | pass | component_count (18 samples), blind_mass_in_body (21 samples), mass_in_body (19 samples), body not over 5% |
| 2104 | core | W | +9.011% | +9.449% | +10.075% | not_over_zero_sensing, not_over_own_dark_projection, too_slow | component_count (18 samples), blind_mass_in_body (21 samples), mass_in_body (18 samples), body not over 5% |
| 2104 | edge | N | -2.913% | -6.529% | +4.051% | not_over_5pct, spread | component_count (21 samples), mass_in_body (16 samples), blind_mass_in_body (16 samples), whole not over 5%, body not over 5% |
| 2104 | edge | S | +11.040% | +5.126% | +11.543% | spread | component_count (21 samples), mass_in_body (15 samples), blind_mass_in_body (14 samples), body not over 5% |
| 2104 | edge | W | +12.748% | +10.950% | +12.764% | spread | component_count (21 samples), mass_in_body (14 samples), blind_mass_in_body (14 samples), body not over 5% |
| 2104 | disp0 | N | +10.045% | -3.457% | +11.030% | spread | component_count (20 samples), blind_mass_in_body (14 samples), mass_in_body (12 samples), body not over 5% |
| 2104 | disp0 | S | +24.131% | +2.088% | +23.522% | pass | component_count (20 samples), blind_mass_in_body (14 samples), mass_in_body (10 samples), body not over 5% |
| 2104 | disp0 | W | +19.821% | +10.648% | +19.468% | spread | component_count (19 samples), blind_mass_in_body (15 samples), mass_in_body (12 samples), body not over 5% |
| 2104 | disp1 | N | +12.906% | -2.698% | +13.922% | spread | component_count (19 samples), mass_in_body (14 samples), blind_mass_in_body (14 samples), body not over 5% |
| 2104 | disp1 | S | +20.944% | +1.280% | +21.408% | pass | component_count (21 samples), blind_mass_in_body (15 samples), mass_in_body (11 samples), body not over 5% |
| 2104 | disp1 | W | +20.275% | +10.720% | +20.289% | pass | component_count (19 samples), blind_mass_in_body (16 samples), mass_in_body (8 samples), body not over 5% |
| 2104 | disp2 | N | +9.556% | -2.737% | +10.604% | spread | component_count (21 samples), blind_mass_in_body (13 samples), mass_in_body (11 samples), body not over 5% |
| 2104 | disp2 | S | +23.040% | +1.555% | +23.286% | pass | component_count (20 samples), blind_mass_in_body (11 samples), mass_in_body (9 samples), body not over 5% |
| 2104 | disp2 | W | +18.948% | +9.867% | +19.406% | pass | component_count (21 samples), blind_mass_in_body (12 samples), mass_in_body (10 samples), body not over 5% |
| 2105 | core | N | +4.567% | -0.712% | +6.451% | not_over_5pct, too_slow | component_count (10 samples), mass_in_body (21 samples), blind_mass_in_body (21 samples), body not over 5% |
| 2105 | core | S | +6.862% | +0.633% | +7.078% | too_slow | component_count (12 samples), mass_in_body (21 samples), blind_mass_in_body (21 samples), body not over 5% |
| 2105 | core | W | +8.103% | -2.653% | +9.696% | too_slow | component_count (10 samples), mass_in_body (21 samples), blind_mass_in_body (21 samples), body not over 5% |
| 2105 | edge | N | -6.150% | +2.150% | +2.472% | not_over_5pct, not_over_zero_sensing, not_over_own_dark_projection, spread | component_count (21 samples), mass_in_body (12 samples), blind_mass_in_body (11 samples), whole not over 5%, body not over 5% |
| 2105 | edge | S | -7.359% | -2.099% | +0.611% | not_over_5pct, not_over_zero_sensing, not_over_own_dark_projection, spread | component_count (21 samples), mass_in_body (13 samples), blind_mass_in_body (12 samples), whole not over 5%, body not over 5% |
| 2105 | edge | W | +8.522% | -2.000% | +10.214% | spread | component_count (21 samples), mass_in_body (12 samples), blind_mass_in_body (11 samples), body not over 5% |
| 2105 | disp0 | N | +13.595% | +0.015% | +15.460% | pass | component_count (19 samples), mass_in_body (14 samples), blind_mass_in_body (21 samples), body not over 5% |
| 2105 | disp0 | S | +23.531% | -0.044% | +23.614% | pass | component_count (19 samples), mass_in_body (18 samples), blind_mass_in_body (21 samples), body not over 5% |
| 2105 | disp0 | W | +17.240% | -2.432% | +18.368% | pass | component_count (19 samples), mass_in_body (16 samples), blind_mass_in_body (21 samples), body not over 5% |
| 2105 | disp1 | N | +16.232% | +0.129% | +17.841% | pass | component_count (21 samples), mass_in_body (16 samples), blind_mass_in_body (21 samples), body not over 5% |
| 2105 | disp1 | S | +17.103% | -0.149% | +17.210% | pass | component_count (20 samples), mass_in_body (21 samples), blind_mass_in_body (21 samples), body not over 5% |
| 2105 | disp1 | W | +17.406% | -2.392% | +18.353% | pass | component_count (20 samples), mass_in_body (20 samples), blind_mass_in_body (21 samples), body not over 5% |
| 2105 | disp2 | N | +19.249% | +0.246% | +20.029% | pass | component_count (19 samples), mass_in_body (20 samples), blind_mass_in_body (21 samples), body not over 5% |
| 2105 | disp2 | S | +20.304% | -0.268% | +20.168% | pass | component_count (20 samples), mass_in_body (21 samples), blind_mass_in_body (21 samples), body not over 5% |
| 2105 | disp2 | W | +18.974% | -2.299% | +19.609% | pass | component_count (19 samples), mass_in_body (17 samples), blind_mass_in_body (21 samples), body not over 5% |
| 2106 | core | N | +2.838% | +0.189% | +4.762% | not_over_5pct | component_count (21 samples), mass_in_body (21 samples), blind_mass_in_body (21 samples), whole not over 5%, body not over 5% |
| 2106 | core | S | -6.449% | -0.325% | -3.556% | not_over_5pct, not_over_zero_sensing, not_over_own_dark_projection | component_count (21 samples), mass_in_body (21 samples), blind_mass_in_body (21 samples), whole not over 5%, body not over 5% |
| 2106 | core | W | -4.340% | -1.555% | +4.226% | not_over_5pct, not_over_zero_sensing, not_over_own_dark_projection | component_count (21 samples), mass_in_body (21 samples), blind_mass_in_body (21 samples), whole not over 5%, body not over 5% |
| 2106 | edge | N | +9.280% | +3.596% | +6.303% | spread | component_count (21 samples), mass_in_body (21 samples), blind_mass_in_body (21 samples), body not over 5% |
| 2106 | edge | S | +0.050% | -4.058% | +4.507% | not_over_5pct, spread | component_count (21 samples), mass_in_body (21 samples), blind_mass_in_body (21 samples), whole not over 5%, body not over 5% |
| 2106 | edge | W | +13.082% | +6.333% | +11.352% | spread | component_count (21 samples), mass_in_body (21 samples), blind_mass_in_body (21 samples), body not over 5% |
| 2106 | disp0 | N | +7.147% | +2.096% | +7.074% | pass | component_count (21 samples), mass_in_body (21 samples), blind_mass_in_body (21 samples), body not over 5% |
| 2106 | disp0 | S | +3.472% | -2.107% | +3.236% | not_over_5pct | component_count (21 samples), mass_in_body (21 samples), blind_mass_in_body (21 samples), whole not over 5%, body not over 5% |
| 2106 | disp0 | W | +9.576% | +1.774% | +10.888% | pass | component_count (21 samples), mass_in_body (21 samples), blind_mass_in_body (21 samples), body not over 5% |
| 2106 | disp1 | N | +10.587% | +2.982% | +9.934% | pass | component_count (21 samples), mass_in_body (21 samples), blind_mass_in_body (21 samples), body not over 5% |
| 2106 | disp1 | S | +2.842% | -3.003% | +3.392% | not_over_5pct | component_count (21 samples), mass_in_body (21 samples), blind_mass_in_body (21 samples), whole not over 5%, body not over 5% |
| 2106 | disp1 | W | +14.237% | +2.581% | +14.209% | pass | component_count (21 samples), mass_in_body (21 samples), blind_mass_in_body (21 samples), body not over 5% |
| 2106 | disp2 | N | +7.479% | +2.487% | +6.936% | pass | component_count (21 samples), mass_in_body (21 samples), blind_mass_in_body (21 samples), body not over 5% |
| 2106 | disp2 | S | +4.182% | -2.598% | +4.811% | not_over_5pct | component_count (21 samples), mass_in_body (21 samples), blind_mass_in_body (21 samples), whole not over 5%, body not over 5% |
| 2106 | disp2 | W | +12.387% | +2.960% | +11.735% | pass | component_count (21 samples), mass_in_body (21 samples), blind_mass_in_body (21 samples), body not over 5% |
| 2107 | core | N | -8.184% | -6.331% | +4.942% | not_over_5pct, not_over_zero_sensing, not_over_own_dark_projection | component_count (21 samples), blind_mass_in_body (21 samples), mass_in_body (20 samples), whole not over 5%, body not over 5% |
| 2107 | core | S | -4.962% | +7.058% | +1.508% | not_over_5pct, not_over_zero_sensing, not_over_own_dark_projection | component_count (21 samples), blind_mass_in_body (21 samples), mass_in_body (20 samples), whole not over 5%, body not over 5% |
| 2107 | core | W | -9.256% | -2.133% | +2.848% | not_over_5pct, not_over_zero_sensing, not_over_own_dark_projection | component_count (21 samples), blind_mass_in_body (21 samples), mass_in_body (20 samples), whole not over 5%, body not over 5% |
| 2107 | edge | N | -3.226% | -0.312% | -1.597% | not_over_5pct, not_over_zero_sensing, not_over_own_dark_projection, spread | component_count (21 samples), mass_in_body (19 samples), blind_mass_in_body (18 samples), whole not over 5%, body not over 5% |
| 2107 | edge | S | +7.267% | +0.326% | +12.984% | spread | component_count (21 samples), mass_in_body (17 samples), blind_mass_in_body (17 samples), body not over 5% |
| 2107 | edge | W | +0.680% | -0.335% | +3.729% | not_over_5pct, spread | component_count (21 samples), mass_in_body (20 samples), blind_mass_in_body (18 samples), whole not over 5%, body not over 5% |
| 2107 | disp0 | N | +9.570% | -0.358% | +8.619% | pass | component_count (21 samples), mass_in_body (18 samples), blind_mass_in_body (19 samples), body not over 5% |
| 2107 | disp0 | S | +9.654% | +0.338% | +10.857% | pass | component_count (21 samples), mass_in_body (19 samples), blind_mass_in_body (20 samples), body not over 5% |
| 2107 | disp0 | W | +3.217% | -1.647% | +5.065% | not_over_5pct | component_count (21 samples), blind_mass_in_body (20 samples), mass_in_body (19 samples), body not over 5% |
| 2107 | disp1 | N | +13.479% | +0.131% | +12.132% | pass | component_count (21 samples), mass_in_body (19 samples), blind_mass_in_body (20 samples), body not over 5% |
| 2107 | disp1 | S | +6.666% | -0.136% | +7.840% | pass | component_count (21 samples), mass_in_body (20 samples), blind_mass_in_body (20 samples), body not over 5% |
| 2107 | disp1 | W | +5.548% | -1.297% | +6.840% | pass | component_count (21 samples), mass_in_body (20 samples), blind_mass_in_body (20 samples), body not over 5% |
| 2107 | disp2 | N | +9.613% | -1.414% | +9.522% | pass | component_count (21 samples), mass_in_body (20 samples), blind_mass_in_body (20 samples), body not over 5% |
| 2107 | disp2 | S | +10.403% | +1.468% | +10.399% | pass | component_count (21 samples), mass_in_body (20 samples), blind_mass_in_body (20 samples), body not over 5% |
| 2107 | disp2 | W | +3.338% | -1.350% | +4.143% | not_over_5pct, spread | component_count (21 samples), mass_in_body (20 samples), blind_mass_in_body (20 samples), whole not over 5%, body not over 5% |
| 2108 | core | N | -4.832% | +1.725% | -1.182% | not_over_5pct, not_over_zero_sensing, not_over_own_dark_projection | component_count (20 samples), mass_in_body (20 samples), blind_mass_in_body (20 samples), whole not over 5%, body not over 5% |
| 2108 | core | S | -8.327% | -1.739% | -5.203% | not_over_5pct, not_over_zero_sensing, not_over_own_dark_projection | component_count (20 samples), mass_in_body (20 samples), blind_mass_in_body (20 samples), whole not over 5%, body not over 5% |
| 2108 | core | W | -5.359% | +1.224% | -3.784% | not_over_5pct, not_over_zero_sensing, not_over_own_dark_projection | component_count (19 samples), mass_in_body (19 samples), blind_mass_in_body (19 samples), whole not over 5%, body not over 5% |
| 2108 | edge | N | +3.250% | -0.094% | +6.598% | not_over_5pct, spread | component_count (20 samples), mass_in_body (20 samples), blind_mass_in_body (20 samples), body not over 5% |
| 2108 | edge | S | +9.591% | -0.003% | +8.412% | spread | component_count (20 samples), mass_in_body (20 samples), blind_mass_in_body (20 samples), body not over 5% |
| 2108 | edge | W | +5.236% | -2.070% | +9.202% | spread | component_count (20 samples), mass_in_body (20 samples), blind_mass_in_body (20 samples), body not over 5% |
| 2108 | disp0 | N | +7.498% | +1.510% | +6.714% | pass | component_count (20 samples), mass_in_body (20 samples), blind_mass_in_body (20 samples), body not over 5% |
| 2108 | disp0 | S | +2.219% | -1.492% | +2.827% | not_over_5pct | component_count (20 samples), mass_in_body (20 samples), blind_mass_in_body (20 samples), whole not over 5%, body not over 5% |
| 2108 | disp0 | W | +6.703% | -0.780% | +7.155% | pass | component_count (20 samples), mass_in_body (20 samples), blind_mass_in_body (20 samples), body not over 5% |
| 2108 | disp1 | N | +6.735% | +0.687% | +6.886% | pass | component_count (20 samples), mass_in_body (20 samples), blind_mass_in_body (20 samples), body not over 5% |
| 2108 | disp1 | S | +5.027% | -0.691% | +5.057% | pass | component_count (20 samples), mass_in_body (20 samples), blind_mass_in_body (20 samples), body not over 5% |
| 2108 | disp1 | W | +7.220% | -0.077% | +6.575% | pass | component_count (20 samples), mass_in_body (20 samples), blind_mass_in_body (20 samples), body not over 5% |
| 2108 | disp2 | N | +7.449% | +0.937% | +7.171% | pass | component_count (20 samples), mass_in_body (20 samples), blind_mass_in_body (20 samples), body not over 5% |
| 2108 | disp2 | S | +4.515% | -0.915% | +4.827% | not_over_5pct | component_count (20 samples), mass_in_body (20 samples), blind_mass_in_body (20 samples), whole not over 5%, body not over 5% |
| 2108 | disp2 | W | +6.985% | -0.207% | +7.092% | pass | component_count (20 samples), mass_in_body (19 samples), blind_mass_in_body (19 samples), body not over 5% |
| 2109 | core | N | +12.544% | +0.541% | +14.666% | pass | mass_in_body (21 samples), blind_mass_in_body (21 samples), component_count (4 samples), body not over 5% |
| 2109 | core | S | +9.407% | -0.663% | +12.636% | too_slow | mass_in_body (21 samples), blind_mass_in_body (21 samples), component_count (7 samples), body not over 5% |
| 2109 | core | W | +12.396% | +3.955% | +14.694% | pass | mass_in_body (21 samples), blind_mass_in_body (21 samples), component_count (7 samples), body not over 5% |
| 2109 | edge | N | +29.917% | -3.230% | +30.318% | spread | mass_in_body (6 samples), blind_mass_in_body (21 samples), component_count (19 samples), body not over 5% |
| 2109 | edge | S | +19.684% | +3.317% | +21.327% | spread | mass_in_body (8 samples), blind_mass_in_body (21 samples), component_count (19 samples), body not over 5% |
| 2109 | edge | W | +21.247% | +3.158% | +22.897% | spread | mass_in_body (11 samples), blind_mass_in_body (21 samples), component_count (19 samples), body not over 5% |
| 2109 | disp0 | N | +20.502% | -1.136% | +21.411% | pass | mass_in_body (16 samples), blind_mass_in_body (21 samples), component_count (17 samples), body not over 5% |
| 2109 | disp0 | S | +19.796% | +1.105% | +21.496% | pass | mass_in_body (16 samples), blind_mass_in_body (21 samples), component_count (16 samples), body not over 5% |
| 2109 | disp0 | W | +24.874% | +4.235% | +25.419% | pass | mass_in_body (21 samples), blind_mass_in_body (21 samples), component_count (13 samples), body not over 5% |
| 2109 | disp1 | N | +12.844% | -2.139% | +13.897% | pass | mass_in_body (21 samples), blind_mass_in_body (21 samples), component_count (16 samples), body not over 5% |
| 2109 | disp1 | S | +24.975% | +2.124% | +26.282% | pass | mass_in_body (21 samples), blind_mass_in_body (21 samples), component_count (16 samples), body not over 5% |
| 2109 | disp1 | W | +18.181% | +3.159% | +19.213% | pass | mass_in_body (21 samples), blind_mass_in_body (21 samples), component_count (14 samples), body not over 5% |
| 2109 | disp2 | N | +18.212% | -0.812% | +18.836% | pass | mass_in_body (21 samples), blind_mass_in_body (21 samples), component_count (13 samples), body not over 5% |
| 2109 | disp2 | S | +18.188% | +0.785% | +19.894% | pass | mass_in_body (16 samples), blind_mass_in_body (21 samples), component_count (15 samples), body not over 5% |
| 2109 | disp2 | W | +15.651% | +2.476% | +17.012% | pass | mass_in_body (21 samples), blind_mass_in_body (21 samples), component_count (15 samples), body not over 5% |
| 2110 | core | N | -2.294% | -1.480% | -0.710% | not_over_5pct, not_over_zero_sensing, not_over_own_dark_projection | component_count (21 samples), mass_in_body (21 samples), blind_mass_in_body (21 samples), whole not over 5%, body not over 5% |
| 2110 | core | S | -2.170% | +1.000% | +2.254% | not_over_5pct, not_over_zero_sensing, not_over_own_dark_projection | component_count (21 samples), mass_in_body (21 samples), blind_mass_in_body (21 samples), whole not over 5%, body not over 5% |
| 2110 | core | W | +5.080% | +3.845% | +6.771% | pass | component_count (21 samples), mass_in_body (21 samples), blind_mass_in_body (21 samples), body not over 5% |
| 2110 | edge | N | +3.840% | -0.536% | +1.550% | not_over_5pct, spread | component_count (21 samples), mass_in_body (21 samples), blind_mass_in_body (21 samples), whole not over 5%, body not over 5% |
| 2110 | edge | S | +7.035% | +0.374% | +9.810% | spread | component_count (21 samples), mass_in_body (21 samples), blind_mass_in_body (21 samples), body not over 5% |
| 2110 | edge | W | +0.265% | -2.310% | +4.238% | not_over_5pct, not_over_zero_sensing, spread | component_count (21 samples), mass_in_body (21 samples), blind_mass_in_body (21 samples), whole not over 5%, body not over 5% |
| 2110 | disp0 | N | +3.565% | -0.023% | +2.386% | not_over_5pct | component_count (21 samples), mass_in_body (21 samples), blind_mass_in_body (21 samples), whole not over 5%, body not over 5% |
| 2110 | disp0 | S | +9.378% | +0.019% | +11.148% | pass | component_count (21 samples), mass_in_body (21 samples), blind_mass_in_body (21 samples), body not over 5% |
| 2110 | disp0 | W | +5.701% | +0.133% | +6.121% | pass | component_count (21 samples), mass_in_body (21 samples), blind_mass_in_body (21 samples), body not over 5% |
| 2110 | disp1 | N | +4.662% | -0.567% | +4.285% | not_over_5pct | component_count (21 samples), mass_in_body (21 samples), blind_mass_in_body (21 samples), whole not over 5%, body not over 5% |
| 2110 | disp1 | S | +9.636% | +0.598% | +10.091% | pass | component_count (21 samples), mass_in_body (21 samples), blind_mass_in_body (21 samples), body not over 5% |
| 2110 | disp1 | W | +4.287% | -0.379% | +5.300% | not_over_5pct | component_count (21 samples), mass_in_body (21 samples), blind_mass_in_body (21 samples), body not over 5% |
| 2110 | disp2 | N | +3.345% | -1.237% | +3.809% | not_over_5pct | component_count (21 samples), mass_in_body (21 samples), blind_mass_in_body (21 samples), whole not over 5%, body not over 5% |
| 2110 | disp2 | S | +9.973% | +1.199% | +9.698% | pass | component_count (21 samples), mass_in_body (21 samples), blind_mass_in_body (21 samples), body not over 5% |
| 2110 | disp2 | W | +9.482% | +1.547% | +7.959% | pass | component_count (21 samples), mass_in_body (21 samples), blind_mass_in_body (21 samples), body not over 5% |
| 2111 | core | N | +1.379% | +4.121% | +1.904% | not_over_5pct, not_over_own_dark_projection | component_count (21 samples), blind_mass_in_body (21 samples), mass_in_body (20 samples), whole not over 5%, body not over 5% |
| 2111 | core | S | -3.957% | -4.353% | +2.075% | not_over_5pct, not_over_zero_sensing | component_count (21 samples), blind_mass_in_body (21 samples), mass_in_body (20 samples), whole not over 5%, body not over 5% |
| 2111 | core | W | +4.652% | +4.838% | +4.440% | not_over_5pct, not_over_own_dark_projection | component_count (21 samples), blind_mass_in_body (21 samples), mass_in_body (20 samples), whole not over 5%, body not over 5% |
| 2111 | edge | N | +0.786% | -0.894% | +6.600% | not_over_5pct, not_over_zero_sensing, spread | component_count (21 samples), mass_in_body (19 samples), blind_mass_in_body (19 samples), body not over 5% |
| 2111 | edge | S | +10.725% | +0.978% | +7.472% | spread | component_count (21 samples), mass_in_body (19 samples), blind_mass_in_body (19 samples), body not over 5% |
| 2111 | edge | W | +5.073% | +0.580% | +9.891% | spread | component_count (21 samples), mass_in_body (19 samples), blind_mass_in_body (19 samples), body not over 5% |
| 2111 | disp0 | N | +5.791% | +0.963% | +6.618% | pass | component_count (21 samples), blind_mass_in_body (21 samples), mass_in_body (20 samples), body not over 5% |
| 2111 | disp0 | S | +13.352% | -1.034% | +13.054% | pass | component_count (21 samples), blind_mass_in_body (21 samples), mass_in_body (20 samples), body not over 5% |
| 2111 | disp0 | W | +10.093% | +2.190% | +10.446% | pass | component_count (21 samples), blind_mass_in_body (21 samples), mass_in_body (20 samples), body not over 5% |
| 2111 | disp1 | N | +7.453% | +1.486% | +7.068% | pass | component_count (21 samples), blind_mass_in_body (21 samples), mass_in_body (20 samples), body not over 5% |
| 2111 | disp1 | S | +11.977% | -1.582% | +12.654% | pass | component_count (21 samples), blind_mass_in_body (21 samples), mass_in_body (20 samples), body not over 5% |
| 2111 | disp1 | W | +10.943% | +2.383% | +10.735% | pass | component_count (21 samples), blind_mass_in_body (21 samples), mass_in_body (20 samples), body not over 5% |
| 2111 | disp2 | N | +9.102% | +1.479% | +8.893% | pass | component_count (21 samples), blind_mass_in_body (21 samples), mass_in_body (20 samples), body not over 5% |
| 2111 | disp2 | S | +10.801% | -1.586% | +11.628% | pass | component_count (21 samples), blind_mass_in_body (21 samples), mass_in_body (20 samples), body not over 5% |
| 2111 | disp2 | W | +8.982% | +2.161% | +8.827% | pass | component_count (21 samples), blind_mass_in_body (21 samples), mass_in_body (20 samples), body not over 5% |
| 2112 | core | N | +12.904% | +0.739% | +14.692% | pass | mass_in_body (21 samples), blind_mass_in_body (21 samples), component_count (6 samples), body not over 5% |
| 2112 | core | S | +9.045% | -0.753% | +10.950% | too_slow | mass_in_body (21 samples), blind_mass_in_body (21 samples), component_count (9 samples), body not over 5% |
| 2112 | core | W | +12.378% | +0.972% | +14.092% | too_slow | mass_in_body (21 samples), blind_mass_in_body (21 samples), component_count (7 samples), body not over 5% |
| 2112 | edge | N | +19.712% | -0.188% | +19.591% | spread | mass_in_body (10 samples), component_count (19 samples), blind_mass_in_body (6 samples), body not over 5% |
| 2112 | edge | S | +18.659% | +0.196% | +19.762% | spread | mass_in_body (10 samples), component_count (20 samples), blind_mass_in_body (8 samples), body not over 5% |
| 2112 | edge | W | +15.938% | +1.010% | +17.830% | spread | mass_in_body (8 samples), component_count (20 samples), blind_mass_in_body (7 samples), body not over 5% |
| 2112 | disp0 | N | +16.843% | -0.547% | +18.126% | pass | mass_in_body (12 samples), blind_mass_in_body (21 samples), component_count (19 samples), body not over 5% |
| 2112 | disp0 | S | +25.526% | +0.548% | +25.994% | pass | mass_in_body (12 samples), blind_mass_in_body (21 samples), component_count (17 samples), body not over 5% |
| 2112 | disp0 | W | +19.901% | +1.017% | +20.398% | pass | mass_in_body (13 samples), blind_mass_in_body (21 samples), component_count (17 samples), body not over 5% |
| 2112 | disp1 | N | +16.941% | -0.241% | +17.830% | pass | mass_in_body (21 samples), blind_mass_in_body (21 samples), component_count (18 samples), body not over 5% |
| 2112 | disp1 | S | +21.777% | +0.245% | +22.249% | pass | mass_in_body (17 samples), blind_mass_in_body (21 samples), component_count (17 samples), body not over 5% |
| 2112 | disp1 | W | +21.326% | +1.535% | +21.396% | pass | mass_in_body (20 samples), blind_mass_in_body (21 samples), component_count (20 samples), body not over 5% |
| 2112 | disp2 | N | +19.521% | +0.607% | +19.742% | pass | mass_in_body (21 samples), blind_mass_in_body (21 samples), component_count (11 samples), body not over 5% |
| 2112 | disp2 | S | +18.887% | -0.624% | +20.235% | pass | mass_in_body (17 samples), blind_mass_in_body (21 samples), component_count (16 samples), body not over 5% |
| 2112 | disp2 | W | +15.142% | +0.342% | +16.015% | pass | mass_in_body (21 samples), blind_mass_in_body (21 samples), component_count (13 samples), body not over 5% |
