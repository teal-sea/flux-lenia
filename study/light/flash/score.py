"""Offline scorer for the timed uniform flash lane.

    python -m study.light.flash.score --input RUNDIR --out NEWDIR

No JAX: NumPy/SciPy/Pillow only. Checks completeness, inputs, conservation
and matched-state determinism; computes displacement, signed turns, phase
shift classification, fission, cohesion and pair separation; emits
summary.json, RESULT.md and figure.png. Exit 0 for a valid null, 2 for
missing/broken plumbing, 3 for invalid data.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import sys

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage

from study.light.flash import common as C

EXIT_OK, EXIT_PLUMBING, EXIT_INVALID = 0, 2, 3


# ================================================================ case metrics
def final_vec(acc: np.ndarray, window_steps: int, stride: int) -> np.ndarray:
    """Net displacement over the final window, from sampled accumulators."""
    k = max(1, window_steps // stride)
    k = min(k, len(acc) - 1)
    return acc[-1] - acc[-1 - k]


def track_extent(tracks: list[np.ndarray]) -> tuple:
    pts = np.concatenate(tracks)
    lo = pts.min(axis=0)
    hi = pts.max(axis=0)
    span = np.maximum(hi - lo, 8.0)
    return lo, hi, span


def min_shift_rmsd(flash: np.ndarray, dark: np.ndarray,
                   start_i: int, max_shift: int) -> tuple:
    """Best time-aligned RMSD of the flash track against the dark track.
    Returns (min_rmsd, best_shift). A small value means the flash trajectory
    is just the dark trajectory shifted in time (phase shift, not steering)."""
    n = len(flash)
    best_r, best_s = math.inf, 0
    for s in range(-max_shift, max_shift + 1):
        i = np.arange(start_i, n)
        j = i + s
        if np.any(j < 0) or np.any(j >= len(dark)):
            i, j = i[(j >= 0) & (j < len(dark))], j[(j >= 0) & (j < len(dark))]
        if len(i) < 2:
            continue
        d = flash[i] - dark[j]
        r = float(np.sqrt(np.mean(np.sum(d ** 2, axis=1))))
        if r < best_r:
            best_r, best_s = r, s
    return best_r, best_s


def wrap_label(mask: np.ndarray) -> np.ndarray:
    """ndimage.label with TOROIDAL connectivity. Plain labels first, then any
    two labels with pixels on opposite edges in the same column/row are
    unioned (those pixels are 4-neighbours on the torus); the label map is
    remapped through the union-find roots."""
    m = np.asarray(mask, dtype=bool)
    lab, _ = ndimage.label(m)
    n = int(lab.max())
    parent = list(range(n + 1))

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a, b):
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[max(ra, rb)] = min(ra, rb)

    if m.shape[0] > 1:
        for j in np.nonzero(m[0] & m[-1])[0]:
            union(int(lab[0, j]), int(lab[-1, j]))
    if m.shape[1] > 1:
        for i in np.nonzero(m[:, 0] & m[:, -1])[0]:
            union(int(lab[i, 0]), int(lab[i, -1]))
    roots = np.array([find(i) for i in range(n + 1)])
    return roots[lab]


def sig_components(img: np.ndarray, channel: int) -> int:
    """Significant (>= FISSION_MIN_FRAC of the channel's mass) torus-joined
    components of one frame channel (RGB: 0=dye0, 1=dye1, 2=mass)."""
    v = np.asarray(img)[..., channel].astype(np.float64)
    mx = float(v.max())
    if mx <= 0.0:
        return 0
    mask = v > max(C.FISSION_THR * mx, 1.0)
    if not mask.any():
        return 0
    lab = wrap_label(mask)
    ids = np.unique(lab[lab > 0])
    tot = float(v[mask].sum())
    sig = sum(1 for i in ids
              if float(v[lab == i].sum()) / max(tot, 1e-9) >= C.FISSION_MIN_FRAC)
    return max(sig, 1)


def classify_arm(arm: dict) -> str:
    if arm.get("fission"):
        return "fission"
    if not arm["valid_motion"]:
        return "no_motion" if arm["dark_ok"] else "dark_immobile"
    if arm["time_shifted"]:
        return "time_shift"
    return "persistent_turn" if abs(arm["turn_deg"]) >= C.MIN_TURN_DEG \
        else "persistent_small"


def score_case(meta, series, init, frames, dark_by_start, pair_dark):
    """All per-case metrics + validity. Returns (metrics, errors)."""
    errs = []
    cid = meta["case_id"]
    t = series[:, 0]
    mass = series[:, 1]
    if not np.all(np.isfinite(series)):
        errs.append(f"{cid}: non-finite series")
    m0 = float(init["A0"].sum())
    if abs(meta["mass_0"] - m0) > 1e-6 * m0:
        errs.append(f"{cid}: mass_0 mismatch meta={meta['mass_0']} init={m0}")
    if np.max(np.abs(mass - m0)) > C.MASS_TOL * m0:
        errs.append(f"{cid}: mass drift {np.max(np.abs(mass - m0)) / m0:.2e}")
    d0 = init["D0"].sum(axis=(1, 2))
    for ch in (0, 1):
        col = series[:, 2 + ch]
        if np.max(np.abs(col - d0[ch])) > C.MASS_TOL * max(d0[ch], 1e-9):
            errs.append(f"{cid}: dye{ch} drift")
    if C.digest_array(init["A0"]) != meta["init_A_digest"]:
        errs.append(f"{cid}: init A digest mismatch")
    if C.digest_array(init["D0"]) != meta["init_D_digest"]:
        errs.append(f"{cid}: init D digest mismatch")
    # steps present: the recorded series must carry the full step grid and
    # the frames the full cadence, and each record its wall time
    expect_t = np.arange(int(meta["sample_every"]), int(meta["horizon"]) + 1,
                         int(meta["sample_every"]))
    if not np.array_equal(t.astype(np.int64), expect_t):
        errs.append(f"{cid}: step grid mismatch "
                    f"({t[0]:.0f}..{t[-1]:.0f} stride {meta['sample_every']})")
    expect_f = list(range(0, int(meta["horizon"]) + 1,
                          int(meta["frame_every"])))
    if [s for s, _ in frames] != expect_f:
        errs.append(f"{cid}: frame steps {[s for s, _ in frames]} != {expect_f}")
    if meta.get("wall_s") is None:
        errs.append(f"{cid}: wall_s missing")

    stride = int(meta["sample_every"])
    win = int(meta["measure_window"])
    acc0 = series[:, 6:8]
    acc1 = series[:, 8:10]
    disp0 = float(np.linalg.norm(final_vec(acc0, win, stride)))
    rg0 = series[:, 4]

    out = {
        "case_id": cid, "kind": meta["kind"], "start_id": meta["start_id"],
        "arm": meta["arm"], "schedule": meta["schedule"],
        "horizon": meta["horizon"], "mass_0": m0,
        "disp0": disp0, "rg0_mean": float(rg0[len(rg0) // 2:].mean()),
        "frames": [int(s) for s, _ in frames],
    }

    # fission over the measurement window (frames inside the final window).
    # Pairs: each DYE image (red = body 0, green = body 1) must stay intact;
    # two healthy separated bodies are NOT fission. Solitary: mass (blue).
    def _fis(img):
        if meta["kind"] == "pair":
            c0, c1 = sig_components(img, 0), sig_components(img, 1)
            return max(c0, c1), [c0, c1]
        return sig_components(img, 2), None

    fsteps = [s for s, img in frames if s > meta["horizon"] - win]
    counts = [_fis(img)[0] for s, img in frames if s in fsteps]
    out["fission"] = bool(counts and max(counts) > 1)
    out["fission_frames"] = fsteps
    allf = [_fis(img) for _, img in frames]
    out["fission_anywhere"] = max(f for f, _ in allf) > 1
    if meta["kind"] == "pair":
        out["dye_components_final"] = allf[-1][1]

    if meta["kind"] == "solitary":
        dark = dark_by_start.get(meta["start_id"])
        v_arm = final_vec(acc0, win, stride)
        out["dark_ok"] = bool(dark is not None and dark["disp0"] >= C.DARK_DISP_FLOOR)
        out["valid_motion"] = disp0 >= C.MIN_DISP
        out["onset"] = meta["schedule"][0] if meta["schedule"] else None
        if dark is not None:
            out["disp_vs_dark"] = round(disp0 - dark["disp0"], 3)
        if dark is not None:
            out["turn_deg"] = C.signed_angle_deg(dark["vec"], v_arm)
            onset = meta["schedule"][0] if meta["schedule"] else 0
            if meta["arm"] == "sustained":
                start_i = onset // stride
            else:
                start_i = (onset + (meta["schedule"][1] if meta["schedule"]
                                    else 0)) // stride
            start_i = int(min(max(start_i, 1), len(acc0) - 2))
            r, s = min_shift_rmsd(acc0 - acc0[0],
                                  dark["acc0"] - dark["acc0"][0],
                                  start_i, C.PHASE_SHIFT_RANGE)
            out["shift_rmsd"], out["shift_best"] = round(r, 3), s
            out["time_shifted"] = bool(r <= C.PHASE_SHIFT_TOL)
        else:
            out["turn_deg"] = None
            out["time_shifted"] = None
        out["class"] = classify_arm(out) if dark is not None else "no_dark"
    else:
        sep = C.toro_sep(acc0, acc1, 128)
        out["sep_final"] = float(sep[-1])
        out["sep_mean_final"] = float(sep[-win // stride:].mean())
        v1 = final_vec(acc1, win, stride)
        out["disp1"] = float(np.linalg.norm(v1))
        out["sep_series"] = [round(float(x), 2) for x in sep]
        pd = pair_dark
        if pd is not None:
            out["dsep_final"] = round(out["sep_final"] - pd["sep_final"], 3)
            out["dsep_mean"] = round(out["sep_mean_final"] -
                                     pd["sep_mean_final"], 3)
            out["dark_ok"] = True
            out["valid_motion"] = disp0 >= C.MIN_DISP and out["disp1"] >= C.MIN_DISP
            out["turn_deg"] = None
            out["time_shifted"] = None
            out["class"] = ("fission" if out["fission"] else
                            ("converge" if out["dsep_final"] <= -C.SEP_DELTA else
                             "diverge" if out["dsep_final"] >= C.SEP_DELTA
                             else "null_effect"))
        else:
            out["dark_ok"] = out["valid_motion"] = None
            out["class"] = "pair_dark"
    return out, errs


# ================================================================ aggregation
def aggregate(metrics: list[dict]) -> dict:
    sol = [m for m in metrics if m["kind"] == "solitary"]
    starts = sorted({m["start_id"] for m in sol})
    valid_starts = {s for s in starts
                    if any(m["arm"] == "dark" and m["disp0"] >= C.DARK_DISP_FLOOR
                           for m in sol if m["start_id"] == s)}
    per_start = {}
    starts_with_both, onset_pairs = [], []
    right_starts, left_starts = set(), set()
    for s in starts:
        arms = [m for m in sol if m["start_id"] == s]
        dark = next((m for m in arms if m["arm"] == "dark"), None)

        def _wins(m):
            # ONLY flash arms earn turns; sustained is reported separately
            return (m["arm"] == "flash" and m["start_id"] in valid_starts
                    and m.get("valid_motion") and not m.get("fission")
                    and m.get("class") == "persistent_turn")

        right = [m for m in arms if _wins(m) and m["turn_deg"] >= C.MIN_TURN_DEG]
        left = [m for m in arms if _wins(m) and m["turn_deg"] <= -C.MIN_TURN_DEG]
        if right:
            right_starts.add(s)
        if left:
            left_starts.add(s)
        both = None
        if right and left:            # both signs within the SAME start
            r_on = max(right, key=lambda m: m["turn_deg"])["schedule"][0]
            l_on = min(left, key=lambda m: m["turn_deg"])["schedule"][0]
            both = [r_on, l_on]
            starts_with_both.append(s)
            onset_pairs.append((r_on, l_on))
        per_start[s] = {
            "dark_disp": round(dark["disp0"], 2) if dark else None,
            "dark_valid": s in valid_starts,
            "max_abs_turn_deg": round(max(
                (abs(m["turn_deg"]) for m in arms if m.get("turn_deg") is not None),
                default=0.0), 2),
            "n_valid_arms": len([m for m in arms if m["arm"] == "flash"
                                 and m.get("valid_motion")
                                 and not m.get("fission")]),
            "right_flash_arms": len(right),
            "left_flash_arms": len(left),
            "onset_pair": both,
        }

    sustained = [{"start_id": m["start_id"], "turn_deg": m.get("turn_deg"),
                  "class": m.get("class"),
                  "disp0": round(m["disp0"], 2)}
                 for m in sol if m["arm"] == "sustained"]

    # early vs late flash timing: final displacement vs the matched dark
    fl = [m for m in sol if m["arm"] == "flash"
          and m.get("disp_vs_dark") is not None]
    onsets = sorted({m.get("onset") for m in fl})
    mid = onsets[len(onsets) // 2] if onsets else None

    def _bucket(ms):
        if not ms:
            return {"n": 0}
        return {"n": len(ms),
                "mean_disp_vs_dark": round(float(np.mean(
                    [m["disp_vs_dark"] for m in ms])), 2),
                "mean_turn_deg": round(float(np.mean(
                    [m["turn_deg"] for m in ms])), 1)}

    early_late = {"median_onset": mid,
                  "early": _bucket([m for m in fl if m["onset"] < mid]),
                  "late": _bucket([m for m in fl if m["onset"] >= mid])}

    if len(valid_starts) < len(starts):
        solitary_verdict = "invalid_starts" if not valid_starts else "partial_starts"
    elif starts_with_both:
        solitary_verdict = ("turns_both_directions_repeated"
                            if len(starts_with_both) >= C.TURN_REPEATS
                            else "turns_both_directions_single_start")
    elif right_starts and left_starts:
        solitary_verdict = "turns_split_across_starts"
    elif right_starts or left_starts:
        solitary_verdict = "turns_one_direction"
    else:
        solitary_verdict = "null"

    pair = [m for m in metrics if m["kind"] == "pair"]
    conv = [m for m in pair if (m.get("dsep_final") or 0) <= -C.SEP_DELTA
            and not m.get("fission")]
    div = [m for m in pair if (m.get("dsep_final") or 0) >= C.SEP_DELTA
           and not m.get("fission")]
    pair_verdict = ("pair_both_directions" if conv and div else
                    "pair_one_direction" if conv or div else
                    "pair_null" if pair else "no_pair")
    return {
        "per_start": per_start,
        "right_turn_starts": sorted(right_starts),
        "left_turn_starts": sorted(left_starts),
        "starts_with_both": starts_with_both,
        "onset_pairs": [list(p) for p in onset_pairs],
        "timing_pair_differs": bool(len(onset_pairs) >= 2
                                    and len(set(onset_pairs)) > 1),
        "sustained_report": sustained,
        "early_late": early_late,
        "solitary_verdict": solitary_verdict,
        "pair_verdict": pair_verdict,
        "pair_convergence_arms": [m["case_id"] for m in conv],
        "pair_divergence_arms": [m["case_id"] for m in div],
        "n_valid_starts": len(valid_starts),
    }


def overall_verdict(agg: dict, mode: str) -> str:
    if mode == "smoke":
        return "SMOKE_REHEARSAL"
    parts = [agg["solitary_verdict"], agg["pair_verdict"]]
    if parts == ["null", "pair_null"]:
        return "VALID_NULL"
    return "+".join(parts).upper()


# ================================================================ figure
def _col(i, n):
    """Blue -> red colormap for flash onset times."""
    if n <= 1:
        return (220, 30, 30)
    f = i / (n - 1)
    return (int(40 + 200 * f), 60, int(220 - 180 * f))


def make_figure(metrics, out_png, mode):
    sol = [m for m in metrics if m["kind"] == "solitary"]
    pair = [m for m in metrics if m["kind"] == "pair"]
    W, H = 1500, 980
    img = Image.new("RGB", (W, H), (250, 250, 248))
    d = ImageDraw.Draw(img)
    d.text((20, 10), f"flash lane - {mode}", fill=(20, 20, 20))

    # panel A: solitary trajectories of the start with the largest |turn|
    ax, ay, aw, ah = 20, 40, 710, 440
    d.rectangle([ax, ay, ax + aw, ay + ah], outline=(120, 120, 120))
    cand = [m for m in sol if m["arm"] != "dark"]
    start = max(cand, key=lambda m: abs(m.get("turn_deg") or 0))["start_id"] \
        if cand else None
    if start:
        tracks = [m for m in sol if m["start_id"] == start]
        fl = [m for m in tracks if m["arm"].startswith("flash")]
        d.text((ax + 8, ay + 6), f"trajectories start={start} "
                f"(cyan=dark, green=sustained, blue->red=flash onset)",
               fill=(40, 40, 40))
        for m in tracks:
            pts = np.asarray(m["track"])
            if pts.max() - pts.min() < 1e-9:
                continue
            sc = _scale(pts, ax, ay, aw, ah)
            col = (0, 160, 160) if m["arm"] == "dark" else \
                  (30, 140, 30) if m["arm"] == "sustained" else \
                  _col(fl.index(m), len(fl))
            d.line([tuple(p) for p in sc], fill=col, width=2)
            e = sc[-1]
            d.ellipse([e[0] - 4, e[1] - 4, e[0] + 4, e[1] + 4], fill=col)
    # panel B: pair separation
    bx, by, bw, bh = 750, 40, 730, 440
    d.rectangle([bx, by, bx + bw, by + bh], outline=(120, 120, 120))
    d.text((bx + 8, by + 6), "pair separation vs time (toroidal, cells)",
           fill=(40, 40, 40))
    if pair:
        allv = [v for m in pair for v in m["sep_series"]]
        vmax, tmax = max(max(allv), 1.0), max(m["horizon"] for m in pair)
        for i, m in enumerate(sorted(pair, key=lambda x: x["arm"])):
            pts = [(bx + 30 + (j * 4) / tmax * (bw - 60),
                    by + bh - 20 - v / vmax * (bh - 40))
                   for j, v in enumerate(m["sep_series"])]
            col = (0, 0, 0) if m["arm"].endswith("dark") else _col(i, 4)
            d.line(pts, fill=col, width=2)
        for i, m in enumerate(sorted(pair, key=lambda x: x["arm"])):
            col = (0, 0, 0) if m["arm"].endswith("dark") else _col(i, 4)
            d.text((bx + bw - 200, by + 18 + 14 * i), m["arm"], fill=col)

    # panel C: contact sheet
    cy0 = 500
    picks = []
    pd = next((m for m in pair if m["arm"] == "pair_dark"), None)
    pf = [m for m in pair if m["arm"] != "pair_dark"]
    sd = next((m for m in sol if m["arm"] == "dark"), None)
    sf = [m for m in sol if m["arm"].startswith("flash")]
    if pd:
        picks.append((pd, "initial"))
        picks.append((pd, "final"))
        if pf:
            picks.append((pf[-1], "final"))
    if sd:
        picks.append((sd, "final"))
    if sf:
        mx = max(sf, key=lambda m: abs(m.get("turn_deg") or 0))
        picks.append((mx, "final"))
    picks = picks[:7]
    x = 20
    for m, which in picks:
        arr = np.asarray(m["frames_list"][-1] if which == "final"
                         else m["frames_list"][0])
        fr = Image.fromarray(arr).resize((180, 180))
        img.paste(fr, (x, cy0))
        d.rectangle([x, cy0, x + 180, cy0 + 180], outline=(150, 150, 150))
        turn = m.get("turn_deg")
        d.text((x + 2, cy0 + 184), f"{m['arm']} {which}"
               + (f" turn={turn:.1f}" if turn is not None else ""),
               fill=(30, 30, 30))
        x += 196
    img.save(out_png)


def _scale(pts, x0, y0, w, h, pad=30):
    lo, hi = pts.min(axis=0), pts.max(axis=0)
    span = np.maximum(hi - lo, 1.0)
    k = min((w - 2 * pad) / span[1], (h - 2 * pad) / span[0])
    return np.stack([x0 + pad + (pts[:, 1] - lo[1]) * k,
                     y0 + h - pad - (pts[:, 0] - lo[0]) * k], axis=1)


# ================================================================ main
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    if os.listdir(a.out):
        sys.exit(f"refusing non-fresh out dir {a.out}")

    # ---- completeness & inputs
    try:
        man = C.read_manifest(a.input)
    except Exception as e:
        print(f"PLUMBING: cannot read manifest: {e}")
        return EXIT_PLUMBING
    mode = man.get("mode", "screen")
    expected = man.get("expected_case_ids", [])
    missing = [cid for cid in expected
               if not os.path.isfile(os.path.join(a.input, cid, "DONE"))]
    if missing:
        print(f"PLUMBING: missing completed cases: {missing}")
        return EXIT_PLUMBING

    cases = {}
    errs = []
    # trial IDs, schedules and horizons must match the frozen case table
    table = {c.case_id: c for c in C.case_table(mode)}
    for cid in expected:
        if cid not in table:
            print(f"PLUMBING: manifest case {cid} not in the {mode} case table")
            return EXIT_PLUMBING
    for cid in expected:
        meta, series, init, frames = C.read_case(a.input, cid)
        if meta.get("mode") != mode:
            errs.append(f"{cid}: meta mode {meta.get('mode')} != {mode}")
        tc = table[cid]
        want = {"kind": tc.kind, "start_id": tc.start_id, "arm": tc.arm,
                "horizon": tc.horizon,
                "seeds": json.loads(json.dumps(tc.seeds)),
                "schedule": list(tc.schedule)}
        got = dict(meta)
        got["seeds"] = json.loads(json.dumps(got.get("seeds")))
        for key, w in want.items():
            if got.get(key) != w:
                errs.append(f"{cid}: meta {key} {got.get(key)!r} != {w!r}")
        if meta.get("input_sha256", {}).get("synth001") != C.SYNTH001_SHA256:
            errs.append(f"{cid}: synth001 input digest mismatch")
        if meta.get("input_sha256", {}).get("roster") != C.ROSTER_SHA256:
            errs.append(f"{cid}: roster input digest mismatch")
        cases[cid] = (meta, series, init, frames)

    # matched deterministic starts: identical init arrays across arms
    by_start = {}
    for cid, (meta, series, init, frames) in cases.items():
        by_start.setdefault(meta["start_id"], []).append(
            (meta["init_A_digest"], meta["init_D_digest"]))
    for sid, ds in by_start.items():
        if len({d[0] for d in ds}) > 1 or len({d[1] for d in ds}) > 1:
            errs.append(f"{sid}: arms do not share identical initial arrays")

    # ---- metrics (dark first: every arm is compared to ITS matched dark)
    metrics = []
    dark_by_start, pair_dark = {}, None
    order = {cid: i for i, cid in enumerate(expected)}
    for cid in sorted(cases, key=lambda c: (order[c],)):
        meta, series, init, frames = cases[cid]
        m, e = score_case(meta, series, init, frames, dark_by_start, pair_dark)
        errs.extend(e)
        m["track"] = (series[:, 6:8] - series[0, 6:8]).tolist()
        m["frames_list"] = [img for _, img in frames]
        if meta["arm"] == "dark":
            m["vec"] = final_vec(series[:, 6:8], int(meta["measure_window"]),
                                 int(meta["sample_every"]))
            m["acc0"] = series[:, 6:8]
            dark_by_start[meta["start_id"]] = m
        if meta["arm"] == "pair_dark":
            pair_dark = m
        metrics.append(m)

    if errs:
        for e in errs:
            print(f"INVALID: {e}")
        with open(os.path.join(a.out, "summary.json"), "w") as f:
            json.dump({"mode": mode, "errors": errs}, f, indent=1)
        return EXIT_INVALID

    agg = aggregate(metrics)
    verdict = overall_verdict(agg, mode)
    summary = {
        "mode": mode,
        "verdict": verdict,
        "n_expected": len(expected), "n_scored": len(metrics),
        "thresholds": {"min_turn_deg": C.MIN_TURN_DEG,
                       "min_disp": C.MIN_DISP,
                       "dark_disp_floor": C.DARK_DISP_FLOOR,
                       "phase_shift_tol": C.PHASE_SHIFT_TOL,
                       "sep_delta": C.SEP_DELTA, "mass_tol": C.MASS_TOL},
        "aggregates": agg,
        "cases": [{k: v for k, v in m.items()
                   if k not in ("frames_list", "track", "vec", "acc0")}
                  for m in metrics],
    }
    with open(os.path.join(a.out, "summary.json"), "w") as f:
        json.dump(summary, f, indent=1, sort_keys=True)
    write_result(a.out, mode, verdict, agg, metrics)
    try:
        make_figure(metrics, os.path.join(a.out, "figure.png"), mode)
    except Exception as e:
        print(f"WARNING: figure failed: {e}")
    print(f"[score] mode={mode} verdict={verdict}")
    return EXIT_OK


def write_result(out, mode, verdict, agg, metrics):
    lines = [f"# Flash lane RESULT ({mode})", "",
             f"**Verdict:** `{verdict}`", "",
             "All arms are paired against the matched dark of the same start "
             "(identical initial arrays, verified by digest). Flash arms use "
             "identical uniform pulses; only timing differs. There is no "
             "directional lamp in this lane, so the 0.05 fractional "
             "distance-reduction benchmark does not apply.", "",
             "## Per-start validity and turns",
             "",
             "| start | dark disp | dark valid | max abs turn deg | valid arms |",
             "|---|---|---|---|---|"]
    for s, v in agg["per_start"].items():
        lines.append(f"| {s} | {v['dark_disp']} | {v['dark_valid']} | "
                     f"{v['max_abs_turn_deg']} | {v['n_valid_arms']} |")
    lines += ["", f"Right-turn flash starts: {agg['right_turn_starts']}, "
              f"left-turn flash starts: {agg['left_turn_starts']}; both "
              f"signs within one start: {agg['starts_with_both']} "
              f"(onset pairs {agg['onset_pairs']}, timing pair differs: "
              f"{agg['timing_pair_differs']}).", "",
              "## Sustained uniform light (reported separately, never a "
              "turn win)", "",
              "| start | turn deg | class | final disp |",
              "|---|---|---|---|"]
    for m in agg["sustained_report"]:
        turn = m["turn_deg"]
        lines.append(f"| {m['start_id']} | "
                     f"{round(turn, 1) if turn is not None else None} | "
                     f"{m['class']} | {m['disp0']} |")
    el = agg["early_late"]
    lines += ["", "## Early vs late flash timing (final displacement vs "
              "matched dark)", "",
              f"Median onset {el['median_onset']}: early "
              f"{el['early'].get('n')} arms, mean disp vs dark "
              f"{el['early'].get('mean_disp_vs_dark')}, mean turn "
              f"{el['early'].get('mean_turn_deg')} deg; late "
              f"{el['late'].get('n')} arms, mean disp vs dark "
              f"{el['late'].get('mean_disp_vs_dark')}, mean turn "
              f"{el['late'].get('mean_turn_deg')} deg.", "",
              "## Solitary arms", "",
              "| case | disp | turn deg | shift rmsd | class | fission |",
              "|---|---|---|---|---|---|"]
    for m in metrics:
        if m["kind"] != "solitary" or m["arm"] == "dark":
            continue
        lines.append(f"| {m['case_id']} | {m['disp0']:.1f} | "
                     f"{m['turn_deg'] if m['turn_deg'] is None else round(m['turn_deg'], 1)} | "
                     f"{m.get('shift_rmsd')} | {m.get('class')} | "
                     f"{m['fission_anywhere']} |")
    lines += ["", "## Pair dish (shared field, neutral per-body labels)", "",
              "| case | dsep final | dsep mean | class |",
              "|---|---|---|---|"]
    for m in metrics:
        if m["kind"] != "pair":
            continue
        lines.append(f"| {m['case_id']} | {m.get('dsep_final')} | "
                     f"{m.get('dsep_mean')} | {m['class']} |")
    lines += ["", f"Pair verdict: `{agg['pair_verdict']}` "
              f"(convergence arms: {agg['pair_convergence_arms']}, "
              f"divergence arms: {agg['pair_divergence_arms']}).", "",
              "## Interpretation rules (frozen in PROTOCOL.md)", "",
              f"- A signed turn needs displacement >= {C.MIN_DISP} cells over "
              f"the final {C.MEASURE_WINDOW} steps, no fission, and best-aligned RMSD vs "
              f"dark > {C.PHASE_SHIFT_TOL} cells (else it is a time/phase shift).",
              f"- Only `flash` arms count; sustained-uniform arms are "
              "reported separately. Both signs >= "
              f"{C.MIN_TURN_DEG} degrees must appear within the SAME start; "
              f"`turns_both_directions_repeated` needs that in "
              f"{C.TURN_REPEATS} distinct valid starts with the same "
              "right/left onset pair (a differing pair raises "
              "`timing_pair_differs`). Opposite signs only on different "
              "starts is `turns_split_across_starts`: a flag, not a win.",
              f"- Pair effects need |dsep| >= {C.SEP_DELTA} cells vs the "
              "matched pair dark; both directions are reported even when null.",
              "", "This is a discovery screen; nothing here replicates the "
              "historical static-lamp score.",
              "", "Smoke runs are a mechanism rehearsal only and are excluded "
              "from all results." if mode == "smoke" else ""]
    with open(os.path.join(out, "RESULT.md"), "w") as f:
        f.write("\n".join(lines).rstrip() + "\n")


if __name__ == "__main__":
    raise SystemExit(main())
