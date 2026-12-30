# What was checked

**Every study verdict and reading is the same in both implementations, and all 1,698 compared numbers, flags and verdicts match.**

## Order of events

1. Protocol, runner, scorer and tests were committed (`3619283e`), then the frozen manifest of hashes (`ddfa28d0`).
2. An independent NumPy checker was written in a separate worktree without reading the runner's code or outputs (`dbaa12db`), aligned to the score schema on practice and synthetic runs (`0b64259e`), and merged (`55566ee7`) before any cloud machine was rented or any test world was run.
3. The raw files of all 60 copies were verified against their on-machine hashes and committed unscored (`e897ed2f`). Scoring and exploration came after that.

These are local commits. Their order is not a public preregistration.

## Checks

| Check | Result |
| --- | --- |
| Published first meals and map digests reproduced before the run | 50 of 50, largest difference 1.7e-18 ([calibration.json](calibration.json)) |
| Files equal the hashes written on the machine that made them | 60 of 60 |
| Unmoved `home` copies equal `frozen` in `study/live_body_map` | 10 of 10 worlds, bit-for-bit identical `A_end` |
| Steps 1 to 20 of every copy replayed in NumPy without the engine | 60 of 60, largest difference 3.5e-14 |
| Last 20 steps replayed in `A_end` and `F_end` (worlds 56 and 61) | 12 of 12 copies, largest difference 9.8e-11 in `A_end` and 4.5e-14 in `F_end` |
| Would the replay notice if opposite shifted maps were swapped? | yes, smallest error 0.24 against a 1e-4 bar |
| Body plus food conserved over 50,000 steps | largest relative drift 6.8e-15 |
| Scorer against checker, on these results | 1,698 values, flags and verdicts, largest relative gap 0.0e+00 ([comparison.txt](comparison.txt)) |
| Scorer against checker, on 6,000 synthetic boundary sets | 0 disagreements across all 5 verdicts and all 4 readings ([scorer-agreement.txt](scorer-agreement.txt)) |
| Numbers quoted in the report | recomputed from the raw arrays by [check_report.py](check_report.py) |
| Test suites | 23 runner and scorer tests and 35 checker tests pass |

The checker's full output is [independent-check.json](independent-check.json).

## One single-cell genome replay note (world 56, south)

**Correction:** The original explanation below is superseded by the [transport erratum](#erratum-added-after-the-run-genome-transport). The measured discrepancy stands; its cause is unknown.

In `per_channel` genome transport, genome components 0 to 2 belong to channel 0, 3 to 5 to channel 1, and 6 to 8 to channel 2; each group divides by its own channel's density plus `1e-8`. The protocol masked `G_end` where *total* body density `A_end.sum(axis=0)` exceeds `1e-6`, rather than where that channel's own density exceeds `1e-6`.

In `world 56, south` at cell `(row 18, col 40)`, total density is `8.0e-6` while channel 2's density is `6.7e-61`. At that empty-channel cell, genome component 8 differs by `2.04e-9` against the `1e-9` limit (even replaying in JAX on a different CPU differs by `1.13e-9` there, while `A_end` agrees to `9.8e-11`, `F_end` to `4.5e-14`, and `G_end` in world 61 agrees to `4.7e-14`).

Tolerances are never widened after a run, so `independent-check.json` leaves world 56 marked invalid (9 valid worlds) while `score.json` scores all 10. **No study verdict or reading changes:** with world 56 treated as an open invalid slot, `world_follows` still passes (9 of 10, with 4 of 5 in `pulse` and 5 of 5 in `density`), `steers_and_feeds` still misses (at most 2 of 10), both controls still pass (9 of 10 each), every single direction still passes `follows` (8 or 9 of 10), and the reading is still `steers at a feeding cost`.

## Erratum, added after the run: genome transport

The pinned `per_channel` code in [`engine/neural_field.py`](../../../engine/neural_field.py) (`reintegrate`, lines 475 to 488) sums the arriving mass over the three channels and applies it to all 9 shared genome rows. There are no separate blocks of genome rows per channel (`g // 3`), and nothing is divided by one channel's density. The first two paragraphs of the world 56 note above say otherwise and are wrong: that explanation of the difference is unsupported. The measured values, the total-density mask and the decisions stand. World 56 is still invalid in the independent check, its cause is not established here, and no tolerance, code, data or score has changed.

## Machine logs

During staging, one rented machine had a different processor stepping (`26/68` instead of `26/2`) and was deleted in 6 seconds before anything was uploaded. Both final machines (`pulse` and `density`) used the same `AMD EPYC` `26/2` processor and pinned software bundle and finished on the first attempt (`guest-pulse.txt` in 45.9 minutes, `guest-density.txt` in 32.8 minutes). All six copies of every world ran on one machine. The script they ran is [guest_run.sh](guest_run.sh).
