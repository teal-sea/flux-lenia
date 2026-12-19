# Triple-blind one-step fixture — REPORT

**Verdict (precommitted rule): COUNTEREXAMPLE.** Two noncongruent full world
states with *identical* ordered three-site histograms — all 8 bins, for every
one of the 65,536 offset pairs (d, e) of the 16x16 fundamental tile (repeated
positions included), lifted exactly to the 128-torus — give different OSCILLIS
food-sensor responses in one actual engine step. All 10 gates passed.
D = |R(X) − R(Y)| = **9.116e-05**; noise envelope N = 3.47e-18; margin 1e-12.
Half-gap bound: any deterministic predictor of R from all three-site statistics
must miss R(X) or R(Y) by at least **B = 4.558e-05** (numerical, this fixture only).

- Protocol + runner precommit: `a3c45a0cf9748e2a2d8c7abb2ae5a3cb90ea2b24`
  (`PROTOCOL.md`, `run_fixture.py`); the run recorded that SHA, `dirty: false`.
- Raw record: `results/raw.json` (schema `triple-blind-one-step/1`).
- Upstream: branch base `9c8b758e` (pair results), pair precommit `5eeaeadb`,
  merge `2d31b541`. Author: Claude Opus 5.5 (Claude subscription), scientist role.

## Construction

Signed fields, `s_X(4b+i) = Q(b)P(i)`, `s_Y(4b+i) = Q(b)P(3−i)` (P rotated 180°
in each 4x4 block, Q unchanged), Q antiperiodic `Q(b+(2,0)) = −Q(b)`. The rule's
first admissible pair (picked by geometry alone, frozen before any engine call):
q = 19, p = 2, i.e. Q top rows `[-1,-1,1,1] / [-1,1,1,1]` (bottom two rows negated),
P = all +1 except −1 at (0,1). Tile 16x16, tiled 8x8; density exactly 1/2.
Antiperiodicity kills every odd correlation; the autocorrelation
Q(x⁴)Q(x⁻⁴)P(x)P(x⁻¹) is unchanged by reversing P alone, so all triple
histograms agree. Site types (S1 = tissue/lineage A, S0 = medium/lineage B),
70/30 food split and engine config are identical to the pair fixture.

## Exact-integer checks (all passed)

| check | result |
| --- | --- |
| g1 tile triple equality | 65,536 (d,e), 0 mismatches; e.g. d=(0,1), e=(1,0): both `[83,13,21,11,11,21,13,83]`; d=e=0: both `[128,0,0,0,0,0,0,128]` |
| g2 lifting | both 128 fields equal their tiled tile, exactly 16-periodic; 68 seeded full-torus brute-force (d,e) checks = each other = 64 × tile |
| g3 checker controls | translated X: 0 mismatches; one-site-flipped Y: 65,536 flagged. Reported: non-antiperiodic Q0 control breaks 29,880 (d,e) |
| g4 noncongruence | X ≇ Y under 256 translations × D4 × complement; checker detects global 180° (both factors reversed), complement, translation of X as congruent; 303/455 four-site 1111 counts differ (e.g. {0,(0,1),(0,2),(1,0)}: X 66 vs Y 71 per tile) |

## Engine measurement (one `rollout_logged` step, JAX CPU float64)

| arm | eaten fraction | R = on − off |
| --- | --- | --- |
| X on  | 0.030541725132368313 | |
| X off | 0.032688594992386147 | −0.0021468698600178339 |
| Y on  | 0.030602041293196977 | |
| Y off | 0.0326577463091191   | −0.0020557050159221227 |

D = 9.1164844095711212e-05; secondary D_on = 6.0316160828664117e-05.
Controls: repeat X_on bit-identical (digests equal); translations
{(1,0),(0,1),(1,1),(2,3)} max |ΔR| = 3.47e-18; zero-food no-op eaten exactly
0.0 both arms; max body+food drift 2.44e-16; all finite; 0 ≤ eaten ≤ food.
Wall 16.7 s, one core (affinity [0]), host name redacted, Python 3.14.10, jax 0.12.1,
numpy 2.5.5.

Note the gap is ~25x smaller than the pair fixture's (2.29e-3): matching the
three-site statistics shrinks, but does not remove, the response difference.
[editorial: this sentence is withdrawn; see the correction below.]

> **Editorial correction (added after the results; the measurements above are unchanged).**
> The claim that matching the three-site statistics shrinks the gap is withdrawn. The pair
> fixture and this triple fixture use different layouts, so the 25x ratio is a comparison
> across fixtures, not a controlled effect of matching triples. These studies give no
> evidence on whether matching triples changes the size of the gap. See
> [verification](../verification/README.md).

## Scope

One step, one species (OSCILLIS seed 442), one gain (10), one geometrically
pre-selected artificial pair. No claim about rollouts, selection, other species
or natural states. Single invocation after the precommit; no reruns, no tuning.

## Replay (from the repository root)

```bash
env -u PYTHONPATH OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 JAX_PLATFORMS=cpu \
  timeout 75s taskset -c 0 uv run --offline --no-project --python 3.14.10 \
  --with 'jax==0.12.1' --with 'numpy==2.5.5' python -B \
  study/triple_response/run_fixture.py            # full fixture, writes results/raw.json
# geometry gates only (no engine): append --geometry-only
```

> **Editorial note.** The command above writes `results/raw.json` in place and replaces the
> tracked record. To compare against the record without touching it, use
> `study/replay.py --engine` (see [PROVENANCE.md](../PROVENANCE.md#replay)), which runs in a
> temporary copy. `--offline` only works when the packages are already in the local `uv` cache.

## Deviations

None. The only pre-commit execution was `--geometry-only` (no engine import).
