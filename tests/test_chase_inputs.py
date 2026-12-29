import hashlib
import json
import math
import subprocess
import sys

import numpy as np
import pytest

from chase import inputs as ci

ARMS = ((1, 0), (1, 1), (0, 0), (0, 1), (-1, 0), (-1, 1))
LAYOUT = [("LE", *x) for x in ARMS] + [("RE", 1, 0), ("MM", 1, 0)]
LAYOUT += [("MR", *x) for x in ARMS] + [("MM", 0, 0), ("MM", -1, 0)]


@pytest.fixture(scope="module")
def built():
    return ci.build_roster()


@pytest.fixture(scope="module")
def league():
    return json.loads((ci.ROOT / "timeleague/roster.json").read_text())["games"]


def test_design(built, league):
    games = built["games"]
    assert set(built) == {"games", "physical", "composition"} and len(games) == 640
    seen = {tuple(g[k]) for g in league for k in ("candidate", "rival")}
    fresh = set()
    for b in range(40):
        block = games[16 * b:16 * b + 16]
        assert [(g["pair"], g["multiplier"], g["swap"]) for g in block] == LAYOUT
        E, M, L = league[28 * b]["rival"], league[28 * b]["candidate"], league[28 * b + 4]["candidate"]
        assert league[28 * b + 4]["rival"] == E
        u = np.random.default_rng([2026122901, b]).normal(size=8)
        R = (u / np.linalg.norm(u)).tolist()
        fresh.add(tuple(R))
        contests = dict(LE=(L, E), RE=(L, E), MM=(M, M), MR=(M, R))
        for offset, g in enumerate(block):
            assert g.keys() == {"id", "shard", "world", "slot", "seed", "pair", "swap",
                                "candidate", "rival", "multiplier"}
            assert g["id"] == f"g{16 * b + offset:04d}" and g["shard"] == b % 2
            assert (g["world"], g["slot"], g["seed"]) == (81 + b // 8, b % 8, 92001 + b)
            assert (g["candidate"], g["rival"]) == contests[g["pair"]]
            assert type(g["multiplier"]) is int
            if g["pair"] in ("LE", "MR"):
                a, c = g["candidate"], g["rival"]
                assert ci.chase_sign(a, c) == math.fsum(
                    x for i in (0, 2, 4, 6) for x in (a[i] * c[i + 1], -a[i + 1] * c[i]))
                assert ci.chase_sign(a, c) != 0
    assert len(fresh) == 40 and not fresh & seen


def test_archived_starts(built, league):
    folder = ci.ROOT / "timeleague/results/boat-cpu-92001-92040/starts"
    archived = json.loads((folder / "guest-starts.json").read_text())
    composition = json.loads((folder / "starts.json").read_text())["composition"]
    assert built["physical"] == archived
    assert set(built["composition"]) == {g["id"] for g in built["games"]}
    for g in built["games"]:
        n = 28 * (g["seed"] - 92001)
        if g["pair"] in ("LE", "RE"):
            assert built["composition"][g["id"]] == composition[f"g{n + 4 + g['swap']:04d}"]
        if g["pair"] == "MM":
            assert built["composition"][g["id"]] == composition[f"g{n + 25:04d}"]


def test_genome_field_rejects_bad_masks(built):
    A, F, sites = ci.load_starts()[92001]
    game = built["games"][0]
    G = ci.genome_field(A, sites, game)
    mass = A.sum(0) > 0
    assert (abs(G[8]) == mass).all() and not G[:, ~mass].any()
    swapped = ci.genome_field(A, sites, dict(game, swap=1))
    np.testing.assert_array_equal(swapped[8], -G[8])
    stray = A.copy()
    stray[0, (sites[0][0] + 20) % 128, sites[0][1]] = 1.
    for bad_A, bad_sites in ((stray, sites), (A, [sites[0], sites[0]]), (A, sites[:1])):
        with pytest.raises(ValueError, match="site"):
            ci.genome_field(bad_A, bad_sites, game)


def test_frozen_files_and_cli(built, tmp_path, monkeypatch):
    # The fixture already ran the real generator. Test only how the CLI writes its result.
    monkeypatch.setattr(ci, "build_roster", lambda: built)
    out = tmp_path / "new"
    ci.main([str(out)])
    raw = (out / "roster.json").read_bytes()
    assert raw == (json.dumps(built, sort_keys=True, allow_nan=False,
                              separators=(",", ":")) + "\n").encode()
    assert (out / "roster.sha256").read_text() == hashlib.sha256(raw).hexdigest() + "\n"
    for name in ("roster.json", "roster.sha256"):
        assert (ci.ROOT / "chase" / name).read_bytes() == (out / name).read_bytes()
    ci.main([str(out)])
    (out / "roster.json").write_text("{}")
    with pytest.raises(FileExistsError):
        ci.main([str(out)])
    digest, roster = ci.load_roster()
    assert digest == hashlib.sha256(raw).hexdigest() and roster == built


@pytest.mark.parametrize("change", [
    lambda r: r["games"].pop(),
    lambda r: r["games"][0].update(multiplier=True),
    lambda r: r["games"][0].update(multiplier=1.0),
    lambda r: r["games"][2].update(multiplier=1),
    lambda r: r["games"][3].update(extra=1),
    lambda r: r["games"][4].update(rival=[0.] * 7),
    lambda r: r["games"][6].update(candidate=[0.] * 8),
    lambda r: r["games"][7].update(rival=[.1] * 8),
    lambda r: r["games"][12].update(rival=[.1] * 8),
    lambda r: r["physical"].pop("92001"),
    lambda r: r["composition"].update(g0000="A" * 64),
    lambda r: r["composition"].update(g0006=r["composition"]["g0001"]),
    lambda r: r["composition"].update(g0001=r["composition"]["g0000"]),
])
def test_bad_roster(built, tmp_path, change):
    data = json.loads(json.dumps(built))
    change(data)
    raw = json.dumps(data).encode()
    (tmp_path / "roster.json").write_bytes(raw)
    (tmp_path / "roster.sha256").write_text(hashlib.sha256(raw).hexdigest() + "\n")
    with pytest.raises(ValueError, match="roster"):
        ci.load_roster(tmp_path)


def test_pins(built, tmp_path):
    (tmp_path / "roster.json").write_text(json.dumps(built))
    (tmp_path / "roster.sha256").write_text("0" * 64 + "\n")
    with pytest.raises(ValueError, match="SHA256"):
        ci.load_roster(tmp_path)
    (tmp_path / "data").write_text("changed")
    with pytest.raises(ValueError, match="SHA256"):
        ci._pinned(tmp_path / "data", "0" * 64)


def test_no_jax():
    code = "import sys; from chase import inputs; inputs.load_roster(); assert 'jax' not in sys.modules"
    subprocess.run([sys.executable, "-B", "-c", code], cwd=ci.ROOT, check=True)
