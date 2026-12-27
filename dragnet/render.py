"""Draw the dragnet leaderboard using NumPy and Pillow."""
import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont


def _basis():
    # Mirror lineage_axis and climate.run._triangle without importing JAX.
    u = np.random.default_rng(20261103).normal(size=8)
    u /= np.linalg.norm(u)
    v = np.random.default_rng(20261220).normal(size=8)
    v -= (v @ u) * u
    v /= np.linalg.norm(v)
    q, _ = np.linalg.qr(np.column_stack((u, v, np.eye(8))))
    return u, v, q[:, 2:].T


U, V, PERP = _basis()
GOLD_CYAN_MAGENTA = np.array([[1., .73, .02], [.02, .98, 1.], [1., .06, .82]])
BG = "#101521"
WHITE = "#f4f6fb"
MUTATIONS = dict(steady_low="Gentle constant mutation", steady_high="Strong constant mutation",
                 eat_low="Gentle mutation after eating", eat_high="Strong mutation after eating",
                 border_low="Gentle mutation at borders", border_high="Strong mutation at borders",
                 burst_mild="Mild bursts", burst_wild="Wild bursts")
INTERACTIONS = dict(push_k6="normal push", push_k16="strong push",
                    fusion_block="resist mixing", chase_run="chase and flee")
SENSES = dict(forage="local food", climate="slow climate", fixed69="fixed world 69 signal")


def _rgb(mass, genes, p99):
    g = np.moveaxis(genes, 0, -1)
    a, b = g @ U, g @ V
    weights = np.stack((1 + 2*a, 1 - a + np.sqrt(3)*b, 1 - a - np.sqrt(3)*b), -1)
    weights = np.clip(weights / 3, 0, 1)
    radius = np.clip(np.hypot(a, b), 0, 1)[..., None]
    plane = radius * weights / np.maximum(weights.max(-1, keepdims=True), 1e-12) + (1 - radius) * .42
    p = g @ PERP.T
    blend = .75 * np.clip(np.linalg.norm(p, axis=-1, keepdims=True) / .8, 0, 1)
    # Sharpen the strongest pair to keep mutants vivid even near a tie.
    hue = np.clip(.5 + .8*p[..., ::2] - .5*p[..., 1::2], 0, 1)
    mix = np.exp(9 * (hue - hue.max(-1, keepdims=True)))
    mutant = (mix / mix.sum(-1, keepdims=True)) @ GOLD_CYAN_MAGENTA
    brightness = np.clip(mass / max(1., p99), 0, 1)[..., None]
    return np.rint(255 * brightness * ((1 - blend)*plane + blend*mutant)).astype(np.uint8)


def _text(draw, xy, text, size, color=WHITE):
    draw.text(xy, text, font=ImageFont.load_default(size=size), fill=color)


def _legend(out):
    canvas = Image.new("RGB", (924, 125), BG)
    draw = ImageDraw.Draw(canvas)
    _text(draw, (16, 10), "Founder recipes", 19)
    _text(draw, (544, 10), "Off-plane new mutants", 19)
    for i, (name, color) in enumerate(zip(
            ("Founder 1", "Founder 2", "Founder 3", "Melted soup", "Gold", "Cyan", "Magenta"),
            ("red", "lime", "blue", "#6b6b6b", "#ffba05", "#05faff", "#ff0fd1"))):
        x = 16 + 132*i
        draw.rounded_rectangle((x, 43, x + 100, 84), 6, fill=color)
        _text(draw, (x, 92), name, 16)
    canvas.save(out / "legend.png")


def _strip(folder, row, rank, out):
    with np.load(folder / "frames.npz") as data:
        steps = data["t"]
        mass = data["A"].astype(float).sum(1)
        genes = data["G"].astype(float)
    p99 = float(np.percentile(mass, 99))
    frames = []
    for t, a, g in zip(steps, mass, genes):
        frame = Image.fromarray(_rgb(a, g, p99)).resize((256, 256), Image.Resampling.NEAREST)
        draw = ImageDraw.Draw(frame)
        draw.rectangle((0, 0, 112, 22), fill=BG)
        _text(draw, (5, 2), f"step {t:,}", 15)
        frames.append(frame)
    stem = f"rank{rank}-{row['combo_code']}"
    frames[0].save(out / f"{stem}.gif", save_all=True, append_images=frames[1:],
                   duration=180, loop=0, disposal=2)
    selected = [f for i, (t, f) in enumerate(zip(steps, frames))
                if len(frames) <= 6 or t % 20000 == 0 or i == len(frames) - 1]
    strip = Image.new("RGB", (max(3, len(selected))*260 + 4, 328), BG)
    draw = ImageDraw.Draw(strip)
    alive = row["trashed"] is None
    status = "SURVIVOR" if alive else "TRASHED"
    _text(draw, (10, 5), f"#{rank}   {row['combo_code']}   {status}", 20,
          "#77f4bf" if alive else "#ffab89")
    _text(draw, (260, 6), f"{row['kinds_end']} kinds    {row['churn_8d']:.5f} churn    "
          f"{row['non_founder_end']:.1%} new recipes", 18)
    rules = (MUTATIONS[row["mut_mode"]], INTERACTIONS[row["interact_mode"]], SENSES[row["sense_mode"]])
    _text(draw, (10, 34), "  /  ".join(rules), 17, "#bdcbe5")
    for i, frame in enumerate(selected):
        strip.paste(frame, (4 + 260*i, 62))
    strip.save(out / f"{stem}-strip.png")
    return strip


def render(collected, leaderboard, out, top=6):
    out.mkdir(parents=True, exist_ok=True)
    rows = json.loads(leaderboard.read_text())["all_combos"][:top]
    strips = []
    for rank, row in enumerate(rows, 1):
        path = f"records/{row['combo_code']}"
        folder = collected / path
        if not folder.exists():
            folder = next(collected.glob("shard-*/" + path))
        strips.append(_strip(folder, row, rank, out))
    if not strips:
        raise ValueError("no records selected")
    sheet = Image.new("RGB", (max(s.width for s in strips), sum(s.height for s in strips)), BG)
    y = 0
    for strip in strips:
        sheet.paste(strip, (0, y))
        y += strip.height
    sheet.save(out / "top-survivors.png")
    _legend(out)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("collected", type=Path)
    parser.add_argument("leaderboard", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--top", type=int, default=6)
    render(**vars(parser.parse_args(argv)))


if __name__ == "__main__":
    main()
