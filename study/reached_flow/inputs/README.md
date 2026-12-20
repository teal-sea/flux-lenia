# Bundled reached-state inputs

The reached-flow test reads 30 archived checkpoints (15 same-seed pairs, step 300000).
Ten pairs came from two historical runs whose commits are not in this repository's public
history. This folder bundles exactly those 20 checkpoints and their 10 `meta.json` files,
byte for byte, so the inputs can be checked without access to private Git history.

| Seeds | Group | X (sensing off at end) | Y (sensing on at end) | Where the files are |
| --- | --- | --- | --- | --- |
| 51..55 | reversal | `control.npz` | `switch.npz` | `inputs/reversal/results/modal-51-55/` |
| 56..60 | pulse | `never.npz` | `always.npz` | `inputs/pulse/results/modal-56-60/` |
| 61..65 | density | `normal_off.npz` | `normal_on.npz` | already public at `density/results/modal-61-65/` (not copied here) |

Each bundled group keeps its original layout, `records/{seed}/{arm}.npz` and
`records/{seed}/meta.json`. Its `SHA256SUMS` holds the 15 lines for those files copied
unchanged, in their original order, from the full archive `SHA256SUMS`. Nothing else from the
archives is included: not the unselected arms (`fork`, `initial`, `pulse`), frames, series,
logs, run identifiers, viewers or reports.

Each `.npz` holds three float64 arrays, `A` (3, 128, 128), `G` (9, 128, 128) and `F`
(128, 128), stored uncompressed, 1704660 bytes. The state hash used by `meta.json` and by
the runner is SHA-256 of the C-order little-endian bytes of `A`, then `G`, then `F`.

## Shared history within a pair

- Reversal: both arms started from the same state at step 150000, reached with sensing off
  (`meta.json` `start_sha256` equals `fork_sha256` for both). Y then had sensing switched on.
- Pulse: `never` and `always` share **only the spawn state**. `never` ran from spawn with
  sensing off. `always` continued from the step-1000 fork state, which was reached with
  sensing on. They did not share the first 1000 steps. The unused `pulse` arm branched from
  that same on-history fork.
- Density: both arms started from the spawn state (`start_sha256` equals `sha256.initial`).

## How to check

From the repository root, the checksum lists:

```sh
(cd study/reached_flow/inputs/reversal/results/modal-51-55 && sha256sum --strict -c SHA256SUMS)
(cd study/reached_flow/inputs/pulse/results/modal-56-60 && sha256sum --strict -c SHA256SUMS)
(cd density/results/modal-61-65 && grep -E 'records/6[1-5]/(normal_off\.npz|normal_on\.npz|meta\.json)$' SHA256SUMS | sha256sum --strict -c)
```

Each command should print 15 `OK` lines. Then all 30 inputs against the runner's input list
[`../verification/archive-identities.json`](../verification/archive-identities.json) and the
state hashes recorded in each `meta.json` (NumPy only, no engine):

```sh
python3 -B - <<'PY'
import hashlib, io, json
from pathlib import Path
import numpy as np
rows = json.loads(Path('study/reached_flow/verification/archive-identities.json').read_text())
assert len(rows) == 30
for r in rows:
    p = Path(r['path'])
    if not p.parts[0] == 'density':
        p = Path('study/reached_flow/inputs') / p
    raw = p.read_bytes()
    assert len(raw) == r['bytes'] and hashlib.sha256(raw).hexdigest() == r['file_sha256'], p
    with np.load(io.BytesIO(raw), allow_pickle=False) as z:
        assert sorted(z.files) == ['A', 'F', 'G'], p
        d = hashlib.sha256()
        for k in 'AGF':
            d.update(np.ascontiguousarray(z[k], dtype='<f8').tobytes())
    assert d.hexdigest() == r['state_sha256'], p
    meta = json.loads((p.parent / 'meta.json').read_text())
    assert meta['seed'] == r['seed'] and meta['steps'] == 300000, p
    want = meta['end_sha256'][r['side'] == 'Y'] if 'end_sha256' in meta else meta['sha256'][r['arm']]
    assert want == r['state_sha256'], p
print('30 inputs match file hashes, sizes, state hashes and meta.json')
PY
```

The same file hashes, state hashes and `meta.json` hashes also appear in
[`../frozen/predictions.json`](../frozen/predictions.json) (`archive`) and in the independent
[`../independent/archive_certificate.json`](../independent/archive_certificate.json) (`states`).

## Provenance

The `source` commits in `archive-identities.json` (`39e9cbdc` reversal, `da3a140e` pulse,
`288df9ec` density) and the original paths are identifiers of the local originals. They are
recorded so the bundled bytes can be matched to them; they are not needed to run the checks
above and are not expected to be fetchable. The density commit's files are byte identical in
public `main` at `8747b22a`. `run_reached.py` and `independent/check.py` still read the
originals with `git show`, so they need those commits. The bundled copies are for checking
and for the portable replay, `study/replay_flow.py`, which serves those reads from this
folder ([public replay](../../FLOW_REPLAY.md#public-replay)).

## Limitations

- The checks prove the bundled bytes equal the archived inputs the runner used. They do not
  reproduce the historical GPU trajectories that produced those states.
- The SHA256SUMS lines and `meta.json` labels were written by the historical runs; they are
  carried over, not re-derived.
