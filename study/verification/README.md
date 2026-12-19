# Verification of the three-site comparison

## OSCILLIS, one constructed pair

The engine protocol and runner are unchanged from `a3c45a0c` to `35e0f398`. The raw file reports a clean run at the former commit. A fresh CPU replay of the latter from a Git archive, using the versions and affinity in the [report](../triple_response/REPORT.md), reproduced all ten checks and the four main measurements. The two records matched after removing only `meta` and each arm's `wall` time. All output array digests matched across the 13 recorded arms including controls. This is a replay of the same engine, not another species or independent experimental sample.

The [independent checker](../triple_law/verify_tiles.py) counted all eight bins for each of the 65,536 offset pairs on the 16×16 tile by row bit operations, rather than the runner's array comparison. No bin differed. The two fields cannot be mapped into each other by translations, square symmetries or global complement. Every field repeats the same tile 64 times. Each pair of 128×128 offsets reduces modulo 16, and each bin count is 64 times the tile count. This covers all 268,435,456 pairs of offsets by periodicity, not by that many separate brute-force runs.

The response is the share of initial food eaten with sensing on minus the share with it off, within each layout. The absolute difference between the two responses was 0.00009116484409571121 in fraction units, above the precommitted 0.000000000001 threshold. The largest change in response under translation was about 3.47 × 10⁻¹⁸. This observed drift is not a rigorous upper bound on all numerical error.

**Correction to the original engine report:** the pair fixture and the triple fixture use different layouts. The triple gap is smaller, but comparing the two cannot establish that matching triples caused a reduction in the gap. The [triple report](../triple_response/REPORT.md) now carries an inline note to this effect.

## Marked-L: a second triple-matched pair

The [marked-L study](../marked_l/REPORT.md) built a different pair (q=19, p=3) that matches every triple histogram, the marked-L count (70 vs 70) and the horizontal, vertical and square four-cell histograms. Its gap was −8.066e-05 of initial food (−0.008066 pp), so equal L counts did not give equal responses. `verify_tiles.py` confirmed the primary pair: 524,288 triple bins, 0 mismatches, no congruences. This pair is not the X, Y pair above.

## Cross-checks after the run

[The tile result](engine_tiles_verified.json) is the independent checker's output for `triple_statistics.X_tile` and `Y_tile` in the [raw file](../triple_response/results/raw.json), using each tile as slash-separated rows. Reproduce from `study/`:

```sh
python3 -B -c 'import json,subprocess,sys; z=json.load(open("triple_response/results/raw.json"))["triple_statistics"]; tiles=["/".join("".join(map(str,row)) for row in z[k+"_tile"]) for k in "XY"]; subprocess.run([sys.executable,"-B","triple_law/verify_tiles.py",*tiles,"--json"],check=True)'
```

[The four-cell table](four_site_counts.json) uses the same tiles. For each shape, visit every possible starting cell once, add each of its four offsets modulo 16, and read the four bits in the specified order. Each list gives the counts from `0000` through `1111` inclusive, totaling 256. The horizontal, vertical and square histograms match. The indicated orientation of the L differs. These are exploratory checks of the initial geometry, not evidence that an L causes a feeding change.

## Exact model: corrected example, same conclusion

At `8270ea0b` the original search and all 16 checks reproduced, but the code chose between two tied classes by autocorrelation instead of comparing the bit strings as the [protocol](../triple_law/PROTOCOL.md) required. Counting cyclic differences of occupied positions independently across 65,536 antiperiodic rings confirmed 16,384 ordered pairs at the largest gap. The original pair was at index 256, not 0. Both examples are valid. The selected example is now the first one in the required order.

The test file from `9d6742ff` was run against both versions in separate clean copies. Only the selection check failed before the repair (21 passed, 1 failed). After it, **all 22 checks passed**, as counted in both stdout and the [saved results](../triple_law/evidence_tests.json). See the [before/after record](tie_break_replay.json). The search reproduced the saved data apart from CPU timings, and the standalone checker reproduced the [two-row result](../triple_law/evidence_verifier_2x32.json).

An independent count of all eight bins at every offset pair found zero mismatches on the ring and both lifts. The horizontal `0111` counts were 1 versus 3, 2 versus 6 and 4 versus 12 respectively. These are **not** the simulator layouts. The tie-break affects neither the simulator nor its measurements.
