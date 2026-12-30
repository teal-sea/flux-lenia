# Does the turn follow the channel mix? Scoring protocol

Written before any arm of this study was run. This is a first discovery screen on ten worlds we
have already looked at (101 to 110). It can find a candidate. It cannot confirm one.

## The question

Two copies of one creature came home from opposite journeys, `cw` and `ccw`. Each now faces a fork:
one still sensor map, the average of the home map moved by (+12, +12) and by (-12, -12) cells
(row, column). If the two copies leave by opposite exits, does trading their local channel
proportions, with total density in every cell unchanged, trade the exits?

## Reading one picture

These bodies are spread over the whole periodic grid, so a center of mass says little. Every reading
compares the whole density picture with the original home body, placed at home and at each exit.
Pictures are compared by rank, with ties averaged, as in the earlier studies.

At each saved time we record:

- **match**: rank correlation with the copy at the exit.
- **lead**: match minus the larger of the opposite-exit match and the home match.
- **clean**: fit the ranked picture as a weighted sum of the three ranked copies (home, plus,
  minus), set negative weights to zero, and take the exit's share. The fit allows for the copies
  resembling each other. A split or blended body scores low here even when its lead looks good.
- **whole**: for every cell, look at the wrapped 32 x 32 window around it and find the copy it differs
  from least. This is the share of body mass whose window goes to the exit. A torn body scores low.
- **side**: plus match minus minus match. Positive is toward plus. This is the continuous measure.
- **beyond hold**: side minus the side of the hold arm with the same body and mix at the same time.

## An exit

An arm exits by plus or minus only if **all five** last samples (updates 10,000 to 12,000) have

| match | lead | clean | whole | beyond hold, toward that exit |
|---:|---:|---:|---:|---:|
| >= 0.40 | >= 0.20 | >= 0.80 | >= 0.65 | >= 0.20 |

Otherwise its call is `none`, with the failed conditions listed. A sign alone is never an exit.
Each tiny arm uses the hold of its parent mix. The single-target arms use the self hold. A hold arm
has no drift reference, so its own call uses the first four conditions.

## The primary screen, one world at a time

1. **Healthy probe.** On both bodies `self_plus` exits by plus, `self_minus` exits by minus, and
   `self_hold` takes neither exit. If not, a miss in that world is unreadable, not evidence of
   absence.
2. **Native split.** `self_fork` exits by opposite sides on the two bodies. Without this there is no
   turn to transfer.
3. **Reciprocal transfer.** `swap_fork` exits by the donor's native exit on **both** bodies.
4. **Stable.** Every tiny arm makes the same call as its parent, on both bodies.

A **turn candidate** needs all four. One-way transfer is reported as one-way and is not a candidate.

For a candidate only, the flat arms ask whether arrangement matters:

- both flat forks take the donor's exit: `global mix is enough`;
- neither does, and on both bodies the swap response exceeds the flat response toward the donor's
  exit by at least 0.20 (late mean, beyond hold): `arrangement needed`;
- anything else: `mixed`.

Flat is a uniform mix with the same channel budgets. It is not a shuffle.

## Kept apart from the primary

`ramp` and `cross` are scored with the same exit rule and reported separately. They cannot rescue a
primary miss. `cross` uses the exits (-12, +12), called plus, and (+12, -12). `release` returns the
body to live food. Its readings only describe what happens when the map is taken away.

## Reported for every world, hit or miss

For each probe, late means of the beyond-hold response on both bodies and both mixes, and from them:

- **native difference**: self on `cw` minus self on `ccw`;
- **mix effect**: average change when the `cw` mix replaces the `ccw` mix, over both bodies;
- **body effect**: average change when the `cw` body replaces the `ccw` body, over both mixes;
- **change toward donor** on each body, and that change as a fraction of the native difference. The
  fraction is null when the native difference is below 0.20.

Native difference = mix effect + body effect. The largest change caused by the tiny noise is listed
beside them as a scale for sensitivity.

## Counting

Worlds are counted, never arms. All 320 arms must be present and valid or nothing is written. No
number of candidates is required and there is no pass or fail for the panel.

Luck matters. If all four arms of a world (two bodies, two mixes) always left by an arbitrary but
repeatable exit, one world in eight would show the reciprocal pattern. The tiny arms do not protect
against that. The score therefore gives the probability of at least the observed number of
reciprocal worlds in ten at a rate of 1/8. One candidate is expected about once (1.25 worlds) in that
harsh null, so a single one is a lead only. Worlds that do not exit make the true rate lower.

## Prediction

Few or no robust reciprocal transfers. If there is one:

- **106** is the best candidate for a *local* mix effect: its overall budgets differ by 1.07 points,
  its local mixes by 18.64 points.
- **105** is the best candidate for a *global* effect: its overall mix gap is 15.29 points.
- **102** is the contrast. Its body kept its shape best on both journeys (matches of about 0.89 to
  0.91 at every stop), so the probe should work there, with no stated reason to expect a turn.

## Where the numbers came from

Limits were set on archived bodies and made-up pictures, with no new trajectory:

| Picture | Main axis, called an exit | Cross axis |
|---|---:|---:|
| 15 real world 106 bodies (three arms, five stops), each moved to both exits | 28 of 30 | 27 of 30 |
| Ten original bodies moved exactly to both exits | 20 of 20 | 20 of 20 |
| Torn: 50% at the exit, rest at home or the other exit | 0 of 640 | 0 of 640 |
| Torn: 70% at the exit | 13 of 640 | 30 of 640 |
| Torn: 85% at the exit | 536 of 640 | 510 of 640 |
| Real bodies blended: 70% at the exit | 1 of 60 | 0 of 60 |
| Real bodies blended: 85% at the exit | 5 of 60 | 3 of 60 |

So an exit means most of the body, not every fragment.

The first draft used fixed tiles and a `whole` limit of 0.75. It passed all 15 real bodies at plus but
only 11 of 15 at minus, because fixed tiles depend on where a body sits on the grid. A sliding window
replaced them, and the limit was lowered to 0.65, on these same pictures.

**Known weak spot.** The two real misses on the main axis are the world 106 `cw` body after its return
and after its hold, moved to minus (clean 0.72 and 0.74). The second is the `cw` body this study
starts from. If it does not re-form at the exit, world 106 will read as an unhealthy probe or a miss.
Loosening `clean` to 0.70 would admit it, and also about a third of the 70% tears, so the limit stays.
All real examples come from one world and were moved by a grid roll, not steered to these exits.

## Not established here

- The scorer checks file hashes, labels, clocks, sensor map digests, density equality, channel
  budgets and conservation. It does not rebuild the swapped inputs or replay the engine. A separate
  check must do both.
- A candidate would still need fresh starts, both copies given the same final approach, and an
  attempt to rewrite the preference. None of that is in this screen.
- Nothing here would show learning, intent, or a memory of the whole journey.
