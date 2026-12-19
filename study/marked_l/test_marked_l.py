"""Invariant tests (geometry only, no engine). Run: python -B study/marked_l/test_marked_l.py"""
import copy
import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("ml", HERE / "run_fixture.py")
M = importlib.util.module_from_spec(spec)
spec.loader.exec_module(M)
FROZEN = json.loads(M.FROZEN.read_text())


def test_prior_L_counts_and_slope():
    s = M.prior_slope()
    assert s["dL_prior"] == 5 and abs(s["slope_frac_per_L"] - 1.823296881914224e-05) < 1e-20


def test_frozen_pairs_pass_exact_gates():
    g, _ = M.exact_gates(FROZEN["pairs"])
    assert all(g.values()), g
    assert FROZEN["pairs"][0]["dL"] == 0 and all(d["dL"] != 0 for d in FROZEN["pairs"][1:])


def test_flipped_site_fails_triples_and_L():
    bad = copy.deepcopy(FROZEN["pairs"][:1])
    bad[0]["Y_tile"][5][9] ^= 1
    g, _ = M.exact_gates(bad)
    assert not g["g1_tile_triple_equality_all_pairs"]


def test_congruent_pair_flagged():
    d = copy.deepcopy(FROZEN["pairs"][0])
    d["Y_tile"] = np.rot90(np.array(d["X_tile"]), 2).tolist()
    d["L_Y"] = M.l_count(np.array(d["Y_tile"], bool))
    g, _ = M.exact_gates([d])
    assert not g["g4_noncongruent_all_pairs"]


def test_wrong_recorded_L_flagged():
    d = copy.deepcopy(FROZEN["pairs"][0])
    d["L_Y"] += 1
    g, _ = M.exact_gates([d])
    assert not g["gL_L_counts_exact"]


def test_freeze_refuses_overwrite():
    r = subprocess.run([sys.executable, "-B", str(HERE / "run_fixture.py"), "--freeze"],
                       capture_output=True, text=True)
    assert r.returncode != 0 and "refusing to overwrite" in (r.stdout + r.stderr)


if __name__ == "__main__":
    for name, f in list(globals().items()):
        if name.startswith("test_"):
            f()
            print("PASS", name, flush=True)
