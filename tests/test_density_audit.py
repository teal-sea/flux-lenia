"""Synthetic checks for density.audit. No simulation, study seeds or runs."""

import hashlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

from density import audit as da


ROOT = Path(__file__).resolve().parents[1]
SHARES = {"normal_off": .4, "normal_on": .6, "free_off": .4, "free_on": .6}


def _digest(arrays):
    h = hashlib.sha256()
    for k in ("A", "G", "F"):
        h.update(np.asarray(arrays[k], dtype="<f8").tobytes(order="C"))
    return h.hexdigest()


def _measure(s):
    mass = s["A"].sum(axis=0)
    body = float(mass.sum())
    anc = np.clip((1 + s["G"][-1]) / 2, 0, 1)
    mixed = (anc > .1) & (anc < .9)
    F = s["F"]
    return dict(body=body, food=float(F.sum()), share=float((mass * anc).sum() / body),
                hybrid=float(mass[mixed].sum() / body),
                cover=float(np.mean(mass >= .05)), food_cv=float(F.std() / F.mean()))


def _write_world(folder, seed, rng_seed):
    rng = np.random.default_rng(rng_seed)
    initial = dict(A=rng.uniform(0, .03, (3, 128, 128)), G=rng.uniform(-1, 1, (9, 128, 128)),
                   F=rng.uniform(.01, .2, (128, 128)))
    folder.mkdir(parents=True)
    states = {"initial": initial}
    for i, arm in enumerate(da.ARMS):
        A = initial["A"] * (0.9 - 0.05 * i)
        G = initial["G"].copy()
        G[-1] = 0.0
        moved = initial["A"].sum() - A.sum()
        states[arm] = dict(A=A, G=G, F=initial["F"] + moved / F_CELLS)
    sha = {}
    for name, s in states.items():
        np.savez(folder / f"{name}.npz", **s)
        sha[name] = _digest(s)
    m0 = _measure(initial)
    series = {f: np.empty((4, 301)) for f in da.SERIES_FIELDS}
    for f in da.SERIES_FIELDS:
        series[f][:] = m0[f]
    for i, arm in enumerate(da.ARMS):
        series["share"][i, 1:300] = SHARES[arm]
        series["cover"][i, 1:300] = .5
        series["food_cv"][i, 1:300] = .5
        for f, v in _measure(states[arm]).items():
            series[f][i, 300] = v
    np.savez(folder / "series.npz", t=np.arange(301, dtype=np.int64) * 1000, **series)
    total = series["body"] + series["food"]
    drift = float(np.max(np.abs(total - total[0, 0]) / total[0, 0]))
    meta = dict(seed=seed, species="SPECIES_001_OSCILLIS", genome_sha256=da.GENOME,
                steps=300000, arms=list(da.ARMS), gains=[0, 10, 0, 10],
                thresholds=[0.3, 0.3, 0, 0], sha256=sha, start_sha256=[sha["initial"]] * 4,
                max_drift=drift)
    (folder / "meta.json").write_text(json.dumps(meta))


F_CELLS = 128 * 128


@pytest.fixture(scope="module")
def pristine(tmp_path_factory):
    root = tmp_path_factory.mktemp("pristine") / "records"
    for k, seed in enumerate(da.SEEDS):
        _write_world(root / str(seed), seed, 1000 + k)  # distinct synthetic starts
    return root


@pytest.fixture
def records(pristine, tmp_path):
    out = tmp_path / "records"
    shutil.copytree(pristine, out)
    return out


def edit_series(root, seed, fn):
    path = root / str(seed) / "series.npz"
    with np.load(path) as z:
        data = {k: z[k].copy() for k in z.files}
    fn(data)
    np.savez(path, **data)


def set_tail(root, seed, arm, value):
    i = da.ARMS.index(arm)

    def fn(d):
        d["share"][i, 271:300] = value
    edit_series(root, seed, fn)


def test_baseline_flip_survives_and_distinct_starts(records):
    result = da.audit(records)
    assert result["errors"] == []
    assert result["verdict"] == "flip_survives"
    assert (result["controls"], result["retained"], result["lost"], result["lawns"]) == (5, 5, 0, 0)
    starts = {json.loads((records / str(s) / "meta.json").read_text())["sha256"]["initial"]
              for s in da.SEEDS}
    assert len(starts) == 5


def test_cover_endpoint_mismatch_rejected(records):
    edit_series(records, 62, lambda d: d["cover"].__setitem__((1, 300), d["cover"][1, 300] + 1e-6))
    result = da.audit(records)
    assert result["verdict"] == "invalid"
    assert any("cover disagrees" in e for e in result["errors"])


def test_food_cv_endpoint_mismatch_rejected(records):
    edit_series(records, 63, lambda d: d["food_cv"].__setitem__((2, 300), d["food_cv"][2, 300] + 1e-9))
    result = da.audit(records)
    assert any("food_cv disagrees" in e for e in result["errors"])
    assert result["verdict"] == "invalid"


def test_absolute_not_relative_tolerance(records):
    # body is about 700, so a 5e-12 error passes a 1e-14 relative tolerance but not absolute 1e-12
    def fn(d):
        assert d["body"][0, 300] > 500
        d["body"][0, 300] += 5e-12
    edit_series(records, 61, fn)
    result = da.audit(records)
    assert any("body disagrees" in e for e in result["errors"])
    assert result["verdict"] == "invalid"


def test_meta_max_drift_must_match_series(records):
    meta_path = records / "62" / "meta.json"
    meta = json.loads(meta_path.read_text())
    false_drift = 5e-13
    assert false_drift != meta["max_drift"] and 0 <= false_drift <= da.DRIFT_LIMIT
    meta["max_drift"] = false_drift
    meta_path.write_text(json.dumps(meta))
    result = da.audit(records)
    assert result["verdict"] == "invalid"
    assert any(e.startswith("62") and "max_drift" in e for e in result["errors"]), result["errors"]


def test_duplicate_initial_across_seeds(records):
    shutil.rmtree(records / "62")
    shutil.copytree(records / "61", records / "62")
    meta = json.loads((records / "62" / "meta.json").read_text())
    meta["seed"] = 62
    (records / "62" / "meta.json").write_text(json.dumps(meta))
    result = da.audit(records)
    assert any("duplicate initial" in e for e in result["errors"])
    assert result["verdict"] == "invalid"


@pytest.mark.parametrize("mutate,needle", [
    (lambda r: (r / "65").rename(r / "66"), "unexpected records"),
    (lambda r: (r / "61" / "free_on.npz").unlink(), "missing or unexpected"),
    (lambda r: (r / "61" / "extra.npz").write_bytes(b""), "missing or unexpected"),
    (lambda r: edit_series(r, 64, lambda d: d["food"].__setitem__((3, 150), -1.0)), "negative food"),
    (lambda r: edit_series(r, 64, lambda d: d["food"].__setitem__((3, 150), d["food"][3, 150] * 1.001)), "drift"),
    (lambda r: edit_series(r, 64, lambda d: d["cover"].__setitem__((0, 10), np.nan)), "nonfinite"),
    (lambda r: edit_series(r, 64, lambda d: d["t"].__setitem__(5, 5001)), "sample times"),
])
def test_invalid_records(records, mutate, needle):
    mutate(records)
    result = da.audit(records)
    assert result["verdict"] == "invalid"
    assert any(needle in e for e in result["errors"]), result["errors"]


def test_meta_and_state_digest(records):
    meta_path = records / "63" / "meta.json"
    meta = json.loads(meta_path.read_text())
    meta["thresholds"] = [0.3, 0.3, 0, 0.01]
    meta_path.write_text(json.dumps(meta))
    path = records / "64" / "normal_on.npz"
    with np.load(path) as z:
        s = {k: z[k].copy() for k in z.files}
    s["G"][0, 0, 0] += 1e-3
    np.savez(path, **s)
    errors = da.audit(records)["errors"]
    assert any(e.startswith("63") and "thresholds" in e for e in errors)
    assert any(e.startswith("64") and "sha256 mismatch" in e for e in errors)


def test_exact_tie_and_float_rounded_tie(records):
    up = np.nextafter(0.5, 1.0)
    for seed in da.SEEDS:
        set_tail(records, seed, "normal_on", 0.5)  # endpoint is exactly 0.5 too
    rows = da.audit(records)["results"]
    assert all(not r["controls_reproduced"] for r in rows)
    assert da.audit(records)["verdict"] == "baseline_missing"

    def fn(d):
        d["share"][1, 271] = up
    for seed in da.SEEDS:
        edit_series(records, seed, fn)
    with np.load(records / "61" / "series.npz") as z:
        tail = z["share"][1, 271:301]
    assert float(np.mean(tail)) == 0.5 and sum(tail.tolist()) / 30 == 0.5
    result = da.audit(records)
    assert all(r["controls_reproduced"] for r in result["results"])
    assert result["verdict"] == "flip_survives"


def test_baseline_missing(records):
    for seed in (61, 62):
        set_tail(records, seed, "normal_on", .4)
    result = da.audit(records)
    assert result["controls"] == 3 and result["verdict"] == "baseline_missing"


def test_a_win_lost_and_both_free_wins_not_lost(records):
    for seed in da.SEEDS:
        set_tail(records, seed, "free_on", .45)
    result = da.audit(records)
    assert result["lost"] == 5 and result["retained"] == 0
    assert result["verdict"] == "A_win_lost"
    for seed in da.SEEDS:
        set_tail(records, seed, "free_off", .6)
        set_tail(records, seed, "free_on", .7)
    result = da.audit(records)
    assert (result["lost"], result["retained"]) == (0, 0)
    assert result["verdict"] == "mixed"


def test_mixed(records):
    for seed in (61, 62):
        set_tail(records, seed, "free_on", .45)
    result = da.audit(records)
    assert (result["retained"], result["lost"]) == (3, 2)
    assert result["verdict"] == "mixed"


@pytest.mark.parametrize("n_cover,n_cv,lawn", [(24, 0, True), (23, 0, False),
                                               (0, 24, True), (12, 12, True), (12, 11, False)])
def test_lawn_threshold(records, n_cover, n_cv, lawn):
    def fn(d):
        d["cover"][2, 271:271 + n_cover] = .95
        d["food_cv"][2, 271 + n_cover:271 + n_cover + n_cv] = .05
    edit_series(records, 65, fn)
    result = da.audit(records)
    row = [r for r in result["results"] if r["seed"] == 65][0]
    assert row["lawn"] == [False, False, lawn, False]
    assert result["verdict"] == ("habitat_changed" if lawn else "flip_survives")


def test_cli(records, tmp_path):
    env = {k: v for k, v in os.environ.items() if k != "PYTHONPATH"}
    run = subprocess.run([sys.executable, "-B", "-m", "density.audit", str(records)],
                         cwd=ROOT, env=env, capture_output=True, text=True, timeout=120)
    assert run.returncode == 0, run.stderr
    out = json.loads(run.stdout)
    assert out["verdict"] == "flip_survives"
    assert set(out) == {"errors", "results", "controls", "retained", "lost", "lawns", "verdict"}
    (records / "61" / "meta.json").unlink()
    run = subprocess.run([sys.executable, "-B", "-m", "density.audit", str(records)],
                         cwd=ROOT, env=env, capture_output=True, text=True, timeout=120)
    assert run.returncode == 1 and json.loads(run.stdout)["verdict"] == "invalid"
