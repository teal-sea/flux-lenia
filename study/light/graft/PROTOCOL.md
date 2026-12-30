# PROTOCOL — graft lane (frozen before any run)

Question (study/light/SPEC.md, Q3): *how small a light-responsive region
steers an otherwise blind SYNTH_001?* The intervention is an engineered
**gate on the local light input**, a field carried **with the mass** — never
a genome transplant. All numbers below are encoded in
`study/light/graft/helpers.py` (single source of truth); this file is the
human rendering. Frozen: no arm, threshold, horizon or rule changes after the
first smoke. Deviations are listed at the end.

## Engine and inputs (immutable, verified by SHA256)

* Engine `engine/neural_field.py` at flux-lenia `6fe4a90c…` (unmodified, no
  imports of other lanes, engine files are read-only for this lane).
* Host: `study/light/inputs/SPECIES_901_SYNTH001_genome.json`
  (SHA256 `b9f727129f10419652352e8028ebf30f13340bbef32f6877c3bffa2f30a55e5e`),
  roster `study/light/inputs/roster.json` (SHA256 `e70046b9…`). The runner
  aborts if either digest mismatches the SPEC pin.
* x64 on CPU, food off (asserted from the species config), normal engine
  physics, JAX CPU; run on the private guest only. No local simulations.

## Mechanism

`light_eff(x) = lamp(x) · gate(x)`, fed to the engine's own `sensorimotor`
as the light feature. `gate ∈ [0,1]` is the local **fraction of light
responsiveness**; it is transported with the mass by the engine's
reintegration scheme (`genome_transport="per_channel"`, mass branch
bit-identical), conserving `Σ A_tot·gate` exactly, so `A_tot·gate` measures
the grafted mass (the gate doubles as the dye). A neutral tag dye rides the
identical transport and never enters the dynamics (label invariance). The
mass/genome update is the engine's own `reintegrate` under the species config,
so:

* **0% dose must equal the actual dark control**, bit for bit
  (gate ≡ 0 ⇒ light input ≡ 0).
* **100% dose must equal the native lamp run**, bit for bit (gate ≡ 1 on all
  mass ⇒ light input ≡ lamp wherever mass exists).
* At 100% no blind host remains: blind-mass metrics are recorded as null and
  the scorer falls back to the dense body; nothing divides by zero.
* Sham (same region selection and transport, gate values zeroed) must equal
  the dark run — the surgery itself cannot perturb.

## Start state, horizon, timing

* Spawn as discovery does: centre (64, 64), zero genome vector, species
  spawn parameters from the genome JSON (radius 20.0, peak 1.2, seed 101).
* Settle **dark** with the engine's own compiled rollout (smoke 120 steps,
  screen 360). The settled snapshot is the single **matched start state**
  for every arm (same arrays; digest recorded and cross-checked).
* Assay: **400 steps** (screen; smoke 200), sampled every 20 steps; frames
  (A_tot + gate, float16) every 100 steps (smoke 50) plus the final state in
  float64 for the identity checks. Static lamps throughout (established
  static-lamp assay; this does not test following a moving light).
* Lamps: `World.set_light` defaults (σ=26, amp=1) at the three established
  probe placements — pN (0.20, 0.50), pS (0.80, 0.50, reversal of pN),
  pW (0.50, 0.20) — fractions of the dish side.

## Arms

Doses are **exact fractions of TOTAL mass**: 0, 1, 2, 5, 10, 20, 40, 100 %.
Ordering is computed within live cells first (engine brush threshold, A_tot >
2 % of peak): `core` nearest the live-mass circular centroid ascending,
`edge` farthest first, `dispersed` seeded shuffle (seed 20261229); tail
sub-threshold cells follow only if the target exceeds the live mass (never
reached by the protocol doses). The **last selected cell is partial with an
attenuated gate value w = (target − mass_before)/cell_mass**, so the gated
mass equals dose × total mass exactly; the true achieved fraction
(gated/total) and the partial weight are recorded and verified by the
scorer. 0 % yields an empty gate (dark), 100 % an all-ones gate on every
cell (asserted; native), and an empty field yields an empty gate (no host).

**Routing (0 %/100 % pass in principle).** Arms whose gated light field is
exactly a plain light field run through the engine's own compiled `nf.step`,
same as dark/native: 0 % → light 0 (≡ dark), 100 % → light = lamp (≡ native).
The identities therefore hold by construction (x·1 = x and x·0 = 0 bitwise in
float64), and the scorer still compares the recorded final states pairwise.
Partial-dose, sham, frozen, no-direction and paired-dark arms use the
composed gate pipeline (engine sense/flow/transport plus a second
mass-identical `reintegrate` carrying the passive rows with the mass).

Screen (69 cases): per placement p ∈ {pN, pS, pW} — d000, d100, and
{d001,d002,d005,d010,d020,d040} × {core, edge, dispersed}; plus dark; native
(engine step) at each placement; sham (20 % core, pN, zeroed gate); frozen
(20 % core, pN, gate **not** transported with the mass; its gated mass is
deliberately not conserved and excluded from the dye check); no-direction
controls under spatially-uniform light (lamp-field mean): nodir_d020_core
and nodir_d100; and ONE compact **paired dark**: all 18 (dose, layout)
selections transported together as passive tracers under the exact
per-channel advection, lamp off — the matched blind-control displacement of
both the would-be graft material and the corresponding host material
(computed directly from tot·(1−row) at sample time), per dose/geometry,
without one dark run per arm.

Smoke (12 cases, short: settle 120 / assay 200): d000_pN, d100_pN,
d010_core_pN, d010_edge_pN, d010_disp_pN, d020_core_pS (reversal),
sham_d020_core_pN, frozen_d020_core_pN, nodir_d020_core, dark, native_pN,
paireddark — one case of every mechanism, scored and rendered, **excluded
from all results**.

## Metrics (per sample; toroidal, unambiguous)

Mass and per-run mass trace; gated (dye) mass; blind and gated circular
centroids and their distances to the lamp; dense body (largest 4-connected
periodic component, engine blob thresholds 0.08 rel / min area 12) with its
mass, centroid and gated fraction; mixed cells (0.1 < gate < 0.9 on live
mass) and gated↔blind blob contact (**detachment**); mass-weighted RMS
radius about the centroid (**internal cohesion**); concentration/occupancy;
dense-body path length and speed. The blind host, the grafted tissue and
the dense body are always scored separately.

## Selection / win rule (frozen)

The established **fractional distance reduction** toward each static lamp:
`approach = (d₀ − d_T)/d₀` with toroidal distances; benchmark **> 0.05
separately for each placement**. For dose×layout, steering is established
iff for **every** placement the blind host's approach (dense body at 100 %)

1. exceeds 0.05,
2. beats the matched blind control (d000 at that placement),
3. the **original blind host's displacement** toward that lamp beats the
   **corresponding host material's displacement in the paired dark**
   (selective contrast on the host material, not just the full body),
4. the graft is still attached to blind mass (no detached patch),
5. no spreading (blind RMS radius ≤ 1.5× initial, concentration ≥ 6,
   occupancy ≤ 0.45),
6. dense body mean speed > 0.02 cells/frame (real motion, not smearing).

Without the paired dark the selective contrast cannot be evaluated and the
verdict fails closed (not established). No monotonicity across doses is
assumed; the dose table is read as a grid.

## Invalidation (exit nonzero)

Missing or failed case records; digest mismatch vs SPEC pins or vs the
archive files; non-finite values; mass drift > 1e-6 relative; gated-mass
(dye) conservation > 1e-9 relative (frozen arm excluded by design); any dose
arm whose gated mass is not the exact target fraction of total mass
(> 1e-9); non-identical matched starts; 0 % ≠ dark, 100 % ≠ native, sham ≠
dark, paired dark ≠ dark beyond 1e-12; lamp field not matching its
recomputation. A valid null exits 0.

## Budget and execution

Up to 6 spawn workers, each pinned to a **single CPU** (explicit
`sched_setaffinity` per worker, chosen from the allowed set, BEFORE any JAX
import; one thread per worker via env pinning at module top). JIT reused
across cases (3–4 compiles per worker). Target screen < 900 s, ceiling
2400 s. Raw records only (< 100 MB compressed per lane), flushed progress,
frames compressed. Score offline without JAX (NumPy/Pillow). Guest expiry
3300 s; raw returns land before screen scores.

## Replay

```
python -m study.light.graft.run   --mode smoke  --out SMOKE_DIR  --workers 6
python -m study.light.graft.score  --input SMOKE_DIR  --out SMOKE_DIR_scored
python -m study.light.graft.run   --mode screen --out SCREEN_DIR --workers 6
python -m study.light.graft.score  --input SCREEN_DIR --out SCREEN_DIR_scored
```

## Documented deviations

1. **Composed step.** The assay step calls the engine's own
   `perceive/sensorimotor/flow_field/reintegrate` in the engine's order; the
   only addition is `lamp → lamp·gate` on the light input plus the second
   mass-identical `reintegrate` transporting gate/tag. The 0 %/100 %/sham
   identities verify bit-equality with the engine's own compiled `step`.
2. **Light field recomputed in-lane** (same formula as `World.set_light`)
   so the offline scorer can verify the recorded lamp digest.
3. **Blob metrics in pure NumPy** (wrap-padded 4-connected labeling) at the
   engine `extract_blobs` default thresholds, instead of importing
   SciPy/engine code into the scorer; one code path everywhere.
4. **Dose measured over live mass** (≥ 99.9 % of total); cells under the 2 %
   brush threshold cannot be selected.
5. **Settle phase added** (dark) so every arm starts from one matched state;
   the 400-step assay matches the established static-lamp probe horizon.
6. The genome JSON carries no genome vector; discovery spawns with the zero
   vector, so the graft transports only its own gate/tag fields (the engine
   genome field stays exactly native, here uniformly zero).
