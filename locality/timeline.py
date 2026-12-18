"""Exploratory timeline of A share in the OSCILLIS locality records.

Usage: python -B -m locality.timeline LOCAL_RECORDS DENSITY_RECORDS [--svg FILE]

Diagnostics only, not part of the registered score. Each record set is first
validated by its own audit; invalid or partial data aborts with exit 1 and no
figure. Prints deterministic JSON; writes a deterministic SVG with --svg.
"""

import json
import sys
from pathlib import Path

import numpy as np

from density import audit as da
from locality import audit as la

NAMES = {"blind": "no signal", "local": "local readings", "mean": "map average"}
STYLE = {"local": ("#0072b2", None), "mean": ("#d55e00", "12 7"), "blind": ("#009e73", "1 7")}
PAIRS = (("normal_off", "blind"), ("normal_on", "local"))
STEP_4000 = 4


def _load(mod, root):
    checked = mod.audit(root)
    if checked["verdict"] == "invalid":
        raise ValueError(f"invalid records {root.name}: {checked['errors']}")
    return {s: (mod.read_json(root / str(s) / "meta.json")["sha256"],
                mod.read_series(root / str(s) / "series.npz")[0]) for s in mod.SEEDS}


def compare(prev_sha, prev_series, fresh_sha, fresh_series):
    """Exact comparison of one start; mismatches are data, never errors."""
    controls = {}
    for old, new in PAIRS:
        i, j = da.ARMS.index(old), la.ARMS.index(new)
        equal, diffs = {}, {}
        for f in la.SERIES_FIELDS:
            a, b = prev_series[f][i], fresh_series[f][j]
            equal[f] = a.tobytes() == b.tobytes()
            if not equal[f]:
                where = np.nonzero(a.view(np.uint64) != b.view(np.uint64))[0]
                diffs[f] = dict(samples=int(where.size), first_step=int(la.TIMES[where[0]]),
                                max_abs_diff=float(np.max(np.abs(a - b))))
        controls[f"{old}_vs_{new}"] = dict(
            previous=prev_sha[old], fresh=fresh_sha[new],
            end_state_equal=prev_sha[old] == fresh_sha[new], series_bitwise_equal=equal,
            max_abs_share_diff=float(np.max(np.abs(prev_series["share"][i]
                                                    - fresh_series["share"][j]))),
            differences=diffs)
    return dict(start=dict(previous=prev_sha["initial"], fresh=fresh_sha["initial"],
                           equal=prev_sha["initial"] == fresh_sha["initial"]),
                controls=controls)


def timing(share):
    """Step 4000 share, registered winner, trailing at 4000 and strict lead onset."""
    mean = la.finish(share[la.CLOSE])
    winner = "A" if mean > la.HALF else "B" if mean < la.HALF else None
    trailed = lead = None
    if winner:
        sign = 1 if winner == "A" else -1
        ahead = sign * (share - 0.5) > 0  # exact in binary64; ties are not leads
        trailed = bool(sign * (share[STEP_4000] - 0.5) < 0)
        behind = np.nonzero(~ahead)[0]
        start = int(behind[-1]) + 1 if behind.size else 0
        lead = int(la.TIMES[start]) if start < len(la.TIMES) else None
    return dict(a_share_at_4000=float(share[STEP_4000]), eventual_winner=winner,
                winner_trailed_at_4000=trailed, winner_leads_from_step=lead)


def summarize(local_root, density_root):
    fresh = _load(la, Path(local_root))
    prev = _load(da, Path(density_root))
    starts, runs = [], []
    for s in la.SEEDS:
        starts.append(dict(seed=s, **compare(*prev[s], *fresh[s])))
        for i, arm in enumerate(la.ARMS):
            runs.append(dict(seed=s, condition=arm, **timing(fresh[s][1]["share"][i])))
    medians = {arm: 100 * np.median([fresh[s][1]["share"][i] for s in la.SEEDS], axis=0)
               for i, arm in enumerate(la.ARMS)}
    return dict(
        diagnostic="exploratory, not part of the registered score",
        conditions=NAMES,
        winner_rule="exact mean of A share over steps 271000 to 300000 against 1/2",
        starts=starts, runs=runs,
        trailed_at_4000={a: sum(bool(r["winner_trailed_at_4000"]) for r in runs
                                if r["condition"] == a) for a in la.ARMS},
    ), medians


def _text(x, y, s, size=17, anchor="start", weight="normal", fill="#222222"):
    return (f'<text x="{x:.2f}" y="{y:.2f}" font-size="{size}" text-anchor="{anchor}" '
            f'font-weight="{weight}" fill="{fill}">{s}</text>')


def render_svg(medians):
    W, H, left, right, top, bottom = 1000, 640, 100, 700, 120, 500
    X = lambda t: left + (right - left) * t / la.STEPS
    Y = lambda p: bottom - (bottom - top) * p / 100
    desc = ("Median A share of body mass across five starts at each of 301 saved steps "
            "from 0 to 300,000, for local readings, map average and no signal.")
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" '
           f'viewBox="0 0 {W} {H}" role="img" aria-labelledby="t d" '
           'font-family="Helvetica, Arial, sans-serif">',
           '<title id="t">OSCILLIS: A share of body mass by food signal</title>',
           f'<desc id="d">{desc}</desc>',
           f'<rect width="{W}" height="{H}" fill="#ffffff"/>',
           _text(40, 46, "OSCILLIS: A's share of body mass by food signal", 26, weight="bold"),
           _text(40, 78, "Median across five starts at each saved step (every 1,000 steps)",
                 18, fill="#444444")]
    for p in (0, 25, 50, 75, 100):
        colour, width, dash = ("#555555", 2, ' stroke-dasharray="6 4"') if p == 50 else (
            "#e0e0e0", 1, "")
        out.append(f'<line data-tick="{p}" y1="{Y(p):.2f}" y2="{Y(p):.2f}" x1="{left}" '
                   f'x2="{right}" stroke="{colour}" stroke-width="{width}"{dash}/>')
        out.append(_text(left - 12, Y(p) + 6, f"{p}%", 17, "end",
                         "bold" if p == 50 else "normal", "#333333"))
    for t in range(0, la.STEPS + 1, 50000):
        out.append(f'<line x1="{X(t):.2f}" x2="{X(t):.2f}" y1="{bottom}" y2="{bottom + 6}" '
                   'stroke="#222222" stroke-width="1.5"/>')
        out.append(_text(X(t), bottom + 28, f"{t // 1000}k" if t else "0", 17, "middle",
                         fill="#333333"))
    out.append(f'<path d="M{left} {top}V{bottom}H{right}" fill="none" stroke="#222222" '
               'stroke-width="1.5"/>')
    out.append(_text((left + right) / 2, bottom + 62, "simulation step", 19, "middle"))
    out.append(f'<text transform="translate(28 {(top + bottom) / 2:.2f}) rotate(-90)" '
               'font-size="19" text-anchor="middle" fill="#222222">A\'s share of body mass</text>')
    for arm in ("local", "mean", "blind"):
        colour, dash = STYLE[arm]
        pts = " ".join(f"{X(t):.2f},{Y(v):.2f}" for t, v in zip(la.TIMES, medians[arm]))
        extra = f' stroke-dasharray="{dash}"' if dash else ""
        out.append(f'<polyline points="{pts}" data-condition="{arm}" fill="none" '
                   f'stroke="{colour}" stroke-width="3.5" stroke-linejoin="round" '
                   f'stroke-linecap="round"{extra}/>')
    lx, ly = 740, top + 10
    out.append(_text(lx, ly, "Food signal", 19, weight="bold"))
    for k, arm in enumerate(("local", "mean", "blind")):
        colour, dash = STYLE[arm]
        y = ly + 36 * (k + 1)
        extra = f' stroke-dasharray="{dash}"' if dash else ""
        out.append(f'<line x1="{lx}" x2="{lx + 52}" y1="{y - 6}" y2="{y - 6}" '
                   f'stroke="{colour}" stroke-width="3.5" stroke-linecap="round"{extra}/>')
        out.append(_text(lx + 64, y, NAMES[arm], 18))
    y = ly + 36 * 4
    out.append(f'<line x1="{lx}" x2="{lx + 52}" y1="{y - 6}" y2="{y - 6}" stroke="#555555" '
               'stroke-width="2" stroke-dasharray="6 4"/>')
    out.append(_text(lx + 64, y, "50%: equal share", 18))
    for k, line in enumerate(("Lines join saved checkpoints.",
                              "Winners are scored on the mean",
                              "of steps 271,000 to 300,000,",
                              "which is not drawn here.")):
        out.append(_text(lx, ly + 36 * 5 + 22 * k, line, 15, fill="#444444"))
    out.append(_text(40, H - 22, "Exploratory diagnostic, not part of the registered score.",
                     15, fill="#555555"))
    return "\n".join(out + ["</svg>", ""])


def main(argv):
    if len(argv) not in (2, 4) or (len(argv) == 4 and argv[2] != "--svg"):
        print("usage: python -B -m locality.timeline LOCAL_RECORDS DENSITY_RECORDS "
              "[--svg FILE]", file=sys.stderr)
        return 2
    try:
        with np.errstate(over="raise", divide="raise", invalid="raise"):
            result, medians = summarize(argv[0], argv[1])
    except (OSError, ValueError, KeyError, TypeError, ArithmeticError) as exc:
        print(json.dumps({"error": str(exc)}))
        return 1
    if len(argv) == 4:
        Path(argv[3]).write_text(render_svg(medians), encoding="utf-8")
    print(json.dumps(result, allow_nan=False))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
