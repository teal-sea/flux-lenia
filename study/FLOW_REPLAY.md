# Flow forecasts: result, evidence and replay

This is the public entry point for the two OSCILLIS flow-forecast studies:
[threshold_flow](threshold_flow/REPORT.md), on 12 constructed pairs of layouts, and
[reached_flow](reached_flow/REPORT.md), on 15 pairs of states the simulator reached on its own.
It gives the result and its limits together, says which run produced which number, and shows
how to regenerate the forecasts and one-step measurements from tracked files. Two kinds of
history must not be confused: the local Git history, whose commits recorded the order of the
work, and the 300,000-step simulation histories that produced the reached states. The public
replay needs neither and reruns no simulation history.

## Result and limits

How much does switching on food sensing change what OSCILLIS eats in the next step?
The forecast uses the movement the simulator predicts from a snapshot with sensing on and
off. It weights where that movement would take mass by how much extra food the mass could
consume there. The studies froze these forecasts before measuring either feeding outcome.

For a state X, its response is `R(X) = X_on − X_off`, where each term is the fraction of
starting food eaten in one step. The target for a pair is `R(Y) − R(X)`. A positive gap means
the change is more favorable for Y, even if both states eat less with sensing on.
**No gap** predicts zero. **Equal feeding** (also called **equal-on**) assumes the two states
eat the same fraction with sensing on, so it predicts `−(Y_off − X_off)`. That baseline uses
the measured sensor-off outcomes; the flow forecast does not. MAE is the mean absolute
difference between the prediction and the observed gap.

| Study | Pairs | Forecast error (MAE, pp) | Registered baselines (MAE, pp) | Signs right |
| --- | ---: | ---: | --- | ---: |
| Constructed tiles | 12 | 0.000575 | no gap 0.002694; equal feeding 0.002022 | 11 of 12 |
| Reached states | 15 | 0.001724 | no gap 0.020551; equal-on 0.076899; food-only 0.023048; smooth 0.023966 | 15 of 15 |

pp means percentage points of the food present at the start (constructed tiles) or at the
checkpoint (reached states). Both studies passed their registered rules. On reached states
the forecast's error was 91.6% lower than predicting no gap, and it beat all four
alternatives on every pair.

What this does not show:

- **No threshold was identified on the constructed tiles.** Every site holds one of two
  states, so the forecast reduces to one constant, shared by all 24 layouts, times the mass
  the sensor moves onto dense, low-food sites. Any feeding curve with the same two-point
  weights gives the same forecast ([derivation](threshold_flow/independent/README.md#limitation-of-the-pullback-estimator-in-binary-worlds-derivation)).
- **The reached-state signs were easy.** All 15 gaps were positive, so any positive guess
  gets 15 of 15 signs. The forecast overshot every gap, by a factor of 1.03 to 1.22. The best
  constant chosen after seeing the outcomes, the median gap, has an MAE of 0.003213 pp; the
  forecast's is 46.3% lower.
- **The comparison weights are narrow.** The food-only and smooth weights predicted the wrong
  sign on every pair. Only the food-only weight ignores density; the smooth weight already
  depends on it. No other density-dependent weight was tested, so the result does not single
  out the feeding threshold.
- **Scope.** One step, one species (the OSCILLIS seed 442 configuration), food-sensing gain
  10 against 0, zero light. The 15 reached pairs come from three earlier experiments with
  five seeds each. The two states in each pair share a seed but are not matched on spatial
  patterns. All 30 use the same seed 442 configuration for the one-step comparison.
- The forecast is not a cheap statistic. It runs the engine's fixed brain and sensor weights
  twice per state.

The two original reports are preserved unchanged. Where they overstate or misstate, the notes
correct them and take precedence: [threshold notes](threshold_flow/NOTES.md) (the extra
measurement run, noise rounding, mechanism wording) and [reached notes](reached_flow/NOTES.md)
(best constant, smooth weight, shape of h', shared histories, post hoc history check).

## Which run is which

These kinds of evidence are easy to confuse, and they are not equally strong.

| Evidence | What it is | What it is not |
| --- | --- | --- |
| First scored measurement | For each study, one `--measure` invocation from the commit holding the frozen forecasts. Its `results/raw.json` is the only source of every scored number. | Local evidence of order, not public preregistration ([Provenance](#provenance)). |
| Threshold extra run | The threshold protocol says "no reruns". Before its report was committed, the measurement was run a second time from the frozen commit in a separate worktree. The report says it matched except for wall times; its output was then discarded. [Note 1](threshold_flow/NOTES.md#record-issues). | A departure from the literal protocol, not a compliant step. Not inspectable, since its output was not kept. It supplied no number. |
| Reached verification replay | The reached protocol allowed at most one verification replay after the results commit. It was run once, from a clean worktree at the forecast commit. Its record is kept and matches the first run in every non-timing field ([record](reached_flow/verification/README.md#one-verification-replay)). | Not a second sample or a replication: same inputs, same code. |
| Public replay | `study/replay_flow.py`, added for this public edition, regenerates both studies' forecasts and one-step measurements from tracked inputs and compares them with the tracked records. One completed run, after the study and in the environment below, passed all 25 checks ([record](#recorded-run)). | Software verification of the packaging, made after the study. Not the reached protocol's verification replay, not a new sample, not a replication, and not a rerun of the 300,000-step histories. |
| Post hoc ranking | Among seeds with the same history, the forecast ordered 57 of 60 seed pairs correctly ([check](reached_flow/NOTES.md#same-data-check-for-history-confounding)). | Chosen after the outcomes were known, on the same 30 states. Descriptive, not a test. |
| Fresh seeds | None reported. The proposed next test, new checkpoints of one history from fresh seeds with forecasts frozen before any step ([proposal](reached_flow/NOTES.md#next-discriminating-test-proposed-not-run)), is not part of this evidence. | Any fresh-seed result would need its own registration and report. |

Other recorded checks recompute forecasts or scores without measuring any new outcome: the
threshold [guarded forecast replay](threshold_flow/verification/forecast-replay.json) (12
forecasts matched with stepping disabled), the [threshold recount](threshold_flow/verification/recount.json)
and the two independent scorers.

## Provenance

- The commit IDs named in the study files (for example `6ce81f71`, `44ee794b`, `986ab4da`,
  `6a5ab401`, `d986667c`, `23237f8f`) come from a local repository. They record the order of
  work for someone with that history. They are not public preregistration.
- The public history starts from `8747b22a` and does not include that local history. The
  study files appear in later public commits with new IDs and packaging dates. Neither the
  public IDs nor their dates timestamp the original work.
- The public commits corresponding to the six local commits are `e9ce758c` (`6ce81f71`),
  `83aa29ac` (`44ee794b`), `5bf6bfad` (`986ab4da`), `09c611b6` (`6a5ab401`), `ce335009`
  (`d986667c`) and `00a213e2` (`23237f8f`). They let a reader find the frozen forecasts and
  first results in the public history; they are not preregistration.
- That the forecasts came before the outcomes rests on local Git order, the kept run logs
  ([reached first run](reached_flow/verification/first-run/)) and each runner's freeze guard,
  which replaced every transport and feeding step with a function that raises.

Local chronology, 19 and 20 December 2026, UTC:

| Time | Threshold-flow | Reached-flow |
| --- | --- | --- |
| 23:53 (19th) | Independent geometry checker and blind scorer, no outcomes (`53870c95`) | |
| 23:55 to 23:56 | Protocol and runner (`6ce81f71`), then 12 frozen forecasts (`44ee794b`) | |
| 00:00 | First measurement and report (`986ab4da`); the extra run came before this commit | |
| 00:06 to 02:02 | Checker merged, notes, independent scores and forecast replay recorded | |
| 02:17 to 02:18 | | Protocol and runner (`6a5ab401`), then 30 frozen forecasts (`d986667c`) |
| 02:19 | | First measurement (`23237f8f`) |
| 02:20 | | Independent checker committed on a separate branch (`1b5e82e5`), after the results; report (`30d1687f`) |
| 02:28 | | The one verification replay started |
| 02:29 to 02:52 | | Notes, verification record and post hoc history check |

## Where the 15 reached pairs come from

| Seeds | Experiment | X (ended with sensing off) | Y (ended with sensing on) | What X and Y share |
| --- | --- | --- | --- | --- |
| 51 to 55 | reversal | control | switch | 150,000 steps with sensing off; then Y switched on |
| 56 to 60 | pulse | never | always | the spawn state only |
| 61 to 65 | density | normal_off | normal_on | the spawn state only |

In the pulse experiment a third arm, not used here, shared the first 1,000 steps (sensing
on) with "always" and then turned sensing off. "never" ran from the spawn state with sensing
off throughout, so "never" and "always" did not share those first 1,000 steps.
The independent [archive certificate](reached_flow/independent/archive_certificate.json)
says "pulse share the first 1000"; that line is wrong for the pairs used here and is kept as
recorded.

All 30 states were 300,000-step checkpoints. The ten density states are under
`density/results/modal-61-65/`. The 20 reversal and pulse states, their `meta.json` files and
the matching lines of each archive's `SHA256SUMS` are under `study/reached_flow/inputs/`
([inputs README](reached_flow/inputs/README.md)). The histories that produced them are not
rerun anywhere here.

## Public replay

`study/replay_flow.py` with no arguments replays both studies, threshold first. For each it
works in a disposable temporary directory holding a real Git repository with only the
runner's inputs committed, so the study's own forecast and outcome are absent:

1. The unmodified runner runs `--freeze`. It must exit 0, write only the forecast, and the
   forecast must match the tracked one.
2. The replay then puts the original frozen bytes back in place of the regenerated file,
   commits them and runs `--measure` on that commit, so the runner's HEAD, clean-tree and
   frozen-blob checks run on real Git. It must write only `results/raw.json`, matching the
   tracked record.

For the 30 reached states, the replay serves the runner's `git show` requests for checkpoints,
metadata and checksum lists from [bundled files](reached_flow/inputs/README.md). Other Git
calls use the temporary repository. The replay needs `git` with support for `git init -b`
(tested with Git 2.47.3), not this repository's history.

Command for that verified setup, from the repository root on Linux, pinned to CPU 0:

```sh
env -u PYTHONPATH OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 JAX_PLATFORMS=cpu \
  taskset -c 0 uv run --offline --no-project --python 3.14.10 \
  --with 'jax==0.12.1' --with 'numpy==2.5.5' \
  env HOME="$(mktemp -d)" python -B study/replay_flow.py
```

Use a CPU this process may use in place of `0`. `--offline` works only when these packages
are already in the local `uv` cache; drop it to let `uv` download them. The empty `HOME` keeps
user settings out of Python. The original runs used the same Python, jax and numpy versions,
on CPU with 64-bit floats and one thread.

What it compares: every field, value and JSON type of each regenerated record, including
forecasts, digests, eaten amounts, gates, controls and scores. Only three kinds of field are
set aside, each after it is validated: timings (finite, non-negative numbers), the CPU
affinity list (nonempty, distinct non-negative integers), and the commit heads. The regenerated
forecast's `git.head` must be the temporary repository's HEAD at freeze time and the
measurement's `frozen_sha` its frozen commit; in the tracked records they must be the pinned
local commits. Other Git fields such as `git.dirty`, and the backend, 64-bit setting,
devices, versions and thread settings, are compared.

Exact equality has been verified only in the environment above. On another CPU, library build
or thread count the last bits of some floats may differ, and the replay would then report a
mismatch; exact floats are not promised elsewhere.

### Recorded run

On 20 December 2026 (UTC), after both studies were closed, the replay ran to completion
on Linux with `taskset -c 0`, `uv run --offline`, the pinned versions and an empty `HOME`, from
an export of the packaged files (commit `b3a762ee`) outside
any Git repository. It printed 25 checks, all PASS, and `OK: 0 failing check(s)`, with exit
0 and nothing on stderr: the pinned references, `git` on PATH, 11 checks per study, and the
inputs unchanged afterwards. In the same setup `study/test_replay_flow.py` ran 26 tests, all
passing. An earlier wrapped attempt was stopped by SIGTERM and gave no usable result.
This run checks the software and packaging; it is not one of the historical
runs in [Which run is which](#which-run-is-which).

Files it needs: `engine/`, `scripts/`, `outputs/species/SPECIES_001_OSCILLIS_genome.json`,
`study/` and `density/results/modal-61-65/`. A sparse checkout (not exercised for this guide):

```sh
git clone --filter=blob:none --sparse https://github.com/teal-sea/flux-lenia.git
cd flux-lenia
git sparse-checkout set engine scripts outputs/species study density/results/modal-61-65
```

The density directory holds 40 tracked files, 42970279 bytes (about 43 MB). The replay reads
only the ten `normal_off` and `normal_on` states, their `meta.json` files and `SHA256SUMS`.

A pass shows that the tracked records regenerate from the tracked inputs and code. It does
not show that the forecasts were frozen before the outcomes, and it is not independent
evidence for either result.

## Offline rescoring, no Git needed

These commands use only the tracked records. They were run from a copy of `study/` outside any
Git repository, on one core, before this guide was committed. Each took under a minute.
From the repository root:

```sh
# Threshold-flow: independent scorer (standard library only).
# Prints MAE forecast 5.75e-06, zero 2.69e-05, equal_on 2.02e-05 (fractions), 11 sign agreements.
s=study/threshold_flow
python3 -B "$s/independent/check.py" score --predictions "$s/frozen/predictions.json" \
  --raw "$s/results/raw.json" --noise 6.938893903907228e-18

# Threshold-flow: recompute the 12-pair selection and geometry, then the checker's tests.
python3 -B "$s/independent/check.py" geometry          # ends: matches committed geometry.json: True
python3 -B -m unittest "$s/independent/test_check.py"   # 12 tests, OK

# Reached-flow: independent scorer (needs numpy). --repo '' skips the local Git check.
# Prints verdict pass, added_value true and the five MAEs in pp.
r=study/reached_flow
uv run --no-project --python 3.14.10 --with 'numpy==2.5.5' python -B \
  "$r/independent/check.py" score --predictions "$r/frozen/predictions.json" \
  --raw "$r/results/raw.json" --repo ''

# Reached-flow: post hoc corrections and history check (standard library only).
python3 -B "$r/diagnostics.py" --check                  # diagnostics.json matches recomputation: True
```

With `--repo ''` the reached scorer reports `frozen_commit_check: not_verified_no_repo`;
every score and verdict matches the tracked [independent score](reached_flow/verification/independent-score.json).
Do not drop `--repo ''` in a public clone: the scorer would then look for the local forecast
commit `d986667c`, fail that gate and report `gate_failure`, although every error it computes
is unchanged.
The threshold scorer's output matches the tracked [score](threshold_flow/verification/independent-score.txt).
The comparison of the first reached measurement with its verification replay is a short
standard-library script in the [verification record](reached_flow/verification/README.md#one-verification-replay).

To check that the 30 tracked input states are the ones the forecasts were frozen on, compare
their file, meta and state digests with the frozen record (standard library only):

```sh
python3 -B - <<'PY'
import ast, hashlib, io, json, zipfile
from pathlib import Path

def payload(raw):
    # One .npy member: header, then little-endian float64 bytes in C order.
    v = raw[6]
    n = int.from_bytes(raw[8:10] if v == 1 else raw[8:12], "little")
    start = (10 if v == 1 else 12) + n
    head = ast.literal_eval(raw[start - n:start].decode("latin1"))
    assert head["descr"] == "<f8" and head["fortran_order"] is False
    return raw[start:]

frozen = json.loads(Path("study/reached_flow/frozen/predictions.json").read_bytes())
assert len(frozen["archive"]) == 30
for e in frozen["archive"]:
    p = Path(e["path"])
    if p.parts[0] in ("reversal", "pulse"):
        p = Path("study/reached_flow/inputs") / p
    raw = p.read_bytes()
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        state = hashlib.sha256(b"".join(payload(z.read(k + ".npy")) for k in "AGF"))
    assert hashlib.sha256(raw).hexdigest() == e["file_sha256"], p
    assert hashlib.sha256((p.parent / "meta.json").read_bytes()).hexdigest() == e["meta_sha256"], p
    assert state.hexdigest() == e["state_sha256"], p
print(len(frozen["archive"]), "inputs match the frozen file, meta and state digests")
PY
```

It reads the ten density states from `density/results/modal-61-65/` and the 20 reversal and
pulse states from `study/reached_flow/inputs/`, and it fails if one byte of an input changes.

## What needs the original local history

Some instructions in the study files only work with the local repository. They are kept as
recorded; use the public routes above instead.

- The Replay sections of both reports check out local commits (`44ee794b`, `d986667c`), and
  `run_reached.py` reads its inputs with `git show` from local archive commits (reversal
  `39e9cbdc`, pulse `da3a140e`, density `288df9ec`).
- The reached checker's `archive` command and the six archive tests in its `test_check.py`
  read those archive commits. Outside the local repository the other 19 tests run and the
  archive tests fail at setup. The runner's own test `test_archive_inventory_old_data_and_tamper`
  in `reached_flow/test_reached_flow.py` also reads them with `git show`.
- The reached scorer's frozen-commit check, run unless `--repo ''` is given, confirms that
  the local forecast commit holds the same predictions and no results file. In a public
  clone it fails and the scorer reports `gate_failure`.
- The archive certificate's settings parity is static: it compares source text and file
  identity across the local source commits; it does not run the engine.

What the public routes establish: the tracked inputs are the ones the forecasts were frozen
on, the scores follow from the tracked records, and the forecasts and one-step measurements
regenerate exactly in the verified environment. What they cannot establish: that the forecasts
were frozen before the outcomes, or how the 300,000-step histories were produced.
