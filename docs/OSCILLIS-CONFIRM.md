# OSCILLIS 300k 5-world confirmation protocol

Pre-registered 5-world, 300,000-step confirmatory and ablation study testing whether the two winning
mechanisms from the 96-combo dragnet sustain multi-species 8D ecological turnover long-term without
ongoing external pokes. No em dashes anywhere in code, comments, or documentation.

## Question

Across 5 unseen starting worlds (`81, 82, 83, 84, 85`) run to `300,000` steps on matched AMD EPYC
family `26` model `2` CPU boxes (`float64` JAX):
1. Does **endogenous border-spark mutation + non-reciprocal chase-and-flee** (`border_high` + `chase_run`)
   keep multiple coherent non-founder 8D species actively turning over during `t = 200,000 .. 300,000`
   under both demeaned local food foraging (`forage`) and self-written dish smell (`climate`), beating
   matched no-mutation controls (and, for `forage`, beating a no-chase `push_k6` ablation)?
2. Do **burst-seeded ecosystems with radiation shut off completely at `t = 50,000`** (`shutoff_chase_climate`
   and `shutoff_fusion_fixed69`) keep multiple species alive and churning during `t = 200,000 .. 300,000`
   (150,000 to 250,000 steps after the last mutation), beating matched no-mutation controls?

## Worlds, arms, and physics (`dragnet/confirm.py`)

- Scored worlds: `WORLDS = (81, 82, 83, 84, 85)`. Practice/POC world: `904` (never scored).
- Starting state: `climate.run._build(world)` (identical across all 8 arms within a world).
- Reuse physics primitives from `dragnet/sweep.py` (`forage`, `climate`, `fixed69`, `push_k6`,
  `fusion_block`, `chase_run`, `border_high`, `burst_mild`, `burst_wild`) WITHOUT modifying existing
  `dragnet/sweep.py` behavior or breaking `tests/test_dragnet_*.py`. Add a clean `"none"` mutation mode
  that performs zero PRNG/FFT mutation work and returns `G` unchanged (with `G[8] == 0` preserved).
- Exact 8 arms (`arm_idx = 0..7`), deterministic PRNG `jax.random.PRNGKey(500_000 + world * 1000 + arm_idx)`
  folded with step `t` (`0 .. steps - 1`):
  0. `border_chase_forage`: `mut_mode="border_high"`, `shutoff_step=None`, `interact_mode="chase_run"`, `sense_mode="forage"`, `primary_control="ctrl_chase_forage"`
  1. `border_chase_climate`: `mut_mode="border_high"`, `shutoff_step=None`, `interact_mode="chase_run"`, `sense_mode="climate"`, `primary_control="ctrl_chase_climate"`
  2. `shutoff_chase_climate`: `mut_mode="burst_wild"`, `shutoff_step=50_000`, `interact_mode="chase_run"`, `sense_mode="climate"`, `primary_control="ctrl_chase_climate"`
  3. `shutoff_fusion_fixed69`: `mut_mode="burst_mild"`, `shutoff_step=50_000`, `interact_mode="fusion_block"`, `sense_mode="fixed69"`, `primary_control="ctrl_fusion_fixed69"`
  4. `ctrl_chase_forage`: `mut_mode="none"`, `shutoff_step=None`, `interact_mode="chase_run"`, `sense_mode="forage"`, `primary_control=None`
  5. `ctrl_chase_climate`: `mut_mode="none"`, `shutoff_step=None`, `interact_mode="chase_run"`, `sense_mode="climate"`, `primary_control=None`
  6. `ctrl_fusion_fixed69`: `mut_mode="none"`, `shutoff_step=None`, `interact_mode="fusion_block"`, `sense_mode="fixed69"`, `primary_control=None`
  7. `ctrl_border_push_forage`: `mut_mode="border_high"`, `shutoff_step=None`, `interact_mode="push_k6"`, `sense_mode="forage"`, `primary_control=None`

- **Structural shutoff rule:** When `shutoff_step` is not `None`, run the mutating scan ONLY for chunks
  ending at `<= shutoff_step`, and switch to the exact `mut_mode="none"` compiled scan for all steps
  `> shutoff_step`. Thus from `shutoff_step` to `steps`, `shutoff_*` executes the exact same compiled
  transition function as its `ctrl_*` counterpart.

## Schedule, CLI, and saved records

- Study schedule: `steps = 300_000`, `sample_every = 5_000` (`61` samples: `0, 5000, ..., 300000`),
  `frame_every = 25_000` (`13` frames: `0, 25000, 50000, ..., 300000`), progress printed every `25_000`
  steps: `world=<W> arm=<ARM> step=<STEP>/<STEPS>`.
- `--poc` schedule: `world = 904`, `steps = 400`, `shutoff_step = 200` (overrides 50,000 in `--poc` so
  shutoff is exercised!), `sample_every = 100` (`5` samples), `frame_every = 200` (`3` frames), runs a
  subset `--arms border_chase_forage,shutoff_chase_climate,ctrl_chase_climate` (default in `--poc`: those
  3 arms, or all 8 if `--all-arms` given), no approval env var required.
- Production world CLI:
  `python -B -m dragnet.confirm world --world <W> --out <OUT> [--steps 300000] [--deadline <UNIX>]`
  requires `OSCILLIS_CONFIRM_APPROVED=YES`.
  - Runs 8 worker subprocesses pinned 1 per core (`os.sched_getaffinity`).
  - Loaded 200-step timing gate across all 8 workers simultaneously: `timing_sec_per_1k = max_timed * 5.0`.
    Require `timing_sec_per_1k <= 38.0` and (if `deadline` given) `now + timing_sec_per_1k * (steps / 1000) + 300 <= deadline`.
    On failure, write `<OUT>/world_check.json` with `timing_passed: False` and exit `75`.
  - On completion, write `<OUT>/world_check.json`:
    `{"passed": bool, "timing_passed": True, "completed": True, "world": int, "steps": int, "x64": True, "timing_sec_per_1k": float, "arms": [arm_name, ...]}`.
- Per-arm files in `<OUT>/records/<arm_name>/`:
  - `series.npz`:
    - `t` i64 `(S,)`, `body` f64 `(S,)`, `food` f64 `(S,)`, `gbar` f64 `(S, 8)`, `gvar_8d` f64 `(S,)`,
    - `kinds_3pct` i64 `(S,)`, `kinds_1pct` i64 `(S,)` (greedy medoids at Euclidean 8D radius `0.38` on
      `sigma=2.0`-smoothed tissue `Atot > 0.2`, sorted by descending cell `Atot`, counting clusters with
      `>= 0.03` and `>= 0.01` of tissue mass respectively),
    - `off_plane_share` f64 `(S,)`, `non_founder_share` f64 `(S,)`, `hist_8d` f64 `(S, 8, 40)` (same as `dragnet/sweep.py`),
    - `n_bodies` i64 `(S,)`, `body_species_1pct` i64 `(S,)`, `within_body_sd` f64 `(S,)` from periodic
      8-connected components of `Atot > 0.2` with component mass `>= 5.0`:
      for each body `b`, body mass `M_b = sum_{c in b} Atot[c]`, mean genome `mu_b = sum_{c in b} Atot[c]*G[:8, c] / M_b`,
      within-body SD `sd_b = sqrt(sum_{c in b} Atot[c] * ||G[:8, c] - mu_b||_2^2 / M_b)`.
      `within_body_sd = sum_b M_b * sd_b / sum_b M_b` (or `0.0` if no body has `M_b >= 5.0`).
      Sort bodies by descending `(M_b, -min_flat_pixel_index_of_b)` for strict tie-breaking; run greedy
      medoids at Euclidean 8D radius `0.38` on `mu_b`, and count clusters with summed `M_b >= 0.01 * sum_all M_b`
      as `body_species_1pct`.
    - `mut_active` i64 `(S,)`: `1` if mutations were active in the interval ending at `t[k]` (`0` at `t == 0`,
      `0` always for `mut_mode == "none"`, `1` for `0 < t <= eff_shutoff` and `0` for `t > eff_shutoff` on
      shutoff arms, `1` for `t > 0` on `border_high` arms).
  - `frames.npz`: `t` i64 `(F,)`, `A` f16 `(F, 3, 128, 128)`, `G` f16 `(F, 8, 128, 128)`, `F` f16 `(F, 128, 128)`.
  - `meta.json`: `world`, `arm`, `arm_idx`, `mut_mode`, `shutoff_step` (effective int or `null`),
    `interact_mode`, `sense_mode`, `primary_control` (str or `null`), `steps`, `recorded_steps`,
    `invalid` (bool), `reason` (str or `null`), `max_drift` (float), `wall_seconds` (float),
    `sha256` (`{"series.npz": ..., "frames.npz": ...}`).

## Dual independent scoring (`dragnet.confirm score` & `dragnet.confirm_recount`)

Both `python -B -m dragnet.confirm score <COLLECTED> <OUT_JSON>` and
`python -B -m dragnet.confirm_recount <COLLECTED> <OUT_JSON>` read ONLY `<COLLECTED>/world-<W>/records/<arm>/{series.npz,meta.json}`
(checking sha256 of `series.npz` against `meta.json["sha256"]["series.npz"]`, plus `mut_active` schedule
validity!) for expected worlds (`(81, 82, 83, 84, 85)` by default, or `--worlds W1,W2,...`).

Exact `core` JSON object produced by both scorers (`{"core": ...}`):
- Iterate `worlds` in sorted integer order, and within each world iterate `ARMS` in exact `arm_idx` `0..7` order.
- Late mask: `late = t >= (200_000 if steps == 300_000 else steps // 2)`.
  Mid mask: `mid = (t >= 50_000) & (t <= 150_000)` if `steps == 300_000` else `late`.
- An arm record is `invalid` if `meta["invalid"]` is True, sha256 of `series.npz` mismatches, any series
  array has nonfinite values, `recorded_steps != steps`, `int(t[-1]) != steps`, `late.sum() < 2`, `mid.sum() < 2`,
  `max_drift > 1e-9`, or `mut_active` violates the arm's shutoff rule.
- If `invalid`:
  `row = {"world": int(w), "arm": arm, "invalid": True, "status": "invalid", "body_end": 0.0, "churn_mid": 0.0, "churn_late": 0.0, "gvar_end": 0.0, "gvar_late_mean": 0.0, "kinds_1pct_late_mean": 0.0, "kinds_1pct_end": 0, "kinds_3pct_end": 0, "body_species_1pct_late_mean": 0.0, "body_species_1pct_end": 0, "within_body_sd_end": 0.0, "bodies_end": 0, "off_plane_end": 0.0, "non_founder_end": 0.0}`.
- Else (`valid`):
  - `_emd_seq(H_sub)`: `cdf = np.cumsum(H_sub, axis=2)`; return `float(np.mean(np.abs(cdf[1:] - cdf[:-1])))`.
  - Compute `churn_mid = _emd_seq(hist_8d[mid])`, `churn_late = _emd_seq(hist_8d[late])`, and all endpoint /
    `late`-mean scalars above.
  - `status` in exact precedence:
    1. `body_end < 200.0` -> `"dead"`
    2. `gvar_end < 0.04 or kinds_1pct_late_mean < 2.0 or body_species_1pct_end < 2` -> `"melted_or_single"`
    3. `churn_late < 0.0050` -> `"frozen"`
    4. else -> `"churning"`
- Treatments in exact order:
  `TREATMENTS = ("border_chase_forage", "border_chase_climate", "shutoff_chase_climate", "shutoff_fusion_fixed69")`.
- For each `T` in `TREATMENTS` and each `w`:
  Let `tr = row(w, T)` and `ct = row(w, PRIMARY_CONTROL[T])`.
  If `tr["invalid"] or ct["invalid"]`: `wv = "invalid"`.
  Else if `(tr["status"] == "churning" and tr["churn_late"] > ct["churn_late"] and (tr["kinds_1pct_late_mean"] > ct["kinds_1pct_late_mean"] or tr["non_founder_end"] >= 0.50))`: `wv = "wins"`.
  Else: `wv = "loses"`.
- Across the evaluated `worlds` (let `N = len(worlds)`):
  For each `T`:
  - `wins = count(wv == "wins")`, `invalid_worlds = count(wv == "invalid")`.
  - If `invalid_worlds > 0`: `verdict = "invalid"`.
  - Else if `wins >= math.ceil(0.8 * N)` (`>= 4` when `N == 5`): `verdict = "confirmed"`.
  - Else if `wins >= 2`: `verdict = "partial"`.
  - Else: `verdict = "refuted"`.
- Synergy diagnostic `chase_vs_push_forage`:
  `{"valid_worlds": int, "chase_beats_push_churn": int, "chase_beats_push_status": int}` comparing
  `border_chase_forage` vs `ctrl_border_push_forage` (`churn_late` strictly greater, and `status == "churning"`
  while push is not or `churn_late` greater).
- `core = {"worlds": [int, ...], "verdicts": {T: {"verdict": str, "wins": int, "total": N, "by_world": {str(w): wv, ...}} for T in TREATMENTS}, "chase_vs_push_forage": ..., "rows": [...]}`.
- Exit code of both scorers: `0` if zero invalid rows across all expected worlds/arms, `2` if any invalid or missing.

## Visuals (`python -B -m dragnet.confirm_render <COLLECTED> <SCORE_JSON> <OUT_DIR>`)

Using `numpy` + `PIL` (`Pillow`) only and reusing `dragnet.render._rgb` + `_legend`:
1. `legend.png`.
2. `confirm-overview.png`: for a representative world (the median-churn world of `border_chase_forage`, e.g.
   world 83 or whichever world is median), all 8 arms stacked as rows across `step 0, 50k (shutoff), 100k, 150k, 200k, 250k, 300k`
   with plain-English labels, verdict badge, species count (`body_species_1pct_end`), `churn_late`, and `% new recipes`!
3. `world-<W>-strips.png` for each of the 5 worlds (`81..85`).
4. Animated GIFs (`180 ms/frame`, 13 frames `0..300k` at 256x256 with `step` + `SHUTOFF` badge at `>= 50k`
   on shutoff arms!) for the 4 treatment arms + matched controls on the representative world.

## 5-box Boat launcher (`dragnet/confirm_fleet.py` + `dragnet/guest_confirm.sh`)

- CLI: `python -B -u -m dragnet.confirm_fleet --art <ART> --approve-launch <COMMIT_SHA> [--worlds 81,82,83,84,85] [--steps 300000]`
- Package clean `HEAD == approve-launch` (all files in `dragnet/boat_fleet.py` plus new `dragnet/confirm*.py`
  and `dragnet/guest_confirm.sh`).
- Boat gate (`~/bin/boat-run limits --json`): `canStart is True`, `nextStartDollars == 0`,
  `keepGoing.enabled is False`, `planIncluded.vmHoursRemaining >= 7.0 * len(worlds)` (`>= 35.0` for 5 worlds).
- Create `--type large --ttl 14400 --name confirm-w<W>-<rand10> --no-env --json`, spacing `7.0`s.
- **CPU model check before upload:** run `LC_ALL=C lscpu` + `nproc`; require `nproc == 8`, `CPU family == 26`,
  `Model == 2`. If non-matching CPU model, tear down immediately (confirm 404 + absent), record `rejected_cpu`
  in `attempt-<N>/hardware.json`, and retry up to `MAX_ATTEMPTS = 14` per world!
- Also retry if guest exits `75` (loaded timing gate `> 38.0` s/1k) or once on transient setup exit.
- Poll every `45`s, printing `PROGRESS world=<W> ...` from `tail -n 1 logs/guest.log`.
- Collect `results.tar.gz`, verify sha256, unpack safely to `<ART>/collected/world-<W>/`, validate
  `world_check.json` and all 8 `meta.json` digests, and **immediately delete that box** (`delete --yes`,
  verify 404 + absent). Do not abort healthy sibling worlds if one world is still retrying.
- In `finally`: tear down any live owned boxes and sweep all attempted `confirm-w*` names.
- After all worlds are collected and zero owned boxes remain live:
  1. Run `dragnet.confirm score` -> `<ART>/scoring/confirm.json`
  2. Run `dragnet.confirm_recount` -> `<ART>/scoring/recount.json`
  3. Assert `core` float-tolerant equality (`atol=1e-12, rtol=0`) between `confirm.json` and `recount.json`,
     saving `<ART>/scoring/agreement.json`
  4. Run `dragnet.confirm_render` -> `<ART>/figures/`
  5. Save `accounting.json` and `COMPLETE.json`.
