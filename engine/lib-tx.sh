#!/bin/bash
# lib-tx.sh - transaction journal shared by migrate.sh, upgrade.sh and restore.sh (sourced, not executed).
# Needs: $TX (transaction directory with files/, journal, tracked, timers.before) set by the caller.
# track PATH   remember PATH before its first change (existing -> copy kept; new -> removed on rollback)
# rollback_tx DIR   undo the journal of DIR in reverse order (also restores timer enable state); never aborts half-way
# restart_timers DIR   start the timers that were active before the transaction
# fp NAME   progress marker + test hooks: IDE_TEST_FAIL_AT=NAME fails, IDE_TEST_FAIL_AT=kill9:NAME sends SIGKILL (disposable hosts only)
TX=
track() { # track PATH: remember PATH's current state before the first change (existing -> copy kept, new -> rm on rollback)
  local p=$1 k; k=$TX/files/$(printf '%s' "$p" | tr '/' '%')
  grep -qxF "$p" "$TX/tracked" 2>/dev/null && return 0
  if [[ -e $p || -L $p ]]; then cp -a "$p" "$k"; printf 'E\t%s\n' "$p" >>"$TX/journal"; else printf 'N\t%s\n' "$p" >>"$TX/journal"; fi
  printf '%s\n' "$p" >>"$TX/tracked"
}
fp() { [[ ${IDE_TEST_FAIL_AT:-} == "kill9:$1" ]] && kill -9 $$; [[ ${IDE_TEST_FAIL_AT:-} == "$1" ]] && { echo "TEST: injected failure at stage '$1'" >&2; return 1; }; echo "[${TXNAME:-migrate}] stage: $1"; }
rollback_tx() { # undo the journal in reverse order; never aborts half-way
  local tx=$1 kind p k
  [[ -f $tx/journal ]] || return 0
  set +e
  while IFS=$'\t' read -r kind p; do
    k=$tx/files/$(printf '%s' "$p" | tr '/' '%')
    rm -rf -- "$p"
    [[ $kind == E ]] && { mkdir -p "$(dirname "$p")"; cp -a "$k" "$p"; }
  done < <(tac "$tx/journal")
  systemctl daemon-reload
  while read -r unit en act; do # timer enable/active state as it was before the transaction
    [[ -n $unit ]] || continue
    [[ $en == enabled ]] && systemctl enable "$unit" >/dev/null 2>&1 || systemctl disable "$unit" >/dev/null 2>&1
  done < "$tx/timers.before"
  set -e
}
snapshot_prior_failures() {
  local timer s stamp
  : > "$TX/failed-jobs"
  while read -r timer _; do
    # Only the project's timer-backed jobs, including adopted legacy units.
    [[ -f $SRC/systemd/ide-${timer#*-} ]] || continue
    s=${timer%.timer}.service
    systemctl is-failed --quiet "$s" || continue
    stamp=$(systemctl show "$s" -p ExecMainExitTimestampMonotonic --value)
    [[ $stamp =~ ^[1-9][0-9]*$ ]] || continue
    printf '%s %s\n' "$s" "$stamp" >> "$TX/failed-jobs"
  done < "$TX/timers.before"
}
clear_prior_failures() {
  local s stamp
  while read -r s stamp; do
    systemctl is-failed --quiet "$s" || continue
    [[ $(systemctl show "$s" -p ExecMainExitTimestampMonotonic --value) == "$stamp" ]] || continue
    systemctl reset-failed "$s"
    echo "[${TXNAME:-migrate}] cleared the failure state of $s (prior run; see journalctl -u $s)"
  done < "$TX/failed-jobs"
}
restart_timers() { local tx=$1 unit en act; [[ -f $tx/timers.before ]] || return 0; while read -r unit en act; do [[ $act == active ]] && systemctl start "$unit" 2>/dev/null; done < "$tx/timers.before"; return 0; }
