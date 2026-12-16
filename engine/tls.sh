#!/bin/bash
set -euo pipefail
umask 077
. "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")/ide-env.sh"; cd "$IDE_HOME"
h=$IDE_TLS_HOST
[[ -n $h ]] || exit 0   # TLS check needs IDE_TLS_HOST (certificate name served by AdGuard Home)
ports="853"; [[ ${IDE_DOH:-1} == 1 ]] && ports="443 853"
for p in $ports; do
 for v in tls1_2 tls1_3; do
  echo "$p $v"; timeout 10 openssl s_client -connect $IDE_DNS_ADDR:$p -servername "$h" -verify_hostname "$h" -verify_return_error -"$v" -alpn "$([ $p = 443 ] && echo h2,http/1.1 || echo dot)" -reconnect </dev/null 2>/dev/null | grep -E '^(New,|Reused,|ALPN protocol|Verify return code)' | sort | uniq -c
 done
done
