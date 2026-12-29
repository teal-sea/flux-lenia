"""Timing and memory rehearsal on 30 made-up states: every stage of the capture except git and the
real archive. Writes only to a temporary directory. Its numbers are not results."""
import json
import resource
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_run_mirror as M

R, SC = M.R, M.R.SC


def main():
    t0 = time.time()
    op = R.RC.build_operator()
    arrays = [M.synthetic(100 + i) for i in range(30)]
    inv = [{"seed": s, "side": x, "state_sha256": ""} for s in SC.SEEDS for x in SC.SIDES]
    for r, a in zip(inv, arrays):
        r["state_sha256"] = R.RR.state_digest(*a)
    kept = []
    frozen, checks = R.prepare(op, inv, arrays, kept)
    gates = R.forecast_gates(frozen, checks)
    t1 = time.time()
    prior = {(r["seed"], r["side"], a): M.native_or_mean(op, s, a) for r, s in zip(inv, arrays)
             for a in ("real_H", "real_mean", "blind")}
    t2 = time.time()
    with tempfile.TemporaryDirectory() as t:
        rows, more, extra = R.capture(op, inv, arrays, kept, frozen, prior, Path(t) / "s.jsonl",
                                      Path(t) / "arrivals")
        gates.update(more)
        t3 = time.time()
        rows, frozen = (json.loads(json.dumps(x, allow_nan=False)) for x in (rows, frozen))
        side = json.loads(json.dumps([checks, extra], allow_nan=False))
        assert side == [checks, extra] and all(type(v) is bool for v in gates.values())
        SC.tables(SC.score(rows, frozen, all(gates.values())))
        SC.check_arrivals(rows, Path(t) / "arrivals")
    use = resource.getrusage(resource.RUSAGE_SELF)
    vm = next(x for x in Path("/proc/self/status").read_text().splitlines() if x.startswith("VmPeak"))
    print("rows", len(rows), "failed gates", [k for k, v in gates.items() if v is not True])
    print("prepare s", round(t1 - t0, 1), "reference s", round(t2 - t1, 1), "capture s", round(t3 - t2, 1),
          "cpu s", round(use.ru_utime + use.ru_stime, 1), vm)
    return 0 if all(gates.values()) and len(rows) == 510 else 1


if __name__ == "__main__":
    sys.exit(main())
