# PROTOCOL — flash lane (timed uniform flash on SYNTH_001)

FROZEN before any guest run. Question: can identical uniform illumination,
differing only in timing, produce persistent left AND right changes in
SYNTH_001, and timing-controlled convergence AND separation of two copies in
one shared dish?

## Engine and inputs (immutable)

- `engine/neural_field.py` 6fe4a90c (digest recorded per run, not asserted).
- `study/light/inputs/SPECIES_901_SYNTH001_genome.json` SHA256
  `b9f727129f10419652352e8028ebf30f13340bbef32f6877c3bffa2f30a55e5e`
  (asserted in preflight), `roster.json` SHA256
  `e70046b90eb13cfd948b8f3dcbf59f2bbfabdac5bc0ff19c3c51364d9e04b36f`
  (asserted). Food off (config `food_sense=0.0`, asserted), normal physics,
  x64, CPU. The engine is never modified; SYNTH_001 spawns with its frozen
  `spawn_peak=1.2`, `spawn_radius=20.0`, uniform zero genome (weight-space
  species), noise 0.25.

## Arms (screen; smoke is the same table truncated)

- 3 distinct starts S1/S2/S3: seeds 101/202/303 at (64,64)/(48,80)/(80,48).
  Every arm of a start runs from identical initial arrays (built from the
  same seed; equality enforced by digest in the scorer).
- Per start: 1 dark control; 8 flash arms, onset t in
  {32,72,112,152,192,232,272,312}, duration 8 steps, amplitude 1.0,
  spatially uniform (`light = 1.0 * ones`), so pulses are identical and only
  timing differs — early/late motion vs dark is covered by the onset grid.
- 1 sustained-uniform arm per start (on from t=32): the phase/time-shift vs
  sustained-steering contrast.
- Pair dish (actual two-body shared-dish test): copy A spawned at (44,44),
  run 96 steps alone in the dark (a different motion state), then copy B
  (seed 202) dropped at (84,84) into the SAME field; 288 shared steps; arms:
  pair dark + flashes at {32,96,160,224}. A neutral 2-channel dye rides the
  ACTUAL mass: each step the per-cell label fractions D/A_tot are advected
  by the engine's own per-channel reintegration scheme on the real A
  (`genome_transport="per_channel"` with `advect_genome` forced on for the
  label call only; the label is never an input to the dynamics). This makes
  each body's label mass conserved exactly, the per-site dye sum equal to
  the real mass, and the transport invariant to swapping the two labels —
  all three are asserted in the preflight chunk, and per-channel dye
  conservation is re-checked from the recorded series by the scorer.
- Horizon 384 (solitary), sample every 4 steps, frames every 32 steps.

## Measurements

Dye-tracked centroids with toroidal unwrapping (accumulated wrapped deltas),
net displacement and heading over the final 64-step window, radius of gyration
(cohesion), per-frame torus-joined connected-component counts for fission
(solitary: mass; pair: each dye image), toroidal body–body separation for the
pair. The scorer verifies the recorded step grid (every 4th step up to the
horizon) and the frame cadence before scoring, and reports early- vs
late-onset flash buckets (split at the median flash onset) with mean final
displacement vs the matched dark. All series recorded raw; scoring is
offline (NumPy/SciPy/Pillow, no JAX).

## Selection, win and invalidation rules (exact)

A start is valid only if its dark control moves (net displacement over the
final 64-step window ≥ 6 cells); otherwise it is reported `dark_immobile`
and excluded from claims.

A flash arm earns `persistent_turn` at a start only if ALL hold:
1. motion: its net displacement over the final 64-step window ≥ 8 cells;
2. no fission in the final 64 steps. Solitary: no frame with ≥2 significant
   mass components (each ≥10% of mass, live above 5% of frame max). Pair:
   each DYE image (red = copy A, green = copy B) must stay one significant
   component — two healthy separated bodies are NOT fission, a split dye IS;
   components touching opposite edges are joined across the torus; fission
   anywhere is reported;
3. not a time shift: after the best alignment of the flash track to the
   dark track over ±64 steps (sample shifts ±16), the residual RMSD
   stays > 3 cells — else it is classified `time_shift`;
4. signed turn vs the matched dark heading ≥ +10° or ≤ −10°, counted for
   `flash` arms ONLY: sustained-uniform arms are reported separately and
   never count toward turn verdicts. Both signs must appear within the SAME
   start; `turns_both_directions_repeated` needs both signs in the same
   start on ≥2 distinct valid starts with the same right/left flash-onset
   pair — if that timing pair differs across the repeated starts the flag
   `timing_pair_differs` is raised. Opposite signs occurring only on
   different starts is `turns_split_across_starts`: a flag, never a win.

Verdicts (discovery level, no replication claim of any historical score):
`turns_both_directions_repeated`, `turns_both_directions_single_start`,
`turns_split_across_starts` (flag only), `turns_one_direction`, `null`. Pair: convergence or divergence means |Δseparation(final) vs matched
pair dark| ≥ 8 cells on a non-fission arm; both directions are reported even
when null (`pair_both_directions` / `pair_one_direction` / `pair_null`).
`VALID_NULL` (exit 0) when nothing passes.

Invalid data (mass or dye drift beyond 1e-8 relative, non-finite series,
digest mismatch, non-identical initial arrays across arms) fails the run
(exit 3). Missing cases or unreadable plumbing exit 2.

## Deviations (deliberate, documented)

- No shot1-cold reference outputs exist in this tree, so spawn positions and
  the 96-step pair offset are our choice, fixed above.
- This lane has no directional lamp; the 0.05 fractional distance-reduction
  benchmark from the SPEC applies to lamp screens, not to uniform flashes.
- Fission is measured on 8-bit saved frames (threshold 5% of frame max),
  sufficient for ≥10% mass components; cohesion series carries the fine
  structure.
- Smoke is a truncated rehearsal (start S1, onsets 16/64, pair flash at 32);
  it is scored and rendered but excluded from all results.
