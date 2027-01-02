"""Build the motion replay of the fork screen as one offline HTML file. NumPy and standard library.

    python -B study/turn/replay/build.py --runs DIR --score FILE --score-sha HEX --manifest FILE \\
        --out NEW.html [--manifest-sha HEX] [--practice]

Every file under --runs must be listed in the manifest with its original hash. Calls, reasons and
counts come only from the score named by --score-sha; nothing is scored again here. Run
`score.py --check` on the score first: this builder does not replace that check.
"""
import argparse
import base64
import hashlib
import io
import json
import re
import sys
import zlib
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
HOSTS = ("cw", "ccw")
ARMS = tuple((m, p) for m in ("self", "swap") for p in ("fork", "hold", "ramp", "cross", "release"))
ARMS += (("flat", "fork"), ("flat", "hold"), ("tiny_self", "fork"), ("tiny_swap", "fork"),
         ("self", "plus"), ("self", "minus"))
MOVIES = tuple((h, m) for h in HOSTS for m in ("self", "swap"))   # reading order of the 2 x 2
FRAMES, N = 25, 128


class Refused(ValueError):
    pass


def require(ok, what):
    if not ok:
        raise Refused(what)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def load_json(data, what):
    def constant(_):
        raise Refused(f"{what}: non-finite number")
    out = json.loads(data, parse_constant=constant)
    require(type(out) is dict, f"{what}: not an object")
    return out


def load_score(path, want_sha, practice, seeds):
    data = path.read_bytes()
    require(sha(data) == want_sha, "the score is not the one named by --score-sha")
    s = load_json(data, "score")
    require(s.get("study") == "turn" and s.get("schema") == 1
            and s.get("exchange_rule") == "shared-mass-v1", "this is not a turn score")
    require(s.get("practice") is practice, "the score and --practice disagree")
    require([w["seed"] for w in s["worlds"]] == list(seeds), "the score holds other worlds")
    require((s["panel"] is None) == practice, "the panel does not fit the mode")
    for w in s["worlds"]:
        p = w["primary"]
        want = ("unreadable" if not p["healthy_probe"] else
                "candidate" if p["turn_candidate"] else "miss")
        require(w["status"] == want, f"world {w['seed']}: status and flags disagree")
        for h in HOSTS:
            require(set(w["arms"][h]) == {f"{m}_{p}" for m, p in ARMS},
                    f"world {w['seed']}: the score has another arm set")
            for name, a in w["arms"][h].items():
                require(a["call"] in (-1, 0, 1) and a["call"] == w["calls"][h][name]
                        and len(a["side_path"]) == FRAMES, f"world {w['seed']} {h} {name}: bad arm row")
    if s["panel"] is not None:
        for name in ("candidate", "miss", "unreadable"):
            require(s["panel"][f"status_{name}"] == [w["seed"] for w in s["worlds"] if w["status"] == name],
                    "the panel and the worlds disagree")
    return s


def load_manifest(path, want_sha, runs, seeds):
    data = path.read_bytes()
    require(want_sha is None or sha(data) == want_sha, "the manifest is not the one named")
    listed = {}
    for line in data.decode("ascii").splitlines():
        m = re.fullmatch(r"([0-9a-f]{64})  (\S+)", line)
        require(m and m[2] not in listed, "the manifest has a malformed or repeated line")
        listed[m[2]] = m[1]
    want = {f"{s}/{h}_{m}_{p}{e}" for s in seeds for h in HOSTS for m, p in ARMS for e in (".npz", ".json")}
    require(set(listed) == want, f"the manifest does not list exactly the {len(want)} expected files")
    require({p.name for p in runs.iterdir()} == {str(s) for s in seeds}, "--runs holds other folders or files")
    have = {f"{s}/{p.name}" for s in seeds for p in (runs / str(s)).iterdir()}
    require(have == want, f"--runs differs from the expected set: missing {sorted(want - have)[:3]}, "
                          f"extra {sorted(have - want)[:3]}")
    return listed, sha(data)


def read_listed(runs, listed, name):
    path = runs / name
    require(path.is_file() and not path.is_symlink(), f"{name}: not a regular file")
    data = path.read_bytes()
    require(sha(data) == listed[name], f"{name}: bytes differ from the original hash")
    return data


def read_arm(runs, listed, seed, host, mix, probe, practice):
    """One verified pair. Returns the float64 density movie."""
    stem = f"{seed}/{host}_{mix}_{probe}"
    side = load_json(read_listed(runs, listed, stem + ".json"), stem)
    step = 10 if practice else 500
    want = {"seed": seed, "host": host, "mix": mix, "probe": probe, "practice": practice,
            "interval": step, "steps": 24 * step, "valid": True, "npz_sha256": listed[stem + ".npz"]}
    for k, v in want.items():
        require(type(side.get(k)) is type(v) and side[k] == v, f"{stem}: {k} is wrong")
    with np.load(io.BytesIO(read_listed(runs, listed, stem + ".npz")), allow_pickle=False) as z:
        t, body = z["t"], z["body"]
    require(t.dtype == np.dtype("<i8") and np.array_equal(t, np.arange(FRAMES) * step),
            f"{stem}: t does not follow the clock")
    require(body.dtype == np.dtype("<f8") and body.shape == (FRAMES, N, N)
            and bool(np.isfinite(body).all()) and float(body.min()) >= -1e-12, f"{stem}: bad density")
    return body


def picture_gap(x, y):
    """Half the L1 distance between two densities, each scaled to total 1, per saved frame. 0 to 1."""
    out = []
    for p, q in zip(x, y):
        require(float(p.sum()) > 0 and float(q.sum()) > 0, "an empty picture has no gap")
        out.append(float(0.5 * np.abs(p / p.sum() - q / q.sum()).sum()))
    return out


def build(a):
    seeds = (99,) if a.practice else tuple(range(101, 111))
    score = load_score(a.score, a.score_sha, a.practice, seeds)
    listed, manifest_sha = load_manifest(a.manifest, a.manifest_sha, a.runs, seeds)
    movies, gaps = {}, {}
    for seed in seeds:                       # one pair in memory at a time
        for h in HOSTS:
            own = None                       # this body's unchanged fork movie, still float64
            for m, p in ARMS:
                body = read_arm(a.runs, listed, seed, h, m, p, a.practice)
                if p == "fork" and (h, m) in MOVIES:
                    movies[seed, h, m] = body.astype("<f4")
                    if m == "self":
                        own = body
                    else:
                        gaps[seed, h] = picture_gap(own, body)
    top = float(max(v.max() for v in movies.values()))
    require(top > 0, "every picture is empty")

    worlds, blobs = [], {}
    for w in score["worlds"]:
        seed = w["seed"]
        stack = np.stack([movies.pop((seed, h, m)) for h, m in MOVIES]).astype(np.float64)
        gray = np.floor(np.clip(stack / top, 0, 1) * 255 + 0.5).astype(np.uint8)
        blobs[str(seed)] = base64.b64encode(zlib.compress(gray.tobytes(), 9)).decode()
        part = w["checks"]["pair"]["reassigned_fraction"]["swap"]
        worlds.append({"seed": seed, "status": w["status"], "primary": w["primary"], "moved": part,
                       "native": w["fork"]["native_difference"],
                       "gap": {h: gaps[seed, h] for h in HOSTS},
                       "arms": {h: {n: {k: x[k] for k in ("call", "leans", "failed", "late", "beyond_hold",
                                                           "sustained_from_sample")}
                                    for n, x in w["arms"][h].items()} for h in HOSTS},
                       "side": {f"{h}_{m}": w["arms"][h][f"{m}_fork"]["side_path"] for h, m in MOVIES}})
    step = 10 if a.practice else 500
    panel = score["panel"] and {k: score["panel"][f"status_{k}"] for k in ("candidate", "miss", "unreadable")}
    data = {"practice": a.practice, "t": [i * step for i in range(FRAMES)], "top": top,
            "limits": score["limits"], "panel": panel, "worlds": worlds, "blobs": blobs,
            "score_sha": a.score_sha, "manifest_sha": manifest_sha}
    text = json.dumps(data, sort_keys=True, separators=(",", ":"), allow_nan=False).replace("<", "\\u003c")
    template = (HERE / "page.html").read_text(encoding="utf-8")
    require(template.count("/*DATA*/") == 1, "the page template is damaged")
    return template.replace("/*DATA*/", text).encode("utf-8")


def main(argv):
    ap = argparse.ArgumentParser(allow_abbrev=False)
    for name in ("--runs", "--score", "--manifest", "--out"):
        ap.add_argument(name, type=Path, required=True)
    ap.add_argument("--score-sha", required=True)
    ap.add_argument("--manifest-sha")
    ap.add_argument("--practice", action="store_true")
    a = ap.parse_args(argv)
    require(not a.out.exists(), "--out already exists")
    page = build(a)
    with open(a.out, "xb") as f:
        f.write(page)
    print(len(page), "bytes, sha256", sha(page), "PRACTICE" if a.practice else "STUDY")


if __name__ == "__main__":
    try:
        main(sys.argv[1:])
    except (Refused, OSError, KeyError, TypeError, ValueError) as e:
        sys.exit(f"REFUSED, nothing written: {type(e).__name__}: {e}")
