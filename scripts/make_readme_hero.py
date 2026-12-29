"""Generate docs/figures/hero.svg from committed simulation data in study/gradual_body_map/results/runs/57.

Uses only Python stdlib + NumPy so it reproduces deterministically from tracked files.
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
RUNS57 = ROOT / "study/gradual_body_map/results/runs/57"
OUT = ROOT / "docs/figures/hero.svg"

# Magma-inspired dark-background palette stops (0..1)
STOPS = [
    (0.00, (12, 12, 14)),
    (0.18, (48, 22, 74)),
    (0.40, (118, 34, 106)),
    (0.64, (196, 66, 78)),
    (0.84, (243, 134, 58)),
    (1.00, (252, 226, 138)),
]


def cmap_hex(v: float) -> str:
    v = max(0.0, min(1.0, v))
    for (v0, c0), (v1, c1) in zip(STOPS, STOPS[1:]):
        if v <= v1:
            t = 0.0 if v1 == v0 else (v - v0) / (v1 - v0)
            rgb = tuple(int(round(a + t * (b - a))) for a, b in zip(c0, c1))
            return f"#{rgb[0]:02x}{rgb[1]:02x}{rgb[2]:02x}"
    return "#fce28a"


def smooth_periodic(x: np.ndarray, sigma: float = 2.0) -> np.ndarray:
    idx = np.minimum(np.arange(x.shape[0]), x.shape[0] - np.arange(x.shape[0]))
    g = np.exp(-0.5 * (idx[:, None] ** 2 + idx[None, :] ** 2) / (sigma ** 2))
    g /= g.sum()
    return np.fft.irfft2(np.fft.rfft2(x) * np.fft.rfft2(g), s=x.shape)


def marching_segments(field: np.ndarray, level: float, x0: float, y0: float, size: float) -> str:
    """Simple grid-cell marching-squares line segments for a periodic 64x64 field."""
    n = field.shape[0]
    step = size / n
    parts = []
    # Non-wrapping interior cells (0..n-2) avoid long wrap lines across the panel
    b = field >= level
    for i in range(n - 1):
        for j in range(n - 1):
            c00, c10, c11, c01 = bool(b[i, j]), bool(b[i, j + 1]), bool(b[i + 1, j + 1]), bool(b[i + 1, j])
            code = (c00 << 3) | (c10 << 2) | (c11 << 1) | c01
            if code in (0, 15):
                continue

            def interp(va, vb):
                return 0.5 if abs(vb - va) < 1e-12 else max(0.0, min(1.0, (level - va) / (vb - va)))

            v00, v10, v11, v01 = field[i, j], field[i, j + 1], field[i + 1, j + 1], field[i + 1, j]
            top = (x0 + (j + interp(v00, v10)) * step, y0 + i * step)
            right = (x0 + (j + 1) * step, y0 + (i + interp(v10, v11)) * step)
            bottom = (x0 + (j + interp(v01, v11)) * step, y0 + (i + 1) * step)
            left = (x0 + j * step, y0 + (i + interp(v00, v01)) * step)

            segs = {
                1: [(left, bottom)], 2: [(bottom, right)], 3: [(left, right)],
                4: [(top, right)], 5: [(left, top), (bottom, right)], 6: [(top, bottom)],
                7: [(left, top)], 8: [(left, top)], 9: [(top, bottom)],
                10: [(top, right), (left, bottom)], 11: [(top, right)],
                12: [(left, right)], 13: [(bottom, right)], 14: [(left, bottom)],
            }[code]
            for (ax, ay), (bx, by) in segs:
                parts.append(f"M{ax:.1f},{ay:.1f}L{bx:.1f},{by:.1f}")
    return "".join(parts)


def mean_late_food(z) -> float:
    t, f = z["t"], z["food"]
    keep = (t > 40000) & (t <= 50000)
    return math.fsum(float(v) for v in f[keep]) / int(keep.sum())


def build_svg(font_style_block: str) -> str:
    with np.load(RUNS57 / "home.npz", allow_pickle=False) as zh:
        start128 = zh["frames"][0].astype(np.float64)
        home_left = mean_late_food(zh)

    vmax = float(np.quantile(start128, 0.995))
    sm_start128 = smooth_periodic(start128, sigma=2.2)
    level = float(np.quantile(sm_start128, 0.82))

    panels = [
        ("north", "NORTH (-32, 0)", (-32, 0), 20.0, 20.0),
        ("east", "EAST (0, +32)", (0, 32), 246.0, 20.0),
        ("south", "SOUTH (+32, 0)", (32, 0), 20.0, 246.0),
        ("west", "WEST (0, -32)", (0, -32), 246.0, 246.0),
    ]
    psize = 214.0
    n_grid = 64
    cell = psize / n_grid
    sm_home64 = sm_start128.reshape(64, 2, 64, 2).mean(axis=(1, 3))

    lines = [
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 840 500" width="840" height="500" role="img" aria-labelledby="t d">',
        '<title id="t">flux-lenia: mass-conserving neural cellular automata steered by a sliding frozen body map</title>',
        '<desc id="d">Left: four 128 by 128 dishes of OSCILLIS world 57 after 50,000 steps when the frozen starting body map is slid 32 cells north, east, south or west at 1 cell per 500 steps. Dotted outlines mark the old home spot; cyan outlines mark the 32-cell shifted map spot; warm density shows the relocated creature inside each shifted outline. Right: 40 of 40 slid runs settle within 2.2 cells of target, 7.9e-15 max relative mass drift, 2,736 values and verdicts matched between two scorings of the saved data: the scorer and the independent NumPy checker.</desc>',
        '<rect width="840" height="500" fill="#000000"/>',
        font_style_block,
    ]

    for copy_name, label, offset, px, py in panels:
        with np.load(RUNS57 / f"{copy_name}.npz", allow_pickle=False) as zc:
            end128 = zc["A_end"].sum(axis=0)
            d_pct = 100.0 * (mean_late_food(zc) / home_left - 1.0)
        end64 = end128.reshape(64, 2, 64, 2).mean(axis=(1, 3))
        sm_targ64 = np.roll(sm_start128, offset, axis=(0, 1)).reshape(64, 2, 64, 2).mean(axis=(1, 3))

        lines.append(f'<g shape-rendering="crispEdges"><rect x="{px:.0f}" y="{py:.0f}" width="{psize:.0f}" height="{psize:.0f}" fill="#0c0c0e"/>')
        for r in range(n_grid):
            y = py + r * cell
            c = 0
            while c < n_grid:
                val = float(end64[r, c]) / vmax
                if val < 0.045:
                    c += 1
                    continue
                # Quantize to 48 levels so adjacent equal-shade cells merge cleanly
                q_lvl = int(round(48.0 * (min(1.0, val) ** 0.82)))
                col = cmap_hex(q_lvl / 48.0)
                c_end = c + 1
                while c_end < n_grid:
                    v2 = float(end64[r, c_end]) / vmax
                    if v2 >= 0.045 and int(round(48.0 * (min(1.0, v2) ** 0.82))) == q_lvl:
                        c_end += 1
                    else:
                        break
                x = px + c * cell
                w = (c_end - c) * cell
                lines.append(f'<rect x="{x:.2f}" y="{y:.2f}" width="{w:.2f}" height="{cell:.2f}" fill="{col}"/>')
                c = c_end
        lines.append('</g>')

        ghost_d = marching_segments(sm_home64, level, px, py, psize)
        targ_d = marching_segments(sm_targ64, level, px, py, psize)
        if ghost_d:
            lines.append(f'<path d="{ghost_d}" fill="none" stroke="#6c757d" stroke-width="0.9" stroke-dasharray="2.2,2.2" opacity="0.65"/>')
        if targ_d:
            lines.append(f'<path d="{targ_d}" fill="none" stroke="#5ce1e6" stroke-width="1.15" opacity="0.92"/>')

        lines.append(f'<rect x="{px:.0f}" y="{py:.0f}" width="{psize:.0f}" height="{psize:.0f}" fill="none" stroke="#2b2b2b" stroke-width="1"/>')
        lines.append(f'<rect x="{px + 6:.0f}" y="{py + 6:.0f}" width="118" height="20" rx="2" fill="#000000" opacity="0.72"/>')
        lines.append(f'<text x="{px + 12:.0f}" y="{py + 20:.0f}" font-family="Manrope, Arial, sans-serif" font-size="11.5" font-weight="600" fill="#e8e8e8" letter-spacing="0.4">{label}</text>')
        lines.append(f'<rect x="{px + psize - 74:.0f}" y="{py + psize - 24:.0f}" width="68" height="18" rx="2" fill="#000000" opacity="0.72"/>')
        lines.append(f'<text x="{px + psize - 11:.0f}" y="{py + psize - 11:.0f}" font-family="Manrope, Arial, sans-serif" font-size="11.5" font-weight="500" fill="#ababab" text-anchor="end" style="font-variant-numeric:tabular-nums">food {d_pct:+.1f}%</text>')

    lines += [
        '<text x="20" y="484" font-family="Manrope, Arial, sans-serif" font-size="13" font-weight="500" fill="#898989">world 57 · dotted = start · cyan = 32-cell slid map</text>',
        # Right Swiss typographic column (x = 492..820)
        '<text x="492" y="40" font-family="Manrope, Arial, sans-serif" font-size="12.5" font-weight="600" fill="#898989" letter-spacing="1.5">FLUX-CONSERVING NEURAL CA</text>',
        '<text x="492" y="114" font-family="Manrope, Arial, sans-serif" font-size="64" font-weight="520" fill="#f3f3f3" letter-spacing="-2.5" style="font-variant-numeric:tabular-nums">40 / 40</text>',
        '<text x="492" y="144" font-family="Manrope, Arial, sans-serif" font-size="19" font-weight="500" fill="#f3f3f3">slid runs within 2.2 cells</text>',
        '<text x="492" y="169" font-family="Manrope, Arial, sans-serif" font-size="14" font-weight="500" fill="#898989">10 lifelong worlds · 1 cell per 500 steps</text>',
        '<line x1="492" y1="192" x2="820" y2="192" stroke="#2b2b2b"/>',
        '<text x="492" y="254" font-family="Manrope, Arial, sans-serif" font-size="52" font-weight="520" fill="#f3f3f3" letter-spacing="-2" style="font-variant-numeric:tabular-nums">7.9e-15</text>',
        '<text x="492" y="283" font-family="Manrope, Arial, sans-serif" font-size="19" font-weight="500" fill="#f3f3f3">max relative mass drift</text>',
        '<text x="492" y="308" font-family="Manrope, Arial, sans-serif" font-size="14" font-weight="500" fill="#898989">body + food conserved over 50,000 steps</text>',
        '<line x1="492" y1="331" x2="820" y2="331" stroke="#2b2b2b"/>',
        '<text x="492" y="388" font-family="Manrope, Arial, sans-serif" font-size="48" font-weight="520" fill="#f3f3f3" letter-spacing="-1.8" style="font-variant-numeric:tabular-nums">2,736 / 2,736</text>',
        '<text x="492" y="416" font-family="Manrope, Arial, sans-serif" font-size="18.5" font-weight="500" fill="#f3f3f3">values &amp; verdicts matched</text>',
        '<text x="492" y="441" font-family="Manrope, Arial, sans-serif" font-size="14" font-weight="500" fill="#898989">two scorings of saved data</text>',
        '<text x="492" y="484" font-family="Manrope, Arial, sans-serif" font-size="13" font-weight="500" fill="#898989">0.80 target match · +1.6% food · 7/10 at 5% bar</text>',
        '</svg>',
    ]
    return "\n".join(lines) + "\n"


def main(argv: list[str]) -> int:
    if argv and argv[0] == "--style-from":
        import re
        src = Path(argv[1]).read_text()
        style = re.search(r"<style>.*?</style>", src, re.S).group(0)
    elif OUT.exists():
        import re
        style = re.search(r"<style>.*?</style>", OUT.read_text(), re.S).group(0)
    else:
        style = "<style></style>"
    svg = build_svg(style)
    if "--check" in argv:
        if not OUT.exists() or OUT.read_text() != svg:
            raise SystemExit("hero.svg differs from scripts/make_readme_hero.py output")
        print("hero.svg matches")
        return 0
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(svg)
    print(f"wrote {OUT} ({len(svg):,} bytes)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
