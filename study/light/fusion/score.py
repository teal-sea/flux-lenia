"""Scorer for the OSCILLIS two-founder fusion and lamp-approach screen.

    python -m study.light.fusion.score --input DIR --out NEWDIR

NumPy + Pillow only (no JAX, no engine import): every number is re-derived
from the raw records. Checks completeness, immutable inputs, record-level
conservation, fork-state matching, frame/time-series agreement, label
invariance and determinism, then applies the frozen verdict rules and emits
summary.json, RESULT.md and figure.png. Exit 0 for a valid null or an
established result, nonzero for broken plumbing, missing or invalid data.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time

import numpy as np

from . import metrics as M
from . import protocol as P
from . import records as R

# Verdict ranking (higher = stronger claim). Any positive outcome is a
# single-run CANDIDATE, never "established": replication on distinct starts
# is required before any established claim.
_VERDICT_RANK = {
    "nonlinear_mixing_candidate": 5,
    "linear_blend_candidate": 4,
    "uniform_intermediate_candidate": 3,
    "geometry_artifact": 2,
    "origin_uncoordinated_no_claim": 1,
    "no_effect": 1,
    "insufficient_origin_motion": 1,
    "noncontact_negative": 1,
    "premise_violated_parent_approaches": 1,
}
_OVERALL = {
    "nonlinear_mixing_candidate": "fusion_candidate_nonlinear_mixing",
    "linear_blend_candidate": "fusion_candidate_linear_blend",
    "uniform_intermediate_candidate": "fusion_candidate_uniform_intermediate",
    "geometry_artifact": "geometry_artifact_no_mixing_claim",
    "origin_uncoordinated_no_claim": "null_no_effect",
    "no_effect": "null_no_effect",
    "insufficient_origin_motion": "null_no_effect",
    "noncontact_negative": "null_no_contact",
    "premise_violated_parent_approaches": "null_premise_violated",
}


def _paths(path_series):
    return [None if (y is None or x is None) else (y, x)
            for y, x in zip(*path_series)]


def _approaches(rec, n_lamp):
    """Total-centroid approach to every lamp, and the path."""
    ts = rec["ts"]
    path = _paths((ts["cy"], ts["cx"]))
    return [M.approach(path, P.LAMPS[k], P.SIZE) for k in range(n_lamp)], path


def _passes(apprs, contrasts):
    """Frozen per-lamp standard: fractional distance reduction > 0.05 to that
    lamp's own placement AND at least DARK_MARGIN more than the matched dark
    control's motion toward the same point, for EVERY lamp placement."""
    if any(a is None for a in apprs):
        return False
    if any(c is None for c in contrasts):
        return False
    return (all(a > P.APPROACH_BENCH for a in apprs)
            and all(c >= P.DARK_MARGIN for c in contrasts))


def _net_motion(rec, origin):
    ts = rec["ts"]
    path = _paths((ts[f"c{origin}y"], ts[f"c{origin}x"]))
    if path[0] is None or path[-1] is None:
        return 0.0
    return M.path_stats(path, P.SIZE)[0]


def _arm_summary(recs, pid, arm, dark_rec):
    """Per-lamp approach table for one arm. Each lamp k gets its own fork
    run (lamp k placed alone): the recorded fractional distance reduction is
    toward THAT lamp, judged separately against the 0.05 benchmark, and the
    matched dark control (the arm's own dark fork) is that fork's motion
    toward the same fixed point. The arm passes only if every lamp placement
    passes.

    Per-origin (tag-tracked) approaches and their dark contrasts are computed
    the same way, per lamp, from the same records; `origins_follow` reports
    whether BOTH origins beat their matched dark toward EVERY lamp."""
    n = len(P.LAMPS)
    appr, contr = {}, {}
    oappr = {"A": {}, "B": {}}
    ocontr = {"A": {}, "B": {}}
    dark_appr = {}
    dark_oappr = {"A": {}, "B": {}}
    for k in range(n):
        rec = _get(recs, f"{pid}.{arm}.lamp{k}")
        if rec is None:
            appr[k] = None
            oappr["A"][k] = oappr["B"][k] = None
            continue
        path = _paths((rec["ts"]["cy"], rec["ts"]["cx"]))
        appr[k] = M.approach(path, P.LAMPS[k], P.SIZE)
        for o in ("A", "B"):
            opath = _paths((rec["ts"][f"c{o}y"], rec["ts"][f"c{o}x"]))
            oappr[o][k] = M.approach(opath, P.LAMPS[k], P.SIZE)
    dark = dark_rec if dark_rec is not None else _get(recs, f"{pid}.{arm}.dark")
    if dark is not None:
        dpath = _paths((dark["ts"]["cy"], dark["ts"]["cx"]))
        for k in range(n):
            dark_appr[k] = M.approach(dpath, P.LAMPS[k], P.SIZE)
            for o in ("A", "B"):
                opath = _paths((dark["ts"][f"c{o}y"], dark["ts"][f"c{o}x"]))
                dark_oappr[o][k] = M.approach(opath, P.LAMPS[k], P.SIZE)
    for k in range(n):
        contr[k] = (None if (appr[k] is None or dark_appr.get(k) is None)
                    else float(appr[k] - dark_appr[k]))
        for o in ("A", "B"):
            ocontr[o][k] = (None if (oappr[o][k] is None
                                     or dark_oappr[o].get(k) is None)
                            else float(oappr[o][k] - dark_oappr[o][k]))
    origins_follow = all(
        (ocontr[o].get(k) is not None and ocontr[o][k] > 0.0)
        for k in range(n) for o in ("A", "B"))
    return {
        "approach": appr, "contrast": contr,
        "origin_approach": oappr, "origin_contrast": ocontr,
        "origins_follow": origins_follow,
        "pass": _passes([appr.get(k) for k in range(n)],
                        [contr.get(k) for k in range(n)]),
    }


def _ts_check_against_record(rec):
    """Recompute conservation drift from the stored time series. Mass per
    record and the TOTAL dye (the exact invariant of per-channel genome
    transport) are enforced; per-channel dye columns are informational."""
    ts = rec["ts"]
    m0 = ts["mass"][0]
    mass_drift = max(abs(m - m0) for m in ts["mass"]) / max(m0, 1e-30)
    dyeT0 = ts["dyeT"][0]
    dye_drift = max(abs(d - dyeT0) for d in ts["dyeT"]) / max(m0, 1e-30)
    return float(mass_drift), float(dye_drift)


def _collect_case(out_root, case_id, mode, problems, expected_kind):
    d = R.case_dir(out_root, case_id)
    try:
        rec = R.read_record(out_root, case_id)
        frames_t, Atot, _tag = R.read_frames(out_root, case_id)
    except Exception as exc:  # noqa: BLE001
        problems.append(f"{case_id}: unreadable record/frames ({exc})")
        return None
    if rec.get("kind") != expected_kind:
        problems.append(f"{case_id}: kind mismatch")
        return None
    ts = rec.get("ts")
    if not ts or not ts.get("t"):
        problems.append(f"{case_id}: empty time series")
        return None
    # frame/ts centroid agreement
    for i, t in enumerate(frames_t):
        if t in ts["t"]:
            j = ts["t"].index(t)
            cy, cx = M.centroid_from_frame(Atot[i])
            y, x = ts["cy"][j], ts["cx"][j]
            if y is None or x is None or not np.isfinite(cy):
                continue
            if M.torus_dist((cy, cx), (y, x), P.SIZE) > P.FRAME_CENTROID_TOL:
                problems.append(
                    f"{case_id}: frame/ts centroid disagree at t={t} "
                    f"by {M.torus_dist((cy, cx), (y, x), P.SIZE):.2f} cells")
                break
    mass_drift, dye_drift = _ts_check_against_record(rec)
    if mass_drift > P.MASS_DRIFT_TOL:
        problems.append(f"{case_id}: mass drift {mass_drift:.2e} > {P.MASS_DRIFT_TOL:g}")
    if dye_drift > P.DYE_DRIFT_TOL:
        problems.append(f"{case_id}: dye drift {dye_drift:.2e} > {P.DYE_DRIFT_TOL:g}")
    if not rec.get("checks", {}).get("finite", True):
        problems.append(f"{case_id}: non-finite field values")
    if rec.get("checks", {}).get("tag_range_excess", 0.0) > P.TAG_RANGE_TOL:
        problems.append(f"{case_id}: tag out of range")
    rec["_mass_drift"] = mass_drift
    rec["_dye_drift"] = dye_drift
    # keep only the final frame for rendering; the cross-check above already
    # used the full set
    rec["_frames"] = (Atot[-1], _tag[-1])
    return rec


def score(out_root, mode):
    problems = []
    meta = R.read_json(os.path.join(out_root, "meta.json"))
    if meta.get("protocol") != P.VERSION:
        problems.append("meta protocol version mismatch")
    if meta.get("constants_digest") != P.constants_digest():
        problems.append("protocol constants digest mismatch between run and score")
    if meta.get("mode") != mode:
        problems.append(f"meta mode {meta.get('mode')!r} != {mode!r}")
    P.verify_inputs()   # immutable inputs must still match SPEC pins

    expected = {c["id"]: c for c in P.build_cases(mode)}
    if meta.get("expected_case_ids") != list(expected.keys()):
        problems.append("expected case ids differ from frozen protocol")
    recs = {}
    for cid, case in expected.items():
        rec = _collect_case(out_root, cid, mode, problems, case["kind"])
        if rec is None:
            continue
        if case["kind"] in ("fork", "check"):
            parent = recs.get(case["parent"])
            if parent is None:
                problems.append(f"{cid}: parent record missing/invalid")
            elif not rec.get("fork_match", True):
                problems.append(f"{cid}: fork initial state != parent final state")
        if case["kind"] == "check":
            if case["arm"] == "labelswap":
                ok = (rec.get("a_max_diff", 1.0) <= P.LABEL_TOL
                      and rec.get("gfunc_max_diff", 1.0) <= P.LABEL_TOL
                      and rec.get("tag_antisymmetry", 1.0) <= P.LABEL_TOL)
                if not ok:
                    problems.append(
                        f"{cid}: neutral label invariance violated "
                        f"(dA={rec.get('a_max_diff'):.1e}, "
                        f"dG={rec.get('gfunc_max_diff'):.1e}, "
                        f"tag antisym={rec.get('tag_antisymmetry'):.1e})")
            if case["arm"] == "determinism" and not rec.get("digest_equal", False):
                problems.append(f"{cid}: determinism violated (digests differ)")
        recs[cid] = rec

    pairs = {}
    screen_pids = {c["pair"] for c in expected.values()}
    for pid, ga, gb, desc, primary in P.PAIRS:
        if pid in screen_pids:
            pairs[pid] = _score_pair(pid, desc, recs, problems)
    res = _assemble(meta, mode, expected, recs, pairs, problems)
    res["_recs"] = recs
    return res


def _get(recs, cid):
    return recs.get(cid)


def _score_pair(pid, desc, recs, problems):
    n = len(P.LAMPS)
    mix_base = _get(recs, f"{pid}.mix.base")
    out = {"description": desc}
    if mix_base is None:
        out["verdict"] = "invalid"
        problems.append(f"{pid}: mix.base missing")
        return out
    ts = mix_base["ts"]
    mixed_final = ts["mixed_frac"][-1]
    mixed_max = max(ts["mixed_frac"])
    inter_final = ts["inter_frac"][-1]
    out["mixing"] = {
        "mixed_frac_at_fork": mixed_final,
        "mixed_frac_max": mixed_max,
        "inter_frac_at_fork": inter_final,
        "contact_established": mixed_max >= P.CONTACT_TRACE,
    }
    out["origin_motion"] = {
        "netA": _net_motion(mix_base, "A"), "netB": _net_motion(mix_base, "B"),
        "motion_ok": (_net_motion(mix_base, "A") >= P.MOTION_MIN
                      and _net_motion(mix_base, "B") >= P.MOTION_MIN),
    }
    dark_mix = _get(recs, f"{pid}.mix.dark")
    out["parentA"] = _arm_summary(recs, pid, "pA", _get(recs, f"{pid}.pA.dark"))
    out["parentB"] = _arm_summary(recs, pid, "pB", _get(recs, f"{pid}.pB.dark"))
    out["mix"] = _arm_summary(recs, pid, "mix", dark_mix)
    out["pureA"] = _arm_summary(recs, pid, "pureA", _get(recs, f"{pid}.pureA.dark"))
    out["pureB"] = _arm_summary(recs, pid, "pureB", _get(recs, f"{pid}.pureB.dark"))
    out["far"] = _arm_summary(recs, pid, "far", _get(recs, f"{pid}.far.dark"))
    far_base = _get(recs, f"{pid}.far.base")
    out["far"]["contacted"] = bool(
        far_base is not None
        and max(far_base["ts"]["mixed_frac"]) >= P.CONTACT_TRACE)
    # unif/lin counterfactual arms are judged against their OWN matched dark
    # forks (mix.unif.dark / mix.lin.dark), not the plain mix dark
    out["uniform"] = _arm_summary(recs, pid, "mix.unif",
                                  _get(recs, f"{pid}.mix.unif.dark"))
    out["linear"] = _arm_summary(recs, pid, "mix.lin",
                                 _get(recs, f"{pid}.mix.lin.dark"))
    # the far arm passing WITHOUT contact is an alternative explanation for
    # any lamp approach: it does not require mixing at all
    out["far_alternative"] = bool(out["far"]["pass"]
                                  and not out["far"]["contacted"])

    contact_ok = mixed_final >= P.MIX_MIN
    inter_ok = (inter_final is not None and inter_final >= P.INTER_MIN)
    pure_pass = out["pureA"]["pass"] or out["pureB"]["pass"]
    parent_pass = out["parentA"]["pass"] or out["parentB"]["pass"]

    if not contact_ok:
        v = "noncontact_negative"
    elif not inter_ok:
        v = "noncontact_negative"   # mass touched but genomes never blended
        out["notes"] = "contact without functional genome mixing"
    elif not out["origin_motion"]["motion_ok"]:
        v = "insufficient_origin_motion"
    elif parent_pass:
        v = "premise_violated_parent_approaches"
    elif not out["mix"]["pass"]:
        v = "no_effect"
    elif not out["mix"]["origins_follow"]:
        # a positive claim requires BOTH origins to beat their matched dark
        # toward EVERY lamp, not just the total mass
        v = "origin_uncoordinated_no_claim"
    elif pure_pass:
        v = "geometry_artifact"
    elif out["uniform"]["pass"]:
        v = "uniform_intermediate_candidate"
    elif out["linear"]["pass"]:
        v = "linear_blend_candidate"
    else:
        v = "nonlinear_mixing_candidate"
    out["verdict"] = v
    out["conditions"] = {
        "contact_ok": contact_ok, "inter_ok": inter_ok,
        "motion_ok": out["origin_motion"]["motion_ok"],
        "parents_fail_alone": not parent_pass,
        "mix_pass": out["mix"]["pass"],
        "origins_follow": out["mix"]["origins_follow"],
        "pure_pass": pure_pass,
        "uniform_pass": out["uniform"]["pass"], "linear_pass": out["linear"]["pass"],
        "far_alternative": out["far_alternative"],
    }
    return out


def _assemble(meta, mode, expected, recs, pairs, problems):
    complete = sorted(set(expected) - set(recs))
    valid_records = not problems
    best = None
    for pid, info in pairs.items():
        v = info.get("verdict")
        r = _VERDICT_RANK.get(v, 0)
        if r > 0 and (best is None or r > best[0]):
            best = (r, v)
    if problems:
        overall = "invalid"
    elif best is None:
        overall = "invalid"
    else:
        overall = _OVERALL[best[1]]
    return {
        "meta": meta, "mode": mode, "problems": problems,
        "missing_cases": complete, "pairs": pairs, "overall": overall,
        "valid_records": valid_records,
    }


def _fmt(x, nd=3):
    return "n/a" if x is None else f"{x:+.{nd}f}"


def _write_result_md(res, path):
    L = []
    mode = res["mode"]
    L.append("# OSCILLIS two-founder fusion and lamp-approach screen — results\n")
    L.append(f"Mode: **{mode}**. "
             + ("Smoke is a plumbing rehearsal and is **excluded from all "
                "results**; verdicts below are mechanism checks only.\n"
                if mode == "smoke" else ""))
    if res["problems"]:
        L.append("## Invalidation\n")
        for p in res["problems"]:
            L.append(f"- {p}")
        L.append("")
    L.append(f"**Overall verdict: {res['overall']}**\n")
    L.append("Positive outcomes are single-run **candidates, NOT established "
             "results**: replication on distinct starts is required before "
             "any established claim.\n")
    L.append("Benchmark per static lamp (N, S, W): fractional distance "
             "reduction > 0.05 at every lamp AND at least 0.05 more than the "
             "arm's OWN matched dark control toward the same point. For a "
             "positive fusion claim, BOTH origins must additionally beat "
             "their matched dark toward EVERY lamp. Mixing: dyadic dye "
             f"overlap (mixed_frac >= {P.MIX_MIN} at fork) and "
             f"intermediate-genome mass (inter_frac >= {P.INTER_MIN}); both "
             f"origins must move >= {P.MOTION_MIN} cells net over the dark "
             "phase. If the far (non-contact) arm passes the lamp benchmark, "
             "lamp approach does not require mixing and is flagged as an "
             "alternative explanation.\n")
    for pid, info in res["pairs"].items():
        L.append(f"## Pair `{pid}` — {info.get('description','')}\n")
        L.append(f"Verdict: **{info.get('verdict')}**\n")
        if "mixing" in info:
            mx = info["mixing"]
            L.append(f"- mixing at fork: mixed_frac={mx['mixed_frac_at_fork']:.4f} "
                     f"(max {mx['mixed_frac_max']:.4f}), "
                     f"inter_frac={mx['inter_frac_at_fork']}")
            om = info["origin_motion"]
            L.append(f"- origin motion: netA={om['netA']:.2f} cells, "
                     f"netB={om['netB']:.2f} cells (ok: {om['motion_ok']})")
        for arm in ("parentA", "parentB", "mix", "pureA", "pureB",
                    "far", "uniform", "linear"):
            if arm not in info:
                continue
            a = info[arm]
            appr = " ".join(_fmt(a["approach"].get(k)) for k in sorted(a["approach"]))
            contr = " ".join(_fmt(a["contrast"].get(k)) for k in sorted(a["contrast"]))
            extra = ""
            if arm == "far" and a.get("contacted"):
                extra = " (WARNING: far arm contacted — non-contact control invalid)"
            if appr or contr:
                L.append(f"- {arm}: approach[N,S,W]={appr} "
                         f"contrast={contr} pass={a['pass']}{extra}")
        if "conditions" in info and info["verdict"] not in ("invalid",):
            c = info["conditions"]
            L.append(f"- conditions: contact={c.get('contact_ok')} "
                     f"mixing={c.get('inter_ok')} motion={c.get('motion_ok')} "
                     f"parents_fail={c.get('parents_fail_alone')} "
                     f"mix_pass={c.get('mix_pass')} "
                     f"origins_follow={c.get('origins_follow')} "
                     f"pure_fail={not c.get('pure_pass')} "
                     f"unif_fail={not c.get('uniform_pass')} "
                     f"lin_fail={not c.get('linear_pass')}")
            if c.get("far_alternative"):
                L.append("- ALTERNATIVE EXPLANATION: the far (non-contact) "
                         "arm passes the lamp benchmark — approach without "
                         "mixing; any positive reading here is confounded")
        if info.get("verdict") in ("nonlinear_mixing_candidate",
                                   "linear_blend_candidate",
                                   "uniform_intermediate_candidate"):
            L.append("- hit candidate — NOT established; replicate on "
                     "distinct starts before claiming anything")
        if info.get("verdict") == "noncontact_negative":
            L.append("- reported as a non-contact negative: no claim made")
        L.append("")
    L.append("## Deviations from the archived OSCILLIS setup (deliberate)\n")
    L.append("- advect_genome=True with genome_transport=\"per_channel\" "
             "(archived: False): genome must ride with mass for any mixing "
             "to be possible.")
    L.append("- engine.nutrient.tagged(): one extra genome dimension (the "
             "neutral lineage tag) with zero FiLM weights, transported "
             "exactly like the functional genome.")
    L.append("- Light enters only through the archived shared brain's own "
             "input row (World.set_light defaults, sigma=26, amp=1). No "
             "lamp-response tuning of any kind.\n")
    L.append("## Replay\n")
    L.append("```\n"
             "python -m study.light.fusion.run --mode screen --out DIR --workers 6\n"
             "python -m study.light.fusion.score --input DIR --out SCOREDIR\n"
             "```\n")
    with open(path, "w") as f:
        f.write("\n".join(L))


def _thumb(Atot, tag, size=96):
    """Render one frame: grayscale mass, origin-A reddish / origin-B bluish."""
    from PIL import Image
    a = np.asarray(Atot, dtype=float)
    t = np.asarray(tag, dtype=float)
    peak = max(float(a.max()), 1e-12)
    g = np.clip(a / peak, 0.0, 1.0)
    fA = np.clip(0.5 * (t + 1.0), 0.0, 1.0)
    fB = 1.0 - fA
    r = (g * (0.30 + 0.70 * fB) * 255).astype(np.uint8)
    gg = (g * 0.55 * 255).astype(np.uint8)
    b = (g * (0.30 + 0.70 * fA) * 255).astype(np.uint8)
    img = Image.fromarray(np.dstack([r, gg, b]), "RGB")
    return img.resize((size, size), Image.BILINEAR)


def _plot_paths(draw, box, series, lamps, size=128):
    """Draw centroid paths inside box (x0,y0,x1,y1) in torus coordinates."""
    x0, y0, x1, y1 = box
    w, h = x1 - x0, y1 - y0
    sx, sy = w / size, h / size

    def pt(c):
        if c is None:
            return None
        return (x0 + c[1] * sx, y0 + c[0] * sy)
    draw.rectangle(box, outline=(60, 60, 60), width=1)
    for k, lamp in enumerate(lamps):
        p = pt(lamp)
        draw.ellipse([p[0] - 3, p[1] - 3, p[0] + 3, p[1] + 3],
                     outline=(255, 200, 0), width=2)
        draw.text((p[0] + 4, p[1] - 6), P.LAMP_NAMES[k], fill=(255, 200, 0))
    for color, path in series:
        pts = [pt(c) for c in path]
        pts = [p for p in pts if p is not None]
        if len(pts) >= 2:
            draw.line(pts, fill=color, width=2)


def _plot_distance(draw, box, curves, t_max):
    """Distance-to-lamp vs time: curves = [(label,color,[d,...]), ...]."""
    x0, y0, x1, y1 = box
    draw.rectangle(box, outline=(60, 60, 60), width=1)
    if t_max <= 0:
        return
    dmax = max((max(d for d in ds if d is not None)
                for _, _, ds in curves if ds), default=1.0)
    dmax = max(dmax, 1e-9)
    for label, color, ds in curves:
        if not ds:
            continue
        pts = []
        for i, d in enumerate(ds):
            if d is None:
                continue
            px = x0 + (x1 - x0) * i / max(t_max, 1)
            py = y0 + (y1 - y0) * (1 - d / dmax)
            pts.append((px, py))
        if len(pts) >= 2:
            draw.line(pts, fill=color, width=2)
            draw.text((pts[-1][0] - 40, pts[-1][1] - 4), label, fill=color)


def _write_figure(res, path):
    from PIL import Image, ImageDraw
    TH, PAD, PATHW = 96, 8, 300
    pair_ids = [p[0] for p in P.PAIRS if p[0] in res["pairs"]]
    arms = [("mix.dark", "mix dark"), ("mix.lamp0", "mix N"),
            ("mix.lamp1", "mix S"), ("mix.lamp2", "mix W"),
            ("mix.unif.lamp0", "unif N"), ("mix.lin.lamp0", "lin N"),
            ("pureA.lamp0", "pureA N"), ("far.lamp0", "far N")]
    W = PAD + len(arms) * (TH + PAD)
    H = 40 + len(pair_ids) * (TH + 190 + 30 + PAD)
    img = Image.new("RGB", (W, H), (16, 16, 20))
    d = ImageDraw.Draw(img)
    d.text((PAD, 8), f"OSCILLIS two-founder fusion screen — {res['mode']} "
            f"(overall: {res['overall']})", fill=(240, 240, 240))
    y = 40
    for pid in pair_ids:
        info = res["pairs"][pid]
        d.text((PAD, y), f"{pid}: {info.get('verdict')}", fill=(220, 220, 120))
        x = PAD
        for arm, label in arms:
            rec = _get_from_scored(res, pid, arm)
            if rec is not None and rec.get("_frames") is not None:
                Atot, tag = rec["_frames"]
                th = _thumb(Atot, tag, TH)
                img.paste(th, (x, y + 18))
                d.text((x, y + 20 + TH), label, fill=(180, 180, 180))
            x += TH + PAD
        # trajectory panel: torus map + distance-to-lamp chart
        dark = _get_from_scored(res, pid, "mix.dark")
        y_top = y + 18 + TH + 16
        series = []
        for arm, color in (("mix.dark", (150, 150, 150)), ("mix.lamp0", (255, 140, 0)),
                           ("mix.lamp1", (0, 190, 255)), ("mix.lamp2", (255, 80, 200))):
            rec = _get_from_scored(res, pid, arm)
            if rec is None:
                continue
            ts = rec["ts"]
            series.append((color, _paths((ts["cy"], ts["cx"]))))
        _plot_paths(d, (PAD, y_top, PAD + PATHW, y_top + 160),
                    series, P.LAMPS, P.SIZE)
        curves = []
        for k, (arm, color) in enumerate((("mix.lamp0", (255, 140, 0)),
                                          ("mix.lamp1", (0, 190, 255)),
                                          ("mix.lamp2", (255, 80, 200)),
                                          ("mix.dark", (150, 150, 150)))):
            rec = _get_from_scored(res, pid, arm)
            if rec is None:
                continue
            ts = rec["ts"]
            tpath = _paths((ts["cy"], ts["cx"]))
            lamp = P.LAMPS[0] if arm == "mix.dark" else P.LAMPS[k]
            ds = [None if c is None else M.torus_dist(c, lamp, P.SIZE)
                  for c in tpath]
            curves.append((f"{arm.split('.')[-1]}({P.LAMP_NAMES[0 if arm == 'mix.dark' else k]})",
                           color, ds))
        _plot_distance(d, (PAD + PATHW + PAD, y_top, W - PAD, y_top + 160),
                       curves, max(len(c[2]) for c in curves) - 1 if curves else 1)
        if dark is not None:
            d.text((PAD + PATHW + PAD, y_top + 162),
                   "right: distance to its own lamp vs time (dark vs N)",
                   fill=(140, 140, 140))
        y = y_top + 190 + PAD
    img.save(path)


def _get_from_scored(res, pid, arm):
    """Fetch the record dict for pid.arm from the scored collection."""
    store = res.get("_recs", {})
    return store.get(f"{pid}.{arm}")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--input", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args(argv)

    if not os.path.isdir(os.path.join(args.input, "meta.json")) and \
       not os.path.exists(os.path.join(args.input, "meta.json")):
        print("input dir has no meta.json", file=sys.stderr)
        return 2
    if os.path.exists(args.out) and os.listdir(args.out):
        print(f"refusing to write into non-empty dir {args.out}", file=sys.stderr)
        return 2
    os.makedirs(args.out, exist_ok=True)

    mode = R.read_json(os.path.join(args.input, "meta.json")).get("mode")
    if mode not in P.HORIZONS:
        print(f"unknown mode in meta.json: {mode!r}", file=sys.stderr)
        return 2

    res = score(args.input, mode)

    summary = {
        "mode": mode,
        "overall": res["overall"],
        "n_pairs": len(res["pairs"]),
        "pair_verdicts": {p: i.get("verdict") for p, i in res["pairs"].items()},
        "valid": res["overall"] != "invalid",
        "problems": res["problems"],
        "missing_cases": res["missing_cases"],
        "pairs": {
            pid: {
                "description": i.get("description"),
                "mixing": i.get("mixing"),
                "origin_motion": i.get("origin_motion"),
                "conditions": i.get("conditions"),
                "verdict": i.get("verdict"),
                "arms": {a: {"approach": i[a]["approach"],
                             "contrast": i[a]["contrast"],
                             "origin_approach": i[a]["origin_approach"],
                             "origin_contrast": i[a]["origin_contrast"],
                             "origins_follow": i[a]["origins_follow"],
                             "pass": i[a]["pass"]}
                         for a in ("parentA", "parentB", "mix", "pureA",
                                   "pureB", "far", "uniform", "linear")
                         if a in i},
                "far_contacted": i.get("far", {}).get("contacted"),
                "far_alternative": i.get("far_alternative"),
            } for pid, i in res["pairs"].items()
        },
        "protocol": P.VERSION,
        "scored_at": time.time(),
    }
    with open(os.path.join(args.out, "summary.json"), "w") as f:
        json.dump(summary, f, indent=1, sort_keys=True)
    _write_result_md(res, os.path.join(args.out, "RESULT.md"))
    _write_figure(res, os.path.join(args.out, "figure.png"))

    ok = res["overall"] != "invalid"
    print(f"scored mode={mode}: overall={res['overall']}")
    if not ok:
        for p in res["problems"][:20]:
            print(f"  problem: {p}", file=sys.stderr)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
