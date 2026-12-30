# Can a moving sensor map guide OSCILLIS around a square? Report

**The frozen primary check failed: both loops were completed in 7 of 10 worlds, where 8 were needed.** It was 2 of 5 in `batch_a` and 5 of 5 in `batch_b`, and each group needed 3. All 20 loop runs passed the return check, and 73 of 80 waypoints were hit.

The pattern return and the center of mass (COM) answer different questions. A separate look made after scoring (not the frozen return check) found that in all 20 loop runs the starting body pattern lines up best with the final body within 2 cells of where it began (median 1.0 cell). Yet the median distance between the final and starting COM is 17.2 cells. **A pattern moved by 2 cells would move its COM by 2 cells, so the larger distance is not the old body sitting somewhere else.** The body's shape and the spread of its mass changed, and in several worlds the unmoved control's COM drifted too.

Numbers from the frozen scorer are in [results/score.json](results/score.json). Independent replay and verification are recorded separately in [verification/README.md](verification/README.md). The [protocol](PROTOCOL.md) fixed the rules before the test worlds were run.

## The frozen results

Each of 10 worlds was copied five times and run for 80,000 steps: the unmoved map (`home`), the map slid round a square clockwise (`cw`) and counterclockwise (`ccw`), live food sensing, and a `twin` of `home` with a perturbation of 1e-9. The square had sides of 32 cells and ended at step 64,000, followed by a 16,000-step hold.

| Frozen check | `batch_a` | `batch_b` | Total | Verdict |
| --- | ---: | ---: | ---: | --- |
| Both loops completed (primary) | 2/5 | 5/5 | **7/10** | fail |
| Both loops completed and both fed within 5% of `home` | 1/5 | 5/5 | **6/10** | fail |
| Unmoved map stands in for live food sensing | 4/5 | 3/5 | **7/10** | fail |
| Unmoved map held the pattern in place (anchor) | 5/5 | 5/5 | **10/10** | pass |

"Stands in" needs the anchor to pass and the unmoved copy to leave at most 1.05 times the food that live sensing leaves. "Within 5%" is one-sided throughout: leaving less food also passes.

Over single loop runs, 15 of 20 completed, 16 of 20 fed within 5%, and 13 of 20 did both.

## Where it missed

Everything from here on was explored after the score was known. It describes these runs, tests nothing and rescores nothing. The numbers are in [results/explore.txt](results/explore.txt).

| Waypoint (step) | Clockwise | Counterclockwise |
| --- | ---: | ---: |
| First corner (16,000) | 9/10 | 9/10 |
| Far corner (32,000) | 9/10 | 7/10 |
| Third corner (48,000) | 10/10 | 9/10 |
| Return (80,000) | 10/10 | 10/10 |

All 7 misses happened on the way round, none at the return. Three worlds account for them. A margin below zero is how far a run fell short of one condition of the written rule.

| World | Missed | Lowest margin | Condition with that margin |
| --- | --- | ---: | --- |
| 103 | `ccw` far corner | -0.0017 | match to the corner at least half of `home`'s match to start |
| 101 | far corner, both directions | -0.1230 | match to the corner at least 0.20 above match to start |
| 104 | `cw` first corner; `ccw` all three corners | -0.1631 | match to the corner at least 0.10 above every other corner |

World 103 was the closest to being the eighth passing world: one waypoint, short on one condition by 0.0017. The threshold stays as written. The [integer margin recount](verification/MARGINS.md) puts the entire interval below zero. [Watch the two copies](visuals/tour.gif) or [compare all 80 checkpoints](visuals/waypoints.png).

## Food after the tour

Food is what was left uneaten, so lower is better. Ratios are loop copy over `home` in the same world.

| 20 loop runs | Median ratio | Within 5% |
| --- | ---: | ---: |
| Mean over steps 64,100 to 80,000 (the frozen measure) | 1.030 | 16/20 |
| Value at step 80,000 only | 1.008 | 16/20 |
| Value at step 64,000 only | 1.055 | 9/20 |

The endpoint looks better than the scored mean because the ratio was still falling: the median of the mean over the first half of the hold was 1.042 and over the second half 1.016. The scored ratios range from 0.975 to 1.227.

The `twin` stayed within 0.5% of `home` on food in 8 of 10 worlds. **World 108 is a warning:** with only the 1e-9 perturbation, the `twin` over `home` mean food ratio in the scored window was 0.942 (0.906 at step 80,000 alone). The `twin` ended with a match to start of 0.663 against 0.780 for `home`, and a COM 51.5 cells from `home`'s. In that world a single loop-against-`home` difference cannot be put down to the loop.

## Why the COM and the pattern disagree

![Center of mass distance against best pattern shift, with matched bodies from three worlds](figures/return_vs_com.png)

*The three worlds shown were picked after looking, to show different cases.*

**How the pattern was located.** The starting body was rolled to every one of the 16,384 whole-cell positions on the wrapping grid, and the one with the highest rank correlation with the final body was kept. No rotation or stretching was tried.

- **The position is clear, the match is partial.** The median best correlation is 0.802 for loop runs and 0.864 for `home`. Positions more than 8 cells from the best one score lower by a median of 0.225 (at least 0.060). Positions within 0.02 of the best lie up to 3.6 cells from it, so read the location to a few cells.
- **Weighting the dense body more weakens the answer.** A rank correlation orders all cells, and a median of 57.5% of starting cells are nearly empty (below 0.001). The same search on raw densities, which is driven by the dense parts, lands within 2 cells in 14 of 20 loop runs (9 of 10 for `home`), with a median best correlation of 0.750 against 0.914 for `home`. The furthest is world 108 `cw`, 8.9 cells away with a weak match of 0.488.
- **The control drifts too.** `home`'s COM ends a median of 10.6 cells from its start, and as far as 21.4. Loop copies end farther than `home` in 17 of 20 runs, and a median of 13.3 cells from `home`'s COM. So part of the 17.2 is ordinary drift and part goes with the loop.
- **Mass moving within pieces is often the larger part.** Each starting body has several separate pieces. Changing only how much mass each piece's region holds moves the loop copies' COM a median of 3.8 cells. Keeping those shares fixed and changing only the arrangement inside the regions moves it 16.4. This varies by world (the share change is larger in 5 of 20 runs), and the two parts do not add up. These rescalings describe the bodies; they do not show what caused the movement.
- **A torus COM can be weakly pinned.** It is read from the direction of a circular average, whose length is near 0 when mass is spread round the dish. In world 102 that length is about 0.05 and 0.02, and `home` moves 17.8 cells while its pattern stays put. This is not the whole explanation: 11 of the 18 loop runs that moved more than 10 cells have lengths of at least 0.2 on both axes.

A matching pattern does not mean each part of the body is exactly where it was, or that it is made of the same matter. See [What came back?](WHAT_RETURNED.md) for a thought experiment, or [inspect the saved frames](viewer/README.md) beside the unmoved control.

## Had it settled?

Not fully.

- The loop copies' median match to start was still rising at the end: 0.734 at step 64,000, 0.791 at 76,000 and 0.799 at 80,000. `home` was at 0.883 and 0.862 at steps 64,000 and 80,000.
- Between steps 64,000 and 80,000 the loop copies' COM moved a median of 13.5 cells, against 2.1 for `home` (though one `home` moved 39.2).
- Median best pattern shift went from 1.71 cells at step 64,000 to 1.0 at the end.

## Limits

- Ten worlds of one species, one path size, one sliding speed and one run length. This is one matched ten-world panel: the two directions in a world share a start, so 20 loop runs are not 20 independent replicates.
- Seeds 101 to 110 had no outcomes before this test. Contrary to the protocol's opening words about a creature never used before, seed 101's initialization alone (no evolution) was inspected before the freeze and again before the long runs. The shortened practice run used seed 99.
- The path is imposed by sliding the map. Following it does not show that the creature represents its body, navigates or chooses.
- Nothing here establishes why the shape changed.

## Related work

A moving cue has guided Lenia before. [Hamon et al. (movie S17)](https://arxiv.org/html/2402.10236v1) moved an attractive disk in a separate channel. [Plantec et al. (Chemotaxis)](https://arxiv.org/html/2506.08569v1) optimized Flow-Lenia rules to follow a concentration gradient. Here the controller stays fixed. Its food sensor receives a moving negative of the body's own starting pattern while the real food continues to diffuse and be eaten. We score the route separately from the return.

## A next test, not run

Continue the saved `home`, `cw` and `ccw` end states for much longer under the unmoved map, each with several tiny-perturbation twins, on a fixed written rule. If the loop copies' distance from `home` shrinks into the spread among `home`'s own twins, the difference is a slow recovery or ordinary wandering. If it stays outside, the tour left a lasting change in the body.
