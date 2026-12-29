# flux-lenia

![Four 128 by 128 dishes of OSCILLIS world 57 after 50,000 steps when the frozen starting body map is slid 32 cells north, east, south or west at 1 cell per 500 steps. Dotted outlines mark the starting spot; cyan outlines mark the 32-cell shifted map spot; warm density shows the relocated creature inside each shifted outline. Beside it: 40 of 40 slid runs within 2.2 cells, 7.9e-15 max relative mass drift, 2,736 of 2,736 values and verdicts matched between the JAX engine and a blind NumPy checker.](docs/figures/hero.svg)

Mass-conserving continuous cellular automata with learned local dynamics, an advected per-cell genome field, and closed-dish nutrient cycling. The local update is a differentiable sensory-motor network wrapped in flux-form reintegration transport, so mass is conserved to floating-point rounding (`~1e-16` relative without food, `<= 7.9e-15` over 50,000 steps with food uptake, decay and diffusion).

## Does it matter which part senses light?

Moving the same light sensitivity from the middle of a simulated pattern to its edge changed where the material ended up. In the [held-out light study](study/light/results/fable/FINDINGS.md), edge sensing beat core sensing on whole-pattern approach in **11 of 12 matched starts**, by a median **5.38 percentage points**. Scattered sensing passed the rule for moving initially blind material in **5 of 12 starts** (10 required). No intact swimmer was demonstrated: 11 starts were already unsuitable, and the remaining pattern split even in darkness.

<img src="study/light/visuals/placement.gif" width="760" alt="Five saved steps of three copies of start 2101 under a north lamp. The same 40% sensing mass starts in the core, at the edge or scattered. Blue means zero local sensitivity, amber means full sensitivity and pale means 40%. The scattered copy turns pale as the material mixes.">

*Watch the speckles in the right dish fade. The white ring marks the lamp. This is one held-out example, not the average: for this particular lamp, the core beat the edge.*

[See all 12 starts](study/light/results/fable/FINDINGS.md) · [Static comparison](study/light/visuals/mixing.png) · [Study and film](study/light/README.md) · [Offline replay](study/light/REPLAY.md)

### Can a sighted minority steer the rest?

Only **3 of 31** simulated species stayed intact on both dark starts. We gave 40% of each body's mass the ability to sense light and kept the other 60% blind. In **30 of 36** trials the body stayed together at every check. **None passed the steering test.** Even with all the mass sensing light, the best intact approach closed just **0.55%** of the distance to the lamp. The test required more than **5%**.

<img src="study/light/visuals/intact/hosts.gif" width="600" alt="Five saved observations compare Tendril, Nodulus and Bifida. On the left, 40% of the mass senses a lamp to the south. On the right, the same starting bodies remain in darkness. Their shapes change without demonstrated steering.">

*Compare each row across the two columns. Both show total density, not which material can see. These examples use the same start and scattered layout for each species. The 36 trials reuse six starts across two layouts and three lamp directions.*

[Follow-up findings and controls](study/light/results/intact/FINDINGS.md) · [Results overview](study/light/visuals/intact/overview.png) · [Offline replay](study/light/REPLAY_INTACT.md)

## In short

- **Conservation is architectural, not penalized.** Each cell's mass moves to a sub-cell destination and splits bilinearly across a partition of unity, while food uptake and body decay exchange equal and opposite quantities.
- **Sensor maps lock onto the body and steer it across the dish ([`study/`](study/README.md), 15 studies).** On unfamiliar food layouts, showing the true food map gave no one-step feeding gain (`0/15` seeds passed), whereas an inverted map of the creature's own body density increased one-step intake in lifelong-sensing states (`10/10` pulse and density seeds, `10/15` overall) and held those 10 creatures in place over 50,000 steps. Shifting that frozen starting body map 32 cells steered the creature to the new location in `10/10` worlds (`39/40` direction runs when slid 1 cell per 500 steps; `40/40` within `2.2` cells of target, `+1.6%` median late food cost, `7/10` worlds inside the strict `5%` bar where `8` were needed).
- **Two-lineage selection and genome turnover ([`docs/`](docs/GPU-CAMPAIGN-2026-11-18.md), [`dragnet/`](dragnet/REPLAY.md)).** Replacing mean genome advection with exact per-channel transport removed an earlier `10`-point neutral drift artifact (`<= 3.4e-15`). Across a 7,173-run 30-species scan and 300,000-step horizons, food sensing produced selection in OSCILLIS and VAGRANT without raising the 30-species count significantly (`p = 0.1185`), while adding localized boundary mutation sustained genome-vector turnover in `5/5` unseen worlds.
- **Every study ships with its misses, limits and offline rechecks.** Protocols and decision thresholds were committed locally before test runs; blind pure-NumPy checkers replay and rescore the sensor and steering runs without JAX or the engine; failed hypotheses remain in the main index alongside passes.

## Results across the repository

Each study fixed its decision rule before running its test panel. Detailed limits appear in each linked report and in the sections below.

| Arc | Question | Scope | Result by its written rule | Offline check & report |
| --- | --- | --- | --- | --- |
| Discovery & oracle | Screen random genomes for strict division (`>= 10%` offspring mass) and tracked behaviours | 120 candidates, 3 curated species | 7 strict dividers (6 viable); MITOSA pursuit established; phototaxis `0/3` | [`hunts/CAMPAIGN.md`](hunts/CAMPAIGN.md), `scripts/selftest.py` |
| Exact genome transport | Does two-lineage neutral drift come from genome advection bias? | 45 runs across 3 species | **yes**: per-channel transport cuts neutral shift from `~10` points to `<= 3.4e-15` | [`GENOME-TRANSPORT`](docs/GENOME-TRANSPORT-2026-11-10.md) |
| Two-lineage food selection | Does random `W1f` food sensing cause takeover across 30 species and 300k steps? | 7,173 scan runs + 900 long runs | OSCILLIS takes over at 300k (`0.977` share); 30-species count `12/30` vs `5/29` (`p = 0.1185`, missed) | [`GPU-CAMPAIGN`](docs/GPU-CAMPAIGN-2026-11-18.md), [`HORIZON-300K`](docs/HORIZON-300K-SUMMARY-2026-11-18.md) |
| Signal locality & fixed readings | Do map-wide averages or constant scalars reproduce local food dominance? | Four 5-world OSCILLIS follow-ups | density penalty removal narrowed contests; locality start check rejected; fixed vs updating **mixed** (`2/5` vs `5/5` at `90%`) | [`density/`](density/results/modal-61-65/README.md), [`locality/`](locality/results/modal-61-65/README.md), [`fixed/`](fixed/results/modal-61-65/README.md), [`late/`](late/results/modal-61-65/README.md) |
| Spatial patterns & flow forecasts | What predicts one-step feeding change when switching sensing on? | 7 studies (2 exact, 5 simulator) | matching all triples failed to fix response; marked-L rule **failed**; frozen flow forecast **passed** (`91.6%` lower MAE on 15 reached pairs) | [`study/README.md`](study/README.md), [`FLOW_REPLAY.md`](study/FLOW_REPLAY.md) |
| True map vs body mirror (1 step) | Does the sensor need true food coordinates, or an inverted map of the body? | 5 studies on 30 reached states | true map on foreign food **failed** (`0/15`); fixed body mirror `10/15` (`0/5` switched, `10/10` lifelong; missed `12/15`); donor swaps `10/15` & `12/15` | [`cue_accuracy`](study/cue_accuracy/REPORT.md), [`body_mirror`](study/body_mirror/README.md), [`donor_total`](study/donor_total/README.md) |
| Live vs frozen body map (50k steps) | Can a live or frozen body map replace real food sensing over 50,000 steps? | 15 worlds x 6 copies | **missed overall** (`6/15` live, `10/15` frozen; `12` needed); frozen map held **9/10** lifelong worlds within `5%` on food and **10/10** in place | [`live_body_map`](study/live_body_map/README.md) |
| Sudden 32-cell map jump (50k steps) | Does shifting the frozen starting body map 32 cells steer the creature? | 10 lifelong worlds x 6 copies | **steers (`10/10` worlds, `36/40` runs)**; `5%` food check **missed (`2/10`, `+5.9%` median food left)** | [`moved_body_map`](study/moved_body_map/README.md) |
| Gradual 32-cell map slide (50k steps) | Does sliding the frozen map 1 cell per 500 steps eliminate the feeding cost? | 10 lifelong worlds x 6 copies | **steers (`10/10`, `39/40`, `40/40` within `2.2` cells)**; food cost cut to **`+1.6%` median**, **`7/10` at `5%` bar** (missed `8/10` by 1 world) | [`gradual_body_map`](study/gradual_body_map/README.md) |
| Light-sensitivity placement | Does it matter where the same 40% of mass starts sensing light? | One-start discovery; 12 matched held-out starts | Edge beat core for the whole pattern: **`11/12`, median `+5.38 pp`**. Scattered sensing missed the initially blind-material rule: **`5/12`**, `10` required. No intact swimmer. | [Light study](study/light/README.md), [held-out report](study/light/results/fable/FINDINGS.md) |
| Intact-host light follow-up | Can a permanently light-sensitive minority steer a blind majority? | 31 candidate types × 2 dark starts; 6 admitted starts reused across 2 layouts and 3 lamps | **`3/31`** passed both dark starts. **`30/36`** minority trials stayed intact; **`0/36`** met the steering rule. Full-body sensing also missed. | [Follow-up findings](study/light/results/intact/FINDINGS.md), [offline replay](study/light/REPLAY_INTACT.md) |
| Genome turnover at 300k steps | Does localized boundary mutation sustain genome-vector turnover on new worlds? | 96-run search + 5 unseen worlds | **passed (`5/5` worlds with local food, `4/5` map-wide)**; engineered mutation rule, control without chase also turned over in `5/5` | [`dragnet/REPLAY.md`](dragnet/REPLAY.md), [`OSCILLIS-CONFIRM`](docs/OSCILLIS-CONFIRM.md) |
| Chase reversal | Does changing which side chases change who wins? | 80 OSCILLIS matchups x 3 chase settings x 2 positions, from 5 source histories | **supported**: reversing the rule changed the winner in `51/80`, `49` of them toward the side newly pushed away; its direction, not tracked movement, was tested | [`findings`](chase/results/boat-cpu-92001-92040/README.md), [`OSCILLIS-CHASE`](docs/OSCILLIS-CHASE.md), [`chase/replay.py`](chase/replay.py) |

## Reproduce

Rescore and verify the committed studies offline from tracked files (needs only Python 3 and NumPy; runs no JAX simulation):

```bash
python3 -B study/verify_arc.py      # checksums, blind NumPy comparisons & report numbers for the body-map arc (~10 s)
python3 -B study/replay.py          # exact-math spatial studies: ring, law, tiles (stdlib only)
python3 -B -m dragnet.replay        # rescore the 96-run search and 5-world confirmation
python3 -B -m chase.replay          # rescore the chase reversal games (Python 3.13.5, NumPy 2.5.2)
```

For the [light study](study/light/REPLAY.md), run `python -B -m study.light.replay` to verify four archives and reproduce the 372 held-out scores offline. For the [intact-host follow-up](study/light/REPLAY_INTACT.md), run `python -B -m study.light.replay_intact` to verify and rescore its saved observations.

Run the JAX engine, full one-step simulator replays, discovery loop and interactive viewport:

```bash
pip install -r requirements.txt

python3 scripts/selftest.py                   # verify core conservation, sharpness, tracker & tools (27 checks)
python3 study/replay.py --engine              # rerun pair, triple & marked-L simulator fixtures
python3 study/replay_flow.py                  # regenerate threshold-flow & reached-flow forecasts (25 checks)
python3 scripts/discover.py screen --n 15     # sample candidate genomes (--shard i --nshards n to parallelize)
python3 scripts/discover.py curate --target 3 # verify, record & write species reports into hunts/
streamlit run app/viewer.py                   # interactive viewport (spawn, mutate, scalpel, lamp)
```

## Sensor cues and body-map steering

Across eight linked studies in [`study/`](study/README.md#part-ii-sensor-cues-and-body-map-steering-8-studies), keeping edible food untouched while replacing only the field shown to OSCILLIS's food sensor isolated what the sensor actually does:

1. **True food coordinates give no advantage on an unfamiliar food layout.** In [`cue_accuracy`](study/cue_accuracy/NOTES.md), showing where food really sat on a foreign food field passed in `0/15` sensing-on checkpoints (`14/15` ate less than with mismatched maps). At home, the creature's own food field already had a deep trough under its body.
2. **An inverted map of the starting body reproduces the home effect and anchors lifelong-sensing creatures.** Assigning low apparent food where the body is dense (`body_mirror`, `donor_mirror`, `scaled_donor`, `donor_total`) matched or beat the real food map in all `10/10` lifelong-sensing checkpoints (`56` to `65`), while failing in the `5` checkpoints whose sensing switched on mid-history (`51` to `55`). Over 50,000 steps ([`live_body_map`](study/live_body_map/REPORT.md)), updating that body map every step let creatures drift and starve (`6/15`), whereas freezing the step-0 body map held all `10` lifelong creatures at their starting spot (`9/10` within `5%` of real food sensing on uneaten food; `10/15` overall against a `12/15` bar).
3. **Moving the frozen body map steers the creature across the dish.** Shifting the frozen map 32 of 128 cells north, east, south or west all at once ([`moved_body_map`](study/moved_body_map/REPORT.md)) relocated the body in `10/10` lifelong worlds (`36/40` direction runs), with a `+18%` mid-crossing hunger bump around step 3,000 and `+5.9%` median late uneaten food (`2/10` worlds within `5%`). Sliding the same map 1 cell every 500 steps ([`gradual_body_map`](study/gradual_body_map/REPORT.md)) kept the creature locked onto the moving map throughout (`minimum correlation >= 0.51` in all `40/40` runs), landed all `40/40` within `2.2` cells of target at `0.80` median pattern match (up from `0.59`), eliminated the step-3,000 hunger shock in `40/40` runs, and cut median late uneaten food to `+1.6%` (`7/10` worlds within `5%`; `8/10` at `6%`; all `40/40` runs within `+10.9%`).

| Sudden 32-cell jump (`study/moved_body_map`) | Gradual 1-cell / 500-step slide (`study/gradual_body_map`) |
| --- | --- |
| ![Bodies after a sudden 32-cell map jump](study/moved_body_map/figures/bodies.png) | ![Gradual slide vs sudden jump](study/gradual_body_map/figures/comparison.png) |

**What these steering results do not mean:**

- **Physical setpoint, not planning or representation.** Following a displaced sensory input shows that the frozen pattern acts as a spatial attractor for the closed-loop flow field. It does not show internal goal representation, navigation or choice.
- **Same 10 lifelong checkpoints.** Seeds `56` to `65` were selected after observing that an unmoved frozen map anchored lifelong-sensing histories (unlike `4/5` switched histories in `51` to `55`), and were reused across `moved_body_map` and `gradual_body_map` for exact world-for-world pairing. Out-of-sample generalization to unseen seeds requires a separate test.
- **Local commit order is not public preregistration.** Frozen manifests and blind NumPy checkers were committed locally before test runs; see [`study/gradual_body_map/verification/README.md`](study/gradual_body_map/verification/README.md).

## How the dynamics work

Each step, for every cell:

```text
U_k   = A[src_k] (*) ring_k                  multi-scale perception (radii 3..45 px)
B_k   = bell(U_k)                            Lenia-style growth features
Ff    = food_features(F)                     optional sensory input (off when food_sense = 0)
h     = tanh(FiLM_G(W1 [U, B, A, light] + W1f Ff))   MLP conditioned on local genome G
E,g,t = W2 h                                 growth potential, flux gain, drift angle
v_c   = g_c R(t_c) grad(E_c) - alpha grad(A_total)   rotated non-gradient velocity + repulsion
A, G  = reintegrate(A, G, dt v)              mass-conserving transport + per-channel genome carry
A, F  = react_and_diffuse(A, F)              exact body-food exchange + periodic Laplacian diffusion
```

- **Nothing blurs.** Donor-cell upwinding smears compact bodies into uniform soup; bilinear reintegration tracking preserves sharp edges over tens of thousands of steps.
- **The flow is not a gradient.** `R(t_c)` rotates velocity away from `grad(E)`, producing self-propulsion and internal circulation rather than relaxation to a static minimum.
- **Localized genomes and contact repulsion.** Each cell carries its own parameter vector `G` (`per_channel` transport advects channel-specific blocks with their own mass, keeping neutral competition drift below `3.4e-15`), and conditional repulsion (`kappa`) keeps distinct lineages apart on contact.

## What the oracle will and will not claim

- **Division, not shedding.** Offspring must survive and carry at least `10%` of parent mass; shedding debris (`0.3%` to `2.6%` of parent mass) is reported separately as raw fission and excluded from strict division.
- **Phototaxis must track a moving lamp** across three lamp positions (`0` of the `3` curated random-brain species passed, as expected without selection).
- **A gait is not 2-frame jitter** (minimum period `4` frames), and **pursuit requires a moving target**.
- **Presets are spawn seeds, not behavioural claims.** `PREDATOR`, `SWARMER`, `PLANT` and `AMOEBA` are coordinates in genome space; labels in `hunts/SPECIES_*.md` come from the fine-cadence (`6`-step) oracle pass with raw numbers attached.

Curated species from the 2026-08-28 discovery screen (`120` candidates, [`hunts/CAMPAIGN.md`](hunts/CAMPAIGN.md)):

| Species | Seed | Alpha | Strict divisions (screen / recording) | Largest offspring | Behaviours established |
| --- | ---: | ---: | --- | --- | --- |
| OSCILLIS | 442 | 0.35 | 4 of 4 raw / 3 of 4 | 41% of parent | none |
| MITOSA | 350 | 0.20 | 5 of 7 raw / 13 of 22 | 56% of parent | predatory pursuit |
| VAGRANT | 458 | 0.35 | 3 of 6 raw / 5 of 9 | 88% of parent | none |

## Selection and genome-turnover details

The November 2026 two-lineage selection series ([`docs/GPU-CAMPAIGN-2026-11-18.md`](docs/GPU-CAMPAIGN-2026-11-18.md)) tested whether one random food coupling (`W1f`) drives competitive takeover across 30 species and 300,000 steps; body plus food stayed conserved within `6.76e-15` relative drift across all `7,173` completed scan runs (`27` VAGRANT sensor-off runs missing). Four December 2026 five-world OSCILLIS follow-ups then probed low-density feeding penalties ([`density/`](density/results/modal-61-65/README.md)), local vs spatial-mean food features ([`locality/`](locality/results/modal-61-65/README.md), start-check rejected at `2.22e-16`), initial vs updating readings ([`fixed/`](fixed/results/modal-61-65/README.md), mixed), and late-food constants ([`late/`](late/results/modal-61-65/README.md)). Finally, [`dragnet/REPLAY.md`](dragnet/REPLAY.md) and [`docs/OSCILLIS-CONFIRM.md`](docs/OSCILLIS-CONFIRM.md) tested a 96-run parameter search on five unseen 300,000-step worlds (`81` to `85`), confirming ongoing genome-vector turnover under boundary-triggered mutation (`5/5` with local food, `4/5` with spatial-mean food, `5/5` in the no-chase mutation control; `1/5` and `0/5` when mutation stopped at step `50,000`). None of the selection or turnover results establishes open-ended speciation or ecological predation.

## Repository map

| Path | What it is |
| --- | --- |
| `engine/` | `neural_field.py` (perception, FiLM MLP, flow, reintegration), `nutrient.py` (food, neutral tag, mutation), `novelty_oracle.py`, `render.py` |
| `study/` | 15 self-contained mechanistic studies on spatial response, flow forecasts, sensor cues and body-map steering ([`study/README.md`](study/README.md)) |
| `study/light/` | Separate light-sensitivity discovery and held-out study, recordings and offline rescoring ([`study/light/README.md`](study/light/README.md)) |
| `dragnet/`, `climate/` | 300,000-step genome-turnover search, 5-world confirmation and offline rescoring ([`dragnet/REPLAY.md`](dragnet/REPLAY.md)) |
| `density/`, `locality/`, `fixed/`, `late/`, `reversal/` | 300,000-step OSCILLIS feeding-threshold and sensory-signal follow-ups (checkpoints `51` to `65` reused in `study/`) |
| `hunts/`, `outputs/` | 2026-08-28 discovery campaign records, curated species genomes (`outputs/species/`), and November campaign logs |
| `docs/` | Architecture ([`ARCHITECTURE.md`](docs/ARCHITECTURE.md)), measurement post-mortems ([`FINDINGS.md`](docs/FINDINGS.md)), [`ROADMAP.md`](docs/ROADMAP.md), and dated campaign design/result docs |
| `scripts/`, `app/` | `selftest.py`, `discover.py`, `food_selection.py`, `make_readme_hero.py`, and the Streamlit viewport (`app/viewer.py`) |

## What this is for, and prior work

Two separate things live here. One is a transferable engineering pattern: **conservation by construction** in learned continuous dynamics via flux-form finite-volume transport (`~1e-16` drift over thousands of steps), avoiding the rollout blow-ups of penalty-enforced neural surrogates. The other is an empirical probe into what learned mass-conserving controllers actually do under closed-dish resource competition ([`docs/ROADMAP.md`](docs/ROADMAP.md)).

This engine builds directly on **Lenia** (Chan, 2019, shell kernels and bell growth), **Flow Lenia** (Plantec et al., 2022, mass-conserving reintegration tracking and advected parameter fields), **Growing Neural Cellular Automata** (Mordvintsev et al., 2020, differentiable local MLPs), and **Reintegration tracking** (Moroz, 2020). Flux-reinforced adaptive transport networks (**Physarum**, Nakagaki et al., 2000; Tero et al., 2010) are not implemented here. Earlier linear upwind-advection code (`engine/physics.py`, `engine/oracle.py`, `scripts/run_hunt.py`) is kept intact so `hunts/HUNT_*.md` stays reproducible.
