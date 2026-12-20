"""Frozen threshold-flow forecast test (OSCILLIS, one engine step, 12 new pairs).

Forecast (parameter free, starting state only; see PROTOCOL.md):
    w_i  = F_i * h'(a_i),  h(a) = (1 - exp(-k a)) a^2 / (a^2 + theta^2),  a_i = sum_c A_ci
    Rhat = sum_{s,c} A_sc [ bil(w, s + d_on_sc) - bil(w, s + d_off_sc) ] / sum_i F_i
with d_on / d_off the PRE-TRANSPORT sensor-on / sensor-off displacement fields of the
starting state (engine.neural_field perceive -> sensorimotor -> flow_field only) and
bil a periodic bilinear sample. No reintegration, reaction, step or rollout is used:
during --freeze those engine functions are replaced by functions that raise.

Modes (from the repository root, pinned offline command in PROTOCOL.md):
    python -B study/threshold_flow/run_fixture.py --select           # geometry only, print
    python -B study/threshold_flow/run_fixture.py --freeze           # writes frozen/predictions.json
    python -B study/threshold_flow/run_fixture.py --measure SHA      # writes results/raw.json
--measure refuses unless HEAD == SHA, the worktree is clean and the frozen file equals
its copy in SHA. Neither output file is ever overwritten.
"""
from __future__ import annotations

import dataclasses
import hashlib
import importlib.util
import json
import os
import random
import subprocess
import sys
import time
from functools import partial
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))


def _load(name, rel):
    spec = importlib.util.spec_from_file_location(name, ROOT / rel)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


TR = _load("triple_response_fixture", "study/triple_response/run_fixture.py")
ML = _load("marked_l_fixture", "study/marked_l/run_fixture.py")

FROZEN = HERE / "frozen" / "predictions.json"
OUT = HERE / "results" / "raw.json"
FROZEN_REL = "study/threshold_flow/frozen/predictions.json"
SELECT_SEED = 20261220
N_PAIRS = 12
MAX_TRIALS = 10000
SKIP_Q = 19
PRIOR_Q19_P = (2, 3, 4, 7, 11, 13)
PAIR_RESPONSE_RAW = ROOT / "study/pair_response/results/raw.json"
ENGINE_FILES = ("engine/neural_field.py", "engine/nutrient.py", "scripts/food_selection.py",
                "outputs/species/SPECIES_001_OSCILLIS_genome.json",
                "study/triple_response/run_fixture.py", "study/marked_l/run_fixture.py")
BLOCKED = {"nf": ("reintegrate", "step", "rollout"),
           "nu": ("react", "react_stats", "diffuse", "_step_core", "step", "rollout",
                  "rollout_logged")}
log = TR.log


# ------------------------------- geometry -------------------------------
def signed(T) -> np.ndarray:
    return 2 * np.asarray(T, dtype=np.int64) - 1


def prior_layouts() -> list[dict]:
    """The 14 earlier layouts as 16x16 binary tiles (1 = S1)."""
    out = []
    t4 = np.array(json.loads(PAIR_RESPONSE_RAW.read_text())["pair_statistics"]["tile"], bool)
    t16 = np.tile(t4, (4, 4))
    out += [{"source": "pair_response X (4x4 tiled)", "tile": t16},
            {"source": "pair_response Y = complement", "tile": ~t16}]
    Q = TR.q_from_index(SKIP_Q)
    for p in PRIOR_Q19_P:
        P = TR.p_from_index(p)
        out.append({"source": f"q19 p{p} X", "tile": TR.field(Q, P) > 0})
        out.append({"source": f"q19 p{p} Y", "tile": TR.field(Q, P[::-1, ::-1]) > 0})
    return out


def select(max_trials: int = MAX_TRIALS):
    """FROZEN selector. One stdlib stream random.Random(SELECT_SEED); every trial draws
    q = randrange(256) then p = randrange(65536) and nothing else. Skip q == 19; reject
    unless Q and P are nonsymmetric (TR.q_nonsymmetric / TR.p_nonsymmetric); reject if
    X ~ Y or if either class (torus translations x D4 x complement) equals a class of the
    14 prior layouts or of any field already accepted. First N_PAIRS accepted pairs."""
    rng = random.Random(SELECT_SEED)
    used = {ML.canon(signed(d["tile"])) for d in prior_layouts()}
    n_prior_classes = len(used)
    pairs, reasons = [], {"q19": 0, "q_symmetric": 0, "p_symmetric": 0, "x_congruent_y": 0,
                          "class_seen": 0}
    trials = 0
    while len(pairs) < N_PAIRS:
        if trials >= max_trials:
            raise RuntimeError(f"only {len(pairs)} pairs in {max_trials} trials")
        trials += 1
        q = rng.randrange(256)
        p = rng.randrange(65536)
        if q == SKIP_Q:
            reasons["q19"] += 1
            continue
        Q, P = TR.q_from_index(q), TR.p_from_index(p)
        if not TR.q_nonsymmetric(Q):
            reasons["q_symmetric"] += 1
            continue
        if not TR.p_nonsymmetric(P):
            reasons["p_symmetric"] += 1
            continue
        Pr = P[::-1, ::-1]
        sx, sy = TR.field(Q, P), TR.field(Q, Pr)
        ky_orbit = TR.torus_orbit_keys(sy)
        kx = ML.canon(sx)
        if kx in ky_orbit:
            reasons["x_congruent_y"] += 1
            continue
        ky = min(ky_orbit)
        if kx in used or ky in used:
            reasons["class_seen"] += 1
            continue
        used |= {kx, ky}
        pairs.append({"trial": trials, "q": q, "p": p, "Q": Q.tolist(), "P": P.tolist(),
                      "X_tile": (sx > 0).astype(int).tolist(),
                      "Y_tile": (sy > 0).astype(int).tolist()})
    return pairs, {"trials": trials, "rejections": reasons, "prior_classes": n_prior_classes,
                   "final_classes": len(used)}


def geometry_gates(pairs):
    """marked_l exact gates (unchanged helper): all 65,536 ordered (d,e) 8-bin triple
    tables per tile incl. repeated positions, 68 full-torus lift spot checks per pair,
    noncongruence, and the checker controls (translation passes, one flipped site fails)."""
    rows = []
    for i, d in enumerate(pairs):
        TX, TY = np.array(d["X_tile"], bool), np.array(d["Y_tile"], bool)
        rows.append({"role": f"pair{i + 1:02d}", "X_tile": d["X_tile"], "Y_tile": d["Y_tile"],
                     "L_X": ML.l_count(TX), "L_Y": ML.l_count(TY)})
    gates, ev = ML.exact_gates(rows)
    T = [signed(d["X_tile"]) for d in pairs] + [signed(d["Y_tile"]) for d in pairs]
    T += [signed(d["tile"]) for d in prior_layouts()]
    keys = [ML.canon(t) for t in T]
    gates["g_distinct_24_new_vs_14_prior"] = len(set(keys[:24])) == 24 and not (
        set(keys[:24]) & set(keys[24:]))
    gates["g_density_half"] = all(np.mean(t > 0) == 0.5 for t in T[:24])
    return gates, ev


# ------------------------------- forecast -------------------------------
def h(a, k, theta):
    a = np.asarray(a, dtype=np.float64)
    return (1.0 - np.exp(-k * a)) * a ** 2 / (a ** 2 + theta ** 2)


def dh(a, k, theta):
    """d/da of h (closed form)."""
    a = np.asarray(a, dtype=np.float64)
    r = a ** 2 / (a ** 2 + theta ** 2)
    dr = 2.0 * a * theta ** 2 / (a ** 2 + theta ** 2) ** 2
    return k * np.exp(-k * a) * r + (1.0 - np.exp(-k * a)) * dr


def bilinear_sample(w, y, x):
    """Periodic bilinear sample of the 2-D map w at real coordinates (y, x), any sign.
    Equals sum_x' w(x') max(0,1-|x'_y-y|) max(0,1-|x'_x-x|) over the periodic lattice,
    i.e. the reintegration split of a unit of mass moved to (y, x)."""
    Hh, Ww = w.shape
    y0, x0 = np.floor(y), np.floor(x)
    fy, fx = y - y0, x - x0
    i0, j0 = y0.astype(np.int64) % Hh, x0.astype(np.int64) % Ww
    i1, j1 = (i0 + 1) % Hh, (j0 + 1) % Ww
    return ((1 - fy) * (1 - fx) * w[i0, j0] + (1 - fy) * fx * w[i0, j1]
            + fy * (1 - fx) * w[i1, j0] + fy * fx * w[i1, j1])


def pull_back(w, A, dy, dx):
    """sum_{c,s} A_cs * bil(w, s + d_cs). A, dy, dx are (C, H, W)."""
    C, Hh, Ww = A.shape
    yy, xx = np.meshgrid(np.arange(Hh), np.arange(Ww), indexing="ij")
    return float(np.sum(A * bilinear_sample(w, yy[None] + dy, xx[None] + dx)))


def forecast(A, F, flows_on, flows_off, k, theta) -> dict:
    """Rhat (fraction of initial food) from the starting state and two flow fields."""
    A, F = np.asarray(A, np.float64), np.asarray(F, np.float64)
    w = F * dh(A.sum(0), k, theta)
    on, off = pull_back(w, A, *flows_on), pull_back(w, A, *flows_off)
    return {"Rhat": (on - off) / float(F.sum()), "pull_on": on, "pull_off": off,
            "food_total": float(F.sum())}


def two_valued_decomposition(B, A, F, flows_on, flows_off, k, theta) -> dict:
    """For two-valued inputs w = w0 + (w1 - w0) B exactly; bilinear weights sum to 1, so
    Rhat = factor * overlap_change with factor = (w1 - w0)/sum F (fixed by the two site
    types) and overlap_change = sum A [bil(B, s+d_on) - bil(B, s+d_off)] (mass moved onto
    S1 sites). Same data, no new interventions."""
    B = np.asarray(B, bool)
    w = np.asarray(F) * dh(np.asarray(A).sum(0), k, theta)
    w1, w0 = np.unique(w[B]), np.unique(w[~B])
    assert w1.size == 1 and w0.size == 1, "inputs not two-valued"
    Bf = B.astype(np.float64)
    ov = pull_back(Bf, A, *flows_on) - pull_back(Bf, A, *flows_off)
    fac = float(w1[0] - w0[0]) / float(np.sum(F))
    return {"w_S1": float(w1[0]), "w_S0": float(w0[0]), "factor": fac,
            "overlap_change": ov, "product": fac * ov}


# ------------------------------- scorer -------------------------------
def score(rows, noise, gates_ok: bool) -> dict:
    """rows: q, p, X_on, X_off, Y_on, Y_off (fractions), predicted (= Rhat_Y - Rhat_X)."""
    M = max(1e-12, 20.0 * noise)
    out, ef, ez, ee = [], [], [], []
    for r in rows:
        RX, RY = r["X_on"] - r["X_off"], r["Y_on"] - r["Y_off"]
        g = RY - RX
        pf, pz, pe = r["predicted"], 0.0, -(r["Y_off"] - r["X_off"])
        resolved = abs(g) > M
        lead = r["Y_off"] - r["X_off"]
        hitX, hitY = r["X_off"] - r["X_on"], r["Y_off"] - r["Y_on"]
        o = {"q": r["q"], "p": r["p"], "R_X": RX, "R_Y": RY, "g": g,
             "pred_forecast": pf, "pred_zero": pz, "pred_equal_feeding": pe,
             "err_forecast": abs(g - pf), "err_zero": abs(g - pz),
             "err_equal_feeding": abs(g - pe), "resolved": resolved,
             "sign_hit_forecast": bool(resolved and np.sign(pf) == np.sign(g)),
             "off_lead_Y_minus_X": lead,
             "leader_bigger_hit": (None if lead == 0 or abs(hitY - hitX) <= M else
                                   bool((hitY > hitX) if lead > 0 else (hitX > hitY))),
             "rank_reversal": (None if lead == 0 or abs(r["Y_on"] - r["X_on"]) <= M else
                               bool(np.sign(r["Y_on"] - r["X_on"]) != np.sign(lead)))}
        out.append(o)
        ef.append(o["err_forecast"]); ez.append(o["err_zero"]); ee.append(o["err_equal_feeding"])
    n = len(rows)
    mae = {"forecast": float(np.mean(ef)), "zero": float(np.mean(ez)),
           "equal_feeding": float(np.mean(ee))}
    beats = {b: bool(mae[b] - mae["forecast"] > M) for b in ("zero", "equal_feeding")}
    passed = bool(gates_ok and n == N_PAIRS and all(beats.values()))
    R_all = [o["R_X"] for o in out] + [o["R_Y"] for o in out]
    lb = [o["leader_bigger_hit"] for o in out]
    rr = [o["rank_reversal"] for o in out]
    return {"rows": out, "noise_N": noise, "margin_M": M, "n_pairs": n,
            "MAE_frac": mae, "MAE_pp": {k: 100 * v for k, v in mae.items()},
            "beats_by_margin": beats, "verdict": ("gate_failure" if not gates_ok or n != N_PAIRS
                                                  else "pass" if passed else "fail"),
            "sign_hits_forecast": sum(o["sign_hit_forecast"] for o in out),
            "resolved_pairs": sum(o["resolved"] for o in out), "sign_denominator": n,
            "g_negative": sum(o["g"] < -M for o in out),
            "R_negative_layouts": sum(v < -M for v in R_all), "R_layouts": len(R_all),
            "leader_bigger_hit": {"true": lb.count(True), "false": lb.count(False),
                                  "unresolved": lb.count(None)},
            "rank_reversals": {"true": rr.count(True), "false": rr.count(False),
                               "unresolved": rr.count(None)}}


# ------------------------------- engine side -------------------------------
def sha256_file(rel) -> str:
    return hashlib.sha256((ROOT / rel).read_bytes()).hexdigest()


def git(*args) -> str:
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True).stdout.strip()


def jax_provenance(jax) -> dict:
    import jaxlib
    return {"jax": jax.__version__, "jaxlib": getattr(jaxlib, "__version__", "?"),
            "backend": str(jax.default_backend()), "devices": [str(d) for d in jax.devices()],
            "x64": bool(jax.config.jax_enable_x64), "python": sys.version.split()[0],
            "numpy": np.__version__, "affinity": sorted(os.sched_getaffinity(0)),
            "env": {k: os.environ.get(k) for k in ("JAX_PLATFORMS", "OMP_NUM_THREADS",
                                                    "OPENBLAS_NUM_THREADS", "XLA_FLAGS")}}


def setup_engine():
    """Fixed marked_l construction: build_run, site types, cfg on/off, flow function."""
    import jax
    import jax.numpy as jnp
    from engine import neural_field as nf
    from engine import nutrient as nu
    from scripts.food_selection import build_run

    run = build_run(TR.SPECIES, TR.SEED, "treat", True, TR.TRANSPORT, TR.KAPPA, TR.FOOD_SENSE_ON)
    cfg, p, food, bank, u = run.cfg, run.p, run.food, run.w.bank, run.u
    assert cfg.size == TR.N_TORUS and cfg.genome_transport == TR.TRANSPORT
    assert cfg.repulsion_kappa == TR.KAPPA and cfg.food_sense == TR.FOOD_SENSE_ON
    assert cfg.advect_genome and cfg.genome_dim == 9
    assert float(np.asarray(run.w.light).sum()) == 0.0, "light must be zero"
    light = jnp.zeros((cfg.size, cfg.size))
    off_cfg = dataclasses.replace(cfg, food_sense=0.0)
    mix = np.random.default_rng(1000 + TR.SEED).uniform(0.4, 1.0, size=cfg.channels)
    peak = float(run.data["spawn_peak"])
    S1_A, S0_A = peak * mix, np.full(cfg.channels, food.threshold / cfg.channels)
    S1_G, S0_G = np.concatenate([u, [1.0]]), np.concatenate([-u, [-1.0]])
    atot = float(S0_A.sum() + S1_A.sum())
    S0_F, S1_F = TR.FOOD_SPLIT[0] * atot, TR.FOOD_SPLIT[1] * atot
    reps = TR.N_TORUS // TR.L_TILE

    def build(T):
        Bt = np.tile(np.array(T, bool), (reps, reps))
        return (np.where(Bt[None], S1_A[:, None, None], S0_A[:, None, None]),
                np.where(Bt[None], S1_G[:, None, None], S0_G[:, None, None]),
                np.where(Bt, S1_F, S0_F), Bt)

    @partial(jax.jit, static_argnums=(6,))
    def flows_jit(A, Gf, F, light_, p_, bank_, cfg_):
        khat, ksrc = bank_
        U = nf.perceive(A, khat, ksrc)
        Ff = nf.food_features(F, p_, bank_, cfg_) if cfg_.food_sense != 0.0 else None
        E, gain, theta = nf.sensorimotor(U, A, Gf, light_, p_, cfg_, Ff)
        return nf.flow_field(E, gain, theta, A, cfg_, Gf)

    def flows(A, G, F, cfg_):
        dy, dx = flows_jit(jnp.asarray(A), jnp.asarray(G), jnp.asarray(F), light, p, bank, cfg_)
        return np.asarray(dy), np.asarray(dx)

    def step(A, G, F, cfg_):
        A2, G2, F2, e, dc = nu.rollout_logged(jnp.asarray(A), jnp.asarray(G), jnp.asarray(F),
                                              light, p, bank, cfg_, food, 1)
        return float(e), float(dc), np.asarray(A2), np.asarray(G2), np.asarray(F2)

    env = dict(jax=jax, nf=nf, nu=nu, cfg=cfg, off_cfg=off_cfg, food=food, build=build,
               flows=flows, step=step, peak=peak, mix=mix,
               site_types={"S0": {"A": S0_A.tolist(), "G": S0_G.tolist(), "F": S0_F},
                           "S1": {"A": S1_A.tolist(), "G": S1_G.tolist(), "F": S1_F}},
               S_F=(S0_F, S1_F))
    return env


class TransportBlocked(RuntimeError):
    pass


def install_guard(nf, nu) -> list[str]:
    """Replace every transport/reaction/step entry point by a function that raises."""
    names = []
    for modname, mod in (("nf", nf), ("nu", nu)):
        for fn in BLOCKED[modname]:
            def boom(*a, _n=f"{modname}.{fn}", **k):
                raise TransportBlocked(f"{_n} called during pre-transport forecast")
            setattr(mod, fn, boom)
            names.append(f"{modname}.{fn}")
    return names


def forecast_rows(env, pairs) -> tuple[list, dict]:
    k, theta = env["food"].uptake, env["food"].threshold
    cfg, off_cfg = env["cfg"], env["off_cfg"]
    rows, inputs = [], []
    for d in pairs:
        row = {"q": d["q"], "p": d["p"], "X_tile": d["X_tile"], "Y_tile": d["Y_tile"]}
        for side in ("X", "Y"):
            A, G, F, Bt = env["build"](d[f"{side}_tile"])
            fon, foff = env["flows"](A, G, F, cfg), env["flows"](A, G, F, off_cfg)
            for dy, dx in (fon, foff):
                if not (np.isfinite(dy).all() and np.isfinite(dx).all()
                        and np.max(np.hypot(dy, dx)) < cfg.max_step):
                    raise RuntimeError("non-finite or out-of-window flow; fail closed")
            fc = forecast(A, F, fon, foff, k, theta)
            dec = two_valued_decomposition(Bt, A, F, fon, foff, k, theta)
            row[f"Rhat_{side}"] = fc["Rhat"]
            row[f"decomp_{side}"] = dec
            inputs.append({"q": d["q"], "p": d["p"], "side": side,
                           "digest_A": TR.digest(A), "digest_G": TR.digest(G),
                           "digest_F": TR.digest(F), "food_total": fc["food_total"],
                           "digest_d_on": TR.digest(np.stack(fon)),
                           "digest_d_off": TR.digest(np.stack(foff)),
                           "max_abs_d_on": float(np.max(np.hypot(*fon))),
                           "max_abs_d_off": float(np.max(np.hypot(*foff)))})
        row["predicted"] = row["Rhat_Y"] - row["Rhat_X"]
        rows.append(row)
    return rows, {"layouts": inputs, "k_uptake": k, "theta": theta}


def freeze() -> int:
    if FROZEN.exists():
        raise SystemExit(f"refusing to overwrite {FROZEN.relative_to(ROOT)}")
    t0 = time.time()
    pairs, sel = select()
    gates, ev = geometry_gates(pairs)
    log("geometry gates", gates)
    if not all(gates.values()):
        raise SystemExit("geometry gate failure; fail closed, nothing written")
    env = setup_engine()
    blocked = install_guard(env["nf"], env["nu"])
    rows, inputs = forecast_rows(env, pairs)
    rec = {"schema": "threshold-flow-frozen/1", "rows": rows,
           "selection": dict(sel, pairs=[{k: d[k] for k in ("trial", "q", "p", "Q", "P")}
                                         for d in pairs]),
           "geometry_gates": gates, "geometry_evidence": ev, "inputs": inputs,
           "blocked_during_forecast": blocked,
           "engine_file_sha256": {f: sha256_file(f) for f in ENGINE_FILES},
           "git": {"head": git("rev-parse", "HEAD"), "dirty": bool(git("status", "--porcelain"))},
           "provenance": jax_provenance(env["jax"]),
           "config": {"species": TR.SPECIES, "seed": TR.SEED, "transport": TR.TRANSPORT,
                      "kappa": TR.KAPPA, "food_sense_on": TR.FOOD_SENSE_ON,
                      "food_sense_off": 0.0, "food_split": list(TR.FOOD_SPLIT),
                      "spawn_peak": env["peak"], "channel_mix": env["mix"].tolist(),
                      "cfg": dataclasses.asdict(env["cfg"]),
                      "food_params": dataclasses.asdict(env["food"]),
                      "site_types": env["site_types"]},
           "units": "fractions of initial food (x100 = percentage points)",
           "wall_seconds": time.time() - t0}
    FROZEN.parent.mkdir(parents=True, exist_ok=True)
    FROZEN.write_text(json.dumps(rec, indent=1, sort_keys=True))
    for r in rows:
        log(f"q={r['q']} p={r['p']} Rhat_X={r['Rhat_X']:.6e} Rhat_Y={r['Rhat_Y']:.6e} "
            f"pred={r['predicted']:.6e}")
    log("selection", sel, "wall", rec["wall_seconds"])
    return 0


def measure(frozen_sha: str) -> int:
    t0 = time.time()
    if OUT.exists():
        raise SystemExit(f"refusing to overwrite {OUT.relative_to(ROOT)}")
    head, dirty = git("rev-parse", "HEAD"), git("status", "--porcelain")
    if head != frozen_sha or dirty:
        raise SystemExit(f"refusing: HEAD {head} != {frozen_sha} or dirty tree {dirty!r}")
    blob = subprocess.run(["git", "show", f"{frozen_sha}:{FROZEN_REL}"], cwd=ROOT,
                          capture_output=True).stdout
    if blob != FROZEN.read_bytes():
        raise SystemExit("frozen predictions differ from the frozen commit; fail closed")
    frozen = json.loads(blob)
    gates = {"frozen_commit_clean": True}
    pairs, sel = select()
    gates["selection_reproduced"] = [
        (d["q"], d["p"], d["X_tile"], d["Y_tile"]) for d in pairs] == [
        (r["q"], r["p"], r["X_tile"], r["Y_tile"]) for r in frozen["rows"]]
    gg, ev = geometry_gates(pairs)
    gates.update(gg)
    gates["engine_files_unchanged"] = all(sha256_file(f) == v for f, v in
                                          frozen["engine_file_sha256"].items())
    if not all(gates.values()):
        raise SystemExit(f"pre-measurement gate failure {gates}; fail closed")
    env = setup_engine()
    cfg, off_cfg, step, build = env["cfg"], env["off_cfg"], env["step"], env["build"]
    # forecast replay (pre-transport only) BEFORE any step in this process
    rows_re, inputs_re = forecast_rows(env, pairs)
    gates["forecast_replay_bit_identical"] = all(
        a[k] == b[k] for a, b in zip(rows_re, frozen["rows"])
        for k in ("Rhat_X", "Rhat_Y", "predicted"))
    gates["input_and_flow_digests_match"] = inputs_re["layouts"] == frozen["inputs"]["layouts"]
    if not (gates["forecast_replay_bit_identical"] and gates["input_and_flow_digests_match"]):
        raise SystemExit(f"forecast/input replay mismatch {gates}; fail closed")

    meas = {}

    def arm(name, A, G, F, cfg_):
        t = time.time()
        dA, dG, dF = TR.digest(A), TR.digest(G), TR.digest(F)
        tot0 = float(A.sum() + F.sum())
        e, dc, A2, G2, F2 = step(A, G, F, cfg_)
        fin = bool(np.isfinite(A2).all() and np.isfinite(G2).all() and np.isfinite(F2).all()
                   and np.isfinite(e) and np.isfinite(dc))
        meas[name] = {"eaten": e, "decayed": dc, "eaten_frac": e / float(F.sum()),
                      "food_total": float(F.sum()), "finite": fin,
                      "inputs_unchanged": (TR.digest(A), TR.digest(G), TR.digest(F)) == (dA, dG, dF),
                      "digest_A0": dA, "digest_G0": dG, "digest_F0": dF,
                      "digest_A2": TR.digest(A2), "digest_G2": TR.digest(G2),
                      "digest_F2": TR.digest(F2),
                      "mass_drift": abs(float(A2.sum() + F2.sum()) - tot0) / tot0,
                      "wall": time.time() - t}
        return meas[name]["eaten_frac"]

    raw_rows, ok_build = [], True
    for i, d in enumerate(pairs):
        r = {"q": d["q"], "p": d["p"]}
        for side in ("X", "Y"):
            A, G, F, _ = build(d[f"{side}_tile"])
            ok_build &= set(np.unique(F)) == set(env["S_F"]) and A.shape == (cfg.channels, 128, 128)
            tag = f"pair{i + 1:02d}_{side}"
            r[f"{side}_on"] = arm(f"{tag}_on", A, G, F, cfg)
            r[f"{side}_off"] = arm(f"{tag}_off", A, G, F, off_cfg)
            r[f"{side}_arms"] = [f"{tag}_on", f"{tag}_off"]
        raw_rows.append(r)
    gates["construction"] = bool(ok_build)
    A, G, F, _ = build(pairs[0]["X_tile"])
    RX0 = raw_rows[0]["X_on"] - raw_rows[0]["X_off"]
    rep = arm("pair01_X_on_repeat", A, G, F, cfg)
    gates["repeat_bit_identical"] = all(meas["pair01_X_on_repeat"][k] == meas["pair01_X_on"][k]
                                        for k in ("eaten", "decayed", "digest_A2", "digest_G2",
                                                  "digest_F2"))
    trans = []
    for s in TR.SHIFTS:
        As, Gs, Fs = np.roll(A, s, (1, 2)), np.roll(G, s, (1, 2)), np.roll(F, s, (0, 1))
        rr = arm(f"pair01_Xs{s}_on", As, Gs, Fs, cfg) - arm(f"pair01_Xs{s}_off", As, Gs, Fs, off_cfg)
        trans.append({"shift": list(s), "R": rr, "delta_R": rr - RX0})
    e_on = step(A, G, np.zeros_like(F), cfg)[0]
    e_off = step(A, G, np.zeros_like(F), off_cfg)[0]
    gates["finite"] = all(m["finite"] for m in meas.values())
    gates["inputs_unchanged_by_step"] = all(m["inputs_unchanged"] for m in meas.values())
    gates["conservation"] = all(m["mass_drift"] < TR.MASS_DRIFT_LIMIT for m in meas.values())
    gates["zero_food_noop"] = bool(e_on == 0.0 and e_off == 0.0)
    gates["eaten_bounds"] = all(0 <= m["eaten"] <= m["food_total"] * (1 + 1e-12)
                                for m in meas.values())
    gates["on_off_same_inputs"] = all(
        meas[f"pair{i + 1:02d}_{s}_on"][k] == meas[f"pair{i + 1:02d}_{s}_off"][k]
        for i in range(len(pairs)) for s in "XY" for k in ("digest_A0", "digest_G0", "digest_F0"))
    gates["inputs_match_frozen"] = all(
        (meas[f"pair{i + 1:02d}_{L['side']}_on"]["digest_A0"],
         meas[f"pair{i + 1:02d}_{L['side']}_on"]["digest_F0"]) == (L["digest_A"], L["digest_F"])
        for i in range(len(pairs)) for L in frozen["inputs"]["layouts"][2 * i:2 * i + 2])
    noise = max([abs(t["delta_R"]) for t in trans] + [abs((rep - raw_rows[0]["X_off"]) - RX0)])
    gates_ok = all(gates.values())
    for r, f in zip(raw_rows, frozen["rows"]):
        r["predicted"] = f["predicted"]
        r["Rhat_X"], r["Rhat_Y"] = f["Rhat_X"], f["Rhat_Y"]
    sc = score(raw_rows, noise, gates_ok)
    rec = {"schema": "threshold-flow-one-step/1", "rows": raw_rows, "score": sc, "gates": gates,
           "measurements": meas, "translations": trans,
           "zero_food_noop": {"eaten_on": e_on, "eaten_off": e_off},
           "frozen_sha": frozen_sha, "frozen_predictions_sha256": hashlib.sha256(blob).hexdigest(),
           "geometry_evidence": ev, "selection": sel,
           "provenance": jax_provenance(env["jax"]), "wall_seconds": time.time() - t0,
           "units": "fractions of initial food (x100 = percentage points)"}
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(rec, indent=1, sort_keys=True, default=str))
    for o in sc["rows"]:
        log(f"q={o['q']} p={o['p']} g={o['g']:.6e} pred={o['pred_forecast']:.6e} "
            f"eqfeed={o['pred_equal_feeding']:.6e}")
    log({k: v for k, v in sc.items() if k != "rows"})
    log("gates", gates)
    return 0 if gates_ok else 2


def main(argv) -> int:
    if "--select" in argv:
        pairs, sel = select()
        for d in pairs:
            log(d["trial"], d["q"], d["p"])
        log(sel)
        return 0
    if "--freeze" in argv:
        return freeze()
    if "--measure" in argv:
        return measure(argv[argv.index("--measure") + 1])
    raise SystemExit(__doc__)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
