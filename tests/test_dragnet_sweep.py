import hashlib
import json
from copy import copy
from dataclasses import replace
from itertools import product

import jax
import jax.numpy as jnp
import numpy as np
from PIL import Image
import pytest

from climate import run as climate
from dragnet import sweep as sw
from engine import neural_field as nf


@pytest.fixture(scope="module")
def world():
    return climate._build(78)


def test_grid():
    modes = [(c.mut_mode, c.interact_mode, c.sense_mode) for c in sw.COMBOS]
    assert len(set(modes)) == 96
    assert modes == list(product(sw.MUT_MODES, sw.INTERACT_MODES, sw.SENSE_MODES))
    assert [c.combo_code for c in sw.COMBOS] == [f"c{i:03d}" for i in range(96)]


@pytest.mark.parametrize("index", [6, 34])
def test_conservation(world, index):
    # Keep the species and all three founders on a smaller torus for this scan.
    world = copy(world)
    world.cfg = replace(world.cfg, size=32)
    world.w = nf.World(world.cfg, world.w.spec, world.p)
    for i, founder in enumerate(world.founders):
        world.w.spawn(8 + 14 * (i == 2), 8 + 14 * (i == 1), np.r_[founder, 0.],
                      radius=7., seed=100 + i)
    world.A, world.G = world.w.A, world.w.Gf
    world.F = world.F[:32, :32]
    world.total0 = float(world.A.sum() + world.F.sum())
    combo = sw.COMBOS[index]
    state, advance = sw._simulation(world, combo)
    for offset in (0, 30):
        state = advance(state, offset, 30)
        A, G, F, m = map(np.asarray, state)
        assert abs(A.sum() + F.sum() - world.total0) / world.total0 < 1e-12
        assert np.isfinite(G).all() and not G[8].any()
        assert bool(m.any()) == (combo.sense_mode == "climate")
    assert advance._cache_size() == 1


@pytest.mark.parametrize("mode,period", [("burst_mild", 500), ("burst_wild", 250)])
def test_burst_schedule(world, mode, period):
    A = jnp.ones_like(world.A)
    G = jnp.zeros_like(world.G)

    def body(g, t):
        new = sw._mutate(mode, A, g, jax.random.PRNGKey(1), t, None, None, world)
        return new, jnp.any(new != g)

    _, changed = jax.lax.scan(body, G, jnp.arange(2 * period - 3, 2 * period + 2))
    np.testing.assert_array_equal(changed, [False, False, True, False, False])


def test_uniform(world):
    A = world.A
    G = jnp.broadcast_to(jnp.r_[world.u, 0.][:, None, None], world.G.shape)
    np.testing.assert_allclose(sw._chase_velocity(A, G, world.cfg), 0, atol=1e-13)
    args = (A, G, jnp.sin(A), jnp.cos(A), world.cfg)
    expected = nf.reintegrate(*args)
    actual = sw._fusion_block(*args)
    np.testing.assert_array_equal(actual[0], expected[0])
    np.testing.assert_allclose(actual[1], expected[1], atol=1e-14)


def test_poc(tmp_path, monkeypatch):
    monkeypatch.delenv("OSCILLIS_DRAGNET_APPROVED", raising=False)
    # Exercise all three real subprocesses on a shorter schedule on slow CPUs.
    assert sw.POC_STEPS == 200
    monkeypatch.setattr(sw, "POC_STEPS", 20)
    assert sw.main(["shard", "--poc", "--out", str(tmp_path)]) == 0
    records = tmp_path / "records"
    assert sorted(p.name for p in records.iterdir()) == ["c000", "c032", "c064"]
    for folder in records.iterdir():
        meta = json.loads((folder / "meta.json").read_text())
        assert not meta["invalid"] and meta["max_drift"] < 1e-12
        for name in ("series.npz", "frames.npz"):
            assert hashlib.sha256((folder / name).read_bytes()).hexdigest() == meta["sha256"][name]
            with np.load(folder / name) as data:
                np.testing.assert_array_equal(data["t"], [0, 10, 20])
                if name == "frames.npz":
                    assert data["G"].shape == (3, 8, 128, 128)
                    assert data["A"].dtype == np.float16
                else:
                    np.testing.assert_allclose(data["hist_8d"].sum(-1), 1.)
                    assert data["gbar"].shape == (3, 8)
    leaderboard = tmp_path / "scores.json"
    assert sw.main(["score", str(tmp_path), str(leaderboard)]) == 0
    assert len(json.loads(leaderboard.read_text())["all_combos"]) == 3


def test_metrics(world):
    from dragnet import render
    np.testing.assert_allclose([render.U, render.V], [world.u, world.v])
    A = np.ones_like(world.A)
    G = np.zeros_like(world.G)
    for value, expected in ((np.zeros(8), False), (render.PERP[0], True)):
        G[:8] = value[:, None, None]
        row = sw._measure(world, A, G, np.asarray(world.F))
        for key in ("off_plane_share", "non_founder_share"):
            assert row[key] > 0.5 if expected else row[key] == 0.
    mass = np.zeros((8, 8))
    mass[0, 0] = mass[-1, -1] = 3
    assert sw._bodies(mass) == 1
    colors = render._rgb(np.ones(4), np.column_stack((world.founders.T, np.zeros(8))), 1.)
    np.testing.assert_array_equal(colors, np.vstack((255*np.eye(3), [107]*3)))


def test_score_render(tmp_path):
    from dragnet import render
    for i, shift in enumerate((0, 1, 3, 5, 6, 8)):
        combo = sw.COMBOS[i]
        folder = tmp_path / "shard-00" / "records" / combo.combo_code
        folder.mkdir(parents=True)
        meta = dict(vars(combo), steps=100, invalid=i == 5)
        (folder / "meta.json").write_text(json.dumps(meta))
        hist = np.zeros((3, 8, 40))
        hist[0, :, -1] = hist[1, :, 0] = hist[2, :, shift] = 1
        np.savez(folder / "series.npz", t=[0, 60, 100], body=[300, 300, 199 if i == 4 else 200],
                 kinds_8d=[9, 2, 1 if i in (3, 4) else 4], hist_8d=hist,
                 gvar_8d=[1, 1, .04], off_plane_share=[0, 0, .2],
                 non_founder_share=[0, 0, .4], n_bodies=[3, 3, 3])
        np.savez(folder / "frames.npz", t=[0, 100], A=np.ones((2, 3, 128, 128)),
                 G=np.zeros((2, 8, 128, 128)))
    dest = tmp_path / "board.json"
    sw.score(tmp_path, dest)
    data = json.loads(dest.read_text())
    assert [r["combo_id"] for r in data["top10"]] == [2, 1]
    assert data["survivors"][0]["score"] == pytest.approx(3/40 * 2.5 * 1.4)
    assert sorted(data["all_combos"], key=lambda r: r["combo_id"])[0]["trashed"] == "frozen"
    assert data["summary"]["dead_or_invalid"] == 2
    assert data["summary"]["melted_soup"] == 1
    out = tmp_path / "plots"
    render.main([str(tmp_path), str(dest), str(out), "--top", "3"])
    assert len(list(out.glob("*.png"))) == 5
    assert len(list(out.glob("*.gif"))) == 3
    for path in out.iterdir():
        with Image.open(path) as image:
            if path.suffix == ".gif":
                assert image.size == (256, 256) and image.n_frames == 2
                assert image.info["duration"] == 180
            image.verify()


def test_approval(tmp_path, monkeypatch):
    monkeypatch.delenv("OSCILLIS_DRAGNET_APPROVED", raising=False)
    with pytest.raises(PermissionError):
        sw.main(["shard", "--out", str(tmp_path)])


def test_all_mutations(world):
    # A mixed patch gives the border and feeding rules positive rates.
    A = jnp.ones((3, 16, 16))
    G = jnp.zeros((9, 16, 16)).at[0, :, :8].set(.5)
    pre = A.sum(0)
    eaten = pre * world.food.uptake

    def apply(t):
        return jnp.stack([sw._mutate(mode, A, G, jax.random.PRNGKey(i), t, pre, eaten, world)
                          for i, mode in enumerate(sw.MUT_MODES)])

    result = np.asarray(jax.jit(apply)(499))
    assert np.all(np.any(result != np.asarray(G), axis=(1, 2, 3)))
    assert not result[:, 8].any() and np.abs(result).max() <= 1


@pytest.mark.parametrize("seconds,deadline", [(10.01, None), (10.0, 1.)])
def test_gate_rejects(tmp_path, monkeypatch, seconds, deadline):
    from unittest.mock import Mock
    from argparse import Namespace

    # Simulate the handshake without starting production workers.
    worker = Mock()
    worker.poll.return_value = None
    monkeypatch.setattr(climate, "_spawn", lambda *a, **k: worker)
    monkeypatch.setattr(climate, "_receive", Mock(side_effect=["ready", str(seconds)]))
    args = Namespace(out=str(tmp_path), deadline=deadline, steps=200)
    assert not sw._batch(args, sw.COMBOS[:1], [0], {"combos": ["c000"]}, True)
    check = json.loads((tmp_path / "shard_check.json").read_text())
    assert check["timing_passed"] is False
    assert check["timing_sec_per_1k"] == seconds * 5
    worker.stdin.write.assert_called_once_with("time\n")
    worker.kill.assert_called_once()
