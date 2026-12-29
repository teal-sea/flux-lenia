"""Fable lane scorer: offline, no JAX.

    python -m study.light.fable.score --input DIR --out NEWDIR

Exit 0 for a complete valid run whatever its answers, 1 for anything missing,
mismatched or corrupted (then every verdict is withheld, not negative).
Thresholds are applied to unrounded values.
"""
from __future__ import annotations

import argparse
import math
import statistics
from pathlib import Path
import sys

import numpy as np

from study.light.fable import common as C
from study.light.graft import helpers as H

MIN_SPAWNS = 10          # of 12
MIN_MASKS = 2            # of 3
PLACEMENT_MEDIAN = 0.05
DIMMING_MEDIAN = 0.02
REPLAY_TOL = 1e-9        # recomputed selections, light input and step-0 evidence
MOMENT_TOL = {"float16": 2e-3, "float32": 1e-6, "float64": 1e-9}


# ---------------------------------------------------------------- loading

def load_run(inp: Path):
    """(manifest, starts, records, frames, errors); damage becomes an error."""
    errors, starts, records, frames = [], {}, {}, {}
    try:
        manifest = C.read_json(inp / "manifest.json")
        mode = manifest["mode"]
        roster = C.build_roster(mode)
    except Exception as e:  # noqa: BLE001
        return {}, {}, {}, {}, ["manifest: %s" % type(e).__name__]
    for folder, want in (
            ("starts", {"s%d%s" % (s, x) for s in C.SPAWNS[mode] for x in (".json", ".npz")}),
            ("records", {c["case_id"] + ".json" for c in roster}),
            ("frames", {c["case_id"] + ".npz" for c in roster}),
            ("failures", set())):
        d = inp / folder
        got = {p.name for p in d.iterdir()} if d.is_dir() else set()
        errors += ["missing %s/%s" % (folder, n) for n in sorted(want - got)]
        errors += ["unexpected %s/%s" % (folder, n) for n in sorted(got - want)]

    def arrays(path, sha):
        if H.sha256_file(path) != sha:
            raise ValueError("file hash mismatch")
        with np.load(path) as z:
            out = {k: z[k] for k in z.files}
        if not all(np.isfinite(a).all() for a in out.values()):
            raise ValueError("non-finite array")
        return out

    for s in C.SPAWNS[mode]:
        try:
            info = C.read_json(inp / "starts" / ("s%d.json" % s))
            starts[s] = dict(info=info, **arrays(inp / "starts" / ("s%d.npz" % s),
                                                 info["npz_sha256"]))
        except Exception as e:  # noqa: BLE001
            errors.append("start s%d: %s: %s" % (s, type(e).__name__, e))
    for c in roster:
        i = c["case_id"]
        try:
            rec = C.read_json(inp / "records" / (i + ".json"))
            frames[i] = arrays(inp / "frames" / (i + ".npz"), rec["frames_sha256"])
            records[i] = rec
        except Exception as e:  # noqa: BLE001
            errors.append("%s: %s: %s" % (i, type(e).__name__, e))
    return manifest, starts, records, frames, errors


# ---------------------------------------------------------------- integrity

def _close(a, b, tol=REPLAY_TOL):
    if a is None or b is None:
        return a is b
    return abs(a - b) <= tol * max(1.0, abs(a), abs(b))


def check_start(s: int, st: dict, mode: str) -> list[str]:
    """The saved arrays are the declared ones and the regions follow the rule."""
    info, bad = st["info"], []
    if info["spawn"] != s or info["mode"] != mode:
        bad.append("identity")
    if H.array_digest(st["A0"]) != info["a0_digest"] or np.any(st["Gf0"] != 0):
        bad.append("arrays")
    # Tolerance only for last-bit CPU differences in the partial cell weight.
    for lay, (gate, sel) in C.select_layouts(st["A0"].sum(axis=0), mode, s).items():
        saved = st["gate_" + lay]
        if H.array_digest(saved) != info["gate_digests"][lay] \
                or info["selections"][lay].get("shuffle_seed") != sel.get("shuffle_seed") \
                or np.max(np.abs(saved - gate)) > REPLAY_TOL:
            bad.append("selection " + lay)
    return bad


def check_record(c: dict, rec: dict, fz: dict, st: dict, lamps: dict, mode: str):
    """Yield (check name, problem) for one condition."""
    mp, ts, kind = C.MODES[mode], rec["timeseries"], c["kind"]
    gated = kind in ("partial", "label", "sham", "paireddark")
    if any(rec.get(k) != v for k, v in c.items()) or rec["mode"] != mode:
        yield "roster_and_labels", "case definition"
    if (rec["settle_steps"], rec["assay_steps"], rec["sample_every"], rec["size"]) != (
            mp["settle"], mp["assay"], mp["sample_every"], C.SIZE) \
            or [s["t"] for s in ts] != list(range(0, mp["assay"] + 1, mp["sample_every"])):
        yield "clock_and_endpoints", "times"
        return
    if rec["versions"] != C.VERSIONS or len(rec["cpu_affinity"]) != 1:
        yield "runtime", "versions or CPU pinning"

    # -- same start, right region, right lamp
    tot0, field = st["A0"].sum(axis=0), C.light_field(c, lamps)
    gates = {lay: st["gate_" + lay] for lay in C.LAYOUTS}
    gate0 = C.condition_gate(c, gates)
    if rec["a0_digest"] != st["info"]["a0_digest"]:
        yield "matched_starts", "start digest"
    want = None
    if kind == "paireddark":
        want = [st["info"]["gate_digests"][lay] for lay in C.LAYOUTS]
    elif gated:
        want = [H.array_digest(gate0)]
    if rec["gate0_digests"] != want:
        yield "roster_and_labels", "sensing region"
    if rec["light_digest"] != H.array_digest(field) \
            or rec["lamp_pos"] != C.lamp_position(c["lamp"]):
        yield "lamps", "field or position"
    light = C.initial_light(tot0, gate0, field)
    if any(not _close(light[k], rec["initial_light"][k]) for k in light):
        yield "lamps", "initial light input"

    # -- conservation and dose (original tolerances)
    m0 = ts[0]["mass"]
    if any(abs(s["mass"] - m0) > H.MASS_TOL * m0 for s in ts):
        yield "mass_conservation", "drift"
    if not _close(m0, float(tot0.sum())):
        yield "matched_starts", "step-0 mass"
    series = []
    if kind == "paireddark":
        if any([(r["dose"], r["layout"]) for r in s["dye_tracks"]]
               != [(C.DOSE, lay) for lay in C.LAYOUTS] for s in ts):
            yield "roster_and_labels", "passive selections"
            return
        series = [(C.DOSE, [s["dye_tracks"][i]["gated_mass"] for s in ts])
                  for i in range(len(C.LAYOUTS))]
    elif gated or kind == "full":
        dose = {"sham": 0.0, "full": 1.0}.get(kind, C.DOSE)
        series = [(dose, [s["gated_mass"] for s in ts])]
    for dose, g in series:
        if abs(g[0] / m0 - dose) > 1e-9:
            yield "exact_dose", "gated fraction %r" % (g[0] / m0)
        if any(abs(x - g[0]) > H.DYE_TOL * max(m0, 1.0) for x in g):
            yield "dye_conservation", "drift"

    # -- required measurements present; step 0 replays from the saved arrays
    need = ["cent_total"] + (["cent_blind"] if kind in ("partial", "label") else [])
    if any(s[k] is None for s in ts for k in need) \
            or (kind == "paireddark" and any(r["host_cent"] is None
                                             for s in ts for r in s["dye_tracks"])):
        yield "required_values", "missing center"
        return
    used = gate0 if gated and kind != "paireddark" else (
        np.ones_like(tot0) if kind == "full" else None)
    now, then = C.intact_sample(tot0, used), ts[0]["intact"]
    if len(now["components"]) != len(then["components"]) \
            or not _close(now["total_mass"], then["total_mass"]) \
            or any(not _close(a[k], b[k]) for a, b in zip(now["components"], then["components"])
                   for k in ("area", "mass", "blind_mass")):
        yield "matched_starts", "step-0 body evidence"

    # -- raw frames belong to this time series
    if [int(t) for t in fz["times"]] != list(range(mp["frame_every"], mp["assay"],
                                                   mp["frame_every"])) \
            or fz["a_tot"].shape != (len(fz["times"]), C.SIZE, C.SIZE) \
            or fz["final_a_tot"].shape != (C.SIZE, C.SIZE) \
            or gated != ("gate" in fz and "final_gate" in fz):
        yield "raw_frames", "shape or times"
        return
    if fz["final_a_tot"].dtype != (np.float64 if c["local"] in C.EXACT_FINAL else np.float32):
        yield "raw_frames", "final precision"
    by_t = {s["t"]: s for s in ts}
    for i, t in enumerate([int(t) for t in fz["times"]] + [mp["assay"]]):
        last = t == mp["assay"]
        a = fz["final_a_tot"] if last else fz["a_tot"][i]
        tol, a, s = MOMENT_TOL[a.dtype.name], a.astype(np.float64), by_t[t]
        pairs = [(a, s["intact"]["moment_total"])]
        if kind in ("partial", "label"):
            g = (fz["final_gate"] if last else fz["gate"][i])[0].astype(np.float64)
            tol = max(tol, MOMENT_TOL["float32"]) if last else tol
            pairs.append((a * (1 - g), s["intact"]["moment_blind"]))
            if abs(float((a * g).sum()) - s["gated_mass"]) > H.FRAME_MASS_RTOL * m0:
                yield "raw_frames", "gated mass at %d" % t
        if abs(float(a.sum()) - s["mass"]) > H.FRAME_MASS_RTOL * m0 or any(
                m is None or np.max(np.abs(np.array(C.moments(w)) - m)) > tol
                for w, m in pairs):
            yield "raw_frames", "disagree with samples at %d" % t


CHECKS = ("complete", "manifest", "hash_pins", "scorer_source", "starts_and_regions",
          "unique_starts_and_choices", "roster_and_labels", "clock_and_endpoints",
          "runtime", "matched_starts", "lamps", "mass_conservation", "exact_dose",
          "dye_conservation", "required_values", "raw_frames", "matched_controls",
          "neutral_label", "paired_dark_regions")


def run_checks(manifest, starts, records, frames, errors):
    bad: dict[str, list[str]] = {k: [] for k in CHECKS}
    identities = []
    bad["complete"] += errors
    if not manifest:
        return bad, identities
    mode = manifest["mode"]
    if manifest != C.frozen_manifest(mode, manifest.get("source_sha256", {})):
        bad["manifest"].append("differs from the frozen design")
    bad["hash_pins"] += C.pin_errors(manifest.get("source_sha256", {}))
    here = C.source_hashes()
    bad["scorer_source"] += [r for r, h in here.items()
                             if manifest.get("source_sha256", {}).get(r) != h]
    lamps = C.load_lamps()

    for s, st in starts.items():
        try:
            bad["starts_and_regions"] += ["s%d %s" % (s, b) for b in check_start(s, st, mode)]
        except Exception as e:  # noqa: BLE001
            bad["starts_and_regions"].append("s%d %s" % (s, type(e).__name__))
    infos = [st["info"] for st in starts.values()]
    a0 = {i.get("a0_digest") for i in infos}
    chosen = [d for i in infos for d in i.get("gate_digests", {}).values()]
    if len(a0) != len(infos) or len(set(chosen)) != len(infos) * len(C.LAYOUTS):
        bad["unique_starts_and_choices"].append("repeated start or region")

    for c in C.build_roster(mode):
        i, st = c["case_id"], starts.get(c["spawn"])
        if i not in records or st is None:
            continue
        try:
            for name, why in check_record(c, records[i], frames[i], st, lamps, mode):
                bad[name].append("%s: %s" % (i, why))
        except Exception as e:  # noqa: BLE001  malformed content is invalid data
            bad["required_values"].append("%s: %s" % (i, type(e).__name__))

    for s in C.SPAWNS[mode]:
        pre = "s%d_" % s
        for a, b in C.IDENTITIES:
            if pre + a not in frames or pre + b not in frames:
                continue  # already reported as incomplete
            fa, fb = frames[pre + a], frames[pre + b]
            keys = ["final_a_tot"] + (["final_gate"] if a.startswith("label_") else [])
            try:
                diff = max(float(np.max(np.abs(fa[k].astype(np.float64)
                                               - fb[k].astype(np.float64)))) for k in keys)
            except Exception:  # noqa: BLE001
                diff = None
            ok = diff is not None and diff <= H.IDENTITY_ATOL
            identities.append(dict(spawn=s, a=a, b=b, max_abs_diff=diff, ok=ok))
            if not ok:
                bad["matched_controls"].append("%s%s vs %s: %s" % (pre, a, b, diff))
        lab, ref = records.get(pre + "label_d040_disp0_pN"), records.get(pre + "d040_disp0_pN")
        if lab and ref and (not lab.get("tag_digest")
                            or lab["tag_digest"] == ref.get("tag_digest")):
            bad["neutral_label"].append(pre + "label was not perturbed")
        # Each blind subset must start exactly where its own passive twin does.
        dark = records.get(pre + "paireddark")
        for lay in C.LAYOUTS if dark else ():
            for p in C.LAMPS:
                rec = records.get("%sd040_%s_%s" % (pre, lay, p))
                try:
                    if rec:
                        row = dark["timeseries"][0]["dye_tracks"][C.LAYOUTS.index(lay)]
                        x, y = row["host_cent"], rec["timeseries"][0]["cent_blind"]
                        if H.torus_dist(*x, *y, C.SIZE) > 1e-6:
                            bad["paired_dark_regions"].append("%s%s %s" % (pre, lay, p))
                except Exception as e:  # noqa: BLE001
                    bad["paired_dark_regions"].append(pre + lay + " " + type(e).__name__)
    return bad, identities


# ---------------------------------------------------------------- per-start verdicts

def over(x) -> bool:
    return x is not None and x > H.BENCHMARK


def intact_step(s: dict) -> list[str]:
    """Failed intact requirements at one sample."""
    parts, bad = s["components"], []
    if len(parts) != 1:
        bad.append("component_count")
    # The body is the single significant component; with several, the largest is
    # only described, and component_count has already failed.
    body = parts[0] if parts else dict(mass=0.0, blind_mass=0.0)
    if not body["mass"] >= C.BODY_MIN_FRAC * s["total_mass"]:
        bad.append("mass_in_body")
    if not body["blind_mass"] >= C.BODY_MIN_FRAC * s["blind_mass"]:
        bad.append("blind_mass_in_body")
    for k in ("moment_total", "moment_blind"):
        if s[k] is None or any(not math.hypot(*z) >= C.MIN_MOMENT for z in s[k]):
            bad.append(k)
    return bad


def intact_trial(rec: dict) -> dict:
    """One lamp, one mask. Material checks are combined later."""
    ts = rec["timeseries"]
    failed = {}
    for s in ts:
        for name in intact_step(s["intact"]):
            failed.setdefault(name, []).append(s["t"])
    ends = [s["intact"]["components"] for s in (ts[0], ts[-1])]
    body = None
    if all(len(e) == 1 for e in ends):
        body = H.approach(*[H.torus_dist(*e[0]["centroid"], *rec["lamp_pos"], rec["size"])
                            for e in ends])
    whole = rec["derived"]["approach_total"]
    return dict(passed=not failed and over(whole) and over(body),
                failed_samples=failed, whole_approach=whole, body_approach=body,
                component_counts=[len(s["intact"]["components"]) for s in ts])


FAILS = (("over_benchmark", False, "not_over_5pct"),
         ("beats_control", False, "not_over_zero_sensing"),
         ("selective_host_contrast", False, "not_over_own_dark_projection"),
         ("detached", True, "detached"), ("spread", True, "spread"))


def failed_checks(per: dict) -> list[str]:
    if "beats_control" not in per:
        return [per.get("status", "missing")]
    out = [name for key, bad, name in FAILS if bool(per[key]) is bad]
    return out + ([] if per["speed"] > H.MIN_SPEED else ["too_slow"])


def judge_start(recs: dict[str, dict]) -> dict:
    """All results of one start; `recs` is keyed by the local condition id."""
    for r in recs.values():
        r["derived"] = H.case_derived(r)
    whole = lambda i: recs[i]["derived"]["approach_total"]  # noqa: E731
    dark = recs["paireddark"]
    shift = H.paired_dark_host_displacements(dark)
    layouts = {}
    for lay in C.LAYOUTS:
        v = H.dose_verdict(recs, C.DOSE, lay, shift)
        rows = [[r for r in s["dye_tracks"] if r["layout"] == lay][0]
                for s in (dark["timeseries"][0], dark["timeseries"][-1])]
        lamps = {}
        for p in C.LAMPS:
            rec, per = recs["d040_%s_%s" % (lay, p)], v["per"][p]
            d = rec["derived"]
            lamps[p] = dict(
                per, failed_checks=failed_checks(per), blind_approach=d["approach_blind"],
                same_blind_dark_approach=H.approach(*[
                    H.torus_dist(*r["host_cent"], *C.lamp_position(p), rec["size"])
                    for r in rows]),
                whole_approach=d["approach_total"], blind_disp=d["blind_disp"],
                dark_blind_disp=shift[(C.DOSE, lay)], cohesion_ratio=d["cohesion_ratio"],
                intact=intact_trial(rec))
        layouts[lay] = dict(
            material=v["established"],
            intact=v["established"] and all(x["intact"]["passed"] for x in lamps.values()),
            step0_failures=intact_step(
                recs["d040_%s_%s" % (lay, C.LAMPS[0])]["timeseries"][0]["intact"]),
            lamps=lamps)
    w = {name: {p: whole(fmt % p) for p in C.LAMPS} for name, fmt in (
        [(lay, "d040_" + lay + "_%s") for lay in C.LAYOUTS]
        + [("dim", "dim040_%s"), ("native", "native_%s"), ("all_sensing", "d100_%s"),
           ("zero_sensing", "d000_%s")])}
    ends = [recs["dark"]["timeseries"][k]["cent_total"] for k in (0, -1)]
    w["dark"] = {p: H.approach(*[H.torus_dist(*e, *C.lamp_position(p), C.SIZE)
                                 for e in ends]) for p in C.LAMPS}
    mean = {k: statistics.fmean(x.values()) for k, x in w.items()}
    n_mat = sum(layouts[m]["material"] for m in C.MASKS)
    n_int = sum(layouts[m]["intact"] for m in C.MASKS)
    return dict(
        layouts=layouts, whole=w, whole_mean=mean,
        material_masks=n_mat, material=n_mat >= MIN_MASKS,
        intact_masks=n_int, intact=n_int >= MIN_MASKS,
        start_suitable=sum(not layouts[m]["step0_failures"] for m in C.MASKS) >= MIN_MASKS,
        edge_minus_core={p: w["edge"][p] - w["core"][p] for p in C.LAMPS},
        edge_minus_core_mean=statistics.fmean(w["edge"][p] - w["core"][p] for p in C.LAMPS),
        north_sign_reversal=w["core"]["pN"] < 0 < w["edge"]["pN"],
        dispersed_mean=statistics.fmean(mean[m] for m in C.MASKS),
        dispersed_minus_dim=statistics.fmean(mean[m] for m in C.MASKS) - mean["dim"])


# ---------------------------------------------------------------- study verdicts

def paired(values: list[float], minimum: float) -> dict:
    n, med = sum(v > 0 for v in values), statistics.median(values)
    return dict(passed=n >= MIN_SPAWNS and med >= minimum, positive=n, of=len(values),
                median=med, required_positive=MIN_SPAWNS, required_median=minimum,
                values=values)


def study_verdicts(starts: dict[int, dict]) -> dict:
    """Spawn is the unit: masks and lamps are nested inside it."""
    if tuple(starts) != C.SPAWNS["screen"]:
        raise ValueError("study verdicts need exactly the 12 main starts")
    xs = list(starts.values())
    n_mat, n_int, n_ok = (sum(x[k] for x in xs) for k in
                          ("material", "intact", "start_suitable"))
    trials = [x["layouts"][m]["lamps"][p]["intact"]["failed_samples"]
              for x in xs for m in C.MASKS for p in C.LAMPS]
    later = lambda names: sum(any(t > 0 for n in names for t in f.get(n, []))  # noqa: E731
                              for f in trials)
    return dict(
        material=dict(passed=n_mat >= MIN_SPAWNS, spawns=n_mat, of=len(xs),
                      masks=sum(x["material_masks"] for x in xs), of_masks=3 * len(xs)),
        intact=dict(
            passed=n_int >= MIN_SPAWNS,
            status="supported" if n_int >= MIN_SPAWNS else
            "unsuitable starts" if n_ok < MIN_SPAWNS else "not supported",
            spawns=n_int, of=len(xs), masks=sum(x["intact_masks"] for x in xs),
            suitable_starts=n_ok, unsuitable_starts=len(xs) - n_ok,
            masks_failing_at_step0=sum(bool(x["layouts"][m]["step0_failures"])
                                       for x in xs for m in C.MASKS),
            dispersed_trials=len(trials),
            trials_not_one_component_after_step0=later(["component_count"]),
            trials_low_moment_after_step0=later(["moment_total", "moment_blind"]),
            trials_low_body_mass_after_step0=later(["mass_in_body", "blind_mass_in_body"])),
        placement=dict(paired([x["edge_minus_core_mean"] for x in xs], PLACEMENT_MEDIAN),
                       north_sign_reversals=sum(x["north_sign_reversal"] for x in xs)),
        dimming=paired([x["dispersed_minus_dim"] for x in xs], DIMMING_MEDIAN))


def frame_component_audit(records, frames) -> dict:
    """Informational: component counts recomputed from the rounded raw frames."""
    n = different = 0
    for i, rec in records.items():
        if rec["kind"] != "partial":
            continue
        by_t = {s["t"]: s for s in rec["timeseries"]}
        fz = frames[i]
        for t, a in zip([*map(int, fz["times"]), rec["assay_steps"]],
                        [*fz["a_tot"], fz["final_a_tot"]]):
            a = a.astype(np.float64)
            k = sum(len(y) >= C.BODY_MIN_AREA for y, _ in
                    C.components(a > C.BODY_REL_THR * a.max()))
            n += 1
            different += k != len(by_t[t]["intact"]["components"])
    return dict(frames=n, count_differs=different)


# ---------------------------------------------------------------- output

def per_trial(records) -> list[dict]:
    out = []
    for i, r in records.items():
        s0, s1 = r["timeseries"][0], r["timeseries"][-1]
        out.append(dict({k: r[k] for k in ("case_id", "spawn", "kind", "layout", "lamp",
                                           "lamp_scale", "initial_light", "final_a_digest")},
                        derived=r.get("derived") or H.case_derived(r),
                        cent_total=[s0["cent_total"], s1["cent_total"]],
                        cent_blind=[s0["cent_blind"], s1["cent_blind"]],
                        legacy_blobs=[s["n_blobs"] for s in r["timeseries"]]))
    return out


def pct(x) -> str:
    return "n/a" if x is None else "%+.3f%%" % (100 * x)


def report(s: dict, starts: dict) -> str:
    L = ["# Where sensing starts: held-out SYNTH_001, %s" % s["mode"], ""]
    if s["mode"] == "smoke":
        L += ["**Smoke rehearsal. Excluded from results; not a reason to proceed or stop "
              "beyond its validity checks.**", ""]
    L += ["Data valid: **%s** (%d of %d records)." % (s["valid"], s["records"], s["expected"]), ""]
    if not s["valid"]:
        L += ["**All verdicts are withheld. This is invalid data, not a negative result.**", ""]
        return "\n".join(L + ["- %s: %s" % (c["name"], "; ".join(c["problems"][:5]))
                              for c in s["checks"] if not c["ok"]]) + "\n"
    v = s["verdicts"]
    if v:
        m, i, p, d = (v[k] for k in ("material", "intact", "placement", "dimming"))
        yes = lambda x: "**Yes**" if x else "**No**"  # noqa: E731
        L += ["| Question | Answer | Evidence |", "|---|---|---|",
              "| Original material test repeats | %s | %d of 12 starts (10 needed), %d of 36 masks |"
              % (yes(m["passed"]), m["spawns"], m["masks"]),
              "| Intact movement | **%s** | %d of 12 starts; %d starts unsuitable at step 0 |"
              % (i["status"].capitalize(), i["spawns"], i["unsuitable_starts"]),
              "| Edge beats core by 5 points | %s | %d of 12 positive, median %s |"
              % (yes(p["passed"]), p["positive"], pct(p["median"])),
              "| Dispersed beats a dim lamp by 2 points | %s | %d of 12 positive, median %s |"
              % (yes(d["passed"]), d["positive"], pct(d["median"])), "",
              "These are operational consistency thresholds, not p-values. A missed "
              "advantage is not evidence of equivalence. Placement changes how much light "
              "is sampled; the initial input per condition is in `trials.json`.", "",
              "Prior north sign reversal (core < 0 < edge): %d of 12 starts." %
              p["north_sign_reversals"],
              "Intact checks over %d dispersed trials after step 0: %d were not one component, "
              "%d had a low circular moment, %d had too little mass in the body." % (
                  i["dispersed_trials"], i["trials_not_one_component_after_step0"],
                  i["trials_low_moment_after_step0"], i["trials_low_body_mass_after_step0"]), ""]
    L += ["## Paired whole-pattern distance reduction", "",
          "Means over the three lamps. Differences are percentage points.", "",
          "| Start | Core | Edge | Edge - core | North reversal | Dispersed | Dim lamp | "
          "Dispersed - dim | Full lamp | Dark |", "|---|" + "---:|" * 9]
    for k, x in starts.items():
        w = x["whole_mean"]
        L.append("| %d | %s | %s | %s | %s | %s | %s | %s | %s | %s |" % (
            k, pct(w["core"]), pct(w["edge"]), pct(x["edge_minus_core_mean"]),
            "yes" if x["north_sign_reversal"] else "no", pct(x["dispersed_mean"]), pct(w["dim"]),
            pct(x["dispersed_minus_dim"]), pct(w["native"]), pct(w["dark"])))
    L += ["", "## Every region, every lamp", "",
          "Blind is the initially non-sensing material; its dark column is the same "
          "material under no light. Core and edge are reported but do not count toward "
          "the material or intact verdicts.", "",
          "| Start | Region | Lamp | Blind | Same, dark | Whole | Material: failed checks | "
          "Intact: failed checks |", "|---|---|---|---:|---:|---:|---|---|"]
    for k, x in starts.items():
        for lay in C.LAYOUTS:
            for p, r in x["layouts"][lay]["lamps"].items():
                it = r["intact"]
                why = ["%s (%d samples)" % (n, len(t)) for n, t in it["failed_samples"].items()]
                why += [] if over(it["whole_approach"]) else ["whole not over 5%"]
                why += [] if over(it["body_approach"]) else ["body not over 5%"]
                L.append("| %d | %s | %s | %s | %s | %s | %s | %s |" % (
                    k, lay, p[1], pct(r["blind_approach"]), pct(r["same_blind_dark_approach"]),
                    pct(r["whole_approach"]), ", ".join(r["failed_checks"]) or "pass",
                    ", ".join(why) or "pass"))
    return "\n".join(L) + "\n"


def score(inp: Path, out: Path) -> dict:
    manifest, starts, records, frames, errors = load_run(inp)
    bad, identities = run_checks(manifest, starts, records, frames, errors)
    valid, mode = not any(bad.values()), manifest.get("mode")
    judged, verdicts, audit = {}, None, None
    if valid:
        for s in C.SPAWNS[mode]:
            judged[s] = judge_start({r["local"]: r for r in records.values()
                                     if r["spawn"] == s})
        audit = frame_component_audit(records, frames)
        if mode == "screen":
            verdicts = study_verdicts(judged)
    summary = dict(
        lane="fable", mode=mode, valid=valid, excluded_from_results=mode != "screen",
        records=len(records), expected=len(C.build_roster(mode)) if mode else None,
        verdicts=verdicts,
        checks=[dict(name=k, ok=not v, problems=v) for k, v in bad.items()],
        frame_component_audit=audit, identities=identities)
    C.write_json(out / "summary.json", summary)
    if valid:
        C.write_json(out / "starts.json", {str(k): v for k, v in judged.items()})
        C.write_json(out / "trials.json", per_trial(records))
    (out / "RESULT.md").write_text(report(summary, judged))
    return summary


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="fable lane scorer")
    ap.add_argument("--input", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args(argv)
    out = Path(args.out)
    if out.exists() and any(out.iterdir()):
        raise SystemExit("output directory must be fresh")
    out.mkdir(parents=True, exist_ok=True)
    s = score(Path(args.input), out)
    print("valid=%s mode=%s records=%s/%s" % (s["valid"], s["mode"], s["records"], s["expected"]))
    for c in s["checks"]:
        if not c["ok"]:
            print("FAILED %s: %s" % (c["name"], "; ".join(c["problems"][:5])), file=sys.stderr)
    return 0 if s["valid"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
