"""Refusal tests on disposable copies of one verified practice return. No outcome is made up.

    python -B study/turn/replay/test_build.py RUNS SCORE SCORE_SHA MANIFEST SCRATCH_DIR
"""
import hashlib
import io
import json
import shutil
import sys
from contextlib import redirect_stdout
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build  # noqa: E402

runs, score, score_sha, manifest, scratch = sys.argv[1:]
scratch = Path(scratch)
scratch.mkdir(parents=True)


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def fresh(name):
    d = scratch / name
    shutil.copytree(runs, d / "runs")
    shutil.copy(manifest, d / "manifest")
    shutil.copy(score, d / "score.json")
    return d


def rehash(d, rel):
    """Refresh one manifest line, to reach the checks behind the file hashes."""
    lines = (d / "manifest").read_text().splitlines()
    (d / "manifest").write_text("".join(
        (f"{sha(d / 'runs' / rel)}  {rel}" if x.endswith("  " + rel) else x) + "\n" for x in lines))


def run(d, want_sha=score_sha, practice=True, out="page.html"):
    args = ["--runs", str(d / "runs"), "--score", str(d / "score.json"), "--score-sha", want_sha,
            "--manifest", str(d / "manifest"), "--out", str(d / out)] + (["--practice"] if practice else [])
    with redirect_stdout(io.StringIO()):
        build.main(args)


def refused(name, change=None, text="", **kw):
    d = fresh(name)
    if change:
        change(d)
    try:
        run(d, **kw)
    except (build.Refused, OSError, KeyError, ValueError) as e:
        assert text in str(e), f"{name}: refused for another reason: {e}"
        assert kw.get("out") or not (d / "page.html").exists()
        print("refused", name, "|", str(e)[:90])
    else:
        raise AssertionError(f"{name}: was accepted")
    shutil.rmtree(d)


A = "99/cw_swap_fork"


def flip(d):
    p = d / "runs" / (A + ".npz")
    b = bytearray(p.read_bytes())
    b[len(b) // 2] ^= 1
    p.write_bytes(bytes(b))


def side(key, value):
    def change(d):
        p = d / "runs" / (A + ".json")
        x = json.loads(p.read_text())
        x[key] = value
        p.write_text(json.dumps(x))
        rehash(d, A + ".json")
    return change


def clock(d):
    p = d / "runs" / (A + ".npz")
    with np.load(p) as z:
        x = {k: z[k] for k in z.files}
    x["t"] = x["t"] * 2
    np.savez(p, **x)
    rehash(d, A + ".npz")
    side("npz_sha256", sha(p))(d)


def stale(d):
    (d / "score.json").write_text((d / "score.json").read_text() + " ")


good = fresh("control")
run(good)
first = sha(good / "page.html")
run(good, out="again.html")
assert sha(good / "again.html") == first
print("accepted control, rebuild is byte identical", first)

refused("stale-score", stale, "--score-sha")
refused("wrong-score-sha", text="--score-sha", want_sha="0" * 64)
refused("practice-as-study", text="--practice", practice=False)
refused("altered-array", flip, "original hash")
refused("extra-file", lambda d: (d / "runs/99/extra.json").write_text("{}"), "expected set")
refused("missing-file", lambda d: (d / "runs" / (A + ".json")).unlink(), "expected set")
refused("extra-world", lambda d: (d / "runs/106").mkdir(), "other folders")
refused("short-manifest", lambda d: (d / "manifest").write_text(
    "".join((d / "manifest").read_text().splitlines(True)[1:])), "exactly")
refused("mixed-study-file", side("practice", False), "practice is wrong")
refused("wrong-arm", side("probe", "hold"), "probe is wrong")
refused("wrong-host", side("host", "ccw"), "host is wrong")
refused("wrong-clock", clock, "clock")
refused("existing-output", lambda d: (d / "page.html").write_text("keep"), "already exists", out="page.html")
shutil.rmtree(scratch)
print("14 cases: 1 accepted, 13 refused")
