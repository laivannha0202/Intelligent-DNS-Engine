#!/bin/bash
set -euo pipefail
umask 077
. "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")/ide-env.sh"; cd "$IDE_HOME"
if [[ -z ${IDE_LOCK_HELD:-} ]]; then exec 8>>update.lock; flock -w 120 8; fi
[[ -L filters/pending ]]; rev=$(readlink filters/pending); mkdir -p config/p3 benchmarks/p2 reports
(cd filters/pending && sha256sum --quiet -c SHA256SUMS)
f=$AGH_DIR/data/filters/1900000001.txt; pub=$AGH_DIR/userfilters/validated.txt
cmp "$pub" filters/pending/master.txt
cp -p "$f" config/p3/data-filter-before.bak
restore(){ trap - ERR; install -m600 filters/serving/master.txt "$f.r"; systemctl stop AdGuardHome; mv -f "$f.r" "$f"; install -m600 filters/serving/master.txt "$pub"; systemctl start AdGuardHome; for i in {1..60}; do dig @$IDE_DNS_ADDR example.com +time=1 +tries=1 +short 2>/dev/null | grep -q '^[1-9]' && break; sleep .25; done; mv -T filters/pending filters/rejected 2>/dev/null || true; echo RESTORED; exit 1; }
trap restore ERR
t0=$(date +%s%3N)
systemctl stop AdGuardHome
install -m600 filters/pending/master.txt "$f.n"; mv -f "$f.n" "$f"
systemctl start AdGuardHome
for i in {1..80}; do dig @$IDE_DNS_ADDR example.com +time=1 +tries=1 +short 2>/dev/null | grep -q '^[1-9]' && break; sleep .25; done
echo "Recovery_ms=$(( $(date +%s%3N)-t0 ))"
sleep 20
scripts/healthcheck.sh >/dev/null
dig @$IDE_DNS_ADDR pagead2.googlesyndication.com +short | grep -qx 0.0.0.0
trap - ERR
[[ -n ${IDE_LOCK_HELD:-} ]] || flock -u 8
scripts/confirm-master.sh
echo FINAL; ls -l filters | grep -E 'pending|serving' | awk '{print $9,$10,$11}'; wc -l <"$f"; systemctl show AdGuardHome -p NRestarts -p MainPID
