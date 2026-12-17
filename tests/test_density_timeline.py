import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

from density import timeline as tl

ROOT = Path(__file__).resolve().parents[1]
RECORDS = ROOT / "density/results/modal-61-65/records"


@pytest.fixture(scope="module")
def summary():
    return tl.summarize(RECORDS)


def test_common_uniform_food_time_is_4000_not_start(summary):
    assert summary["common_flat_step"] == 4000
    assert len(summary["runs"]) == 20
    assert summary["normal_on_behind_at_common"] == 5
    assert summary["normal_on_eventual_wins"] == 5


def test_eventual_winner_was_strictly_behind_at_common_time(summary):
    assert summary["normal_winner_behind_at_common"] == 10
    assert summary["free_winner_behind_at_common"] == 0


def test_winner_uses_exact_last30_mean_and_strict_half():
    half = 0.5
    up, down = np.nextafter(half, 1.0), np.nextafter(half, 0.0)
    a_by_ulp = np.array([half, up])  # exact mean is above half; float() rounds to 0.5
    assert float(tl.audit.finish(a_by_ulp)) == 0.5
    assert tl.eventual_winner(a_by_ulp) == "A"
    assert tl.eventual_winner(np.array([half, down])) == "B"
    assert tl.eventual_winner(np.array([half, half])) is None
    assert tl.winner_behind(down, a_by_ulp) is True
    assert tl.winner_behind(half, a_by_ulp) is False
    assert tl.winner_behind(up, np.array([half, down])) is True
    assert tl.winner_behind(half, np.array([half, down])) is False
    assert tl.winner_behind(down, np.array([half, half])) is False


def test_no_penalty_runs_stay_near_tie_after_common_time(summary):
    free = [r for r in summary["runs"] if r["arm"].startswith("free")]
    assert len(free) == 10 and all(r["flat_step"] <= 4000 for r in free)
    assert summary["free_max_range_pp"] == max(r["range_after_common_pp"] for r in free)
    assert 0.229 < summary["free_max_range_pp"] < 0.23
    lo, hi = summary["normal_abs_change_pp"]
    assert 20 < lo <= hi


def test_guard_no_persistent_uniform_suffix():
    cv = np.zeros((2, 301))
    cv[1, -1] = 0.06
    with pytest.raises(ValueError, match="persistent"):
        tl.common_index(cv)
    with pytest.raises(ValueError, match="invalid records"):
        tl.summarize(ROOT / "no-such-records")


def test_cli_json_and_deterministic_svg(tmp_path):
    cmd = [sys.executable, "-B", "-m", "density.timeline", str(RECORDS)]
    out = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, check=True)
    assert json.loads(out.stdout)["common_flat_step"] == 4000
    assert list(tmp_path.iterdir()) == []
    svgs = []
    for name in ("a.svg", "b.svg"):
        subprocess.run(cmd + ["--svg", str(tmp_path / name)], cwd=ROOT, check=True,
                       capture_output=True)
        svgs.append((tmp_path / name).read_text())
    assert svgs[0] == svgs[1]
    assert svgs[0] == (ROOT / "density/results/modal-61-65/timeline.svg").read_text()
    for text in ("OSCILLIS: what happens when thin patches can feed?", "Original feeding rule",
                 "No low-density penalty", "Median share across five starts, sampled every "
                 "1,000 steps.", "A’s share of body mass", "sensing off", "sensing on"):
        assert text in svgs[0]
    for text in ("ties", "tie<", "landslide", "decides", "uniform"):
        assert text not in svgs[0]
    assert "<script" not in svgs[0] and "href" not in svgs[0] and "@import" not in svgs[0]
