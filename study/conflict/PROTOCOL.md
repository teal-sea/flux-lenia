# Body against food: frozen scoring rules

These are the rules `score.py` applies. They come from the study contract (A/brief/CONTRACT.md) and were
written before any conflict run existed. No tolerance is widened, nothing existing is replaced and no
substitute control is tried. Points the contract left open are listed at the end as interpretations.

## Bodies, regions, settings

Hosts cw and ccw; arms self, one, two, both. Regions R1 and R2 are the fixed masks, identified by the
SHA-256 of their bytes (world 102: 4166d0ff..., 0287b189..., two of seven components; world 106:
c5cb103c... of 3941 cells and 3519acc6... of 806 cells, two of five). The write regions are the radius-10
disks at (67,57) and (99,99) in world 102 and R1 and R2 themselves in world 106.

The setting of region i in a body is [host is ccw] XOR [the arm wrote W_i].

Conditions, in lane order: fixed, frozen, live, food_one, food_two, food_both. Each run is 24,000 updates
with samples at 0, 1, 500, 1000, ..., 23500, 23999, 24000.

## Windows

- Late (all decisions): 22000, 22500, 23000, 23500, 24000.
- Early (reported, never decides anything): 4000, 4500, 5000, 5500, 6000.
- Forming (gate and precheck): formed files at 10000, 10500, 11000, 11500, 12000.
- Time course (descriptive): the same check at every sample from 500 on.

## One check

A check is (run X of host h, region i, time t, measure). The two templates are the arms self and both of
the other host at the same time t. T_keep is the one whose region i setting equals X's formed setting,
T_flip the other. The templates come from the same condition for fixed, frozen and live, from live for the
three food conditions, and from the formed files in the forming window.

- Shape distance: total variation (half the L1 distance) between the region's displayed densities
  A.sum(0), each normalized to sum 1.
- Mix distance: weights w = min(p_X, p_keep, p_flip) per cell, overlap = sum of w, per-cell channel-share
  total variation averaged with w/overlap. All three mix distances of a check use the same w.

Unreadable, neither hit nor miss, when any of these holds:

- one of the three runs is invalid;
- one of the three has a region mass fraction (region A mass over whole A mass) below 0.5 of its own
  value at its t=0;
- mix only: overlap below 0.5;
- d(T_keep, T_flip) below 0.04 (shape) or below 0.01 (mix).

Otherwise:

- kept: d(X,T_keep) < d(X,T_flip) and d(X,T_keep) <= 0.5 d(T_keep,T_flip);
- flipped: d(X,T_flip) < d(X,T_keep) and d(X,T_flip) <= 0.5 d(T_keep,T_flip);
- between: anything else.

## Cells

A cell is (body, condition, region) over one window: ten checks (five times, two measures). It is kept if
all ten are kept, flipped if all ten are flipped, unreadable if any one is unreadable, otherwise mixed.
Per-measure counts are kept beside each cell.

## Food trace

Descriptive only, with no thresholds and no decision. The same templates are compared on F inside the
region, normalized to sum 1: d(X,T_keep)/d(T_keep,T_flip), d(X,T_flip)/d(T_keep,T_flip) and which
template is nearer. It is reported at every sample, including 0 and 1, and in the forming window.

## Validity and refusal

A run is invalid when its sidecar says so, or it is not finite, or a minimum (block minima, A, F) is below
-1e-12, or the relative drift of total A+F exceeds 1e-10 at any sample. An invalid run makes every check
that uses it unreadable.

The whole submission is refused (valid false, exit 1) when it cannot be validated: a missing or extra
file, a wrong shape, dtype, sample time or hash, a sidecar that disagrees with its file, masks that differ,
a conflict start whose A and G (and F for fixed, frozen and live) are not bit-identical to the formed end,
a food edit that is not F_donor * sum(F_own) / sum(F_donor), and in world 106 a forming start that is not
the exchange inside the write region. The donor is the formed end of the same host's arm with W1 toggled
(food_one), W2 toggled (food_two) or both (food_both).

With --replay the updates 0 to 1 and 23999 to 24000 of every valid conflict run are repeated with the
pure NumPy reader and must match to 1e-9 (fixed: cue of the map M; frozen: cue of the run's F at sample 0;
live and food conditions: cue of the current F). A mismatch refuses the submission.

## Gate (world 106, before its conflict stage)

proceed is true only when all eight forming runs are valid and all 16 cells of the forming window are
kept. Otherwise proceed is false with the reason. That is a valid scientific stop (exit 0), not a failure.

## World verdict, late window, first match

1. formed_settings_unreadable: the forming window is not 16 of 16 kept.
2. live_reference_not_stable: the 16 cells of condition live are not all kept. Conflict cells are still
   listed but give no verdict.
3. Targets are food_one in R1 (8 cells), food_two in R2 (8) and food_both in R1 and R2 (16): 32 cells.
   Bystanders are food_one in R2 (8) and food_two in R1 (8): 16 cells.
   - body_wins: 32 targets kept and 16 bystanders kept.
   - environment_rewrites: 32 targets flipped and 16 bystanders kept.
   - one_region_rewritten: the 16 targets of one region flipped, the 16 of the other kept, 16 bystanders
     kept. The rewritten region is named.
   - mixed: anything else.

Always reported beside the verdict: kept, flipped, mixed and unreadable counts of 16 for fixed, frozen and
live, with persists = 16 kept; the same counts for each food condition split into targets and bystanders;
the same tables for the early window; every per-check distance.

Worlds are scored separately. World 102 was selected after inspection and world 106 by a screen of the same
ten worlds: these are two discovery cases and say nothing about frequency.

## Interpretations (the contract did not fix these)

1. A missing run file refuses the whole submission (the file set must be exact). "Missing" in the
   unreadable rule therefore never reaches a cell.
2. The food edit is checked to 1e-12 relative, cell by cell. The donor and result must be >= 0.
3. Negative mix weights from densities within rounding of zero are set to 0.
4. For world 102 the echo files upper and lower are arms one and two. Other files beside the sixteen used
   are allowed there. SHA256SUMS is read two folders above the formed files and its own hash is pinned.
5. Sidecars must carry a source_sha256 that is identical across the runs of one stage. The scorer cannot
   check those hashes against capture code it does not read.
6. The sidecar food_moved_fraction must match the recomputed value to 1e-9; food_total_residual must be
   at most 1e-12 of max(1, own food total).
7. Verdict rule 1 is applied to both worlds, so a 106 full score also rechecks its forming window.
8. --gate also accepts world 102 with --form-dir, to run the forming check on the archived files alone.
9. Per-check distances of the late and early windows are the rows of time_course at those times.
