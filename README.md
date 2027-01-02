# flux-lenia

A continuous cellular automaton where simulated creatures move, eat and divide in a closed dish. Food becomes body mass, and decay turns it back into food. A small network with fixed random weights controls movement. Nothing is trained.

## Move what a creature senses, not its food

We gave OSCILLIS a false food signal: an inverted picture of its own starting shape. Then we slid that picture around a square, one cell every 500 steps. The simulator still let the real food diffuse and the body eat it. The controller had never been trained to follow a route.

**All 20 tours passed the pattern check back at the start. Only 15 hit every checkpoint on the way.** We tested both directions from each of ten starting worlds. Seven worlds passed both ways, short of the eight required.

<img src="study/loop_body_map/visuals/tour.gif" width="760" alt="Recorded clockwise and counterclockwise tours of an OSCILLIS body while the picture given to its food sensor slides round a square.">

*World 103, chosen after scoring. Cyan outlines the moving input. Amber shows the simulated body. At the far corner, step 32,000, the counterclockwise copy misses by [0.0017](study/loop_body_map/verification/MARGINS.md). Watch the ring in the lower right of that dish at the end. It is almost empty, yet both copies pass the return check.*

**[Explore all ten worlds offline](study/loop_body_map/viewer/README.md)** · [Report](study/loop_body_map/REPORT.md) · [Protocol](study/loop_body_map/PROTOCOL.md) · [About the visuals](study/loop_body_map/visuals/README.md)

### Did the same material make all four stops?

We marked a dense patch of OSCILLIS with virtual dye and repeated the route both ways from the same ten starts. The dye stays with the material even when it turns into food and is eaten again.

**The pattern came home on all 20 trips. Very little of the dye made every stop.** In world 102 clockwise, `12.73%` of the starting dye was in the home region at the fourth stop. Only `0.154%` had also made the three earlier stops. We chose that example before seeing the dye results. [Compare all 20 trips](study/theseus/README.md).

The [Ship of Theseus study](study/theseus/REPORT.md) follows one patch under a proportional mixing rule. A missed stop does not mean the material vanished. We compared the patch with the rest of the dish, the same trip inspected in the wrong order, and a control where the map stayed still. The [Lean proof](study/theseus/lean/README.md) shows why counting visits can give a different answer from counting complete trips. It does not certify the simulator.

[Open the replay file](study/theseus/viewer/index.html) · [Try the four-cell counterexample](study/theseus/lean/same-film.html). For either page, use **Download raw file** and open the saved HTML in a browser.

[20 OSCILLIS studies](study/README.md) · [Light studies](#does-it-matter-which-part-senses-light) · [Reproduce](#reproduce) · [How the simulator works](#how-the-dynamics-work)

## Round the square

At each checkpoint we asked: does the arrangement of dense and sparse regions look more like the starting pattern placed here than at the other corners? It also had to win by a set margin and match at least half as well as the unmoved copy matched its start. We scored three turns at steps 16,000, 32,000 and 48,000. The map reached home at step 63,501. The fourth leg ended at 64,000, followed by a 16,000-step hold before we scored the return. The [exact thresholds](study/loop_body_map/PROTOCOL.md#quantities) apply at those four moments, not between them.

<img src="study/loop_body_map/visuals/waypoints.png" width="760" alt="Static view of the square-loop checkpoints across the ten worlds in both directions, including missed checkpoints.">

- **New: round a square and back.** Both directions completed in `7/10` worlds (`2/5` and `5/5` by group). The rule required `8/10` overall and at least 3 per group. All seven misses occurred on the way out or around, four at the far corner. An [independent checker](study/loop_body_map/verification/README.md) replayed short sections and reproduced the score from the saved runs.

| Square-loop measure | Result |
| --- | --- |
| Both directions completed (primary; `8` and 3 per group needed) | **`7/10`** worlds (`2/5`, `5/5`): missed |
| Single tours completed / waypoints hit | `15/20` / `73/80` |
| Final body pattern matched home after the hold | `20/20` tours |
| Both loops completed and each body left at most `5%` more food than with the unmoved map | `6/10` worlds |
| Unmoved map held the body / stood in for real sensing | `10/10` / `7/10` worlds |

The final pattern hit measures how closely the arrangement of denser and thinner regions resembles the starting pattern. It does not mean all the mass returned to its original position. The median circular center-of-mass offset was `17.15` cells, compared with `10.6` even when the map stayed still. [See the pattern and the mass side by side](study/loop_body_map/figures/return_vs_com.png). The two directions share one starting world, so they are not independent trials.

[What came back?](study/loop_body_map/WHAT_RETURNED.md) A thought experiment shows why a shape can persist even as its material changes.

## Before the square: a straight slide

![Four copies of OSCILLIS world 57 after a straight slide north, east, south or west. Warm colors show body density, dotted outlines mark the start and cyan outlines mark the target.](docs/figures/hero.svg)

*The [straight slide](study/gradual_body_map/README.md), not the square route. World 57 is shown. On worlds 56 to 65, the best pattern match finished within 2.2 cells of the target in all 40 runs, measured after scoring. The 2,736 comparisons are two scorings of the same records, not a second simulation.*

| Sudden 32-cell jump (`study/moved_body_map`) | Gradual 1-cell / 500-step slide (`study/gradual_body_map`) |
| --- | --- |
| ![Bodies after a sudden 32-cell map jump](study/moved_body_map/figures/bodies.png) | ![Gradual slide vs sudden jump](study/gradual_body_map/figures/comparison.png) |

*Left: the sudden jump. Right: the gradual slide compared with the jump.*

## Does it matter which part senses light?

Four light studies, separate from the 20-study OSCILLIS series. The map is not involved here: a lamp acts on light-sensitive material.

Moving the same light sensitivity from the middle of a simulated pattern to its edge changed where the material ended up. In the [held-out light study](study/light/results/fable/FINDINGS.md), edge sensing beat core sensing on whole-pattern approach in **11 of 12 matched starts**, by a median **5.38 percentage points**. Scattered sensing passed the rule for moving initially blind material in **5 of 12 starts** (10 required). No intact swimmer was demonstrated: 11 starts were already unsuitable, and the remaining pattern split even in darkness.

<img src="study/light/visuals/placement.gif" width="760" alt="Five saved steps of three copies of start 2101 under a north lamp. The same 40% sensing mass starts in the core, at the edge or scattered. Blue means zero local sensitivity, amber means full sensitivity and pale means 40%. The scattered copy turns pale as the material mixes.">

*Watch the speckles in the right dish fade. The white ring marks the lamp. This is one held-out example, not the average: for this particular lamp, the core beat the edge.*

[See all 12 starts](study/light/results/fable/FINDINGS.md) · [Static comparison](study/light/visuals/mixing.png) · [Study and film](study/light/README.md) · [Offline replay](study/light/REPLAY.md)

### Can a sighted minority steer the rest?

Only **3 of 31** simulated species stayed intact on both dark starts. We gave 40% of each body's mass the ability to sense light and kept the other 60% blind. In **30 of 36** trials the body stayed together at every check. **None passed the steering test.** Even with all the mass sensing light, the best intact approach closed just **0.55%** of the distance to the lamp. The test required more than **5%**.

<img src="study/light/visuals/intact/hosts.gif" width="600" alt="Five saved observations compare Tendril, Nodulus and Bifida. On the left, 40% of the mass senses a lamp to the south. On the right, the same starting bodies remain in darkness. Their shapes change without demonstrated steering.">

*Compare each row across the two columns. Both show total density, not which material can see. These examples use the same start and scattered layout for each species. The 36 trials reuse six starts across two layouts and three lamp directions.*

[Follow-up findings and controls](study/light/results/intact/FINDINGS.md) · [Results overview](study/light/visuals/intact/overview.png) · [Offline replay](study/light/REPLAY_INTACT.md)

### Can a lamp push a body away?

Each of 12 starts had nine matched paths, including one kept in darkness. Only 5 of 12 dark controls stayed healthy. **None of the four claims was established.** Switching the lamp to the other side was tested only when all the material could sense it. No start passed the coordinated turn rule.

A different comparison used **separate north-lamp and south-lamp runs**, before the light went out at step 1,000. We measured the signed difference in response between a fixed 40% of the mass and the other 60%. When only the 40% could sense light, that difference was larger in both travel and position than when everyone sensed a dimmer light in the same 9 of 12 starts. Only 3 starts stayed healthy across all the paths needed for this comparison, and 2 of those 3 showed the effect. This is a lead about motion inside the body, not steering. The earlier negative result for steering toward a lamp is unchanged.

<img src="study/light/results/retreat/full/figures/switch.gif" width="760" alt="Saved frames and travel charts for seed 3103 of Tendril, Nodulus and Bifida. The north lamp is on for 1,000 steps, then goes off in one column and moves south in the other. All three examples failed a dark-control body check.">

*A fixed illustration: seed 3103, first lamp north. All material senses the lamp here. All three examples failed a dark-control check, so this is not successful steering.*

[Findings](study/light/results/retreat/FINDINGS.md) · [Material check](study/light/results/retreat/MATERIAL.md) · [Offline replay](study/light/results/retreat/FINDINGS.md#reproduce-the-results-without-running-a-simulation)

### Can a body remember where a lamp was?

A north or south lamp shone for 400 updates while only 40% of the mass could sense it, then went out for 100. We compared each saved state against a copy with that sensing material remixed within each channel (same visible density to rounding within each history). Both copies then received the same uniform flash or darkness. The rules were fixed locally before the run. **None of the four screens passed.** In the primary memory test, `0 of 8` starts passed (`6` needed; only `4` complete, all Bifida, after three Nodulus health failures and one dark-twin tolerance miss).

The four complete Bifida starts showed an exploratory pattern. The paired placement contrast between opposite lamp histories persisted across the dark interval, grew in magnitude from step 400 to 500 and split 2:2 in sign. No signed keep-minus-remix response reached 0.05 cells in either direction in a complete start. This difference between copies' responses is not raw travel. Its two-direction average was positive in all four Bifida minority starts and negative in all their dim counterparts. This is exploratory, not a pass.

<img src="study/light/results/memory/full/figures/outcome.png" width="760" alt="All 8 core starts of the vanished-lamp memory screen, showing signed keep-minus-remix flash contrasts, dim-write bars, center signs, erasure status, secondary screen counts, and exclusion flags.">

*All eight core starts, including excluded Nodulus runs and the missed Bifida runs. Keep-minus-remix contrasts compare two copies after darkness, not raw retreat away from the lamp.*

[Findings](study/light/results/memory/FINDINGS.md) · [Independent second opinion](study/light/results/memory/SECOND-OPINION.md) · [Protocol](study/light/memory/PROTOCOL.md) · [Offline replay](study/light/results/memory/FINDINGS.md#reproduce-the-results-offline)

## What the experiments show

- **Mass stays in the dish.** Each cell distributes its mass among neighboring cells. What one cell gains, another cell or the food supply loses. In the 50,000-step steering studies, the largest relative change in total mass was `1.1e-14`.
- **A map of the creature's own body, fed to its food sensor, can hold and move it ([`study/`](study/README.md), 20 studies: 7 spatial, 9 on sensor cues and steering, 1 tracing material, 3 on a written setting).** Frozen at the start, it can be jumped or slid 32 cells and the body mostly follows. This was shown on reused worlds `56` to `65`.
- **Two-lineage selection and genome turnover ([`docs/`](docs/GPU-CAMPAIGN-2026-11-18.md), [`dragnet/`](dragnet/REPLAY.md)).** Replacing mean genome advection with exact per-channel transport removed an earlier `10`-point neutral drift artifact (`<= 3.4e-15`). Across a 7,173-run 30-species scan and 300,000-step horizons, OSCILLIS met the takeover rule with food sensing both on and off (opposite winners), and sensing did not significantly raise the 30-species selection count (`p = 0.1185`). A setup with localized boundary mutation and a chase term sustained genome-vector turnover in `5/5` unseen worlds.
- **Misses stay listed beside passes.** Sensor and steering protocols were committed locally before their test runs (not a public preregistration). See each study for what its independent check covers.

## Results across the repository

The sensor and steering studies fixed their decision rules before running their test panels. Detailed limits appear in each linked report and in the sections below.

| Arc | Question | Scope | Result by its written rule | Offline check & report |
| --- | --- | --- | --- | --- |
| Discovery & oracle | Screen random genomes for strict division (`>= 10%` offspring mass) and tracked behaviours | 120 candidates, 3 curated species | 7 strict dividers (6 viable); MITOSA pursuit established; phototaxis `0/3` | [`hunts/CAMPAIGN.md`](hunts/CAMPAIGN.md), `scripts/selftest.py` |
| Exact genome transport | Does two-lineage neutral drift come from genome advection bias? | 45 runs across 3 species | **yes**: per-channel transport cuts neutral shift from `~10` points to `<= 3.4e-15` | [`GENOME-TRANSPORT`](docs/GENOME-TRANSPORT-2026-11-10.md) |
| Two-lineage food selection | Does random `W1f` food sensing cause takeover across 30 species and 300k steps? | 7,173 scan runs + 900 long runs | OSCILLIS meets the takeover rule at 300k with sensing on (`0.977` median share) and also with it off (other lineage wins); 30-species count `12/30` vs `5/29` (`p = 0.1185`, missed) | [`GPU-CAMPAIGN`](docs/GPU-CAMPAIGN-2026-11-18.md), [`HORIZON-300K`](docs/HORIZON-300K-SUMMARY-2026-11-18.md) |
| Signal locality & fixed readings | Do map-wide averages or constant scalars reproduce local food dominance? | Four 5-world OSCILLIS follow-ups | density penalty removal narrowed contests; locality start check rejected; fixed vs updating **mixed** (`2/5` vs `5/5` at `90%`) | [`density/`](density/results/modal-61-65/README.md), [`locality/`](locality/results/modal-61-65/README.md), [`fixed/`](fixed/results/modal-61-65/README.md), [`late/`](late/results/modal-61-65/README.md) |
| Spatial patterns & flow forecasts | What predicts one-step feeding change when switching sensing on? | 7 studies (2 exact, 5 simulator) | matching all triples failed to fix response; marked-L rule **failed**; frozen flow forecast **passed** (`91.6%` lower MAE on 15 reached pairs) | [`study/README.md`](study/README.md), [`FLOW_REPLAY.md`](study/FLOW_REPLAY.md) |
| True map vs body mirror (1 step) | Does the sensor need true food coordinates, or an inverted map of the body? | 5 studies on 30 reached states | true map on foreign food **failed** its joint rule (`0/15`); fixed body mirror **missed** (`10/15`, `12` needed; `0/5` switched, `10/10` lifelong); donor swaps **missed** (`10/15`, then `12/15` with too few in one group) | [`cue_accuracy`](study/cue_accuracy/REPORT.md), [`body_mirror`](study/body_mirror/README.md), [`donor_total`](study/donor_total/README.md) |
| Live vs frozen body map (50k steps) | Can a live or frozen body map replace real food sensing over 50,000 steps? | 15 worlds x 6 copies | **missed overall** (`5/15` live, `10/15` frozen; `12` needed); frozen map passed **9/10** lifelong and `1/5` switched worlds | [`live_body_map`](study/live_body_map/README.md) |
| Sudden 32-cell map jump (50k steps) | Does shifting the frozen starting body map 32 cells steer the creature? | 10 lifelong worlds x 6 copies | **steers (`10/10` worlds, `36/40` runs; independent check: 9 worlds confirmed, 1 unknown)**; joint follow-and-feed rule (within `5%`) **missed (`2/10`)** | [`moved_body_map`](study/moved_body_map/README.md) |
| Gradual 32-cell map slide (50k steps) | Does sliding the frozen map 1 cell per 500 steps eliminate the feeding cost? | 10 lifelong worlds x 6 copies | **follows (`10/10` worlds, `39/40` runs)**; joint follow-and-feed rule (within `5%`) **missed (`7/10`, `8` needed)**; median extra food left `+1.6%` | [`gradual_body_map`](study/gradual_body_map/README.md) |
| Square loop on worlds new to steering (80k steps) | Does the body follow the map round a 32-cell square, both ways, and return? | 10 new worlds x 5 copies | **missed (`7/10` worlds; `8` needed, 3 per group)**; independent replay agrees | [`loop_body_map`](study/loop_body_map/README.md) |
| Ship of Theseus (80k steps) | Does one dyed patch beat all three comparisons by more than one percentage point in both directions? | 10 reused starts, each clockwise, counterclockwise and stationary | **No, as predicted.** `0/10` worlds cleared that bar. The main count ends at step 64,000, before the final hold. | [Guide](study/theseus/README.md), [report](study/theseus/REPORT.md), [counting proof](study/theseus/lean/README.md) |
| Fork after the square tour (12k updates) | If the two returns trade their hidden channel mix, do they trade exits at a fork? | 10 reused worlds x 32 arms | **No turn to trade.** `0/20` unedited returns took a sustained exit; `2/10` worlds readable (both misses), `8/10` inconclusive | [`turn`](study/turn/README.md) |
| Echo in world 102 (12k updates) | Does putting back the shape of five neighboring regions restore an edit made inside two rings? | 1 world chosen after inspection, 24 runs | **Does not restore (`0/20`)**, after the ring-only edit reproduced the neighbor change (`50/50`) | [`echo`](study/echo/README.md) |
| Body against food (24k updates) | Given the food of a body with the opposite setting, does the body or the food win? | World 102 (48 runs), world 106 (8 forming runs) | **No verdict.** `0/16` settings still readable on live food at the decision window; world 106 stopped at its gate | [`conflict`](study/conflict/README.md) |
| Light-sensitivity placement | Does it matter where the same 40% of mass starts sensing light? | One-start discovery; 12 matched held-out starts | Edge beat core for the whole pattern: **`11/12`, median `+5.38 pp`**. Scattered sensing missed the initially blind-material rule: **`5/12`**, `10` required. No intact swimmer. | [Light study](study/light/README.md), [held-out report](study/light/results/fable/FINDINGS.md) |
| Intact-host light follow-up | Can a permanently light-sensitive minority steer a blind majority? | 31 candidate types × 2 dark starts; 6 admitted starts reused across 2 layouts and 3 lamps | **`3/31`** passed both dark starts. **`30/36`** minority trials stayed intact; **`0/36`** met the steering rule. Full-body sensing also missed. | [Follow-up findings](study/light/results/intact/FINDINGS.md), [offline replay](study/light/REPLAY_INTACT.md) |
| Mirrored lamps, release and switch | Can opposite lamps push an intact body away, and redirect it? | 12 starts × 9 paths = 108 | **None of 4 claims established** (`5/12` healthy dark controls; `10/12` needed). Minority-sensing class contrast is descriptive. | [Findings](study/light/results/retreat/FINDINGS.md), [material check](study/light/results/retreat/MATERIAL.md) |
| Vanished-lamp memory (`memory-v1`) | Can a uniform flash read direction from a lamp that went out? | 16 starts, 328 records | **None of 4 screens passed** (`0/8` memory, `4/8` complete; `0/8` recoil; `0/12` sorting; `0/4` delay N; `1/4` delay B miss). Exploratory trace and `H` sign split noted. | [Findings](study/light/results/memory/FINDINGS.md), [second opinion](study/light/results/memory/SECOND-OPINION.md) |
| Genome turnover at 300k steps | Does localized boundary mutation sustain genome-vector turnover on new worlds? | 96-run search + 5 unseen worlds | **passed (`5/5` worlds with local food, `4/5` map-wide)**; engineered mutation rule, control without chase also turned over in `5/5` | [`dragnet/REPLAY.md`](dragnet/REPLAY.md), [`OSCILLIS-CONFIRM`](docs/OSCILLIS-CONFIRM.md) |
| Chase reversal | Does changing which side chases change who wins? | 80 OSCILLIS matchups x 3 chase settings x 2 positions, from 5 source histories | **supported**: reversing the rule changed the winner in `51/80`, `49` of them toward the side newly pushed away; its direction, not tracked movement, was tested | [`findings`](chase/results/boat-cpu-92001-92040/README.md), [`OSCILLIS-CHASE`](docs/OSCILLIS-CHASE.md), [`chase/replay.py`](chase/replay.py) |

## Reproduce

Rescoring uses saved records, not a new simulation. For the nine steering studies, use **Python 3.14.10 and NumPy 2.5.5**. The scorer compares files byte for byte. With Python 3.13.5 and NumPy 2.2.4 we saw tiny differences in the last digits of center-of-mass distances. No checkpoint decision changed, but the file check correctly failed.

From the repository root, [uv](https://docs.astral.sh/uv/) can set up the exact versions and run the check in one command:

```bash
uv run --no-project --python 3.14.10 --with numpy==2.5.5 python -B study/verify_arc.py
```

Once the dependencies are installed you can run these checks offline:

```bash
python3 -B study/verify_arc.py      # checksums, rescoring and index numbers for the 9 cue/steering studies
python3 -B study/replay.py          # exact-math spatial studies: ring, law, tiles (stdlib only)
python3 -B -m dragnet.replay        # rescore the 96-run search and 5-world confirmation
python3 -B -m chase.replay          # rescore the chase reversal games (Python 3.13.5, NumPy 2.5.2)
```

For the [light study](study/light/REPLAY.md), run `python -B -m study.light.replay` to verify four archives and reproduce the 372 held-out scores offline. For the [intact-host follow-up](study/light/REPLAY_INTACT.md), run `python -B -m study.light.replay_intact` to verify and rescore its saved observations. The mirrored-lamp study has its own [offline replay commands](study/light/results/retreat/FINDINGS.md#reproduce-the-results-without-running-a-simulation), and the vanished-lamp memory screen has its own [offline replay commands](study/light/results/memory/FINDINGS.md#reproduce-the-results-offline).

The light-study replay also uses SciPy and Pillow. See the linked guides for exact versions. The mirrored-lamp and vanished-lamp memory replays linked above also rebuild their figures. The other checks described here do not regenerate the illustrations. Regenerating the loop study's post-scoring figure with [`figures.py`](study/loop_body_map/figures.py) also needs matplotlib. The tour animation and checkpoint image have a separate build, described in their [build notes](study/loop_body_map/visuals/README.md).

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

Nine studies ([index](study/README.md#part-ii-sensor-cues-and-body-map-steering-9-studies)) left the edible food alone and changed only what OSCILLIS's food sensor was shown. "Lifelong" worlds had sensing on for all their history (seeds `56` to `65`); "switched" worlds got it halfway (`51` to `55`).

1. **A true food map on an unfamiliar layout did not help for one step.** In `14/15` states the body ate less when shown the true map than on average with wrong maps. The stricter joint rule passed `0/15`. The true map did beat wrong maps at home. [Notes](study/cue_accuracy/NOTES.md).
2. **A map made from the body (dense = little food) passed the one-step rule in lifelong worlds, not switched ones.** It passed `10/10` lifelong, `0/5` switched ([`body_mirror`](study/body_mirror/README.md); donor variants: [`donor_mirror`](study/donor_mirror/README.md), [`scaled_donor`](study/scaled_donor/README.md), [`donor_total`](study/donor_total/README.md)).
3. **Over 50,000 steps the frozen map beat the updated one.** On the joint feed-and-stay rule: updated `5/15`, frozen `10/15`, `12` needed, both missed ([`live_body_map`](study/live_body_map/REPORT.md)).
4. **Moving the frozen map moved the body.** The scorer counted tracking after a sudden 32-cell jump in `10/10` lifelong worlds, but only `2/10` both followed and fed within `5%`. The independent check confirmed nine worlds and left one unresolved ([`moved_body_map`](study/moved_body_map/REPORT.md)). A straight slide of 1 cell per 500 steps was followed in `10/10`; `7/10` both followed and fed within `5%`, one short ([`gradual_body_map`](study/gradual_body_map/REPORT.md)).
5. **The square loop missed its bar on worlds new to steering** ([story and checkpoints](#round-the-square)) ([protocol](study/loop_body_map/PROTOCOL.md), [report](study/loop_body_map/REPORT.md), [score](study/loop_body_map/results/score.json), [checksums](study/loop_body_map/results/SHA256SUMS), [frozen manifest](study/loop_body_map/frozen/manifest.json), [verification](study/loop_body_map/verification/README.md), [independent checker](study/loop_body_map/independent/README.md)):

   Seeds `101` to `110` had no earlier steering outcomes. Seed 101's starting build had been inspected at step 0, not used for outcomes. The independent replay found all `10` worlds valid and `881/881` score values equal. It replayed short windows, not the full runs. Local commits: `275f16ef` (protocol) -> `83534ec9` (freeze) -> `2d0448ee` (checker) -> `c2319fe7` (checker joined) -> `323d4bd9` (raw) -> `c03b8e9f` (score).

**What these steering results do not show:**

- **Planning, navigation or representation.** The path is imposed from outside by moving the sensor's input.
- **Generality.** One species. Jump and straight slide reused worlds `56` to `65`, chosen after the unmoved map had held them. The loop used worlds new to steering (`101` to `110`) and missed its bar.
- **Public preregistration.** Commit order is local; see [the slide study's check](study/gradual_body_map/verification/README.md).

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

- **Bodies stay compact.** Donor-cell upwinding smeared compact bodies into uniform soup; bilinear reintegration tracking keeps them sharp enough to follow over long runs.
- **The flow is not a gradient.** `R(t_c)` rotates velocity away from `grad(E)`, producing self-propulsion and internal circulation rather than relaxation to a static minimum.
- **Localized genomes and contact repulsion.** Each cell carries one genome vector `G`, shared by its mass channels. `per_channel` transport moves a copy of the whole vector with each channel's mass and averages what arrives, weighted by mass (neutral competition drift at most `3.4e-15`). Conditional repulsion (`kappa`) pushes distinct lineages apart on contact.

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

The November 2026 two-lineage selection series ([`docs/GPU-CAMPAIGN-2026-11-18.md`](docs/GPU-CAMPAIGN-2026-11-18.md)) tested whether one random food coupling (`W1f`) drives competitive takeover across 30 species and 300,000 steps; body plus food stayed conserved within `6.76e-15` relative drift across all `7,173` completed scan runs (`27` VAGRANT sensor-off runs missing). Four December 2026 five-world OSCILLIS follow-ups then probed low-density feeding penalties ([`density/`](density/results/modal-61-65/README.md)), local vs spatial-mean food features ([`locality/`](locality/results/modal-61-65/README.md), start-check rejected at `2.22e-16`), initial vs updating readings ([`fixed/`](fixed/results/modal-61-65/README.md), mixed), and late-food constants ([`late/`](late/results/modal-61-65/README.md)). Finally, [`dragnet/REPLAY.md`](dragnet/REPLAY.md) and [`docs/OSCILLIS-CONFIRM.md`](docs/OSCILLIS-CONFIRM.md) tested a 96-run parameter search on five unseen 300,000-step worlds (`81` to `85`), confirming ongoing genome-vector turnover under boundary-triggered mutation (`5/5` with local food, `4/5` with spatial-mean food, `5/5` in the no-chase mutation control; the two burst setups ending at step `50,000` won `1/5` and `0/5`, but they also had no boundary mutation, so they do not isolate stopping). None of the selection or turnover results establishes open-ended speciation or ecological predation.

## Repository map

| Path | What it is |
| --- | --- |
| `engine/` | `neural_field.py` (perception, FiLM MLP, flow, reintegration), `nutrient.py` (food, neutral tag, mutation), `novelty_oracle.py`, `render.py` |
| `study/` | 17 mechanistic studies on spatial response, flow forecasts, sensor cues, body-map steering and material tracing ([`study/README.md`](study/README.md)) |
| `study/light/` | Separate light-sensitivity studies (placement, intact hosts, mirrored lamps and vanished-lamp memory), recordings and offline rescoring ([`study/light/README.md`](study/light/README.md)) |
| `dragnet/`, `climate/` | 300,000-step genome-turnover search, 5-world confirmation and offline rescoring ([`dragnet/REPLAY.md`](dragnet/REPLAY.md)) |
| `chase/`, `timeleague/`, `tournament/` | Matched contests, their starting conditions and the [chase reversal study](docs/OSCILLIS-CHASE.md) |
| `density/`, `locality/`, `fixed/`, `late/`, `reversal/` | 300,000-step OSCILLIS feeding-threshold and sensory-signal follow-ups (saved checkpoints `51` to `65` are reused in `study/`) |
| `hunts/`, `outputs/` | 2026-08-28 discovery campaign records, curated species genomes (`outputs/species/`), and November campaign logs |
| `docs/` | Architecture ([`ARCHITECTURE.md`](docs/ARCHITECTURE.md)), measurement post-mortems ([`FINDINGS.md`](docs/FINDINGS.md)), [`ROADMAP.md`](docs/ROADMAP.md), and dated campaign design/result docs |
| `scripts/`, `app/` | `selftest.py`, `discover.py`, `food_selection.py`, `make_readme_hero.py`, and the Streamlit viewport (`app/viewer.py`) |

## What this is for, and prior work

Two separate things live here. One is a transferable engineering pattern: **conservation by construction** in network-driven continuous dynamics via flux-form transport. The other is an empirical probe into what randomly weighted mass-conserving controllers actually do under closed-dish resource competition ([`docs/ROADMAP.md`](docs/ROADMAP.md)).

This engine builds directly on **Lenia** (Chan, 2019, shell kernels and bell growth), **Flow Lenia** (Plantec et al., 2022, mass-conserving reintegration tracking and advected parameter fields), **Growing Neural Cellular Automata** (Mordvintsev et al., 2020, differentiable local MLPs), and **Reintegration tracking** (Moroz, 2020). Flux-reinforced adaptive transport networks (**Physarum**, Nakagaki et al., 2000; Tero et al., 2010) are not implemented here. Earlier linear upwind-advection code (`engine/physics.py`, `engine/oracle.py`, `scripts/run_hunt.py`) is kept intact so `hunts/HUNT_*.md` stays reproducible.
