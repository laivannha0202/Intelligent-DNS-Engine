#!/bin/bash
# restore.sh BACKUP_DIR [--root DIR] [--only engine|adguard|systemd|revisions|secrets] [--apply] [--yes] | restore.sh --rollback
# Default is a dry run: verifies the backup completely and lists what would be written.
#   --root DIR : extract (validated) under DIR instead of / - isolated restore test; needs no services, no locks.
#   --apply    : write the files. Into / this is ONE TRANSACTION: shared update.lock + health.lock, complete verification, extraction into a staging
#                directory, validation of the staged state (YAML, scripts, Master hash vs manifest, serving link has its revision), a pre-restore backup,
#                every destination journalled before it is touched, timers re-enabled from the manifest. Any failure (or SIGINT/SIGTERM) rolls back every
#                file. Explicit confirmation is required: --yes, or type 'restore' when asked on a terminal.
#   --rollback : undo an interrupted restore (hard kill) from its journal.
# AdGuard Home is NOT restarted: restart it yourself in a maintenance window so that a restored AdGuardHome.yaml / certificates take effect.
# Test hook (disposable hosts only): IDE_TEST_FAIL_AT=<stage> | kill9:<stage>.
set -euo pipefail
umask 077
here=$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")

bs=$here/backup_safety.py
root=/; only=; apply=0; yes=0; rollback_only=0; b=
while [[ $# -gt 0 ]]; do
  case $1 in --root) root=${2:?}; shift;; --only) only=${2:?}; shift;; --apply) apply=1;; --yes) yes=1;; --rollback) rollback_only=1;; -h|--help) sed -n '2,14p' "$0"; exit 0;;
    -*) echo "unknown option $1" >&2; exit 64;; *) [[ -z $b ]] || { echo 'one backup directory only' >&2; exit 64; }; b=$1;; esac; shift
done
. "$here/ide-env.sh"
. "$here/lib-tx.sh"
# shellcheck disable=SC2034  # read by fp() in lib-tx.sh
TXNAME=restore
M=$IDE_HOME/.restore
dns_ok() { local _; for _ in 1 2 3; do if ( cd "$IDE_HOME" && bash scripts/healthcheck.sh >/dev/null 2>&1 ); then return 0; fi; sleep 5; done; return 1; }

if (( rollback_only )); then
  [[ $EUID == 0 ]] || { echo 'run as root' >&2; exit 77; }
  [[ -f $M/current ]] || { echo 'no interrupted restore found'; exit 0; }
  tx=$(cat "$M/current"); echo "rolling back interrupted restore $tx"; rollback_tx "$tx"; rm -f "$M/current"; echo 'rolled back'; exit 0
fi
[[ -n $b ]] || { echo 'usage: restore.sh BACKUP_DIR [--root DIR] [--only X] [--apply] [--yes] | --rollback' >&2; exit 64; }
case $only in ''|engine|adguard|systemd|revisions|secrets) ;; *) echo 'bad --only' >&2; exit 64;; esac
"$here/verify-backup.sh" "$b" >/dev/null || { echo 'backup verification failed: nothing was changed' >&2; exit 65; }
declare -A map=([engine]=engine [adguard]=adguard [systemd]=systemd [revisions]=revisions [secrets]=secrets-state)
sel=(); for k in engine adguard systemd revisions secrets; do
  [[ -z $only || $only == "$k" ]] || continue
  if [[ -f $b/${map[$k]}.tar.gz ]]; then sel+=("${map[$k]}"); elif [[ $k == revisions && -f $b/master-lkg.tar.gz && ( -z $only || $only == revisions ) ]]; then sel+=(master-lkg); fi
done
(( ${#sel[@]} )) || { echo 'nothing to restore'; exit 0; }
if (( ! apply )); then
  echo "DRY RUN (backup verified): would extract into $root:"; for a in "${sel[@]}"; do echo " == $a"; { tar -tzf "$b/$a.tar.gz" || true; } | head -12; done; exit 0
fi

if [[ $root != / ]]; then   # isolated restore: validated extraction only
  install -d -m700 "$root"
  for a in "${sel[@]}"; do python3 "$bs" extract "$b/$a.tar.gz" "$root"; echo "restored $a into $root"; done; exit 0
fi

[[ $EUID == 0 ]] || { echo 'root required for restore into /' >&2; exit 77; }
for x in .migrate .upgrade .restore; do [[ -f $IDE_HOME/$x/current ]] && { echo "an interrupted ${x#.} exists: run its --rollback first" >&2; exit 1; }; done
[[ -d $IDE_HOME ]] || { echo "$IDE_HOME does not exist: for disaster recovery on a new host run install.sh --skip-bootstrap first, then restore" >&2; exit 1; }
if (( ! yes )); then
  [[ -t 0 ]] || { echo 'refusing: restoring into / needs --yes (or an interactive terminal)' >&2; exit 64; }
  read -r -p "This overwrites live files under / from $b. Type 'restore' to continue: " a; [[ $a == restore ]] || { echo aborted; exit 1; }
fi
ts=$(date -u +%Y%m%dT%H%M%SZ)
dns_before=0; systemctl is-active --quiet AdGuardHome && dns_ok && dns_before=1   # judge the restore only if the resolver was healthy before it
cd "$IDE_HOME"; exec 9>>update.lock; flock -w "${IDE_LOCK_WAIT:-600}" 9 || { echo 'update.lock busy' >&2; exit 75; }
exec 7>>health.lock; flock -w 60 7 || { echo 'health.lock busy' >&2; exit 75; }
export IDE_LOCK_HELD=1
install -d -m700 "$M"; TX=$M/tx-$ts; install -d -m700 "$TX/files"; : >"$TX/journal"; : >"$TX/tracked"; : >"$TX/timers.before"
echo "$TX" >"$M/current"
done_ok=0
on_exit() {
  local rc=$?; trap - EXIT ERR INT TERM
  if (( ! done_ok )); then
    echo "[restore] FAILED (exit $rc): rolling back every file" >&2
    rollback_tx "$TX"; rm -f "$M/current"; rm -rf "$M/stage-$ts"
    echo "[restore] rolled back. Journal: $TX" >&2
    exit "$([[ $rc == 0 ]] && echo 1 || echo "$rc")"
  fi
}
trap on_exit EXIT; trap 'exit 130' INT; trap 'exit 143' TERM

fp stage
STG=$M/stage-$ts; install -d -m700 "$STG"
for a in "${sel[@]}"; do python3 "$bs" extract "$b/$a.tar.gz" "$STG"; done
fp validate
y=$(find "$STG" -name AdGuardHome.yaml | sed -n 1p)
[[ -z $y ]] || python3 -c 'import sys,yaml;d=yaml.safe_load(open(sys.argv[1]));assert d["dns"]["port"]>0' "$y"
while IFS= read -r -d '' f; do python3 -B -c 'import sys;compile(open(sys.argv[1],encoding="utf-8").read(),sys.argv[1],"exec")' "$f"; done < <(find "$STG" -path '*/scripts/*.py' -type f -print0)
while IFS= read -r -d '' f; do bash -n "$f"; done < <(find "$STG" -path '*/scripts/*.sh' -type f -print0)
read -r want rev < <(python3 -c 'import json,sys;m=json.load(open(sys.argv[1]));print(m.get("master_sha256") or "-",m.get("serving_rev") or "-")' "$b/MANIFEST.json")
if [[ $want != - ]] && m=$(find "$STG" -name master.txt -path "*/$rev/*" | sed -n 1p) && [[ -n $m ]]; then
  [[ $(sha256sum "$m" | cut -d' ' -f1) == "$want" ]] || { echo 'staged Master hash differs from the manifest' >&2; exit 1; }
fi
while IFS= read -r l; do   # a restored serving/previous link needs its revision, either restored now or already present
  t=$(readlink "$l"); d=$(dirname "$l"); rel=${d#"$STG"}
  [[ -e $STG$rel/$t || -e $rel/$t ]] || { echo "restored link ${l#"$STG"} points to $t which is neither in the backup nor on disk: incomplete recovery set" >&2; exit 1; }
done < <(find "$STG" -maxdepth 8 -path '*/filters/*' -type l \( -name serving -o -name previous -o -name current \))

fp prebackup
pre=$("$here/ide-backup.sh" --dir "${IDE_BACKUP_DIR:-/var/backups/ide}/pre-restore" --keep 4) || { echo 'pre-restore backup failed' >&2; exit 1; }
"$here/verify-backup.sh" "$pre" >/dev/null; echo "pre-restore backup: $pre"
for t in $(systemctl list-unit-files --no-legend 'adguard-*.timer' 'ide-*.timer' 2>/dev/null | awk '{print $1}'); do
  printf '%s %s %s\n' "$t" "$(systemctl is-enabled "$t" 2>/dev/null || echo disabled)" "$(systemctl is-active "$t" 2>/dev/null || echo inactive)" >>"$TX/timers.before"
done

fp apply
n=0
while IFS= read -r f; do
  dest=${f#"$STG"}; track "$dest"
  install -d -m755 "$(dirname "$dest")"
  cp -a --remove-destination "$f" "$dest"; n=$((n+1))
done < <(find "$STG" \( -type f -o -type l \) | sort)
echo "restored $n files"
fp reload
systemctl daemon-reload
python3 - "$b/MANIFEST.json" "${sel[*]}" <<'PY'
import json,subprocess,sys,os
m=json.load(open(sys.argv[1])); sel=sys.argv[2].split()
if 'systemd' in sel:
    for t in m.get('timers',[]):
        if os.path.exists('/etc/systemd/system/'+t['unit']):
            if t['enabled']=='enabled': subprocess.run(['systemctl','enable',t['unit']],capture_output=True)
            if t['active']=='active': subprocess.run(['systemctl','start',t['unit']],capture_output=True)
if ('engine' in sel) and m.get('cli_link') and not os.path.lexists('/usr/local/bin/ide'):
    os.symlink(m['cli_link'],'/usr/local/bin/ide')
PY
fp verify
if [[ $want != - ]]; then
  cur=$(readlink -f "$IDE_HOME/filters/serving" 2>/dev/null || true)
  [[ -z $cur || ! -f $cur/master.txt || $(sha256sum "$cur/master.txt" | cut -d' ' -f1) == "$want" || $only == adguard ]] || { echo 'restored serving Master does not match the manifest' >&2; exit 1; }
fi
if (( dns_before )); then dns_ok || { echo 'DNS was healthy before the restore and is not now: rolling back' >&2; exit 1; }; else echo 'note: the resolver was not healthy before the restore (fresh host?): restart AdGuardHome after the restore and run: ide doctor'; fi
fp commit
done_ok=1; trap - EXIT ERR INT TERM
rm -f "$M/current"; rm -rf "$STG"; ls -1d "$M"/tx-* 2>/dev/null | sort | head -n -3 | xargs -r rm -rf
echo "restore complete (journal $TX). AdGuardHome was NOT restarted: restart it in a maintenance window if adguard/secrets were restored."
