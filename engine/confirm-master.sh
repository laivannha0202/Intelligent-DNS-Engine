#!/bin/bash
set -euo pipefail
umask 077
. "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")/ide-env.sh"; cd "$IDE_HOME"
exec 8>update.lock; flock -w 5 8 || exit 0
[[ -L filters/pending && -e config/p2/live ]] || exit 0
file=$AGH_DIR/userfilters/validated.txt
cache=$AGH_DIR/data/filters/1900000001.txt
rev=$(readlink filters/pending); [[ $rev =~ ^rev\.[a-zA-Z0-9]{8}$ ]]
health(){
 scripts/healthcheck.sh >/dev/null && dig @$IDE_DNS_ADDR pagead2.googlesyndication.com +time=3 +tries=1 +short | grep -qx '0.0.0.0' && awk '/MemAvailable:/ {exit ($2<184320)}' /proc/meminfo
}
swap(){ ln -sfn "$1" filters/.swap; mv -Tf filters/.swap "filters/$2"; }
if (cd filters/pending && sha256sum --quiet -c SHA256SUMS) && cmp -s "$file" filters/pending/master.txt; then
 if cmp -s "$cache" "$file"; then
  if health && python3 scripts/acceptance.py refresh; then
   older=$(readlink filters/previous || :); last=$(readlink filters/serving)
   swap "$last" previous; swap "$rev" current; swap "$rev" serving; unlink filters/pending
   if [[ -s filters/serving/fetch-state.json ]]; then
    python3 scripts/source_guard.py confirmed filters/serving
   fi
   if [[ ${IDE_AUTO_RECOVERY:-0} == 1 ]]; then
    python3 scripts/drift.py --confirmed-master || echo 'WARNING: baseline unchanged; inspect ide drift' >&2
   fi
   mapfile -t keep < <(ls -1dt filters/rev.* 2>/dev/null | head -7)
   for d in filters/rev.*; do case " ${keep[*]} " in *" $d "*) ;; *) [[ $d -ef filters/serving || $d -ef filters/previous || $d -ef filters/current ]] || rm -rf -- "$d";; esac; done
   echo 'Native refresh verified'; exit 0
  fi
 elif (( $(date +%s)-$(stat -c %Y filters/pending) < 8100 )) && health; then echo 'Waiting for native reader'; exit 0; fi
fi
# No API secrets. Restart only for an actual rollback after native activation.
(cd filters/serving && sha256sum --quiet -c SHA256SUMS)
install -m600 filters/serving/master.txt "$file.rollback"; mv -Tf "$file.rollback" "$file"
if ! cmp -s "$cache" "$file"; then
 systemctl stop AdGuardHome; trap 'systemctl start AdGuardHome' EXIT
 install -m600 "$file" "$cache.restore"; mv -Tf "$cache.restore" "$cache"; systemctl start AdGuardHome; trap - EXIT
 for i in {1..30}; do if health; then break; fi; sleep 1; done
fi
rm -f filters/rejected; mv -T filters/pending filters/rejected; health; echo 'Rejected candidate; previous file restored'; exit 1
