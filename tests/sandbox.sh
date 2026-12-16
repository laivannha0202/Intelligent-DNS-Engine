#!/bin/bash
# Behavioural tests of the scheduler, backup/restore, retention and drift tools in a throw-away sandbox (needs Linux, bash, python3+PyYAML, flock, tar).
# Touches nothing outside a mktemp directory. Usage: bash tests/sandbox.sh
set -uo pipefail
here=$(cd "$(dirname "$0")/.." && pwd)
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
H=$T/home; A=$T/agh; fail=0
ok(){ echo "ok   - $1"; }; bad(){ echo "FAIL - $1"; fail=1; }
check(){ local name=$1; shift; if "$@" >/dev/null 2>&1; then ok "$name"; else bad "$name"; fi; }
mkdir -p "$H"/{config,filters,logs,staging,reports,scripts} "$A"/{userfilters,data/filters}
cp "$here"/engine/*.py "$here"/engine/*.sh "$here"/engine/ide "$H/scripts/"; chmod +x "$H"/scripts/*
echo 9.9.9-test > "$H/VERSION"; cp "$here/config/sources.json" "$here/config/policy.json" "$H/config/"
mkdir -p "$H/filters/rev.AAAAAAAA"; printf '||a.example^\n||b.example^\n' > "$H/filters/rev.AAAAAAAA/master.txt"
( cd "$H/filters/rev.AAAAAAAA" && echo '{}' > stats.json && echo '{}' > sources.json && sha256sum master.txt stats.json sources.json > SHA256SUMS )
ln -s rev.AAAAAAAA "$H/filters/serving"; ln -s rev.AAAAAAAA "$H/filters/previous"
python3 "$here/installer/render_config.py" --out "$A/AdGuardHome.yaml" --agh-dir "$A" --password-hash 'x' || bad render_config
export IDE_HOME=$H AGH_DIR=$A IDE_CONF=/nonexistent IDE_BACKUP_DIR=$T/bk IDE_DNS_ADDR=127.0.0.1
S=$H/scripts

python3 "$S/governor.py" --quiet; rc=$?; [[ $rc == 0 || $rc == 75 ]] && ok "governor runs (exit $rc)" || bad "governor exit $rc"
IDE_MIN_MEM_KB=999999999 python3 "$S/governor.py" --quiet >/dev/null 2>&1; [[ $? == 75 ]] && ok "governor defers when memory floor is impossible" || bad "governor defer"
IDE_MIN_MEM_KB=999999999 "$S/ide-run.sh" --heavy -- echo SHOULD-NOT-RUN >"$T/o" 2>/dev/null; [[ $? == 75 && ! -s $T/o ]] && ok "ide-run defers without running the task" || bad "ide-run defer"
IDE_MIN_MEM_KB=1 IDE_MAX_PSI=100 IDE_MAX_LOAD_PER_CPU=1000 IDE_MIN_DISK_MB=1 IDE_MAX_STEAL=100 IDE_MAX_SWAPIN=100000000 "$S/ide-run.sh" --heavy -- bash -c 'echo held=$IDE_LOCK_HELD' >"$T/o" 2>&1; grep -q 'held=1' "$T/o" && ok "ide-run runs the task holding the lock" || bad "ide-run run"
export IDE_MIN_MEM_KB=1 IDE_MAX_PSI=100 IDE_MAX_LOAD_PER_CPU=1000 IDE_MIN_DISK_MB=1 IDE_MAX_STEAL=100 IDE_MAX_SWAPIN=100000000
( "$S/ide-run.sh" --heavy -- sleep 3 & ) ; sleep 1
"$S/ide-run.sh" --heavy -- echo second >"$T/o" 2>/dev/null; [[ $? == 75 && ! -s $T/o ]] && ok "second heavy task is deferred while the lock is held" || bad "lock exclusivity"
sleep 3
"$S/ide-run.sh" --light -- echo light >"$T/o"; grep -q light "$T/o" && ok "light tasks do not take the heavy lock" || bad "light task"

b=$("$S/ide-backup.sh" --keep 2) && [[ -f $b/SHA256SUMS && -f $b/MANIFEST.json && -f $b/master-lkg.tar.gz ]] && ok "backup created" || bad "backup"
[[ $(stat -c %a "$b") == 700 ]] && ok "backup dir mode 0700" || bad "backup mode"
check "verify-backup accepts a good backup" "$S/verify-backup.sh" "$b"
"$S/restore.sh" "$b" >"$T/o" 2>&1; grep -q 'DRY RUN' "$T/o" && ok "restore is a dry run by default" || bad "restore default"
"$S/restore.sh" "$b" --root "$T/restored" --apply >/dev/null 2>&1 && [[ -n $(find "$T/restored" -name master.txt) ]] && ok "isolated restore writes only under --root" || bad "restore --root"
cp -a "$b" "$T/tampered"; echo x >> "$T/tampered/engine.tar.gz"; "$S/verify-backup.sh" "$T/tampered" >/dev/null 2>&1; [[ $? != 0 ]] && ok "tampered backup is rejected" || bad "tamper detection"
mkdir "$T/evil"; ( cd "$T/evil" && mkdir -p x && echo a > x/f && tar -czf adguard.tar.gz --transform 's,^x/,../../escape/,' x/f && echo '{"master_sha256":""}' > MANIFEST.json && sha256sum adguard.tar.gz MANIFEST.json > SHA256SUMS )
"$S/verify-backup.sh" "$T/evil" >/dev/null 2>&1; [[ $? != 0 ]] && ok "archive with path traversal is refused" || bad "traversal check"
for i in 1 2 3; do sleep 1; "$S/ide-backup.sh" --keep 2 >/dev/null; done; [[ $(find "$IDE_BACKUP_DIR" -maxdepth 1 -name 'ide-2*' | wc -l) == 2 ]] && ok "backup retention keeps newest N" || bad "backup retention"
"$S/ide-backup.sh" --keep 1 >/dev/null 2>&1; [[ $? != 0 ]] && ok "backup refuses keep < 2" || bad "keep guard"

for i in 1 2 3; do mkdir -p "$H/staging/old$i"; head -c 100000 /dev/zero > "$H/staging/old$i/f"; touch -d '10 days ago' "$H/staging/old$i"; done; mkdir "$H/staging/new"
for i in 1 2 3 4 5 6 7 8; do mkdir -p "$H/filters/rev.RRRRRR0$i"; done; mkdir -p "$H/filters/tmpOrphan"; touch -d '3 days ago' "$H/filters/tmpOrphan"
python3 "$S/retention.py" >"$T/o"; [[ -d $H/staging/old1 ]] && ok "retention is a dry run by default" || bad "retention dry-run"
python3 "$S/retention.py" --apply >/dev/null
[[ ! -d $H/staging/old1 && -d $H/staging/new && ! -d $H/filters/tmpOrphan ]] && ok "retention removes old staging and orphan workdirs, keeps fresh" || bad "retention apply"
[[ -f $H/filters/rev.AAAAAAAA/master.txt && -L $H/filters/serving ]] && ok "retention never removes serving/previous targets" || bad "retention protected"
[[ $(ls -d "$H"/filters/rev.* | wc -l) -le 6 ]] && ok "retention caps filter revisions" || bad "revision cap"

python3 "$S/drift.py" >/dev/null 2>&1; [[ $? == 3 ]] && ok "drift: no manifest is reported" || bad "drift none"
python3 "$S/drift.py" --accept >/dev/null; python3 "$S/drift.py" >/dev/null && ok "drift: accepted state is clean" || bad "drift clean"
echo '{"x":1}' > "$H/config/policy.json"; python3 "$S/drift.py" >"$T/o"; [[ $? == 3 ]] && grep -q 'CHANGED.*policy.json' "$T/o" && ok "drift: change detected, not reverted" || bad "drift change"

printf 'IDE_NEXTDNS_ID=\n' > "$T/c.conf"; relay_out=$(IDE_CONF=$T/c.conf python3 "$S/relay-health.py" 2>&1); [[ $relay_out == *'not configured'* ]] && ok "relay module is a no-op when unconfigured" || bad "relay noop"
[[ $fail == 0 ]] && echo 'ALL SANDBOX TESTS PASSED' || { echo 'SANDBOX TESTS FAILED'; exit 1; }
