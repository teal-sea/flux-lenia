# Verification of the three-site comparison

## OSCILLIS, one constructed pair

The engine protocol and runner are unchanged from `a3c45a0c` to `35e0f398`. The raw file reports a clean run at the former commit. A fresh CPU replay of the latter from a Git archive, using the versions and affinity in the [report](../triple_response/REPORT.md), reproduced all ten checks and the four main measurements. The two records matched after removing only `meta` and each arm's `wall` time. All output array digests matched across the 13 recorded arms including controls. This is a replay of the same engine, not another species or independent experimental sample.

The [independent checker](../triple_law/verify_tiles.py) counted all eight bins for each of the 65,536 offset pairs on the 16×16 tile by row bit operations, rather than the runner's array comparison. No bin differed. The two fields cannot be mapped into each other by translations, square symmetries or global complement. Every field repeats the same tile 64 times. Each pair of 128×128 offsets reduces modulo 16, and each bin count is 64 times the tile count. This covers all 268,435,456 pairs of offsets by periodicity, not by that many separate brute-force runs.

The response is the share of initial food eaten with sensing on minus the share with it off, within each layout. The absolute difference between the two responses was 0.00009116484409571121 in fraction units, above the precommitted 0.000000000001 threshold. The largest change in response under translation was about 3.47 × 10⁻¹⁸. This observed drift is not a rigorous upper bound on all numerical error.

**Correction to the original engine report:** the first pair and the second pair are different layouts. The second gap is smaller, but comparing the two cannot establish that matching triples caused a reduction in the gap.

## Cross-checks after the run

[The tile result](engine_tiles_verified.json) is the independent checker's output for `triple_statistics.X_tile` and `Y_tile` in the [raw file](../triple_response/results/raw.json), using each tile as slash-separated rows. Reproduce from `study/`:

```sh
python3 -B -c 'import json,subprocess,sys; z=json.load(open("triple_response/results/raw.json"))["triple_statistics"]; tiles=["/".join("".join(map(str,row)) for row in z[k+"_tile"]) for k in "XY"]; subprocess.run([sys.executable,"-B","triple_law/verify_tiles.py",*tiles,"--json"],check=True)'
```

[The four-cell table](four_site_counts.json) uses the same tiles. For each shape, visit every possible starting cell once, add each of its four offsets modulo 16, and read the four bits in the specified order. Each list gives the counts from `0000` through `1111` inclusive, totaling 256. The horizontal, vertical and square histograms match. The indicated orientation of the L differs. These are exploratory checks of the initial geometry, not evidence that an L causes a feeding change.

The original exact-model search and its 16 checks replayed with matching data apart from CPU timings. Its result of 2 versus 6 is on a **different** 2×32 tile pair, not the 16×16 OSCILLIS pair. At `8270ea0b`, two length-32 classes tied for largest difference and the program ranked classes by autocorrelation rather than comparing bit strings across both, contrary to the protocol. Both pairs are valid counterexamples. A separate integer enumeration of all 65,536 antiperiodic inputs gave the lexicographically first pair `00000000101011001111111101010011` and `00000100010000101111101110111101`. Rechecking that pair gave the same responses 1 versus 3 on the ring, 2 versus 6 on its two-row lift. This tie-break does not enter the engine calculation.
