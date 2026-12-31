# Can the turn change while the picture stays the same?

**The exchange changed the future pictures. We found no turn to transfer.** In worlds 102 and 110 both bodies followed each target on its own. With both targets together, neither body took a sustained exit, even before the exchange. In the other eight worlds at least one single-target test failed. Those eight are inconclusive, not eight more misses.

[Open the replay](replay/index.html) in a browser. In world 106, compare the bottom row at updates 0 and 6,000. The two versions start with the same visible density. At 6,000, 37.7% of the normalized density no longer overlaps between them. The gap measures how different the pictures became, not a direction. The [results](RESULTS.md) separate the fixed test from this later comparison and give the [500 measurements](results/exploratory/comparisons.csv).

[Open the time-zero comparison](viewer/inside.html) in a browser. Choose **Look inside** in world 106. The two large pictures are the same recipient before and after the edit, not the two different travelers. Brightness represents total density. Color shows the mix of three channels that the movement rule uses. Food and local traits stay with the recipient. Choose the opposite trip to see the other half of the exchange.

## Why not just copy the colors?

In world 108, choose **Copy proportions** and look at the circled site. The donor has almost no mass there. Copying its proportions anyway lets a trace determine the entire mix of a dense cell. For the clockwise body that rule reassigns 34.19% of the mass between channels. About 82.44% of the change occurs at sites where the donor holds less than one millionth as much as the recipient.

Switch back to **Exchange shared mass**. Each site trades only the smaller of the two amounts, with the excess left alone. Neither partner can give more than it has. The reassigned fraction in that same body is 1.36%. In world 106 it remains 12.84% clockwise and 12.79% counterclockwise. These are changes of channel, not distances traveled. The fraction is half the sum of absolute changes in all channel amounts, divided by the original recipient mass.

The [archived returns](../theseus/README.md) are the two directions of the same original start after 80,000 updates. We fixed the exchange and the exit test **before** advancing them another 12,000 updates. These ten worlds had been studied before. This was a discovery screen, not a held-out test or a public preregistration.

## What counts as a turn?

The [protocol](PROTOCOL.md) specifies 32 arms per world. First check whether both recipients follow each of the single targets and stay out of both exits with the map centered. An unhealthy probe is unreadable. A candidate needs opposite sustained exits under the same two-target cue, followed by reciprocal switches under the exchange. Those calls must survive a small perturbation. An invalid or incomplete capture prevents a panel score. The flat-mixture control is not a matched scramble.

The original home shape is the primary reference. It can miss real translations of a deformed body. On deliberately shifted archived pictures it recognized 33 of 40 main-axis shifts. A comparison with each recipient's own returned shape recognized 40 of 40. These are constructed images, not steering trials. The second reading cannot rescue the first. Even a candidate would need fresh tests that separate journey history from the final approach.

## Audit the setup without running a simulation

From the repository root with Python 3.14.10 and NumPy 2.5.5, write to fresh paths:

```sh
python -B study/turn/independent/check.py static --root . --seeds 101-110 --out setup.json
cmp setup.json study/turn/verification/input-audit-shared.json
python -B study/turn/verification/translation.py static --out shifts.json
cmp shifts.json study/turn/verification/translation-static.json
python -B study/turn/viewer/build.py --root . --out inside.html --meta inside.json
cmp inside.html study/turn/viewer/inside.html
cmp inside.json study/turn/viewer/meta.json
```

Byte comparisons assume the same numerical runtime and compression library. The [viewer notes](viewer/README.md) describe the display encoding. The [shared-mass audit](verification/input-audit-shared.json) is the independent reconstruction. [Viewer metadata](viewer/meta.json) uses the actual [runner](run.py), which assigns each site's rounding residual to its largest channel. The independent formula takes a whole donor vector directly where possible and does not apply the same rounding correction. The [comparison](verification/viewer-bridge.json) records both digests per body. The states are not byte-identical across implementations. The largest absolute cell-channel gap was below 2.23e-16, and the density images agree exactly as 32-bit floats.

`verification/input-audit.json` is the original, discarded full-copy calculation used for the side-by-side illustration. Its first support-loss check compared an output against itself. Do not use it to conclude that no tiny amount rounded to zero. The [corrected full-copy audit](verification/copy-audit-corrected.json) separates unavoidable underflow from other losses. Neither full-copy calculation is an input to the motion trials.

The [scorer](score.py) is separate from the [independent reader](independent/check.py). On real captures the latter checks the archived starting state, treatment, cue schedule, conserved quantities at samples and a numerical replay of the **first** update. It does not independently replay 12,000 updates or certify everything between samples.

Before scoring, preserve the unscored archives and their original checksums in a separate commit. Verify the file list and bytes against that commit, then require the independent reader to pass for every arm. In separate tests with motion disabled, the guest checker, scorer and independent reader all accepted a changed intermediate picture with refreshed metadata and a false final-state digest. The original checksums caught both. They can detect changes after collection, not an error already present in the original run.
