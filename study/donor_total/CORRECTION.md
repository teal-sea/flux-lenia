# Correction: the hypothetical comparison gives four passes, not five

**What was measured stays the same: five pairs passed and one failed.** The error is in a separate calculation that asks what would happen if the change seen with the donor's values carried over unchanged to the recipient's values. That assumption was not used for scoring.

This note supersedes the sentence “would leave five of the six passing, two of them by only 0.000004 to 0.000006 pp” in “Starting room matters too” ([original report](REPORT.md), lines 76 to 78, commit `48c50ee56de6bc0065706f261a2a83dd6c9cc90b`, SHA-256 `cd76bbb5a9e5257c8e8f2549016c45ceba9cc5b877e0157ee53539837269a4c3`). The report has been preserved as scored. No table, measurement or decision changed.

## Why the counts differ

The first letter names the profile of food values and the second names their sum: O means the recipient's own, D the donor's. For each pass condition separately, the hypothetical margin is `OO - (DO - DD)`. The real experiment measured `OD` instead. Five hypothetical pairs clear the comparison against the average shifted cue alone. **Four** clear all five conditions.

These are signed distances from the cutoffs, in percentage points of edible food present. A positive entry is on the passing side. Only the last column uses the measured OD result.

| Recipient ← donor | Hypothetical vs shifts | Hypothetical vs mean | Smallest hypothetical margin | Limiting condition | Hypothetical | Measured OD |
| --- | ---: | ---: | ---: | --- | --- | --- |
| 51 ← 53 | +0.000006114 | +0.000025188 | +0.000006114 | aligned over shifts | pass | pass |
| 52 ← 55 | -0.000000134 | -0.000016032 | -0.000016032 | aligned over mean | fail | pass |
| 54 ← 55 | +0.000004149 | -0.000014752 | -0.000014752 | aligned over mean | fail | fail |
| 57 ← 56 | +0.000200086 | +0.000125643 | +0.000033777 | aligned against real | pass | pass |
| 58 ← 56 | +0.000211526 | +0.000097019 | +0.000097019 | aligned over mean | pass | pass |
| 60 ← 56 | +0.000357431 | +0.000283279 | +0.000174151 | shift ceiling vs mean | pass | pass |

In the hypothetical, 52 ← 55 falls short against both the shifts and the mean signal. **54 ← 55 clears the shifts but misses the mean signal.** In the actual data, 52 ← 55 clears the mean-signal requirement by 0.000001673 percentage points, and 54 ← 55 misses both comparisons. The small positive margin survives both exact arithmetic on the recorded fractions and an independent reconstruction of meals from the saved arrival densities.

## Reproduce the correction

From the repository or results archive root, use Python 3.13 or 3.14:

```sh
python3 -B study/donor_total/verification/correct-starting-room.py
```

Compare the output with [correction.json](verification/correction.json). The [calculation](verification/correct-starting-room.py) reads the four raw files, treats each stored binary64 meal fraction as an exact rational, and uses the exact decimal floor `p = 0.000001` in fractions. Let H be aligned, S the average of four shifts, M the spatial mean signal, B blind and T the real map. The ordered margins are `H-S-p`, `H-M-p`, `H-B-p`, `H-T+p` and `p-S+M`. The first three must be strictly positive; the last two may be zero. Decisions precede display rounding. The [review](verification/REVIEW.md) independently identified the discrepancy.

**A second reading note:** the reversal versus pulse pattern for packing and overlap in the six pairs is exploratory. It was first noticed after the previous analysis; the donor-profile observations are reused, not a replication. See the [result guide](README.md) for what the study tests.
