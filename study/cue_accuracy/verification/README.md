# What was verified

The first capture is the one scored. The evidence check reproduced the negative primary result, not a failed run: 0/15 seeds cleared the joint margin on the transferred pattern in the sensing-on histories. The pre-transport forecast passed its own rule. No measurement replay was used.

## Evidence

- `first-stream.jsonl` is the original capture stream in execution order. All 1,650 registered rows match `../results/raw.json` exactly when keyed by `(seed, side, source, food, cue)`. The two extra lines hold controls for seed 51, not extra samples.
- `independent-score.json` was generated at `45c0387b3733c50af1d24d6f3aee0442b36ca05d`, joining the runner at `adf9109a` with the separately developed checker at `12d91598`. The checker also ran on the standalone runner tree. Only the recorded checkout ID differed. The checker uses Git, the published inputs, the forecast and the first raw file. It does not import the runner or the engine.
- `comparison.json` summarizes the acceptance checks. All 90 state-by-pattern summaries were compared, including levels, paired contrasts, packing and overlap, forecast error, history and group results. The 2,316 scalar comparisons had zero numerical discrepancy. Agreement rules were also checked. The original scorer reproduced `score.json` byte for byte. All 137 table lines emitted by `--tables`, including headings and separators, appeared in the original report. This comparison checks the generated tables, not every sentence of the report.
- `runner-tests.txt` and `checker-tests.txt` are the acceptance logs. The 35 runner tests and 72 independent checker tests passed separately with no skips. The sets of test IDs matched the final development runs. The runner's physics tests use synthetic fields. Both suites include checks against existing inputs.

## Scope and limits

The unrounded published calibration meals matched exactly. The new meals and the new forecasts were not independently generated a second time. Offline results check arithmetic, input identities, motion consistency and source order, not an independent replication. The forecast binds gain, source, cue label and displacement digest. The raw rows include the edible-map digest but not a separate sensed-map digest. A consistently permuted cue labelling cannot be excluded from scalar rows alone. See the crossed-map source, native controls and synthetic tests. The packing and overlap terms account for one step; they are not observations of navigation or long-run success. Local Git order is not public preregistration.

During development, a synthetic rehearsal timed out before the protocol commit, a later synthetic attempt was interrupted, and an early launch guard stopped before the real measurement started. Some development tests shared a CPU, and a checker development wrapper allowed 400 seconds rather than the intended 150. An early, failing synthetic checker suite took 154 seconds. These were execution deviations, not extra outcome captures. The recorded forecast and actual capture ran under the intended limits, as did the serial acceptance checks.

## Recheck without measuring

From the repository root in a clean checkout with history back to `d0d1a801`, use an unused output path **outside the checkout**. To reproduce the recorded checkout ID, run at `45c0387b` in a separate clean checkout; later documentation commits change the recorded head.

```sh
python3 -B study/cue_accuracy/score.py --check
python3 -B study/cue_accuracy/score.py --tables
env -u PYTHONPATH OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1 \
  timeout -k 3s 150s taskset -c 0 prlimit --as=450000000 --cpu=145 \
  uv run --offline --no-project --python 3.14.10 --with 'numpy==2.5.5' \
  python -B study/cue_accuracy/independent/check.py --repo "$PWD" --out "$NEW_JSON"
```

The last command needs Linux, an available CPU 0, Git, and the pinned offline environment. The two score commands need only Python's standard library. See [the checker](../independent/README.md) for what it can reject and [the protocol](../PROTOCOL.md) for the frozen decision rules.
