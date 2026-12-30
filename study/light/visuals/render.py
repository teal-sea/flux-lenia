#!/usr/bin/env python3
"""Render archived observations, never simulate. Requires NumPy and Pillow.
Run from the repository root: python -B study/light/visuals/render.py
Optionally use --screen PATH for an already unpacked capture.
"""
import os
for key in ('OPENBLAS_NUM_THREADS', 'OMP_NUM_THREADS', 'MKL_NUM_THREADS'):
    os.environ[key] = '1'
if hasattr(os, 'sched_getaffinity'):
    os.sched_setaffinity(0, {min(os.sched_getaffinity(0))})
import argparse
import hashlib
import io
import json
from pathlib import Path
import tarfile
import numpy as np
from PIL import Image, ImageDraw, ImageFont, __version__ as pillow_version

ROOT = Path(__file__).resolve().parents[3]
OUT = Path(__file__).resolve().parent
RESULT = ROOT / 'study/light/results/fable'
LAYOUTS = ('core', 'edge', 'disp0')
NAMES = ('Core', 'Edge', 'Scattered')
TIMES = (0, 100, 200, 300, 400)
BG = (0, 0, 0)
DISH = (12, 12, 14)
WHITE = (237, 237, 233)
MUTED = (167, 171, 177)
BLUE = (99, 158, 234)
MIX = (205, 217, 207)
AMBER = (255, 184, 96)
W = 760
XS = (20, 264, 508)
SIZE = 232

def digest(b):
    return hashlib.sha256(b).hexdigest()

def source_files(screen):
    wanted = {'starts/s2101.npz'}
    for lay in LAYOUTS:
        wanted |= {f'{kind}/s2101_d040_{lay}_pN.{ext}' for kind, ext in (('frames','npz'),('records','json'))}
    if screen:
        return {name: (screen/name).read_bytes() for name in sorted(wanted)}
    found = {}
    with tarfile.open(RESULT/'raw/collect.tar.gz', 'r:gz') as outer:
        nested = outer.extractfile('results.tar.gz')
        with tarfile.open(fileobj=nested, mode='r|gz') as inner:
            for member in inner:
                name = member.name.removeprefix('./').removeprefix('screen/')
                if name in wanted and member.isfile():
                    found[name] = inner.extractfile(member).read()
    assert set(found) == wanted, ('Missing archived inputs', wanted-set(found))
    return found

def load_data(files):
    with np.load(io.BytesIO(files['starts/s2101.npz']), allow_pickle=False) as z:
        mass0 = z['A0'].sum(axis=0)
        gates = {lay:z['gate_'+lay] for lay in LAYOUTS}
    data, records = {}, {}
    for lay in LAYOUTS:
        key = 's2101_d040_'+lay+'_pN'
        r = json.loads(files['records/'+key+'.json'])
        b = files['frames/'+key+'.npz']
        assert digest(b) == r['frames_sha256']
        assert r['spawn'] == 2101 and r['lamp_pos'] == [25.6,64.0]
        assert abs(np.sum(mass0*gates[lay])/mass0.sum() - .4) < 1e-12
        with np.load(io.BytesIO(b), allow_pickle=False) as z:
            assert list(z['times']) == [100,200,300]
            data[lay] = [(mass0,gates[lay]), *[(m.astype(float),g.squeeze().astype(float)) for m,g in zip(z['a_tot'],z['gate'])], (z['final_a_tot'].astype(float),z['final_gate'].squeeze().astype(float))]
        records[lay] = r
    assert len({r['a0_digest'] for r in records.values()}) == 1
    return data, records

def font(size):
    return ImageFont.load_default(size=size)

def text(im, xy, s, size=24, fill=WHITE, anchor='lt'):
    d=ImageDraw.Draw(im)
    box=d.textbbox(xy,s,font=font(size),anchor=anchor)
    assert box[0]>=0 and box[1]>=0 and box[2]<=im.width and box[3]<=im.height, (s,box)
    d.text(xy,s,font=font(size),fill=fill,anchor=anchor)

def colors(g):
    g=np.clip(g,0,1)
    lo=np.minimum(g/.4,1)[...,None]
    hi=np.maximum((g-.4)/.6,0)[...,None]
    return np.array(BLUE)*(1-lo)+np.array(MIX)*lo*(1-hi)+np.array(AMBER)*hi

def field(m,g,peak):
    # Fixed nonlinear density display, shared across every layout and time.
    a=np.sqrt(np.clip(m/peak,0,1))[...,None]
    rgb=np.rint(np.array(DISH)*(1-a)+colors(g)*a).astype('uint8')
    return Image.fromarray(rgb).resize((SIZE,SIZE), Image.Resampling.NEAREST)

def panel(im,x,y,m,g,peak):
    im.paste(field(m,g,peak),(x,y))
    d=ImageDraw.Draw(im)
    d.rectangle((x-1,y-1,x+SIZE,y+SIZE),outline=(52,54,58))
    # A ring marks the recorded lamp position, not a moving body or light field.
    cx=x+64/128*SIZE; cy=y+25.6/128*SIZE
    d.ellipse((cx-5,cy-5,cx+5,cy+5),outline=WHITE,width=2)
    d.line((cx,cy-10,cx,cy-7),fill=WHITE,width=1)

def legend(im,y):
    text(im,(20,y),'Local sensitivity',22)
    for x,g,label in ((280,0,'0%'),(440,.4,'40%'),(610,1,'100%')):
        ImageDraw.Draw(im).rectangle((x,y,x+22,y+22), fill=tuple(np.rint(colors(np.array(g))).astype(int)))
        text(im,(x+32,y),label,22)
    text(im,(20,y+34),'Brightness = density   ·   same scale in every dish',20,MUTED)

def animation_frame(data,peak,i):
    im=Image.new('RGB',(W,544),BG)
    text(im,(20,20),'Same pattern. Different sensing.',32)
    text(im,(20,66),'40% of starting mass senses light',25,MUTED)
    for x,name in zip(XS,NAMES): text(im,(x+SIZE/2,112),name,27,anchor='mt')
    for x,lay in zip(XS,LAYOUTS): panel(im,x,150,*data[lay][i],peak)
    text(im,(20,399),f'Step {TIMES[i]} / 400',23)
    text(im,(740,399),'North lamp  ·  start 2101',21,MUTED,anchor='rt')
    legend(im,439)
    text(im,(20,510),'Redistribution, not an intact swimmer.',24)
    return im

def still(data,peak,readout):
    im=Image.new('RGB',(W,1240),BG)
    text(im,(20,20),'Sensitivity spreads with the material',31)
    text(im,(20,65),'Same start · 40% sensing mass · north lamp',24,MUTED)
    for x,name in zip(XS,NAMES): text(im,(x+SIZE/2,111),name,27,anchor='mt')
    for i,y in ((0,182),(1,470),(4,758)):
        text(im,(20,y-35),f'Step {TIMES[i]}',23)
        if i==0: text(im,(740,y-35),'Start 2101 · scattered layout 0',20,MUTED,anchor='rt')
        for x,lay in zip(XS,LAYOUTS): panel(im,x,y,*data[lay][i],peak)
    legend(im,1011)
    text(im,(20,1093),'Mixing across all 12 starts',27)
    vals=readout['median_mass_pct_in_band']
    for x,name,key in zip(XS,NAMES,('core','edge','scattered')):
        text(im,(x,1136),f'{vals[key][-1]:.1f}%',33, MIX)
    text(im,(20,1181),'Step 400: mass at 30-50% sensitivity (median).',21,MUTED)
    text(im,(20,1210),'Redistribution, not an intact swimmer.',23)
    return im

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--screen',type=Path)
    ap.add_argument('--out',type=Path,default=OUT)
    args=ap.parse_args()
    args.out.mkdir(parents=True,exist_ok=True)
    files=source_files(args.screen)
    data,records=load_data(files)
    peak=max(float(m.max()) for frames in data.values() for m,g in frames)
    readout=json.loads((RESULT/'audit/readout.json').read_bytes())
    scores=json.loads((RESULT/'scored/starts.json').read_bytes())
    # Read-only cross-reference: these are three north-lamp examples, not aggregate wins.
    approaches={lay:scores['2101']['layouts'][lay]['lamps']['pN']['whole_approach'] for lay in LAYOUTS}
    frames=[animation_frame(data,peak,i) for i in range(5)]
    # A single palette for all five samples avoids palette flicker. No temporal interpolation.
    atlas=Image.new('RGB',(W,544*5))
    for i,im in enumerate(frames): atlas.paste(im,(0,i*544))
    palette=atlas.quantize(colors=256,method=Image.Quantize.MEDIANCUT,dither=Image.Dither.NONE)
    indexed=[im.quantize(palette=palette,dither=Image.Dither.NONE) for im in frames]
    indexed[0].save(args.out/'placement.gif',save_all=True,append_images=indexed[1:],duration=[1800,1200,1200,1200,2400],loop=0,disposal=2,optimize=False)
    still(data,peak,readout).save(args.out/'mixing.png',optimize=True)
    receipt={'seed':2101,'lamp':'pN','scattered_layout':'disp0','steps':TIMES,'duration_ms':[1800,1200,1200,1200,2400],'density_peak':peak,'display':'sqrt(density/shared_peak); sensitivity color; nearest-neighbor pixels; full 128x128 dish','source_sha256':{k:digest(v) for k,v in sorted(files.items())},'north_whole_approach':approaches,'numpy':np.__version__,'pillow':pillow_version,'assets':{name:{'sha256':digest((args.out/name).read_bytes()),'bytes':(args.out/name).stat().st_size} for name in ('placement.gif','mixing.png')}}
    receipt['analysis_sha256'] = {name:digest((RESULT/name).read_bytes()) for name in ('audit/readout.json','scored/starts.json')}
    (args.out/'provenance.json').write_text(json.dumps(receipt,indent=2)+'\n')
    print(json.dumps(receipt,indent=2))

if __name__=='__main__': main()
