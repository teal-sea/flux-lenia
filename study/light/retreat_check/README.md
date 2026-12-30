# Mirrored-light descriptive readout

After the frozen primary scorer accepts a **screen** archive, run from the repository root:

```sh
python -EsB -m study.light.retreat_check.readout --input SCREEN --score SCORED/score.json --out NEW_DIR
```

This writes `readout.json` and `summary.txt` to a new directory outside the archive. It does not
write to the inputs. Exit 2 means the readout rejected its inputs or could not write the report.
The JSON links the manifest, completion receipt, payload, primary score, and reader bytes by
SHA-256. It contains no local paths or timestamps. No simulation, JAX, or scorer import is needed.

## What the numbers mean

- **First half:** signed travel is south-positive. The world-frame away sign is positive for
  `pN` and negative for `pS`. Compare that to a separate away contrast that subtracts the
  same start's dark trajectory. Both dark-relative contrasts can favor away without both
  bodies actually moving away.
- **After the switch:** compare `reverse` and the released `full` twin over the same second
  half. The new away sign is the opposite of the first. The report shows raw travel for both
  halves, post-switch world-frame away, and the extra away change relative to release, with
  whole and origin-band changes. **Literal reversal** means opposite, nonzero net travel
  signs in the two halves of one path. It is listed per lamp and jointly, including the
  released twins. The primary countersteer flag is separate: its registered rule can pass
  without both lamps showing literal reversal. Neither sign test describes instantaneous velocity.
- **Weak response versus class separation:** `R` is the mean of the two mirrored dark-relative
  away contrasts. Read `R` at 400, 1000 and 2000 for full light, uniformly dim light, and the
  marked-only (`immutable`) arm. Compare whole, marked and unmarked responses, the marked
  minus unmarked gap, and its paired `immutable` minus `dim` difference. A marked/unmarked
  gap can help distinguish differential material motion from a uniform decrease in response.
  It is not by itself proof of a slip mechanism or rigid-body motion.
- **Directional sector:** `pN` is at y=26 and `pS` at y=102 on the 128-cell torus. The relevant
  shortest-direction signs agree in the open interval `(38, 90)`, bounded by the two lamp
  antipodes. We derive absolute whole and unmarked y from the saved complex y moments at
  every sample of every path, not from travel, relative center displacement, or quantized
  frames. Defined angles outside the interval count as violations, including its endpoints.
  The existing low-moment threshold is 0.2; low but nonzero moments still have a reported
  angle, while zero moments are reported separately as undefined. The sector is not a veto.

## Denominators and scope

All descriptive statistics include all 12 starts, even failures. Matched subsets require
full-run frozen health in dark and both lamps for each named arm. First-half comparisons
use `full`; switch comparisons require `full` and `reverse`; each `R` series has both its
own matched set and a common matched set for `full`, `dim` and `immutable`. The paired
`immutable` minus `dim` contrast uses the two-arm matched set. `n` is the group size;
`of_planned` is 12. Positive, zero, and negative counts use strict signs; empty-group medians
are null. Dark failures and attrition by path are reported separately, including first body
failure and geometry status in the per-start records. An arm or sample is not a new replicate.

The reader checks the frozen roster and receipt and hashes the frame bytes, but does not
reverify frame contents, follow-on state digests, or the physical truth of saved travel and
moments. It rejects smoke and records carrying the runner's synthetic/smoke markers. Hashes
link bytes, not independent evidence of origin. The primary score does not carry an archive
digest, so the link to it is via roster, the compared values, and hashes of both inputs in
this report. Score comparisons cover the material contrasts and raw material values, switch
contrasts, health, and the published countersteer component and count consistency. Other
published score fields are not authenticated or regraded. Numeric crosschecks allow only
floating-point reduction error (`abs_tol=2e-12`, `rel_tol=1e-13`), not a new decision margin.

Uses NumPy and the frozen `retreat.common` roster, manifest, and lamp schedule/digest helpers;
`intact.common.split_start` and `retreat.common.origin_bands` to recover each initial class/band
mass; and the existing `intact.common.body_report` for body health. The weighted travel,
contrasts, absolute center angles, and literal reversals are reconstructed from the records.
This is a descriptive replay of the same experiment, not an independent replication.

To run the small synthetic tests without running any experiment:

```sh
python -EsB -m unittest study.light.retreat_check.test_readout -v
```
