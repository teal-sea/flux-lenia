# Independent checker: reached-state one-step feeding forecast

Public readers: `check.py archive` and the six archive tests in `test_check.py` read the
original local archive commits, which are not in the public history. `check.py score` with
`--repo ''` runs from the tracked files alone; without it, in a public clone, the score
command below reports `gate_failure` because the local forecast commit is absent. See
[FLOW_REPLAY.md](../../FLOW_REPLAY.md#offline-rescoring-no-git-needed).
One caveat recorded in `archive_certificate.json` is wrong: the pulse X and Y states
(`never` and `always`) share only the spawn state, not the first 1000 steps
([correction](../NOTES.md#what-history-means-here)). The certificate is kept as recorded.

Blind checker written from the frozen contract (sha256 `2181cc5a...1602`) at base
`288df9ec`. It does not import the engine, JAX or any runner, and runs no simulation.
NumPy 2.5.5 and stdlib only, CPU 0, single thread.

## Files
- `check.py archive` rebuilds all 30 original checkpoints from pinned `git show` bytes:
  SHA256SUMS file hashes, meta state hashes (`<f8` C order A,G,F), steps 300000, history
  labels (gains, thresholds), shapes, dtype, genome digest, finite and nonnegative,
  uniqueness, closed list order. It also records static target settings read from source
  text (seed 442, per_channel, kappa 3.0, food_sense 10 vs 0, uptake 0.05, threshold 0.3,
  zero light assert), engine blob identity across the three source commits, known
  differences, and per state density, food and weight support (mass below / near / above
  theta, band [0.15, 0.45], food CV under body, mass weighted spread and correlation of the
  threshold, food and smooth weights). Output `archive_certificate.json` is deterministic.
- `check.py score` scores the delivered `frozen/predictions.json` and `results/raw.json`
  against the certificate. Integrity gates are checker owned and reported apart from the
  scientific verdict. Runner gates are required to be named booleans that are all true but
  are listed under `external_unverified_runner_gates`: this checker cannot re-execute
  repeat, shift, zero food, drift, roundtrip or forecast guard controls, nor N.
- `test_check.py` 25 tests: synthetic pass / fail / strict margin ties, and tampers
  (swapped X/Y rows, swapped digests, digest binding, archive identity, coupled off
  baseline, on equal to off, NaN, on not from eaten, eaten bounds, runner gate false, 29
  rows, degenerate model columns, food total), plus archive tests (determinism, byte
  tamper, Y bytes presented as X, wrong seed meta, closed form h').

## Scoring (as contract)
R = on - off per state from eaten / food_total (recomputed and checked to 1e-12 relative).
g = R_Y - R_X. Predictions: threshold, food, smooth as Rhat_Y - Rhat_X; zero = 0;
equal_on = -(Y_off - X_off). M = max(1e-12, 20 N). Primary pass iff integrity gates pass and
MAE(threshold) beats zero and equal_on each by strictly more than M. Added value needs
primary and strict > M wins over food and smooth. Sign hits need |g| > M, nonzero prediction
and the same sign, denominator 15. Reported: MAE in pp, misses by kind, per pair errors,
groups (reversal 51-55, pulse 56-60, density 61-65), R and g signs, per state level errors
vs zero, leave one pair out and wins (descriptive only).

## Replay
```sh
P="env -u PYTHONPATH OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 timeout 150s taskset -c 0 uv run --offline --no-project --python 3.14.10 --with numpy==2.5.5 python -B"
$P study/reached_flow/independent/check.py archive --out study/reached_flow/independent/archive_certificate.json
$P study/reached_flow/independent/test_check.py
$P study/reached_flow/independent/check.py score \
  --predictions study/reached_flow/frozen/predictions.json \
  --raw study/reached_flow/results/raw.json --out score.json
```
`--repo ''` skips the git check that `frozen_sha` holds byte identical predictions and no
raw.json; otherwise that check runs against the local repository.

## Limitations
- Settings parity is static (source text and blob identity), not an engine execution.
  Whether world seed 51..65 versus 442 changes params, kernels or light is not verified
  here; the runner must show it.
- Historical endpoints came from A100 JAX 0.11.1; nutrient.py and food_selection.py blobs
  differ from base (refactor: uptake helper inlined, mutation code and a genome_data
  kwarg removed). neural_field.py and the genome are byte identical.
- Source commits 39e9cbdc and da3a140e are private and local only, not ancestors of base.
- Pairs share history within seed and the three groups are not matched.
