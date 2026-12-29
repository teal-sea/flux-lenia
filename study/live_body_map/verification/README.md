# What was checked

**All 15 worlds are valid, and a second implementation reaches the same verdicts.**

## Order of events

1. Protocol, runner, scorer and tests were committed (`75b51e15`), then the manifest of hashes (`11cc53e7`).
2. An independent checker was written from the study plan without access to the runner's code (`51669b47`). It was amended (`584c4d23`) and merged (`f0285063`) while the run was going and before any result had been collected.
3. The raw files were committed unscored (`2db45028`). The score came after that.

These are local commits. Their order is not a public preregistration.

## Checks

| Check | Result |
| --- | --- |
| Published first meals reproduced on every machine before the run | 75 of 75, largest difference 1.7e-18 |
| Files equal the hashes written on the machine that made them | 90 of 90 |
| Steps 1 to 20 of every copy replayed without the engine | largest difference 7.3e-14 |
| Last 20 steps replayed (worlds 51, 56 and 61) | largest difference 1.8e-14 where there is body |
| Would the replay notice if updated and frozen maps were swapped? | yes, in 6 of 6 cases; the smallest error was 0.014 |
| Body plus food conserved over 50,000 steps | largest relative drift 1.1e-14 |
| Scorer against checker, on these results | 1,192 values and verdicts, all equal ([comparison.txt](comparison.txt)) |
| Scorer against checker, on 6,000 made-up result sets | no disagreement ([scorer-agreement.txt](scorer-agreement.txt)) |
| Numbers quoted in the report | recomputed by [check_report.py](check_report.py) |
| Test suites | 21 runner and scorer tests and 45 checker tests pass |

The checker's full output is [independent-check.json](independent-check.json).

## What this does not check

- The checker takes its fixed constants from the published engine.
- Between step 20 and the last 20 steps, copies are checked only through conservation and the food and body books. For 12 of the 15 worlds the last 20 steps were not stored, so they are checked that way too.
- The exploratory numbers have one implementation.

## A change that mattered

The first version of the checker compared the genome in every cell to 1e-9. In nearly empty cells the genome is a ratio of two tiny numbers, so harmless rounding can grow there. After short practice runs, and before any long-run result, the comparison was limited to cells with body (density above 1e-6). In world 51 the blind copy differs by 3.3e-9 over all cells and by 2.6e-15 where there is body. Under the first version world 51 would have been marked invalid. No verdict depends on this. With world 51 left out, neither map could reach 12 worlds and both controls would still have passed.

## Two false starts

- **First launch.** The rented machines could not install the required Python version. No simulation step ran.
- **Second launch.** One machine ran at about 15 ms per step. The two others needed 55 to 100 ms and could not have finished in their rental window. On one processor all worlds take about the same time, so the machines were the cause. The slow two were replaced by machines with the same processor as the fast one, and worlds 56 to 65 started again from step 0 with the same frozen code. None of their copies had finished, and no feeding or pattern number had been written, collected or seen. Worlds 51 to 55 ran without interruption.

The six copies of a world always ran on one machine. The logs of the final machines are [guest-reversal.txt](guest-reversal.txt), [guest-pulse.txt](guest-pulse.txt) and [guest-density.txt](guest-density.txt). The script they ran is [guest_run.sh](guest_run.sh).
