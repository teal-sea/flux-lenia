"""Offline tests for fixed.compare with synthetic records only.

No study world is generated or evolved. State arrays are tiny made-up arrays
(the state shape is shrunk via monkeypatch) and pins are synthetic, except in
the tests that check the default production pins against the published
archived initial files by hashing only.
"""
import hashlib
import json
import subprocess
import sys
from fractions import Fraction
from pathlib import Path

import numpy as np
import pytest

from fixed import compare as fc

ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = ROOT / "density" / "results" / "modal-61-65" / "records"
SEEDS = range(61, 66)
NEW_ARMS = ["blind", "live", "fixed"]
OLD_ARMS = ["normal_off", "normal_on", "free_off", "free_on"]
GENOME = "c5f81ab67ae9b646e0d21f51684a42d94e1bbe8c73a97fbdc7b68e9acaa2f3cb"
SMALL = {"A": ((3, 2, 2), np.float64), "G": ((9, 2, 2), np.float64),
         "F": ((2, 2), np.float64)}
TIMES = np.arange(301, dtype=np.int64) * 1000


@pytest.fixture(autouse=True)
def small_states(monkeypatch):
    monkeypatch.setattr(fc, "STATE", SMALL)


def state(tag):
    rng = np.random.default_rng(tag)
    return {k: rng.random(shape) for k, (shape, _) in SMALL.items()}


def digest(arrays):
    h = hashlib.sha256()
    for k in ("A", "G", "F"):
        h.update(np.asarray(arrays[k], "<f8").tobytes(order="C"))
    return h.hexdigest()


def save_state(path, arrays):
    np.savez(path, **arrays)
    return digest(arrays)


def series(n, shares, close=None):
    s = {k: np.full((n, 301), v) for k, v in
         dict(share=0.5, hybrid=0.0, body=1.0, food=1.0, cover=0.5, food_cv=0.5).items()}
    for i, row in enumerate(shares):
        if row is not None:
            s["share"][i] = row
    return s


def ramp(end):
    return np.linspace(0.5, end, 301)


def make(tmp_path, new_shares=None, old_share=None, new_final=None, edit=None):
    """Five synthetic seeds. Returns (new_root, old_root, pins)."""
    new_root, old_root = tmp_path / "new", tmp_path / "old"
    pins = {}
    for seed in SEEDS:
        nd, od = new_root / str(seed), old_root / str(seed)
        nd.mkdir(parents=True)
        od.mkdir(parents=True)
        init = state(seed)
        init_hash = save_state(od / "initial.npz", init)
        pins[str(seed)] = dict(file=hashlib.sha256((od / "initial.npz").read_bytes()).hexdigest(),
                               state=init_hash)
        save_state(nd / "initial.npz", init)
        old_hashes = {"initial": init_hash}
        for j, arm in enumerate(OLD_ARMS):
            old_hashes[arm] = save_state(od / f"{arm}.npz", state(1000 * seed + j))
        new_hashes = {"initial": init_hash}
        for j, arm in enumerate(NEW_ARMS):
            arrays = state(1000 * seed + j)  # blind == old normal_off by default
            if new_final and arm in new_final.get(seed, {}):
                arrays = new_final[seed][arm]
            new_hashes[arm] = save_state(nd / f"{arm}.npz", arrays)
        os_ = old_share(seed) if old_share else ramp(0.05)
        old_s = series(4, [os_, ramp(0.95), ramp(0.5), ramp(0.5)])
        ns = new_shares(seed) if new_shares else [ramp(0.05), ramp(0.95), ramp(0.95)]
        new_s = series(3, ns)
        np.savez(od / "series.npz", t=TIMES, **old_s)
        np.savez(nd / "series.npz", t=TIMES, **new_s)
        (od / "meta.json").write_text(json.dumps(dict(
            seed=seed, arms=OLD_ARMS, sha256=old_hashes, start_sha256=[init_hash] * 4)))
        (nd / "meta.json").write_text(json.dumps(dict(
            seed=seed, species="SPECIES_001_OSCILLIS", genome_sha256=GENOME, steps=300000,
            arms=NEW_ARMS, gains=[0, 10, 10], thresholds=[0.3, 0.3, 0.3],
            sha256=new_hashes, start_sha256=[init_hash] * 3, max_drift=0.0)))
    if edit:
        edit(new_root, old_root, pins)
    return new_root, old_root, pins


def run(tmp_path, **kw):
    new, old, pins = make(tmp_path, **kw)
    return fc.compare(new, old, pins=pins)


def test_identical_control_and_schema(tmp_path):
    out = run(tmp_path)
    assert out["errors"] == []
    assert set(out) == {"errors", "seeds", "arms", "results", "medians", "summary"}
    assert out["seeds"] == list(SEEDS) and out["arms"] == NEW_ARMS
    r = out["results"][0]
    assert set(r) == {"seed", "start", "control", "arms", "live_minus_fixed",
                      "live_minus_fixed_exact", "fixed_minus_blind", "fixed_minus_blind_exact",
                      "time_gap_90", "lawn_samples", "lawn"}
    c = r["control"]
    assert c["share_bytes_equal"] is True and c["share_max_abs_diff"] == 0.0
    assert c["first_different_index"] is None and c["first_different_step"] is None
    assert c["closing_mean_delta"] == 0.0 and c["closing_mean_delta_exact"] == "0"
    assert c["winner_new"] == c["winner_old"] == "B" and c["winners_equal"] is True
    assert c["final_sha256"]["new_blind"] == c["final_sha256"]["old_normal_off"]
    assert c["final_match"] is True
    s = out["summary"]
    assert s["control_share_bytes_equal"] == 5 and s["control_final_match"] == 5
    assert s["control_winners_equal"] == 5 and s["wins"]["live"] == {"A": 5, "B": 0, "tie": 0}
    assert r["lawn"] == [False, False, False]


def test_control_discrepancy_reported_not_assumed(tmp_path):
    def old(seed):
        a = ramp(0.05)
        if seed == 63:
            a[200] = np.nextafter(a[200], 1.0)
            a[250] += 0.25
        return a
    changed = state(7)
    out = run(tmp_path, old_share=old, new_final={63: {"blind": changed}})
    assert out["errors"] == []
    c = {r["seed"]: r["control"] for r in out["results"]}
    assert c[63]["share_bytes_equal"] is False
    assert c[63]["first_different_index"] == 200 and c[63]["first_different_step"] == 200000
    assert c[63]["share_max_abs_diff"] == pytest.approx(0.25)
    assert c[63]["final_match"] is False
    assert c[63]["final_sha256"]["new_blind"] == digest(changed)
    assert c[62]["share_bytes_equal"] is True and c[62]["final_match"] is True
    assert out["summary"]["control_share_bytes_equal"] == 4
    assert out["summary"]["control_final_match"] == 4


def test_exact_ninety_threshold_and_time_gap(tmp_path):
    below = np.nextafter(0.9, 0.0)

    def shares(seed):
        live = np.full(301, 0.5)
        live[10:] = 0.9  # binary64 0.9 is above 9/10, so it counts
        fixed = np.full(301, 0.5)
        fixed[5:] = below  # largest double below 0.9 is below 9/10, never counts
        fixed[40:] = 0.95
        blind = np.full(301, 0.2)
        blind[0] = 0.5  # all arms share the start sample
        return [blind, live, fixed]
    out = run(tmp_path, new_shares=shares)
    r = out["results"][0]
    assert r["arms"]["live"]["first_90_step"] == 10000
    assert r["arms"]["fixed"]["first_90_step"] == 40000
    assert r["arms"]["blind"]["first_90_step"] is None
    assert r["time_gap_90"]["live_minus_fixed"] == -30000
    assert r["time_gap_90"]["fixed_minus_blind"] is None
    assert Fraction(below) < Fraction(9, 10) <= Fraction(0.9)


def test_exact_means_winners_tie_and_paired_medians(tmp_path):
    # Closing live minus fixed differences per seed chosen so the median of the
    # paired differences differs from the difference of medians.
    live = {61: 0.875, 62: 0.875, 63: 0.25, 64: 0.75, 65: 0.5}
    fixed = {61: 0.25, 62: 0.75, 63: 0.125, 64: 0.25, 65: 0.5}

    def shares(seed):
        out = []
        for v in (0.25, live[seed], fixed[seed]):
            a = np.full(301, 0.5)
            a[271:] = v
            out.append(a)
        return out
    out = run(tmp_path, new_shares=shares)
    rows = {r["seed"]: r for r in out["results"]}
    assert rows[65]["arms"]["live"]["winner"] == "tie"
    assert rows[61]["arms"]["live"]["closing_share_exact"] == "7/8"
    diffs = sorted(Fraction(live[s]) - Fraction(fixed[s]) for s in SEEDS)
    m = out["medians"]["live_minus_fixed"]
    assert m["exact"] == str(diffs[2]) == "1/8"
    assert m["paired"] is True
    # The difference of per-arm medians would be 3/4 - 1/4 = 1/2, not 1/8.
    assert out["medians"]["closing_share"]["live"]["exact"] == "3/4"
    assert out["medians"]["closing_share"]["fixed"]["exact"] == "1/4"
    fmb = sorted(Fraction(fixed[s]) - Fraction(0.25) for s in SEEDS)
    assert out["medians"]["fixed_minus_blind"]["exact"] == str(fmb[2])
    assert out["summary"]["wins"]["live"] == {"A": 3, "B": 1, "tie": 1}


def test_paired_median_not_difference_of_medians():
    a = [Fraction(x) for x in (0, 1, 2, 10, 11)]
    b = [Fraction(x) for x in (0, 0, 10, 0, 0)]
    paired = fc.median([x - y for x, y in zip(a, b)])
    assert paired == 1 and fc.median(a) - fc.median(b) == 2
    assert fc.median([Fraction(1), Fraction(2)]) == Fraction(3, 2)
    with pytest.raises(ValueError):
        fc.median([])


def test_lawn_flags_and_order(tmp_path):
    def edit(new, old, pins):
        d = new / "64"
        s = dict(np.load(d / "series.npz"))
        s["cover"][2, 271:295] = 0.95  # 24 samples, flagged
        s["food_cv"][1, 271:294] = 0.05  # 23 samples, not flagged
        np.savez(d / "series.npz", **s)
    new, old, pins = make(tmp_path, edit=edit)
    out = fc.compare(new, old, pins=pins)
    r = {x["seed"]: x for x in out["results"]}[64]
    assert r["lawn"] == [False, False, True]
    assert r["lawn_samples"] == {"blind": 0, "live": 23, "fixed": 24}
    assert out["summary"]["lawns"] == 1


@pytest.mark.parametrize("case", [
    "pin_state", "pin_file", "new_initial", "meta_hash", "arm_order", "old_order",
    "schedule", "shape", "nonfinite", "missing_seed", "extra_file", "start_differs",
    "start_sha", "share_range", "dtype",
])
def test_negative_cases_invalid(tmp_path, case):
    def edit(new, old, pins):
        nd, od = new / "62", old / "62"
        nm = json.loads((nd / "meta.json").read_text())
        s = dict(np.load(nd / "series.npz"))
        if case == "pin_state":
            pins["62"]["state"] = "0" * 64
        elif case == "pin_file":
            pins["62"]["file"] = "0" * 64
        elif case == "new_initial":
            h = save_state(nd / "initial.npz", state(99))
            nm["sha256"]["initial"] = h
        elif case == "meta_hash":
            nm["sha256"]["live"] = "0" * 64
        elif case == "arm_order":
            nm["arms"] = ["blind", "fixed", "live"]
        elif case == "old_order":
            om = json.loads((od / "meta.json").read_text())
            om["arms"] = ["normal_on", "normal_off", "free_off", "free_on"]
            (od / "meta.json").write_text(json.dumps(om))
        elif case == "schedule":
            s["t"] = s["t"].copy()
            s["t"][5] += 1
        elif case == "shape":
            s["share"] = s["share"][:, :300]
        elif case == "nonfinite":
            s["food"][1, 7] = np.nan
        elif case == "missing_seed":
            for p in nd.iterdir():
                p.unlink()
            nd.rmdir()
            return
        elif case == "extra_file":
            (nd / "extra.txt").write_text("x")
        elif case == "start_differs":
            s["share"][2, 0] = 0.25
        elif case == "start_sha":
            nm["start_sha256"] = [nm["sha256"]["initial"]] * 2 + ["1" * 64]
        elif case == "share_range":
            s["share"][1, 50] = 1.5
        elif case == "dtype":
            s["share"] = s["share"].astype(np.float32)
        (nd / "meta.json").write_text(json.dumps(nm))
        np.savez(nd / "series.npz", **s)
    new, old, pins = make(tmp_path, edit=edit)
    out = fc.compare(new, old, pins=pins)
    assert out["errors"] and any(e.startswith("62") for e in out["errors"])
    assert out["medians"] is None and out["summary"] is None
    assert str(tmp_path) not in json.dumps(out)


def test_cli_writes_deterministic_svg_and_strict_json(tmp_path, monkeypatch, capsys):
    new, old, pins = make(tmp_path)
    monkeypatch.setattr(fc, "load_pins", lambda: pins)
    svgs = []
    for i in range(2):
        path = tmp_path / f"out{i}.svg"
        code = fc.main([str(new), str(old), "--svg", str(path)])
        assert code == 0
        out = json.loads(capsys.readouterr().out, parse_constant=lambda c: 1 / 0)
        assert out["errors"] == []
        svgs.append(path.read_bytes())
    assert svgs[0] == svgs[1]
    text = svgs[0].decode()
    assert text.startswith("<svg") and text.count("<polyline") == 3
    for arm in NEW_ARMS:
        assert arm in text
    assert "L minus F" in text and "\u2014" not in text and str(tmp_path) not in text
    assert all(len(p.split(",")) == 2 for p in
               text.split('points="')[1].split('"')[0].split())
    assert len(text.split('points="')[1].split('"')[0].split()) == 301


def test_cli_usage_and_invalid_exit(tmp_path, capsys):
    assert fc.main([]) == 2
    assert json.loads(capsys.readouterr().out)["errors"]
    new, old, pins = make(tmp_path)
    svg = tmp_path / "x.svg"
    # Default production pins are the real archive pins, which synthetic data fails.
    assert fc.main([str(new), str(old), "--svg", str(svg)]) == 1
    out = json.loads(capsys.readouterr().out)
    assert any("pin" in e for e in out["errors"]) and not svg.exists()


def test_default_pins_are_frozen_starts():
    pins = fc.load_pins()
    assert pins == json.loads((ROOT / "fixed" / "starts.json").read_text())
    assert sorted(pins) == [str(s) for s in SEEDS]


def test_real_archived_initials_match_default_pins(monkeypatch):
    """Hash only: reads the published initial files, no evolution."""
    monkeypatch.setattr(fc, "STATE", {"A": ((3, 128, 128), np.float64),
                                      "G": ((9, 128, 128), np.float64),
                                      "F": ((128, 128), np.float64)})
    pins = fc.load_pins()
    for seed in SEEDS:
        p = ARCHIVE / str(seed) / "initial.npz"
        assert hashlib.sha256(p.read_bytes()).hexdigest() == pins[str(seed)]["file"]
        assert fc.state_digest(fc.load_state(p)) == pins[str(seed)]["state"]


def test_module_runs_as_cli_without_engine_or_audit(tmp_path):
    src = (ROOT / "fixed" / "compare.py").read_text()
    for banned in ("import jax", "fixed.audit", "fixed.batch", "fixed.recount", "density.",
                   "locality.", "\u2014"):
        assert banned not in src
    r = subprocess.run([sys.executable, "-B", "-m", "fixed.compare"], cwd=ROOT,
                       capture_output=True, text=True)
    assert r.returncode == 2 and json.loads(r.stdout)["errors"]
