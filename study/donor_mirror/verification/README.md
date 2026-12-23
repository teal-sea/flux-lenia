# Verification of the matched-donor result

The [primary test](../PROTOCOL.md) missed: **10/15 sensing-on recipients**, split 0/5, 5/5 and 5/5. The evidence checks passed. The [reading guide](../README.md) distinguishes those two statements. This note and the items here were added after the original [report](../REPORT.md).

## What was recorded

| Local revision | Contents |
| --- | --- |
| `fe95bd504e6b7857ad97c48f8140fac8547885c4` | Previous study and archived inputs |
| `dc8fd34d152019c8df844d1140708ebbd2536698` | Protocol, code, tests and scorer |
| `8ebb0d1811e34f793ab7ada4331a2c39ab56c61d` | Frozen predictions only |
| `41b36d30913b987a6987d345ff32469b6b3d63bb` | Unscored observations and all 30 arrival files |
| `2da43c5b38d0250fd6cf0b213b48558cf75384f0` | Original score and report |
| `870f2cf94d06c60e3e9361e45a321e3c66e1a56f` | Separate checker branch from the previous study, committed before the forecast commit |
| `ff5ac832cf2caeec3ee35ffb16972cf8a4f8827a` | Checker integrated without changes to the measured study; target of these receipts |

These are local Git records, not a public preregistration or proof of everything that was or was not observed. The original checkpoints were public. References in the checker to “published” earlier blind records or `hist_H` digests mean the pinned records from the prior **local** study, not a public release of that study.

- The [measurement stream](first-stream.jsonl) has all 750 rows in order. Each parsed object equals the corresponding [raw row](../results/raw.json). The [completion record](first-stream.controls.jsonl) has no failed gates. The 30 blind arrivals and meal fractions matched the earlier ones exactly. The motion digests for blind operation matched too.
- To stay inside the per-process CPU limit, forecast verification and transport ran in separate processes. Before transport, preparation rederived all 750 forecasts and the cue, feature and displacement hashes at the frozen revision. The [preparation manifest](prepare-manifest.json) preserves the feature hashes. The 22 forecast, 29 preparation and 64 combined measurement gates were true. These gate lists overlap.
- The capture checked all stored displacements against the freeze before the first arrival and rehashed them again at use. The feature hashes at arrival were carried over from preparation, not independently recomputed there. The transient displacement cache was removed after capture. The unrounded total density at arrival is retained for every row in the 30 files under `results/arrivals/`: 25 planes per state, each 128 by 128, in raw row order.

## What was checked independently

The [checker](../independent/README.md) was written against the design and earlier inputs, without access to the new runner or measurements. It uses NumPy and Git, not the transport engine. Starting from the archived bodies and food, it reconstructed the cue identities, rebuilt each meal using the **recipient’s** food and the saved arrival density, and checked packing, overlap, mass, reachable neighborhoods and the movement-forecast identity. It repeated the decisions with rebuilt meals. The [independent output](independent-score.json) matched the one from the report revision apart from the target commit.

- The largest absolute error in a meal fraction was `2.61e-18` or less. The largest discrepancy in the movement identity was below `3.20e-18`. The closest pair of forecasts in a state was separated by about `2.45e-10`. No pair was flagged as too close to distinguish on this panel. That is not a guarantee against every possible wiring error.
- The [post-measurement comparison](comparison.json) found no mismatches in 10,950 checks. Only the signal correlations and food statistics differed numerically, by less than `1e-15`. Re-evaluating the donor decisions with exact rational arithmetic on the recorded binary64 values agreed for all 120. Six deliberately altered copies of the independent result were rejected. The [comparison script](compare.py) is a retrospective cross-check for this specific result, including its expected verdict label. It is not the blind judge or a general scoring rule.
- The subsequent review traced donor selection, cue construction, signal extraction, motion caching, recipient payoff and scoring. No result-changing defect was found. In both seed 51 states all 20 spatial cues matched the ordinary sensing displacement path. There was no second full engine step. The location-free signal set the smallest required advantage in 52 of 60 sensing-on readings. It is an experimental control, not a native engine mode, so its support is code inspection and synthetic tests rather than a native-path comparison.
- The secondary forecast got 15/15 signs right. It uses the same precomputed motion and does not predict the controller’s choice of motion. Independent checking establishes the meal **given** the saved arrival, not independent generation of the arrival.

## Tests and reproduction

[Runner tests](runner-tests.txt): 31 passed on the report revision. No runner files changed at integration. The integrated checker passed [37 record tests](records-tests.txt), [11 history tests](history-tests.txt) and [6 command-line tests](cli-tests.txt), with the same case IDs as the checker branch. These are unit and fixture checks, not new meal measurements. The logs here contain the test names and result summaries. Only the runner’s scorer and cue tests had a failing run before implementation. Checker tests were written after the code; 19 deliberately broken variants each triggered the intended test. The CLI fixture invents non-blind movements; its test output is not the study result.

For Git-free scoring, follow the [guide](../README.md). To rebuild the independent evidence in a clean checkout with the full Git inputs and history, use the [checker command](../independent/README.md) with a new output file outside the tree. Then, from that same checkout with its exact HEAD still clean:

```sh
python3 -B study/donor_mirror/verification/compare.py --repo "$PWD" --independent /path/to/NEW.json --stream study/donor_mirror/verification/first-stream.jsonl --out /path/to/NEW-comparison.json
```

Replace both paths outside the checkout: the first is the new checker output, the second must not already exist. The comparator checks the commit ID, so a receipt from an earlier revision is not a substitute. Neither check remeasures the engine.
