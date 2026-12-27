#!/usr/bin/env bash
# One detached invocation in a newly created work directory.
set -euo pipefail
umask 077
WORK="$HOME/work"
LOGS="$WORK/logs"
OUT="$WORK/out"
cd "$WORK"
mkdir logs
exec >"$LOGS/guest.log" 2>"$LOGS/guest.err"
finish() {
  local rc=$?
  trap - EXIT
  printf 'stage=finished rc=%d\n' "$rc"
  printf '%d\n' "$rc" > logs/run.exit.tmp
  mv logs/run.exit.tmp logs/run.exit
  exit "$rc"
}
trap finish EXIT
echo stage=verify
[[ $CLIMATE_SEED =~ ^(7[6-9]|80|903)$ && $DEADLINE_UNIX =~ ^[0-9]{10}$ ]]
[[ $EXPECTED_TAR_SHA =~ ^[0-9a-f]{64}$ && ! -e out && ! -e venv && ! -e results.tar.gz ]]
printf '%s  source.tar.gz\n' "$EXPECTED_TAR_SHA" | sha256sum -c - --status
mkdir src
tar -xzf source.tar.gz -C src
unset PYTHONPATH PYTHONHOME
commit=$(python3 -IB - <<'PY'
import hashlib, json, os
from pathlib import Path
root = Path("src")
manifest = json.loads((root / "MANIFEST.json").read_bytes())
if manifest.get("variant", "climate") != os.environ.get("OSCILLIS_VARIANT", "climate"):
    raise SystemExit(11)
files = manifest["files"]
if {str(p.relative_to(root)) for p in root.rglob("*") if p.is_file()} != set(files) | {"MANIFEST.json"}:
    raise SystemExit(11)
for rel, info in files.items():
    data = (root / rel).read_bytes()
    if len(data) != info["bytes"] or hashlib.sha256(data).hexdigest() != info["sha256"]:
        raise SystemExit(11)
print(manifest["commit"])
PY
)
[[ $commit =~ ^[0-9a-f]{40}$ ]]
export OSCILLIS_CODE_COMMIT="$commit" OSCILLIS_CLIMATE_COMMIT="$commit"

echo stage=environment
export PATH="$HOME/.local/bin:$PATH"
if ! command -v uv >/dev/null 2>&1; then
  curl -LsSf https://astral.sh/uv/install.sh | sh >/dev/null
fi
PY="$WORK/venv/bin/python"
uv venv --python 3.13 "$WORK/venv" >/dev/null
uv pip install --python "$PY" "jax==0.11.1" "numpy==2.5.2" "scipy==1.18.1" >/dev/null
export JAX_PLATFORMS=cpu JAX_ENABLE_X64=1 PYTHONDONTWRITEBYTECODE=1
export XLA_FLAGS="--xla_cpu_multi_thread_eigen=false intra_op_parallelism_threads=1"
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1
cd src
"$PY" -B - <<'PY'
import os, sys, jax, numpy, scipy
import climate.run
if os.environ.get("OSCILLIS_VARIANT") == "local":
    import climate.local
if (sys.version_info[:2], jax.__version__, numpy.__version__, scipy.__version__,
        jax.default_backend(), jax.config.x64_enabled) != (
        (3, 13), "0.11.1", "2.5.2", "1.18.1", "cpu", True):
    raise SystemExit(14)
PY

echo stage=run
remaining=$((DEADLINE_UNIX - $(date +%s)))
(( remaining > 0 && remaining <= 43200 ))
run_rc=0
export OSCILLIS_DEADLINE_UNIX="$DEADLINE_UNIX"
args=()
if [[ ${OSCILLIS_VARIANT:-climate} == local ]]; then
  runner=climate.local
  prefix=local
  export OSCILLIS_LOCAL_WORLD="$CLIMATE_SEED"
  if [[ $CLIMATE_SEED == 903 ]]; then
    export OSCILLIS_LOCAL_APPROVED=PILOT
    args=(--pilot)
  else
    export OSCILLIS_LOCAL_APPROVED=YES
  fi
else
  runner=climate.run
  prefix=loop
  export OSCILLIS_CLIMATE_WORLD="$CLIMATE_SEED"
  if [[ $CLIMATE_SEED == 903 ]]; then
    export OSCILLIS_CLIMATE_APPROVED=PILOT
    args=(--pilot)
  else
    export OSCILLIS_CLIMATE_APPROVED=YES
  fi
fi
timeout -k 30 "$remaining" "$PY" -B -u -m "$runner" "${args[@]}" "$OUT" |
  sed -unE "/^mode=(study|pilot) (seed|world)=(7[6-9]|80|903) arm=($prefix[123]_(fast|slow)|none|fixed69) step=[0-9]+\/(100000|300000)$/p" || run_rc=$?
cd "$WORK"
echo "stage=package rc=$run_rc"
pack=()
for item in check.json records; do
  if [[ -e "$OUT/$item" ]]; then pack+=("$item"); fi
done
if (( run_rc != 0 )) && [[ -d out/work ]]; then pack+=(work); fi
if (( run_rc == 0 )); then [[ -f out/check.json && -d out/records ]]; fi
if (( ${#pack[@]} )); then
  tar -czf results.tar.gz.tmp -C out "${pack[@]}"
  mv results.tar.gz.tmp results.tar.gz
  sha256sum results.tar.gz > results.tar.gz.sha256.tmp
  mv results.tar.gz.sha256.tmp results.tar.gz.sha256
fi
exit "$run_rc"
