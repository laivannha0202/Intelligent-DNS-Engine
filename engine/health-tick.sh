#!/bin/bash
# health-tick.sh - every-5-minutes watchdog. It CLASSIFIES the failure (healthclass.sh) and restarts AdGuard Home ONLY for failures a restart can fix.
#   restart-eligible: process (service not active), dns-core (running but silent), memory when AdGuard Home itself exceeds IDE_AGH_MAX_RSS_KB (default 450000)
#   never restarted for: upstream, external-network, transport, tls, filter, plain memory pressure (they are logged and reported; a restart would only add an outage)
# Restart policy: after IDE_HEALTH_FAILS (default 3) consecutive eligible failures; at most 3 restarts per 60 minutes and 10 minutes apart (circuit breaker: when
# open, no restart is attempted, the tick exits 1 so the failed unit shows up, and the event is logged). After a restart it waits up to 40 s for DNS and logs the outcome.
# Events: logs/health-events.jsonl (one JSON object per non-ok tick / action). State: logs/health.fail (consecutive eligible failures), logs/health.restarts.
set -uo pipefail
umask 077
here=$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")
. "$here/ide-env.sh"; cd "$IDE_HOME" || exit 1
exec 7>health.lock; flock -n 7 || exit 0
mkdir -p logs; ev=logs/health-events.jsonl
log() { printf '{"ts":"%s","class":"%s","action":"%s","consecutive":%s,"detail":"%s"}\n' "$(date -u +%FT%TZ)" "$1" "$2" "${3:-0}" "${4:-}" >>"$ev"; }
cls=$(timeout 60 "${IDE_HEALTHCLASS:-$here/healthclass.sh}" 2>&1 | tail -1); cls=${cls:-class=dns-core detail=classifier-no-output}
c=${cls#class=}; c=${c%% *}; detail=; [[ $cls == *detail=* ]] && detail=${cls#*detail=}
rc=0; n=$(cat logs/health.fail 2>/dev/null || echo 0); [[ $n =~ ^[0-9]+$ ]] || n=0
eligible=0
case $c in
  ok) echo 0 >logs/health.fail; n=0;;
  process|dns-core) eligible=1;;
  memory) rss=$(ps -o rss= -C AdGuardHome 2>/dev/null | awk '{s+=$1} END{print s+0}'); (( rss > ${IDE_AGH_MAX_RSS_KB:-450000} )) && eligible=1; detail="$detail rss=${rss}kB";;
esac
if [[ $c != ok ]]; then
  rc=1; echo "health: class=$c ${detail:+($detail)}"
  if (( eligible )); then
    n=$((n+1)); echo "$n" >logs/health.fail
    if (( n >= ${IDE_HEALTH_FAILS:-3} )); then
      now=$(date +%s); recent=0; last=0
      while read -r t; do [[ $t =~ ^[0-9]+$ ]] || continue; (( now - t < 3600 )) && recent=$((recent+1)); (( t > last )) && last=$t; done < <(cat logs/health.restarts 2>/dev/null)
      if (( recent >= ${IDE_HEALTH_MAX_RESTARTS:-3} )); then log "$c" circuit-open "$n" "$recent restarts in the last hour"; echo 'health: restart circuit is OPEN (3 restarts in 60 min); not restarting again'
      elif (( now - last < ${IDE_HEALTH_COOLDOWN:-600} )); then log "$c" cooldown "$n" "last restart $((now-last))s ago"
      else
        echo "$now" >>logs/health.restarts; tail -n 20 logs/health.restarts >logs/health.restarts.tmp; mv -f logs/health.restarts.tmp logs/health.restarts
        log "$c" restart "$n" "$detail"; systemctl restart AdGuardHome; echo 0 >logs/health.fail
        for _ in $(seq 1 20); do sleep 2; if timeout 8 "${IDE_HEALTHCLASS:-$here/healthclass.sh}" >/dev/null 2>&1; then log ok recovered 0 "after restart"; rc=0; break; fi; done
        (( rc == 0 )) || log "$c" still-failing "$n" "after restart"
      fi
    else log "$c" counting "$n" "$detail"; fi
  else
    echo 0 >logs/health.fail; log "$c" "no-restart" 0 "$detail"
  fi
fi
if [[ -L filters/pending ]]; then scripts/confirm-master.sh || rc=1; fi
exit $rc
