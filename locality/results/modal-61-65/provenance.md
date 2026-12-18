# What failed and what the records can verify

The simulation finished. The frozen return check did not pass. In [the design](protocol.md#design), the instruction was: “Check its digest against the earlier archived start as well.” The execution amendment calls trajectory and endpoint comparisons diagnostic. The requirement for exact **start** equality came from `verify-return.py`, line 95:

```python
    assert hashes['initial'] == archived(n), f'start {n} differs from archived density start'
```

Here `hashes` is the new record's state hash dictionary. `archived(n)` reads the earlier density record's initial hash and checks it against its committed copy. The verifier stopped at this line:

```text
AssertionError: start 61 differs from archived density start
```

It did not check the remaining seeds or write a success record. No new tolerance or replacement starts were used.

## Where the files came from

* `rejection-diagnostics.py` ran separately after the failure. It collected mismatches instead of stopping at one, ran the remaining checks, required mismatches on all five seeds, wrote `rejected.json` and exited nonzero. It cannot issue an acceptance.
* [verification/return.json](verification/return.json) is a compact post-run transcription of that rejection and the shutdown record. `sources_checked` counts the 14 source inputs, `files_checked` the 30 record files plus the probe record, batch log, audit log and audit result. These are counts from the original run, not the size of this package. The 20 full states are five starts and 15 endpoints. The 724 seconds include a 15-second allocation that ended before measurement, plus the 709-second study app.
* The [offline replay](README.md#recheck-the-comparison-from-the-repository-root) computes the state digests afresh from both archives. It checks all five mismatches, the three recorded start digests per new world, and the measurements. The [crosscheck](verification/crosscheck.py) reads saved arrays, not the post-run diagnostic. It does not rerun or replace the frozen verifier.

Both device records list `NVIDIA A100-SXM4-40GB`, JAX 0.11.1 and float64. The captured source hashes match for `reversal/run.py` and `reversal/batch.py`, including the founder construction, but differ for `engine/neural_field.py` and `engine/nutrient.py`. The new runner built states from the seeds. It did not load the [earlier saved states](../../../density/results/modal-61-65/README.md). Neither the identical device description nor the matching construction source establishes identical runtime behavior.

## Source fingerprints

These SHA-256 values identify the original files retained separately with the execution logs. They do not prove when those files were created. The full operational records contain machine and service identifiers and are not distributed here. The [protocol copy](protocol.md) adjusts links, drops a local revision and function name, and uses “initial” for the empty provision. The scoring rules are unchanged. `SHA256SUMS` covers the files in this directory, not the separate originals below.

| Original | SHA-256 |
|---|---|
| Study design | `1f635778a298002a2d82f2b9394473208fc13e3eb5760532846ec42462c13164` |
| Hardware amendment | `f70c33a29d317ed0980f0fb484a9278af0b2ae8f2acd47dc67d94c879297cdde` |
| `verify-return.py` | `31271fbff43bac4c4ec4c0337af1789398934cd5a28d5b421a1e4841963f830a` |
| Failure log | `6168ece07210d63b2b4ff2883c3508a1409d3029acf9215f1bb71c188dc6cc3c` |
| `rejection-diagnostics.py` | `f15df8d346808d435e83837755a12c2260008504c06ad4a957f38b7253479492` |
| `rejected.json` | `3385a36cf4dbbfdaa4920ec85b258f9ca20fe6384399eb1c4649e7e8e22112a1` |
| Shutdown record | `3765be09b78f388bbdb199e71b577276b930a7d7ec2d6143eb29482644f90e47` |
| Earlier device and probe record | `c7a3f5376d88d5471a6d60224dd4ae1fa4bbf3c85af720b9b5486c95a4e44e56` |
| Earlier source inventory | `6b7b35085b9cae39dbf903494f5237458f7cc5588a2165b60b2400076d451b51` |
| New source inventory | `56922c6d1fd27043a9a7dccdd039a9ab7c1f71aad369f19a1ab970ee6679b54d` |
