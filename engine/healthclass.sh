#!/bin/bash
# healthclass.sh - classify the resolver's state (read-only, ~4 small DNS queries). Prints one line:  class=<name> [detail=...]   Exit 0 only for class=ok.
#   process           AdGuardHome.service is not active                                   -> restart is the right response
#   dns-core          service active but the local address does not answer at all        -> restart is the right response (after consecutive failures)
#   upstream          local answers SERVFAIL/REFUSED while the host itself can reach the Internet -> NOT fixed by a restart
#   external-network  local fails AND the host cannot reach an outside resolver either    -> NOT fixed by a restart
#   transport         DoT/DoH port refuses TCP while plain DNS works                       -> warn
#   tls               certificate/hostname verification fails on an open encrypted port    -> warn (restart cannot renew a certificate)
#   filter            a known-blocked name resolves to a real address although a Master is serving -> warn (reload may be in progress)
#   memory            MemAvailable below IDE_HEALTH_MIN_MEM_KB (default 102400)           -> restart only if AdGuard Home itself is huge (see health-tick.sh)
set -uo pipefail
. "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")/ide-env.sh"; cd "$IDE_HOME" || exit 1
say() { echo "class=$1${2:+ detail=$2}"; [[ $1 == ok ]]; exit $?; }
d() { timeout 8 dig @"$IDE_DNS_ADDR" "$@" +time=3 +tries=1 +noall +comments +answer 2>&1; }
systemctl is-active --quiet AdGuardHome || say process service-not-active
tcp=$(d example.com A +tcp); udp=$(d example.com A)
pos() { grep -E '^example\.com\.[[:space:]]+[0-9]+[[:space:]]+IN[[:space:]]+A[[:space:]]+[0-9]+\.' <<<"$1" | grep -qv '[[:space:]]0\.0\.0\.0$'; }
if ! pos "$tcp" && ! pos "$udp"; then
  if grep -qE 'status: (SERVFAIL|REFUSED)' <<<"$tcp$udp"; then
    timeout 8 dig @9.9.9.9 example.com A +time=3 +tries=1 +short 2>/dev/null | grep -qE '^[0-9]+\.' && say upstream servfail-while-host-online || say external-network host-cannot-reach-outside-resolver
  fi
  grep -qE 'status: NOERROR' <<<"$tcp$udp" && say upstream empty-answer
  say dns-core no-response-on-local-address
fi
if [[ -n $IDE_TLS_HOST ]]; then
  ports="853"; [[ $IDE_DOH == 1 ]] && ports="443 853"
  for p in $ports; do
    timeout 4 bash -c "exec 3<>/dev/tcp/$IDE_DNS_ADDR/$p" 2>/dev/null || say transport "port-$p-refuses-connections"
    timeout 8 openssl s_client -connect "$IDE_DNS_ADDR:$p" -servername "$IDE_TLS_HOST" -verify_hostname "$IDE_TLS_HOST" -verify_return_error </dev/null 2>/dev/null | grep -q 'Verify return code: 0' || say tls "port-$p-certificate-verification-failed"
  done
fi
if [[ -s filters/serving/master.txt ]]; then
  b=$(d pagead2.googlesyndication.com A | grep -E '^pagead2\.googlesyndication\.com\.' | head -1)
  [[ -z $b || $b == *$'\t'0.0.0.0 || $b == *' 0.0.0.0' ]] || say filter known-ad-host-not-blocked
fi
mem=$(awk '/MemAvailable:/ {print $2}' /proc/meminfo)
[[ $mem -ge ${IDE_HEALTH_MIN_MEM_KB:-102400} ]] || say memory "MemAvailable-${mem}kB"
say ok
