"""Offline scorer for the channel-mix fork screen. Rules: PROTOCOL.md. Never advances a world.

    python -B study/turn/score.py --runs DIR --out NEW_FILE [--practice]
    python -B study/turn/score.py --runs DIR --out OLD_FILE --check [--practice]

Any missing or invalid arm prints every failure and writes nothing.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import math
import re
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


RL = _load("turn_old_run_loop", ROOT / "study/loop_body_map/run_loop.py")   # home map, digests
SC = RL.SC
SUMS_SHA = "c2925419028cb71b0425d7974eddaae4b8a4a48cc2f4c57687b028c642d3f094"
SEEDS, HOSTS = tuple(range(101, 111)), ("cw", "ccw")
OTHER = {"cw": "ccw", "ccw": "cw"}
ARMS = tuple((m, p) for m in ("self", "swap") for p in ("fork", "hold", "ramp", "cross", "release"))
ARMS += (("flat", "fork"), ("flat", "hold"), ("tiny_self", "fork"), ("tiny_swap", "fork"),
         ("self", "plus"), ("self", "minus"))
HOLD = {"self": "self_hold", "swap": "swap_hold", "flat": "flat_hold",
        "tiny_self": "self_hold", "tiny_swap": "swap_hold"}
EXCHANGE = "shared-mass-v1"
MAIN, CROSS = (12, 12), (-12, 12)
BLOCKS, LATE = 24, slice(20, 25)
MATCH, LEAD, CLEAN, WHOLE, DRIFT = 0.40, 0.20, 0.80, 0.65, 0.20
SHAPES = {"t": (25,), "body": (25, 128, 128), "A0": (3, 128, 128), "A1": (3, 128, 128),
          "food": (25,), "low": (24,)}
HASHES = ("npz_sha256", "host_sha256", "donor_sha256", "start_sha256", "state_sha256",
          "map_sha256", "end_sha256")


class Invalid(ValueError):
    pass


def require(ok, what):
    if not ok:
        raise Invalid(what)


def file_sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def roll(x, by):
    return np.roll(x, by, axis=(0, 1))


# ------------------------------- reading pictures -------------------------------
def ranked(body):
    r = SC.average_ranks(body).reshape(body.shape)
    r = r - r.mean()
    size = math.sqrt(float((r * r).sum()))
    require(size > 0, "a density picture is constant")
    return r / size


def nearby(x):
    """Sum over the wrapped 32 x 32 window about each cell."""
    for axis in (0, 1):
        c = np.cumsum(np.concatenate([x, np.take(x, range(32), axis=axis)], axis=axis), axis=axis)
        x = np.take(c, range(32, 160), axis=axis) - np.take(c, range(128), axis=axis)
        x = np.roll(x, 17, axis=axis)
    return x


class Ruler:
    """The home body placed at home, at plus and at minus along one axis."""

    def __init__(self, home, axis):
        z = ranked(home)
        self.copies = [z, roll(z, axis), roll(z, (-axis[0], -axis[1]))]
        self.gram = np.array([[float((a * b).sum()) for b in self.copies] for a in self.copies])

    def read(self, z, body):
        c = [float((z * r).sum()) for r in self.copies]
        fit = np.clip(np.linalg.solve(self.gram, c), 0.0, None)
        share = fit / fit.sum() if fit.sum() > 0 else fit
        nearest = np.argmin([nearby((z - r) ** 2) for r in self.copies], axis=0)
        whole = [float(body[nearest == k].sum() / body.sum()) for k in range(3)]
        return {"home": c[0], "match": c[1:], "side": c[1] - c[2],
                "lead": [c[1] - max(c[0], c[2]), c[2] - max(c[0], c[1])],
                "clean": [float(v) for v in share[1:]], "whole": whole[1:]}


def exit_of(reads, hold=None):
    """Call +1, -1 or 0 from 25 readings. hold: readings of the matching hold arm, or None."""
    beyond = [r["side"] - (h["side"] if hold else 0.0) for r, h in zip(reads, hold or reads)]
    limits = (("match", MATCH), ("lead", LEAD), ("clean", CLEAN), ("whole", WHOLE))
    failed = {}
    for k, sign in ((0, 1), (1, -1)):
        failed[sign] = [[n for n, bar in limits if not r[n][k] >= bar]
                        + (["beyond_hold"] if hold and not sign * b >= DRIFT else [])
                        for r, b in zip(reads, beyond)]
    call = next((s for s in (1, -1) if not any(failed[s][LATE])), 0)
    late = reads[LATE]
    mean = lambda v: float(np.mean(v))
    toward = 1 if mean([r["side"] for r in late]) >= 0 else -1
    k = 0 if toward == 1 else 1
    since = None
    if call:
        bad = [i for i, f in enumerate(failed[call]) if f]
        since = bad[-1] + 1 if bad else 0
    return {"call": call, "sustained_from_sample": since, "leans": toward,
            "failed": sorted({n for f in failed[toward][LATE] for n in f}) if not call else [],
            "late": {"plus": mean([r["match"][0] for r in late]),
                     "minus": mean([r["match"][1] for r in late]),
                     "home": mean([r["home"] for r in late]),
                     "side": mean([r["side"] for r in late]),
                     **{n: mean([r[n][k] for r in late]) for n in ("lead", "clean", "whole")}},
            "beyond_hold": mean(beyond[LATE]) if hold else None,
            "beyond_hold_range": [min(beyond[LATE]), max(beyond[LATE])] if hold else None,
            "side_path": [r["side"] for r in reads]}


# ------------------------------- one world -------------------------------
def pattern(call, probe):
    """Native split, and which bodies take the donor's native exit after the swap."""
    own = {h: call[h][f"self_{probe}"] for h in HOSTS}
    split = own["cw"] * own["ccw"] == -1
    follows = {h: bool(split and call[h][f"swap_{probe}"] == own[OTHER[h]]) for h in HOSTS}
    return {"native_split": split, "takes_donor_exit": follows,
            "reciprocal": all(follows.values())}


def judge(call, beyond):
    """call[host][arm] in +1, -1, 0; beyond[host][arm] the late mean response past hold."""
    healthy = all(call[h]["self_plus"] == 1 and call[h]["self_minus"] == -1
                  and call[h]["self_hold"] == 0 for h in HOSTS)
    stable = all(call[h][f"tiny_{m}_fork"] == call[h][f"{m}_fork"]
                 for h in HOSTS for m in ("self", "swap"))
    p = pattern(call, "fork")
    turn = healthy and stable and p["reciprocal"]
    flat = "not asked"
    if turn:
        donor = {h: call[OTHER[h]]["self_fork"] for h in HOSTS}
        same = [call[h]["flat_fork"] == donor[h] for h in HOSTS]
        gap = [donor[h] * (beyond[h]["swap_fork"] - beyond[h]["flat_fork"]) for h in HOSTS]
        flat = ("flat also follows" if all(same) else
                "flat falls short" if not any(same) and min(gap) >= DRIFT else "mixed")
    return {"healthy_probe": healthy, **p, "one_way": sum(p["takes_donor_exit"].values()) == 1,
            "stable_to_tiny": stable, "turn_candidate": turn, "flat": flat}


def status(p):
    """Reading of a world: an unhealthy probe is not a miss."""
    if not p["healthy_probe"]:
        return "unreadable"
    return "candidate" if p["turn_candidate"] else "miss"


def contrasts(beyond, probe, mixes=("swap",)):
    """Directional changes, positive toward plus. The two averages are bookkeeping: they do not
    separate a pure mix effect from a body effect, because the size of the edit varies."""
    own = {h: beyond[h][f"self_{probe}"] for h in HOSTS}
    out = {"self": own, "native_difference": own["cw"] - own["ccw"]}
    for m in mixes:
        new = {h: beyond[h][f"{m}_{probe}"] for h in HOSTS}
        toward, part = {}, {}
        for h in HOSTS:
            gap = own[OTHER[h]] - own[h]
            toward[h] = (new[h] - own[h]) * (1.0 if gap >= 0 else -1.0)
            part[h] = (new[h] - own[h]) / gap if abs(gap) >= DRIFT else None
        out[m] = {"response": new, "toward_donor": toward, "fraction_of_native": part,
                  "directional_change_with_edit": 0.5 * ((own["cw"] + new["ccw"]) - (own["ccw"] + new["cw"])),
                  "directional_change_with_host": 0.5 * ((own["cw"] + new["cw"]) - (own["ccw"] + new["ccw"]))}
    return out


def score_world(recs, home):
    """recs[host][arm] = arrays with 'body'. home = original start density."""
    rulers = {a: Ruler(home, a) for a in (MAIN, CROSS)}
    arms, call, beyond = {}, {}, {}
    for h in HOSTS:
        reads = {}
        for m, p in ARMS:
            name, body = f"{m}_{p}", recs[h][f"{m}_{p}"]["body"]
            z = [ranked(b) for b in body]
            for axis in ((MAIN, CROSS) if p == "hold" else (CROSS,) if p == "cross" else (MAIN,)):
                reads[name, axis] = [rulers[axis].read(a, b) for a, b in zip(z, body)]
        arms[h] = {}
        for m, p in ARMS:
            axis = CROSS if p == "cross" else MAIN
            ref = None if p == "hold" else reads[HOLD[m], axis]
            arms[h][f"{m}_{p}"] = exit_of(reads[f"{m}_{p}", axis], ref)
        call[h] = {n: a["call"] for n, a in arms[h].items()}
        beyond[h] = {n: a["beyond_hold"] for n, a in arms[h].items()}
    tiny = max(abs(beyond[h][f"tiny_{m}_fork"] - beyond[h][f"{m}_fork"])
               for h in HOSTS for m in ("self", "swap"))
    primary = judge(call, beyond)
    return {"status": status(primary), "primary": primary, "calls": call,
            "fork": {**contrasts(beyond, "fork", ("swap", "flat")), "largest_tiny_change": tiny},
            "separate": {**{p: {**pattern(call, p), **contrasts(beyond, p)}
                            for p in ("ramp", "cross")},
                         "release": contrasts(beyond, "release")}, "arms": arms}


# ------------------------------- records -------------------------------
def read_json(path):
    def constant(x):
        raise Invalid(f"{path.name}: non-finite number")
    out = json.loads(path.read_text(), parse_constant=constant)
    require(type(out) is dict, f"{path.name}: not an object")
    return out


def load_source(seed, practice, root):
    """Hashes and home map, chained from the pinned checksum list (practice: from sidecars)."""
    base = root / "study/theseus/results"
    if not practice:
        require(file_sha(base / "SHA256SUMS") == SUMS_SHA, "Theseus checksum list differs")
        sums = {n: s for s, n in (line.split() for line in
                                  (base / "SHA256SUMS").read_text().splitlines())}
    npz, starts, maps = {}, set(), set()
    for h in HOSTS:
        side = base / f"runs/{seed}/{h}.json"
        require(side.is_file(), f"seed {seed}: source sidecar {h}.json is absent")
        meta = read_json(side)
        if not practice:
            require(file_sha(side) == sums[f"runs/{seed}/{h}.json"]
                    and meta["npz_sha256"] == sums[f"runs/{seed}/{h}.npz"],
                    f"seed {seed}: source {h} differs from the checksum list")
        require(meta["seed"] == seed and meta["arm"] == h, f"seed {seed}: wrong source {h}")
        npz[h] = meta["npz_sha256"]
        starts.add(meta["start_sha256"])
        maps.add(meta["map_sha256"])
    start = root / f"study/loop_body_map/results/runs/{seed}/start.npz"
    require(start.is_file(), f"seed {seed}: original start is absent")
    require(starts == {file_sha(start)}, f"seed {seed}: original start differs")
    with np.load(start, allow_pickle=False) as z:
        A = np.array(z["A"])
    M = RL.fixed_body_mirror(A)
    require(maps == {SC.digest(M)}, f"seed {seed}: home map differs")
    return {"npz": npz, "start": starts.pop(), "map": maps.pop(), "M": M, "home": A.sum(axis=0)}


def cues(M):
    """Expected digest list of each probe, one entry per block."""
    pair = lambda a, b: SC.digest((roll(M, (a, b)) + roll(M, (-a, -b))) / 2)
    return {"fork": [pair(12, 12)] * BLOCKS, "hold": [SC.digest(M)] * BLOCKS,
            "ramp": [pair(k, k) for k in (min(12, b + 1) for b in range(BLOCKS))],
            "cross": [pair(-12, 12)] * BLOCKS, "release": ["live"] * BLOCKS,
            "plus": [SC.digest(roll(M, (12, 12)))] * BLOCKS,
            "minus": [SC.digest(roll(M, (-12, -12)))] * BLOCKS}


def load_arm(folder, seed, host, mix, probe, practice, source, cue):
    name = f"{host}_{mix}_{probe}"
    side, npz = read_json(folder / f"{name}.json"), folder / f"{name}.npz"
    step = 10 if practice else 500
    want = {"schema": 1, "seed": seed, "host": host, "mix": mix, "probe": probe,
            "practice": practice, "interval": step, "steps": BLOCKS * step, "finite": True,
            "npz_sha256": file_sha(npz), "host_sha256": source["npz"][host],
            "donor_sha256": source["npz"][OTHER[host]], "start_sha256": source["start"],
            "map_sha256": source["map"], "exchange_rule": EXCHANGE, "valid": True}
    for k, v in want.items():
        require(type(side.get(k)) is type(v) and side[k] == v, f"{k} is missing or wrong")
    for k in HASHES:
        require(type(side.get(k)) is str and re.fullmatch("[0-9a-f]{64}", side[k]),
                f"{k} is not a hash")
    seen = side.get("cue_sha256")
    require(seen == cue or (probe == "release" and seen == "live"),
            "cue_sha256 does not follow the probe")
    for k in ("seconds", "steady_seconds"):
        require(type(side.get(k)) in (int, float) and math.isfinite(side[k]) and side[k] > 0,
                f"{k} is not positive and finite")
    with np.load(npz, allow_pickle=False) as z:
        require(set(SHAPES) <= set(z.files), "array keys are missing")
        rec = {k: np.array(z[k]) for k in SHAPES}
    for k, shape in SHAPES.items():
        kind = np.dtype("<i8" if k == "t" else "<f8")
        require(rec[k].dtype == kind and rec[k].shape == shape, f"{k} has the wrong type or shape")
        require(bool(np.isfinite(rec[k]).all()), f"{k} is not finite")
    require(np.array_equal(rec["t"], np.arange(25) * step), "t does not follow the clock")
    require(min(float(rec[k].min()) for k in ("low", "body", "A0", "A1", "food")) >= -1e-12,
            "negative amount")
    require(float(rec["A0"].min()) >= 0, "negative starting amount")
    total = rec["body"].sum(axis=(1, 2)) + rec["food"]
    require(total[0] > 0, "empty system")
    rec["drift"] = float(np.abs(total / total[0] - 1).max())
    require(rec["drift"] <= 1e-10, "total drifts beyond 1e-10")
    rec["state"] = side["state_sha256"]
    return rec


def gap(a, b):
    """Largest difference relative to max(1, |b|)."""
    return float((np.abs(a - b) / np.maximum(1.0, np.abs(b))).max())


def exchange(a, b):
    """shared-mass-v1: trade the mixtures of q = min(host, donor) mass per cell, keep the excess."""
    h, d = a.sum(axis=0), b.sum(axis=0)
    q = np.minimum(h, d)
    same = (q == 0) | (a == b).all(axis=0)
    one_h, one_d = np.where(same, 1.0, h), np.where(same, 1.0, d)
    return np.where(same, a, (h - q) * (a / one_h) + q * (b / one_d)), same


def moved(new, old):
    return float(0.5 * np.abs(new - old).sum() / old.sum())


def check_pair(recs):
    """The two unperturbed swaps must be one exchange between the two recorded returns."""
    own = {h: recs[h]["self_fork"]["A0"] for h in HOSTS}
    new = {h: recs[h]["swap_fork"]["A0"] for h in HOSTS}
    before, after = own["cw"] + own["ccw"], new["cw"] + new["ccw"]
    require(gap(after, before) <= 1e-12, "the pair does not conserve each channel in each cell")
    sums = {k: {h: x[h].sum(axis=(1, 2)) for h in HOSTS} for k, x in (("b", own), ("a", new))}
    total = {k: v["cw"] + v["ccw"] for k, v in sums.items()}
    require(gap(total["a"], total["b"]) <= 1e-12, "the pair does not conserve channel totals")
    error = 0.0
    for h in HOSTS:
        want, same = exchange(own[h], own[OTHER[h]])
        error = max(error, gap(new[h], want))
        require(error <= 1e-12, f"{h}: swap is not the shared-mass exchange")
        require(np.array_equal(new[h][:, same], own[h][:, same]),
                f"{h}: a cell with nothing to exchange changed")
    return {"cell_residual_abs": float(np.abs(after - before).max()),
            "channel_total_residual_abs": np.abs(total["a"] - total["b"]).tolist(),
            "exchange_error": error,
            "channel_totals": {
                h: {"before": sums["b"][h].tolist(), "after": sums["a"][h].tolist()} for h in HOSTS},
            "reassigned_fraction": {
                m: {h: moved(recs[h][f"{m}_fork"]["A0"], own[h]) for h in HOSTS}
                for m in ("swap", "flat", "tiny_self")}}


def check_host(recs):
    """Relations that must hold between the starting states of one body's 16 arms."""
    base = recs["self_fork"]
    by_mix = {m: recs[f"{m}_fork"] for m in HOLD}
    shown = base["body"][0].astype("<f4")
    out = {"density_error": 0.0, "budget_error": 0.0}
    for m, p in ARMS:
        r, name = recs[f"{m}_{p}"], f"{m}_{p}"
        require(r["state"] == by_mix[m]["state"] and np.array_equal(r["A0"], by_mix[m]["A0"]),
                f"{name}: start differs from other arms of the same mix")
        require(r["food"][0] == base["food"][0], f"{name}: starting food differs")
        err = max(gap(r["body"][0], base["body"][0]), gap(r["A0"].sum(axis=0), r["body"][0]))
        require(err <= 1e-12, f"{name}: starting density differs")
        out["density_error"] = max(out["density_error"], err)
        for x in (r["body"][0], r["A0"].sum(axis=0)):
            require(np.array_equal(x.astype("<f4"), shown), f"{name}: float32 picture differs")
    require(len({r["state"] for r in by_mix.values()}) == 5, "two mixes share one start")
    out["budget_error"] = gap(*(by_mix[m]["A0"].sum(axis=(1, 2)) for m in ("flat", "swap")))
    require(out["budget_error"] <= 1e-12, "flat and swap channel budgets differ")
    share = by_mix["swap"]["A0"].sum(axis=(1, 2)) / by_mix["swap"]["A0"].sum()
    require(gap(by_mix["flat"]["A0"], share[:, None, None] * base["body"][0]) <= 1e-12,
            "flat is not one uniform mix")
    for m in ("self", "swap"):
        require(gap(by_mix[f"tiny_{m}"]["A0"], by_mix[m]["A0"]) <= 1e-7, f"tiny_{m} is not tiny")
    out["conservation_error"] = max(r["drift"] for r in recs.values())
    return out


def load_world(folder, seed, practice, root):
    source = load_source(seed, practice, root)
    want = {f"{h}_{m}_{p}{e}" for h in HOSTS for m, p in ARMS for e in (".npz", ".json")}
    have = {p.name for p in folder.iterdir()}
    require(have == want,
            f"seed {seed}: missing {sorted(want - have)}, extra {sorted(have - want)}")
    cue, recs, errors, checks = cues(source["M"]), {}, [], {}
    for h in HOSTS:
        recs[h] = {}
        for m, p in ARMS:
            try:
                recs[h][f"{m}_{p}"] = load_arm(folder, seed, h, m, p, practice, source, cue[p])
            except Exception as e:   # list every bad arm, skip none
                errors.append(f"seed {seed} {h}_{m}_{p}: {type(e).__name__}: {e}")
        if len(recs[h]) == len(ARMS):
            try:
                checks[h] = check_host(recs[h])
            except Invalid as e:
                errors.append(f"seed {seed} {h}: {e}")
    if not errors:
        try:
            checks["pair"] = check_pair(recs)
        except Invalid as e:
            errors.append(f"seed {seed} pair: {e}")
    require(not errors, "\n".join(errors))
    return recs, source["home"], checks


# ------------------------------- panel -------------------------------
def coin_tail(k, n=len(SEEDS), p=1 / 8):
    return math.fsum(math.comb(n, i) * p ** i * (1 - p) ** (n - i) for i in range(k, n + 1))


def panel(worlds):
    require([w["seed"] for w in worlds] == list(SEEDS), "a panel needs all ten worlds")
    get = lambda key: [w["seed"] for w in worlds if w["primary"][key]]
    out = {k: get(k) for k in ("healthy_probe", "native_split", "one_way", "reciprocal",
                               "stable_to_tiny", "turn_candidate")}
    for name in ("candidate", "miss", "unreadable"):
        out[f"status_{name}"] = [w["seed"] for w in worlds if w["status"] == name]
    out["flat"] = {str(w["seed"]): w["primary"]["flat"] for w in worlds}
    out["all_four_exit"] = [w["seed"] for w in worlds if all(
        w["calls"][h][f"{m}_fork"] for h in HOSTS for m in ("self", "swap"))]
    out["illustration_only"] = {
        "tail": coin_tail(len(out["reciprocal"])), "reciprocal_worlds": len(out["reciprocal"]),
        "assumes": "ten iid worlds, each with four independent fair coins for its four exits; "
                   "not a significance level and not a bound"}
    return out


def score(runs, practice=False, root=None):
    root = root or ROOT
    seeds = (99,) if practice else SEEDS
    require(runs.is_dir(), "--runs is not a folder")
    have = {p.name for p in runs.iterdir() if p.is_dir()}
    require(have == {str(s) for s in seeds},
            f"--runs must hold exactly the seed folders {list(seeds)}, found {sorted(have)}")
    worlds, errors = [], []
    for seed in seeds:
        try:
            recs, home, checks = load_world(runs / str(seed), seed, practice, root)
            if not errors:
                worlds.append({"seed": seed, **score_world(recs, home), "checks": checks})
        except Exception as e:
            errors.append(f"seed {seed}: {type(e).__name__}: {e}")
    require(not errors, "\n".join(errors))
    return {"study": "turn", "schema": 1, "practice": practice, "discovery_screen": True,
            "exchange_rule": EXCHANGE,
            "limits": {"match": MATCH, "lead": LEAD, "clean": CLEAN, "whole": WHOLE,
                       "beyond_hold": DRIFT},
            "panel": None if practice else panel(worlds), "worlds": worlds}


def main(argv):
    ap = argparse.ArgumentParser(allow_abbrev=False)
    ap.add_argument("--runs", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--practice", action="store_true")
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args(argv)
    try:
        require(a.check == a.out.exists(), "--out must be new, or an existing score with --check")
        result = score(a.runs, a.practice)
        text = json.dumps(result, indent=1, sort_keys=True, allow_nan=False) + "\n"
        if a.check:
            same = a.out.read_text() == text
            print("score matches" if same else "score DIFFERS")
            return 0 if same else 2
        with open(a.out, "x") as f:
            f.write(text)
    except (ValueError, OSError) as e:
        print(f"INVALID, nothing written:\n{e}", file=sys.stderr)
        return 1
    for w in result["worlds"]:
        p, f, part = w["primary"], w["fork"], w["checks"]["pair"]["reassigned_fraction"]["swap"]
        name = "unreadable (unhealthy probe)" if w["status"] == "unreadable" else w["status"]
        print(w["seed"], name,
              f"healthy={p['healthy_probe']} split={p['native_split']} "
              f"reciprocal={p['reciprocal']} stable={p['stable_to_tiny']} flat={p['flat']!r} "
              f"native={f['native_difference']:+.3f} "
              f"edit_change={f['swap']['directional_change_with_edit']:+.3f} "
              f"reassigned={100 * part['cw']:.3g}%/{100 * part['ccw']:.3g}%")
    print("PRACTICE, not a study result" if a.practice else "wrote " + a.out.name)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
