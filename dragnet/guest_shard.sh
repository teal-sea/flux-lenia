#!/usr/bin/env bash
# Run once in a fresh Boat guest. Publish the exit file last.
set -euo pipefail
umask 077
work="$HOME/work"
cd "$work"
mkdir logs
exec >logs/guest.log 2>logs/guest.err
finish() {
  local rc=$?
  trap - EXIT
  printf '%d\n' "$rc" > "$work/logs/run.exit.tmp"
  mv "$work/logs/run.exit.tmp" "$work/logs/run.exit"
  exit "$rc"
}
trap finish EXIT

[[ $EXPECTED_TAR_SHA =~ ^[0-9a-f]{64}$ && $DEADLINE_UNIX =~ ^[0-9]{10}$ ]]
printf '%s  source.tar.gz\n' "$EXPECTED_TAR_SHA" | sha256sum --status -c -
mkdir src
tar -xzf source.tar.gz -C src
cmp guest_shard.sh src/dragnet/guest_shard.sh
unset PYTHONPATH PYTHONHOME
cd src
commit=$(python3 -IB - <<'PY'
import hashlib
import json
from pathlib import Path

manifest = json.loads(Path("MANIFEST.json").read_bytes())
files = manifest["files"]
if {str(p) for p in Path(".").rglob("*") if p.is_file()} != set(files) | {"MANIFEST.json"}:
    raise SystemExit(11)
for name, info in files.items():
    data = Path(name).read_bytes()
    if len(data) != info["bytes"] or hashlib.sha256(data).hexdigest() != info["sha256"]:
        raise SystemExit(11)
print(manifest["commit"])
PY
)
[[ $commit =~ ^[0-9a-f]{40}$ ]]
export OSCILLIS_CODE_COMMIT="$commit" OSCILLIS_DRAGNET_APPROVED=YES
export PATH="$HOME/.local/bin:$PATH"
if ! command -v uv >/dev/null 2>&1; then
  curl -LsSf https://astral.sh/uv/install.sh | sh >/dev/null
fi
python="$work/venv/bin/python"
uv venv --python 3.13 "$work/venv"
uv pip install --python "$python" "jax==0.11.1" "numpy==2.5.2" "scipy==1.18.1"
export JAX_PLATFORMS=cpu JAX_ENABLE_X64=1 PYTHONDONTWRITEBYTECODE=1
export XLA_FLAGS="--xla_cpu_multi_thread_eigen=false intra_op_parallelism_threads=1"
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1

remaining=$((DEADLINE_UNIX - $(date +%s)))
(( remaining > 0 && remaining <= 7200 ))
# Let the EXIT trap propagate the timing gate's code 75 even without records.
timeout -k 30 "$remaining" "$python" -B -u -m dragnet.sweep shard \
  --shard "$1" --num-shards "$2" --steps "$3" --world "$4" \
  --deadline "$DEADLINE_UNIX" --out "$work/out"
cd "$work"
tar -czf results.tar.gz -C out shard_check.json records
sha256sum results.tar.gz > results.tar.gz.sha256
