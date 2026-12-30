"""Independent check of the channel transplant inputs and captured first steps. NumPy only.

Written from the study contract and the pre-run exchange decision (shared-mass-v1). Imports no runner or scorer. The one-step replay is the earlier
published pure NumPy implementation, study/loop_body_map/independent/replay.py.

    python -B study/turn/independent/check.py static --root ROOT --seeds 101-110 --out NEW.json
    python -B study/turn/independent/check.py captures --root ROOT --runs DIR --seeds 101-102 \\
        --out NEW.json

ROOT holds study/theseus and study/loop_body_map results. Seed 99 is the rehearsal (--practice);
it has no frozen checksum lists, so only its sidecars are checked. `static` advances no time.
`captures` takes one replay step per arm and is for real captured outputs.

Not checked: trajectories after update 1, end_sha256 (the end G is not saved), food and low
between the saved samples.
"""
import argparse
import hashlib
import importlib.util
import json
import math
import sys
from fractions import Fraction
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
SUMS_SHA256 = "c2925419028cb71b0425d7974eddaae4b8a4a48cc2f4c57687b028c642d3f094"
HOSTS = ("cw", "ccw")
EXCHANGE_RULE = "shared-mass-v1"
PAIR_TOL = 1e-12
PROBES = ("fork", "hold", "ramp", "cross", "release")
ARMS = tuple((h, m, p) for h in HOSTS for m, p in
             [(m, p) for m in ("self", "swap") for p in PROBES]
             + [("flat", "fork"), ("flat", "hold"), ("tiny_self", "fork"), ("tiny_swap", "fork"),
                ("self", "plus"), ("self", "minus")])
MIXES = ("self", "swap", "flat", "tiny_self", "tiny_swap")
BLOCKS = 24
# Allowed |captured A0 - rebuilt A0|, relative to the cell total. Far below the 1e-9 tiny control.
A0_TOL = 1e-14
A1_TOL = 1e-9


class CheckError(RuntimeError):
    pass


def require(ok, what):
    if not ok:
        raise CheckError(what)


def arm_id(host, mix, probe):
    return f"{host}_{mix}_{probe}"


def digest(*arrays):
    h = hashlib.sha256()
    for a in arrays:
        h.update(np.ascontiguousarray(a, dtype="<f8").tobytes())
    return h.hexdigest()


def file_sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def body_map(A0):
    """Rank map of the start body: emptiest cell 0.021, densest 0.012, ties averaged."""
    a = np.asarray(A0, np.float64).sum(axis=0)
    levels = np.linspace(0.012, 0.021, a.size)[::-1]
    s = np.sort(a, axis=None)
    lo = np.searchsorted(s, a, side="left")
    hi = np.searchsorted(s, a, side="right")
    return 0.5 * (levels[lo] + levels[hi - 1])


# ------------------------------- variants -------------------------------
def exchange_sites(host, donor):
    """Sites that trade: both occupied and the two channel vectors not already identical."""
    return (host.sum(axis=0) > 0) & (donor.sum(axis=0) > 0) & (host != donor).any(axis=0)


def shared_exchange(host, donor):
    """Trade q = min(h, d) in each body's local proportions and keep the host's excess.

    Every term is nonnegative. Where q is the whole donor the traded part is the donor vector itself.
    """
    h, d = host.sum(axis=0), donor.sum(axis=0)
    q = np.minimum(h, d)
    mine = host / np.where(h > 0, h, 1.0)
    theirs = donor / np.where(d > 0, d, 1.0)
    taken = np.where(q == d, donor, q * theirs)
    return np.where(exchange_sites(host, donor), (h - q) * mine + taken, host)


def variants(host, donor, seed, host_name):
    """The five starting bodies of one host."""
    rho = host.sum(axis=0)
    swap = shared_exchange(host, donor)
    share = swap.sum(axis=(1, 2)) / swap.sum()
    flat = np.where(rho > 0, rho * share[:, None, None], host)
    z = np.random.default_rng(1000 * seed + HOSTS.index(host_name)).standard_normal(host.shape)

    def tiny(x):
        b = x * (1.0 + 1e-9 * z)
        t = b.sum(axis=0)
        return np.where(rho > 0, b * (rho / np.where(t > 0, t, 1.0)), x)

    return {"self": host, "swap": swap, "flat": flat, "tiny_self": tiny(host), "tiny_swap": tiny(swap)}


def lost_support(x, host, donor, seed, name, mix):
    """Zeros in x where the construction has a positive entry, as (avoidable, unavoidable) counts.

    Unavoidable means the exact rational value rounds to zero: at most half the least float64.
    """
    base = variants(host, donor, seed, name)
    rho, rho_d = host.sum(axis=0), donor.sum(axis=0)
    swapped = mix in ("swap", "tiny_swap")
    use = exchange_sites(host, donor)
    if swapped:
        # support of the mathematical mixture: the donor's channels, plus the host's where it keeps an excess
        support = np.where(use, (donor > 0) | ((rho > rho_d) & (host > 0)), host > 0)
    elif mix == "flat":
        share = base["swap"].sum(axis=(1, 2)) / base["swap"].sum()
        support = np.where(rho > 0, share[:, None, None] > 0, host > 0)
    else:
        support = host > 0
    if mix.startswith("tiny"):
        z = np.random.default_rng(1000 * seed + HOSTS.index(name)).standard_normal(host.shape)
        factor = 1.0 + 1e-9 * z
        t = (base["swap" if swapped else "self"] * factor).sum(axis=0)
    half = Fraction(1, 2 ** 1075)
    counts = [0, 0]
    for i in zip(*np.nonzero(support & (x == 0))):
        c, cell = i[0], i[1:]
        if swapped and use[cell]:
            h, d = Fraction(float(rho[cell])), Fraction(float(rho_d[cell]))
            q = min(h, d)
            exact = (h - q) * Fraction(float(host[i])) / h + q * Fraction(float(donor[i])) / d
        elif mix == "flat" and rho[cell] > 0:
            exact = Fraction(float(rho[cell])) * Fraction(float(share[c]))
        else:
            exact = Fraction(float(host[i]))
        # a perturbation of an entry that is already representable must not remove it
        if mix.startswith("tiny") and base["swap" if swapped else "self"][i] > 0 and t[cell] > 0:
            exact *= Fraction(float(factor[i])) * Fraction(float(rho[cell])) / Fraction(float(t[cell]))
        counts[int(exact <= half)] += 1
    return tuple(counts)


def moved(a, b):
    """Share of the host mass that changes channel; also the density weighted local gap."""
    return float(0.5 * np.abs(a - b).sum() / b.sum())


def preservation(x, host):
    rho, new = host.sum(axis=0), x.sum(axis=0)
    total = float(rho.sum())
    return {"float32_pixels_differing": int((new.astype(np.float32) != rho.astype(np.float32)).sum()),
            "float64_sites_differing": int((new != rho).sum()),
            "site_residual": float((np.abs(new - rho) / np.maximum(1.0, np.abs(rho))).max()),
            "total_residual": float(abs(new.sum() - total) / max(1.0, abs(total))),
            "negative_entries_new": int(((x < 0) & ~(host < 0)).sum()),
            "minimum": float(x.min()), "finite": bool(np.isfinite(x).all())}


def budget_residual(flat, swap):
    a, b = flat.sum(axis=(1, 2)), swap.sum(axis=(1, 2))
    return float((np.abs(a - b) / np.maximum(1.0, np.abs(b))).max())


def pair_conservation(a, b, new_a, new_b):
    """The two exchanged bodies together must hold what the two originals held, site and channel."""
    before, after = a + b, new_a + new_b
    site = np.abs(after - before)
    total_before, total_after = before.sum(axis=(1, 2)), after.sum(axis=(1, 2))
    total = np.abs(total_after - total_before)
    scaled_site = float((site / np.maximum(1.0, np.abs(before))).max())
    scaled_total = float((total / np.maximum(1.0, np.abs(total_before))).max())
    return {"site_absolute_residual": float(site.max()), "site_scaled_residual": scaled_site,
            "channel_totals_before": total_before.tolist(), "channel_totals_after": total_after.tolist(),
            "channel_total_absolute_residual": total.tolist(), "channel_total_scaled_residual": scaled_total,
            "third_channel_total_before": float(total_before[2]),
            "third_channel_total_after": float(total_after[2]),
            "passes": bool(scaled_site <= PAIR_TOL and scaled_total <= PAIR_TOL)}


def contrast(a, b):
    """Spatial overlap, overall channel mix gap and local mix gap of two bodies."""
    ra, rb = a.sum(axis=0), b.sum(axis=0)
    p, q = ra / ra.sum(), rb / rb.sum()
    w = np.where((ra > 0) & (rb > 0), np.minimum(p, q), 0.0)
    fa = a / np.where(ra > 0, ra, 1.0)
    fb = b / np.where(rb > 0, rb, 1.0)
    local = 0.5 * np.abs(fa - fb).sum(axis=0)
    share = lambda x: x.sum(axis=(1, 2)) / x.sum()
    return {"overlap": float(np.minimum(p, q).sum()),
            "overall_mix_gap": float(0.5 * np.abs(share(a) - share(b)).sum()),
            "local_mix_gap": float((w * local).sum() / w.sum()),
            "shares_a": share(a).tolist(), "shares_b": share(b).tolist()}


def host_audit(host, donor, seed, name):
    v = variants(host, donor, seed, name)
    rho, rho_d = host.sum(axis=0), donor.sum(axis=0)
    mass = float(rho.sum())
    lost = (rho > 0) & ~(rho_d > 0)
    out = {"mixes": {}, "empty_host_cells": int((rho == 0).sum()),
           "empty_donor_on_occupied_host_cells": int(lost.sum()),
           "empty_donor_host_mass_share": float(rho[lost].sum() / mass),
           "donor_below_1e-30_nonzero_cells": int(((rho_d > 0) & (rho_d <= 1e-30) & (rho > 0)).sum()),
           "donor_below_1e-30_host_mass_share": float(rho[(rho_d > 0) & (rho_d <= 1e-30)].sum() / mass),
           "host_minimum": float(host.min()),
           "host_positive_entries_below_1e-12": int(((host > 0) & (host < 1e-12)).sum()),
           "host_smallest_positive_entry": float(host[host > 0].min())}
    for mix, x in v.items():
        row = preservation(x, host)
        row["moved_from_host"] = moved(x, host)
        row["positive_entries_zeroed"], row["positive_entries_underflow_unavoidable"] = \
            lost_support(x, host, donor, seed, name, mix)
        row["subnormal_entries"] = int(((x > 0) & (x < np.finfo(np.float64).tiny)).sum())
        out["mixes"][mix] = row
    out["mixes"]["self"]["bit_exact_host"] = v["self"].tobytes() == host.tobytes()
    out["flat_channel_budget_residual"] = budget_residual(v["flat"], v["swap"])
    out["tiny_self_moved_from_self"] = moved(v["tiny_self"], host)
    out["tiny_swap_moved_from_swap"] = moved(v["tiny_swap"], v["swap"])
    for k, base in (("tiny_self", "self"), ("tiny_swap", "swap")):
        # cells where leaving the perturbation out would exceed the captured A0 tolerance
        out[f"{k}_detectable_cells"] = int((np.abs(v[k] - v[base]) > A0_TOL * rho + 1e-300).any(axis=0).sum())
    out["swap_over_tiny"] = out["mixes"]["swap"]["moved_from_host"] / out["tiny_self_moved_from_self"]
    out["flat_moved_from_swap"] = moved(v["flat"], v["swap"])
    out["passes"] = bool(
        all(r["finite"] and r["site_residual"] <= 1e-12 and r["total_residual"] <= 1e-12
            and r["negative_entries_new"] == 0 and r["float32_pixels_differing"] == 0
            and r["positive_entries_zeroed"] == 0 for r in out["mixes"].values())
        and out["tiny_self_detectable_cells"] > 0 and out["tiny_swap_detectable_cells"] > 0
        and out["flat_channel_budget_residual"] <= 1e-12 and out["mixes"]["self"]["bit_exact_host"])
    return out


# ------------------------------- inputs -------------------------------
def read_sums(path):
    return {n: s for s, _, n in (l.partition("  ") for l in Path(path).read_text().splitlines())}


def load_seed(root, seed):
    """Verified archived inputs of one seed."""
    root = Path(root)
    th, lb = root / "study/theseus", root / "study/loop_body_map"
    practice = seed == 99
    require(practice or 101 <= seed <= 110, f"seed {seed} is not a study or rehearsal seed")
    start_npz = lb / f"results/runs/{seed}/start.npz"
    start_side = json.loads((start_npz.parent / "start.meta.json").read_text())
    start_sha = file_sha(start_npz)
    require(start_side["npz_sha256"] == start_sha and start_side["seed"] == seed, "start sidecar")
    sums = manifest = None
    if not practice:
        require(file_sha(th / "results/SHA256SUMS") == SUMS_SHA256, "Theseus SHA256SUMS differs")
        sums = read_sums(th / "results/SHA256SUMS")
        manifest = file_sha(th / "frozen/manifest.json")
        frozen = json.loads((th / "frozen/manifest.json").read_text())["files"]
        for name in (f"study/loop_body_map/results/runs/{seed}/start.npz",
                     f"study/loop_body_map/results/runs/{seed}/start.meta.json",
                     "study/loop_body_map/results/SHA256SUMS"):
            require(frozen[name] == file_sha(root / name), f"differs from frozen provenance: {name}")
        old = read_sums(lb / "results/SHA256SUMS")
        for n in ("start.npz", "start.meta.json"):
            require(old[f"runs/{seed}/{n}"] == file_sha(start_npz.parent / n), f"old checksum of {n}")
    with np.load(start_npz, allow_pickle=False) as z:
        A, G, F = z["A"], z["G"], z["F"]
    start_state = digest(A, G, F)
    require(start_side["start_state_sha256"] == start_state, "start state digest")
    M = body_map(A)
    hosts = {}
    for name in HOSTS:
        npz = th / f"results/runs/{seed}/{name}.npz"
        side = json.loads(npz.with_suffix(".json").read_text())
        sha = file_sha(npz)
        require(side["npz_sha256"] == sha and side["seed"] == seed and side["arm"] == name
                and side["practice"] is practice, f"{name} sidecar")
        require(side["start_sha256"] == start_sha and side["state_sha256"] == start_state,
                f"{name} did not start from this start")
        require(side["map_sha256"] == digest(M), f"{name} map digest")
        if not practice:
            require(side["manifest_sha256"] == manifest, f"{name} manifest digest")
            for n in (f"{name}.npz", f"{name}.json"):
                require(sums[f"runs/{seed}/{n}"] == file_sha(npz.parent / n), f"frozen checksum of {n}")
        with np.load(npz, allow_pickle=False) as z:
            t, gA, gG, gF = z["gate_t"], z["gate_A"], z["gate_G"], z["gate_F"]
        N = 10 if practice else 500
        require(t.tolist() == [32 * N * k for k in range(1, 6)], f"{name} gate times")
        require(all(x.dtype == np.float64 for x in (gA, gG, gF)), "gate arrays are not float64")
        # index 3 is update 64,000 and index 4 is 80,000 (32 N k in the rehearsal)
        hosts[name] = {"A": gA[4], "G": gG[4], "F": gF[4], "A64": gA[3], "sha": sha}
    return {"seed": seed, "practice": practice, "interval": 10 if practice else 500,
            "M": M, "start_sha": start_sha, "hosts": hosts}


def static_audit(root, seeds):
    out = {"schema": 1, "kind": "setup facts, no update was run",
           "exchange_rule": EXCHANGE_RULE, "seeds": {}}
    for seed in seeds:
        s = load_seed(root, seed)
        cw, ccw = s["hosts"]["cw"], s["hosts"]["ccw"]
        N = s["interval"]
        swaps = [shared_exchange(cw["A"], ccw["A"]), shared_exchange(ccw["A"], cw["A"])]
        row = {"pair": pair_conservation(cw["A"], ccw["A"], *swaps),
               "inputs": {"cw_sha256": cw["sha"], "ccw_sha256": ccw["sha"],
                          "start_sha256": s["start_sha"], "map_sha256": digest(s["M"]),
                          "state_sha256": {h: {m: digest(x, s["hosts"][h]["G"], s["hosts"][h]["F"])
                                               for m, x in variants(s["hosts"][h]["A"],
                                                                    s["hosts"][other(h)]["A"], seed, h).items()}
                                           for h in HOSTS}},
               "contrast_cw_vs_ccw": {f"update_{128 * N}": contrast(cw["A64"], ccw["A64"]),
                                      f"update_{160 * N}": contrast(cw["A"], ccw["A"])},
               "hosts": {h: host_audit(s["hosts"][h]["A"], s["hosts"][other(h)]["A"], seed, h)
                         for h in HOSTS}}
        out["seeds"][str(seed)] = row
    out["all_pass"] = all(r["pair"]["passes"] and all(h["passes"] for h in r["hosts"].values())
                          for r in out["seeds"].values())
    return out


def other(host):
    return HOSTS[1 - HOSTS.index(host)]


# ------------------------------- captures -------------------------------
def cues(M, probe, interval):
    """The 24 sensor maps of one arm, None for live food."""
    r = lambda y, x: np.roll(M, (y, x), axis=(0, 1))
    mean = lambda a, b: 0.5 * (a + b)
    if probe == "release":
        return [None] * BLOCKS
    if probe == "ramp":
        ks = [min(12, 1 + (b * interval) // interval) for b in range(BLOCKS)]
        maps = {k: mean(r(k, k), r(-k, -k)) for k in set(ks)}
        return [maps[k] for k in ks]
    m = {"hold": lambda: M, "plus": lambda: r(12, 12), "minus": lambda: r(-12, -12),
         "fork": lambda: mean(r(12, 12), r(-12, -12)),
         "cross": lambda: mean(r(-12, 12), r(12, -12))}[probe]()
    return [m] * BLOCKS


def cue_digests(maps):
    seen = {}
    return ["live" if m is None else seen.setdefault(id(m), digest(m)) for m in maps]


def replay_step():
    """One update through the published NumPy replay: step(A, G, F, sensed or None) -> A."""
    path = HERE.parents[1] / "loop_body_map" / "independent" / "replay.py"
    spec = importlib.util.spec_from_file_location("published_replay", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    eng = mod.Engine()
    return lambda A, G, F, sensed: eng.step(A, G, F, eng.cue(F if sensed is None else sensed))[0]


def check_arm(folder, source, arm, expected, step):
    host, mix, probe = arm
    name = arm_id(*arm)
    h, N = source["hosts"][host], source["interval"]
    npz, side = folder / f"{name}.npz", folder / f"{name}.json"
    require(npz.is_file() and side.is_file(), "missing arm file")

    def no_constant(x):
        raise CheckError(f"non-finite JSON value {x}")

    meta = json.loads(side.read_text(), parse_constant=no_constant)
    maps = cues(source["M"], probe, N)
    want = {"schema": 1, "seed": source["seed"], "host": host, "mix": mix, "probe": probe,
            "practice": source["practice"], "interval": N, "steps": BLOCKS * N,
            "npz_sha256": file_sha(npz), "host_sha256": h["sha"],
            "donor_sha256": source["hosts"][other(host)]["sha"], "start_sha256": source["start_sha"],
            "map_sha256": digest(source["M"]), "cue_sha256": cue_digests(maps), "finite": True,
            "exchange_rule": EXCHANGE_RULE, "valid": True}
    for key, value in want.items():
        require(meta.get(key) == value and type(meta.get(key)) is type(value), f"sidecar {key}")
    for key in ("seconds", "steady_seconds"):
        v = meta.get(key)
        require(type(v) in (int, float) and v > 0 and (type(v) is int or math.isfinite(v)), f"sidecar {key}")
    end = meta.get("end_sha256")
    require(isinstance(end, str) and len(end) == 64, "sidecar end_sha256")

    shape = h["A"].shape
    shapes = {"t": (25,), "body": (25,) + shape[1:], "A0": shape, "A1": shape,
              "food": (25,), "low": (24,)}
    with np.load(npz, allow_pickle=False) as z:
        require(set(shapes) <= set(z.files), "npz keys")
        d = {k: z[k] for k in shapes}
    for k, v in d.items():
        require(v.shape == shapes[k] and v.dtype == np.dtype("<i8" if k == "t" else "<f8")
                and bool(np.isfinite(v).all()), f"npz array {k}")
    require(d["t"].tolist() == [i * N for i in range(25)], "sample times")

    host_A, A0 = h["A"], d["A0"]
    x = expected[mix]
    rho = host_A.sum(axis=0)
    # G and F of the run are bound here: the digest must hold with the archived host fields.
    require(meta.get("state_sha256") == digest(A0, h["G"], h["F"]), "state_sha256 (A0, host G, host F)")
    if mix == "self":
        require(A0.tobytes() == host_A.astype("<f8").tobytes(), "self is not the bit-exact host")
    err = np.abs(A0 - x)
    require(bool((err <= A0_TOL * np.abs(rho) + 1e-300).all()), "A0 differs from the rebuilt variant")
    require(not (A0 < 0).any(), "A0 has a negative entry")
    avoidable, underflow = lost_support(A0, host_A, source["hosts"][other(host)]["A"], source["seed"], host, mix)
    require(avoidable == 0, f"{avoidable} positive channel entries were removed")
    keep = preservation(A0, host_A)
    require(keep["float32_pixels_differing"] == 0, "displayed density differs from the host")
    require(keep["site_residual"] <= 1e-12 and keep["total_residual"] <= 1e-12, "density budget")
    if mix == "flat":
        require(budget_residual(A0, expected["swap"]) <= 1e-12, "flat channel budgets")
    require(np.abs(d["body"][0] - A0.sum(axis=0)).max() <= 1e-12, "body[0] is not A0")
    F_total = float(h["F"].sum())
    require(abs(d["food"][0] - F_total) <= 1e-12 * max(1.0, abs(F_total)), "food[0]")
    require(d["low"].min() >= -1e-12, "low below -1e-12")
    mass = d["body"].sum(axis=(1, 2)) + d["food"]
    start = float(A0.sum()) + F_total
    drift = float(np.abs(mass - start).max() / abs(start))
    require(drift <= 1e-10, "conservation drift")

    sensed = maps[0]
    predicted = step(A0, h["G"], h["F"], sensed)
    a1_error = float(np.abs(predicted - d["A1"]).max())
    require(a1_error <= A1_TOL, f"A1 differs from the replayed step by {a1_error:.3g}")
    row = {"positive_entries_underflow_unavoidable": underflow, "A0_max_error": float(err.max()), "A1_max_error": a1_error, "drift": drift,
           "state_sha256": meta["state_sha256"]}
    if probe == "fork":   # how far a wrong map (hold) would move A1
        wrong = step(A0, h["G"], h["F"], source["M"])
        row["wrong_map_separation"] = float(np.abs(wrong - d["A1"]).max())
    return row


def check_seed(runs, source, step):
    folder = Path(runs) / str(source["seed"])
    failures, arms = [], {}
    names = {f"{arm_id(*a)}.{e}" for a in ARMS for e in ("npz", "json")}
    found = {p.name for p in folder.iterdir()} if folder.is_dir() else set()
    failures += [f"unexpected file {n}" for n in sorted(found - names)]
    expected = {h: variants(source["hosts"][h]["A"], source["hosts"][other(h)]["A"], source["seed"], h)
                for h in HOSTS}
    for arm in ARMS:
        try:
            arms[arm_id(*arm)] = check_arm(folder, source, arm, expected[arm[0]], step)
        except (CheckError, OSError, KeyError, ValueError) as e:
            failures.append(f"{arm_id(*arm)}: {e}")
    for host in HOSTS:
        for mix in MIXES:
            states = {arms[arm_id(*a)]["state_sha256"] for a in ARMS
                      if a[:2] == (host, mix) and arm_id(*a) in arms}
            if len(states) > 1:
                failures.append(f"{host}_{mix}: the start differs between probes")
    pair = None
    try:    # on the recorded starts themselves; all swap probes of a host share one state digest
        new = []
        for host in HOSTS:
            with np.load(folder / f"{arm_id(host, 'swap', 'fork')}.npz", allow_pickle=False) as z:
                new.append(z["A0"])
        pair = pair_conservation(source["hosts"]["cw"]["A"], source["hosts"]["ccw"]["A"], *new)
        if not pair["passes"]:
            failures.append("pair: the recorded exchange does not conserve the two bodies")
    except (OSError, KeyError, ValueError) as e:
        failures.append(f"pair: {e}")
    return {"valid": not failures, "arms_checked": len(arms), "failures": failures, "arms": arms, "pair": pair}


def parse_seeds(text):
    out = []
    for part in text.split(","):
        a, _, b = part.partition("-")
        out += range(int(a), int(b or a) + 1)
    require(out and len(set(out)) == len(out), "bad seed list")
    return out


def main(argv):
    ap = argparse.ArgumentParser(allow_abbrev=False)
    ap.add_argument("mode", choices=("static", "captures"))
    ap.add_argument("--root", type=Path, required=True)
    ap.add_argument("--runs", type=Path)
    ap.add_argument("--seeds", default="101-110")
    ap.add_argument("--practice", action="store_true")
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args(argv)
    if (a.mode == "captures") != (a.runs is not None):
        ap.error("--runs goes with captures only")
    try:
        require(not a.out.exists(), "the output file already exists")
        seeds = [99] if a.practice else parse_seeds(a.seeds)
        require(a.practice or 99 not in seeds, "seed 99 needs --practice")
        if a.mode == "static":
            result = static_audit(a.root, seeds)
            ok = result["all_pass"]
        else:
            step = replay_step()
            result = {"schema": 1, "exchange_rule": EXCHANGE_RULE, "practice": a.practice, "seeds": {
                str(s): check_seed(a.runs, load_seed(a.root, s), step) for s in seeds}}
            ok = result["all_valid"] = all(r["valid"] for r in result["seeds"].values())
        with open(a.out, "x") as f:
            json.dump(result, f, indent=1, sort_keys=True, allow_nan=False)
    except (CheckError, OSError, KeyError, ValueError) as e:
        print(f"ERROR {type(e).__name__}: {e}", file=sys.stderr)
        return 1
    print("PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
