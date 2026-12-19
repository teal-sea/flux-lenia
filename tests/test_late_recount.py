import ast
import json
import subprocess
import sys
import zipfile
from fractions import Fraction
from pathlib import Path

import numpy as np
import pytest

from late import recount as rc

ROOT = Path(__file__).resolve().parents[1]
ARMS = ["live", "fixed", "late"]
SEEDS = [61, 62, 63, 64, 65]
GENOME = "c5f81ab67ae9b646e0d21f51684a42d94e1bbe8c73a97fbdc7b68e9acaa2f3cb"
ROW_KEYS = {"seed", "means", "means_exact", "wins", "dominant", "paired", "rescue",
            "regression", "late_minus_fixed", "live_minus_late", "lawn_samples", "lawn",
            "habitat"}
TOP_KEYS = {"errors", "results", "live_count", "fixed_count", "late_count", "paired",
            "rescues", "regressions", "lawns", "verdict"}
COUNTS = ("live_count", "fixed_count", "late_count", "paired", "rescues", "regressions")
HI, LO = 0.95, 0.3


def world(root, seed, shares=(HI, HI, HI), cover=0.5, food_cv=0.5, meta_edit=None):
    """Synthetic record with a seed label only; arrays are made up, not study data."""
    d = root / str(seed)
    d.mkdir(parents=True)
    for n in ["initial", *ARMS]:
        (d / f"{n}.npz").write_bytes(b"x")
    s = {k: np.full((3, 301), v, dtype=np.float64) for k, v in
         dict(share=0.5, hybrid=0.0, body=1.0, food=1.0, cover=cover, food_cv=food_cv).items()}
    for i, v in enumerate(shares):
        s["share"][i, 271:] = v
    np.savez(d / "series.npz", t=np.arange(0, 300_001, 1000, dtype=np.int64), **s)
    meta = dict(seed=seed, species="SPECIES_001_OSCILLIS", genome_sha256=GENOME,
                steps=300_000, arms=ARMS, gains=[10, 10, 10], thresholds=[0.3, 0.3, 0.3],
                sha256={n: ("a" if n == "initial" else "0") * 64 for n in ["initial", *ARMS]},
                start_sha256=["a" * 64] * 3, max_drift=0.0)
    meta.update(meta_edit or {})
    (d / "meta.json").write_text(json.dumps(meta))
    return d


def records(tmp_path, per_seed=None, **kw):
    per_seed = per_seed or {}
    for seed in SEEDS:
        world(tmp_path, seed, **{**kw, **per_seed.get(seed, {})})
    return tmp_path


def by_arm(live, fixed, late):
    """Per-seed shares from sets of dominant seeds; the rest sit at LO (a B win)."""
    return {s: dict(shares=tuple(HI if s in g else LO for g in (live, fixed, late)))
            for s in SEEDS}


def edit_series(d, fn):
    s = dict(np.load(d / "series.npz"))
    fn(s)
    np.savez(d / "series.npz", **s)


def counts(out):
    return tuple(out[k] for k in COUNTS)


def run_cli(*args):
    return subprocess.run([sys.executable, "-B", "-m", "late.recount", *map(str, args)],
                          cwd=ROOT, capture_output=True, text=True)


# Verdicts ---------------------------------------------------------------------------


def test_late_sufficient_exact_means_and_differences(tmp_path):
    out = rc.recount(records(tmp_path, shares=(HI, LO, 0.9375)))
    assert out["errors"] == [] and out["verdict"] == "late_sufficient"
    assert set(out) == TOP_KEYS
    assert counts(out) == (5, 0, 5, 5, 5, 0) and out["lawns"] == 0
    r = out["results"][0]
    assert set(r) >= ROW_KEYS
    assert r["seed"] == 61 and r["means"] == {"live": HI, "fixed": LO, "late": 0.9375}
    for k in ("means", "means_exact", "wins", "dominant", "lawn", "lawn_samples", "habitat"):
        assert list(r[k]) == ARMS, k
    assert r["means_exact"]["late"] == "15/16"
    assert Fraction(r["means_exact"]["live"]) == Fraction(HI)
    assert Fraction(r["means_exact"]["fixed"]) == Fraction(LO)
    assert r["wins"] == {"live": "A", "fixed": "B", "late": "A"}
    assert r["dominant"] == {"live": True, "fixed": False, "late": True}
    assert r["paired"] is True and r["rescue"] is True and r["regression"] is False
    assert r["late_minus_fixed"] == float(Fraction(15, 16) - Fraction(LO))
    assert Fraction(r["late_minus_fixed_exact"]) == Fraction(15, 16) - Fraction(LO)
    assert r["live_minus_late"] == float(Fraction(HI) - Fraction(15, 16))
    assert Fraction(r["live_minus_late_exact"]) == Fraction(HI) - Fraction(15, 16)
    assert r["lawn"] == {a: False for a in ARMS} and r["lawn_samples"] == {a: 0 for a in ARMS}
    assert r["habitat"]["late"]["cover"] == {"first": 0.5, "last": 0.5, "mean_last30": 0.5}
    assert r["habitat"]["live"]["food_cv"] == {"first": 0.5, "last": 0.5, "mean_last30": 0.5}
    assert [x["seed"] for x in out["results"]] == SEEDS
    json.dumps(out, allow_nan=False)


def test_both_constants(tmp_path):
    out = rc.recount(records(tmp_path))
    assert out["verdict"] == "both_constants" and counts(out) == (5, 5, 5, 5, 0, 0)
    r = out["results"][2]
    assert r["paired"] and not r["rescue"] and not r["regression"]


def test_initial_only_with_regressions(tmp_path):
    out = rc.recount(records(tmp_path, shares=(HI, HI, LO)))
    assert out["verdict"] == "initial_only" and counts(out) == (5, 5, 0, 0, 0, 5)
    r = out["results"][4]
    assert r["regression"] is True and r["rescue"] is False and r["paired"] is False
    assert Fraction(r["late_minus_fixed_exact"]) == Fraction(LO) - Fraction(HI)
    assert Fraction(r["live_minus_late_exact"]) == Fraction(HI) - Fraction(LO)


def test_live_only(tmp_path):
    out = rc.recount(records(tmp_path, shares=(HI, LO, LO)))
    assert out["verdict"] == "live_only" and counts(out) == (5, 0, 0, 0, 0, 0)


def test_baseline_missing_precedes_constants(tmp_path):
    # Both constants dominate everywhere, but live does not: baseline comes first.
    out = rc.recount(records(tmp_path, shares=(0.8, HI, HI)))
    assert out["verdict"] == "baseline_missing" and counts(out) == (0, 5, 5, 0, 0, 0)
    assert out["results"][0]["wins"]["live"] == "A"
    assert out["results"][0]["dominant"]["live"] is False


def test_three_live_is_baseline_missing_four_is_enough(tmp_path):
    out = rc.recount(records(tmp_path, per_seed=by_arm({61, 62, 63}, set(SEEDS), set(SEEDS))))
    assert out["verdict"] == "baseline_missing" and out["live_count"] == 3
    out = rc.recount(records(tmp_path / "b",
                             per_seed=by_arm({61, 62, 63, 64}, set(SEEDS), set(SEEDS))))
    assert out["verdict"] == "both_constants" and out["live_count"] == 4


def test_late_sufficient_when_sets_of_four_differ(tmp_path):
    # L on 61-64, T on 62-65, F on 63 only: thresholds hold, intersection is three.
    out = rc.recount(records(tmp_path, per_seed=by_arm({61, 62, 63, 64}, {63},
                                                       {62, 63, 64, 65})))
    assert out["verdict"] == "late_sufficient"
    assert counts(out) == (4, 1, 4, 3, 2, 0)
    rows = out["results"]
    assert [r["paired"] for r in rows] == [False, True, True, True, False]
    assert [r["rescue"] for r in rows] == [False, True, False, True, False]
    assert not any(r["regression"] for r in rows)
    # 65 has T without L: counted in late_count, never a rescue.
    assert rows[4]["dominant"] == {"live": False, "fixed": False, "late": True}


def test_both_constants_when_sets_of_four_differ(tmp_path):
    # F on 61-64 and T on 62-65 under full live dominance: one rescue, one regression.
    out = rc.recount(records(tmp_path, per_seed=by_arm(set(SEEDS), {61, 62, 63, 64},
                                                       {62, 63, 64, 65})))
    assert out["verdict"] == "both_constants"
    assert counts(out) == (5, 4, 4, 4, 1, 1)
    rows = out["results"]
    assert [r["rescue"] for r in rows] == [False, False, False, False, True]
    assert [r["regression"] for r in rows] == [True, False, False, False, False]


def test_initial_only_when_sets_of_four_differ(tmp_path):
    # L on 61-64, F on 62-65, T on 61-63. 65 has F without L: not a regression.
    out = rc.recount(records(tmp_path, per_seed=by_arm({61, 62, 63, 64}, {62, 63, 64, 65},
                                                       {61, 62, 63})))
    assert out["verdict"] == "initial_only"
    assert counts(out) == (4, 4, 3, 3, 1, 1)
    rows = out["results"]
    assert [r["rescue"] for r in rows] == [True, False, False, False, False]
    assert [r["regression"] for r in rows] == [False, False, False, True, False]


def test_live_only_with_three_each(tmp_path):
    out = rc.recount(records(tmp_path, per_seed=by_arm(set(SEEDS), {61, 62, 63},
                                                       {63, 64, 65})))
    assert out["verdict"] == "live_only"
    assert counts(out) == (5, 3, 3, 3, 2, 2)


def test_late_on_worlds_without_live_still_counts_for_threshold(tmp_path):
    # T reaches four only by including a world without L; counts span all five worlds.
    out = rc.recount(records(tmp_path, per_seed=by_arm({61, 62, 63, 64}, set(),
                                                       {62, 63, 64, 65})))
    assert out["late_count"] == 4 and out["paired"] == 3
    assert out["verdict"] == "late_sufficient"


def test_old_fixed_labels_absent(tmp_path):
    out = rc.recount(records(tmp_path, shares=(HI, LO, HI)))
    text = json.dumps(out)
    for old in ("blind", "control", "retained", "lost", "outcome", "fixed_sufficient",
                "updates_matter", "mixed", "live_minus_fixed", "fixed_minus_blind"):
        assert old not in text


# Boundaries -------------------------------------------------------------------------


def test_late_tie_is_neither_win(tmp_path):
    # 15 x 0.25 + 15 x 0.75 averages exactly 1/2.
    root = records(tmp_path)
    for seed in SEEDS:
        edit_series(root / str(seed),
                    lambda s: s["share"].__setitem__((2, slice(271, None)), [0.25, 0.75] * 15))
    out = rc.recount(root)
    r = out["results"][0]
    assert r["means_exact"]["late"] == "1/2" and r["wins"]["late"] == "tie"
    assert r["dominant"]["late"] is False and r["regression"] is True
    assert out["verdict"] == "initial_only"


def test_half_neighbours_win_a_and_b(tmp_path):
    below, above = float(np.nextafter(0.5, 0.0)), float(np.nextafter(0.5, 1.0))
    out = rc.recount(records(tmp_path, shares=(HI, below, above)))
    assert out["results"][0]["wins"] == {"live": "A", "fixed": "B", "late": "A"}
    assert out["verdict"] == "live_only"


def test_exact_nine_tenths_counts_as_dominance(tmp_path):
    # 12 x 0.75 + 18 x 1.0 averages exactly 9/10, which is below binary64 0.9.
    closing = [0.75] * 12 + [1.0] * 18
    assert Fraction(9, 10) < Fraction(0.9)
    root = records(tmp_path, shares=(HI, LO, HI))
    for seed in SEEDS:
        def f(s):
            s["share"][0, 271:] = closing
            s["share"][2, 271:] = closing
        edit_series(root / str(seed), f)
    out = rc.recount(root)
    assert out["results"][0]["means_exact"]["live"] == "9/10"
    assert out["results"][0]["means_exact"]["late"] == "9/10"
    assert counts(out) == (5, 0, 5, 5, 5, 0) and out["verdict"] == "late_sufficient"


def test_just_below_nine_tenths_is_not_dominance(tmp_path):
    below = float(np.nextafter(0.9, 0.0))
    out = rc.recount(records(tmp_path, shares=(HI, LO, below)))
    assert out["late_count"] == 0 and out["verdict"] == "live_only"
    assert out["results"][0]["wins"]["late"] == "A"
    out2 = rc.recount(records(tmp_path / "b", shares=(below, HI, HI)))
    assert out2["live_count"] == 0 and out2["verdict"] == "baseline_missing"
    out3 = rc.recount(records(tmp_path / "c", shares=(HI, below, HI)))
    assert out3["fixed_count"] == 0 and out3["verdict"] == "late_sufficient"


def test_only_closing_window_scores(tmp_path):
    # Sample 270 (step 270,000) is outside the window; sample 300 is inside.
    # 0.92 over 30 samples is dominant; 29 x 0.92 / 30 is about 0.889 and is not.
    root = records(tmp_path, shares=(HI, LO, 0.92))
    for seed in SEEDS:
        def f(s):
            s["share"][2, 1:271] = 1.0  # sample 0 stays shared across arms
            s["share"][2, 300] = 0.0
        edit_series(root / str(seed), f)
    out = rc.recount(root)
    r = out["results"][0]
    assert Fraction(r["means_exact"]["late"]) == Fraction(0.92) * 29 / 30
    assert out["late_count"] == 0 and out["verdict"] == "live_only"


def test_exact_mean_not_float_sum():
    v = np.array([0.1] * 10 + [0.7] * 20)
    assert rc.exact_mean(v) == sum(map(Fraction, v)) / 30
    assert rc.exact_mean(v) != Fraction(float(np.sum(v)) / 30)


# Habitat diagnostics ----------------------------------------------------------------


def test_lawn_is_secondary_and_counts_worlds_once(tmp_path):
    root = records(tmp_path)

    def f(s):
        s["cover"][0, 271:283] = 0.95
        s["food_cv"][0, 283:295] = 0.05
        s["cover"][2, 271:] = 1.0
    edit_series(root / "63", f)
    edit_series(root / "64", lambda s: s["cover"][1, 271:294].__setitem__(..., 1.0))
    out = rc.recount(root)
    r = out["results"][2]
    assert r["lawn_samples"] == {"live": 24, "fixed": 0, "late": 30}
    assert r["lawn"] == {"live": True, "fixed": False, "late": True}
    assert out["results"][3]["lawn_samples"]["fixed"] == 23
    assert out["results"][3]["lawn"]["fixed"] is False
    assert out["lawns"] == 1 and out["verdict"] == "both_constants"
    assert r["habitat"]["late"]["cover"]["last"] == 1.0


def test_lawn_ignores_samples_before_closing_window(tmp_path):
    root = records(tmp_path)
    edit_series(root / "61", lambda s: s["cover"][:, :271].__setitem__(..., 1.0))
    out = rc.recount(root)
    r = out["results"][0]
    assert r["lawn_samples"] == {a: 0 for a in ARMS} and out["lawns"] == 0
    assert r["habitat"]["live"]["cover"]["first"] == 1.0
    assert r["habitat"]["live"]["cover"]["last"] == 0.5


# Sources and CLI --------------------------------------------------------------------


def test_source_uses_only_stdlib_and_numpy():
    text = (ROOT / "late" / "recount.py").read_text()
    mods = set()
    for node in ast.walk(ast.parse(text)):
        if isinstance(node, ast.Import):
            mods |= {a.name.split(".")[0] for a in node.names}
        elif isinstance(node, ast.ImportFrom):
            assert node.level == 0, "relative import"
            mods.add(node.module.split(".")[0])
    assert mods <= {"__future__", "json", "math", "sys", "zipfile", "fractions", "pathlib",
                    "numpy"}
    for banned in ("audit", "engine", "jax", "modal", "reversal", "locality", "density",
                   "fixed", "late", "batch"):
        assert f"import {banned}" not in text and f"from {banned}" not in text
    assert chr(0x2014) not in text and text.isascii()


def test_cli_success(tmp_path):
    p = run_cli(records(tmp_path, shares=(HI, LO, HI)))
    assert p.returncode == 0, p.stderr
    out = json.loads(p.stdout)
    assert set(out) == TOP_KEYS and out["verdict"] == "late_sufficient"
    assert "NaN" not in p.stdout and "Infinity" not in p.stdout


def test_usage_error_is_invalid(capsys):
    assert rc.main([]) == 1
    out = json.loads(capsys.readouterr().out)
    assert out["verdict"] == "invalid" and set(out) == TOP_KEYS
    assert out["errors"] == ["usage: python -B -m late.recount OUT/records"]
    assert all(out[k] is None for k in (*COUNTS, "lawns")) and out["results"] == []
    assert rc.main(["a", "b"]) == 1
    capsys.readouterr()


# Invalid data -----------------------------------------------------------------------


DAMAGE = ["missing_seed", "extra_seed", "stray_top_file", "nan", "short_t", "four_arms",
          "bad_t", "meta", "extra_file", "missing_file", "symlink_file", "body", "food",
          "share", "cover", "drift", "series_drift", "start_differs", "extra_key",
          "int_share", "meta_nan", "inf_food_cv", "negative_food_cv", "hybrid", "int_t",
          "blind_arm_file", "fixed_arm_order", "bad_zip", "empty_series", "not_zip",
          "meta_garbage", "meta_bytes", "series_dir", "pickled_key"]


@pytest.mark.parametrize("damage", DAMAGE)
def test_invalid_data_nonzero(tmp_path, damage):
    root = records(tmp_path)
    d = root / "62"
    s = dict(np.load(d / "series.npz"))
    m = json.loads((d / "meta.json").read_text())
    series, meta_text = None, None
    if damage == "missing_seed":
        for p in (root / "65").iterdir():
            p.unlink()
        (root / "65").rmdir()
    elif damage == "extra_seed":
        world(root, 66)
    elif damage == "stray_top_file":
        (root / "check.json").write_text("{}")
    elif damage == "nan":
        s["share"][2, 5] = np.nan
    elif damage == "short_t":
        s = {k: v[..., :300] for k, v in s.items()}
    elif damage == "four_arms":
        s = {k: (v if k == "t" else np.vstack([v, v[:1]])) for k, v in s.items()}
    elif damage == "bad_t":
        s["t"] = s["t"].copy()
        s["t"][-1] = 299_999
    elif damage == "int_t":
        s["t"] = s["t"].astype(np.int32)
    elif damage == "meta":
        m["gains"] = [0, 10, 10]
    elif damage == "fixed_arm_order":
        m["arms"] = ["blind", "live", "fixed"]
    elif damage == "extra_file":
        (d / "notes.txt").write_text("x")
    elif damage == "missing_file":
        (d / "late.npz").unlink()
    elif damage == "blind_arm_file":
        (d / "late.npz").rename(d / "blind.npz")
    elif damage == "symlink_file":
        (d / "late.npz").unlink()
        (d / "late.npz").symlink_to(d / "live.npz")
    elif damage == "series_dir":
        (d / "series.npz").unlink()
        (d / "series.npz").mkdir()
    elif damage == "body":
        s["body"][0, 9] = 0.0
    elif damage == "food":
        s["food"][2, 9] = -1e-300
    elif damage == "share":
        s["share"][2, 300] = 1.0000000000000002
    elif damage == "hybrid":
        s["hybrid"][1, 300] = -1e-300
    elif damage == "cover":
        s["cover"][1, 3] = -0.1
    elif damage == "inf_food_cv":
        s["food_cv"][2, 280] = np.inf
    elif damage == "negative_food_cv":
        s["food_cv"][2, 280] = -1e-300
    elif damage == "drift":
        m["max_drift"] = 2e-12
    elif damage == "series_drift":
        s["food"][2, 150] = 1.0 + 1e-9
    elif damage == "start_differs":
        s["share"][2, 0] = 0.25
    elif damage == "extra_key":
        s["extra"] = s["share"]
    elif damage == "pickled_key":
        s["share"] = s["share"].astype(object)
    elif damage == "int_share":
        s["share"] = (s["share"] > 0.5).astype(np.int64)
    elif damage == "meta_nan":
        m["max_drift"] = float("nan")
    elif damage == "bad_zip":
        # Zip signature followed by junk: numpy hands this to zipfile, which raises.
        series = b"PK\x03\x04" + b"\x00" * 64
        bad = tmp_path / "probe.npz"
        bad.write_bytes(series)
        with pytest.raises(zipfile.BadZipFile):
            np.load(bad, allow_pickle=False)
        bad.unlink()
    elif damage == "empty_series":
        series = b""
    elif damage == "not_zip":
        series = b"not an archive"
    elif damage == "meta_garbage":
        meta_text = b"{"
    elif damage == "meta_bytes":
        meta_text = b"\xff\xfe\x00"
    if damage not in ("missing_seed", "series_dir"):
        if series is None:
            np.savez(d / "series.npz", **s)
        else:
            (d / "series.npz").write_bytes(series)
        if meta_text is None:
            (d / "meta.json").write_text(json.dumps(m))
        else:
            (d / "meta.json").write_bytes(meta_text)
    out = rc.recount(root)
    assert out["verdict"] == "invalid" and out["errors"]
    assert all(out[k] is None for k in (*COUNTS, "lawns")) and set(out) == TOP_KEYS
    p = run_cli(root)
    assert p.returncode == 1 and json.loads(p.stdout)["verdict"] == "invalid"
    assert "Traceback" not in p.stderr


def test_missing_records_directory_is_invalid(tmp_path):
    out = rc.recount(tmp_path / "absent")
    assert out["verdict"] == "invalid" and out["errors"]
    p = run_cli(tmp_path / "absent")
    assert p.returncode == 1 and json.loads(p.stdout)["verdict"] == "invalid"


def test_symlinked_records_directory_is_invalid(tmp_path):
    real = records(tmp_path / "real")
    (tmp_path / "link").symlink_to(real)
    assert rc.recount(tmp_path / "link")["verdict"] == "invalid"


@pytest.mark.parametrize("edit", [
    dict(start_sha256={n: "a" * 64 for n in ARMS}),
    dict(start_sha256=["a" * 64] * 4),
    dict(start_sha256=["a" * 64] * 2),
    dict(start_sha256=["a" * 64] * 2 + ["b" * 64]),
    dict(start_sha256=["b" * 64] * 3),
    dict(start_sha256=["A" * 64] * 3),
    dict(sha256={n: "xyz" for n in ["initial", *ARMS]}),
    dict(sha256={n: "a" * 64 for n in ["initial", "blind", "live", "fixed"]}),
    dict(sha256={n: "a" * 64 for n in ARMS}),
    dict(sha256=["a" * 64] * 4),
    dict(gains=[0, 10, 10]),
    dict(gains=[True, 10, 10]),
    dict(gains=[10, 10, 10, 10]),
    dict(gains=[10, 10, 0]),
    dict(gains=[10, 10, 10.0]),
    dict(thresholds=[0.3, 0.3, 0]),
    dict(thresholds=[0.3, 0.3, 0.3, 0.3]),
    dict(arms=["blind", "live", "fixed"]),
    dict(arms=["live", "late", "fixed"]),
    dict(arms=["fixed", "live", "late"]),
    dict(arms=["live", "fixed", "late", "blind"]),
    dict(seed=62),
    dict(seed=True),
    dict(seed="61"),
    dict(steps=300_000.0),
    dict(steps=299_000),
    dict(species="SPECIES_002"),
    dict(genome_sha256="0" * 64),
    dict(max_drift=-0.0 - 1e-15),
    dict(max_drift=0),
    dict(max_drift=1.0000000000000002e-12),
])
def test_malformed_meta_rejected(tmp_path, edit):
    d = world(tmp_path, 61, meta_edit=edit)
    with pytest.raises(ValueError):
        rc.load(d, 61)


def test_meta_missing_field_rejected(tmp_path):
    for k in ("seed", "species", "genome_sha256", "steps", "arms", "gains", "thresholds",
              "sha256", "start_sha256", "max_drift"):
        d = world(tmp_path / k, 61)
        m = json.loads((d / "meta.json").read_text())
        del m[k]
        (d / "meta.json").write_text(json.dumps(m))
        with pytest.raises(ValueError):
            rc.load(d, 61)


def test_meta_not_object_rejected(tmp_path):
    d = world(tmp_path, 61)
    (d / "meta.json").write_text("[]")
    with pytest.raises(ValueError):
        rc.load(d, 61)


def test_duplicate_meta_key_rejected(tmp_path):
    d = world(tmp_path, 61)
    text = (d / "meta.json").read_text()
    (d / "meta.json").write_text(text[:-1] + ', "seed": 61}')
    with pytest.raises(ValueError):
        rc.load(d, 61)


def test_meta_drift_at_bound_and_rounded_series_drift_accepted(tmp_path):
    d = world(tmp_path, 61, meta_edit=dict(max_drift=1e-12))
    edit_series(d, lambda s: s["food"][2, 150:].__setitem__(..., 1.0 + 4.4e-16))
    assert rc.load(d, 61)["share"].shape == (3, 301)


def test_zero_food_cv_and_zero_food_accepted(tmp_path):
    # food_cv is defined as zero when all food is zero; food is a nonnegative resource.
    d = world(tmp_path, 61, food_cv=0.0)
    edit_series(d, lambda s: (s["food"].__setitem__(..., 0.0),
                              s["body"].__setitem__(..., 2.0)))
    assert rc.load(d, 61)["food"].max() == 0.0
