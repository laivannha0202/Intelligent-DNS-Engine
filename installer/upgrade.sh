#!/bin/bash
# upgrade.sh [--dry-run] [-y]  - upgrade the engine files of an existing installation from this checkout.
# Keeps config/state, backs up first, never restarts AdGuard Home, and restores the previous scripts if verification fails.
set -euo pipefail
SRC=$(cd "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")/.." && pwd)
dry=0; yes=0; for a in "$@"; do case $a in --dry-run) dry=1;; -y|--non-interactive) yes=1;; *) echo "unknown option $a" >&2; exit 64;; esac; done
. /etc/ide/ide.conf 2>/dev/null || { echo '/etc/ide/ide.conf not found: not installed (use install.sh or migrate.sh)' >&2; exit 1; }
P=$IDE_HOME; new=$(cat "$SRC/VERSION"); old=$(cat "$P/VERSION" 2>/dev/null || echo unknown)
echo "installed: $old   this checkout: $new"
[[ $old != "$new" ]] || { echo 'already current'; exit 0; }
(( dry )) && { echo "DRY-RUN: would back up, copy engine/* to $P/scripts, re-render units, daemon-reload, run ide doctor"; exit 0; }
[[ $EUID == 0 ]] || { echo 'run as root' >&2; exit 77; }
(( yes )) || { read -r -p "Upgrade $old -> $new ? [y/N] " a; [[ $a == y || $a == Y ]] || exit 1; }
for f in "$SRC"/engine/*.py; do python3 -m py_compile "$f"; done; for f in "$SRC"/engine/*.sh "$SRC"/engine/ide; do bash -n "$f"; done
bk=$("$SRC/engine/ide-backup.sh"); echo "backup: $bk"
prev=$P/scripts.pre-upgrade; uprev=$P/units.pre-upgrade; rm -rf "$prev" "$uprev"; cp -a "$P/scripts" "$prev"; mkdir "$uprev"
cp -a /etc/systemd/system/ide-* "$uprev"/ 2>/dev/null || true; cp -p "$P/VERSION" "$uprev/VERSION.old"
restore(){
  echo 'verification failed: restoring previous scripts, units and version'
  rm -rf "$P/scripts"; mv "$prev" "$P/scripts"
  rm -f /etc/systemd/system/ide-*; cp -a "$uprev"/ide-* /etc/systemd/system/ 2>/dev/null || true
  cp -p "$uprev/VERSION.old" "$P/VERSION"; rm -rf "$uprev"; systemctl daemon-reload; exit 1
}
trap restore ERR
for f in "$SRC"/engine/*; do [[ -f $f ]] && install -m755 "$f" "$P/scripts/$(basename "$f")"; done
install -m644 "$SRC/VERSION" "$P/VERSION"
python3 "$SRC/installer/render_units.py" --src "$SRC/systemd" --out /etc/systemd/system --conf /etc/ide/ide.conf --ide-home "$P" --agh-dir "$AGH_DIR" --skip AdGuardHome.service.in >/dev/null
systemctl daemon-reload
"$P/scripts/ide" doctor || restore
rm -rf "$prev" "$uprev"; echo "upgraded to $new (AdGuard Home was not restarted)"
