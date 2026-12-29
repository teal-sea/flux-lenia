# What was checked

**All 10 worlds are valid in both implementations, and every single compared value, flag, verdict and reading matches with 0.0 relative gap.**

## Order of events

1. Protocol, runner, scorer and unit tests were committed (`16051493`), followed by the frozen manifest of hashes (`704dda45`).
2. A blind independent NumPy checker was written in a separate worktree without reading the runner's code, outputs or the previous study's code (`a8e9dd73`), cross-checked on two 600-step practice worlds and 6,000 synthetic boundary sets with zero disagreements, and merged (`5840974c`) before any cloud machine was rented or any test world was stepped.
3. The raw files of all 60 copies were verified against their on-machine hashes and committed unscored (`c76b515d`). Scoring, independent replay and exploration came after that.

These are local commits. Their order is not a public preregistration.

## Checks

| Check | Result |
| --- | --- |
| Published 32-cell map digests and `home` first meals reproduced before the run | 50 of 50 final maps, 40 of 40 distinct 1-cell step-1 maps, worst meal difference 1.7e-18 ([calibration.json](calibration.json)) |
| Files equal the hashes written on the machine that made them | 60 of 60 |
| Pure-chunk `home` copies equal `home` in `study/moved_body_map` | 8 of 8 pure-chunk worlds, bit-for-bit identical `A_end` (worlds 56 and 61 stepped two 100-step blocks singly to save the step-15,500 checkpoint) |
| Steps 1 to 20 (1-cell shift) of every copy replayed in NumPy without the engine | 60 of 60, largest difference 5.7e-14 |
| Schedule transition across step 15,500 (stage 31 to stage 32, worlds 56 and 61) | 12 of 12 copies, largest difference 1.3e-11 |
| Would the straddle replay catch a stuck or early schedule at step 15,500? | yes, smallest stuck error 0.048 and smallest early error 0.025 against a 1e-4 bar |
| Last 20 steps replayed in `A_end`, `F_end` and per-channel `G_end` (worlds 56 and 61) | 12 of 12 copies, largest difference 1.4e-12 |
| Would the late replay catch swapped opposite maps? | yes, smallest error 0.35 against a 1e-4 bar |
| Body plus food conserved over 50,000 steps | largest relative drift 7.9e-15 |
| Scorer against checker, on these results | 2,736 values, flags and verdicts, 0 disagreements, largest relative gap 0.0e+00 ([comparison.txt](comparison.txt)) |
| Scorer against checker, on 6,000 synthetic boundary sets | 0 disagreements across all 5 verdicts and all 4 readings ([scorer-agreement.txt](scorer-agreement.txt)) |
| Numbers quoted in the report | recomputed from the raw arrays by [check_report.py](check_report.py) |
| Test suites | 27 runner and scorer tests and 22 checker tests pass |

The checker's full output is [independent-check.json](independent-check.json).

## Erratum, added after the run: genome transport

The pinned `per_channel` code in [`engine/neural_field.py`](../../../engine/neural_field.py) (`reintegrate`, lines 475 to 488) sums the arriving mass over the three channels and applies it to all 9 shared genome rows. There are no separate blocks of genome rows per channel (`g // 3`), and nothing is divided by one channel's density. The `g // 3` in the independent replay is that checker's choice of which cells to mask for each genome row, not how genomes are transported. "per-channel `G_end`" above names the transport mode. The measured values, the mask and the decisions stand; no code, data or score has changed.

## Machine logs

During staging, machines with other processor steppings (`26/68`, `25/17`, `25/160`) were rejected and deleted within seconds before any files were uploaded, so both groups ran on the same `AMD EPYC` `26/2` processor model and pinned software bundle used in `study/moved_body_map` and `study/live_body_map`. Both final machines finished on the first attempt (`guest-pulse.txt` in 37.3 minutes, `guest-density.txt` in 44.6 minutes). All six copies of every world ran on one machine. The script they ran is [guest_run.sh](guest_run.sh).
