# Intact-host visual evidence

GitHub-native figures rendered offline from the public nested raw archive and scored JSON. No simulation, external assets or network access. The animation shows morphology and actual saved positions, not evidence of steering.

## Files and embedding

- `hosts.gif`: 760 x 1130, five observations, 7.2-second loop. Opening frame held 1.2 seconds, each intermediate observation 1.2 seconds, endpoint 2.4 seconds. The loop resets directly to t=0. No interpolated frames.
- `overview.png`: 760 x 890, static result summary and reduced-motion alternative.
- `render.py`: offline generator, NumPy 2.5.2 and Pillow 13.0.0. Uses Pillow's bundled scalable font, no system font dependency.
- `provenance.json`: source and output SHA-256, exact archive members, rendering choices, and JSON-sourced measurements.

Use a width of 760 with responsive max-width. At 380 CSS pixels, host identities, treatment labels and the result remain readable. Fine-print measurement captions are supplemental to this text.

Suggested alt for `hosts.gif`:

> Five saved observations at steps 0, 100, 200, 300 and 400 compare Tendril, Nodulus and Bifida. Left: a permanent sighted minority comprising 40% of initial mass receives the pS lamp while blind material receives zero light. Right: the matched split-dark twin receives zero light in both labels. Whole density changes shape in fixed coordinates, without obvious directed travel. All pairs use seed 3101 and scattered layout, chosen post hoc for display. Endpoint whole-body closure is Tendril +0.778% versus -0.162%, Nodulus -0.606% versus +0.425%, and Bifida +0.257% versus +0.123%. These are examples, not the best trials or proof of steering.

Suggested alt for `overview.png`:

> Intact is not steering. Cue-on density images show Tendril, Nodulus and Bifida. Thirty of 36 immutable trials passed the sampled body checks, but none met the intact-signal rule. Best intact whole-body approach was 0.8914% for permanent 40% sighted material and 0.5474% for full light, both far below the required greater-than-5% closure. These maxima come from different trials and are not a matched comparison. The full rule also requires blind closure, gain against dark, and projected travel. This exploratory miss does not establish that steering is impossible.

## Selection and scientific limits

The display selection is explicitly **post hoc**, not protocol-selected: all three admitted species in protocol order, first registered seed 3101, scattered layout, pS direction. The same choice is applied to every species; there is no per-species winner selection. Dark records use `dark__off` filenames and JSON `lamp: null`. The left column is `immutable__pS`, not full, dim or fractional light. Both columns show whole density, not a color map of sighted versus blind material. All selected immutable comparisons and their dark twins passed the sampled intactness gates.

Overview maxima are intentionally labeled post hoc and unpaired. The immutable maximum is Tendril / 3101 / edge / pW; the full maximum is Nodulus / 3101 / edge / pW. The bars share a linear zero-to-5% scale; the rule is strictly greater than 5%, not greater than or equal. The maxima are computed only among comparisons passing both treatment and matched-dark body gates. All measurements and claims come from `score.json` or per-record JSON, never from image pixels.

The full signal rule requires both whole and blind closure >5%, gain over the matched split dark >1 percentage point, positive projected travel and projected gain each >0.5 cells, valid geometry and sampled intactness. Consistency additionally requires both starts in all three directions. Thirty of 36 is a trial-level sampled-body count, not a claim about continuous intactness or independent replicates. Body checks occur every 20 steps; visualization observations are only every 100 steps. Sub-cadence changes are not excluded.

## Image semantics

Read `collect.tar.gz` in memory, then its `results.tar.gz` member, then only the named `screen/records` and `screen/frames` members. No extraction to the repository. Restore every saved field at every frame using `uint8 / 255 * timeseries[t].peak[field]`. Do not reuse the whole-field peak for blind density. Only restored whole density is drawn.

Each species uses one fixed linear intensity scale, the maximum whole-density value across both displayed arms and all five observations. This scale is recorded in provenance and does not change over time or between matched arms. Different species have different density scales, so brightness is not an interspecies mass comparison. All views show the complete 128 x 128 grid with x right and y down. Enlargement uses nearest-neighbor pixels. There is no crop, recentering, smoothing, fictitious trajectory, centroid tracking or temporal interpolation. The warm accent encodes the treatment label and summary bars, not a physical field.

## Rebuild offline

From the repository root, with the two public inputs present and the pinned dependencies installed:

```sh
env -u PYTHONPATH -u PYTHONHOME OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 python -EsB study/light/visuals/intact/render.py
```

For an isolated build, pass `--root /path/to/checkout --out "$TMPDIR/intact-rebuild"`. The root only needs these two inputs:

```text
study/light/results/intact/raw/collect.tar.gz
study/light/results/intact/scored/score.json
```

The generator checks scientific status, exact admitted roster, frame dimensions/dtype/times, treatment labels, and equality of initial matched states. It restores both saved fields correctly even though only whole density is displayed. It verifies the 30/36 body count and zero signal count from the scored records. Rebuilds with the same dependencies are byte deterministic. No current time or absolute path enters generated output.

## Acceptance

Decoded opening, middle and end frames were inspected side by side at 380px mobile width. All three forms and both treatments remain visible, without overlapping or clipped labels. The overview was inspected at 760px and 380px. The tiny movement is deliberately not magnified: visible internal change is not presented as directed travel. The static overview carries the result without requiring animation. Deterministic reconstruction is checked against a second output directory using only copied public inputs, including the still-nested raw archive.

[Read the findings](../../results/intact/FINDINGS.md) · [Verify the scores offline](../../REPLAY_INTACT.md)
