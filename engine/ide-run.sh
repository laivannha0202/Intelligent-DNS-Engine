#!/bin/bash
# ide-run: run a background task under the unified scheduler policy.
#   ide-run.sh [--heavy|--light] [--lock-wait SECONDS] -- command [args...]
# heavy (default): resource governor + exclusive $IDE_HOME/update.lock (shared by update, discovery, quality, query-log analysis, staging, backup, restore, publish).
#   Rule of thumb: every task whose peak memory is above ~100 MiB is heavy, so two big tasks never overlap (staging ~220 MiB + query-log analysis ~150 MiB would
#   not fit beside AdGuard Home on a 1 GiB host). light = governor only: tiny read-only checks (source HEAD requests, relay probe).
# The governor runs BEFORE waiting for the lock (cheap early deferral) and AGAIN right after the lock is acquired (a long wait changes the machine state).
# Exit 75 = deferred (resources low or lock busy); units set SuccessExitStatus=75 so a deferral is not a failure. A deferral is NOT a success: the task's
# state is written to logs/task.<name>.status ("<epoch> <rc> ok|deferred|failed") and consecutive deferrals are counted in logs/task.<name>.defer
# (ide report / ide doctor warn when a task has been deferred repeatedly).
# The kernel drops flock locks when the holder dies, so a stale lock cannot survive a crash; a hung holder is bounded by the unit's RuntimeMaxSec/TimeoutStartSec.
set -uo pipefail
umask 077
here=$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")
. "$here/ide-env.sh"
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
name=$(basename "${1##*/}" | sed 's/\.[a-z]*$//'); [[ $name == python3 || $name == nice ]] && name=$(basename "${2:-task}" | sed 's/\.[a-z]*$//')
mkdir -p logs
record() { # record RC
  local rc=$1 st=failed
  (( rc == 0 )) && st=ok; (( rc == 75 )) && st=deferred
  printf '%s %s %s\n' "$(date +%s)" "$rc" "$st" > "logs/task.$name.status"
  if (( rc == 75 )); then echo $(( $(cat "logs/task.$name.defer" 2>/dev/null || echo 0) + 1 )) > "logs/task.$name.defer"; printf '%s deferred %s\n' "$(date -u +%FT%TZ)" "$name" >> logs/deferred.log
  else echo 0 > "logs/task.$name.defer"; fi
}
gov() { local out rc; out=$(python3 "$here/governor.py" --json 2>&1); rc=$?
  if (( rc == 75 )); then echo "deferred: $out" >&2; record 75; exit 75
  elif (( rc != 0 )); then echo "governor error: $out" >&2; record "$rc"; exit "$rc"; fi; }
gov
if [[ $class == light ]]; then nice -n 15 "$@"; rc=$?; record "$rc"; exit "$rc"; fi
exec 9>>update.lock
if (( wait_s > 0 )); then flock -w "$wait_s" 9 || { echo 'deferred: update.lock busy' >&2; record 75; exit 75; }
else flock -n 9 || { echo 'deferred: update.lock busy' >&2; record 75; exit 75; }; fi
gov   # the wait may have been long: look at the machine again before starting
export IDE_LOCK_HELD=1
nice -n 15 ionice -c3 "$@"; rc=$?   # fd 9 stays open for the whole task: the lock lives as long as the task; children must not re-lock (IDE_LOCK_HELD=1)
record "$rc"; exit "$rc"
