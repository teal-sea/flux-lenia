# Mirrored lamps, material marks, release and countersteering (`retreat-v1`)

Frozen before any run of this roster. The pilot on seeds 3101 and 3102 was retrospective and is
not evidence here. No variations, training, food, engine changes, earlier study changes, adaptive
reruns or publication. The earlier forward-approach rule is unchanged. This measures externally
directed retreat. It does not measure intent or general navigation.

## Roster

- Species: `SPECIES_008_TENDRIL`, `SPECIES_016_NODULUS`, `SPECIES_029_BIFIDA`.
- Screen: seeds 3103, 3104, 3105, 3106 for every species: 12 paired host-start blocks with a
  repeated seed structure. No selection or replacement. Failed darkness stays in the denominator.
- Screen timing: 360 updates of dark settling, then 2,000 updates, half at 1,000, sample every 20
  updates including time 0, frame every 100.
- Smoke: seed 3198 (never scored), settle 20, half 40, 80 updates, sample and frame every 20.
  Smoke is an integrity rehearsal. It can never produce a scientific pass.
- Same formulation in both modes: x64, 128 by 128 grid with y increasing southward, three native
  channels, the engine's random generator, pinned `pN` and `pS` lamp bytes.

## Start and arms

The settled state is split once with `intact.common.split_start(a, 'scattered', seed)` into a
marked lane (index 0, 40% of mass) and an unmarked lane (index 1, 60%), also in darkness. Optical
identity is fixed. Motion senses the total field. Layout and feedback do not change after the split.

Each start has exactly nine paths: `dark` (no first lamp) and `full`, `dim`, `immutable`,
`reverse`, each with first lamp `pN` and `pS`. Gains are (marked, unmarked) for transition
t to t+1:

| arm | t before half | t at or after half |
| --- | --- | --- |
| dark | 0, 0 | 0, 0 |
| full | first lamp 1, 1 | dark |
| dim | first lamp 0.4, 0.4 | dark |
| immutable | first lamp 1, 0 | dark |
| reverse | first lamp 1, 1 | opposite lamp 1, 1 |

`reverse` matches `full` exactly through half and branches from that state. Dark is shared, and
every comparison is paired within a start. Uniform dim is an intensity-matched comparison, not
permanent blindness.

## Instrument

- Three passive origin bands, not instantaneous masks. North, middle and south are thirds of the
  cumulative initial total mass, ordered in unwrapped rows about the initial center, with a
  fractional boundary row. The same row shares apply to both optical classes and all channels.
- Each tracer moves with its own class and channel using exactly the same conservative weights.
  Tags are never read by the dynamics and are propagated separately from the physical state.
- `travel` is the additive unwrapped mean material displacement in y per optical class and band,
  accumulated as the mass-weighted dy before transport at each update. Bilinear transport gives
  this expected displacement exactly on the lifted lattice. Positive is south. Units are cells.
- Distinct diagnostics: whole and unmarked (blind) circular centers from the samples, and the 10th,
  50th and 90th percentile y positions of whole density with subcell interpolation and a fixed cut
  opposite the initial body center. `q_y` is given in the coordinate unwrapped at that cut, so
  q10 <= q50 <= q90. These percentiles are not tagged particles.

## Measurements

Whole, band and class travel are means of `travel` weighted by initial `tag_mass`. For each start,
with N meaning first lamp `pN` and S meaning `pS`:

- D_N(t) = travel(N, t) - travel(dark, t)
- D_S(t) = travel(dark, t) - travel(S, t)
- R(t) = (D_N + D_S) / 2

Positive means away from the lamp relative to darkness. A slower approach without darkness is never
called actual retreat: "world-frame away" means travel(N) > 0 and travel(S) < 0. Median motion is
q50(t) - q50(0), contrasted against dark in the same way.

A circular center series is invalid if, for whole or unmarked, any y moment magnitude is below 0.2
or any y increment between samples is at least 32 cells in magnitude. A path is **healthy** only if
`body_report(samples, split=True)` is empty at every sample (101 on screen) and both circular
series are valid. Health is also shown through t = 400, 1,000 and 2,000. A broken or unhealthy arm
cannot support a pass. An unhealthy dark control makes that start untestable; it is counted
separately and remains in the denominator of 12.

## Decisions

Four levels are decided per start and counted out of 12. Each level needs at least 10 of 12 for
cohort support. If fewer than 10 starts have a healthy dark control, no level is established
(insufficient intact controls); all signs, contrasts and breaks are still reported as descriptive.

1. **Full directional bias.** Dark and both `full` paths healthy; D_N(1000) > 0 and D_S(1000) > 0.
2. **Full sustained material push.** Level 1, and:
   - each lit whole travels away in the world frame to t = 1,000;
   - R(1000) >= 1 cell, R(1000) > R(400), R(2000) >= 0.8 R(1000);
   - each whole-origin band has R_band(1000) >= 0.5 R(1000) and R_band(2000) > 0;
   - both mirrored median motions relative to dark point away (strictly) at 1,000 and 2,000.
   Band spread (maximum minus minimum R_band) is reported. This is not a rigid-body claim.
3. **Minority transfer.** The same start passes level 2, and:
   - dark and both `immutable` paths are healthy;
   - whole and unmarked D_N(1000) > 0 and D_S(1000) > 0;
   - whole travels away in the world frame to 1,000 for both lamps;
   - immutable whole and unmarked R(1000) are each at least 0.4 times the `full` whole R(1000);
   - each of those two retains R(2000) >= 0.8 of its own R(1000);
   - each unmarked-origin band has R > 0 at 1,000 and 2,000.
   Dim and immutable paired differences and the gaps between them are reported separately.
4. **Full countersteer.** Separate from retention. Dark, both `full` and both `reverse` paths
   healthy, and level 1. For each first lamp, with the new away direction being north after `pN`
   and south after `pS`, comparing travel at 2,000 against travel at 1,000, all strictly:
   - `reverse` whole moves in the new away direction in the world frame;
   - `reverse` whole change minus the same-prefix released `full` change has that sign;
   - each of the three material bands has that sign for `reverse` change minus `full` change.

The first failed component of each level is reported per start, with every component.

Thresholds are prospective engineering targets inspired by earlier observations. They are not
significance tests, not the old approach gate and not a regrading of earlier work. No claim of
navigation, of formal testing or of independence across hosts follows from them.

## Archive and integrity

`python -m study.light.retreat.score --input DIR --out DIR` writes `score.json` and `summary.txt`.
It returns nonzero only for an invalid archive. An honest miss or an insufficient number of intact
bodies is a valid result.

Layout: `manifest.json` (exactly `retreat.common.manifest(mode)`), `complete.json`
(`records`, `payload_sha256`), `starts/{species}__{seed}.npz` (`a`, float64, unsplit),
`records/{id}.json` and `frames/{id}.npz` (`grids` uint8 (F, 2, 128, 128), `steps`), with
`id = {species}__{seed}__{arm}__{first or off}`. No other files. At most 200 MB per mode.

Tolerances: physical mass relative 1e-10; tag mass relative 1e-9; tag sum against state absolute
1e-9; tag minimum at least -1e-10; physical minimum at least 0; input error at most 1e-12; one-step
error at most 1e-10. Input and one-step errors are required at t = 0, half - 20, half and the last
block; they may be null elsewhere. Every block records a digest of its two applied input fields,
which the scorer rederives from the pinned lamps and the schedule. Block state digests and samples
of `reverse` and `full` must agree through half. Smoke records also need `switch_verified: true`.
Nothing non-finite is accepted.

What the scorer cannot rederive offline: the state digests after time 0, the travel values, the
percentile values and the error scalars are the runner's measurements. They are checked for shape,
bounds and agreement between paired paths, not recomputed, because the scorer does not simulate.
