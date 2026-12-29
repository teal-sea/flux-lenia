# PROTOCOL — OSCILLIS two-founder fusion and lamp-approach screen (frozen)

Frozen before any run. Version `fusion-protocol-1.0`; the constants digest in
`study/light/fusion/protocol.py` pins every number below. Any change to this
file or those constants invalidates existing runs.

## Question (SPEC, study/light/SPEC.md, question 2)

Do initially separate OSCILLIS patterns carrying two archived genome vectors,
**neither of which reliably approaches static lamps alone**, approach static
lamps after **actual contact and mixing**? One shared controller (the
SPECIES_001 OSCILLIS brain); functional G and a neutral lineage tag advected
per channel with the mass. All lamp results are reported as the established
fractional distance reduction with the 0.05 benchmark applied **separately
for each static lamp**, against matched dark controls.

## Immutable inputs (SHA256 pinned in protocol.py, verified at run AND score time)

* `engine/neural_field.py`, `engine/nutrient.py`, `engine/novelty_oracle.py`
* `outputs/species/SPECIES_001_OSCILLIS_genome.json` (the shared controller)
* `study/light/inputs/roster.json` — every genome vector used is transcribed
  AND re-verified against the parsed roster (`verify_vectors_against_roster`).

## World and deliberate deviations from the archived OSCILLIS config

* Config from the OSCILLIS genome JSON, except: `advect_genome=True`,
  `genome_transport="per_channel"` (archived: `False`). Without genome
  advection no mixing is possible; per-channel transport makes
  `sum(A_tot * G)` conserved exactly by construction.
* `engine.nutrient.tagged()`: genome_dim 8 -> 9; the 9th row is the neutral
  lineage tag with **zero FiLM weights** (the brain cannot read it), carried
  and blended exactly like the functional genome. Tags are +1 (origin A) and
  -1 (origin B).
* Spawn: `World.spawn` at radius 16, peak 0.9 (both from the OSCILLIS JSON),
  noise 0.25 (engine default), one shared per-pair channel mix; per-body
  noise seeds derive deterministically from the pair id. Identical across all
  arms of a pair, so controls differ from the mixed arm ONLY in genomes.
* Food off (no engine.nutrient food machinery at all); repulsion off;
  **no mutation**; **no lamp-response tuning of any kind** — lamps use
  `World.set_light` defaults (sigma 26, amp 1).
* Solo-parent dynamics under per-channel advection are the exact uniform-
  genome case (the mass-weighted blend returns the same uniform genome), so
  the parent-alone premise is re-established under OUR config, never assumed
  from archived oracle flags.

## Pairs (two founders each, all 8-dim vectors from the roster)

1. `leadsAB` — tournament leads A x B (the two founders; primary pair)
2. `g0924ME` — world 85, seed 92034, game g0924 pair ME
3. `g0926LM` — same shard, game g0926 pair LM
4. `g0928LE` — same shard, game g0928 pair LE
5. `founder01` — roster founders[0] x founders[1]

## Starts, horizon, timing

* Size 128 torus, food off, x64 CPU. All seeds derive from pair/slot ids.
* Dark contact phase (screen): **600 steps**. Test phase per fork: **400
  steps**. Smoke: 60 / 100, primary pair only, same arms. Frame stride 100
  (smoke 20). Horizons are frozen; no adaptivity.
* Contact placement: bodies at (64,44) and (64,84) — radius-16 supports with
  an 8-cell edge gap, separated at spawn (verified: mixed_frac starts at 0).
  Solo parents at (64,64). Non-contact ("far") placement: (32,32)/(96,96).
* Lamps (static, fixed world coordinates): L0 (32,64) north **N**,
  L1 (96,64) south **S** (S is N's reversal), L2 (64,16) west **W**.

## Arms (case list is generated deterministically by protocol.build_cases)

Per pair: `pA.*` and `pB.*` (each parent alone), `mix.*` (the two founders),
`pureA.*` and `pureB.*` (same geometry, both bodies one parental genome —
both genomes, for EVERY pair), `far.*` (same pair, far placement,
non-contact negative). `*` = `.base` (spawn + dark phase, saves the exact
fork state) then forks from that **identical saved state**: `.dark`,
`.lamp0..2`, and for `mix` also `.unif.lamp0..2` with `.unif.dark`
(functional genome replaced everywhere by its global mass-weighted mean;
tag row untouched) and `.lin.lamp0..2` with `.lin.dark` (the REAL local
fraction-weighted mean of the two parental velocity fields evaluated on the
same state each step, then normal transport — the counterfactual that
removes only the nonlinearity of evaluating the shared brain at the blended
genome). Every lamp arm is judged against its OWN arm's matched dark fork.
Plus on the primary pair: `labelswap` (tags swapped; A trajectories must be
bit-identical) and `determinism` (re-run of `mix.base`; digests must match).
Smoke exercises every arm type. Screen: 192 cases; smoke: 40.

## Measurements (per step, identical code in run and score)

Toroidal positions are unambiguous: circular centroids per axis, wrapped
deltas, plus per-origin radius of gyration (cohesion) and origin-centroid
separation alongside all centroid movement. Per-origin mass comes from the
tag dye, not from blob tracking. Mixing is measured directly, never by
centroid-distance proxies: `mixed_frac` = mass-weighted dyadic dye overlap
`sum(A_tot*fA*fB)/sum(A_tot)` (0 separated, 0.25 fully blended equal pair),
and `inter_frac` = mass whose functional genome projects strictly between
the parents on the (vA->vB) axis (0.15 < s < 0.85). Approach to lamp k =
fractional distance reduction (d_first - d_last)/d_first of the total
centroid in the fork whose ONLY lamp is lamp k, AND the same reduction for
each origin's tag-weighted centroid in that fork. The matched dark control
is the arm's own dark fork's motion toward the same fixed point, for the
total mass and for each origin.

## Selection / win / invalidation rules (all frozen)

Per lamp, an arm "passes" iff approach > **0.05** AND approach minus the
arm's OWN matched dark contrast >= **0.05**. An arm passes iff EVERY lamp
placement passes (reversal included). A pair's fusion claim requires, in
order:

1. contact + mixing: `mixed_frac` at fork >= **0.10** and `inter_frac` >=
   **0.05** (else the pair is a reported non-contact negative; mass touching
   without genome blending is also a non-contact negative);
2. both origins moved: net origin-centroid displacement over the dark phase
   >= **2.0** cells each (else `insufficient_origin_motion`);
3. premise: NEITHER parent alone passes (else `premise_violated...` —
   reported, excluded from fusion claims);
4. the mixed arm passes (else `no_effect`);
5. origin coordination: BOTH origins beat their matched dark toward EVERY
   lamp in the mix lamp forks (else `origin_uncoordinated_no_claim` — the
   total mass may approach while one origin does not participate);
6. pure same-geometry arms do NOT pass (else `geometry_artifact`);
7. uniform-intermediate arm does NOT pass (else the intermediate VALUE
   suffices: `uniform_intermediate_candidate`);
8. linear-blend arm does NOT pass (else `linear_blend_candidate`);
9. otherwise: `nonlinear_mixing_candidate`.

If the far (non-contact) arm passes the lamp benchmark, lamp approach does
NOT require mixing: the pair is flagged
`far_alternative` and any positive reading is confounded by that
alternative explanation. Conditions 4+5+6 separate the joint ability from
geometry and one-sided drift; 7+8 separate it from linear superposition and
from the mean value alone — the SPEC's requirement to distinguish the joint
ability from nonlinear mixing specifically. Non-contact pairs (far arm, and
any pair failing 1) are reported with their lamp numbers as negatives. If
the far arm contacts, the non-contact control for that pair is flagged
invalid.

**Any positive outcome (a hit) is a single-run CANDIDATE, never an
established result**: replication on distinct starts is required before any
established claim.

Run-level invalidation (score exits nonzero): missing/incomplete records,
fork initial state != parent final state (digest), mass drift > 1e-6
relative, total-dye drift > 1e-8 relative (the exact invariant of
per-channel genome transport; per-channel dye columns are recorded but not
enforced — the blend is by total arriving mass), non-finite values, |tag| >
1 + 1e-6 where mass is, label-swap |delta A| > 1e-12 (expected exactly 0),
determinism digest mismatch, frame/ts centroid disagreement > 0.5 cells,
protocol/constants digest mismatch, immutable-input hash mismatch.

## Verdicts and exit codes

`summary.json` carries mode, counts, per-pair conditions and verdicts, and
the overall verdict: `fusion_candidate_nonlinear_mixing`,
`fusion_candidate_linear_blend`, `fusion_candidate_uniform_intermediate`,
`geometry_artifact_no_mixing_claim`, `null_no_effect`, `null_no_contact`,
`null_premise_violated`, or `invalid`. Exit 0 for any valid null or
candidate hit; nonzero for broken plumbing, missing or invalid data.
Smoke is a plumbing rehearsal only and is excluded from all results.

## Commands (from the extracted archive root)

```
python -m unittest study.light.fusion.test_fusion   # offline tests (or: pytest study/light/fusion/test_fusion.py)
python -m study.light.fusion.run    --mode smoke  --out DIR  --workers 6
python -m study.light.fusion.score  --input DIR    --out SCOREDIR
python -m study.light.fusion.run    --mode screen --out OTHERDIR --workers 6
python -m study.light.fusion.score --input OTHERDIR --out SCOREDIR2
```

All output dirs fresh; `--workers 6` pins one thread per worker process
before JAX is imported AND assigns each spawned worker one distinct CPU via
`sched_setaffinity` (claimed atomically per worker, still before the JAX
import); compiled step functions are reused across all cases (no per-case
recompilation; two jit compilations per worker). `--workers 0` runs serially
in-process (debug / offline plumbing tests only).
