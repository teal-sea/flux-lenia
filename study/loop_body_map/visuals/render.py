"""Draw tour.gif and waypoints.png from the saved runs and the frozen score. Runs no simulation.

    python -B study/loop_body_map/visuals/render.py --out DIR

Run from anywhere; inputs are found relative to this file. Needs NumPy and Pillow only (made with
Python 3.14.10, NumPy 2.5.5, Pillow 13.0.0). Type is Manrope, read from the copy already inside
docs/figures/hero.svg. Before drawing, every waypoint match is recomputed from the saved bodies and
every hit and count is recomputed from the written rule; any disagreement stops the script.
"""
from __future__ import annotations

import argparse
import base64
import io
import json
import re
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

STUDY = Path(__file__).resolve().parents[1]
ROOT = STUDY.parents[1]
RUNS = STUDY / "results" / "runs"
N, L, STEPS_PER_CELL, HOME_AT, END = 128, 32, 500, 64_000, 80_000
CLIP = 1.2        # density drawn as the brightest color; same upper limit as figures/return_vs_com.png
EDGE = 0.1        # density of the starting body whose level line is drawn in cyan
SPECK = 30        # islands or holes of fewer cells are left out of the cyan line
WORLD = 103
CORNER = {"H": (0, 0), "N": (-L, 0), "NE": (-L, L), "E": (0, L)}
ROUTE = {"cw": ("N", "NE", "E", "H"), "ccw": ("E", "NE", "N", "H")}
HEADING = {"cw": ("north", "east", "south", "west"), "ccw": ("east", "north", "west", "south")}
TITLE = {"cw": "Clockwise", "ccw": "Counterclockwise"}
WAYPOINTS = (("w1", 16_000), ("w2", 32_000), ("w3", 48_000), ("end", END))
PLACE = ("First corner", "Far corner", "Third corner", "Return")

BLACK, WHITE, GREY, DIM = (0, 0, 0), (243, 243, 243), (171, 171, 171), (72, 72, 76)
CYAN, MISS = (92, 225, 230), (255, 104, 112)
STOPS = np.array([0, 0.25, 0.5, 0.8, 1.0])
AMBER = np.array([[0, 0, 0], [70, 28, 6], [172, 82, 14], [245, 168, 62], [255, 246, 226]], float)


# ---------------------------------------------------------------- data and checks

def offset(step: int, copy: str) -> tuple[int, int]:
    """Imposed (row, column) shift of the sensor map in force at the end of `step` (PROTOCOL.md)."""
    if step == 0 or step > HOME_AT:
        return 0, 0
    leg = (step - 1) // (L * STEPS_PER_CELL)
    k = (step - leg * L * STEPS_PER_CELL - 1) // STEPS_PER_CELL + 1
    a, b = (CORNER[name] for name in (("H",) + ROUTE[copy])[leg:leg + 2])
    return tuple(p + (q - p) * k // L for p, q in zip(a, b))


def ranks(x: np.ndarray) -> np.ndarray:
    _, inv, count = np.unique(x.ravel(), return_inverse=True, return_counts=True)
    last = np.cumsum(count)
    return (last - (count - 1) / 2)[inv]


def rank_corr(a: np.ndarray, b: np.ndarray) -> float:
    return float(np.corrcoef(ranks(a), ranks(b))[0, 1])


def load() -> tuple[dict, dict]:
    score = json.loads((STUDY / "results" / "score.json").read_text())
    data = {}
    for w in score["worlds"]:
        s = w["seed"]
        with np.load(RUNS / str(s) / "start.npz") as z:
            start = z["A"].sum(axis=0)
        with np.load(RUNS / str(s) / "home.npz") as z:
            stay = [rank_corr(z[k], start) for k in ("B_w1", "B_w2", "B_w3")]
            stay.append(rank_corr(z["A_end"].sum(axis=0), start))
        for c in ("cw", "ccw"):
            with np.load(RUNS / str(s) / f"{c}.npz") as z:
                t, frames = z["frame_t"], z["frames"]
                bodies = [z["B_w1"], z["B_w2"], z["B_w3"], z["A_end"].sum(axis=0)]
            assert t.tolist() == list(range(0, END + 1, 4000)), (s, c)
            assert np.array_equal(frames[0], start.astype(np.float32)), (s, c)
            marks = []
            for (key, step), body, name, keep in zip(WAYPOINTS, bodies, ROUTE[c], stay):
                p = w["loops"][c]["waypoints"][key]
                assert (p["step"], p["target"]) == (step, name)
                assert offset(step, c) == CORNER[name]
                assert np.array_equal(frames[step // 4000], body.astype(np.float32)), (s, c, key)
                match = rank_corr(body, np.roll(start, CORNER[name], axis=(0, 1)))
                assert abs(match - p["target_match"]) < 1e-9, (s, c, key)
                if key == "end":
                    margins = [match - p["other_max"] - 0.20, match - 0.5 * keep]
                else:
                    margins = [match - p["home_match"] - 0.20, match - p["other_max"] - 0.10,
                               match - 0.5 * keep]
                assert p["hit"] == (min(margins) >= 0), (s, c, key)
                marks.append({"hit": p["hit"], "match": match, "margin": min(margins), "need": 0.5 * keep})
            assert w["c1_pass"] and w["loops"][c]["completes_loop"] == all(m["hit"] for m in marks)
            data[s, c] = {"frames": frames, "start": start, "marks": marks}
    seeds = [w["seed"] for w in score["worlds"]]
    done = {k: all(m["hit"] for m in v["marks"]) for k, v in data.items()}
    counts = {"end": sum(v["marks"][3]["hit"] for v in data.values()), "tours": sum(done.values()),
              "worlds": sum(done[s, "cw"] and done[s, "ccw"] for s in seeds)}
    assert counts["tours"] == score["loop_totals"]["completes_loop"]
    assert counts["worlds"] == score["primary"]["count"] and score["primary"]["verdict"] == "fail"
    assert sum(m["hit"] for v in data.values() for m in v["marks"]) == score["loop_totals"]["waypoints_hit"]
    score["counts"], score["done"] = counts, done
    return score, data


# ---------------------------------------------------------------- drawing

def fonts():
    svg = (ROOT / "docs" / "figures" / "hero.svg").read_text()
    raw = base64.b64decode(re.search(r"font/woff2;base64,([A-Za-z0-9+/=]+)", svg).group(1))
    cache = {}

    def font(size: int, weight: int = 500):
        if (size, weight) not in cache:
            f = ImageFont.truetype(io.BytesIO(raw), size, layout_engine=ImageFont.Layout.BASIC)
            f.set_variation_by_axes([weight])
            cache[size, weight] = f
        return cache[size, weight]
    return font


def color(body: np.ndarray, levels: int = 112) -> np.ndarray:
    """Linear in density from 0 to CLIP, then flat. No gamma, no smoothing."""
    v = np.round(np.clip(body / CLIP, 0, 1) * (levels - 1)) / (levels - 1)
    return np.stack([np.interp(v, STOPS, AMBER[:, i]) for i in range(3)], -1).round().astype(np.uint8)


def drop_specks(inside: np.ndarray) -> np.ndarray:
    out, seen = inside.copy(), np.zeros_like(inside)
    for i, j in np.ndindex(inside.shape):
        if seen[i, j]:
            continue
        seen[i, j] = True
        group = [(i, j)]
        for a, b in group:
            for p, q in ((a + 1, b), (a - 1, b), (a, b + 1), (a, b - 1)):
                p, q = p % N, q % N
                if not seen[p, q] and inside[p, q] == inside[i, j]:
                    seen[p, q] = True
                    group.append((p, q))
        if len(group) < SPECK:
            for a, b in group:
                out[a, b] = not inside[i, j]
    return out


def level_line(start: np.ndarray, scale: int, width: float) -> np.ndarray:
    """Coverage (0 to 1) of the EDGE level line of the starting body, on the wrapping grid."""
    inside = drop_specks(start > EDGE)
    field = np.where(inside, np.maximum(start, EDGE * 1.02), np.minimum(start, EDGE * 0.98)) - EDGE
    q = 4 * scale
    im = Image.new("L", (N * q, N * q))
    d = ImageDraw.Draw(im)
    w = max(1, round(width * 4))
    for i, j in np.ndindex(N, N):
        square = [(i, j), (i, j + 1), (i + 1, j + 1), (i + 1, j)]
        v = [field[a % N, b % N] for a, b in square]
        pts = []
        for e in range(4):
            u, z = v[e], v[(e + 1) % 4]
            if (u > 0) != (z > 0):
                f = u / (u - z)
                (a, b), (g, h) = square[e], square[(e + 1) % 4]
                pts.append(((b + (h - b) * f + 0.5) * q, (a + (g - a) * f + 0.5) * q))
        for m in range(0, len(pts), 2):
            for dx in (0, -N * q):
                for dy in (0, -N * q):
                    p = [(x + dx, y + dy) for x, y in pts[m:m + 2]]
                    d.line(p, fill=255, width=w)
                    for x, y in p:
                        r = w / 2 - 0.5
                        d.ellipse((x - r, y - r, x + r, y + r), fill=255)
    return np.asarray(im.resize((N * scale, N * scale), Image.Resampling.BOX), float) / 255


def panel(body, line, halo, shift, scale) -> Image.Image:
    a = np.kron(color(body), np.ones((scale, scale, 1), np.uint8)).astype(float)
    move = (shift[0] * scale, shift[1] * scale)
    h, c = (np.roll(m, move, axis=(0, 1))[..., None] for m in (halo, line))
    a = a * (1 - 0.75 * h)
    a = a * (1 - c) + np.array(CYAN) * c
    return Image.fromarray(a.round().astype(np.uint8))


def mark(im: Image.Image, x: float, y: float, r: float, hit: bool, width: float, ink=None) -> None:
    """Tick for a hit, cross for a miss, drawn at 4x and reduced."""
    k, size = 4, int(2 * r + 2 * width + 4)
    m = Image.new("L", (size * k, size * k))
    d, c = ImageDraw.Draw(m), size * k / 2
    strokes = ([[(-1, 0.05), (-0.3, 0.75), (1, -0.75)]] if hit
               else [[(-0.85, -0.85), (0.85, 0.85)], [(-0.85, 0.85), (0.85, -0.85)]])
    for s in strokes:
        d.line([(c + a * r * k, c + b * r * k) for a, b in s], fill=255, width=round(width * k), joint="curve")
    m = m.resize((size, size), Image.Resampling.BOX)
    im.paste(Image.new("RGB", m.size, ink or (WHITE if hit else MISS)), (round(x - size / 2), round(y - size / 2)), m)


def palette() -> np.ndarray:
    dens = color(np.linspace(0, CLIP, 112))
    rows = [dens]
    for ink, n in ((WHITE, 28), (CYAN, 14), (MISS, 12)):
        rows.append(np.outer(np.linspace(0, 1, n + 1)[1:], ink))
    for base in (28, 56, 68, 78, 96):
        for shade in (1.0, 0.25):
            for f in np.linspace(0, 1, 11)[1:-1]:
                rows.append((dens[base] * shade * (1 - f) + np.array(CYAN) * f)[None])
    p = np.concatenate(rows).round().astype(np.uint8)
    assert len(p) <= 256
    return np.concatenate([p, np.zeros((256 - len(p), 3), np.uint8)])


def index(im: Image.Image, pal: np.ndarray) -> Image.Image:
    a = np.asarray(im).astype(np.int64)
    codes, inv = np.unique(a[..., 0] << 16 | a[..., 1] << 8 | a[..., 2], return_inverse=True)
    rgb = np.stack([codes >> 16, codes >> 8 & 255, codes & 255], -1)
    near = np.concatenate([((c[:, None] - pal.astype(np.int64)) ** 2).sum(-1).argmin(1)
                           for c in np.array_split(rgb, len(rgb) // 4096 + 1)])
    out = Image.fromarray(near[inv].reshape(a.shape[:2]).astype(np.uint8))
    out.putpalette(pal.tobytes())
    return out


# ---------------------------------------------------------------- tour.gif

def route(im, x, y, side, copy, step, marks) -> None:
    """The commanded map position only. It is not a track of the body."""
    d = ImageDraw.Draw(im)

    def at(o):
        return x + o[1] / L * side, y + side + o[0] / L * side
    stops = [(0, 0)] + [CORNER[n] for n in ROUTE[copy]]
    for a, b in zip(stops, stops[1:]):
        d.line([at(a), at(b)], fill=DIM, width=3)
    if step:
        leg = min((step - 1) // 16_000, 3)
        path = [at(p) for p in stops[:leg + 1]] + [at(offset(step, copy))]
        d.line(path, fill=CYAN, width=3)
    for (key, when), name, m in zip(WAYPOINTS, ROUTE[copy], marks):
        cx, cy = at(CORNER[name])
        if step >= when:
            mark(im, cx + (19 if name in ("NE", "E") else -19), cy, 9, m["hit"], 4)
    cx, cy = at(offset(step, copy))
    d.ellipse((cx - 7, cy - 7, cx + 7, cy + 7), fill=CYAN, outline=BLACK, width=2)


def words(step, copy, marks):
    when = [s for _, s in WAYPOINTS]
    if step == 0:
        return ("Start", WHITE), "input sits on the body"
    if step == END:
        n = sum(m["hit"] for m in marks)
        return (f"Return: hit ({marks[3]['match']:.2f})", WHITE), \
            f"{n} of 4: tour {'complete' if n == 4 else 'not complete'}"
    if step in when:
        i = when.index(step)
        m = marks[i]
        if m["hit"]:
            return (f"{PLACE[i]}: hit", WHITE), f"match {m['match']:.2f}"
        assert m["margin"] == m["match"] - m["need"]
        return (f"{PLACE[i]}: miss", MISS), f"match {m['match']:.4f}, needs {m['need']:.4f}"
    if step >= HOME_AT:
        return ("Input home, holding", CYAN), "not scored yet"
    leg = (step - 1) // 16_000
    return (f"Input moves {HEADING[copy][leg]}", CYAN), f"{(step - leg * 16_000) // STEPS_PER_CELL} of 32 cells"


def tour(data, font, out: Path) -> None:
    W, H, S, top, xs = 800, 640, 3, 50, (8, 408)
    start = data[WORLD, "cw"]["start"]
    line, halo = level_line(start, S, 2.4), level_line(start, S, 5.5)
    pal, frames, times = palette(), [], []
    dwell = {0: 1900, 16_000: 1400, 32_000: 2600, 48_000: 1400, HOME_AT: 900, END: 4600}
    for step in [*range(0, END + 1, 4000), None]:
        im = Image.new("RGB", (W, H))
        d = ImageDraw.Draw(im)
        for x, c in zip(xs, ("cw", "ccw")):
            run = data[WORLD, c]
            d.text((x, 34), TITLE[c], font=font(29, 600), fill=WHITE, anchor="ls")
            if step is None:
                d.rectangle((x - 1, top - 1, x + 384, top + 384), outline=DIM)
                d.text((x + 192, top + 192), "Reset to step 0", font=font(29, 600), fill=GREY, anchor="mm")
                continue
            im.paste(panel(run["frames"][step // 4000], line, halo, offset(step, c), S), (x, top))
            d.rectangle((x - 1, top - 1, x + 384, top + 384), outline=DIM)   # edge of the wrapping dish
            route(im, x + 34, 461, 62, c, step, run["marks"])
            (head, ink), sub = words(step, c, run["marks"])
            d.text((x + 134, 485), head, font=font(25, 600), fill=ink, anchor="ls")
            d.text((x + 134, 516), sub, font=font(19, 500), fill=GREY, anchor="ls")
        # shared clock
        now, x0, x1, y = step or 0, 206, 792, 568
        d.text((8, y), f"Step {now:,}", font=font(27, 600), fill=WHITE, anchor="lm")
        px = lambda s: round(x0 + (x1 - x0) * s / END)  # noqa: E731
        d.rectangle((x0, y - 3, x1, y + 2), fill=DIM)
        d.rectangle((x0, y - 3, px(now), y + 2), fill=WHITE)
        for s in (0, 16_000, 32_000, 48_000, HOME_AT, END):
            d.rectangle((px(s) - 1, y - 11, px(s) + 1, y + 10), fill=WHITE if s <= now else GREY)
        d.text(((px(HOME_AT) + x1) / 2, y - 9), "hold", font=font(20, 600), fill=GREY, anchor="ms")
        # key
        y = 616
        d.line((8, y, 40, y), fill=CYAN, width=3)
        d.text((50, y), "Shifted sensor input", font=font(20, 500), fill=GREY, anchor="lm")
        ramp = color(np.tile(np.linspace(0, CLIP, 96), (14, 1)))
        im.paste(Image.fromarray(ramp), (298, y - 7))
        d.text((404, y), "Body density, 0 to 1.2", font=font(20, 500), fill=GREY, anchor="lm")
        d.text((792, y), f"World {WORLD}", font=font(20, 600), fill=WHITE, anchor="rm")
        frames.append(index(im, pal))
        times.append(600 if step is None else dwell.get(step, 440 if step > HOME_AT else 340))
    frames[0].save(out, save_all=True, append_images=frames[1:], duration=times, loop=0, disposal=1, optimize=False)


# ---------------------------------------------------------------- waypoints.png

def atlas(score, data, font, out: Path) -> None:
    seeds = [w["seed"] for w in score["worlds"]]
    group = [w["group"] for w in score["worlds"]]
    assert group == ["batch_a"] * 5 + ["batch_b"] * 5
    T, pitch, x0, gap, W, H = 128, 142, 312, 34, 1952, 2500
    xs = [x0 + i * pitch + (gap if i > 4 else 0) for i in range(10)]
    right = xs[-1] + T + 24
    im = Image.new("RGB", (W, H))
    d = ImageDraw.Draw(im)
    n = score["counts"]
    for x, big, one, two in (
            (40, f"{n['end']} of 20", "tours matched the start", "at the end, after the hold"),
            (690, f"{n['tours']} of 20", "tours also hit", "all three corners"),
            (1290, f"{n['worlds']} of 10", "worlds did so both ways;", "8 were needed")):
        d.text((x, 124), big, font=font(120, 600), fill=WHITE, anchor="ls")
        d.text((x + 4, 180), one, font=font(42, 500), fill=GREY, anchor="ls")
        d.text((x + 4, 230), two, font=font(42, 500), fill=GREY, anchor="ls")
    lines = {s: (level_line(data[s, "cw"]["start"], 1, 1.5), level_line(data[s, "cw"]["start"], 1, 3.5))
             for s in seeds}
    y = 330
    d.text((40, y), "World", font=font(38, 500), fill=GREY, anchor="ls")
    for x, s in zip(xs, seeds):
        d.text((x + T / 2, y), str(s), font=font(42, 600), fill=WHITE, anchor="ms")
    y += 26
    for c in ("cw", "ccw"):
        d.line((40, y, W - 40, y), fill=DIM, width=2)
        d.text((40, y + 56), TITLE[c], font=font(48, 600), fill=WHITE, anchor="ls")
        y += 80
        for i, (key, step) in enumerate(WAYPOINTS):
            if key == "end":
                y += 14
            side, gx, gy = 58, 50, y + 36          # commanded position on the square
            pts = [(gx + o[1] / L * side, gy + side + o[0] / L * side) for o in CORNER.values()]
            d.line(pts + pts[:1], fill=DIM, width=4)
            route_pts = [(0, 0)] + [CORNER[k] for k in ROUTE[c][:i + 1]]
            d.line([(gx + o[1] / L * side, gy + side + o[0] / L * side) for o in route_pts], fill=CYAN, width=5)
            tx, ty = gx + route_pts[-1][1] / L * side, gy + side + route_pts[-1][0] / L * side
            d.ellipse((tx - 11, ty - 11, tx + 11, ty + 11), fill=CYAN)
            first, second = PLACE[i].split() if i < 3 else ("Return", "after hold")
            d.text((136, y + 62), first, font=font(38, 600), fill=WHITE, anchor="ls")
            d.text((136, y + 104), second, font=font(34, 500), fill=WHITE if i < 3 else GREY, anchor="ls")
            hits = 0
            for x, s in zip(xs, seeds):
                m = data[s, c]["marks"][i]
                hits += m["hit"]
                im.paste(panel(data[s, c]["frames"][step // 4000], *lines[s], CORNER[ROUTE[c][i]], 1), (x, y))
                if m["hit"]:
                    mark(im, x + T / 2, y + T + 22, 10, True, 4, GREY)
                else:
                    d.rectangle((x - 5, y - 5, x + T + 4, y + T + 40), outline=MISS, width=4)
                    mark(im, x + 16, y + T + 18, 9, False, 5)
                    short = f"{-m['margin']:.4f}" if -m["margin"] < 0.005 else f"{-m['margin']:.2f}"
                    d.text((x + 33, y + T + 18), short, font=font(28, 700), fill=WHITE, anchor="lm")
            d.text((right, y + 84), f"{hits}/10", font=font(52, 600), fill=WHITE, anchor="ls")
            y += T + 54
        y += 18
    d.line((40, y, W - 40, y), fill=DIM, width=2)
    d.text((40, y + 54), "All points,", font=font(38, 600), fill=WHITE, anchor="ls")
    d.text((40, y + 98), "both ways", font=font(38, 600), fill=WHITE, anchor="ls")
    both = [score["done"][s, "cw"] and score["done"][s, "ccw"] for s in seeds]
    for x, ok in zip(xs, both):
        mark(im, x + T / 2, y + 50, 22, ok, 8)
    d.text((right, y + 84), f"{sum(both)}/10", font=font(52, 600), fill=MISS, anchor="ls")
    for lo, name in ((0, "A"), (5, "B")):
        k = sum(both[lo:lo + 5])
        d.text((xs[lo] + (4 * pitch + T) / 2, y + 128), f"Group {name}: {k} of 5, 3 needed", font=font(36, 600),
               fill=WHITE if k >= 3 else MISS, anchor="ms")
    y += 200
    d.line((40, y - 12, 100, y - 12), fill=CYAN, width=5)
    d.text((118, y), "sensor input position", font=font(36, 500), fill=GREY, anchor="ls")
    im.paste(Image.fromarray(color(np.tile(np.linspace(0, CLIP, 160), (24, 1)))), (560, y - 24))
    d.text((738, y), "body density, 0 to 1.2", font=font(36, 500), fill=GREY, anchor="ls")
    mark(im, 1200, y - 12, 12, False, 6)
    d.text((1226, y), "miss, and how far short", font=font(36, 500), fill=GREY, anchor="ls")
    d.text((40, y + 56), "Both tours in a world share one start, so these are not 20 independent trials.",
           font=font(36, 500), fill=GREY, anchor="ls")
    im.crop((0, 0, W, y + 90)).save(out, optimize=True)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", type=Path, required=True, help="folder for tour.gif and waypoints.png")
    out = ap.parse_args().out
    score, data = load()
    font = fonts()
    out.mkdir(parents=True, exist_ok=True)
    tour(data, font, out / "tour.gif")
    atlas(score, data, font, out / "waypoints.png")
    for name in ("tour.gif", "waypoints.png"):
        print(f"{name}  {(out / name).stat().st_size:,} bytes")
    print("counts", score["counts"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
