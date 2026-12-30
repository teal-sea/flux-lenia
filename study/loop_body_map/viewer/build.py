"""Build the offline evidence viewer for the square loop study.

    python -B study/loop_body_map/viewer/build.py --out study/loop_body_map/viewer/index.html

Reads ../results/score.json and ../results/runs/{101..110}/{cw,ccw,home}.npz and writes one HTML file
with no external requests. Every checkpoint number is checked against the frozen score while building.
Needs NumPy and Pillow.
"""
from __future__ import annotations

import argparse
import base64
import io
import json
from pathlib import Path

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
RESULTS = HERE.parent / "results"
SEEDS = range(101, 111)
COPIES = ("cw", "ccw", "home")
CORNERS = ("H", "N", "NE", "E")
TAGS = (("w1", 16000), ("w2", 32000), ("w3", 48000), ("end", 80000))
TARGETS = {"cw": ("N", "NE", "E", "H"), "ccw": ("E", "NE", "N", "H")}
TOP = 1.2  # density drawn with the brightest color, the same for every world, as in figures.py
FRAME_T = np.arange(0, 80001, 4000)
TRACE_T = np.arange(0, 80001, 100)


def need(ok, what):
    if not ok:
        raise SystemExit(f"build stopped: {what}")


def conditions(target: str, m: dict, stay: float) -> list:
    """[measured, required] for each written condition, in the order of PROTOCOL.md."""
    others = max(v for k, v in m.items() if k != target)
    if target == "H":
        return [[m["H"] - others, 0.20], [m["H"], 0.50 * stay]]
    return [[m[target] - m["H"], 0.20], [m[target] - others, 0.10], [m[target], 0.50 * stay]]


def sheet(frames: list) -> str:
    """21 columns (samples) by 3 rows (cw, ccw, home) of 128 by 128 cells, 8 bit, linear 0 to TOP."""
    a = np.stack(frames).astype(np.float64)
    need(np.isfinite(a).all() and a.min() >= 0, "a frame is negative or not finite")
    q = np.rint(np.minimum(a, TOP) / TOP * 255).astype(np.uint8)
    buf = io.BytesIO()
    Image.fromarray(q.transpose(0, 2, 1, 3).reshape(3 * 128, 21 * 128)).save(
        buf, "PNG", optimize=True, compress_level=9)
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode("ascii")


def world(judged: dict) -> tuple:
    seed, runs = judged["seed"], {}
    for c in COPIES:
        with np.load(RESULTS / "runs" / str(seed) / f"{c}.npz") as z:
            runs[c] = {k: z[k] for k in ("frames", "frame_t", "t", "corr_sched",
                                         *(f"corr_{k}" for k in CORNERS))}
        need(runs[c]["frames"].shape == (21, 128, 128), f"{seed} {c}: frame shape")
        need(np.array_equal(runs[c]["frame_t"], FRAME_T), f"{seed} {c}: frame times")
        need(np.array_equal(runs[c]["t"], TRACE_T), f"{seed} {c}: sample times")
        need(np.array_equal(runs[c]["frames"][0], runs["cw"]["frames"][0]), f"{seed} {c}: start differs")

    out = {"seed": seed, "group": judged["group"], "both": judged["both_complete_loop"], "runs": {}}
    for c in COPIES:
        r = runs[c]
        entry = {"corners": [[float(r[f"corr_{k}"][t // 100]) for k in CORNERS] for t in FRAME_T],
                 "trace": [round(float(v) * 10000) for v in r["corr_sched"]]}
        if c != "home":
            entry["done"] = judged["loops"][c]["completes_loop"]
            entry["points"] = []
            for (tag, t), target in zip(TAGS, TARGETS[c]):
                w = judged["loops"][c]["waypoints"][tag]
                m = {k: float(r[f"corr_{k}"][t // 100]) for k in CORNERS}
                stay = float(runs["home"]["corr_H"][t // 100])
                need(w["step"] == t and w["target"] == target, f"{seed} {c} {tag}: step or target")
                for got, want in ((m[target], w["target_match"]), (m["H"], w["home_match"]),
                                  (max(v for k, v in m.items() if k != target), w["other_max"])):
                    need(abs(got - want) < 1e-9, f"{seed} {c} {tag}: stored match differs from the score")
                m[target], m["H"] = w["target_match"], w["home_match"]
                rules = conditions(target, m, stay)
                need(all(a >= b for a, b in rules) == w["hit"], f"{seed} {c} {tag}: rule differs from the score")
                entry["points"].append({"hit": w["hit"], "target": target, "stay": stay,
                                        "rules": rules})
            need(all(p["hit"] for p in entry["points"]) == entry["done"], f"{seed} {c}: loop verdict")
        out["runs"][c] = entry
    return out, sheet([runs[c]["frames"] for c in COPIES])


def build() -> str:
    score = json.loads((RESULTS / "score.json").read_text())
    need(score["complete"] and not score["practice"] and not score["invalid_seeds"], "score is not complete")
    need([w["seed"] for w in score["worlds"]] == list(SEEDS), "unexpected worlds")
    worlds, sheets = zip(*(world(w) for w in score["worlds"]))
    points = [p for w in worlds for c in ("cw", "ccw") for p in w["runs"][c]["points"]]
    returns = [w["runs"][c]["points"][3] for w in worlds for c in ("cw", "ccw")]
    # The page states these totals in words, so they are pinned to the score here.
    need((len(points), sum(p["hit"] for p in points)) == (80, 73), "checkpoint totals")
    need(sum(p["hit"] for p in returns) == 20, "return totals")
    need(score["loop_totals"]["completes_loop"] == 15, "loop totals")
    p = score["primary"]
    need((p["count"], p["by_group"], p["needed"], p["verdict"]) ==
         (7, {"batch_a": 2, "batch_b": 5}, {"per_group": 3, "total": 8}, "fail"), "primary verdict")
    data = json.dumps({"top": TOP, "worlds": worlds}, separators=(",", ":"), allow_nan=False)
    html = PAGE.replace("/*DATA*/", data).replace("/*SHEETS*/", json.dumps(sheets, separators=(",", ":")))
    need("\u2013" not in html and "\u2014" not in html, "dash characters")
    return html


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", type=Path, default=HERE / "index.html")
    out = ap.parse_args().out
    html = build()
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(html, encoding="utf-8", newline="\n")
    print(f"{out.name}: {len(html.encode('utf-8')) / 1e6:.2f} MB, 80 checkpoints checked against the score")


PAGE = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="color-scheme" content="dark">
<title>Does the body follow the map? Ten recorded worlds</title>
<link rel="icon" href="data:,">
<style>
:root{
  --bg:#0b0a09; --line:#2b2621; --line2:#4a4238; --ink:#f3ede3; --soft:#b8ae9f; --quiet:#968c7e;
  --amber:#eda343; --cyan:#62e2ee;
  --sans:"Avenir Next","Helvetica Neue","Segoe UI Variable Text","Segoe UI",Roboto,"Liberation Sans",Arial,sans-serif;
  --mono:"SF Mono","Cascadia Mono","Roboto Mono",Menlo,Consolas,"Liberation Mono","DejaVu Sans Mono",monospace;
  --thumb:22px;
}
*{box-sizing:border-box}
html{background:var(--bg);-webkit-text-size-adjust:100%}
body{margin:0;color:var(--ink);font:400 15px/1.45 var(--sans);font-kerning:normal}
h1,h2,h3,p,figure,table,fieldset{margin:0;padding:0;border:0}
b,strong{font-weight:600}
.n{font-family:var(--mono);font-variant-numeric:tabular-nums;font-size:.93em;letter-spacing:-.01em;line-height:1}
.cy{color:var(--cyan)} .am{color:var(--amber)}
button,select{font:inherit;color:inherit}
button{background:none;border:0;padding:0;cursor:pointer;touch-action:manipulation}
:focus-visible{outline:2px solid var(--ink);outline-offset:3px}
.wrap{max-width:1500px;margin:0 auto;padding:30px 34px 48px}

header{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1.12fr);gap:12px 48px;align-items:end;padding-bottom:24px}
h1{font-size:clamp(30px,3.5vw,50px);line-height:1.02;letter-spacing:-.033em;font-weight:600;text-wrap:balance}
header p{color:var(--soft);font-size:16px;line-height:1.48;max-width:66ch;text-wrap:pretty}
header p b{font-weight:600}

.main{display:grid;grid-template-columns:minmax(0,1fr) 316px;gap:0 40px;border-top:1px solid var(--line2)}
.stage{padding-top:16px;min-width:0}
.bar{display:flex;align-items:center;gap:8px 18px;flex-wrap:wrap}
.pick{display:flex;align-items:center;gap:8px}
.pick label{color:var(--soft)}
select{appearance:none;background:transparent;border:0;border-bottom:1px solid var(--line2);height:44px;padding:0 20px 0 4px;font-family:var(--mono);font-size:20px;border-radius:0;cursor:pointer;
  background-image:linear-gradient(45deg,transparent 50%,var(--soft) 50%),linear-gradient(-45deg,transparent 50%,var(--soft) 50%);background-size:5px 5px;background-position:calc(100% - 7px) 20px,calc(100% - 2px) 20px;background-repeat:no-repeat}
select option{background:#171411}
.steptext{color:var(--soft)} .steptext .n{color:var(--ink);font-size:20px;margin-left:6px;display:inline-block;min-width:6ch}
.toggle{margin-left:auto;display:flex;align-items:center;gap:9px;min-height:44px;color:var(--soft);cursor:pointer}
.toggle input{width:17px;height:17px;margin:0;accent-color:var(--cyan)}
.reading{font-size:20px;line-height:1.34;letter-spacing:-.012em;margin:6px 0 16px;max-width:100ch;text-wrap:pretty}

.cols{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:0 22px}
figure h2{font-size:16px;font-weight:600;letter-spacing:-.005em}
.cap{display:flex;justify-content:space-between;align-items:baseline;gap:8px;margin-bottom:8px;white-space:nowrap}
.verdict{font-size:14px;color:var(--soft)} .verdict.miss{color:var(--ink);font-weight:600}
.verdict svg{width:10px;height:10px;margin-right:6px}
canvas{display:block;width:100%;height:auto;aspect-ratio:1;background:#0b0a09;outline:1px solid var(--line)}
.under{display:grid;grid-template-columns:minmax(0,1fr) 112px;gap:0 10px;margin-top:10px}
.pair{display:grid;grid-template-columns:auto 1fr;gap:3px 8px;font-size:14px;line-height:1.35;align-content:start}
.pair span:nth-child(odd){color:var(--soft)}
.square{width:112px;height:104px;overflow:visible}
.square text{font:12px var(--mono);fill:var(--soft)} .square text.t{fill:var(--cyan)}

.transport{position:sticky;bottom:0;z-index:3;background:var(--bg);display:grid;grid-template-columns:auto minmax(0,1fr);gap:0 22px;align-items:start;margin-top:14px;padding:10px 0 8px;border-top:1px solid var(--line)}
.keys{display:flex;gap:4px;align-items:center}
.play{height:44px;min-width:132px;padding:0 16px;background:var(--ink);color:#12100d;font-weight:600;border-radius:3px}
.play:hover{background:#fff}
.nudge{width:44px;height:44px;border-radius:3px} .nudge:hover{background:#1c1814}
.nudge svg{width:14px;height:14px;display:block;margin:auto}
.track{position:relative;min-width:0}
input[type=range]{appearance:none;-webkit-appearance:none;width:100%;height:44px;margin:0;background:none;cursor:pointer;display:block;position:relative;z-index:1;touch-action:pan-y}
input[type=range]::-webkit-slider-runnable-track{height:2px;background:linear-gradient(90deg,var(--ink) var(--p),var(--line2) var(--p))}
input[type=range]::-moz-range-track{height:2px;background:linear-gradient(90deg,var(--ink) var(--p),var(--line2) var(--p))}
input[type=range]::-webkit-slider-thumb{-webkit-appearance:none;width:var(--thumb);height:var(--thumb);margin-top:-10px;border-radius:50%;background:var(--ink);border:6px solid var(--bg);box-shadow:0 0 0 2px var(--ink)}
input[type=range]::-moz-range-thumb{width:10px;height:10px;border-radius:50%;background:var(--ink);border:6px solid var(--bg);box-shadow:0 0 0 2px var(--ink)}
.stops{position:relative;height:44px;margin:-8px calc(var(--thumb)/2) 0}
.stop{position:absolute;top:0;transform:translateX(-50%);min-height:44px;min-width:44px;padding:0 6px;font-size:13px;line-height:1.3;color:var(--soft);white-space:nowrap;text-align:center}
.stop:last-child{transform:translateX(calc(-100% + var(--thumb)/2));text-align:right;padding-right:0}
.stop::before{content:"";position:absolute;left:50%;top:-20px;width:1px;height:16px;background:var(--soft)}
.stop:last-child::before{left:auto;right:calc(var(--thumb)/2)}
.stop i{font-style:normal} .stop .n{display:block} .stop:hover,.stop[aria-pressed=true]{color:var(--ink)}
.stop[aria-pressed=true]{font-weight:600}
.hold{position:absolute;left:calc(var(--thumb)/2 + .8*(100% - var(--thumb)));right:calc(var(--thumb)/2);top:4px;font-size:12px;line-height:1;color:var(--quiet);text-align:center;white-space:nowrap;pointer-events:none}

.tests{padding-top:20px;min-height:262px}
.tests h2{font-size:16px;font-weight:600;margin-bottom:12px}
.tests .cols{align-items:start;min-height:202px}
.tests h3{font-size:14px;font-weight:600;margin-bottom:8px}
.rule{display:grid;grid-template-columns:minmax(0,1fr) auto;gap:1px 10px;padding-bottom:13px;font-size:14px;line-height:1.35}
.rule .q{color:var(--soft)} .rule .v{text-align:right;white-space:nowrap;color:var(--amber)}
.rule .need{grid-column:1/-1;display:flex;justify-content:space-between;color:var(--quiet);font-size:13px}
.rule.bad .q,.rule.bad .need b{color:var(--ink)} .rule .need b{font-weight:400}.rule.bad .need b{font-weight:600}
.gauge{grid-column:1/-1;position:relative;height:5px;background:#231f1a;margin:5px 0 4px}
.gauge i{position:absolute;inset:0 auto 0 0;background:var(--amber)}
.gauge u{position:absolute;top:-4px;bottom:-4px;width:2px;margin-left:-1px;background:var(--ink);box-shadow:0 0 0 1px var(--bg)}
.plain{color:var(--soft);font-size:14px;max-width:44ch;text-wrap:pretty} .plain+.plain{margin-top:8px}
.trace{width:100%;height:92px;display:block;overflow:visible;margin-top:2px}
.traces{padding-top:16px;border-top:1px solid var(--line);margin-top:6px} .traces .cols{margin-top:4px} .traces h3{display:none;font-size:14px;font-weight:600}
.traces h2{font-size:16px;font-weight:600;line-height:1.3} .traces h2 span{margin-left:6px} .traces h2 span,.tests h2 span{font-weight:400;color:var(--soft)}
.trace text{font:11px var(--mono);fill:var(--quiet)}

aside{border-left:1px solid var(--line);padding:22px 0 0 28px;min-width:0}
aside h2{font-size:22px;line-height:1.16;letter-spacing:-.02em;font-weight:600;text-wrap:balance}
aside p{color:var(--soft);font-size:14px;margin-top:9px;text-wrap:pretty} aside p b{color:var(--ink)}
table{border-collapse:collapse;width:100%;margin-top:18px;table-layout:fixed}
caption{text-align:left;font-size:14px;color:var(--soft);padding-bottom:8px} caption b{color:var(--ink)}
th{font-weight:400;font-size:12px;color:var(--quiet);padding:0}
thead th{height:20px} thead tr:first-child th{color:var(--soft);font-size:13px}
td,tbody th{height:29px;padding:0;text-align:center}
tbody th{text-align:left}
tbody th button{width:100%;height:29px;text-align:left;font:14px var(--mono);color:var(--soft)}
td button{width:100%;height:29px;display:grid;place-items:center} td button:hover{background:#221d18}
td svg{width:11px;height:11px;display:block}
tr.on{background:#1b1713} tr.on th button{color:var(--ink);font-weight:600}
td[aria-selected=true] button{box-shadow:inset 0 0 0 1.5px var(--ink)}
td.both{font-size:13px;color:var(--soft)} td.both.no{color:var(--ink);font-weight:600}
tr.sum td{height:26px;text-align:right;font-size:12.5px;color:var(--quiet);border-bottom:1px solid var(--line)}
.key{display:flex;gap:16px;font-size:13px;color:var(--soft);margin-top:10px} .key svg{width:10px;height:10px;margin-right:6px}

footer{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:18px 40px;border-top:1px solid var(--line2);margin-top:30px;padding-top:18px;color:var(--soft);font-size:14px}
footer h2{font-size:14px;font-weight:600;color:var(--ink);margin-bottom:4px}
footer p{max-width:58ch;text-wrap:pretty} footer p+p{margin-top:8px}
.scale{display:flex;align-items:center;gap:8px;margin:8px 0} .scale i{flex:1;max-width:190px;height:9px;outline:1px solid var(--line)}
kbd{font:12.5px var(--mono);color:var(--ink)}
.sr{position:absolute;width:1px;height:1px;overflow:hidden;clip-path:inset(50%)}

@media (max-width:1360px){
  .cap{flex-wrap:wrap;gap:0 8px;margin-bottom:6px} .cap .verdict{width:100%;font-size:13.5px}
}
@media (max-width:1180px){
  .main{grid-template-columns:minmax(0,1fr)}
  aside{border-left:0;border-top:1px solid var(--line2);padding:22px 0 0;margin-top:26px;display:grid;grid-template-columns:minmax(0,1fr) minmax(300px,380px);gap:0 40px}
  aside table{margin-top:0}
}
@media (max-width:900px){
  .wrap{padding:22px 20px 40px}
  header{grid-template-columns:minmax(0,1fr)}
  .cols{gap:0 14px}
  .under{grid-template-columns:minmax(0,1fr)} .square{margin:8px 0 0}
  .transport{grid-template-columns:minmax(0,1fr)}
  .keys .play{flex:1;max-width:220px}
  .tests .cols{gap:0 18px}
}
@media (max-width:640px){
  .wrap{padding:18px 16px 36px}
  header{padding-bottom:14px;gap:9px} h1{font-size:30px} header p{font-size:15px;line-height:1.42}
  .stage{padding-top:4px}
  .bar{gap:0 14px;flex-wrap:nowrap} .steptext .n,select{font-size:17px} .toggle{font-size:13.5px;gap:7px;line-height:1.2}
  .reading{font-size:16.5px;margin:4px 0 10px}
  .cols{grid-template-columns:repeat(2,minmax(0,1fr));gap:18px 12px}
  figure h2{font-size:15px}
  .pair{grid-template-columns:minmax(0,1fr);gap:0;font-size:13.5px} .pair span:nth-child(3){margin-top:3px}
  .control{grid-column:1/-1;display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:0 12px}
  .control .cap{grid-column:1/-1} .control .under{margin-top:0}
  .transport{padding:6px 0 max(4px,env(safe-area-inset-bottom));margin-top:12px;gap:0}
  .keys .play{max-width:none}
  .hold span{display:none}
  .stop{font-size:12px;padding:0 2px;min-width:0} .stop:nth-child(2)::before{height:16px}
  .tests .cols{grid-template-columns:minmax(0,1fr);gap:16px;min-height:0}
  .traces .cols{grid-template-columns:minmax(0,1fr);margin-top:10px} .traces h3{display:block}
  aside{grid-template-columns:minmax(0,1fr)} aside table{margin-top:18px}
  td,td button,tbody th button{height:44px}
  footer{grid-template-columns:minmax(0,1fr)}
}
@media (max-width:370px){.stop i{display:none}}
@media (prefers-reduced-motion:reduce){*{transition:none!important;animation:none!important;scroll-behavior:auto!important}}
</style>
</head>
<body>
<div class="wrap">
<header>
  <h1>Move the map.<br>Does the body follow?</h1>
  <p>A simulated creature normally senses its food. Here its sensor was given a frozen map of its own starting body instead, and that map was slid around a square and back. <b class="cy">Cyan is where the map was put.</b> <b class="am">Amber is where the body was recorded.</b></p>
</header>

<div class="main">
<section class="stage" aria-label="Recorded bodies">
  <div class="bar">
    <div class="pick"><label for="world">World</label><select id="world"></select></div>
    <div class="steptext">Step<span class="n" id="step"></span></div>
    <label class="toggle"><input type="checkbox" id="outline" checked>Map outline</label>
  </div>
  <p class="reading" id="reading"></p>
  <div class="cols" id="fields"></div>

  <div class="transport" role="group" aria-label="Playback">
    <div class="keys">
      <button class="play" id="play" type="button">Play from start</button>
      <button class="nudge" id="prev" type="button" aria-label="Previous sample"><svg viewBox="0 0 14 14" aria-hidden="true"><path d="M9.5 1.5 4 7l5.5 5.5" fill="none" stroke="currentColor" stroke-width="2"/></svg></button>
      <button class="nudge" id="next" type="button" aria-label="Next sample"><svg viewBox="0 0 14 14" aria-hidden="true"><path d="M4.5 1.5 10 7l-5.5 5.5" fill="none" stroke="currentColor" stroke-width="2"/></svg></button>
    </div>
    <div class="track">
      <span class="hold"><span>map back, </span>held</span>
      <input type="range" id="time" min="0" max="20" step="1" aria-label="Recorded sample, one every 4,000 steps">
      <div class="stops" id="stops"></div>
    </div>
  </div>

  <section class="traces" aria-labelledby="trh">
    <h2 id="trh">Match to the spot the map was at <span>measured every 100 steps, between the pictures too</span></h2>
    <div class="cols" id="traces"></div>
  </section>
  <section class="tests" aria-labelledby="th">
    <h2 id="th"></h2>
    <div class="cols" id="tests"></div>
  </section>
</section>

<aside aria-label="Results for all worlds">
  <div>
    <h2>The study failed its own test: 7 worlds passed, 8 were needed.</h2>
    <p>A world counted only if <b>both</b> routes passed all four checkpoints. The rule asked for 8 of 10 worlds, and 3 in each group of five.</p>
    <p>All 20 runs passed the return at step <span class="n">80,000</span>, but five of them had missed a corner on the way. A good ending is not a completed loop.</p>
  </div>
  <div>
    <table id="ledger" role="grid"><caption><b>Every checkpoint: 73 passed, 7 missed.</b> Choose any mark to see it.</caption>
      <colgroup><col style="width:42px"><col span="4"><col style="width:10px"><col span="4"><col style="width:42px"></colgroup>
      <thead><tr><th></th><th colspan="4" scope="colgroup">Clockwise</th><th colspan="5" scope="colgroup">Counterclockwise</th><th scope="col">Both</th></tr>
      <tr><th></th><th>1</th><th>2</th><th>3</th><th>R</th><th></th><th>1</th><th>2</th><th>3</th><th>R</th><th></th></tr></thead>
      <tbody></tbody></table>
    <div class="key" id="key"></div>
  </div>
</aside>
</div>

<footer>
  <div><h2>What you are looking at</h2>
    <p>Total body density on a 128 by 128 grid, saved every 4,000 steps. Playback shows those 21 saved pictures and nothing between them. Opposite edges join, so a body leaving one side enters at the other.</p>
    <div class="scale"><span class="n">0</span><i id="ramp"></i><span class="n">1.2 or more</span></div>
    <p>One density scale for every picture. The outline is the starting body at density 0.2, moved with the map.</p></div>
  <div><h2>What a match means</h2>
    <p>Rank correlation between the body now and the starting body moved to a given spot. A score of 1 means the cells have the same ordering from empty to dense. A score of 0 means the ranks are uncorrelated. We compare all four corners.</p>
    <p>A match at the return is about the pattern. It does not mean every part, or the center of mass, is back where it began.</p></div>
  <div><h2>What this cannot show</h2>
    <p>Ten worlds of one species, one square and one speed. The path was imposed. A body that goes along does not show that the creature navigates, chooses or represents itself.</p>
    <p id="keys">Keys: <kbd>Space</kbd> play, <kbd>&larr;</kbd> <kbd>&rarr;</kbd> sample, <kbd>1</kbd> to <kbd>4</kbd> checkpoint, <kbd>[</kbd> <kbd>]</kbd> world.</p></div>
</footer>
<div class="sr" aria-live="polite" id="live"></div>
</div>
<script>
"use strict";
const DATA=/*DATA*/;
const SHEETS=/*SHEETS*/;
const $=id=>document.getElementById(id), N=128, SIDE=32, LAST=20;
const COPIES=["cw","ccw","home"], NAME={cw:"Clockwise",ccw:"Counterclockwise",home:"Control"};
const STOPS=[[4,"First corner"],[8,"Far corner"],[12,"Third corner"],[20,"Return"]];
const CK=["H","N","NE","E"], OFF={H:[0,0],N:[-SIDE,0],NE:[-SIDE,SIDE],E:[0,SIDE]};
const PLACE={H:"start",N:"top left corner",NE:"far corner",E:"bottom right corner"};
const PASS='<svg viewBox="0 0 10 10" aria-hidden="true"><circle cx="5" cy="5" r="2.6" fill="#968c7e"/></svg>';
const MISS='<svg viewBox="0 0 10 10" aria-hidden="true"><path d="M1 1 9 9M9 1 1 9" stroke="#fff" stroke-width="2.2"/></svg>';
const calm=matchMedia("(prefers-reduced-motion: reduce)");
let world=2, at=8, timer=0, fresh=true, sheet=null, ticket=0;
const cache=new Map();

const num=v=>v.toLocaleString("en-US");
const f4=v=>v.toFixed(4).replace("-","\u2212");
const f2=v=>v.toFixed(2).replace("-","\u2212");
const cpAt=i=>STOPS.findIndex(s=>s[0]===i);

/* Scheduled map offset [rows down, columns right] at step s: the table in PROTOCOL.md. */
function offset(copy,s){
  if(copy==="home"||s===0||s>64000) return [0,0];
  const leg=Math.ceil(s/16000), k=Math.floor((s-(leg-1)*16000-1)/500)+1, L=SIDE;
  return (copy==="cw"?[[-k,0],[-L,k],[-L+k,L],[0,L-k]]:[[0,k],[-k,L],[-L,L-k],[-L+k,0]])[leg-1];
}

/* Density colors: one warm ramp, darkest to brightest, linear in density. */
const RAMP=[[0,11,10,9],[.12,30,18,11],[.3,82,42,14],[.5,152,83,24],[.68,220,138,48],[.84,246,190,104],[1,255,241,214]];
const LUT=new Uint32Array(256), lutBytes=new Uint8Array(LUT.buffer);
for(let v=0;v<256;v++){const x=v/255;let j=1;while(RAMP[j][0]<x)j++;const a=RAMP[j-1],b=RAMP[j],t=(x-a[0])/(b[0]-a[0]);
  for(let c=0;c<3;c++)lutBytes[v*4+c]=Math.round(a[c+1]+(b[c+1]-a[c+1])*t);lutBytes[v*4+3]=255;}
$("ramp").style.background="linear-gradient(90deg,"+RAMP.map(r=>`rgb(${r.slice(1)}) ${r[0]*100}%`)+")";

/* Contour of the starting body on the wrapping grid, by marching squares. */
function contour(px,level){
  const path=new Path2D(), V=(y,x)=>px[((y+N)%N)*N+(x+N)%N];
  for(let y=0;y<N;y++)for(let x=0;x<N;x++){
    const a=V(y,x),b=V(y,x+1),c=V(y+1,x+1),d=V(y+1,x),k=(a>=level)|(b>=level)<<1|(c>=level)<<2|(d>=level)<<3;
    if(k===0||k===15)continue;
    const r=(p,q)=>(level-p)/(q-p), X=x+.5,Y=y+.5;
    const T=[X+r(a,b),Y],R=[X+1,Y+r(b,c)],B=[X+r(d,c),Y+1],L=[X,Y+r(a,d)];
    const seg=(p,q)=>{path.moveTo(p[0],p[1]);path.lineTo(q[0],q[1]);};
    if(k===1||k===14)seg(L,T);else if(k===2||k===13)seg(T,R);else if(k===4||k===11)seg(R,B);else if(k===8||k===7)seg(B,L);
    else if(k===3||k===12)seg(L,R);else if(k===6||k===9)seg(T,B);else if(k===5){seg(L,T);seg(R,B);}else{seg(T,R);seg(B,L);}
  }
  return path;
}

function load(w){
  if(!cache.has(w))cache.set(w,new Promise((ok,no)=>{
    const im=new Image();
    im.onload=()=>{
      const c=document.createElement("canvas");c.width=21*N;c.height=3*N;
      const g=c.getContext("2d",{willReadFrequently:true});g.drawImage(im,0,0);
      const d=g.getImageData(0,0,21*N,3*N).data, frames={};
      COPIES.forEach((k,row)=>{frames[k]=Array.from({length:21},(_,col)=>{
        const px=new Uint8Array(N*N);
        for(let y=0;y<N;y++)for(let x=0;x<N;x++)px[y*N+x]=d[((row*N+y)*21*N+col*N+x)*4];
        return px;});});
      ok({frames,outline:contour(frames.cw[0],.2/DATA.top*255)});
    };
    im.onerror=()=>no(new Error("picture data did not load"));
    im.src=SHEETS[w];
  }));
  return cache.get(w);
}

/* Fixed parts of the page */
$("world").innerHTML=DATA.worlds.map((w,i)=>`<option value="${i}">${w.seed}</option>`).join("");
$("fields").innerHTML=COPIES.map(c=>`<figure class="${c==="home"?"control":""}" data-c="${c}">
  <div class="cap"><h2>${NAME[c]}</h2><span class="verdict"></span></div>
  <canvas role="img"></canvas>
  <div class="under"><div class="pair"><span>Map</span><span class="cy cmd"></span><span>Match there</span><span class="am n got"></span></div>
  <svg class="square" viewBox="0 0 112 104" role="img"></svg></div></figure>`).join("");
$("stops").innerHTML=STOPS.map((s,j)=>`<button class="stop" type="button" data-j="${j}" style="left:${s[0]*5}%">${s[1].replace(" corner","<i> corner</i>")}<span class="n">${num(s[0]*4000)}</span></button>`).join("");
$("key").innerHTML=`<span>${PASS}passed</span><span>${MISS}missed</span><span>R is the return</span>`;
$("tests").innerHTML='<div></div><div></div><div></div>';
$("traces").innerHTML=COPIES.map(c=>`<div><h3>${NAME[c]}</h3><svg class="trace" data-c="${c}" viewBox="0 0 320 92" preserveAspectRatio="none" role="img"></svg></div>`).join("");
{
  let h="";
  DATA.worlds.forEach((w,i)=>{
    const cells=c=>w.runs[c].points.map((p,j)=>`<td role="gridcell" data-w="${i}" data-c="${c}" data-j="${j}"><button type="button" tabindex="-1" aria-label="World ${w.seed}, ${NAME[c].toLowerCase()}, ${STOPS[j][1].toLowerCase()}: ${p.hit?"passed":"missed"}">${p.hit?PASS:MISS}</button></td>`).join("");
    h+=`<tr data-w="${i}"><th scope="row"><button type="button" tabindex="-1" aria-label="World ${w.seed}">${w.seed}</button></th>${cells("cw")}<td class="gap"></td>${cells("ccw")}<td class="both ${w.both?"":"no"}">${w.both?"yes":"no"}</td></tr>`;
    if(i===4||i===9){const g=DATA.worlds.slice(i-4,i+1).filter(v=>v.both).length;h+=`<tr class="sum"><td colspan="11">${i===4?"First":"Second"} group: ${g} of 5, needed 3</td></tr>`;}
  });
  $("ledger").tBodies[0].innerHTML=h;
}
const figs=Object.fromEntries([...document.querySelectorAll("figure")].map(f=>[f.dataset.c,f]));

/* Words are assembled from the stored values for whatever is on screen. */
function worst(p){let k=0;p.rules.forEach((r,j)=>{if(r[0]-r[1]<p.rules[k][0]-p.rules[k][1])k=j;});return k;}
function reading(w){
  const s=at*4000, j=cpAt(at);
  if(j<0){
    if(at===0)return "Before the move. All three copies start from the same body, with the map exactly on top of it.";
    if(at>16)return `Step <span class="n">${num(s)}</span>. The map is back where it began and held still. The next and last decision is at step <span class="n">80,000</span>.`;
    if(at===16)return `Step <span class="n">64,000</span>. The fourth leg is over. The map has been home since step 63,501. We score the return after another 16,000 steps.`;
    return `The map is on its way to the ${["first corner","far corner","third corner","start"][Math.floor(at/4)]}. No decision is made here.`;
  }
  const P={cw:w.runs.cw.points[j],ccw:w.runs.ccw.points[j]}, bad=["cw","ccw"].filter(c=>!P[c].hit);
  const lead=j===1?"Both maps are at the same far corner. ":"";
  if(!bad.length)return j===3?`Both bodies passed the return.${w.both?" This world completed both loops.":" This world still failed, because a corner was missed on the way."}`
    :`${lead}Both bodies passed.`;
  const why=c=>{
    const p=P[c],k=worst(p),r=p.rules[k],m=w.runs[c].corners[at],best=CK[m.indexOf(Math.max(...m))];
    const a=`<span class="n am">${f4(r[0])}</span>`,b=`<span class="n">${f4(r[1])}</span>`;
    if(k===2)return `The ${NAME[c].toLowerCase()} body ${best===p.target?"fits this corner better than the other three, but its match is too weak":"matches too weakly"}: ${a}, where ${b} was needed.`;
    if(best!==p.target)return `The ${NAME[c].toLowerCase()} body fits ${best==="H"?"the start":"another corner"} better than its target: a lead of ${a}, where ${b} was needed.`;
    return `The ${NAME[c].toLowerCase()} body fits its corner best, but not by enough over ${k===0?"the start":"the others"}: a lead of ${a}, where ${b} was needed.`;
  };
  return lead+bad.map(why).join(" ")+(w.seed===103&&j===1?" Its large body still trails the outline.":"");
}

function command(c,s){
  if(c==="home")return "never moved";
  const [dy,dx]=offset(c,s);
  if(!dy&&!dx)return s===0?"not moved yet":"back at the start";
  return [dy?`${-dy} up`:"",dx?`${dx} right`:""].filter(Boolean).join(", ");
}

function square(c,w){
  const m=w.runs[c].corners[at], pos={N:[34,30],NE:[78,30],E:[78,74],H:[34,74]}, [dy,dx]=offset(c,at*4000);
  const mx=34+44*dx/SIDE, my=74+44*dy/SIDE;
  let h=`<path d="M34 30H78V74H34Z" fill="none" stroke="#4a4238"/>`;
  CK.forEach((k,i)=>{const [x,y]=pos[k],v=m[i],r=11*Math.sqrt(Math.max(v,0)),on=mx===x&&my===y;
    h+=`<circle cx="${x}" cy="${y}" r="${Math.max(r,1.2).toFixed(2)}" fill="${v>0?"#eda343":"#4a4238"}"/><text class="${on?"t":""}" x="${x<50?26:86}" y="${y<50?10:102}" text-anchor="middle">${f2(v)}</text>`;});
  h+=`<circle cx="${mx}" cy="${my}" r="13.5" fill="none" stroke="#62e2ee" stroke-width="2"/>`;
  const el=figs[c].querySelector(".square");el.innerHTML=h;
  el.setAttribute("aria-label",`Match at the four corners. Top left ${f2(m[1])}, top right ${f2(m[2])}, bottom right ${f2(m[3])}, start ${f2(m[0])}.`);
}

function rules(c,w,j){
  const p=w.runs[c].points[j], names=j===3?["Lead over the best other corner","Strength of the match"]:["Lead over the start","Lead over the best other corner","Strength of the match"];
  return `<h3>${NAME[c]} ${p.hit?"passed":"missed"}</h3>`+p.rules.map((r,k)=>{
    const m=r[0]-r[1],ok=m>=0,last=k===p.rules.length-1;
    return `<div class="rule ${ok?"":"bad"}"><span class="q">${names[k]}</span><span class="v n">${f4(r[0])}</span>
    <div class="gauge"><i style="width:${Math.max(0,Math.min(1,r[0]))*100}%"></i><u style="left:${r[1]*100}%"></u></div>
    <span class="need"><span>needs <span class="n">${f4(r[1])}</span></span><b>${ok?"clear by":"short by"} <span class="n">${f4(Math.abs(m))}</span></b></span></div>`;}).join("");
}

function trace(c,w){
  const v=w.runs[c].trace, el=document.querySelector(`.trace[data-c=${c}]`), W=Math.max(160,el.clientWidth||320), x=i=>26+(W-34)*i/800, y=t=>74-62*t/10000;
  let h="";for(const t of [0,5000,10000])h+=`<path d="M26 ${y(t)}H${W-8}" stroke="#2b2621"/><text x="0" y="${y(t)+4}">${t/10000}</text>`;
  h+=`<path d="M${v.map((t,i)=>x(i).toFixed(1)+" "+y(t).toFixed(1)).join("L")}" fill="none" stroke="#eda343" stroke-width="1.5" stroke-linejoin="round"/>`;
  h+=`<path d="M${x(at*40)} 6V78" stroke="#f3ede3"/><circle cx="${x(at*40)}" cy="${y(v[at*40])}" r="4" fill="#eda343" stroke="#0b0a09" stroke-width="1.5"/>`;
  STOPS.forEach((s,j)=>{const X=x(s[0]*40),p=w.runs[c].points;
    h+=p&&!p[j].hit?`<path d="M${X-4} 82l8 8m0-8l-8 8" stroke="#fff" stroke-width="2"/>`:p?`<circle cx="${X}" cy="86" r="2.6" fill="#968c7e"/>`:"";});
  el.setAttribute("viewBox",`0 0 ${W} 92`);el.innerHTML=h;
  el.setAttribute("aria-label",`${NAME[c]}: match to the map's spot from step 0 to 80,000. Now ${f2(v[at*40]/10000)}.`);
}

const small=document.createElement("canvas");small.width=small.height=N;
const sg=small.getContext("2d"), img=sg.createImageData(N,N), img32=new Uint32Array(img.data.buffer);
function paint(){
  if(!sheet)return;
  const s=at*4000;
  for(const c of COPIES){
    const cv=figs[c].querySelector("canvas"), css=cv.clientWidth, k=Math.max(2,Math.min(8,Math.ceil(css*(devicePixelRatio||1)/N)));
    if(cv.width!==k*N)cv.width=cv.height=k*N;
    const px=sheet.frames[c][at];for(let i=0;i<N*N;i++)img32[i]=LUT[px[i]];
    sg.putImageData(img,0,0);
    const g=cv.getContext("2d");g.setTransform(1,0,0,1,0,0);g.imageSmoothingEnabled=false;g.drawImage(small,0,0,k*N,k*N);
    if($("outline").checked){
      const [dy,dx]=offset(c,s), u=N/css;
      for(const [w,col] of [[4.2,"rgba(11,10,9,.8)"],[1.9,"#62e2ee"]])
        for(const ty of [-N,0,N])for(const tx of [-N,0,N]){
          g.setTransform(k,0,0,k,(dx+tx)*k,(dy+ty)*k);g.lineWidth=w*u;g.lineJoin=g.lineCap="round";g.strokeStyle=col;g.stroke(sheet.outline);}
    }
    cv.dataset.frame=at;cv.dataset.world=DATA.worlds[world].seed;
    cv.setAttribute("aria-label",`${NAME[c]} body in world ${DATA.worlds[world].seed} at step ${num(s)}. Map: ${command(c,s)}.`);
  }
}

/* Reserve the tallest caption this world needs, so the pictures never move while playing. */
let reserved="";
function reserve(){
  const el=$("reading"), key=world+"/"+innerWidth;if(key===reserved)return;
  reserved=key;const now=at;let h=0;el.style.minHeight="0";
  for(at=0;at<=LAST;at++){el.innerHTML=reading(DATA.worlds[world]);h=Math.max(h,Math.ceil(el.getBoundingClientRect().height));}
  at=now;el.style.minHeight=h+"px";el.innerHTML=reading(DATA.worlds[world]);
}

function draw(){
  reserve();
  const w=DATA.worlds[world], j=cpAt(at), s=at*4000;
  $("world").value=world;$("step").textContent=num(s);
  $("time").value=at;$("time").style.setProperty("--p",at*5+"%");$("time").setAttribute("aria-valuetext","Step "+num(s));
  $("reading").innerHTML=reading(w);
  for(const c of COPIES){
    const f=figs[c],v=f.querySelector(".verdict"),p=c!=="home"&&j>=0?w.runs[c].points[j]:null;
    v.className="verdict"+(p&&!p.hit?" miss":"");
    v.innerHTML=c==="home"?"same world, map never moved":p?(p.hit?PASS+"passed":MISS+`missed by <span class="n">${f4(-p.rules[worst(p)].reduce((a,b)=>a-b))}</span>`):"not scored here";
    f.querySelector(".cmd").textContent=command(c,s);
    f.querySelector(".got").textContent=f4(w.runs[c].trace[at*40]/10000);
    square(c,w);trace(c,w);
  }
  document.querySelectorAll(".stop").forEach((b,k)=>b.setAttribute("aria-pressed",k===j));
  const T=$("tests").children;
  if(j>=0){
    $("th").innerHTML=`${STOPS[j][1]}, step <span class="n">${num(s)}</span>. <span>${j===3?"Both conditions must hold.":"All three conditions must hold."}</span>`;
    const st=w.runs.cw.points[j].stay;
    T[0].innerHTML=rules("cw",w,j);T[1].innerHTML=rules("ccw",w,j);
    T[2].innerHTML=`<h3>The control sets the strength bar</h3><p class="plain">Bodies change even when the map stays put. At this step the control matched its own start at <span class="n am">${f4(st)}</span>.</p><p class="plain">A moved body needs at least half of that: <span class="n">${f4(st/2)}</span>.</p>`;
  }else{
    $("th").innerHTML=`No decision at step <span class="n">${num(s)}</span>`;
    T[0].innerHTML=`<p class="plain">Bodies were judged at four steps fixed before the test: 16,000, 32,000, 48,000 and 80,000.</p>`;T[1].innerHTML=T[2].innerHTML="";
  }
  document.querySelectorAll("#ledger tr[data-w]").forEach(r=>r.classList.toggle("on",+r.dataset.w===world));
  document.querySelectorAll("#ledger td[data-j]").forEach(t=>t.setAttribute("aria-selected",+t.dataset.w===world&&+t.dataset.j===j));
  const focusable=document.querySelector(`#ledger tr[data-w="${world}"] ${j>=0?`td[data-j="${j}"]`:"th"} button`);
  if(!$("ledger").contains(document.activeElement)){document.querySelectorAll("#ledger button").forEach(b=>b.tabIndex=-1);focusable.tabIndex=0;}
  $("play").textContent=timer?"Pause":fresh?"Play from start":at===LAST?"Replay":"Play";
  if(!timer)$("live").textContent=`World ${w.seed}, step ${num(s)}. ${$("reading").textContent}`;
  paint();
}

async function go(w,i,keep){
  if(!keep)stop();
  fresh=false;at=Math.max(0,Math.min(LAST,i));
  if(w!==world||!sheet){
    world=w;const t=++ticket;sheet=null;
    const got=await load(w);if(t!==ticket)return;
    sheet=got;
  }
  draw();
  if(!timer)try{history.replaceState(null,"",`#world=${DATA.worlds[world].seed}&step=${at*4000}`);}catch(e){}
}
function stop(){clearTimeout(timer);timer=0;}
function tick(){
  if(at>=LAST){stop();draw();return;}
  go(world,at+1,true);
  timer=setTimeout(tick,calm.matches?1600:cpAt(at)>=0?1100:300);
}
function play(){
  if(timer){stop();go(world,at);return;}
  if(fresh||at===LAST)at=0;
  fresh=false;timer=setTimeout(tick,calm.matches?1600:700);draw();
}

$("play").onclick=play;
$("prev").onclick=()=>go(world,at-1);$("next").onclick=()=>go(world,at+1);
$("time").oninput=e=>go(world,+e.target.value);
$("world").onchange=e=>go(+e.target.value,at);
$("outline").onchange=paint;
$("stops").onclick=e=>{const b=e.target.closest("button");if(b)go(world,STOPS[+b.dataset.j][0]);};
$("ledger").onclick=e=>{const b=e.target.closest("button");if(!b)return;const t=b.closest("td"),r=b.closest("tr");
  document.querySelectorAll("#ledger button").forEach(x=>x.tabIndex=-1);b.tabIndex=0;go(+r.dataset.w,t?STOPS[+t.dataset.j][0]:at);};
$("ledger").onkeydown=e=>{
  const step={ArrowLeft:[0,-1],ArrowRight:[0,1],ArrowUp:[-1,0],ArrowDown:[1,0]}[e.key];if(!step)return;
  const rows=[...document.querySelectorAll("#ledger tr[data-w]")].map(r=>[...r.querySelectorAll("button")]);
  let y=rows.findIndex(r=>r.includes(document.activeElement));if(y<0)return;let x=rows[y].indexOf(document.activeElement);
  y=Math.max(0,Math.min(rows.length-1,y+step[0]));x=Math.max(0,Math.min(8,x+step[1]));
  document.activeElement.tabIndex=-1;rows[y][x].tabIndex=0;rows[y][x].focus();e.preventDefault();e.stopPropagation();};
addEventListener("keydown",e=>{
  if(e.ctrlKey||e.metaKey||e.altKey)return;
  const t=e.target, tag=t.tagName;
  if(tag==="SELECT")return;
  if(e.key===" "){if(tag==="BUTTON"||t.type==="checkbox")return;e.preventDefault();play();return;}
  if(e.key==="ArrowLeft"||e.key==="ArrowRight"){if(t.type==="range")return;e.preventDefault();go(world,at+(e.key==="ArrowLeft"?-1:1));}
  else if(e.key>="1"&&e.key<="4")go(world,STOPS[e.key-1][0]);
  else if(e.key==="[")go((world+9)%10,at);else if(e.key==="]")go((world+1)%10,at);
});
let rs=0;addEventListener("resize",()=>{cancelAnimationFrame(rs);rs=requestAnimationFrame(()=>{reserve();COPIES.forEach(c=>trace(c,DATA.worlds[world]));paint();});});

function fromHash(){
  const q=new URLSearchParams(location.hash.slice(1)), w=DATA.worlds.findIndex(v=>v.seed===+q.get("world")), s=+q.get("step");
  return w>=0&&s>=0&&s<=80000&&s%4000===0&&q.has("step")?[w,s/4000]:null;
}
addEventListener("hashchange",()=>{const h=fromHash();if(h)go(...h);});
{
  const h=fromHash();if(h){[world,at]=h;fresh=false;}
  draw();const t=++ticket;load(world).then(s=>{if(t===ticket){sheet=s;paint();}});
}
</script>
</body>
</html>
"""


if __name__ == "__main__":
    main()
