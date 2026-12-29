# Evidence for the one-step body-mirror experiment

This directory was added after the original [report](../REPORT.md). It documents one recorded measurement, not a second run of the transport engine. See the [reading guide](../README.md) for interpretation.

## Recheck without running a simulation

From the repository or extracted study root, with the Python standard library:

```sh
python3 -B study/body_mirror/score.py --check
python3 -B study/body_mirror/score.py --tables
```

The first command validates the records and density plane hashes, then reproduces `score.json` byte for byte. It does **not** recompute a meal from the density. The second prints the generated tables. All 198 generated table lines, including repeated headers, occur in the original report. The report also contains hand-written text and table lines.

For independent meal reconstruction use the [checker instructions](../independent/README.md). That check requires the full Git inputs and history, not just a ZIP of the study files. Run it from a clean checkout with a new output file outside it. A valid record and a failed primary claim are compatible. No new arrival or engine call is needed.

## What the files establish

- [First stream](first-stream.jsonl): 510 ordered rows flushed at capture. Each parsed object equals the corresponding raw row. The [four control records](first-stream.controls.jsonl) match the two native comparisons, the 51 X controls and the completion record. These are copies from that capture, not independent samples.
- [Independent score](independent-score.json): computed on the integrated tree at `b4b87f581485da10b1541f85e5f18e84880e4c34`, before adding this directory. The checker reads the archived inputs and Git evidence, reconstructs the raw cues, and computes each meal from the stored unrounded total density and the original food. All 510 fractions agreed to within 2.61e-18. The reconstructed meals yield the same decisions. The 90 previously known native values matched exactly; this is calibration, not fresh validation.
- [Comparison](comparison.json): all 2,400 shared per-seed numbers and 380 count or decision checks matched. Per-seed conditions, the best shift minus the average and the west/average distinction were checked against raw rows for both cue families in all 30 states. The reader counts are descriptive, not new success criteria. Numeric differences are fractions unless marked `pp` (percentage points).
- [Runner tests](runner-tests.txt) at `32909085`: 33 passed. The runner was unchanged at integration. [Record tests](records-tests.txt) and [history tests](history-tests.txt) on the integrated checker: 39 and 17 passed respectively. Synthetic and temporary-repository tests are separate from the real measurement.

The linear transport identity connects each saved density to its frozen forecast. The largest discrepancy was 3.45e-18 or less; the closest pair of forecasts within one state differed by more than 2.40e-12, against a 1e-12 check. A simple swap of two complete outcomes within a state after freezing would fail on this panel. That does not prove that the correct signal drove motion: the checker compares feature and displacement digests, not independently produced movement. A consistent error before freezing could survive.

## Chronology and review limits

| Local commit | Contents |
| --- | --- |
| `5c11ae96` | Design, source and tests |
| `75ca3878` | Forecasts only |
| `b7d27635` | Unscored measurements and 30 density stacks |
| `32909085` | Score and original report |
| `23114df6` | Independent checker on a separate branch, written before its author examined the new runner or results |
| `8f5420b7` | Checker reporting correction after comparison |
| `b4b87f58` | Checker integrated with the unchanged runner |

This is local Git order, not a public pre-run timestamp or proof that no unrecorded work occurred. The checker was developed separately after capture, not frozen before capture.

In the first checker version the west contrast overwrote the four-shift average contrast in one output table. The decision, its components, packing/overlap and forecast used separate calculations and did not change. The correction was **not blind**. The [same regression test](west-regression.txt) fails on the first implementation and passes at integration (temporary checkout path shortened). The runner encountered the analogous naming problem in synthetic testing and fixed it before the protocol commit. In the final independent JSON, `levels.W` and `A0_minus_W` refer to the **four-shift average**; `A0_minus_shift_W` refers to **west alone**. For the individual west level use `mirror_W` or `hist_W` in the raw rows.

Static review traced the assigned cue through feature extraction and motion, with the original food in the meal. The feature digest is taken when sensing and carried to the raw record, not recomputed at arrival. Direct comparisons with the ordinary sensing path cover seed 51 X and Y only, on spatial cues plus the blind control. The mean-feature intervention is not an ordinary engine mode. It is covered by code review, synthetic checks and the earlier real-mean calibration. No result-changing defect was identified.

The numerical capture used CPU x64, Python 3.14.10, JAX 0.12.1 and NumPy 2.5.5. During preparation a missing interpreter path was corrected before the runner tests. Early synthetic checker tests hit resource limits; one intermediate diagnostic log was overwritten. Some standard-library scoring and JSON checks used system Python outside the pinned wrapper or lock. The integrated comparison and scoring checks were repeated in the pinned, single-core environment without measuring again. The protocol's start-time guard reduced interruption risk; it could not guarantee a completed capture. Completion here is evidenced by the stream, controls and saved arrays.
