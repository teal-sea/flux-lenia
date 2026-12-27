"""One gated OSCILLIS shared reading batch. Usage: python -B -m common.batch OUT.

Offline preparation only. Study worlds run solely after explicit approval, a valid
deadline, the single full A100 (40GB or 80GB) device check, the pinned input check,
the probe gate, the timing gate and the archived start check. They start from the
published archive, never from a seed. Scoring is left to independent readers.

Arms, in this order, each a separate five-wide batch begun anew from the same start:
live (the current map-wide mean of each extracted food channel, refreshed every step),
individual (each world's pinned vector from common/inputs.json, supplied unchanged from
the first update through the last), shared (one pooled vector, the exact rational mean of
the five individual vectors rounded once, broadcast to every world and step) and repeat
(the shared condition executed again with the same kernels, width, order and inputs).
Held vectors are broadcast to every cell before W1f. Real food changes in all arms. No
new live result ever reaches a held arm. Repeat agreement is recorded, never required.
"""
from __future__ import annotations

import hashlib
import io
import json
import os
import re
import sys
import time
from dataclasses import replace
from fractions import Fraction
from functools import partial
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace

import jax
import jax.numpy as jnp
import numpy as np

from engine import neural_field as nf
from engine import nutrient as nu
from reversal import batch as rb, run


STUDY = (61, 62, 63, 64, 65)
ARMS = ("live", "individual", "shared", "repeat")
GAINS = (10.0, 10.0, 10.0, 10.0)
THRESHOLDS = (0.3, 0.3, 0.3, 0.3)
MEANS = (True, False, False, False)  # Live: current spatial mean of each extracted feature.
HELD = (False, True, True, True)  # Individual, shared, repeat: held vectors for the full run.
SIGNALS = ("initial", "live_end", "individual_start", "individual_end", "shared_start",
           "shared_end", "repeat_start", "repeat_end")
CHUNKS = 300
SAMPLE = 1_000
KEYS = ("share", "hybrid", "body", "food", "cover", "food_cv")
BODY_MIN = 0.05
MAX_WINDOW = 1_440
MARGIN, SLACK = 1.08, 20.0
ENDPOINT_TOL = 1e-12
# Exactly one physical full A100, 40GB or 80GB, SXM4 or PCIe. No MIG slice or suffix.
A100 = re.compile(r"NVIDIA A100-(?:SXM4|[Pp][Cc][Ii][Ee])-(?:40|80)GB")
ROOT = Path(__file__).resolve().parents[1]
STARTS = Path(__file__).resolve().with_name("starts.json")
ARCHIVE = "density/results/modal-61-65/records"
# The frozen inputs: individual copied from the late study's pinned vectors, shared their
# exact rational mean rounded once. Literal digest from docs/OSCILLIS-COMMON.md.
INPUTS = "common/inputs.json"
INPUTS_SHA256 = "65f836682e816ab4870f9c94b00503275ca689f7820a0eab4bae70070bad279d"
INPUT_KEYS = ("individual", "shared")
FEATURES = 32
CONFIG_PROBE = rb.PROBES[0]  # Non-state inputs for the study come from probe 902.
HEX = re.compile(r"[0-9a-f]{64}")

_PRODUCTION = object()  # Only main() holds this after every gate passes.


# ---------------------------------------------------------------------------
# Held readings: engine primitives, with the food input supplied explicitly.
# Kernels identical to the late study.
# ---------------------------------------------------------------------------

def _signal(F, p, bank, cfg):
    """One world's unweighted map-wide mean of each extracted food feature (rings and
    bells first), in feature order. The same operations as the live mean arm."""
    return jnp.mean(nf.food_features(F, p, bank, cfg), axis=(-2, -1))


def _held_transport(A, Gf, signal, light, p, bank, cfg):
    """engine.nutrient.transport with the food features replaced by a given vector,
    broadcast to every cell. Current food is not read by the controller."""
    if cfg.food_sense == 0.0 or cfg.food_spatial_mean:
        raise ValueError("held reading needs food sensing without the live mean flag")
    khat, ksrc = bank
    U = nf.perceive(A, khat, ksrc)
    Ff = jnp.broadcast_to(signal[:, None, None], (signal.shape[0], *A.shape[-2:]))
    E, gain, theta = nf.sensorimotor(U, A, Gf, light, p, cfg, Ff)
    dy, dx = nf.flow_field(E, gain, theta, A, cfg, Gf)
    return nf.reintegrate(A, Gf, dy, dx, cfg)


def _held_step(A, Gf, F, signal, light, p, bank, cfg, food):
    """engine.nutrient._step_core with the held reading. Real food still changes."""
    A, Gf = _held_transport(A, Gf, signal, light, p, bank, cfg)
    eaten = decayed = jnp.zeros(())
    if food.enabled:
        A, F, eaten, decayed = nu.react_stats(A, F, food)
        F = nu.diffuse(F, food.diffusion)
    return A, Gf, F, eaten, decayed


@partial(jax.jit, static_argnums=(7, 8, 9))
def _brollout_held(A, G, F, S, light, p, bank, cfg, food, n_steps):
    """scripts.gpu_batch.brollout_logged with one held vector per world."""
    def one(a, g, f, s):
        def body(carry, _):
            a_, g_, f_, e, d = carry
            a_, g_, f_, de, dd = _held_step(a_, g_, f_, s, light, p, bank, cfg, food)
            return (a_, g_, f_, e + de, d + dd), None

        z = jnp.zeros(())
        out, _ = jax.lax.scan(body, (a, g, f, z, z), None, length=n_steps)
        return out

    return jax.vmap(one)(A, G, F, S)


@partial(jax.jit, static_argnums=(3,))
def _bsignal(F, p, bank, cfg):
    return jax.vmap(lambda f: _signal(f, p, bank, cfg))(F)


def _signals(r, F):
    """Per-world reading vectors of a batched food field, on the device."""
    return _bsignal(F, r.p, r.w.bank, r.cfg)


def _advance_plain(ar, state, steps):
    return rb._advance(ar, state, ar.cfg, steps)


def _advance_held(ar, state, signal, steps):
    return _brollout_held(*state, signal, ar.w.light, ar.p, ar.w.bank, ar.cfg, ar.food,
                          steps)[:3]


def _step(ar, state, held, steps):
    """The production chunk for every arm, probe and timing run. The arm name never
    reaches a kernel: shared and repeat make identical calls."""
    if (held is not None) != ar.held:
        raise ValueError("held reading supplied to the wrong arm")
    if held is None:
        return _advance_plain(ar, state, steps)
    return _advance_held(ar, state, held, steps)


# ---------------------------------------------------------------------------
# Measurements and records, as in the late study
# ---------------------------------------------------------------------------

def _measures(state):
    """reversal.run._measure plus cover and food_cv, rejecting negative body or resource."""
    if (np.asarray(state[0]) < 0).any():
        raise ValueError("negative body channel")
    row, mass, _ = run._measure(state)
    F = np.asarray(state[2])
    if (F < 0).any():
        raise ValueError("negative resource")
    mean = float(F.mean())
    food_cv = 0.0 if not F.any() else float(F.std() / mean)
    row = {k: float(v) for k, v in row.items()}
    row.update(cover=float(np.mean(mass >= BODY_MIN)), food_cv=food_cv)
    if (not np.isfinite(list(row.values())).all() or row["body"] <= 0
            or not 0.0 <= row["share"] <= 1.0 or not 0.0 <= row["hybrid"] <= 1.0):
        raise ValueError("invalid measures")
    return row


def _arms(r):
    """Independent run copies per arm. Shared r, r.cfg and r.food stay untouched."""
    out = []
    for name, gain, theta, mean, held in zip(ARMS, GAINS, THRESHOLDS, MEANS, HELD,
                                             strict=True):
        arm = SimpleNamespace(**vars(r))
        arm.cfg = replace(r.cfg, food_sense=gain, food_spatial_mean=mean)
        arm.food = replace(r.food, threshold=theta)
        arm.held = held
        arm.name = name
        out.append(arm)
    return out


def _check_fixed(r):
    """The registered food and sensing inputs, before any arm is derived."""
    f = r.food
    if (not f.enabled or f.diffusion != 0.1 or f.decay != 0.0005 or f.uptake != 0.05
            or f.threshold != 0.3 or r.cfg.food_sense != 10.0
            or r.cfg.food_spatial_mean is not False):
        raise ValueError("unexpected base food or sensing configuration")


def _check_deadline(deadline):
    if deadline is not None and time.time() >= deadline:
        raise RuntimeError("deadline expired")


class _Record:
    """One world's samples, four arm endpoints and the shared initial state."""

    def __init__(self, root, seed, chunks, sample):
        self.folder = root / str(seed)
        self.folder.mkdir()
        self.times = np.arange(chunks + 1, dtype=np.int64) * sample
        self.series = {k: np.full((len(ARMS), chunks + 1), np.nan, dtype=np.float64)
                       for k in KEYS}
        self.meta = dict(seed=seed, species=run.SPECIES, genome_sha256=run.GENOME_SHA256,
                         steps=chunks * sample, arms=list(ARMS), gains=[10] * len(ARMS),
                         thresholds=[0.3] * len(ARMS), sha256={}, start_sha256=[],
                         max_drift=0.0)
        self.total0 = None

    def record(self, world, index, arm):
        row = _measures(world)
        total = row["body"] + row["food"]
        if self.total0 is None:
            if index != 0:
                raise ValueError("first sample must be the initial state")
            self.total0 = total
        if self.total0 <= 0:
            raise ValueError("nonpositive initial total")
        drift = abs(total - self.total0) / self.total0
        if not np.isfinite(drift) or drift > 1e-12:
            raise ValueError(f"mass drift for seed {self.meta['seed']} at {self.times[index]}")
        self.meta["max_drift"] = max(self.meta["max_drift"], drift)
        for key in KEYS:
            if np.isfinite(self.series[key][arm, index]).any() and index:
                raise ValueError("duplicated sample")
            self.series[key][arm, index] = row[key]
        partial_ = self.folder / "series.tmp.npz"
        np.savez(partial_, t=self.times, **self.series)
        partial_.replace(self.folder / "series.npz")

    def initial(self, world):
        digest = run._save(self.folder / "initial.npz", world)
        run._load(self.folder / "initial.npz", digest)
        self.meta["sha256"]["initial"] = digest

    def start(self, world):
        digest = run._digest(run._arrays(world))
        if digest != self.meta["sha256"]["initial"]:
            raise ValueError(f"start differs from initial for seed {self.meta['seed']}")
        self.meta["start_sha256"].append(digest)

    def end(self, world, arm):
        name = ARMS[arm]
        path = self.folder / f"{name}.npz"
        digest = run._save(path, world)
        state, _ = run._load(path, digest)
        self.meta["sha256"][name] = digest
        row = _measures(state)  # Independent recomputation from the saved file.
        for key in KEYS:
            if abs(row[key] - self.series[key][arm, -1]) > ENDPOINT_TOL:
                raise ValueError(f"endpoint {key} mismatch for seed {self.meta['seed']}")
        return state

    def finish(self):
        """Completeness only. Shared and repeat may agree or differ; both are kept."""
        if not all(np.isfinite(a).all() for a in self.series.values()):
            raise ValueError("incomplete series")
        if (list(self.meta["sha256"]) != ["initial", *ARMS]
                or len(self.meta["start_sha256"]) != len(ARMS)
                or set(self.meta["start_sha256"]) != {self.meta["sha256"]["initial"]}):
            raise ValueError("incomplete or duplicated records")
        expected = {f"{n}.npz" for n in ("initial", *ARMS)} | {"series.npz"}
        if {p.name for p in self.folder.iterdir()} != expected:
            raise ValueError("unexpected record files")
        (self.folder / "meta.json").write_text(json.dumps(self.meta, allow_nan=False) + "\n")


# ---------------------------------------------------------------------------
# Archived starts, as in the late study
# ---------------------------------------------------------------------------

def _pins():
    """common/starts.json: per decimal study seed, the file and state SHA256."""
    pins = json.loads(STARTS.read_text())
    if (not isinstance(pins, dict) or list(pins) != [str(s) for s in STUDY]
            or not all(isinstance(v, dict) and set(v) == {"file", "state"}
                       and all(isinstance(x, str) and HEX.fullmatch(x) for x in v.values())
                       for v in pins.values())):
        raise ValueError("invalid archived start pins")
    return pins


def _load_archived(root):
    """The five published initial states, checked on disk and after a device round trip.

    root is the resolved repository root. Returns the batched device state and the state
    digests read back from the device, keyed by decimal seed. Nothing is evolved here.
    """
    pins = _pins()
    states = []
    for seed in STUDY:
        pin = pins[str(seed)]
        path = Path(root) / ARCHIVE / str(seed) / "initial.npz"
        try:
            raw = path.read_bytes()
        except OSError as exc:
            raise ValueError(f"archived start missing for seed {seed}") from exc
        if hashlib.sha256(raw).hexdigest() != pin["file"]:
            raise ValueError(f"archived file hash mismatch for seed {seed}")
        # Parse the very bytes that were hashed.
        with np.load(io.BytesIO(raw), allow_pickle=False) as data:
            if set(data.files) != run.SHAPES.keys():
                raise ValueError(f"unexpected fields in archived start {seed}")
            state = run._arrays(data[key] for key in run.SHAPES)  # float64, shape, finite
        if run._digest(state) != pin["state"]:
            raise ValueError(f"archived state hash mismatch for seed {seed}")
        states.append(state)
    batched = rb._stack(states)
    device = jax.devices()[0]
    for x, shape in zip(batched, run.SHAPES.values(), strict=True):
        if (not isinstance(x, jax.Array) or x.dtype != jnp.float64
                or x.shape != (len(STUDY), *shape) or x.devices() != {device}):
            raise ValueError("archived starts not on the device as float64")
    archive = {}
    for seed, world in zip(STUDY, rb._worlds(batched), strict=True):
        digest = run._digest(run._arrays(world))
        if digest != pins[str(seed)]["state"]:
            raise ValueError(f"archived start changed in device transfer for seed {seed}")
        archive[str(seed)] = digest
    return batched, archive


def _verify_start(start):
    """The production start, once more, against the frozen state pins."""
    pins = _pins()
    worlds = list(rb._worlds(start))
    if len(worlds) != len(STUDY):
        raise ValueError("archived start width differs")
    for seed, world in zip(STUDY, worlds, strict=True):
        if run._digest(run._arrays(world)) != pins[str(seed)]["state"]:
            raise ValueError(f"start differs from the archive for seed {seed}")


# ---------------------------------------------------------------------------
# Pinned inputs: individual vectors and their exact pooled mean
# ---------------------------------------------------------------------------

def _reject(value):
    raise ValueError(f"common inputs contain the non-float value {value}")


def _unique(pairs):
    keys = [k for k, _ in pairs]
    if len(set(keys)) != len(keys):
        raise ValueError("common inputs contain duplicate keys")
    return dict(pairs)


def _floats(row, what):
    if (not isinstance(row, list) or len(row) != FEATURES
            or not all(type(x) is float for x in row) or not np.isfinite(row).all()):
        raise ValueError(f"common inputs for {what} are not {FEATURES} finite floats")
    return row


def _exact_mean(rows):
    """Per channel: the equal-weight mean of the stored binary64 values as an exact
    rational, rounded once to the nearest binary64, ties to even. Rows are worlds."""
    rows = np.asarray(rows, dtype=np.float64)
    if rows.ndim != 2 or rows.shape[0] < 1 or not np.isfinite(rows).all():
        raise ValueError("exact mean needs finite rows")
    out = []
    for col in rows.T:
        q = sum((Fraction(float(x)) for x in col), Fraction(0)) / len(col)
        out.append(q.numerator / q.denominator)  # Correctly rounded integer division.
    return np.array(out, dtype=np.float64)


def _read_inputs(root):
    """common/inputs.json on disk: literal digest, exact structure and the exact pooled
    mean, as host float64 arrays (individual, shared), each (5, 32) in study order. The
    shared row is broadcast to every world. Nothing is normalized or selected."""
    try:
        raw = (Path(root) / INPUTS).read_bytes()
    except OSError as exc:
        raise ValueError("common inputs missing") from exc
    if hashlib.sha256(raw).hexdigest() != INPUTS_SHA256:
        raise ValueError("common inputs digest differs from the frozen protocol")
    # Parse the very bytes that were hashed. Python floats decode JSON numbers as binary64.
    try:
        data = json.loads(raw, object_pairs_hook=_unique, parse_constant=_reject,
                          parse_int=_reject)
    except (TypeError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError("common inputs are not valid JSON") from exc
    if not isinstance(data, dict) or list(data) != list(INPUT_KEYS):
        raise ValueError("common inputs must hold individual then shared")
    worlds = data["individual"]
    if not isinstance(worlds, dict) or list(worlds) != [str(s) for s in STUDY]:
        raise ValueError("common inputs must list the study worlds in order")
    individual = np.array([_floats(worlds[str(s)], f"seed {s}") for s in STUDY],
                          dtype=np.float64)
    row = np.array(_floats(data["shared"], "shared"), dtype=np.float64)
    if row.tobytes() != _exact_mean(individual).tobytes():
        raise ValueError("common inputs shared vector is not the exact mean of individual")
    shared = np.broadcast_to(row, individual.shape).copy()
    for x in (individual, shared):
        x.setflags(write=False)
    return individual, shared


def _same_bits(x, host):
    return (isinstance(x, jax.Array) and x.dtype == jnp.float64 and x.shape == host.shape
            and np.asarray(x).tobytes() == host.tobytes())


def _load_inputs(root):
    """The pinned individual and shared vectors, checked on disk and after a bit-exact
    device round trip. Returns (individual, shared), float64 device arrays (5, 32). Row i
    belongs to STUDY[i] and, in the probes, to PROBES[i]; every shared row is the same
    pooled vector. Nothing is evolved here."""
    hosts = _read_inputs(root)
    device = jax.devices()[0]
    loaded = []
    for name, host in zip(INPUT_KEYS, hosts, strict=True):
        x = jax.device_put(host)
        if not _same_bits(x, host) or x.devices() != {device}:
            raise ValueError(f"common inputs ({name}) changed in device transfer")
        loaded.append(x)
    return tuple(loaded)


def _verify_inputs(individual, shared):
    """The production inputs, once more, against a fresh read of the pinned file."""
    device = {jax.devices()[0]}
    for name, x, host in zip(INPUT_KEYS, (individual, shared), _read_inputs(ROOT),
                             strict=True):
        if not _same_bits(x, host) or getattr(x, "devices", lambda: None)() != device:
            raise ValueError(f"common inputs ({name}) differ from the pinned file on the "
                             "device")


# ---------------------------------------------------------------------------
# Trials
# ---------------------------------------------------------------------------

def _vector(x):
    out = [float(v) for v in np.asarray(x, dtype=np.float64).reshape(-1)]
    if not out or not np.isfinite(out).all():
        raise ValueError("nonfinite food reading")
    return out


def _host(x):
    """A private host copy of a held vector, bit for bit."""
    return np.array(x, dtype=np.float64, copy=True)


def _held_inputs(individual, shared, n):
    """Host copies of both held inputs: one finite vector of the registered width per
    world, and a single shared vector broadcast to every world."""
    if individual is None or shared is None:
        raise ValueError("individual and shared inputs are required")
    hosts = []
    for name, x in zip(INPUT_KEYS, (individual, shared), strict=True):
        h = _host(x)
        if (h.ndim != 2 or h.shape != (n, FEATURES) or not np.isfinite(h).all()):
            raise ValueError(f"{name} inputs need one finite {FEATURES}-wide vector per "
                             "world")
        hosts.append(h)
    ind, sh = hosts
    if ind.shape != sh.shape:
        raise ValueError("individual and shared inputs differ in width")
    if any(row.tobytes() != sh[0].tobytes() for row in sh):
        raise ValueError("shared inputs must be one vector broadcast to every world")
    return ind, sh


def _trials(seeds, out, *, backend, individual, shared, chunks=None, sample=None,
            deadline=None, start=None, _token=None):
    """Four separately executed arms from one exact initial state per world.

    individual holds one vector per world, by position; shared holds one pooled vector
    repeated for every world. Tiny non-study probes may call this directly. Study seeds
    require the private production token, the GPU backend, a deadline, the archived
    start and the pinned device inputs, held only by main(). The study state is never
    built from a seed: probe 902 supplies the non-state inputs only. The repeat arm runs
    the shared condition again from the start; its agreement is not checked here.
    """
    chunks = CHUNKS if chunks is None else chunks
    sample = SAMPLE if sample is None else sample
    seeds = tuple(seeds)
    if (not seeds or len(set(seeds)) != len(seeds) or chunks < 1 or sample <= 0
            or not all(type(s) is int for s in seeds)):
        raise ValueError("invalid batch or sample schedule")
    study = bool(set(seeds) & set(STUDY))
    if study:
        if (_token is not _PRODUCTION or backend != "gpu" or deadline is None
                or seeds != STUDY or (chunks, sample) != (CHUNKS, SAMPLE) or start is None):
            raise PermissionError("study seeds require the gated production run")
    elif start is not None:
        raise ValueError("archived starts are only for the study")
    pinned_ind, pinned_sh = _held_inputs(individual, shared, len(seeds))
    _check_deadline(deadline)
    if study:
        _verify_inputs(individual, shared)
        _verify_start(start)
    out.mkdir(parents=True, exist_ok=False)
    started = time.monotonic()
    if study:
        r, _ = rb._build((CONFIG_PROBE,), backend=backend)
        initial = start
    else:
        r, initial = rb._build(seeds, backend=backend)
    _check_fixed(r)
    fixed = run._fixed(r)
    arms = _arms(r)
    records = [_Record(out, seed, chunks, sample) for seed in seeds]
    for rec, world in zip(records, rb._worlds(initial), strict=True):
        rec.initial(world)
        rec.record(world, 0, slice(None))
    # The extracted reading of the step-zero food, recorded only. No arm receives it.
    first = _host(_signals(r, initial[2]))
    if first.shape[0] != len(seeds):
        raise ValueError("one reading per world is required")
    if pinned_ind.shape != first.shape:
        raise ValueError("held inputs must match the reading width of every world")
    signals = {str(s): dict(initial=_vector(v)) for s, v in zip(seeds, first, strict=True)}
    inputs = {"live": None, "individual": individual, "shared": shared, "repeat": shared}
    expected = {"individual": pinned_ind, "shared": pinned_sh, "repeat": pinned_sh}
    shared_out = {}

    for arm, ar in enumerate(arms):
        name = ARMS[arm]
        held = inputs[name]
        for rec, world in zip(records, rb._worlds(initial), strict=True):
            rec.start(world)
        state = initial  # Every arm begins anew from the verified start.
        used = []
        for index in range(1, chunks + 1):
            _check_deadline(deadline)
            if run._fixed(r) != fixed:
                raise ValueError("rollout inputs changed")
            if held is not None and _host(held).tobytes() != expected[name].tobytes():
                raise ValueError(f"{name} reading changed during the run")
            state = _step(ar, state, held, sample)
            if held is not None:
                vector = _host(held)  # What the controller was given at this chunk.
                if vector.tobytes() != expected[name].tobytes():
                    raise ValueError(f"{name} reading changed during the run")
                if index in (1, chunks):
                    used.append(vector)
            if name == "shared" and index in (1, chunks):
                shared_out[index] = state
            if name == "repeat" and index in (1, chunks) and any(
                    x is y for x, y in zip(state, shared_out[index], strict=True)):
                raise ValueError("repeat reused the shared output instead of executing")
            for rec, world in zip(records, rb._worlds(state), strict=True):
                rec.record(world, index, arm)
            if index % 5 == 0 or index == chunks:
                print(f"arm={name} step={index * sample} "
                      f"wall_seconds={time.monotonic() - started:.3f}", flush=True)
        saved = [rec.end(world, arm)
                 for rec, world in zip(records, rb._worlds(state), strict=True)]
        if name == "live":
            # The current reading of the saved final live food, before any further step.
            F = jax.device_put(np.stack([s[2] for s in saved]))
            for s, v in zip(seeds, np.asarray(_signals(r, F)), strict=True):
                signals[str(s)]["live_end"] = _vector(v)
        else:
            for s, v0, v1 in zip(seeds, used[0], used[-1], strict=True):
                signals[str(s)][f"{name}_start"] = _vector(v0)
                signals[str(s)][f"{name}_end"] = _vector(v1)
    shared_out.clear()
    if run._fixed(r) != fixed:
        raise ValueError("rollout inputs changed")
    for i, sig in enumerate(signals.values()):
        if list(sig) != list(SIGNALS):
            raise ValueError("incomplete readings")
        for name in ARMS[1:]:
            own = _vector(expected[name][i])
            if sig[f"{name}_start"] != own or sig[f"{name}_end"] != own:
                raise ValueError(f"{name} reading changed during the run")
    signals = {k: {key: v[key] for key in SIGNALS} for k, v in signals.items()}
    for rec in records:
        rec.finish()
    return r, initial, [rec.meta for rec in records], signals


# ---------------------------------------------------------------------------
# Gates, as in the late study
# ---------------------------------------------------------------------------

def _full_a100(kind):
    return isinstance(kind, str) and A100.fullmatch(kind) is not None


def _device(check):
    """reversal.batch._device with the 40GB-only name test replaced by A100."""
    check.update(backend=jax.default_backend(), jax=jax.__version__,
                 x64=jax.config.x64_enabled)
    devices = jax.devices()
    check["devices"] = [dict(id=d.id, platform=d.platform, kind=d.device_kind)
                        for d in devices]
    if (check["backend"] != "gpu" or len(devices) != 1 or devices[0].platform != "gpu"
            or not _full_a100(devices[0].device_kind)):
        raise RuntimeError("requires one full A100 40GB or 80GB GPU")
    if check["jax"] != "0.11.1" or not check["x64"]:
        raise RuntimeError("requires JAX 0.11.1 with float64")


def _deadline(raw, now):
    """Whole-second future deadline within the registered window."""
    if not isinstance(raw, str) or not raw.isascii() or not raw.isdecimal():
        raise ValueError("OSCILLIS_DEADLINE_UNIX must be whole epoch seconds")
    deadline = int(raw)
    if deadline <= now:
        raise RuntimeError("deadline expired")
    if deadline - now > MAX_WINDOW:
        raise ValueError(f"deadline more than {MAX_WINDOW} seconds ahead")
    return deadline


def _probe(check, r, initial, metas):
    """Distinct constant and update effects plus exact shared starts per probe world.
    repeat_equal records shared versus repeat endpoint equality; it is not a gate."""
    starts = [m["start_sha256"] for m in metas]
    initials = [m["sha256"]["initial"] for m in metas]
    built = [run._digest(run._arrays(w)) for w in rb._worlds(initial)]
    ends = {a: [m["sha256"][a] for m in metas] for a in ARMS}

    def differ(a, b):
        return all(x != y for x, y in zip(ends[a], ends[b], strict=True))

    receipts = dict(
        seeds=list(rb.PROBES), initial_sha256=initials, end_sha256=ends,
        same_starts=(initials == built and all(s == [i] * len(ARMS)
                                               for s, i in zip(starts, initials, strict=True))),
        constant_effect=differ("individual", "shared"),
        update_effect=differ("live", "individual") and differ("live", "shared"),
        repeat_equal=all(x == y for x, y in zip(ends["shared"], ends["repeat"], strict=True)),
        width=len(metas) == len(STUDY) == len(set(initials)),
    )
    check["probe"] = receipts
    for key in ("same_starts", "constant_effect", "update_effect", "width"):
        if receipts[key] is not True:
            raise RuntimeError(f"probe check failed: {key}")


def _time_chunks(r, initial, individual, shared, timing, folder, deadline):
    """Warm then measure one 1,000-step production chunk per arm, each with the fixed
    input check and the production full-schedule atomic sample update for every probe
    world. Held arms use the pinned vectors by position, as in the probe."""
    fixed = run._fixed(r)
    inputs = {"live": None, "individual": individual, "shared": shared, "repeat": shared}
    root = folder / "timing"
    records = {}
    for phase in ("warm", "timed"):
        (root / phase).mkdir(parents=True)
        records[phase] = [_Record(root / phase, seed, CHUNKS, SAMPLE) for seed in rb.PROBES]
        for rec, world in zip(records[phase], rb._worlds(initial), strict=True):
            rec.record(world, 0, slice(None))
    total = 0.0
    for arm, (name, ar) in enumerate(zip(ARMS, _arms(r), strict=True)):
        held = inputs[name]
        for phase in ("warm", "timed"):
            _check_deadline(deadline)
            started = time.perf_counter()
            if run._fixed(r) != fixed:
                raise ValueError("rollout inputs changed")
            state = _step(ar, initial, held, SAMPLE)
            for rec, world in zip(records[phase], rb._worlds(state), strict=True):
                rec.record(world, 1, arm)
            elapsed = time.perf_counter() - started
            if not np.isfinite(elapsed) or elapsed <= 0:
                raise RuntimeError("invalid chunk timing")
            timing[f"{name}_{phase}_seconds"] = elapsed
        total += timing[f"{name}_timed_seconds"]
    if run._fixed(r) != fixed:
        raise ValueError("rollout inputs changed")
    return total


def _gates(out, check, env, now=time.time):
    if env.get("OSCILLIS_COMMON_APPROVED") != "YES":
        raise PermissionError("OSCILLIS_COMMON_APPROVED=YES is required")
    deadline = _deadline(env.get("OSCILLIS_DEADLINE_UNIX"), now())
    timing = check["timing"]
    timing["deadline_unix"] = deadline
    _device(check)
    rb._write_check(out, check)
    individual, shared = _load_inputs(ROOT)  # Digest, structure, mean, device round trip.
    check["inputs_sha256"] = INPUTS_SHA256
    rb._write_check(out, check)
    with TemporaryDirectory(dir=out) as folder:
        r, initial, metas, _ = _trials(rb.PROBES, Path(folder) / "probe", backend="gpu",
                                       individual=individual, shared=shared, chunks=2,
                                       sample=2, deadline=deadline)
        _probe(check, r, initial, metas)
        rb._write_check(out, check)
        measured = _time_chunks(r, initial, individual, shared, timing, Path(folder),
                                deadline)
    required = MARGIN * CHUNKS * measured + SLACK
    remaining = deadline - now()
    timing.update(chunk_steps=SAMPLE, width=len(rb.PROBES), measured_seconds=measured,
                  required_seconds=required, remaining_seconds=remaining)
    if remaining < required:
        raise RuntimeError("insufficient time for the registered batch")
    return deadline, (individual, shared)


def main(argv=None, env=None):
    args = sys.argv[1:] if argv is None else argv
    env = os.environ if env is None else env
    if len(args) != 1 or args[0].startswith("-"):
        print("usage: python -B -m common.batch OUT", file=sys.stderr)
        return 2
    # Refuse before touching the filesystem or any device when not approved.
    if env.get("OSCILLIS_COMMON_APPROVED") != "YES":
        print("OSCILLIS_COMMON_APPROVED=YES is required", file=sys.stderr)
        return 1
    out = Path(args[0])
    try:
        out.mkdir(parents=True, exist_ok=False)
    except OSError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    check = dict(passed=False, completed=False, backend=None, jax=None, x64=None,
                 devices=[], timing={}, probe={})
    try:
        rb._write_check(out, check)
        deadline, (individual, shared) = _gates(out, check, env)
        _check_deadline(deadline)
        start, archive = _load_archived(ROOT)
        check["archive_sha256"] = archive  # Persisted before any study step.
        rb._write_check(out, check)
        _verify_inputs(individual, shared)  # Still pinned after the probes and timing.
        check["passed"] = True
        rb._write_check(out, check)
        _, _, _, signals = _trials(STUDY, out / "records", backend="gpu",
                                   individual=individual, shared=shared, deadline=deadline,
                                   start=start, _token=_PRODUCTION)
        check["signals"] = signals
        _check_deadline(deadline)
        check["completed"] = True
    except Exception as exc:
        check["error"] = str(exc)
        print(str(exc), file=sys.stderr)
        return 1
    finally:
        rb._write_check(out, check)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
