# OSCILLIS 96-combo dragnet spec

Fast discovery sweep across 96 distinct mechanism combinations (8 mutation modes x 4 interaction modes x
3 world-pressure modes) on 12 parallel Boat `large` boxes (8 combos per box, strided `combo_id % 12 == shard`),
100,000 steps per run on world 78, float64 CPU JAX. No em dashes anywhere in code, comments, or outputs.

## Combo grid (exact order, `combo_id = 0..95`)

Iterate in deterministic nested order:
- `MUT_MODES` (8): `("steady_low", "steady_high", "eat_low", "eat_high", "border_low", "border_high", "burst_mild", "burst_wild")`
- `INTERACT_MODES` (4): `("push_k6", "push_k16", "fusion_block", "chase_run")`
- `SENSE_MODES` (3): `("forage", "climate", "fixed69")`

`combo_id = (m_idx * 4 + i_idx) * 3 + s_idx`, formatted as `c000` .. `c095`.

## World and physics (`dragnet/sweep.py`)

1. Start from `climate.run._build(world)` (default `world = 78`; 3 unit-norm orthogonal-plane founders
   `f1, f2, f3` in 8D spanned by `r.u, r.v`; `G` has 9 rows with `G[:8]` functional and `G[8] == 0`;
   `food_sense = 10.0`, `per_channel` genome transport).
2. World pressure (`sense_mode`), producing `Ff` of shape `(32, 128, 128)` for `nf.sensorimotor`:
   - `forage`: `Ff_raw = nf.food_features(F, r.p, r.w.bank, r.cfg)`; subtract dish-wide mean per feature:
     `Ff = Ff_raw - jnp.mean(Ff_raw, axis=(-2, -1), keepdims=True)`.
   - `climate`: dish-wide lagged smell using `climate.run`'s wiring 3 slow (`seed = 2026122003`,
     `tau = 20000`): `m_next = m + (_gbar(A, G) - m) / 20000.0`, `s = c_3 * (M_3 @ m_next)` broadcast to
     `(32, 128, 128)`, `m_0 = _gbar(A_0, G_0)`. For other `sense_mode`s, carry dummy `m = zeros(8)`.
   - `fixed69`: World 69 vector `v69 = climate.run._read_signal()` broadcast to `(32, 128, 128)`.
3. Interaction / anti-goo (`interact_mode`), preserving mass `sum(A) + sum(F)` to float64 rounding:
   - `push_k6`: `repulsion_kappa = 6.0`, standard `nf.flow_field` and `nf.reintegrate`.
   - `push_k16`: `repulsion_kappa = 16.0`, standard `nf.flow_field` and `nf.reintegrate`.
   - `fusion_block`: `repulsion_kappa = 6.0`, standard `nf.flow_field`. In transport reintegration,
     `A_new` is computed by the exact `per_channel` loop in `nf.reintegrate` (never altered). For `G_new`,
     let `Atot_old = jnp.sum(A, axis=0)` and `G_res = Gf[:8]`. At each stencil shift `sh = (oi, oj)` in
     `-w..w`, `arriving = jnp.sum(wy * wx * jnp.roll(A, sh, axis=(-2, -1)), axis=0)` and
     `G_src = jnp.roll(Gf, sh, axis=(-2, -1))`; `d2 = jnp.sum((G_src[:8] - G_res) ** 2, axis=0)`;
     `compat = jnp.where(Atot_old > 0.05, jnp.exp(-d2 / 0.15), 1.0)`. Accumulate both compatibility-weighted
     `g_num_c, g_den_c` (using `arriving * compat`) and standard `g_num_s, g_den_s` (using `arriving`);
     where `g_den_c > 1e-12` use `g_num_c / g_den_c`, else where `g_den_s > 1e-30` use `g_num_s / g_den_s`,
     else keep `Gf`. Force row 8 (`G_new[8]`) to 0.
   - `chase_run`: `repulsion_kappa = 6.0` symmetric repulsion PLUS non-reciprocal predator-prey velocity
     before `max_step` saturation: `JG = jnp.stack([-G[1], G[0], -G[3], G[2], -G[5], G[4], -G[7], G[6]])`
     for `G = Gf[:8]`. Smooth `Atot[None] * G` with `nf._repulsion_khat(128, float(cfg.repulsion_radius))`
     via `irfft2(rfft2(Atot[None] * G) * khat, s=(128, 128))` -> `kag` `(8, 128, 128)`. Compute periodic
     gradients `gy, gx = nf._grad2(kag)` and add `6.0 * jnp.sum(JG * gy, axis=0)` to `vy` and
     `6.0 * jnp.sum(JG * gx, axis=0)` to `vx` (broadcast across the 3 channels) before `dy = cfg.dt * vy`,
     `dx = cfg.dt * vx` and the smooth `max_step * tanh(mag / max_step) / mag` scaling; then `nf.reintegrate`.
4. Food reaction and diffusion: `U_eaten = nu.uptake(jnp.sum(A, axis=0), F, r.food)`, then
   `A, F, _, _ = nu.react_stats(A, F, r.food)` and `F = nu.diffuse(F, r.food.diffusion)`.
5. Mutation (`mut_mode`), deterministic key `jax.random.PRNGKey(100_000 + world * 1000 + combo_id)` folded
   with step `t` (`0..steps-1`), mutating `G[:8]` only where `Atot > 0.05`, clipping `G[:8]` to `[-1.0, 1.0]`,
   keeping `G[8] = 0`:
   - Precompute `Khat_mut3`: `rfft2` of torus Gaussian `sigma = 3.0` normalised to unit L2 norm
     (`sqrt(sum(K^2)) == 1`, so `irfft2(rfft2(normal) * Khat_mut3, s=(128, 128))` has unit pointwise variance
     and 3-cell spatial coherence).
   - `steady_low`: every step, `engine.mutation.mutate_genome` with `mutation_rate = 5e-4, threshold = 0.05, bound = 1.0`.
   - `steady_high`: every step, `mutate_genome` with `mutation_rate = 3e-3, threshold = 0.05, bound = 1.0`.
   - `eat_low` / `eat_high`: every 10 steps (`(t + 1) % 10 == 0`, else no-op via `jax.lax.cond`), smooth
     `normal((8, 128, 128))` with `Khat_mut3`, scale by
     `sigma_eat * jnp.clip(U_eaten / (r.food.uptake * jnp.maximum(Atot_pre_react, 0.3)), 0.0, 1.0)` with
     `sigma_eat = 0.02` (`eat_low`) or `0.08` (`eat_high`).
   - `border_low` / `border_high`: every 10 steps (`(t + 1) % 10 == 0`), smooth `normal((8, 128, 128))` with
     `Khat_mut3`, scale by `sigma_b * jnp.tanh(nf.foreign_mass_field(A, G, cfg_k6) / 0.05)` with
     `sigma_b = 0.025` (`border_low`) or `0.09` (`border_high`).
   - `burst_mild` / `burst_wild`: every `period` steps (`500` for `burst_mild`, `250` for `burst_wild`, i.e.
     `(t + 1) % period == 0`), draw random center `(cy, cx)` in `[0, 128)` and one shared 8D vector
     `delta = sigma_burst * normal((8,))` (`0.35` / `0.70`), torus Gaussian envelope `env` of radius `10.0` /
     `12.0` (`env = exp(-(dy^2 + dx^2) / (2 * radius^2))` with peak `1.0`), add `delta[:, None, None] * env[None]`
     where `(Atot > 0.05) & (env > 0.05)`, clip `G[:8]` to `[-1.0, 1.0]`.

## Sampling, records, and CLI (`dragnet/sweep.py`)

- Default schedule (`study`): `steps = 100_000`, `sample_every = 2_000` (51 samples: `0, 2000, ..., 100000`),
  `frame_every = 10_000` (11 frames: `0, 10000, ..., 100000`).
- `--poc` mode: `--shard 0 --num-shards 32 --steps 200`, `sample_every = 100`, `frame_every = 100` (3 combos:
  `c000, c032, c064`), no approval env var required.
- Production shard mode: `python -B -m dragnet.sweep shard --shard <S> --num-shards <N> --out <OUT> [--steps 100000] [--world 78] [--deadline <UNIX>]`
  requires `OSCILLIS_DRAGNET_APPROVED=YES`.
  - Runs a loaded timing gate before stepping: all shard workers (1 per core, up to 8 cores) compile + warm up 50 steps
    and time 200 steps on their assigned combos simultaneously. Compute `timing_sec_per_1k = max_timed * 5.0`.
    If `timing_sec_per_1k > 50.0` (or projected runtime + 240s exceeds `deadline`), write `shard_check.json`
    with `timing_passed: False` and exit with code `75` so the fleet controller can replace a slow host.
  - Otherwise run all assigned combos to `steps`, printing flushed progress every 20,000 steps:
    `shard=<S> combo=c<NNN> step=<STEP>/<STEPS>`.
- Per-combo record `<OUT>/records/c<NNN>/`:
  - `series.npz`:
    - `t` i64 `(S,)`, `body` f64 `(S,)`, `food` f64 `(S,)`, `gbar` f64 `(S, 8)`, `gvar_8d` f64 `(S,)`
      (mass-weighted total variance across the 8 functional dims),
    - Tissue-smoothed 8D metrics (smooth `Atot` and `Atot * G[:8]` with a `sigma = 2.0` sum-1 torus Gaussian so
      pixelwise static noise cancels while real organisms >= 6 cells stay sharp; evaluate on tissue mask
      `Atot > 0.2`):
      - `kinds_8d` i64 `(S,)`: greedy 8D clustering on tissue cells (sort occupied tissue cells or round to a
        fine grid / subsample deterministically if needed, or greedy medoids over all tissue cells sorted by
        descending `Atot`: pick highest-mass unassigned cell as center, assign all cells within Euclidean 8D
        distance `0.38`, repeat, and count clusters holding `>= 0.03` of total tissue mass!),
      - `off_plane_share` f64 `(S,)`: share of tissue mass whose smoothed `g` has off-(u,v)-plane norm
        `||g - u(u.g) - v(v.g)||_2 > 0.25` AND `||g||_2 > 0.35`,
      - `non_founder_share` f64 `(S,)`: share of tissue mass whose smoothed `g` has
        `min_k ||g - f_k||_2 > 0.50` AND `||g||_2 > 0.45` (excludes melted zero-soup!),
      - `n_bodies` i64 `(S,)`: periodic 8-connected components of `Atot > 0.2` with mass `>= 5.0`,
      - `hist_8d` f64 `(S, 8, 40)`: for each of the 8 dims, mass-weighted histogram of smoothed `g[d]` over
        40 uniform bins on `[-1.2, 1.2]`, normalised to sum to 1 (or zeros if `body == 0`).
  - `frames.npz`: `t` i64 `(F,)`, `A` f16 `(F, 3, 128, 128)`, `G` f16 `(F, 8, 128, 128)`, `F` f16 `(F, 128, 128)`.
  - `meta.json`: `combo_id`, `combo_code` (`c000`), `world`, `mut_mode`, `interact_mode`, `sense_mode`,
    `steps`, `invalid` (bool), `reason`, `max_drift`, `wall_seconds`, `sha256` (`series.npz`, `frames.npz`).
    If conservation drift `> 1e-9` (ignoring genome clipping, which never touches `A` or `F`) or nonfinite or
    `body <= 0`, stop that combo cleanly and mark `invalid: true` with `reason` (do not crash sibling combos!).

## Auto-trash and leaderboard (`python -B -m dragnet.sweep score <COLLECTED> <OUT_JSON>`)

Accept `<COLLECTED>` containing either `shard-*/records/c*` or `records/c*`.
For each combo, compute late window (`t >= 60%` of `steps`, i.e. `60k..100k` in study, `t` indices `-21:`) metrics:
- `churn_8d`: mean over consecutive sample pairs in the late window of the 8-dim average 1D Earth-Mover
  Distance `(1/8) * sum_{d=0..7} (1/40) * sum_b |cdf_1[d, b] - cdf_2[d, b]|`.
- `kinds_late_mean`: mean of `kinds_8d` over the late window; `kinds_end`: `kinds_8d[-1]`.
- `gvar_end`: `gvar_8d[-1]`; `off_plane_end`: `off_plane_share[-1]`; `non_founder_end`: `non_founder_share[-1]`;
  `bodies_end`: `n_bodies[-1]`.
- Auto-trash rules (checked in order):
  1. `invalid` or `body[-1] < 200.0` -> `trashed = "dead_or_invalid"`
  2. `kinds_end < 2` or `gvar_end < 0.04` -> `trashed = "melted_soup"`
  3. `churn_8d < 0.0025` -> `trashed = "frozen"`
  4. else `trashed = None` (survivor!).
- Ranking score for survivors (and Tie-breaker for trashed):
  `score = churn_8d * (1.0 + 0.5 * min(kinds_late_mean, 6.0)) * (1.0 + off_plane_end + 0.5 * non_founder_end)`
  Sort survivors descending by `score`. Write JSON with `summary` (counts by trash reason, survivor count,
  breakdowns by `mut_mode`, `interact_mode`, `sense_mode`), `survivors` (full list), `top10`, and `all_combos`.

## Visuals (`python -B -m dragnet.render <COLLECTED> <LEADERBOARD_JSON> <OUT_DIR> [--top 6]`)

Use only `numpy` and `PIL` (`Pillow`), no `matplotlib`.
8D-aware color rule so melted soup, original founders, and evolved 8D mutants look unmistakably different:
- Let `u, v` be the founder-plane basis from `climate.run._triangle()`, and build a deterministic 6-vector
  orthonormal basis `W_perp` `(6, 8)` orthogonal to `u, v` (QR of `eye(8)` after `u, v`).
- At each pixel, `mass = A.sum(axis=0)`, brightness `B = clip(mass / P99, 0, 1)` where `P99` is the 99th
  percentile of `mass` across that combo's frames (floor `1.0`).
- Founder-plane coords `a = u . g`, `b = v . g`; barycentric `w = clip([(1+2a)/3, (1-a+sqrt(3)b)/3, (1-a-sqrt(3)b)/3], 0, 1)`;
  plane norm `r_plane = clip(sqrt(a^2 + b^2), 0, 1)`.
  Pure founder RGB `rgb_plane` normalises `w / max(w)` blended with mid-grey `[0.42, 0.42, 0.42]` by `r_plane`
  (`r_plane * (w / max(w)) + (1 - r_plane) * 0.42`), so `g = 0` melted soup is visibly dull grey `(107, 107, 107)`,
  NOT bright white!
- Off-plane projection `p = W_perp @ g` `(6,)`, `r_perp = clip(||p||_2 / 0.8, 0, 1)`. Map the 6 off-plane coords
  to 3 vivid non-primary channels `[gold, cyan, magenta]` (e.g. `c1 = clip(0.5 + 0.8*p[0] - 0.5*p[1], 0, 1)` etc.
  giving saturated yellow/cyan/magenta/violet hues when `r_perp` is large) and blend `rgb = (1 - 0.75*r_perp)*rgb_plane + 0.75*r_perp*rgb_perp`,
  then multiply by `255 * B`.
- Outputs in `<OUT_DIR>`:
  1. `top-survivors.png`: rows = top `N` combos (survivors ahead, padded with top non-survivors if fewer than
     `N` survive, clearly labelled SURVIVOR or TRASHED), columns = frames at `0, 20k, 40k, 60k, 80k, 100k`
     (or available frames in POC), 1.5x or 2x upscaled, legible title per row with rank, combo code, plain
     English rules, `kinds`, `churn`, and `% new recipes`.
  2. For each of those `N` combos: `rank<R>-<combo_code>-strip.png` and `rank<R>-<combo_code>.gif` (all frames,
     180 ms/frame, 2x upscaled to 256x256 with step label).
  3. `legend.png`: shows Founders 1/2/3 (Red/Green/Blue), Melted Soup (Grey), and Off-Plane New Mutants
     (Gold/Cyan/Magenta).

## Boat 12-box fleet (`dragnet/boat_fleet.py` + `dragnet/guest_shard.sh`)

- CLI: `python -B -u -m dragnet.boat_fleet --art <ART> --approve-launch <COMMIT_SHA> [--num-shards 12] [--steps 100000] [--world 78]`
- Source packaging: clean git HEAD == `approve-launch` in repo root; tar `dragnet/*.py`, `dragnet/guest_shard.sh`,
  and all engine/climate/common/scripts/reversal/unseen/species files needed to import and run `dragnet.sweep`,
  plus `MANIFEST.json` with SHA-256s.
- Pre-launch Boat gate (`~/bin/boat-run limits --json`): require `canStart is True`, `nextStartDollars == 0`,
  `keepGoing.enabled is False`, `planIncluded.vmHoursRemaining >= 4.5 * num_shards` (e.g. `>= 54.0` for 12 shards).
- Box lifecycle (adapt `climate/ops/boatlib.py` & `launch_boat.py` best practices):
  - Create boxes with `--type large --ttl 7200 --name dragnet-s<SS>-<rand10> --no-env --json`, staggering starts
    by `7.0` seconds so we stay well below `creationRatePerMinute: 12`.
  - Record every attempted `name` before calling `boat-run new`. On timeout/nonzero/missing ID, reap any live
    box matching that exact `name` (`list --all --json` -> `info` -> `delete --yes` -> confirm 404 + absent).
  - Do NOT reject CPU models by `lscpu` family/model (accept any 8-vCPU `large` box!). Record `lscpu` summary.
  - Upload `source.tar.gz` and `guest_shard.sh` to `$HOME/work`, verify sha256 on guest, start detached via
    `boat-run exec <bid> --detach --json -- bash -lc ...` immediately per shard (no need to block faster shards
    on slower creates!).
  - Poll active shards every `45` seconds. `logs/run.exit` is the ONLY completion signal (never grep `--status`
    text for words!).
  - If `run.exit` is `75` (loaded timing gate too slow on that host) and `attempt == 1`, delete that box,
    confirm absence, and stage 1 replacement box for that shard (`max_attempts = 4`).
  - As soon as a shard finishes with `run.exit == 0`, verify `results.tar.gz.sha256`, `scp` `results.tar.gz` to
    `<ART>/shard-<SS>/`, verify sha256 locally, unpack safely (no symlinks/path traversal, verify `shard_check.json`
    and expected combo `meta.json` sha256s) into `<ART>/collected/shard-<SS>/`, and **immediately delete that
    box** (`delete --yes`, confirm 404 + absent from `list --all --json`) so fast boxes stop billing at once!
  - In `finally`: tear down any un-deleted owned boxes and sweep all attempted `dragnet-s*` names created by
    this process.
  - After all shards are collected and zero owned/attempted boxes remain active, run `dragnet.sweep score`
    to `<ART>/leaderboard.json` and `dragnet.render` to `<ART>/figures/`, write `<ART>/accounting.json` and
    `<ART>/COMPLETE.json`, and exit 0.
