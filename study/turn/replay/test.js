"use strict";
// node test.js PAGE.html EXPECTED.json SCORE.json OUTDIR   (practice and study builds alike)
const fs=require("fs"),path=require("path"),url=require("url"),crypto=require("crypto");
const {chromium}=require(process.env.PLAYWRIGHT||require("os").homedir()+"/.hermes/hermes-agent/node_modules/.pnpm/playwright@1.65.0/node_modules/playwright");
const [page_,exp_,score_,out]=process.argv.slice(2);fs.mkdirSync(out,{recursive:true});
const EXP=JSON.parse(fs.readFileSync(exp_)),SCORE=JSON.parse(fs.readFileSync(score_)),href=url.pathToFileURL(path.resolve(page_)).href;
const checks=[],noise=[],PAGE_SHA=crypto.createHash("sha256").update(fs.readFileSync(page_)).digest("hex");
const ok=(name,pass,info)=>{checks.push({name,pass:!!pass,...(info===undefined?{}:{info})});if(!pass)console.log("FAIL",name,JSON.stringify(info??"").slice(0,400))};
const seeds=SCORE.worlds.map(w=>w.seed),open0=seeds.includes(106)?106:seeds[0],NAMES=["cw_self","cw_swap","ccw_self","ccw_swap"];
const settle=(p,w,i)=>p.waitForFunction(k=>document.body.dataset.shown===k,`${w}:${i}`);
const grab=()=>[...document.querySelectorAll(".movie canvas")].map(c=>{const d=c.getContext("2d").getImageData(0,0,128,128).data,g=new Uint8Array(16384);let color=0;for(let i=0;i<16384;i++){g[i]=d[4*i];if(d[4*i+1]!==g[i]||d[4*i+2]!==g[i]||d[4*i+3]!==255)color++}let s="";for(const v of g)s+=String.fromCharCode(v);return[btoa(s),color]});
const hashes=a=>a.map(([b])=>crypto.createHash("sha256").update(Buffer.from(b,"base64")).digest("hex"));
const layout=p=>p.evaluate(()=>{const W=document.documentElement.clientWidth,bad=[];
  for(const e of document.querySelectorAll("body *")){if(e.closest("details:not([open])")&&e.tagName!=="SUMMARY")continue;const b=e.getBoundingClientRect();if(b.width&&(b.right>W+.5||b.left<-.5))bad.push(e.tagName+"."+e.className)}
  const c=[...document.querySelectorAll(".movie canvas")].map(e=>e.getBoundingClientRect());
  const small=[...document.querySelectorAll("button,select,summary,#scrub")].filter(e=>e.offsetWidth&&(e.offsetWidth<44||e.offsetHeight<44)).map(e=>e.textContent.slice(0,20));
  return{bad:bad.slice(0,5),wide:document.documentElement.scrollWidth-W,size:c[0].width,same:c.every(b=>b.width===c[0].width&&b.height===c[0].width),rows:c[0].top===c[1].top&&c[2].top===c[3].top&&c[0].left===c[2].left&&c[1].left===c[3].left,small}});
const good=o=>!o.bad.length&&o.wide<=0&&o.same&&o.rows&&!o.small.length;
(async()=>{const t0=Date.now(),browser=await chromium.launch({executablePath:"/usr/bin/chromium",args:["--no-sandbox","--disable-gpu"]});
const open=async(o,hash="",w=open0)=>{const c=await browser.newContext({offline:true,...o}),p=await c.newPage();p.on("console",m=>{if(!/willReadFrequently/.test(m.text()))noise.push(m.type()+" "+m.text())});p.on("pageerror",e=>noise.push(String(e)));p.on("request",r=>{if(!/^(file|data|blob):/.test(r.url()))noise.push("request "+r.url())});await p.goto(href+hash);await settle(p,w,0);return p};
try{
  ok("expected file belongs to this page",EXP.page_sha256===PAGE_SHA);
  const p=await open({viewport:{width:1440,height:900}});
  const text=await p.evaluate(()=>document.body.textContent);
  ok(`opens on world ${open0}, paused at update 0`,await p.textContent("#play")==="Play"&&(await p.textContent("#clock")).startsWith("Update 0 of"));
  ok("practice label only on a practice build",await p.isVisible("#practice")===SCORE.practice&&(!SCORE.practice||/PRACTICE BUILD/.test(text)));
  ok("worlds in numerical order",(await p.$$eval("#worlds button",b=>b.map(e=>+e.dataset.w))).join()===seeds.join());
  ok("no dash characters, links or outside sources",await p.evaluate(()=>!/[\u2013\u2014]/.test(document.body.innerText)&&!document.querySelector("a[href],[src]")));
  if(SCORE.panel){const t=await p.textContent("#panel");ok("panel counts worlds from the score",t==="Of 10 worlds: 2 readable misses, 8 inconclusive worlds, no candidates."&&SCORE.panel.status_miss.length===2&&SCORE.panel.status_unreadable.length===8&&SCORE.panel.status_candidate.length===0,t)}
  else ok("practice shows no panel count",/no panel/.test(await p.textContent("#panel")));
  await p.screenshot({path:path.join(out,"desk-open.png")});
  const fold=await p.evaluate(()=>{const top=document.querySelector(".transport").getBoundingClientRect().top;return[Math.max(...[...document.querySelectorAll(".movie canvas")].map(e=>e.getBoundingClientRect().bottom)),top,document.querySelector("#play").getBoundingClientRect().bottom]});ok("all four movies and the controls on the first 1440x900 screen, not covered",fold[0]<=fold[1]&&fold[2]<=900,fold);
  const wrong=[],words=[],gapWrong=[];let n=0,g=0;
  for(const w of SCORE.worlds){
    await p.click(`#worlds button[data-w="${w.seed}"]`);await settle(p,w.seed,0);
    // one round trip per world: the real step button, then the canvas pixels of each saved picture
    const all=await p.evaluate(`(()=>{const out=[];for(let i=0;i<25;i++){if(i)document.querySelector("#next").click();out.push({s:(${grab})(),shown:document.body.dataset.shown,clock:document.querySelector("#clock").textContent,gap:[...document.querySelectorAll(".gap")].map(e=>[e.dataset.h,e.innerText,e.nextElementSibling.dataset.v,e.nextElementSibling.nextElementSibling.dataset.v]),lean:[...document.querySelectorAll(".lean")].map(e=>e.textContent)})}return out})()`);
    for(let i=0;i<25;i++){
      const{s,shown:at_,clock:c,lean,gap}=all[i],h=hashes(s);
      gap.forEach(([side,text,l,r],k)=>{g++;if(side!==["cw","ccw"][k]||l!==side+"_self"||r!==side+"_swap"||text!==`Same ${side==="cw"?"clockwise":"counterclockwise"} body in both: picture gap ${EXP.gaps[w.seed][side][i]}`)gapWrong.push([w.seed,i,side,text])});n+=4;if(at_!==`${w.seed}:${i}`)words.push([w.seed,i,"shown",at_]);
      h.forEach((x,k)=>{if(x!==EXP.frames[w.seed][k][i]||s[k][1])wrong.push([w.seed,i,NAMES[k]])});
      if(!c.startsWith(`Update ${EXP.t[i].toLocaleString("en-US")} of`))words.push([w.seed,i,c]);
      NAMES.forEach((name,k)=>{const[h_,m]=name.split("_"),v=w.arms[h_][m+"_fork"].side_path[i];if(lean[k]!==`side now ${(v<0?"":"+")+v.toFixed(3)}`)words.push([w.seed,i,name,lean[k]])})}
    const shown=await p.evaluate(()=>[...document.querySelectorAll("tr[data-arm]")].flatMap(r=>[...r.querySelectorAll("td")].map(td=>[r.dataset.arm,td.dataset.h,td.querySelector("b").textContent,td.textContent])));
    if(shown.length!==32)words.push([w.seed,"rows",shown.length]);
    for(const[arm,h,head,cell]of shown){const a=w.arms[h][arm],want=a.call?`Exit ${a.call>0?"plus":"minus"}.`:"Neither exit.";
      if(head!==want||(!a.call&&!a.failed.every(f=>cell.includes(f.replace("_"," ")))))words.push([w.seed,arm,h,head,want])}
    const title=await p.textContent("#verdict"),status={candidate:"turn candidate",miss:"readable miss",unreadable:"inconclusive"}[w.status];
    if(title!==(SCORE.practice?"Practice readout: ":`World ${w.seed}: `)+status)words.push([w.seed,title]);
  }
  ok(`all four canvases show the expected saved frame (${n} frames)`,!wrong.length&&n===seeds.length*100,wrong.slice(0,5));
  ok("update numbers, side readings, 32 calls with reasons, and verdicts match the score",!words.length,words.slice(0,5));
  ok(`every printed picture gap matches the unrounded data (${g})`,!gapWrong.length&&g===seeds.length*50,gapWrong.slice(0,5));
  const printed=()=>p.$$eval(".gap b",e=>e.map(x=>x.textContent));
  await p.click(`#worlds button[data-w="${open0}"]`);await settle(p,open0,0);
  await p.click("#jump");await settle(p,open0,12);ok("jump button shows the middle saved picture with its gaps",(await printed()).join()===["cw","ccw"].map(h=>EXP.gaps[open0][h][12]).join());
  if(!SCORE.practice){const got=[];for(const i of[0,1,12,24]){await p.$eval("#scrub",(e,v)=>{e.value=v;e.dispatchEvent(new Event("input"))},i);await settle(p,106,i);got.push((await printed())[1])}
    ok("world 106 counterclockwise gap at 0, 500, 6000, 12000",got.join()==="0.0%,11.4%,37.7%,33.3%",got);
    await p.click("#jump");await settle(p,106,12);await p.screenshot({path:path.join(out,"desk-6000.png")});
    const t=await p.textContent("#result");ok("main result states the 20 unedited returns",t.startsWith("None of the 20 unedited returns sustained an exit")&&SCORE.worlds.every(x=>["cw","ccw"].every(h=>x.arms[h].self_fork.call===0)),t)}
  else ok("practice makes no result claim",await p.textContent("#result")==="");
  await p.click(`#worlds button[data-w="${seeds.at(-1)}"]`);await settle(p,seeds.at(-1),0);ok("a world change shows that world's update 0 gaps",(await printed()).join()===["cw","ccw"].map(h=>EXP.gaps[seeds.at(-1)][h][0]).join());
  const w=seeds.at(-1);await p.click("#next");await settle(p,w,1);await p.click("#rewind");await settle(p,w,0);ok("rewind returns to update 0",await p.isDisabled("#back"));
  await p.focus("#scrub");await p.keyboard.press("End");await settle(p,w,24);await p.screenshot({path:path.join(out,"desk-last.png")});
  await p.keyboard.press("ArrowLeft");await settle(p,w,23);ok("scrubber moves one saved picture",true);
  ok("back button steps",await p.click("#back").then(()=>settle(p,w,22)).then(()=>true));
  await p.selectOption("#speed","120");await p.click("#rewind");await p.click("#play");await p.waitForFunction(()=>+document.body.dataset.shown.split(":")[1]>=3);
  await p.click("#play");const at=await p.evaluate(()=>document.body.dataset.shown);await p.waitForTimeout(400);ok("pause holds the picture",at===await p.evaluate(()=>document.body.dataset.shown)&&await p.textContent("#play")==="Play",at);
  await p.click("#play");await settle(p,w,24);await p.waitForTimeout(300);ok("play stops at the last saved picture",await p.textContent("#play")==="Play");
  await p.click("#play");await p.waitForFunction(()=>+document.body.dataset.shown.split(":")[1]<20);ok("play at the end starts over",true);await p.click("#play");
  await p.evaluate(()=>document.activeElement.blur());await p.keyboard.press("Space");ok("space plays",await p.textContent("#play")==="Pause");await p.keyboard.press("Space");
  await p.click("summary");let o=await layout(p);ok("layout 1440 with every arm open",good(o),o);await p.screenshot({path:path.join(out,"desk-full.png"),fullPage:true});
  for(const[W,H]of[[1920,1080],[1280,720],[1000,800],[768,1024]]){await p.setViewportSize({width:W,height:H});await p.waitForTimeout(80);o=await layout(p);ok(`layout at ${W}x${H}`,good(o),o);if(W===1920){const f=await p.evaluate(()=>{scrollTo(0,0);return[Math.max(...[...document.querySelectorAll(".movie canvas")].map(e=>e.getBoundingClientRect().bottom)),document.querySelector(".transport").getBoundingClientRect().top]});ok("all four movies above the controls at 1920x1080",f[0]<=f[1],f)}await p.screenshot({path:path.join(out,`width-${W}.png`)})}
  await p.context().close();
  const m=await open({viewport:{width:390,height:844},deviceScaleFactor:3,isMobile:true,hasTouch:true});
  o=await layout(m);ok("phone 390 layout, two by two, 44 px targets",good(o),o);
  await m.screenshot({path:path.join(out,"phone-open.png")});
  await m.evaluate(()=>scrollTo(0,document.querySelector("#grid").getBoundingClientRect().top+scrollY-4));await m.waitForTimeout(80);
  const four=await m.evaluate(()=>[Math.max(...[...document.querySelectorAll(".movie canvas")].map(e=>e.getBoundingClientRect().bottom)),document.querySelector(".transport").getBoundingClientRect().top]);ok("phone shows all four movies above the controls at once",four[0]<=four[1],four);
  await m.screenshot({path:path.join(out,"phone-four.png")});
  const lines=await m.evaluate(()=>[...document.querySelectorAll(".gap")].map(e=>[e.getBoundingClientRect().bottom,e.nextElementSibling.getBoundingClientRect().top,parseFloat(getComputedStyle(e).fontSize)]));
  ok("phone shows both gap lines above their rows and above the controls",lines.every(l=>l[0]<=l[1]+.5&&l[0]<=four[1]&&l[2]>=13),lines);
  await m.tap("#next");await settle(m,open0,1);await m.tap("#play");await m.waitForFunction(()=>+document.body.dataset.shown.split(":")[1]>=3);await m.tap("#play");ok("taps step and play",true);
  await m.tap("summary");await m.screenshot({path:path.join(out,"phone-full.png"),fullPage:true});
  for(const W of[430,360,320]){await m.setViewportSize({width:W,height:740});await m.waitForTimeout(80);o=await layout(m);ok(`phone layout at ${W}`,good(o),o)}
  await m.context().close();
  const q=await open({viewport:{width:1280,height:800}},`#${seeds[0]}`,seeds[0]);ok("a link opens a named world",true);await q.context().close();
  ok("no console messages, errors or network requests",!noise.length,noise.slice(0,5));
}catch(e){ok("test run finished",false,String(e.stack||e))}
await browser.close();const failed=checks.filter(c=>!c.pass).length;
fs.writeFileSync(path.join(out,"test.json"),JSON.stringify({page_sha256:PAGE_SHA,practice:SCORE.practice,passed:checks.length-failed,failed,seconds:(Date.now()-t0)/1000,checks},null,1)+"\n");
console.log(`${checks.length-failed} passed, ${failed} failed, ${(Date.now()-t0)/1000} s`);process.exit(failed?1:0)})();
