"""Blind independent checker for the reached-state one-step feeding forecast test.

Written from the frozen contract only (contract sha256 below). It never imports the
engine, JAX or the study runner and runs no simulation. NumPy and stdlib only.

Two parts:

  archive  Rebuild the 30 original archived checkpoints from pinned `git show` bytes and
           validate them: SHA256SUMS file hashes, meta state hashes (little endian C order
           A,G,F concatenation), step, history labels (gains and thresholds), dimensions,
           genome digest, no duplicates. Also records static settings parity against the
           current target configuration, known differences, and density / food / weight
           support. Writes a deterministic certificate (sorted keys, no clock, no paths).

  score    Offline scorer for the delivered files frozen/predictions.json and
           results/raw.json against the certificate. Integrity gates (checker owned) are
           reported separately from the scientific verdict, and runner asserted controls
           that this checker cannot re-execute are listed as external, unverified evidence.

Replay (repository root, pinned prefix from the contract):
  P="env -u PYTHONPATH OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 timeout 150s taskset -c 0 \
     uv run --offline --no-project --python 3.14.10 --with numpy==2.5.5 python -B"
  $P study/reached_flow/independent/check.py archive --out study/reached_flow/independent/archive_certificate.json
  $P study/reached_flow/independent/check.py score \
       --predictions study/reached_flow/frozen/predictions.json \
       --raw study/reached_flow/results/raw.json --out /tmp/score.json
  $P -m unittest study/reached_flow/independent/test_check.py   (or run the file directly)
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import math
import re
import subprocess
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
CERT_PATH = HERE / "archive_certificate.json"
CONTRACT_SHA256 = "2181cc5add8a7d316440319ac4920b151ee92777075d6686d0bbd0615fd91602"
BASE = "288df9ec2f94af9441f4ea3e760d3b6f2fbce59e"
GENOME_SHA256 = "c5f81ab67ae9b646e0d21f51684a42d94e1bbe8c73a97fbdc7b68e9acaa2f3cb"
GENOME_REL = "outputs/species/SPECIES_001_OSCILLIS_genome.json"
STEPS = 300_000
SHAPES = {"A": (3, 128, 128), "G": (9, 128, 128), "F": (128, 128)}
K_UPTAKE = 0.05
THETA = 0.3
BAND = (0.15, 0.45)
PRED_REL = "study/reached_flow/frozen/predictions.json"
RAW_REL = "study/reached_flow/results/raw.json"
MODELS = ("threshold", "food", "smooth")
BASELINES = ("zero", "equal_on")
FOOD_TOL = 1e-12          # relative tolerance on food_total and eaten / food_total recompute

# Closed pre-run list. X = history ended with sensing off, Y = ended with sensing on.
SOURCES = (
    {"group": "reversal", "seeds": (51, 52, 53, 54, 55),
     "commit": "39e9cbdc6f8241bb3a1377443e13842d97ce3b61",
     "root": "reversal/results/modal-51-55", "X": "control", "Y": "switch"},
    {"group": "pulse", "seeds": (56, 57, 58, 59, 60),
     "commit": "da3a140e24dab98c7e59b884ca49c6615e406f5a",
     "root": "pulse/results/modal-56-60", "X": "never", "Y": "always"},
    {"group": "density", "seeds": (61, 62, 63, 64, 65),
     "commit": BASE, "root": "density/results/modal-61-65",
     "X": "normal_off", "Y": "normal_on"},
)


def expected_order():
    out = []
    for src in SOURCES:
        for s in src["seeds"]:
            out += [(s, "X", src["X"], src["group"]), (s, "Y", src["Y"], src["group"])]
    return out


# ------------------------------- helpers -------------------------------
def sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def git_bytes(commit: str, rel: str, root: Path = ROOT) -> bytes:
    r = subprocess.run(["git", "show", f"{commit}:{rel}"], cwd=root, capture_output=True)
    if r.returncode != 0:
        raise FileNotFoundError(f"{commit[:12]}:{rel}: {r.stderr.decode().strip()}")
    return r.stdout


def git_ok(*args, root: Path = ROOT) -> bool:
    return subprocess.run(["git", *args], cwd=root, capture_output=True).returncode == 0


def state_digest(A, G, F) -> str:
    return sha(b"".join(np.ascontiguousarray(x, dtype="<f8").tobytes() for x in (A, G, F)))


def load_state(raw: bytes):
    z = np.load(io.BytesIO(raw), allow_pickle=False)
    keys = sorted(z.files)
    arrs = {k: z[k] for k in keys}
    return keys, arrs


def dh(a, k=K_UPTAKE, theta=THETA):
    """d/da of (1 - exp(-k a)) a^2 / (a^2 + theta^2), written independently."""
    a = np.asarray(a, np.float64)
    e = np.exp(-k * a)
    q = a * a + theta * theta
    return k * e * (a * a / q) + (1.0 - e) * (2.0 * a * theta * theta / (q * q))


def wstats(w, mass):
    """Mass weighted spread of a weight map over body sites."""
    m = mass.ravel()
    v = w.ravel()
    tot = m.sum()
    mu = float((m * v).sum() / tot)
    sd = float(math.sqrt(max(0.0, (m * (v - mu) ** 2).sum() / tot)))
    body = m > 1e-12
    return {"mass_mean": mu, "mass_cv": sd / abs(mu) if mu else None,
            "body_sites_unique": int(np.unique(v[body]).size),
            "q05_q50_q95_body": [float(x) for x in np.quantile(v[body], [0.05, 0.5, 0.95])]
            if body.any() else None}


def wcorr(u, v, mass):
    m = mass.ravel() / mass.sum()
    u, v = u.ravel(), v.ravel()
    du, dv = u - (m * u).sum(), v - (m * v).sum()
    den = math.sqrt((m * du * du).sum() * (m * dv * dv).sum())
    return float((m * du * dv).sum() / den) if den > 0 else None


def mass_quantiles(a, qs):
    """Density level below which a share q of body mass sits (mass weighted)."""
    v = np.sort(a.ravel())
    c = np.cumsum(v) / v.sum()
    return [float(v[min(int(np.searchsorted(c, q)), v.size - 1)]) for q in qs]


def support(A, F):
    a = A.sum(0)
    mass = a
    tot = float(mass.sum())
    lo, hi = BAND
    band = (a >= lo) & (a <= hi)
    wt = F * dh(a)
    wf = K_UPTAKE * F
    ws = K_UPTAKE * np.exp(-K_UPTAKE * a) * F
    fm = float(F.mean())
    return {
        "body_total": tot,
        "a_max": float(a.max()),
        "a_quantiles_mass_weighted": mass_quantiles(a, (0.1, 0.5, 0.9)),
        "mass_frac_below_theta": float(mass[a < THETA].sum() / tot),
        "mass_frac_above_theta": float(mass[a > THETA].sum() / tot),
        "mass_frac_near_theta_band": float(mass[band].sum() / tot),
        "sites_near_theta_band": int(band.sum()),
        "sites_above_theta": int((a > THETA).sum()),
        "sites_body_gt_1e-6": int((a > 1e-6).sum()),
        "food_total": float(F.sum()),
        "food_min": float(F.min()), "food_max": float(F.max()),
        "food_cv_sites": float(F.std() / fm) if fm else None,
        "food_cv_under_body": wstats(F, mass)["mass_cv"],
        "food_sites_positive": int((F > 0).sum()),
        "weights": {"threshold": wstats(wt, mass), "food": wstats(wf, mass),
                    "smooth": wstats(ws, mass)},
        "weight_corr_mass_weighted": {"threshold_food": wcorr(wt, wf, mass),
                                      "threshold_smooth": wcorr(wt, ws, mass),
                                      "food_smooth": wcorr(wf, ws, mass)},
    }


def parse_sums(text: str) -> dict:
    out = {}
    for line in text.splitlines():
        m = re.fullmatch(r"([0-9a-f]{64})  (\S.*)", line.strip())
        if m:
            out[m.group(2)] = m.group(1)
    return out


# ------------------------------- archive -------------------------------
def labels_ok(group: str, meta: dict, arm: str, side: str) -> tuple[bool, dict]:
    want_gain = 0 if side == "X" else 10
    if group == "reversal":
        g = meta.get("gain")
        lab = {"gain_order": g, "fork_step": meta.get("fork_step")}
        idx = 0 if arm == "control" else 1
        ok = g == [0, 10] and meta.get("fork_step") == 150_000 and g[idx] == want_gain
        return ok, lab
    if group == "pulse":
        arms, gains = meta.get("arms"), meta.get("gains")
        i = arms.index(arm) if isinstance(arms, list) and arm in arms else None
        lab = {"arms": arms, "gains": gains, "fork_step": meta.get("fork_step")}
        ok = i is not None and gains[i] == [want_gain, want_gain]
        return ok, lab
    arms, gains, thr = meta.get("arms"), meta.get("gains"), meta.get("thresholds")
    i = arms.index(arm) if isinstance(arms, list) and arm in arms else None
    lab = {"arms": arms, "gains": gains, "thresholds": thr}
    ok = i is not None and gains[i] == want_gain and thr[i] == THETA
    return ok, lab


def meta_state_hash(group: str, meta: dict, arm: str):
    if group == "reversal":
        idx = 0 if arm == "control" else 1
        return meta["end_sha256"][idx]
    return meta["sha256"][arm]


def validate_state(src: dict, seed: int, side: str, raw: bytes, meta_raw: bytes,
                   sums: dict) -> dict:
    arm = src[side]
    rel_npz = f"records/{seed}/{arm}.npz"
    rel_meta = f"records/{seed}/meta.json"
    meta = json.loads(meta_raw)
    keys, arrs = load_state(raw)
    checks = {}
    checks["keys_A_G_F"] = keys == ["A", "F", "G"]
    A, G, F = (arrs.get(k) for k in ("A", "G", "F"))
    checks["dtype_float64_le"] = all(x is not None and x.dtype.kind == "f" and x.dtype.itemsize == 8
                                     and x.dtype.byteorder in ("<", "=") for x in (A, G, F))
    checks["shapes"] = all(arrs.get(k) is not None and arrs[k].shape == s for k, s in SHAPES.items())
    if not (checks["keys_A_G_F"] and checks["shapes"]):
        return {"seed": seed, "side": side, "arm": arm, "checks": checks, "ok": False}
    A, G, F = (np.asarray(x, np.float64) for x in (A, G, F))
    st = state_digest(A, G, F)
    lok, lab = labels_ok(src["group"], meta, arm, side)
    checks["finite"] = bool(np.isfinite(A).all() and np.isfinite(G).all() and np.isfinite(F).all())
    checks["A_nonneg"] = bool((A >= 0).all())
    checks["F_nonneg"] = bool((F >= 0).all())
    checks["positive_totals"] = bool(A.sum() > 0 and F.sum() > 0)
    checks["sums_npz"] = sums.get(rel_npz) == sha(raw)
    checks["sums_meta"] = sums.get(rel_meta) == sha(meta_raw)
    checks["meta_state_hash"] = meta_state_hash(src["group"], meta, arm) == st
    checks["meta_seed"] = meta.get("seed") == seed
    checks["meta_species"] = meta.get("species") == "SPECIES_001_OSCILLIS"
    checks["meta_genome"] = meta.get("genome_sha256") == GENOME_SHA256
    checks["meta_steps_300000"] = meta.get("steps") == STEPS
    checks["history_labels"] = lok
    return {"seed": seed, "side": side, "arm": arm, "group": src["group"],
            "commit": src["commit"], "path": f"{src['root']}/{rel_npz}",
            "file_sha256": sha(raw), "meta_sha256": sha(meta_raw), "state_sha256": st,
            "food_total": float(F.sum()), "step": meta.get("steps"), "labels": lab,
            "checks": checks, "ok": all(checks.values()), "support": support(A, F)}


def static_parity(root: Path = ROOT) -> dict:
    """Settings parity read from source text at the base commit (no engine import)."""
    tr = git_bytes(BASE, "study/triple_response/run_fixture.py", root).decode()
    nu = git_bytes(BASE, "engine/nutrient.py", root).decode()
    tf = git_bytes(BASE, "study/threshold_flow/run_fixture.py", root).decode()

    def const(txt, name):
        m = re.search(rf"^{name}\s*=\s*(.+?)\s*(#.*)?$", txt, re.M)
        return m.group(1) if m else None

    def field(name):
        m = re.search(rf"^\s+{name}:\s*\w+\s*=\s*([^\s#]+)", nu, re.M)
        return m.group(1) if m else None

    target = {"SPECIES": const(tr, "SPECIES"), "SEED": const(tr, "SEED"),
              "TRANSPORT": const(tr, "TRANSPORT"), "KAPPA": const(tr, "KAPPA"),
              "FOOD_SENSE_ON": const(tr, "FOOD_SENSE_ON"), "N_TORUS": const(tr, "N_TORUS"),
              "Food.uptake": field("uptake"), "Food.threshold": field("threshold"),
              "threshold_flow_uses_off_cfg_food_sense_0": "food_sense=0.0" in tf,
              "threshold_flow_light_zero_assert": "light must be zero" in tf}
    want = {"SPECIES": '"SPECIES_001_OSCILLIS"', "SEED": "442", "TRANSPORT": '"per_channel"',
            "KAPPA": "3.0", "FOOD_SENSE_ON": "10.0", "N_TORUS": "128",
            "Food.uptake": "0.05", "Food.threshold": "0.3",
            "threshold_flow_uses_off_cfg_food_sense_0": True,
            "threshold_flow_light_zero_assert": True}
    genome_now = sha(git_bytes(BASE, GENOME_REL, root))
    rev = git_bytes(SOURCES[0]["commit"], "reversal/run.py", root).decode()
    blobs = {}
    for f in ("engine/neural_field.py", "engine/nutrient.py", "scripts/food_selection.py",
              GENOME_REL):
        blobs[f] = {}
        for label, c in (("reversal", SOURCES[0]["commit"]), ("pulse", SOURCES[1]["commit"]),
                         ("base", BASE)):
            try:
                blobs[f][label] = sha(git_bytes(c, f, root))
            except FileNotFoundError:
                blobs[f][label] = None
    hist = {"reversal_run_per_channel_kappa3": 'transport="per_channel", kappa=3.0' in rev,
            "reversal_run_food_sense_10": '"food_sense": 10.0' in rev}
    return {"target_text": target, "target_ok": {k: target[k] == v for k, v in want.items()},
            "genome_base_sha256": genome_now, "genome_matches_meta": genome_now == GENOME_SHA256,
            "historical_text": hist,
            "source_blob_sha256": blobs,
            "same_across_commits": {f: len(set(v.values())) == 1 for f, v in blobs.items()}}


DIFFERENCES = [
    "Historical endpoints were produced on one A100 with JAX 0.11.1 float64; new counterfactuals "
    "use current CPU JAX x64. Arrays are used as archived; only the current engine is stepped.",
    "Historical runs were built with world seeds 51..65; the target configuration is seed 442. "
    "Seed affects World construction (spawn); the checker cannot verify by itself that seed "
    "does not change params, light or kernels (runner must show controller parity).",
    "engine/nutrient.py and scripts/food_selection.py blobs differ between the historical "
    "commits and base (uptake helper inlined, mutation helpers and genome_data kwarg removed "
    "on base); engine/neural_field.py and the genome file are byte identical (see blob table).",
    "Pairs share history within seed: reversal X/Y share the first 150000 steps, pulse share "
    "the first 1000, density share the initial state. Pairs are not independent and the "
    "three groups are not triple matched; 15 contrasts from three sets of 5.",
    "Source commits 39e9cbdc and da3a140e are private, local only and not ancestors of base; "
    "density archive is in base. Provenance is local git object identity only.",
    "No step counter is stored in the npz; step is taken from meta.steps (300000).",
]


def build_certificate(root: Path = ROOT) -> dict:
    states, errors = [], []
    for src in SOURCES:
        sums = parse_sums(git_bytes(src["commit"], f"{src['root']}/SHA256SUMS", root).decode())
        for seed in src["seeds"]:
            meta_raw = git_bytes(src["commit"], f"{src['root']}/records/{seed}/meta.json", root)
            for side in ("X", "Y"):
                raw = git_bytes(src["commit"], f"{src['root']}/records/{seed}/{src[side]}.npz", root)
                r = validate_state(src, seed, side, raw, meta_raw, sums)
                if not r["ok"]:
                    errors.append(f"{seed}{side}: " + ",".join(k for k, v in r["checks"].items() if not v))
                states.append(r)
    st = [r.get("state_sha256") for r in states]
    fs = [r.get("file_sha256") for r in states]
    parity = static_parity(root)
    agg = {}
    for key in ("mass_frac_below_theta", "mass_frac_near_theta_band", "mass_frac_above_theta",
                "food_cv_under_body"):
        v = [r["support"][key] for r in states if "support" in r]
        agg[key] = {"min": min(v), "median": float(np.median(v)), "max": max(v)}
    cw = [r["support"]["weight_corr_mass_weighted"]["threshold_food"] for r in states if "support" in r]
    agg["corr_threshold_food"] = {"min": min(cw), "median": float(np.median(cw)), "max": max(cw)}
    gates = {
        "n_states_30": len(states) == 30,
        "all_states_ok": all(r["ok"] for r in states),
        "unique_state_sha256": len(set(st)) == 30,
        "unique_file_sha256": len(set(fs)) == 30,
        "order_matches_closed_list": [(r["seed"], r["side"], r["arm"], r.get("group"))
                                      for r in states] == expected_order(),
        "target_config_text": all(parity["target_ok"].values()),
        "genome_matches_meta": parity["genome_matches_meta"],
        "historical_per_channel_kappa3_text": all(parity["historical_text"].values()),
    }
    return {"contract_sha256": CONTRACT_SHA256, "base": BASE, "gates": gates,
            "all_gates": all(gates.values()), "errors": errors, "states": states,
            "parity": parity, "support_summary": agg, "differences": DIFFERENCES,
            "theta_band": list(BAND), "k_uptake": K_UPTAKE, "theta": THETA}


def _native(o):
    if isinstance(o, np.bool_):
        return bool(o)
    if isinstance(o, np.integer):
        return int(o)
    if isinstance(o, np.floating):
        return float(o)
    raise TypeError(f"not JSON serializable: {type(o).__name__}")


def dumps(obj) -> str:
    return json.dumps(obj, sort_keys=True, indent=1, allow_nan=False, default=_native) + "\n"


# ------------------------------- scorer -------------------------------
def _num(x) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def _fin(x) -> bool:
    return _num(x) and math.isfinite(x)


def _close(a, b, rel=FOOD_TOL):
    return _fin(a) and _fin(b) and abs(a - b) <= rel * max(abs(a), abs(b), 1e-300)


def sgn(x, M):
    return 0 if abs(x) <= M else (1 if x > 0 else -1)


def score_rows(P, Rw, groups, M):
    """P, Rw: lists of 30 prediction / raw rows (validated). Returns scientific summary."""
    pairs = []
    for i in range(0, 30, 2):
        px, py, rx, ry = P[i], P[i + 1], Rw[i], Rw[i + 1]
        RX, RY = rx["on"] - rx["off"], ry["on"] - ry["off"]
        g = RY - RX
        pred = {m: py[m] - px[m] for m in MODELS}
        pred["zero"] = 0.0
        pred["equal_on"] = -(ry["off"] - rx["off"])
        err = {m: abs(g - v) for m, v in pred.items()}
        pairs.append({"seed": px["seed"], "group": groups[i], "R_X": RX, "R_Y": RY, "g": g,
                      "g_resolved": abs(g) > M, "pred": pred, "err": err,
                      "sign_hit": {m: bool(abs(g) > M and v != 0 and np.sign(v) == np.sign(g))
                                   for m, v in pred.items()}})
    allm = MODELS + BASELINES

    def mae(ps):
        return {m: float(np.mean([p["err"][m] for p in ps])) for m in allm}

    def verdicts(mm):
        prim = all(mm[b] - mm["threshold"] > M for b in BASELINES)
        added = prim and all(mm[b] - mm["threshold"] > M for b in ("food", "smooth"))
        return prim, added

    MAE = mae(pairs)
    prim, added = verdicts(MAE)
    margins = {b: MAE[b] - MAE["threshold"] for b in BASELINES + ("food", "smooth")}
    loo = []
    for j in range(15):
        mm = mae([p for k, p in enumerate(pairs) if k != j])
        pj, aj = verdicts(mm)
        loo.append({"drop_seed": pairs[j]["seed"], "primary": pj, "added": aj,
                    "margins": {b: mm[b] - mm["threshold"] for b in BASELINES + ("food", "smooth")}})
    wins = {}
    for b in BASELINES + ("food", "smooth"):
        d = [p["err"][b] - p["err"]["threshold"] for p in pairs]
        wins[b] = {"threshold_better_by_gt_M": sum(x > M for x in d),
                   "worse_by_gt_M": sum(x < -M for x in d), "within_M": sum(abs(x) <= M for x in d)}
    by_group = {}
    for grp in dict.fromkeys(groups[::2]):
        ps = [p for p in pairs if p["group"] == grp]
        gm = mae(ps)
        by_group[grp] = {"n": len(ps), "MAE_pp": {m: 100 * v for m, v in gm.items()},
                         "primary_rule_within_group": verdicts(gm)[0],
                         "sign_hits_threshold": sum(p["sign_hit"]["threshold"] for p in ps),
                         "g_negative": sum(p["g"] < -M for p in ps),
                         "g_positive": sum(p["g"] > M for p in ps)}
    R = [r["on"] - r["off"] for r in Rw]
    level = {}
    for m in MODELS:
        e = [abs(R[i] - P[i][m]) for i in range(30)]
        level[m] = {"MAE_pp": 100 * float(np.mean(e)),
                    "states_better_than_zero_by_gt_M": sum(e[i] < abs(R[i]) - M for i in range(30)),
                    "per_state_abs_err_pp": [100 * x for x in e]}
    level["zero"] = {"MAE_pp": 100 * float(np.mean(np.abs(R)))}
    misses = {}
    for m in allm:
        misses[m] = {"hits": sum(p["sign_hit"][m] for p in pairs),
                     "g_unresolved": sum(not p["g_resolved"] for p in pairs),
                     "wrong_sign": int(sum(bool(p["g_resolved"] and p["pred"][m] != 0 and
                                                np.sign(p["pred"][m]) != np.sign(p["g"]))
                                           for p in pairs)),
                     "zero_pred_on_resolved": sum(p["g_resolved"] and p["pred"][m] == 0
                                                  for p in pairs),
                     "denominator": 15}
    return {"margin_M": M, "MAE_frac": MAE, "MAE_pp": {m: 100 * v for m, v in MAE.items()},
            "margins_vs_threshold_frac": margins,
            "primary_transfer_rule": prim, "added_value_rule": added,
            "sign": misses, "pairs": pairs, "wins_descriptive": wins, "by_group": by_group,
            "R_states": {"negative": sum(x < -M for x in R), "positive": sum(x > M for x in R),
                         "within_M": sum(abs(x) <= M for x in R), "n": 30},
            "g_pairs": {"negative": sum(p["g"] < -M for p in pairs),
                        "positive": sum(p["g"] > M for p in pairs),
                        "within_M": sum(abs(p["g"]) <= M for p in pairs)},
            "level_errors": level,
            "loo_descriptive": {"primary_holds": sum(x["primary"] for x in loo),
                                "added_holds": sum(x["added"] for x in loo), "n": 15,
                                "min_margin": {b: min(x["margins"][b] for x in loo)
                                               for b in BASELINES + ("food", "smooth")},
                                "rows": loo}}


def check_delivery(pred_bytes: bytes, raw_bytes: bytes, cert: dict, repo: Path | None = None) -> dict:
    gates, notes = {}, []
    try:
        pred = json.loads(pred_bytes)
        raw = json.loads(raw_bytes)
    except Exception as e:  # noqa: BLE001
        return {"integrity_ok": False, "gates": {"json_parse": False}, "notes": [str(e)],
                "verdict": "gate_failure"}
    order = expected_order()
    cs = cert["states"]
    P = pred.get("rows") if isinstance(pred, dict) else None
    Rw = raw.get("rows") if isinstance(raw, dict) else None
    gates["pred_rows_30"] = isinstance(P, list) and len(P) == 30 and all(isinstance(r, dict) for r in P)
    gates["raw_rows_30"] = isinstance(Rw, list) and len(Rw) == 30 and all(isinstance(r, dict) for r in Rw)
    if not (gates["pred_rows_30"] and gates["raw_rows_30"]):
        return {"integrity_ok": False, "gates": gates, "notes": notes, "verdict": "gate_failure"}
    pk = ("seed", "side", "arm", "file_sha256", "state_sha256", "food_total") + MODELS
    rk = ("seed", "side", "arm", "state_sha256", "food_total", "on", "off", "eaten_on", "eaten_off")
    gates["pred_schema"] = all(all(k in r for k in pk) for r in P)
    gates["raw_schema"] = (all(all(k in r for k in rk) for r in Rw) and
                           all(k in raw for k in ("frozen_predictions_sha256", "frozen_sha",
                                                  "gates", "noise", "score", "controls")))
    if not (gates["pred_schema"] and gates["raw_schema"]):
        return {"integrity_ok": False, "gates": gates, "notes": notes, "verdict": "gate_failure"}
    gates["pred_order"] = [(r["seed"], r["side"], r["arm"]) for r in P] == [o[:3] for o in order]
    gates["raw_order"] = [(r["seed"], r["side"], r["arm"]) for r in Rw] == [o[:3] for o in order]
    gates["pred_identity_vs_archive"] = all(
        r["file_sha256"] == c["file_sha256"] and r["state_sha256"] == c["state_sha256"] and
        r["seed"] == c["seed"] and r["side"] == c["side"] and r["arm"] == c["arm"]
        for r, c in zip(P, cs))
    gates["raw_identity_vs_archive"] = all(
        r["state_sha256"] == c["state_sha256"] and r["seed"] == c["seed"] and
        r["side"] == c["side"] and r["arm"] == c["arm"] for r, c in zip(Rw, cs))
    gates["food_total_matches_archive"] = all(
        _close(r["food_total"], c["food_total"]) and _close(w["food_total"], c["food_total"])
        for r, w, c in zip(P, Rw, cs))
    gates["unique_states"] = len({r["state_sha256"] for r in P}) == 30
    gates["pred_finite"] = all(_fin(r[m]) for r in P for m in MODELS)
    vec = {m: [r[m] for r in P] for m in MODELS} if gates["pred_finite"] else {}
    gates["pred_nondegenerate"] = bool(vec) and all(len(set(v)) > 1 for v in vec.values()) and \
        vec["threshold"] != vec["food"] and vec["threshold"] != vec["smooth"] and vec["food"] != vec["smooth"]
    num = ("on", "off", "eaten_on", "eaten_off", "food_total")
    gates["raw_finite"] = all(_fin(r[k]) for r in Rw for k in num) and _fin(raw["noise"])
    if not gates["raw_finite"]:
        return {"integrity_ok": False, "gates": gates, "notes": notes, "verdict": "gate_failure"}
    gates["eaten_bounds"] = all(0 < r["eaten_on"] <= r["food_total"] and
                                0 < r["eaten_off"] <= r["food_total"] for r in Rw)
    gates["positive_totals"] = all(r["food_total"] > 0 for r in Rw)
    gates["on_off_recomputed_from_eaten"] = all(
        _close(r["on"], r["eaten_on"] / r["food_total"]) and
        _close(r["off"], r["eaten_off"] / r["food_total"]) for r in Rw)
    gates["noise_nonnegative"] = raw["noise"] >= 0
    gates["on_differs_from_off_every_state"] = all(r["eaten_on"] != r["eaten_off"] for r in Rw)
    # coupled baselines / swapped histories: each pair needs its own off and on outcomes
    gates["no_coupled_controls_within_pair"] = all(
        Rw[i]["eaten_off"] != Rw[i + 1]["eaten_off"] and Rw[i]["eaten_on"] != Rw[i + 1]["eaten_on"]
        for i in range(0, 30, 2))
    gates["no_duplicate_outcome_rows"] = len({(r["eaten_on"], r["eaten_off"]) for r in Rw}) == 30
    gates["R_nondegenerate"] = len({r["on"] - r["off"] for r in Rw}) > 1
    # frozen digest binding
    gates["frozen_digest_binding"] = raw["frozen_predictions_sha256"] == sha(pred_bytes)
    rg = raw["gates"]
    gates["runner_gates_named_booleans_all_true"] = (isinstance(rg, dict) and len(rg) > 0 and
                                                     all(v is True for v in rg.values()))
    repo_check = "not_verified_no_repo"
    if repo is not None:
        fz = raw["frozen_sha"]
        try:
            same = git_bytes(fz, PRED_REL, repo) == pred_bytes
            raw_absent = not git_ok("cat-file", "-e", f"{fz}:{RAW_REL}", root=repo)
            gates["frozen_commit_has_identical_predictions"] = same
            gates["frozen_commit_has_no_raw"] = raw_absent
            repo_check = "verified"
        except FileNotFoundError as e:
            gates["frozen_commit_has_identical_predictions"] = False
            notes.append(str(e))
            repo_check = "failed"
    integrity = all(gates.values())
    groups = [o[3] for o in order]
    M = max(1e-12, 20.0 * raw["noise"])
    sci = score_rows(P, Rw, groups, M)
    verdict = ("gate_failure" if not integrity else
               ("pass" if sci["primary_transfer_rule"] else "fail"))
    external = sorted(rg) if isinstance(rg, dict) else []
    return {"integrity_ok": integrity, "gates": gates,
            "failed_gates": sorted(k for k, v in gates.items() if not v),
            "frozen_commit_check": repo_check,
            "external_unverified_runner_gates": external,
            "external_note": ("Runner gates (repeat bit identity, shifts, zero food, mass drift, "
                              "device roundtrip, engine unchanged, forecast guard, noise N) are "
                              "runner asserted; this checker does not re-execute the engine."),
            "verdict": verdict,
            "added_value": bool(integrity and sci["added_value_rule"]),
            "science": sci, "noise_N": raw["noise"], "notes": notes,
            "runner_score_keys": sorted(raw["score"]) if isinstance(raw["score"], dict) else None}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("archive")
    a.add_argument("--out")
    s = sub.add_parser("score")
    s.add_argument("--predictions", required=True)
    s.add_argument("--raw", required=True)
    s.add_argument("--cert", default=str(CERT_PATH))
    s.add_argument("--repo", default=str(ROOT), help="'' to skip git binding check")
    s.add_argument("--out")
    args = ap.parse_args(argv)
    if args.cmd == "archive":
        cert = build_certificate()
        txt = dumps(cert)
        if args.out:
            Path(args.out).write_text(txt)
        print(json.dumps({"all_gates": cert["all_gates"], "gates": cert["gates"],
                          "errors": cert["errors"], "certificate_sha256": sha(txt.encode()),
                          "support_summary": cert["support_summary"],
                          "same_across_commits": cert["parity"]["same_across_commits"]},
                         sort_keys=True, indent=1))
        return 0 if cert["all_gates"] else 1
    cert = json.loads(Path(args.cert).read_text())
    if not cert.get("all_gates"):
        print("archive certificate does not pass its gates", file=sys.stderr)
        return 2
    res = check_delivery(Path(args.predictions).read_bytes(), Path(args.raw).read_bytes(), cert,
                         Path(args.repo) if args.repo else None)
    txt = dumps(res)
    if args.out:
        Path(args.out).write_text(txt)
    sci = res.get("science", {})
    print(json.dumps({"verdict": res["verdict"], "integrity_ok": res["integrity_ok"],
                      "failed_gates": res.get("failed_gates"), "added_value": res.get("added_value"),
                      "MAE_pp": sci.get("MAE_pp"), "margin_M": sci.get("margin_M"),
                      "frozen_commit_check": res.get("frozen_commit_check")}, sort_keys=True, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
