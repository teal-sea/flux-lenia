# Marked-L prediction — REPORT

**Both precommitted predictions failed. All 11 gates passed.**

- **Primary (fitted rule predicts ΔR = 0): `prediction_refuted_gap`.** A new
  noncongruent pair (q=19, p=3) matches every three-site histogram exactly (65,536
  (d,e) pairs, 8 bins each), has the same marked-L count (70 vs 70 per tile), and
  matches the 16-bin hline4, vline4 and 2x2 histograms. Its sensing responses still
  differ: ΔR = R(Y) − R(X) = **−8.066e-05** of initial food (−0.008066 pp). The
  noise envelope N is 0.0 and the margin M is 1e-12. So in this fixture, R cannot be
  predicted exactly from all triple statistics together with this L count, or with
  the three line/square motifs.
- **Panel (fitted slope vs zero, same 4 contrasts): `fitted_not_better`.**
  MAE was 6.551e-05 (0.006551 pp) for the fitted rule and 4.728e-05 (0.004728 pp)
  for predicting zero. The fitted rule got 2 of 4 signs right. Every observed gap
  was resolved, so the zero prediction got 0 of 4 exactly right.

| pair (q,p) | L_X/L_Y | ΔL | predicted ΔR | observed ΔR | sign hit |
| --- | --- | ---: | ---: | ---: | --- |
| primary (19,3) | 70/70 | 0 | 0 | −8.0662e-05 | — |
| panel1 (19,4) | 64/67 | +3 | +5.4699e-05 | −3.5116e-05 | no |
| panel2 (19,7) | 64/63 | −1 | −1.8233e-05 | −3.1869e-05 | yes |
| panel3 (19,11) | 60/57 | −3 | −5.4699e-05 | −7.3405e-05 | yes |
| panel4 (19,13) | 58/53 | −5 | −9.1165e-05 | +4.8711e-05 | no |

Units are fractions of initial food (× 100 = percentage points). Full R values are in `results/raw.json` under `score.rows`.

## Provenance
- Precommit: `9547b0d27d0d552287faaf07ec2e8ab1fd329465`, containing the protocol,
  runner, tests and `frozen/selection.json`. Before it, only geometry ran.
  The run recorded this SHA with `dirty: false`.
- Source revisions: branch base `ee1702af`, with the fitted slope taken from the
  triple-response results `35e0f398`.
- The rule was ΔR = 1.823296881914224e-05 × ΔL. It was fitted to one earlier pair
  (L 66/71) and frozen without refitting.

## Controls and gates
- g1 exact triple equality, every pair.
- g2 68 full-torus spot checks per pair, all bad = 0.
- g3: the translation control had 0 mismatches and the one-site flip had 65,536.
  The congruence checker detected rot180, complement and translation.
- g4 noncongruent, every pair.
- gL exact L counts on the tile and on the torus (64×).
- `verify_tiles.py` (stdlib) independently confirmed the primary pair: 524,288
  triple bins with 0 mismatches, pairs equal, no congruences.
- Engine controls:
  - g6 repeat of X_on bit-identical.
  - Translations (1,0), (0,1), (1,1), (2,3) gave ΔR = 0.0 exactly.
  - Zero-food no-op ate exactly 0 in both arms.
  - Maximum drift was 2.44e-16. All values finite and within bounds.
- The engine ran 29 one-step arms plus 2 no-op steps in one invocation. Wall time
  was 22.9 s on 1 core (affinity [0]) with Python 3.14.10, jax 0.12.1 and numpy 2.5.5.

## Limits
- One step, one species (OSCILLIS seed 442), gain 10, artificial periodic tiles.
- One construction family (Q ⊗ rot180 P), and every chosen pair has q = 19.
- The panel has 4 contrasts, so the scoring says nothing about typical or natural states.
- A refuted zero-prediction shows only that triples plus L do not *determine* R
  exactly. It says nothing about how large approximate errors are in general.

## Replay (from repo root)

> **Editorial correction (added after the results).** The block originally committed here
> ran `run_fixture.py` directly, which refuses to run because `results/raw.json` is already
> tracked, and passed placeholder `X Y` tiles to `verify_tiles.py`. Use the replay script,
> which copies the study to a temporary directory and compares the regenerated record with
> the tracked one:

```bash
# exact-math groups ring, law and tiles (stdlib only, no engine)
python3 study/replay.py
# engine group only, in a temp copy: pair and triple fixtures, then marked_l tests, --check, fixture
env -u PYTHONPATH OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 JAX_PLATFORMS=cpu taskset -c 0 \
  uv run --no-project --python 3.14.10 --with 'jax==0.12.1' --with 'numpy==2.5.5' \
  python -B study/replay.py engine
```

`verify_tiles.py` takes each tile as slash-separated rows; the primary tiles are in
`frozen/selection.json` and the stored checker output is under
`independent_verify_tiles_primary` in the same file.

## Deviations
None. The first `--freeze` call wrote `frozen/selection.json`, but its stdout was
lost to a tool pipe. The file content was inspected and committed as is, with no
second selection. One uncommitted geometry-only probe timed the enumeration and
made no engine calls.
