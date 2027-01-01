# Did the body remember where the lamp was?

**Flux Lenia · 30 December 2026 · Independent review of `memory-v1`**

The old lamp changed where the light-sensitive material ended up. That arrangement survived darkness, and changing it affected what the flash did. **We did not show that the body could use it to recover the lamp direction.** We also did not rule out a code that this particular test misses.

Fable 5.2, Gemini Carbon and Opus 5.6 independently received the same frozen scientific rules, complete-case travel values, placement time series, exclusions, other screen results and the claims being challenged. They did not see each other’s answers, use tools or rerun the simulation. Their reviews are interpretations, not new replications. I checked the disputed numbers separately against the saved records and arrays. The original protocol, scores and files are unchanged.

## What the two comparisons measure

For each start, the **placement gap** is half the north-versus-south difference in the change in separation of light-sensitive and unmarked material. It uses *both* histories. It is not a prediction from one body. The sign of this comparison split evenly across starts. In fact, for every start the raw separation had the same sign after either lamp. That one feature’s sign cannot identify the lamp.

The **flash contrast** compares the flash effect with the layout kept versus remixed. Each copy first has its own dark motion subtracted. South-lamp contrasts are sign-flipped so that positive always favors motion away from the old lamp. The dim control has all the material sensing at 40% strength during the write, instead of 40% of the material sensing at full strength. Both use the same read protocol. All numbers below are in grid cells.

| Bifida start | Placement gap | Dim gap | Flash contrast after north | After south | Mean contrast | Dim mean |
|---|---:|---:|---:|---:|---:|---:|
| 3107 | +0.436402 | -0.015554 | -0.002494 | +0.002734 | +0.000120 | -0.005420 |
| 3108 | -0.199214 | +0.001968 | +0.029813 | -0.001202 | +0.014305 | -0.007805 |
| 3109 | +0.297046 | +0.001812 | +0.001938 | +0.003771 | +0.002855 | -0.002054 |
| 3110 | -0.109210 | -0.002561 | +0.014827 | +0.009920 | +0.012373 | -0.000327 |

**What I missed:** Fable and Opus both drew attention to the last two columns. The signed average, called H in the protocol, was positive for every complete start and negative for every dim counterpart. The protocol specified reporting this average, not using the pattern as a pass rule. Noticing the pattern after reviewing many measures makes it exploratory. In 3107 the effects nearly cancel; in 3108 the north side dominates. Each side needed at least 0.05, independently, plus the other controls. Neither side reached it in any complete start.

The magnitude of the placement gap was larger at the end of darkness than at its start for all four. That was not monotonic in every case. The gap was larger in magnitude than its matched dim control at all six dark-boundary samples. That is four paired starts, not 24 independent replications. A shift in the marked material that continues to be carried along in darkness could explain this without a functional direction sensor. Remixing flattens the marked fraction within each channel by design, including any earlier unrelated arrangement. A small residual can remain because channels have different marked fractions.

## Why the statement about 3110 was misleading

| Old lamp | Kept copy’s raw travel, south positive | Flash minus dark, signed away | Kept minus remixed response, signed away |
|---|---:|---:|---:|
| North | -0.045541 | +0.024661 | +0.014827 |
| South | -0.007344 | +0.002190 | +0.009920 |

The last column is the tested comparison. It had the predicted sign at all ten nonzero samples for each lamp. Its weaker endpoint reached 19.84% of the required 0.05. Net material travel at the end of the flash was northward after both lamp histories. After the south lamp it was initially southward (`+0.005476` at read update 20). This is not a statement that every part of the deforming body or its geometric center moved north. The time series follow the same two histories, not repeated independent successes.

## How visible was the difference?

Fable asked whether the body might also differ visibly between north and south histories. I checked the original float64 arrays at the end of darkness. Kept and remixed copies *within* a history match at the start of the read. But *between* histories the visible total already differs. Below is half the sum of absolute differences between the two normalized, summed density maps, in the original grid coordinates. This is a difference between maps, not a measure of how far material traveled or proof that a decoder can infer direction.

| Bifida start | North vs south, minority | North vs south, dim |
|---|---:|---:|
| 3107 | 6.16% | 6.32% |
| 3108 | 6.63% | 6.91% |
| 3109 | 5.51% | 5.57% |
| 3110 | 6.80% | 6.93% |

Across the same four starts, per-channel joint TV between north and south visible states at the fork was `25.0%` to `37.0%` for minority writes (`24.4%` to `37.9%` for dim). The visible differences are comparable to dim. This makes the larger internal contrast interesting, but does not show the information is exclusively internal. A decoder might use body shape or position instead. The visible-only comparison must use the same starts.

## What survives the registered rules

- **Memory:** no passes among eight assigned starts. Only four were complete, all Bifida. Three Nodulus starts failed health and one failed the dark-copy check. Six passes were required. Even crediting every excluded start would leave only four, so no interpretation of the missing cases rescues this screen.
- **Recoil and sorting:** only one complete recoil start, and six eligible dark controls for sorting against eight required. No support, insufficient coverage to dismiss the mechanisms generally.
- **Delay:** Nodulus was inconclusive. Bifida was adequately observed and missed: one of four passed against three required.

## Where the reviewers disagree

Fable doubts a decoder can be justified on four starts. Gemini suggests defining direction relative to the body rather than the grid. Opus regards a single fixed rule as a pilot only. My recommendation is to test one physically defined, unambiguous orientation rule using one saved body at a time, with visible-only and dim comparisons, withholding both lamp histories of the same start together. A principal axis alone has two possible signs; its orientation must not be chosen using the answer. The current archive can suggest a hypothesis, not independently confirm it. A successful external decoder would still not prove the body uses that information. No decoder or new simulation was run.

---

# Independent answers

These are the reviewers’ answers, not additional verified results. Punctuation has been normalized. Where they differ from the records, the checks above take precedence. In particular, H was specified for reporting, remixing nearly removes the measured gap rather than forcing it to exactly zero, and four starts do not establish an inverted coupling or the impossibility of a different directional code. A single observed separation sign is not the same as a complete spatial pattern. The paired gap magnitudes at the fork were about 28 to 164 times their own matched dim values. The chance calculation below assumes one rule fixed independently of the labels and exchangeability within each start; it does not apply to a search over rules.

## Fable 5.2 (`claude-fable-5-2`)

**Verdict:** keep "trace" in a narrow sense, reject "directional code", "functional readout" and steering, and reword the Bifida 3110 claim.

### (i) What each registered screen established

- **Memory:** the formal status is insufficient valid comparisons (4 complete, 6 needed), so Nodulus is untested. Nodulus 3108's dark-twin failure is marginal (1.15e-8 against 1e-8) but correctly excluded.
- **Memory, descriptively:** all four complete Bifida starts missed. The largest sJ(min) is 0.0298 against 0.05, and no start reaches the threshold in either direction. The prediction is not inverted (0 of 4 both-negative).
- **Recoil, sorting and delay-N:** insufficient or inconclusive, with no general conclusion. In 3111 the unmarked material moved south under both switches, which is one start's descriptive miss.
- **Delay-B:** the only genuine registered miss (1 of 4, all healthy).

### (ii) What the numbers do and do not show

- **Trace: keep, narrowly.** I reproduced the paired gaps from the unpaired g values (+0.436, −0.199, +0.297, −0.109). They are 7 to 100 times the dim gaps and persist or grow through darkness.
- **Hidden trace: unproven.** Visible totals match only within a history, so the N and S bodies may also differ visibly.
- **Remix "almost eliminated" it: overclaim.** Remixing zeroes g by construction, so this is not an empirical finding.
- **Directional code: reject, for these four.** Polarity splits 2/2. The lamp-specific shift (minority minus dim) is + for pN in 3107 and 3109, and − in 3108 and 3110.
- **Functional readout: not shown.** Raw J(min) agrees in sign with that lamp-specific shift in only 4 of 8 histories. The largest readouts (3108, 3110) come from the smallest traces, and 3107, with the largest gap, reads about zero.
- **Noise floor:** |J(dim)| reaches 0.0108, so remixing alone perturbs the flash response at roughly the claimed signal size.
- **Steering: no.** Raw travel is a common northward drift, and the "response" is a double difference.

**Strongest alternative:** minority-gain forcing displaces the marked label, and the offset then rides passively through darkness. The protocol itself says such label separation is not memory. The flash contrast is then generic sensitivity to layout perturbation.

**Possibly dismissed:**
- The side-averaged H(min) is positive in all four starts (+0.0001, +0.014, +0.003, +0.012), while H(dim) is negative in all four (down to −0.008). This is small, unregistered and n=4, but worth noting.
- The common g drift is start-specific and closely matched by dim (about −0.47 in 3107 and 3109), so the lamp effect is a clean antisymmetric component on top.

**The 3110 statement:** the arithmetic holds. The weaker side is 0.00992/0.05 = 20%, the stronger is 30%, and all 20 samples are positive. But those samples are points on two smooth trajectories, not 20 confirmations. Under pN the intact body actually moved toward the old lamp (−0.046), only less than its dark twin did.

### (iii) The proposed single-body test

It is not identifiable on this archive. A fixed-polarity rule on g relative to dim scores 4 of 8, which is chance, and that is already computable here. Holding out one of four starts with split polarity cannot identify a polarity predictor. Anything richer amounts to training.

**One best check, archive only:** at t=500, measure whether the visible totals of the N and S histories differ in each start, scaled against the same difference in dim.

- I would move toward "hidden trace" if the visible N−S difference sits at dim level while g differs.
- I would move toward "functional" only if, in addition, J's sign tracked trace polarity in at least 7 of 8 histories. It currently does in 4.
- If the visible bodies differ comparably, "hidden trace" falls.

### Most misleading sentence

"Bifida 3110 responded in the predicted direction at every recorded flash checkpoint under both lamp histories."

**Replacement:** "In Bifida 3110, the flash moved the intact layout slightly differently from the remixed one, with the predicted sign throughout. The difference was a hundredth of a cell, 20–30% of the threshold and no larger than control differences in other starts. The body itself drifted north regardless of lamp history."

## Gemini Carbon (`google/gemini-4-carbon`)

**(i) Registered Screen Outcomes**
Keep all official screen rejections, strictly separating underpowered screens from genuine misses:
*   **Insufficient valid comparisons (inconclusive, not universal negatives):** *Memory* (0/8 passed; only 4 complete starts, all *Bifida*, after *Nodulus* 3107/3109/3110 failed health checks and 3108 breached the `1e-8` dark-twin density tolerance at `~1.15e-8`), *Recoil* (0/8; 1 healthy, *Nodulus* 3111 moved south under both switches), *Sorting* (0/12; 6 eligible dark controls vs. 8 required), and *Delay_N* (0/4 healthy).
*   **Actual missed predictions:** *Delay_B* genuinely failed (all 4 *Bifida* healthy; only 3109 passed vs. 3 required). Within the 4 valid *Bifida* memory starts, 0/4 met the `sJ(min) >= 0.05` threshold (max `0.0298` in 3108 pN).

**(ii) Evaluation of Claims, Numerics, and Overlooked Signals**
*   **Keep** "physical trace," "no consistent directional code," and **reject** functional readout or steering. In all 4 complete *Bifida* starts, the paired `min` label-separation gap at `t=500` (`|gap500|` from `0.109` to `0.436` cells) vastly exceeded `dim` controls (`<= 0.0156`), persisted across all 6 dark-interval samples (even growing monotonically in 3107, 3108, and 3110), and collapsed upon within-channel remixing (`<= 0.0020`). However, world-frame sign flipped across seeds: positive (+south/-north) in 3107/3109 (`+0.436`, `+0.297`), negative in 3108/3110 (`-0.199`, `-0.109`). Furthermore, unpaired `g(t)` is dominated by massive baseline offsets (`g(0)` from `-1.24` to `+0.75`) and Lamp-independent drift (e.g., `dim` drifted `-0.50` in 3107).
*   **Strongest alternative explanation:** Initial random 40/60 scatter creates seed-specific asymmetries and rotational/internal modes; directional illumination perturbs this trajectory, leaving a history-dependent internal arrangement rather than a world-frame directional memory.
*   **Overlooked signal:** Causal influence of internal layout on flash dynamics is real, not noise, and shows an inverted coupling. The two seeds with *negative* `gap500` (3108, 3110) produced the largest *positive* `sJ(min)` (`+0.0298`, `+0.0148`, `+0.0099`), whereas positive-gap seeds (3107, 3109) yielded tiny or negative `sJ(min)` (`-0.0025` to `+0.0038`). Also, raw motion is mostly northward (7/8 `min` flashes negative; e.g., 3110 pS `keepFlash` is `-0.0073` vs `mixFlash` `+0.0026`).
*   **Numeric check on 3110:** Confirmed. All 10 checkpoints (20..200) are positive for both `pN` and `pS` (serial correlation of one trajectory, not replication). At `t=200`, weaker side `sJ(min)` is `+0.0099196`, essentially 20% (`19.84%`) of the `0.05` threshold, beating `|J(dim)|` (`0.00140`) with `sJ_center > 0` (`+0.0111`).
*   **Most misleading sentence:** *"The most promising case, Bifida 3110, responded in the predicted direction at every recorded flash checkpoint under both lamp histories."* (Implies literal movement away from the old lamp and treats 10 serial timepoints as independent confirmations). **Replacement:** *"In Bifida 3110, keeping the unmixed internal layout shifted the body slightly further away from the old lamp than the remixed control throughout the flash under both histories, though actual world-frame motion remained mostly northward and reached only a fifth of the target size."*

**(iii) Proposed Single-Body Test & Best Next Check**
*   **Reject** the leave-one-start-out classifier on this archive: with `N=4` starts (8 bodies), a 2-2 world-frame sign split, and large seed baselines (`g(0)`), any world-frame single-body rule will fail or overfit, while visible-total differences remain confounded by divergent write trajectories.
*   **Best discriminating next check:** Re-express `t=500` marked-unmarked offset in **intrinsic body coordinates** (projected onto the visible body's principal axis or velocity vector at `t=500`, without using the opposite lamp) across the 8 saved *Bifida* `write_min` states, plus *Nodulus* 3108 (`t=500` write is healthy; twin mismatch only affects reads). **Mind-changing result:** If all 10 saved `min` states align consistently in body-frame relative to the old lamp while `dim` states do not, the trace encodes a consistent body-relative directional code masked by rotation.

## Opus 5.6 (`claude-opus-5-6`)

**Verdict:** keep "trace" and "missed readout", narrow "no code", and reject any reading of steering or literal directional response.

**(i) What each screen established**

- **Memory:** Support failed. The formal status is insufficient healthy starts. Nodulus is untested: three starts were unhealthy, and 3108 narrowly failed the twin tolerance. All four Bifida starts were valid and genuinely missed. Even four Nodulus passes could not have reached six.
- **Recoil:** Essentially untested. The one valid start, 3111, missed.
- **Sorting:** Too few eligible starts. The four complete ones missed, which is not a general negative.
- **Delay:** Nodulus is inconclusive. Bifida is a real missed prediction (1 of 4).

**(ii) What the numbers show**

- **Trace: yes, exploratory.** The minority gaps at 500 (+0.436, −0.199, +0.297, −0.109) recompute correctly and far exceed dim (at most 0.016). Remixing removes the gap largely by construction, and leaves the visible body unchanged only at the fork.
- **Overlooked:** The gap grew in darkness in all four starts, by about 52% in 3108 and 62% in 3110. It is not simply a fading imprint. Growth does not make it functional memory.
- **Influence of layout: yes, and undersold.** Keep and mix share the same visible state and their dark twins agree, yet their flash responses differ by up to 0.030 cells. Layout therefore causally affects the response. This is expected when only marked material senses light, and it does not show that lamp direction is being read.
- **Shared directional code: not shown.** Gap signs split 2–2. That rules out this gap's sign as a common code here, not every possible code.
- **Functional readout: not shown at the required size.** The post hoc contrast H(min) is positive in all four starts (about 0.0001, 0.0143, 0.0029, 0.0124), while H(dim) is negative in all four. This is worth recording, but 3107 is negligible, 3108 is driven by one side, and averaging cannot rescue the two-sided rule.
- **Steering: no.**

**Strongest alternative:** The lamp displaces marked material relative to unmarked, on top of large start-specific offsets. Remixing erases that pre-existing layout too, so J is not purely a lamp-written signal. Visible bodies also differ between lamp histories.

**Bifida 3110:** The arithmetic holds. Signed J is positive at all ten post-start samples on both sides, and 0.00992/0.05 is 19.8%. It is also the only start that beats dim with the correct travel and center signs on both sides. But J is a difference between copies. The intact flashed body drifted north under both histories (−0.0455 and −0.0073). For pS, intact flash minus dark was only 0.0022 in the predicted direction; most of J came from the remixed copy going the other way. Ten samples of one trajectory are not ten replications.

**(iii) The single-body test**

It is feasible on saved layouts, but only as a pilot. There are four independent starts, so even perfect accuracy has a 1/16 chance under within-start label swaps. No single cutoff on the raw gap can classify all eight layouts, because the lamp effect reverses between starts. Trying many other features would overfit. Success would show decodability, not that the flash reads the trace.

**Best next check:** Run that test once on the archive, with one low-dimensional layout rule fixed beforehand and each start held out whole. Apply the same procedure to the visible total and to dim.

**What would change my mind:** 8 of 8 correct from layout, with visible-only and dim near chance, would make me take a shared code seriously. It would not change the failed readout verdict.

**Most misleading sentence:** "Bifida 3110 responded in the predicted direction at every recorded flash checkpoint…"

**Replacement:** "In Bifida 3110, keeping the internal arrangement shifted the flashed body slightly farther from the old lamp than scrambling it did, at every checkpoint. The intact body itself still ended slightly north in both cases, and the weaker shift was one-fifth of the required size."

Also change "There wasn't a consistent directional code" to "The one separation measure we checked did not point the same way across starts."

## Evidence reference

The data and original scores sit under `study/light/results/memory/full`. The registered rules are in `study/light/memory/PROTOCOL.md`. Independent recount output is in `study/light/results/memory/RECOUNT.txt`.
