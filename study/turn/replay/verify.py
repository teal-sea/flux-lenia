"""Read a built page back and compare it with the raw returns and the score, without build.py.

    python -B study/turn/replay/verify.py --page PAGE.html --runs DIR --score FILE --expected NEW.json

Writes the per frame hashes and the score facts that the browser test compares the screen against.
"""
import argparse
import base64
import hashlib
import json
import re
import zlib
from pathlib import Path

import numpy as np

ap = argparse.ArgumentParser()
for name in ("--page", "--runs", "--score", "--expected"):
    ap.add_argument(name, type=Path, required=True)
a = ap.parse_args()


def check(ok, what):
    if not ok:
        raise SystemExit("FAIL " + what)


raw = a.page.read_bytes()
text = raw.decode("utf-8")
data = json.loads(re.search(r"^const DATA=(.*);$", text, re.M)[1])
score = json.loads(a.score.read_bytes())
check(hashlib.sha256(a.score.read_bytes()).hexdigest() == data["score_sha"], "score hash")
check(data["practice"] is score["practice"], "mode")
check("\u2013" not in text and "\u2014" not in text and "&mdash;" not in text, "dash characters")
check(not re.search(r"/(home|srv|tmp|Users)/|https?://|flux-turn|artifacts|worktree", text.replace(
    json.dumps(data["blobs"], sort_keys=True, separators=(",", ":")), "")), "host path, mission id or link")
check(len(raw) < 25_000_000, "page over 25 MB")

movies = (("cw", "self"), ("cw", "swap"), ("ccw", "self"), ("ccw", "swap"))
seeds = [w["seed"] for w in score["worlds"]]
check([w["seed"] for w in data["worlds"]] == seeds and seeds == sorted(seeds), "world order")


def load(seed, h, m, key):
    with np.load(a.runs / str(seed) / f"{h}_{m}_fork.npz", allow_pickle=False) as z:
        return np.array(z[key])


top = max(float(load(s, h, m, "body").astype("<f4").max()) for s in seeds for h, m in movies)
check(top == data["top"], "gray scale")
frames, worst, gaps, count = {}, 0.0, {}, 0
for row, w in zip(data["worlds"], score["worlds"]):
    seed = w["seed"]
    pix = np.frombuffer(zlib.decompress(base64.b64decode(data["blobs"][str(seed)])), np.uint8)
    pix = pix.reshape(4, 25, 128, 128)
    for k, (h, m) in enumerate(movies):
        body = load(seed, h, m, "body").astype("<f4").astype("<f8")
        check(data["t"] == load(seed, h, m, "t").tolist(), "clock")
        # half a gray step is the largest rounding the display may add
        worst = max(worst, float(np.abs(pix[k] / 255 * top - body).max() / (top / 255)))
        check(row["side"][f"{h}_{m}"] == w["arms"][h][f"{m}_fork"]["side_path"], "side path")
    gaps[str(seed)] = {}
    check(set(row["gap"]) == {"cw", "ccw"}, f"{seed}: gap rows")
    for h in ("cw", "ccw"):
        # from the saved float64 bodies, before any display rounding
        x, y = load(seed, h, "self", "body"), load(seed, h, "swap", "body")
        check(x.dtype == y.dtype == np.float64 and x.shape == y.shape == (25, 128, 128), "gap input")
        want = (np.abs(x / x.sum((1, 2), keepdims=True) - y / y.sum((1, 2), keepdims=True)).sum((1, 2)) / 2)
        have = np.array(row["gap"][h], dtype=np.float64)
        check(have.shape == (25,) and bool((np.abs(have - want) <= 1e-12).all()), f"{seed} {h}: picture gap")
        check(bool(((have >= 0) & (have <= 1 + 1e-12)).all()), f"{seed} {h}: gap range")
        gaps[str(seed)][h] = [f"{100 * float(g):.1f}%" for g in want]
        count += 25
        check(np.array_equal(pix[movies.index((h, "self")), 0], pix[movies.index((h, "swap")), 0]),
              f"{seed} {h}: update 0 differs across the exchange")
        for name, arm in row["arms"][h].items():
            check(all(arm[k] == w["arms"][h][name][k] for k in arm), f"{seed} {h} {name}: arm row")
    check(row["status"] == w["status"] and row["primary"] == w["primary"], "verdict")
    frames[str(seed)] = [[hashlib.sha256(f.tobytes()).hexdigest() for f in movie] for movie in pix]
check(count == 50 * len(seeds), "gap count")
check(worst <= 0.5 + 1e-9, f"quantization error {worst} steps")
check((data["panel"] is None) == (score["panel"] is None), "panel presence")
if score["panel"]:
    check(all(data["panel"][k] == score["panel"][f"status_{k}"] for k in data["panel"]), "panel")
with open(a.expected, "x") as f:
    json.dump({"page_sha256": hashlib.sha256(raw).hexdigest(), "practice": data["practice"], "t": data["t"],
               "frames": frames, "gaps": gaps}, f)
print(f"ok: {len(seeds)} world(s), {len(seeds) * 100} frames, {count} picture gaps, worst rounding {worst:.4f} gray steps, "
      f"{len(raw)} bytes")
