# Does the turn follow the channel mix? Scoring protocol

Written before any arm of this study was run. This is a first discovery screen on ten worlds we
have already looked at (101 to 110). It can find a candidate. It cannot confirm one.

Amended once, also before any arm was run: the swap now trades only the mass the two bodies share
(`shared-mass-v1`). The exit limits and the candidate rule did not change.

## The question

Two copies of one creature came home from opposite journeys, `cw` and `ccw`. Each now faces a fork:
one still sensor map, the average of the home map moved by (+12, +12) and by (-12, -12) cells
(row, column). If the two copies leave by opposite exits, does trading channel mixture
between them, with total density in every cell unchanged, trade the exits?

## The exchange

In each cell let `q` be the smaller of the two body masses. Each body gives up `q` of its own mixture
and receives `q` of the other's. Anything above `q` keeps its original mixture. A cell where either
body is empty, or where the mixtures and masses already match, is left exactly as it was.

The first design copied the donor's proportions onto all of the host's mass. That can grow a trace
into a large band: in world 108 it raised the `cw` third channel from about 3.6e-21 to 46.7 units. We
saw this in the ten starting pairs at time zero, and changed the rule before any trajectory.

The size of the edit differs widely. Share of body mass reassigned at time zero, `cw` / `ccw`:

| World | Reassigned | World | Reassigned |
|---|---:|---|---:|
| 101 | 1.14% / 1.14% | 106 | 12.84% / 12.79% |
| 102 | 1.08% / 1.08% | 107 | 0.066% / 0.066% |
| 103 | 0.17% / 0.17% | 108 | 1.36% / 1.36% |
| 104 | 0.006% / 0.006% | 109 | 0.015% / 0.015% |
| 105 | 5.03% / 5.05% | 110 | 1.04% / 1.04% |

A miss after a weak exchange is not evidence that mixture never matters. The score reports these
fractions beside every result.

## The arms and the clock

Each world has 32 arms: these 16 on each body, `cw` and `ccw`.

- `self` and `swap`, each with `fork`, `hold`, `ramp`, `cross`, `release` (10 arms)
- `flat` with `fork` and `hold`; `tiny_self` and `tiny_swap` with `fork`; `self` with `plus` and
  `minus` (6 arms)

Every arm starts from the archived body and food at the end of the earlier hold (its update 80,000)
and runs 12,000 new updates. Density is saved at update 0 and every 500 updates, 25 samples in all.

| Probe | Sensor map |
|---|---|
| `fork` | average of the home map moved by (+12, +12) and (-12, -12), at every update |
| `hold` | home map, not moved |
| `ramp` | the same average at distance `k = min(12, 1 + (step - 1) // 500)`: 1 cell for updates 1 to 500, one more every 500, and 12 cells from update 5,501 |
| `cross` | average of the home map moved by (-12, +12) and (+12, -12) |
| `release` | live food, read at every update |
| `plus`, `minus` | one copy only, moved by (+12, +12) or (-12, -12) |

`tiny` multiplies each starting channel amount by `1 + 1e-9 * z`, then rescales each cell to its
original total. `z` is `default_rng(1000 * seed + c).standard_normal(A.shape)`, with `c` = 0 for `cw`
and 1 for `ccw`. The same `z` is used for `tiny_self` and `tiny_swap` on one body.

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
   `self_hold` takes neither exit. If not, the world is reported as `unreadable`, never as a miss.
2. **Native split.** `self_fork` exits by opposite sides on the two bodies. Without this there is no
   turn to transfer.
3. **Reciprocal transfer.** `swap_fork` exits by the donor's native exit on **both** bodies.
4. **Stable.** Every tiny arm makes the same call as its parent, on both bodies.

A **turn candidate** needs all four. One-way transfer is reported as one-way and is not a candidate.

Each world is therefore a `candidate`, a `miss` (healthy probe, not all four) or `unreadable`.

For a candidate only, the flat arms are described, not used as proof:

- both flat forks take the donor's exit: `flat also follows`;
- neither does, and on both bodies the swap response exceeds the flat response toward the donor's
  exit by at least 0.20 (late mean, beyond hold): `flat falls short`;
- anything else: `mixed`.

Flat gives every cell the overall mix of that body after the exchange. It is not a shuffle, and it can
be a much larger edit than the exchange: in world 106 it reassigns 48% / 46% of the mass, against 13%.
So `flat falls short` does not prove that arrangement is necessary.

## Kept apart from the primary

`ramp` and `cross` are scored with the same exit rule and reported separately. They cannot rescue a
primary miss. `cross` uses the exits (-12, +12), called plus, and (+12, -12). `release` returns the
body to live food. Its readings only describe what happens when the map is taken away.

## Reported for every world, hit or miss

For each probe, late means of the beyond-hold response on both bodies and both mixes, and from them:

- **native difference**: self on `cw` minus self on `ccw`;
- **directional change with edit**: average of (`cw` unedited minus edited) and (`ccw` edited minus
  unedited);
- **directional change with host**: average of `cw` minus `ccw`, unedited and edited;
- **change toward donor** on each body, and that change as a fraction of the native difference. The
  fraction is null when the absolute native difference is below 0.20.

For the first three, positive means toward plus. **Change toward donor** is different: positive means
toward the donor body's own unedited response, whichever side that is. If the native difference is
exactly zero there is no donor direction, and the sign of that value means nothing. The two averages add up to the native difference, but
that is arithmetic. They do not separate a pure mix effect from a body effect, because the exchange is
partial and its size varies by cell and by world.

**The tiny noise is a weak check.** It moves about 1.7e-12 of the body mass in world 106, against 0.13
for the exchange. Agreement shows only that the call survives a very small nudge. It is not a noise
model, and there is no unrelated edit of the same size as the exchange to compare with.

## Counting

Worlds are counted, never arms. All 320 arms must be present and valid or nothing is written. No
number of candidates is required and there is no pass or fail for the panel.

One illustration of luck: suppose the four exits in each world (two bodies, unedited and edited) were
four independent fair coins, and the ten worlds were independent and alike. Then one world in eight
would show the reciprocal pattern, 1.25 worlds in ten on average. The score prints the matching tail
under `illustration_only`. It is hypothetical. Real exits need not be fair, independent or alike, so it
is not a significance level and not a bound in either direction.

## Prediction

Few or no robust reciprocal transfers. If there is one:

- **106** is the best candidate for a *local* mix effect: its overall budgets differ by 1.07 points,
  its local mixes by 18.64 points.
- **105** is the best candidate for a *global* effect: its overall mix gap is 15.29 points.

These gaps come from the archived bodies, before the exchange rule was chosen. They are not the size of
the edit.

- **102** is the contrast. Its body kept its shape best on both journeys (matches of about 0.89 to
  0.91 at every stop), so the probe should work there, with no stated reason to expect a turn.

## Where the numbers came from

Limits were set on archived bodies and made-up pictures, with no new trajectory:

| Picture | Main axis, called an exit | Cross axis |
|---|---:|---:|
| 15 real world 106 bodies (three arms, five stops), each moved to both exits | 28 of 30 | 27 of 30 |
| Ten original bodies moved exactly to both exits | 20 of 20 | 20 of 20 |
| Torn: 64 of 128 rows or columns at the exit, rest at home or the other exit | 0 of 640 | 0 of 640 |
| Torn: 90 of 128 rows or columns (70%) at the exit | 13 of 640 | 30 of 640 |
| Torn: 109 of 128 rows or columns (85%) at the exit | 536 of 640 | 510 of 640 |
| Real bodies blended: weight 0.70 at the exit | 1 of 60 | 0 of 60 |
| Real bodies blended: weight 0.85 at the exit | 5 of 60 | 3 of 60 |

Torn shares count rows or columns, not body mass. An exit call means the picture passed the limits. It
does not guarantee that any given share of the body moved, and a body with a sizeable piece left behind
can still pass.

The first draft used fixed tiles and a `whole` limit of 0.75. It passed all 15 real bodies at plus but
only 11 of 15 at minus, because fixed tiles depend on where a body sits on the grid. A sliding window
replaced them, and the limit was lowered to 0.65, on these same pictures.

**Known weak spot.** The two real misses on the main axis are the world 106 `cw` body after its return
and after its hold, moved to minus (clean 0.72 and 0.74). The second is the `cw` body this study
starts from. If it does not re-form at the exit, world 106 will read as an unhealthy probe or a miss.
Loosening `clean` to 0.70 would admit it, and also about a third of the 70% tears, so the limit stays.
All real examples come from one world and were moved by a grid roll, not steered to these exits.

**World 108 is the other fragile one.** After the hold its bodies matched home at only 0.62 (`cw`) and
0.49 (`ccw`), the lowest of the ten on both routes. The exit limit on match is 0.40. Its arrays were not
available when the limits were set. The static check below tests it afterwards. It is also the world where the
choice of exchange matters most: full copying would have reassigned 34% / 27%, against 1.4% now.
So neither world is a neutral test: the exit limits were set on 106's own archived bodies, and 108's
trace channel helped decide the exchange rule.

## A known blind spot, and a secondary reading

This check was added after the limits were set and before any arm was run. It changes no limit and no
primary rule. `verification/translation.py` took the 20 archived final bodies, moved each one exactly to
both exits on both axes, and read the result against two references: the original home body, as in the
score, and that same body's own archived final picture.

| Static picture | Home reference | Own final body |
|---|---:|---:|
| Moved exactly, main axis: recognized | 33 of 40 | 40 of 40 |
| Moved exactly, cross axis: recognized | 31 of 40 | 40 of 40 |
| Moved exactly: called the wrong exit | 0 of 80 | 0 of 80 |
| 50:50 blend with the other exit: called an exit | 0 of 80 | 0 of 80 |
| 50:50 blend with the unmoved body: called an exit | 0 of 80 | 0 of 80 |
| Left 64 columns moved, right 64 not: called an exit | 0 of 80 | 0 of 80 |
| Not moved: called an exit | 0 of 40 | 0 of 40 |

On the main axis the home reference recognizes all four exact moves (two bodies, two exits) only in
worlds 101, 102, 107, 109 and 110. In **103, 104, 105, 106 and 108** at least one perfect move would be
missed. If bodies there move without re-forming, the healthy-probe test can fail and the world will read
`unreadable`. That includes 105 and 106, the two named in the prediction. An `unreadable` there may
be a limit of the ruler, not of the creature.

The own-body result is close to guaranteed: it compares a body with an exact copy of itself. It shows
that the limits can recognize a rigid move. It says nothing about bodies that change shape as they go.

After the runs, `translation.py read` reports both readings side by side for the main fork and its
controls. The reference is always the archived final body of the same host, whatever mix it carries.
This reading is **secondary**. It has no candidate rule, and it cannot change a miss, repair an unhealthy
probe or restore a failed primary. A disagreement is a reason to design a new test, not a result.

## Not established here

- The scorer checks file hashes, labels, clocks, sensor map digests, density equality, channel
  budgets and conservation. Every arm must carry `valid: true` and `exchange_rule: shared-mass-v1`, and
  its starting picture must be identical in float32.
- For each pair it checks, to 1e-12 relative to max(1, amount), that every channel in every cell and
  every channel total is conserved, and it recomputes the exchange from the two recorded self arms.
  For a trace channel that bound is absolute, so a relative error there would pass. The channel
  totals before and after are printed for that reason.
- The score does not compare the self arms with the archived arrays, rebuild the noise, or replay the
  engine. `translation.py read` does the first. A separate check must do the rest.
- A candidate would still need fresh starts, both copies given the same final approach, and an
  attempt to rewrite the preference. None of that is in this screen.
- Nothing here would show learning, intent, or a memory of the whole journey.
