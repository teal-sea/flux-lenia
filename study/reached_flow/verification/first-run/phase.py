"""Run one phase command with the pinned prefix; keep stdout/stderr/status logs separate.
usage: python3 phase.py NAME -- args for python -B ..."""
import resource
import subprocess
import sys
import time
from pathlib import Path

L = Path(__file__).resolve().parent
name = sys.argv[1]
args = sys.argv[sys.argv.index("--") + 1:]
cmd = ["env", "-u", "PYTHONPATH", "OPENBLAS_NUM_THREADS=1", "OMP_NUM_THREADS=1",
       "JAX_PLATFORMS=cpu", "timeout", "150s", "taskset", "-c", "0", "uv", "run", "--offline",
       "--no-project", "--python", "3.14.10", "--with", "jax==0.12.1", "--with",
       "numpy==2.5.5", "python", "-B", *args]
t = time.time()
with open(L / f"{name}.stdout", "w") as o, open(L / f"{name}.stderr", "w") as e:
    rc = subprocess.run(cmd, stdout=o, stderr=e).returncode
ru = resource.getrusage(resource.RUSAGE_CHILDREN)
status = (f"cmd {' '.join(cmd)}\nreturncode {rc}\nwall_s {time.time() - t:.1f}\n"
          f"peak_rss_mb {ru.ru_maxrss / 1024:.0f}\nstarted_utc {time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(t))}\n")
(L / f"{name}.status").write_text(status)
print(status)
