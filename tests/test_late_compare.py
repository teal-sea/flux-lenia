"""Offline tests for late.compare with synthetic records only.

No study world is generated or evolved. State arrays are tiny made-up arrays
(the state shape is shrunk via monkeypatch) and pins are synthetic, except in
the tests that check the default production pins against the published
archived initial files by hashing only. The late vectors are the real frozen
late/inputs.json, read and hashed only.
"""
import hashlib
import json
import math
import subprocess
import sys
from fractions import Fraction
from pathlib import Path

import numpy as np
import pytest

from late import compare as lc

ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = ROOT / "density" / "results" / "modal-61-65" / "records"
INPUTS = ROOT / "late" / "inputs.json"
INPUTS_SHA = "8e86539c6fe74df8dd8a49025c767601af8a5e3af1d6b6041e8b0bd832e0a85b"
SEEDS = range(61, 66)
NEW_ARMS = ["live", "fixed", "late"]
OLD_ARMS = ["blind", "live", "fixed"]
GENOME = "c5f81ab67ae9b646e0d21f51684a42d94e1bbe8c73a97fbdc7b68e9acaa2f3cb"
SMALL = {"A": ((3, 2, 2), np.float64), "G": ((9, 2, 2), np.float64),
         "F": ((2, 2), np.float64)}
TIMES = np.arange(301, dtype=np.int64) * 1000
CELL = 2.0 ** -7  # per channel density; a cell's mass 3/128 < 0.05, so cover is 0
FOODS = ([0.5, 0.25, 0.125, 0.125], [0.25, 0.5, 0.125, 0.125],
         [0.125, 0.5, 0.25, 0.125], [0.125, 0.125, 0.5, 0.25],
         [0.5, 0.125, 0.25, 0.125])
LATE = {s: [float(v) for v in vec] for s, vec in json.loads(INPUTS.read_text()).items()}


@pytest.fixture(autouse=True)
def small_states(monkeypatch):
    monkeypatch.setattr(lc, "STATE", SMALL)


def state(tag, share, food=0):
    """Body mass 12/128 and food 1 always, so totals never drift between states."""
    rng = np.random.default_rng(tag)
    G = rng.random((9, 2, 2))
    G[-1] = 2 * share - 1
    return dict(A=np.full((3, 2, 2), CELL), G=G, F=np.array(FOODS[food]).reshape(2, 2))


def digest(arrays):
    h = hashlib.sha256()
    for k in ("A", "G", "F"):
        h.update(np.asarray(arrays[k], "<f8").tobytes(order="C"))
    return h.hexdigest()


def save_state(path, arrays):
    np.savez(path, **arrays)
    return digest(arrays)


def hybrid_of(share):
    return 1.0 if 0.1 < share < 0.9 else 0.0


def ramp(end):
    a = np.linspace(0.5, end, 301)
    a[0], a[-1] = 0.5, end
    return a


def closing(v):
    a = np.full(301, 0.5)
    a[271:] = v
    return a


def series(rows):
    n = len(rows)
    f = np.array(FOODS[0])
    s = dict(body=np.full((n, 301), 12 * CELL), food=np.full((n, 301), 1.0),
             cover=np.zeros((n, 301)), food_cv=np.full((n, 301), f.std() / f.mean()),
             share=np.stack(rows), hybrid=np.zeros((n, 301)))
    for i, row in enumerate(rows):
        s["hybrid"][i, 0] = hybrid_of(row[0])
        s["hybrid"][i, 300] = hybrid_of(row[300])
    return s


def default_rows(seed):
    return [ramp(0.95), ramp(0.95), ramp(0.95)]


def signals_for(seed):
    late = LATE[str(seed)]
    initial = [2.0 * v for v in late]
    return dict(initial=initial, live_end=[0.5 * v for v in late], fixed_end=list(initial),
                late_start=list(late), late_end=list(late))


def make(tmp_path, new_rows=None, old_rows=None, old_final=None, edit=None):
    """Five synthetic worlds. Returns (new_root, old_root, pins)."""
    out, old_root = tmp_path / "out", tmp_path / "old"
    new_root = out / "records"
    pins, archive = {}, {}
    for seed in SEEDS:
        nd, od = new_root / str(seed), old_root / str(seed)
        nd.mkdir(parents=True)
        od.mkdir(parents=True)
        init = state(seed, 0.5, 0)
        init_hash = save_state(od / "initial.npz", init)
        save_state(nd / "initial.npz", init)
        pins[str(seed)] = dict(file=hashlib.sha256((od / "initial.npz").read_bytes()).hexdigest(),
                               state=init_hash)
        archive[str(seed)] = init_hash
        nr = new_rows(seed) if new_rows else default_rows(seed)
        orows = old_rows(seed) if old_rows else [ramp(0.05), nr[0].copy(), nr[1].copy()]
        new_hashes = {"initial": init_hash}
        for j, arm in enumerate(NEW_ARMS):
            new_hashes[arm] = save_state(nd / f"{arm}.npz",
                                         state(1000 * seed + j, float(nr[j][300]), j + 1))
        old_hashes = {"initial": init_hash}
        for j, arm in enumerate(OLD_ARMS):
            # Old live and fixed default to the same final states as the new ones.
            tag = {"blind": 1000 * seed + 9, "live": 1000 * seed, "fixed": 1000 * seed + 1}[arm]
            food = {"blind": 4, "live": 1, "fixed": 2}[arm]
            arrays = state(tag, float(orows[j][300]), food)
            if old_final and arm in old_final.get(seed, {}):
                arrays = old_final[seed][arm]
            old_hashes[arm] = save_state(od / f"{arm}.npz", arrays)
        np.savez(nd / "series.npz", t=TIMES, **series(nr))
        np.savez(od / "series.npz", t=TIMES, **series(orows))
        common = dict(species="SPECIES_001_OSCILLIS", genome_sha256=GENOME, steps=300000,
                      thresholds=[0.3, 0.3, 0.3], max_drift=0.0)
        (od / "meta.json").write_text(json.dumps(dict(
            seed=seed, arms=OLD_ARMS, gains=[0, 10, 10], sha256=old_hashes,
            start_sha256=[init_hash] * 3, **common)))
        (nd / "meta.json").write_text(json.dumps(dict(
            seed=seed, arms=NEW_ARMS, gains=[10, 10, 10], sha256=new_hashes,
            start_sha256=[init_hash] * 3, **common)))
    ends = {a: [hashlib.sha256(f"{p}{a}".encode()).hexdigest() for p in range(902, 907)]
            for a in NEW_ARMS}
    check = dict(passed=True, completed=True, backend="gpu", jax="0.11.1", x64=True,
                 probe=dict(seeds=list(range(902, 907)), end_sha256=ends, same_starts=True,
                            constant_effect=True, update_effect=True, width=True),
                 archive_sha256=archive, inputs_sha256=INPUTS_SHA,
                 signals={str(s): signals_for(s) for s in SEEDS})
    (out / "check.json").write_text(json.dumps(check))
    if edit:
        edit(new_root, old_root, pins)
    return new_root, old_root, pins


def run(tmp_path, **kw):
    new, old, pins = make(tmp_path, **kw)
    return lc.compare(new, old, pins=pins)


def rewrite_json(path, fn):
    obj = json.loads(path.read_text())
    fn(obj)
    path.write_text(json.dumps(obj))


def test_schema_identical_history_and_identity(tmp_path):
    out = run(tmp_path)
    assert out["errors"] == []
    assert set(out) == {"errors", "seeds", "arms", "inputs_sha256", "results",
                        "closing_mean_medians", "summary"}
    assert out["seeds"] == list(SEEDS) and out["arms"] == NEW_ARMS
    assert out["inputs_sha256"] == INPUTS_SHA
    r = out["results"][0]
    assert set(r) == {"seed", "start", "arms", "paired", "rescue", "regression",
                      "late_minus_fixed", "late_minus_fixed_exact", "live_minus_late",
                      "live_minus_late_exact", "live_minus_fixed", "live_minus_fixed_exact",
                      "time_gap_90", "lawn_samples", "lawn", "history", "vectors"}
    assert r["start"]["new_file_matches_pin"] is True
    assert r["start"]["state_sha256"] == digest(state(61, 0.5, 0))
    assert list(r["history"]) == ["live", "fixed"]
    for arm in ("live", "fixed"):
        h = r["history"][arm]
        assert h["share_bytes_equal"] is True and h["share_max_abs_diff"] == 0.0
        assert h["first_different_index"] is None and h["first_different_step"] is None
        assert h["closing_mean_delta_exact"] == "0" and h["final_match"] is True
        assert h["winners_equal"] is True and h["dominance_equal"] is True
        assert h["final_sha256"]["new"] == h["final_sha256"]["old"]
    s = out["summary"]
    assert s["historical"]["live"] == dict(share_bytes_equal=5, final_match=5,
                                           winners_equal=5, dominance_equal=5)
    assert s["dominant"] == {"live": 5, "fixed": 5, "late": 5}
    assert s["wins"]["late"] == {"A": 5, "B": 0, "tie": 0}
    assert s["new_initial_files_match_pins"] == 5
    assert r["lawn"] == [False, False, False]
    assert out["closing_mean_medians"]["statistic"].startswith("median over")


def test_historical_drift_reported_separately_not_rejected(tmp_path):
    def old(seed):
        live, fixed = ramp(0.95), ramp(0.95)
        if seed == 63:
            live[200] = np.nextafter(live[200], 1.0)
            fixed[250] -= 0.25
            fixed[271:] = 0.25
        return [ramp(0.05), live, fixed]
    changed = state(7, 0.25, 3)
    out = run(tmp_path, old_rows=old, old_final={63: {"fixed": changed}})
    assert out["errors"] == []
    h = {r["seed"]: r["history"] for r in out["results"]}[63]
    assert h["live"]["share_bytes_equal"] is False and h["live"]["final_match"] is True
    assert h["live"]["first_different_index"] == 200
    assert h["live"]["first_different_step"] == 200000
    assert h["fixed"]["share_bytes_equal"] is False and h["fixed"]["final_match"] is False
    assert h["fixed"]["first_different_index"] == 250
    assert h["fixed"]["final_sha256"]["old"] == digest(changed)
    assert h["fixed"]["winner_old"] == "B" and h["fixed"]["winners_equal"] is False
    assert h["fixed"]["dominant_old"] is False and h["fixed"]["dominance_equal"] is False
    new_mean = sum(Fraction(float(x)) for x in ramp(0.95)[271:]) / 30
    assert Fraction(h["fixed"]["closing_mean_delta_exact"]) == new_mean - Fraction(1, 4)
    hist = out["summary"]["historical"]
    assert hist["live"] == dict(share_bytes_equal=4, final_match=5, winners_equal=5,
                                dominance_equal=5)
    assert hist["fixed"] == dict(share_bytes_equal=4, final_match=4, winners_equal=4,
                                 dominance_equal=4)


def test_exact_dominance_rescue_regression_overlaps_and_paired_medians(tmp_path):
    below = float(np.nextafter(0.9, 0.0))
    # (live, fixed, late) closing values per world.
    v = {61: (0.875, 0.25, 0.9375),   # L,T rescue
         62: (0.9375, 0.9375, 0.25),  # L,F regression
         63: (0.9, 0.9, 0.9),         # binary64 0.9 exceeds 9/10: all dominant
         64: (below, 0.9375, 0.9375),  # just under 9/10: L fails; F,T only
         65: (0.5, 0.5, 0.125)}       # tie, tie, B

    def rows(seed):
        return [closing(x) for x in v[seed]]
    out = run(tmp_path, new_rows=rows)
    assert out["errors"] == []
    rows_ = {r["seed"]: r for r in out["results"]}
    assert rows_[63]["arms"]["live"]["dominant"] is True
    assert rows_[64]["arms"]["live"]["dominant"] is False
    assert rows_[64]["arms"]["live"]["winner"] == "A"
    assert rows_[65]["arms"]["live"]["winner"] == "tie"
    assert rows_[65]["arms"]["late"]["winner"] == "B"
    assert rows_[61]["arms"]["late"]["closing_share_exact"] == "15/16"
    assert rows_[61]["rescue"] is False  # live 7/8 is not dominant
    s = out["summary"]
    assert s["dominant"] == {"live": 2, "fixed": 3, "late": 3}
    assert s["rescues"] == [] and s["regressions"] == [62]
    assert s["paired"] == [63]
    assert s["overlaps"] == {"LFT": [63], "LF": [62], "LT": [], "FT": [64], "L": [],
                             "F": [], "T": [61], "none": [65]}
    assert s["wins"]["live"] == {"A": 4, "B": 0, "tie": 1}
    assert rows_[62]["regression"] is True and rows_[62]["paired"] is False
    m = out["closing_mean_medians"]
    tmf = sorted(Fraction(x[2]) - Fraction(x[1]) for x in v.values())
    assert m["late_minus_fixed"]["exact"] == str(tmf[2]) and m["late_minus_fixed"]["paired"]
    lmt = sorted(Fraction(x[0]) - Fraction(x[2]) for x in v.values())
    assert m["live_minus_late"]["exact"] == str(lmt[2])
    late_med = sorted(Fraction(x[2]) for x in v.values())[2]
    live_med = sorted(Fraction(x[0]) for x in v.values())[2]
    assert m["closing_share"]["late"]["exact"] == str(late_med)
    assert m["closing_share"]["late"]["paired"] is False
    # Paired median of L minus T is 0; the difference of per-arm medians is not.
    assert m["live_minus_late"]["exact"] == "0" and live_med - late_med != 0


def test_paired_median_not_difference_of_medians():
    a = [Fraction(x) for x in (0, 1, 2, 10, 11)]
    b = [Fraction(x) for x in (0, 0, 10, 0, 0)]
    assert lc.median([x - y for x, y in zip(a, b)]) == 1
    assert lc.median(a) - lc.median(b) == 2
    assert lc.median([Fraction(1), Fraction(2)]) == Fraction(3, 2)
    with pytest.raises(ValueError):
        lc.median([])


def test_rescue_needs_live_and_late_without_fixed(tmp_path):
    def rows(seed):
        return [closing(0.9375), closing(0.75 if seed < 63 else 0.9375), closing(0.9375)]
    out = run(tmp_path, new_rows=rows)
    s = out["summary"]
    assert s["rescues"] == [61, 62] and s["regressions"] == []
    assert s["paired"] == [61, 62, 63, 64, 65]
    assert s["overlaps"]["LT"] == [61, 62] and s["overlaps"]["LFT"] == [63, 64, 65]
    r = {x["seed"]: x for x in out["results"]}
    assert r[61]["rescue"] is True and r[63]["rescue"] is False


def test_first_90_and_time_gaps(tmp_path):
    below = float(np.nextafter(0.9, 0.0))

    def rows(seed):
        live = np.full(301, 0.5)
        live[10:] = 0.9
        fixed = np.full(301, 0.5)
        fixed[5:] = below
        late = np.full(301, 0.5)
        late[40:] = 0.9375
        return [live, fixed, late]
    out = run(tmp_path, new_rows=rows)
    assert out["errors"] == []
    r = out["results"][0]
    assert r["arms"]["live"]["first_90_step"] == 10000
    assert r["arms"]["fixed"]["first_90_step"] is None
    assert r["arms"]["late"]["first_90_step"] == 40000
    assert r["time_gap_90"] == dict(late_minus_fixed=None, live_minus_late=-30000)
    assert r["history"]["live"]["first_90_step_old"] == 10000
    assert out["summary"]["reached_90"] == {"live": 5, "fixed": 0, "late": 5}


def test_late_vector_diagnostics():
    a = [1.0, -2.0, 0.0, 3.0]
    b = [2.0, 2.0, 5.0, 0.0]
    d = lc.vector_stats(a, b)
    assert d["sign_flips"] == 1  # zeros are not flips
    assert d["norm_ratio"] == pytest.approx(math.sqrt(33) / math.sqrt(14))
    ref = np.dot(a, b) / (np.linalg.norm(a) * np.linalg.norm(b))
    assert d["cosine"] == pytest.approx(ref)
    assert d["identical"] is False
    same = lc.vector_stats(a, list(a))
    assert same["identical"] is True and same["cosine"] == pytest.approx(1.0)
    z = lc.vector_stats([0.0] * 4, b)
    assert z["norm_ratio"] is None and z["cosine"] is None


def test_late_vectors_from_check_and_pins(tmp_path):
    out = run(tmp_path)
    vec = {r["seed"]: r["vectors"] for r in out["results"]}[64]
    assert set(vec) == {"late_vs_initial", "new_live_end_vs_late", "new_live_end_vs_initial"}
    lv = vec["late_vs_initial"]  # initial = 2 * late in the synthetic check
    assert lv["norm_ratio"] == pytest.approx(0.5) and lv["sign_flips"] == 0
    assert lv["cosine"] == pytest.approx(1.0) and lv["identical"] is False
    assert vec["new_live_end_vs_late"]["norm_ratio"] == pytest.approx(0.5)


def test_lawn_flags_and_order(tmp_path):
    def edit(new, old, pins):
        d = new / "64"
        s = dict(np.load(d / "series.npz"))
        s["cover"][2, 271:295] = 0.95  # 24 samples, flagged
        s["food_cv"][1, 271:294] = 0.05  # 23 samples, not flagged
        np.savez(d / "series.npz", **s)
    new, old, pins = make(tmp_path, edit=edit)
    out = lc.compare(new, old, pins=pins)
    assert out["errors"] == []
    r = {x["seed"]: x for x in out["results"]}[64]
    assert r["lawn"] == [False, False, True]
    assert r["lawn_samples"] == {"live": 0, "fixed": 23, "late": 24}
    assert out["summary"]["lawns"] == 1


RECORD_CASES = [
    "pin_state", "pin_file", "new_initial", "old_initial", "meta_hash", "arm_order",
    "gains", "thresholds", "old_arm_order", "old_gains", "schedule", "shape", "nonfinite",
    "missing_seed", "missing_old_seed", "extra_file", "extra_seed", "start_differs",
    "start_sha", "share_range", "dtype", "endpoint", "old_endpoint", "drift",
    "max_drift_meta", "duplicate_state", "duplicate_key", "nan_token", "float_seed",
]


@pytest.mark.parametrize("case", RECORD_CASES)
def test_invalid_records_refused(tmp_path, case):
    def edit(new, old, pins):
        nd, od = new / "62", old / "62"
        nm = json.loads((nd / "meta.json").read_text())
        s = dict(np.load(nd / "series.npz"))
        if case == "pin_state":
            pins["62"]["state"] = "0" * 64
        elif case == "pin_file":
            pins["62"]["file"] = "0" * 64
        elif case == "new_initial":
            nm["sha256"]["initial"] = save_state(nd / "initial.npz", state(99, 0.5, 0))
            nm["start_sha256"] = [nm["sha256"]["initial"]] * 3
        elif case == "old_initial":
            h = save_state(od / "initial.npz", state(99, 0.5, 0))
            rewrite_json(od / "meta.json", lambda m: m.update(
                sha256=dict(m["sha256"], initial=h), start_sha256=[h] * 3))
        elif case == "meta_hash":
            nm["sha256"]["late"] = "0" * 64
        elif case == "arm_order":
            nm["arms"] = ["live", "late", "fixed"]
        elif case == "gains":
            nm["gains"] = [0, 10, 10]
        elif case == "thresholds":
            nm["thresholds"] = [0.3, 0.3, 0.25]
        elif case == "old_arm_order":
            rewrite_json(od / "meta.json", lambda m: m.update(arms=["live", "blind", "fixed"]))
        elif case == "old_gains":
            rewrite_json(od / "meta.json", lambda m: m.update(gains=[10, 10, 10]))
        elif case == "schedule":
            s["t"] = s["t"].copy()
            s["t"][5] += 1
        elif case == "shape":
            s["share"] = s["share"][:, :300]
        elif case == "nonfinite":
            s["food"][1, 7] = np.nan
        elif case in ("missing_seed", "missing_old_seed"):
            d = nd if case == "missing_seed" else od
            for p in d.iterdir():
                p.unlink()
            d.rmdir()
            return
        elif case == "extra_file":
            (nd / "extra.txt").write_text("x")
        elif case == "extra_seed":
            (new / "66").mkdir()
        elif case == "start_differs":
            s["share"][2, 0] = 0.25
        elif case == "start_sha":
            nm["start_sha256"] = [nm["sha256"]["initial"]] * 2 + ["1" * 64]
        elif case == "share_range":
            s["share"][1, 50] = 1.5
        elif case == "dtype":
            s["share"] = s["share"].astype(np.float32)
        elif case == "endpoint":
            s["share"][2, 300] += 1e-9
        elif case == "old_endpoint":
            o = dict(np.load(od / "series.npz"))
            o["food"][1, 300] = 1.0 + 1e-11  # total kept, endpoint off by 1e-11
            o["body"][1, 300] = 12 * CELL - 1e-11
            np.savez(od / "series.npz", **o)
        elif case == "drift":
            s["food"][0, 100] = 1.0 + 1e-9
        elif case == "max_drift_meta":
            nm["max_drift"] = 1e-13
        elif case == "duplicate_state":
            arrays = dict(np.load(nd / "fixed.npz"))
            nm["sha256"]["late"] = save_state(nd / "late.npz", arrays)
            s["share"][2, 300] = s["share"][1, 300]
        elif case == "duplicate_key":
            text = json.dumps(nm)
            (nd / "meta.json").write_text(text[:-1] + ', "seed": 62}')
            np.savez(nd / "series.npz", **s)
            return
        elif case == "nan_token":
            text = json.dumps(nm).replace('"max_drift": 0.0', '"max_drift": NaN')
            (nd / "meta.json").write_text(text)
            np.savez(nd / "series.npz", **s)
            return
        elif case == "float_seed":
            nm["seed"] = 62.0
        (nd / "meta.json").write_text(json.dumps(nm))
        np.savez(nd / "series.npz", **s)
    new, old, pins = make(tmp_path, edit=edit)
    out = lc.compare(new, old, pins=pins)
    assert out["errors"]
    if case != "extra_seed":
        assert any(e.startswith("62") for e in out["errors"]), out["errors"]
    assert out["closing_mean_medians"] is None and out["summary"] is None
    assert str(tmp_path) not in json.dumps(out)


CHECK_CASES = [
    "missing", "late_end_ulp", "late_start", "fixed_end", "negative_zero", "short",
    "extra_key", "missing_key", "string_value", "bool_value", "inputs_sha", "archive",
    "archive_extra", "gain_effect", "constant_effect", "update_effect", "probe_seeds",
    "probe_ends", "probe_arms", "passed", "completed", "nonfinite", "extra_seed",
]


@pytest.mark.parametrize("case", CHECK_CASES)
def test_invalid_check_refused(tmp_path, case):
    def edit(new, old, pins):
        path = new.parent / "check.json"
        if case == "missing":
            path.unlink()
            return
        c = json.loads(path.read_text())
        sig = c["signals"]["63"]
        if case == "late_end_ulp":
            sig["late_end"][17] = float(np.nextafter(sig["late_end"][17], 1.0))
        elif case == "late_start":
            sig["late_start"] = list(LATE["64"])
        elif case == "fixed_end":
            sig["fixed_end"] = list(sig["late_end"])
        elif case == "negative_zero":
            assert sig["late_end"][25] == 0.0
            sig["late_end"][25] = -0.0
        elif case == "short":
            sig["live_end"] = sig["live_end"][:31]
        elif case == "extra_key":
            sig["late_mid"] = list(sig["late_end"])
        elif case == "missing_key":
            del sig["live_end"]
        elif case == "string_value":
            sig["initial"][0] = "1.0"
        elif case == "bool_value":
            sig["live_end"][0] = True
        elif case == "inputs_sha":
            c["inputs_sha256"] = "0" * 64
        elif case == "archive":
            c["archive_sha256"]["63"] = "0" * 64
        elif case == "archive_extra":
            c["archive_sha256"]["66"] = "0" * 64
        elif case == "gain_effect":
            c["probe"]["gain_effect"] = True
        elif case == "constant_effect":
            c["probe"]["constant_effect"] = False
        elif case == "update_effect":
            del c["probe"]["update_effect"]
        elif case == "probe_seeds":
            c["probe"]["seeds"] = [901, 903, 904, 905, 906]
        elif case == "probe_ends":
            c["probe"]["end_sha256"]["late"][2] = c["probe"]["end_sha256"]["fixed"][2]
        elif case == "probe_arms":
            e = c["probe"]["end_sha256"]
            c["probe"]["end_sha256"] = dict(live=e["live"], late=e["late"], fixed=e["fixed"])
        elif case == "passed":
            c["passed"] = False
        elif case == "completed":
            c["completed"] = None
        elif case == "nonfinite":
            path.write_text(json.dumps(c).replace(
                json.dumps(sig["live_end"][0]), "Infinity", 1))
            return
        elif case == "extra_seed":
            c["signals"]["66"] = dict(sig)
        path.write_text(json.dumps(c))
    new, old, pins = make(tmp_path, edit=edit)
    out = lc.compare(new, old, pins=pins)
    assert out["errors"], case
    assert any(e.startswith("check") for e in out["errors"]), out["errors"]
    assert out["closing_mean_medians"] is None and out["summary"] is None
    assert str(tmp_path) not in json.dumps(out)


def test_inputs_pinned_by_literal_sha(tmp_path, monkeypatch):
    src = (ROOT / "late" / "compare.py").read_text()
    assert f'"{INPUTS_SHA}"' in src
    assert lc.INPUTS_SHA256 == INPUTS_SHA
    assert hashlib.sha256(INPUTS.read_bytes()).hexdigest() == INPUTS_SHA
    vecs = lc.load_inputs()
    assert sorted(vecs) == [str(s) for s in SEEDS]
    assert all(len(v) == 32 for v in vecs.values())
    assert vecs["61"][17] == 0.1538254592713228
    # Same numbers, different bytes: refused because the file digest changes.
    copy = tmp_path / "inputs.json"
    copy.write_text(json.dumps(json.loads(INPUTS.read_text())))
    monkeypatch.setattr(lc, "INPUTS", copy)
    with pytest.raises(ValueError, match="inputs"):
        lc.load_inputs()
    new, old, pins = make(tmp_path / "w")
    out = lc.compare(new, old, pins=pins)
    assert any(e.startswith("inputs") for e in out["errors"])
    assert out["summary"] is None


def test_cli_writes_deterministic_accessible_svg_and_strict_json(tmp_path, monkeypatch,
                                                                  capsys):
    new, old, pins = make(tmp_path)
    monkeypatch.setattr(lc, "load_pins", lambda: pins)
    svgs = []
    for i in range(2):
        path = tmp_path / f"out{i}.svg"
        code = lc.main([str(new), str(old), "--svg", str(path)])
        assert code == 0
        text = capsys.readouterr().out
        out = json.loads(text, parse_constant=lambda c: 1 / 0)
        assert out["errors"] == []
        svgs.append(path.read_bytes())
    assert svgs[0] == svgs[1]
    text = svgs[0].decode()
    assert text.startswith("<svg") and 'role="img"' in text
    assert "<title id=" in text and "<desc id=" in text and "aria-labelledby=" in text
    assert text.count("<polyline") == 3
    for arm in NEW_ARMS:
        assert f">{arm}<" in text
    assert "Pointwise median" in text and "closing mean" in text
    assert "T minus F" in text and "L minus T" in text
    assert "\u2014" not in text and str(tmp_path) not in text
    for chunk in text.split('points="')[1:]:
        pts = chunk.split('"')[0].split()
        assert len(pts) == 301 and all(len(p.split(",")) == 2 for p in pts)


def test_cli_usage_and_invalid_exit(tmp_path, capsys):
    assert lc.main([]) == 2
    assert json.loads(capsys.readouterr().out)["errors"]
    assert lc.main(["a", "b", "c", "--svg"]) == 2
    capsys.readouterr()
    new, old, pins = make(tmp_path)
    svg = tmp_path / "x.svg"
    # Default production pins are the real archive pins, which synthetic data fails.
    assert lc.main([str(new), str(old), "--svg", str(svg)]) == 1
    out = json.loads(capsys.readouterr().out)
    assert any("pin" in e for e in out["errors"]) and not svg.exists()
    assert str(tmp_path) not in json.dumps(out)


def test_default_pins_are_frozen_late_starts():
    pins = lc.load_pins()
    assert pins == json.loads((ROOT / "late" / "starts.json").read_text())


def test_real_archived_initials_match_default_pins(monkeypatch):
    """Hash only: reads the published initial files, no evolution."""
    monkeypatch.setattr(lc, "STATE", {"A": ((3, 128, 128), np.float64),
                                      "G": ((9, 128, 128), np.float64),
                                      "F": ((128, 128), np.float64)})
    pins = lc.load_pins()
    for seed in SEEDS:
        p = ARCHIVE / str(seed) / "initial.npz"
        assert hashlib.sha256(p.read_bytes()).hexdigest() == pins[str(seed)]["file"]
        assert lc.state_digest(lc.load_state(p)) == pins[str(seed)]["state"]


def test_module_is_standalone_cli():
    src = (ROOT / "late" / "compare.py").read_text()
    for banned in ("import jax", "from fixed", "import fixed", "late.audit", "late.batch",
                   "late.recount", "late.modal_job", "density.", "locality.", "reversal",
                   "engine", "modal", "subprocess", "\u2014"):
        assert banned not in src, banned
    r = subprocess.run([sys.executable, "-B", "-m", "late.compare"], cwd=ROOT,
                       capture_output=True, text=True)
    assert r.returncode == 2 and json.loads(r.stdout)["errors"]
