# OSCILLIS World 102 conditional echo test

This directory holds the frozen runner, independent scorer, protocol, figure builder, exploratory analysis, and compact verified results for the World 102 two-stage echo pilot (`000685`).

- `PROTOCOL.md`: scoring rules, controls, and interpretations frozen before launch (`ba6fc6ac`).
- `RESULTS.md`: verified primary verdict (`echo_does_not_restore`), exploratory diagnostics (Stage 2 neighbor erasure and Stage 1 two-ring chimera states), custody, and compute.
- `run.py` / `test_run.py`: Stage 1 disk-masked shared-mass edits, Stage 2 five-neighbor density graft and matched shams, full-field 27-sample capture, and seed-99 calibration.
- `score.py` / `test_score.py`: independent Stage 1 gate, Stage 2 scorer, and `--replay` pure-NumPy first/last-step verifier.
- `figure.py` / `test_figure.py`: hash-checked explanatory PNG generator (`results/World-102-echo.png`).
- `exploratory.py`: post-run diagnostic reader for Stage 2 neighbor erasure and Stage 1 four-state chimera convergence.
- `results/`: verified `gate.json`, `score.json`, host `--replay` receipts (`host-gate-replay.json`, `host-score-replay.json`), independent overlap recount (`recount.json`), exploratory diagnostics (`exploratory.json`), `SHA256SUMS`, and `World-102-echo.png`.

The complete 1.1 GB raw archive (`returns/one/results.tar`, SHA-256 `24e91d01227b62d89adc1959985305c10c87755818b7366355a078f7f63e9195`) is committed once in a private evidence repository at commit `b989d13a1bbe92ea1c32f198f7d76d049f247de8`.
