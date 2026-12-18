"""Synthetic checks for locality.audit. No simulation, study seeds or runs.

Seed labels 61 to 65 name synthetic folders only; every array is random noise.
"""

from fractions import Fraction
import hashlib
import json
import os
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

import numpy as np
import pytest

from locality import audit as la


ROOT = Path(__file__).resolve().parents[1]
ARMS = ("blind", "local", "mean")
# Default closing shares: blind loses, local and mean dominate, so every world is retained.
CLOSE = {"blind": 0.0, "local": 1.0, "mean": 1.0}
F_CELLS = 128 * 128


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


def _end_state(initial, i, share):
    A = initial["A"] * (0.9 - 0.05 * i)
    G = initial["G"].copy()
    G[-1] = 2 * share - 1
    moved = initial["A"].sum() - A.sum()
    return dict(A=A, G=G, F=initial["F"] + moved / F_CELLS)


def _write_world(folder, seed, rng_seed):
    rng = np.random.default_rng(rng_seed)
    initial = dict(A=rng.uniform(0, .03, (3, 128, 128)), G=rng.uniform(-1, 1, (9, 128, 128)),
                   F=rng.uniform(.01, .2, (128, 128)))
    folder.mkdir(parents=True)
    states = {"initial": initial}
    for i, arm in enumerate(ARMS):
        states[arm] = _end_state(initial, i, CLOSE[arm])
    sha = {}
    for name, s in states.items():
        np.savez(folder / f"{name}.npz", **s)
        sha[name] = _digest(s)
    m0 = _measure(initial)
    series = {f: np.empty((3, 301)) for f in la.SERIES_FIELDS}
    for f in la.SERIES_FIELDS:
        series[f][:] = m0[f]
    for i, arm in enumerate(ARMS):
        series["share"][i, 1:300] = CLOSE[arm]
        series["cover"][i, 1:300] = .5
        series["food_cv"][i, 1:300] = .5
        for f, v in _measure(states[arm]).items():
            series[f][i, 300] = min(v, 1.0) if f == "hybrid" else v
    np.savez(folder / "series.npz", t=np.arange(301, dtype=np.int64) * 1000, **series)
    total = series["body"] + series["food"]
    drift = float(np.max(np.abs(total - total[0, 0]) / total[0, 0]))
    meta = dict(seed=seed, species="SPECIES_001_OSCILLIS", genome_sha256=la.GENOME,
                steps=300000, arms=list(ARMS), gains=[0, 10, 10],
                thresholds=[0.3, 0.3, 0.3], sha256=sha, start_sha256=[sha["initial"]] * 3,
                max_drift=drift)
    (folder / "meta.json").write_text(json.dumps(meta))


@pytest.fixture(scope="module")
def pristine(tmp_path_factory):
    root = tmp_path_factory.mktemp("pristine") / "records"
    for k, seed in enumerate(la.SEEDS):
        _write_world(root / str(seed), seed, 2000 + k)  # distinct synthetic starts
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


def edit_meta(root, seed, fn):
    path = root / str(seed) / "meta.json"
    meta = json.loads(path.read_text())
    fn(meta)
    path.write_text(json.dumps(meta))


def set_close(root, seed, arm, value):
    """Set all 30 closing shares of one arm, endpoint state included, consistently."""
    i = ARMS.index(arm)
    folder = root / str(seed)
    with np.load(folder / "initial.npz") as z:
        initial = {k: z[k].copy() for k in z.files}
    state = _end_state(initial, i, value)
    np.savez(folder / f"{arm}.npz", **state)
    measured = _measure(state)
    assert abs(measured["share"] - value) <= 1e-14

    def fn(d):
        d["share"][i, 271:301] = value
        d["hybrid"][i, 300] = min(measured["hybrid"], 1.0)
    edit_series(root, seed, fn)
    edit_meta(root, seed, lambda m: m["sha256"].__setitem__(arm, _digest(state)))


def row_of(result, seed):
    return [r for r in result["results"] if r["seed"] == seed][0]


def test_all_retained_rows_and_keys(records):
    result = la.audit(records)
    assert result["errors"] == []
    assert result["verdict"] == "mean_sufficient"
    assert (result["controls"], result["retained"], result["lost"], result["lawns"]) == (5, 5, 0, 0)
    assert set(result) == {"errors", "results", "controls", "retained", "lost", "lawns", "verdict"}
    assert [r["seed"] for r in result["results"]] == list(la.SEEDS)
    row = result["results"][0]
    assert set(row) == {"seed", "max_drift", "blind_mean", "local_mean", "mean_mean",
                        "local_minus_mean", "mean_minus_blind", "controls_reproduced",
                        "retained_dominance", "lost_a_win", "lawn"}
    assert (row["blind_mean"], row["local_mean"], row["mean_mean"]) == (0.0, 1.0, 1.0)
    assert (row["local_minus_mean"], row["mean_minus_blind"]) == (0.0, 1.0)
    assert row["lawn"] == [False, False, False]


def test_local_variation_matters_and_paired_differences(records):
    for seed in la.SEEDS:
        set_close(records, seed, "mean", 0.25)
    result = la.audit(records)
    assert result["errors"] == []
    assert (result["controls"], result["retained"], result["lost"]) == (5, 0, 5)
    assert result["verdict"] == "local_variation_matters"
    row = row_of(result, 63)
    assert (row["local_minus_mean"], row["mean_minus_blind"]) == (0.75, 0.25)


def test_intermediate_mean_is_neither_retained_nor_lost(records):
    for seed in la.SEEDS:
        set_close(records, seed, "mean", 0.7)
    result = la.audit(records)
    assert (result["retained"], result["lost"]) == (0, 0)
    assert result["verdict"] == "mixed"


def test_baseline_missing_precedes_everything(records):
    set_close(records, 61, "local", 0.8)  # A wins but does not dominate
    set_close(records, 62, "blind", 0.5)  # blind tie is not a B win
    result = la.audit(records)
    assert result["controls"] == 3 and result["retained"] == 3
    assert result["verdict"] == "baseline_missing"


def test_disjoint_unpaired_outcomes_do_not_count(records):
    # Eligible on 61-64 only. Mean dominates on 62-65, mean loses on 61 and 65 elsewhere.
    set_close(records, 65, "blind", 0.6)
    set_close(records, 61, "mean", 0.2)
    result = la.audit(records)
    assert result["controls"] == 4
    assert (result["retained"], result["lost"]) == (3, 1)
    assert not row_of(result, 65)["retained_dominance"]
    assert result["verdict"] == "mixed"
    # A loss in a world without eligibility must not count either.
    set_close(records, 65, "mean", 0.2)
    result = la.audit(records)
    assert (result["retained"], result["lost"]) == (3, 1)
    assert not row_of(result, 65)["lost_a_win"]


def test_threshold_boundaries_are_rational_and_one_step_changes_them(records):
    nine = 0.9  # binary64 0.9 is slightly above 9/10
    assert Fraction(nine) > Fraction(9, 10)
    below = np.nextafter(nine, 0.0)
    assert Fraction(float(below)) < Fraction(9, 10)
    for seed in la.SEEDS:
        set_close(records, seed, "local", nine)
        set_close(records, seed, "mean", nine)
    result = la.audit(records)
    assert result["errors"] == []
    assert (result["controls"], result["retained"]) == (5, 5)
    for seed in (61, 62):
        set_close(records, seed, "mean", float(below))
    result = la.audit(records)
    assert (result["retained"], result["lost"]) == (3, 0)
    assert result["verdict"] == "mixed"
    set_close(records, 63, "local", float(below))
    result = la.audit(records)
    assert result["controls"] == 4 and result["verdict"] == "mixed"
    set_close(records, 64, "local", float(below))
    assert la.audit(records)["verdict"] == "baseline_missing"


def test_half_boundaries(records):
    for seed in la.SEEDS:
        set_close(records, seed, "blind", 0.5)
    result = la.audit(records)
    assert result["controls"] == 0 and result["verdict"] == "baseline_missing"
    for seed in la.SEEDS:
        set_close(records, seed, "blind", float(np.nextafter(0.5, 0.0)))
        set_close(records, seed, "mean", 0.5)  # a tie is not a loss
    result = la.audit(records)
    assert (result["controls"], result["retained"], result["lost"]) == (5, 0, 0)
    for seed in la.SEEDS:
        set_close(records, seed, "mean", float(np.nextafter(0.5, 0.0)))
    result = la.audit(records)
    assert result["lost"] == 5 and result["verdict"] == "local_variation_matters"


def test_exact_mean_not_float_mean(records):
    # A naive float sum over 30 gives exactly 0.9 here while the exact mean lies below 9/10.
    nine = 0.9
    below = float(np.nextafter(nine, 0.0))
    tail = [below] * 7 + [nine] * 23
    assert sum(tail) / 30 == 0.9
    assert sum(Fraction(x) for x in tail) / 30 < Fraction(9, 10)
    for seed in la.SEEDS:
        set_close(records, seed, "mean", nine)
        edit_series(records, seed, lambda d: d["share"].__setitem__((2, slice(271, 278)), below))
    result = la.audit(records)
    assert result["errors"] == []
    assert (result["controls"], result["retained"], result["lost"]) == (5, 0, 0)
    assert result["verdict"] == "mixed"
    # Lifting a single sample by one step makes the exact mean equal 9/10, which dominates.
    edit_series(records, 61, lambda d: d["share"].__setitem__((2, 271), nine))
    with np.load(records / "61" / "series.npz") as z:
        exact = sum(Fraction(float(x)) for x in z["share"][2, 271:301]) / 30
    assert exact == Fraction(9, 10)
    result = la.audit(records)
    assert row_of(result, 61)["retained_dominance"] and result["retained"] == 1


@pytest.mark.parametrize("n_cover,n_cv,lawn", [(24, 0, True), (23, 0, False),
                                               (0, 24, True), (12, 12, True), (12, 11, False)])
def test_lawn_flags_are_secondary(records, n_cover, n_cv, lawn):
    def fn(d):
        d["cover"][0, 271:271 + n_cover] = .95
        d["food_cv"][0, 271 + n_cover:271 + n_cover + n_cv] = .05
    edit_series(records, 65, fn)
    result = la.audit(records)
    assert row_of(result, 65)["lawn"] == [lawn, False, False]
    assert result["lawns"] == int(lawn)
    assert result["verdict"] == "mean_sufficient"  # never a veto


def test_lawn_counts_worlds_not_runs(records):
    def fn(d):
        d["cover"][:, 271:300] = .99
    edit_series(records, 62, fn)
    result = la.audit(records)
    assert row_of(result, 62)["lawn"] == [True, True, True]
    assert result["lawns"] == 1 and result["verdict"] == "mean_sufficient"


def test_endpoint_tolerance_absolute(records):
    def fn(d):
        assert d["body"][2, 300] > 500
        d["body"][2, 300] += 5e-12
    edit_series(records, 61, fn)
    result = la.audit(records)
    assert any("body disagrees" in e for e in result["errors"])
    assert result["verdict"] == "invalid"
    assert result["controls"] is None


def test_meta_max_drift_must_match_series(records):
    edit_meta(records, 62, lambda m: m.__setitem__("max_drift", 5e-13))
    result = la.audit(records)
    assert result["verdict"] == "invalid"
    assert any(e.startswith("62") and "max_drift" in e for e in result["errors"])


def _dup_key_meta(root):
    path = root / "61" / "meta.json"
    text = path.read_text()
    path.write_text(text[:-1] + ', "seed": 61}')


def _dup_member_npz(root):
    path = root / "64" / "local.npz"
    with zipfile.ZipFile(path, "a") as z:
        with z.open("F.npy") as src:
            data = src.read()
        import warnings
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            z.writestr("F.npy", data)


def _copy_arm(root, seed, src, dst):
    shutil.copy(root / str(seed) / f"{src}.npz", root / str(seed) / f"{dst}.npz")
    edit_meta(root, seed, lambda m: m["sha256"].__setitem__(dst, m["sha256"][src]))
    i, j = ARMS.index(src), ARMS.index(dst)

    def fn(d):
        for f in la.SERIES_FIELDS:
            d[f][j, 300] = d[f][i, 300]
    edit_series(root, seed, fn)


def _duplicate_world(root):
    shutil.rmtree(root / "62")
    shutil.copytree(root / "61", root / "62")
    edit_meta(root, 62, lambda m: m.__setitem__("seed", 62))


@pytest.mark.parametrize("mutate,needle", [
    (lambda r: (r / "65").rename(r / "66"), "unexpected records"),
    (lambda r: (r / "61" / "mean.npz").unlink(), "missing or unexpected"),
    (lambda r: (r / "61" / "free_on.npz").write_bytes(b""), "missing or unexpected"),
    (lambda r: edit_series(r, 64, lambda d: d["food"].__setitem__((2, 150), -1.0)), "negative food"),
    (lambda r: edit_series(r, 64, lambda d: d["food"].__setitem__((2, 150), d["food"][2, 150] * 1.001)), "drift"),
    (lambda r: edit_series(r, 64, lambda d: d["cover"].__setitem__((0, 10), np.nan)), "nonfinite"),
    (lambda r: edit_series(r, 64, lambda d: d["share"].__setitem__((1, 280), np.inf)), "nonfinite"),
    (lambda r: edit_series(r, 64, lambda d: d["t"].__setitem__(5, 5001)), "sample times"),
    (lambda r: edit_series(r, 64, lambda d: d.__setitem__("t", d["t"].astype(np.int32))), "dtype"),
    (lambda r: edit_series(r, 64, lambda d: d.__setitem__("share", d["share"][:, :300])), "shape"),
    (lambda r: edit_series(r, 64, lambda d: d.__setitem__("extra", d["t"])), "unexpected or missing arrays"),
    (lambda r: edit_series(r, 64, lambda d: d.__setitem__("food_cv", np.vstack([d["food_cv"], d["food_cv"][:1]]))), "shape"),
    (lambda r: edit_series(r, 63, lambda d: d["share"].__setitem__((2, 0), 0.3)), "differs at initial"),
    (lambda r: edit_meta(r, 63, lambda m: m.__setitem__("arms", ["blind", "mean", "local"])), "wrong arms"),
    (lambda r: edit_meta(r, 63, lambda m: m.__setitem__("gains", [0, 10, 0])), "wrong gains"),
    (lambda r: edit_meta(r, 63, lambda m: m.__setitem__("gains", [False, 10, 10])), "wrong gains"),
    (lambda r: edit_meta(r, 63, lambda m: m.__setitem__("thresholds", [0.3, 0.3, 0])), "wrong thresholds"),
    (lambda r: edit_meta(r, 63, lambda m: m.__setitem__("steps", 300001)), "wrong steps"),
    (lambda r: edit_meta(r, 63, lambda m: m.__setitem__("start_sha256", m["start_sha256"][:2])), "start_sha256"),
    (lambda r: edit_meta(r, 63, lambda m: m["start_sha256"].__setitem__(2, "0" * 64)), "start_sha256"),
    (lambda r: edit_meta(r, 63, lambda m: m.__setitem__(
        "sha256", {k: m["sha256"][k] for k in ("initial", "local", "blind", "mean")})), "sha256 order"),
    (lambda r: edit_meta(r, 63, lambda m: m["sha256"].__setitem__("mean", "0" * 64)), "sha256 mismatch"),
    (_dup_key_meta, "duplicate field"),
    (_dup_member_npz, "unexpected or missing arrays"),
    (lambda r: _copy_arm(r, 62, "local", "mean"), "duplicate state"),
    (_duplicate_world, "duplicate"),
])
def test_invalid_records(records, mutate, needle):
    mutate(records)
    result = la.audit(records)
    assert result["verdict"] == "invalid"
    assert any(needle in e for e in result["errors"]), result["errors"]
    assert result["controls"] is None and result["retained"] is None


def test_endpoint_state_negative_and_nonfinite(records):
    path = records / "65" / "blind.npz"
    with np.load(path) as z:
        s = {k: z[k].copy() for k in z.files}
    s["F"][0, 0] = -1e-3
    np.savez(path, **s)
    edit_meta(records, 65, lambda m: m["sha256"].__setitem__("blind", _digest(s)))
    errors = la.audit(records)["errors"]
    assert any(e.startswith("65") and "negative density" in e for e in errors), errors


def test_cli(records):
    env = {k: v for k, v in os.environ.items() if k != "PYTHONPATH"}
    cmd = [sys.executable, "-B", "-m", "locality.audit", str(records)]
    run = subprocess.run(cmd, cwd=ROOT, env=env, capture_output=True, text=True, timeout=120)
    assert run.returncode == 0, run.stderr
    out = json.loads(run.stdout, parse_constant=lambda c: pytest.fail(f"nonstrict {c}"))
    assert out["verdict"] == "mean_sufficient"
    (records / "61" / "meta.json").unlink()
    run = subprocess.run(cmd, cwd=ROOT, env=env, capture_output=True, text=True, timeout=120)
    assert run.returncode == 1 and json.loads(run.stdout)["verdict"] == "invalid"
    run = subprocess.run(cmd[:-1], cwd=ROOT, env=env, capture_output=True, text=True, timeout=120)
    assert run.returncode == 2 and json.loads(run.stdout)["verdict"] == "invalid"
