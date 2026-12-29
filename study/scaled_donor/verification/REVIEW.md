# Review of the scaled-donor result

Reviewed commit `c5d23e9e84f8d8bc30f5b99404011832db7679b9`. Checker commit
`ccd113ecb08c8cc2f9c8447eac24717577138d35`, written before this review.

## Verdict

**The evidence is valid and the reported miss is right.** I found no defect that changes a result. In Y, 12 of
15 recipients pass, but only 2 of 5 in reversal, where 3 were needed. Pairs go from 41 to 47 of 60: 6 rescued,
0 lost. Neither majority summary is met (6 of 19 rescued, net +6; both needed 10). The secondary forecast
passes, with 15 of 15 signs right.

Three wording changes are advised below. None alters a number.

## Numerical comparison

`compare.py` made 21,084 comparisons with **0 mismatches** (`comparison.json`, `24-compare-final.log`). It
compares the independent output, the study's score, the raw rows, the stream and the report. Decisions, failure
reasons and transitions were also recomputed from the two raw files in exact rational arithmetic.

- Levels, contrasts, changes, donor means, group rules, packing, overlap and scales agree exactly. Food gaps and
  map correlations differ by less than 1e-15, and one edge distance by 2.2e-19.
- `score.py --check` passes. The `--tables` output is the closing block of the report, apart from heading depth
  (`####` printed, `###` in the report). All 240 pair-table rows were also rebuilt from the independent numbers.
- 23 statements in the report's text were recomputed and hold. Prose outside those was read, not all of it tested.
- `challenge.py` altered 30 things in memory. Each produced a mismatch in the expected area (`challenge-final.json`).
- System Python 3.13.5, started from another directory, wrote a byte-identical comparison.

## Path traced in the code

1. `scaled_donors` takes the four other seeds of the group, same side, by number. `scale_of` is the ratio of two
   `fsum` totals over the original fields.
2. `rank_cue` multiplies the sorted donor values once and places them by recipient density. Recipient food is not
   an argument. A tie stops the run.
3. `place` rolls the raw map. The ordinary `food_features` then runs on it. That function has no normalization that
   could undo or repeat the scaling; its bell channels are nonlinear.
4. For `mean`, the unshifted features are averaged over space before the controller. Gain stays 10; blind uses the
   separate gain-0 path.
5. Displacements are hashed, cached, and compared with the freeze when loaded and again just before each arrival.
   Labels and arrays use the same arm order, so a cache swap would fail the hash check.
6. The meal uses the recipient's original food for eating and for the denominator. The scale does not enter it.

`23-trace.log` covers the recorded checks: 35 freeze, 42 preparation and 87 final gates are true; 38 source hashes
match; both seed 51 states have 20 ordinary-path comparisons with zero difference; the scaled-total error is at
most 2.3e-16; all 30 blind arrivals and meals match exactly.

## Order

Protocol and code 13:52:37, forecasts alone 13:56:02, preparation finished 13:59:28, raw rows and densities
committed 14:00:58, score and report 14:04:25 UTC. The log and file times agree with one freeze and one capture.
They cannot prove that nothing else was run.

## Advised wording changes

1. **"Donor 56 was mostly a matter of total."** This reads as a cause. Scaling also made the values more alike: in
   the three rescued pulse pairs the sorted gap fell by 71 to 88 percent. The report says later that total and
   similarity are not separated. Suggested: "Matching the total was enough in three of the four donor 56 failures."
2. **"None got worse."** True of pass counts only. J fell in 10 of 60 Y pairs, most in 55 with donor 53 (-0.000041
   pp). Averaged over donors, aligned minus average shift fell in 53 (-0.000136 pp) and 55 (-0.000051 pp).
   Suggested: "No recipient had fewer passing donors."
3. **Packing and overlap in the six rescues.** The opposite patterns in reversal and pulse were noticed after
   scoring. The report should say so, as it does for donor 54.

## Limits

- **Margins are small.** Two of the three reversal rescues clear J by about 0.00001 pp. Reversal fell one recipient
  short: 52 has 2 passing donors, and its closest failure, donor 53, misses J by 0.000036 pp. This does not soften
  the registered miss.
- No engine code was run here. Movements and features are matched by hash, not regenerated. Feature hashes in the raw
  file come from preparation. The mean arm is not an engine mode, so its support is code reading and synthetic tests.
- The independent checker rebuilt meals from saved densities. `score.py` only checks the density hashes.
- The closest two forecasts within a state differ by 8.0e-12, in 56Y. That is above the 1e-12 identity tolerance, and
  no pair was flagged as indistinguishable, but the margin is thinner than in the unscaled study (about 2.45e-10).
- I read the study's test results but did not rerun its test suites.
- The 60 pairs reuse the same states and are not independent trials.

## Rerun

    python3 -B compare.py --repo /absolute/root --independent /path.json --stream /path.jsonl --out /new/path.json
    python3 -B challenge.py --repo /absolute/root --independent /path.json --stream /path.jsonl --out /new/path.json

The checkout must be clean and at the commit named in the independent output. After integration, make a new
independent output first. `20-compare.log` is a failed start (script not yet written). `21` and `22` are earlier passes.
