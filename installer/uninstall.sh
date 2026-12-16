#!/bin/bash
# uninstall.sh [--purge] [--remove-agh] [--dry-run] [-y]
# Default: stop/disable ide-* timers, remove ide units and the `ide` command; KEEP data (Master, config, backups) and AdGuard Home running.
# After a keep-data uninstall, reinstall with: install.sh --repair  (re-applies engine, units and config; keeps AdGuard Home config and Master)
#   --purge      also delete $IDE_HOME and /etc/ide      --remove-agh  also stop/remove AdGuard Home and its directory
set -euo pipefail
purge=0; rmagh=0; dry=0; yes=0
for a in "$@"; do case $a in --purge) purge=1;; --remove-agh) rmagh=1;; --dry-run) dry=1;; -y|--non-interactive) yes=1;; *) echo "unknown option $a" >&2; exit 64;; esac; done
. /etc/ide/ide.conf 2>/dev/null || { echo 'not installed' >&2; exit 1; }
run(){ if (( dry )); then echo "DRY-RUN: $*"; else "$@"; fi; }
(( dry )) || [[ $EUID == 0 ]] || { echo 'run as root' >&2; exit 77; }
(( dry || yes )) || { read -r -p "Remove Intelligent-DNS-Engine (purge=$purge, remove-agh=$rmagh)? [y/N] " a; [[ $a == y || $a == Y ]] || exit 1; }
for t in $(systemctl list-unit-files --no-legend 'ide-*.timer' | awk '{print $1}'); do run systemctl disable --now "$t"; done
for u in /etc/systemd/system/ide-*; do [[ -e $u ]] && run rm -f "$u"; done
run rm -f /usr/local/bin/ide
[[ -f ${IDE_HOME:?}/VERSION ]] && run mv -f "$IDE_HOME/VERSION" "$IDE_HOME/VERSION.uninstalled"   # data kept; reinstall needs an explicit --repair
if (( rmagh )); then run systemctl disable --now AdGuardHome.service; run rm -f /etc/systemd/system/AdGuardHome.service; run rm -rf "${AGH_DIR:?}"; fi
run systemctl daemon-reload
if (( purge )); then run rm -rf "${IDE_HOME:?}" /etc/ide; echo 'purged engine data and configuration (backups in IDE_BACKUP_DIR are kept)'; fi
echo 'uninstall complete'
