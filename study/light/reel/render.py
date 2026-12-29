"""Offline side-by-side renderer for recorded flash, fusion and graft runs.

    python -m study.light.reel.render --lane flash|fusion|graft \
        --input /abs/run/screen --cases id1 id2 id3 --out /abs/fresh

Writes reel.mp4, end.png and provenance.json. Every image is a recorded
sample, held until the next recorded step. Nothing is simulated, tweened or
scored. Axes follow the engine: row y runs down, column x runs right, the
dish wraps. Cells are enlarged as flat squares.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

for _v in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ.setdefault(_v, "1")

import numpy as np  # noqa: E402
from PIL import Image, ImageDraw, ImageFont  # noqa: E402

from study.light.fusion import protocol as FP  # noqa: E402

W, H = 1920, 1080
GAP = 36
COL_A = (238, 134, 92)        # origin A / body 1
COL_B = (74, 180, 200)        # origin B / body 2
COL_SENSE = (134, 214, 122)   # light-sensing (gate 1)
COL_BLIND = (132, 146, 190)   # blind (gate 0)
COL_PLAIN = (214, 214, 214)   # no tag or gate contrast recorded
COL_LIGHT = (244, 216, 120)
TEXT, DIM, FAINT = (236, 236, 236), (164, 164, 164), (74, 74, 74)
GAMMA = 0.6
LAMP_WORDS = {"N": "top", "S": "bottom", "W": "left"}


class ReelError(Exception):
    pass


def need(ok, msg):
    if not ok:
        raise ReelError(msg)


def load_json(path):
    need(path.is_file(), f"missing {path}")
    return json.loads(path.read_text())


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


# ------------------------------------------------------------------ loading
# A panel is a dict: id, label, sub, steps, mass (T,H,W), frac (T,H,W or None,
# share of the first color), colors, lamp (y,x or None), light (on, off or
# None), tracks [(color, steps, yx)], legend, clock, files, extra.

def track(color, steps, ys, xs, n):
    keep = [(int(t), float(y) % n, float(x) % n)
            for t, y, x in zip(steps, ys, xs) if y is not None and x is not None]
    return color, [k[0] for k in keep], [(k[1], k[2]) for k in keep]


def circ_centroid(w):
    n = w.shape[0]
    z = np.exp(2j * np.pi * np.arange(n) / n)
    return [float(np.angle((w.sum(axis=ax) * z).sum()) * n / (2 * np.pi)) % n
            for ax in (1, 0)]


def load_flash(root, cid):
    d = root / cid
    need((d / "DONE").is_file(), f"{cid}: no DONE marker")
    meta = load_json(d / "meta.json")
    pngs = sorted(d.glob("frame_*.png"))
    steps = [int(p.stem[6:]) for p in pngs]
    need(steps == list(meta["frame_steps"]), f"{cid}: PNG steps differ from meta")
    with np.load(d / "series.npz") as z:
        s = z["series"]
    with np.load(d / "init.npz") as z:
        a0, d0 = z["A0"].sum(axis=0), z["D0"]
    row = {int(r[0]): r for r in s}
    pair = meta["kind"] == "pair"
    n = a0.shape[0]

    # Each PNG channel was divided by its own frame maximum when recorded.
    # The recorded total mass of that channel at that step undoes this.
    def absolute(channel, total):
        c = channel.astype(np.float64)
        return c * (total / c.sum()) if c.sum() > 0 else c

    mass, frac = [], []
    for step, p in zip(steps, pngs):
        with Image.open(p) as im:
            rgb = np.asarray(im.convert("RGB"))
        need(step == 0 or step in row, f"{cid}: no series row at step {step}")
        m, m0, m1 = ((meta["mass_0"], *meta["dye_mass_0"]) if step == 0
                     else row[step][1:4])
        mass.append(absolute(rgb[..., 2], m))
        if pair:
            q0, q1 = absolute(rgb[..., 0], m0), absolute(rgb[..., 1], m1)
            frac.append(np.divide(q0, q0 + q1, out=np.full_like(q0, 0.5),
                                  where=q0 + q1 > 0))
    # Recorded centroids are unwrapped from angle zero, so mod n is position.
    tracks = []
    for k, col in enumerate((COL_A, COL_B) if pair else (COL_PLAIN,)):
        y0, x0 = circ_centroid(d0[k])
        tracks.append(track(col, [0, *s[:, 0]], [y0, *s[:, 6 + 2 * k]],
                            [x0, *s[:, 7 + 2 * k]], n))
    sched = meta["schedule"]
    light = (sched[0], sched[0] + sched[1]) if sched else None
    if light is None:
        label = "No flash"
    elif meta["arm"] == "sustained":
        label = f"Light on from step {light[0]}"
    else:
        label = f"Flash at step {light[0]}"
    sub = ("Dark throughout" if light is None else
           f"Uniform light, steps {light[0]} to {light[1]}")
    err = float(abs(mass[0].max() - a0.max()) / a0.max())
    return dict(
        id=cid, label=label, sub=sub, steps=steps, mass=np.stack(mass),
        frac=np.stack(frac) if pair else None, colors=(COL_A, COL_B), lamp=None,
        light=light, tracks=tracks,
        legend=([("First body", COL_A), ("Second body", COL_B)] if pair
                else [("Body mass", COL_PLAIN)]),
        clock=("Step 0: second body added" if pair else "Step 0: start"),
        group=(meta["kind"], meta["start_id"], meta["init_A_digest"]),
        files=[d / "meta.json", d / "series.npz", d / "init.npz", *pngs],
        extra={"step0_peak_relative_error_vs_init": err})


def fusion_label(arm):
    head, _, fork = arm.partition(".")
    names = {"mix": "Two founders, A and B", "pureA": "Both bodies genome A",
             "pureB": "Both bodies genome B", "far": "A and B placed apart",
             "pA": "Genome A alone", "pB": "Genome B alone",
             "labelswap": "A and B, tags swapped", "determinism": "A and B, repeat run"}
    label = names.get(head, arm)
    if fork.startswith("unif"):
        label = "A and B, averaged genome"
    elif fork.startswith("lin"):
        label = "A and B, averaged velocity"
    return label, head in ("pA", "pB")


def load_fusion(root, cid):
    d = root / "cases" / cid
    rec = load_json(d / "record.json")
    with np.load(d / "frames.npz") as z:
        steps = [int(t) for t in z["t"]]
        mass, tag = z["Atot"].astype(np.float64), z["tag"].astype(np.float64)
    need(steps == list(rec["frames"]["t"]), f"{cid}: frame steps differ from record")
    n, ts, lamp = mass.shape[-1], rec["ts"], None
    label, solo = fusion_label(rec["arm"])
    if rec["lamp"] is None:
        sub = "Lamp off"
    else:
        need(load_json(root / "meta.json").get("constants_digest")
             == FP.constants_digest(), "fusion constants differ from this source tree")
        lamp = FP.LAMPS[int(rec["lamp"])]
        sub = f"Lamp at {LAMP_WORDS[FP.LAMP_NAMES[int(rec['lamp'])]]}"
    if solo:   # a lone body's tag is always +1, so it does not name its genome
        tracks = [track(COL_PLAIN, ts["t"], ts["cy"], ts["cx"], n)]
        legend = [("Single body", COL_PLAIN)]
    else:
        tracks = [track(COL_A, ts["t"], ts["cAy"], ts["cAx"], n),
                  track(COL_B, ts["t"], ts["cBy"], ts["cBx"], n)]
        legend = [("Origin tag A", COL_A), ("Origin tag B", COL_B)]
    base = rec["phase"] == "dark"
    return dict(
        id=cid, label=label, sub=sub, steps=steps, mass=mass,
        frac=None if solo else np.clip(0.5 * (tag + 1), 0, 1),
        colors=(COL_A, COL_B), lamp=lamp,
        light=(steps[0], steps[-1]) if lamp else None, tracks=tracks, legend=legend,
        clock=("Step 0: bodies placed" if base else
               "Step 0: copy of the saved state, after the dark phase"),
        group=("fusion", rec["phase"]), files=[d / "record.json", d / "frames.npz"],
        extra={})


def load_graft(root, cid):
    rp, fp = root / "records" / f"{cid}.json", root / "frames" / f"{cid}.npz"
    rec = load_json(rp)
    need("error" not in rec, f"{cid}: recorded as failed")
    with np.load(fp) as z:
        steps = [int(t) for t in z["times"]]
        mass, gate = z["a_tot"].astype(np.float64), z["gate"].astype(np.float64)
    kind, pct = rec["kind"], f"{100 * rec['dose']:g}%"
    # dark, native and paireddark store a zero placeholder, not a real gate
    plain = kind in ("dark", "native", "paireddark")
    label = {"dark": "Dark control", "native": "Unmodified, all sensing",
             "paireddark": "Dark control, tracers", "zero": "0% sensing",
             "full": "100% sensing", "sham": f"Sham of {pct} {rec['layout']}",
             "frozen": f"{pct} {rec['layout']}, patch fixed in place"}.get(
                 kind, f"{pct} sensing" + ("" if rec["layout"] == "none"
                                           else f", {rec['layout']}"))
    lamp = tuple(rec["lamp_pos"]) if rec["lamp_pos"] else None
    if lamp:
        sub = f"Lamp at {LAMP_WORDS[rec['placement'][1]]}"
    else:
        sub = "Uniform light, no lamp" if rec["light"] == "uniform" else "Lamp off"
    ts, n = rec["timeseries"], mass.shape[-1]
    tt = [s["t"] for s in ts]

    def cents(key, col):
        c = [s[key] or (None, None) for s in ts]
        return track(col, tt, [q[0] for q in c], [q[1] for q in c], n)

    if plain:
        tracks = [cents("cent_total", COL_PLAIN)]
        legend = [("No gate recorded", COL_PLAIN)]
    else:
        tracks = [cents("cent_blind", COL_BLIND), cents("cent_gated", COL_SENSE)]
        legend = [("Light-sensing (gate 1)", COL_SENSE), ("Blind (gate 0)", COL_BLIND)]
    return dict(
        id=cid, label=label, sub=sub, steps=steps, mass=mass,
        frac=None if plain else np.clip(gate, 0, 1), colors=(COL_SENSE, COL_BLIND),
        lamp=lamp, light=(steps[0], steps[-1]) if rec["light"] != "dark" else None,
        tracks=tracks, legend=legend,
        clock=f"Step 0: after {rec['settle_steps']} dark steps",
        group=("graft", rec["a0_digest"]), files=[rp, fp], extra={})


LOADERS = {"flash": load_flash, "fusion": load_fusion, "graft": load_graft}


def load_all(lane, root, ids):
    head = load_json(root / ("meta.json" if lane == "fusion" else "manifest.json"))
    for cid in ids:
        need(cid in head["expected_case_ids"], f"unknown case id {cid!r}")
    panels = [LOADERS[lane](root, cid) for cid in ids]
    p0 = panels[0]
    for p in panels:
        need(p["steps"] == sorted(set(p["steps"])) and len(p["steps"]) > 1,
             f"{p['id']}: bad step list")
        need(len(p["mass"]) == len(p["steps"]), f"{p['id']}: frame count mismatch")
        need(np.isfinite(p["mass"]).all() and
             (p["frac"] is None or np.isfinite(p["frac"]).all()),
             f"{p['id']}: nonfinite values")
        need(p["mass"].shape == p0["mass"].shape and p["steps"] == p0["steps"],
             f"{p['id']}: recorded steps or size differ from {p0['id']}")
        need(p["group"] == p0["group"],
             f"{p['id']}: different phase or start from {p0['id']}, cannot synchronize")
    return head["mode"], panels


# ------------------------------------------------------------------ drawing
def font(size, bold=False):
    base = "/usr/share/fonts/truetype"
    for p in (f"{base}/liberation/LiberationSans-{'Bold' if bold else 'Regular'}.ttf",
              f"{base}/dejavu/DejaVuSans{'-Bold' if bold else ''}.ttf"):
        if os.path.exists(p):
            return ImageFont.truetype(p, size)
    return ImageFont.load_default(size)


def put(d, xy, s, size, fill=TEXT, bold=False, width=None, anchor="ls"):
    f = font(size, bold)
    while width and d.textlength(s, font=f) > width and size > 14:
        size -= 1
        f = font(size, bold)
    d.text(xy, s, font=f, fill=fill, anchor=anchor)
    return d.textlength(s, font=f)


def cells(p, i, vmax, px):
    v = np.clip(p["mass"][i] / vmax, 0, 1)[..., None] ** GAMMA
    if p["frac"] is None:
        col = np.array(COL_PLAIN, float)
    else:
        f = p["frac"][i][..., None]
        col = f * np.array(p["colors"][0], float) + (1 - f) * np.array(p["colors"][1], float)
    im = Image.fromarray(np.round(v * col).astype(np.uint8))
    k = -(-px // im.width) * 2
    return im.resize((im.width * k,) * 2, Image.Resampling.NEAREST).resize(
        (px, px), Image.Resampling.BOX)


def draw_panel(p, i, vmax, px):
    im = cells(p, i, vmax, px)
    d = ImageDraw.Draw(im)
    n, now = p["mass"].shape[-1], p["steps"][i]
    s = px / n
    at = lambda yx: ((yx[1] + 0.5) * s, (yx[0] + 0.5) * s)
    for col, steps, pts in p["tracks"]:
        pts = [q for t, q in zip(steps, pts) if t <= now]
        for a, b in zip(pts, pts[1:]):
            if max(abs(a[0] - b[0]), abs(a[1] - b[1])) < n / 2:   # skip wraps
                d.line([at(a), at(b)], fill=TEXT, width=2)
        if pts:
            x, y = at(pts[-1])
            d.ellipse([x - 7, y - 7, x + 7, y + 7], fill=col, outline=(0, 0, 0), width=2)
            d.ellipse([x - 9, y - 9, x + 9, y + 9], outline=TEXT, width=2)
    if p["lamp"]:
        x, y = at(p["lamp"])
        d.ellipse([x - 13, y - 13, x + 13, y + 13], outline=COL_LIGHT, width=3)
        d.ellipse([x - 4, y - 4, x + 4, y + 4], fill=COL_LIGHT)
        put(d, (x + 20, y + 7), "lamp", 20, COL_LIGHT)
    return im


class Scene:
    def __init__(self, lane, mode, panels, headline, vmax):
        self.panels, self.vmax, self.steps = panels, vmax, panels[0]["steps"]
        self.lane, self.mode, self.headline = lane, mode, headline
        k = len(panels)
        self.px = min(640, (W - GAP * (k + 1)) // k)
        self.x0 = (W - k * self.px - (k - 1) * GAP) // 2
        self.y0 = 184 + (640 - self.px) // 2
        self.tx0, self.tx1 = 420, W - GAP - 20
        self.ty = 912
        self.cache = {}

    def tx(self, step):
        a, b = self.steps[0], self.steps[-1]
        return self.tx0 + (self.tx1 - self.tx0) * (step - a) / (b - a)

    def held(self, i):
        """Everything that depends only on the recorded sample i."""
        if i in self.cache:
            return self.cache[i]
        im = Image.new("RGB", (W, H))
        d = ImageDraw.Draw(im)
        put(d, (GAP, 66), self.headline, 42, bold=True, width=W - 520)
        put(d, (W - GAP, 66), f"Recorded step {self.steps[i]}", 38, anchor="rs")
        for k, p in enumerate(self.panels):
            x = self.x0 + k * (self.px + GAP)
            put(d, (x, self.y0 - 46), p["label"], 29, bold=True, width=self.px)
            put(d, (x, self.y0 - 14), p["sub"], 22, DIM, width=self.px * 0.7)
            im.paste(draw_panel(p, i, self.vmax, self.px), (x, self.y0))
            d.rectangle([x - 1, self.y0 - 1, x + self.px, self.y0 + self.px], outline=FAINT)
        # legend
        x, seen = GAP, []
        for item in [e for p in self.panels for e in p["legend"]]:
            if item not in seen:
                seen.append(item)
                d.rectangle([x, 852, x + 18, 870], fill=item[1])
                x += 28 + put(d, (x + 28, 869), item[0], 22) + 32
        d.ellipse([x, 852, x + 18, 870], outline=TEXT, width=2)
        x += 28 + put(d, (x + 28, 869), "Recorded center and path", 22) + 32
        bar = [round(255 * (j / 139) ** GAMMA) for j in range(140)]
        for j, g in enumerate(bar):
            d.line([x + j, 852, x + j, 870], fill=(g, g, g))
        put(d, (x + 150, 869), f"Mass per cell, 0 to {self.vmax:.2g}, same in all panels",
            22, width=W - GAP - x - 150)
        # timeline, one row per panel
        for k, p in enumerate(self.panels):
            y = self.ty + 24 * k
            name = p["label"]
            if [q["label"] for q in self.panels].count(name) > 1:
                name += f", {p['sub'].lower()}"
            put(d, (GAP, y + 6), name, 19, DIM, width=self.tx0 - GAP - 24)
            d.line([self.tx0, y, self.tx1, y], fill=FAINT, width=2)
            if p["light"]:
                d.rectangle([self.tx(p["light"][0]), y - 7, self.tx(p["light"][1]), y + 7],
                            fill=COL_LIGHT)
            for s in self.steps:
                d.line([self.tx(s), y - 4, self.tx(s), y + 4], fill=DIM, width=2)
        yb = self.ty + 24 * len(self.panels)
        every = -(-len(self.steps) // 14)
        for j, s in enumerate(self.steps):
            if j % every == 0:
                put(d, (self.tx(s), yb + 12), str(s), 18, DIM, anchor="ms")
        put(d, (GAP, yb + 12), "Step (yellow: light on)", 18, DIM)
        note = (f"{self.panels[0]['clock']}. Images hold between recorded steps. "
                f"y down, x right, edges wrap. Run mode: {self.mode}. "
                f"Cases: {', '.join(p['id'] for p in self.panels)}")
        put(d, (GAP, H - 20), note, 18, DIM, width=W - 2 * GAP)
        self.cache = {i: im}
        return im

    def frame(self, clock):
        i = max(j for j, s in enumerate(self.steps) if s <= clock)
        im = self.held(i).copy()
        d = ImageDraw.Draw(im)
        for k, p in enumerate(self.panels):
            on = p["light"] and (p["light"][0] <= clock < p["light"][1]
                                 or clock == p["light"][1] == self.steps[-1])
            if on and self.lane == "flash":
                x = self.x0 + k * (self.px + GAP)
                d.rectangle([x - 6, self.y0 - 6, x + self.px + 5, self.y0 + self.px + 5],
                            outline=COL_LIGHT, width=5)
                put(d, (x + self.px, self.y0 - 14), "LIGHT ON", 22, COL_LIGHT, True, anchor="rs")
        x = self.tx(clock)
        d.line([x, self.ty - 14, x, self.ty + 24 * len(self.panels) - 10], fill=TEXT, width=3)
        return im, self.steps[i]


def encode(scene, path, fps, seconds, hold):
    ff = shutil.which("ffmpeg")
    need(ff, "ffmpeg not found")
    a, b = scene.steps[0], scene.steps[-1]
    n = round(fps * seconds)
    clocks = [a + (b - a) * j / n for j in range(n)] + [b] * max(1, round(fps * hold))
    cmd = [ff, "-v", "error", "-n", "-threads", "1", "-filter_threads", "1",
           "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(fps),
           "-i", "-", "-an", "-vf", "scale=out_color_matrix=bt709:out_range=tv,format=yuv420p",
           "-c:v", "libx264", "-preset", "medium", "-crf", "16", "-threads", "1",
           "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709",
           "-movflags", "+faststart", str(path)]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    shown = {}
    try:
        for c in clocks:
            im, step = scene.frame(c)
            shown[step] = shown.get(step, 0) + 1
            proc.stdin.write(im.tobytes())
        proc.stdin.close()
    except BrokenPipeError:
        pass
    need(proc.wait() == 0, "ffmpeg failed")
    need(sorted(shown) == scene.steps, "a recorded step was never shown; raise --seconds")
    return shown


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--lane", required=True, choices=sorted(LOADERS))
    ap.add_argument("--input", required=True, type=Path)
    ap.add_argument("--cases", required=True, nargs="+", help="1 to 4 case ids")
    ap.add_argument("--out", required=True, type=Path, help="fresh directory")
    ap.add_argument("--headline")
    ap.add_argument("--labels", nargs="+", help="one per case, same order")
    ap.add_argument("--seconds", type=float, default=16.0, help="time for the recorded steps")
    ap.add_argument("--hold", type=float, default=3.0, help="extra hold on the last step")
    ap.add_argument("--fps", type=int, default=24)
    a = ap.parse_args(argv)
    if hasattr(os, "sched_setaffinity"):   # ffmpeg inherits this one core
        os.sched_setaffinity(0, {min(os.sched_getaffinity(0))})
    try:
        need(1 <= len(a.cases) <= 4, "give 1 to 4 cases")
        need(len(set(a.cases)) == len(a.cases), "duplicate case id")
        need(not a.labels or len(a.labels) == len(a.cases), "give one label per case")
        need(a.seconds > 0 and a.hold >= 0 and a.fps > 0, "bad timing")
        need("\u2014" not in " ".join([a.headline or "", *(a.labels or [])]),
             "em dash in custom text")
        need(not a.out.exists() or not any(a.out.iterdir()), f"{a.out} is not fresh")
        root = a.input.resolve()
        need(root not in [a.out.resolve(), *a.out.resolve().parents],
             "output must be outside the input run")
        mode, panels = load_all(a.lane, root, a.cases)
        for p, label in zip(panels, a.labels or []):
            p["label"] = label
        base = a.lane == "fusion" and panels[0]["group"][1] == "dark"
        headline = a.headline or {
            "flash": "Flux Lenia: timed uniform light",
            "fusion": ("Flux Lenia: initial contact trial, lamp off" if base
                       else "Flux Lenia: static lamp after the contact trial"),
            "graft": "Flux Lenia: light-sensing patch"}[a.lane]
        # One scale: the largest 99.9th percentile of any recorded frame shown.
        vmax = max(float(np.percentile(f, 99.9)) for p in panels for f in p["mass"])
        need(vmax > 0, "all frames are empty")
        a.out.mkdir(parents=True, exist_ok=True)
        scene = Scene(a.lane, mode, panels, headline, vmax)
        shown = encode(scene, a.out / "reel.mp4", a.fps, a.seconds, a.hold)
        scene.frame(scene.steps[-1])[0].save(a.out / "end.png")
        prov = dict(
            lane=a.lane, input=str(root), run_mode=mode, headline=headline,
            recorded_steps=scene.steps, video_frames_per_recorded_step=shown,
            fps=a.fps, seconds=a.seconds, final_hold_seconds=a.hold, size=[W, H],
            timing="sample and hold; no interpolated or generated states",
            paths="straight segments joining recorded centers, up to the shown step",
            axes="row y down, column x right, periodic edges",
            brightness=dict(
                rule="(mass / vmax) ** gamma, clipped at 1, same for all panels",
                vmax=vmax, gamma=GAMMA,
                source=("8-bit PNG channels rescaled to the recorded channel mass at each step"
                        if a.lane == "flash" else "recorded float16 mass")),
            panels=[dict(case=p["id"], label=p["label"], condition=p["sub"],
                         lamp_yx=p["lamp"], light_on_off_steps=p["light"],
                         clipped_cell_fraction=float((p["mass"] > vmax).mean()),
                         **p["extra"],
                         sources={str(f.relative_to(root)): sha256(f) for f in p["files"]})
                    for p in panels],
            renderer_sha256=sha256(Path(__file__)),
            outputs={f: sha256(a.out / f) for f in ("reel.mp4", "end.png")})
        (a.out / "provenance.json").write_text(json.dumps(prov, indent=1) + "\n")
    except (ReelError, OSError, KeyError, ValueError) as e:
        print(f"reel: {type(e).__name__}: {e}", file=sys.stderr)
        return 2
    print(f"wrote {a.out}/reel.mp4, end.png, provenance.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())
