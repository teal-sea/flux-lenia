"""Independent audit and phone picture for the held-out sensing-placement screen.

    python -B study/light/fable_check/check.py --raw /abs/screen --scored /abs/scored --out /abs/new

Imports nothing from this project. Definitions are rewritten from
study/light/fable/PROTOCOL.md. Any disagreement stops the script with exit 1,
leaves a "failed" audit.json, and draws no picture.
"""
import argparse
import hashlib
import json
import math
import statistics
import sys
from collections import Counter
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[3]
N, STEPS, EVERY, DOSE = 128, 400, 20, 0.40
STARTS = range(2101, 2113)
LAMPS = {"pN": (0.2 * N, 0.5 * N), "pS": (0.8 * N, 0.5 * N), "pW": (0.5 * N, 0.2 * N)}
MASKS = ("disp0", "disp1", "disp2")
LAYOUTS = ("core", "edge") + MASKS
FRAME_TOL = 1e-5   # saved end frames are rounded to float32
EXACT_TOL = 1e-9   # full-precision time series
MIN_STARTS, MIN_MASKS = 10, 2
FIRST_SHUFFLE = 2026123001

checks, worst = Counter(), {}


class Disagreement(Exception):
    pass


def need(name, ok, detail=""):
    if not ok:
        raise Disagreement("%s: %s" % (name, detail))
    checks[name] += 1


def agree(name, a, b, tol):
    err = abs(a - b)
    need(name, err <= tol, "%r vs %r" % (a, b))   # NaN also fails
    worst[name] = max(worst.get(name, 0.0), float(err))


# ---------------------------------------------------------------- definitions

def wrap(d):
    """Shortest signed displacement on the periodic field."""
    return (np.asarray(d) + N / 2) % N - N / 2


def dist(a, b):
    return float(np.hypot(*wrap(np.subtract(a, b))))


def center(w):
    """Circular center (y, x) of a mass frame."""
    phase = np.exp(2j * np.pi * np.arange(N) / N)
    return [float(np.angle((w.sum(axis=k) * phase).sum()) % (2 * np.pi) * N / (2 * np.pi))
            for k in (1, 0)]


def approach(first, last, lamp):
    """Fraction of the starting distance to the lamp that was removed."""
    d = dist(first, lamp)
    return (d - dist(last, lamp)) / d


def offsets(c):
    y, x = np.indices((N, N))
    return np.hypot(wrap(y - c[0]), wrap(x - c[1]))


def rms(w, c):
    return math.sqrt(float((w * offsets(c) ** 2).sum() / w.sum()))


def mask_passes(lamp_results):
    """One mask passes only if that same mask passes under all three lamps."""
    return len(lamp_results) == 3 and all(lamp_results)


def start_passes(masks):
    return len(masks) == 3 and sum(masks) >= MIN_MASKS


def study_passes(starts):
    return len(starts) == 12 and sum(starts) >= MIN_STARTS


def attached(tot, gate):
    """Sensing and blind mass share a cell or a dense piece."""
    live = tot > 0.02 * tot.max()
    if np.any(live & (gate > 0.1) & (gate < 0.9)):
        return True
    todo = set(map(tuple, np.argwhere(tot > 0.08 * tot.max()).tolist()))
    while todo:
        stack, piece = [todo.pop()], []
        while stack:
            y, x = stack.pop()
            piece.append((y, x))
            for q in ((y + 1) % N, x), ((y - 1) % N, x), (y, (x + 1) % N), (y, (x - 1) % N):
                if q in todo:
                    todo.remove(q)
                    stack.append(q)
        at = tuple(np.array(piece).T)
        share = float((tot * gate)[at].sum() / tot[at].sum())
        if len(piece) >= 12 and 0.05 <= share <= 0.95:
            return True
    return False


# ---------------------------------------------------------------- loading

def roster():
    out = {}
    for s in STARTS:
        rows = [("dark", "dark", "none", None, 0.0), ("paireddark", "paireddark", "all", None, 0.0),
                ("sham_d040_core_pN", "sham", "core", "pN", 1.0),
                ("label_d040_disp0_pN", "label", "disp0", "pN", 1.0)]
        for p in LAMPS:
            rows += [("d040_%s_%s" % (lay, p), "partial", lay, p, 1.0) for lay in LAYOUTS]
            rows += [("dim040_" + p, "dim", "none", p, 0.4), ("native_" + p, "native", "none", p, 1.0),
                     ("d100_" + p, "full", "none", p, 1.0), ("d000_" + p, "zero", "none", p, 1.0)]
        for local, kind, layout, lamp, scale in rows:
            i = "s%d_%s" % (s, local)
            out[i] = dict(case_id=i, local=local, spawn=s, kind=kind, layout=layout,
                          lamp=lamp, lamp_scale=scale)
    return out


def read_json(path):
    def unique(pairs):
        need("no repeated JSON keys", len(dict(pairs)) == len(pairs), path)
        return dict(pairs)

    def nonfinite(x):
        raise Disagreement("non-finite number in %s" % path)
    return json.loads(path.read_text(), object_pairs_hook=unique, parse_constant=nonfinite)


def read_npz(path, sha):
    need("file hashes", hashlib.sha256(path.read_bytes()).hexdigest() == sha, path)
    with np.load(path, allow_pickle=False) as z:
        out = {k: z[k] for k in z.files}
    need("finite arrays", all(np.isfinite(a).all() for a in out.values()), path)
    return out


def digest(a):
    return hashlib.sha256(np.ascontiguousarray(a, dtype=np.float64).tobytes()).hexdigest()


def load(raw, scored):
    want, man = roster(), read_json(raw / "manifest.json")
    need("main screen only", man["lane"] == "fable" and man["mode"] == "screen"
         and man["spawns"] == list(STARTS) and man["dose"] == DOSE, "manifest")
    ids = [c["case_id"] for c in man["roster"]]
    need("roster", len(ids) == 372 and {c["case_id"]: c for c in man["roster"]} == want,
         "manifest roster has missing, repeated or changed cases")
    for rel, sha in man["source_sha256"].items():
        need("frozen sources", hashlib.sha256((ROOT / rel).read_bytes()).hexdigest() == sha, rel)
    for folder, names in (("records", {i + ".json" for i in want}),
                          ("frames", {i + ".npz" for i in want}),
                          ("starts", {"s%d.%s" % (s, e) for s in STARTS for e in ("json", "npz")}),
                          ("failures", set())):
        d = raw / folder
        got = {p.name for p in d.iterdir()} if d.is_dir() else set()
        need("roster", got == names, "%s: missing or extra %s" % (folder, sorted(got ^ names)[:4]))
    recs = {i: read_json(raw / "records" / (i + ".json")) for i in want}
    for i, r in recs.items():
        need("roster", all(r[k] == v for k, v in want[i].items()) and r["mode"] == "screen", i)
        need("clock", [s["t"] for s in r["timeseries"]] == list(range(0, STEPS + 1, EVERY))
             and (r["size"], r["settle_steps"], r["assay_steps"]) == (N, 360, STEPS), i)
    lit = [r["final_a_digest"] for r in recs.values() if r["kind"] in ("partial", "dim")]
    need("no copied results", len(set(lit)) == len(lit) == 216, "two lit cases ended identically")

    summary, judged, trials = (read_json(scored / f) for f in
                               ("summary.json", "starts.json", "trials.json"))
    need("scored run is valid", summary["valid"] is True and summary["mode"] == "screen"
         and summary["records"] == summary["expected"] == 372
         and all(c["ok"] for c in summary["checks"]), "summary.json")
    need("scored panel", list(judged) == [str(s) for s in STARTS], "starts.json")
    need("scored panel", len(trials) == 372 and {t["case_id"] for t in trials} == set(want), "trials.json")
    for t in trials:
        r = recs[t["case_id"]]
        need("scored panel", all(t[k] == r[k] for k in
                                 ("spawn", "layout", "lamp", "lamp_scale", "final_a_digest")), t["case_id"])
    return recs, summary, judged


# ---------------------------------------------------------------- one start

def check_regions(s, st, info):
    """The saved regions are the promised 40% core, edge and seeded shuffles."""
    tot = st["A0"].sum(axis=0)
    live, target = tot > 0.02 * tot.max(), DOSE * tot.sum()
    far = offsets(center(tot * live))
    for lay in LAYOUTS:
        g = st["gate_" + lay]
        need("start and mask digests", digest(g) == info["gate_digests"][lay], (s, lay))
        agree("40% of mass senses", float((tot * g).sum() / tot.sum()), DOSE, EXACT_TOL)
        on, off = live & (g > 0), live & (g == 0)
        need("region shape", g.min() >= 0 and g.max() <= 1 and not np.any(g[~live])
             and np.sum((g > 0) & (g < 1)) <= 1, (s, lay))
        if lay == "core":
            need("region shape", far[on].max() <= far[off].min() + 1e-9, (s, lay))
        elif lay == "edge":
            need("region shape", far[on].min() >= far[off].max() - 1e-9, (s, lay))
        else:
            seed = FIRST_SHUFFLE + 3 * (s - 2101) + int(lay[-1])
            need("shuffle seeds", info["selections"][lay]["shuffle_seed"] == seed, (s, lay))
            cells = np.argwhere(live)
            cells = cells[np.random.default_rng(seed).permutation(len(cells))]
            m = tot[tuple(cells.T)]
            again = np.zeros((N, N))
            again[tuple(cells.T)] = np.clip((target - (np.cumsum(m) - m)) / m, 0, 1)
            agree("shuffled mask rebuilt", float(np.abs(again - g).max()), 0.0, EXACT_TOL)
    return tot


def material(rec, control, dark_rows, end, lamp):
    """The six checks for one mask and one lamp, unrounded."""
    ts, last = rec["timeseries"], rec["timeseries"][-1]
    blind = [ts[0]["cent_blind"], last["cent_blind"]]
    moved, dark = (wrap(np.subtract(b, a)) for a, b in (blind, dark_rows))
    aim = wrap(np.subtract(lamp, blind[0]))
    aim = aim / np.hypot(*aim)
    tot = end["final_a_tot"].astype(np.float64)
    gate = end["final_gate"][0].astype(np.float64)
    bw = tot * (1 - gate)
    # The recorded end measurements must be those of the saved end frame.
    agree("end frame: blind center (cells)", dist(center(bw), blind[1]), 0.0, FRAME_TOL * N)
    agree("end frame: blind radius (cells)", rms(bw, center(bw)), last["rms_blind"], FRAME_TOL * N)
    agree("end frame: concentration", tot.max() / tot.mean(), last["concentration"],
          FRAME_TOL * last["concentration"])
    agree("end frame: occupancy", float((tot > 0.08 * tot.max()).mean()), last["occupancy"], 2 / N ** 2)
    need("end frame: attachment", attached(tot, gate) == last["contact"], rec["case_id"])

    def speed(points):
        return sum(dist(a, b) for a, b in zip(points, points[1:])) / STEPS
    steer = approach(*blind, lamp)
    v = speed([s["main_blob"]["centroid"] for s in ts if s["main_blob"]])
    strict = speed([s["intact"]["components"][0]["centroid"] for s in ts if s["intact"]["components"]])
    flags = dict(over_benchmark=steer > 0.05, beats_control=steer > control,
                 selective_host_contrast=bool(moved @ aim > dark @ aim),
                 detached=not last["contact"],
                 spread=last["rms_blind"] / ts[0]["rms_blind"] > 1.5
                 or last["concentration"] < 6 or last["occupancy"] > 0.45)
    good = all(flags[k] for k in ("over_benchmark", "beats_control", "selective_host_contrast")) \
        and not flags["detached"] and not flags["spread"]
    return dict(flags, steer=steer, control=control, speed=v, passed=good and v > 0.02,
                strict_speed_changes_answer=good and (v > 0.02) != (strict > 0.02))


def check_start(s, raw, recs, score, fields):
    info = read_json(raw / "starts" / ("s%d.json" % s))
    st = read_npz(raw / "starts" / ("s%d.npz" % s), info["npz_sha256"])
    need("start and mask digests", digest(st["A0"]) == info["a0_digest"] and info["spawn"] == s, s)
    tot0, get = check_regions(s, st, info), lambda local: recs["s%d_%s" % (s, local)]
    for r in (r for r in recs.values() if r["spawn"] == s):
        need("same start everywhere", r["a0_digest"] == info["a0_digest"], r["case_id"])
        if r["kind"] == "partial":
            need("mask used is the mask saved", r["gate0_digests"] ==
                 [info["gate_digests"][r["layout"]]], r["case_id"])
        if r["lamp"]:
            need("lamp field and position", r["lamp_pos"] == list(LAMPS[r["lamp"]]) and
                 r["light_digest"] == digest(fields[r["lamp"]] * r["lamp_scale"]), r["case_id"])

    first, whole, frames = center(tot0), {}, {}
    for name, fmt in [(lay, "d040_" + lay + "_%s") for lay in LAYOUTS] + \
            [("dim", "dim040_%s"), ("zero_sensing", "d000_%s")]:
        for p, lamp in LAMPS.items():
            r = get(fmt % p)
            z = frames[name, p] = read_npz(raw / "frames" / (r["case_id"] + ".npz"), r["frames_sha256"])
            ends = [r["timeseries"][k]["cent_total"] for k in (0, -1)]
            exact = approach(*ends, lamp)
            rounded = approach(first, center(z["final_a_tot"].astype(np.float64)), lamp)
            agree("whole approach: frames vs scored", rounded, score["whole"][name][p], FRAME_TOL)
            agree("whole approach: series vs scored", exact, score["whole"][name][p], EXACT_TOL)
            whole[name, p] = exact, rounded

    def pair(k):
        w = {q: whole[q][k] for q in whole}
        disp = statistics.fmean(w[m, p] for m in MASKS for p in LAMPS)
        return (statistics.fmean(w["edge", p] - w["core", p] for p in LAMPS),
                disp - statistics.fmean(w["dim", p] for p in LAMPS))
    exact, rounded = pair(0), pair(1)
    for name, a, b in zip(("edge_minus_core_mean", "dispersed_minus_dim"), exact, rounded):
        agree("paired difference: frames vs scored", b, score[name], FRAME_TOL)
        agree("paired difference: series vs scored", a, score[name], EXACT_TOL)

    dark, masks = get("paireddark")["timeseries"], {}
    for m in MASKS:
        rows = [[q for q in dark[k]["dye_tracks"] if q["layout"] == m] for k in (0, -1)]
        need("matched dark twin", all(len(q) == 1 for q in rows), (s, m))
        rows, per = [q[0]["host_cent"] for q in rows], {}
        for p, lamp in LAMPS.items():
            r = get("d040_%s_%s" % (m, p))
            agree("matched dark twin", dist(rows[0], r["timeseries"][0]["cent_blind"]), 0.0, 1e-6)
            c = get("d000_" + p)["timeseries"]
            control = approach(c[0]["cent_blind"], c[-1]["cent_blind"], lamp)
            per[p] = material(r, control, rows, frames[m, p], lamp)
            theirs = score["layouts"][m]["lamps"][p]
            for k in ("steer", "control", "speed"):
                agree("material numbers vs scored", per[p][k], theirs[k], EXACT_TOL)
            need("material decisions vs scored", (theirs["status"] == "pass") == per[p]["passed"]
                 and (not theirs["failed_checks"]) == per[p]["passed"]
                 and all(theirs[k] == per[p][k] for k in ("over_benchmark", "beats_control",
                         "selective_host_contrast", "detached", "spread")), (s, m, p))
        ok = mask_passes([q["passed"] for q in per.values()])
        need("material decisions vs scored", ok == score["layouts"][m]["material"], (s, m))
        masks[m] = dict(passed=ok, lamps=per)
    n = sum(q["passed"] for q in masks.values())
    ok = start_passes([q["passed"] for q in masks.values()])
    need("material decisions vs scored", (n, ok) == (score["material_masks"], score["material"]), s)
    row = dict(edge_minus_core=exact[0], dispersed_minus_dim=exact[1],
               edge_minus_core_from_frames=rounded[0], dispersed_minus_dim_from_frames=rounded[1],
               material_masks=n, material=ok, masks=masks)
    if s != 2101:
        return row, None
    panels = {}
    for lay in ("core", "edge", "disp0", "dim"):
        z, sees = frames[lay, "pN"], lay == "dim"
        panels[lay] = dict(approach=whole[lay, "pN"][0], frames=[
            (tot0, np.ones((N, N)) if sees else st["gate_" + lay]),
            (z["final_a_tot"].astype(float), np.ones((N, N)) if sees else z["final_gate"][0].astype(float))])
    return row, panels


def audit(raw, scored):
    recs, summary, judged = load(raw, scored)
    with np.load(ROOT / "study/light/results/graft/guest-lamps.npz") as z:
        fields = {p: z[p] for p in LAMPS}
    for p, f in fields.items():
        need("lamp field and position", np.hypot(*(np.unravel_index(f.argmax(), f.shape)
             - np.array(LAMPS[p]))) <= 1, "brightest cell is not at the stated lamp " + p)
    rows, panels = {}, None
    for s in STARTS:
        rows[s], shown = check_start(s, raw, recs, judged[str(s)], fields)
        panels = panels or shown
    total = {}
    for name, key, bar in (("placement", "edge_minus_core", 0.05),
                           ("dimming", "dispersed_minus_dim", 0.02)):
        x, v = [r[key] for r in rows.values()], summary["verdicts"][name]
        n, med = sum(d > 0 for d in x), statistics.median(x)
        total[name] = dict(positive=n, of=12, median=med, required_median=bar,
                           passed=n >= MIN_STARTS and med >= bar)
        agree("study medians vs scored", med, v["median"], EXACT_TOL)
        need("study decisions vs scored", (n, total[name]["passed"]) == (v["positive"], v["passed"]), name)
    v, oks = summary["verdicts"]["material"], [r["material"] for r in rows.values()]
    total["material"] = dict(passed=study_passes(oks), starts=sum(oks), of=12,
                             masks=sum(r["material_masks"] for r in rows.values()), of_masks=36)
    need("study decisions vs scored", all(total["material"][a] == v[b] for a, b in (
        ("passed", "passed"), ("starts", "spawns"), ("masks", "masks"))), "material")
    total["trials_where_strict_piece_tracking_changes_the_speed_answer"] = sum(
        t["strict_speed_changes_answer"] for r in rows.values()
        for m in r["masks"].values() for t in m["lamps"].values())
    return rows, total, panels


# ---------------------------------------------------------------- picture

INK, SOFT, PAGE = (24, 28, 36), (74, 80, 92), (250, 250, 247)
GRAY = (176, 176, 182)
CASES = {"core": ("Core", (255, 150, 40), ("40% senses,", "in the middle")),
         "edge": ("Edge", (70, 180, 255), ("40% senses,", "around the rim")),
         "disp0": ("Scattered", (90, 220, 110), ("40% senses,", "spread at random")),
         "dim": ("Dim lamp", (222, 150, 255), ("All of it senses,", "lamp at 40%"))}


def font(size, bold=False):
    return ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans%s.ttf"
                              % ("-Bold" if bold else ""), size)


def signed(x, digits=1):
    """Fraction as signed percent (or percentage points), without a signed zero."""
    t = "%+.*f" % (digits, 100 * x)
    return t[1:] if float(t) == 0 else t


def draw(panels, total, path):
    img = Image.new("RGB", (1080, 2330), PAGE)
    d = ImageDraw.Draw(img)

    def text(x, y, s, size=28, bold=False, fill=INK):
        f = font(size, bold)
        if x + d.textlength(s, font=f) > 1066:
            raise ValueError("text does not fit: " + s)
        d.text((x, y), s, font=f, fill=fill)

    def ring(x, y):
        for r, w, c in ((13, 7, (0, 0, 0)), (12, 4, (255, 235, 60))):
            d.ellipse((x - r, y - r, x + r, y + r), outline=c, width=w)

    def cross(x, y):
        for w, c in ((6, (0, 0, 0)), (2, (255, 255, 255))):
            d.line((x - 8, y, x + 8, y), fill=c, width=w)
            d.line((x, y - 8, x, y + 8), fill=c, width=w)

    text(24, 20, "Does it matter which part senses light?", 43, True)
    text(24, 80, "One simulated pattern, same start and lamp position each time.", 29)
    text(24, 118, "Fixed example: start 2101, north lamp. 40% is a share of mass.", 29)
    for i, (_, col, _) in enumerate(list(CASES.values())):
        d.rectangle((24 + 34 * i, 170, 54 + 34 * i, 200), fill=col)
    text(170, 168, "can sense light")
    d.rectangle((440, 170, 470, 200), fill=GRAY)
    text(482, 168, "cannot sense light")
    text(790, 168, "Brighter = more")
    d.rectangle((24, 212, 60, 248), fill=(0, 0, 0))
    ring(42, 230)
    text(72, 214, "lamp")
    d.rectangle((170, 212, 206, 248), fill=(0, 0, 0))
    cross(188, 230)
    text(218, 214, "average position of all material")
    text(24, 268, "Start", 32, True)
    text(420, 268, "After 400 steps", 32, True)

    peak = max(m.max() for c in panels.values() for m, _ in c["frames"])
    top, side = 312, 3 * N
    for row, (lay, (name, col, about)) in enumerate(CASES.items()):
        y0 = top + row * (side + 14)
        for k, (mass, sees) in enumerate(panels[lay]["frames"]):
            x0 = 24 + k * (side + 12)
            hue = sees[..., None] * np.array(col) + (1 - sees[..., None]) * np.array(GRAY)
            rgb = np.sqrt(np.clip(mass / peak, 0, 1))[..., None] * hue
            tile = Image.fromarray(np.rint(rgb).astype(np.uint8))
            img.paste(tile.resize((side, side), Image.Resampling.NEAREST), (x0, y0))
            for mark, (y, x) in ((ring, LAMPS["pN"]), (cross, center(mass))):
                mark(x0 + 3 * (x % N) + 1.5, y0 + 3 * (y % N) + 1.5)
        a = panels[lay]["approach"]
        d.rectangle((822, y0 + 8, 1056, y0 + 18), fill=col)
        text(822, y0 + 28, name, 38, True)
        for i, line in enumerate(about):
            text(822, y0 + 82 + 34 * i, line, 26)
        text(822, y0 + 186, signed(a) + "%", 48, True)
        text(822, y0 + 246, "average is", 26)
        shown = float(signed(a))
        text(822, y0 + 280, "closer to lamp" if shown > 0 else "farther from lamp"
             if shown < 0 else "about as far", 26)

    y = top + 4 * (side + 14) + 8
    text(24, y, "All 12 starts, averaged over 3 lamp positions", 33, True)
    for i, (key, name, bar) in enumerate((("placement", "Edge minus core", 5),
                                          ("dimming", "Scattered minus dim lamp", 2))):
        t = total[key]
        text(24, y + 50 + 82 * i, "%s: %s percentage points" % (name, signed(t["median"], 2)), 31, True)
        text(24, y + 89 + 82 * i, "Median. Positive in %d of 12 starts. Preset bar (10 starts, +%d): %s."
             % (t["positive"], bar, "met" if t["passed"] else "not met"), 27)
    for i, line in enumerate((
            "Percent = cut in distance from the average position to the lamp.",
            "That average can shift even when the material breaks into pieces.",
            "Same brightness scale in every panel (square root of mass).",
            "Opposite sides of each square join up. Scattered: 3 patterns per start.")):
        text(24, y + 222 + 35 * i, line, 26, fill=SOFT)
    img.save(path)


# ---------------------------------------------------------------- command line

def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    for a in ("--raw", "--scored", "--out"):
        ap.add_argument(a, type=Path, required=True)
    args = ap.parse_args(argv)
    if not all(p.is_absolute() for p in (args.raw, args.scored, args.out)):
        ap.error("all paths must be absolute")
    if args.out.exists() and (not args.out.is_dir() or any(args.out.iterdir())):
        ap.error("--out must be new or empty")
    args.out.mkdir(parents=True, exist_ok=True)
    result, code = dict(status="failed"), 1
    try:
        rows, total, panels = audit(args.raw, args.scored)
        draw(panels, total, args.out / "placement.png")
        result, code = dict(status="passed", aggregate=total, per_start=rows), 0
    except Exception as e:  # noqa: BLE001  malformed input is also a stop
        result["error"] = "%s: %s" % (type(e).__name__, e)
        print("STOPPED " + result["error"], file=sys.stderr)
    result.update(max_error=worst, checks_passed=dict(checks), tolerances=dict(
        frames=FRAME_TOL, series=EXACT_TOL), not_checked="intact-movement verdict; the simulation itself")
    (args.out / "audit.json").write_text(json.dumps(result, indent=1, allow_nan=False) + "\n")
    print("audit %s, %d checks" % (result["status"], sum(checks.values())))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
