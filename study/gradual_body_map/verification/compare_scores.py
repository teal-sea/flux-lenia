"""Compare every value, flag, verdict and reading in score.json against independent-check.json.

    python -B study/gradual_body_map/verification/compare_scores.py \
        study/gradual_body_map/results/score.json \
        study/gradual_body_map/verification/independent-check.json
"""
import json
import sys

S, C = (json.load(open(p)) for p in sys.argv[1:3])
R = C["recomputed_score"]
worst, n, bad = 0.0, 0, []


def walk(a, b, path="score"):
    global worst, n
    if type(a) is dict and type(b) is dict:
        for k in sorted(set(a) | set(b)):
            if k in a and k in b:
                walk(a[k], b[k], f"{path}.{k}")
            else:
                n += 1
                bad.append((f"{path}.{k}", "missing on one side"))
    elif type(a) is list and type(b) is list and len(a) == len(b):
        for i, (x, y) in enumerate(zip(a, b)):
            walk(x, y, f"{path}[{i}]")
    elif isinstance(a, float) and isinstance(b, float):
        n += 1
        gap = abs(a - b) / max(abs(a), abs(b), 1e-300)
        worst = max(worst, gap)
        if gap > 1e-12:
            bad.append((path, a, b))
    else:
        n += 1
        if type(a) is not type(b) or a != b:
            bad.append((path, a, b))


walk(S, R)
print(f"compared {n} values, flags and verdicts across all 10 worlds | disagreements {bad or 'none'} | largest relative gap {worst:.1e}")
sys.exit(1 if bad else 0)
