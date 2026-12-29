# Verification of the scaled donor comparison

The measurements passed the validity checks. The [primary test](../PROTOCOL.md) missed in reversal. See the [reading guide](../README.md) alongside the unchanged [report](../REPORT.md).

## Local record

| Revision | Contents |
| --- | --- |
| `e0ba1817c2611ab9bfafdb0241edaeb575241f69` | Earlier unscaled donor study, including the same recipient states |
| `352834efe3382a33240be19be2a510e68126c36f` | Protocol, code, tests and scorer |
| `7521df5d001e260eb9a8711f4ac8186c39c89db7` | [Frozen predictions](../frozen/predictions.json) only |
| `78cb62e82de1e6b0be4a62c94992ec1c2d18a93f` | [Unscored rows](../results/raw.json) and 30 unrounded arrival stacks |
| `c5d23e9e84f8d8bc30f5b99404011832db7679b9` | Score and report, the target of the [code review](REVIEW.md) |
| `ccd113ecb08c8cc2f9c8447eac24717577138d35` | Separately written checker on a branch from the earlier study |
| `ceab5d0978fc27b2b3006a01fcfcfd4e753d8773` | Checker integrated without changing the measured files; target of the two JSON receipts below |

The checker was written from the design and earlier records before its author examined the new runner or results. Its commit falls between the raw and report commits in clock time, not before the measurements. The review followed the blind phase. Local Git history binds the files and their order. It is not public preregistration or proof that no other execution occurred.

## Evidence and bounds

- All 750 parsed objects in the [original stream](first-stream.jsonl) match the raw rows in order. The [completion record](first-stream.controls.jsonl) has no failures. All 30 no-sensing arrivals and meal fractions match the prior records exactly. All 87 final validity gates hold.
- Forecast preparation and measurement were separate processes. Preparation reproduced the forecast bits, saved feature hashes in the [manifest](prepare-manifest.json) and cached displacements. Measurement verified all movement hashes before the first arrival and again at use. The feature hashes were carried forward, not recomputed at arrival. The temporary displacement arrays were discarded after capture.
- The [independent checker](../independent/README.md) rebuilt the scaled cues and checked the corresponding unscaled cues. It recomputed meals from recorded densities and the recipient's actual food. Rebuilt meals gave the same decisions. The [receipt](independent-score.json) records the errors, including the linear forecast identity. No forecast pair triggered the checker's ambiguity flag. This finite check is not a guarantee against every swap.
- The [comparison](comparison.json) made 21,084 checks with zero mismatches under its stated comparisons, including decisions using exact rational arithmetic on the raw numbers. Small floating-point differences in food gaps, correlations and an edge distance did not affect a decision. The generated tables match the closing report block apart from heading depth. The comparison also rebuilt 240 pair-table rows and checked 23 statements in the narrative. It caught all 30 [deliberate faults](challenge-final.json) on the reviewed target.
- Neither the checker nor the review regenerated controller features or motion. The reviewer traced the use of the same cue in the signal path and the unchanged recipient food in the meal. Direct comparisons with the ordinary sensing path cover 20 spatial cues each for 51X and 51Y, not every seed. The feature-mean arm relies on code review and synthetic checks.

The [runner tests](runner-tests.txt) passed on the report commit (34). The separate checker passed its [record](records-tests.txt) (55), [history](history-tests.txt) (14) and [command-line](cli-tests.txt) (8) tests. These are excerpts of the unittest logs. Synthetic command-line fixtures are not observed outcomes. The checker tests detected 21 deliberately broken variants, distinct from the 30 comparator challenges. Some early test runs encountered timeouts, fixture errors or missing functions. The capture, cache and gate tests had no separate failing run. Machine-specific logs named in the review are kept outside the study.

## Independent reconstruction from a complete checkout

Use a clean checkout with Git history, the earlier studies, archived states, and a Python environment with NumPy (checked with Python 3.14.10 and NumPy 2.5.5). These checks need no engine or JAX. The standalone ZIP supports the [standard-library rescore](../README.md), not this history-dependent reconstruction.

```sh
export OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1
out=$(mktemp -d)
v=study/scaled_donor/verification
python3 -B study/scaled_donor/independent/check.py --repo "$PWD" --out "$out/rebuilt.json"
python3 -B "$v/compare.py" --repo "$PWD" --independent "$out/rebuilt.json" --stream "$PWD/$v/first-stream.jsonl" --out "$out/compared.json"
python3 -B "$v/challenge.py" --repo "$PWD" --independent "$out/rebuilt.json" --stream "$PWD/$v/first-stream.jsonl" --out "$out/challenged.json"
python3 -B "$v/trace.py" "$PWD" "$PWD/$v" "$out/compared.json"
```

Use a fresh output directory outside the checkout. The checker is tied to the exact target revision, so supply a fresh output to [compare.py](compare.py) and [challenge.py](challenge.py) rather than the earlier receipt. [trace.py](trace.py) prints the remaining manifest, control and source checks. A valid primary miss exits successfully. No step above repeats the measurement.
