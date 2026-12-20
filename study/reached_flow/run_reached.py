"""Reached-state transfer test of the frozen threshold-flow forecast (OSCILLIS, one step).

30 archived full float64 checkpoints at t=300000 (15 same-seed pairs, seeds 51..65;
X = history ended with sensing off, Y = history ended with sensing on), read with
`git show <commit>:<path>` from the pinned archive commits in ARCHIVE. No resetting,
scaling, clipping, regeneration from seed or replay of historical trajectories.

Forecast (unchanged estimator from study/threshold_flow/run_fixture.py, reused by import):
    Rhat_w = sum_{s,c} A_sc [bil(w, s + d_on_sc) - bil(w, s + d_off_sc)] / sum_i F_i
on the SAME two pre-transport displacement fields with three weight maps (a = sum_c A_c):
    threshold  w = F * h'(a)              (h as before, k = .05, theta = .3)
    food       w = k * F                  (derivative of linear uptake)
    smooth     w = k * exp(-k a) * F      (same saturation, no threshold penalty)
No fitted scale. During --freeze reintegrate/step/rollout/react/diffuse raise.

Modes (repository root, pinned offline command in PROTOCOL.md):
    python -B study/reached_flow/run_reached.py --inventory        # archive identities only
    python -B study/reached_flow/run_reached.py --freeze           # frozen/predictions.json
    python -B study/reached_flow/run_reached.py --measure SHA      # results/raw.json
--measure refuses unless HEAD == SHA, the worktree is clean and the frozen file equals its
copy in SHA. Neither output file is ever overwritten.
"""
from __future__ import annotations

import hashlib
import importlib.util
import io
import json
import subprocess
import sys
import time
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


TF = _load("threshold_flow_fixture", "study/threshold_flow/run_fixture.py")
TR = TF.TR
log = TF.log

FROZEN = HERE / "frozen" / "predictions.json"
OUT = HERE / "results" / "raw.json"
FROZEN_REL = "study/reached_flow/frozen/predictions.json"
TF_FROZEN_REL = "study/threshold_flow/frozen/predictions.json"
GENOME_SHA256 = "c5f81ab67ae9b646e0d21f51684a42d94e1bbe8c73a97fbdc7b68e9acaa2f3cb"
STEPS = 300000
SHAPES = {"A": (3, 128, 128), "G": (9, 128, 128), "F": (128, 128)}
MODELS = ("threshold", "food", "smooth")
N_PAIRS = 15
NEAR_THETA = (0.15, 0.45)
# Closed pre-run list (contract). kind selects the meta label/hash convention.
ARCHIVE = (
    {"seeds": (51, 52, 53, 54, 55), "commit": "39e9cbdc6f8241bb3a1377443e13842d97ce3b61",
     "root": "reversal/results/modal-51-55", "X": "control", "Y": "switch", "kind": "reversal"},
    {"seeds": (56, 57, 58, 59, 60), "commit": "da3a140e24dab98c7e59b884ca49c6615e406f5a",
     "root": "pulse/results/modal-56-60", "X": "never", "Y": "always", "kind": "pulse"},
    {"seeds": (61, 62, 63, 64, 65), "commit": "288df9ec2f94af9441f4ea3e760d3b6f2fbce59e",
     "root": "density/results/modal-61-65", "X": "normal_off", "Y": "normal_on",
     "kind": "density"},
)


# ------------------------------- archive -------------------------------
def git(*args) -> str:
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True).stdout.strip()


def git_bytes(commit: str, path: str) -> bytes:
    p = subprocess.run(["git", "show", f"{commit}:{path}"], cwd=ROOT, capture_output=True)
    if p.returncode != 0:
        raise RuntimeError(f"git show {commit}:{path} failed")
    return p.stdout


def state_digest(A, G, F) -> str:
    """Archive convention: sha256 of C-order little-endian float64 A, G, F concatenated."""
    d = hashlib.sha256()
    for a in (A, G, F):
        d.update(np.asarray(a, dtype="<f8").tobytes(order="C"))
    return d.hexdigest()


def load_npz_bytes(raw: bytes):
    with np.load(io.BytesIO(raw), allow_pickle=False) as z:
        if set(z.files) != set(SHAPES):
            raise ValueError(f"unexpected npz fields {z.files}")
        arrs = tuple(np.array(z[k]) for k in SHAPES)
    for (k, shp), a in zip(SHAPES.items(), arrs):
        if a.shape != shp or a.dtype != np.float64 or not np.isfinite(a).all():
            raise ValueError(f"invalid {k}")
    return arrs


def parse_sums(text: str) -> dict:
    out = {}
    for line in text.splitlines():
        if line.strip():
            h, name = line.split(None, 1)
            out[name.strip().lstrip("*")] = h
    return out


def meta_check(meta: dict, grp: dict, seed: int, side: str) -> tuple[str, dict]:
    """Expected state hash and label checks from meta.json (fail closed on any mismatch)."""
    arm = grp[side]
    ok = {"seed": meta.get("seed") == seed,
          "species": meta.get("species") == "SPECIES_001_OSCILLIS",
          "genome": meta.get("genome_sha256") == GENOME_SHA256,
          "steps": meta.get("steps") == STEPS}
    if grp["kind"] == "reversal":
        ok["gain_labels"] = meta.get("gain") == [0, 10] and meta.get("fork_step") == 150000
        exp = meta["end_sha256"][0 if side == "X" else 1]
    elif grp["kind"] == "pulse":
        arms, gains = meta.get("arms"), meta.get("gains")
        ok["gain_labels"] = (arms == ["never", "pulse", "always"]
                             and gains == [[0, 0], [10, 0], [10, 10]])
        exp = meta["sha256"][arm]
    else:
        arms = meta.get("arms")
        i = arms.index(arm) if arms and arm in arms else -1
        ok["gain_labels"] = (i >= 0 and meta["gains"][i] == (0 if side == "X" else 10)
                             and meta["thresholds"][i] == 0.3)
        exp = meta["sha256"][arm]
    return exp, ok


def inventory(with_arrays: bool = True):
    """The 30 starts in seed order, X then Y, verified against SHA256SUMS and meta."""
    rows, arrays = [], []
    for grp in ARCHIVE:
        sums = parse_sums(git_bytes(grp["commit"], f"{grp['root']}/SHA256SUMS").decode())
        for seed in grp["seeds"]:
            mrel = f"records/{seed}/meta.json"
            mraw = git_bytes(grp["commit"], f"{grp['root']}/{mrel}")
            meta = json.loads(mraw)
            for side in ("X", "Y"):
                rel = f"records/{seed}/{grp[side]}.npz"
                raw = git_bytes(grp["commit"], f"{grp['root']}/{rel}")
                A, G, F = load_npz_bytes(raw)
                exp, ok = meta_check(meta, grp, seed, side)
                fsha = hashlib.sha256(raw).hexdigest()
                ssha = state_digest(A, G, F)
                ok["file_in_sums"] = sums.get(rel) == fsha
                ok["meta_in_sums"] = sums.get(mrel) == hashlib.sha256(mraw).hexdigest()
                ok["state_matches_meta"] = ssha == exp
                rows.append({"seed": seed, "side": side, "arm": grp[side],
                             "commit": grp["commit"], "path": f"{grp['root']}/{rel}",
                             "file_sha256": fsha, "state_sha256": ssha, "bytes": len(raw),
                             "meta_sha256": hashlib.sha256(mraw).hexdigest(), "checks": ok})
                if with_arrays:
                    arrays.append((A, G, F))
    return rows, arrays


def inventory_gates(rows) -> dict:
    return {"n_starts_30": len(rows) == 2 * N_PAIRS,
            "all_archive_checks": all(all(r["checks"].values()) for r in rows),
            "unique_state_sha256": len({r["state_sha256"] for r in rows}) == len(rows),
            "unique_file_sha256": len({r["file_sha256"] for r in rows}) == len(rows),
            "order_seed_X_then_Y": [(r["seed"], r["side"]) for r in rows] == [
                (s, side) for g in ARCHIVE for s in g["seeds"] for side in "XY"]}


# ------------------------------- forecast -------------------------------
def weights(A, F, k, theta) -> dict:
    a = np.asarray(A, np.float64).sum(0)
    F = np.asarray(F, np.float64)
    return {"threshold": F * TF.dh(a, k, theta), "food": k * F,
            "smooth": k * np.exp(-k * a) * F}


def forecast_all(A, F, flows_on, flows_off, k, theta) -> dict:
    """Rhat for each model on the same two displacement fields. threshold uses TF.forecast
    unchanged (asserted equal to the generic pull back)."""
    A, F = np.asarray(A, np.float64), np.asarray(F, np.float64)
    tot = float(F.sum())
    out = {}
    for m, w in weights(A, F, k, theta).items():
        on, off = TF.pull_back(w, A, *flows_on), TF.pull_back(w, A, *flows_off)
        out[m] = (on - off) / tot
        out[f"pull_on_{m}"], out[f"pull_off_{m}"] = on, off
    ref = TF.forecast(A, F, flows_on, flows_off, k, theta)
    if ref["Rhat"] != out["threshold"]:
        raise RuntimeError("threshold model departs from the frozen estimator")
    out["food_total"] = tot
    return out


def coverage(A, F, k, theta) -> dict:
    a = np.asarray(A).sum(0)
    mass = float(a.sum())
    w = weights(A, F, k, theta)["threshold"]
    near = (a >= NEAR_THETA[0]) & (a <= NEAR_THETA[1])
    return {"mass_total": mass, "food_total": float(F.sum()),
            "frac_sites_below_theta": float(np.mean(a < theta)),
            "frac_sites_above_theta": float(np.mean(a >= theta)),
            "mass_frac_below_theta": float(a[a < theta].sum() / mass),
            "mass_frac_above_theta": float(a[a >= theta].sum() / mass),
            "mass_frac_near_theta": float(a[near].sum() / mass),
            "sites_near_theta": int(near.sum()),
            "a_quantiles_5_50_95_max": [float(v) for v in np.quantile(a, [.05, .5, .95, 1])],
            "food_mean": float(F.mean()), "food_std": float(F.std()),
            "food_min": float(F.min()), "food_max": float(F.max()),
            "food_cv": float(F.std() / F.mean()),
            "w_threshold_unique": int(np.unique(w).size),
            "w_threshold_cv": float(w.std() / abs(w.mean())),
            "w_threshold_min_max": [float(w.min()), float(w.max())],
            "w_threshold_negative_sites": int((w < 0).sum())}


def flow_inputs(env, A, G, F):
    cfg, off_cfg = env["cfg"], env["off_cfg"]
    fon, foff = env["flows"](A, G, F, cfg), env["flows"](A, G, F, off_cfg)
    for dy, dx in (fon, foff):
        if not (np.isfinite(dy).all() and np.isfinite(dx).all()
                and np.max(np.hypot(dy, dx)) < cfg.max_step):
            raise RuntimeError("non-finite or out-of-window flow; fail closed")
    return fon, foff


def device_roundtrip(A, G, F) -> bool:
    import jax.numpy as jnp
    return all(np.array_equal(np.asarray(jnp.asarray(x)), x) and
               np.asarray(jnp.asarray(x)).tobytes() == x.tobytes() for x in (A, G, F))


def forecast_rows(env, inv, arrays):
    k, theta = env["food"].uptake, env["food"].threshold
    rows, inputs = [], []
    for r, (A, G, F) in zip(inv, arrays):
        fon, foff = flow_inputs(env, A, G, F)
        fc = forecast_all(A, F, fon, foff, k, theta)
        rows.append({"seed": r["seed"], "side": r["side"], "arm": r["arm"],
                     "file_sha256": r["file_sha256"], "state_sha256": r["state_sha256"],
                     "food_total": fc["food_total"],
                     **{m: fc[m] for m in MODELS}})
        inputs.append({"seed": r["seed"], "side": r["side"], "digest_A": TR.digest(A),
                       "digest_G": TR.digest(G), "digest_F": TR.digest(F),
                       "digest_d_on": TR.digest(np.stack(fon)),
                       "digest_d_off": TR.digest(np.stack(foff)),
                       "max_abs_d_on": float(np.max(np.hypot(*fon))),
                       "max_abs_d_off": float(np.max(np.hypot(*foff))),
                       "pulls": {k_: v for k_, v in fc.items() if k_.startswith("pull_")},
                       "device_roundtrip": device_roundtrip(A, G, F),
                       "coverage": coverage(A, F, k, theta)})
    return rows, inputs


def pair_predictions(rows) -> list[dict]:
    out = []
    for i in range(0, len(rows), 2):
        X, Y = rows[i], rows[i + 1]
        assert X["seed"] == Y["seed"] and (X["side"], Y["side"]) == ("X", "Y")
        out.append({"seed": X["seed"], **{m: Y[m] - X[m] for m in MODELS}})
    return out


# ------------------------------- scorer -------------------------------
def score(pairs, noise, gates_ok: bool) -> dict:
    """pairs: seed, X_on, X_off, Y_on, Y_off (fractions), pred_<model> for MODELS.
    Every pair is scored; nothing is dropped."""
    M = max(1e-12, 20.0 * noise)
    names = list(MODELS) + ["zero", "equal_on"]
    out = []
    for p in pairs:
        RX, RY = p["X_on"] - p["X_off"], p["Y_on"] - p["Y_off"]
        g = RY - RX
        pred = {m: p[f"pred_{m}"] for m in MODELS}
        pred["zero"], pred["equal_on"] = 0.0, -(p["Y_off"] - p["X_off"])
        resolved = abs(g) > M
        o = {"seed": p["seed"], "R_X": RX, "R_Y": RY, "g": g, "resolved": resolved,
             "pred": pred, "err": {m: abs(g - pred[m]) for m in names},
             "sign_hit": {m: bool(resolved and pred[m] != 0 and np.sign(pred[m]) == np.sign(g))
                          for m in names}}
        o["threshold_wins_vs"] = {m: bool(o["err"]["threshold"] < o["err"][m])
                                  for m in names if m != "threshold"}
        out.append(o)
    n = len(out)
    mae = {m: float(np.mean([o["err"][m] for o in out])) for m in names}
    beats = {b: bool(mae[b] - mae["threshold"] > M) for b in names if b != "threshold"}
    complete = n == N_PAIRS
    primary = bool(gates_ok and complete and beats["zero"] and beats["equal_on"])
    added = bool(primary and beats["food"] and beats["smooth"])
    groups = {}
    for g_ in ARCHIVE:
        sub = [o for o in out if o["seed"] in g_["seeds"]]
        groups[g_["kind"]] = {"n": len(sub), "MAE_pp": {m: 100 * float(np.mean([o["err"][m] for o in sub]))
                                                        for m in names} if sub else {},
                              "sign_hits": {m: sum(o["sign_hit"][m] for o in sub) for m in names}}
    R_all = [o["R_X"] for o in out] + [o["R_Y"] for o in out]
    return {"rows": out, "noise_N": noise, "margin_M": M, "n_pairs": n,
            "MAE_frac": mae, "MAE_pp": {m: 100 * v for m, v in mae.items()},
            "threshold_beats_by_margin": beats,
            "primary_transfer": ("gate_failure" if not gates_ok or not complete
                                 else "pass" if primary else "fail"),
            "added_value_over_food_and_smooth": added,
            "sign_hits": {m: sum(o["sign_hit"][m] for o in out) for m in names},
            "sign_denominator": n, "resolved_pairs": sum(o["resolved"] for o in out),
            "g_misses": {m: sum(o["resolved"] and not o["sign_hit"][m] for o in out)
                         for m in names},
            "pair_wins_threshold_vs": {m: sum(o["threshold_wins_vs"][m] for o in out)
                                       for m in names if m != "threshold"},
            "g_negative": sum(o["g"] < -M for o in out),
            "g_positive": sum(o["g"] > M for o in out),
            "R_negative": sum(v < -M for v in R_all), "R_positive": sum(v > M for v in R_all),
            "R_states": len(R_all), "groups": groups}


def level_errors(state_rows) -> dict:
    """Per-state level check: |R - Rhat_model| vs |R - 0| (not part of the verdict)."""
    rows = [{"seed": r["seed"], "side": r["side"], "R": r["R"],
             **{f"err_{m}": abs(r["R"] - r[f"Rhat_{m}"]) for m in MODELS},
             "err_zero": abs(r["R"])} for r in state_rows]
    return {"rows": rows, "MAE_pp": {k: 100 * float(np.mean([r[k] for r in rows]))
                                     for k in [f"err_{m}" for m in MODELS] + ["err_zero"]}}


# ------------------------------- modes -------------------------------
def engine_hashes() -> dict:
    return {f: TF.sha256_file(f) for f in TF.ENGINE_FILES + ("study/threshold_flow/run_fixture.py",)}


def config_gates(env) -> dict:
    cfg, food = env["cfg"], env["food"]
    tf = json.loads(git_bytes("HEAD", TF_FROZEN_REL))
    import dataclasses
    return {"cfg_equals_threshold_flow": dataclasses.asdict(cfg) == tf["config"]["cfg"],
            "food_params_equal_threshold_flow":
                dataclasses.asdict(food) == tf["config"]["food_params"],
            "uptake_k_0.05": food.uptake == 0.05, "theta_0.3": food.threshold == 0.3,
            "gain_on_10_off_0": cfg.food_sense == 10.0 and env["off_cfg"].food_sense == 0.0,
            "transport_per_channel": cfg.genome_transport == "per_channel",
            "kappa_3": cfg.repulsion_kappa == 3.0,
            "engine_files_equal_threshold_flow_freeze": all(
                TF.sha256_file(f) == v for f, v in tf["engine_file_sha256"].items())}


def freeze() -> int:
    if FROZEN.exists():
        raise SystemExit(f"refusing to overwrite {FROZEN.relative_to(ROOT)}")
    t0 = time.time()
    inv, arrays = inventory()
    gates = inventory_gates(inv)
    log("inventory gates", gates)
    if not all(gates.values()):
        raise SystemExit("archive gate failure; fail closed, nothing written")
    env = TF.setup_engine()
    gates.update(config_gates(env))
    if not all(gates.values()):
        raise SystemExit(f"config gate failure {gates}; fail closed")
    blocked = TF.install_guard(env["nf"], env["nu"])
    rows, inputs = forecast_rows(env, inv, arrays)
    gates["device_roundtrip"] = all(i["device_roundtrip"] for i in inputs)
    gates["inputs_unchanged_by_forecast"] = all(
        state_digest(*a) == r["state_sha256"] for a, r in zip(arrays, inv))
    if not all(gates.values()):
        raise SystemExit(f"gate failure {gates}; fail closed")
    rec = {"schema": "reached-flow-frozen/1", "rows": rows,
           "pair_predictions": pair_predictions(rows), "inputs": inputs, "archive": inv,
           "gates": gates, "blocked_during_forecast": blocked,
           "engine_file_sha256": engine_hashes(),
           "git": {"head": git("rev-parse", "HEAD"), "dirty": bool(git("status", "--porcelain"))},
           "provenance": TF.jax_provenance(env["jax"]),
           "config": {"species": TR.SPECIES, "seed": TR.SEED, "transport": TR.TRANSPORT,
                      "kappa": TR.KAPPA, "food_sense_on": TR.FOOD_SENSE_ON,
                      "food_sense_off": 0.0, "light": "zero (seed 442 world, as threshold_flow)",
                      "k_uptake": env["food"].uptake, "theta": env["food"].threshold},
           "units": "fractions of the checkpoint food total (x100 = percentage points)",
           "wall_seconds": time.time() - t0}
    FROZEN.parent.mkdir(parents=True, exist_ok=True)
    FROZEN.write_text(json.dumps(rec, indent=1, sort_keys=True))
    for p in rec["pair_predictions"]:
        log(f"seed={p['seed']} " + " ".join(f"{m}={p[m]:.6e}" for m in MODELS))
    log("wall", rec["wall_seconds"])
    return 0


def measure(frozen_sha: str) -> int:
    t0 = time.time()
    if OUT.exists():
        raise SystemExit(f"refusing to overwrite {OUT.relative_to(ROOT)}")
    head, dirty = git("rev-parse", "HEAD"), git("status", "--porcelain")
    if head != frozen_sha or dirty:
        raise SystemExit(f"refusing: HEAD {head} != {frozen_sha} or dirty tree {dirty!r}")
    blob = git_bytes(frozen_sha, FROZEN_REL)
    if blob != FROZEN.read_bytes():
        raise SystemExit("frozen predictions differ from the frozen commit; fail closed")
    frozen = json.loads(blob)
    gates = {"frozen_commit_clean": True}
    inv, arrays = inventory()
    gates.update(inventory_gates(inv))
    gates["archive_matches_frozen"] = inv == frozen["archive"]
    gates["engine_files_unchanged"] = engine_hashes() == frozen["engine_file_sha256"]
    if not all(gates.values()):
        raise SystemExit(f"pre-measurement gate failure {gates}; fail closed")
    env = TF.setup_engine()
    gates.update(config_gates(env))
    cfg, off_cfg, step = env["cfg"], env["off_cfg"], env["step"]
    # forecast replay (pre-transport only) BEFORE any step in this process
    rows_re, inputs_re = forecast_rows(env, inv, arrays)
    gates["forecast_replay_bit_identical"] = rows_re == frozen["rows"]
    gates["input_and_flow_digests_match"] = inputs_re == frozen["inputs"]
    if not all(gates.values()):
        raise SystemExit(f"forecast/input replay or config mismatch {gates}; fail closed")
    t_first_step = time.time()
    meas = {}

    def arm(name, A, G, F, cfg_):
        t = time.time()
        s0 = state_digest(A, G, F)
        tot0 = float(A.sum() + F.sum())
        e, dc, A2, G2, F2 = step(A, G, F, cfg_)
        fin = bool(np.isfinite(A2).all() and np.isfinite(G2).all() and np.isfinite(F2).all()
                   and np.isfinite(e) and np.isfinite(dc))
        meas[name] = {"eaten": e, "decayed": dc, "eaten_frac": e / float(F.sum()),
                      "food_total": float(F.sum()), "finite": fin,
                      "state_sha256_0": s0, "inputs_unchanged": state_digest(A, G, F) == s0,
                      "state_sha256_1": state_digest(A2, G2, F2),
                      "mass_drift": abs(float(A2.sum() + F2.sum()) - tot0) / tot0,
                      "wall": time.time() - t}
        return meas[name]

    raw_rows, state_rows = [], []
    for r, (A, G, F), fr in zip(inv, arrays, frozen["rows"]):
        tag = f"{r['seed']}{r['side']}"
        on, off = arm(f"{tag}_on", A, G, F, cfg), arm(f"{tag}_off", A, G, F, off_cfg)
        raw_rows.append({"seed": r["seed"], "side": r["side"], "arm": r["arm"],
                         "state_sha256": r["state_sha256"], "food_total": on["food_total"],
                         "on": on["eaten_frac"], "off": off["eaten_frac"],
                         "eaten_on": on["eaten"], "eaten_off": off["eaten"],
                         "decayed_on": on["decayed"], "decayed_off": off["decayed"],
                         "next_state_sha256_on": on["state_sha256_1"],
                         "next_state_sha256_off": off["state_sha256_1"]})
        state_rows.append({"seed": r["seed"], "side": r["side"],
                           "R": on["eaten_frac"] - off["eaten_frac"],
                           **{f"Rhat_{m}": fr[m] for m in MODELS}})
    # controls on the first X start (seed 51 control); not samples
    A, G, F = arrays[0]
    RX0 = raw_rows[0]["on"] - raw_rows[0]["off"]
    rep = arm("51X_on_repeat", A, G, F, cfg)
    gates["repeat_bit_identical"] = all(rep[k] == meas["51X_on"][k] for k in
                                        ("eaten", "decayed", "state_sha256_1"))
    trans = []
    for s in TR.SHIFTS:
        As, Gs, Fs = np.roll(A, s, (1, 2)), np.roll(G, s, (1, 2)), np.roll(F, s, (0, 1))
        rr = (arm(f"51X_s{s[0]}{s[1]}_on", As, Gs, Fs, cfg)["eaten_frac"]
              - arm(f"51X_s{s[0]}{s[1]}_off", As, Gs, Fs, off_cfg)["eaten_frac"])
        trans.append({"shift": list(s), "R": rr, "delta_R": rr - RX0})
    e_on = step(A, G, np.zeros_like(F), cfg)[0]
    e_off = step(A, G, np.zeros_like(F), off_cfg)[0]
    gates["finite"] = all(m["finite"] for m in meas.values())
    gates["positive_totals"] = all(m["food_total"] > 0 for m in meas.values()) and all(
        float(a[0].sum()) > 0 for a in arrays)
    gates["inputs_unchanged_by_step"] = all(m["inputs_unchanged"] for m in meas.values())
    gates["conservation"] = all(m["mass_drift"] < TR.MASS_DRIFT_LIMIT for m in meas.values())
    gates["zero_food_noop"] = bool(e_on == 0.0 and e_off == 0.0)
    gates["eaten_bounds"] = all(0 <= m["eaten"] <= m["food_total"] * (1 + 1e-12)
                                for m in meas.values())
    gates["on_off_same_inputs"] = all(
        meas[f"{r['seed']}{r['side']}_on"]["state_sha256_0"]
        == meas[f"{r['seed']}{r['side']}_off"]["state_sha256_0"] == r["state_sha256"]
        for r in inv)
    gates["inputs_unmutated_after_all_steps"] = all(
        state_digest(*a) == r["state_sha256"] for a, r in zip(arrays, inv))
    noise = max([abs(t["delta_R"]) for t in trans] + [abs((rep["eaten_frac"] - raw_rows[0]["off"]) - RX0)])
    gates_ok = all(gates.values())
    pairs = []
    for i in range(0, len(raw_rows), 2):
        X, Y = raw_rows[i], raw_rows[i + 1]
        pp = frozen["pair_predictions"][i // 2]
        pairs.append({"seed": X["seed"], "X_on": X["on"], "X_off": X["off"],
                      "Y_on": Y["on"], "Y_off": Y["off"],
                      **{f"pred_{m}": pp[m] for m in MODELS}})
    sc = score(pairs, noise, gates_ok)
    rec = {"schema": "reached-flow-one-step/1", "rows": raw_rows, "score": sc, "gates": gates,
           "noise": noise, "controls": {"measurements": meas, "translations": trans,
                                        "repeat_first_X_on": rep,
                                        "zero_food": {"eaten_on": e_on, "eaten_off": e_off}},
           "level_errors": level_errors(state_rows),
           "frozen_sha": frozen_sha, "frozen_predictions_sha256": hashlib.sha256(blob).hexdigest(),
           "archive": inv, "provenance": TF.jax_provenance(env["jax"]),
           "timing": {"wall_seconds": time.time() - t0,
                      "seconds_before_first_step": t_first_step - t0},
           "units": "fractions of the checkpoint food total (x100 = percentage points)"}
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(rec, indent=1, sort_keys=True, default=str))
    for o in sc["rows"]:
        log(f"seed={o['seed']} g={o['g']:.6e} " + " ".join(
            f"{m}={o['pred'][m]:.6e}" for m in o["pred"]))
    log({k: v for k, v in sc.items() if k != "rows"})
    log("gates", gates)
    return 0 if gates_ok else 2


def main(argv) -> int:
    if "--inventory" in argv:
        inv, _ = inventory(with_arrays=False)
        for r in inv:
            log(r["seed"], r["side"], r["arm"], r["state_sha256"][:16], all(r["checks"].values()))
        log(inventory_gates(inv))
        return 0
    if "--freeze" in argv:
        return freeze()
    if "--measure" in argv:
        return measure(argv[argv.index("--measure") + 1])
    raise SystemExit(__doc__)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
