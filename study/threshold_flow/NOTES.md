# Threshold-flow study — editorial notes

Public readers: start at [FLOW_REPLAY.md](../FLOW_REPLAY.md), which gives the result with its
limits and separates the first scored measurement from later replays. Commit IDs in this
study are from the original local repository and are not public preregistration. The Replay
section of `REPORT.md` and item 8 below check out local commit `44ee794b`, which is not in
the public history; for a public replay and for rescoring without Git, see
[FLOW_REPLAY.md](../FLOW_REPLAY.md#public-replay).

Editorial, added after the results. These notes change no measurement and edit no frozen
file. `PROTOCOL.md`, `run_fixture.py`, `test_threshold_flow.py`, `frozen/predictions.json`,
`results/raw.json`, `REPORT.md` and `independent/` are left exactly as committed.

## Chronology (from git)

| Commit | Time (UTC) | Content |
| --- | --- | --- |
| `53870c95` | 2026-12-19 23:53:09 | Independent stdlib geometry check and blind scorer (no outcomes) |
| `6ce81f71` | 2026-12-19 23:55:59 | Protocol, selector, forecast, scorer, tests |
| `44ee794b` | 2026-12-19 23:56:48 | 12 frozen forecasts and inputs; no outcome computed, sensor-off arms included |
| `986ab4da` | 2026-12-20 00:00:09 | `results/raw.json` and `REPORT.md` |
| `d97bd187` | 2026-12-20 00:06:13 | Merge of the independent checker into the study branch |

The forecasts were committed before the outcome commit. Git order shows the files were
committed in this order; it cannot by itself prove that no outcome was computed outside
the repository earlier. The report's statement that none was rests on the `--freeze` guards
(transport, reaction, step and rollout replaced by functions that raise).

## Record issues

1. **"No reruns" vs the reported replay.** `PROTOCOL.md` ends: "One freeze, one
   measurement invocation, no reruns, no tuning, no substitutions." `REPORT.md` (Replay)
   says the measurement was also replayed once, before the report commit, by running
   `--measure` in a fresh detached worktree of `44ee794b`, and that the output matched
   except wall-clock times and was then discarded. That second invocation is a rerun in the
   plain sense of the registered wording. The report lists "Deviations: none"; this note
   records it as a departure from the literal protocol and does not claim literal
   compliance. What the record supports:
   - `results/raw.json` comes from the first `--measure 44ee794b…` invocation alone.
   - The replay was not used for any number, and the same frozen forecasts, inputs and
     scoring rule applied. Nothing was tuned or substituted.
   - The replay is a determinism check of the same code on the same inputs, not a second
     sample or an independent confirmation. Its matching output adds no statistical weight.
   - The replay's output was not kept, so its match cannot be checked from the repository.

2. **Noise value rounding.** `results/raw.json` records noise
   N = `score.noise_N` = 6.938893903907228e-18 (the (1,0) translation; the other three
   shifts gave 0). That rounds to 6.94e-18. The report writes "N = 6.9e-18" and the gate
   line "translations ΔR ≤ 6.9e-18"; read literally, the second is false (6.9389e-18 >
   6.9e-18). Both are rounding of the stored value. No conclusion changes: the margin is
   M = max(1e-12, 20N) = 1e-12.

3. **Mechanism wording in the report.** The report's limits say the pass "means one-step
   on−off differences in these fixtures are dominated by the first-order mass shift onto S1
   sites". The test supports a narrower statement. Every site holds one of two fixed states,
   so the weight w = F·h′(a) takes only two values. The forecast is then exactly
   (w_S1 − w_S0)/ΣF = −2.4642e-06, one constant for all 24 layouts, times the change in body
   mass the sensor's displacement moves onto S1 (dense-body, low-food) sites. The result
   shows that this sensor-induced mass shift tracks the measured gap closely (11/12 signs,
   MAE 0.000575 pp). It does not show which physical step dominates the outcome, and it
   cannot identify the feeding threshold: k and θ enter only through the constant, and any
   feeding curve with the same two-point weights gives the same forecast (see
   `independent/README.md`, "Limitation of the pullback estimator in binary worlds"). The
   name "threshold-flow" describes how the forecast was built, not what was demonstrated.

4. **Baseline coupling.** The equal-feeding baseline −(Y_off − X_off) uses sensor-off
   outcomes; its error per pair is exactly |Y_on − X_on|. Beating it means the forecast
   tracks the sensor-on contrast better than "the sensor-on arms eat equally". The zero
   baseline is not coupled to outcomes.

5. **Units.** g, R and R̂ are stored as fractions of starting food; pp = fraction × 100.
   MAEs: forecast 5.752e-06 (0.000575 pp), zero 2.694e-05 (0.002694 pp), equal feeding
   2.022e-05 (0.002022 pp).

6. **Descriptive results.** Pearson r(g, forecast) = 0.983 and the per-layout level
   comparison (about 6% bias) were not precommitted. The two-value decomposition is in
   the protocol and its inputs are in the frozen file. It was not a separate success test.

7. **Independent checker and acceptance.** The selection in `independent/geometry.json`
   matches all 12 frozen pairs in order, including both tiles. The [independent scorer output](verification/independent-score.txt)
   reproduces the errors and 11/12 signs from the committed files. To reproduce it from the repository root:

   ```sh
   s=study/threshold_flow
   python3 -B "$s/independent/check.py" score --predictions "$s/frozen/predictions.json" \
     --raw "$s/results/raw.json" --noise 6.938893903907228e-18
   ```

   The separate [raw-arm recount](verification/recount.json) checked the input digests,
   controls, noise and pair scores. The forecast beat both baselines on 9 of 12 individual
   pairs; the registered criterion was mean error across all 12. The [guarded forecast replay](verification/forecast-replay.json)
   matched all 12 forecasts and 24 input and flow records with stepping disabled. Neither
   check measured additional outcomes.

8. **Replay coverage.** `study/replay.py` does not run this study. Use the command in
   `REPORT.md` (Replay); `--measure` refuses to run where `results/raw.json` already exists.

## Next test (proposed, not run)

Use naturally reached states, where density spans the curved part of the feeding function.
Freeze, before any outcome, both this forecast and a simpler food-only flow forecast
(destinations weighted by food alone, no threshold term). Score both against zero and equal
feeding. The threshold earns a role only if the threshold-weighted forecast beats the
food-only one by the precommitted margin.
