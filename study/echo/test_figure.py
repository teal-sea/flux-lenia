"""SYNTHETIC fixtures only: invented distances on the real archived starting picture.

    TMPDIR=SCRATCH python3 -IB study/echo/test_figure.py

Fixtures and images stay under a new SYNTHETIC-figure-* folder in TMPDIR.
"""
import copy
import hashlib
import importlib.util
import json
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image

_spec = importlib.util.spec_from_file_location("echo_figure", Path(__file__).resolve().parent / "figure.py")
F = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(F)
S = F.S
MARK = "SYNTHETIC TEST DATA, NOT A RESULT"


def gate_for(shas, upper_pass, both_pass=True):
    rows = []
    for arm in S.ARMS[1]:
        for h in S.HOSTS:
            for t in S.LATE:
                for i in S.NEIGH:
                    r = {"arm": arm, "host": h, "t": t, "region": i, "tv_self": .02, "tv_opposite": .01,
                         "tv_pair": .03}
                    if arm != "self":
                        ok = upper_pass if arm == "upper" else both_pass or arm != "both"
                        if arm == "lower":
                            ok = h == "cw" and i < 3
                        r["tv_opposite"] = .01 if ok else .025
                        r["closer_to_opposite"] = ok
                    rows.append(r)
    reason = "gate_passed" if both_pass else "effect_not_recovered: both"
    return {"synthetic": MARK, "schema": "echo-v1", "seed": 102, "stage": 1, "valid": True,
            "proceed": both_pass, "reason": reason, "mask_sha256": list(S.MASK_SHA),
            "captures": {f"{h}_self": {"sha": shas[h]} for h in S.HOSTS}, "controls_error": None,
            "metrics": {"references_separated": True, "neighbors": rows}}


def score_for(gate, weak):
    rows, counts, listed = [], {a: {"density": 0, "mix": 0} for a in F.SHAMS}, []
    for a in F.SHAMS:
        for h in S.HOSTS:
            for i in S.CORES:
                for t in S.LATE:
                    for m in ("density", "mix"):
                        base = .001 if weak and i == 4 and m == "mix" else .1
                        ok = a in ("echo", "tiny") or (a == "shuffle" and h == "cw" and m == "density")
                        dr = .2 * base if ok else .9 * base
                        counts[a][m] += ok
                        rows.append({"arm": a, "host": h, "region": i, "t": t, "measure": m,
                                     "to_retained": dr, "from_self": base, "self_to_retained": base,
                                     "restored": ok})
                        if base < .01 and a == "echo":
                            listed.append({"host": h, "region": i, "t": t, "measure": m, "value": base})
    return {"synthetic": MARK, "schema": "echo-v1", "seed": 102, "stage": 2, "valid": True, "gate": gate,
            "reason": "unreadable_weak_reference" if weak else "restored", "restored": not weak,
            "score": {"values": rows, "checks_close": counts, "checks_per_arm_and_measure": 20,
                      "readable": not weak, "weak_reference_checks": listed,
                      "arm_meets_full_rule": {a: a in ("echo", "tiny") for a in F.SHAMS}}}


def scorer_format(starts):
    """figure.py accepts what score.py's own functions emit (late fields are the starting picture)."""
    arms = {(h, a): {"start": (starts[h]["A"],), "late": np.stack([starts[h]["A"]] * 5)}
            for h in S.HOSTS for a in set(S.ARMS[1] + S.ARMS[2])}
    masks = S.regions(starts["cw"]["A"], starts["ccw"]["A"])
    metrics = S.gate_metrics(arms, masks)
    failed = "effect_not_recovered: full,both,tiny"
    gate = {"schema": "echo-v1", "seed": 102, "stage": 1, "valid": True, "proceed": False,
            "reason": failed, "mask_sha256": list(S.MASK_SHA), "controls_error": None, "metrics": metrics}
    F.read_gate(json.loads(json.dumps(gate)))
    body = S.restoration(arms, S.weights(arms, masks), masks)
    score = {"schema": "echo-v1", "seed": 102, "stage": 2, "valid": True, "gate": gate,
             "reason": body.pop("status"), "restored": body.pop("restored"), "score": body}
    assert F.read_score(json.loads(json.dumps(score)), gate)[1] == "unreadable_weak_reference"


def main():
    root = Path(tempfile.mkdtemp(prefix="SYNTHETIC-figure-"))
    starts = S.load_archive()["hosts"]
    scorer_format(starts)
    shas = {}
    (root / "npz").mkdir()
    for h in S.HOSTS:
        p = root / "npz" / f"{h}_self.npz"
        np.savez(p, A=starts[h]["A"][None])
        shas[h] = hashlib.sha256(p.read_bytes()).hexdigest()

    def case(name, gate, score=None):
        runs = root / name
        (runs / "s1").mkdir(parents=True)
        for h in S.HOSTS:
            (runs / f"s1/{h}_self.npz").write_bytes((root / "npz" / f"{h}_self.npz").read_bytes())
        (runs / "gate.json").write_text(json.dumps(gate))
        if score is not None:
            (runs / "score.json").write_text(json.dumps(score))
        out = root / f"{name}.png"
        return F.main(["--runs", str(runs), "--out", str(out)]), out

    passed, stopped = gate_for(shas, False), gate_for(shas, True, both_pass=False)
    good = score_for(passed, False)
    for name, gate, score in (("stage2", passed, good), ("unreadable", passed, score_for(passed, True)),
                              ("stop", stopped, None)):
        code, out = case(name, gate, score)
        assert code == 0 and Image.open(out).width == 1500, name
        before = out.read_bytes()
        assert F.main(["--runs", str(root / name), "--out", str(out)]) == 1 and out.read_bytes() == before

    short = copy.deepcopy(passed)
    short["metrics"]["neighbors"].pop()
    lied = copy.deepcopy(good)
    lied["score"]["values"][0]["restored"] = False
    other = copy.deepcopy(good)
    other["gate"]["reason"] = "other"
    wrong_sha = copy.deepcopy(passed)
    wrong_sha["captures"]["cw_self"]["sha"] = "0" * 64
    for name, gate, score in (("no_score", passed, None), ("short_gate", short, good),
                              ("bad_count", passed, lied), ("other_gate", passed, other),
                              ("score_after_stop", stopped, good), ("wrong_capture", wrong_sha, good),
                              ("nan", passed, {**good, "x": float("nan")})):
        code, out = case("reject_" + name, gate, score)
        assert code == 1 and not out.exists(), name
    print(f"OK: 3 rendered, 3 overwrite refusals, 7 rejections\n{root}")


if __name__ == "__main__":
    main()
