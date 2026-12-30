"""Build inside.html, the time zero view of the shared mass exchange. NumPy and standard library only.

    python -B study/turn/viewer/build.py --root ROOT --out NEW.html [--meta NEW.json] [--report NEW_DIR]

The default edit is exchange() from study/turn/run.py, rebuilt here with separate algebra. The
discarded copy of proportions is written out below and must match input-audit.json bit for bit.
ROOT holds study/theseus and study/loop_body_map; check.load_seed verifies them. No update is run
and the engine is not imported. --meta writes every number for comparison with another audit.
--report writes the expected pixels, rendered from the 64 bit states, for the browser test.
"""
import argparse
import base64
import hashlib
import importlib.util
import json
import sys
import zlib
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "independent"))
import check  # noqa: E402

RUN = HERE.parent / "run.py"
AUDIT = HERE.parent / "verification" / "input-audit.json"
SEEDS = range(101, 111)
RULES = ("shared", "copy")
THIN = 1e-6      # "nearly empty": the twin holds under a millionth of the mass found in this body
LUMA = np.array([0.2126, 0.7152, 0.0722])
Y0 = 0.445       # light of one full channel, the same for all three and for gray


def linear(hexa):
    s = np.array([int(hexa[i:i + 2], 16) for i in (1, 3, 5)]) / 255
    return np.where(s <= 0.04045, s / 12.92, ((s + 0.055) / 1.055) ** 2.4)


def encode(x):
    x = np.clip(x, 0, 1)
    return np.floor(255 * np.where(x <= 0.0031308, 12.92 * x, 1.055 * x ** (1 / 2.4) - 0.055) + 0.5).astype(np.uint8)


def primaries():
    p = np.array([linear(h) for h in ("#ff9a3c", "#2cc0ff", "#ff86ff")])
    p *= (Y0 / (p @ LUMA))[:, None]
    check.require(p.max() <= 1, "a channel color is out of range")
    return p


def picture(A, top, colors=None):
    """Screen pixels of a body: light proportional to mass, split by channel or gray."""
    if colors is None:
        return encode(np.repeat((A.sum(axis=0) / top * Y0)[..., None], 3, axis=2))
    return encode(np.einsum("cyx,ck->yxk", A / top, colors))


def shares(A):
    rho = A.sum(axis=0)
    check.require((rho > 0).all(), "an empty cell has no proportions")
    return A / rho


def load_run():
    spec = importlib.util.spec_from_file_location("turn_run", RUN)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    check.require(mod.EXCHANGE_RULE == "shared-mass-v1", "run.py has another exchange rule")
    return mod


def rebuild_shared(a, b):
    """The same trade without run.py, adding nonnegative terms only. Where the donor has less, all
    of its mass arrives as it is; where it has more, the whole cell takes the donor's proportions."""
    h, d = a.sum(axis=0), b.sum(axis=0)
    some = (h > 0) & (d > 0) & (a != b).any(axis=0)
    H, D = np.where(h > 0, h, 1.0), np.where(d > 0, d, 1.0)
    return np.where(some, np.where(h > d, a * (np.maximum(h - d, 0) / H) + b, b * (h / D)), a)


def copy_proportions(host, donor):
    """The discarded rule: all of the host's mass in the donor's proportions, however little it has."""
    rho, rho_d = host.sum(axis=0), donor.sum(axis=0)
    use = (rho > 0) & (rho_d > 0)
    return np.where(use, rho * (donor / np.where(rho_d > 0, rho_d, 1.0)), host)


def cell(gap):
    return list(divmod(int(gap.argmax()), gap.shape[1]))


def facts(new, host, donor):
    """Numbers of one edit of one body."""
    gap = 0.5 * np.abs(new - host).sum(axis=0)
    thin = donor.sum(axis=0) < THIN * host.sum(axis=0)
    keep = check.preservation(new, host)
    check.require(keep["finite"] and keep["negative_entries_new"] == 0 and keep["float32_pixels_differing"] == 0
                  and max(keep["site_residual"], keep["total_residual"]) <= 1e-12, "the edit changed the density")
    return {"moved_from_host": check.moved(new, host), **keep,
            "channel_before": host.sum(axis=(1, 2)).tolist(), "channel_after": new.sum(axis=(1, 2)).tolist(),
            "nearly_empty_share_of_change": float(gap[thin].sum() / gap.sum()), "peak": cell(gap)}


def pair_facts(old, new):
    """Both bodies together: does every cell and channel keep its sum?"""
    want, have = old["cw"] + old["ccw"], new["cw"] + new["ccw"]
    before, after = want.sum(axis=(1, 2)), have.sum(axis=(1, 2))
    return {"max_cell_channel_residual": float(np.abs(have - want).max()),
            "max_scaled_residual": float((np.abs(have - want) / np.maximum(1.0, want)).max()),
            "channel_before": before.tolist(), "channel_after": after.tolist(),
            "channel_shift_share": float(0.5 * np.abs(after - before).sum() / before.sum())}


def study(root):
    """All states and numbers. Stops at the first disagreement."""
    run, audit = load_run(), json.loads(AUDIT.read_text())
    check.require(audit["all_pass"], "the input audit did not pass")
    states, numbers = {}, {}
    for seed in SEEDS:
        s, a = check.load_seed(root, seed), audit["seeds"][str(seed)]
        old = {h: s["hosts"][h]["A"] for h in check.HOSTS}
        new = {rule: {} for rule in RULES}
        row = {"seed": seed, "hosts": {}}
        for h in check.HOSTS:
            A, B, fields = old[h], old[check.other(h)], (s["hosts"][h]["G"], s["hosts"][h]["F"])
            sha, want = a["inputs"]["state_sha256"][h], a["hosts"][h]["mixes"]["swap"]
            shared, copied = run.exchange(A, B), copy_proportions(A, B)
            gap = np.abs(shared - rebuild_shared(A, B))
            check.require((gap <= 1e-13 * shared + 1e-300).all(), f"{seed} {h}: the two exchange formulas disagree")
            check.require(check.digest(A, *fields) == sha["self"], f"{seed} {h}: the body differs from the audit")
            check.require(check.digest(copied, *fields) == sha["swap"], f"{seed} {h}: the copy differs from the audit")
            new["shared"][h], new["copy"][h] = shared, copied
            host = {"seed": seed, "host": h, "shared": facts(shared, A, B), "copy": facts(copied, A, B)}
            host["shared"]["state_sha256"] = check.digest(shared, *fields)
            host["shared"]["max_gap_to_second_formula"] = float(gap.max())
            host["copy"]["state_sha256"] = sha["swap"]
            check.require(all(host["copy"][k] == want[k] for k in want if k in host["copy"]),
                          f"{seed} {h}: a copy number differs from the audit")
            host["rules_differ_most"] = cell(0.5 * np.abs(shared - copied).sum(axis=0))
            row["hosts"][h] = host
            states[f"{seed}-{h}"] = {"self": A, "shared": shared, "copy": copied}
        row["pair"] = {rule: pair_facts(old, new[rule]) for rule in RULES}
        check.require(row["pair"]["shared"]["max_scaled_residual"] <= 1e-12, f"{seed}: the trade does not balance")
        traded = run.check_pair(old)
        for h in check.HOSTS:
            check.require(np.isclose(traded[h]["reassigned_fraction"], row["hosts"][h]["shared"]["moved_from_host"],
                                     rtol=1e-14, atol=0), f"{seed} {h}: moved share differs from run.py")
        numbers[str(seed)] = row
    check.require(not {"jax", "engine"} & set(sys.modules), "the engine was imported")
    return states, numbers


def build(root, report):
    states, numbers = study(root)
    top = max(float(v["self"].sum(axis=0).max()) for v in states.values())
    colors, blobs, bodies, meta = primaries(), {}, {}, {}

    def store(x):
        """One compressed copy of each distinct array."""
        name = hashlib.sha256(x.tobytes()).hexdigest()[:16]
        blobs.setdefault(name, base64.b64encode(zlib.compress(x.tobytes(), 9)).decode())
        return name

    for k, v in states.items():
        seed, h = k.split("-")
        n = numbers[seed]["hosts"][h]
        # Density as 32 bit floats. Each mix comes from its own 64 bit state, in 65,535 steps.
        bodies[k] = {"mass": store(v["self"].sum(axis=0).astype("<f4")),
                     **{m: store(np.floor(shares(x) * 65535 + 0.5).astype("<u2")) for m, x in v.items()}}
        part = lambda x: (np.array(x) / sum(x)).tolist()
        meta[k] = {"before": part(n["copy"]["channel_before"]), "gap": n["rules_differ_most"],
                   "shift": numbers[seed]["pair"]["copy"]["channel_shift_share"],
                   **{r: {"moved": n[r]["moved_from_host"], "diff32": n[r]["float32_pixels_differing"],
                          "diff64": n[r]["float64_sites_differing"], "resid": n[r]["site_residual"],
                          "after": part(n[r]["channel_after"]), "thin": n[r]["nearly_empty_share_of_change"],
                          "peak": n[r]["peak"]} for r in RULES}}
    data = {"top": top, "y0": Y0, "colors": colors.tolist(), "n": 128, "seeds": list(SEEDS),
            "meta": meta, "bodies": bodies, "blobs": blobs}
    css = ["#%02x%02x%02x" % tuple(encode(c)) for c in colors]
    page = PAGE.replace("/*COLORS*/", "".join(f"--c{i + 1}:{c};" for i, c in enumerate(css)))
    page = page.replace("/*DATA*/", json.dumps(data, sort_keys=True, separators=(",", ":"), allow_nan=False))
    if report:
        report.mkdir(parents=True)
        for k, v in states.items():
            gray, mix = ([picture(x, top, c).tobytes() for x in v.values()] for c in (None, colors))
            check.require(len(set(gray)) == 1, "gray pixels differ")
            (report / f"{k}.rgb").write_bytes(b"".join(gray + mix))
    return page, numbers


def main(argv):
    ap = argparse.ArgumentParser(allow_abbrev=False)
    ap.add_argument("--root", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--meta", type=Path)
    ap.add_argument("--report", type=Path)
    a = ap.parse_args(argv)
    for p in (a.out, a.meta, a.report):
        check.require(p is None or not p.exists(), f"already exists: {p}")
    page, numbers = build(a.root, a.report)
    page = page.encode()
    with open(a.out, "xb") as f:
        f.write(page)
    if a.meta:
        meta = {"schema": 1, "kind": "time zero edits, no update was run", "exchange_rule": "shared-mass-v1",
                "discarded_rule": "copy proportions", "page_sha256": hashlib.sha256(page).hexdigest(),
                "run_py_sha256": check.file_sha(RUN), "input_audit_sha256": check.file_sha(AUDIT), "seeds": numbers}
        with open(a.meta, "x") as f:
            f.write(json.dumps(meta, indent=1, sort_keys=True, allow_nan=False) + "\n")
    print(len(page), hashlib.sha256(page).hexdigest())


PAGE = r"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Same body outside, different mix inside</title>
<link rel="icon" href="data:,">
<style>
:root{/*COLORS*/--bg:#0f0e0c;--pit:#000;--line:#2c2823;--line2:#6a6256;--ink:#f5eee0;--soft:#c0b6a6;--quiet:#9c9283;--px:320px;--twin:256px;
--serif:"Iowan Old Style","Palatino Linotype",Palatino,"Book Antiqua","Liberation Serif",Georgia,serif;
--sans:"Avenir Next","Helvetica Neue","Segoe UI",Roboto,"Liberation Sans",Arial,sans-serif}
*{box-sizing:border-box}html{background:var(--bg);-webkit-text-size-adjust:100%;-webkit-tap-highlight-color:transparent}
body{margin:0;color:var(--ink);font:400 15px/1.45 var(--sans)}
h1,h2,p,figure,table{margin:0}h1,.say{font-family:var(--serif);font-weight:400}h2{font:600 15px/1.3 var(--sans)}
button{font:inherit;color:inherit;background:none;border:0;padding:0;cursor:pointer;touch-action:manipulation}
:focus-visible{outline:2px solid var(--ink);outline-offset:3px}
.num,td{font-variant-numeric:tabular-nums lining-nums}
.wrap{max-width:1480px;margin:0 auto;padding:10px 32px 48px}
h1{font-size:clamp(27px,2.7vw,40px);line-height:1.04;letter-spacing:-.02em;text-wrap:balance}
.head{display:flex;flex-wrap:wrap;gap:0 26px;align-items:center}.head h1{margin-right:auto}.now{font-size:17px;font-weight:600}
.intro{display:grid;color:var(--soft);text-wrap:pretty}.intro p{grid-area:1/1}.intro b{color:var(--ink);font-weight:600}
body:not(.copy) .ifcopy,.copy .ifshared{visibility:hidden}
.stage{display:grid;grid-template-columns:calc(2*var(--px) + 16px) minmax(0,1fr);gap:0 28px;margin-top:8px;padding-top:7px;border-top:1px solid var(--line)}
.say{grid-column:1/-1;font-size:clamp(20px,1.9vw,27px);line-height:1.25;min-height:1.25em;margin-bottom:6px}
.pair{display:grid;grid-template-columns:var(--px) var(--px);gap:0 16px}
.cap{color:var(--soft);font-size:14px;line-height:1.35;margin:1px 0 7px}.pair h2{margin-bottom:6px;align-self:end;display:grid}.pair h2 span{grid-area:1/1}.pair em{font-style:normal;background:var(--ink);color:#15130f;padding:0 6px;margin-left:4px;white-space:nowrap}
.copy .pic[data-v=swap]{outline:2px dashed var(--ink);outline-offset:2px}.copy .pic[data-v=swap]:focus-visible{outline-style:solid}
.pair figure{display:grid;grid-template-rows:subgrid;grid-row:span 4;min-width:0}
.pic{position:relative;background:var(--pit);cursor:crosshair}
.pic canvas{display:block;width:100%;height:100%;image-rendering:pixelated}
.big{width:var(--px);height:var(--px)}.small{width:var(--twin);height:var(--twin)}
.spot{position:absolute;width:17px;height:17px;margin:-8.5px 0 0 -8.5px;border:1.5px solid #fff;border-radius:50%;box-shadow:0 0 0 1.5px #000,inset 0 0 0 1px #000;pointer-events:none}
.split{display:flex;height:9px;margin-top:8px;background:#777}.split i{display:block;height:100%}
.split i:nth-child(1),.k1{background:var(--c1)}.split i:nth-child(2),.k2{background:var(--c2)}.split i:nth-child(3),.k3{background:var(--c3)}
.off .split i{background:none}
.tot{display:flex;justify-content:space-between;gap:4px;color:var(--soft);font-size:13.5px;margin-top:4px;height:20px;white-space:nowrap}
.tot b{color:var(--ink);font-weight:600}.tot i{display:inline-block;width:10px;height:10px;margin-right:5px}
.act{display:flex;align-items:center;gap:10px 16px;flex-wrap:wrap;margin-top:10px}
#reveal{min-height:50px;padding:0 24px;background:var(--ink);color:#15130f;font-weight:600;font-size:17px;min-width:184px}
#reveal:hover{background:#fff}
.rule{display:flex;border:1px solid var(--line2)}.rule button{min-height:48px;padding:4px 14px;text-align:left;line-height:1.25;font-size:14.5px;font-weight:600;color:var(--soft)}.rule button+button{border-left:1px solid var(--line2)}
.rule small{display:block;font-size:12.5px;font-weight:400}.rule button:hover{background:#1a1815}.rule button[aria-pressed=true]{background:#38322a;color:var(--ink);box-shadow:inset 0 -3px var(--ink)}
.key{display:flex;gap:4px 18px;flex-wrap:wrap;font-size:14px;color:var(--soft)}.key span{white-space:nowrap}
.key i{display:inline-block;width:13px;height:13px;margin-right:7px;vertical-align:-1.5px}
.rail{display:flex;flex-direction:column;gap:14px;min-width:0;max-width:330px}
.rail .cap{margin-bottom:7px}
table{border-collapse:collapse;width:100%;font-size:14px}td,th{padding:4px 0 4px 8px;text-align:right;font-weight:400;white-space:nowrap}
th{color:var(--quiet);font-size:13px}td:first-child,th:first-child{padding-left:0;text-align:left;color:var(--soft)}
tr+tr{border-top:1px solid var(--line)}tr.on td{color:var(--ink);font-weight:600}tbody tr:not(.on) td{color:var(--soft)}th i{display:inline-block;width:10px;height:10px;margin-right:4px}
.note{color:var(--soft);font-size:14px;min-height:4.4em;margin-top:6px}
.links{display:flex;flex-wrap:wrap;gap:0 20px}
.link{min-height:44px;text-align:left;text-decoration:underline;text-decoration-color:var(--line2);text-underline-offset:4px;font-size:14.5px}.link:hover,.link[aria-pressed=true]{text-decoration-color:var(--ink)}
.worlds{margin-top:22px;padding-top:14px;border-top:1px solid var(--line)}
.whead{display:flex;flex-wrap:wrap;gap:2px 28px;align-items:center}.seg{display:flex;align-items:center;color:var(--soft);font-size:14.5px;flex-wrap:wrap}
.seg button{min-height:44px;padding:0 11px;border-bottom:2px solid transparent}.seg button[aria-pressed=true]{color:var(--ink);border-color:var(--ink)}
#worlds{display:grid;grid-template-columns:repeat(10,minmax(0,1fr));gap:6px;margin-top:6px}
.w{padding:8px 4px 6px;border-bottom:3px solid transparent;min-height:112px;color:var(--soft)}
.w:hover{background:#1a1815}.w[aria-pressed=true]{background:#1f1c18;border-color:var(--ink);color:var(--ink)}
.bars{display:flex;justify-content:center;gap:6px;height:78px;align-items:flex-end}
.bars span{width:42%;max-width:44px;display:flex;flex-direction:column;justify-content:flex-end;height:100%;font-size:12.5px;line-height:1.3;color:var(--quiet)}
.bars u{display:block;position:relative;background:#51493e;margin-top:2px}.bars i{position:absolute;left:0;right:0;bottom:0;background:#a99e8c}
.w[aria-pressed=true] .on{color:var(--ink)}.w[aria-pressed=true] .on u{background:#7d7364}.w[aria-pressed=true] .on i{background:var(--ink)}
.lg{color:var(--soft);font-size:14px}.lg i{display:inline-block;width:12px;height:12px;margin:0 7px 0 14px;vertical-align:-1px;background:#d9d0bf}.lg i+i,.lg i.d{background:#6a6052}
.bars em{font-style:normal}.w b{font-weight:600;font-size:14.5px}
.fine{color:var(--soft);font-size:14px;max-width:112ch;margin-top:20px;display:grid;gap:8px}
@media(max-width:1099px){.stage{grid-template-columns:minmax(0,1fr)}.rail{flex-direction:row;gap:24px;margin-top:22px;max-width:none}.rail>div:last-child{flex:1;min-width:0;max-width:430px}}
@media(max-width:719px){.wrap{padding:12px 16px 40px}.pair{gap:0 10px}.stage{margin-top:12px;padding-top:10px}.say{min-height:3.75em}h1{font-size:26px}.head{gap:0 12px}.head h1{width:100%}.now{font-size:15px;margin-right:auto}.more{display:none}.intro{font-size:14px}.pair h2{min-height:2.6em}.pair em{margin-left:0}.rule{width:100%}.rule button{flex:1;padding:4px 9px;font-size:13.5px}
.cap{font-size:13px}.tot{display:grid;height:60px;gap:0;line-height:20px}.act{margin-top:10px}#reveal{width:100%}
.rail{flex-direction:column;gap:18px}.rail>div:last-child{max-width:none}.donor{display:grid;grid-template-columns:var(--px) minmax(0,1fr);gap:0 14px}.donor .pic{grid-column:1;grid-row:1/3}.donor h2{grid-column:2;align-self:end}.donor .cap{grid-column:2}
#worlds{grid-template-columns:repeat(5,minmax(0,1fr));gap:4px}.bars{gap:3px}.bars span{width:48%;font-size:12px}}
</style></head><body class="off"><main class="wrap">
<div class="head"><h1>Same body outside. Different mix inside.</h1><p class="now num" id="now"></p><button class="link" id="jump"></button></div>
<div class="intro"><p class="ifshared">Wherever this body and its twin both have mass, they trade equal amounts, each in its owner&#8217;s mix. <b>The clock has not started.</b> This is the edit, not a result.</p>
<p class="ifcopy"><b>Discarded rule.</b> This body keeps its mass but takes the twin&#8217;s proportions everywhere, even from a trace. <b>The study does not use it.</b> The clock has not started.</p></div>
<section class="stage" aria-label="The two bodies">
<p class="say" id="say" aria-live="polite"></p>
<div><div class="pair">
<figure><h2>Untouched</h2><div class="pic big" tabindex="0" role="img" data-v="self"><canvas width="128" height="128"></canvas><div class="spot"></div></div><div class="split" data-v="self"><i></i><i></i><i></i></div><p class="tot num" data-v="self"></p></figure>
<figure><h2><span class="ifshared">Shared mass exchanged</span><span class="ifcopy">Proportions copied <em>Discarded</em></span></h2><div class="pic big" tabindex="0" role="img" data-v="swap"><canvas width="128" height="128"></canvas><div class="spot"></div></div><div class="split" data-v="swap"><i></i><i></i><i></i></div><p class="tot num" data-v="swap"></p></figure>
</div>
<div class="act"><button id="reveal" aria-pressed="false">Look inside</button>
<div class="rule" role="group" aria-label="How the mix is edited"><button data-r="shared">Exchange shared mass<small>The study&#8217;s rule</small></button><button data-r="copy">Copy proportions<small>Discarded</small></button></div>
<p class="key"><span><i class="k1"></i>Channel 1</span><span><i class="k2"></i>Channel 2</span><span><i class="k3"></i>Channel 3</span><span>Brighter means more mass</span></p></div></div>
<div class="rail">
<div class="donor"><h2>The twin</h2><p class="cap" id="twincap"></p><div class="pic small" tabindex="0" role="img" data-v="twin"><canvas width="128" height="128"></canvas><div class="spot"></div></div></div>
<div><h2>At the circled spot</h2>
<table><thead><tr><th>Percent in each</th><th>Mass</th><th><i class="k1"></i>1</th><th><i class="k2"></i>2</th><th><i class="k3"></i>3</th></tr></thead><tbody id="local"></tbody></table>
<p class="note" id="note"></p>
<div class="links"><button class="link" id="gap">Where the rules differ most</button><button class="link" id="peak">Biggest change under this rule</button></div></div>
</div></section>
<section class="worlds"><div class="whead"><h2>Percent of mass that changes channel, all ten pairs</h2>
<div class="seg" role="group" aria-label="Which body is edited">Edit the body that went<button data-h="cw">clockwise</button><button data-h="ccw">counterclockwise</button></div>
<p class="lg"><i></i>Exchanged<i class="d"></i>Copied, discarded. <span id="which"></span></p></div>
<div id="worlds"></div></section>
<section class="fine"><p id="pairline"></p>
<p>&#8220;Nearly empty&#8221; means the twin has less than a millionth of the mass this body has at that spot. Light is proportional to mass, on one scale for all ten pairs. The three colors and the gray give off equal light for equal mass, so color cannot make a faint spot look heavy. Food and local traits stay with the edited body and are not drawn. The dish wraps around at its edges.</p>
<p id="round"></p></section>
</main>
<script>
"use strict";
const DATA=/*DATA*/;
const N=DATA.n,$=s=>document.querySelector(s),$$=s=>[...document.querySelectorAll(s)],bodies=new Map();
const S={w:106,h:"cw",inside:false,t:0,spot:[0,0],rule:"shared"};
const key=(w=S.w,h=S.h)=>w+"-"+h,other=h=>h==="cw"?"ccw":"cw",M=()=>DATA.meta[key()],R=()=>M()[S.rule],name=()=>key()+(S.rule==="copy"?"-copy":"")+(S.inside?"-inside":""),WAY={cw:"clockwise",ccw:"counterclockwise"};
const get=async(id,T,n)=>{
  const z=Uint8Array.from(atob(DATA.blobs[id]),c=>c.charCodeAt(0));
  const b=new T(await new Response(new Blob([z]).stream().pipeThrough(new DecompressionStream("deflate"))).arrayBuffer());
  if(b.length!==n)throw Error("picture data has the wrong size");return b};
function body(k){
  if(!bodies.has(k)){const b=DATA.bodies[k];bodies.set(k,Promise.all([get(b.mass,Float32Array,N*N),...["self","shared","copy"].map(m=>get(b[m],Uint16Array,3*N*N))]).then(([mass,self,shared,copy])=>({mass,self,shared,copy})))}
  return bodies.get(k)}
const enc=x=>{x=Math.min(1,Math.max(0,x));return Math.floor(255*(x<=.0031308?12.92*x:1.055*x**(1/2.4)-.055)+.5)};
// t = 0 is gray, t = 1 is the channel mix. Both give off the same light for the same mass.
function paint(cv,mass,mix,t){
  const g=cv.getContext("2d"),im=g.createImageData(N,N),d=im.data,C=DATA.colors,n=N*N;
  for(let i=0;i<n;i++){const m=mass[i]/DATA.top;
    for(let k=0;k<3;k++){const c=(mix[i]*C[0][k]+mix[n+i]*C[1][k]+mix[2*n+i]*C[2][k])/65535;d[4*i+k]=enc(m*((1-t)*DATA.y0+t*c))}
    d[4*i+3]=255}
  g.putImageData(im,0,0)}
let host,twin;
function draw(){const c=v=>$(`.pic[data-v=${v}] canvas`);
  paint(c("self"),host.mass,host.self,S.t);paint(c("swap"),host.mass,host[S.rule],S.t);paint(c("twin"),twin.mass,twin.self,S.t)}
const DIG="⁰¹²³⁴⁵⁶⁷⁸⁹",pc=v=>(v<.001?+(100*v).toPrecision(2):(100*v).toFixed(2))+"%",part=v=>v<.0005?"<0.1":v>.9995?">99.9":(100*v).toFixed(1);
const sci=v=>{if(v<1e-30)return"under 10⁻³⁰";const[a,e]=v.toExponential(1).split("e");return a+" × 10"+(e<0?"⁻":"")+[...String(Math.abs(e))].map(c=>DIG[c]).join("")};
const mass=v=>v>=.001?v.toFixed(4):sci(v),tot=v=>v<.00005?"<0.01%":pc(v);
function words(){
  const m=R(),on=S.inside,cp=S.rule==="copy",tw=WAY[other(S.h)];
  document.body.classList.toggle("off",!on);document.body.classList.toggle("copy",cp);$("#now").textContent=`World ${S.w}, ${WAY[S.h]} body`;
  $("#reveal").textContent=on?"Hide the mix":"Look inside";$("#reveal").setAttribute("aria-pressed",on);
  $("#say").innerHTML=on?`<span class="num" id="moved">${pc(m.moved)}</span> of the mass changed channel, ${cp?`<span class="num" id="thinshare">${pc(m.thin)}</span> of it where the twin is nearly empty.`:"and the twin changed by the opposite amounts."}`:`Two identical pictures, under either rule: <span class="num" id="diff">${m.diff32}</span> of ${(N*N).toLocaleString("en-US")} pixels differ.`;
  for(const[v,s]of[["self",M().before],["swap",m.after]]){
    $$(`.split[data-v=${v}] i`).forEach((e,i)=>e.style.width=100*s[i]+"%");
    $(`.tot[data-v=${v}]`).innerHTML=on?s.map((x,i)=>`<span><i class="k${i+1}"></i>${i+1}: <b>${tot(x)}</b></span>`).join(""):"<span>Mix hidden</span>"}
  $("#twincap").textContent=`Same start, led around the loop ${tw}. Shown untouched.`;
  const nm={self:`World ${S.w}, ${WAY[S.h]} body, untouched`,swap:`World ${S.w}, ${WAY[S.h]} body after ${cp?"copying its twin's proportions, a discarded rule":"exchanging shared mass with its twin"}`,twin:`World ${S.w}, the ${tw} twin`};
  $$(".pic").forEach(e=>e.setAttribute("aria-label",nm[e.dataset.v]+(on?", colored by channel":", density in gray")+". Arrow keys move the circled spot."));
  $$(".w").forEach(e=>{e.setAttribute("aria-pressed",+e.dataset.w===S.w);e.querySelectorAll("span").forEach(s=>s.classList.toggle("on",s.dataset.h===S.h))});
  $$(".seg button").forEach(e=>e.setAttribute("aria-pressed",e.dataset.h===S.h));
  $$(".w .bars em").forEach(e=>e.textContent=num(DATA.meta[key(e.closest(".w").dataset.w,e.parentNode.dataset.h)][S.rule].moved));
  $$(".rule button").forEach(e=>e.setAttribute("aria-pressed",e.dataset.r===S.rule));$("#which").textContent=cp?"Numbers show the copy.":"Numbers show the exchange.";
  $("#jump").innerHTML=key()===MOST?'Back to 106<span class="more">, clockwise</span>':`See world ${MOST.split("-")[0]}<span class="more">, where the rules differ most</span>`;
  $("#pairline").innerHTML=`Added over both bodies, the exchange leaves every channel&#8217;s total unchanged, apart from rounding. Copying in both directions would shift <span class="num" id="shift">${pc(M().shift)}</span> of the pair&#8217;s mass from one channel to another.`;
  $("#round").innerHTML=`The density images are identical as 32 bit numbers, the precision drawn here. In the 64 bit states of this edit, <span class="num" id="diff64">${m.diff64.toLocaleString("en-US")}</span> cells differ by rounding, by at most <span class="num" id="resid">${sci(m.resid)}</span> relative to the cell&#8217;s mass or to 1, whichever is larger.`;
  local()}
function local(){
  const[y,x]=S.spot,i=y*N+x,n=N*N,on=S.inside,a=host.mass[i],q=twin.mass[i],cp=S.rule==="copy";
  const row=(name,m,b,r)=>`<tr${r===S.rule?' class="on"':""}><td>${name}</td><td>${mass(m)}</td>${[0,1,2].map(c=>`<td>${on?part(b[c*n+i]/65535):"?"}</td>`).join("")}</tr>`;
  $("#local").innerHTML=row("Untouched",a,host.self)+row("Exchanged",a,host.shared,"shared")+row("Copied",a,host.copy,"copy")+row("Twin",q,twin.self);
  $("#note").textContent=q>=a?"The twin has at least as much here, so all of this spot takes the twin\u2019s mix. Both rules agree.":cp?`The twin has only ${mass(q)} here, yet its proportions take over all ${mass(a)}.`:`The twin has only ${mass(q)} here, so only that much is traded. The rest keeps its own mix.`;
  $$(".spot").forEach(e=>{e.style.left=(x+.5)/N*100+"%";e.style.top=(y+.5)/N*100+"%"});
  const eq=p=>!!p&&p[0]===y&&p[1]===x;$("#peak").setAttribute("aria-pressed",eq(R().peak));$("#gap").setAttribute("aria-pressed",eq(M().gap))}
const MOST=Object.keys(DATA.meta).reduce((a,b)=>DATA.meta[b].copy.moved-DATA.meta[b].shared.moved>DATA.meta[a].copy.moved-DATA.meta[a].shared.moved?b:a);
const num=v=>v<.0005?"<0.1":v<.0995?(100*v).toFixed(1):(100*v).toFixed(0);
let ask=0;
async function choose(w,h){
  const me=++ask,[a,b]=await Promise.all([body(key(w,h)),body(key(w,other(h)))]);if(me!==ask)return;
  S.w=w;S.h=h;host=a;twin=b;S.spot=[...M().gap];draw();words();save();document.body.dataset.shown=name()}
// The rules switch at once and the circle stays, so the same spot can be compared.
function pick(r){S.rule=r;draw();words();save();if(!raf)document.body.dataset.shown=name()}
const save=()=>{try{history.replaceState(null,"","#"+name())}catch{}};
let raf=0;
function reveal(on){
  S.inside=on;words();save();cancelAnimationFrame(raf);const from=S.t,to=on?1:0;
  const done=()=>{raf=0;S.t=to;draw();document.body.dataset.shown=name()};
  if(matchMedia("(prefers-reduced-motion:reduce)").matches)return done();
  let t0;const step=now=>{t0??=now;const u=Math.min(1,(now-t0)/550);if(u>=1)return done();S.t=from+(to-from)*u*u*(3-2*u);draw();raf=requestAnimationFrame(step)};
  raf=requestAnimationFrame(step)}
// Every grid cell covers the same whole number of screen pixels.
function size(){
  const r=devicePixelRatio||1,W=$(".wrap"),cs=getComputedStyle(W),w=W.clientWidth-parseFloat(cs.paddingLeft)-parseFloat(cs.paddingRight),wide=innerWidth>=1100,phone=innerWidth<720;
  let p=(w-(phone?10:16)-(wide?28+284:0))/2;if(!phone)p=Math.min(p,Math.max(256,innerHeight-262));
  const fit=v=>Math.max(1,Math.floor(v*r/N+1e-6))*N/r,px=fit(p);
  document.documentElement.style.setProperty("--px",px+"px");document.documentElement.style.setProperty("--twin",(phone?px:fit(Math.min(256,px)))+"px")}
$("#worlds").innerHTML=DATA.seeds.map(w=>{const v=(h,r)=>DATA.meta[key(w,h)][r].moved,big=Math.max(...Object.values(DATA.meta).map(m=>m.copy.moved)),px=x=>(x/big*58).toFixed(3)+"px",bar=h=>`<span data-h="${h}"><em></em><u style="height:${px(v(h,"copy"))}"><i style="height:${px(v(h,"shared"))}"></i></u></span>`,say=h=>`${WAY[h]} body ${pc(v(h,"shared"))} exchanged, ${pc(v(h,"copy"))} if copied`;
  return`<button class="w num" data-w="${w}" aria-label="World ${w}: ${say("cw")}; ${say("ccw")}"><div class="bars">${bar("cw")}${bar("ccw")}</div><b>${w}</b></button>`}).join("");
$("#reveal").onclick=()=>reveal(!S.inside);
$$(".w").forEach(e=>e.onclick=()=>choose(+e.dataset.w,S.h));$$(".seg button").forEach(e=>e.onclick=()=>choose(S.w,e.dataset.h));
$("#jump").onclick=()=>{const[w,h]=(key()===MOST?"106-cw":MOST).split("-");choose(+w,h)};
$$(".rule button").forEach(e=>e.onclick=()=>pick(e.dataset.r));
$("#peak").onclick=()=>{S.spot=[...R().peak];local()};$("#gap").onclick=()=>{S.spot=[...M().gap];local()};
$$(".pic").forEach(e=>{
  e.onclick=v=>{const b=e.getBoundingClientRect(),q=a=>Math.min(N-1,Math.max(0,Math.floor(a*N)));S.spot=[q((v.clientY-b.top)/b.height),q((v.clientX-b.left)/b.width)];local()};
  e.onkeydown=v=>{const d={ArrowUp:[-1,0],ArrowDown:[1,0],ArrowLeft:[0,-1],ArrowRight:[0,1]}[v.key];if(!d)return;v.preventDefault();S.spot=S.spot.map((a,i)=>(a+d[i]+N)%N);local()}});
addEventListener("resize",size);size();
const at=location.hash.match(/^#(1\d\d)-(cw|ccw)(-copy)?(-inside)?$/),ok=at&&DATA.seeds.includes(+at[1]);
if(ok&&at[3])S.rule="copy";if(ok&&at[4]){S.inside=true;S.t=1}
choose(ok?+at[1]:106,ok?at[2]:"cw").catch(e=>{$("#say").textContent="This page could not open its pictures: "+e.message});
</script></body></html>
"""

if __name__ == "__main__":
    try:
        main(sys.argv[1:])
    except (check.CheckError, RuntimeError, OSError, KeyError, ValueError) as e:
        sys.exit(f"ERROR {type(e).__name__}: {e}")
