"""Post-hoc timeline diagnostic of A share in the OSCILLIS density records.

Usage: python -B -m density.timeline OUT/records [--svg FILE]

Not confirmatory. Records are first validated with density.audit; any invalid
record aborts before computing. Prints JSON; writes an SVG only with --svg.
"""

import json
import sys
from fractions import Fraction
from pathlib import Path

import numpy as np

from density import audit

FREE = (2, 3)
COLORS = {"off": "#0072b2", "on": "#d55e00"}
HALF = Fraction(1, 2)
LAST30 = slice(271, 301)


def eventual_winner(last30):
    """'A' or 'B' from the exact last-30 mean of A's share; None on an exact half."""
    mean = audit.finish(last30)
    return "A" if mean > HALF else "B" if mean < HALF else None


def winner_behind(share_at_common, last30):
    """True when the eventual winner held strictly less than half at the common time."""
    share, winner = Fraction(float(share_at_common)), eventual_winner(last30)
    return bool((winner == "A" and share < HALF) or (winner == "B" and share > HALF))


def common_index(food_cv):
    """First saved index after the last reading with food_cv > the lawn limit."""
    uneven = np.nonzero(np.any(np.asarray(food_cv) > audit.FOOD_CV_LAWN, axis=0))[0]
    last = int(uneven[-1]) if uneven.size else -1
    if last + 1 >= len(audit.TIMES):
        raise ValueError("no persistent uniform-food suffix")
    return last + 1


def summarize(root):
    root = Path(root)
    checked = audit.audit(root)
    if checked["verdict"] == "invalid":
        raise ValueError(f"invalid records: {checked['errors']}")
    means = {r["seed"]: r for r in checked["results"]}
    series = {s: audit.read_series(root / str(s) / "series.npz")[0] for s in audit.SEEDS}
    c = common_index(np.vstack([series[s]["food_cv"][list(FREE)] for s in audit.SEEDS]))
    runs, behind = [], {"normal": 0, "free": 0}
    for s in audit.SEEDS:
        for i, arm in enumerate(audit.ARMS):
            raw, cv = series[s]["share"][i], series[s]["food_cv"][i]
            share = 100 * raw
            behind[arm.split("_")[0]] += int(winner_behind(raw[c], raw[LAST30]))
            flat = common_index(cv[None]) if cv[-1] <= audit.FOOD_CV_LAWN else None
            runs.append(dict(seed=s, arm=arm,
                             flat_step=None if flat is None else int(audit.TIMES[flat]),
                             share_common_pct=float(share[c]), share_last_pct=float(share[-1]),
                             mean_last30_pct=100 * means[s][f"{arm}_mean"],
                             range_after_common_pp=float(np.ptp(share[c:])),
                             _a_behind=bool(Fraction(float(raw[c])) < HALF), _a_wins=eventual_winner(raw[LAST30]) == "A"))
    normal = [r for r in runs if r["arm"].startswith("normal")]
    change = [abs(r["share_last_pct"] - r["share_common_pct"]) for r in normal]
    on = [r for r in normal if r["arm"] == "normal_on"]
    summary = dict(
        diagnostic="post-hoc, not confirmatory",
        common_flat_step=int(audit.TIMES[c]),
        free_max_range_pp=max(r["range_after_common_pp"] for r in runs if r not in normal),
        normal_abs_change_pp=[min(change), max(change)],
        normal_on_behind_at_common=sum(r["_a_behind"] for r in on),
        normal_on_eventual_wins=sum(r["_a_wins"] for r in on),
        normal_winner_behind_at_common=behind["normal"],
        free_winner_behind_at_common=behind["free"],
        runs=[{k: v for k, v in r.items() if not k.startswith("_")} for r in runs])
    medians = {arm: np.median([100 * series[s]["share"][i] for s in audit.SEEDS], axis=0)
               for i, arm in enumerate(audit.ARMS)}
    return dict(summary, _medians=medians)


def _text(x, y, s, size=20, anchor="middle", weight="normal", fill="#222"):
    return (f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" text-anchor="{anchor}" '
            f'font-weight="{weight}" fill="{fill}">{s}</text>')


def render_svg(medians, common_step):
    W, H, top, bottom, width = 1200, 660, 170, 540, 470
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" '
           f'viewBox="0 0 {W} {H}" font-family="Helvetica, Arial, sans-serif">',
           f'<rect width="{W}" height="{H}" fill="#ffffff"/>',
           _text(W / 2, 46, "OSCILLIS: what happens when thin patches can feed?",
                 30, weight="bold"),
           _text(W / 2, 82, "Median share across five starts, sampled every 1,000 steps.",
                 19, fill="#444"),
           (f'<text transform="translate(34 {(top + bottom) / 2}) rotate(-90)" '
               'font-size="20" text-anchor="middle" fill="#222">A’s share of body mass</text>')]
    Y = lambda p: bottom - (bottom - top) * p / 100
    panels = (("Original feeding rule", 120, "normal", (-16, 30)),
              ("No low-density penalty", 690, "free", (-18, 34)))
    for title, x0, prefix, (dy_off, dy_on) in panels:
        X = lambda t: x0 + width * t / audit.TIMES[-1]
        out.append(_text(x0 + width / 2, top - 30, title, 24, weight="bold"))
        for p in (0, 25, 50, 75, 100):
            dash = ' stroke-dasharray="8 6"' if p == 50 else ""
            colour, w = ("#777", 2) if p == 50 else ("#e3e3e3", 1)
            out.append(f'<line x1="{x0}" x2="{x0 + width}" y1="{Y(p):.1f}" y2="{Y(p):.1f}" '
                       f'stroke="{colour}" stroke-width="{w}"{dash}/>')
            out.append(_text(x0 - 10, Y(p) + 7, f"{p}%", 18, "end", fill="#444"))
        for t in range(0, 300001, 100000):
            out.append(_text(X(t), bottom + 30, f"{t // 1000}k" if t else "0", 18, fill="#444"))
        out.append(f'<path d="M{x0} {top}V{bottom}H{x0 + width}" fill="none" stroke="#222" '
                   'stroke-width="1.5"/>')
        out.append(_text(x0 + width / 2, bottom + 62, "simulation step", 20))
        for sense, dy in (("off", dy_off), ("on", dy_on)):
            m = medians[f"{prefix}_{sense}"]
            pts = " ".join(f"{X(t):.1f},{Y(v):.1f}" for t, v in zip(audit.TIMES, m))
            out.append(f'<polyline points="{pts}" fill="none" stroke="{COLORS[sense]}" '
                       'stroke-width="3" stroke-linejoin="round"/>')
            out.append(_text(x0 + width - 6, Y(m[-1]) + dy, f"sensing {sense}", 21, "end",
                             "bold", COLORS[sense]))
    out.append(_text(120 + width - 6, Y(50) - 10, "50% = equal share", 18, "end", fill="#555"))
    out.append(_text(W / 2, H - 16, "Post-hoc diagnostic, not confirmatory.", 17, fill="#555"))
    return "\n".join(out + ["</svg>", ""])


def main(argv):
    if len(argv) not in (1, 3) or (len(argv) == 3 and argv[1] != "--svg"):
        print("usage: python -B -m density.timeline OUT/records [--svg FILE]", file=sys.stderr)
        return 2
    try:
        result = summarize(argv[0])
    except (OSError, ValueError) as exc:
        print(json.dumps({"error": str(exc)}))
        return 1
    medians = result.pop("_medians")
    if len(argv) == 3:
        Path(argv[2]).write_text(render_svg(medians, result["common_flat_step"]),
                                 encoding="utf-8")
    print(json.dumps(result, allow_nan=False))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
