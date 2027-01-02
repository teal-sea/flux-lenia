#!/usr/bin/env bash
# Browser checks under the host cap. Usage: qa.sh PAGE.html EXPECTED.json SCORE.json OUTDIR
# The cap covers one study build (ten worlds, 1000 frames) only if it finishes in the time limit.
export XDG_RUNTIME_DIR=/run/user/$(id -u) DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/$(id -u)/bus
exec systemd-run --user -q --scope -p MemoryMax=1600M -p MemorySwapMax=0 -p CPUQuota=100% timeout 110s taskset -c 6 \
  node "$(dirname "$(readlink -f "$0")")/test.js" "$@"
