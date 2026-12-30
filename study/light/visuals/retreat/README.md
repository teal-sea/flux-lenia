# Release or countersteer figures

Offline renderer for the scored `retreat-v1` screen. It reads saved observations only: no simulation, network or AI imagery. See the [animation](../../results/retreat/full/figures/switch.gif), [all 12 starts](../../results/retreat/full/figures/overview.png) and [findings](../../results/retreat/FINDINGS.md).

```sh
env -u PYTHONPATH -u PYTHONHOME OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1 \
  python -EsB -m study.light.visuals.retreat.render --input SCREEN --score SCORED/score.json --out NEW_DIR
```

Run from the repository root with NumPy, Pillow and the DejaVu Sans and Sans Mono fonts. `SCREEN` is the unpacked archive. `NEW_DIR` must be absent or empty, outside the archive. Exit status 2 means rejected.

## Fixed display

Chosen in code before scoring, so a striking case cannot stand in for all starts: seed 3103, first lamp north, all three species, `full` (release) against `reverse` (south lamp from step 1000). The shown case may be a miss or a broken body; it is shown anyway, with failed body checks marked. `overview.png` lists all 12 starts.

## Outputs

- `switch.gif`: 21 saved frames (every 100 updates), with lamp state and the travel chart drawn up to the current step. Frame hold times are for reading and are not physical time. The loop resets to t=0.
- `overview.png`: cohort decision counts, full-length travel charts, t=2000 densities and the 12-start table. Static alternative to the animation.
- `provenance.json`: digests of the manifest, payload receipt, score, displayed members, renderer and outputs, plus scales and software versions. No paths or timestamps.

## Reading the figures

- Density is whole density, restored as `grids[:, 0] * timeseries peak[0] / 255`. One linear scale per species covers both paths and all 21 frames. Brightness does not compare species.
- The full periodic 128 by 128 grid is drawn with north up, nearest neighbor, without recentering, cropping or temporal interpolation. Lamp bars are schematic on/off indicators, not the lamp field. The bar state is the input to the next update; at t=2000 it is the last one.
- Charts show tag-mass weighted whole material `travel` in cells, positive south (down), at all 101 samples. It is raw world-frame travel, **not** dark-subtracted; the dark control is the dashed line. All species share one axis.
- Table `R` is the protocol's dark-relative mirrored contrast for `full`. `extra N/S` is the reverse minus release change from t=1000 to 2000, signed toward the new away direction, for first lamp north or south.
- Decisions, contrasts and health come from `score.json`; curves and the body check times are computed with `score.py`'s own `measure`.

Local exploratory engineering criteria: not significance tests, not evidence of intent or navigation, and the 12 blocks are not independent replicates.

## Verification performed by the renderer

It runs `score.verify` on the archive (which requires the current checkout to match the manifest's source hashes), rejects smoke and `synthetic_fixture` records, rescores, and requires `score.json` to match (floats within 1e-9). Same archive, score and software give identical bytes.

Checks: `python -m unittest study.light.visuals.retreat.test_render`.
