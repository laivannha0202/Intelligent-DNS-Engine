#!/bin/bash
# upgrade.sh [--dry-run] [-y] [--rollback] [--allow-downgrade]  - upgrade the engine of an existing installation from this checkout.
# One transaction (same journal as migrate.sh): preflight -> quiesce (stop timers, update.lock + health.lock) -> verified backup -> stage + validate
# -> apply (every touched path journalled first) -> verify (units, DNS, doctor) -> commit -> restore timers. Any failure or SIGINT/SIGTERM rolls everything
# back (scripts, VERSION, units, new config files, timer enable/active state). A hard kill leaves $IDE_HOME/.upgrade/current: run  upgrade.sh --rollback.
# Keeps operator config (sources, policy, custom rules, drop-ins) and /etc/ide/ide.conf; never restarts AdGuard Home and never upgrades its binary.
# A host that was adopted with migrate.sh keeps its adguard-* timers (no duplicate ide-* updater timers are created).
# Refuses to run beside a pipeline job (exit 75), a migration in progress, or a downgrade (unless --allow-downgrade).
set -euo pipefail
umask 077
SRC=$(cd "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")/.." && pwd)
dry=0; yes=0; rollback_only=0; downgrade=0
for a in "$@"; do case $a in --dry-run) dry=1;; -y|--non-interactive) yes=1;; --rollback) rollback_only=1;; --allow-downgrade) downgrade=1;; -h|--help) sed -n '2,10p' "$0"; exit 0;; *) echo "unknown option $a" >&2; exit 64;; esac; done
. /etc/ide/ide.conf 2>/dev/null || { echo '/etc/ide/ide.conf not found: not installed (use install.sh or migrate.sh)' >&2; exit 1; }
P=$IDE_HOME; agh=$AGH_DIR; SYS=/etc/systemd/system; M=$P/.upgrade
. "$SRC/engine/lib-tx.sh"
# shellcheck disable=SC2034  # read by fp() in lib-tx.sh
TXNAME=upgrade
addr=${IDE_DNS_ADDR:-127.0.0.1}; tlshost=${IDE_TLS_HOST:-}; doh=${IDE_DOH:-1}
dns_ok() { local _; for _ in 1 2 3; do if ( export IDE_HOME=$P AGH_DIR=$agh IDE_DNS_ADDR=$addr IDE_TLS_HOST=$tlshost IDE_DOH=$doh; cd "$P" && bash scripts/healthcheck.sh >/dev/null 2>&1 ); then return 0; fi; sleep 5; done; return 1; }

if (( rollback_only )); then
  [[ $EUID == 0 ]] || { echo 'run as root' >&2; exit 77; }
  [[ -f $M/current ]] || { echo 'no interrupted upgrade found'; exit 0; }
  tx=$(cat "$M/current"); echo "rolling back interrupted upgrade $tx"; rollback_tx "$tx"; restart_timers "$tx"; rm -f "$M/current"
  dns_ok && echo 'rolled back; DNS healthy' || { echo 'rolled back, but the health check still fails: investigate' >&2; exit 1; }
  exit 0
fi

new=$(cat "$SRC/VERSION"); old=$(cat "$P/VERSION" 2>/dev/null || echo unknown)
echo "installed: $old   this checkout: $new"
[[ $old != "$new" ]] || { echo 'already current'; exit 0; }
if [[ $old != unknown && $downgrade == 0 && $(printf '%s\n%s\n' "$old" "$new" | sed 's/-rc\./~rc./' | sort -V | head -1 | sed 's/~rc\./-rc./') != "$old" ]]; then
  echo "refusing to downgrade $old -> $new (use --allow-downgrade if you really mean it)" >&2; exit 64
fi
[[ ! -f $P/.migrate/current ]] || { echo "an interrupted migration exists: run migrate.sh --rollback first" >&2; exit 1; }
[[ ! -f $M/current ]] || { echo "an interrupted upgrade exists ($(cat "$M/current")): run  upgrade.sh --rollback  first" >&2; exit 1; }
migrated=0; [[ -f $P/.migrate/last-migration.json ]] && migrated=1
if (( dry )); then
  echo "DRY-RUN: would lock + quiesce timers, take a verified backup, stage and validate, replace $P/scripts, re-render units$( ((migrated)) && echo ' (adopted host: legacy adguard-* timers are kept, no duplicate ide-* updater timers)'), add new default config files, verify DNS/doctor, restore timers; any failure rolls back"
  exit 0
fi
[[ $EUID == 0 ]] || { echo 'run as root' >&2; exit 77; }
(( yes )) || { read -r -p "Upgrade $old -> $new ? [y/N] " a; [[ $a == y || $a == Y ]] || exit 1; }
ts=$(date -u +%Y%m%dT%H%M%SZ)

fp preflight
for f in "$SRC"/engine/*.py; do python3 -B -c 'import sys;compile(open(sys.argv[1],encoding="utf-8").read(),sys.argv[1],"exec")' "$f"; done
for f in "$SRC"/engine/*.sh "$SRC"/engine/ide; do bash -n "$f"; done
avail=$(df -Pm "$P" | awk 'END{print $4}'); [[ $avail -gt 1024 ]] || { echo "need >1 GiB free under $P (have ${avail} MiB)" >&2; exit 1; }
[[ ! -L $P/filters/pending ]] || { echo 'a native refresh is pending; upgrade after it confirms' >&2; exit 1; }
for s in $(systemctl list-units --state=activating,active --no-legend --type=service 'ide-*' 'adguard-*' 2>/dev/null | awk '{print $1}'); do
  [[ $s == adguard-health.service || $s == ide-health.service ]] && continue
  echo "job $s is running; try again when it has finished" >&2; exit 75
done
drift_clean=0; python3 "$P/scripts/drift.py" >/dev/null 2>&1 && drift_clean=1

install -d -m700 "$M"; TX=$M/tx-$ts; install -d -m700 "$TX/files"; : >"$TX/journal"; : >"$TX/tracked"; : >"$TX/timers.before"
for t in $(systemctl list-unit-files --no-legend 'adguard-*.timer' 'ide-*.timer' 2>/dev/null | awk '{print $1}'); do
  printf '%s %s %s\n' "$t" "$(systemctl is-enabled "$t" 2>/dev/null || echo disabled)" "$(systemctl is-active "$t" 2>/dev/null || echo inactive)" >>"$TX/timers.before"
done
echo "$TX" >"$M/current"
done_ok=0
on_exit() {
  local rc=$?
  trap - EXIT ERR INT TERM
  if (( ! done_ok )); then
    echo "[upgrade] FAILED (exit $rc): rolling back all changes" >&2
    rollback_tx "$TX"; restart_timers "$TX"; rm -f "$M/current"
    if dns_ok; then echo "[upgrade] rolled back to $old; DNS healthy. Journal: $TX" >&2; else echo "[upgrade] rolled back, but the health check still fails: investigate (journal $TX)" >&2; fi
    exit "$([[ $rc == 0 ]] && echo 1 || echo "$rc")"
  fi
}
trap on_exit EXIT; trap 'exit 130' INT; trap 'exit 143' TERM

fp quiesce
snapshot_prior_failures
for t in $(awk '$3=="active"{print $1}' "$TX/timers.before"); do systemctl stop "$t"; done
exec 9>>"$P/update.lock"; flock -w "${IDE_LOCK_WAIT:-600}" 9 || { echo 'update.lock busy' >&2; exit 75; }
exec 7>>"$P/health.lock"; flock -w 60 7 || { echo 'health.lock busy' >&2; exit 75; }
[[ ! -L $P/filters/pending ]] || { echo 'a native refresh became pending' >&2; exit 1; }
export IDE_LOCK_HELD=1

fp backup
bk=$("$SRC/engine/ide-backup.sh"); echo "backup: $bk"; "$SRC/engine/verify-backup.sh" "$bk" >/dev/null

fp stage
STG=$TX/stage; install -d -m700 "$STG/scripts" "$STG/units"
for f in "$SRC"/engine/*; do [[ -f $f ]] && install -m755 "$f" "$STG/scripts/$(basename "$f")"; done
( cd "$SRC/engine" && for f in *; do [[ -f $f ]] && cmp -s "$f" "$STG/scripts/$f"; done )
skip=(--skip AdGuardHome.service.in)
if (( migrated )); then skip+=(--skip ide-health.service.in --skip ide-health.timer --skip ide-master-update.service.in --skip ide-master-update.timer --skip ide-discover.service.in --skip ide-discover.timer --skip ide-quality.service.in --skip ide-quality.timer --skip ide-qlog-intel.service.in --skip ide-qlog-intel.timer --skip ide-source-watch.service.in --skip ide-source-watch.timer --skip ide-relay-health.service.in --skip ide-relay-health.timer); fi
python3 "$SRC/installer/render_units.py" --src "$SRC/systemd" --out "$STG/units" --conf /etc/ide/ide.conf --ide-home "$P" --agh-dir "$agh" "${skip[@]}" >/dev/null
for f in "$STG"/units/*.service; do [[ -f $f ]] || continue; grep -q '^ExecStart=' "$f" || { echo "staged unit $f has no ExecStart" >&2; exit 1; }; done

fp apply
track "$P/scripts"; track "$P/VERSION"
for f in "$SRC"/config/*.txt "$SRC"/config/*.json "$SRC"/config/p2/*.tsv; do   # new defaults only; operator files are never overwritten
  rel=${f#"$SRC/config/"}
  if [[ ! -e $P/config/$rel ]]; then track "$P/config/$rel"; install -d -m700 "$(dirname "$P/config/$rel")"; install -m600 "$f" "$P/config/$rel"; fi
done
for f in "$STG"/scripts/*; do install -m755 "$f" "$P/scripts/$(basename "$f")"; done
install -m644 "$SRC/VERSION" "$P/VERSION"
newtimers=()
for f in "$STG"/units/*; do [[ -f $f ]] || continue; b=$(basename "$f")
  [[ $b == *.timer && ! -e $SYS/$b ]] && newtimers+=("$b")
  track "$SYS/$b"; install -m644 "$f" "$SYS/$b"
done
fp reload
systemctl daemon-reload
for b in "${newtimers[@]}"; do track "$SYS/timers.target.wants/$b"; systemctl enable "$b" >/dev/null 2>&1; done

fp verify
[[ $(cat "$P/VERSION") == "$new" ]] || { echo 'VERSION mismatch after apply' >&2; exit 1; }
for f in "$STG"/units/*.service; do [[ -f $f ]] || continue; systemctl cat "$(basename "$f")" >/dev/null || { echo "systemd rejects $(basename "$f")" >&2; exit 1; }; done
dns_ok || { echo 'DNS health check failed after applying' >&2; exit 1; }
clear_prior_failures
"$P/scripts/ide" doctor || { echo 'ide doctor reported problems' >&2; exit 1; }

fp commit
(( drift_clean )) && python3 "$P/scripts/drift.py" --accept >/dev/null || echo 'note: drift existed before the upgrade, so the approved baseline was not refreshed (review with: ide drift)'
for b in "${newtimers[@]}"; do systemctl start "$b"; done
done_ok=1; trap - EXIT ERR INT TERM
restart_timers "$TX"; rm -f "$M/current"
ls -1d "$M"/tx-* 2>/dev/null | sort | head -n -3 | xargs -r rm -rf
echo "upgraded $old -> $new (AdGuard Home was not restarted). backup: $bk ; journal: $TX"
