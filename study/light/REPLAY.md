# Replay the light study offline

From the release root (the directory containing `study/`):

```sh
python -B -m study.light.replay
```

Tested with Python 3.13.5, NumPy 2.5.2, SciPy 1.18.1 and Pillow 13.0.0. Have those dependencies available before going offline. No Git history, engine runtime, JAX, account, network access or system font is needed. The replay uses one numerical thread, less than 1 GB of RAM and less than 200 MB of temporary space. It uses `TMPDIR` if set, cleans its scratch directories, and exits nonzero on mismatch. The current directory and release files are not changed.

## What the command checks

It verifies the published SHA-256 of every `collect.tar.gz`, the `results.tar.gz` inside it, the two checksums' sidecars and archived `run.exit=0`. It checks actual record inventories, not just receipt counts. Archive extraction rejects unsafe paths, links, special files, duplicates and over-limit sizes. Four file pins are restored from the hash-verified Fable source package as bytes only. The only Python code executed is from the release tree, not the archives.

| Screen | Main | Smoke | Recomputed from saved observations |
|---|---:|---:|---|
| Fable | 372 | 31 | Frozen primary scorer: all four scored files byte-for-byte, 19 integrity checks and 108 matched identities. The independent checker consumes the fresh scores, and its audit JSON matches byte-for-byte. The descriptive readout also consumes fresh scores and matches byte-for-byte. |
| Flash | 35 | 6 | Frozen score Markdown and JSON match byte-for-byte; frame-based region counts and final pair separation differences are recounted. |
| Fusion | 192 | 40 | Frozen score Markdown matches byte-for-byte and all summary fields except `scored_at` agree exactly. Recomputes close-pair and far-control center diagnostics from saved series and frames. |
| Graft | 69 | 12 | Recomputes registered scores and checks from the 69 records; see lamp digest distinction below. Recounts partial-dose comparisons, whole and initially blind frame moments, and the same-metric full/native comparison. |

Smoke records are counted and covered by the archive checks, but are not rescored. The replay does not compare PNG or video bytes. The independent Fable checker runs its numerical checks without its font-dependent renderer. Fable score and audit comparisons are strict; if a platform gives different bytes, the command fails and shows the file and digests, rather than accepting a new threshold. The only diagnostic tolerance is an absolute `1e-12` for floating fields in the exploratory Fusion and Graft recomputations, with exact structure and discrete results. None of these are new simulations or independent replications.

**Graft lamp digest distinction.** The frozen scorer rejects locally regenerated Gaussian values if their bytes differ from the original guest's. On the tested CPU the largest difference was `1.11e-16`. The replay reports that gate as failed when it fails; it does not edit the scorer or declare a matching native run. It separately hashes the published exact fields against all 69 records (65 directional and four uniform/dark) and verifies that the scores and every other frozen check match. The local-regeneration gate and its validity consequence are then excluded only from the score comparison, not from the record of what failed. The original guest replay and operational claims are historical evidence, not rerun here.

## Source provenance

The protocols and source manifests record local, pre-run freezes. Their commit identifiers are provenance, not public checkout targets. The protocols, measurements and scores were published together, so this repository does not establish an independent public pre-run timestamp. The original execution restrictions describe the experiments, not availability of the resulting data.

For the manifest entry `study/light/ops/guest_run.sh`, use the archived [discovery wrapper](results/discovery-guest.sh) for Flash, Fusion and Graft or the [placement wrapper](results/fable/raw/guest_run.sh) for Fable. These are historical execution scripts, not replay instructions. The offline command uses neither a cloud controller nor a new simulation.

## Registered Fable results

- Material: no; 85/108 lamp tests, 16/36 layouts, and 5/12 starts passed.
- Intact movement: no; only 1/12 starts was suitable and none passed.
- Placement: yes; edge beat core in 11/12 starts, median +5.379 percentage points.
- Dimming: no; scattering beat dimming in 2/12 starts, median -1.622 percentage points.

The command prints the actual results from its fresh score. The trials, including multiple lamps and layouts, are paired within twelve starts. These results show redistribution, not towing an intact body.

## Tests

```sh
python -B -m unittest study.light.test_replay
```

The unit tests distinguish a changed outer archive, a changed inner payload, a false terminal success claim, and unsafe archive entries. The replay command prints the outer and inner SHA-256 for each screen and the hashes of the Fable score, audit and readout files it reproduced.
