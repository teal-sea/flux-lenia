# Independent check of the material study

```
python -B study/theseus/independent/check.py --runs DIR --out RECEIPT [--manifest FILE]
python -B study/theseus/independent/check.py --runs DIR --out RECEIPT --practice-start DIR99 --interval N
python -B -m unittest discover -s study/theseus/independent
```

Exit 0 means every arm of every world is present and passed, and `rows` holds the
independent recount. Otherwise the check halts at the first failing arm, records
why in `failures`, and leaves `rows` empty.

## What is separate and what is shared

Masks, dye splitting, counters, filtering, total variation, fractions and rows are
written here from [the protocol](../PROTOCOL.md). The unlabelled step, clock and
fixed map are the published NumPy replay in
[`loop_body_map/independent`](../../loop_body_map/independent), with its anchor
and rank rules. The displacements that carry the labels are recomputed with the
replay's formulas and must rebuild its body to 1e-12.

## What is checked

- Exact keys, shapes, clocks, sidecars, digests and, for the panel, the frozen
  manifest and historical start digests.
- Protocol tolerances on every recorded sample and on all ten saved states.
- Recorded diagnostics and TV against recomputation at the five inspections.
- Each arriving counter holds exactly what the previous inspection kept.
- One step replays at update 1 and after inspections 1 to 4, both orders, all
  arms. Label errors must pass both absolutely and relative to the parent total,
  so a tiny late counter cannot pass by being small.
- At the first turn of each moving arm, a stuck map and a missed filter must be
  told apart.

## Limits

- Only five single steps per arm are replayed. The long stretches between
  inspections are covered by conservation and bounds, not by replay. The fifth
  filter has no probe after it.
- Between inspections, diagnostics and TV are only as recorded by the run.
- The replay, its constants and the rank rules are not rewritten here.
- The synthetic end to end test uses toy dynamics and a producer that shares the
  transport routine. It tests the checker's gates, not agreement with a runner.
