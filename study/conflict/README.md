# What happens when a body gets food from an opposite setting?

In world 102, formed bodies had two region settings, and their food patterns carried a distinguishable trace of those settings. Does giving it food from a body with the opposite setting change the recipient?

**Verdict:** World 102 gave no verdict because the references on their own live food did not stay readable (`live_reference_not_stable`). World 106 stopped at its forming gate.

- The [protocol](PROTOCOL.md) gives the frozen rules, controls, and verdict order. The [results](RESULTS.md) separate those verdicts from the descriptive checks and list the offline commands.
- The [runner](run.py) records the forming and food-swap runs. The [scorer](score.py) checks the saved states and can replay the first and last updates. The [runner tests](test_run.py) and [scorer tests](test_score.py) use fixtures. The runner fixture tests also need JAX distribution metadata.
- The [returned captures](results/returned/) include the original runs, logs, and [checksum list](results/returned/SHA256SUMS). The [world 102 rescoring](results/host-score-102-replay.json) and [world 106 gate](results/host-gate-106.json) record the host checks.
- The [readout script](verification/readout.py) makes the [descriptive readout](results/readout.json), and the [chart script](verification/chart.py) draws its [chart](results/World-102-conflict.html). The [within-trip script](verification/within.py) makes a separate [table](results/within.txt) that does not compare the two trips.

## Order of work

| Event | Time in UTC | Local record |
| --- | --- | --- |
| The protocol and code were frozen. | 2027-01-01 01:40:26 and 01:45:04 | Study commit `2cbb5126` and the private freeze record. |
| The runs were recorded and returned. | 2027-01-01 01:46:23 to 02:48:51 | The start and return window come from the controller log preserved with the private archive. |
| The raw archive was committed before host rescoring. | 2027-01-01 02:50:09; rescoring recorded at 02:56:58 | Private archive and rescoring records. |
| The raw files were added unchanged to this repository. | 2027-01-02 01:47:30 and 01:48:25 | Commits `c3fac11c` and `38c38ba0`. |

Two original local commits appear in this repository under new hashes. The echo results commit and the conflict code commit were re-created as `284ee93eac989cc4b8f1a4add7c898289b1a176b` and `2cbb512698b656c3713492b9a8e204d5f6cd3c8c`, so that one operations record and the location of the private archive are not part of this history. In those two commits three files of the echo study differ from the originals: `results/settlement.json` is absent, and `README.md` and `RESULTS.md` do not name the private location or the rented machine. Every other file is byte-identical. The `study/conflict` tree of `2cbb512698b656c3713492b9a8e204d5f6cd3c8c` is `ccd486b9cabfd0e0a2c9799ee9567994e2925254`, the same tree as in the original commit `31c6b3ff`.
