"""Check the numbers in README.md, REPORT.md and visuals/passage.svg against the saved results.

    python3 -IB study/theseus/verification/check_report.py
    python3 -IB study/theseus/verification/check_report.py --write-figure

Standard library only. Reads committed JSON, never the raw arrays, and advances no simulation.
Every paragraph or table that states a result is rebuilt here and must appear exactly once. Two
paragraphs of protocol wording and run history are held as fixed text. Any other digit, outside
code blocks and link targets, fails the check.
"""
import json
import math
import re
import sys
from pathlib import Path
from statistics import median

STUDY = Path(__file__).resolve().parents[1]
FIGURE = STUDY / "visuals" / "passage.svg"
SEEDS = list(range(101, 111))
NAMES = {"cw": "clockwise", "ccw": "counterclockwise"}


class Stale(Exception):
    pass


def require(ok, what):
    if not ok:
        raise Stale(what)


def load(path):
    return json.loads((STUDY / path).read_text())


def pc(x):
    """A fraction as a percentage, three significant figures."""
    return f"{100 * x:.3g}%"


def pp(x):
    return f"{100 * x:+.3g}"


def span(v, f=pc):
    return f"median {f(median(v))}, range {f(min(v))} to {f(max(v))}"


def same(a, b, gaps):
    """Every leaf of the two sets of rows: exact, floats within 1e-10."""
    require(type(a) is type(b), "primary and independent rows differ in type")
    if isinstance(a, (list, dict)):
        require(len(a) == len(b), "primary and independent rows differ in length")
        if isinstance(a, dict):
            require(a.keys() == b.keys(), "primary and independent rows differ in keys")
        for x, y in zip(*([a[k] for k in a], [b[k] for k in a]) if isinstance(a, dict) else (a, b)):
            same(x, y, gaps)
    else:
        gap = abs(a - b) if type(a) is float else float(a != b)
        require(gap <= 1e-10, f"primary {a!r} and independent {b!r} differ")
        gaps.append(gap)


def facts():
    score = load("results/score.json")
    audit = load("verification/independent-check.json")
    agree = load("verification/agreement.json")
    old = load("../loop_body_map/results/score.json")
    rows, panel = score["rows"], score["panel"]
    order = [(s, d) for s in SEEDS for d in NAMES]
    require([(r["seed"], r["direction"]) for r in rows] == order, "primary rows incomplete")
    require(audit["complete"] is True and not audit["failures"] and not score["practice"]
            and not audit["practice"], "a receipt is incomplete")
    gaps = []
    same(rows, audit["rows"], gaps)
    probes = sum(len(d["probes"]) for d in audit["diagnostics"])
    require((len(gaps), max(gaps), len(rows), len(audit["diagnostics"]), probes) ==
            (agree["leaves"], agree["largest_gap"], agree["rows"], agree["arms"], agree["probes"]),
            "agreement.json is stale")

    worlds = {w["seed"]: w for w in score["worlds"]}
    for r in rows:
        excess = [c - max(b, o, s) for c, b, o, s in
                  zip(r["carry"], r["background"], r["opposite"], r["stationary"])]
        require(excess == r["excess"] and r["large"] == (excess[3] > 0.01), "excess is stale")
        require(all(x >= 0 for k in ("background", "opposite", "stationary") for x in r[k]),
                "negative comparison")
        require(all(b <= a + 1e-8 for a, b in zip(r["carry"], r["carry"][1:])), "count rose")
        shape = worlds[r["seed"]]["shape"][r["direction"]]
        require(shape["hits"] == r["hits"] and shape["tour"] == r["tour"], "shape flags differ")
    minima = {s: min(r["excess"][3] for r in rows if r["seed"] == s) for s in SEEDS}
    above = sum(v > 0.01 for v in minima.values())
    require(above == 0 == panel["worlds_above"] and panel["prediction"] == "supported"
            and {int(k): v for k, v in panel["world_minima"].items()} == minima, "panel is stale")
    require(all(r["hits"][3] and r["hits"][4] and r["anchor"] for r in rows), "a shape did not return")
    worst3 = max(r["carry"][2] for r in rows)
    require(worst3 < 0.01, "the stop 3 bound no longer holds")

    # Old tours: three corners and the held return at 80,000. Old runs have no 64,000 check.
    prior = {w["seed"]: w for w in old["worlds"]}
    decisions = differ = old_tours = old_both = 0
    for s in SEEDS:
        pairs = [(prior[s]["c1_pass"], worlds[s]["anchor"]["pass"])]
        for d in NAMES:
            loop, new = prior[s]["loops"][d], worlds[s]["shape"][d]
            pairs += [(loop["waypoints"][k]["hit"], new["hits"][i])
                      for k, i in (("w1", 0), ("w2", 1), ("w3", 2), ("end", 4))]
            pairs.append((loop["completes_loop"], new["tour"]))
            old_tours += loop["completes_loop"]
        old_both += prior[s]["both_complete_loop"]
        decisions += len(pairs)
        differ += sum(a != b for a, b in pairs)
    return dict(score=score, rows=rows, panel=panel, worlds=worlds, minima=minima, agree=agree,
                worst3=worst3, decisions=decisions, differ=differ, old_tours=old_tours,
                old_both=old_both)


def blocks(F):
    rows, worlds, minima = F["rows"], F["worlds"], F["minima"]
    by = {(r["seed"], r["direction"]): r for r in rows}
    done = [r for r in rows if r["tour"]]
    tours = len(done)
    both = sum(by[s, "cw"]["tour"] and by[s, "ccw"]["tour"] for s in SEEDS)
    back64 = sum(r["hits"][3] for r in rows)
    back80 = sum(r["hits"][4] for r in rows)
    unheld = sum(worlds[s]["shape"][d]["unheld_tour"] for s, d in by)
    way = sum(sum(r["hits"][i] for i in (0, 1, 2, 4)) for r in rows)
    large = sum(v > 0.01 for v in minima.values())
    lo, mid, hi = min(minima.values()), median(minima.values()), max(minima.values())
    r = by[102, "cw"]
    body = worlds[102]["arms"]["cw"]["marked_body_fraction"][3]
    head = (f"**The shape came back in {back64} of {len(rows)} driven runs at update 64,000 and in "
            f"{back80} of {len(rows)} at update 80,000. A marked patch mostly did not make every stop.** "
            f"{tours} of {len(rows)} runs completed the shape tour, and {both} of {len(SEEDS)} worlds "
            f"completed it both ways. {large} of {len(SEEDS)} worlds showed a large passage advantage "
            f"both ways, so the prediction is **supported**.")
    example = (f"World 102, clockwise, at update 64,000: {100 * r['single'][3]:.2f}% of the original "
               f"marked mass was in the right place. Only {100 * r['carry'][3]:.3f}% had been in the "
               f"right place at all four stops. {100 * body:.2f}% was still somewhere in the body.")
    controls = ("| World 102, clockwise, four stops | Share that passed |\n|---|---:|\n"
                f"| Marked patch, the commanded order | {pc(r['carry'][3])} |\n"
                f"| All other starting matter, same run | {pc(r['background'][3])} |\n"
                f"| Marked patch, the wrong order, same run | {pc(r['opposite'][3])} |\n"
                f"| Marked patch, the map never moved | {pc(r['stationary'][3])} |")
    rule = (f"The lesser of a world's two advantages had {span(list(minima.values()), pp)} "
            f"percentage points. The bar was more than 1. The {len(SEEDS)} worlds are the units. The "
            f"two directions share a start, so {len(rows)} runs are not {len(rows)} independent trials.")
    small = [str(s) for s in SEEDS if minima[s] > 1e-6]
    neg = [str(s) for s in SEEDS if minima[s] < -1e-6]
    tiny = [str(s) for s in SEEDS if abs(minima[s]) <= 1e-6]
    signs = (f"The rule resolves only whether an advantage exceeds 1 percentage point. It does not say "
             f"the advantage is zero. Taking the lesser direction, worlds {', '.join(small)} keep a "
             f"positive difference above 0.0001 percentage points, the largest {pp(hi)} points. In world "
             f"{', '.join(neg)} it is negative at that size: a comparison passed more than the commanded "
             f"patch. In worlds {', '.join(tiny)} it is smaller still. The table keeps their signs, but "
             f"the study's numerical gates are of order 1e-8 as fractions, so do not read a sign that "
             f"small as a preference.")
    bound = (f"**The verdict was already fixed by the third stop.** No driven run had even 1% of its "
             f"patch left in its ordered counter then. The largest was {100 * F['worst3']:.5f}%. In the "
             f"model, an ordered count cannot rise and the comparisons cannot be negative, so the "
             f"final advantage cannot exceed that count. It could not clear 1 percentage point.")
    carry = [x["carry"][3] for x in rows]
    dist = ["| At update 64,000, share of the patch | In the right place now | Made all four stops |",
            "|---|---|---|"]
    for label, group in ((f"All {len(rows)} driven runs", rows),
                         (f"The {tours} completed shape tours (chosen after scoring)", done)):
        dist.append(f"| {label} | {span([x['single'][3] for x in group])} | "
                    f"{span([x['carry'][3] for x in group])} |")
    dist = "\n".join(dist)
    pooled = (f"Counting all starting matter together, the share making all four visits had "
              f"{span([x['pooled'][3] for x in rows])}.")
    prefix = ["| After | Made every stop so far, 20 driven runs |", "|---|---|"]
    for k, label in enumerate(("Stop 1, update 16,000", "Stop 2, update 32,000",
                               "Stop 3, update 48,000", "Stop 4, update 64,000 (primary)",
                               "Held fifth inspection, update 80,000")):
        prefix.append(f"| {label} | {span([x['carry'][k] for x in rows])} |")
    prefix = "\n".join(prefix)
    first = [c["first_prefix_not_above_0.01"] for c in F["score"]["contrasts"]]
    hold = [x["carry"][4] / x["carry"][3] for x in rows]
    after = [x["excess"][4] for x in rows]
    early = (f"At stop 1 the advantage was still above 1 point in {20 - first.count(1)} of 20 runs. It was already at or below 1 point at stop 1 in {first.count(1)} runs, first "
             f"fell there at stop 2 in {first.count(2)}, and at stop 3 in {first.count(3)}. The hold kept "
             f"a {span(hold)} of each run's stop 4 count. After it, the largest advantage in any run was "
             f"{pp(max(after))} points.")
    arms = [worlds[s]["arms"][d] for s, d in by]
    mix = ["| Unfiltered patch, 20 driven runs | Update 16,000 | Update 80,000 |", "|---|---|---|"]
    for label, key in (("Still in the body", "marked_body_fraction"), ("In food", "marked_food_fraction")):
        mix.append(f"| {label} | {span([a[key][0] for a in arms])} | {span([a[key][4] for a in arms])} |")
    mix.append(f"| Source separation (total variation, 0 to 1) | "
               + " | ".join(f"median {median(x['tv'][k] for x in rows):.3f}, range "
                            f"{min(x['tv'][k] for x in rows):.3f} to {max(x['tv'][k] for x in rows):.3f}"
                            for k in (0, 4)) + " |")
    mix = "\n".join(mix)
    table = ["| World | Way | Shape tour | Here at stop 4 | All four: patch | rest | wrong order | "
             "map unmoved | Advantage, points | After hold, points |",
             "|---|---|---|---:|---:|---:|---:|---:|---:|---:|"]
    for x in rows:
        table.append(f"| {x['seed']} | {x['direction']} | {'yes' if x['tour'] else 'no'} | "
                     f"{pc(x['single'][3])} | {pc(x['carry'][3])} | {pc(x['background'][3])} | "
                     f"{pc(x['opposite'][3])} | {pc(x['stationary'][3])} | {pp(x['excess'][3])} | "
                     f"{pp(x['excess'][4])} |")
    table = "\n".join(table)
    old = (f"The new runs reproduce the earlier study's decisions. {F['decisions']} anchor, waypoint and "
           f"tour decisions were compared and {F['differ']} differ. That is {way} of 80 waypoints, "
           f"{tours} of 20 tours and {both} of 10 worlds here, against {F['old_tours']} of 20 tours and "
           f"{F['old_both']} of 10 worlds before. The earlier study needed 8 worlds and still misses. "
           f"The return at update 64,000 has no earlier counterpart and is left out of this comparison. "
           f"Counting it instead of the held return gives {unheld} of 20 unheld tours.")
    a = F["agree"]
    check = (f"A second program recounted all {a['rows']} rows from {a['arms']} saved runs. The "
             f"{a['leaves']:,} compared entries agree, with a largest numerical gap of "
             f"{a['largest_gap']:.3g}. It also replayed {a['probes']} single updates, five per run.")
    order = ("World 102 was picked for the viewer before any dye was read, from the old geometry: it "
             "is one of only two worlds, with 107, where every ring had room for half the patch both "
             "ways.")
    return {"README.md": [head, example, controls, rule, bound, order],
            "REPORT.md": [head, example, controls, order, rule, signs, bound, table, dist, pooled,
                          prefix, early, mix, old, check]}


# Protocol wording and run history. Held fixed here; the saved results cannot prove them.
FIXED = (
    """A counter keeps only what is inside the ring at each inspection and discards the rest from that count. The primary advantage is the marked share that made all four stops, minus the largest of three comparisons: the rest of the dish in the same run, the wrong stop order in the same run, and the matched run whose map never moved. The [rules](PROTOCOL.md) call it large only if it is strictly more than 1 percentage point of the patch, a descriptive yardstick. Six or more worlds at or below that bar, using the weaker direction of each, supports the prediction that most would not show a large advantage both ways.""",
    """The rules were committed first, then the program and checks were frozen, then the raw runs were saved without scores, then they were scored. That is local history, not a public timestamp. Before any study step on those machines, four were refused by a timing test under load and three were rejected for their processor before upload. No scientific run was repeated. All matched runs used AMD processors of family 26, model 2.""",
)


def figure(F):
    """Two marks per driven run on one labelled logarithmic percentage axis."""
    W, left, right, top, step = 980, 130, 780, 118, 25
    low, high = -17, 2  # powers of ten of a percentage

    def x(fraction):
        e = math.log10(100 * fraction)
        require(low <= e <= high, "a value falls outside the figure axis")
        return left + (e - low) / (high - low) * (right - left)

    bottom = top + step * 20
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{bottom + 62}" '
           f'viewBox="0 0 {W} {bottom + 62}" font-family="sans-serif" font-size="12" fill="#111">',
           f'<rect width="{W}" height="{bottom + 62}" fill="#fff"/>',
           '<text x="16" y="26" font-size="18" font-weight="bold">In the right place now is not the same '
           'as having made every stop</text>',
           '<text x="16" y="48">Share of the original marked patch at update 64,000. Logarithmic scale: '
           'equal distances mean equal ratios, not equal amounts.</text>',
           '<circle cx="22" cy="70" r="5" fill="#fff" stroke="#0067a5" stroke-width="2"/>'
           '<text x="34" y="74">in the ring at stop 4</text>',
           '<circle cx="190" cy="70" r="5" fill="#b34700"/><text x="202" y="74">in the ring at all four '
           'stops</text>',
           f'<text x="{right + 18}" y="{top - 10}" fill="#0067a5">now</text>',
           f'<text x="{right + 110}" y="{top - 10}" fill="#b34700">all four</text>']
    for e, label in ((-16, "1e-16%"), (-12, "1e-12%"), (-8, "1e-8%"), (-4, "0.0001%"), (-2, "0.01%"),
                     (0, "1%"), (2, "100%")):
        gx = x(10 ** (e - 2))
        dash = ' stroke-dasharray="4 3" stroke="#555"' if e == 0 else ' stroke="#ddd"'
        out.append(f'<line x1="{gx:.1f}" y1="{top}" x2="{gx:.1f}" y2="{bottom}"{dash}/>')
        out.append(f'<text x="{gx:.1f}" y="{bottom + 18}" text-anchor="middle">{label}</text>')
    for i, r in enumerate(F["rows"]):
        y = top + step * i + step / 2
        now, joint = r["single"][3], r["carry"][3]
        if i % 2 == 0:
            out.append(f'<line x1="16" y1="{top + step * i}" x2="{W - 16}" y2="{top + step * i}" '
                       'stroke="#999"/>')
            out.append(f'<text x="16" y="{y + 4:.1f}">{r["seed"]}</text>')
        out.append(f'<text x="52" y="{y + 4:.1f}">{r["direction"]}</text>')
        out.append(f'<line x1="{x(joint):.1f}" y1="{y}" x2="{x(now):.1f}" y2="{y}" stroke="#888"/>')
        out.append(f'<circle cx="{x(now):.1f}" cy="{y}" r="5" fill="#fff" stroke="#0067a5" '
                   'stroke-width="2"/>')
        out.append(f'<circle cx="{x(joint):.1f}" cy="{y}" r="3.5" fill="#b34700"/>')
        out.append(f'<text x="{right + 18}" y="{y + 4:.1f}" fill="#0067a5">{pc(now)}</text>')
        out.append(f'<text x="{right + 110}" y="{y + 4:.1f}" fill="#b34700">{pc(joint)}</text>')
    out.append(f'<text x="16" y="{bottom + 45}">cw clockwise, ccw counterclockwise. Two directions per '
               'world, from one shared start. The dashed line marks 1% of the patch.</text>')
    return "\n".join(out) + "\n</svg>\n"


def check_text(name, wanted):
    text = (STUDY / name).read_text()
    for block in wanted:
        require(text.count(block) == 1, f"{name}: stale or missing text:\n{block}")
        text = text.replace(block, "")
    text = re.sub(r"```.*?```", "", text, flags=re.S)
    text = re.sub(r"\]\([^)]*\)", "]", text)
    text = re.sub(r"Python 3\.14\.10|NumPy 2\.5\.5|Python 3\b|SHA256SUMS", "", text)
    stray = [line for line in text.splitlines() if re.search(r"\d", line)]
    require(not stray, f"{name}: unchecked number: {stray[:3]}")
    require(not re.search("[\u2013\u2014]", (STUDY / name).read_text()), f"{name}: dash")
    for target in re.findall(r"\]\(([^)#]+)", (STUDY / name).read_text()):
        # the viewer page is built separately
        require(target == "viewer/index.html" or (STUDY / target).exists(), f"{name}: dead link {target}")


def main(argv):
    try:
        F = facts()
        if argv == ["--write-figure"]:
            FIGURE.write_text(figure(F))
            return 0
        require(not argv, "unknown argument")
        require(FIGURE.read_text() == figure(F), "visuals/passage.svg is stale")
        wanted = blocks(F)
        for name, listed in wanted.items():
            check_text(name, listed + (list(FIXED) if name == "REPORT.md" else []))
    except (Stale, OSError, KeyError) as error:
        print(f"FAIL: {error}", file=sys.stderr)
        return 1
    print(f"ok: {sum(map(len, wanted.values()))} numeric blocks, the figure and both sets of "
          f"{len(F['rows'])} rows agree; {F['decisions']} earlier decisions compared, "
          f"{F['differ']} differ")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
