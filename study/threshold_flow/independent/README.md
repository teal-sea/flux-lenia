# Independent check: held-out 12-pair threshold-flow geometry and blind scorer

Stdlib-only (`python3`, no numpy/JAX, no import of any study code). Written without reference to
the other threshold-flow worker. `study/triple_response/run_fixture.py` and
`study/marked_l/run_fixture.py` were only read to get the definitions of Q, P and the symmetry tests,
which are re-implemented in `check.py`.

```
taskset -c 0 timeout 60s python3 -B study/threshold_flow/independent/check.py geometry      # ~9 s, exit 0
taskset -c 0 timeout 60s python3 -B -m unittest study/threshold_flow/independent/test_check.py   # 12 tests
taskset -c 0 timeout 60s python3 -B study/threshold_flow/independent/check.py score \
    --predictions <frozen/predictions.json> --raw <results/raw.json> (--noise SIGMA | --margin M)
```

## Selection (frozen rule, recomputed by every invocation)

`rng = random.Random(20261220)`. Each trial draws `q = rng.randrange(256)` and then
`p = rng.randrange(65536)`, with no other draws. Trials with q = 19 are skipped. A trial must pass the
`q_nonsymmetric` / `p_nonsymmetric` tests from the source. Then X = Q⊗P and Y = Q⊗rot180(P), with
signed +1 mapped to 1. A pair is rejected if X and Y fall in the same orbit, or if either one falls in
the orbit of a published or already-accepted layout. Orbits are taken under 16×16 torus translations
× D4 × complement, and each orbit is keyed by the minimum over its 4096 images. The published layouts
are q19 with p = 2, 3, 4, 7, 11, 13 (both X and Y) and the pair_response 4×4 tile and its complement,
lifted to 16×16. No other screening is applied. The trial cap is 10000.

The rule picked 12 pairs and used 50 trials:

| trial | q | p | | trial | q | p |
|---|---|---|---|---|---|---|
| 2 | 148 | 50712 | | 23 | 49 | 14474 |
| 6 | 157 | 30811 | | 36 | 185 | 2551 |
| 15 | 35 | 25908 | | 42 | 151 | 61476 |
| 17 | 131 | 4269 | | 45 | 22 | 40470 |
| 18 | 188 | 34059 | | 49 | 61 | 60633 |
| 19 | 103 | 42346 | | 50 | 38 | 29101 |

`geometry.json` holds the full record: trial log with rejection reasons, Q, P, tiles, orbit keys,
digests of the triple tables, gates and controls.

## Gates (all true in `geometry.json`)

- **Construction cross-check.** My Q⊗P builder reproduces the published tiles exactly. Those tiles
  were read as JSON data: triple_response q19 p2, and marked_l q19 p = 3, 4, 7, 11, 13.
- **Freshness.** The 24 orbit keys are distinct, and none is among the 14 published keys.
- **Triples, repeated sites included.** For every field, every ordered offset pair (d, e) ∈ (Z16²)²
  gets an exact 8-bin histogram of (B(z), B(z+d), B(z+e)). That is 65,536 pairs per field. The
  histograms are computed with 256-bit cyclic masks and the X and Y tables are compared directly.
  The count includes the 766 pairs per field where positions repeat (d = 0, e = 0 or d = e).
  Result: 0 mismatches on all 12 pairs. Two checks guard the method itself. The mask code agrees with
  a plain loop on fixed probes. And the repeated-site histograms have the forced zero bins (d = 0
  forces b0 = b1; d = e forces b1 = b2).
- **Periodic lifting.** The engine field is B₁₂₈(z) = T(z mod 16), and each bin depends only on the
  three sites, so it depends only on (z mod 16, d mod 16, e mod 16). Each tile residue has
  (128/16)² = 64 preimages. Therefore H₁₂₈(d, e) = 64 · H₁₆(d mod 16, e mod 16) for all 128⁴ offset
  pairs, and equality on the tile implies equality on the whole torus. I also brute-forced this on the
  128-torus with 128-bit row masks, including offsets ≥ 16 and repeated sites.
- **Negative controls.**
  - Flipping one site of the 128-torus breaks the lift identity: (8193, …, 8191) against 64 × tile.
  - Flipping one tile bit gives 65,536 mismatching (d, e).
  - Replacing Q by a non-antiperiodic Q0 gives 54,252 mismatching (d, e). Antiperiodicity therefore
    does real work.
  - The orbit key is invariant under D4, translations and complement, and changes when one bit flips.
- **Half filling.** All 24 tiles have exactly 128 of their 256 sites set.

## Scorer (`score`)

The scorer re-derives the selection. It requires exactly 12 rows in each file, in selection order,
with matching integer q and p. `X_tile` and `Y_tile` must equal the independent tiles, as 16×16 lists
of int 0/1. All numbers must be finite. `predicted` must equal `Rhat_Y − Rhat_X`. Any fault is
rejected with exit 3. The sha256 of both files is printed.

For each row:

- g = (Y_on − Y_off) − (X_on − X_off) = D_on − D_off.

Three predictions of g are scored:

- the forecast, `Rhat_Y − Rhat_X`, recomputed by the scorer and not taken from the file;
- zero;
- equal-on, −D_off.

It reports the MAE of each, the sign agreements, reversals (opposite nonzero signs) and zero signs.
The success threshold is max(1e-12, 20·noise), or max(1e-12, margin) when a margin is given
explicitly. Success requires MAE_zero − MAE_f > threshold **and** MAE_equal-on − MAE_f > threshold,
with strict inequality, over all 12 rows. Exit 0 means success and exit 1 means no success. This is
predictive success only on condition that the external controls pass. The scorer does not judge
whether the engine gates are valid.

**Forecast vs mathematical coupling.**

- The equal-on baseline uses observed off-arm controls, and g contains −D_off by construction. Its
  error is therefore exactly |g + D_off| = |D_on|; the scorer checks this identity and reports it.
  Beating equal-on means the forecast tracks the *on-arm* contrast better than "the on arms are
  equal". If the on arms really are equal (D_on = 0), equal-on is exact and no forecast can win; a
  test covers this case.
- The zero baseline is not coupled to the outcomes.
- The forecast has to be frozen before the outcomes exist. The scorer prints file hashes, but it
  cannot verify that ordering; commit order has to be checked outside it.
- Any "forecast" that uses D_off, or any other outcome-derived control, is coupled and not predictive.

## Limitation of the pullback estimator in binary worlds (derivation)

Every site holds one of two fixed states, S0 or S1. In the source, S0's channels sum to
`food.threshold`, and food is split 0.7·atot / 0.3·atot. So the starting total density a_i and the
food F_i are each two-valued: a_i = a₀ + (a₁−a₀)B_i and F_i = F₀ + (F₁−F₀)B_i. The weight is then
affine in B:

- w_i = F_i·h′(a_i) = w₀ + Δw·B_i, where w_b = F_b·h′(a_b) and Δw = w₁ − w₀.

Bilinear weights sum to 1, so a bilinear sample is W(y) = w₀ + Δw·B̃(y), where B̃ is the bilinear
interpolant of the binary tile. The w₀ term cancels in the on − off difference, and every tile is
half-filled, so the starting food Φ₀ is the same in all 24 worlds. This gives:

  R̂ = (Δw/Φ₀) · Σ_i m_i [B̃(y_i^on) − B̃(y_i^off)] = c · G(B)

  predicted = c · (G(Y) − G(X)), where c = Δw/Φ₀ is one scalar shared by all 24 worlds.

Consequences:

1. **What does not get tested.**
   - h's threshold shape (k, θ) enters only through the scalar c. The signs, ranking and relative
     sizes of the 12 predictions do not depend on k or θ, apart from the sign of c.
   - Any h whose two-point values F₁h′(a₁) − F₀h′(a₀) are equal gives identical forecasts.
   - h′ is never evaluated at the intermediate densities produced by transport or mixing, which is
     where a threshold nonlinearity would act.
   - If Δw = 0 the forecast is identically zero and is the same as the zero baseline.
2. **What does get tested.** G(B) is a transport-geometry functional: source masses times the
   on − off shift of pre-transport destinations, sampled across S0/S1 interfaces. Sign agreement and
   reversals therefore test whether the sensor-induced displacement geometry predicts the response
   contrast. The MAE adds one global scale, c.
3. **What would test the threshold mechanism.** It needs designs where a_i spans the curved part of h
   relative to θ: different density levels across worlds, or non-binary or graded worlds. Then h′
   varies beyond two fixed values, and the shape of h changes the forecast's pattern and not just its
   scale.

No forecasts, outcomes, engine runs or edits to prior evidence were produced here. All numbers in
the tests are synthetic.
