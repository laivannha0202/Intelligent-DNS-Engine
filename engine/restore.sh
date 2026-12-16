#!/bin/bash
# restore.sh BACKUP_DIR [--root DIR] [--only engine|adguard|systemd|master|secrets] [--apply]
# Default is a dry run: verifies the backup and lists what would be written.
#   --root DIR : extract under DIR instead of / (isolated restore test; never needs root services)
#   --apply    : write the files. When --root is / (default) and adguard/systemd are included, AdGuardHome is NOT restarted here;
#                run `systemctl restart AdGuardHome` yourself during a maintenance window (restoring the YAML does not take effect before that).
set -euo pipefail
umask 077
here=$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")
b=${1:?usage: restore.sh BACKUP_DIR [--root DIR] [--only X] [--apply]}; shift
root=/; only=; apply=0
while [[ $# -gt 0 ]]; do
  case $1 in --root) root=${2:?}; shift;; --only) only=${2:?}; shift;; --apply) apply=1;; *) echo "unknown option $1" >&2; exit 64;; esac; shift
done
"$here/verify-backup.sh" "$b" >/dev/null
case $only in ''|engine|adguard|systemd|master|secrets) ;; *) echo 'bad --only' >&2; exit 64;; esac
declare -A map=([engine]=engine [adguard]=adguard [systemd]=systemd [master]=master-lkg [secrets]=secrets-state)
sel=(); for k in engine adguard systemd master secrets; do [[ -z $only || $only == "$k" ]] && [[ -f $b/${map[$k]}.tar.gz ]] && sel+=("${map[$k]}"); done
(( ${#sel[@]} )) || { echo 'nothing to restore'; exit 0; }
if (( ! apply )); then
  echo "DRY RUN: would extract into $root:"; for a in "${sel[@]}"; do echo " == $a"; tar -tzf "$b/$a.tar.gz" | head -20; done; exit 0
fi
if [[ $root == / ]]; then
  [[ $EUID == 0 ]] || { echo 'root required for restore into /' >&2; exit 77; }
  if [[ -f /opt/intelligent-dns-engine/update.lock || -n ${IDE_HOME:-} ]]; then :; fi
fi
install -d -m700 "$root"
for a in "${sel[@]}"; do tar -C "$root" -xpzf "$b/$a.tar.gz"; echo "restored $a"; done
[[ $root == / ]] && command -v systemctl >/dev/null && systemctl daemon-reload || true
echo 'done. Restart AdGuardHome only in a maintenance window if adguard/secrets were restored.'
