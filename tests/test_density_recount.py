import json
import subprocess
import sys
from fractions import Fraction
from pathlib import Path

import numpy as np
import pytest

from density import recount as rc

ROOT = Path(__file__).resolve().parents[1]
ARMS = ["normal_off", "normal_on", "free_off", "free_on"]


def world(root, seed, shares=(0.4, 0.6, 0.4, 0.6), cover=0.5, food_cv=0.5, meta_edit=None):
    d = root / str(seed)
    d.mkdir(parents=True)
    for n in ["initial", *ARMS]:
        (d / f"{n}.npz").write_bytes(b"x")
    s = {k: np.full((4, 301), v, dtype=np.float64) for k, v in
         dict(share=0.5, hybrid=0.0, body=1.0, food=1.0, cover=cover, food_cv=food_cv).items()}
    for i, v in enumerate(shares):
        s["share"][i, 271:] = v
    np.savez(d / "series.npz", t=np.arange(0, 300_001, 1000, dtype=np.int64), **s)
    meta = dict(seed=seed, species="SPECIES_001_OSCILLIS", genome_sha256=rc.GENOME,
                steps=300_000, arms=ARMS, gains=[0, 10, 0, 10], thresholds=[0.3, 0.3, 0, 0],
                sha256={n: ("a" if n == "initial" else "0") * 64 for n in ["initial", *ARMS]},
                start_sha256=["a" * 64] * 4, max_drift=0.0)
    meta.update(meta_edit or {})
    (d / "meta.json").write_text(json.dumps(meta))
    return d


def records(tmp_path, **kw):
    for seed in range(61, 66):
        world(tmp_path, seed, **kw)
    return tmp_path


def test_flip_survives_exact_means(tmp_path):
    out = rc.recount(records(tmp_path))
    assert out["errors"] == [] and out["verdict"] == "flip_survives"
    assert (out["controls"], out["retained"], out["lost"], out["lawns"]) == (5, 5, 0, 0)
    r = out["results"][0]
    assert r["means"]["normal_on"] == 0.6 and r["interaction_exact"] == "0"
    assert r["wins"] == {"normal_off": "B", "normal_on": "A", "free_off": "B", "free_on": "A"}
    assert r["habitat"]["free_on"]["cover"] == {"first": 0.5, "last": 0.5, "mean_last30": 0.5}


def test_half_tie_is_strict(tmp_path):
    out = rc.recount(records(tmp_path, shares=(0.4, 0.5, 0.4, 0.6)))
    assert out["controls"] == 0 and out["verdict"] == "baseline_missing"
    assert out["results"][0]["wins"]["normal_on"] == "tie"


def test_lost_a_win(tmp_path):
    out = rc.recount(records(tmp_path, shares=(0.4, 0.6, 0.45, 0.45)))
    assert out["lost"] == 5 and out["retained"] == 0 and out["verdict"] == "A_win_lost"
    assert Fraction(out["results"][0]["interaction_exact"]) > 0


def test_lawn_counts_either_reason(tmp_path):
    root = records(tmp_path)
    s = dict(np.load(root / "63" / "series.npz"))
    s["cover"][2, 271:283] = 0.95
    s["food_cv"][2, 283:295] = 0.05
    np.savez(root / "63" / "series.npz", **s)
    out = rc.recount(root)
    assert out["results"][2]["lawn_samples"]["free_off"] == 24
    assert out["lawns"] == 1 and out["verdict"] == "habitat_changed"


def test_exact_mean_not_float_sum():
    v = np.array([0.1] * 10 + [0.7] * 20)
    assert rc.exact_mean(v) == sum(map(Fraction, v)) / 30


@pytest.mark.parametrize("damage", ["missing_seed", "nan", "short_t", "meta", "extra_file", "body"])
def test_invalid_data_nonzero(tmp_path, damage):
    root = records(tmp_path)
    d = root / "62"
    s = dict(np.load(d / "series.npz"))
    if damage == "missing_seed":
        for p in (root / "65").iterdir():
            p.unlink()
        (root / "65").rmdir()
    elif damage == "nan":
        s["share"][1, 5] = np.nan
    elif damage == "short_t":
        s = {k: v[..., :300] for k, v in s.items()}
    elif damage == "meta":
        m = json.loads((d / "meta.json").read_text())
        m["thresholds"] = [0.3, 0.3, 0.3, 0]
        (d / "meta.json").write_text(json.dumps(m))
    elif damage == "extra_file":
        (d / "notes.txt").write_text("x")
    elif damage == "body":
        s["body"][0, 9] = 0.0
    np.savez(d / "series.npz", **s)
    out = rc.recount(root)
    assert out["verdict"] == "invalid" and out["errors"]
    p = subprocess.run([sys.executable, "-B", "-m", "density.recount", str(root)],
                       cwd=ROOT, capture_output=True, text=True)
    assert p.returncode == 1 and json.loads(p.stdout)["verdict"] == "invalid"


@pytest.mark.parametrize("edit", [
    dict(start_sha256={n: "a" * 64 for n in ARMS}),
    dict(start_sha256=["a" * 64] * 3),
    dict(start_sha256=["a" * 64] * 3 + ["b" * 64]),
    dict(start_sha256=["b" * 64] * 4),
    dict(start_sha256=["A" * 64] * 4),
    dict(sha256={n: "xyz" for n in ["initial", *ARMS]}),
    dict(sha256=["a" * 64] * 5),
    dict(gains=[False, 10, False, 10]),
])
def test_malformed_meta_rejected(tmp_path, edit):
    d = world(tmp_path, 61, meta_edit=edit)
    with pytest.raises(ValueError):
        rc.load(d, 61)
