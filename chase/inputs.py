"""Freeze and read the chase reversal roster and its archived starting fields.

    python -B -m chase.inputs OUTDIR

See docs/OSCILLIS-CHASE.md. This module needs only NumPy and never loads JAX.
"""
import argparse
import hashlib
import io
import json
import math
from pathlib import Path
import re
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
HERE = Path(__file__).resolve().parent
STARTS = ROOT / "timeleague/results/boat-cpu-92001-92040/starts"
FIELDS = STARTS / "guest-fields.npz"
FIELDS_SHA256 = "2b1745513fb66856d719d1f2e1f12aee5cb0dbb4ae685573940ea102a5b9dd6c"
PHYSICAL = STARTS / "guest-starts.json"
PHYSICAL_SHA256 = "9e0b78239835d26257b5cf2beef4b17d9feb6ec482309bb9ebd8c83db699c5fc"
COMPOSITION = STARTS / "starts.json"
COMPOSITION_SHA256 = "d174aa2773f5fb4dfe21785cb519419254029df924b7f062165f5506f681ef71"
LEAGUE = ROOT / "timeleague/roster.json"
LEAGUE_SHA256 = "e70046b90eb13cfd948b8f3dcbf59f2bbfabdac5bc0ff19c3c51364d9e04b36f"
TOURNAMENT = ROOT / "tournament/roster.json"
TOURNAMENT_SHA256 = "eebd259b8e64763005cc9bce70fe64d67fa850b317865fd6ee8f0ccb9e194c15"

RIVAL_KEY = 2026122901
BLOCKS = 40
PER_BLOCK = 16
SIZE = 128
MULTIPLIERS = (1, 0, -1)
_LEGS = tuple((m, swap) for m in MULTIPLIERS for swap in (0, 1))
LAYOUT = (*(("LE", *leg) for leg in _LEGS), ("RE", 1, 0), ("MM", 1, 0),
          *(("MR", *leg) for leg in _LEGS), ("MM", 0, 0), ("MM", -1, 0))


def _pinned(path, sha256):
    raw = Path(path).read_bytes()
    if hashlib.sha256(raw).hexdigest() != sha256:
        raise ValueError(f"{path} differs from its frozen SHA256")
    return raw


def digest(arrays):
    """Same bytes as reversal.run._digest, without importing JAX."""
    out = hashlib.sha256()
    for a in arrays:
        out.update(np.asarray(a, dtype="<f8").tobytes(order="C"))
    return out.hexdigest()


def chase_sign(a, b):
    """Return (Ja) dot b. Negative: a is the original evader. Positive: b is."""
    return math.fsum(x for i in (0, 2, 4, 6) for x in (a[i] * b[i + 1], -a[i + 1] * b[i]))


def header(n):
    """Everything the protocol fixes about game n except its two genomes."""
    block, offset = divmod(n, PER_BLOCK)
    pair, multiplier, swap = LAYOUT[offset]
    return dict(id=f"g{n:04d}", shard=block % 2, world=81 + block // 8, slot=block % 8,
                seed=92001 + block, pair=pair, swap=swap, multiplier=multiplier)


def load_starts():
    """Read the archived fields once. Map each seed to its (A, F, two body sites)."""
    expected = json.loads(_pinned(PHYSICAL, PHYSICAL_SHA256))
    with np.load(io.BytesIO(_pinned(FIELDS, FIELDS_SHA256)), allow_pickle=False) as data:
        meta, A, F = json.loads(data["meta"].item()), data["A"], data["F"]
    starts = {}
    for row, body, food in zip(meta["starts"], A, F, strict=True):
        if digest((body, food)) != expected[str(row["seed"])]:
            raise ValueError(f"archived fields for seed {row['seed']} differ from their hash")
        starts[row["seed"]] = body, food, row["sites"]
    if list(starts) != [92001 + b for b in range(BLOCKS)] or len(expected) != BLOCKS:
        raise ValueError("unexpected archived seeds")
    return starts


def _site_masks(A, sites, radius=16.):
    """Split the occupied cells between the two spawn disks. Every cell needs one owner."""
    grid = np.indices((SIZE, SIZE))
    disks = []
    for site in sites:
        d = np.abs(grid - np.array(site)[:, None, None])
        disks.append((np.minimum(d, SIZE - d)**2).sum(0) < radius**2)
    occupied = A.sum(0) > 0
    masks = [disk & occupied for disk in disks]
    if (len(masks) != 2 or not (masks[0] ^ masks[1])[occupied].all()
            or not all(mask.any() for mask in masks)):
        raise ValueError("occupied mass does not split between the two sites")
    return masks


def genome_field(A, sites, game):
    """Paint the nine channels exactly as tournament.game._start does."""
    masks = _site_masks(A, sites)
    G = np.zeros((9, SIZE, SIZE))
    candidate, rival = masks[::-1] if game["swap"] else masks
    G[:, candidate] = np.array([*game["candidate"], 1.])[:, None]
    G[:, rival] = np.array([*game["rival"], -1.])[:, None]
    return G


def _rival(block):
    u = np.random.default_rng([RIVAL_KEY, block]).normal(size=8)
    return (u / np.linalg.norm(u)).tolist()


def build_roster():
    if np.__version__ != "2.5.2" or sys.version_info[:2] != (3, 13):
        raise RuntimeError("the frozen draws require NumPy 2.5.2 and Python 3.13")
    league = json.loads(_pinned(LEAGUE, LEAGUE_SHA256))["games"]
    earlier = league + json.loads(_pinned(TOURNAMENT, TOURNAMENT_SHA256))["games"]
    used = {tuple(g[k]) for g in earlier for k in ("candidate", "rival")}
    games = []
    for b in range(BLOCKS):
        middle, late = league[28 * b], league[28 * b + 4]
        if (middle["pair"], late["pair"]) != ("ME", "LE") or late["seed"] != 92001 + b:
            raise ValueError(f"unexpected time league games in block {b}")
        R = _rival(b)
        if tuple(R) in used:
            raise ValueError(f"the new rival in block {b} was used before")
        used.add(tuple(R))
        genomes = dict(L=late["candidate"], E=late["rival"], M=middle["candidate"], R=R)
        genomes["RE"] = genomes["L"], genomes["E"]
        for n in range(PER_BLOCK * b, PER_BLOCK * (b + 1)):
            game = header(n)
            candidate, rival = genomes.get(game["pair"]) or map(genomes.get, game["pair"])
            games.append(dict(game, candidate=candidate, rival=rival))

    starts = load_starts()
    archived = json.loads(_pinned(COMPOSITION, COMPOSITION_SHA256))["composition"]
    composition, known = {}, {}
    for n, game in enumerate(games):
        A, _, sites = starts[game["seed"]]
        key = game["seed"], game["swap"], *game["candidate"], *game["rival"]
        if key not in known:
            known[key] = digest((genome_field(A, sites, game),))
        value = composition[game["id"]] = known[key]
        source = {"LE": 4, "RE": 4, "MM": 25}.get(game["pair"])
        if source is not None:
            source += 28 * (n // PER_BLOCK) + game["swap"]
            if value != archived[f"g{source:04d}"]:
                raise ValueError(f"{game['id']} does not reproduce the archived genome field")
    roster = dict(games=games, composition=composition,
                  physical={str(seed): digest(x[:2]) for seed, x in starts.items()})
    _check(roster)
    return roster


def _genome(x):
    return (isinstance(x, list) and len(x) == 8
            and all(type(v) is float and abs(v) <= 1 for v in x))


def _hashes(table, keys):
    return (isinstance(table, dict) and set(table) == set(keys)
            and all(isinstance(v, str) and re.fullmatch(r"[0-9a-f]{64}", v)
                    for v in table.values()))


def _check(roster):
    """Compare every game with the protocol and tie equal hashes to equal starts."""
    if not isinstance(roster, dict) or set(roster) != {"games", "physical", "composition"}:
        raise ValueError("unexpected roster fields")
    games = roster["games"]
    if len(games) != BLOCKS * PER_BLOCK:
        raise ValueError(f"roster has {len(games)} games, expected {BLOCKS * PER_BLOCK}")
    for n, game in enumerate(games):
        if n % PER_BLOCK == 0:
            genomes = {}
        fixed = {k: v for k, v in game.items() if k not in ("candidate", "rival")}
        contest = game.get("candidate"), game.get("rival")
        # Compare as JSON, so that True, 1 and 1.0 all differ. RE replays the L and E genomes.
        if (json.dumps(fixed, sort_keys=True) != json.dumps(header(n), sort_keys=True)
                or not all(map(_genome, contest))
                or any(genomes.setdefault(name, genome) != genome for name, genome in
                       zip(game["pair"].replace("RE", "LE"), contest))
                or (game["pair"] != "MM" and chase_sign(*contest) == 0)):
            raise ValueError(f"roster game {n} differs from the protocol")
    if (not _hashes(roster["physical"], {str(g["seed"]) for g in games})
            or not _hashes(roster["composition"], {g["id"] for g in games})
            or len(set(roster["physical"].values())) != BLOCKS):
        raise ValueError("roster hashes are malformed")
    owner, value = {}, {}
    for game in games:
        key = game["seed"], game["swap"], *game["candidate"], *game["rival"]
        found = roster["composition"][game["id"]]
        if owner.setdefault(found, key) != key or value.setdefault(key, found) != found:
            raise ValueError(f"roster composition hash of {game['id']} does not match its start")


def load_roster(folder=HERE):
    """Return the SHA256 and content of a frozen, fully checked roster."""
    raw = (Path(folder) / "roster.json").read_bytes()
    sha256 = hashlib.sha256(raw).hexdigest()
    if (Path(folder) / "roster.sha256").read_bytes() != f"{sha256}\n".encode():
        raise ValueError("roster differs from its frozen SHA256")
    roster = json.loads(raw)
    _check(roster)
    return sha256, roster


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("outdir", type=Path)
    out = parser.parse_args(argv).outdir
    raw = (json.dumps(build_roster(), sort_keys=True, allow_nan=False,
                      separators=(",", ":")) + "\n").encode()
    sha256 = hashlib.sha256(raw).hexdigest()
    files = {"roster.json": raw, "roster.sha256": f"{sha256}\n".encode()}
    out.mkdir(parents=True, exist_ok=True)
    for name, data in files.items():
        if (out / name).exists() and (out / name).read_bytes() != data:
            raise FileExistsError(f"{out / name} holds different data, refusing to replace it")
    for name, data in files.items():
        (out / name).write_bytes(data)
    print(f"{sha256}  {out / 'roster.json'}")


if __name__ == "__main__":
    main()
