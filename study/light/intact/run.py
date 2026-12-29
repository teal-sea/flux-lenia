"""Guest runner. JAX is loaded only inside CPU-pinned workers."""
from __future__ import annotations

import os

for _v in ('OPENBLAS_NUM_THREADS', 'OMP_NUM_THREADS', 'MKL_NUM_THREADS', 'NUMEXPR_NUM_THREADS'):
    os.environ[_v] = '1'
os.environ.setdefault('XLA_FLAGS', '--xla_cpu_multi_thread_eigen=false intra_op_parallelism_threads=1')
os.environ['JAX_ENABLE_X64'] = '1'
os.environ['JAX_PLATFORMS'] = 'cpu'

import argparse
import multiprocessing
import sys
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from functools import lru_cache, partial
from pathlib import Path

import numpy as np

from study.light.intact import common as C


def advance_split(nf, xp, a, light, sighted_gain, blind_gain, fractional, g, p, bank, cfg,
                  *, cond=None):
    """One v/mass lane per immutable type; both read identical total A and U."""
    total = a[0] + a[1]
    u = nf.perceive(total, *bank)
    effective = C.effective_inputs(xp, a, light, sighted_gain, blind_gain, fractional)

    def velocity(lamp):
        e, gain, theta = nf.sensorimotor(u, total, g, lamp, p, cfg)
        return nf.flow_field(e, gain, theta, total, cfg, g)

    vs = velocity(effective[0])
    vb = (velocity(effective[1]) if cond is None else cond(
        sighted_gain == blind_gain, lambda: vs, lambda: velocity(effective[1])))
    # Separate calls deliberately: the transport cannot move mass between lanes.
    out = xp.stack((nf.reintegrate(a[0], g, *vs, cfg)[0],
                    nf.reintegrate(a[1], g, *vb, cfg)[0]))
    return out, effective, vs, vb


@lru_cache(maxsize=1)
def worker_engine():
    import jax
    import jax.numpy as jnp
    from engine import neural_field as nf

    if (jax.__version__ != C.F.VERSIONS['jax'] or np.__version__ != C.F.VERSIONS['numpy'] or
            jax.default_backend() != 'cpu' or not jax.config.x64_enabled):
        raise RuntimeError(f'expected pinned x64 CPU: {C.F.VERSIONS}')
    return jax, jnp, nf


def init_worker(counter):
    cpus = sorted(os.sched_getaffinity(0))
    with counter.get_lock():
        idx = counter.value
        counter.value += 1
    os.sched_setaffinity(0, {cpus[idx % len(cpus)]})
    worker_engine()


def species_data(species):
    jax, jnp, nf = worker_engine()
    d = C.read_json(C.ROOT / C.GENOMES[species])
    cfg = nf.Config(**d['config'])
    if (cfg.size != C.SIZE or cfg.channels != C.CHANNELS or cfg.advect_genome or
            cfg.food_sense != 0. or cfg.repulsion_kappa != 0. or not 0 < cfg.max_step < 1):
        raise ValueError(f'unsupported native config: {species}')
    spec = nf.KernelSpec(**d['kernels'])
    params = nf.params_from_json(d['params'])
    return d, cfg, spec, params


@lru_cache(maxsize=None)
def compiled(cfg):
    jax, jnp, nf = worker_engine()

    @partial(jax.jit, static_argnames=('steps', 'split'))
    def segment(a, lamp, route, g, p, bank, steps, split):
        def body(state, _):
            if split:
                state = advance_split(nf, jnp, state, lamp, *route, g, p, bank, cfg,
                                      cond=jax.lax.cond)[0]
            else:
                state = nf.step(state, g, lamp, p, bank, cfg)[0]
            return state, (state.sum(axis=(-2, -1)), state.min())

        last, (masses, mins) = jax.lax.scan(body, a, None, length=steps)
        return last, masses.min(axis=0), masses.max(axis=0), mins.min()

    @jax.jit
    def identity(a, lamp, route, expected, g, p, bank):
        total = a[0] + a[1]
        got, effective, vs, vb = advance_split(nf, jnp, a, lamp, *route, g, p, bank, cfg,
                                                cond=jax.lax.cond)
        ref, _, dy, dx = nf.step(total, g, expected[1], p, bank, cfg)
        ref_blind = nf.reintegrate(a[1], g, dy, dx, cfg)[0]
        sy, sx = jax.lax.cond(route[0] == route[1], lambda: (dy, dx),
                              lambda: nf.step(total, g, expected[0], p, bank, cfg)[2:])
        ref_sight = nf.reintegrate(a[0], g, sy, sx, cfg)[0]

        def error(got_mass, ref_mass, vy, vx, ref_y, ref_x):
            return jnp.max(jnp.stack((jnp.max(jnp.abs(got_mass - ref_mass)),
                                      jnp.max(jnp.abs(vy - ref_y)), jnp.max(jnp.abs(vx - ref_x)))))

        return (jnp.max(jnp.abs(effective - expected)),
                error(got[1], ref_blind, *vb, dy, dx),
                error(got[0], ref_sight, *vs, sy, sx),
                jnp.max(jnp.abs(got[0] + got[1] - ref)),
                jnp.max(jnp.where(a[0] > 0., jnp.hypot(vs[0] - vb[0], vs[1] - vb[1]), 0.)))

    return segment, identity


def save_start(out, start, a):
    C.write_npz(out / 'starts' / f'{start}.npz', a=a)


def record(out, rid, info, mode, a, advance, identity=None):
    """Record the real schema; `advance` is the simulation I/O seam for fixtures."""
    m = C.MODES[mode]
    sample_times = range(0, m['steps'] + 1, m['every'])
    samples, frames, identities = [], [], []
    a0 = np.asarray(a)
    digest = C.H.array_digest(a0)
    lo = hi = C.channel_mass(a0)
    minimum = float(a0.min())
    for t in sample_times:
        if t:
            a, low, high, floor = advance(a)
            lo = np.minimum(lo, np.asarray(low))
            hi = np.maximum(hi, np.asarray(high))
            minimum = float(np.minimum(minimum, float(floor)))
        arr = np.asarray(a)
        if arr.dtype != np.float64 or not np.isfinite(arr).all() or not np.isfinite(minimum):
            raise ValueError(f'non-finite or non-x64 material: {rid} t={t}')
        samples.append(C.sample(arr, t))
        if t in m['frames']:
            frames.append(C.encode_frame(arr))
        if identity is not None and t in (0, m['steps'] // 2, m['steps']):
            identities.append(dict(t=t, **identity(a)))
    initial_mass = C.channel_mass(a0)
    if (minimum < 0. or np.any(initial_mass <= 0.) or
            not np.isfinite(np.stack((lo, hi))).all() or
            np.any(np.abs(np.stack((lo, hi)) - initial_mass) > C.MASS_RTOL * initial_mass)):
        raise ValueError(f'nonconserving trajectory: {rid}')
    lamp = C.offered(info.get('lamp'))
    fields = C.effective_inputs(np, a0, lamp, *C.route(info)) if identity is not None else lamp[None]
    sha = C.write_npz(out / 'frames' / f'{rid}.npz', grids=np.stack(frames), steps=np.array(m['frames']))
    C.write_json(out / 'records' / f'{rid}.json', dict(
        id=rid, mode=mode, **info, initial_sha256=digest, frame_sha256=sha,
        lamp_sha256=C.H.array_digest(lamp), effective_initial_sha256=C.H.array_digest(fields),
        mass_lo=lo.tolist(), mass_hi=hi.tolist(), min_mass=minimum, identity=identities,
        timeseries=samples))
    return samples


def screen_species(species, mode, outdir):
    _, jnp, nf = worker_engine()
    d, cfg, spec, params = species_data(species)
    segment, _ = compiled(cfg)
    m = C.MODES[mode]
    out = Path(outdir)
    verdicts, starts = {}, {}
    lamp = jnp.zeros((C.SIZE, C.SIZE))
    route = (0., 0., False)
    for seed in m['seeds']:
        t0 = time.monotonic()
        world = nf.World(cfg, spec, params, seed=seed)
        world.spawn(C.SIZE // 2, C.SIZE // 2, np.zeros(cfg.genome_dim),
                    radius=d['spawn_radius'], peak=d['spawn_peak'], seed=seed)
        g, p, bank = world.Gf, world.params, world.bank
        a, lo, hi, minimum = segment(world.A, lamp, route, g, p, bank, m['settle'], False)
        cm = C.channel_mass(np.asarray(world.A))
        if (min(float(minimum), 0.) < 0. or not np.isfinite(np.asarray(a)).all() or
                np.max(np.abs(np.stack((lo, hi)) - cm) / cm) > C.MASS_RTOL):
            raise ValueError(f'invalid settle: {species} {seed}')
        rid = C.key(species, seed)
        starts[seed] = np.asarray(a)
        samples = record(out, rid, dict(species=species, seed=seed, stage='screen'), mode, a,
                         lambda state: segment(state, lamp, route, g, p, bank, m['every'], False))
        verdicts[rid] = not C.body_report(samples, False)
        print(f'stage=screen id={rid} pass_body={verdicts[rid]} seconds={time.monotonic()-t0:.1f}', flush=True)
    return verdicts, starts if mode == 'smoke' or all(verdicts.values()) else {}


def assay_start(species, seed, mode, outdir):
    _, jnp, nf = worker_engine()
    _, cfg, spec, params = species_data(species)
    g = jnp.zeros((cfg.genome_dim, C.SIZE, C.SIZE))
    p, bank = nf.params_to_jax(params), nf.build_bank(spec, cfg)
    segment, check = compiled(cfg)
    out, start = Path(outdir), C.key(species, seed)
    with np.load(out / 'starts' / f'{start}.npz', allow_pickle=False) as z:
        a0 = z['a']
    split = {layout: jnp.asarray(C.split_start(a0, layout, seed)) for layout in C.LAYOUTS}
    for spec in C.assay_roster():
        t0 = time.monotonic()
        rid = C.assay_key(start, spec)
        offered = C.offered(spec['lamp'])
        lamp, route = jnp.asarray(offered), C.route(spec)

        def identity(a):
            expected = C.reference_inputs(np.asarray(a), offered, spec['arm'])
            signal, blind, sight, total, contrast = map(float, check(a, lamp, route, expected, g, p, bank))
            if spec['arm'] == 'immutable':
                return dict(input_error=signal, blind_dark_next=blind, sighted_full_next=sight,
                            optical_velocity_delta=contrast)
            return dict(input_error=signal, common_native_next=max(blind, sight, total))

        record(out, rid, dict(species=species, seed=seed, stage='assay', **spec), mode,
               split[spec['layout']], lambda a: segment(a, lamp, route, g, p, bank,
                                                        C.MODES[mode]['every'], True), identity)
        print(f'stage=assay id={rid} seconds={time.monotonic()-t0:.1f}', flush=True)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--mode', choices=tuple(C.MODES), required=True)
    ap.add_argument('--out', type=Path, required=True)
    ap.add_argument('--workers', type=int, default=6)
    args = ap.parse_args(argv)
    if not 1 <= args.workers <= 6:
        ap.error('workers must be in [1,6]')
    if 'jax' in sys.modules:
        raise RuntimeError('JAX must not be loaded in the parent')
    mode, out = args.mode, args.out.resolve()
    C.prepare(out, mode)
    ctx = multiprocessing.get_context('spawn')
    counter = ctx.Value('i', 0)
    t0 = time.monotonic()
    with ProcessPoolExecutor(max_workers=min(args.workers, len(os.sched_getaffinity(0))),
                             mp_context=ctx, initializer=init_worker, initargs=(counter,)) as pool:
        verdicts, passing = {}, {}
        for f in as_completed([pool.submit(screen_species, s, mode, out)
                               for s in dict.fromkeys(s for s, _ in C.screen_roster(mode))]):
            v, starts = f.result()
            verdicts.update(v)
            if starts:
                species = next(iter(v)).split('__')[0]
                passing[species] = starts
        selected = C.select_hosts(mode, verdicts)
        print(f'stage=admission qualified_for_assay={selected} mode={mode}', flush=True)
        future = []
        for species, seed in C.admitted(mode, selected):
            save_start(out, C.key(species, seed), passing[species][seed])
            future.append(pool.submit(assay_start, species, seed, mode, out))
        for f in as_completed(future):
            f.result()
    C.finish(out, mode, selected)
    print(f'stage=complete mode={mode} seconds={time.monotonic()-t0:.1f}', flush=True)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
