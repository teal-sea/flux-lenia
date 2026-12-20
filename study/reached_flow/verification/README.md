# Independent scoring and replay of the reached-state forecast

Public readers: the replay recorded here was the one verification replay the protocol
allowed, run from the original local commits. For the public replay from tracked inputs and
for rescoring without Git, see [FLOW_REPLAY.md](../../FLOW_REPLAY.md).

**The forecast passed both frozen error tests on the original 15 pairs.** Its mean absolute error was 0.001724 percentage points of checkpoint food. The best registered baseline, no change in the feeding gap, missed by 0.020551 pp. All gaps had the same sign, so predicting the sign alone would have been easy. The forecast overshot every gap.

## What was checked

- Original protocol and scorer `6a5ab401`, forecasts `d986667c`, first measurements `23237f8f`, original report `30d1687f`. The [first run logs](first-run/) put the freeze after the protocol commit and the measurement after the forecast commit. The tests ran before the protocol commit and were repeated on the committed code. The earlier failed test launch lacked `/usr/bin/time` and ran no tests. Git order plus these logs is local evidence, not public preregistration.
- The [input list](archive-identities.json) matched all 30 archives read by the runner. Rebuilding the [independent archive certificate](../independent/archive_certificate.json) returned identical bytes. All 30 full states were distinct. The independent scorer at `1b5e82e5` was developed separately and integrated at `5c284db8`. Its commit follows the raw commit. It provides an independent computation, not a second precommitment.
- The [independent score](independent-score.json) verifies the forecast commit, recomputes responses from absolute eaten amounts and checkpoint food, and agrees with all five original mean absolute errors. Both verdicts also hold omitting any one pair (descriptive). [Runner tests](runner-tests.log): 14 passed. [Independent tests](check-tests.log): 25 passed. The independent scorer does not itself replay the engine.
- Separately checked all 60 scored arms against their inputs, the repeated arm, eight shifted arms, both zero-food values, the noise calculation and 27 measurement gates. The 15 pairs, not the controls, form the sample.
- The [current engine configuration check](config-comparison.json) compared `scripts.food_selection.build_run('SPECIES_001_OSCILLIS', seed, 'treat', True, 'per_channel', 3.0, 10.0)` for seeds 51 through 65 to seed 442. All nine parameter arrays, both bank arrays and the zero light field matched by shape, dtype and SHA-256 of C-order bytes. Config and food parameters matched the earlier forecast freeze. This only tests non-state inputs in the current engine. The run did not use any regenerated initial fields. Historical GPU trajectories were not reproduced.

## One verification replay

After the first raw commit, the coordinator ran the one allowed verification replay in a clean detached worktree at the forecast commit, with no pre-existing outcome file. [Command and exit](replay.status), [stdout](replay.stdout), [replay record](replay.json). This is the same sample, not a replication. The replay matched the [original](../results/raw.json) in **every non-timing field**, including every output state hash and every score. Both stdout files matched byte for byte.

Compare the saved records offline from the repository root, without running a new measurement:

```sh
python3 -B - <<'PY'
import json
from pathlib import Path
root = Path('study/reached_flow')
a, b = [json.loads((root / p).read_bytes()) for p in ('results/raw.json', 'verification/replay.json')]
for d in (a, b):
    assert set(d.pop('timing')) == {'wall_seconds', 'seconds_before_first_step'}
    d['controls']['repeat_first_X_on'].pop('wall')
    assert len(d['controls']['measurements']) == 69
    for row in d['controls']['measurements'].values():
        row.pop('wall')
assert a == b
print('Matched all non-timing fields')
PY
```

The [checker commands](../independent/README.md#replay) for archive reconstruction and the engine replay require access to the pinned source commits. Two source commits (`39e9cbdc` and `da3a140e`) are local and outside this branch's ancestry. The checks above on the two recorded result files do not require those source commits. The original measurements, forecasts and method are preserved unchanged.
