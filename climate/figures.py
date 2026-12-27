"""Draw climate records with NumPy and Pillow.

    python -B -m climate.figures COLLECTED OUT [--world W] [--audit DETAILS.json]

Use climate.audit's --details file for the optional kinds lines.
Red, green and blue are founder 1 (w1), founder 2 (w2) and founder 3
(1 - w1 - w2), each clipped to [0, 1] and divided by the largest of the three,
so a pure founder is a full primary and an even mix is white. Multiply by
brightness, body / B clipped to [0, 1]. B is the 99th percentile over all cells
of every frame of every valid arm in the world. Empty cells are black.
"""
import argparse
import json
from pathlib import Path
from textwrap import fill

import numpy as np
from PIL import Image, ImageDraw, ImageFont


LABELS = {f"loop{i}_{speed}": f"loop {i}, {speed} memory"
          for i in (1, 2, 3) for speed in ("fast", "slow")}
LABELS.update(none="no smell", fixed69="fixed smell (World 69)")
LOCAL_LABELS = {arm.replace("loop", "local"): label.replace("loop", "local")
                for arm, label in LABELS.items()}
INK = "#182538"
GREY = "#677280"
LINES = ("#d32331", "#008442", "#145aec")
SMALL, BODY, TITLE = (ImageFont.load_default(size=s) for s in (14, 17, 23))


def _rgb(w1, w2, brightness):
    w1, w2 = np.asarray(w1, dtype=float), np.asarray(w2, dtype=float)
    weights = np.stack((w1, w2, 1 - w1 - w2), axis=-1).clip(0, 1)
    top = weights.max(axis=-1, keepdims=True)
    weights = np.divide(weights, top, out=np.zeros_like(weights), where=top > 0)
    return np.rint(255 * weights * brightness[..., None]).astype(np.uint8)


def _dish(body, w1, w2, scale):
    # At a zero percentile only occupied cells reach full brightness.
    brightness = (body / scale).clip(0, 1) if scale > 0 else body > 0
    image = Image.fromarray(_rgb(w1, w2, brightness))
    return image.resize((2 * image.width, 2 * image.height), Image.Resampling.NEAREST)


def _legend(out):
    image = Image.new("RGB", (660, 480), INK)
    draw = ImageDraw.Draw(image)
    y, x = np.indices((261, 301))
    w1 = 1 - y / 260
    w2 = (1 - w1) / 2 + (150 - x) / 300
    triangle = _rgb(w1, w2, np.ones_like(w1))
    mask = (w2 >= 0) & (w1 + w2 <= 1)
    image.paste(Image.fromarray(triangle), (180, 62), Image.fromarray(mask))
    for pos, label in [((330, 34), "founder 1 (red)"), ((180, 342), "founder 2 (green)"),
                       ((480, 342), "founder 3 (blue)"), ((330, 235), "even mix")]:
        draw.text(pos, label, "white", BODY, anchor="mm")
    for i, line in enumerate((
        "Red = w1, green = w2, blue = 1 - w1 - w2. Clip each weight to 0 through 1.",
        "Multiply each by body / B, clipped to 0 through 1. Empty cells are black.",
        "B is the 99th percentile of body across all cells and frames",
        "of all valid arms in this world.")):
        draw.text((330, 385 + 23 * i), line, "white", BODY, anchor="mm")
    image.save(out / "legend.png")


def _step(t):
    return f"{t // 1000}k" if t and t % 1000 == 0 else str(t)


def _animation(path, label, frames, scale, sheet, columns, top):
    pages = []
    for t, body, w1, w2 in zip(*(frames[k] for k in ("t", "body", "w1", "w2")), strict=True):
        dish = _dish(body, w1, w2, scale)
        if t in columns:
            sheet.paste(dish, (columns[t], top))
        page = Image.new("RGB", (max(256, dish.width), dish.height + 28), INK)
        page.paste(dish, ((page.width - dish.width) // 2, 0))
        draw = ImageDraw.Draw(page)
        draw.text((7, dish.height + 14), label, "white", SMALL, anchor="lm")
        draw.text((page.width - 7, dish.height + 14), f"step {_step(t)}", "white",
                  SMALL, anchor="rm")
        pages.append(page)
    pages[0].save(path, save_all=True, append_images=pages[1:], duration=150, loop=0)


def _unavailable(draw, box, reason):
    x, y, right, bottom = box
    draw.rectangle(box, "#dce0e4")
    draw.text(((x + right) / 2, (y + bottom) / 2), fill(reason, 34), INK,
              SMALL, anchor="mm", align="center")


def _panel(draw, left, top, series, audit):
    t = series["t"]
    shares = series["wmass"] / series["body"][:, None]
    end = int(t[-1])
    width, height = 440, 150
    bottom = top + height
    x = left + width * t / max(end, 1)
    for tick in [*range(0, end, 100_000), end]:
        at = left + width * tick / max(end, 1)
        draw.line((at, top, at, bottom), "#e8ecf1")
        draw.text((at, bottom + 16), _step(tick), INK, SMALL, anchor="mm")
    for pct in (0, 50, 100):
        y = bottom - height * pct / 100
        draw.line((left, y, left + width, y), "#cfd6dd")
        draw.text((left - 8, y), f"{pct}%", INK, SMALL, anchor="rm")

    counts = audit.get("kinds_count")
    aligned = counts is not None and len(counts) == len(t) and np.array_equal(audit.get("t", t), t)
    if aligned:
        limit = max(2, max(counts))
        for tick in sorted({0, limit // 2, limit}):
            y = bottom - height * tick / limit
            draw.text((left + width + 8, y), str(tick), GREY, SMALL, anchor="lm")
        y = bottom - height * np.array(counts) / limit
        draw.line(list(zip(x.repeat(2)[1:], y.repeat(2)[:-1])), GREY, 2)
    for values, colour in zip(shares.T, LINES, strict=True):
        draw.line(list(zip(x, bottom - height * values)), colour, 3)
    return aligned


def _blue(values):
    intensity = np.clip(np.asarray(values, dtype=float) / 1.5, 0, 1)
    return Image.fromarray(np.rint(intensity[..., None] * [80, 180, 255]).astype(np.uint8))


def _smell(path, world, frames, labels, skipped, columns, size, stride, w, h):
    image = Image.new("RGB", (max(510, size[0]), size[1] + 52), "white")
    draw = ImageDraw.Draw(image)
    draw.text((16, 26), f"World {world}   Smell strength", INK, TITLE, anchor="lm")
    draw.text((16, 58), "Fixed scale in units of World 69", INK, BODY, anchor="lm")
    ramp = np.tile(np.linspace(0, 1.5, 181), (14, 1))
    image.paste(_blue(ramp), (305, 51))
    for i, value in enumerate(("0", "0.5", "1", "1.5")):
        draw.text((305 + 60 * i, 37), value, INK, SMALL, anchor="mm")
    for t, x in columns.items():
        draw.text((x + w / 2, 89), _step(t), INK, BODY, anchor="mm")
    for i, (arm, label) in enumerate(labels.items()):
        y = 112 + stride * i
        draw.text((16, y + (stride - 8) / 2), label, INK, BODY, anchor="lm")
        if "strength" not in frames.get(arm, {}):
            _unavailable(draw, (210, y, image.width - 9, y + stride - 9),
                         skipped.get(arm, "No strength record"))
            continue
        for t, field in zip(frames[arm]["t"], frames[arm]["strength"], strict=True):
            if t in columns:
                tile = _blue(field).resize((w, h), Image.Resampling.NEAREST)
                image.paste(tile, (columns[t], y + (stride - 8 - h) // 2))
    image.save(path)


def _world(folder, out, audit):
    world = folder.name
    frames, skipped = {}, {}
    local = any((folder / arm).is_dir() for arm in LOCAL_LABELS if arm.startswith("local"))
    labels = LOCAL_LABELS if local else LABELS
    for arm in labels:
        meta = folder / arm / "meta.json"
        if not meta.exists():
            skipped[arm] = "No record"
            continue
        info = json.loads(meta.read_text())
        if info.get("invalid"):
            skipped[arm] = "Invalid run. " + (info.get("reason") or "No reason recorded")
            continue
        with np.load(folder / arm / "frames.npz") as data:
            frames[arm] = dict(data)

    steps = sorted({int(t) for f in frames.values() for t in f["t"] if t % 50_000 == 0})
    scale = 0
    h = w = 256
    if frames:
        scale = np.percentile(np.concatenate([f["body"] for f in frames.values()]), 99)
        _, rows, cols = next(iter(frames.values()))["body"].shape
        h, w = 2 * rows, 2 * cols

    pitch = max(72, w) + 8
    stride = max(56, h) + 8
    columns = {t: 210 + i * pitch + (pitch - 8 - w) // 2 for i, t in enumerate(steps)}
    sheet = Image.new("RGB", (210 + max(256, len(steps) * pitch), 60 + 8 * stride), "white")
    grid = ImageDraw.Draw(sheet)
    grid.text((16, 29), f"World {world}", INK, TITLE, anchor="lm")
    for t, x in columns.items():
        grid.text((x + w / 2, 29), f"step {_step(t)}", INK, BODY, anchor="mm")

    chart = Image.new("RGB", (1120, 990), "white")
    draw = ImageDraw.Draw(chart)
    draw.text((20, 32), f"World {world}   Share of living matter by step", INK, TITLE, anchor="lm")
    for i, colour in enumerate(LINES):
        draw.text((510 + 108 * i, 32), f"founder {i+1}", colour, BODY, anchor="lm")
    show_kinds = False
    for i, (arm, label) in enumerate(labels.items()):
        y = 60 + stride * i
        grid.text((16, y + (stride - 8) / 2), label, INK, BODY, anchor="lm")
        left, top = 65 + 560 * (i % 2), 110 + 225 * (i // 2)
        draw.text((left, top - 26), label, INK, BODY, anchor="lm")
        if arm in skipped:
            _unavailable(grid, (210, y, sheet.width - 9, y + stride - 9), skipped[arm])
            _unavailable(draw, (left, top, left + 440, top + 150), skipped[arm])
            continue
        path = out / f"world-{world}-{arm}.gif"
        _animation(path, label, frames[arm], scale, sheet, columns, y + (stride - 8 - h) // 2)
        with np.load(folder / arm / "series.npz") as series:
            if _panel(draw, left, top, series, audit.get(arm, {})):
                show_kinds = True
    if show_kinds:
        draw.text((846, 32), "kinds (right scale)", GREY, BODY, anchor="lm")
    sheet.save(out / f"world-{world}-dishes.png")
    chart.save(out / f"world-{world}-shares.png")
    if any("strength" in f for f in frames.values()):
        _smell(out / f"world-{world}-smell.png", world, frames, labels, skipped,
               columns, sheet.size, stride, w, h)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("collected", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--world", type=int)
    parser.add_argument("--audit", type=Path)
    args = parser.parse_args(argv)
    audit = json.loads(args.audit.read_text()).get("runs", {}) if args.audit else {}
    root = args.collected
    if (root / "records").is_dir():
        root = root / "records"
    worlds = []
    for path in sorted(root.iterdir()):
        if not path.name.isdigit() or args.world is not None and int(path.name) != args.world:
            continue
        folder = path / "records" / path.name if (path / "records").is_dir() else path
        if any((folder / arm / "meta.json").is_file() for arm in LABELS | LOCAL_LABELS):
            worlds.append(folder)
    if not worlds:
        parser.error("No matching climate records found")
    args.out.mkdir(parents=True, exist_ok=True)
    for folder in worlds:
        _world(folder, args.out, audit.get(folder.name, {}))
    _legend(args.out)


if __name__ == "__main__":
    main()
