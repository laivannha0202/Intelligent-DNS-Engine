#!/bin/bash
# ide-run: run a background task under the unified scheduler policy.
#   ide-run.sh [--heavy|--light] [--lock-wait SECONDS] -- command [args...]
# heavy (default): resource governor preflight + exclusive $IDE_HOME/update.lock (shared by update, discovery, quality, staging, backup, publish).
# light: governor preflight only (read-only analysis).
# Exit 75 = deferred (resources low or lock busy); units set SuccessExitStatus=75 so a deferral is not a failure.
# The kernel drops flock locks when the holder dies, so a stale lock cannot survive a crash; a hung holder is bounded by the unit's RuntimeMaxSec/TimeoutStartSec.
set -uo pipefail
umask 077
. "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")/ide-env.sh"
cd "$IDE_HOME" || exit 1
class=heavy; wait_s=0
while [[ $# -gt 0 ]]; do
  case $1 in
    --heavy) class=heavy;; --light) class=light;;
    --lock-wait) wait_s=${2:?}; shift;;
    --) shift; break;;
    *) echo "ide-run: unknown option $1" >&2; exit 64;;
  esac; shift
done
[[ $# -gt 0 ]] || { echo 'ide-run: command required' >&2; exit 64; }
out=$(python3 "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")/governor.py" --json 2>&1); rc=$?
if (( rc == 75 )); then echo "deferred: $out" >&2; mkdir -p logs; printf '%s deferred %s\n' "$(date -u +%FT%TZ)" "$*" >> logs/deferred.log; exit 75
elif (( rc != 0 )); then echo "governor error: $out" >&2; exit "$rc"; fi
if [[ $class == light ]]; then exec nice -n 15 "$@"; fi
exec 9>>update.lock
if (( wait_s > 0 )); then flock -w "$wait_s" 9 || { echo 'deferred: update.lock busy' >&2; exit 75; }
else flock -n 9 || { echo 'deferred: update.lock busy' >&2; exit 75; }; fi
export IDE_LOCK_HELD=1
exec nice -n 15 ionice -c3 "$@"   # fd 9 is inherited on purpose: the lock lives as long as the task; children must not re-lock (IDE_LOCK_HELD=1)
