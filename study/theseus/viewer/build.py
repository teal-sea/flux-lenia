"""Build the offline evidence viewer for the material itinerary study.

    python -B study/theseus/viewer/build.py --out study/theseus/viewer/index.html
    python -B study/theseus/viewer/build.py --practice --runs DIR --score SCORE --out PATH

Reads the saved captures and the finished score, and writes one HTML file with no external
requests. The share in the ring at each stop and the share at every stop so far are recounted from the
saved float64 states, and the build stops at the first disagreement. The ring pictures carry those
float64 values. Whole dish totals of dye in body and food are sums of the saved float32 frames. Room,
pooled shares and shape results are read from the score. --out must be a new file. Without --practice
it accepts only the ten study worlds. Needs NumPy.
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import math
import os
import tempfile
import zlib
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
RESULTS = HERE.parent / "results"
SEEDS, PRACTICE_SEED = tuple(range(101, 111)), 99
ARMS, DIRECTIONS = ("home", "cw", "ccw"), ("cw", "ccw")
OTHER = {"cw": "ccw", "ccw": "cw"}
CELLS, RADIUS, FRAMES = 128, 8, 41
# Ring offset (rows, columns) at stops 1..5 in each counting order, from PROTOCOL.md.
RING = {"cw": ((-32, 0), (-32, 32), (0, 32), (0, 0), (0, 0)),
        "ccw": ((0, 32), (-32, 32), (-32, 0), (0, 0), (0, 0))}
COUNTER = {"cw": (2, 3), "ccw": (4, 5)}     # marked, everything else
HOME_AT = (80, 48)      # the patch is drawn here in every world, so all four stops sit mid picture
FILMS = ("body", "mark_body", "mark_food")
KNEE, LOW = 0.02, 48    # dye film codes: 1..LOW are log spaced below KNEE, the rest linear above it
LEVELS = 127            # even steps of the body and food films, 0 to their fixed top
MAX_BYTES = 50_000_000


def need(ok, what):
    if not ok:
        raise SystemExit(f"build stopped: {what}")


def close(got, want, what):
    """Relative as well as absolute, so a wrong tiny number cannot pass as almost zero."""
    need(abs(got - want) <= 1e-10 and abs(got - want) <= 1e-9 * max(abs(got), abs(want)),
         f"{what}: arrays give {got!r}, score says {want!r}")


def sha(path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def disk(center, offset) -> np.ndarray:
    d = [(np.arange(CELLS) - c - o + 64) % CELLS - 64 for c, o in zip(center, offset)]
    return d[0][:, None] ** 2 + d[1][None, :] ** 2 <= RADIUS ** 2


def pack(raw: bytes) -> str:
    text = base64.b64encode(zlib.compress(raw, 9)).decode("ascii")
    need(zlib.decompress(base64.b64decode(text)) == raw, "a packed picture does not unpack to the same bytes")
    return text


# ------------------------------- one world -------------------------------
def load_arm(folder: Path, seed: int, arm: str, world: dict, interval: int, practice: bool,
             manifest) -> dict:
    where = f"world {seed} {arm}"
    npz = folder / f"{arm}.npz"
    side = json.loads((folder / f"{arm}.json").read_text())
    want = {"seed": seed, "arm": arm, "practice": practice, "interval": interval,
            "steps": 160 * interval, "center": world["center"], "manifest_sha256": manifest,
            "start_sha256": world["matched_execution"]["start_sha256"],
            "npz_sha256": world["matched_execution"]["npz_sha256"][arm]}
    for key, value in want.items():
        need(side.get(key) == value, f"{where}: sidecar {key} is not the scored one")
    need(sha(npz) == want["npz_sha256"], f"{where}: array file is not the scored one")

    P0, Q0, center = world["P0"], world["Q0"], world["center"]
    with np.load(npz, allow_pickle=False) as z:
        clocks = {"gate_t": np.arange(1, 6) * 32 * interval, "frame_t": np.arange(FRAMES) * 4 * interval,
                  "sample_t": np.arange(161) * interval,
                  "probe_t": np.array([0, 32, 64, 96, 128]) * interval + 1}
        for key, value in clocks.items():
            need(np.array_equal(z[key], value), f"{where}: {key} is off the clock")
        offsets = z["offsets"]
        gate_DA, gate_DF, probe_DA, probe_DF = (z[k] for k in ("gate_DA", "gate_DF", "probe_DA", "probe_DF"))
        films = {k: z[k] for k in FILMS}
        tv = z["tv"]
    need(offsets.shape == (161, 2), f"{where}: offsets shape")
    need(gate_DA.shape == (5, 6, 3, CELLS, CELLS) and gate_DF.shape == (5, 6, CELLS, CELLS),
         f"{where}: gate shapes")
    for key, x in films.items():
        need(x.shape == (FRAMES, CELLS, CELLS) and bool(np.isfinite(x).all()) and x.min() >= -1e-10,
             f"{where}: {key} film is not usable")
        full = {"body": gate_DA[:, :2].sum((1, 2)), "mark_body": gate_DA[:, 0].sum(1),
                "mark_food": gate_DF[:, 0]}[key]
        need(np.abs(x[8::8] - full).max() <= 1e-6 * max(1.0, full.max()),
             f"{where}: {key} film disagrees with the full states")
        need(np.abs(x[8::8].sum((1, 2), dtype=np.float64) - full.sum((1, 2))).max() <= 1e-6 * P0,
             f"{where}: {key} film total disagrees with the full states")
    start = disk(center, (0, 0))
    need(np.array_equal(films["mark_body"][0], np.where(start, films["body"][0], 0))
         and films["mark_food"][0].max() == 0, f"{where}: the dye does not start as the round patch")

    # Recount the single visit and every stop shares, from the float64 states saved just before each filter.
    discs = {}
    for order in DIRECTIONS:
        p, q = COUNTER[order]
        scored, kept = world["arms"][arm]["orders"][order], (P0, Q0)
        for k in range(5):
            tag = f"{where}, {order} order, stop {k + 1}"
            for j, field, total in ((0, p, P0), (1, q, Q0)):
                before = gate_DA[k, field].sum() + gate_DF[k, field].sum()
                just_after_last = probe_DA[k, field].sum() + probe_DF[k, field].sum()
                need(max(abs(before - kept[j]), abs(just_after_last - kept[j])) / total <= 1e-8,
                     f"{tag}: the state is not the one before this filter")
            m = disk(center, RING[order][k])
            now, now_rest = gate_DA[k, 0][:, m].sum(), gate_DA[k, 1][:, m].sum()
            kept = (gate_DA[k, p][:, m].sum(), gate_DA[k, q][:, m].sum())
            for got, name in ((now / P0, "single"), (now_rest / Q0, "single_background"),
                              (kept[0] / P0, "carry"), (kept[1] / Q0, "background")):
                close(float(got), scored[name][k], f"{tag}: {name}")
            rolled = np.roll(m, (HOME_AT[0] - center[0], HOME_AT[1] - center[1]), (0, 1))
            for field in (0, p):
                view = np.roll(gate_DA[k, field].sum(0), (HOME_AT[0] - center[0], HOME_AT[1] - center[1]), (0, 1))
                discs[order, k, field == p] = view[rolled].astype("<f8")
    for k in range(5):
        close(float(tv[32 * (k + 1)]), world["arms"][arm]["tv"][k], f"{where}: tv at stop {k + 1}")
    shift = (HOME_AT[0] - center[0], HOME_AT[1] - center[1])
    # "share" is the whole dish total, summed from the float32 frames. Ring shares never use it.
    return {"discs": discs, "offsets": offsets[::4].tolist(),
            "films": {k: np.roll(np.maximum(v, 0), shift, (1, 2)) for k, v in films.items()},
            "share": [[float(films[k][f].sum(dtype=np.float64)) / P0 for k in ("mark_body", "mark_food")]
                      for f in range(FRAMES)]}


def direction_of(world: dict, row: dict) -> dict:
    """The four compared rows for one drive, after checking the score against itself."""
    d, o = row["direction"], OTHER[row["direction"]]
    arms = world["arms"]
    mine, wrong, still = arms[d]["orders"][d], arms[d]["orders"][o], arms["home"]["orders"][d]
    where = f"world {world['seed']} {d}"
    for key, src in (("carry", mine["carry"]), ("single", mine["single"]), ("background", mine["background"]),
                     ("opposite", wrong["carry"]), ("stationary", still["carry"]),
                     ("capacity", mine["capacity"]), ("pooled", mine["pooled"]), ("tv", arms[d]["tv"])):
        need(row[key] == src, f"{where}: {key} differs inside the score")
    for k in range(5):
        need(row["excess"][k] == row["carry"][k] - max(row["background"][k], row["opposite"][k], row["stationary"][k]),
             f"{where}: advantage at stop {k + 1}")
    need(row["large"] == (row["excess"][3] > 0.01), f"{where}: large flag")
    out = {k: row[k] for k in ("excess", "capacity", "pooled", "tv", "hits", "tour", "anchor", "large")}
    out["rows"] = {"own": [mine["single"], mine["carry"]], "wrong": [wrong["single"], wrong["carry"]],
                   "still": [still["single"], still["carry"]],
                   "rest": [mine["single_background"], mine["background"]]}
    return out


def checked_panel(panel: dict, rows: list) -> dict:
    """The verdict shown on the page, derived from the primary rows. A stale summary is refused."""
    large = {s: [r["large"] for r in rows if r["seed"] == s] for s in SEEDS}
    need(len(rows) == 20 and all(len(v) == 2 for v in large.values()), "a verdict needs both directions of all ten worlds")
    above = sum(all(v) for v in large.values())
    call = "contradicted" if above >= 6 else "supported" if len(SEEDS) - above >= 6 else "mixed"
    for key, value in (("worlds_above", above), ("worlds_at_or_below", len(SEEDS) - above), ("prediction", call)):
        need(panel[key] == value, f"panel {key} is {panel[key]!r}, the rows give {value!r}")
    return {"worlds_above": above, "prediction": call}


# ------------------------------- pictures -------------------------------
def linear_codes(x, top):
    return np.rint(np.minimum(x / top, 1) * LEVELS).astype(np.uint8)


def dye_codes(x, top, floor):
    """0 is below 10**floor. Codes 1..LOW are even in log10 up to KNEE, the rest even in amount."""
    x = x.astype(np.float64)
    lk = math.log10(KNEE)
    with np.errstate(divide="ignore"):
        low = 1 + np.rint((np.log10(x) - floor) / (lk - floor) * (LOW - 1))
    high = LOW + np.rint((x - KNEE) / (top - KNEE) * (255 - LOW))
    return np.where(x >= KNEE, high, np.where(x >= 10.0 ** floor, low, 0)).astype(np.uint8)


def predicted(codes: np.ndarray) -> bytes:
    """Each cell minus its left neighbour, modulo 256. The page adds them back."""
    d = codes.copy()
    d[..., 1:] -= codes[..., :-1]
    return d.tobytes()


# ------------------------------- page -------------------------------
def build(runs: Path, score_path: Path, practice: bool) -> str:
    score = json.loads(score_path.read_text())
    need(score.get("study") == "theseus", "not a score of this study")
    need(score["practice"] is practice, "the score is a practice score; add --practice to view it"
         if score["practice"] else "--practice was given with a study score")
    seeds = (PRACTICE_SEED,) if practice else SEEDS
    interval = score["interval"]
    need(practice or interval == 500, "study interval is not 500")
    need(practice or bool(score["manifest_sha256"]), "study score has no manifest digest")
    need((score["panel"] is None) is practice, "panel summary and mode disagree")
    need([w["seed"] for w in score["worlds"]] == list(seeds), f"the score must hold exactly {list(seeds)}")
    need([(r["seed"], r["direction"]) for r in score["rows"]] == [(s, d) for s in seeds for d in DIRECTIONS],
         "score rows are not one per world and direction")
    need(sorted(p.name for p in runs.iterdir()) == sorted(map(str, seeds)), f"runs must hold exactly {list(seeds)}")

    loaded = [{a: load_arm(runs / str(w["seed"]), w["seed"], a, w, interval, practice, score["manifest_sha256"])
               for a in ARMS} for w in score["worlds"]]
    for w, arms in zip(score["worlds"], loaded):
        for k in FILMS:
            need(all(np.array_equal(arms[a]["films"][k][0], arms["home"]["films"][k][0]) for a in ARMS),
                 f"world {w['seed']}: copies start differently")

    # One scale per kind of picture for the whole file. Each top is at or above the largest
    # recorded value. Low values can round to black; ring shares never come from these pictures.
    up = lambda v: math.ceil(v * 20) / 20
    top = {k: float(max(a["films"][k].max() for arms in loaded for a in arms.values())) for k in FILMS}
    top = {"body": up(top["body"]), "mark_body": up(top["mark_body"]),
           "mark_food": math.ceil(top["mark_food"] * 1000) / 1000}
    peaks = [float(x.max()) for arms in loaded for a in arms.values() for x in a["discs"].values()]
    cell_floor = min(-4, math.floor(math.log10(min(p for p in peaks if p > 0))) - 1)
    worlds, blobs = [], []
    for w, arms in zip(score["worlds"], loaded):
        dirs = {r["direction"]: direction_of(w, r) for r in score["rows"] if r["seed"] == w["seed"]}
        worlds.append({"seed": w["seed"], "P0": w["P0"], "dirs": dirs,
                       "share": {a: arms[a]["share"] for a in ARMS},
                       "offsets": {a: arms[a]["offsets"] for a in ARMS}})
        codes = np.stack([np.stack([linear_codes(arms[a]["films"]["body"], top["body"]),
                                    dye_codes(arms[a]["films"]["mark_body"], top["mark_body"], cell_floor),
                                    linear_codes(arms[a]["films"]["mark_food"], top["mark_food"])]) for a in ARMS])
        discs = b"".join(arms[a]["discs"][o, k, kept].tobytes() for a in ARMS for o in DIRECTIONS
                         for k in range(5) for kept in (False, True))
        need(len(discs) == 3 * 2 * 5 * 2 * int(disk((64, 64), (0, 0)).sum()) * 8, "ring pictures have the wrong size")
        blobs.append([pack(predicted(codes)), pack(discs)])
    shown = [v for w in worlds for d in w["dirs"].values() for pair in d["rows"].values() for vs in pair for v in vs]
    ruler_floor = min(-4, math.floor(math.log10(min(v for v in shown if v > 0))))

    data = {"practice": practice, "interval": interval, "ring": RING, "home": HOME_AT, "radius": RADIUS,
            "top": top, "cellFloor": cell_floor, "rulerFloor": ruler_floor, "knee": KNEE, "low": LOW, "levels": LEVELS,
            "panel": None if practice else checked_panel(score["panel"], score["rows"]), "worlds": worlds}
    dump = lambda x: json.dumps(x, separators=(",", ":"), allow_nan=False)
    html = PAGE.replace("/*DATA*/", dump(data)).replace("/*BLOBS*/", dump(blobs))
    need("\u2013" not in html and "\u2014" not in html, "dash characters")
    need(len(html.encode()) < MAX_BYTES, "page is over 50 MB")
    return html


def write_new(out: Path, html: str) -> None:
    """Write beside the target, then link it into place. Never replaces an existing file."""
    out.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=out.parent, prefix=".viewer-")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
            f.write(html)
        os.chmod(tmp, 0o644)
        os.link(tmp, out)
    except FileExistsError:
        need(False, "--out already exists; it is kept, use a new path")
    finally:
        os.unlink(tmp)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0], allow_abbrev=False)
    ap.add_argument("--out", type=Path, required=True, help="a new file; an existing one is never replaced")
    ap.add_argument("--runs", type=Path, default=RESULTS / "runs")
    ap.add_argument("--score", type=Path, default=RESULTS / "score.json")
    ap.add_argument("--practice", action="store_true", help="outside world 99 only, labelled as rehearsal")
    a = ap.parse_args()
    need(not os.path.lexists(a.out), "--out already exists; it is kept, use a new path")
    need(a.runs.is_dir() and a.score.is_file(), "runs folder or score file not found")
    need(not a.out.resolve().is_relative_to(a.runs.resolve()), "--out must be outside --runs")
    html = build(a.runs, a.score, a.practice)
    write_new(a.out, html)
    print(f"{a.out.name}: {len(html.encode()) / 1e6:.2f} MB, sha256 {hashlib.sha256(html.encode()).hexdigest()}")


PAGE = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="color-scheme" content="dark">
<title>Here now. Here every time? A dyed patch at every stop</title>
<link rel="icon" href="data:,">
<style>
:root{
  --bg:#0f0e0c; --pit:#080807; --line:#2c2823; --line2:#575045; --ink:#f5eee0; --soft:#c0b6a6; --quiet:#9c9283;
  --now:#f2a14e; --all:#e2f56a; --food:#7fd0dc;
  --serif:"Iowan Old Style","Palatino Linotype",Palatino,"Book Antiqua","Liberation Serif",Georgia,serif;
  --sans:"Avenir Next","Helvetica Neue","Segoe UI",Roboto,"Liberation Sans",Arial,sans-serif;
  --thumb:22px;
}
*{box-sizing:border-box}
html{background:var(--bg);-webkit-text-size-adjust:100%}
body{margin:0;color:var(--ink);font:400 15px/1.45 var(--sans)}
h1,h2,h3,p,figure,table{margin:0;padding:0;border:0}
h1,h2,.reading{font-family:var(--serif);font-weight:400}
button,select{font:inherit;color:inherit}
button{background:none;border:0;padding:0;cursor:pointer;touch-action:manipulation}
:focus-visible{outline:2px solid var(--ink);outline-offset:2px}
.num{font-variant-numeric:tabular-nums lining-nums;white-space:nowrap}
sup{font-size:.68em;line-height:0;vertical-align:.52em;letter-spacing:0}
.now{color:var(--now)} .all{color:var(--all)}
.wrap{max-width:1440px;margin:0 auto;padding:22px 36px 56px}
.practice{border-bottom:1px solid var(--line2);padding-bottom:9px;margin-bottom:16px;font-size:14px}
.practice b{font-weight:600}
header{display:grid;grid-template-columns:auto minmax(0,1fr);gap:10px 56px;align-items:end}
h1{font-size:clamp(33px,3.6vw,52px);line-height:1;letter-spacing:-.022em}
header p{color:var(--soft);max-width:82ch;text-wrap:pretty}

.bar{display:flex;flex-wrap:wrap;gap:6px 26px;align-items:center;margin-top:16px;padding-top:6px;border-top:1px solid var(--line)}
.ctl{display:flex;align-items:center;gap:9px}
.ctl>span,.ctl>label{color:var(--quiet);font-size:14px}
select{appearance:none;background:transparent;border:0;border-bottom:1px solid var(--line2);border-radius:0;height:44px;min-width:52px;padding:0 20px 0 2px;font-size:17px;cursor:pointer;
  background-image:linear-gradient(45deg,transparent 50%,var(--soft) 50%),linear-gradient(-45deg,transparent 50%,var(--soft) 50%);background-size:5px 5px;background-position:calc(100% - 7px) 20px,calc(100% - 2px) 20px;background-repeat:no-repeat}
select option{background:#1a1815}
.seg{display:flex}
.seg button{min-height:44px;min-width:44px;padding:0 10px;color:var(--soft);font-size:14.5px;position:relative}
.seg button::after{content:"";position:absolute;left:10px;right:10px;bottom:9px;height:2px;background:transparent}
.seg button:hover{color:var(--ink)}
.seg button[aria-pressed=true]{color:var(--ink)} .seg button[aria-pressed=true]::after{background:var(--ink)}

.reading{font-size:clamp(20px,1.75vw,25px);line-height:1.3;margin:8px 0 14px;max-width:84ch;text-wrap:pretty}
.cols{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:0 34px}
.col{display:grid;grid-template-rows:subgrid;grid-row:span 4;min-width:0}
.col h2{font:600 16px/1.3 var(--sans)} .col .sub{color:var(--soft);font-size:14px;line-height:1.35;margin-bottom:9px}
.pair{display:grid;grid-template-columns:minmax(0,1fr) 126px;gap:0 14px}
canvas{display:block}
.field{width:100%;aspect-ratio:1;background:var(--pit)}
.cups{display:flex;flex-direction:column;justify-content:space-between;gap:10px}
.cup canvas{width:78px;height:78px}
.cup .k{font-size:13px;line-height:1.25;margin-top:5px}
.cup .v{font-size:17px;line-height:1.25;color:var(--ink)}
.cup.off .v{color:var(--quiet);font-size:13px;line-height:1.3;white-space:normal}
.foot{font-size:13px;line-height:1.4;color:var(--soft);margin-top:8px;min-height:2.8em}
.shade{font-size:13px;color:var(--quiet);margin-top:8px} .shade i{display:inline-block;width:22px;height:11px;background:#241f19;margin-right:7px;vertical-align:-1px}

.transport{position:sticky;bottom:0;z-index:4;background:var(--bg);border-top:1px solid var(--line2);margin-top:12px;padding:7px 0 5px;
  display:grid;grid-template-columns:auto minmax(0,1fr) auto;gap:0 26px;align-items:start}
.keys{display:flex;align-items:center;gap:2px}
.play{height:44px;min-width:92px;padding:0 16px;background:var(--ink);color:#12110e;font-weight:600;border-radius:2px}
.play:hover{background:#fff}
.nudge{width:44px;height:44px} .nudge:hover{background:#1f1c18}
.nudge svg{width:14px;height:14px;display:block;margin:auto}
.track{min-width:0}
input[type=range]{appearance:none;-webkit-appearance:none;width:100%;height:44px;margin:0;background:none;cursor:pointer;display:block;touch-action:pan-y}
input[type=range]::-webkit-slider-runnable-track{height:2px;background:linear-gradient(90deg,var(--ink) var(--p),var(--line2) var(--p))}
input[type=range]::-moz-range-track{height:2px;background:linear-gradient(90deg,var(--ink) var(--p),var(--line2) var(--p))}
input[type=range]::-webkit-slider-thumb{-webkit-appearance:none;width:var(--thumb);height:var(--thumb);margin-top:-10px;border-radius:50%;background:var(--ink);border:5px solid var(--bg);box-shadow:0 0 0 2px var(--ink)}
input[type=range]::-moz-range-thumb{width:12px;height:12px;border-radius:50%;background:var(--ink);border:5px solid var(--bg);box-shadow:0 0 0 2px var(--ink)}
.stops{position:relative;height:44px;margin:-9px calc(var(--thumb)/2) 0}
.stop{position:absolute;top:0;transform:translateX(-50%);min-width:44px;min-height:44px;padding:0 4px;font-size:13px;line-height:1.3;color:var(--soft);white-space:nowrap}
.stop::before{content:"";position:absolute;left:50%;top:-19px;height:15px;width:1px;background:var(--soft)}
.stop:last-child{transform:translateX(calc(-100% + var(--thumb)/2));text-align:right;padding-right:0} .stop:last-child::before{left:auto;right:calc(var(--thumb)/2)}
.stop b{display:block;font-weight:400} .stop i{font-style:normal} .stop:hover,.stop[aria-pressed=true]{color:var(--ink)} .stop[aria-pressed=true] b{font-weight:600}
.lens{display:grid;grid-template-columns:1fr 1fr;border:1px solid var(--line2);border-radius:2px;min-width:270px}
.lens button{min-height:44px;padding:0 13px;color:var(--soft);white-space:nowrap}
.lens button:hover{color:var(--ink)}
.lens button[aria-pressed=true]{color:#12110e;font-weight:600} .lens [data-v=now][aria-pressed=true]{background:var(--now)} .lens [data-v=all][aria-pressed=true]{background:var(--all)}
.lensnote{font-size:13px;line-height:1.3;color:var(--quiet);margin-top:5px}

.legend{display:flex;flex-wrap:wrap;gap:6px 30px;align-items:center;font-size:13.5px;color:var(--soft);margin-top:12px}
.ramp{display:flex;align-items:center;flex-wrap:wrap;gap:2px 8px} .ramp i{display:block;width:132px;height:9px}
section{margin-top:38px}
section>h2{font-size:28px;line-height:1.15;letter-spacing:-.012em} section>.lead{color:var(--soft);max-width:86ch;margin-top:6px;text-wrap:pretty}
.true{margin-top:18px}
.truebar{display:block;width:100%;height:16px;background:#211e1a;overflow:hidden}
.truebar rect:first-child{fill:var(--now)} .truebar rect:last-child{fill:var(--all)}
.ends{display:flex;justify-content:space-between;font-size:13px;color:var(--quiet);margin-bottom:5px}
.true p{font-size:14px;color:var(--soft);margin-top:7px}
.rows{display:grid;grid-template-columns:218px minmax(0,1fr) 176px 176px;gap:0 20px;margin-top:22px;align-items:center}
.rows>*{min-height:46px;display:flex;flex-direction:column;justify-content:center;min-width:0}
.rows .hd{min-height:26px;font-size:13px;color:var(--quiet);justify-content:flex-end} .rows .hd.now{color:var(--now)} .rows .hd.all{color:var(--all)}
.rows .lab{font-size:15px;line-height:1.25} .rows .lab small{font-size:13px;color:var(--quiet)}
.rows .val{font-size:14px;line-height:1.3;color:var(--ink)} .rows .val b{font-weight:400} .rows .val small{font-size:13px;color:var(--quiet)}
.rows svg,.ledger svg{display:block;width:100%;height:46px;overflow:visible}
svg text{font:12px var(--sans);fill:var(--quiet)}
.verdict{font-size:16px;margin-top:14px;max-width:92ch;text-wrap:pretty}

.ledger{display:grid;margin-top:16px}
.lrow{display:grid;grid-template-columns:172px minmax(0,1fr) 210px 112px;gap:0 20px;align-items:center;width:100%;text-align:left;border-top:1px solid var(--line);min-height:44px;font-size:14px}
.lrow svg{height:32px}
.lrow.hd{min-height:30px;border:0;color:var(--quiet);font-size:13px;align-items:end}
button.lrow:hover{background:#191714} button.lrow[aria-pressed=true]{background:#1f1c18}
.lrow .who{padding-left:8px} button.lrow[aria-pressed=true] .who{font-weight:600}
.key{display:flex;flex-wrap:wrap;gap:4px 22px;font-size:13.5px;color:var(--soft);margin-top:12px} .key svg{width:14px;height:14px;vertical-align:-2px;margin-right:6px;overflow:visible}
.scroll{overflow-x:auto;margin-top:14px}
table{border-collapse:collapse;width:100%;min-width:720px;font-size:14px}
th,td{text-align:right;padding:8px 8px 8px 14px;border-top:1px solid var(--line);font-weight:400;white-space:nowrap} th:first-child{text-align:left;padding-left:0;color:var(--soft);white-space:normal;min-width:170px}
tbody td{color:var(--soft)} thead th{border:0;color:var(--quiet);font-size:13px} td.on,th.on{color:var(--ink);background:#1f1c18}
footer{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:20px 44px;margin-top:42px;border-top:1px solid var(--line2);padding-top:18px;color:var(--soft);font-size:14px}
footer h2{font:600 14px/1.4 var(--sans);color:var(--ink);margin-bottom:4px} footer p+p{margin-top:8px} footer p{text-wrap:pretty}
.sr{position:absolute;width:1px;height:1px;overflow:hidden;clip-path:inset(50%)}

@media (max-width:1240px){
  .pair{grid-template-columns:minmax(0,1fr)} .cols{gap:0 24px}
  .cups{flex-direction:row;margin-top:10px;justify-content:flex-start} .cup{flex:1;min-width:0} .cup canvas{width:66px;height:66px} .cup .v{font-size:15px}
  .rows{grid-template-columns:180px minmax(0,1fr) 150px 150px;gap:0 14px}
}
@media (max-width:900px){
  .wrap{padding:18px 20px 44px}
  header{grid-template-columns:minmax(0,1fr)}
  .transport{grid-template-columns:auto minmax(0,1fr);gap:0 14px} .track{grid-column:1/-1;grid-row:2} .lens{min-width:0} .lensnote{display:none}
  .rows{grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:0 14px;margin-top:14px}
  .rows>*{min-height:0} .rows .hd{display:none} .rows .hd.plot{display:flex;margin-top:12px} .rows .lab{grid-column:1/-1;margin-top:14px} .rows .plot{grid-column:1/-1}
  .rows .val::before{font-size:13px} .rows .val.now::before{content:"here now";color:var(--now)} .rows .val.all::before{content:"every stop so far";color:var(--all)}
  .lrow{grid-template-columns:minmax(0,1fr) auto;padding:8px 0} .lrow .plot{grid-column:1/-1;grid-row:2} .lrow .shape{display:none} .lrow .adv{padding-right:8px} .lrow .adv::before{content:"lead ";color:var(--quiet)} .lrow.hd .plot{grid-row:auto} .lrow.hd .who,.lrow.hd .adv{display:none}
  footer{grid-template-columns:minmax(0,1fr)}
}
@media (max-width:720px){
  .cols{grid-template-columns:repeat(2,minmax(0,1fr))}
  .col[data-c=own]{grid-column:1/-1;padding-bottom:20px} .col[data-c=own] .cups{flex-direction:column;margin-top:0;justify-content:space-between}
  .wrap{padding:14px 16px 36px}
  .practice{font-size:13px;margin-bottom:12px} h1{font-size:33px} header p{font-size:14.5px;line-height:1.4}
  .bar{gap:0 16px;margin-top:10px} .ctl>span{display:none} .seg button{padding:0 7px;font-size:14px} .seg button::after{left:7px;right:7px}
  .reading{font-size:19px;margin:6px 0 12px}
  .cols{gap:0 14px} .col .sub{font-size:13px}
  .col[data-c=own] .pair{grid-template-columns:minmax(0,1fr) 112px;gap:0 12px} .cup .v{font-size:15px}
  .col:not([data-c=own]) .cups{flex-direction:column}
  .keys .play{min-width:74px;padding:0 10px}
  .transport{gap:0 8px;padding-bottom:max(4px,env(safe-area-inset-bottom))} .lens button{padding:0 5px;font-size:13.5px} .nudge.p{display:none}
  .stop{font-size:12px;padding:0 1px}
  section>h2{font-size:24px}
}
@media (max-width:400px){.stop i{display:none} .stop b span{display:inline-block;text-transform:capitalize}}
@media (max-width:350px){.nudge{display:none}}
@media (max-height:560px){.transport{position:static}}
@media (prefers-reduced-motion:reduce){*{transition:none!important;animation:none!important;scroll-behavior:auto!important}}
</style>
</head>
<body>
<div class="wrap">
<p class="practice" id="practice" hidden></p>
<header>
  <h1><span class="now">Here now.</span> <span class="all">Here every time?</span></h1>
  <p>One round patch of a simulated body is dyed. A map the body can sense is then moved around a square. At each stop we count the dye inside a ring. Dye that misses a stop leaves the second count for good. It does not leave the dish.</p>
</header>

<div class="bar">
  <div class="ctl"><label for="world">World</label><select id="world"></select></div>
  <div class="ctl"><span>Map moves</span><div class="seg" id="dir" role="group" aria-label="Direction the map moves"><button type="button" data-v="cw">Clockwise</button><button type="button" data-v="ccw">Counterclockwise</button></div></div>
  <div class="ctl"><span>Show</span><div class="seg" id="view" role="group" aria-label="What the pictures show"><button type="button" data-v="mark">Dye in body</button><button type="button" data-v="food">Dye in food</button><button type="button" data-v="body">Whole body</button></div></div>
  <div class="ctl" id="bright"><span>Brightness</span><div class="seg" id="scale" role="group" aria-label="Brightness scale of the pictures"><button type="button" data-v="lin">True brightness</button><button type="button" data-v="log">Powers of ten</button></div></div>
</div>
<p class="reading" id="reading"></p>

<div class="cols" id="cols"></div>

<div class="transport" role="group" aria-label="Playback and count">
  <div class="keys">
    <button class="play" id="play" type="button">Play</button>
    <button class="nudge p" id="prev" type="button" aria-label="Previous saved picture"><svg viewBox="0 0 14 14" aria-hidden="true"><path d="M9.5 1.5 4 7l5.5 5.5" fill="none" stroke="currentColor" stroke-width="2"/></svg></button>
    <button class="nudge" id="next" type="button" aria-label="Next saved picture"><svg viewBox="0 0 14 14" aria-hidden="true"><path d="M4.5 1.5 10 7l-5.5 5.5" fill="none" stroke="currentColor" stroke-width="2"/></svg></button>
  </div>
  <div class="track">
    <input type="range" id="time" min="0" max="40" step="1" aria-label="Saved picture">
    <div class="stops" id="stops"></div>
  </div>
  <div><div class="lens" id="mode" role="group" aria-label="Which dye the ring shows"><button type="button" data-v="now">Here now</button><button type="button" data-v="all">Every stop so far</button></div>
  <p class="lensnote" id="lensnote"></p></div>
</div>
<div class="legend" id="legend"></div>

<section aria-labelledby="rh">
  <h2 id="rh"></h2>
  <div class="true"><div class="ends"><span>Actual size</span><span>the whole marked patch</span></div>
    <svg class="truebar" id="truebar" role="img" viewBox="0 0 1 2" preserveAspectRatio="none"><rect width="0" height="1"/><rect y="1" width="0" height="1"/></svg><p id="truenote"></p></div>
  <div class="rows" id="rows"></div>
  <p class="shade" id="shade"></p>
  <p class="verdict" id="verdict"></p>
</section>

<section aria-labelledby="lh">
  <h2 id="lh"></h2>
  <p class="lead" id="llead"></p>
  <div class="ledger" id="ledger"></div>
  <div class="key" id="key"></div>
</section>

<section aria-labelledby="th">
  <h2 id="th"></h2>
  <div class="scroll" tabindex="0" role="region" aria-labelledby="th"><table id="table"></table></div>
</section>

<footer>
  <div><h2>What the pictures are</h2>
    <p id="aboutpics"></p>
    <p>The dish has no edges: what leaves one side enters the other. Every world is slid so its patch starts in the same place on screen.</p></div>
  <div><h2>What the counts assume</h2>
    <p>Whenever body or food moves, dye goes along in proportion to its share of that spot. That is a chosen rule for mixing. The simulation alone does not say which parts leave a mixed spot, so these counts hold under that rule only.</p>
    <p id="tiny"></p></div>
  <div><h2>What they cannot show</h2>
    <p>A count of visits is not proof of an unbroken path between stops. A matching shape does not mean the same material, and a small count does not mean nothing moved.</p>
    <p>Keys: Space plays, left and right step, 1 to 5 choose a stop, V switches the count, B the brightness, D the direction, [ and ] the world.</p></div>
</footer>
<div class="sr" aria-live="polite" id="live"></div>
</div>
<script>
"use strict";
const DATA=/*DATA*/;
const BLOBS=/*BLOBS*/;
const $=id=>document.getElementById(id), N=128, LAST=40, STOP=[8,16,24,32,40], ARMS=["home","cw","ccw"], DIRS=["cw","ccw"], ROWS=["own","wrong","still","rest"], COLS=["own","wrong","still"];
const NAME={cw:"clockwise",ccw:"counterclockwise"}, ORD=["first","second","third","fourth","fifth"], SL=["Stop 1","Stop 2","Stop 3","Stop 4","After hold"];
const calm=matchMedia("(prefers-reduced-motion: reduce)");
const S={w:Math.max(0,DATA.worlds.findIndex(w=>w.seed===102)),dir:"cw",at:32,mode:"now",view:"mark",scale:"lin"};
let timer=0, film=null, ticket=0;

/* ---------- numbers: three figures, never rounded to zero ---------- */
const MINUS="\u2212", SUP="\u2070\u00b9\u00b2\u00b3\u2074\u2075\u2076\u2077\u2078\u2079";
const sup=n=>(n<0?"\u207b":"")+String(Math.abs(n)).replace(/\d/g,d=>SUP[d]);
const sci=v=>{const [m,e]=v.toExponential(2).split("e");return `${m} \u00d7 10${sup(+e)}`;};
const mag=v=>v===0?"0":v>=1000||v<.001?sci(v):v>=1?v.toFixed(2):String(+v.toPrecision(3));
/* Page text is built only from checked numbers and fixed words, never from outside input.
   Raised digits are set as <sup>, since many fonts draw the Unicode ones unevenly. */
const rich=h=>h.replace(/<[^>]*>|[\u207b\u2070\u00b9\u00b2\u00b3\u2074-\u2079]+/g,m=>m[0]==="<"?m:`<sup data-u="${m}">${[...m].map(c=>c==="\u207b"?MINUS:SUP.indexOf(c)).join("")}</sup>`);
const put=(el,h)=>{el.innerHTML=rich(h);};
const pct=v=>mag(v*100)+"%";
const points=v=>(v<0?MINUS:v>0?"+":"")+mag(Math.abs(v)*100);
const whole=v=>v.toLocaleString("en-US");
function part(v){
  if(v===0)return "none recorded";
  if(v>=.1)return `about ${Math.round(v*100)} parts in 100`;
  const n=1/v;
  if(n<100)return `about 1 part in ${Math.round(n)}`;
  for(const [u,name] of [[1e12,"trillion"],[1e9,"billion"],[1e6,"million"]])if(n>=u&&n<999.5*u)return `1 part in ${+(n/u).toPrecision(3)} ${name}`;
  return `1 part in ${n<1e6?whole(+n.toPrecision(3)):sci(n)}`;
}
const step=i=>i*4*DATA.interval;
const stopAt=i=>STOP.indexOf(i);
const other=d=>d==="cw"?"ccw":"cw";
const W=()=>DATA.worlds[S.w], D=()=>W().dirs[S.dir];
/* which recorded copy, and which ring order, each picture column uses */
const src=c=>c==="own"?[S.dir,S.dir]:c==="wrong"?[S.dir,other(S.dir)]:["home",S.dir];

/* ---------- saved pictures ---------- */
const RING=[];for(let y=-8;y<=8;y++)for(let x=-8;x<=8;x++)if(y*y+x*x<=64)RING.push([y,x]);
async function inflate(b64){
  const raw=Uint8Array.from(atob(b64),c=>c.charCodeAt(0));
  return new Uint8Array(await new Response(new Blob([raw]).stream().pipeThrough(new DecompressionStream("deflate"))).arrayBuffer());
}
/* bytes of the film codes, and count of little endian float64 ring cells, in one world */
const FRAMES=3*3*41*N*N, DISCS=3*2*5*2*RING.length;
const cache=new Map();
function load(w){
  if(!cache.has(w)){
    cache.set(w,Promise.all(BLOBS[w].map(inflate)).then(([f,d])=>{
      if(f.length!==FRAMES||d.byteLength!==DISCS*8)throw new Error("saved pictures have the wrong size");
      const view=new DataView(d.buffer,d.byteOffset,d.byteLength);
      for(let r=0;r<f.length;r+=N)for(let x=1;x<N;x++)f[r+x]=(f[r+x]+f[r+x-1])&255;
      return {frames:f,discs:Float64Array.from({length:DISCS},(_,i)=>view.getFloat64(i*8,true))};
    }));
    if(cache.size>3)cache.delete(cache.keys().next().value);
  }
  return cache.get(w);
}
const frame=(arm,kind,i)=>{const o=((ARMS.indexOf(arm)*3+kind)*41+i)*N*N;return film.frames.subarray(o,o+N*N);};
const disc=(arm,order,k,kept)=>{const o=(((ARMS.indexOf(arm)*2+DIRS.indexOf(order))*5+k)*2+(kept?1:0))*RING.length;return film.discs.subarray(o,o+RING.length);};

/* ---------- color: one fixed scale per kind of picture, for every world and time ---------- */
const RAMPS={mark:[[0,8,8,7],[.05,52,26,12],[.15,104,52,19],[.35,184,98,33],[.62,242,161,78],[1,255,240,214]],
  all:[[0,8,8,7],[.05,37,42,14],[.15,73,82,22],[.35,138,154,42],[.62,212,232,84],[1,252,255,222]],
  food:[[0,8,8,7],[.05,12,36,42],[.15,22,68,78],[.35,48,124,138],[.62,127,208,220],[1,232,253,255]],
  body:[[0,8,8,7],[.5,112,106,98],[1,245,238,224]]};
function shade(name,t){
  const R=RAMPS[name];t=Math.max(0,Math.min(1,t));let j=1;while(R[j][0]<t)j++;
  const a=R[j-1],b=R[j],u=(t-a[0])/(b[0]-a[0]);
  return [1,2,3].map(c=>Math.round(a[c]+(b[c]-a[c])*u));
}
const pack=c=>(255<<24|c[2]<<16|c[1]<<8|c[0])>>>0;
const TOP=DATA.top.mark_body, LT=Math.log10(TOP), LF=DATA.cellFloor, LK=Math.log10(DATA.knee);
const level=(v,sc)=>sc==="lin"?v/TOP:v>0?(Math.log10(v)-LF)/(LT-LF):0;
/* the amount each stored film code stands for; the inverse of dye_codes in build.py */
const amount=c=>c===0?0:c<DATA.low?10**(LF+(c-1)/(DATA.low-1)*(LK-LF)):DATA.knee+(c-DATA.low)/(255-DATA.low)*(TOP-DATA.knee);
const lut=f=>Uint32Array.from({length:256},(_,c)=>pack(f(c)));
const LUT={marklin:lut(c=>shade("mark",level(amount(c),"lin"))),marklog:lut(c=>shade("mark",level(amount(c),"log"))),food:lut(c=>shade("food",c/DATA.levels)),body:lut(c=>shade("body",c/DATA.levels))};

function contour(px,lv){
  const path=new Path2D(),seg=(p,q)=>{path.moveTo(p[0],p[1]);path.lineTo(q[0],q[1]);},r=(p,q)=>(lv-p)/(q-p);
  for(let y=0;y<N-1;y++)for(let x=0;x<N-1;x++){
    const o=y*N+x,a=px[o],b=px[o+1],c=px[o+N+1],d=px[o+N],k=(a>=lv)|(b>=lv)<<1|(c>=lv)<<2|(d>=lv)<<3;
    if(k===0||k===15)continue;
    const X=x+.5,Y=y+.5,T=[X+r(a,b),Y],R=[X+1,Y+r(b,c)],B=[X+r(d,c),Y+1],L=[X,Y+r(a,d)];
    if(k===1||k===14)seg(L,T);else if(k===2||k===13)seg(T,R);else if(k===4||k===11)seg(R,B);else if(k===8||k===7)seg(B,L);
    else if(k===3||k===12)seg(L,R);else if(k===6||k===9)seg(T,B);else if(k===5){seg(L,T);seg(R,B);}else{seg(T,R);seg(B,L);}
  }
  return path;
}

/* ---------- ruler ---------- */
const RF=DATA.rulerFloor;
const place=(v,w)=>v>0?14+(w-28)*(Math.log10(v)-RF)/-RF:4;
function mark(kind,x,y){
  return kind==="now"?`<circle cx="${x}" cy="${y}" r="6.4" fill="none" stroke="#f2a14e" stroke-width="2.4"/>`
    :kind==="all"?`<circle cx="${x}" cy="${y}" r="4" fill="#e2f56a"/>`
    :kind==="wrong"?`<path d="M${x-4} ${y-4}l8 8m0-8l-8 8" stroke="#c0b6a6" stroke-width="1.7"/>`
    :kind==="still"?`<path d="M${x-4} ${y-4}h8v8h-8z" fill="none" stroke="#c0b6a6" stroke-width="1.7"/>`
    :`<path d="M${x} ${y-5.5}l5.5 9.5h-11z" fill="none" stroke="#c0b6a6" stroke-width="1.7"/>`;
}
const every=w=>{const gap=(w-28)/-RF;return gap>58?1:gap>29?2:gap>19?3:gap>11?5:10;};
function grid(w,h){
  let s=RF<-8?`<rect x="0" y="0" width="${place(1e-8,w)}" height="${h}" fill="#1a1713"/>`:"";
  for(let e=0;e>=RF;e--)if(-e%every(w)===0)s+=`<path d="M${place(10**e,w)} 0V${h}" stroke="#332e28"/>`;
  return s;
}
function axis(w){
  let s="";
  for(let e=0;e>=RF;e--)if(-e%every(w)===0){const x=place(10**e,w);s+=`<path d="M${x} 20v6" stroke="#575045"/><text x="${e===0?w:x}" y="15" text-anchor="${e===0?"end":"middle"}">${e===0?"all of it":e===-2?"1%":`10<tspan dy="-4.5" font-size="9">${MINUS}${-e}</tspan>`}</text>`;}
  return `<svg style="height:26px" viewBox="0 0 ${w} 26" aria-hidden="true">${s}</svg>`;
}

/* ---------- fixed parts ---------- */
$("world").innerHTML=DATA.worlds.map((w,i)=>`<option value="${i}">${w.seed}</option>`).join("");
if(DATA.practice){$("practice").hidden=false;$("practice").innerHTML=`<b>Rehearsal, not a result.</b> Practice world ${DATA.worlds[0].seed} is outside the study. Its map moved ${whole(500/DATA.interval)} times faster than the study schedule.`;document.title="Rehearsal: "+document.title;}
$("cols").innerHTML=COLS.map(c=>`<figure class="col" data-c="${c}"><h2></h2><p class="sub"></p><div class="pair"><canvas class="field" role="img"></canvas>
  <div class="cups"><div class="cup" data-m="now"><canvas role="img"></canvas><div class="k now">here now</div><div class="v num"></div></div><div class="cup" data-m="all"><canvas role="img"></canvas><div class="k all">every stop so far</div><div class="v num"></div></div></div></div><p class="foot"></p></figure>`).join("");
$("stops").innerHTML=STOP.map((s,k)=>`<button class="stop" type="button" data-k="${k}" style="left:${s*2.5}%"><b>${k===4?"<i>After </i><span>hold</span>":SL[k]}</b><span class="num">${whole(step(s))}</span></button>`).join("");
const COL=Object.fromEntries([...document.querySelectorAll(".col")].map(e=>[e.dataset.c,e]));
$("aboutpics").textContent=`A 128 by 128 grid, saved every ${whole(step(1))} updates. Playback shows those 41 saved pictures and nothing in between. The thin line is the edge of the body, at density 0.2. The small discs magnify the ring, one square per grid cell. Colors are rounded for display, and very faint amounts can turn black, so black does not mean zero. Shares in the ring come from the full 64 bit states, and the ring pictures use those same values. The whole dish figures for dye in body and in food are different: they are added up from the 41 saved pictures, which hold 32 bit numbers.`;
$("tiny").innerHTML=rich(`Very small shares are printed as computed. They come from smooth amounts being split again and again, not from pieces anyone could count. The study accepts its totals if they agree within a fraction of 10${sup(-8)}, which is 10${sup(-6)} percent. That is a threshold for its checks. It is not an error bar or a detection limit, and it does not show that a smaller share is the same as zero.`+(RF<-8?" The ruler is shaded below it.":""));
put($("shade"),RF<-8?`<i></i>Shaded: shares below 10${sup(-8)}, or 10${sup(-6)} percent, the threshold of the study's checks. This is not an error bar or a detection limit. A share here is not shown to be zero.`:"");
$("key").innerHTML=[["now","here now"],["all","every stop so far"],["wrong","wrong order, every stop"],["still","map never moved, every stop"],["rest","rest of the dish, every stop"]].map(([k,t])=>`<span><svg viewBox="-7 -7 14 14" aria-hidden="true">${mark(k,0,0)}</svg>${t}</span>`).join("");

/* ---------- words ---------- */
const N1=(c,t)=>`<span class="${c} num">${t}</span>`;
function best(d,k){return [["rest","the rest of the dish"],["wrong","the wrong order"],["still","the map that never moved"]].map(([r,t])=>[d.rows[r][1][k],t]).reduce((a,b)=>b[0]>a[0]?b:a);}
function reading(){
  const k=stopAt(S.at),d=D();
  if(S.at===0)return "Before the move. All of the dye is in one round patch, and none is in the food. The map lies exactly over the body.";
  if(k<0){const n=STOP.findIndex(s=>s>S.at);return n===4?`The map is home and held still. The ring counts once more at step ${N1("",whole(step(40)))}.`:`On the way to stop ${n+1}. Nothing is counted between stops.`;}
  const [now,all]=d.rows.own.map(v=>v[k]);
  if(k===0)return `At the first stop the ring holds ${N1("now",pct(now))} of the marked patch. Both counts are the same here, because no earlier stop could be missed.`;
  return `At the ${ORD[k]} stop${k===4?", after the hold,":""} the ring holds ${N1("now",pct(now))} of the marked patch. The part that was also in the ring at every earlier stop is ${N1("all",pct(all))}.`;
}
function verdict(k){
  const d=D(),e=d.excess[k],b=best(d,k);
  return `By stop ${k+1}, ${N1("all",pct(d.rows.own[1][k]))} of the marked patch made every stop. The strongest comparison is ${b[1]}, at ${N1("",pct(b[0]))}. The difference is <b class="num">${points(e)} percentage points</b>.${k===3?` The study calls a lead large only above +1 point, so this one is <b>${d.large?"large":"not large"}</b>.`:" The planned comparison is at stop 4."}`;
}

/* ---------- drawing ---------- */
const small=document.createElement("canvas");small.width=small.height=N;const sg=small.getContext("2d"),img=sg.createImageData(N,N),px32=new Uint32Array(img.data.buffer);
function paintField(c){
  const [arm,order]=src(c),k=stopAt(S.at),cv=COL[c].querySelector(".field"),css=cv.clientWidth||300,q=Math.max(2,Math.min(8,Math.ceil(css*(devicePixelRatio||1)/N)));
  if(cv.width!==q*N)cv.width=cv.height=q*N;
  const body=frame(arm,0,S.at),only=S.mode==="all"&&k>=0,L=S.view==="mark"?LUT["mark"+S.scale]:LUT[S.view],f=S.view==="body"?body:frame(arm,S.view==="food"?2:1,S.at);
  if(only)px32.fill(LUT.marklin[0]);else for(let i=0;i<N*N;i++)px32[i]=L[f[i]];
  if(only||(k>=0&&S.view==="mark")){
    /* inside the ring, the state saved just before the filter, as float64, replaces the film */
    const r=DATA.ring[order][k],v=disc(arm,order,k,only),o=(DATA.home[0]+r[0])*N+DATA.home[1]+r[1];
    RING.forEach(([y,x],i)=>{px32[o+y*N+x]=pack(shade(only?"all":"mark",level(v[i],S.scale)));});
  }
  sg.putImageData(img,0,0);
  const g=cv.getContext("2d"),u=N/css;g.setTransform(1,0,0,1,0,0);g.imageSmoothingEnabled=false;g.drawImage(small,0,0,q*N,q*N);
  g.setTransform(q,0,0,q,0,0);
  if(S.view!=="body"){g.lineWidth=u;g.strokeStyle=`rgba(245,238,224,${only?.26:.3})`;g.stroke(contour(body,.2/DATA.top.body*DATA.levels));}
  const at=j=>{const r=DATA.ring[order][j];return [DATA.home[1]+r[1]+.5,DATA.home[0]+r[0]+.5];};
  /* small ticks at the other stops keep the itinerary readable */
  g.lineWidth=1.2*u;g.strokeStyle="rgba(245,238,224,.6)";
  const next=k>=0?k:STOP.findIndex(s=>s>S.at);
  for(let j=0;j<4;j++){if(j===next||(next===4&&j===3))continue;const [x,y]=at(j);g.beginPath();for(const [a,b] of [[1,0],[-1,0],[0,1],[0,-1]]){g.moveTo(x+a*9,y+b*9);g.lineTo(x+a*6.5,y+b*6.5);}g.stroke();}
  const [x,y]=at(next);
  for(const [w,col] of [[4.5,"rgba(8,8,7,.75)"],[2,only?"#e2f56a":"#f5eee0"]]){g.lineWidth=w*u;g.strokeStyle=col;g.setLineDash(k>=0?[]:[2,2]);g.beginPath();g.arc(x,y,8.6+u,0,7);g.stroke();}
  g.setLineDash([]);
  /* where the map has carried the patch's starting point */
  const o=W().offsets[arm][S.at],mx=DATA.home[1]+o[1]+.5,my=DATA.home[0]+o[0]+.5;
  for(const [w,col] of [[4,"rgba(8,8,7,.8)"],[1.8,"#fff"]]){g.lineWidth=w*u;g.strokeStyle=col;g.beginPath();g.moveTo(mx-2.4,my);g.lineTo(mx+2.4,my);g.moveTo(mx,my-2.4);g.lineTo(mx,my+2.4);g.stroke();}
  cv.dataset.frame=S.at;cv.dataset.world=W().seed;
}
function paintCup(c,m){
  const [arm,order]=src(c),k=stopAt(S.at),cv=COL[c].querySelector(`.cup[data-m=${m}] canvas`),css=cv.clientWidth||78,q=Math.ceil(css*(devicePixelRatio||1)/19),kept=m==="all";
  if(cv.width!==q*19)cv.width=cv.height=q*19;
  const g=cv.getContext("2d"),u=19/css;g.setTransform(q,0,0,q,0,0);g.clearRect(0,0,19,19);
  if(k>=0){const v=disc(arm,order,k,kept);RING.forEach(([y,x],i)=>{g.fillStyle=`rgb(${shade(kept?"all":"mark",level(v[i],S.scale))})`;g.fillRect(x+9,y+9,1,1);});}
  g.lineWidth=1.6*u;g.strokeStyle=kept?"#e2f56a":"#f2a14e";g.globalAlpha=k<0?.5:1;g.setLineDash(k<0?[1,1.2]:[]);g.beginPath();g.arc(9.5,9.5,9.05,0,7);g.stroke();g.globalAlpha=1;g.setLineDash([]);
}
function paint(){if(film)for(const c of COLS){paintField(c);paintCup(c,"now");paintCup(c,"all");}}

function legend(){
  const ramp=(n,a,b,t)=>`<span class="ramp"><span>${t}</span><span class="num">${a}</span><i style="background:linear-gradient(90deg,${RAMPS[n].map(r=>`rgb(${r.slice(1)}) ${r[0]*100}%`)})"></i><span class="num">${b}</span></span>`;
  const lo=S.scale==="lin"?"0":`10${sup(LF)} or less`,hi=String(TOP),dye=S.view==="mark"||S.mode==="all";
  let h=dye?ramp("mark",lo,hi,"Dye here now, per cell")+ramp("all",lo,hi,"Dye at every stop, per cell")
    :S.view==="food"?ramp("food","0",String(DATA.top.mark_food),"Dye in food, per cell")+`<span>Food colors are ${whole(+(TOP/DATA.top.mark_food).toPrecision(2))} times more sensitive than body colors. The ring counts dye in the body only.</span>`
    :ramp("body","0",String(DATA.top.body),"All body, dyed or not, per cell");
  if(S.view!=="mark"&&S.mode==="all")h+="<span>The count keeps dye in the body only, so the ring shows that.</span>";
  put($("legend"),h+`<span>Same scale for every world and time. <b style="font-weight:600;color:var(--ink)">+</b> marks where the map has moved the patch's starting point.</span>`);
}
function rowsHTML(k){
  const d=D(),L={own:["Marked patch",`map moves ${NAME[S.dir]}`],wrong:["Same run, wrong order","stops counted the other way round"],still:["Map never moved","same ring, same times"],rest:["Rest of the dish","as a share of all that was not marked"]};
  const w=$("rows").querySelector(".plot")?.clientWidth||600;
  let h=`<div class="hd"></div><div class="hd plot">${axis(w)}</div><div class="hd now">here now</div><div class="hd all">every stop so far</div>`;
  for(const r of ROWS){
    const [a,b]=d.rows[r].map(v=>v[k]),xa=place(a,w),xb=place(b,w);
    h+=`<div class="lab">${L[r][0]}<small>${L[r][1]}</small></div><div class="plot"><svg viewBox="0 0 ${w} 46" role="img" data-r="${r}" data-now="${xa}" data-all="${xb}" aria-label="${L[r][0]}: here now ${pct(a)}, every stop so far ${pct(b)}">${grid(w,46)}<path d="M${xb} 23H${xa}" stroke="${r==="own"?"#f5eee0":"#857b6d"}" stroke-width="${r==="own"?2:1.2}"/>${mark("now",xa,23)}${mark("all",xb,23)}</svg></div>`
      +[["now",a],["all",b]].map(([m,v])=>`<div class="val ${m}"><b class="num" data-r="${r}" data-m="${m}">${pct(v)}</b><small>${part(v)}</small></div>`).join("");
  }
  return h;
}
function ledger(k){
  const el=$("ledger"),had=el.contains(document.activeElement)?document.activeElement.dataset.id:null,w=el.querySelector(".plot")?.clientWidth||600;
  let h=`<div class="lrow hd"><span class="who">World, map direction</span><span class="plot">${axis(w)}</span><span class="adv">Lead over best comparison, percentage points</span><span class="shape">Shape tour</span></div>`;
  DATA.worlds.forEach((W0,i)=>DIRS.forEach(d=>{
    const v=W0.dirs[d],X=(r,m)=>place(v.rows[r][m][k],w);
    h+=`<button type="button" class="lrow" data-id="${W0.seed}-${d}" data-w="${i}" data-d="${d}" aria-pressed="${i===S.w&&d===S.dir}"><span class="who">${W0.seed} ${NAME[d]}</span><span class="plot"><svg viewBox="0 0 ${w} 32" aria-hidden="true">${grid(w,32)}<path d="M${X("own",1)} 16H${X("own",0)}" stroke="#857b6d" stroke-width="1.4"/>${["rest","wrong","still"].map(r=>mark(r,X(r,1),16)).join("")}${mark("now",X("own",0),16)}${mark("all",X("own",1),16)}</svg></span><span class="adv num">${points(v.excess[k])}${k===3&&v.large?", large":""}</span><span class="shape">${v.tour?"complete":"not complete"}</span></button>`;
  }));
  put(el,h);if(had)el.querySelector(`[data-id="${had}"]`)?.focus({preventScroll:true});
}
function table(k){
  const d=D(),R=[["Marked patch, here now",i=>pct(d.rows.own[0][i])],["Marked patch, every stop so far",i=>pct(d.rows.own[1][i])],["Wrong order, every stop so far",i=>pct(d.rows.wrong[1][i])],["Map never moved, every stop so far",i=>pct(d.rows.still[1][i])],["Rest of the dish, every stop so far",i=>pct(d.rows.rest[1][i])],
    ["Lead over best comparison, percentage points",i=>points(d.excess[i])],["All starting matter, every stop so far",i=>pct(d.pooled[i])],["Room: most of the patch the body in the rings could hold",i=>pct(d.capacity[i])],["How separable marked and unmarked still are, 0 to 1",i=>mag(d.tv[i])],["Shape matched at this stop",i=>d.hits[i]?"yes":"no"]];
  $("th").textContent=`World ${W().seed}, ${NAME[S.dir]}: every stop`;
  put($("table"),`<thead><tr><th></th>${SL.map((s,i)=>`<th scope="col" class="${i===k?"on":""}">${s}</th>`).join("")}</tr></thead><tbody>`+R.map(([t,f])=>`<tr><th scope="row">${t}</th>${STOP.map((_,i)=>`<td class="num ${i===k?"on":""}">${f(i)}</td>`).join("")}</tr>`).join("")+"</tbody>");
}
let shownKey="";
function counts(k){
  const kk=k>=0?k:3,d=D(),key=[S.w,S.dir,k,innerWidth].join();if(key===shownKey)return;shownKey=key;
  $("rh").textContent=k<0?"No count at this moment. Shown below: stop 4.":`${SL[k]}: how big are the two counts?`;
  const bar=$("truebar"),tw=bar.getBoundingClientRect().width,[a,b]=d.rows.own.map(v=>v[kk]);
  /* The bar is one unit wide, so each width is the share itself. Exponent form, because browsers drop digits from long decimals. */
  [a,b].forEach((v,i)=>bar.children[i].setAttribute("width",v.toExponential()));
  bar.setAttribute("aria-label",`At actual size, here now fills ${pct(a)} of the bar and every stop so far fills ${pct(b)}.`);
  const wide=v=>v===0?"empty":v*tw>=1.5?`${Math.round(v*tw)} pixels wide`:v*tw>=1?"about one pixel wide":`${mag(v*tw)} of one pixel wide${v*tw<.01?", too thin to see":""}`;
  put($("truenote"),`On this bar, <span class="now">here now</span> is ${wide(a)}. <span class="all">Every stop so far</span> is ${wide(b)}. The ruler below counts in powers of ten, so even these show.`.replace(a*tw>=1&&b*tw>=1?", so even these show":/$^/,""));
  put($("rows"),rowsHTML(kk));put($("rows"),rowsHTML(kk));  /* the second pass knows the plot width */
  put($("verdict"),verdict(kk));
  $("lh").textContent=`${DATA.practice?"Both directions":"All ten worlds, both directions"}, ${SL[kk].toLowerCase()}`;
  const p=DATA.panel,shape="A complete shape tour is a separate question: it asks if the pattern matched, not what it is made of.";
  $("llead").innerHTML=p?`The study predicted that most worlds would not show a lead above 1 percentage point in both directions. ${p.worlds_above} of 10 worlds did at stop 4. The prediction was <b>${p.prediction==="mixed"?"neither supported nor contradicted":p.prediction}</b>. ${shape}`:`In the study this list holds ten worlds. A practice world gets no verdict. ${shape}`;
  ledger(kk);ledger(kk);table(k);
}
const press=(id,v)=>$(id).querySelectorAll("button").forEach(b=>b.setAttribute("aria-pressed",b.dataset.v===v));
function draw(){
  const k=stopAt(S.at),d=D(),s=step(S.at);
  $("world").value=S.w;$("time").value=S.at;$("time").style.setProperty("--p",S.at*2.5+"%");$("time").setAttribute("aria-valuetext",`Step ${whole(s)}${k>=0?", "+SL[k]:""}`);
  for(const id of ["dir","view","scale","mode"])press(id,S[id]);
  $("bright").style.visibility=S.view==="mark"||S.mode==="all"?"visible":"hidden";
  document.querySelectorAll(".stop").forEach((b,i)=>b.setAttribute("aria-pressed",i===k));
  put($("reading"),reading());
  $("lensnote").textContent=k<0?`Step ${whole(s)}. The ring counts at stops only.`:S.mode==="now"?"All the dye that is here now.":"Only dye that never missed a stop.";
  const T={own:[`Map moves ${NAME[S.dir]}`,"The ring takes the corners in the map's order."],wrong:["Same run, wrong order",k<1||k===2?"Same pictures. The ring takes the corners in reverse.":"Same pictures, same ring now. Corners in reverse."],still:["Map never moved","Same start. Same ring as the first picture."]};
  for(const c of COLS){
    const el=COL[c],[arm]=src(c),sh=W().share[arm][S.at];
    el.querySelector("h2").textContent=T[c][0];el.querySelector(".sub").textContent=T[c][1];
    ["now","all"].forEach((m,j)=>{const cup=el.querySelector(`.cup[data-m=${m}]`),v=k>=0?d.rows[c][j][k]:null;cup.classList.toggle("off",k<0);
      put(cup.querySelector(".v"),k>=0?pct(v):"counted at stops only");
      cup.querySelector("canvas").setAttribute("aria-label",k>=0?`Ring magnified, ${m==="now"?"here now":"every stop so far"}: ${pct(v)} of the marked patch`:"Empty ring between stops");});
    put(el.querySelector(".foot"),c==="wrong"?"Same dye as in the first picture. Only the ring's order differs.":`Whole dish: ${pct(sh[0])} of the dye is in the body, ${pct(sh[1])} in food.${c==="own"&&k>=0?` Shape at this stop: ${d.hits[k]?"matched":"not matched"}.`:""}`);
    el.querySelector(".field").setAttribute("aria-label",`${T[c][0]}, world ${W().seed}, step ${whole(s)}. ${S.view==="food"?"Dye in food":S.view==="body"?"Whole body":"Dye in the body"}${S.mode==="all"&&k>=0?". Only the ring is filled, with dye that made every stop":""}.`);
  }
  counts(k);legend();
  $("play").textContent=timer?"Pause":S.at===LAST?"Replay":"Play";
  if(!timer)$("live").textContent=`World ${W().seed}, map ${NAME[S.dir]}, step ${whole(s)}. ${reading().replace(/<[^>]*>/g,"")}`;
  paint();
}
/* Hold the tallest sentence of this world, so pictures do not jump while playing. */
let heldKey="";
function hold(){
  const key=[S.w,S.dir,innerWidth].join();if(key===heldKey)return;heldKey=key;
  const el=$("reading"),at=S.at;let h=0;el.style.minHeight="0";
  for(S.at of [0,4,8,16,24,32,36,40]){put(el,reading());h=Math.max(h,Math.ceil(el.getBoundingClientRect().height));}
  S.at=at;el.style.minHeight=h+"px";
}
function rest(){clearTimeout(timer);timer=0;}
async function set(change,playing){
  if(!playing)rest();
  const w=S.w;Object.assign(S,change);S.at=Math.max(0,Math.min(LAST,S.at));
  hold();
  if(S.w!==w||!film){
    film=null;draw();const t=++ticket;
    try{const got=await load(S.w);if(t!==ticket)return;film=got;}
    catch(e){if(t===ticket)$("reading").textContent="This browser cannot unpack the saved pictures. Please open the file in a current browser. The counts below still work.";return;}
    paint();
  }else draw();
  if(!timer)try{history.replaceState(null,"",`#world=${W().seed}&map=${S.dir}&step=${step(S.at)}&count=${S.mode}&show=${S.view}&scale=${S.scale}`);}catch(e){}
}
/* With reduced motion, Play goes from stop to stop instead of through every picture. */
function tick(){
  const next=calm.matches?STOP.find(s=>s>S.at):S.at+1;
  timer=next<LAST?setTimeout(tick,calm.matches?3000:stopAt(next)>=0?1900:230):0;
  set({at:next},true);
}
function play(){
  if(timer){set({});return;}
  if(S.at===LAST)S.at=0;
  timer=setTimeout(tick,calm.matches?1200:500);draw();
}
$("play").onclick=play;$("prev").onclick=()=>set({at:S.at-1});$("next").onclick=()=>set({at:S.at+1});
$("time").oninput=e=>set({at:+e.target.value});$("world").onchange=e=>set({w:+e.target.value});
for(const id of ["dir","view","scale","mode"])$(id).onclick=e=>{const b=e.target.closest("button");if(b)set({[id]:b.dataset.v},id!=="dir");};
$("stops").onclick=e=>{const b=e.target.closest("button");if(b)set({at:STOP[+b.dataset.k]});};
$("ledger").onclick=e=>{const b=e.target.closest("button");if(b)set({w:+b.dataset.w,dir:b.dataset.d});};
addEventListener("keydown",e=>{
  if(e.ctrlKey||e.metaKey||e.altKey||e.target.tagName==="SELECT")return;
  const n=DATA.worlds.length,k=e.key.length===1?e.key.toLowerCase():e.key;
  if(k===" "){if(e.target.tagName==="BUTTON")return;e.preventDefault();play();}
  else if(k==="ArrowLeft"||k==="ArrowRight"){if(e.target.type==="range"||e.target.className==="scroll")return;e.preventDefault();set({at:S.at+(k==="ArrowLeft"?-1:1)});}
  else if(k>="1"&&k<="5")set({at:STOP[k-1]});
  else if(k==="v")set({mode:S.mode==="now"?"all":"now"},true);else if(k==="b")set({scale:S.scale==="lin"?"log":"lin"},true);
  else if(k==="d")set({dir:other(S.dir)});else if(k==="[")set({w:(S.w+n-1)%n});else if(k==="]")set({w:(S.w+1)%n});
});
let rs=0;addEventListener("resize",()=>{cancelAnimationFrame(rs);rs=requestAnimationFrame(()=>{hold();draw();});});
function fromHash(){
  const q=new URLSearchParams(location.hash.slice(1)),o={},w=DATA.worlds.findIndex(v=>v.seed===+q.get("world")),i=+q.get("step")/step(1);
  if(w>=0)o.w=w;if(q.has("step")&&Number.isInteger(i)&&i>=0&&i<=LAST)o.at=i;
  for(const [key,id,ok] of [["map","dir",DIRS],["count","mode",["now","all"]],["show","view",["mark","food","body"]],["scale","scale",["lin","log"]]])if(ok.includes(q.get(key)))o[id]=q.get(key);
  return o;
}
addEventListener("hashchange",()=>set(fromHash()));
set(fromHash());
</script>
</body>
</html>
"""


if __name__ == "__main__":
    main()
