#!/usr/bin/env bash
# Runs on the rented box: verify inputs, unpack pinned Python/JAX/NumPy env, calibrate maps and home meal, run one group of worlds, pack results.
set -uo pipefail
W="$HOME/work"; L="$W/logs"; mkdir -p "$L" "$W/out"
exec >> "$L/guest.log" 2>&1
finish() { printf '%s\n' "$1" > "$L/run.exit.tmp"; mv "$L/run.exit.tmp" "$L/run.exit"; exit "$1"; }
echo "START $(date -u +%FT%TZ) seeds=$SEEDS"; nproc; free -m; LC_ALL=C lscpu | grep -E 'Model name|^CPU\(s\)|Thread|Core' || true
[ "$(sha256sum "$W/source.tar.gz" | cut -d' ' -f1)" = "$EXPECTED_TAR_SHA" ] || { echo "input hash mismatch"; finish 10; }
rm -rf "$W/src"; mkdir -p "$W/src"; tar -xzf "$W/source.tar.gz" -C "$W/src" || finish 11
if [ -n "${PY_OVERRIDE:-}" ]; then PY="$PY_OVERRIDE"; else
  [ "$(sha256sum "$W/env.tar.gz" | cut -d' ' -f1)" = "$EXPECTED_ENV_SHA" ] || { echo "environment hash mismatch"; finish 12; }
  rm -rf "$W/env"; mkdir -p "$W/env"; tar -xzf "$W/env.tar.gz" -C "$W/env" || finish 13
  PY="$W/env/py/bin/python3.14"
fi
unset PYTHONPATH
"$PY" -c 'import sys;print(sys.version)'; cd "$W/src"
cat > "$W/calibrate.py" <<'PY'
"""Check frozen manifest, 32-cell final map digests, 1-cell step-1 map digests, and published home first meal before running."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path.cwd() / "study/gradual_body_map"))
import run_gradual as R

R.check_manifest()
env, inv, pub = R.world_env(), R.load_inventory(), R.published()
step = R.compiled_step(env)
worst = 0.0
for s in map(int, sys.argv[1].split(",")):
    A, G, F = inv[s]["arrays"]
    m0 = R.body_map(env, A)
    f_maps = {c: R.digest(R.final_map(c, m0)) for c in R.COPIES}
    assert f_maps == pub[s]["map_sha256"], f"final map digest differs in world {s}"
    for c in R.COPIES:
        s1_sha = R.digest(R.sensor_map_at(c, m0, 1))
        if c in ("home", "twin"):
            assert s1_sha == pub[s]["map_sha256"]["home"]
        else:
            assert s1_sha != pub[s]["map_sha256"]["home"] and s1_sha != f_maps[c]
    got = float(step(A, G, F, m0)[3]) / float(F.sum())
    worst = max(worst, abs(got - pub[s]["fraction"]))
assert worst <= R.MEAL_TOL, f"home first meals differ by {worst}"
print("calibration ok, worst home first-meal difference", worst)
PY
if [ -z "${SKIP_CAL:-}" ]; then
  env JAX_PLATFORMS=cpu JAX_ENABLE_X64=1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 \
    XLA_FLAGS="--xla_cpu_multi_thread_eigen=false intra_op_parallelism_threads=1" \
    PYTHONDONTWRITEBYTECODE=1 "$PY" -B "$W/calibrate.py" "$SEEDS" || { echo "calibration failed"; finish 15; }
fi
rc=0; env JAX_PLATFORMS=cpu JAX_ENABLE_X64=1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1 \
  XLA_FLAGS="--xla_cpu_multi_thread_eigen=false intra_op_parallelism_threads=1" \
  "$PY" -B -u study/gradual_body_map/run_gradual.py --batch "$SEEDS" --out "$W/out" --workers "$WORKERS" || rc=$?
echo "RUN exit $rc $(date -u +%FT%TZ)"
cp "$L/guest.log" "$W/out/guest-$GROUP.log"
tar -cf "$W/results.tar.tmp" -C "$W/out" . && mv "$W/results.tar.tmp" "$W/results.tar" && (cd "$W" && sha256sum results.tar > results.tar.sha256) || finish 14
finish "$rc"
