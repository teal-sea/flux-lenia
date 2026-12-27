import hashlib
import json
from dataclasses import replace
from unittest.mock import Mock

import jax
import numpy as np
from PIL import Image
import pytest

from climate import run as climate
from dragnet import confirm as c
from engine import neural_field as nf


@pytest.fixture(scope="module")
def small():
    # Keep the real brain and founders, but shrink the torus for single-core tests.
    r = climate._build(904)
    r.cfg = replace(r.cfg, size=16)
    r.w = nf.World(r.cfg, r.w.spec, r.p)
    for i, founder in enumerate(r.founders):
        r.w.spawn(4 + 8 * (i == 2), 4 + 8 * (i == 1), np.r_[founder, 0.],
                  radius=4., seed=100 + i)
    r.A, r.G, r.F = r.w.A, r.w.Gf, r.F[:16, :16]
    r.total0 = float(r.A.sum() + r.F.sum())
    # Compilation dominates these short scans. Keep JIT enabled and skip
    # expensive compiler optimizations only for this fixture.
    flag = "jax_disable_most_optimizations"
    previous = jax.config.read(flag)
    try:
        jax.config.update(flag, True)
        yield r, c._simulation(r)
    finally:
        jax.config.update(flag, previous)


def test_poc(tmp_path, monkeypatch, small):
    r, select = small
    monkeypatch.setattr(climate, "_build", lambda world: r)
    monkeypatch.setattr(c, "_simulation", lambda runtime: select)
    monkeypatch.delenv("OSCILLIS_CONFIRM_APPROVED", raising=False)
    out = tmp_path / "world-904"
    assert c.main(["world", "--poc", "--all-arms", "--out", str(out)]) == 0
    check = json.loads((out / "world_check.json").read_text())
    assert check["completed"] and check["passed"] and check["steps"] == 400
    assert check["arms"] == list(c.BY_NAME)
    for arm in c.ARMS:
        folder = out / "records" / arm.arm
        meta = json.loads((folder / "meta.json").read_text())
        assert not meta["invalid"] and meta["max_drift"] < 1e-12
        assert meta["shutoff_step"] == (200 if arm.shutoff_step else None)
        for name in ("series.npz", "frames.npz"):
            assert hashlib.sha256((folder / name).read_bytes()).hexdigest() == meta["sha256"][name]
        with np.load(folder / "series.npz") as data:
            np.testing.assert_array_equal(data["t"], [0, 100, 200, 300, 400])
            active = [0, 1, 1, 0, 0] if arm.shutoff_step else [0] + [int(arm.mut_mode != "none")] * 4
            np.testing.assert_array_equal(data["mut_active"], active)
            assert data["hist_8d"].shape == (5, 8, 40)
        with np.load(folder / "frames.npz") as data:
            np.testing.assert_array_equal(data["t"], [0, 200, 400])
            assert data["G"].shape == (3, 8, 16, 16)
            assert data["A"].dtype == np.float16
    dest = tmp_path / "score.json"
    cmd = ["score", str(tmp_path), str(dest), "--worlds", "904"]
    assert c.main(cmd) == 0
    core = json.loads(dest.read_text())["core"]
    assert [row["arm"] for row in core["rows"]] == list(c.BY_NAME)
    assert core["chase_vs_push_forage"]["valid_worlds"] == 1
    from dragnet import confirm_render
    figs = tmp_path / "figures"
    confirm_render.main([str(tmp_path), str(dest), str(figs)])
    assert {p.name for p in figs.glob("*.png")} == {
        "legend.png", "confirm-overview.png", "world-904-strips.png"}
    assert len(list(figs.glob("*.gif"))) == 7
    for path in figs.iterdir():
        with Image.open(path) as image:
            if path.suffix == ".gif":
                assert image.size == (256, 256) and image.n_frames == 3
                assert image.info["duration"] == 180
                if "shutoff" in path.name:
                    for i in range(3):
                        image.seek(i)
                        red, green, blue = image.convert("RGB").getpixel((175, 6))
                        assert (red > 220 and green > 140 and blue < 160) == (i >= 1)
            image.verify()


@pytest.mark.parametrize("index,period", [(2, 250), (3, 500)])
def test_shutoff(small, index, period):
    r, select = small
    arm = c.ARMS[index]
    stop = arm.shutoff_step
    state, before = select(arm, stop - 1)
    _, control = select(c.BY_NAME[arm.primary_control], stop)
    assert before is not control
    # The last active step fires a burst. Carry its result into both scans.
    mutated = before(state, stop - 1, 1)
    assert not np.array_equal(mutated[2], control(state, stop - 1, 1)[2])
    for start in (stop, stop + period - 1):
        _, after = select(arm, start)
        assert after is control
        actual = after(mutated, start, 1)
        expected = control(mutated, start, 1)
        for a, b in zip(actual, expected, strict=True):
            assert np.asarray(a).tobytes() == np.asarray(b).tobytes()
        A, F, G, m = map(np.asarray, actual)
        assert not G[8].any()
        assert abs(A.sum() + F.sum() - r.total0) / r.total0 < 1e-12


def test_arms():
    assert c.WORLDS == (81, 82, 83, 84, 85)
    assert [a.arm_idx for a in c.ARMS] == list(range(8))
    assert list(c.BY_NAME) == [
        "border_chase_forage", "border_chase_climate", "shutoff_chase_climate",
        "shutoff_fusion_fixed69", "ctrl_chase_forage", "ctrl_chase_climate",
        "ctrl_fusion_fixed69", "ctrl_border_push_forage"]
    assert [a.mut_mode for a in c.ARMS] == [
        "border_high", "border_high", "burst_wild", "burst_mild", "none", "none", "none", "border_high"]
    assert [a.shutoff_step for a in c.ARMS] == [None, None, 50000, 50000] + [None] * 4
    assert [a.primary_control for a in c.ARMS] == [c.ARMS[i].arm for i in (4, 5, 5, 6)] + [None] * 4
    assert [a.interact_mode for a in c.ARMS] == [
        "chase_run", "chase_run", "chase_run", "fusion_block", "chase_run",
        "chase_run", "fusion_block", "push_k6"]
    assert [a.sense_mode for a in c.ARMS] == [
        "forage", "climate", "climate", "fixed69", "forage", "climate", "fixed69", "forage"]


def test_bodies():
    mass = np.zeros((24, 24))
    g = np.zeros((9, 24, 24))
    assert c._bodies(mass, g) == (0, 0, 0.)
    mass[0, 0] = mass[-1, -1] = 3.
    g[0, 0, 0] = 1.
    mass[0, 8] = mass[-1, 9] = 2.5
    mass[8, 0] = mass[9, -1] = 2.5
    mass[14, 14] = 4.99
    assert c._bodies(mass, g) == (3, 2, 3 / 16)
    mass.fill(0)
    # Equal masses put the middle genome first, so it absorbs both neighbors.
    mass[2, 2:9:3] = 5
    g[0, 2, 2:9:3] = [.3, 0, .6]
    assert c._bodies(mass, g) == (3, 1, 0.)
    g[0, 2, 2:9:3] = [0, .3, .6]
    assert c._bodies(mass, g) == (3, 2, 0.)


def test_many_species():
    mass = np.zeros((32, 32))
    g = np.zeros((8, 32, 32))
    for i in range(30):
        y, x = 4 * (i // 6), 4 * (i % 6)
        mass[y, x] = 20.
        g[:5, y, x] = [(i >> bit) & 1 for bit in range(5)]
    mass[24, 24] = 5.
    g[7, 24, 24] = 1.
    assert c._bodies(mass, g) == (31, 30, 0.)
    mass[24, 24] = 7.
    assert c._bodies(mass, g) == (31, 31, 0.)


def test_score(tmp_path):
    t = np.arange(0, 300001, 5000)
    ones = np.ones(len(t))
    for arm in c.ARMS:
        folder = tmp_path / "world-81" / "records" / arm.arm
        folder.mkdir(parents=True)
        hist = np.zeros((len(t), 8, 40))
        shifts = np.where(t >= 200000, np.arange(len(t)) % 2, 0) if arm.arm_idx < 4 else 0
        hist[np.arange(len(t)), :, shifts] = 1.
        path = folder / "series.npz"
        np.savez(path, t=t, body=200 * ones, food=ones, hist_8d=hist, gbar=np.zeros((len(t), 8)),
                 gvar_8d=.04 * ones, kinds_1pct=2 * ones, kinds_3pct=ones, off_plane_share=ones,
                 non_founder_share=.5 * ones, n_bodies=3 * ones, body_species_1pct=2 * ones,
                 within_body_sd=ones, mut_active=c._active(arm, t).astype(int))
        meta = dict(vars(arm), world=81, invalid=False, steps=300000, recorded_steps=300000,
                    max_drift=1e-9, sha256={path.name: climate._sha_file(path)})
        (folder / "meta.json").write_text(json.dumps(meta))
    dest = tmp_path / "summary.json"
    assert c.score(tmp_path, dest, [81]) == 0
    core = json.loads(dest.read_text())["core"]
    assert core["rows"][0]["churn_mid"] == 0.
    assert core["rows"][0]["churn_late"] == .025
    assert [r["status"] for r in core["rows"]] == ["churning"] * 4 + ["frozen"] * 4
    assert core["chase_vs_push_forage"] == dict(valid_worlds=1, chase_beats_push_churn=1,
                                                chase_beats_push_status=1)
    assert all(v["verdict"] == "confirmed" for v in core["verdicts"].values())
    for i in range(4):
        folder = tmp_path / "world-81" / "records" / c.ARMS[i].arm
        path = folder / "series.npz"
        if i == 0:
            path.unlink()
        elif i == 1:
            path.write_bytes(b"bad digest")
        else:
            with np.load(path) as data:
                arrays = dict(data)
            if i == 2:
                arrays["mut_active"][-1] = 1
            else:
                arrays["food"][1] = np.nan
            np.savez(path, **arrays)
            meta = json.loads((folder / "meta.json").read_text())
            meta["sha256"][path.name] = climate._sha_file(path)
            (folder / "meta.json").write_text(json.dumps(meta))
    assert c.score(tmp_path, dest, [82, 81]) == 2
    core = json.loads(dest.read_text())["core"]
    assert core["worlds"] == [81, 82]
    assert sum(r["invalid"] for r in core["rows"]) == 12
    assert all(v["verdict"] == "invalid" for v in core["verdicts"].values())


@pytest.mark.parametrize("slowest,deadline", [(7.61, None), (7.6, 1.)])
def test_gate(tmp_path, monkeypatch, slowest, deadline):
    cmd = ["world", "--world", "81", "--out", str(tmp_path)]
    monkeypatch.delenv("OSCILLIS_CONFIRM_APPROVED", raising=False)
    with pytest.raises(PermissionError):
        c.main(cmd)
    monkeypatch.setenv("OSCILLIS_CONFIRM_APPROVED", "YES")
    monkeypatch.setattr(c.os, "sched_getaffinity", lambda pid: set(range(8)))
    workers = [Mock(**{"poll.return_value": None}) for _ in range(8)]
    monkeypatch.setattr(climate, "_spawn", Mock(side_effect=workers))
    replies = ["ready"] * 8 + ["2"] * 7 + [str(slowest)]
    monkeypatch.setattr(climate, "_receive", Mock(side_effect=replies))
    if deadline:
        cmd.extend(["--deadline", str(deadline)])
    assert c.main(cmd) == 75
    check = json.loads((tmp_path / "world_check.json").read_text())
    assert not check["timing_passed"] and check["timing_sec_per_1k"] == slowest * 5
    for worker in workers:
        worker.stdin.write.assert_called_once_with("time\n")
        worker.kill.assert_called_once()
