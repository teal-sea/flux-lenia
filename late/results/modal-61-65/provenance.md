# What was checked

The [protocol](../../../docs/OSCILLIS-LATE.md), [metrics](../../METRICS.md), [start pins](../../starts.json) and [late inputs](../../inputs.json) were frozen before measurement. The five starts are the arrays from `density/results/modal-61-65/records/{seed}/initial.npz` at `2d31b5413c8f0ad16f8a0cef00dd5a065cbbe436`. The same files are in the fixed archive, and the offline commands compare them byte for byte. Each state digest covers the A, G and F arrays concatenated in C order as little-endian binary64. The file hash also covers the NPZ container. Matching starts is not the same as reproducing a later trajectory, and the report shows that the trajectories did not repeat.

The late inputs are the `live_end` vectors from the earlier study's `check.json` at `4510bd663b09f96ca7a9f1481c48c5f5ad86fa5c` (file SHA-256 `749606f7bd573bd820e8e60f590951fdbe6f17a8a5584d601a1d1e83641959bc`, which the current fixed archive still matches). The input file SHA-256 is `8e86539c6fe74df8dd8a49025c767601af8a5e3af1d6b6041e8b0bd832e0a85b`. [check.json](check.json) records `late_start` and `late_end` bit-identical to those inputs and `fixed_end` bit-identical to each world's initial reading.

## Run record

One call ran on one NVIDIA A100-SXM4-80GB with JAX 0.11.1 in float64. The app's lifetime was 669 seconds. [check.json](check.json) contains the backend, timings, probe digests, device-read start digests and the 32-channel readings. Probes 902 to 906 began paired and ended in pairwise distinct states under the three conditions. They are configuration checks, not study observations. The largest relative drift in total body plus food mass was about `1.1e-14`.

The original return verifier (SHA-256 `376a49801d97bbe7b532ce5e6b244f58a44996e987a69d0a55d5699daf9da061`) checked 34 files, 21 sources (the 20 sources of the fixed study with the late variant in place, plus the inputs file), 20 distinct states, 183 progress events and 5 signal sets. It also checked starts, pairing, probes, device, deadlines, completion, finite values, mass drift, endpoint readings and agreement of the two scores, and accepted all 15 trajectories.

Shutdown: immediately after the controller reported success, the shutdown check refused, because it observed the app stopped with one task and zero containers. A fresh read of that same app confirmed it stopped, with no tasks and no containers. The unchanged offline checks then passed with that refreshed observation. The simulation was not retried and no record was changed. The [return record](verification/return.json) omits only the private app, call and two internal revision identifiers.

## Trust boundary

The offline commands in the [report](README.md) verify checksums, compare the start files and regenerate both scores, the historical comparison and the chart from the saved records. They show that the saved data support the reported numbers. They cannot show that the records came from the described GPU run. The device, timing, probes, app lifetime, verifier result and shutdown observations are evidence from the original execution and must be taken on trust. The private launcher, simulator variant, execution logs and provider identifiers are not part of this offline package.
