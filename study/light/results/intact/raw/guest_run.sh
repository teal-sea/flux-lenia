#!/usr/bin/env bash
# One detached invocation in a newly created work directory: verify, stage,
# smoke-run AND smoke-score, then a screen run only (screen is scored offline).
# Writes logs/run.exit as its last action; that file is the only completion signal.
set -euo pipefail
umask 077
WORK="$HOME/work"
LOGS="$WORK/logs"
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
[[ $LANE =~ ^(flash|fusion|graft|fable|intact)$ && $DEADLINE_UNIX =~ ^[0-9]{10}$ ]]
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
if manifest["lane"] != os.environ["LANE"]:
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
[[ $commit =~ ^[0-9a-f]{7,40}$ ]]

echo stage=environment
export PATH="$HOME/.local/bin:$PATH"
if ! command -v uv >/dev/null 2>&1; then
  curl -LsSf https://astral.sh/uv/install.sh | sh >/dev/null
fi
PY="$WORK/venv/bin/python"
uv venv --python 3.13 "$WORK/venv" >/dev/null
uv pip install --python "$PY" "jax==0.11.1" "numpy==2.5.2" "scipy==1.18.1" pillow pytest >/dev/null
export JAX_PLATFORMS=cpu JAX_ENABLE_X64=1 PYTHONDONTWRITEBYTECODE=1
export XLA_FLAGS="--xla_cpu_multi_thread_eigen=false intra_op_parallelism_threads=1"
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1
cd src
"$PY" -B - <<'PY'
import sys, jax, numpy, scipy
if (sys.version_info[:2], jax.__version__, numpy.__version__, scipy.__version__,
        jax.default_backend(), jax.config.x64_enabled) != (
        (3, 13), "0.11.1", "2.5.2", "1.18.1", "cpu", True):
    raise SystemExit(14)
PY

# Intact's smoke can include dark qualification. Allow extra startup/qualification
# time, without using the 60 s package reserve or changing the absolute deadline.
intact_timeout() {
  local cap=$1 rem
  shift
  rem=$(( DEADLINE_UNIX - $(date +%s) - 60 ))
  (( rem > 0 )) || return 124
  (( cap <= rem )) || cap=$rem
  timeout -k 30 "$cap" "$@"
}
smoke_timeout=(timeout -k 30 600)
score_timeout=(timeout -k 30 300)
if [[ $LANE == intact ]]; then
  smoke_timeout=(intact_timeout 900)
  score_timeout=(intact_timeout 300)
fi
smoke_rc=0 score_rc=0 screen_rc=0
echo stage=smoke
(( $(date +%s) < DEADLINE_UNIX ))
"${smoke_timeout[@]}" "$PY" -B -u -m "study.light.$LANE.run" --mode smoke \
  --out "$WORK/out/smoke" --workers 6 || smoke_rc=$?
echo "stage=smoke-score smoke=$smoke_rc"
if (( smoke_rc == 0 )); then
  "${score_timeout[@]}" "$PY" -B -u -m "study.light.$LANE.score" \
    --input "$WORK/out/smoke" --out "$WORK/out/smoke-scored" || score_rc=$?
else
  score_rc=125
fi
echo "stage=screen smoke=$smoke_rc score=$score_rc"
if (( smoke_rc == 0 && score_rc == 0 )); then
  rem=$(( DEADLINE_UNIX - $(date +%s) - 60 ))
  if (( rem > 0 )); then
    timeout -k 30 "$rem" "$PY" -B -u -m "study.light.$LANE.run" --mode screen \
      --out "$WORK/out/screen" --workers 6 || screen_rc=$?
  else
    screen_rc=124
  fi
fi

cd "$WORK"
echo "stage=package smoke=$smoke_rc score=$score_rc screen=$screen_rc"
shopt -s nullglob
pack=()
for item in smoke smoke-scored screen; do
  [[ -d "out/$item" ]] && pack+=("$item")
done
if (( ${#pack[@]} )); then
  tar -czf results.tar.gz.tmp -C out "${pack[@]}"
  mv results.tar.gz.tmp results.tar.gz
  sha256sum results.tar.gz > results.tar.gz.sha256.tmp
  mv results.tar.gz.sha256.tmp results.tar.gz.sha256
fi
rc=0
(( smoke_rc )) && rc=$smoke_rc
(( rc == 0 && score_rc )) && rc=$score_rc
(( rc == 0 && screen_rc )) && rc=$screen_rc
exit "$rc"
