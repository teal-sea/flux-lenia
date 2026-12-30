# Replay the Flux Lenia intact-host study

From the repository root, with Python and NumPy already available:

```sh
python -B -m study.light.replay_intact
```

Verified with Python 3.13.5 and NumPy 2.5.2 on Linux. Exact score bytes can depend on the numerical environment, so try that combination if your run reports a byte mismatch. The replay needs no Git history, network, GPU, JAX, or simulation. It reads the saved observations, the checked-in scorer and its inputs, and writes only to a temporary directory. If you want to choose where that directory is created, set `TMPDIR` to an existing writable directory.

## What the archive shows

- **Smoke:** 27 records (one dark start and 26 split runs) checked the workflow. None count toward the scientific result.
- **Dark screen:** 9 of 62 starts passed the intact-body checks. Three of 31 species passed both starts and were admitted: `SPECIES_008_TENDRIL`, `SPECIES_016_NODULUS`, and `SPECIES_029_BIFIDA`.
- **Optical assay:** 156 records, made up of 12 split dark twins and 144 lit trials. All 36 immutable trials were evaluable, but none met the full intact-signal rule. No species/layout met the rule on both starts and in all three lamp directions.

| Lit arm | Intact and evaluable | Full rule passed | Best whole closure among intact and evaluable trials |
| --- | ---: | ---: | ---: |
| Immutable (only the sighted 40% receives the lamp) | 30/36 | 0/36 | +0.891375% |
| Full (both labels receive the full lamp) | 30/36 | 0/36 | +0.547367% |
| Dim (both labels receive 40% of the lamp) | 32/36 | 0/36 | +0.664195% |
| Fractional (both labels receive light scaled by the local sighted mass share) | 31/36 | 0/36 | +0.698705% |

Whole closure is the fraction of initial toroidal centroid-to-lamp distance closed by the endpoint. The table shows maxima, not dark-adjusted effects. It uses only trials with usable whole and blind track geometry and with both the lit path and its matched dark twin intact at every sampled step. The replay identifies the trial behind each maximum. The full rule also requires whole and blind closure above 5%, gain over the matched dark path above 1 percentage point, and positive projected travel and gain above 0.5 cells. See the [frozen protocol](intact/PROTOCOL.md) for all thresholds and the [screen score](results/intact/scored/score.json) for each trial, its matched control, and body failures.

Trials share species, settled starts, and dark twins. Layouts and directions challenge the same starts; the 36 trials per arm are not 36 independent samples. This exploratory result found no consistent intact optical signal in these hosts and conditions. It is not evidence that such a signal is impossible.

## What the replay verifies

The command checks the [outer collection](results/intact/raw/collect.tar.gz) and its nested results archive against pinned SHA-256 digests, requires the successful [collection receipt](results/intact/raw/collection.json) and archived `run.exit`, and checks the archive inventories and member paths before extraction. It scores smoke and screen separately with the checked-in `study.light.intact.score`, which checks the exact roster, provenance hashes, completion payload digests, and recorded observations. It then compares each regenerated `score.json` byte for byte with its own archived reference: the smoke score inside the collection and the checked-in screen score. A mismatch exits nonzero. The source archive and guest shell script are not executed or needed for replay.

This reproduces scoring from recorded measurements. It does not rerun or certify the dynamics; the quantized visualization frames are not the source of the full-precision body measurements.

Run the replay regression tests with:

```sh
python -B -m unittest -v study.light.test_replay_intact
```
