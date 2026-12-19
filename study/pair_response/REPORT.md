# Pair-blind one-step fixture — REPORT

**Verdict (by the precommitted rule): COUNTEREXAMPLE.** Two full world states
with *identical* spatial pair statistics — every oriented pair histogram of
every field, at every one of the 16,384 offsets of the 128-torus, verified in
exact integers — produce measurably different OSCILLIS food-sensor responses
in a single actual engine step. All 10 precommitted gates passed. The gap
D = |R(X) − R(Y)| = **2.291e-03**, against a measured noise envelope of
1.04e-17 and a precommitted margin of 1e-12. Any deterministic predictor of
the sensor response from all spatial pair statistics alone must therefore miss
R(X) or R(Y) by at least **B = 1.146e-03** (the half-gap lower bound,
numerical, not a theorem).

Protocol: `PROTOCOL.md` and code `run_fixture.py`, committed **before** the
measurement at `5eeaeadbaef5c1c78ef6df8f33d85d9ddb879abc` (precommit).
Raw machine record: `results/raw.json` (schema `pair-blind-one-step/1`).

## Plain language

We asked whether a complete pairwise description of the world — for every
offset, how often each ordered pair of full site states occurs — is enough
information to know what the OSCILLIS food sensor will do. It is not. Two
tilings that are statistically indistinguishable at the pair level (the
4x4 tile `1111/0100/0110/0100` vs its complement, both half-filled, each site
carrying a full A/G/F state) eat different amounts when the sensor is on, by
more than ten orders of magnitude above measurement noise. The engine's ring
perception (radii 3–45 px) reads local patterns larger than pairs, so the
sensor response depends on higher-order statistics; this fixture measures that
dependence, it does not assume it.

## The measurement (one actual engine step, JAX CPU, float64)

`build_run('SPECIES_001_OSCILLIS', 442, 'treat', food on, 'per_channel',
repulsion kappa 3, food_sense 10)` — documented parameters; constant zero
light; sensor "off" is `dataclasses.replace(cfg, food_sense=0.0)` with
identical weights. Observable: total eaten in one `engine.nutrient.rollout_logged`
step divided by total initial food. Sensor response R(Z) = obs(Z, on) −
obs(Z, off).

| arm | eaten fraction | R(Z) = on − off |
| --- | --- | --- |
| X, sensor on  | 0.028175843051633651 | |
| X, sensor off | 0.030092376090536485 | −0.0019165330389028339 |
| Y, sensor on  | 0.033597910318284428 | |
| Y, sensor off | 0.037805771419731439 | −0.004207861101447011 |

- **Primary gap** D = |R(X) − R(Y)| = 0.002291328062544177.
- Secondary: D_on = |obs(X,on) − obs(Y,on)| = 0.005422067266650777 (the raw
  "sensor on" responses also differ; the on-minus-off gap isolates the sensor).
- Both sensor responses are negative here: at this state and gain, switching
  the food sense *on* reduced one-step eating in both worlds, by different
  amounts (X: −6.4% of its eaten fraction, Y: −11.1%).

## Why X and Y are pair-identical (exact, not statistical)

Both states are exact 32x32 tilings of the half-filled 4x4 binary tile and
its complement; binary values map to two full site types (A channels, 8 genome
rows + lineage tag, food — everything the engine reads):

- S1 "tissue, lineage A": A = spawn amplitudes (peak 0.9 x seed-deterministic
  channel mix), genome +u, tag +1, food 0.5464 per site.
- S0 "medium, lineage B": A = Food.threshold/3 per channel (Atot = 0.3, the
  documented half-rate density), genome −u, tag −1, food 1.2749 per site.
  Total food equals total body mass (documented convention), 70/30 split.

For any periodic binary pattern with density 1/2 the complement has identical
oriented pair histograms at every offset (#00 = #11, #01 = #10 at each
displacement). Verified in this run, in exact integers:

- fundamental cell: 16 cyclic offsets, all four counts equal (e.g. offset
  (0,1): X [5,3,3,5], Y [5,3,3,5]);
- full 128-torus: all 16,384 offsets brute-forced — **0 mismatches**;
- construction at full resolution: every field bit-equals its tiled
  fundamental cell and is exactly period-4;
- the checker is not vacuous: a one-site-flipped broken pair is flagged
  (negative control) and a pure translation passes (positive control);
- the states genuinely differ beyond pairs: e.g. 111-triples at offsets
  ((0,1),(0,2)): X 4096 vs Y 2048; at ((1,1),(0,1)): X 1024 vs Y 3072.

## Controls (all passed)

Determinism: repeated X-on run bit-identical (array digests equal). Translation
controls {(1,0),(0,1),(1,1),(2,3)}: max |ΔR| = 1.04e-17 (noise envelope N).
Zero-food no-op: eaten exactly 0.0 with the sensor on and off. Conservation:
body+food total drift ≤ 1.22e-16 relative over the step. All outputs finite;
0 ≤ eaten ≤ total food. Single CPU core (taskset), single invocation, wall
13.7 s.

## Scope and limitations

- One step, one species (OSCILLIS), one gain (10), two constructed states.
  **No claim about long-run selection**, other species, other states, or
  naturally reached states. The states are artificial tilings, chosen to be
  pair-blind by construction; the finding is that the *actual engine response*
  is not a function of pair statistics, which is exactly what the fixture
  measured.
- Verdict rule, thresholds and margins were fixed in `PROTOCOL.md` before the
  run; nothing was re-tuned afterwards.

## Reproduction

```bash
uv venv $TMPDIR/pair-blind-venv --python python3
uv pip install --python $TMPDIR/pair-blind-venv/bin/python "jax>=0.4" numpy
# run from the repository root
env -u PYTHONPATH OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 JAX_PLATFORMS=cpu \
    taskset -c 0 $TMPDIR/pair-blind-venv/bin/python study/pair_response/run_fixture.py
```

> **Editorial note.** This runner writes `results/raw.json` in place and replaces the tracked
> record. To compare against the record without touching it, use `study/replay.py --engine`
> (see [PROVENANCE.md](../PROVENANCE.md#replay)), which runs in a temporary copy.

Prints the gates, the four eaten fractions, D, N, the verdict and the
half-gap bound; writes `results/raw.json`; exit 0 when all gates pass.

## Deviations

None. The fixture ran once, after the precommit, and produced this report's
numbers on that first invocation (protocol commit `5eeaeadb`, results at the
commit that adds this file).
