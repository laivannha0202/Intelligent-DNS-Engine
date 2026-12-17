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
clear_prior_failures() { # A unit whose last run FAILED before this transaction (the code being replaced, or a low-memory update guard) must not veto the verification of the new code that has just
  # replaced it: timers are quiesced, so nothing has run since. The failure is reported here and stays in `journalctl -u UNIT`.
  local s r
  for s in $(systemctl list-unit-files --no-legend 'ide-*.service' 'adguard-*.service' 2>/dev/null | awk '{print $1}'); do
    r=$(systemctl show "$s" -p Result --value 2>/dev/null); [[ -z $r || $r == success ]] && continue
    echo "[${TXNAME:-migrate}] cleared the failure state of $s (last result: $r, before this transaction; see: journalctl -u $s)"
    systemctl reset-failed "$s" 2>/dev/null || true
  done
}
restart_timers() { local tx=$1 unit en act; [[ -f $tx/timers.before ]] || return 0; while read -r unit en act; do [[ $act == active ]] && systemctl start "$unit" 2>/dev/null; done < "$tx/timers.before"; return 0; }
