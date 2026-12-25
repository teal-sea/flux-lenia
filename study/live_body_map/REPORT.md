# Can a map of its own body do the job of food sensing over 50,000 steps? Report

**Not reliably.** A body map updated at every step stood in for real food sensing in 5 of 15 worlds. The rule written before the run needed 12. The same map frozen at the start did better, 10 of 15, and also missed. Keeping the map up to date showed no benefit.

Fifteen saved creatures were each copied six times and run for 50,000 steps. Every copy ate its own real food. Five of the copies differed only in what their food sensor received. The sixth, the twin, sensed normally from a start changed by about one part in a billion. It shows how far two nearly equal runs drift apart. A body map marks the dense parts of the body as poor in food and the empty places as rich.

A copy *stands in* for real food sensing in a world if both of these hold:

- **Fed:** over the last fifth of the run it leaves at most 5% more food uneaten than the copy with real sensing.
- **Stays:** after the last step its body pattern matches the starting body at least as well as the midpoint between real sensing and no sensing.

The [protocol](PROTOCOL.md) fixed this rule, the controls and the bets before any long run. The numbers below are from [results/score.json](results/score.json).

## Result of the written rule

| What the food sensor received | Reversal, 51 to 55 | Pulse, 56 to 60 | Density, 61 to 65 | Total | 12 needed |
| --- | ---: | ---: | ---: | ---: | --- |
| Body map updated every step (primary) | 0/5 | 2/5 | 3/5 | **5/15** | missed |
| Body map frozen at the start | 1/5 | 4/5 | 5/5 | **10/15** | missed |
| Flat signal without a pattern | 0/5 | 1/5 | 0/5 | **1/15** | missed |

The controls passed, so the question could be judged:

- Real sensing visibly held the body in place in 13 of 15 worlds. Worlds 58 and 62 did not show it.
- The twin stayed close to the real-sensing copy in 14 of 15. In world 55 the twin left 9.4% less food.
- The flat signal did not stand in, so a steady signal of similar strength is not enough.

The updated map failed on feeding more than on shape. It stayed in 13 worlds but was fed in only 6. The frozen map stayed in all 15 and was fed in 10.

By the reading fixed in the protocol, when neither map stands in, real food carries something that a body-shaped map does not.

Reported alongside, as promised:

- **Does updating help?** The updated map left at least 5% less food than the frozen one in one world (56) and at least 5% more in four (51, 53, 58 and 62). The other ten were within 5%.
- **Against no sensing.** The blind copy left at least 5% more food than the updated map in 7 of 15 worlds.
- **The first 20 meals**, the test first planned. The updated map beat blindness by more than one millionth of the food per meal in 15 of 15 worlds. It kept up with real food in 10 of 15, all but 51 to 55. It never differed from the frozen map by more than 0.42 millionths, because 20 steps are too few for the two to part.
- **Bets.** Two of four were wrong: that the frozen map would stand in (80%) and that the updated one would (60%). Two were right: that the flat signal would not (75%) and that the first 20 meals would not separate the two maps (95%).

## What the runs look like

Everything in this section was explored after the score was known. It describes these runs and tests nothing. The numbers are in [results/explore.txt](results/explore.txt).

![Bodies after 50,000 steps](figures/bodies.png)

*"Match" is the similarity to the starting body. Worlds 59 and 52 are the middle worlds of their sets, picked by a rule in explore.py and not by eye. World 59 is one of only two always-sensing worlds in which the blind copy ended up better fed.*

**The split follows life history.** Worlds 56 to 65 had the food sensor all their lives. There the frozen map passed in 9 of 10, and its median was 1.0% more food left than with real sensing. The tenth, world 58, was at 5.3% against a limit of 5%. Worlds 51 to 55 got the sensor halfway through life. There it passed in 1 of 5. The two sets also differ in their seeds and in how they were produced, so this does not show that history is the cause.

**Sensing acts like an anchor, for better or worse.** With the sensor switched off, most bodies ended up nothing like their start: the median match was 0.10 in the always-sensing worlds and 0.00 in the switched ones. What that did to feeding was opposite in the two sets:

- In the always-sensing worlds feeding collapsed for thousands of steps. Food left uneaten climbed to between 2.2 and 5.8 times its starting level before it fell again.
- In the switched worlds there was no such crisis (at most 1.31 times). All five ended up better fed than with real sensing, with a median of 25% less food left. There, sensing seems to have held on to a body that feeds less well than the one that replaced it.

![Food left uneaten over time](figures/food.png)

**The frozen map held the body better than the updated one** in 12 of 15 worlds. In the always-sensing worlds it even held better than real food in 7 of 10, with a median match of 0.89 against 0.71. One plain reading is that a map redrawn from the body moves with the body, so it cannot show that the body has drifted, while a frozen one can. This run does not test that reading.

**How firm are the misses?** The updated map misses at every food cutoff up to 20%. The frozen map's miss is closer: with a 10% cutoff it would pass, in 13 of 15 worlds. At 5% it misses whichever stretch of the run is averaged, with 7 to 10 worlds.

## Limits

- Fifteen worlds, one species, one run length, and starting states that earlier studies had already used.
- Only the real-sensing copy has a twin. How much the map-driven copies would vary between nearly identical starts is not known, and world 55 shows that it can matter.
- The body map uses the same fixed values in every world and always averages 0.0165 per cell. Real food at the start averaged 0.023 to 0.024 in worlds 51, 52 and 54. In the [one-meal study](../body_mirror/README.md), using each world's own food values rescued exactly these three. In five of six cases [studied later](../donor_total/README.md), the creature coped with a wrong total or a wrong spread of values alone, but not with both. The fixed map differs from real food in both, which may explain part of the miss there. That was not tested here.
- Holding still and being fed do not show that the creature represents its body, navigates or chooses.

## A next test, not run

Show the same frozen picture moved 32 cells, a quarter of the way across the dish. If the picture is what holds the body in place, the body should leave its old position and settle where the picture says. If any fixed pattern will do, it should stay where it is.
