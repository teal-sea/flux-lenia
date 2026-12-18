import ast
import json
import subprocess
import sys
from fractions import Fraction
from pathlib import Path

import numpy as np
import pytest

from fixed import recount as rc

ROOT = Path(__file__).resolve().parents[1]
ARMS = ["blind", "live", "fixed"]
GENOME = "c5f81ab67ae9b646e0d21f51684a42d94e1bbe8c73a97fbdc7b68e9acaa2f3cb"
ROW_KEYS = {"seed", "means", "means_exact", "wins", "control", "retained", "lost",
            "live_minus_fixed", "fixed_minus_blind", "lawn_samples", "lawn", "habitat"}
TOP_KEYS = {"errors", "results", "controls", "retained", "lost", "lawns", "verdict"}


def world(root, seed, shares=(0.4, 0.95, 0.95), cover=0.5, food_cv=0.5, meta_edit=None):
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
                steps=300_000, arms=ARMS, gains=[0, 10, 10], thresholds=[0.3, 0.3, 0.3],
                sha256={n: ("a" if n == "initial" else "0") * 64 for n in ["initial", *ARMS]},
                start_sha256=["a" * 64] * 3, max_drift=0.0)
    meta.update(meta_edit or {})
    (d / "meta.json").write_text(json.dumps(meta))
    return d


def records(tmp_path, per_seed=None, **kw):
    per_seed = per_seed or {}
    for seed in range(61, 66):
        world(tmp_path, seed, **{**kw, **per_seed.get(seed, {})})
    return tmp_path


def edit_series(d, fn):
    s = dict(np.load(d / "series.npz"))
    fn(s)
    np.savez(d / "series.npz", **s)


def run_cli(*args):
    return subprocess.run([sys.executable, "-B", "-m", "fixed.recount", *map(str, args)],
                          cwd=ROOT, capture_output=True, text=True)


def test_fixed_sufficient_exact_means_and_differences(tmp_path):
    out = rc.recount(records(tmp_path, shares=(0.25, 0.95, 0.9375)))
    assert out["errors"] == [] and out["verdict"] == "fixed_sufficient"
    assert (out["controls"], out["retained"], out["lost"], out["lawns"]) == (5, 5, 0, 0)
    assert set(out) == TOP_KEYS
    r = out["results"][0]
    assert ROW_KEYS <= set(r)
    assert r["seed"] == 61 and r["means"] == {"blind": 0.25, "live": 0.95, "fixed": 0.9375}
    assert list(r["means"]) == ARMS and list(r["wins"]) == ARMS and list(r["lawn"]) == ARMS
    assert r["means_exact"]["fixed"] == "15/16"
    assert Fraction(r["means_exact"]["live"]) == Fraction(0.95)
    assert r["live_minus_fixed"] == float(Fraction(0.95) - Fraction(15, 16))
    assert Fraction(r["live_minus_fixed_exact"]) == Fraction(0.95) - Fraction(15, 16)
    assert r["fixed_minus_blind"] == 0.6875 and r["fixed_minus_blind_exact"] == "11/16"
    assert r["wins"] == {"blind": "B", "live": "A", "fixed": "A"}
    assert r["control"] and r["retained"] and not r["lost"] and r["outcome"] == "retained"
    assert r["lawn"] == {a: False for a in ARMS} and r["lawn_samples"] == {a: 0 for a in ARMS}
    assert r["habitat"]["fixed"]["cover"] == {"first": 0.5, "last": 0.5, "mean_last30": 0.5}
    assert r["habitat"]["live"]["food_cv"] == {"first": 0.5, "last": 0.5, "mean_last30": 0.5}
    assert [x["seed"] for x in out["results"]] == [61, 62, 63, 64, 65]
    json.dumps(out, allow_nan=False)


def test_updates_matter(tmp_path):
    out = rc.recount(records(tmp_path, shares=(0.4, 0.95, 0.3)))
    assert (out["controls"], out["retained"], out["lost"]) == (5, 0, 5)
    assert out["verdict"] == "updates_matter"
    r = out["results"][4]
    assert r["outcome"] == "lost" and r["wins"]["fixed"] == "B" and r["lost"] is True
    assert Fraction(r["live_minus_fixed_exact"]) == Fraction(0.95) - Fraction(0.3)
    assert Fraction(r["fixed_minus_blind_exact"]) == Fraction(0.3) - Fraction(0.4)


def test_old_locality_labels_absent(tmp_path):
    out = rc.recount(records(tmp_path, shares=(0.4, 0.95, 0.3)))
    text = json.dumps(out)
    for old in ("local_minus_mean", "mean_minus_blind", "local_variation_matters",
                "mean_sufficient", '"local"', '"mean"'):
        assert old not in text


def test_intermediate_win_is_not_a_loss(tmp_path):
    out = rc.recount(records(tmp_path, shares=(0.4, 0.95, 0.7)))
    assert (out["controls"], out["retained"], out["lost"]) == (5, 0, 0)
    assert out["verdict"] == "mixed"
    r = out["results"][0]
    assert r["wins"]["fixed"] == "A" and r["outcome"] == "intermediate"
    assert not r["retained"] and not r["lost"]


def test_fixed_tie_is_intermediate_not_loss(tmp_path):
    # 15 x 0.25 + 15 x 0.75 averages exactly 1/2.
    root = records(tmp_path)
    for seed in range(61, 66):
        edit_series(root / str(seed),
                    lambda s: s["share"].__setitem__((2, slice(271, None)), [0.25, 0.75] * 15))
    out = rc.recount(root)
    r = out["results"][0]
    assert r["means_exact"]["fixed"] == "1/2" and r["wins"]["fixed"] == "tie"
    assert r["outcome"] == "intermediate" and out["lost"] == 0 and out["verdict"] == "mixed"


def test_just_below_half_fixed_is_lost(tmp_path):
    below = float(np.nextafter(0.5, 0.0))
    out = rc.recount(records(tmp_path, shares=(0.4, 0.95, below)))
    assert out["lost"] == 5 and out["verdict"] == "updates_matter"
    assert out["results"][0]["wins"]["fixed"] == "B"


def test_exact_nine_tenths_counts_as_dominance(tmp_path):
    # 12 x 0.75 + 18 x 1.0 averages exactly 9/10, which is below binary64 0.9.
    closing = [0.75] * 12 + [1.0] * 18
    assert Fraction(9, 10) < Fraction(0.9)
    root = records(tmp_path)
    for seed in range(61, 66):
        def f(s):
            s["share"][1, 271:] = closing
            s["share"][2, 271:] = closing
        edit_series(root / str(seed), f)
    out = rc.recount(root)
    assert out["results"][0]["means_exact"]["live"] == "9/10"
    assert out["results"][0]["means_exact"]["fixed"] == "9/10"
    assert out["controls"] == 5 and out["retained"] == 5 and out["verdict"] == "fixed_sufficient"


def test_just_below_nine_tenths_is_not_dominance(tmp_path):
    below = float(np.nextafter(0.9, 0.0))
    out = rc.recount(records(tmp_path, shares=(0.4, 0.95, below)))
    assert out["retained"] == 0 and out["lost"] == 0 and out["verdict"] == "mixed"
    out2 = rc.recount(records(tmp_path / "b", shares=(0.4, below, 0.95)))
    assert out2["controls"] == 0 and out2["verdict"] == "baseline_missing"


def test_only_closing_window_scores(tmp_path):
    # Sample 270 (step 270,000) is outside the window; sample 300 is inside.
    # 0.92 over 30 samples is retained; 29 x 0.92 / 30 is about 0.889 and is not.
    root = records(tmp_path, shares=(0.4, 0.95, 0.92))
    for seed in range(61, 66):
        def f(s):
            s["share"][2, 1:271] = 0.0  # sample 0 stays shared across arms
            s["share"][2, 300] = 0.0
        edit_series(root / str(seed), f)
    out = rc.recount(root)
    r = out["results"][0]
    assert Fraction(r["means_exact"]["fixed"]) == Fraction(0.92) * 29 / 30
    assert out["retained"] == 0 and out["lost"] == 0 and out["verdict"] == "mixed"


def test_blind_at_half_is_not_eligible(tmp_path):
    out = rc.recount(records(tmp_path, shares=(0.5, 0.95, 0.95)))
    assert out["controls"] == 0 and out["retained"] == 0 and out["verdict"] == "baseline_missing"
    assert out["results"][0]["wins"]["blind"] == "tie"
    assert out["results"][0]["outcome"] == "ineligible"


def test_ineligible_losses_are_not_counted(tmp_path):
    out = rc.recount(records(tmp_path, shares=(0.6, 0.95, 0.2)))
    assert (out["controls"], out["retained"], out["lost"]) == (0, 0, 0)
    assert out["verdict"] == "baseline_missing"
    assert out["results"][0]["lost"] is False


def test_three_eligible_is_baseline_missing(tmp_path):
    out = rc.recount(records(tmp_path, shares=(0.4, 0.95, 0.95),
                             per_seed={61: dict(shares=(0.6, 0.95, 0.95)),
                                       62: dict(shares=(0.4, 0.8, 0.95))}))
    assert out["controls"] == 3 and out["retained"] == 3 and out["verdict"] == "baseline_missing"
    assert out["results"][0]["outcome"] == "ineligible"
    assert not out["results"][0]["retained"]


def test_four_retained_with_one_ineligible(tmp_path):
    out = rc.recount(records(tmp_path, per_seed={65: dict(shares=(0.6, 0.95, 0.2))}))
    assert (out["controls"], out["retained"], out["lost"]) == (4, 4, 0)
    assert out["verdict"] == "fixed_sufficient"
    assert out["results"][4]["lost"] is False


def test_four_lost_with_one_retained(tmp_path):
    out = rc.recount(records(tmp_path, shares=(0.4, 0.95, 0.2),
                             per_seed={63: dict(shares=(0.4, 0.95, 0.95))}))
    assert (out["controls"], out["retained"], out["lost"]) == (5, 1, 4)
    assert out["verdict"] == "updates_matter"


def test_split_outcomes_are_mixed(tmp_path):
    out = rc.recount(records(tmp_path, shares=(0.4, 0.95, 0.95),
                             per_seed={61: dict(shares=(0.4, 0.95, 0.2)),
                                       62: dict(shares=(0.4, 0.95, 0.2))}))
    assert (out["controls"], out["retained"], out["lost"]) == (5, 3, 2)
    assert out["verdict"] == "mixed"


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
    assert r["lawn_samples"] == {"blind": 24, "live": 0, "fixed": 30}
    assert r["lawn"] == {"blind": True, "live": False, "fixed": True}
    assert out["results"][3]["lawn_samples"]["live"] == 23
    assert out["results"][3]["lawn"]["live"] is False
    assert out["lawns"] == 1 and out["verdict"] == "fixed_sufficient"
    assert r["habitat"]["fixed"]["cover"]["last"] == 1.0


def test_lawn_ignores_samples_before_closing_window(tmp_path):
    root = records(tmp_path)
    edit_series(root / "61", lambda s: s["cover"][:, :271].__setitem__(..., 1.0))
    out = rc.recount(root)
    r = out["results"][0]
    assert r["lawn_samples"] == {a: 0 for a in ARMS} and out["lawns"] == 0
    assert r["habitat"]["blind"]["cover"]["first"] == 1.0
    assert r["habitat"]["blind"]["cover"]["last"] == 0.5


def test_exact_mean_not_float_sum():
    v = np.array([0.1] * 10 + [0.7] * 20)
    assert rc.exact_mean(v) == sum(map(Fraction, v)) / 30


def test_source_uses_only_stdlib_and_numpy():
    tree = ast.parse((ROOT / "fixed" / "recount.py").read_text())
    mods = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            mods |= {a.name.split(".")[0] for a in node.names}
        elif isinstance(node, ast.ImportFrom):
            assert node.level == 0, "relative import"
            mods.add(node.module.split(".")[0])
    assert mods <= {"__future__", "json", "math", "sys", "fractions", "pathlib", "numpy"}
    text = (ROOT / "fixed" / "recount.py").read_text()
    for banned in ("audit", "engine", "jax", "modal", "reversal", "locality", "density"):
        assert f"import {banned}" not in text and f"from {banned}" not in text


def test_cli_success(tmp_path):
    root = records(tmp_path)
    p = run_cli(root)
    assert p.returncode == 0, p.stderr
    out = json.loads(p.stdout)
    assert set(out) == TOP_KEYS and out["verdict"] == "fixed_sufficient"


def test_cli_output_is_strict_json(tmp_path):
    # Strict JSON output: no NaN or Infinity tokens on a valid return.
    p = run_cli(records(tmp_path))
    assert "NaN" not in p.stdout and "Infinity" not in p.stdout


DAMAGE = ["missing_seed", "extra_seed", "stray_top_file", "nan", "short_t", "four_arms",
          "bad_t", "meta", "extra_file", "missing_file", "symlink_file", "body", "food",
          "share", "cover", "drift", "series_drift", "start_differs", "extra_key",
          "int_share", "meta_nan", "inf_food_cv", "negative_food_cv", "hybrid", "int_t",
          "locality_arm_file"]


@pytest.mark.parametrize("damage", DAMAGE)
def test_invalid_data_nonzero(tmp_path, damage):
    root = records(tmp_path)
    d = root / "62"
    s = dict(np.load(d / "series.npz"))
    m = json.loads((d / "meta.json").read_text())
    if damage == "missing_seed":
        for p in (root / "65").iterdir():
            p.unlink()
        (root / "65").rmdir()
    elif damage == "extra_seed":
        world(root, 66)
    elif damage == "stray_top_file":
        (root / "check.json").write_text("{}")
    elif damage == "nan":
        s["share"][1, 5] = np.nan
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
        m["gains"] = [0, 10, 0]
    elif damage == "extra_file":
        (d / "notes.txt").write_text("x")
    elif damage == "missing_file":
        (d / "fixed.npz").unlink()
    elif damage == "locality_arm_file":
        (d / "fixed.npz").rename(d / "mean.npz")
    elif damage == "symlink_file":
        (d / "fixed.npz").unlink()
        (d / "fixed.npz").symlink_to(d / "live.npz")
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
        s["food"][1, 150] = 1.0 + 1e-9
    elif damage == "start_differs":
        s["share"][2, 0] = 0.25
    elif damage == "extra_key":
        s["extra"] = s["share"]
    elif damage == "int_share":
        s["share"] = (s["share"] > 0.5).astype(np.int64)
    elif damage == "meta_nan":
        m["max_drift"] = float("nan")
    np.savez(d / "series.npz", **s)
    (d / "meta.json").write_text(json.dumps(m))
    out = rc.recount(root)
    assert out["verdict"] == "invalid" and out["errors"]
    assert out["controls"] is None and out["retained"] is None and out["lost"] is None
    assert out["lawns"] is None and set(out) == TOP_KEYS
    p = run_cli(root)
    assert p.returncode == 1 and json.loads(p.stdout)["verdict"] == "invalid"


def test_missing_records_directory_is_invalid(tmp_path):
    out = rc.recount(tmp_path / "absent")
    assert out["verdict"] == "invalid" and out["errors"]
    p = run_cli(tmp_path / "absent")
    assert p.returncode == 1 and json.loads(p.stdout)["verdict"] == "invalid"


@pytest.mark.parametrize("edit", [
    dict(start_sha256={n: "a" * 64 for n in ARMS}),
    dict(start_sha256=["a" * 64] * 4),
    dict(start_sha256=["a" * 64] * 2),
    dict(start_sha256=["a" * 64] * 2 + ["b" * 64]),
    dict(start_sha256=["b" * 64] * 3),
    dict(start_sha256=["A" * 64] * 3),
    dict(sha256={n: "xyz" for n in ["initial", *ARMS]}),
    dict(sha256={n: "a" * 64 for n in ["initial", "blind", "local", "mean"]}),
    dict(sha256={n: "a" * 64 for n in ["initial", "normal_off", "normal_on", "free_off"]}),
    dict(sha256={n: "a" * 64 for n in ARMS}),
    dict(sha256=["a" * 64] * 4),
    dict(gains=[False, 10, 10]),
    dict(gains=[0, 10, 10, 10]),
    dict(gains=[0, 10, 0]),
    dict(gains=[0, 10.0, 10]),
    dict(thresholds=[0.3, 0.3, 0]),
    dict(thresholds=[0.3, 0.3, 0.3, 0.3]),
    dict(arms=["blind", "fixed", "live"]),
    dict(arms=["blind", "local", "mean"]),
    dict(arms=["normal_off", "normal_on", "free_off", "free_on"]),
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
    for k in ("seed", "arms", "gains", "thresholds", "sha256", "start_sha256", "max_drift"):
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


def test_meta_drift_at_bound_and_rounded_series_drift_accepted(tmp_path):
    d = world(tmp_path, 61, meta_edit=dict(max_drift=1e-12))
    edit_series(d, lambda s: s["food"][1, 150:].__setitem__(..., 1.0 + 4.4e-16))
    assert rc.load(d, 61)["share"].shape == (3, 301)


def test_zero_food_cv_and_zero_food_accepted(tmp_path):
    # food_cv is defined as zero when all food is zero; food is a nonnegative resource.
    d = world(tmp_path, 61, food_cv=0.0)
    edit_series(d, lambda s: (s["food"].__setitem__(..., 0.0),
                              s["body"].__setitem__(..., 2.0)))
    assert rc.load(d, 61)["food"].max() == 0.0


def test_duplicate_meta_key_rejected(tmp_path):
    d = world(tmp_path, 61)
    text = (d / "meta.json").read_text()
    (d / "meta.json").write_text(text[:-1] + ', "seed": 61}')
    with pytest.raises(ValueError):
        rc.load(d, 61)


def test_usage_error_is_invalid(capsys):
    assert rc.main([]) == 1
    out = json.loads(capsys.readouterr().out)
    assert out["verdict"] == "invalid" and set(out) == TOP_KEYS
    assert out["errors"] == ["usage: python -B -m fixed.recount OUT/records"]
    assert rc.main(["a", "b"]) == 1
    capsys.readouterr()
