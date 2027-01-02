# OSCILLIS World 102 conditional echo test

This directory holds the frozen runner, independent scorer, protocol, figure builder, exploratory analysis, and compact verified results for the World 102 two-stage echo pilot (`000685`).

- `PROTOCOL.md`: scoring rules, controls, and interpretations frozen before launch (`ba6fc6ac`).
- `RESULTS.md`: verified primary verdict (`echo_does_not_restore`), exploratory diagnostics (Stage 2 neighbor distances and Stage 1 two-ring chimera states), custody, and compute.
- `run.py` / `test_run.py`: Stage 1 disk-masked shared-mass edits, Stage 2 five-neighbor density graft and matched shams, full-field 27-sample capture, and seed-99 calibration.
- `score.py` / `test_score.py`: independent Stage 1 gate, Stage 2 scorer, and `--replay` pure-NumPy first/last-step verifier.
- `figure.py` / `test_figure.py`: hash-checked explanatory PNG generator (`results/World-102-echo.png`). The runner fixture tests also need JAX distribution metadata. The figure tests also need Pillow.
- `exploratory.py`: post-run diagnostic reader for Stage 2 neighbor distances and Stage 1 four-state chimera convergence.
- `results/`: verified `gate.json`, `score.json`, host `--replay` receipts (`host-gate-replay.json`, `host-score-replay.json`), independent overlap recount (`recount.json`), exploratory diagnostics (`exploratory.json`), `SHA256SUMS`, and `World-102-echo.png`.

The complete raw archive is in [`results/returned`](results/returned/), added unchanged. The original `results.tar` (SHA-256 `24e91d01227b62d89adc1959985305c10c87755818b7366355a078f7f63e9195`) was committed privately before host rescoring.

Two original local commits appear in this repository under new hashes. The echo results commit and the conflict code commit were re-created as `284ee93eac989cc4b8f1a4add7c898289b1a176b` and `2cbb512698b656c3713492b9a8e204d5f6cd3c8c`, so that one operations record and the location of the private archive are not part of this history. In those two commits three files of the echo study differ from the originals: `results/settlement.json` is absent, and `README.md` and `RESULTS.md` do not name the private location or the rented machine. Every other file is byte-identical. The `study/conflict` tree of `2cbb512698b656c3713492b9a8e204d5f6cd3c8c` is `ccd486b9cabfd0e0a2c9799ee9567994e2925254`, the same tree as in the original commit `31c6b3ff`.
