# Saved observations: placement and mixing

These figures render three matched copies of start **2101**, under the **north lamp**, with sensing initially assigned to the **core**, **edge**, or **scattered arrangement 0** (`disp0`). Each assignment covers exactly 40% of starting mass. This is the fixed example already used in the audit, not a selection for an edge win. For this particular lamp, core closes more distance than edge. See the [findings](../results/fable/FINDINGS.md) for all starts and decisions.

## What the pixels mean

- Every panel shows the complete 128 × 128 dish, with identical orientation, extent and scale. Row zero is at the top. There is no following camera, recentering, cropping, warping or shape interpolation.
- Hue encodes the **current local fraction of sensitive material**: blue at 0%, pale at 40%, amber at 100%, with continuous piecewise-linear RGB transitions. This is not a permanent blue label on initially blind material. Sensitivity travels and mixes with the material.
- Brightness encodes total density as `sqrt(density / 5.40234375)`, using the same peak over all 15 displayed observations. There is no per-frame normalization or density cutoff. Pixels are enlarged with nearest-neighbor sampling. GIF palette quantization is the only additional color reduction.
- The small white ring marks the recorded lamp position, row 25.6, column 64. It is not a material particle or a rendered light-intensity field.
- `placement.gif` is five **discrete saved observations**, steps 0, 100, 200, 300 and 400. Each is held, never interpolated. Playback lasts 7.8 seconds: holds of 1.8, 1.2, 1.2, 1.2 and 2.4 seconds. The loop resets directly to step zero. This is a sampled comparison, not continuous simulation playback or real-time motion.
- `mixing.png` shows steps 0, 100 and 400. Its bottom numbers describe **all 12 starts**, not the single example above: mass in locations with 30–50% sensitivity at step 400, averaged within each start over lamp directions (and over three arrangements for scattered), then taking the median across starts. Values come directly from `audit/readout.json`. This band is descriptive and was chosen after scoring; it is not a success criterion.

The visual result is redistribution and mixing, not one intact swimmer being pulled by a few sensors. This example already contains multiple dense pieces before illumination. These images do not establish that light caused breakup.

## Rebuild offline

From the repository root, with **NumPy 2.5.2 and Pillow 13.0.0** (tested on Python 3.13):

```sh
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 \
  python -B study/light/visuals/render.py
```

The default reads `study/light/results/fable/raw/collect.tar.gz`, streams its nested `results.tar.gz`, and loads only the seven selected start/frame/record files. It does not unpack the archive onto disk, import the engine, rerun scoring, launch a machine or access the network. The script pins itself to one available CPU on Linux and uses Pillow's bundled default font, so no external font files are needed.

An already unpacked capture can also be used, with a relative path:

```sh
python -B study/light/visuals/render.py --screen path/to/screen
```

`--out path/to/output` redirects the three generated files for comparison without overwriting these assets. `provenance.json` records input hashes, versions, the fixed display scale and output hashes. Exact encoded bytes require the same dependency versions.

## Embed

In the root `README.md`:

```html
<img src="study/light/visuals/placement.gif" width="760" alt="Five saved steps of three matched copies of start 2101 under a north lamp. The same 40% sensing mass starts in the core, edge or scattered. Blue is zero local sensitivity, amber is full sensitivity and pale is 40%. The scattered copy mixes toward pale as the pattern redistributes into several pieces, not an intact swimmer.">
```

**Same starting pattern, same 40% sensing mass, different placement.** Five saved observations are held without interpolation. Scattered sensitivity spreads through the material. [Static comparison](mixing.png).

In `study/light/README.md`:

```html
<img src="visuals/mixing.png" width="760" alt="Core, edge and scattered sensing in matched copies of start 2101 at steps 0, 100 and 400, in fixed full-dish coordinates. Scattered sensitivity becomes more uniform. Across all 12 starts, median mass at locations with 30 to 50% sensitivity at step 400 is 26.8% for core, 28.6% for edge and 94.2% for scattered. This is mixing and redistribution, not intact steering.">
```

Colors show current local sensitivity, not permanent material identity. The dishes are one matched example; the bottom percentages summarize all 12 starts. See [the findings](../results/fable/FINDINGS.md) for averaging, controls and limitations.

## Visual acceptance

The final encoded GIF was decoded and checked at the opening, step 100 and closing samples; all five frames are distinct with the stated delays. The still and decoded GIF were inspected at 760-pixel scale and as 375-pixel-wide reductions. Core/edge placement remains distinguishable, scattered speckling becomes pale, and separate dense pieces remain visible. Labels remain inside their bounds. Small provenance text is secondary on mobile; the principal labels, legend, conclusion and percentages remain intelligible. The generator checks text bounds, matched starting-state digests, the 40% initial sensing mass and frame hashes against the archived records. Neither figure changes a score.
