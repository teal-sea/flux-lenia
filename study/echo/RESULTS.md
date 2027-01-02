# World 102 echo test: results

**Verdict:** The five surrounding regions did **not** recreate the internal change in the two rings (`echo_does_not_restore`, readable negative). The density graft in the five neighboring regions did not restore the rings. In a separate descriptive readout, the grafted neighbors later looked more like the untouched neighbors.

**Scope:** One selected simulated world (seed 102), chosen after inspecting earlier fixed-cue runs, run privately under the sealed contract. The rules, gate, controls, and scoring code were frozen before launch. Nothing here estimates how often this happens across worlds or establishes learning or memory.

## Fixed outcomes

### Stage 1: from the two rings outward (passed, 50 of 50)

The internal-channel exchange touched just two radius-10 disks, 634 pixels in total. It reassigned 1.084% of clockwise body mass and 1.085% of counterclockwise body mass without changing any pixel in the float32 starting picture or touching any of the five surrounding regions. Both histories passed every late neighbor check.

- Reference separation between the two untouched histories across the five neighbors at updates 10,000 to 12,000 ranged from 0.7383% to 1.9586% local density total variation (required floor: 0.2000%).
- **Both disks (`both`):** 50 of 50 late neighbor checks ended closer to the opposite untouched history than to their own untouched history and closer than the two untouched histories were to each other (25/25 clockwise, 25/25 counterclockwise; mean distance 0.4346% to opposite vs 1.4652% to own).
- **Whole world (`full`):** 50 of 50 (mean 0.4235% to opposite vs 1.4667% to own). All four repeated arms (`self` and `full` for both histories) matched the earlier `study/turn` captures bit-for-bit across all 25 regular frames and final state digests (`max_abs = 0.0`).
- **Both disks, 1e-8 weaker (`tiny`):** 50 of 50 (mean 0.4409% to opposite vs 1.4624% to own).
- **Stage 2 controls pre-gate:** All 10 host-by-neighbor targets were strictly positive (smallest target density 0.07945 in counterclockwise reverse, region 3) and all 10 preset within-bin shuffles stayed well below the 0.25 cosine bound (largest `|cosine| = 0.0825`). Stage 2 proceeded automatically under the frozen gate (`gate_passed`).

### Stage 2: from the five surroundings back to the two rings (failed, 0 of 20)

At update 12,000, a pristine same-age untouched copy of each history received only the visible density redistribution inside the five surrounding masks (0.8599% of whole-world mass for clockwise, 0.9121% for counterclockwise), preserving each pixel's internal channel proportions, local traits, food, and leaving everything outside the five masks (including both rings) bit-exact.

- **Readability:** Both rings stayed strongly separated between untouched (`self`) and continued two-disk (`retained`) controls across all 20 late checks (density gap 7.5323% to 10.3097% vs 4.0% floor; channel-mix gap 2.9045% to 4.8769% vs 1.0% floor; zero weak reference checks).
- **Real echo (`echo`):** 0 of 20 checks met the restoration rule on visible shape and 0 of 20 on hidden mix. Across updates 10,000 to 12,000, the rings sat 0.3889% to 1.1402% from untouched in density (mean 0.6993%) and 0.0197% to 0.0595% in hidden mix (mean 0.0374%). The distance to `retained` divided by the `self`-to-`retained` reference gap averaged 1.0009 on both density (range 0.9719 to 1.0225) and mix (range 0.9964 to 1.0060).
- **Tiny-perturbed echo (`tiny`):** 0 of 20 density, 0 of 20 mix (mean ratio 1.0001 density, 1.0003 mix).
- **Reversed sham (`reverse`):** 0 of 20 density, 0 of 20 mix (mean ratio 0.9979 density, 0.9998 mix).
- **Shuffled sham (`shuffle`):** 0 of 20 density, 0 of 20 mix (mean ratio 1.0010 density, 1.0011 mix).

In a descriptive check of the 27 saved times, the four grafted arms stayed near the untouched reference in their mean core distances. At update 1, the mean core density distance to the retained reference was 8.198% for the untouched arm, 8.184% for echo and 8.209% for reverse. At update 1,500 this distance ranged from 8.050% to 8.062% across the four grafted arms.

## Exploratory diagnostics (not preregistered endpoints)

### 1. The grafted neighbors returned close to the untouched pattern

The distances below describe the grafted neighbors in Stage 2. They do not identify what prevented ring restoration.

- At Stage 2 update 0, the grafted neighbors in `echo` sat 0.000% from `retained` and 1.421% from `self` (mean across 5 neighbors and 2 histories).
- By update 500, the grafted neighbors averaged 0.308% from the untouched reference and 1.283% from the retained reference.
- At update 12,000, all 10 host-by-neighbor pairs were closer to the untouched reference. The mean distances were 0.055% to the untouched reference and 1.365% to the retained reference, against a 1.368% mean reference gap.

### 2. The two single-disk edits had distinct effects

The single-disk edits in Stage 1 affected different cores and different sets of neighbors under this fixed cue. The upper disk was centered at (67, 57) and the lower disk at (99, 99), with 317 pixels in each.

- **Upper disk alone (`upper`, 0.440% of mass):** Flipped 40 of 50 late neighbor checks (regions 0, 2, 3, and 6, 10/10 each; region 1 was 0/10). At late times, the upper ring matched `both` (0.10% to 0.47% mix distance) while the lower ring stayed near `self` (0.05% to 0.52% mix distance).
- **Lower disk alone (`lower`, 0.644% of mass):** Flipped only the remaining 10 of 50 late neighbor checks (region 1, 10/10; all other four regions 0/10). At late times, the lower ring matched `both` (0.05% to 0.22% mix distance) while the upper ring stayed near `self` (0.09% to 0.43% mix distance).
- **Two pairs of hybrid states became closer:** Flipping only the upper ring of the clockwise copy (`cw_upper`) and flipping only the lower ring of the counterclockwise copy (`ccw_lower`) started 3.924% apart in whole-world density and touched disjoint 317-pixel disks, yet converged to 0.904% whole-world mismatch at update 12,000 (upper core mix difference 0.043%, lower core mix 0.715%). The mirror hybrid pair (`cw_lower` vs `ccw_upper`) converged from 3.924% to 1.191%. At update 12,000 the opposite hybrids were 4.551% apart in clockwise hosts and 4.422% apart in counterclockwise hosts. The two clockwise hybrids were 2.42% to 3.04% from the two native histories at that update; the distances varied across earlier samples.

These single-disk runs were Stage 1 diagnostics on one world under the fixed cue for 12,000 updates. Confirming a true multi-state register requires a separate preregistered test across longer horizons, live food sensing, and fresh worlds.

## Verification, custody, and compute

- **Raw custody:** All 24 full-field captures are in [`results/returned`](results/returned/), added unchanged. The original `results.tar` (1,104,578,560 bytes, SHA-256 `24e91d01227b62d89adc1959985305c10c87755818b7366355a078f7f63e9195`, with 116 entries in [`SHA256SUMS`](results/returned/SHA256SUMS)) was committed privately, read back from Git, and checked against all inner checksums before host rescoring.
- **Independent host rescoring and replay:** The frozen scorer reproduced the guest verdicts, hashes, distances and counts. Eight control-cosine float values differed between guest and host in each output, by at most 2.776e-17. Every one of the 24 arms passed pure-NumPy float64 replay of both the first update (`0 -> 1`) and final update (`11999 -> 12000`) well inside `1e-9` (max absolute difference across all 24 arms: `4.663e-15` in `A`, `6.939e-18` in `F`, `8.882e-16` in `G`).
- **Independent arithmetic recount:** The pre-return overlap-identity script (`receipt/recount-directions.txt`, committed privately before the run finished) recomputed 2,100 scored numbers from raw archives with a maximum discrepancy of `2.802e-15`.
- **Compute:** The runs used one rented CPU machine with no network access, for 13.57 minutes, and the machine was deleted after a verified return.
