"""Graft lane scorer: offline, no JAX (NumPy + Pillow only).

Reads a run directory written by study.light.graft.run, re-verifies
completeness, inputs, conservation and the 0%/100% control identities,
computes the frozen verdicts, and writes summary.json, RESULT.md and
figure.png into a fresh output directory.

    python -m study.light.graft.score --input DIR --out NEWDIR

Exit 0 for a valid run (including a valid null result), nonzero for broken
plumbing, missing or invalid data. Smoke runs are scored and rendered but
flagged as excluded from results.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from study.light.graft import helpers as H

MASS_DRIFT_TOL = H.MASS_TOL
DYE_TOL = H.DYE_TOL
IDENT_ATOL = H.IDENTITY_ATOL
FRAME_MASS_RTOL = H.FRAME_MASS_RTOL


def _reject_nan(x):
    raise ValueError(f"non-finite JSON constant: {x}")


def load_json_strict(path: Path):
    return json.loads(path.read_text(), parse_constant=_reject_nan)


# ---------------------------------------------------------------------------
# Loading and plumbing checks
# ---------------------------------------------------------------------------

def load_run(input_dir: Path):
    manifest = load_json_strict(input_dir / "manifest.json")
    records, frames, errors = {}, {}, {}
    for rid in manifest["expected_case_ids"]:
        rp = input_dir / "records" / f"{rid}.json"
        fp = input_dir / "frames" / f"{rid}.npz"
        if not rp.exists() or not fp.exists():
            errors[rid] = "missing record or frames"
            continue
        rec = load_json_strict(rp)
        if "error" in rec:
            errors[rid] = f"run failed: {rec['error']}"
            continue
        records[rid] = rec
        frames[rid] = np.load(fp)
    return manifest, records, frames, errors


def run_checks(manifest, records, frames, errors, input_dir: Path):
    checks = []

    def chk(name, ok, detail=""):
        checks.append(dict(name=name, ok=bool(ok), detail=str(detail)))

    chk("manifest_mode", manifest.get("mode") in H.MODES, manifest.get("mode"))
    chk("all_expected_present", not errors,
        errors or f"{len(records)}/{len(manifest['expected_case_ids'])}")

    # --- inputs ---------------------------------------------------------
    bad = H.check_pinned_inputs(manifest.get("input_digests", {}))
    chk("pinned_inputs", not bad, "; ".join(bad) or "manifest matches SPEC pins")
    root = Path(manifest.get("root", ""))
    if root.exists():
        actual = H.input_digests(root)
        mism = [k for k, v in manifest["input_digests"].items()
                if actual.get(k) != v]
        chk("input_files_rehashed", not mism,
            "; ".join(mism) or "archive files match manifest digests")

    if not records:
        return checks, False, []

    # --- per-record -----------------------------------------------------
    mass_bad, dye_bad, dose_bad, lamp_bad, finite_bad = [], [], [], [], []
    for rid, rec in records.items():
        ts = rec["timeseries"]
        masses = [s["mass"] for s in ts]
        m0 = masses[0]
        drift = max(abs(m - m0) for m in masses) / max(m0, 1e-12)
        if drift > MASS_DRIFT_TOL:
            mass_bad.append(f"{rid}:{drift:.2e}")
        for s in ts:
            for k, v in s.items():
                if isinstance(v, float) and not math.isfinite(v):
                    finite_bad.append(rid)
                    break
        if rec["kind"] in ("dose", "full", "sham", "nodir"):
            g0 = ts[0]["gated_mass"]
            if abs(g0 - rec["selection"]["gated_mass"]) > 1e-9 * max(m0, 1):
                dye_bad.append(f"{rid}:init")
            for s in ts:
                if abs(s["gated_mass"] - g0) > DYE_TOL * max(m0, 1.0):
                    dye_bad.append(rid)
                    break
            # exact dose of TOTAL mass (partial last cell, attenuated)
            if rec["kind"] == "dose":
                if abs(g0 / max(m0, 1e-12) - rec["dose"]) > 1e-9:
                    dose_bad.append(f"{rid}:{g0 / max(m0, 1e-12):.5f}")
        if rec["kind"] == "paireddark":
            rows0 = rec.get("dye_rows") or []
            tracks = [s.get("dye_tracks") for s in ts]
            if len(rows0) != len(H.DOSE_LAYOUT_ROWS) or any(
                    t is None or len(t) != len(rows0) for t in tracks):
                dye_bad.append(f"{rid}:rows")
            else:
                for i, row in enumerate(rows0):
                    g0r = row["gated_mass"]
                    if abs(g0r / max(m0, 1e-12) - row["dose"]) > 1e-9:
                        dose_bad.append(f"{rid}:row{row['dose']}")
                    for t in tracks:
                        if abs(t[i]["gated_mass"] - g0r) > \
                                DYE_TOL * max(m0, 1.0):
                            dye_bad.append(f"{rid}:row{i}")
                            break
                    if abs(row["target_mass"] - g0r) > 1e-9 * max(m0, 1.0):
                        dose_bad.append(f"{rid}:target{i}")
        # light field recomputation (offline, no JAX)
        n = rec["size"]
        if rec["light"] == "lamp":
            fy, fx = H.PLACEMENTS[rec["placement"]]
            lamp = H.lamp_field(n, fy * n, fx * n)
        elif rec["light"] == "uniform":
            lamp = np.full((n, n), H.uniform_level(n))
        else:
            lamp = np.zeros((n, n))
        if H.array_digest(lamp) != rec["lamp_digest"]:
            lamp_bad.append(rid)
        # frame masses agree with the recorded trace at the same times
        fz = frames[rid]
        fmass = [float(a.sum()) for a in fz["a_tot"]]
        ok = True
        for t, fm in zip(fz["times"], fmass):
            s = next((x for x in ts if x["t"] == int(t)), None)
            if s is None or abs(fm - s["mass"]) > FRAME_MASS_RTOL * s["mass"]:
                ok = False
        if not ok:
            mass_bad.append(f"{rid}:frames")
    chk("mass_conservation", not mass_bad, "; ".join(mass_bad[:6]) or
        f"drift <= {MASS_DRIFT_TOL:g} in {len(records)} cases")
    chk("dye_conservation", not dye_bad, "; ".join(sorted(set(dye_bad))[:6]) or
        f"gated mass constant to {DYE_TOL:g}")
    chk("exact_dose_targets", not dose_bad, "; ".join(dose_bad[:6]) or
        "every dose is the exact target fraction of total mass")
    chk("lamp_fields", not lamp_bad, "; ".join(lamp_bad[:6]) or
        "recomputed light fields match recorded digests")
    chk("finite_values", not finite_bad, sorted(set(finite_bad))[:6] or "ok")

    # --- matched starts -------------------------------------------------
    a0 = {r["a0_digest"] for r in records.values()}
    chk("matched_start_states", len(a0) == 1,
        f"{len(a0)} distinct initial digests" +
        (" (all cases share one settled start)" if len(a0) == 1 else ""))
    c0 = records[manifest["expected_case_ids"][0]]["timeseries"][0]
    same_c0 = all(
        r["timeseries"][0]["cent_total"] == c0["cent_total"]
        and abs(r["timeseries"][0]["mass"] - c0["mass"]) < 1e-9
        for r in records.values())
    chk("matched_t0_metrics", same_c0, "identical t=0 mass and centroid")
    vers = {json.dumps(r["versions"], sort_keys=True) for r in records.values()}
    chk("consistent_versions", len(vers) == 1, vers)

    # --- control identities ---------------------------------------------
    ident = []

    def identical(a, b, label):
        if a in frames and b in frames:
            d = float(np.max(np.abs(frames[a]["final_a_tot"] -
                                    frames[b]["final_a_tot"])))
            ident.append(dict(pair=label, max_abs_diff=d,
                             bitwise=d == 0.0, ok=d <= IDENT_ATOL))
        else:
            # pair not part of this mode's design (e.g. smoke has one
            # placement); the completeness check covers real absences.
            ident.append(dict(pair=label, max_abs_diff=None, ok=None))

    def _pairs(prefix):
        return [i for i in ident if i["ok"] is not None
                and i["pair"].startswith(prefix)]

    identical("dark", "d000_pN", "dark == d000_pN")
    identical("d000_pN", "d000_pS", "d000_pN == d000_pS")
    identical("d000_pN", "d000_pW", "d000_pN == d000_pW")
    if "sham_d020_core_pN" in records:
        identical("sham_d020_core_pN", "dark", "sham == dark")
    if "paireddark" in records:
        identical("paireddark", "dark", "paireddark == dark")
    for p in H.PLACEMENTS:
        identical(f"d100_{p}", f"native_{p}", f"d100_{p} == native_{p}")
    chk("identity_0pct_is_dark",
        all(i["ok"] for i in _pairs(("dark ==", "d000_", "sham",
                                    "paireddark"))),
        "; ".join(f"{i['pair']}: {i['max_abs_diff']}" for i in
                  _pairs(("dark ==", "d000_", "sham", "paireddark"))
                  if not i["ok"]))
    chk("identity_100pct_is_native",
        all(i["ok"] for i in ident if i["ok"] is not None
            and "native" in i["pair"]),
        "; ".join(f"{i['pair']}: {i['max_abs_diff']}" for i in ident
                  if i["ok"] is not None and "native" in i["pair"]
                  and not i["ok"]))

    valid = all(c["ok"] for c in checks)
    return checks, valid, ident

# ---------------------------------------------------------------------------
# Results
# ---------------------------------------------------------------------------

def derive_all(records):
    for rid, rec in records.items():
        rec["derived"] = H.case_derived(rec)
    return records


def control_table(records):
    rows = []
    for rid in sorted(records):
        d = records[rid]["derived"]
        rows.append(dict(case_id=rid, kind=records[rid]["kind"],
                         dose=records[rid]["dose"],
                         steer_key=d["steer_key"],
                         steer=d["steer"],
                         approach_dense=d["approach_dense"],
                         approach_total=d["approach_total"],
                         detached=d["detached"], spread=d["spread"],
                         cohesion_ratio=d["cohesion_ratio"],
                         speed=d["speed"]))
    return rows


def summary(manifest, checks, valid, ident, records, verdicts):
    dose_rows = []
    for v in verdicts["dose_layouts"]:
        row = dict(dose=v["dose"], layout=v["layout"],
                   established=v["established"],
                   selective_ok=all(
                       x.get("selective_host_contrast")
                       for x in v["per"].values()
                       if isinstance(x, dict) and x.get("status") != "missing"),
                   steer_by_placement={
                       p: (x.get("steer") if isinstance(x, dict) else None)
                       for p, x in v["per"].items()})
        dose_rows.append(row)
    return dict(
        mode=manifest["mode"],
        valid=bool(valid),
        smoke_excluded_from_results=manifest["mode"] == "smoke",
        n_expected=len(manifest["expected_case_ids"]),
        n_records=len(records),
        checks=checks,
        identities=ident,
        dose_table=dose_rows,
        full_arm=verdicts["full_arm"],
        smallest_steering_dose=verdicts["smallest_steering_dose"],
        benchmark=H.BENCHMARK,
        controls=control_table(records),
    )


def write_result_md(out: Path, s):
    mode = s["mode"]
    lines = [f"# Graft lane — {mode} results", ""]
    if s["smoke_excluded_from_results"]:
        lines += ["**Smoke rehearsal: excluded from all results.**", ""]
    lines += [f"Valid plumbing: **{s['valid']}** "
              f"({s['n_records']}/{s['n_expected']} cases).", ""]
    lines += ["## Checks", "",
              "| check | ok | detail |", "|---|---|---|"]
    for c in s["checks"]:
        lines.append(f"| {c['name']} | {c['ok']} | {c['detail'][:90]} |")
    lines += ["", "## Control identities (0% dark / 100% intact)", "",
              "| pair | max abs diff | ok |", "|---|---|---|"]
    for i in s["identities"]:
        d = "n/a" if i["max_abs_diff"] is None else f"{i['max_abs_diff']:.3e}"
        lines.append(f"| {i['pair']} | {d} | {i['ok']} |")
    if mode == "screen" and s["valid"]:
        lines += ["", "## Dose response (steer metric per placement)", "",
                  "| dose | layout | pN | pS | pW | established |",
                  "|---|---|---|---|---|---|"]
        for r in s["dose_table"]:
            v = r["steer_by_placement"]
            f = (lambda x: "n/a" if x is None else f"{x:+.3f}")
            lines.append(f"| {r['dose']:.2f} | {r['layout']} | "
                         f"{f(v.get('pN'))} | {f(v.get('pS'))} | "
                         f"{f(v.get('pW'))} | {r['established']} |")
        lines += ["", f"Benchmark: fractional distance reduction > "
                      f"{s['benchmark']} for **every** placement "
                      f"(matched blind control beaten, graft attached, "
                      f"no spreading, dense body speed > "
                      f"{H.MIN_SPEED} cells/frame).", "",
                      f"**Smallest steering dose: "
                      f"{s['smallest_steering_dose']}** "
                      + ("" if s["smallest_steering_dose"] is not None
                         else "(no dose/layout clears the bar — a valid null)"
                         if s["valid"] else "(plumbing invalid)"), ""]
        lines += ["## 100% (intact) arm vs native", ""]
        for f in s["full_arm"]:
            lines.append(f"- {f['placement']}: approach {f['approach']:+.3f} "
                         f"(native {f['native_approach']:+.3f})")
        lines += ["", "## Key controls", ""]
        for r in s["controls"]:
            if r["case_id"] in ("dark", "sham_d020_core_pN",
                                "frozen_d020_core_pN", "nodir_d020_core",
                                "nodir_d100") or r["kind"] == "zero":
                st = "n/a" if r["steer"] is None else f"{r['steer']:+.3f}"
                lines.append(f"- {r['case_id']}: steer {st}, detached "
                             f"{r['detached']}, spread {r['spread']}")
        lines += ["", "Dose values are not assumed monotone; read the table "
                      "as a grid, not a curve.", "",
                  "## Replay", "",
                  "```\npython -m study.light.graft.run --mode screen "
                  "--out RUNDIR --workers 6\n"
                  "python -m study.light.graft.score --input RUNDIR "
                  "--out SCOREDIR\n```", ""]
    (out / "RESULT.md").write_text("\n".join(lines))


# ---------------------------------------------------------------------------
# Figure (Pillow only)
# ---------------------------------------------------------------------------

def _font(size=13):
    try:
        return ImageFont.load_default(size=size)
    except TypeError:
        return ImageFont.load_default()


def _frame_img(a: np.ndarray, gate: np.ndarray, px: int) -> Image.Image:
    a = a.astype(np.float64)
    m = a.max()
    g = (a / m * 255).astype(np.uint8) if m > 0 else np.zeros(a.shape, np.uint8)
    img = np.stack([g, g, g], axis=-1)
    hot = gate > 0.5
    img[hot] = [255, 70, 70]
    return Image.fromarray(img).resize((px, px), Image.NEAREST)


def render_figure(out: Path, manifest, records, verdicts):
    n = None
    for rec in records.values():
        n = rec["size"]
        break
    if n is None:
        return
    strip_ids = [i for i in ("dark", "d020_core_pN", "d010_core_pN",
                              "d100_pN", "native_pN") if i in records]
    strip_ids = strip_ids[:3]
    PX = 88
    pad = 10
    head = 34
    W = 1500
    panelA_h = head + len(strip_ids) * (PX + 6)
    canvas = Image.new("RGB", (W, 1150), "white")
    d = ImageDraw.Draw(canvas)
    fnt, small = _font(14), _font(11)

    d.text((pad, 6), f"graft lane — {manifest['mode']}", font=fnt, fill="black")

    x0 = pad
    for row, rid in enumerate(strip_ids):
        y = head + row * (PX + 6)
        d.text((x0, y - 12), rid, font=small, fill="black")
        fz = np.load(Path(manifest["_frames_dir"]) / f"{rid}.npz")
        for i, (a, g) in enumerate(zip(fz["a_tot"], fz["gate"])):
            canvas.paste(_frame_img(a, g, PX), (x0 + i * (PX + 2), y))

    # Panel B: blind-host trajectories toward pN lamp (core layout)
    yB = panelA_h + 20
    d.text((pad, yB), "blind-host centroid paths (core layout, pN lamp)",
           font=small, fill="black")
    S = 300
    ox, oy = pad, yB + 16
    d.rectangle([ox, oy, ox + S, oy + S], outline="black")
    colors = ["#1f77b4", "#ff7f0e", "#2ca02c", "#d62728", "#9467bd",
              "#8c564b", "#e377c2"]
    fy, fx = H.PLACEMENTS["pN"]
    lx, ly = ox + fx * S / n, oy + fy * S / n
    d.line([(lx, oy), (lx, oy + S)], fill="#bbbbbb")
    d.line([(ox, ly), (ox + S, ly)], fill="#bbbbbb")
    d.ellipse([lx - 5, ly - 5, lx + 5, ly + 5], outline="black", width=2)
    d.text((lx + 6, ly - 12), "lamp", font=small, fill="black")
    ci = 0
    for dose in H.DOSES:
        rid = f"{H.DOSE_TAG[dose]}_core_pN"
        if rid not in records:
            continue
        pts = [s["cent_blind"] for s in records[rid]["timeseries"]
               if s["cent_blind"] is not None]
        if len(pts) < 2:
            continue
        col = colors[ci % len(colors)]
        ci += 1
        for a, b in zip(pts[:-1], pts[1:]):
            d.line([(ox + a[1] * S / n, oy + a[0] * S / n),
                    (ox + b[1] * S / n, oy + b[0] * S / n)],
                   fill=col, width=2)
        d.text((ox + S + 6 + (ci // 8) * 70, oy + ci * 13),
               f"{dose:.2f}", font=small, fill=col)

    # Panel C: dose response, min over placements
    ox2, oy2 = pad + 480, yB
    d.text((ox2, oy2), f"steer vs dose (min over placements; benchmark "
                      f"{H.BENCHMARK})", font=small, fill="black")
    gx, gy, gw, gh = ox2, oy2 + 16, 420, 280
    d.rectangle([gx, gy, gx + gw, gy + gh], outline="black")
    ymin, ymax = -0.35, 0.55
    for val, label in ((0.0, "0"), (H.BENCHMARK, "0.05")):
        py = gy + gh - (val - ymin) / (ymax - ymin) * gh
        d.line([(gx, py), (gx + gw, py)],
               fill="#cccccc" if val == 0 else "#999999")
        d.text((gx + gw + 4, py - 6), label, font=small, fill="black")
    ci = 0
    for lay in H.LAYOUTS:
        xs, ys = [], []
        for dose in H.DOSES:
            per = []
            for p in H.PLACEMENTS:
                rid = f"{H.DOSE_TAG[dose]}_{lay}_{p}"
                r = records.get(rid)
                per.append(None if r is None else r["derived"]["steer"])
            per = [q for q in per if q is not None]
            if not per:
                continue
            xs.append(dose)
            ys.append(min(per))
        if xs:
            col = colors[ci % len(colors)]
            ci += 1
            pts = [(gx + (math.log10(x) + 2) / 2.6 * gw,
                    gy + gh - (max(min(y, ymax), ymin) - ymin) /
                    (ymax - ymin) * gh) for x, y in zip(xs, ys)]
            d.line(pts, fill=col, width=2)
            for pt in pts:
                d.ellipse([pt[0] - 2, pt[1] - 2, pt[0] + 2, pt[1] + 2],
                          fill=col)
    for i, lay in enumerate(H.LAYOUTS):
        d.text((gx + i * 90, gy + gh + 6), lay, font=small,
               fill=colors[i % len(colors)])
    d.text((gx, gy + gh + 22), "controls: dark / d000 / sham ~ 0 "
                              "(identity-checked); see RESULT.md",
           font=small, fill="black")

    canvas.save(out / "figure.png")


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="graft lane scorer")
    ap.add_argument("--input", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args(argv)

    inp = Path(args.input)
    out = Path(args.out)
    if not (inp / "manifest.json").exists():
        print(f"no manifest.json in {inp}", file=sys.stderr)
        return 1
    if out.exists() and any(out.iterdir()):
        raise SystemExit(f"output dir {out} must be fresh")
    out.mkdir(parents=True)

    manifest, records, frames, errors = load_run(inp)
    res = run_checks(manifest, records, frames, errors, inp)
    checks, valid = res[0], res[1]
    ident = res[2] if len(res) > 2 else []

    records = derive_all(records)
    verdicts = H.lane_verdicts(records)
    s = summary(manifest, checks, valid, ident, records, verdicts)
    manifest["_frames_dir"] = str(inp / "frames")
    H.dump_json(out / "summary.json", s)
    write_result_md(out, s)
    try:
        render_figure(out, manifest, records, verdicts)
    except Exception as e:  # figure is display, never a validity failure
        (out / "figure_error.txt").write_text(f"{type(e).__name__}: {e}")

    print(f"valid={s['valid']} cases={s['n_records']}/{s['n_expected']} "
          f"smallest_steering_dose={s['smallest_steering_dose']}")
    for c in s["checks"]:
        if not c["ok"]:
            print(f"  FAILED CHECK {c['name']}: {c['detail']}",
                  file=sys.stderr)
    return 0 if s["valid"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
