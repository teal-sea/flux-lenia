# Review of the donor-total result

Reviewed commit `48c50ee56de6bc0065706f261a2a83dd6c9cc90b`. Checker commit
`92f07070cc6451996b3522d70090a9b4dd875ea8`, written before this review.

## Verdict

**The evidence is valid and the reported miss is right.** One of the six fixed pairs fails again (54<-55), so the
claim that needed all six is not supported. Two of the other 46 eligible pairs also fail (52<-53, 54<-53). The
robustness secondary misses (12 of 15, but 2 of 5 in reversal). The forecast secondary passes, with 15 of 15 signs.

**One sentence in the report is wrong and needs a correction.** It is exploratory and changes no score, table or
registered answer. See below.

## Correction needed

The report says that subtracting the donor-value change from the OO margins "would leave five of the six passing, two
of them by only 0.000004 to 0.000006 pp". Over all five inequalities, **four** of the six would pass:

| Pair | Smallest margin, pp | Set by | Passes |
| --- | ---: | --- | --- |
| 51<-53 | +0.000006 | average shift | yes |
| 52<-55 | -0.000016 | mean signal | no |
| 54<-55 | -0.000015 | mean signal | no |
| 57<-56 | +0.000034 | real map | yes |
| 58<-56 | +0.000097 | mean signal | yes |
| 60<-56 | +0.000174 | average shift over mean | yes |

The quoted numbers fit the average-shift inequality alone, where five stay positive, two of them by 0.000004 and
0.000006 pp. The likely slip is leaving out the mean-signal comparison. Suggested text: "would leave four of the six
passing, one by 0.000006 pp; 52<-55 and 54<-55 would fail against the mean signal". The point it supports, that few
new failures do not mean the total had little effect, still holds and is a little stronger.

## The close call

52<-55 passes. Its aligned cue beats the mean signal by 1.0167e-6 of the food, and the floor is 1e-6. The margin is
1.67e-8, or 0.0000017 pp, about 1.7% of the floor. Exact rational arithmetic on the stored numbers and meals rebuilt
from the stored densities give the same decision; rebuilt meals differ by less than 1e-17. So it is not a rounding
effect, but the count of one rather than two depends on this margin. The primary misses either way.

## Numerical comparison

`compare.py` made 99,230 comparisons with **0 mismatches** (`comparison.json`), apart from the sentence above, which it
prints as a report error. It compares the independent output, the study's score, the four raw files, the stream and
the report.

- Levels, contrasts, effects, interactions, packing, overlap, donor means, summaries and forecasts agree exactly.
  Margins differ by at most 9e-19, and food gaps and correlations by at most 1.4e-15 (different formulas).
- Decisions, reasons, the six identities and all partitions were also rebuilt in exact arithmetic from raw fractions.
- `score.py --check` passes, and the `--tables` output is exactly the closing block of the report. All 845 rows of
  that block were built again from the independent numbers, with none missing or left over.
- 35 statements above the tables were checked: 34 hold and one is the error above. Prose outside those was read, not
  all of it tested.
- `challenge.py` altered 42 things in memory. Each produced a mismatch in the expected area (`challenge.json`).
- Running the checker again gave a byte-identical independent output.

## Path traced in the code

1. `donor_totals` takes the four other seeds of the group, same side, by number, and keeps only a factor and a food
   hash. `scale_of` is donor `fsum` over recipient `fsum`, divided once. The rounded reciprocal of the earlier factor has
   other bits in 41 of 120 pairs, so the direct ratio is confirmed there.
2. `own_map` lays out the recipient's own sorted food, densest site least, and stops on ties. `total_cue` multiplies it
   once. The donor's food is not an argument. All maps before scaling have the recorded `hist_*` digests.
3. The raw map is rolled, then the engine's `food_features` runs on it. That function has no normalization that could
   undo the scaling. Its bell channels are nonlinear.
4. For `mean`, the features of the unshifted map are averaged over space before the controller. Gain stays 10. Blind
   uses the separate gain-0 path.
5. Displacements are hashed, cached, compared with the freeze when loaded and again just before each arrival. Labels and
   arrays use the same arm order.
6. The meal and its denominator use the recipient's original food. The factor does not enter them.
7. The forecast weights are the recipient's food times the uptake slope at the starting density.

`trace.py` covers the recorded checks. 41 freeze, 48 preparation and 99 final gates are true. 46 source hashes match.
Both seed 51 states have 20 ordinary-path comparisons with zero difference. All 30 blind arrivals and meals match exactly.
The control record is byte-identical to the previous study's. That is expected, since it holds only the row count and
the exact blind matches.

## Order

Protocol and code 19:00:22, forecasts alone 19:04:23, capture 19:08:16 to 19:09:10, raw rows and densities committed
19:09:28, score and report 19:12:31 UTC. The logs agree with one freeze and one capture. They cannot prove that nothing
else was run. Before the protocol commit, a settings check read the archived inputs and earlier records but built no new cue.

## Wording to qualify

1. **Packing and overlap in the six pairs.** The numbers are right. The split between reversal and pulse was first
   noticed after scoring in the previous study, and the donor-value half here is that same data. The report states it
   without an exploratory label. It should have one.
2. **"The effect of the total depended on whose values carried it."** True of these readings: with donor 56 the change in J
   with own values was 0.10 to 0.32 of the change with donor values. It is not evidence of a mechanism.
3. **"The three losses are in 52 and 54."** Labelled exploratory, rightly. They come from two recipients and two donors.

## Limits

- No engine code was run here. Movements and features are matched by hash, not regenerated. Feature hashes in the raw
  file come from preparation. The mean arm is not an engine mode, so its support is code reading and synthetic tests.
- Meals were rebuilt from saved densities. That does not show the engine computed those densities correctly.
- The closest two forecasts within a state differ by 7.6e-11 (61Y), above the 1e-12 identity tolerance. No pair was
  flagged as indistinguishable, and no digest was repeated under a different cue.
- Margins are small. 54<-55 fails by 0.000006 and 0.000016 pp, and 52<-53 by 0.000005 pp.
- The runner's first scorer test run failed on functions not yet written, not on assertions. Its capture, cache and refusal
  tests had no separate failing run. I read its test logs but did not rerun its tests.
- The six pairs were picked for earlier outcomes, OO is one reading used four times, and donors recur. These are not
  independent trials. A changed factor changes every local feature, so the result does not show that a controller
  senses a total.

## Rerun

    python3 -B compare.py --repo /absolute/root --independent /path.json --stream /path.jsonl --out /new/path.json
    python3 -B challenge.py --repo /absolute/root --independent /path.json --stream /path.jsonl --out /new/path.json
    python3 -B trace.py /absolute/root /directory/with/manifest/and/controls

The checkout must be clean and at the commit named in the independent output, so make a new independent output after
integration. If the wrong sentence is edited in `REPORT.md`, `compare.py` will report that too; a note beside the
unchanged report avoids this.
