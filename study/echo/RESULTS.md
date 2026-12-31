# World 102 echo test: results

**Verdict:** The five surrounding regions did **not** recreate the internal change in the two rings (`echo_does_not_restore`, readable negative). Information in this world under the fixed sensor cue flowed strictly outward from the two rings to their neighbors, and the two untouched rings quickly overwrote the grafted neighbor shapes back to their original state.

**Scope:** One selected simulated world (seed 102), chosen after inspecting earlier fixed-cue runs, run privately under the sealed contract (`flux-echo-20261231`, `33fc1299`). The rules, gate, controls, and scoring code were frozen before launch (`64e42f9d`). Nothing here estimates how often this happens across worlds or establishes learning or memory.

## Fixed outcomes

### Stage 1: from the two rings outward (passed, 50 of 50)

Confining the invisible internal-channel trade to only the two radius-10 disks (634 pixels total, 1.084% of body mass, zero pixels changed in the float32 starting picture, and zero pixels touched in any of the five surrounding regions) reproduced the full five-neighbor switch in both histories.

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

Across the full 27 saved timestamps (including updates 1, 500, and 1,000), the echo never produced a meaningful transient pull on the rings: at update 1 it shifted mean core density distance to `retained` from 8.198% to 8.184% (while `reverse` shifted it to 8.209%), and by update 1,500 all four grafted arms were indistinguishable.

## Exploratory diagnostics (not preregistered endpoints)

### 1. The untouched rings erased the grafted echo

Inspecting the five grafted neighbors during Stage 2 shows why restoration failed:

- At Stage 2 update 0, the grafted neighbors in `echo` sat 0.000% from `retained` and 1.421% from `self` (mean across 5 neighbors and 2 histories).
- By update 500, the two untouched rings had already pulled the five grafted neighbors back to 0.308% from `self` and 1.283% from `retained`.
- By update 12,000, the five grafted neighbors sat 0.055% from `self` and 1.365% from `retained` (against a 1.368% reference gap), completely overwritten back to the untouched rings' pattern in all 10 host-by-neighbor pairs.

### 2. The two rings acted as two independent, composable switches

The two single-disk diagnostic arms from Stage 1 (`upper` at `(67, 57)` and `lower` at `(99, 99)`, 317 pixels each) partitioned both the cores and the five surrounding neighbors cleanly:

- **Upper disk alone (`upper`, 0.440% of mass):** Flipped 40 of 50 late neighbor checks (regions 0, 2, 3, and 6, 10/10 each; region 1 was 0/10). At late times, the upper ring matched `both` (0.10% to 0.47% mix distance) while the lower ring stayed near `self` (0.05% to 0.52% mix distance).
- **Lower disk alone (`lower`, 0.644% of mass):** Flipped only the remaining 10 of 50 late neighbor checks (region 1, 10/10; all other four regions 0/10). At late times, the lower ring matched `both` (0.05% to 0.22% mix distance) while the upper ring stayed near `self` (0.09% to 0.43% mix distance).
- **Two hybrid states held for 12,000 updates:** Flipping only the upper ring of the clockwise copy (`cw_upper`) and flipping only the lower ring of the counterclockwise copy (`ccw_lower`) started 3.924% apart in whole-world density and touched disjoint 317-pixel disks, yet converged to 0.904% whole-world mismatch at update 12,000 (upper core mix difference 0.043%, lower core mix 0.715%). The mirror hybrid pair (`cw_lower` vs `ccw_upper`) converged from 3.924% to 1.191%. Meanwhile, the two opposite hybrid states stayed 4.551% apart in clockwise hosts (4.422% in counterclockwise hosts), and each sat 2.42% to 3.04% from both native histories without decaying between updates 2,500 and 12,000.

These single-disk runs were Stage 1 diagnostics on one world under the fixed cue for 12,000 updates. Confirming a true multi-state register requires a separate preregistered test across longer horizons, live food sensing, and fresh worlds.

## Verification, custody, and compute

- **Raw custody:** All 24 full-field captures (`results.tar`, 1,104,578,560 bytes, SHA-256 `24e91d01227b62d89adc1959985305c10c87755818b7366355a078f7f63e9195`, 116 inner file checksums in `SHA256SUMS`) were committed untouched to a private evidence repository at commit `b989d13a1bbe92ea1c32f198f7d76d049f247de8`, read back from Git, and checked against all inner checksums before host rescoring.
- **Independent host rescoring and replay:** Re-running the frozen `study/echo/score.py` locally with `--replay` matched the guest `gate.json` and `score.json` identically on every verdict, hash, distance, and count (largest float leaf difference `2.776e-17` on one BLAS dot-product cosine). Every one of the 24 arms passed pure-NumPy float64 replay of both the first update (`0 -> 1`) and final update (`11999 -> 12000`) well inside `1e-9` (max absolute difference across all 24 arms: `4.663e-15` in `A`, `6.939e-18` in `F`, `8.882e-16` in `G`).
- **Independent arithmetic recount:** The pre-return overlap-identity script (`receipt/recount-directions.txt`, committed at `622f0e27` before the run finished) recomputed 2,100 scored numbers from raw archives with a maximum discrepancy of `2.802e-15`.
- **Compute:** The runs used one rented CPU machine with no network access, for 13.57 minutes, and the machine was deleted after a verified return.
