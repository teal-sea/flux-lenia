"""Draw the confirmation study with NumPy and Pillow."""
import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from dragnet.render import BG, _legend, _rgb, _text

LABELS = {
    "border_chase_forage": ("Border mutation", "Chase and flee with local food"),
    "border_chase_climate": ("Border mutation", "Chase and flee with climate"),
    "shutoff_chase_climate": ("Wild bursts, then shutoff", "Chase and flee with climate"),
    "shutoff_fusion_fixed69": ("Mild bursts, then shutoff", "Resist mixing with fixed signal"),
    "ctrl_chase_forage": ("No mutation", "Chase and flee with local food"),
    "ctrl_chase_climate": ("No mutation", "Chase and flee with climate"),
    "ctrl_fusion_fixed69": ("No mutation", "Resist mixing with fixed signal"),
    "ctrl_border_push_forage": ("Border mutation", "Push with local food"),
}
MUTED = "#b5c8e3"
MINT = "#82f4d0"
AMBER = "#ffbc76"


def _frames(folder):
    stop = json.loads((folder / "meta.json").read_text())["shutoff_step"]
    with np.load(folder / "frames.npz") as data:
        steps = data["t"]
        mass = data["A"].astype(float).sum(1)
        genes = data["G"].astype(float)
    p99 = float(np.percentile(mass, 99))
    for t, a, g in zip(steps, mass, genes):
        image = Image.fromarray(_rgb(a, g, p99))
        yield t, image, stop is not None and t >= stop


def _badge(draw, x, y):
    draw.rounded_rectangle((x, y, x + 82, y + 20), 4, fill=AMBER)
    _text(draw, (x + 7, y + 2), "SHUTOFF", 14, BG)


def _gif(frames, path):
    images = []
    for t, image, shutoff in frames:
        frame = image.resize((256, 256), Image.Resampling.NEAREST)
        draw = ImageDraw.Draw(frame)
        draw.rectangle((0, 0, 112, 22), fill=BG)
        _text(draw, (5, 2), f"step {t:,}", 15)
        if shutoff:
            _badge(draw, 170, 2)
        images.append(frame)
    images[0].save(path, save_all=True, append_images=images[1:], duration=180, loop=0, disposal=2)


def _sheet(world, rows, verdicts, folder, out, representative):
    frames = {r["arm"]: list(_frames(folder / r["arm"])) for r in rows}
    steps = sorted({t for seq in frames.values() for t, _, _ in seq})
    if len(steps) > 7:
        steps = [t for t in steps if t % 50000 == 0 or t == steps[-1]]
    columns = {t: 344 + i * 168 for i, t in enumerate(steps)}
    canvas = Image.new("RGB", (352 + 168 * len(steps), 90 + 172 * len(rows)), BG)
    draw = ImageDraw.Draw(canvas)
    _text(draw, (16, 10), f"World {world}   /   Eight-dimensional species turnover", 24)
    _text(draw, (16, 51), "Study verdict or control status", 17, MUTED)
    for t, x in columns.items():
        _text(draw, (x, 51), f"Step {t:,}", 17, MUTED)
    for i, row in enumerate(rows):
        arm = row["arm"]
        y = 80 + 172 * i
        draw.rounded_rectangle((10, y, 333, y + 159), 8, fill="#1c2638")
        name, rule = LABELS[arm]
        _text(draw, (22, y + 8), name, 20)
        _text(draw, (22, y + 34), rule, 17, MUTED)
        label = verdicts[arm]["verdict"] if arm in verdicts else row["status"]
        color = MINT if label in ("confirmed", "churning") else AMBER
        draw.rounded_rectangle((22, y + 61, 234, y + 85), 5, fill=color)
        _text(draw, (30, y + 64), label.replace("_", " ").upper(), 15, BG)
        _text(draw, (22, y + 95), f"{row['body_species_1pct_end']} species   /   "
              f"{row['churn_late']:.5f} late churn", 17)
        _text(draw, (22, y + 121), f"{row['non_founder_end']:.1%} new recipes", 17)
        for t, image, shutoff in frames[arm]:
            if t in columns:
                x = columns[t]
                canvas.paste(image.resize((160, 160), Image.Resampling.NEAREST), (x, y))
                if shutoff:
                    _badge(draw, x + 74, y + 4)
        if representative and arm != "ctrl_border_push_forage":
            _gif(frames[arm], out / f"world-{world}-{arm}.gif")
    canvas.save(out / f"world-{world}-strips.png")
    if representative:
        canvas.save(out / "confirm-overview.png")


def render(collected, score, out):
    core = json.loads(score.read_text())["core"]
    out.mkdir(parents=True, exist_ok=True)
    _legend(out)
    ranked = sorted((r["churn_late"], r["world"]) for r in core["rows"]
                    if r["arm"] == "border_chase_forage")
    median = ranked[len(ranked) // 2][1]
    for world in core["worlds"]:
        rows = [r for r in core["rows"] if r["world"] == world]
        folder = collected / f"world-{world}" / "records"
        _sheet(world, rows, core["verdicts"], folder, out, world == median)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("collected", type=Path)
    parser.add_argument("score", type=Path)
    parser.add_argument("out", type=Path)
    render(**vars(parser.parse_args(argv)))


if __name__ == "__main__":
    main()
