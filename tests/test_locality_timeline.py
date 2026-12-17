"""Synthetic checks for locality.timeline. No simulation, no real records.

Seed labels 61 to 65 name synthetic folders only. States are small structured
arrays; share trajectories are hand-made so every reported value is known.
"""

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

from density import audit as da
from locality import audit as la

ROOT = Path(__file__).resolve().parents[1]
CELLS = 128 * 128
HALF = 0.5
UP = float(np.nextafter(HALF, 1.0))
# Fresh arm -> (end-state mass factor, default share row). Previous controls reuse these.
FRESH = {"blind": (0.9, 0.2), "local": (0.85, 0.95), "mean": (0.8, 0.6)}
PREVIOUS = {"normal_off": "blind", "normal_on": "local", "free_off": (0.75, 0.49),
            "free_on": (0.7, 0.48)}


def _digest(s):
    h = hashlib.sha256()
    for k in ("A", "G", "F"):
        h.update(np.asarray(s[k], dtype="<f8").tobytes(order="C"))
    return h.hexdigest()


def _measure(s):
    mass = s["A"].sum(axis=0)
    body = float(mass.sum())
    anc = np.clip((1 + s["G"][-1]) / 2, 0, 1)
    F = s["F"]
    return dict(body=body, food=float(F.sum()), share=float((mass * anc).sum() / body),
                hybrid=float(mass[(anc > .1) & (anc < .9)].sum() / body),
                cover=float(np.mean(mass >= .05)), food_cv=float(F.std() / F.mean()))


def _initial(seed, offset=0.0):
    A = np.full((3, 128, 128), 0.004 + 0.001 * (seed - 60) + offset)
    G = np.zeros((9, 128, 128))
    F = np.tile(np.linspace(0.01, 0.2, 128), (128, 1))
    return dict(A=A, G=G, F=F)


def _end(initial, factor, share):
    A = initial["A"] * factor
    G = initial["G"].copy()
    G[-1] = 2 * share - 1
    return dict(A=A, G=G, F=initial["F"] + (initial["A"].sum() - A.sum()) / CELLS)


def _row(value):
    return np.full(301, float(value))


def write_world(folder, seed, mod, arms, rows, factors, offset=0.0):
    """Write one consistent record; rows[arm][300] becomes the measured end share."""
    initial = _initial(seed, offset)
    states = {"initial": initial}
    for arm in arms:
        states[arm] = _end(initial, factors[arm], rows[arm][300])
    folder.mkdir(parents=True)
    sha = {}
    for name, s in states.items():
        np.savez_compressed(folder / f"{name}.npz", **s)
        sha[name] = _digest(s)
    m0 = _measure(initial)
    series = {f: np.full((len(arms), 301), m0[f]) for f in mod.SERIES_FIELDS}
    for i, arm in enumerate(arms):
        series["share"][i, 1:300] = rows[arm][1:300]
        series["cover"][i, 1:300] = .5
        series["food_cv"][i, 1:300] = .5
        for f, v in _measure(states[arm]).items():
            series[f][i, 300] = v
    np.savez_compressed(folder / "series.npz", t=np.arange(301, dtype=np.int64) * 1000,
                        **series)
    total = series["body"] + series["food"]
    drift = float(np.max(np.abs(total - total[0, 0]) / total[0, 0]))
    gains = [0, 10, 10] if mod is la else [0, 10, 0, 10]
    thresholds = [0.3, 0.3, 0.3] if mod is la else [0.3, 0.3, 0, 0]
    meta = dict(seed=seed, species="SPECIES_001_OSCILLIS", genome_sha256=mod.GENOME,
                steps=300000, arms=list(arms), gains=gains, thresholds=thresholds,
                sha256=sha, start_sha256=[sha["initial"]] * len(arms), max_drift=drift)
    (folder / "meta.json").write_text(json.dumps(meta))
    return series


def build(root, fresh_rows=None, prev_rows=None, prev_factor=None, offsets=None):
    """fresh_rows/prev_rows: {seed: {arm: row}} overrides; prev_factor: {seed: {arm: f}}."""
    local, dens = root / "local", root / "density"
    for seed in la.SEEDS:
        rows = {arm: _row(v) for arm, (_, v) in FRESH.items()}
        rows.update((fresh_rows or {}).get(seed, {}))
        factors = {arm: f for arm, (f, _) in FRESH.items()}
        write_world(local / str(seed), seed, la, la.ARMS, rows, factors)
        prows, pfac = {}, {}
        for arm, src in PREVIOUS.items():
            f, v = FRESH[src] if isinstance(src, str) else src
            prows[arm] = rows[src].copy() if isinstance(src, str) else _row(v)
            pfac[arm] = f
        prows.update((prev_rows or {}).get(seed, {}))
        pfac.update((prev_factor or {}).get(seed, {}))
        write_world(dens / str(seed), seed, da, da.ARMS, prows, pfac,
                    (offsets or {}).get(seed, 0.0))
    return local, dens


def run_cli(local, dens, svg=None):
    cmd = [sys.executable, "-B", "-m", "locality.timeline", str(local), str(dens)]
    if svg is not None:
        cmd += ["--svg", str(svg)]
    env = dict(os.environ, OMP_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1")
    return subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, env=env)


@pytest.fixture(scope="module")
def matched(tmp_path_factory):
    root = tmp_path_factory.mktemp("matched")
    local, dens = build(root)
    svg = root / "fig.svg"
    out = run_cli(local, dens, svg)
    assert out.returncode == 0, out.stdout + out.stderr
    return dict(local=local, dens=dens, json=json.loads(out.stdout), stdout=out.stdout,
                svg=svg.read_text(encoding="utf-8"))


def test_records_are_valid_for_both_audits(matched):
    assert la.audit(matched["local"])["verdict"] != "invalid"
    assert da.audit(matched["dens"])["verdict"] != "invalid"


def test_identical_controls_report_full_agreement(matched):
    starts = matched["json"]["starts"]
    assert [s["seed"] for s in starts] == list(la.SEEDS)
    for s in starts:
        assert s["start"]["equal"] is True
        assert s["start"]["fresh"] == s["start"]["previous"]
        assert set(s["controls"]) == {"normal_off_vs_blind", "normal_on_vs_local"}
        for c in s["controls"].values():
            assert c["end_state_equal"] is True and c["previous"] == c["fresh"]
            assert c["series_bitwise_equal"] == {f: True for f in la.SERIES_FIELDS}
            assert c["max_abs_share_diff"] == 0.0
            assert c["differences"] == {}


def test_mismatches_are_reported_as_data_not_failure(tmp_path):
    shifted = _row(FRESH["local"][1])
    shifted[150] += 0.01
    shifted[151] -= 0.03
    local, dens = build(tmp_path, prev_rows={63: {"normal_on": shifted}},
                        prev_factor={64: {"normal_off": 0.6}}, offsets={65: 0.0005})
    out = run_cli(local, dens)
    assert out.returncode == 0, out.stdout + out.stderr
    starts = {s["seed"]: s for s in json.loads(out.stdout)["starts"]}
    on63 = starts[63]["controls"]["normal_on_vs_local"]
    assert on63["end_state_equal"] is True
    assert on63["series_bitwise_equal"]["share"] is False
    assert on63["series_bitwise_equal"]["body"] is True
    assert on63["max_abs_share_diff"] == pytest.approx(0.03)
    assert on63["differences"] == {"share": {"samples": 2, "first_step": 150000,
                                             "max_abs_diff": on63["max_abs_share_diff"]}}
    off64 = starts[64]["controls"]["normal_off_vs_blind"]
    assert off64["end_state_equal"] is False and off64["previous"] != off64["fresh"]
    assert off64["max_abs_share_diff"] < 1e-12
    assert {"body", "food"} <= set(off64["differences"])
    assert not {"cover", "hybrid"} & set(off64["differences"])
    assert all(v["samples"] == 1 and v["first_step"] == 300000
               for v in off64["differences"].values())
    assert starts[65]["start"]["equal"] is False
    assert starts[65]["controls"]["normal_off_vs_blind"]["end_state_equal"] is False
    assert starts[61]["start"]["equal"] is True


@pytest.mark.parametrize("which", ["local", "density"])
def test_invalid_or_partial_records_fail_without_figure(tmp_path, which):
    local, dens = build(tmp_path)
    target = local if which == "local" else dens
    (target / "62" / "series.npz").write_bytes(b"truncated")
    svg = tmp_path / "fig.svg"
    out = run_cli(local, dens, svg)
    assert out.returncode == 1
    assert "invalid" in json.loads(out.stdout)["error"]
    assert not svg.exists()
    shutil.rmtree(target / "62")
    out = run_cli(local, dens, svg)
    assert out.returncode == 1 and not svg.exists()


def test_usage_error(tmp_path):
    assert run_cli(tmp_path, tmp_path).returncode == 1  # valid usage, invalid records
    cmd = [sys.executable, "-B", "-m", "locality.timeline", str(tmp_path)]
    assert subprocess.run(cmd, cwd=ROOT, capture_output=True).returncode == 2


def _cross(before, after, t_cross):
    row = _row(before)
    row[t_cross:] = after
    return row


def test_step_4000_winner_trailing_and_lead(tmp_path):
    tie_at_4000 = _row(0.9)
    tie_at_4000[4] = HALF
    late_tie = _row(0.9)
    late_tie[200] = HALF
    by_ulp = _row(0.9)
    by_ulp[271:] = HALF
    by_ulp[280] = UP  # exact closing mean just above half; float mean rounds to 0.5
    exact_tie = _row(0.7)
    exact_tie[271:] = HALF
    last_behind = _row(0.9)
    last_behind[300] = 0.4
    fresh = {61: {"blind": _cross(0.6, 0.1, 10), "local": _cross(0.3, 0.95, 7),
                  "mean": tie_at_4000},
             62: {"local": late_tie, "mean": by_ulp},
             63: {"mean": exact_tie},
             64: {"mean": last_behind}}
    local, dens = build(tmp_path, fresh_rows=fresh)
    out = run_cli(local, dens)
    assert out.returncode == 0, out.stdout + out.stderr
    data = json.loads(out.stdout)
    runs = {(r["seed"], r["condition"]): r for r in data["runs"]}
    assert len(runs) == 15
    assert [(r["seed"], r["condition"]) for r in data["runs"]] == [
        (s, a) for s in la.SEEDS for a in la.ARMS]

    def check(key, share, winner, trailed, lead):
        r = runs[key]
        assert (r["a_share_at_4000"], r["eventual_winner"], r["winner_trailed_at_4000"],
                r["winner_leads_from_step"]) == (share, winner, trailed, lead), key

    check((61, "blind"), 0.6, "B", True, 10000)
    check((61, "local"), 0.3, "A", True, 7000)
    check((61, "mean"), HALF, "A", False, 5000)  # an exact tie is not trailing
    check((62, "local"), 0.9, "A", False, 201000)
    check((62, "mean"), 0.9, "A", False, None)  # last sample is a tie, not a lead
    check((63, "mean"), 0.7, None, None, None)
    check((64, "mean"), 0.9, "A", False, None)
    check((65, "blind"), 0.2, "B", False, 1000)  # step 0 is the shared tied start
    check((65, "local"), 0.95, "A", False, 1000)
    assert data["trailed_at_4000"] == {"blind": 1, "local": 1, "mean": 0}


def _polylines(svg):
    return re.findall(r'<polyline points="([^"]+)"([^>]*)/>', svg)


def test_svg_content_and_accessibility(matched):
    svg = matched["svg"]
    assert svg.startswith("<svg ") and svg.rstrip().endswith("</svg>")
    assert 'role="img"' in svg and "<title" in svg and "<desc" in svg
    for text in ("local readings", "map average", "no signal", "0%", "50%", "100%",
                 ">0<", "300k", "Median", "five starts"):
        assert text in svg, text
    for bad in ("href", "url(", "@import", "<script", "<image", "clip", chr(0x2014),
                chr(0x2013), "final", str(ROOT)):
        assert bad not in svg, bad
    w, h = map(float, re.search(r'viewBox="0 0 (\S+) (\S+)"', svg).groups())
    lines = _polylines(svg)
    assert len(lines) == 3
    styles = set()
    for points, attrs in lines:
        xy = np.array([p.split(",") for p in points.split()], dtype=float)
        assert xy.shape == (301, 2)
        assert np.all(np.diff(xy[:, 0]) > 0)
        assert xy[:, 0].min() > 0 and xy[:, 0].max() < w
        assert xy[:, 1].min() > 0 and xy[:, 1].max() < h
        styles.add(re.search(r'stroke="([^"]+)"', attrs).group(1))
        styles.add(re.search(r'stroke-dasharray="([^"]+)"', attrs).group(1)
                   if "dasharray" in attrs else "solid")
    assert len(styles) == 6  # three distinct colours and three distinct line styles


def test_svg_plots_median_on_full_vertical_scale(tmp_path):
    rows = {61: {"local": _row(0.0)}, 62: {"local": _row(0.0)}, 63: {"local": _row(1.0)},
            64: {"local": _row(1.0)}, 65: {"local": _row(1.0)}}
    local, dens = build(tmp_path, fresh_rows=rows)
    svg_path = tmp_path / "fig.svg"
    assert run_cli(local, dens, svg_path).returncode == 0
    svg = svg_path.read_text(encoding="utf-8")
    ys = {}
    for points, attrs in _polylines(svg):
        xy = np.array([p.split(",") for p in points.split()], dtype=float)
        ys[re.search(r'data-condition="([^"]+)"', attrs).group(1)] = xy[:, 1]
    tick = {p: float(re.search(rf'data-tick="{p}" y1="([^"]+)"', svg).group(1))
            for p in (0, 50, 100)}
    assert tick[0] > tick[50] > tick[100]
    assert np.all(ys["local"][1:] == tick[100])  # median of 0,0,1,1,1 is 100%
    assert ys["local"][0] == tick[50]  # shared start at exactly half
    assert np.all(ys["blind"][1:] > tick[50]) and np.all(ys["mean"][1:] < tick[50])


def test_output_is_deterministic(matched, tmp_path):
    svg = tmp_path / "again.svg"
    out = run_cli(matched["local"], matched["dens"], svg)
    assert out.stdout == matched["stdout"]
    assert svg.read_text(encoding="utf-8") == matched["svg"]
    data = matched["json"]
    assert chr(0x2014) not in out.stdout and str(ROOT) not in out.stdout
    assert data["conditions"] == {"blind": "no signal", "local": "local readings",
                                  "mean": "map average"}
