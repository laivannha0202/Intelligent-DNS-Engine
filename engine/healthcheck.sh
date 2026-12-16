#!/bin/bash
set -euo pipefail
umask 077
. "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")/ide-env.sh"; cd "$IDE_HOME"
systemctl is-active --quiet AdGuardHome
for t in +tcp +notcp; do dig @$IDE_DNS_ADDR example.com "$t" +time=4 +tries=1 +short | grep -E '^[0-9]+\.' | grep -v '^0\.0\.0\.0$'; done
h=$IDE_TLS_HOST
[[ -n $h ]] || exit 0   # TLS check needs IDE_TLS_HOST (certificate name served by AdGuard Home)
ports="853"; [[ ${IDE_DOH:-1} == 1 ]] && ports="443 853"   # DoH is checked only where it is reachable (unset = legacy behaviour)
for p in $ports; do timeout 7 openssl s_client -connect $IDE_DNS_ADDR:$p -servername "$h" -verify_hostname "$h" -verify_return_error </dev/null 2>/dev/null | grep 'Verify return code: 0'; done
