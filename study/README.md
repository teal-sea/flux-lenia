# What predicts a change in feeding?

**Start here:** the `study/` directory of the Flux Lenia repository.

**Repository:** Flux Lenia. All four studies and their evidence are in this directory.

## The strongest result

Two artificial worlds matched on the frequency of every three-cell pattern at every spacing and orientation. **Turning on food sensing changed which world ate more.** These were two deliberately constructed layouts, one OSCILLIS step each with sensing on and off, not a population study.

| Share of starting food eaten | World X | World Y | Higher intake |
| --- | ---: | ---: | --- |
| Sensing off | 3.26886% | 3.26577% | X |
| Sensing on | 3.05417% | 3.06020% | Y |
| Effect of sensing | −0.21469 percentage points | −0.20557 percentage points | Both ate less |

The difference in response was **0.00912 percentage points**. Small in absolute terms, but reproducible. The complete three-cell counts alone cannot predict both responses exactly. This does not tell us how well they predict a typical world or what happens over time.

## What the simpler model missed

I applied the separate mathematical checker to the **actual simulator layouts**. The formula that works perfectly in the toy model, counting horizontal `0111` patterns, gives **16 for both** per repeating tile. Even the full counts of all 16 possible patterns on a horizontal line of four, a vertical line of four, or a 2×2 square match. Adding all three of those measurements to all the triples still cannot distinguish the worlds.

This four-cell L shape does distinguish them. Count placements with all four marked cells of type 1, ignoring the dots. It occurs **66 times in X and 71 in Y** per 16×16 tile.

```text
###
#..
```

This shape is one of many differences, not an explanation. See [verification and interpretation](verification/README.md), [independent tile check](verification/engine_tiles_verified.json) and [four-cell counts](verification/four_site_counts.json).

## Evidence index

Commit IDs below and inside the study files are source revisions from the private working history. [PROVENANCE.md](PROVENANCE.md) maps each one to its public commit and lists the small privacy delta. To replay the exact-math checks and, optionally, both simulator fixtures without touching the tracked records, run `python3 study/replay.py` from the repository root.

| Study | Code and evidence | Result commits |
| --- | --- | --- |
| [OSCILLIS: every triple matched](triple_response/REPORT.md) | [Protocol](triple_response/PROTOCOL.md), [runner](triple_response/run_fixture.py), [raw measurements](triple_response/results/raw.json) | `35e0f398` |
| [Exact model: all spacings](triple_law/WRITEUP.md) | [Protocol](triple_law/PROTOCOL.md), [checker](triple_law/verify_tiles.py), [search](triple_law/search.py), [results](triple_law/evidence_search.json), [tests](triple_law/test_triple_law.py), [tie-break replay](verification/tie_break_replay.json) | `8270ea0b` → `9d6742ff` (corrected example, same result) |
| [OSCILLIS: every pair matched](pair_response/REPORT.md) | [Protocol](pair_response/PROTOCOL.md), [runner](pair_response/run_fixture.py), [raw measurements](pair_response/results/raw.json) | `9c8b758e` |
| [Simplified ring: consecutive cells](response_law/WRITEUP.md) | [Protocol](response_law/PROTOCOL.md), [enumeration](response_law/pair_response_law.py), [tests](response_law/test_pair_response_law.py), [counts](response_law/evidence.json) | `04dcd7a2` |

## Next test: make a prediction before running the simulator

**Predeclared hypothesis.** Count the marked L shapes in a new pair of worlds that match on every triple. The simplest rule fitted to X and Y predicts that every extra L changes the effect of sensing by **+0.0018233 percentage points**. With only one pair, this is a guess, not a discovery.

Try to break it first. Choose two new, noncongruent layouts that also have equal L counts in that orientation. The prediction is **zero difference in response**. Freeze those inputs using geometry alone, reuse the [original controls and noise threshold](triple_response/PROTOCOL.md), and compare each world with its own sensing-off control. A reproducible gap would rule out *any* exact predictor based only on all triples and that L count. A tie would not establish a law.

The practical goal is to forecast which layout will lose less food intake, and by how much, from the starting image alone. That needs predictions on unseen layouts with different L counts, scored against predicting no difference, then on ordinary simulation snapshots. This README does not report the outcome of either test.
