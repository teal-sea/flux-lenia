#!/usr/bin/env python3
"""Exact counterexample-driven hidden-variable study: pair response law on binary rings.

MODEL (exact, integers only)
  Ring Z_n (n >= 4), binary state x: Z_n -> {0,1}.
  Nearest-neighbor mixing strength lam in {0,1}:
      inflow u_0(x)_i = x_i      (feed locally, no transport)
      inflow u_1(x)_i = x_{i+1}  (transport one site before feeding)
  Summed quartic gain:  G_lam(x) = sum_i u_lam(x)_i * x_{i+1} * x_{i+2} * x_{i+3}
  Intervention response (mixing 0 -> 1, treatment minus matched control):
      R(x) = G_1(x) - G_0(x)

IDENTITIES (proved in WRITEUP.md; verified exhaustively here, never assumed)
  R(x) = c4[14](x) = #{i : (x_i,x_{i+1},x_{i+2},x_{i+3}) = (0,1,1,1)}
       = #{maximal 1-runs of length >= 3}   (states with both symbols)
  Hence R >= 0: one-step transport before feeding never decreases total gain.

Window counts: ck[v] = #{i : (x_i,...,x_{i+k-1}) has little-endian value v}
(bit j of v is x_{i+j}). These span all statistics sum_i f(x_i,...,x_{i+k-1}).

STAGES
  pairs        c2  (all directed cyclic pair statistics)
  pairs+chosen c2 + one width-3 count picked from stage-1 failure mass
  all_triples  c3  (every three-site statistic)
  quads        c4  (sufficiency test: spread must be 0 at every size)

Stdlib only. Single core. Exact arithmetic. See PROTOCOL.md.
"""
import json
import time

SIZES = [4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 16]
BASE = 8                 # size at which the chosen motif is selected
RUN_IDENTITY_MAX_N = 10  # sizes for the run-length identity check
EVIDENCE_PATH = "evidence.json"
WALL_LIMIT_S = 240.0
CPU_BUDGET_S = 30.0
STAGES = ["pairs", "pairs+chosen", "all_triples", "quads"]
P0111 = 14               # little-endian value of window (0,1,1,1)


def mask_of(s):
    """Bitstring with x_0 leftmost -> mask with bit j = x_j."""
    m = 0
    for j, ch in enumerate(s):
        if ch == "1":
            m |= 1 << j
    return m


def bitstr(mask, n):
    return "".join(str((mask >> j) & 1) for j in range(n))


def popcount(x):
    return bin(x).count("1")


def response_def_slow(mask, n):
    """Per-site reference loop, straight from the definition."""
    dm = mask | (mask << n)
    g0 = g1 = 0
    for i in range(n):
        b1 = (dm >> (i + 1)) & 1
        b2 = (dm >> (i + 2)) & 1
        b3 = (dm >> (i + 3)) & 1
        u0 = (dm >> i) & 1
        g0 += u0 * b1 * b2 * b3        # u_0 = x_i, term = x_i x_{i+1} x_{i+2} x_{i+3}
        g1 += b1 * b1 * b2 * b3        # u_1 = x_{i+1}, term = x_{i+1} x_{i+2} x_{i+3}
    return g1 - g0


def response_def(mask, n):
    """Exact definitional response via bitwise products (validated against the slow path)."""
    dm = mask | (mask << n)
    full = (1 << n) - 1
    g1 = popcount(((dm >> 1) & (dm >> 2) & (dm >> 3)) & full)
    g0 = popcount((dm & (dm >> 1) & (dm >> 2) & (dm >> 3)) & full)
    return g1 - g0


def window_counts(mask, n, k):
    dm = mask | (mask << n)
    c = [0] * (1 << k)
    cut = (1 << k) - 1
    for i in range(n):
        c[(dm >> i) & cut] += 1
    return tuple(c)


def counts4(mask, n):
    """Width-4 window counts plus the width-3 and width-2 marginals (exact)."""
    c4 = window_counts(mask, n, 4)
    c3 = [0] * 8
    c2 = [0] * 4
    for v in range(16):
        c4v = c4[v]
        if c4v:
            c3[v & 7] += c4v
            c2[v & 3] += c4v
    return c4, tuple(c3), tuple(c2)


def long_run_count(mask, n):
    """#{maximal 1-runs of length >= 3} on the circle (independent computation)."""
    bits = [(mask >> j) & 1 for j in range(n)]
    if all(bits) or not any(bits):
        return 0
    z = bits.index(0)
    bits = bits[z:] + bits[:z]     # rotate so position 0 holds a zero
    cnt = run = 0
    for b in bits:
        if b:
            run += 1
        else:
            if run >= 3:
                cnt += 1
            run = 0
    if run >= 3:
        cnt += 1
    return cnt


def pattern_name(v, k=3):
    """Window value -> string x_i x_{i+1} ... (x_i leftmost)."""
    return "".join(str((v >> j) & 1) for j in range(k))


def stage_features(name, c2, c3, c4, chosen_v):
    if name == "pairs":
        return c2
    if name == "pairs+chosen":
        return c2 + (c3[chosen_v],)
    if name == "all_triples":
        return c3
    if name == "quads":
        return c4
    raise ValueError(name)


def collides(a_mask, b_mask, n, level, chosen_v=7):
    fa = stage_features(level, *reversed_stage(a_mask, n), chosen_v)
    fb = stage_features(level, *reversed_stage(b_mask, n), chosen_v)
    return fa == fb


def reversed_stage(mask, n):
    """counts4 returns (c4, c3, c2); stage_features takes (c2, c3, c4)."""
    c4, c3, c2 = counts4(mask, n)
    return c2, c3, c4


def select_motif(n=BASE):
    """Pre-registered motif choice: width-3 count separating the most
    stage-1 collision pairs at the base size; tie-break more ones, then value."""
    classes = {}
    for mask in range(1 << n):
        c4, c3, c2 = counts4(mask, n)
        r = response_def(mask, n)
        classes.setdefault(c2, []).append((r, c3))
    total = 0
    sep = [0] * 8
    for members in classes.values():
        m = len(members)
        for i in range(m):
            ri, c3i = members[i]
            for j in range(i + 1, m):
                rj, c3j = members[j]
                if ri != rj:
                    total += 1
                    for w in range(8):
                        if c3i[w] != c3j[w]:
                            sep[w] += 1
    if total == 0:
        raise RuntimeError("no stage-1 collision mass at base size %d" % n)
    order = sorted(range(8), key=lambda v: (-sep[v], -popcount(v), v))
    chosen = order[0]
    rates = {pattern_name(v): {"separated": sep[v], "total": total,
                              "rate": sep[v] / total} for v in range(8)}
    return {"base_size": n, "collision_pairs": total,
            "separated_counts": rates, "chosen_v": chosen,
            "chosen_pattern": pattern_name(chosen)}


def run_controls(chosen_v):
    """Negative and positive controls from PROTOCOL.md; all must hold."""
    res = {}
    A, B = mask_of("11100100"), mask_of("11001100")
    res["valid_pair_collision_accepted"] = bool(
        collides(A, B, 8, "pairs", chosen_v)
        and response_def(A, 8) == 1 and response_def(B, 8) == 0)
    C = mask_of("11001011")
    res["invalid_pair_rejected"] = not collides(A, C, 8, "pairs", chosen_v)
    D, E = mask_of("111010"), mask_of("110110")
    res["pair_level_only_collision_rejected_at_triples"] = bool(
        collides(D, E, 6, "pairs", chosen_v)
        and not collides(D, E, 6, "all_triples", chosen_v))
    F, G = mask_of("11101110"), mask_of("11011110")
    res["triple_collision_rejected_at_quads"] = bool(
        collides(F, G, 8, "all_triples", chosen_v)
        and not collides(F, G, 8, "quads", chosen_v)
        and response_def(F, 8) == 2 and response_def(G, 8) == 1)
    return res


def run_evaluator_checks():
    ok = True
    for n in (4, 5, 6):
        for mask in range(1 << n):
            if response_def(mask, n) != response_def_slow(mask, n):
                ok = False
            c4, c3, c2 = counts4(mask, n)
            if c3 != window_counts(mask, n, 3) or c2 != window_counts(mask, n, 2):
                ok = False
    for mask in range(0, 256, 7):  # fixed sample at n=8
        if response_def(mask, 8) != response_def_slow(mask, 8):
            ok = False
    return ok


def sweep_size(n, chosen_v):
    """Exhaustive exact enumeration at size n for all four stages."""
    t0 = time.process_time()
    stats = {name: {} for name in STAGES}  # feat -> [minR, maxR, maskmin, maskmax, count]
    id_ok = run_ok = nonneg_ok = True
    for mask in range(1 << n):
        c4, c3, c2 = counts4(mask, n)
        r = response_def(mask, n)
        if r != c4[P0111]:
            id_ok = False
        if r < 0:
            nonneg_ok = False
        if n <= RUN_IDENTITY_MAX_N and r != long_run_count(mask, n):
            run_ok = False
        for name in STAGES:
            feat = stage_features(name, c2, c3, c4, chosen_v)
            d = stats[name]
            cur = d.get(feat)
            if cur is None:
                d[feat] = [r, r, mask, mask, 1]
            else:
                cur[4] += 1
                if r < cur[0]:
                    cur[0] = r
                    cur[2] = mask
                elif r > cur[1]:
                    cur[1] = r
                    cur[3] = mask
    out = {}
    for name in STAGES:
        d = stats[name]
        cclasses = cstates = cpairs = 0
        best = None
        for feat, (mn, mx, mmin, mmax, cnt) in d.items():
            sp = mx - mn
            if sp > 0:
                cclasses += 1
                cstates += cnt
                cpairs += cnt * (cnt - 1) // 2
                if best is None or sp > best["spread"]:
                    best = {"spread": sp, "A": mmin, "B": mmax,
                            "R_A": mn, "R_B": mx, "features": list(feat)}
        out[name] = {"states": 1 << n, "classes": len(d),
                     "collision_classes": cclasses, "collision_states": cstates,
                     "collision_pairs": cpairs,
                     "max_spread": 0 if best is None else best["spread"],
                     "witness": best}
    cpu = time.process_time() - t0
    ident = {"r_equals_c0111": id_ok, "r_equals_long_run_count": run_ok,
             "r_nonnegative": nonneg_ok}
    return out, ident, cpu


def main():
    wall0 = time.time()
    t0 = time.process_time()
    assert run_evaluator_checks(), "evaluator checks failed"
    motif = select_motif(BASE)
    chosen_v = motif["chosen_v"]
    controls = run_controls(chosen_v)
    assert all(controls.values()), "negative controls failed: %r" % controls
    ev = {
        "model": {
            "ring": "Z_n binary, n >= 4",
            "mixing": "u_0(x)_i = x_i (local feed); u_1(x)_i = x_{i+1} (one-step transport)",
            "gain": "G_lam(x) = sum_i u_lam(x)_i * x_{i+1} * x_{i+2} * x_{i+3}",
            "response": "R(x) = G_1(x) - G_0(x)",
            "window_counts": "ck[v] = #{i : (x_i,...,x_{i+k-1}) little-endian value v}",
            "bitstring_convention": "leftmost character is x_0",
        },
        "sizes": SIZES,
        "motif_selection": motif,
        "controls": controls,
        "stages": {},
        "identity": {},
    }
    id_all = run_all = nonneg_all = True
    for n in SIZES:
        recs, ident, cpu = sweep_size(n, chosen_v)
        for name in STAGES:
            rec = recs[name]
            w = rec["witness"]
            if w is not None:
                a_mask, b_mask = w["A"], w["B"]
                assert collides(a_mask, b_mask, n, name, chosen_v), \
                    "witness features differ (%s, n=%d)" % (name, n)
                assert response_def(a_mask, n) == w["R_A"], "witness R_A wrong"
                assert response_def(b_mask, n) == w["R_B"], "witness R_B wrong"
                assert w["R_B"] - w["R_A"] == w["spread"] > 0, "witness spread wrong"
                w["A"] = bitstr(a_mask, n)
                w["B"] = bitstr(b_mask, n)
            else:
                assert rec["max_spread"] == 0
            ev["stages"].setdefault(name, {})["n=%d" % n] = rec
        id_all &= ident["r_equals_c0111"]
        run_all &= ident["r_equals_long_run_count"]
        nonneg_all &= ident["r_nonnegative"]
        ev["identity"]["n=%d" % n] = dict(ident, cpu_seconds=round(cpu, 3))
        if time.time() - wall0 > WALL_LIMIT_S:
            raise RuntimeError("wall limit exceeded at n=%d" % n)
    ev["identity"]["all_sizes"] = {
        "r_equals_c0111_every_state": id_all,
        "r_equals_long_run_count_n_le_10": run_all,
        "r_nonnegative_every_state": nonneg_all,
        "quads_max_spread_zero_all_sizes": all(
            ev["stages"]["quads"]["n=%d" % n]["max_spread"] == 0 for n in SIZES),
    }
    cpu = time.process_time() - t0
    ev["resources"] = {
        "cpu_seconds": round(cpu, 2),
        "cpu_budget_seconds": CPU_BUDGET_S,
        "within_cpu_budget": cpu <= CPU_BUDGET_S,
        "states_enumerated": sum(1 << n for n in SIZES),
        "stdlib_only": True, "cores": 1,
    }
    with open(EVIDENCE_PATH, "w") as f:
        json.dump(ev, f, indent=1, sort_keys=True)

    # ---- digest ----
    print("chosen motif: %s  (separates %d/%d stage-1 collision pairs at n=%d)"
          % (motif["chosen_pattern"], motif["separated_counts"][motif["chosen_pattern"]]["separated"],
             motif["collision_pairs"], motif["base_size"]))
    print("motif separation counts:",
          {p: d["separated"] for p, d in motif["separated_counts"].items()})
    for name in STAGES:
        row = ev["stages"][name]
        print("%-13s max_spread by n: %s" % (
            name, " ".join("%d:%d" % (n, row["n=%d" % n]["max_spread"]) for n in SIZES)))
    print("identity all-sizes:", ev["identity"]["all_sizes"])
    print("controls:", controls)
    for name in STAGES:
        for n in SIZES:
            w = ev["stages"][name]["n=%d" % n]["witness"]
            if w is not None:
                print("witness %-13s n=%-2d  A=%s B=%s  R: %d vs %d (features equal)"
                      % (name, n, w["A"], w["B"], w["R_A"], w["R_B"]))
                break  # first (smallest) collision size per stage
    print("cpu_seconds: %.2f  states: %d  within_30s_budget: %s"
          % (cpu, ev["resources"]["states_enumerated"], ev["resources"]["within_cpu_budget"]))


if __name__ == "__main__":
    main()
