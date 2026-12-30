# Counting material that makes every stop

`Theseus.lean` proves that a simple eligibility filter really counts material that met every inspection in order. It is one file, uses only Lean 4.35.0 and its standard library, and has no unproved steps.

## The question

A film can show the right amount of body at every stop without any of it having made the whole trip. Can a counter that remembers nothing about routes still tell the difference?

Yes. After each move, erase whatever is outside the inspected cells and carry on with the rest. The amount left at the end equals the sum over every possible cell-by-cell history that met all the inspections, each weighted by its starting amount and its shares along the way.

## The model

There are finitely many cells. A cell can stand for a place in one body channel or a place in food. Each frame sends whole-number shares of every cell to other cells. The shares leaving a cell add to one positive denominator for that frame. Then the frame inspects a set of cells. Rules can change from frame to frame, material can split, and separate streams can merge.

Two definitions are kept apart:

* `count` stores one number per cell. It never sees a route.
* `passingHistories` lists every sequence of cells and tests each inspection separately.

Counts are exact numerators. To get a fraction, divide by `scale` times the starting total.

## The counterexample

Put one unit in each of four cells. In one film every unit moves on by one cell each time (`riding`). In the other nothing moves (`standing`). Inspect cells 1, 2, 3, 0 in that order.

| | Riding | Standing |
|---|---:|---:|
| Amount in every cell at every time | 1 | 1 |
| Amount seen at each stop | 1, 1, 1, 1 | 1, 1, 1, 1 |
| Amount that made all four stops | **1** | **0** |

The densities and single visits are identical. Only the ordered count differs. In a leaky version where a quarter stays behind at each move, 81 of 256 parts make all four stops.

## Theorem map

| Theorem | Meaning |
|---|---|
| `count_eq_histories` | In each final cell, the counter equals the full history sum |
| `total_count_eq_histories` | The same for the total |
| `mem_histories`, `histories_nodup` | The history list has every sequence of the right length, once each |
| `meetsAll_iff` | Passing means being in the inspected set at every time |
| `all_histories_weight` | All histories together account for all starting material |
| `total_free`, `total_count_le` | Free transport conserves material; the passing fraction is at most one |
| `count_add` | Counting two crowds together equals counting each and adding |
| `more_stops_le` | Extra inspections cannot raise the passing fraction |
| `joint_le_visit`, `capacity_bound` | The joint fraction is at most what any single stop saw, or could hold |
| `compose_count` | A step with an empty test can be folded into one composite leg |
| `l1_step_le`, `l1_free_le` | Transport cannot increase the scaled distance between two crowds |
| `mixing_limit`, `mixing_limit_rates` | Passing fractions differ by at most the starting total variation |
| `mixing_limit_before_first_stop` | The distance just before the first real inspection limits every later sequence |
| `mixed_no_contrast` | If the crowds are evenly mixed by then, their passing fractions are equal |
| `same_film`, `same_visits`, `riding_joint`, `standing_joint` | The table above |
| `films_differ_in_histories`, `rider_history` | The same difference in the history sums, and the rider's route |
| `slipping_joint`, `slipping_histories` | The leaky case, both ways |
| `reunion_joint`, `reunion_routes` | Two routes split, merge and are both counted; the histories are summed directly |
| `late_mixing_is_too_late` | Mixing after an inspection does not undo it |
| `mixing_limit_tight` | The mixing limit is sometimes an equality |
| `even_mixture_example` | Unequal crowds, evenly mixed, both pass at one half |

The other theorems are helper lemmas. The file ends by printing the axioms used by every theorem. Only Lean's standard `propext`, `Classical.choice` and `Quot.sound` may appear.

## What mixing means here

If two dyes are evenly mixed before the first inspection, no later inspections can tell their origins apart. Order matters. In `late_mixing_is_too_late` the two crowds end up in the same places, yet all of one and none of the other had already passed. So the limit applies to inspections still to come, not to ones already used.

The converse does not follow. Two unmixed crowds could both miss the first stop. Equal passing fractions alone establish neither mixing nor a lack of motion.

## What this does not prove

* It says nothing about the simulation's floating-point numbers or measured percentages. No simulation data is read here.
* It is not checked against the simulation code. That the code follows these rules is a separate check.
* Shares are exact fractions with a shared denominator in each frame. Arbitrary real shares are not covered.
* A history is a route allowed by the stated splitting rule. It is not the path of a known particle. Total density alone does not pick that rule.
* Passing means being in the right cells when inspected. It does not mean staying in the body between inspections.
* It makes no claim about navigation, identity or consciousness.

## Check it

With the version in `lean-toolchain`, run these here:

```sh
lean -o Theseus.olean Theseus.lean
LEAN_PATH="$PWD" leanchecker --fresh Theseus
```

The first should print only the axiom report, with no warnings or errors. The second replays the proofs in a fresh kernel environment.

Then change one true number and confirm that Lean rejects it:

```sh
sed 's/total (count slipping patch) = 81/total (count slipping patch) = 82/' Theseus.lean > Wrong.lean
lean Wrong.lean
```

This must fail at `slipping_joint` with a message that the statement is false. Remove `Wrong.lean` and `Theseus.olean` afterwards.
