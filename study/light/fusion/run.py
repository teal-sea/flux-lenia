"""Runner for the OSCILLIS two-founder fusion and lamp-approach screen.

    python -m study.light.fusion.run --mode smoke --out DIR --workers 6
    python -m study.light.fusion.run --mode screen --out DIR --workers 6

Writes raw records only (per-case record.json / frames.npz / state.npz),
a flushed progress.json, meta.json with expected case ids and input
digests, and a completion.json. Exit 0 only if every expected case
completed. --workers 0 runs serially in-process (used by the offline
plumbing tests and as a debug fallback).
"""
from __future__ import annotations

import argparse
import json
import os
import platform
import shutil
import sys
import tempfile
import time

from . import protocol as P
from . import records as R


def _worker_env():
    """Pin one thread per worker BEFORE JAX is imported in that process."""
    for var in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS",
                "NUMEXPR_NUM_THREADS", "VECLIB_MAXIMUM_THREADS"):
        os.environ[var] = "1"


def _claim_index(claim_dir):
    """Atomically claim a distinct worker index via O_CREAT|O_EXCL files.
    Safe across processes with no shared memory, works under 'spawn'."""
    for i in range(1024):
        try:
            fd = os.open(os.path.join(claim_dir, f"w{i}"),
                         os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            os.close(fd)
            return i
        except FileExistsError:
            continue
    return None


def _worker_init(claim_dir):
    """One distinct CPU per worker (scheduler affinity), pinned BEFORE JAX is
    imported in this process. Falls back silently on platforms without
    sched_setaffinity."""
    _worker_env()
    idx = _claim_index(claim_dir)
    try:
        cpus = sorted(os.sched_getaffinity(0))
        if idx is not None and cpus:
            os.sched_setaffinity(0, {cpus[idx % len(cpus)]})
    except (AttributeError, OSError):
        pass
    import study.light.fusion.sim as sim  # noqa: F401  (lazy engine on demand)
    global _SIM
    _SIM = sim


_SIM = None


def _sim():
    global _SIM
    if _SIM is None:
        import study.light.fusion.sim as sim
        _SIM = sim
    return _SIM


def _run_one(case, out_root):
    """Execute a single case; returns (case_id, ok, error_or_none)."""
    try:
        _sim().execute(case, out_root)
        return case["id"], True, None
    except Exception as exc:  # noqa: BLE001 - recorded, never swallowed
        import traceback
        return case["id"], False, f"{type(exc).__name__}: {exc}\n{traceback.format_exc()}"


def _update_progress(out_root, done, total, failures, last):
    R.write_progress(out_root, {
        "total": total, "done": done, "failures": failures, "last": last,
        "ts": time.time(),
    })


def _execute_batch(cases, out_root, progress_start, total, failures, pool):
    """Run a batch (all bases, then all forks/checks) with the shared pool or
    serially in-process."""
    if pool is None:
        for i, case in enumerate(cases, start=progress_start):
            cid, ok, err = _run_one(case, out_root)
            if not ok:
                failures.append({"case": cid, "error": err})
            _update_progress(out_root, i + 1, total, failures, cid)
        return
    pending = [(case, pool.apply_async(_run_one, (case, out_root)))
               for case in cases]
    done_i = progress_start
    while pending:
        still = []
        for case, ar in pending:
            if ar.ready():
                cid, ok, err = ar.get()
                if not ok:
                    failures.append({"case": cid, "error": err})
                done_i += 1
                _update_progress(out_root, done_i, total, failures, cid)
            else:
                still.append((case, ar))
        if still:
            time.sleep(0.2)
        pending = still


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--mode", required=True, choices=sorted(P.HORIZONS))
    ap.add_argument("--out", required=True)
    ap.add_argument("--workers", type=int, default=6)
    args = ap.parse_args(argv)

    if os.path.exists(args.out) and os.listdir(args.out):
        print(f"refusing to write into non-empty dir {args.out}", file=sys.stderr)
        return 2

    P.verify_inputs()   # immutable-input digests + roster vector round-trip
    cases = P.build_cases(args.mode)
    bases = [c for c in cases if c["kind"] == "base"]
    forks = [c for c in cases if c["kind"] != "base"]
    os.makedirs(R.cases_dir(args.out), exist_ok=True)

    R.write_meta(args.out, {
        "mode": args.mode,
        "protocol": P.VERSION,
        "constants_digest": P.constants_digest(),
        "expected_case_ids": [c["id"] for c in cases],
        "n_cases": len(cases),
        "inputs": {**P.INPUT_SHA256, **P.ENGINE_RELPATHS},
        "horizons": P.HORIZONS[args.mode],
        "host": {"python": platform.python_version(),
                 "platform": platform.platform()},
        "started": time.time(),
        "workers": args.workers,
    })
    _update_progress(args.out, 0, len(cases), [], None)

    failures = []
    t0 = time.time()
    pool = None
    claim_dir = None
    if args.workers > 0:
        import multiprocessing as mp
        ctx = mp.get_context("spawn")
        # each pool worker claims one distinct CPU before importing JAX
        claim_dir = tempfile.mkdtemp(prefix="fusion-cpu-claims-")
        pool = ctx.Pool(processes=args.workers, initializer=_worker_init,
                        initargs=(claim_dir,))
    try:
        _execute_batch(bases, args.out, 0, len(cases), failures, pool)
        if not failures:
            _execute_batch(forks, args.out, len(bases), len(cases), failures, pool)
        else:
            # forks depend on base states; do not run them against missing bases
            for case in forks:
                failures.append({"case": case["id"],
                                 "error": "skipped: base phase failed"})
    finally:
        if pool is not None:
            pool.close()
            pool.join()
        if claim_dir is not None:
            shutil.rmtree(claim_dir, ignore_errors=True)

    R.write_completion(args.out, {
        "mode": args.mode,
        "total": len(cases),
        "completed": len(cases) - len(failures),
        "failures": failures,
        "wall_s": round(time.time() - t0, 1),
    })
    if failures:
        print(f"run finished WITH FAILURES: {len(failures)} cases", file=sys.stderr)
        return 1
    print(f"run finished: {len(cases)} cases in {time.time() - t0:.0f}s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
