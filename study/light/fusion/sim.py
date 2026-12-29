"""JAX-side simulation driver for the fusion lane.

Everything JAX-dependent is quarantined here and imported lazily, so the
protocol, metrics, records, runner and scorer are all importable on a
JAX-free host. The runner pins thread env vars in each worker before the
first call into this module.

World construction: the OSCILLIS brain (kernels + params) is used verbatim
as the ONE shared controller. Deviations from the archived OSCILLIS config,
both deliberate and required for mixing, are documented in PROTOCOL.md:

  * advect_genome=True, genome_transport="per_channel" (archived: False)
    - without genome advection no mixing is possible at all;
  * engine.nutrient.tagged() appends one unread genome dimension (the
    neutral lineage tag); its FiLM weights are zero so the brain cannot
    read it, and it is transported exactly like the functional genome.
"""
from __future__ import annotations

import dataclasses
import json
import os
import platform
import sys
import time

import numpy as np

from . import metrics as M
from . import protocol as P
from . import records as R

_ENGINE = None
_LIN_STEP = None


def engine():
    """Import JAX and the engine modules once, on first use."""
    global _ENGINE
    if _ENGINE is None:
        import jax
        import jax.numpy as jnp
        if os.path.dirname(P.ROOT) not in sys.path and P.ROOT not in sys.path:
            sys.path.insert(0, P.ROOT)
        from engine import neural_field as nf
        from engine import nutrient as nut
        jax.config.update("jax_enable_x64", True)
        _ENGINE = types_simple(nf=nf, nut=nut, jax=jax, jnp=jnp)
    return _ENGINE


def types_simple(**kw):
    import types
    return types.SimpleNamespace(**kw)


def make_world(case):
    """Build one OSCILLIS world with the fusion config (no bodies yet)."""
    E = engine()
    with open(os.path.join(P.ROOT, P.OSCILLIS_RELPATH)) as f:
        data = json.load(f)
    cfg = E.nf.Config(**data["config"])
    cfg = dataclasses.replace(cfg, advect_genome=True,
                              genome_transport="per_channel")
    cfg, params = E.nut.tagged(cfg, data["params"])   # genome_dim 8 -> 9
    spec = E.nf.KernelSpec(**data["kernels"])
    return GuestWorld(E.nf.World(cfg, spec, params, seed=P.world_seed(case["pair"])))


class GuestWorld:
    """Thin adapter: numpy in/out around the JAX World, so all driver logic
    below is engine-agnostic (and testable with a NumPy fake)."""

    def __init__(self, world):
        self.w = world
        self.cfg = world.cfg
        self._jnp = engine().jnp

    @property
    def A(self):
        return np.asarray(self.w.A)

    @A.setter
    def A(self, v):
        self.w.A = self._jnp.asarray(np.asarray(v, dtype=np.float64))

    @property
    def Gf(self):
        return np.asarray(self.w.Gf)

    @Gf.setter
    def Gf(self, v):
        self.w.Gf = self._jnp.asarray(np.asarray(v, dtype=np.float64))

    @property
    def t(self):
        return self.w.t

    def step(self, lin=None):
        if lin is not None:
            self.w.A, self.w.Gf = lin_step(self.w, lin[0], lin[1])
            self.w.t += 1
        else:
            self.w.step(1)

    def set_lamp(self, cy, cx, sigma, amp):
        self.w.set_light(cy, cx, sigma=sigma, amp=amp)

    def clear_lamp(self):
        self.w.clear_light()


def lin_step(world, vA, vB):
    """One counterfactual step: the REAL local fraction-weighted mean of the
    two parental velocity fields, evaluated on the current state, then normal
    transport. vA/vB are the pair's 8-dim functional genome vectors.

    For each pure parent X the velocity field is what nf would produce with
    the genome forced to vX everywhere on the same mass A and the same lamp;
    the local weights are the tag-derived origin fractions fA, fB. This
    removes only the nonlinearity of evaluating the shared brain at the
    blended genome, keeping everything else identical.
    """
    global _LIN_STEP
    E = engine()
    if _LIN_STEP is None:
        jnp = E.jnp
        nf = E.nf
        from functools import partial

        @partial(E.jax.jit, static_argnums=(5,))
        def _lin(A, Gf, light, p, bank, cfg, vA, vB):
            U = nf.perceive(A, bank[0], bank[1])
            tag = Gf[cfg.genome_dim - 1]
            fA = jnp.clip(0.5 * (tag + 1.0), 0.0, 1.0)
            fB = 1.0 - fA
            nfunc = cfg.genome_dim - 1
            H, W = A.shape[-2], A.shape[-1]

            def pure(v):
                rows = jnp.broadcast_to(v[:, None, None], (nfunc, H, W))
                return jnp.concatenate([rows, jnp.zeros((1, H, W))], axis=0)

            GA, GB = pure(vA), pure(vB)
            EA, gA, tA = nf.sensorimotor(U, A, GA, light, p, cfg)
            dyA, dxA = nf.flow_field(EA, gA, tA, A, cfg)
            EB, gB, tB = nf.sensorimotor(U, A, GB, light, p, cfg)
            dyB, dxB = nf.flow_field(EB, gB, tB, A, cfg)
            dy = fA[None] * dyA + fB[None] * dyB
            dx = fA[None] * dxA + fB[None] * dxB
            return nf.reintegrate(A, Gf, dy, dx, cfg)

        _LIN_STEP = _lin
    jnp = E.jnp
    return _LIN_STEP(world.A, world.Gf, world.light, world.params, world.bank,
                     world.cfg, jnp.asarray(np.asarray(vA)),
                     jnp.asarray(np.asarray(vB)))


# --------------------------------------------------------------------------
# Spawning and per-step sampling
# --------------------------------------------------------------------------

def spawn_bodies(world, case):
    for body in case["bodies"]:
        genome = np.concatenate([np.asarray(body["genome"], dtype=float),
                                 [body["tag"]]])
        world.w.spawn(body["pos"][0], body["pos"][1], genome,
                     radius=P.SPAWN_RADIUS, peak=P.SPAWN_PEAK,
                     channel_mix=np.asarray(body["channel_mix"]),
                     noise=P.SPAWN_NOISE, seed=body["seed"])


def _sample(world, ts, vA, vB):
    A = world.A
    Gf = world.Gf
    Atot = A.sum(axis=0)
    tag = Gf[-1]
    cy, cx = M.circular_centroid(Atot)
    st = M.origin_stats(Atot, tag)
    mixed = M.mixed_frac(Atot, tag)
    inter = (M.inter_frac(Atot, Gf[:-1], vA, vB)
             if vA is not None and vB is not None else None)
    dye = M.dye_sums(A, tag)
    ts["t"].append(world.t)
    ts["mass"].append(round(float(Atot.sum()), 9))
    for c in range(A.shape[0]):
        ts[f"mass{c}"].append(round(float(A[c].sum()), 9))
    for c, d in enumerate(dye):
        ts[f"dye{c}"].append(round(d, 9))
    ts["dyeT"].append(round(M.dye_total(A, tag), 9))
    ts["mixed_frac"].append(round(mixed, 7))
    ts["inter_frac"].append(None if inter is None else round(inter, 7))
    ts["cy"].append(None if np.isnan(cy) else round(cy, 5))
    ts["cx"].append(None if np.isnan(cx) else round(cx, 5))
    for o in ("A", "B"):
        cent = st[f"cent{o}"]
        ts[f"c{o}y"].append(None if cent is None else round(cent[0], 5))
        ts[f"c{o}x"].append(None if cent is None else round(cent[1], 5))
        ts[f"rg{o}"].append(None if st[f"rg{o}"] is None else round(st[f"rg{o}"], 5))
    ts["sep"].append(None if st["sep"] is None else round(st["sep"], 5))
    return A, Gf, Atot, tag


def _empty_ts():
    keys = (["t", "mass"] + [f"mass{c}" for c in range(3)]
            + [f"dye{c}" for c in range(3)] + ["dyeT"]
            + ["mixed_frac", "inter_frac", "cy", "cx",
               "cAy", "cAx", "rgA", "cBy", "cBx", "rgB", "sep"])
    return {k: [] for k in keys}


def _loop(world, steps, stride, ts, frames, vA=None, vB=None, lin=None):
    """Advance `steps` steps, sampling the time series every step and frames
    on the stride (plus step 0 and the final step)."""
    want = set(range(0, steps + 1, stride))
    want.add(steps)
    for i in range(steps):
        if lin is not None:
            world.step(lin=(vA, vB))
        else:
            world.step()
        A, Gf, Atot, tag = _sample(world, ts, vA, vB)
        if (i + 1) in want:
            frames["t"].append(world.t)
            frames["Atot"].append(Atot.astype(np.float16))
            frames["tag"].append(tag.astype(np.float16))


def _checks(world, ts):
    A, Gf = world.A, world.Gf
    Atot = A.sum(axis=0)
    m0 = ts["mass"][0]
    checks = {
        "finite": bool(np.all(np.isfinite(A)) and np.all(np.isfinite(Gf))),
        "mass_drift": float(max(abs(m - m0) for m in ts["mass"]) / max(m0, 1e-30)),
        # total dye is the exact invariant of per-channel genome transport;
        # per-channel dye columns are recorded but only mass is enforced
        # per channel
        "dye_drift": float(max(abs(d - ts["dyeT"][0]) for d in ts["dyeT"])
                           / max(m0, 1e-30)),
        "tag_range_excess": float(M.tag_range_violation(Atot, Gf[-1])),
    }
    return checks


def _spawn_snapshot(world, case, t0):
    A, Gf = world.A, world.Gf
    ts = _empty_ts()
    frames = {"t": [], "Atot": [], "tag": []}
    vA = case.get("genomeA")
    vB = case.get("genomeB")
    if case["arm"].startswith(("pureA", "pureB")) or case["arm"].startswith(("pA", "pB")):
        vB = None if _same_vector(vA, vB) else vB
    ts["t"].append(t0)
    Atot = A.sum(axis=0)
    st = M.origin_stats(Atot, Gf[-1])
    M_filled = float(Atot.sum())
    ts["mass"].append(round(M_filled, 9))
    for c in range(A.shape[0]):
        ts[f"mass{c}"].append(round(float(A[c].sum()), 9))
        ts[f"dye{c}"].append(round(M.dye_sums(A, Gf[-1])[c], 9))
    ts["dyeT"].append(round(M.dye_total(A, Gf[-1]), 9))
    cy, cx = M.circular_centroid(Atot)
    ts["mixed_frac"].append(round(M.mixed_frac(Atot, Gf[-1]), 7))
    inter = M.inter_frac(Atot, Gf[:-1], vA, vB) if vA is not None and vB is not None else None
    ts["inter_frac"].append(None if inter is None else round(inter, 7))
    ts["cy"].append(None if np.isnan(cy) else round(cy, 5))
    ts["cx"].append(None if np.isnan(cx) else round(cx, 5))
    for o in ("A", "B"):
        cent = st[f"cent{o}"]
        ts[f"c{o}y"].append(None if cent is None else round(cent[0], 5))
        ts[f"c{o}x"].append(None if cent is None else round(cent[1], 5))
        ts[f"rg{o}"].append(None if st[f"rg{o}"] is None else round(st[f"rg{o}"], 5))
    ts["sep"].append(None if st["sep"] is None else round(st["sep"], 5))
    frames["t"].append(t0)
    frames["Atot"].append(Atot.astype(np.float16))
    frames["tag"].append(Gf[-1].astype(np.float16))
    return ts, frames


def _same_vector(a, b):
    return a is not None and b is not None and np.allclose(a, b, atol=1e-15)


def _frames_payload(frames):
    return {"t": list(frames["t"]), "count": len(frames["t"])}


def _base_payload(case, world, ts, frames, checks, t0, wall):
    return {
        "case_id": case["id"], "pair": case["pair"], "arm": case["arm"],
        "kind": case["kind"], "parent": case["parent"],
        "lamp": case["lamp"], "phase": case["phase"],
        "protocol": P.VERSION, "mode_horizons": {
            "steps": case["steps"], "stride": case["stride"]},
        "spawn": {
            "world_seed": P.world_seed(case["pair"]),
            "bodies": [{k: body[k] for k in ("pos", "genome", "tag", "slot",
                                             "channel_mix", "seed")}
                       for body in case["bodies"]],
            "spawn_radius": P.SPAWN_RADIUS, "spawn_peak": P.SPAWN_PEAK,
            "spawn_noise": P.SPAWN_NOISE,
        },
        "genomeA": case["genomeA"], "genomeB": case["genomeB"],
        "genomes_equal": _same_vector(case["genomeA"], case["genomeB"]),
        "ts": ts, "frames": _frames_payload(frames), "checks": checks,
        "digest_initial": case.get("_digest_initial"),
        "digest_final": case.get("_digest_final"),
        "wall_s": round(wall, 3),
        "host": {"python": platform.python_version()},
        "t_start": t0,
    }


def execute(case, out_root):
    """Run one case to completion and write its record. Returns the case id.

    Dispatch: base (spawn + dark phase), fork (load parent state, apply the
    arm's intervention, test phase), check (labelswap / determinism).
    """
    t0 = time.time()
    if case["kind"] == "check":
        return _execute_check(case, out_root, t0)
    world = make_world(case)
    if case["kind"] == "base":
        _execute_base(case, out_root, world, t0)
    else:
        _execute_fork(case, out_root, world, t0)
    return case["id"]


def _execute_base(case, out_root, world, t0):
    spawn_bodies(world, case)
    case["_digest_initial"] = M.digest_state(world.A, world.Gf)
    ts, frames = _spawn_snapshot(world, case, world.t)
    vA, vB = case["genomeA"], case["genomeB"]
    if _same_vector(vA, vB):
        vB = None
    _loop(world, case["steps"], case["stride"], ts, frames, vA, vB)
    case["_digest_final"] = M.digest_state(world.A, world.Gf)
    checks = _checks(world, ts)
    R.write_state(out_root, case["id"], world.A, world.Gf)
    payload = _base_payload(case, world, ts, frames, checks, t0,
                           time.time() - t0)
    R.write_frames(out_root, case["id"], frames["t"], frames["Atot"], frames["tag"])
    R.write_record(out_root, case["id"], payload)


def _execute_fork(case, out_root, world, t0):
    A, Gf = R.read_state(out_root, case["parent"])
    world.A, world.Gf = A, Gf
    parent = R.read_record(out_root, case["parent"])
    initial_digest = M.digest_state(world.A, world.Gf)
    fork_match = initial_digest == parent.get("digest_final")
    arm = case["arm"]
    if "unif" in arm:
        world.Gf = M.uniform_replace(world.Gf, world.A.sum(axis=0),
                                     n_func=world.cfg.genome_dim - 1)
    if case["lamp"] is not None:
        ly, lx = P.LAMPS[int(case["lamp"])]
        world.set_lamp(ly, lx, P.LAMP_SIGMA, P.LAMP_AMP)
    else:
        world.clear_lamp()
    lin = (case["genomeA"], case["genomeB"]) if ".lin." in f".{arm}." else None
    if lin is not None and _same_vector(lin[0], lin[1]):
        lin = None
    ts, frames = _spawn_snapshot(world, case, world.t)
    vA, vB = case["genomeA"], case["genomeB"]
    if _same_vector(vA, vB):
        vB = None
    _loop(world, case["steps"], case["stride"], ts, frames, vA, vB, lin=lin)
    case["_digest_initial"] = initial_digest
    case["_digest_final"] = M.digest_state(world.A, world.Gf)
    checks = _checks(world, ts)
    payload = _base_payload(case, world, ts, frames, checks, t0,
                            time.time() - t0)
    payload.update({
        "fork_of": case["parent"],
        "parent_digest_final": parent.get("digest_final"),
        "fork_match": fork_match,
        "uniform_replaced": "unif" in arm,
        "lin_blend": lin is not None,
        "digest_initial": initial_digest,
    })
    R.write_frames(out_root, case["id"], frames["t"], frames["Atot"], frames["tag"])
    R.write_record(out_root, case["id"], payload)


def _execute_check(case, out_root, t0):
    world = make_world(case)
    spawn_bodies(world, case)
    ts, frames = _spawn_snapshot(world, case, world.t)
    vA, vB = case["genomeA"], case["genomeB"]
    _loop(world, case["steps"], case["stride"], ts, frames, vA, vB)
    parent_A, parent_Gf = R.read_state(out_root, case["parent"])
    A, Gf = world.A, world.Gf
    payload = _base_payload(case, world, ts, frames, _checks(world, ts),
                            t0, time.time() - t0)
    payload.update({
        "fork_of": case["parent"],
        "check": case["arm"],
        "digest_final": M.digest_state(A, Gf),
        "digest_initial": case.get("_digest_initial"),
        "parent_digest_final": R.read_record(out_root, case["parent"]).get("digest_final"),
        "a_max_diff": float(np.max(np.abs(A - parent_A))),
        "gfunc_max_diff": float(np.max(np.abs(Gf[:-1] - parent_Gf[:-1]))),
        "tag_antisymmetry": float(np.max(np.abs(Gf[-1] + parent_Gf[-1]))),
        "digest_equal": bool(M.digest_state(A, Gf) == M.digest_state(parent_A, parent_Gf)),
    })
    if case["arm"] == "determinism":
        payload["digest_equal"] = bool(
            payload["digest_final"] == payload["parent_digest_final"])
    R.write_frames(out_root, case["id"], frames["t"], frames["Atot"], frames["tag"])
    R.write_record(out_root, case["id"], payload)
    return case["id"]
