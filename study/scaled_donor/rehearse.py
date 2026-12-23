"""Timing and memory rehearsal on 30 made-up states, in the two processes of the real run. Its numbers
are not results.

    python -B study/scaled_donor/rehearse.py --prepare DIR    # new directory outside the repository
    python -B study/scaled_donor/rehearse.py --capture DIR
"""
import json
import resource
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_run_scaled as M

R, SC = M.R, M.R.SC


def main(mode, folder):
    t0, folder = time.time(), Path(folder)
    R.DM.outside(folder, suffix="")
    op = R.RC.build_operator()
    inv, arrays = M.world(SC.SEEDS, 100)
    if mode == "--prepare":
        folder.mkdir()
        rows, foods, checks = R.prepare(op, inv, arrays, folder)
        gates = R.forecast_gates(rows, checks)
        (folder / "rows.json").write_text(json.dumps([rows, foods, checks]))
    else:
        rows, foods, checks = json.loads((folder / "rows.json").read_text())
        prior = M.pretend_prior(op, inv, arrays)
        t1 = time.time()
        kept = R.load_cache(inv, arrays, rows, folder)
        print("reference and setup s", round(t1 - t0, 1), "load s", round(time.time() - t1, 1))
        t2 = time.time()
        rows, gates, _ = R.capture(op, inv, arrays, kept, rows, prior, folder / "s.jsonl", folder / "arrivals")
        gates.update(R.DM.prior_gates(rows, prior))
        SC.check_arrivals(rows, folder / "arrivals")
        print("capture s", round(time.time() - t2, 1))
    use = resource.getrusage(resource.RUSAGE_SELF)
    vm = next(x for x in Path("/proc/self/status").read_text().splitlines() if x.startswith("VmPeak"))
    print("rows", len(rows), "failed gates", [k for k, v in gates.items() if v is not True], "wall s",
          round(time.time() - t0, 1), "cpu s", round(use.ru_utime + use.ru_stime, 1), vm)
    return 0 if all(gates.values()) and len(rows) == 750 else 1


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:]) if len(sys.argv) == 3 else __doc__)
