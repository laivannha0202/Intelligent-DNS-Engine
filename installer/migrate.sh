#!/bin/bash
# migrate.sh [--apply | --rollback] [--ide-home DIR] [--agh-dir DIR] [--profile P]
# Adopt an EXISTING installation (e.g. the Phase 5 layout under /opt/adguard-optimization) without moving data or restarting AdGuard Home.
# Default is a dry run that prints the plan. --apply is one transaction:
#   preflight -> validate layout -> snapshot timer state -> quiesce (stop timers, take update.lock + health.lock) -> verified backup
#   -> stage + validate every new file -> apply (every touched path is journalled first) -> verify systemd + DNS + doctor -> commit -> restore timers
# Any failure (or SIGINT/SIGTERM) rolls EVERY journalled path back (scripts, /etc/ide, VERSION, CLI symlink, units, drop-ins, new config files, timer
# enable/active state), re-verifies DNS and exits non-zero. A transaction that was interrupted hard (power loss, SIGKILL) leaves $IDE_HOME/.migrate/current;
# the next run refuses to continue and tells you to run:  migrate.sh --rollback
# AdGuard Home is never restarted. Test hook (disposable hosts only): IDE_TEST_FAIL_AT=<stage> makes the named stage fail.
set -euo pipefail
umask 077
SRC=$(cd "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")/.." && pwd)
apply=0; rollback_only=0; home=/opt/adguard-optimization; agh=/opt/AdGuardHome; profile=lite
while [[ $# -gt 0 ]]; do case $1 in --apply) apply=1;; --rollback) rollback_only=1;; --ide-home) home=${2:?}; shift;; --agh-dir) agh=${2:?}; shift;; --profile) profile=${2:?}; shift;; -h|--help) sed -n '2,12p' "$0"; exit 0;; *) echo "unknown option $1" >&2; exit 64;; esac; shift; done
# shellcheck disable=SC2034  # read by fp() in lib-tx.sh
TXNAME=migrate
M=$home/.migrate
SYS=/etc/systemd/system

. "$SRC/engine/lib-tx.sh"
addr=127.0.0.1; tlshost=; doh=1
dns_ok() { local _; for _ in 1 2 3; do if ( export IDE_HOME=$home AGH_DIR=$agh IDE_DNS_ADDR=$addr IDE_TLS_HOST=$tlshost IDE_DOH=$doh IDE_CONF=/nonexistent; cd "$home" && bash scripts/healthcheck.sh >/dev/null 2>&1 ); then return 0; fi; sleep 5; done; return 1; }

if (( rollback_only )); then
  [[ $EUID == 0 ]] || { echo 'run as root' >&2; exit 77; }
  [[ -f $M/current ]] || { echo 'no interrupted migration found'; exit 0; }
  tx=$(cat "$M/current"); [[ -d $tx ]] || { echo "journal $tx missing" >&2; exit 1; }
  echo "rolling back interrupted migration $tx"; rollback_tx "$tx"; restart_timers "$tx"; rm -f "$M/current"
  if [[ -f $tx/conf.env ]]; then . "$tx/conf.env"; home=$IDE_HOME; agh=$AGH_DIR; addr=$IDE_DNS_ADDR; tlshost=$IDE_TLS_HOST; doh=$IDE_DOH; fi
  dns_ok && echo 'rolled back; DNS healthy' || { echo 'rolled back, but the health check still fails: investigate' >&2; exit 1; }
  exit 0
fi

[[ -f $agh/AdGuardHome.yaml && -d $home/scripts ]] || { echo "no existing installation at $home / $agh" >&2; exit 1; }
[[ -f $M/current ]] && { echo "an interrupted migration exists ($(cat "$M/current")): run  migrate.sh --rollback  first" >&2; exit 1; }
[[ -L $home/filters/pending ]] && { echo 'a native refresh is pending; migrate after it confirms' >&2; exit 1; }
[[ -f $SRC/profiles/$profile.conf ]] || { echo "unknown profile $profile" >&2; exit 64; }
read -r addr tlshost nd doh < <(python3 - "$agh/AdGuardHome.yaml" <<'PY'
import re,sys,yaml
c=yaml.safe_load(open(sys.argv[1]));d=c['dns']
bind=next((h for h in d['bind_hosts'] if h not in('0.0.0.0','::')),'127.0.0.1')
nd=''
for u in d.get('upstream_dns',[]):
    m=re.search(r'dns\.nextdns\.io/([A-Za-z0-9]+)',u)
    if m:nd=m[1];break
t=c.get('tls') or {}
tls_on=bool(t.get('enabled'))
# DoH shares the web UI listener: it is reachable at the DNS address unless the UI is bound to loopback while DNS is not
http_host=((c.get('http') or {}).get('address') or '127.0.0.1:3000').rsplit(':',1)[0].strip('[]')
loop=('127.0.0.1','::1','localhost')
doh=1 if (tls_on and int(t.get('port_https') or 0)>0 and (bind in loop or http_host not in loop)) else 0
print(bind,(t.get('server_name') if tls_on else '') or '-',nd or '-',doh)
PY
)
[[ $tlshost == - ]] && tlshost=; [[ $nd == - ]] && nd=
iface=$(ip -o route get 1.1.1.1 2>/dev/null | sed -n 's/.* dev \([^ ]*\).*/\1/p' || true)
echo "Detected: IDE_HOME=$home AGH_DIR=$agh DNS_ADDR=$addr IFACE=$iface TLS_HOST=${tlshost:-<none>} DOH=$doh NEXTDNS=${nd:+<set>}"
timers=$(systemctl list-unit-files --no-legend 'adguard-*.timer' 'ide-*.timer' 2>/dev/null | awk '{print $1}' | tr '\n' ' ')
echo "Existing timers: $timers"
if (( ! apply )); then
  cat <<EOF
DRY RUN. The transaction would: lock update.lock/health.lock, stop the timers above, take a verified private backup, stage and validate all files,
  write /etc/ide/ide.conf (TLS host and DoH detected from AdGuardHome.yaml), replace engine scripts (old ones kept in $home/scripts.pre-ide-<ts>),
  add systemd drop-ins (governor + shared lock + exit 75 = deferred) for the existing timers, add ide-retention/backup/report timers,
  verify systemd/DNS/doctor, then restore the timers. Any failure rolls everything back. AdGuard Home is not restarted.
  Re-run with --apply (root).
EOF
  exit 0
fi
[[ $EUID == 0 ]] || { echo 'run as root' >&2; exit 77; }
[[ ! -f /etc/ide/ide.conf || ! -f $home/VERSION || $(cat "$home/VERSION") != "$(cat "$SRC/VERSION")" ]] || { echo 'already migrated to this version'; exit 0; }
ts=$(date -u +%Y%m%dT%H%M%SZ)

# ---------- 1. preflight (read-only) ----------
fp preflight
for f in "$SRC"/engine/*.py; do python3 -B -c 'import sys;compile(open(sys.argv[1],encoding="utf-8").read(),sys.argv[1],"exec")' "$f"; done
for f in "$SRC"/engine/*.sh "$SRC"/engine/ide; do bash -n "$f"; done
avail=$(df -Pm "$home" | awk 'END{print $4}'); [[ $avail -gt 1024 ]] || { echo "need >1 GiB free under $home (have ${avail} MiB)" >&2; exit 1; }
cmp -s "$agh/userfilters/validated.txt" "$home/filters/serving/master.txt" 2>/dev/null || { echo 'AdGuard Home Master differs from filters/serving: finish or roll back the running pipeline first' >&2; exit 1; }
for s in $(systemctl list-units --state=activating,active --no-legend --type=service 'adguard-*' 'ide-*' 2>/dev/null | awk '{print $1}'); do
  [[ $s == adguard-health.service || $s == ide-health.service ]] && continue
  echo "job $s is running; try again when it has finished" >&2; exit 75
done

# ---------- 2. transaction ----------
install -d -m700 "$M"; TX=$M/tx-$ts; install -d -m700 "$TX/files"; : >"$TX/journal"; : >"$TX/tracked"
: >"$TX/timers.before"
for t in $(systemctl list-unit-files --no-legend 'adguard-*.timer' 'ide-*.timer' 2>/dev/null | awk '{print $1}'); do
  printf '%s %s %s\n' "$t" "$(systemctl is-enabled "$t" 2>/dev/null || echo disabled)" "$(systemctl is-active "$t" 2>/dev/null || echo inactive)" >>"$TX/timers.before"
done
printf 'IDE_HOME=%s\nAGH_DIR=%s\nIDE_DNS_ADDR=%s\nIDE_TLS_HOST=%s\nIDE_DOH=%s\n' "$home" "$agh" "$addr" "$tlshost" "$doh" >"$TX/conf.env"
echo "$TX" >"$M/current"
done_ok=0
on_exit() {
  local rc=$?
  trap - EXIT ERR INT TERM
  if (( ! done_ok )); then
    echo "[migrate] FAILED (exit $rc): rolling back all changes" >&2
    rollback_tx "$TX"; restart_timers "$TX"; rm -f "$M/current"
    if dns_ok; then echo '[migrate] rolled back; DNS healthy; the previous installation is intact. Journal: '"$TX" >&2
    else echo '[migrate] rolled back, but the health check still fails: investigate (journal '"$TX"')' >&2; fi
    exit "$([[ $rc == 0 ]] && echo 1 || echo "$rc")"
  fi
}
trap on_exit EXIT; trap 'exit 130' INT; trap 'exit 143' TERM

fp quiesce
snapshot_prior_failures
for t in $(awk '$3=="active"{print $1}' "$TX/timers.before"); do systemctl stop "$t"; done
exec 9>>"$home/update.lock"; flock -w "${IDE_LOCK_WAIT:-600}" 9 || { echo 'update.lock busy' >&2; exit 75; }
exec 7>>"$home/health.lock"; flock -w 60 7 || { echo 'health.lock busy' >&2; exit 75; }
[[ ! -L $home/filters/pending ]] || { echo 'a native refresh became pending' >&2; exit 1; }
export IDE_LOCK_HELD=1

fp backup
cp "$SRC/profiles/$profile.conf" "$TX/profile.conf"
{ echo "# generated by migrate.sh $ts"; echo "IDE_HOME=$home"; echo "AGH_DIR=$agh"; echo "IDE_DNS_ADDR=$addr"; echo "IDE_IFACE=$iface"; echo "IDE_TLS_HOST=$tlshost"; echo "IDE_DOH=$doh"; echo "IDE_NEXTDNS_ID=$nd"; echo 'IDE_BACKUP_DIR=/var/backups/ide'; cat "$SRC/profiles/$profile.conf"; } >"$TX/ide.conf.new"
bk=$(IDE_CONF=$TX/ide.conf.new IDE_HOME=$home AGH_DIR=$agh "$SRC/engine/ide-backup.sh" --secrets); echo "backup (private): $bk"
IDE_CONF=$TX/ide.conf.new IDE_HOME=$home AGH_DIR=$agh "$SRC/engine/verify-backup.sh" "$bk" >/dev/null

fp stage
STG=$TX/stage; install -d -m700 "$STG/scripts" "$STG/units" "$STG/dropins"
for f in "$SRC"/engine/*; do [[ -f $f ]] && install -m755 "$f" "$STG/scripts/$(basename "$f")"; done
( cd "$SRC/engine" && for f in *; do [[ -f $f ]] && cmp -s "$f" "$STG/scripts/$f"; done )
declare -A mode=([adguard-master-update]="--heavy --lock-wait 600:update-blocklists.sh" [adguard-discover]="--heavy --lock-wait 3000:discover-sources.py --promote" [adguard-quality]="--heavy --lock-wait 3000:source-quality.py --apply" [adguard-qlog-intel]="--heavy --lock-wait 600:qlog-intel.py" [adguard-source-watch]="--light:source-watch.py" [adguard-relay-health]="--light:relay-health.py")
for u in "${!mode[@]}"; do
  [[ -f $SYS/$u.service ]] || continue
  flags=${mode[$u]%%:*}; cmd=${mode[$u]#*:}
  printf '[Service]\nSuccessExitStatus=75\nExecStart=\nExecStart=%s/scripts/ide-run.sh %s -- %s/scripts/%s\n' "$home" "$flags" "$home" "$cmd" >"$STG/dropins/$u.conf"
done
python3 "$SRC/installer/render_units.py" --src "$SRC/systemd" --out "$STG/units" --conf "$TX/ide.conf.new" --ide-home "$home" --agh-dir "$agh" \
  --skip AdGuardHome.service.in --skip ide-health.service.in --skip ide-health.timer --skip ide-master-update.service.in --skip ide-master-update.timer --skip ide-discover.service.in --skip ide-discover.timer \
  --skip ide-quality.service.in --skip ide-quality.timer --skip ide-qlog-intel.service.in --skip ide-qlog-intel.timer --skip ide-source-watch.service.in --skip ide-source-watch.timer --skip ide-relay-health.service.in --skip ide-relay-health.timer >/dev/null
for f in "$STG"/units/*.service; do [[ -f $f ]] || continue; grep -q '^ExecStart=' "$f" || { echo "staged unit $f has no ExecStart" >&2; exit 1; }; done
python3 - "$TX/ide.conf.new" <<'PY'
import sys
d=dict(l.split('=',1) for l in open(sys.argv[1]) if '=' in l and not l.startswith('#'))
assert d['IDE_HOME'].strip() and d['AGH_DIR'].strip()
PY

fp apply-config
track /etc/ide; install -d -m755 /etc/ide; install -m640 "$TX/ide.conf.new" /etc/ide/ide.conf
for f in "$SRC"/config/*.txt "$SRC"/config/*.json "$SRC"/config/p2/*.tsv; do
  rel=${f#"$SRC/config/"}
  if [[ ! -e $home/config/$rel ]]; then track "$home/config/$rel"; install -d -m700 "$(dirname "$home/config/$rel")"; install -m600 "$f" "$home/config/$rel"; fi
done
track "$home/config/drift-manifest.json"

fp apply-scripts
track "$home/scripts"; track "$home/VERSION"; track /usr/local/bin/ide
track "$home/scripts.pre-ide-$ts"; cp -a "$home/scripts" "$home/scripts.pre-ide-$ts"
for f in "$STG"/scripts/*; do install -m755 "$f" "$home/scripts/$(basename "$f")"; done
install -m644 "$SRC/VERSION" "$home/VERSION"; ln -sfn "$home/scripts/ide" /usr/local/bin/ide

fp apply-units
for f in "$STG"/dropins/*.conf; do [[ -f $f ]] || continue; u=$(basename "$f" .conf); track "$SYS/$u.service.d"; install -d -m755 "$SYS/$u.service.d"; install -m644 "$f" "$SYS/$u.service.d/10-ide.conf"; done
for f in "$STG"/units/*; do [[ -f $f ]] || continue; track "$SYS/$(basename "$f")"; install -m644 "$f" "$SYS/$(basename "$f")"; done

fp reload
systemctl daemon-reload
for t in retention backup report; do track "$SYS/timers.target.wants/ide-$t.timer"; systemctl enable "ide-$t.timer" >/dev/null 2>&1; done

fp verify
for f in "$STG"/dropins/*.conf; do [[ -f $f ]] || continue; u=$(basename "$f" .conf)
  systemctl show "$u.service" -p ExecStart --value | grep -q 'ide-run.sh' || { echo "$u: drop-in ExecStart not active" >&2; exit 1; }
  systemctl show "$u.service" -p SuccessExitStatus --value | grep -qw 75 || { echo "$u: SuccessExitStatus=75 not active" >&2; exit 1; }
done
for t in retention backup report; do systemctl is-enabled --quiet "ide-$t.timer" || { echo "ide-$t.timer not enabled" >&2; exit 1; }; done
dns_ok || { echo 'DNS health check failed after applying' >&2; exit 1; }
clear_prior_failures
IDE_CONF=/etc/ide/ide.conf "$home/scripts/ide" doctor || { echo 'ide doctor reported problems' >&2; exit 1; }

fp commit
IDE_CONF=/etc/ide/ide.conf IDE_HOME=$home AGH_DIR=$agh python3 "$home/scripts/drift.py" --accept
for t in retention backup report; do systemctl start "ide-$t.timer"; done
done_ok=1; trap - EXIT ERR INT TERM
restart_timers "$TX"
rm -f "$M/current"
printf '{"migrated_utc":"%s","from":"phase5-layout","to":"%s","backup":"%s","doh":%s,"tls_host_detected":%s}\n' "$ts" "$(cat "$SRC/VERSION")" "$bk" "$doh" "$([[ -n $tlshost ]] && echo true || echo false)" >"$M/last-migration.json"
# keep only the three newest finished transactions
ls -1d "$M"/tx-* 2>/dev/null | sort | head -n -3 | xargs -r rm -rf
echo "migrated. AdGuard Home was not restarted. Previous scripts: $home/scripts.pre-ide-$ts ; backup: $bk ; journal: $TX"
