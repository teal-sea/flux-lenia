"""Draws receipt/readout.json as one self-contained HTML page with two SVG charts. Decides nothing.

    python3 -IB chart.py readout.json World-102-conflict.html
"""
import json
import sys

r = json.load(open(sys.argv[1]))
T, FT = r["times"], r["food_times"]
W, H, L, R_, TOP, BOT = 560, 300, 46, 26, 14, 36


def axes(xmax, ymax, xticks, yticks, xlabel, ylabel, band=None):
    sx = lambda x: L + (W - L - R_) * x / xmax
    sy = lambda y: TOP + (H - TOP - BOT) * (1 - y / ymax)
    out = []
    if band:
        out.append(f'<rect x="{sx(band[0]):.1f}" y="{TOP}" width="{sx(band[1]) - sx(band[0]):.1f}" '
                   f'height="{H - TOP - BOT}" fill="currentColor" opacity="0.08"/>')
    for y in yticks:
        out.append(f'<line x1="{L}" x2="{W - R_}" y1="{sy(y):.1f}" y2="{sy(y):.1f}" stroke="currentColor" '
                   f'opacity="0.12"/><text x="{L - 6}" y="{sy(y) + 4:.1f}" text-anchor="end" class="t">{y}</text>')
    for x in xticks:
        out.append(f'<text x="{sx(x):.1f}" y="{H - BOT + 15}" text-anchor="middle" class="t">{x:,}</text>')
    out.append(f'<text x="{(L + W - R_) / 2:.1f}" y="{H - 4}" text-anchor="middle" class="t">{xlabel}</text>')
    out.append(f'<text transform="translate(11,{(TOP + H - BOT) / 2:.1f}) rotate(-90)" text-anchor="middle" '
               f'class="t">{ylabel}</text>')
    return sx, sy, out


def line(sx, sy, xs, ys, color, dash=False, dots=False):
    pts = " ".join(f"{sx(x):.1f},{sy(y):.1f}" for x, y in zip(xs, ys))
    s = (f'<polyline points="{pts}" fill="none" stroke="{color}" stroke-width="{1.4 if dash else 2.4}"'
         + (' stroke-dasharray="5 4"' if dash else "") + "/>")
    if dots:
        s += "".join(f'<circle cx="{sx(x):.1f}" cy="{sy(y):.1f}" r="2.6" fill="{color}"/>' for x, y in zip(xs, ys))
    return s


C = {"fixed": "#1f9d6b", "frozen": "#4c82d8", "live": "#d9534f", "food": "#e0982b"}
sx, sy, a = axes(24000, 16, (0, 4000, 8000, 12000, 16000, 20000, 24000), (0, 4, 8, 12, 16),
                 "updates after the fork", "region settings still readable (of 16)", band=(22000, 24000))
for c in ("fixed", "frozen", "live"):
    k = r["kept"][c + ":native"]
    a.append(line(sx, sy, T, k["mix"], C[c]))
    a.append(line(sx, sy, T, k["shape"], C[c], dash=True))
one = f'<svg viewBox="0 0 {W} {H}" role="img">{"".join(a)}</svg>'

tg = ("food_one:target", "food_two:target", "food_both:target")
food = [sum(r["food_nearer_body"][k]["count"][i] for k in tg) for i in range(len(FT))]
body = {m: [sum(r["kept"][k][m][i] for k in tg) for i in range(len(T))] for m in ("mix", "shape")}
cut = [i for i, t in enumerate(FT) if t <= 4000]
cutb = [i for i, t in enumerate(T) if t <= 4000]
sx, sy, b = axes(4000, 32, (0, 500, 1000, 2000, 3000, 4000), (0, 8, 16, 24, 32),
                 "updates after the food swap (first 4,000)", "regions (of 32)")
b.append(line(sx, sy, [FT[i] for i in cut], [food[i] for i in cut], C["food"], dots=True))
b.append(line(sx, sy, [T[i] for i in cutb], [body["mix"][i] for i in cutb], "currentColor"))
b.append(line(sx, sy, [T[i] for i in cutb], [body["shape"][i] for i in cutb], "currentColor", dash=True))
two = f'<svg viewBox="0 0 {W} {H}" role="img">{"".join(b)}</svg>'


def key(color, text, dash=False):
    style = f"border-top:{'2px dashed' if dash else '3px solid'} {color}"
    return f'<span class="k"><i style="{style}"></i>{text}</span>'


html = f"""<!doctype html><meta charset="utf-8"><title>World 102: body against food</title>
<style>
body{{color:var(--foreground,#1c1c1c);font:13px/1.45 var(--font-sans,system-ui,sans-serif)}}
.row{{display:flex;flex-wrap:wrap;gap:18px}}
.p{{flex:1 1 380px;min-width:300px;border:1px solid var(--border,#ccc);border-radius:10px;padding:12px;background:var(--card,transparent)}}
h3{{margin:0 0 2px;font-size:14px}} .s{{color:var(--muted-foreground,#666);margin:0 0 6px}}
svg{{width:100%;height:auto;display:block}} .t{{font-size:10.5px;fill:currentColor;opacity:.75}}
.k{{display:inline-flex;align-items:center;gap:6px;margin:0 12px 2px 0;font-size:12px}} .k i{{display:inline-block;width:22px}}
.n{{color:var(--muted-foreground,#666);font-size:12px;margin-top:10px}}
</style>
<div class="row">
<div class="p"><h3>Settings last only while the body senses the fixed map</h3>
<p class="s">World 102, 8 bodies x 2 regions. Solid: hidden channel mix. Dashed: visible shape. Shaded: decision window.</p>
{one}
<div>{key(C['fixed'], 'original fixed map')}{key(C['frozen'], 'frozen picture of its own food')}{key(C['live'], 'its own live food')}</div></div>
<div class="p"><h3>Swapped food is rewritten by the body within 500 updates</h3>
<p class="s">The 32 regions that received food from the opposite setting.</p>
{two}
<div>{key(C['food'], "food pattern reads as the body's setting")}{key('currentColor', 'body keeps its setting: hidden mix')}{key('currentColor', 'body keeps its setting: visible shape', True)}</div></div>
</div>
<p class="n">Descriptive readout of one world chosen after inspection. The frozen late-window verdict is "live reference not stable": no verdict on body against food.</p>
"""
open(sys.argv[2], "x").write(html)
