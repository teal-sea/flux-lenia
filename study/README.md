# What predicts a change in feeding?

This directory holds five linked studies. Each asks whether a summary of a starting layout can predict how much turning on food sensing changes one OSCILLIS step of feeding. Three run the simulator on constructed pairs of layouts; two are exact toy models.

In the simulator studies, R is the response of one layout: the share of the starting food eaten in one step with food sensing on, minus the share eaten with it off. A gap is the difference in R between the two layouts of a pair. Gaps are in percentage points (pp) of starting food, so 0.01 pp is 1e-4 as a fraction.

## Results in brief

1. **Matching every pair or every triple does not fix the response.** Two layouts matched on every three-cell pattern at every spacing and orientation still responded differently to sensing (gap 0.00912 percentage points). [Triple report](triple_response/REPORT.md).
2. **A four-cell L shape was a guess, and the guess failed.** A rule fitted to that one pair (+0.0018233 pp per extra L) predicted zero gap for a new pair with equal L counts (70 vs 70). The observed gap was −0.008066 pp. On a four-pair panel the fitted rule had a mean absolute error of 0.006551 pp, worse than predicting zero (0.004728 pp), and got 2 of 4 signs right. [Marked-L report](marked_l/REPORT.md).
3. **In exact toy models the answer depends on the statistic.** On a binary ring with consecutive windows, width 4 is needed. With arbitrary offsets, equal triples at every offset still allow different `0111` counts.

## Two example simulator pairs

These are two of the seven simulator pairs (one pair fixture, one triple fixture, five marked-L). They are different, separately constructed pairs. Both match every triple histogram on a 16x16 tile; neither is a sample of ordinary simulation states.

| Pair | Source | Marked L per tile | Response gap R(Y) − R(X) |
| --- | --- | ---: | ---: |
| Triple fixture pair (X, Y) | [triple_response](triple_response/REPORT.md) | 66 vs 71 | +0.00912 pp |
| Marked-L primary pair (q=19, p=3) | [marked_l](marked_l/REPORT.md) | 70 vs 70 | −0.008066 pp |

For the triple fixture pair, sensing changed which world ate more:

| Share of starting food eaten | World X | World Y | Higher intake |
| --- | ---: | ---: | --- |
| Sensing off | 3.26886% | 3.26577% | X |
| Sensing on | 3.05417% | 3.06020% | Y |
| Effect of sensing | −0.21469 pp | −0.20557 pp | Both ate less |

The two pairs are not comparable as a dose series. Different layouts produce gaps of different sizes for reasons these studies do not isolate.

### Marked-L panel

The marked-L study froze the fitted rule ΔR = 1.8233e-05 × ΔL (fraction of initial food) before any engine call, then scored it on five new pairs from one construction family, all with q = 19. Values below are percentage points.

| Pair (q,p) | L_X / L_Y | Predicted gap | Observed gap | Sign right |
| --- | --- | ---: | ---: | --- |
| primary (19,3) | 70/70 | 0 | −0.008066 | n/a |
| panel (19,4) | 64/67 | +0.005470 | −0.003512 | no |
| panel (19,7) | 64/63 | −0.001823 | −0.003187 | yes |
| panel (19,11) | 60/57 | −0.005470 | −0.007341 | yes |
| panel (19,13) | 58/53 | −0.009116 | +0.004871 | no |

Every gap exceeded the precommitted margin (1e-12; the observed translation drift N was 0). A refuted zero prediction shows that all triples plus this L count do not *determine* the response exactly. It says nothing about the typical size of errors.

## What the simpler model missed

The independent checker was applied to the triple fixture tiles. Counting horizontal `0111` patterns, the rule that works in the toy model, gives **16 for both** per tile. The full 16-bin histograms of a horizontal line of four, a vertical line of four and a 2x2 square also match. The four-cell L below differs: placements with all four marked cells of type 1 occur **66 times in X and 71 in Y** per 16x16 tile. The marked-L study then showed that equal L counts do not give equal responses.

```text
###
#..
```

See [verification and interpretation](verification/README.md), [independent tile check](verification/engine_tiles_verified.json) and [four-cell counts](verification/four_site_counts.json).

## Evidence index

Commit IDs inside the study files are source revisions from the private working history. [PROVENANCE.md](PROVENANCE.md) maps each one to its public commit and lists the privacy delta and later editorial corrections. Notes marked "editorial" inside reports were added after the results and do not change any measurement.

| Study | Code and evidence | Result commits |
| --- | --- | --- |
| [OSCILLIS: every triple matched](triple_response/REPORT.md) | [Protocol](triple_response/PROTOCOL.md), [runner](triple_response/run_fixture.py), [raw measurements](triple_response/results/raw.json) | `35e0f398` |
| [OSCILLIS: marked-L prediction (negative)](marked_l/REPORT.md) | [Protocol](marked_l/PROTOCOL.md), [frozen inputs](marked_l/frozen/selection.json), [runner](marked_l/run_fixture.py), [tests](marked_l/test_marked_l.py), [raw measurements](marked_l/results/raw.json) | `9547b0d2` (precommit), `4859bde3` (results) |
| [Exact model: all offsets](triple_law/WRITEUP.md) | [Protocol](triple_law/PROTOCOL.md), [checker](triple_law/verify_tiles.py), [search](triple_law/search.py), [results](triple_law/evidence_search.json), [tests](triple_law/test_triple_law.py), [tie-break replay](verification/tie_break_replay.json) | `8270ea0b`, then `9d6742ff` (corrected example, same result) |
| [OSCILLIS: every pair matched](pair_response/REPORT.md) | [Protocol](pair_response/PROTOCOL.md), [runner](pair_response/run_fixture.py), [raw measurements](pair_response/results/raw.json) | `9c8b758e` |
| [Simplified ring: consecutive windows](response_law/WRITEUP.md) | [Protocol](response_law/PROTOCOL.md), [enumeration](response_law/pair_response_law.py), [tests](response_law/test_pair_response_law.py), [counts](response_law/evidence.json) | `04dcd7a2` |

### Scope of the two exact models

- **response_law** uses consecutive windows on a 1D binary ring. Its "all triples" and "all pair statistics" mean adjacent-window counts only. At n = 8 there are 940 unordered pairs of states inside pair-feature collision classes; 416 of them differ in R, and the `111` count separates 384 of those 416. Its triple witnesses are not equal at arbitrary offsets (`11110110` vs `11101110` differ on 45 of 64 offset pairs).
- **triple_law** matches triples at every offset. Its precommitted witness is the 1x32 ring (1D). The 2x32 and 4x32 tiles are lifts of it to two dimensions. None is a simulator layout.

## Replay

From the repository root:

```sh
python3 study/replay.py            # exact-math groups ring, law, tiles (stdlib only)
python3 study/replay.py --engine   # all groups, including engine (needs jax and numpy)
```

`python3 study/replay.py engine` runs only the engine group in a temporary copy: the pair and triple fixtures, then the marked_l tests, `run_fixture.py --check` and the marked_l fixture. A clean one-core command, the check order, what is compared and the recorded passing run at `3106ba20` are in [PROVENANCE.md](PROVENANCE.md#replay). Use `replay.py` from `8503f0b4` or later; the earlier script could not show regeneration ([history](PROVENANCE.md#replay-history)).

## Next question

Can a starting-state estimate of how sensing redirects mass toward food near the feeding threshold predict the gap on new geometries? This is untested. A test would freeze the estimate from geometry alone, then score it on unseen pairs against predicting zero, as the marked-L study did.
