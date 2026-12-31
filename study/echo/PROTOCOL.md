# World 102 echo screen: scoring protocol

The sealed rules are A/brief/CONTRACT.md (private experiment 000685). This file states how score.py
applies them and marks every choice the contract left open. One selected world: the result says
nothing about frequency, learning or memory.

## Commands (from the source root)

    $PY -B -u study/echo/score.py --stage 1 --runs DIR --out DIR/gate.json
    $PY -B -u study/echo/score.py --stage 2 --runs DIR --out DIR/score.json
    host recheck: same, with a new --out path, optionally --replay

Exit 0: valid result saved, including a scientific stop or a negative result. Exit 1: captures could
not be validated (file says valid false, proceed false). Exit 2: nothing written. An existing --out is
never replaced. An exit 1 is not a scientific stop.

## Validation

DIR/s1 and DIR/s2 hold exactly the 12 npz and 12 json of their stage. NPZ keys, shapes and dtypes are
exact; all values finite; A, F and low >= -1e-12 and starting A >= 0; clocks exact; relative drift of
A+F at every sample <= 1e-10; sidecar hashes, seed, stage, host, arm, lane, steps, map and state
digests recomputed. Starting states are rebuilt from the frozen Theseus 102 returns (checksums checked
by study/turn/independent/check.py). Mask bytes must hash to the seven committed values.

## Gate (stage 1)

On the five neighbors, both hosts, times 10000, 10500, 11000, 11500, 12000, with TV = half L1 of the
region-normalized density: TV(self, opposite self) >= 0.002, and for full, both and tiny
TV(edit, opposite self) < min(TV(edit, self), TV(self, opposite self)). upper and lower are reported
only. Core density and mix distances of every stage 1 arm are saved as diagnostics.

## Score (stage 2)

Both cores, both hosts, five late times. Density TV on the normalized core. Mix distance: per-pixel
channel-proportion TV averaged with weights min(p_cw, p_ccw) of the two whole normalized stage 1 self
starts, restricted to the core and renormalized once. Arm X restores only if at every one of the 20
checks, in both measures, d(X,retained) < d(X,self) and d(X,retained) <= 0.5 d(self,retained).

`reason` is the first that applies:
- unreadable_weak_reference: any d(self,retained) below 0.04 density or 0.01 mix.
- echo_does_not_restore
- restoration_lost_under_tiny_disturbance
- not_specific_a_sham_also_restores: reverse or shuffle meets the full rule.
- restored (the only case with restored: true)
Every distance, ratio and count is saved whatever the verdict.

## Interpretations (chosen by the scorer; criteria unchanged)

1. "Opposite" among the stage 2 shams means the reverse arm.
2. The gate also builds the stage 2 controls from the stage 1 endpoints. If they are invalid (empty
   site, non-positive target, |cosine| >= 0.25, trivial shuffle) proceed is false with reason
   invalid_controls, exit 0. No substitute is tried.
3. Non-positive target in any arm, or zero site in s or z, counts as invalid.
4. end_sha256 and start_sha256 are the digests of the arm's own last and first A, G, F.
5. lane must equal the arm's position in its stage's ordered list.
6. Rebuilt stage 1 edits are compared within 1e-14 of the cell mass; self, retained, untouched cells,
   G and F are bit-exact. tiny must differ from both self and both.
7. Stage 2 edited pixels: density within 1e-12 max(1, target), proportions within 1e-12. Half-L1 doses
   of reverse, shuffle and (1-1e-8) tiny match echo within 1e-10 relative.
8. Stage 2 needs DIR/gate.json with proceed true, made from the same s1 file hashes, and the gate
   recomputed from s1 must also pass.
9. --replay checks start to 1 and 11999 to 12000 of every arm under the home map with the pure NumPy
   reader: A, F, and G on cells with density above 1e-12, all to 1e-9.

## Not checked

Updates between samples other than the two replayed ones; the definition of `low` beyond its bound;
wall-clock order of the gate and the stage 2 launch.
