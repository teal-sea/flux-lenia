"""Build v1 of inside.html: the discarded "copy proportions" edit at time zero. NumPy and stdlib only.

The study does not use this rule. The page is kept as a reference.

    python -B study/turn/viewer/build.py --root ROOT --out NEW.html [--report NEW_DIR]

ROOT holds study/theseus and study/loop_body_map. Inputs are read and checked by
study/turn/independent/check.py, and every state and number must match
study/turn/verification/input-audit.json. No update is run. --report also writes the expected
pixels, rendered here from the 64 bit states, for the browser test.
"""
import argparse
import base64
import hashlib
import json
import sys
import zlib
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "independent"))
import check  # noqa: E402

AUDIT = HERE.parent / "verification" / "input-audit.json"
SEEDS = range(101, 111)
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


def pack(A):
    """Density as 32 bit floats and the three proportions in 65,535 steps."""
    q = np.floor(shares(A) * 65535 + 0.5).astype("<u2")
    raw = A.sum(axis=0).astype("<f4").tobytes() + q.tobytes()
    return base64.b64encode(zlib.compress(raw, 9)).decode()


def cell(gap, mask):
    k = int(np.argmax(np.where(mask, gap, -1)))
    return list(divmod(k, gap.shape[1])) if mask.any() else None


def facts(host, donor, swap, row):
    rho, twin = host.sum(axis=0), donor.sum(axis=0)
    gap = 0.5 * np.abs(swap - host).sum(axis=0)
    thin = twin < THIN * rho
    mix = row["mixes"]["swap"]
    check.require(check.moved(swap, host) == mix["moved_from_host"], "moved share differs from the audit")
    keep = check.preservation(swap, host)
    check.require(all(keep[k] == mix[k] for k in keep), "density check differs from the audit")
    check.require(keep["float32_pixels_differing"] == 0, "the two pictures differ")
    check.require(np.abs(shares(swap) - shares(donor)).max() < 1e-14, "the new split is not the twin's")
    return {"moved": mix["moved_from_host"], "diff32": keep["float32_pixels_differing"],
            "diff64": keep["float64_sites_differing"], "resid": keep["site_residual"],
            "before": (host.sum(axis=(1, 2)) / host.sum()).tolist(),
            "after": (swap.sum(axis=(1, 2)) / swap.sum()).tolist(),
            "thin": float(gap[thin].sum() / gap.sum()),
            "peak": cell(gap, rho > 0), "thinpeak": cell(gap, thin)}


def build(root, report):
    audit = json.loads(AUDIT.read_text())
    check.require(audit["all_pass"], "the input audit did not pass")
    bodies, meta, swaps = {}, {}, {}
    for seed in SEEDS:
        s, a = check.load_seed(root, seed), audit["seeds"][str(seed)]
        for h in check.HOSTS:
            H, D = s["hosts"][h], s["hosts"][check.other(h)]
            v = check.variants(H["A"], D["A"], seed, h)
            for m in ("self", "swap"):
                check.require(check.digest(v[m], H["G"], H["F"]) == a["inputs"]["state_sha256"][h][m],
                              f"{seed} {h} {m}: state differs from the audit")
            key = f"{seed}-{h}"
            bodies[key], swaps[key] = H["A"], v["swap"]
            meta[key] = facts(H["A"], D["A"], v["swap"], a["hosts"][h])
    top = max(float(A.sum(axis=0).max()) for A in bodies.values())
    colors = primaries()
    data = {"top": top, "y0": Y0, "colors": colors.tolist(), "n": 128, "seeds": list(SEEDS),
            "meta": meta, "blobs": {k: pack(A) for k, A in bodies.items()}}
    css = ["#%02x%02x%02x" % tuple(encode(c)) for c in colors]
    page = PAGE.replace("/*COLORS*/", "".join(f"--c{i + 1}:{c};" for i, c in enumerate(css)))
    page = page.replace("/*DATA*/", json.dumps(data, sort_keys=True, separators=(",", ":"), allow_nan=False))
    if report:
        report.mkdir(parents=True)
        for k in bodies:
            views = {"gray_self": picture(bodies[k], top), "gray_swap": picture(swaps[k], top),
                     "mix_self": picture(bodies[k], top, colors), "mix_swap": picture(swaps[k], top, colors)}
            check.require(views["gray_self"].tobytes() == views["gray_swap"].tobytes(), "gray pixels differ")
            (report / f"{k}.rgb").write_bytes(b"".join(v.tobytes() for v in views.values()))
        (report / "facts.json").write_text(json.dumps({"top": top, "colors": css, "meta": meta}, indent=1, sort_keys=True))
    return page


def main(argv):
    ap = argparse.ArgumentParser(allow_abbrev=False)
    ap.add_argument("--root", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--report", type=Path)
    a = ap.parse_args(argv)
    for p in (a.out, a.report):
        check.require(p is None or not p.exists(), f"already exists: {p}")
    page = build(a.root, a.report).encode()
    with open(a.out, "xb") as f:
        f.write(page)
    print(len(page), hashlib.sha256(page).hexdigest())


PAGE = r"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Same body outside, different mix inside</title>
<link rel="icon" href="data:,">
<style>
:root{/*COLORS*/--bg:#0f0e0c;--pit:#000;--line:#2c2823;--line2:#6a6256;--ink:#f5eee0;--soft:#c0b6a6;--quiet:#9c9283;--px:320px;--twin:256px;
--serif:"Iowan Old Style","Palatino Linotype",Palatino,"Book Antiqua","Liberation Serif",Georgia,serif;
--sans:"Avenir Next","Helvetica Neue","Segoe UI",Roboto,"Liberation Sans",Arial,sans-serif}
*{box-sizing:border-box}html{background:var(--bg);-webkit-text-size-adjust:100%}
body{margin:0;color:var(--ink);font:400 15px/1.45 var(--sans)}
h1,h2,p,figure,table{margin:0}h1,.say{font-family:var(--serif);font-weight:400}h2{font:600 15px/1.3 var(--sans)}
button{font:inherit;color:inherit;background:none;border:0;padding:0;cursor:pointer;touch-action:manipulation}
:focus-visible{outline:2px solid var(--ink);outline-offset:3px}
.num,td{font-variant-numeric:tabular-nums lining-nums}
.wrap{max-width:1480px;margin:0 auto;padding:14px 32px 48px}
h1{font-size:clamp(29px,3.1vw,44px);line-height:1.04;letter-spacing:-.02em;text-wrap:balance}
.head{display:flex;flex-wrap:wrap;gap:4px 28px;align-items:baseline}.tag{font-size:15px;font-weight:600;border-bottom:2px solid var(--ink);padding-bottom:2px}
.intro{color:var(--soft);margin-top:7px;text-wrap:pretty}.intro b{color:var(--ink);font-weight:600}
.stage{display:grid;grid-template-columns:calc(2*var(--px) + 16px) minmax(0,1fr);gap:0 28px;margin-top:10px;padding-top:9px;border-top:1px solid var(--line)}
.say{font-size:clamp(20px,1.9vw,27px);line-height:1.25;min-height:1.25em;margin-bottom:7px}
.pair{display:grid;grid-template-columns:var(--px) var(--px);gap:0 16px}
.cap{color:var(--soft);font-size:14px;line-height:1.35;margin:1px 0 7px}.pair h2{margin-bottom:6px;align-self:end}.pair figure{display:grid;grid-template-rows:subgrid;grid-row:span 4;min-width:0}
.pic{position:relative;background:var(--pit);cursor:crosshair}
.pic canvas{display:block;width:100%;height:100%;image-rendering:pixelated}
.big{width:var(--px);height:var(--px)}.small{width:var(--twin);height:var(--twin)}
.spot{position:absolute;width:17px;height:17px;margin:-8.5px 0 0 -8.5px;border:1.5px solid #fff;border-radius:50%;box-shadow:0 0 0 1.5px #000,inset 0 0 0 1px #000;pointer-events:none}
.split{display:flex;height:9px;margin-top:8px;background:#777}.split i{display:block;height:100%}
.split i:nth-child(1),.k1{background:var(--c1)}.split i:nth-child(2),.k2{background:var(--c2)}.split i:nth-child(3),.k3{background:var(--c3)}
.off .split i{background:none}
.tot{display:flex;justify-content:space-between;gap:4px;color:var(--soft);font-size:13.5px;margin-top:4px;height:20px;white-space:nowrap}
.tot b{color:var(--ink);font-weight:600}.tot i{display:inline-block;width:10px;height:10px;margin-right:5px}
.act{display:flex;align-items:center;gap:10px 26px;flex-wrap:wrap;margin-top:12px}
#reveal{min-height:50px;padding:0 24px;background:var(--ink);color:#15130f;font-weight:600;font-size:17px;min-width:184px}
#reveal:hover{background:#fff}
.key{display:flex;gap:4px 18px;flex-wrap:wrap;font-size:14px;color:var(--soft)}.key span{white-space:nowrap}
.key i{display:inline-block;width:13px;height:13px;margin-right:7px;vertical-align:-1.5px}
.rail{display:flex;flex-direction:column;gap:14px;min-width:0;max-width:330px}
.rail .cap{margin-bottom:7px}
table{border-collapse:collapse;width:100%;font-size:14px}td,th{padding:4px 0 4px 8px;text-align:right;font-weight:400;white-space:nowrap}
th{color:var(--quiet);font-size:13px}td:first-child,th:first-child{padding-left:0;text-align:left;color:var(--soft)}
tr+tr{border-top:1px solid var(--line)}th i{display:inline-block;width:10px;height:10px;margin-right:4px}
.note{color:var(--soft);font-size:14px;min-height:2.9em;margin-top:6px}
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
.bars i{display:block;background:#5d564b;margin-top:2px}.w[aria-pressed=true] .on i{background:var(--ink)}.w[aria-pressed=true] .on{color:var(--ink)}
.w b{font-weight:600;font-size:14.5px}
.fine{color:var(--soft);font-size:14px;max-width:112ch;margin-top:20px;display:grid;gap:8px}
@media(max-width:1099px){.stage{grid-template-columns:minmax(0,1fr)}.rail{flex-direction:row;gap:24px;margin-top:22px;max-width:none}.rail>div:last-child{flex:1;min-width:0;max-width:430px}}
@media(max-width:719px){.wrap{padding:16px 16px 40px}.pair{gap:0 10px}.stage{margin-top:12px;padding-top:10px}.say{min-height:2.5em}
.cap{font-size:13px}.tot{display:grid;height:60px;gap:0;line-height:20px}.act{margin-top:10px}#reveal{width:100%}
.rail{flex-direction:column;gap:18px}.rail>div:last-child{max-width:none}.donor{display:grid;grid-template-columns:var(--px) minmax(0,1fr);gap:0 14px}.donor .pic{grid-column:1;grid-row:1/3}.donor h2{grid-column:2;align-self:end}.donor .cap{grid-column:2}
#worlds{grid-template-columns:repeat(5,minmax(0,1fr));gap:4px}.bars{gap:3px}.bars span{width:48%;font-size:12px}}
</style></head><body class="off"><main class="wrap">
<div class="head"><h1>Same body outside. Different mix inside.</h1><p class="tag">Copy proportions: the discarded alternative</p></div>
<p class="intro">Every pixel is an amount of simulated matter, split among three channels. The body on the right keeps every amount but copies each split from the same spot in its twin, which was led around the same loop the other way. This rule was dropped before any run: where the twin is nearly empty, a trace can recolor a large area. <b>The study does not use it. The clock has not started,</b> and this is not a result or a prediction.</p>
<section class="stage" aria-label="The two bodies">
<div><p class="say" id="say" aria-live="polite"></p>
<div class="pair">
<figure><h2>Untouched</h2><div class="pic big" tabindex="0" role="img" data-v="self"><canvas width="128" height="128"></canvas><div class="spot"></div></div><div class="split" data-v="self"><i></i><i></i><i></i></div><p class="tot num" data-v="self"></p></figure>
<figure><h2>Twin&#8217;s mix copied in</h2><div class="pic big" tabindex="0" role="img" data-v="swap"><canvas width="128" height="128"></canvas><div class="spot"></div></div><div class="split" data-v="swap"><i></i><i></i><i></i></div><p class="tot num" data-v="swap"></p></figure>
</div>
<div class="act"><button id="reveal" aria-pressed="false">Look inside</button>
<p class="key"><span><i class="k1"></i>Channel 1</span><span><i class="k2"></i>Channel 2</span><span><i class="k3"></i>Channel 3</span><span>Brighter means more mass</span></p></div></div>
<div class="rail">
<div class="donor"><h2>The twin</h2><p class="cap" id="twincap"></p><div class="pic small" tabindex="0" role="img" data-v="twin"><canvas width="128" height="128"></canvas><div class="spot"></div></div></div>
<div><h2>At the circled spot</h2>
<table><thead><tr><th>Percent in each</th><th>Mass</th><th><i class="k1"></i>1</th><th><i class="k2"></i>2</th><th><i class="k3"></i>3</th></tr></thead><tbody id="local"></tbody></table>
<p class="note" id="note"></p>
<div class="links"><button class="link" id="peak">Biggest change</button><button class="link" id="thin">Biggest where the twin is nearly empty</button></div></div>
</div></section>
<section class="worlds"><div class="whead"><h2>Percent of mass that changes channel under this copy, all ten pairs</h2>
<div class="seg" role="group" aria-label="Which body is edited">Edit the body that went<button data-h="cw">clockwise</button><button data-h="ccw">counterclockwise</button></div>
<button class="link" id="jump"></button></div>
<div id="worlds"></div></section>
<section class="fine"><p id="thinline"></p>
<p>Light is proportional to mass, on one scale for all ten pairs. The three colors and the gray give off equal light for equal mass, so color cannot make a faint spot look heavy. Food and local traits stay with the edited body and are not drawn. The dish wraps around at its edges.</p>
<p id="round"></p></section>
</main>
<script>
"use strict";
const DATA=/*DATA*/;
const N=DATA.n,$=s=>document.querySelector(s),$$=s=>[...document.querySelectorAll(s)],bodies=new Map();
const S={w:106,h:"cw",inside:false,t:0,spot:[0,0]};
const key=(w=S.w,h=S.h)=>w+"-"+h,other=h=>h==="cw"?"ccw":"cw",M=()=>DATA.meta[key()],WAY={cw:"clockwise",ccw:"counterclockwise"};
async function body(k){
  if(!bodies.has(k))bodies.set(k,(async()=>{
    const z=Uint8Array.from(atob(DATA.blobs[k]),c=>c.charCodeAt(0));
    const b=await new Response(new Blob([z]).stream().pipeThrough(new DecompressionStream("deflate"))).arrayBuffer();
    if(b.byteLength!==N*N*10)throw Error("picture data has the wrong size");
    return{mass:new Float32Array(b,0,N*N),mix:new Uint16Array(b,4*N*N,3*N*N)}})());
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
  paint(c("self"),host.mass,host.mix,S.t);paint(c("swap"),host.mass,twin.mix,S.t);paint(c("twin"),twin.mass,twin.mix,S.t)}
const DIG="⁰¹²³⁴⁵⁶⁷⁸⁹",pc=v=>(100*v).toFixed(2)+"%",part=v=>v<.0005?"<0.1":v>.9995?">99.9":(100*v).toFixed(1);
const sci=v=>{if(v<1e-30)return"under 10⁻³⁰";const[a,e]=v.toExponential(1).split("e");return a+" × 10"+(e<0?"⁻":"")+[...String(Math.abs(e))].map(c=>DIG[c]).join("")};
const mass=v=>v>=.001?v.toFixed(4):sci(v),tot=v=>v<.00005?"<0.01%":pc(v);
function words(){
  const m=M(),on=S.inside,tw=WAY[other(S.h)];
  document.body.classList.toggle("off",!on);
  $("#reveal").textContent=on?"Hide the mix":"Look inside";$("#reveal").setAttribute("aria-pressed",on);
  $("#say").innerHTML=on?`<span class="num" id="moved">${pc(m.moved)}</span> of the mass changed channel. The density picture did not change.`:`Two identical pictures: <span class="num" id="diff">${m.diff32}</span> of ${(N*N).toLocaleString("en-US")} pixels differ.`;
  for(const[v,s]of[["self",m.before],["swap",m.after]]){
    $$(`.split[data-v=${v}] i`).forEach((e,i)=>e.style.width=100*s[i]+"%");
    $(`.tot[data-v=${v}]`).innerHTML=on?s.map((x,i)=>`<span><i class="k${i+1}"></i>${i+1}: <b>${tot(x)}</b></span>`).join(""):"<span>Mix hidden</span>"}
  $("#twincap").textContent=`Went ${tw}. Lends its mix, not its mass.`;
  const nm={self:`World ${S.w}, ${WAY[S.h]} body, untouched`,swap:`World ${S.w}, ${WAY[S.h]} body with its twin's proportions copied in`,twin:`World ${S.w}, the ${tw} twin`};
  $$(".pic").forEach(e=>e.setAttribute("aria-label",nm[e.dataset.v]+(on?", colored by channel":", density in gray")+". Arrow keys move the circled spot."));
  $$(".w").forEach(e=>{e.setAttribute("aria-pressed",+e.dataset.w===S.w);e.querySelectorAll("span").forEach(s=>s.classList.toggle("on",s.dataset.h===S.h))});
  $$(".seg button").forEach(e=>e.setAttribute("aria-pressed",e.dataset.h===S.h));
  $("#jump").textContent=key()===MOST?"Back to world 106, clockwise":`See the largest: world ${MOST.split("-")[0]}, ${WAY[MOST.split("-")[1]]}, ${pc(DATA.meta[MOST].moved)}`;
  $("#thinline").innerHTML=`<span class="num" id="thinshare">${pc(m.thin)}</span> of this body&#8217;s change is at spots where the twin has less than a millionth of the mass found here. The copy still uses the twin&#8217;s proportions there, however little it holds.`;
  $("#round").innerHTML=`The density images are identical as 32 bit numbers, the precision drawn here. In the 64 bit states, <span class="num" id="diff64">${m.diff64.toLocaleString("en-US")}</span> cells differ by rounding, by at most <span class="num" id="resid">${sci(m.resid)}</span> relative to the cell&#8217;s mass or to 1, whichever is larger.`;
  local()}
function local(){
  const[y,x]=S.spot,i=y*N+x,n=N*N,on=S.inside,f=(b,c)=>b.mix[c*n+i]/65535,a=host.mass[i],q=twin.mass[i];
  const row=(name,m,b)=>`<tr><td>${name}</td><td>${mass(m)}</td>${[0,1,2].map(c=>`<td>${on?part(f(b,c)):"?"}</td>`).join("")}</tr>`;
  $("#local").innerHTML=row("Untouched",a,host)+row("After copy",a,twin)+row("Twin",q,twin);
  $("#note").textContent=q<1e-6*a?"The twin is nearly empty here. Its proportions still decide the new mix.":"The mass stays. The split comes from the twin.";
  $$(".spot").forEach(e=>{e.style.left=(x+.5)/N*100+"%";e.style.top=(y+.5)/N*100+"%"});
  const eq=p=>!!p&&p[0]===y&&p[1]===x;$("#peak").setAttribute("aria-pressed",eq(M().peak));$("#thin").setAttribute("aria-pressed",eq(M().thinpeak))}
const MOST=Object.keys(DATA.meta).reduce((a,b)=>DATA.meta[b].moved>DATA.meta[a].moved?b:a);
let ask=0;
async function choose(w,h){
  const me=++ask,[a,b]=await Promise.all([body(key(w,h)),body(key(w,other(h)))]);if(me!==ask)return;
  S.w=w;S.h=h;host=a;twin=b;S.spot=[...M().peak];draw();words();save();document.body.dataset.shown=key()+(S.inside?"-inside":"")}
const save=()=>{try{history.replaceState(null,"","#"+key()+(S.inside?"-inside":""))}catch{}};
let raf=0;
function reveal(on){
  S.inside=on;words();save();cancelAnimationFrame(raf);const from=S.t,to=on?1:0;
  const done=()=>{S.t=to;draw();document.body.dataset.shown=key()+(on?"-inside":"")};
  if(matchMedia("(prefers-reduced-motion:reduce)").matches)return done();
  let t0;const step=now=>{t0??=now;const u=Math.min(1,(now-t0)/550);if(u>=1)return done();S.t=from+(to-from)*u*u*(3-2*u);draw();raf=requestAnimationFrame(step)};
  raf=requestAnimationFrame(step)}
// Every grid cell covers the same whole number of screen pixels.
function size(){
  const r=devicePixelRatio||1,W=$(".wrap"),cs=getComputedStyle(W),w=W.clientWidth-parseFloat(cs.paddingLeft)-parseFloat(cs.paddingRight),wide=innerWidth>=1100,phone=innerWidth<720;
  let p=(w-(phone?10:16)-(wide?28+284:0))/2;if(!phone)p=Math.min(p,Math.max(256,innerHeight-334));
  const fit=v=>Math.max(1,Math.floor(v*r/N+1e-6))*N/r,px=fit(p);
  document.documentElement.style.setProperty("--px",px+"px");document.documentElement.style.setProperty("--twin",(phone?px:fit(Math.min(256,px)))+"px")}
$("#worlds").innerHTML=DATA.seeds.map(w=>{const v=h=>100*DATA.meta[key(w,h)].moved,big=100*DATA.meta[MOST].moved,bar=h=>`<span data-h="${h}">${v(h)<9.95?v(h).toFixed(1):v(h).toFixed(0)}<i style="height:${(v(h)/big*58).toFixed(3)}px"></i></span>`;
  return`<button class="w num" data-w="${w}" aria-label="World ${w}: clockwise body ${v("cw").toFixed(2)} percent, counterclockwise body ${v("ccw").toFixed(2)} percent"><div class="bars">${bar("cw")}${bar("ccw")}</div><b>${w}</b></button>`}).join("");
$("#reveal").onclick=()=>reveal(!S.inside);
$$(".w").forEach(e=>e.onclick=()=>choose(+e.dataset.w,S.h));$$(".seg button").forEach(e=>e.onclick=()=>choose(S.w,e.dataset.h));
$("#jump").onclick=()=>{const[w,h]=(key()===MOST?"106-cw":MOST).split("-");choose(+w,h)};
$("#peak").onclick=()=>{S.spot=[...M().peak];local()};$("#thin").onclick=()=>{if(M().thinpeak){S.spot=[...M().thinpeak];local()}};
$$(".pic").forEach(e=>{
  e.onclick=v=>{const b=e.getBoundingClientRect(),q=a=>Math.min(N-1,Math.max(0,Math.floor(a*N)));S.spot=[q((v.clientY-b.top)/b.height),q((v.clientX-b.left)/b.width)];local()};
  e.onkeydown=v=>{const d={ArrowUp:[-1,0],ArrowDown:[1,0],ArrowLeft:[0,-1],ArrowRight:[0,1]}[v.key];if(!d)return;v.preventDefault();S.spot=S.spot.map((a,i)=>(a+d[i]+N)%N);local()}});
addEventListener("resize",size);size();
const at=location.hash.match(/^#(1\d\d)-(cw|ccw)(-inside)?$/),ok=at&&DATA.seeds.includes(+at[1]);
if(ok&&at[3]){S.inside=true;S.t=1}
choose(ok?+at[1]:106,ok?at[2]:"cw").catch(e=>{$("#say").textContent="This page could not open its pictures: "+e.message});
</script></body></html>
"""

if __name__ == "__main__":
    try:
        main(sys.argv[1:])
    except (check.CheckError, OSError, KeyError, ValueError) as e:
        sys.exit(f"ERROR {type(e).__name__}: {e}")
