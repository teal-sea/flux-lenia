"""Template-free checks on the committed world 102 return. Reads saved arrays, runs nothing."""
import hashlib, itertools, json, sys
from pathlib import Path
import numpy as np
runs, src = Path(sys.argv[1]), Path(sys.argv[2])
MASK = ("4166d0ff8ddc8a02b0e16af59144242a54981135e7e624dc7f38ca47414a4794", "0287b189ef3935e621d55cdddcd296b039fba4b88aaa92e964bf7091020c8764")
def comps(on):
    h, w = on.shape; left = {(int(r), int(c)) for r, c in zip(*np.nonzero(on))}
    while left:
        st = [left.pop()]; out = np.zeros(on.shape, bool)
        while st:
            r, c = st.pop(); out[r, c] = True
            for dr in (-1, 0, 1):
                for dc in (-1, 0, 1):
                    p = ((r + dr) % h, (c + dc) % w)
                    if p in left: left.remove(p); st.append(p)
        yield out
B = {}
for h in ("cw", "ccw"):
    with np.load(src / f"study/theseus/results/runs/102/{h}.npz", allow_pickle=False) as z:
        B[h] = z["gate_A"][int(np.flatnonzero(z["gate_t"] == 80000)[0])].astype("<f8").sum(0)
mean = 0.5 * (B["cw"] / B["cw"].sum() + B["ccw"] / B["ccw"].sum())
found = {hashlib.sha256(m.tobytes()).hexdigest(): m for m in comps(mean > 0.08 * mean.max())}
masks = [found[s] for s in MASK]
T = [0, 500, 1000, 2000, 4000, 8000, 12000, 16000, 20000, 24000]
ARMS = ("self", "one", "two", "both"); HOSTS = ("cw", "ccw")
def load(h, a, c):
    with np.load(runs / f"102/conflict/{h}_{a}_{c}.npz", allow_pickle=False) as z:
        ix = [int(np.flatnonzero(z["t"] == t)[0]) for t in T]
        A, F = z["A"][ix], z["F"][ix]
    return [(A[:, :, m], F[:, m]) for m in masks]
def shape(a, b):
    p, q = a.sum(0), b.sum(0); return 0.5 * np.abs(p / p.sum() - q / q.sum()).sum()
def mix(a, b):
    p, q = a.sum(0), b.sum(0); w = np.minimum(p / p.sum(), q / q.sum())
    ok = (p > 0) & (q > 0); sa = a[:, ok] / p[ok]; sb = b[:, ok] / q[ok]
    return float((0.5 * np.abs(sa - sb).sum(0) * w[ok]).sum() / w[ok].sum())
def food(f, g): return 0.5 * np.abs(f / f.sum() - g / g.sum()).sum()
D = {c: {(h, a): load(h, a, c) for h in HOSTS for a in ARMS} for c in ("fixed", "frozen", "live")}
print("WITHIN ONE TRIP, no reference bodies: mean distance between bodies with the SAME setting of a region / with DIFFERENT settings; [separable = of 4 host-region groups, every same-pair closer than every different-pair]")
print("times", T)
for c in ("fixed", "frozen", "live"):
    for name, fn in (("shape", shape), ("mix", mix)):
        row = []
        for k in range(len(T)):
            ratios, sep = [], 0
            for h in HOSTS:
                for i in (0, 1):
                    same, diff = [], []
                    for x, y in itertools.combinations(range(4), 2):
                        d = fn(D[c][h, ARMS[x]][i][0][k], D[c][h, ARMS[y]][i][0][k])
                        (same if (x >> i & 1) == (y >> i & 1) else diff).append(d)
                    ratios.append(np.mean(same) / np.mean(diff)); sep += max(same) < min(diff)
            row.append("%.2f[%d]" % (np.mean(ratios), sep))
        print("%-7s %-5s" % (c, name), " ".join(row))
print()
print("SWAPPED FOOD against the same body on its own food, targeted regions (n=32) and bystanders (n=16): median distance")
TG = {"food_one": 1, "food_two": 2, "food_both": 3}
acc = {}
for c, bits in TG.items():
    for h in HOSTS:
        for a in ARMS:
            X = load(h, a, c); L = D["live"][h, a]
            for i in (0, 1):
                kind = "target" if bits >> i & 1 else "bystander"
                for k in range(len(T)):
                    acc.setdefault((kind, "food", k), []).append(food(X[i][1][k], L[i][1][k]))
                    acc.setdefault((kind, "shape", k), []).append(shape(X[i][0][k], L[i][0][k]))
                    acc.setdefault((kind, "mix", k), []).append(mix(X[i][0][k], L[i][0][k]))
for kind in ("target", "bystander"):
    for m in ("food", "shape", "mix"):
        print("%-9s %-5s" % (kind, m), " ".join("%.5f" % np.median(acc[kind, m, k]) for k in range(len(T))), "n=%d" % len(acc[kind, m, 0]))
# gap between opposite settings within a trip at t=0 for scale
sc = {m: [] for m in ("shape", "mix", "food")}
for h in HOSTS:
    for i in (0, 1):
        for x, y in itertools.combinations(range(4), 2):
            if (x >> i & 1) != (y >> i & 1):
                u, v = D["live"][h, ARMS[x]][i], D["live"][h, ARMS[y]][i]
                sc["shape"].append(shape(u[0][0], v[0][0])); sc["mix"].append(mix(u[0][0], v[0][0])); sc["food"].append(food(u[1][0], v[1][0]))
print("scale: median within-trip gap between opposite settings at the fork:", {m: round(float(np.median(v)), 5) for m, v in sc.items()})
print()
print("SWAPPED-FOOD BODIES read against their OWN trip on live food (no other-trip references): regions nearer a same-setting body than any flipped-setting body; and nearer-flipped count")
res = {}
for c, bits in TG.items():
    for h in HOSTS:
        for x, a in enumerate(ARMS):
            X = load(h, a, c)
            for i in (0, 1):
                kind = "target" if bits >> i & 1 else "bystander"
                other = 1 << (1 - i)
                keep = D["live"][h, ARMS[x ^ other]][i]
                flips = [D["live"][h, ARMS[x ^ (1 << i)]][i], D["live"][h, ARMS[x ^ 3]][i]]
                for name, fn in (("shape", shape), ("mix", mix)):
                    for k in range(len(T)):
                        dk = fn(X[i][0][k], keep[0][k]); dfl = min(fn(X[i][0][k], f[0][k]) for f in flips)
                        res.setdefault((kind, name, k), []).append(dk < dfl)
for kind in ("target", "bystander"):
    for name in ("shape", "mix"):
        print("%-9s %-5s" % (kind, name), " ".join("%d/%d" % (sum(res[kind, name, k]), len(res[kind, name, k])) for k in range(len(T))))
print("same reading for the untouched live bodies themselves (baseline):")
base = {}
for h in HOSTS:
    for x, a in enumerate(ARMS):
        for i in (0, 1):
            other = 1 << (1 - i); X = D["live"][h, a][i]; keep = D["live"][h, ARMS[x ^ other]][i]
            flips = [D["live"][h, ARMS[x ^ (1 << i)]][i], D["live"][h, ARMS[x ^ 3]][i]]
            for name, fn in (("shape", shape), ("mix", mix)):
                for k in range(len(T)):
                    base.setdefault((name, k), []).append(fn(X[0][k], keep[0][k]) < min(fn(X[0][k], f[0][k]) for f in flips))
for name in ("shape", "mix"):
    print("live      %-5s" % name, " ".join("%d/%d" % (sum(base[name, k]), len(base[name, k])) for k in range(len(T))))
