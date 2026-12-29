"""Descriptive numbers for a verified chase study. They add no gate and change no verdict.

Used by chase.replay. Every share here belongs to the original evader unless a key
says otherwise. See docs/OSCILLIS-CHASE.md.
"""
import hashlib
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HISTORY = ROOT / "timeleague/results/boat-cpu-92001-92040/union/collected"
# SHA256 over the 80 file digests in block and swap order, one per line.
HISTORY_SHA = "6442984e3eb334f6b32ca428b8cfd64b4f22097a77188ee78b6e8abb65155ad3"
SERIES = ("body", "food", "share", "hybrid", "affine_error")
ARMS = {"N": 1, "O": 0, "R": -1}
LEGS = {"N": "normal", "O": "off", "R": "reverse"}  # per-leg keys in the scorers' rows
PANELS = {"LE": 0, "MR": 8}  # offset of each panel's first game
SELVES = {"N": 7, "O": 14, "R": 15}
WINDOWS = {"5k": slice(5, 6), "15k": slice(15, 16), "closing": slice(25, 31), "30k": slice(30, 31)}


def mean(values):
    values = list(values)
    return math.fsum(values) / len(values)


def spread(values):
    values = list(values)
    return dict(mean=mean(values), min=min(values), max=max(values))


def series_gap(a, b, names=SERIES):
    return max(abs(x - y) for k in names for x, y in zip(a[k], b[k], strict=True))


def legs(records, block, panel, arm):
    """The two records of one matchup in one arm, swap 0 first."""
    first = 16 * block + PANELS[panel] + 2 * list(ARMS).index(arm)
    return records[first:first + 2]


def evader_share(pair, two, window):
    value = mean(mean(r["share"][window]) for r in two)
    return value if pair["candidate_evader"] else 1 - value


def group(pairs):
    """Order and flip counts for a set of scored matchups."""
    normal = [p for p in pairs if p["N"] > .5]
    predicted = [[p["normal"][i] > .5 and p["reverse"][i] < .5 for i in (0, 1)] for p in pairs]
    opposite = [[p["normal"][i] < .5 and p["reverse"][i] > .5 for i in (0, 1)] for p in pairs]
    return dict(
        matchups=len(pairs),
        n_above_o_above_r=sum(p["N"] > p["O"] > p["R"] for p in pairs),
        n_above_r=sum(p["N"] > p["R"] for p in pairs),
        normal_wins=len(normal), flipped_among_normal_wins=sum(p["R"] < .5 for p in normal),
        predicted_flips_by_leg=[sum(x[i] for x in predicted) for i in (0, 1)],
        predicted_flips_in_both_legs=sum(map(all, predicted)),
        opposite_flips_in_both_legs=sum(map(all, opposite)),
        legs_agree={k: sum((p[leg][0] - .5) * (p[leg][1] - .5) > 0 for p in pairs)
                    for k, leg in LEGS.items()})


def panel_arm(records, pairs, panel, arm):
    """Average one panel in one arm. The first site is the candidate's when swap is 0."""
    rows = [(p, legs(records, p["seed"] - 92001, panel, arm)) for p in pairs]
    late = WINDOWS["closing"]
    # Half the leg difference is the first site's edge, with the two contestants cancelled.
    site = [(mean(a["share"][late]) - mean(b["share"][late])) / 2 for _, (a, b) in rows]
    evader_mass = [mean(m * (s if p["candidate_evader"] else 1 - s)
                        for r in two for m, s in zip(r["body"][late], r["share"][late]))
                   for p, two in rows]
    mass = [mean(m for r in two for m in r["body"][late]) for _, two in rows]
    return dict(
        evader_share={k: mean(evader_share(p, two, w) for p, two in rows) for k, w in WINDOWS.items()},
        evader_wins={k: sum(evader_share(p, two, w) > .5 for p, two in rows)
                     for k, w in WINDOWS.items()},
        living_mass=spread(mass), evader_mass=spread(evader_mass),
        chaser_mass=spread(m - e for m, e in zip(mass, evader_mass)),
        mixed_fraction=spread(mean(x for r in two for x in r["hybrid"][late]) for _, two in rows),
        first_site_edge=dict(spread(site), mean_absolute=mean(map(abs, site))))


def diagnose(records, pairs):
    """Take the 640 records in roster order and the scorers' 80 matchup rows."""
    gap, identical, played = 0., 0, 0
    for p in pairs:
        trio = {arm: legs(records, p["seed"] - 92001, p["pair"], arm) for arm in ARMS}
        gap = max(gap, *(abs(evader_share(p, two, WINDOWS["closing"]) - p[arm])
                         for arm, two in trio.items()))
        for a, b in ("NO", "OR", "NR"):
            for x, y in zip(trio[a], trio[b]):
                played += 1
                identical += series_gap(x, y) == 0
    panels = {name: [p for p in pairs if p["pair"] == name] for name in PANELS}
    selves = {arm: [records[16 * b + k] for b in range(40)] for arm, k in SELVES.items()}
    return dict(
        all=group(pairs), panels={name: group(rows) for name, rows in panels.items()},
        arms={name: {arm: panel_arm(records, rows, name, arm) for arm in ARMS}
              for name, rows in panels.items()},
        self_control_first_site_share={
            arm: {k: mean(mean(r["share"][w]) for r in rows) for k, w in WINDOWS.items()}
            for arm, rows in selves.items()},
        arm_comparisons=dict(compared=played, numerically_identical=identical),
        max_gap_from_scorers=gap)


# The same LE matchups in the earlier time league

def load_history():
    """Read only the 80 LE records needed, tied to one frozen digest."""
    rows, digest = [], hashlib.sha256()
    for block in range(40):
        for swap in (0, 1):
            n = 28 * block + 4 + swap
            path = HISTORY / f"shard-{n // 112:02d}/records/g{n:04d}.json"
            raw = path.read_bytes()
            digest.update(f"{hashlib.sha256(raw).hexdigest()}\n".encode())
            rows.append(json.loads(raw))
    if digest.hexdigest() != HISTORY_SHA:
        raise ValueError("the historical LE records differ from their frozen SHA256")
    return rows


def compare_history(records, pairs, old):
    """Compare fresh normal LE games with their historical runs: hashes, series, outcomes."""
    drift = {k: 0. for k in SERIES}
    rows, first, exact = [], [], 0
    for p in (p for p in pairs if p["pair"] == "LE"):
        block = p["seed"] - 92001
        new, past = legs(records, block, "LE", "N"), old[2 * block:2 * block + 2]
        for a, b in zip(new, past):
            for k in ("start_sha256", "initial_genome_sha256", "t"):
                if a[k] != b[k]:
                    raise ValueError(f"seed {p['seed']}: {k} differs from the historical run")
            if any(a["game"][k] != b["game"][k] for k in ("seed", "swap", "candidate", "rival")):
                raise ValueError(f"seed {p['seed']}: the historical run is another contest")
            for k in SERIES:
                drift[k] = max(drift[k], series_gap(a, b, (k,)))
            moved = [t for i, t in enumerate(a["t"]) if any(a[k][i] != b[k][i] for k in SERIES)]
            exact += not moved
            first += moved[:1]
        now, then = (evader_share(p, two, WINDOWS["closing"]) for two in (new, past))
        rows.append(dict(seed=p["seed"], fresh=now, historical=then, difference=now - then,
                         same_winner=(now > .5, now < .5) == (then > .5, then < .5)))
    return dict(
        descriptive=True, matchups=len(rows), games=2 * len(rows), equal_start_hashes=2 * len(rows),
        numerically_identical_games=exact, earliest_differing_step=min(first, default=None),
        max_series_difference=drift,
        fresh_mean=mean(r["fresh"] for r in rows), historical_mean=mean(r["historical"] for r in rows),
        fresh_wins=sum(r["fresh"] > .5 for r in rows),
        historical_wins=sum(r["historical"] > .5 for r in rows),
        max_absolute_difference=max(abs(r["difference"]) for r in rows),
        changed_winners=[r["seed"] for r in rows if not r["same_winner"]], pairs=rows)
