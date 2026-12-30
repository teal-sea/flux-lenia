# What came back?

*A post-hoc thought experiment, not a measurement or a test result.*

The [report](REPORT.md) found that each loop run's starting pattern still lined up best, though only partly, near where it began. Was it made of the same stuff?

Colour the body matter at step 0 of the tour. Colour moves with its matter and is lost, for good, at the first conversion into food. Assume transport splits coloured and plain mass alike, [decay](../../engine/nutrient.py) takes both in proportion, and new uptake is plain. The colour steers nothing.

In exact arithmetic, [transport](../../engine/neural_field.py) shares out each source cell's mass with weights adding to one. Decay keeps a fraction `1-d`, and food diffusion never touches body colour. So, whatever the movement or feeding:

    coloured(n) = (1-d)^n * body(0)

With the [default decay rate `d = 0.0005`](../../engine/nutrient.py#L58) used by [this experiment](../../scripts/food_selection.py#L56), after all 80,000 steps, hold included:

    coloured / original body mass = (1999/2000)^80000 ≈ 4.206e-18

The colour halves about every 1,386 steps. Yet body plus food stays constant: matter leaves the body without leaving the dish, and can be eaten again.

**A shape can persist while this particular material history almost vanishes.**

The densities alone do not fix that history. Cancel each cell's decay against its uptake, exchanging only the difference: the totals match, but the colour survives differently. Our rule is a chosen bookkeeping, not a fact about particles. The number is not a share of the final body, not the engine's neutral lineage tag (which [new mass inherits](../../engine/nutrient.py)), and not an explanation of the [score](REPORT.md).

## What could be proved

No formal proof has been written here. A Lean model over exact numbers could show:

1. **Projection:** adding coloured and plain mass after a coloured step equals stepping the uncoloured state. Induction extends this to any number of steps.
2. **Conservation:** body plus food is unchanged.
3. **Colour law:** the formula above.

The hypotheses: movement, uptake and genome updates never see colour; transport weights are nonnegative and sum to one; uptake removes from food what it adds to body; diffusion preserves total food; and `0 ≤ d ≤ 1`.

[Charon](https://github.com/AeneasVerif/charon) and [Aeneas](https://github.com/AeneasVerif/aeneas) could translate a small checker written in a supported subset of safe Rust into Lean definitions. Proving those definitions implement the bookkeeping would still be a separate step. That would cover the checker, not Python or JAX, floating-point rounding, these trajectories or other creatures.

## Check the number

    a, b = 1999**80000 * 10**21, 2000**80000
    assert 4205 * b < a < 4207 * b  # exact integers
