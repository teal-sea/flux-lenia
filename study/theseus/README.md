# Did the same material make all four stops?

A stadium wave goes around the stands without the crowd running laps. Does a moving pattern in a simulated body work like that? We gave the food sensor a picture of the starting body and moved the picture around a square. We dyed a dense patch and checked for it at each corner. Most of the dye was still in the body at the end, but very little had made the whole trip on time.

We predicted that most starting worlds would **not** show a large advantage for that patch over the rest of the dish, the wrong order of stops and a stationary control in both directions. The [report](REPORT.md#what-was-measured) gives the exact rule.

**The shape came back in 20 of 20 driven runs at update 64,000 and in 20 of 20 at update 80,000. A marked patch mostly did not make every stop.** 15 of 20 runs completed the shape tour, and 7 of 10 worlds completed it both ways. 0 of 10 worlds showed a large passage advantage both ways, so the prediction is **supported**.

World 102, clockwise, at update 64,000: 12.73% of the original marked mass was in the right place. Only 0.154% had been in the right place at all four stops. 93.45% was still somewhere in the body.

![For every world and direction, the share of the marked patch in the ring at stop four, and the far smaller share that had been in the ring at all four stops.](visuals/passage.svg)

A moving shape can be made of different material at each stop. So one patch of the starting body was marked, followed through body and food, and counted two ways: what is in the ring **here now**, and what was in the ring **at every stop so far**.

## How can it finish there but miss a corner?

Material does not have to travel with the shape. Some of the patch can be outside the ring at one corner, still in the body or in food, and be inside the ring at a later one. A count of what is there now includes it. A count of what made every stop dropped it when it missed. The stated result is about the marked patch under the mixing rule below, not the whole organism.

## One trip, beside its controls

Try the [replay](viewer/index.html). At the final corner, switch **Here now** to **Every stop so far**. The clock stays still. The only thing that changes is whether we count dye that missed an earlier corner. Choose **Powers of ten** to see faint traces.

The replay and the [two identical films](lean/same-film.html) are web pages that work offline. GitHub shows their source, so use its **Download raw file** button and open the saved file in a browser.

| World 102, clockwise, four stops | Share that passed |
|---|---:|
| Marked patch, the commanded order | 0.154% |
| All other starting matter, same run | 0.0288% |
| Marked patch, the wrong order, same run | 1.15e-06% |
| Marked patch, the map never moved | 1.28e-08% |

World 102 was picked for the viewer before any dye was read, from the old geometry: it is one of only two worlds, with 107, where every ring had room for half the patch both ways. The patch does better in the commanded order than any comparison. The gap is real in this run and far short of the bar.

The lesser of a world's two advantages had median +0.000104, range -0.000997 to +0.125 percentage points. The bar was more than 1. The 10 worlds are the units. The two directions share a start, so 20 runs are not 20 independent trials.

**The verdict was already fixed by the third stop.** No driven run had even 1% of its patch left in its ordered counter then. The largest was 0.65655%. In the model, an ordered count cannot rise and the comparisons cannot be negative, so the final advantage cannot exceed that count. It could not clear 1 percentage point.

## What this does and does not say

* The dye never steered anything. The sensor was given a fixed map of the starting body, slid round a square. The starts were already known.
* The counts assume proportional mixing: a mark follows every gross flow in proportion, including into food and back. This does not track atoms.
* The patch is one dense disk, not the whole organism. Being outside the count does not mean having left the dish or the body.
* A visit is checked only at the stops. Nothing here shows a path or continuous presence between them.
* These are ten previously studied starts, not new unseen ones.

## Read and look

* [Report](REPORT.md): every world, every comparison, and the limits.
* [Run chronology](verification/RUN.md): the order in which rules, raw runs and scores were saved.
* [Interactive viewer](viewer/index.html) and [how it is built](viewer/README.md).
* [The rules](PROTOCOL.md), fixed before the new runs.
* [Saved scores](results/score.json), [raw runs](results/runs) and [their checksums](results/SHA256SUMS).
* [Independent check](independent/README.md), its [receipt](verification/independent-check.json) and [agreement summary](verification/agreement.json).
* [Lean proof](lean/README.md) of the counting rule, with [a small example](lean/same-film.html) of two identical films whose material histories differ. It is separate from the simulation results.
* [The original square study](../loop_body_map/README.md). Its result stands as scored.

## What the dye adds

The [earlier thought experiment](../loop_body_map/WHAT_RETURNED.md) erased dye when body material became food. That dye fades even in a stationary body. Here we keep the dye through recycling. Only a separate counter forgets material that misses a stop.

[Related work](verification/RUN.md#related-work) describes mass transport and passive tracers in Flow-Lenia. Our question here is narrower: how much of a marked patch passes a prescribed sequence of inspections in a body that exchanges material with food?

## What remains open

Does the route still affect what the body does once the picture stops moving? One way to find out would be to give the two returned copies the same disturbance, then swap their food distributions while holding the available amount fixed. A difference that follows the food would tell a different story from one that follows the body. We did not run that test.

## Check it offline

From the repository root, with Python 3.14.10 and NumPy 2.5.5. Nothing here runs the simulation. Output paths must not already exist.

```sh
tmp=$(mktemp -d)
(cd study/theseus/results && sha256sum -c SHA256SUMS)
python -B study/theseus/score.py --runs study/theseus/results/runs --check study/theseus/results/score.json
python -B study/theseus/independent/check.py --runs study/theseus/results/runs --out "$tmp/independent-check.json"
cmp "$tmp/independent-check.json" study/theseus/verification/independent-check.json
python -B study/theseus/viewer/build.py --out "$tmp/index.html"
cmp "$tmp/index.html" study/theseus/viewer/index.html
python3 -IB study/theseus/verification/check_report.py
```

The last command needs only the standard library. It rebuilds the stated numbers and the figure from the saved results, compares both sets of rows, and fails if anything is stale.
