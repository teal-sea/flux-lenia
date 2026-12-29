"""Isotropic mutation of the functional rows of a mass-carried, tagged genome."""

import math

import jax
import jax.numpy as jnp


def mutate_genome(A, Gf, key, functional_dims, mutation_rate=0.0, threshold=0.05, bound=1.0):
    """Add independent Gaussian increments of SD mutation_rate on occupied sites.

    Rates, threshold, bound and row count are static parameters. A final row is
    reserved for the passive ancestry tag. Vacuum retains even out-of-bound values.
    """
    if mutation_rate == 0.0:
        return Gf
    if not math.isfinite(mutation_rate) or mutation_rate < 0:
        raise ValueError("mutation_rate must be finite and nonnegative")
    if not 0 < functional_dims < Gf.shape[0]:
        raise ValueError("supply functional rows followed by a separate neutral tag")
    if not math.isfinite(threshold) or threshold < 0:
        raise ValueError("threshold must be finite and nonnegative")
    if bound is not None and (not math.isfinite(bound) or bound <= 0):
        raise ValueError("bound must be positive and finite, or None")

    genes = Gf[:functional_dims]
    proposed = genes + mutation_rate * jax.random.normal(key, genes.shape, dtype=genes.dtype)
    if bound is not None:
        proposed = jnp.clip(proposed, -bound, bound)
    occupied = jnp.sum(A, axis=0) > threshold
    return jnp.concatenate((jnp.where(occupied, proposed, genes), Gf[functional_dims:]))
