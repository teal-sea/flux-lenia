"""Offline checks for fixed.audit. No simulation, engine, Modal or study run.

Each synthetic record folder starts from a byte copy of the published archived
initial state for its seed (read only, never evolved). Endpoints and series are
synthetic, derived arithmetically from that start. Tests that need a start the
archive does not contain use an explicit isolated pins file instead.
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

from fixed import audit as fa


ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = ROOT / "density" / "results" / "modal-61-65" / "records"
PINS = ROOT / "fixed" / "starts.json"
ARMS = ("blind", "live", "fixed")
SEEDS = range(61, 66)
# Default closing shares: blind loses, live and fixed dominate, so every world is retained.
CLOSE = {"blind": 0.0, "live": 1.0, "fixed": 1.0}
F_CELLS = 128 * 128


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
    series = {f: np.empty((3, 301)) for f in fa.SERIES_FIELDS}
    for f in fa.SERIES_FIELDS:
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
    meta = dict(seed=seed, species="SPECIES_001_OSCILLIS", genome_sha256=fa.GENOME,
                steps=300000, arms=list(ARMS), gains=[0, 10, 10],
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


# Archive pins: read and hash only.

def test_module_pins_are_the_published_archive_starts():
    pins = json.loads(PINS.read_text())
    assert list(pins) == [str(s) for s in SEEDS]
    for seed in SEEDS:
        path = ARCHIVE / str(seed) / "initial.npz"
        assert _file_sha(path) == pins[str(seed)]["file"]
        assert _digest(_load(path)) == pins[str(seed)]["state"]
    assert fa.read_pins() == {s: pins[str(s)]["state"] for s in SEEDS}
    assert fa.PINS_PATH == PINS


def test_constants_match_protocol():
    assert fa.ARMS == ARMS and list(fa.SEEDS) == list(SEEDS)
    assert fa.GAINS == [0, 10, 10] and fa.THRESHOLDS == [0.3, 0.3, 0.3]
    assert fa.STEMS == ("initial", "blind", "live", "fixed")
    assert fa.FILES == {"series.npz", "meta.json", "initial.npz", "blind.npz",
                        "live.npz", "fixed.npz"}


# Scoring on the archived starts.

def test_all_retained_rows_and_keys(records):
    result = fa.audit(records)
    assert result["errors"] == []
    assert result["verdict"] == "fixed_sufficient"
    assert (result["controls"], result["retained"], result["lost"], result["lawns"]) == (5, 5, 0, 0)
    assert list(result) == ["errors", "results", "controls", "retained", "lost", "lawns", "verdict"]
    assert [r["seed"] for r in result["results"]] == list(SEEDS)
    row = result["results"][0]
    assert list(row) == ["seed", "max_drift", "blind_mean", "live_mean", "fixed_mean",
                         "live_minus_fixed", "fixed_minus_blind", "controls_reproduced",
                         "retained_dominance", "lost_a_win", "lawn"]
    assert (row["blind_mean"], row["live_mean"], row["fixed_mean"]) == (0.0, 1.0, 1.0)
    assert (row["live_minus_fixed"], row["fixed_minus_blind"]) == (0.0, 1.0)
    assert row["lawn"] == [False, False, False]
    assert 0 <= row["max_drift"] <= 1e-12
    with np.load(records / "61" / "series.npz") as z:
        assert np.all(z["food_cv"][:, 300] > 0.05) and np.all(z["food_cv"][:, 0] < 1e-12)


def test_updates_matter_and_paired_differences(records):
    for seed in SEEDS:
        set_close(records, seed, "fixed", 0.25)
    result = fa.audit(records)
    assert result["errors"] == []
    assert (result["controls"], result["retained"], result["lost"]) == (5, 0, 5)
    assert result["verdict"] == "updates_matter"
    row = row_of(result, 63)
    assert (row["live_minus_fixed"], row["fixed_minus_blind"]) == (0.75, 0.25)


def test_intermediate_fixed_is_neither_retained_nor_lost(records):
    for seed in SEEDS:
        set_close(records, seed, "fixed", 0.7)
    result = fa.audit(records)
    assert (result["retained"], result["lost"]) == (0, 0)
    assert result["verdict"] == "mixed"


def test_baseline_missing_precedes_everything(records):
    set_close(records, 61, "live", 0.8)  # A wins but does not dominate
    set_close(records, 62, "blind", 0.5)  # blind tie is not a B win
    result = fa.audit(records)
    assert result["controls"] == 3 and result["retained"] == 3
    assert result["verdict"] == "baseline_missing"


def test_disjoint_unpaired_outcomes_do_not_count(records):
    set_close(records, 65, "blind", 0.6)
    set_close(records, 61, "fixed", 0.2)
    result = fa.audit(records)
    assert result["controls"] == 4
    assert (result["retained"], result["lost"]) == (3, 1)
    assert not row_of(result, 65)["retained_dominance"]
    assert result["verdict"] == "mixed"
    set_close(records, 65, "fixed", 0.2)  # a loss without eligibility does not count
    result = fa.audit(records)
    assert (result["retained"], result["lost"]) == (3, 1)
    assert not row_of(result, 65)["lost_a_win"]


def test_four_of_five_is_enough(records):
    set_close(records, 65, "fixed", 0.2)
    result = fa.audit(records)
    assert (result["controls"], result["retained"], result["lost"]) == (5, 4, 1)
    assert result["verdict"] == "fixed_sufficient"
    for seed in (61, 62, 63):
        set_close(records, seed, "fixed", 0.2)
    result = fa.audit(records)
    assert (result["retained"], result["lost"]) == (1, 4)
    assert result["verdict"] == "updates_matter"


def test_threshold_boundaries_are_rational_and_one_step_changes_them(records):
    nine = 0.9  # binary64 0.9 is slightly above 9/10
    assert Fraction(nine) > Fraction(9, 10)
    below = np.nextafter(nine, 0.0)
    assert Fraction(float(below)) < Fraction(9, 10)
    for seed in SEEDS:
        set_close(records, seed, "live", nine)
        set_close(records, seed, "fixed", nine)
    result = fa.audit(records)
    assert result["errors"] == []
    assert (result["controls"], result["retained"]) == (5, 5)
    for seed in (61, 62):
        set_close(records, seed, "fixed", float(below))
    result = fa.audit(records)
    assert (result["retained"], result["lost"]) == (3, 0)
    assert result["verdict"] == "mixed"
    set_close(records, 63, "live", float(below))
    result = fa.audit(records)
    assert result["controls"] == 4 and result["verdict"] == "mixed"
    set_close(records, 64, "live", float(below))
    assert fa.audit(records)["verdict"] == "baseline_missing"


def test_half_boundaries(records):
    for seed in SEEDS:
        set_close(records, seed, "blind", 0.5)
    result = fa.audit(records)
    assert result["controls"] == 0 and result["verdict"] == "baseline_missing"
    for seed in SEEDS:
        set_close(records, seed, "blind", float(np.nextafter(0.5, 0.0)))
        set_close(records, seed, "fixed", 0.5)  # a tie is not a loss
    result = fa.audit(records)
    assert (result["controls"], result["retained"], result["lost"]) == (5, 0, 0)
    for seed in SEEDS:
        set_close(records, seed, "fixed", float(np.nextafter(0.5, 0.0)))
    result = fa.audit(records)
    assert result["lost"] == 5 and result["verdict"] == "updates_matter"


def test_exact_mean_not_float_mean(records):
    # A naive float sum over 30 gives exactly 0.9 here while the exact mean lies below 9/10.
    nine = 0.9
    below = float(np.nextafter(nine, 0.0))
    tail = [below] * 7 + [nine] * 23
    assert sum(tail) / 30 == 0.9
    assert sum(Fraction(x) for x in tail) / 30 < Fraction(9, 10)
    for seed in SEEDS:
        set_close(records, seed, "fixed", nine)
        edit_series(records, seed, lambda d: d["share"].__setitem__((2, slice(271, 278)), below))
    result = fa.audit(records)
    assert result["errors"] == []
    assert (result["controls"], result["retained"], result["lost"]) == (5, 0, 0)
    assert result["verdict"] == "mixed"
    edit_series(records, 61, lambda d: d["share"].__setitem__((2, 271), nine))
    with np.load(records / "61" / "series.npz") as z:
        exact = sum(Fraction(float(x)) for x in z["share"][2, 271:301]) / 30
    assert exact == Fraction(9, 10)
    result = fa.audit(records)
    assert row_of(result, 61)["retained_dominance"] and result["retained"] == 1


def test_closing_window_excludes_sample_270(records):
    edit_series(records, 62, lambda d: d["share"].__setitem__((2, 270), 0.0))
    assert row_of(fa.audit(records), 62)["fixed_mean"] == 1.0
    edit_series(records, 62, lambda d: d["share"].__setitem__((2, 271), 0.0))
    assert row_of(fa.audit(records), 62)["fixed_mean"] == float(Fraction(29, 30))


@pytest.mark.parametrize("n_cover,n_cv,lawn", [(24, 0, True), (23, 0, False),
                                               (0, 24, True), (12, 12, True), (12, 11, False)])
def test_lawn_flags_are_secondary(records, n_cover, n_cv, lawn):
    def fn(d):
        d["cover"][0, 271:271 + n_cover] = .95
        d["food_cv"][0, 271 + n_cover:271 + n_cover + n_cv] = .05
    edit_series(records, 65, fn)
    result = fa.audit(records)
    assert row_of(result, 65)["lawn"] == [lawn, False, False]
    assert result["lawns"] == int(lawn)
    assert result["verdict"] == "fixed_sufficient"  # never a veto


def test_lawn_counts_worlds_not_runs(records):
    edit_series(records, 62, lambda d: d["cover"].__setitem__((slice(None), slice(271, 300)), .99))
    result = fa.audit(records)
    assert row_of(result, 62)["lawn"] == [True, True, True]
    assert result["lawns"] == 1 and result["verdict"] == "fixed_sufficient"


# Endpoint and integrity checks.

def test_endpoint_tolerance_absolute(records):
    def fn(d):
        assert d["body"][2, 300] > 500
        d["body"][2, 300] += 5e-12
    edit_series(records, 61, fn)
    result = fa.audit(records)
    assert any("body disagrees" in e for e in result["errors"])
    assert result["verdict"] == "invalid"
    assert result["controls"] is None


def test_meta_max_drift_must_match_series(records):
    edit_meta(records, 62, lambda m: m.__setitem__("max_drift", 5e-13))
    result = fa.audit(records)
    assert result["verdict"] == "invalid"
    assert any(e.startswith("62") and "max_drift" in e for e in result["errors"])


def _dup_key_meta(root):
    path = root / "61" / "meta.json"
    text = path.read_text()
    path.write_text(text[:-1] + ', "seed": 61}')


def _dup_member_npz(root):
    path = root / "64" / "live.npz"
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
        for f in fa.SERIES_FIELDS:
            d[f][j, 300] = d[f][i, 300]
    edit_series(root, seed, fn)


def _duplicate_world(root):
    shutil.rmtree(root / "62")
    shutil.copytree(root / "61", root / "62")
    edit_meta(root, 62, lambda m: m.__setitem__("seed", 62))


def _swap_starts(root):
    """Give 63 the archived start of 64, internally consistent, so only the pin catches it."""
    shutil.rmtree(root / "63")
    initial = _load(ARCHIVE / "64" / "initial.npz")
    _write_world(root / "63", 63, initial)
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
    (lambda r: (r / "61" / "fixed.npz").unlink(), "missing or unexpected"),
    (lambda r: (r / "61" / "mean.npz").write_bytes(b""), "missing or unexpected"),
    (lambda r: (r / "61" / "check.json").write_text("{}"), "missing or unexpected"),
    (lambda r: edit_series(r, 64, lambda d: d["food"].__setitem__((2, 150), -1.0)), "negative food"),
    (lambda r: edit_series(r, 64, lambda d: d["food"].__setitem__((2, 150), d["food"][2, 150] * 1.001)), "drift"),
    (lambda r: edit_series(r, 64, lambda d: d["body"].__setitem__((1, 40), 0.0)), "nonpositive body"),
    (lambda r: edit_series(r, 64, lambda d: d["cover"].__setitem__((0, 10), np.nan)), "nonfinite"),
    (lambda r: edit_series(r, 64, lambda d: d["share"].__setitem__((1, 280), np.inf)), "nonfinite"),
    (lambda r: edit_series(r, 64, lambda d: d["share"].__setitem__((1, 280), 1.5)), "invalid share"),
    (lambda r: edit_series(r, 64, lambda d: d["t"].__setitem__(5, 5001)), "sample times"),
    (lambda r: edit_series(r, 64, lambda d: d.__setitem__("t", d["t"].astype(np.int32))), "dtype"),
    (lambda r: edit_series(r, 64, lambda d: d.__setitem__("share", d["share"][:, :300])), "shape"),
    (lambda r: edit_series(r, 64, lambda d: d.__setitem__("extra", d["t"])), "unexpected or missing arrays"),
    (lambda r: edit_series(r, 64, lambda d: d.__setitem__("food_cv", np.vstack([d["food_cv"], d["food_cv"][:1]]))), "shape"),
    (lambda r: edit_series(r, 63, lambda d: d["share"].__setitem__((2, 0), 0.3)), "differs at initial"),
    (lambda r: edit_meta(r, 63, lambda m: m.__setitem__("arms", ["blind", "fixed", "live"])), "wrong arms"),
    (lambda r: edit_meta(r, 63, lambda m: m.__setitem__("arms", ["blind", "local", "mean"])), "wrong arms"),
    (lambda r: edit_meta(r, 63, lambda m: m.__setitem__("gains", [0, 10, 0])), "wrong gains"),
    (lambda r: edit_meta(r, 63, lambda m: m.__setitem__("gains", [False, 10, 10])), "wrong gains"),
    (lambda r: edit_meta(r, 63, lambda m: m.__setitem__("thresholds", [0.3, 0.3, 0])), "wrong thresholds"),
    (lambda r: edit_meta(r, 63, lambda m: m.__setitem__("steps", 300001)), "wrong steps"),
    (lambda r: edit_meta(r, 63, lambda m: m.__setitem__("seed", 64)), "wrong seed"),
    (lambda r: edit_meta(r, 63, lambda m: m.__setitem__("genome_sha256", "0" * 64)), "wrong genome_sha256"),
    (lambda r: edit_meta(r, 63, lambda m: m.__setitem__("start_sha256", m["start_sha256"][:2])), "start_sha256"),
    (lambda r: edit_meta(r, 63, lambda m: m["start_sha256"].__setitem__(2, "0" * 64)), "start_sha256"),
    (lambda r: edit_meta(r, 63, lambda m: m.__setitem__(
        "sha256", {k: m["sha256"][k] for k in ("initial", "live", "blind", "fixed")})), "sha256 order"),
    (lambda r: edit_meta(r, 63, lambda m: m["sha256"].__setitem__("fixed", "0" * 64)), "sha256 mismatch"),
    (_dup_key_meta, "duplicate field"),
    (_dup_member_npz, "unexpected or missing arrays"),
    (lambda r: _copy_arm(r, 62, "live", "fixed"), "duplicate state"),
    (_duplicate_world, "duplicate"),
    (_swap_starts, "archived start"),
    (_perturbed_start, "archived start"),
])
def test_invalid_records(records, mutate, needle):
    mutate(records)
    result = fa.audit(records)
    assert result["verdict"] == "invalid"
    assert any(needle in e for e in result["errors"]), result["errors"]
    assert result["controls"] is None and result["retained"] is None
    assert result["lost"] is None and result["lawns"] is None


def test_endpoint_state_negative_density(records):
    path = records / "65" / "blind.npz"
    s = _load(path)
    s["F"][0, 0] = -1e-3
    np.savez(path, **s)
    edit_meta(records, 65, lambda m: m["sha256"].__setitem__("blind", _digest(s)))
    errors = fa.audit(records)["errors"]
    assert any(e.startswith("65") and "negative density" in e for e in errors), errors


def test_resaved_archived_start_is_accepted(records):
    """The pin is on the state digest; a byte-different container of the same arrays passes."""
    path = records / "64" / "initial.npz"
    before = _file_sha(path)
    np.savez_compressed(path, **_load(path))
    assert _file_sha(path) != before
    result = fa.audit(records)
    assert result["errors"] == [] and result["verdict"] == "fixed_sufficient"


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
        rng = np.random.default_rng(3000 + k)
        initial = dict(A=rng.uniform(0, .03, (3, 128, 128)), G=rng.uniform(-1, 1, (9, 128, 128)),
                       F=rng.uniform(.01, .2, (128, 128)))
        _write_world(root / str(seed), seed, initial)
        pins[str(seed)] = {"file": _file_sha(root / str(seed) / "initial.npz"),
                           "state": _digest(initial)}
    assert fa.audit(root, starts=_isolated_pins(tmp_path, pins))["verdict"] == "fixed_sufficient"
    result = fa.audit(root)  # the module pins reject every synthetic start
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
    result = fa.audit(records, starts=_isolated_pins(tmp_path, pins))
    assert result["verdict"] == "invalid" and result["results"] == []
    assert any("starts" in e for e in result["errors"]), result["errors"]


def test_pins_duplicate_key_and_missing_file(records, tmp_path):
    text = PINS.read_text().rstrip()
    assert text.endswith("}")
    dup = text[:-1] + ', "61": ' + json.dumps(_module_pins()["61"]) + "}"
    result = fa.audit(records, starts=_isolated_pins(tmp_path, dup))
    assert result["verdict"] == "invalid" and any("duplicate field" in e for e in result["errors"])
    result = fa.audit(records, starts=tmp_path / "absent.json")
    assert result["verdict"] == "invalid" and any("starts" in e for e in result["errors"])


def test_pin_for_one_seed_rejects_that_world_only(records, tmp_path):
    pins = _module_pins()
    pins["62"]["state"] = "0" * 64
    result = fa.audit(records, starts=_isolated_pins(tmp_path, pins))
    assert result["verdict"] == "invalid"
    assert [r["seed"] for r in result["results"]] == [61, 63, 64, 65]
    assert len(result["errors"]) == 1 and result["errors"][0].startswith("62: ")


# CLI.

def test_cli(records):
    env = {k: v for k, v in os.environ.items() if k != "PYTHONPATH"}
    cmd = [sys.executable, "-B", "-m", "fixed.audit", str(records)]
    run = subprocess.run(cmd, cwd=ROOT, env=env, capture_output=True, text=True, timeout=120)
    assert run.returncode == 0, run.stderr
    out = json.loads(run.stdout, parse_constant=lambda c: pytest.fail(f"nonstrict {c}"))
    assert out["verdict"] == "fixed_sufficient"
    (records / "61" / "meta.json").unlink()
    run = subprocess.run(cmd, cwd=ROOT, env=env, capture_output=True, text=True, timeout=120)
    assert run.returncode == 1 and json.loads(run.stdout)["verdict"] == "invalid"
    run = subprocess.run(cmd[:-1], cwd=ROOT, env=env, capture_output=True, text=True, timeout=120)
    assert run.returncode == 2 and json.loads(run.stdout)["verdict"] == "invalid"
    run = subprocess.run(cmd + ["--starts", str(PINS)], cwd=ROOT, env=env,
                         capture_output=True, text=True, timeout=120)
    assert run.returncode == 2 and json.loads(run.stdout)["verdict"] == "invalid"


def test_standalone_imports():
    source = (ROOT / "fixed" / "audit.py").read_text()
    for name in ("engine", "locality", "density", "reversal", "pulse", "jax", "modal"):
        assert f"import {name}" not in source and f"from {name}" not in source
