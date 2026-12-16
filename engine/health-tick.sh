#!/bin/bash
set -uo pipefail
umask 077
. "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")/ide-env.sh"; cd "$IDE_HOME"
exec 7>health.lock; flock -n 7 || exit 0
rc=0; n=$(cat logs/health.fail 2>/dev/null || echo 0)
if timeout 40 scripts/healthcheck.sh >/dev/null 2>&1 && awk '/MemAvailable:/ {exit ($2<102400)}' /proc/meminfo; then echo 0 >logs/health.fail
else
 n=$((n+1)); echo "$n" >logs/health.fail; echo "healthcheck failed $n/3"; rc=1
 if (( n >= 3 )); then echo 'restarting AdGuardHome after 3 failed checks'; systemctl restart AdGuardHome; echo 0 >logs/health.fail; fi
fi
if [[ -L filters/pending ]]; then scripts/confirm-master.sh || rc=1; fi
exit $rc
