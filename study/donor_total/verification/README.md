# Verification of the donor-total comparison

**The evidence is valid; the six-case prediction missed.** Five of the six targeted swaps still pass. The independent [review](REVIEW.md) found one error in a separate hypothetical calculation. See the [correction](../CORRECTION.md): four hypothetical passes, not five. The measured result, score, original tables and forecast are unchanged.

## What can be checked

The [independent checker](../independent/README.md) was developed from the specification and prior records before the author saw the new runner or measurements. It reuses parts of an earlier independent checker. Without JAX or the engine, it rebuilt the sensory maps and factors, then the meals from saved arrival densities and recipient food for all four conditions. The 750 new readings match the [first stream](first-stream.jsonl). Reconstructed meals and exact arithmetic on the raw fractions give the same pass decisions. No feature, motion or arrival alias was flagged under a different cue. The narrow pass of 52 ← 55 is not a rounding reversal.

The [independent output](independent-score.json) and [comparison](comparison.json) here target the clean integration commit `67c88ea737f7ea4a27eeedb71d173c2abe7a06a4`, before this documentation was added. The same check was also run on the original scored commit. The outputs agree except for the target IDs. A receipt generated against a subsequent commit must name that commit, so use fresh outputs outside the checkout. The result archive additionally includes receipts for its exact source revision at the archive root.

- [compare.py](compare.py) reconciles the four raw records, scores, stream, signs, interactions, cutoff distances, groupings, forecast, decompositions and report. It made 99,230 comparisons with zero mismatches and rebuilt 845 table rows. Of 35 checked statements in the prose, 34 hold. The remaining one is reported separately in `report_errors`, even on exit 0. The comparison deliberately expects the historical wording.
- [challenge.py](challenge.py) caught 42 of 42 deliberate alterations in memory and restored the unaltered result ([receipt](challenge.json)). These test the comparator, not the controller.
- [trace.py](trace.py) checks the [preparation manifest](prepare-manifest.json), [controls](first-stream.controls.jsonl), frozen and recorded hashes, scales, gates and sources. All 41 forecast, 48 preparation and 99 capture checks passed. Blind arrival and meal matches were exact on all 30 states. The control file is identical to the preceding study's: it records only completion, row count and those blind comparisons. The full stream is specific to this capture.
- [correct-starting-room.py](correct-starting-room.py) independently evaluates the exploratory transfer from the four raw files. Its output is [correction.json](correction.json). This does not rescore the primary.

## Commands

The [result guide](../README.md) lists the standard-library commands that work without Git. For the following deeper check use a **clean Git checkout** with the prior history, archived inputs and earlier arrival stacks. The portable ZIP is not such a checkout. Run at the checkout root, with Python 3.14.10 and NumPy 2.5.5 available; Git must be on PATH. Use an empty, external output directory. No simulation or new capture is needed.

```sh
set -eu
ROOT="$PWD"
V="$ROOT/study/donor_total/verification"
OUT="$(mktemp -d)"
export OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1
python3 -B study/donor_total/independent/check.py --repo "$ROOT" --out "$OUT/independent.json"
python3 -B "$V/compare.py" --repo "$ROOT" --independent "$OUT/independent.json" --stream "$V/first-stream.jsonl" --out "$OUT/comparison.json"
python3 -B "$V/challenge.py" --repo "$ROOT" --independent "$OUT/independent.json" --stream "$V/first-stream.jsonl" --out "$OUT/challenge.json"
python3 -B "$V/trace.py" "$ROOT" "$V"
python3 -B "$V/correct-starting-room.py" | cmp - "$V/correction.json"
```

Expected real-data summary: `VALID rows=750 primary=1/6 (partial recurrence) other_losses=2/46 OD_pairs=49/60 robust=12/15 forecast=PASS rebuilt_same=True exact_differs=0 aliases_to_investigate=0`. The first two counts are **losses**. A valid measurement is not a passing primary claim. Check the flags and `report_errors` as well as exit codes.

## Binding and scope

| Local stage | Commit |
| --- | --- |
| Earlier studies | `be63c0b2fbcedbbdbdce18224eac1afb586e030d` |
| Protocol, code, tests | `cfdd8d5bf9249fa9092508d9c51b6021e5ae8038` |
| Frozen predictions only | `609eea37966d5941de9fbcffdbacd9d465c14275` |
| Raw, 30 arrival stacks, unscored | `09b0c67e0a15360ca2147dac1088eaf2bc39e696` |
| Score and report | `48c50ee56de6bc0065706f261a2a83dd6c9cc90b` |
| Independent checker, separate branch from earlier studies | `92f07070cc6451996b3522d70090a9b4dd875ea8` |
| Integrated without editing either set of files | `67c88ea737f7ea4a27eeedb71d173c2abe7a06a4` |

Capture logs cover 19:08:16 to 19:09:10 UTC on 2026-12-23. Local history establishes file order, not public preregistration or proof against unrecorded actions. Preparation rederived the frozen predictions before movement was applied. The measurement process rechecked cached displacements against hashes, but feature hashes were carried from preparation. The temporary displacement cache was removed; its manifest is preserved. The inherited per-state label `donor_values_preserved` checks the scaled **recipient** values here. The factor uses a direct donor/recipient ratio of `math.fsum` totals. The reverse of the earlier rounded factor would differ in 41 of 120 directed pairs.

These checks are conditional on the saved arrivals. They do not independently generate controller features, motion or arrivals. The ordinary-path comparison is limited to 20 spatial cues per side for seed 51; the mean-signal path is supported by code inspection and synthetic checks. Numerical agreements here are finite checks, not guarantees on another platform.

## Tests and exceptions

[Selected log excerpts](test-results.txt): 45 runner tests passed at the scored commit. The checker suites passed in separate runs (24 score, 36 record, 14 history, 8 command-line). The 14 history and two valid/input checks were repeated at the committed checker revision, not counted twice. CLI tests use synthetic outcomes; their scores are not observations. One earlier CLI run timed out and the suite was split. Failures during development included a fixture mistake and a scorer refusal issue, resolved before measurement.

The initial scorer run showed missing functions; cue tests included four assertion failures. Capture, cache and refusal tests did not have separate red runs. The checker was drafted before its stubbed red run, not strictly test-first. An initially uncaught shift-average scorer change was caught on the repeat of all seven scorer mutations. The independent checker's tests caught 47 of 48 deliberate variants. Substituting compensated Python `sum` for `math.fsum` in the shift average survived; the actual checker uses `math.fsum` and decisions were cross-checked with exact fractions. A failed review start and 11 false discrepancies in a draft comparator were resolved before the retained comparison. Full local development logs are separate because they contain machine paths.
