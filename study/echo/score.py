"""Independent scorer of the OSCILLIS echo screen (World 102). NumPy only; see PROTOCOL.md.

    python -B -u study/echo/score.py --stage 1 --runs DIR --out NEW/gate.json
    python -B -u study/echo/score.py --stage 2 --runs DIR --out NEW/score.json [--replay]

Exit 0: a valid result was saved (a scientific stop or a negative result included).
Exit 1: the captures or controls could not be validated; the result says valid false.
Exit 2: nothing was written (the output exists or cannot be created).
Imports no runner. Advances no world, except the two single steps per arm of --replay.
"""
import argparse
import hashlib
import importlib.util
import io
import json
import math
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def _module(name, rel):
    spec = importlib.util.spec_from_file_location(name, ROOT / rel)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


CHECK = _module("echo_turn_check", "study/turn/independent/check.py")
digest = CHECK.digest

SEED, HOSTS, STEPS = 102, ("cw", "ccw"), 12000
ARMS = {1: ("self", "full", "upper", "lower", "both", "tiny"),
        2: ("self", "retained", "echo", "reverse", "shuffle", "tiny")}
T = (0, 1) + tuple(range(500, 11501, 500)) + (11999, 12000)
LATE = (10000, 10500, 11000, 11500, 12000)
LATE_I = [T.index(t) for t in LATE]
# A.brief.local.json regions, increasing center row
MASK_SHA = ("55182b62207187d6a6c8f5c8995aded576c8225e82fc79ab962b93561b3fef67",
            "32f5f9bcd69d29c54f0693cfffbc2e29c989f0a32a62670c840435c32a961d11",
            "88051fbd60d2f8cedef0a65f914cf5011268d48ca433138252bd5853cf0ff1b3",
            "3a2a1440574accaacc1d3b9a4c2ebe95c4e9dbd15f9c9abc34022c7582af0c0f",
            "4166d0ff8ddc8a02b0e16af59144242a54981135e7e624dc7f38ca47414a4794",
            "0287b189ef3935e621d55cdddcd296b039fba4b88aaa92e964bf7091020c8764",
            "35efa159ca472975d391df42738a9d5ffcceb1ceb3e7885bb5d2614b31c80424")
NEIGH, CORES = (0, 1, 2, 3, 6), (4, 5)
DISKS = ((67, 57), (99, 99))
RADIUS = 10
SHARE = 1.0 - 1e-8            # tiny: share of the standard exchange (stage 1) or of delta (stage 2)
START_TOL = 1e-14             # rebuilt exchange vs captured start, relative to the cell total
TOL = 1e-12                   # scaled mass residuals and local proportions
DOSE_REL = 1e-10
LOW_TOL, DRIFT_TOL, REPLAY_TOL = -1e-12, 1e-10, 1e-9
SEP_GATE, SEP_DENSITY, SEP_MIX, HALF, COS_MAX = 0.002, 0.04, 0.01, 0.5, 0.25
SHUFFLE_SEED = 20261231


class Invalid(RuntimeError):
    pass


def require(ok, what):
    if not ok:
        raise Invalid(what)


def other(h):
    return HOSTS[1 - HOSTS.index(h)]


# ------------------------------- geometry -------------------------------
def disks():
    y, x = np.indices((128, 128))
    out = []
    for r, c in DISKS:
        dy, dx = (y - r + 64) % 128 - 64, (x - c + 64) % 128 - 64
        out.append(dy * dy + dx * dx <= RADIUS * RADIUS)
    return out


def regions(A_cw, A_ccw):
    """Eight-connected wrapped components of the mean normalized picture, ordered by center row."""
    mean = 0.5 * sum(a.sum(axis=0) / a.sum() for a in (A_cw, A_ccw))
    on = mean > 0.08 * mean.max()
    seen = np.zeros_like(on)
    found = []
    for start in zip(*np.nonzero(on)):
        if seen[start]:
            continue
        seen[start] = True
        stack, cells = [(int(start[0]), int(start[1]))], []
        while stack:
            y, x = stack.pop()                       # unwrapped coordinates, for the center
            cells.append((y, x))
            for a in (-1, 0, 1):
                for b in (-1, 0, 1):
                    p = ((y + a) % 128, (x + b) % 128)
                    if on[p] and not seen[p]:
                        seen[p] = True
                        stack.append((y + a, x + b))
        u = np.array(cells)
        mask = np.zeros_like(on)
        mask[u[:, 0] % 128, u[:, 1] % 128] = True
        if mean[mask].sum() > 0.01:
            w = mean[u[:, 0] % 128, u[:, 1] % 128]
            found.append((float(u[:, 0] @ w / w.sum()) % 128, mask))
    masks = [m for _, m in sorted(found, key=lambda z: z[0])]
    require(tuple(hashlib.sha256(m.tobytes()).hexdigest() for m in masks) == MASK_SHA,
            "region masks differ from the committed hashes")
    return masks


def load_archive(root=ROOT):
    s = CHECK.load_seed(root, SEED)
    hosts = {h: {k: s["hosts"][h][k] for k in "AGF"} for h in HOSTS}
    masks = regions(hosts["cw"]["A"], hosts["ccw"]["A"])
    return {"hosts": hosts, "M": s["M"], "map_sha": digest(s["M"]), "masks": masks,
            "npz_sha": {h: s["hosts"][h]["sha"] for h in HOSTS}, "start_sha": s["start_sha"]}


# ------------------------------- captures -------------------------------
def exact_files(folder, stage):
    want = {f"{h}_{a}.{e}" for h in HOSTS for a in ARMS[stage] for e in ("npz", "json")}
    got = {p.name for p in folder.iterdir()} if folder.is_dir() else set()
    require(got == want, f"s{stage} files: missing {sorted(want - got)}, unexpected {sorted(got - want)}")


def _pairs(pairs):
    out = dict(pairs)
    require(len(out) == len(pairs), "duplicate JSON key")
    return out


def _constant(x):
    raise Invalid(f"non-finite JSON value {x}")


def read_arm(runs, stage, host, arm, arc, step=None):
    """One validated arm: initial and end state, the late A fields and facts."""
    name = f"s{stage}/{host}_{arm}"
    data = (runs / f"{name}.npz").read_bytes()
    sha = hashlib.sha256(data).hexdigest()
    meta = json.loads((runs / f"{name}.json").read_text(), object_pairs_hook=_pairs,
                      parse_constant=_constant)
    require(isinstance(meta, dict), f"{name}: sidecar is not an object")
    want = {"schema": "echo-v1", "seed": SEED, "stage": stage, "host": host, "arm": arm,
            "lane": ARMS[stage].index(arm), "steps": STEPS, "valid": True,
            "map_sha256": arc["map_sha"], "npz_sha256": sha}
    for k, v in want.items():
        require(type(meta.get(k)) is type(v) and meta[k] == v, f"{name}: sidecar {k}")
    sec = meta.get("seconds")
    require(type(sec) in (int, float) and math.isfinite(sec) and sec > 0, f"{name}: sidecar seconds")

    shapes = {"t": (len(T),), "A": (len(T), 3, 128, 128), "G": (len(T), 9, 128, 128),
              "F": (len(T), 128, 128), "low": (len(T) - 1,)}
    d = {}
    with np.load(io.BytesIO(data), allow_pickle=False) as z:
        require(sorted(z.files) == sorted(shapes), f"{name}: npz keys")
        for k, shape in shapes.items():
            a = z[k]
            require(a.shape == shape and a.dtype == np.dtype("<i8" if k == "t" else "<f8"),
                    f"{name}: shape or dtype of {k}")
            require(bool(np.isfinite(a).all()), f"{name}: {k} is not finite")
            d[k] = a
    del data
    A, G, F = d["A"], d["G"], d["F"]
    require(d["t"].tolist() == list(T), f"{name}: sample times")
    require(float(d["low"].min()) >= LOW_TOL and float(A.min()) >= LOW_TOL
            and float(F.min()) >= LOW_TOL, f"{name}: negative density")
    require(float(A[0].min()) >= 0.0, f"{name}: negative starting A")
    mass = A.sum(axis=(1, 2, 3)) + F.sum(axis=(1, 2))
    drift = float(np.abs(mass - mass[0]).max() / mass[0])
    require(mass[0] > 0 and drift <= DRIFT_TOL, f"{name}: mass drift {drift:.3g}")
    for key, i in (("start_sha256", 0), ("end_sha256", len(T) - 1)):
        require(meta.get(key) == digest(A[i], G[i], F[i]), f"{name}: sidecar {key}")
    out = {"start": tuple(x[0].copy() for x in (A, G, F)),
           "end": tuple(x[-1].copy() for x in (A, G, F)),
           "late": A[LATE_I].copy(), "sha": sha, "drift": drift}
    if step is not None:
        out["replay"] = {}
        for label, i in (("first", 0), ("last", len(T) - 2)):
            err = step((A[i], G[i], F[i]), (A[i + 1], G[i + 1], F[i + 1]), arc["M"])
            require(max(err.values()) <= REPLAY_TOL, f"{name}: {label} step does not replay: {err}")
            out["replay"][label] = err
    return out


def replayer():
    """One update of the earlier pure NumPy replay under the home map, compared with the capture.
    G is compared where the captured cell is occupied above 1e-12 (it is a mass weighted mean)."""
    eng = _module("echo_replay", "study/loop_body_map/independent/replay.py").Engine()
    cue = {}

    def step(before, after, M):
        if "c" not in cue:
            cue["c"] = eng.cue(M)
        A, G, F = eng.step(*before, cue["c"])[:3]
        on = after[0].sum(axis=0) > 1e-12
        return {"A": float(np.abs(A - after[0]).max()), "F": float(np.abs(F - after[2]).max()),
                "G": float(np.abs(G - after[1])[:, on].max()) if on.any() else 0.0}

    return step


def same(a, b):
    return a.shape == b.shape and a.tobytes() == b.tobytes()


# ------------------------------- stage 1 -------------------------------
def stage1_start(host_A, donor_A, arm):
    """The required starting A of one stage 1 arm, and where it must be bit exact."""
    all_ = np.ones((128, 128), bool)
    if arm == "self":
        return host_A, all_
    upper, lower = disks()
    where = {"full": all_, "upper": upper, "lower": lower}.get(arm, upper | lower)
    x = CHECK.shared_exchange(host_A, donor_A)
    use = CHECK.exchange_sites(host_A, donor_A)
    if arm == "tiny":
        h, d = host_A.sum(axis=0), donor_A.sum(axis=0)
        q = SHARE * np.minimum(h, d)
        mine = host_A / np.where(h > 0, h, 1.0)
        theirs = donor_A / np.where(d > 0, d, 1.0)
        y = (h - q) * mine + q * theirs
        big = y.argmax(axis=0)[None]
        np.put_along_axis(y, big, np.take_along_axis(y, big, 0) + (h - y.sum(axis=0))[None], 0)
        x = np.where(use, y, host_A)
    return np.where(where, x, host_A), ~(where & use)


def check_stage1_starts(arms, arc):
    facts = {}
    for arm in ARMS[1]:
        for h in HOSTS:
            host, donor = arc["hosts"][h], arc["hosts"][other(h)]
            A0, G0, F0 = arms[h, arm]["start"]
            name = f"s1/{h}_{arm}"
            require(same(G0, host["G"]) and same(F0, host["F"]), f"{name}: starting G or F")
            want, exact = stage1_start(host["A"], donor["A"], arm)
            require(same(A0[:, exact], want[:, exact]), f"{name}: A changed where it must not")
            rho = host["A"].sum(axis=0)
            require(bool((np.abs(A0 - want) <= START_TOL * rho).all()), f"{name}: A is not the required edit")
            got = A0.sum(axis=0)
            require(same(got.astype(np.float32), rho.astype(np.float32)), f"{name}: displayed density")
            require(bool((np.abs(got - rho) <= TOL * np.maximum(1.0, rho)).all()), f"{name}: cell mass")
            require(bool(CHECK.preservation(A0, host["A"])["total_residual"] <= TOL), f"{name}: total mass")
            facts[f"{h}_{arm}"] = {"dose_half_L1": float(0.5 * np.abs(A0 - host["A"]).sum() / rho.sum())}
        pair = CHECK.pair_conservation(arc["hosts"]["cw"]["A"], arc["hosts"]["ccw"]["A"],
                                       arms["cw", arm]["start"][0], arms["ccw", arm]["start"][0])
        require(pair["passes"], f"s1 {arm}: paired channel budgets")
        facts[f"pair_{arm}"] = {"site_scaled": pair["site_scaled_residual"],
                                "total_scaled": pair["channel_total_scaled_residual"]}
    for h in HOSTS:
        a = arms[h, "tiny"]["start"][0]
        require(not same(a, arms[h, "self"]["start"][0]) and not same(a, arms[h, "both"]["start"][0]),
                f"s1/{h}_tiny: the disturbance is zero")
    return facts


# ------------------------------- distances -------------------------------
def tv(a, b, mask):
    """Half L1 distance of the two density pictures, each normalized on the mask."""
    p, q = a.sum(axis=0)[mask], b.sum(axis=0)[mask]
    require(p.sum() > 0 and q.sum() > 0, "a region has no mass")
    return float(0.5 * np.abs(p / p.sum() - q / q.sum()).sum())


def weights(arms, masks):
    """Per core: the lesser of the two whole starting pictures, renormalized on the core."""
    p = [arms[h, "self"]["start"][0].sum(axis=0) for h in HOSTS]
    w = np.minimum(p[0] / p[0].sum(), p[1] / p[1].sum())
    out = {}
    for i in CORES:
        v = np.where(masks[i], w, 0.0)
        require(v.sum() > 0, "a core has no weight")
        out[i] = v / v.sum()
    return out


def mix(a, b, w):
    on = w > 0
    x, y = a[:, on], b[:, on]
    s, t = x.sum(axis=0), y.sum(axis=0)
    require(bool((s > 0).all() and (t > 0).all()), "empty pixel with positive weight in a core")
    return float((w[on] * 0.5 * np.abs(x / s - y / t).sum(axis=0)).sum())


def gate_metrics(arms, masks):
    w = weights(arms, masks)
    rows, cores, separated, matched = [], [], True, {a: True for a in ARMS[1][1:]}
    for arm in ARMS[1]:
        for h in HOSTS:
            for k, t in enumerate(LATE):
                x, me, op = (arms[h, arm]["late"][k], arms[h, "self"]["late"][k],
                             arms[other(h), "self"]["late"][k])
                for i in NEIGH:
                    r = {"arm": arm, "host": h, "t": t, "region": i, "tv_self": tv(x, me, masks[i]),
                         "tv_opposite": tv(x, op, masks[i]), "tv_pair": tv(me, op, masks[i])}
                    if arm == "self":
                        separated &= r["tv_pair"] >= SEP_GATE
                    else:
                        r["closer_to_opposite"] = r["tv_opposite"] < min(r["tv_self"], r["tv_pair"])
                        matched[arm] &= r["closer_to_opposite"]
                    rows.append(r)
                for i in CORES:
                    cores.append({"arm": arm, "host": h, "t": t, "region": i,
                                  "density_self": tv(x, me, masks[i]),
                                  "density_opposite": tv(x, op, masks[i]),
                                  "density_pair": tv(me, op, masks[i]),
                                  "mix_self": mix(x, me, w[i]), "mix_opposite": mix(x, op, w[i]),
                                  "mix_pair": mix(me, op, w[i])})
    return {"references_separated": separated, "arm_all_closer_to_opposite": matched,
            "neighbors": rows, "cores": cores}


# ------------------------------- stage 2 controls -------------------------------
def controls(arms, masks):
    """Starting A of the six stage 2 arms of each host, from the stage 1 endpoints."""
    out, facts = {}, {}
    for j, h in enumerate(HOSTS):
        own = arms[h, "self"]["end"][0]
        keep = arms[h, "both"]["end"][0]
        rho, donor = own.sum(axis=0), keep.sum(axis=0)
        new = {a: own.copy() for a in ("echo", "reverse", "shuffle", "tiny")}
        for i in NEIGH:
            m, name = masks[i], f"controls {h} region {i}"
            s, z = rho[m], donor[m]
            require(bool((s > 0).all() and (z > 0).all()), f"{name}: empty site")
            delta = z * (s.sum() / z.sum()) - s
            bins = np.frexp(s)[1]
            rng = np.random.default_rng(SHUFFLE_SEED + 100 * j + i)
            perm = np.empty_like(delta)
            for b in np.unique(bins):
                ix = np.flatnonzero(bins == b)
                perm[ix] = rng.permutation(delta[ix])
            norm = float(np.linalg.norm(delta) * np.linalg.norm(perm))
            require(norm > 0, f"{name}: zero edit")
            cos = abs(float(delta @ perm)) / norm
            require(cos < COS_MAX, f"{name}: shuffle cosine {cos:.4f}")
            require(not np.array_equal(delta, perm), f"{name}: trivial shuffle")
            least = {}
            for a, step in (("echo", delta), ("reverse", -delta), ("shuffle", perm), ("tiny", SHARE * delta)):
                target = s + step
                require(bool((target > 0).all()), f"{name}: {a} target is not positive")
                new[a][:, m] = own[:, m] * (target / s)
                least[a] = float(target.min())
            facts[f"{h}_{i}"] = {"abs_cosine": cos, "dose_half_L1": float(0.5 * np.abs(delta).sum()),
                                 "region_mass": float(s.sum()), "least_target": least}
        new["self"], new["retained"] = own, keep
        out[h] = new
    return out, facts


def check_stage2_starts(arms2, arms1, expected, masks):
    union = np.logical_or.reduce([masks[i] for i in NEIGH])
    facts = []
    for h in HOSTS:
        own = arms1[h, "self"]["end"]
        rho = own[0].sum(axis=0)
        for arm in ARMS[2]:
            A0, G0, F0 = arms2[h, arm]["start"]
            name = f"s2/{h}_{arm}"
            if arm in ("self", "retained"):
                parent = arms1[h, "self" if arm == "self" else "both"]["end"]
                require(all(same(x, y) for x, y in zip((A0, G0, F0), parent)),
                        f"{name}: not the bit-exact stage 1 endpoint")
                continue
            want = expected[h][arm]
            require(same(G0, own[1]) and same(F0, own[2]), f"{name}: G or F is not the self endpoint")
            require(same(A0[:, ~union], own[0][:, ~union]), f"{name}: A changed outside the neighbors")
            got = A0.sum(axis=0)[union]
            target = want.sum(axis=0)[union]
            require(bool((got > 0).all()), f"{name}: empty edited pixel")
            require(bool((np.abs(got - target) <= TOL * np.maximum(1.0, target)).all()),
                    f"{name}: density is not the required edit")
            prop = np.abs(A0[:, union] / got - own[0][:, union] / rho[union]).max()
            require(float(prop) <= TOL, f"{name}: local channel proportions changed")
        for i in NEIGH:
            m = masks[i]
            doses = {}
            for arm in ("echo", "reverse", "shuffle", "tiny"):
                got = arms2[h, arm]["start"][0].sum(axis=0)[m]
                require(abs(got.sum() - rho[m].sum()) <= TOL * max(1.0, rho[m].sum()),
                        f"s2/{h}_{arm}: mass of region {i} changed")
                doses[arm] = float(0.5 * np.abs(got - rho[m]).sum())
            for arm in ("reverse", "shuffle", "tiny"):
                want = doses["echo"] * (SHARE if arm == "tiny" else 1.0)
                require(abs(doses[arm] - want) <= DOSE_REL * doses["echo"], f"s2/{h}_{arm}: dose in region {i}")
            facts.append({"host": h, "region": i, "doses": doses})
    return facts


def restoration(arms, weights_, masks):
    rows, weak = [], []
    arm_names = ("echo", "tiny", "reverse", "shuffle")
    full = {a: True for a in arm_names}
    count = {a: {m: 0 for m in ("density", "mix")} for a in arm_names}
    total = 0
    for h in HOSTS:
        for i in CORES:
            for k, t in enumerate(LATE):
                me, ret = arms[h, "self"]["late"][k], arms[h, "retained"]["late"][k]
                base = {"density": tv(me, ret, masks[i]), "mix": mix(me, ret, weights_[i])}
                for m, floor in (("density", SEP_DENSITY), ("mix", SEP_MIX)):
                    if not base[m] >= floor:
                        weak.append({"host": h, "region": i, "t": t, "measure": m, "value": base[m]})
                total += 1
                for a in arm_names:
                    x = arms[h, a]["late"][k]
                    for m in ("density", "mix"):
                        f = (lambda p, q: tv(p, q, masks[i])) if m == "density" \
                            else (lambda p, q: mix(p, q, weights_[i]))
                        dr, ds = f(x, ret), f(x, me)
                        close = bool(dr < ds and dr <= HALF * base[m])
                        full[a] &= close
                        count[a][m] += close
                        rows.append({"arm": a, "host": h, "region": i, "t": t, "measure": m,
                                     "to_retained": dr, "from_self": ds, "self_to_retained": base[m],
                                     "ratio": dr / base[m] if base[m] > 0 else None, "restored": close})
    if weak:
        status = "unreadable_weak_reference"
    elif not full["echo"]:
        status = "echo_does_not_restore"
    elif not full["tiny"]:
        status = "restoration_lost_under_tiny_disturbance"
    elif full["reverse"] or full["shuffle"]:
        status = "not_specific_a_sham_also_restores"
    else:
        status = "restored"
    return {"status": status, "restored": status == "restored", "readable": not weak,
            "weak_reference_checks": weak, "arm_meets_full_rule": full,
            "checks_close": count, "checks_per_arm_and_measure": total, "values": rows}


# ------------------------------- stages -------------------------------
def load_stage(runs, stage, arc, step):
    exact_files(runs / f"s{stage}", stage)
    return {(h, a): read_arm(runs, stage, h, a, arc, step) for a in ARMS[stage] for h in HOSTS}


def capture_facts(arms):
    return {f"{h}_{a}": {k: v[k] for k in ("sha", "drift", "replay") if k in v} for (h, a), v in arms.items()}


def stage_one(runs, arc, step=None):
    arms = load_stage(runs, 1, arc, step)
    starts = check_stage1_starts(arms, arc)
    metrics = gate_metrics(arms, arc["masks"])
    matched = metrics["arm_all_closer_to_opposite"]
    expected, control_facts, control_error = None, None, None
    try:
        expected, control_facts = controls(arms, arc["masks"])
    except Invalid as e:
        control_error = str(e)
    failed = [a for a in ("full", "both", "tiny") if not matched[a]]
    if not metrics["references_separated"]:
        reason = "weak_reference: an unedited pair is closer than 0.002"
    elif failed:
        reason = "effect_not_recovered: " + ",".join(failed)
    elif control_error:
        reason = "invalid_controls: " + control_error
    else:
        reason = "gate_passed"
    result = {"schema": "echo-v1", "seed": SEED, "stage": 1, "valid": True,
              "proceed": reason == "gate_passed", "reason": reason, "map_sha256": arc["map_sha"],
              "input_sha256": {**arc["npz_sha"], "start": arc["start_sha"]},
              "mask_sha256": list(MASK_SHA), "captures": capture_facts(arms), "starts": starts,
              "metrics": metrics, "controls": control_facts, "controls_error": control_error}
    return result, arms, expected


def stage_two(runs, arc, step=None):
    gate, arms1, expected = stage_one(runs, arc, step)
    require(gate["proceed"], f"stage 2 exists but the recomputed gate says: {gate['reason']}")
    saved = json.loads((runs / "gate.json").read_text(), parse_constant=_constant)
    require(saved.get("proceed") is True and saved.get("stage") == 1, "gate.json does not say proceed")
    require({k: v["sha"] for k, v in saved.get("captures", {}).items()}
            == {k: v["sha"] for k, v in gate["captures"].items()}, "gate.json was made from other s1 files")
    arms2 = load_stage(runs, 2, arc, step)
    doses = check_stage2_starts(arms2, arms1, expected, arc["masks"])
    score = restoration(arms2, weights(arms1, arc["masks"]), arc["masks"])
    reason = score.pop("status")
    return {"schema": "echo-v1", "seed": SEED, "stage": 2, "valid": True, "reason": reason,
            "restored": score.pop("restored"), "score": score, "captures": capture_facts(arms2),
            "doses": doses, "gate": gate}


def main(argv):
    ap = argparse.ArgumentParser(allow_abbrev=False)
    ap.add_argument("--stage", type=int, choices=(1, 2), required=True)
    ap.add_argument("--runs", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--replay", action="store_true")
    a = ap.parse_args(argv)
    if a.out.exists() or not a.out.parent.is_dir():
        print("ERROR: --out must be a new file in an existing folder", file=sys.stderr)
        return 2
    code = 0
    try:
        arc = load_archive()
        step = replayer() if a.replay else None
        result = (stage_one(a.runs, arc, step)[0] if a.stage == 1 else stage_two(a.runs, arc, step))
    except Exception as e:  # any unreadable submission is a refusal, never a pass
        if isinstance(e, OSError):
            why = f"{type(e).__name__}: {Path(e.filename).name if e.filename else ''}"
        else:
            why = f"{type(e).__name__}: {e}"
        result = {"schema": "echo-v1", "seed": SEED, "stage": a.stage, "valid": False,
                  "proceed": False, "reason": "invalid: " + why}
        code = 1
    text = json.dumps(result, sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n"
    with open(a.out, "x") as f:
        f.write(text)
    print(f"stage={a.stage} valid={result['valid']} reason={result['reason']}", flush=True)
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
