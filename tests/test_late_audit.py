"""Offline checks for late.audit. No simulation, engine, Modal or study run.

Each synthetic record folder starts from a byte copy of the published archived
initial state for its seed (read only, never evolved). Endpoints and series are
synthetic, derived arithmetically from that start. Tests that need a start the
archive does not contain use an explicit isolated pins file instead. Row flags
and thresholds are also checked on in-memory series, independently of any
four-of-five count.
"""

from fractions import Fraction
import hashlib
import itertools
import json
import os
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

import numpy as np
import pytest

from late import audit as la


ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = ROOT / "density" / "results" / "modal-61-65" / "records"
PINS = ROOT / "late" / "starts.json"
ARMS = ("live", "fixed", "late")
SEEDS = range(61, 66)
TOP = ["errors", "results", "live_count", "fixed_count", "late_count", "paired",
       "rescues", "regressions", "lawns", "verdict"]
ROW = ["seed", "max_drift", "live_mean", "fixed_mean", "late_mean", "late_minus_fixed",
       "live_minus_late", "paired", "rescue", "regression", "lawn"]
COUNTS = TOP[2:9]
# Default closing shares: every arm dominates in every world.
CLOSE = {"live": 1.0, "fixed": 1.0, "late": 1.0}
F_CELLS = 128 * 128
NINE = 0.9  # binary64 0.9 lies slightly above 9/10
BELOW = float(np.nextafter(NINE, 0.0))  # the next binary64 down lies below 9/10


def _digest(arrays):
    h = hashlib.sha256()
    for k in ("A", "G", "F"):
        h.update(np.asarray(arrays[k], dtype="<f8").tobytes(order="C"))
    return h.hexdigest()


def _file_sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _measure(s):
    mass = s["A"].sum(axis=0)
    body = float(mass.sum())
    anc = np.clip((1 + s["G"][-1]) / 2, 0, 1)
    mixed = (anc > .1) & (anc < .9)
    F = s["F"]
    return dict(body=body, food=float(F.sum()), share=float((mass * anc).sum() / body),
                hybrid=float(mass[mixed].sum() / body),
                cover=float(np.mean(mass >= .05)), food_cv=float(F.std() / F.mean()))


HALF_PLANE = np.zeros((128, 128))
HALF_PLANE[:64] = 2.0 / F_CELLS  # sums to one; keeps endpoint food_cv well above 0.05


def _end_state(initial, i, share):
    """Synthetic endpoint. The archived food is uniform, so moved mass lands on half
    the grid; a uniform deposit would make every endpoint a food_cv lawn sample."""
    A = initial["A"] * (0.9 - 0.05 * i)
    G = initial["G"].copy()
    G[-1] = 2 * share - 1
    moved = initial["A"].sum() - A.sum()
    return dict(A=A, G=G, F=initial["F"] + moved * HALF_PLANE)


def _load(path):
    with np.load(path, allow_pickle=False) as z:
        return {k: z[k].copy() for k in z.files}


def _write_world(folder, seed, initial=None):
    """Write one synthetic record. Default start is a byte copy of the archived file."""
    folder.mkdir(parents=True)
    if initial is None:
        shutil.copyfile(ARCHIVE / str(seed) / "initial.npz", folder / "initial.npz")
        initial = _load(folder / "initial.npz")
    else:
        np.savez(folder / "initial.npz", **initial)
    states = {"initial": initial}
    for i, arm in enumerate(ARMS):
        states[arm] = _end_state(initial, i, CLOSE[arm])
    sha = {"initial": _digest(initial)}
    for arm in ARMS:
        np.savez(folder / f"{arm}.npz", **states[arm])
        sha[arm] = _digest(states[arm])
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
                steps=300000, arms=list(ARMS), gains=[10, 10, 10],
                thresholds=[0.3, 0.3, 0.3], sha256=sha, start_sha256=[sha["initial"]] * 3,
                max_drift=drift)
    (folder / "meta.json").write_text(json.dumps(meta))


@pytest.fixture(scope="module")
def pristine(tmp_path_factory):
    root = tmp_path_factory.mktemp("pristine") / "records"
    for seed in SEEDS:
        _write_world(root / str(seed), seed)
    return root


@pytest.fixture
def records(pristine, tmp_path):
    out = tmp_path / "records"
    shutil.copytree(pristine, out)
    return out


def edit_series(root, seed, fn):
    path = root / str(seed) / "series.npz"
    data = _load(path)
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
    initial = _load(folder / "initial.npz")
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


def counts(result):
    return tuple(result[k] for k in COUNTS)


def _series(live, fixed, late):
    """In-memory series for score(): constant closing shares, no lawn samples."""
    share = np.zeros((3, 301))
    for i, v in enumerate((live, fixed, late)):
        share[i, 271:301] = v
    return dict(share=share, cover=np.full((3, 301), .5), food_cv=np.full((3, 301), .5))


# Archive pins: read and hash only.

def test_module_pins_are_the_published_archive_starts():
    pins = json.loads(PINS.read_text())
    assert list(pins) == [str(s) for s in SEEDS]
    for seed in SEEDS:
        path = ARCHIVE / str(seed) / "initial.npz"
        assert _file_sha(path) == pins[str(seed)]["file"]
        assert _digest(_load(path)) == pins[str(seed)]["state"]
    assert la.read_pins() == {s: pins[str(s)]["state"] for s in SEEDS}
    assert la.PINS_PATH == PINS


def test_constants_match_protocol():
    assert la.ARMS == ARMS and list(la.SEEDS) == list(SEEDS)
    assert la.GAINS == [10, 10, 10] and la.THRESHOLDS == [0.3, 0.3, 0.3]
    assert la.STEMS == ("initial", "live", "fixed", "late")
    assert la.FILES == {"series.npz", "meta.json", "initial.npz", "live.npz",
                        "fixed.npz", "late.npz"}
    assert la.DOMINANCE == Fraction(9, 10) and la.CLOSE == slice(271, 301)


# Row flags and thresholds on in-memory series, independent of any count.

@pytest.mark.parametrize("L,F,T", list(itertools.product((False, True), repeat=3)))
def test_row_flags_truth_table(L, F, T):
    value = {True: 1.0, False: 0.2}
    scored = la.score(61, _series(value[L], value[F], value[T]), 0.0)
    assert scored.dominant == (L, F, T)
    row = scored.row
    assert list(row) == ROW
    assert row["paired"] is (L and T)
    assert row["rescue"] is (L and T and not F)
    assert row["regression"] is (L and F and not T)
    assert not (row["rescue"] and row["regression"])


@pytest.mark.parametrize("arm", ARMS)
def test_dominance_threshold_per_arm(arm):
    i = ARMS.index(arm)
    assert Fraction(NINE) > Fraction(9, 10) > Fraction(BELOW)
    shares = [1.0, 1.0, 1.0]
    shares[i] = NINE
    at = la.score(62, _series(*shares), 0.0)
    assert at.dominant == (True, True, True)
    at = at.row
    shares[i] = BELOW
    below = la.score(62, _series(*shares), 0.0)
    assert below.dominant == tuple(j != i for j in range(3))
    below = below.row
    flags = lambda r: (r["paired"], r["rescue"], r["regression"])  # noqa: E731
    expected = {"live": ((True, False, False), (False, False, False)),
                "fixed": ((True, False, False), (True, True, False)),
                "late": ((True, False, False), (False, False, True))}[arm]
    assert (flags(at), flags(below)) == expected
    assert below[f"{arm}_mean"] == BELOW


def test_half_is_not_a_decision_threshold():
    """Wins above 1/2 are diagnostic only; a clear late win short of 9/10 is not dominance."""
    row = la.score(63, _series(1.0, 0.1, 0.85), 0.0).row
    assert (row["paired"], row["rescue"], row["regression"]) == (False, False, False)
    row = la.score(63, _series(1.0, 0.5, 1.0), 0.0).row
    assert row["rescue"] is True  # a fixed tie is simply not dominance


def test_dominance_uses_exact_mean_not_reported_float():
    series = _series(1.0, 1.0, NINE)
    series["share"][2, 271:278] = BELOW
    exact = sum(Fraction(float(x)) for x in series["share"][2, 271:301]) / 30
    assert exact < Fraction(9, 10) and float(exact) >= NINE  # rounding would hide the miss
    scored = la.score(65, series, 0.0)
    assert scored.row["late_mean"] == float(exact)
    assert scored.dominant == (True, True, False) and scored.row["regression"] is True


def test_differences_are_exact_before_rounding():
    third = 1 / 3
    row = la.score(64, _series(1.0, third, NINE), 0.0).row
    assert row["late_minus_fixed"] == float(Fraction(NINE) - Fraction(third))
    assert row["live_minus_late"] == float(1 - Fraction(NINE))
    assert row["late_mean"] == NINE and row["fixed_mean"] == third


@pytest.mark.parametrize("L,F,T,verdict", [
    (3, 5, 5, "baseline_missing"),
    (0, 0, 0, "baseline_missing"),
    (4, 4, 4, "both_constants"),
    (5, 5, 5, "both_constants"),
    (4, 3, 4, "late_sufficient"),
    (5, 0, 5, "late_sufficient"),
    (4, 4, 3, "initial_only"),
    (5, 5, 0, "initial_only"),
    (5, 3, 3, "live_only"),
    (4, 0, 0, "live_only"),
])
def test_verdict_ladder_thresholds(L, F, T, verdict):
    """Labels use counts over all five worlds, not paired outcomes."""
    rows = []
    for k in range(5):
        rows.append(la.score(61 + k, _series(1.0 if k < L else 0.2, 1.0 if k >= 5 - F else 0.2,
                                             1.0 if k >= 5 - T else 0.2), 0.0))
    result = la.report(rows, [])
    assert result["verdict"] == verdict
    assert (result["live_count"], result["fixed_count"], result["late_count"]) == (L, F, T)
    assert la.report(rows, ["x"])["verdict"] == "invalid"
    assert la.report(rows[:4], [])["verdict"] == "invalid"


# Scoring on the archived starts.

def test_all_dominant_rows_and_keys(records):
    result = la.audit(records)
    assert result["errors"] == []
    assert list(result) == TOP
    assert counts(result) == (5, 5, 5, 5, 0, 0, 0)
    assert result["verdict"] == "both_constants"
    assert [r["seed"] for r in result["results"]] == list(SEEDS)
    row = result["results"][0]
    assert list(row) == ROW
    assert (row["live_mean"], row["fixed_mean"], row["late_mean"]) == (1.0, 1.0, 1.0)
    assert (row["late_minus_fixed"], row["live_minus_late"]) == (0.0, 0.0)
    assert (row["paired"], row["rescue"], row["regression"]) == (True, False, False)
    assert row["lawn"] == [False, False, False]
    assert 0 <= row["max_drift"] <= 1e-12
    with np.load(records / "61" / "series.npz") as z:
        assert np.all(z["food_cv"][:, 300] > 0.05) and np.all(z["food_cv"][:, 0] < 1e-12)


def test_one_rescue_and_one_regression_on_records(records):
    set_close(records, 62, "fixed", 0.2)
    set_close(records, 64, "late", 0.2)
    result = la.audit(records)
    assert result["errors"] == []
    assert counts(result) == (5, 4, 4, 4, 1, 1, 0)
    assert result["verdict"] == "both_constants"  # a label does not imply pairing
    assert row_of(result, 62)["rescue"] and not row_of(result, 62)["regression"]
    assert row_of(result, 64)["regression"] and not row_of(result, 64)["paired"]
    assert row_of(result, 62)["late_minus_fixed"] == 0.8
    assert row_of(result, 64)["live_minus_late"] == 0.8


def test_rescue_and_regression_need_live(records):
    set_close(records, 61, "live", 0.2)
    set_close(records, 61, "fixed", 0.2)  # T only: not a rescue
    set_close(records, 63, "live", 0.2)
    set_close(records, 63, "late", 0.2)  # F only: not a regression
    result = la.audit(records)
    assert result["errors"] == []
    for seed in (61, 63):
        row = row_of(result, seed)
        assert (row["paired"], row["rescue"], row["regression"]) == (False, False, False)
    assert counts(result)[:6] == (3, 4, 4, 3, 0, 0)
    assert result["verdict"] == "baseline_missing"


def test_intersection_on_different_worlds(records):
    set_close(records, 65, "live", 0.2)
    set_close(records, 61, "late", 0.2)
    set_close(records, 62, "fixed", 0.2)
    set_close(records, 63, "fixed", 0.2)
    result = la.audit(records)
    assert result["errors"] == []
    assert counts(result)[:6] == (4, 3, 4, 3, 2, 1)
    assert [r["seed"] for r in result["results"] if r["paired"]] == [62, 63, 64]
    assert [r["seed"] for r in result["results"] if r["rescue"]] == [62, 63]
    assert [r["seed"] for r in result["results"] if r["regression"]] == [61]
    assert result["verdict"] == "late_sufficient"


@pytest.mark.parametrize("edits,verdict", [
    ({"fixed": (61, 62)}, "late_sufficient"),
    ({"late": (61, 62)}, "initial_only"),
    ({"late": (61, 62), "fixed": (63, 64)}, "live_only"),
    ({"live": (64, 65)}, "baseline_missing"),
    ({"fixed": (65,), "late": (61,)}, "both_constants"),
])
def test_verdicts_on_records(records, edits, verdict):
    for arm, seeds in edits.items():
        for seed in seeds:
            set_close(records, seed, arm, 0.2)
    result = la.audit(records)
    assert result["errors"] == [] and result["verdict"] == verdict


def test_threshold_boundaries_on_records(records):
    for seed in SEEDS:
        for arm in ARMS:
            set_close(records, seed, arm, NINE)
    result = la.audit(records)
    assert result["errors"] == []
    assert counts(result)[:4] == (5, 5, 5, 5) and result["verdict"] == "both_constants"
    for seed in (61, 62):
        set_close(records, seed, "late", BELOW)
    result = la.audit(records)
    assert counts(result) == (5, 5, 3, 3, 0, 2, 0)
    assert result["verdict"] == "initial_only"
    set_close(records, 63, "live", BELOW)
    result = la.audit(records)
    assert result["live_count"] == 4 and result["verdict"] == "initial_only"
    set_close(records, 64, "live", BELOW)
    assert la.audit(records)["verdict"] == "baseline_missing"


def test_exact_mean_not_float_mean(records):
    # A naive float sum over 30 gives exactly 0.9 here while the exact mean lies below 9/10.
    tail = [BELOW] * 7 + [NINE] * 23
    assert sum(tail) / 30 == 0.9
    assert sum(Fraction(x) for x in tail) / 30 < Fraction(9, 10)
    for seed in SEEDS:
        set_close(records, seed, "late", NINE)
        edit_series(records, seed, lambda d: d["share"].__setitem__((2, slice(271, 278)), BELOW))
    result = la.audit(records)
    assert result["errors"] == []
    assert counts(result)[:4] == (5, 5, 0, 0)
    assert result["regressions"] == 5 and result["verdict"] == "initial_only"
    edit_series(records, 61, lambda d: d["share"].__setitem__((2, 271), NINE))
    with np.load(records / "61" / "series.npz") as z:
        exact = sum(Fraction(float(x)) for x in z["share"][2, 271:301]) / 30
    assert exact == Fraction(9, 10)
    result = la.audit(records)
    assert row_of(result, 61)["paired"] and result["late_count"] == 1


def test_closing_window_excludes_sample_270(records):
    edit_series(records, 62, lambda d: d["share"].__setitem__((2, 270), 0.0))
    assert row_of(la.audit(records), 62)["late_mean"] == 1.0
    edit_series(records, 62, lambda d: d["share"].__setitem__((2, 271), 0.0))
    assert row_of(la.audit(records), 62)["late_mean"] == float(Fraction(29, 30))


@pytest.mark.parametrize("n_cover,n_cv,lawn", [(24, 0, True), (23, 0, False),
                                               (0, 24, True), (12, 12, True), (12, 11, False)])
def test_lawn_flags_are_secondary(records, n_cover, n_cv, lawn):
    def fn(d):
        d["cover"][2, 271:271 + n_cover] = .95
        d["food_cv"][2, 271 + n_cover:271 + n_cover + n_cv] = .05
    edit_series(records, 65, fn)
    result = la.audit(records)
    assert row_of(result, 65)["lawn"] == [False, False, lawn]
    assert result["lawns"] == int(lawn)
    assert result["verdict"] == "both_constants"  # never a veto


def test_lawn_counts_worlds_not_runs(records):
    edit_series(records, 62, lambda d: d["cover"].__setitem__((slice(None), slice(271, 300)), .99))
    result = la.audit(records)
    assert row_of(result, 62)["lawn"] == [True, True, True]
    assert result["lawns"] == 1 and result["verdict"] == "both_constants"


# Endpoint and integrity checks.

def test_endpoint_tolerance_absolute(records):
    def fn(d):
        assert d["body"][2, 300] > 500
        d["body"][2, 300] += 5e-12
    edit_series(records, 61, fn)
    result = la.audit(records)
    assert any(e.startswith("61") and "late body disagrees" in e for e in result["errors"])
    assert result["verdict"] == "invalid"
    assert all(result[k] is None for k in COUNTS)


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
    path = root / "64" / "late.npz"
    with zipfile.ZipFile(path, "a") as z:
        with z.open("F.npy") as src:
            data = src.read()
        import warnings
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            z.writestr("F.npy", data)


def _truncate_npz(root):
    path = root / "63" / "late.npz"
    data = path.read_bytes()
    path.write_bytes(data[: len(data) // 2])
    with pytest.raises(zipfile.BadZipFile):
        zipfile.ZipFile(path)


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


def _swap_starts(root):
    """Give 63 the archived start of 64, internally consistent, so only the pin catches it."""
    shutil.rmtree(root / "63")
    _write_world(root / "63", 63, _load(ARCHIVE / "64" / "initial.npz"))
    shutil.rmtree(root / "64")
    _write_world(root / "64", 64, _load(ARCHIVE / "63" / "initial.npz"))


def _perturbed_start(root):
    """Replace 65's start by the archived one plus one ulp in a single food cell."""
    shutil.rmtree(root / "65")
    initial = _load(ARCHIVE / "65" / "initial.npz")
    initial["F"][7, 7] = np.nextafter(initial["F"][7, 7], 1.0)
    _write_world(root / "65", 65, initial)


@pytest.mark.parametrize("mutate,needle", [
    (lambda r: (r / "65").rename(r / "66"), "unexpected records"),
    (lambda r: (r / "61" / "late.npz").unlink(), "missing or unexpected"),
    (lambda r: (r / "61" / "late.npz").rename(r / "61" / "blind.npz"), "missing or unexpected"),
    (lambda r: (r / "61" / "check.json").write_text("{}"), "missing or unexpected"),
    (lambda r: edit_series(r, 64, lambda d: d["food"].__setitem__((2, 150), -1.0)), "negative food"),
    (lambda r: edit_series(r, 64, lambda d: d["food"].__setitem__((2, 150), d["food"][2, 150] * 1.001)), "drift"),
    (lambda r: edit_series(r, 64, lambda d: d["body"].__setitem__((1, 40), 0.0)), "nonpositive body"),
    (lambda r: edit_series(r, 64, lambda d: d["cover"].__setitem__((0, 10), np.nan)), "nonfinite"),
    (lambda r: edit_series(r, 64, lambda d: d["share"].__setitem__((2, 280), np.inf)), "nonfinite"),
    (lambda r: edit_series(r, 64, lambda d: d["share"].__setitem__((2, 280), 1.5)), "invalid share"),
    (lambda r: edit_series(r, 64, lambda d: d["t"].__setitem__(5, 5001)), "sample times"),
    (lambda r: edit_series(r, 64, lambda d: d.__setitem__("t", d["t"].astype(np.int32))), "dtype"),
    (lambda r: edit_series(r, 64, lambda d: d.__setitem__("share", d["share"][:, :300])), "shape"),
    (lambda r: edit_series(r, 64, lambda d: d.__setitem__("extra", d["t"])), "unexpected or missing arrays"),
    (lambda r: edit_series(r, 64, lambda d: d.__setitem__("food_cv", np.vstack([d["food_cv"], d["food_cv"][:1]]))), "shape"),
    (lambda r: edit_series(r, 63, lambda d: d["share"].__setitem__((2, 0), 0.3)), "differs at initial"),
    (lambda r: edit_meta(r, 63, lambda m: m.__setitem__("arms", ["live", "late", "fixed"])), "wrong arms"),
    (lambda r: edit_meta(r, 63, lambda m: m.__setitem__("arms", ["blind", "live", "fixed"])), "wrong arms"),
    (lambda r: edit_meta(r, 63, lambda m: m.__setitem__("gains", [0, 10, 10])), "wrong gains"),
    (lambda r: edit_meta(r, 63, lambda m: m.__setitem__("gains", [10, 10, True])), "wrong gains"),
    (lambda r: edit_meta(r, 63, lambda m: m.__setitem__("thresholds", [0.3, 0.3, 0])), "wrong thresholds"),
    (lambda r: edit_meta(r, 63, lambda m: m.__setitem__("steps", 300001)), "wrong steps"),
    (lambda r: edit_meta(r, 63, lambda m: m.__setitem__("seed", 64)), "wrong seed"),
    (lambda r: edit_meta(r, 63, lambda m: m.__setitem__("genome_sha256", "0" * 64)), "wrong genome_sha256"),
    (lambda r: edit_meta(r, 63, lambda m: m.__setitem__("start_sha256", m["start_sha256"][:2])), "start_sha256"),
    (lambda r: edit_meta(r, 63, lambda m: m["start_sha256"].__setitem__(2, "0" * 64)), "start_sha256"),
    (lambda r: edit_meta(r, 63, lambda m: m.__setitem__(
        "sha256", {k: m["sha256"][k] for k in ("initial", "live", "late", "fixed")})), "sha256 order"),
    (lambda r: edit_meta(r, 63, lambda m: m["sha256"].__setitem__("late", "0" * 64)), "sha256 mismatch"),
    (_dup_key_meta, "duplicate field"),
    (_dup_member_npz, "unexpected or missing arrays"),
    (_truncate_npz, "late.npz"),
    (lambda r: _copy_arm(r, 62, "fixed", "late"), "duplicate state"),
    (_duplicate_world, "duplicate"),
    (_swap_starts, "archived start"),
    (_perturbed_start, "archived start"),
])
def test_invalid_records(records, mutate, needle):
    mutate(records)
    result = la.audit(records)
    assert result["verdict"] == "invalid"
    assert any(needle in e for e in result["errors"]), result["errors"]
    assert all(result[k] is None for k in COUNTS)


def test_endpoint_state_negative_density(records):
    path = records / "65" / "fixed.npz"
    s = _load(path)
    s["F"][0, 0] = -1e-3
    np.savez(path, **s)
    edit_meta(records, 65, lambda m: m["sha256"].__setitem__("fixed", _digest(s)))
    errors = la.audit(records)["errors"]
    assert any(e.startswith("65") and "negative density" in e for e in errors), errors


def test_resaved_archived_start_is_accepted(records):
    """The pin is on the state digest; a byte-different container of the same arrays passes."""
    path = records / "64" / "initial.npz"
    before = _file_sha(path)
    np.savez_compressed(path, **_load(path))
    assert _file_sha(path) != before
    result = la.audit(records)
    assert result["errors"] == [] and result["verdict"] == "both_constants"


# Pins file handling, using isolated pins only.

def _isolated_pins(tmp_path, pins):
    path = tmp_path / "pins" / "starts.json"
    path.parent.mkdir(exist_ok=True)
    path.write_text(pins if isinstance(pins, str) else json.dumps(pins))
    return path


def _module_pins():
    return json.loads(PINS.read_text())


def test_isolated_pins_accept_isolated_starts(tmp_path):
    """Positive path off the archive: random starts are valid only against their own pins."""
    root = tmp_path / "records"
    pins = {}
    for k, seed in enumerate(SEEDS):
        rng = np.random.default_rng(4000 + k)
        initial = dict(A=rng.uniform(0, .03, (3, 128, 128)), G=rng.uniform(-1, 1, (9, 128, 128)),
                       F=rng.uniform(.01, .2, (128, 128)))
        _write_world(root / str(seed), seed, initial)
        pins[str(seed)] = {"file": _file_sha(root / str(seed) / "initial.npz"),
                           "state": _digest(initial)}
    assert la.audit(root, starts=_isolated_pins(tmp_path, pins))["verdict"] == "both_constants"
    result = la.audit(root)  # the module pins reject every synthetic start
    assert result["verdict"] == "invalid"
    assert sum("archived start" in e for e in result["errors"]) == 5


@pytest.mark.parametrize("edit", [
    lambda p: p.pop("65"),
    lambda p: p.__setitem__("66", p["65"]),
    lambda p: p["62"].__setitem__("state", p["62"]["state"].upper()),
    lambda p: p["62"].__setitem__("state", p["62"]["state"][:63]),
    lambda p: p["62"].pop("file"),
    lambda p: p["62"].__setitem__("extra", "x"),
    lambda p: p.__setitem__("63", p["64"]),
    lambda p: p.__setitem__("61", [p["61"]["file"], p["61"]["state"]]),
])
def test_malformed_pins_invalidate_everything(records, tmp_path, edit):
    pins = _module_pins()
    edit(pins)
    result = la.audit(records, starts=_isolated_pins(tmp_path, pins))
    assert result["verdict"] == "invalid" and result["results"] == []
    assert any("starts" in e for e in result["errors"]), result["errors"]


def test_pins_duplicate_key_and_missing_file(records, tmp_path):
    text = PINS.read_text().rstrip()
    assert text.endswith("}")
    dup = text[:-1] + ', "61": ' + json.dumps(_module_pins()["61"]) + "}"
    result = la.audit(records, starts=_isolated_pins(tmp_path, dup))
    assert result["verdict"] == "invalid" and any("duplicate field" in e for e in result["errors"])
    result = la.audit(records, starts=tmp_path / "absent.json")
    assert result["verdict"] == "invalid" and any("starts" in e for e in result["errors"])


def test_pin_for_one_seed_rejects_that_world_only(records, tmp_path):
    pins = _module_pins()
    pins["62"]["state"] = "0" * 64
    result = la.audit(records, starts=_isolated_pins(tmp_path, pins))
    assert result["verdict"] == "invalid"
    assert [r["seed"] for r in result["results"]] == [61, 63, 64, 65]
    assert len(result["errors"]) == 1 and result["errors"][0].startswith("62: ")


# CLI.

def _cli(args):
    env = {k: v for k, v in os.environ.items() if k != "PYTHONPATH"}
    cmd = [sys.executable, "-B", "-m", "late.audit", *map(str, args)]
    run = subprocess.run(cmd, cwd=ROOT, env=env, capture_output=True, text=True, timeout=120)
    out = json.loads(run.stdout, parse_constant=lambda c: pytest.fail(f"nonstrict {c}"))
    return run.returncode, out


def test_cli(records):
    code, out = _cli([records])
    assert code == 0 and out["verdict"] == "both_constants" and list(out) == TOP
    code, out = _cli([])
    assert code == 2 and out["verdict"] == "invalid"
    code, out = _cli([records, "--starts", PINS])
    assert code == 2 and out["verdict"] == "invalid"
    code, out = _cli([records.parent / "absent"])
    assert code == 1 and out["verdict"] == "invalid"
    (records / "61" / "meta.json").unlink()
    code, out = _cli([records])
    assert code == 1 and out["verdict"] == "invalid"


def test_cli_rejects_bad_zip_and_bad_bytes(records):
    _truncate_npz(records)
    (records / "64" / "meta.json").write_bytes(b"\xff\xfe{}")
    code, out = _cli([records])
    assert code == 1 and out["verdict"] == "invalid"
    assert any(e.startswith("63: late.npz") for e in out["errors"]), out["errors"]
    assert any(e.startswith("64: ") for e in out["errors"]), out["errors"]
    assert [r["seed"] for r in out["results"]] == [61, 62, 65]
    assert all(out[k] is None for k in COUNTS)


def test_standalone_imports():
    source = (ROOT / "late" / "audit.py").read_text()
    for name in ("engine", "fixed", "locality", "density", "reversal", "pulse", "jax", "modal"):
        assert f"import {name}" not in source and f"from {name}" not in source
