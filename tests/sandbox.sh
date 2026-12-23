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

b=$("$S/ide-backup.sh" --keep 2) && [[ -f $b/SHA256SUMS && -f $b/MANIFEST.json && -f $b/revisions.tar.gz ]] && ok "backup created" || bad "backup"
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

# ---- health classification and bounded recovery (stubbed systemctl; the classifier output is injected)
stub=$T/stub; mkdir -p "$stub"; printf '#!/bin/bash\necho "$@" >> "%s/systemctl.log"\n[[ $1 == restart && -f "%s/after-restart" ]] && cp "%s/after-restart" "%s/class"\nexit 0\n' "$T" "$T" "$T" "$T" >"$stub/systemctl"; chmod +x "$stub/systemctl"
printf '#!/bin/bash\ncat "%s/class"\n[[ $(cat "%s/class") == class=ok ]]\n' "$T" "$T" >"$T/cls.sh"; chmod +x "$T/cls.sh"
export IDE_HEALTHCLASS=$T/cls.sh IDE_HEALTH_COOLDOWN=0
tick(){ PATH=$stub:$PATH "$S/health-tick.sh" >/dev/null 2>&1; }
restarts(){ grep -c '^restart AdGuardHome' "$T/systemctl.log" 2>/dev/null || true; }
rm -f "$H/logs/health"*; : >"$T/systemctl.log"
for c in upstream external-network tls transport filter; do echo "class=$c detail=x" >"$T/class"; for i in 1 2 3 4 5 6; do tick; done; done
[[ $(restarts) == 0 ]] && ok "upstream/network/tls/transport/filter failures never restart AdGuard Home (30 failing ticks)" || bad "restart on a non-restartable class"
grep -q '"action":"no-restart"' "$H/logs/health-events.jsonl" && ok "non-restartable failures are logged as structured events" || bad "health events"
echo 'class=dns-core' >"$T/class"; echo 'class=ok' >"$T/after-restart"; tick; tick; [[ $(restarts) == 0 ]] && ok "dns-core: no restart before 3 consecutive failures" || bad "early restart"
tick; [[ $(restarts) == 1 ]] && grep -q '"action":"recovered"' "$H/logs/health-events.jsonl" && ok "dns-core: restart on the 3rd consecutive failure, recovery verified and logged" || bad "restart/recovery (restarts=$(restarts))"
rm -f "$T/after-restart"; echo 'class=dns-core' >"$T/class"; for i in $(seq 1 14); do tick; done
[[ $(restarts) == 3 ]] && grep -q 'circuit-open' "$H/logs/health-events.jsonl" && ok "circuit breaker: at most 3 restarts per hour, then it opens (no restart loop)" || bad "circuit breaker (restarts=$(restarts))"
echo 'class=process' >"$T/class"; rm -f "$H/logs/health.restarts" "$H/logs/health.fail"; for i in 1 2 3; do tick; done; [[ $(restarts) == 4 ]] && ok "service not active is restart-eligible" || bad "process class"
unset IDE_HEALTHCLASS IDE_HEALTH_COOLDOWN
# ---- scheduler records deferrals as deferred (never as success) and rechecks the governor after the lock wait
IDE_MIN_MEM_KB=999999999 "$S/ide-run.sh" --heavy -- echo x >/dev/null 2>&1; read -r _ rc st <"$H/logs/task.echo.status"; [[ $rc == 75 && $st == deferred && $(cat "$H/logs/task.echo.defer") == 1 ]] && ok "deferral is recorded as deferred with a streak counter" || bad "deferral record"
"$S/ide-run.sh" --heavy -- true >/dev/null 2>&1; read -r _ rc st <"$H/logs/task.true.status"; [[ $st == ok ]] && ok "success is recorded as ok" || bad "ok record"
( "$S/ide-run.sh" --heavy -- sleep 4 & ) ; sleep 1
IDE_MIN_MEM_KB=1 "$S/ide-run.sh" --heavy --lock-wait 1 -- echo waited >/dev/null 2>&1; [[ $? == 75 ]] && ok "lock wait that times out defers (exit 75)" || bad "lock wait timeout"
sleep 4

python3 "$S/drift.py" >/dev/null 2>&1; [[ $? == 3 ]] && ok "drift: no manifest is reported" || bad "drift none"
python3 "$S/drift.py" --accept >/dev/null; python3 "$S/drift.py" >/dev/null && ok "drift: accepted state is clean" || bad "drift clean"
mkdir "$H/filters/rev.BBBBBBBB"
printf '||c.example^\\n' > "$H/filters/rev.BBBBBBBB/master.txt"
ln -sfn rev.BBBBBBBB "$H/filters/serving"
echo wrong > "$H/filters/serving/PASS"
python3 "$S/drift.py" --confirmed-master >/dev/null; [[ $? == 3 ]] && ok 'drift: refuses wrong Master digest' || bad 'drift digest'
sha256sum "$H/filters/serving/master.txt" | cut -d' ' -f1 > "$H/filters/serving/PASS"
python3 "$S/drift.py" --confirmed-master && python3 "$S/drift.py" >/dev/null && ok 'drift: confirmed Master advances alone' || bad 'drift promotion'
ln -sfn rev.BBBBBBBB "$H/filters/previous"
echo '{"x":1}' > "$H/config/policy.json"; python3 "$S/drift.py" >"$T/o"; [[ $? == 3 ]] && grep -q 'CHANGED.*policy.json' "$T/o" && ok "drift: change detected, not reverted" || bad "drift change"

python3 "$S/drift.py" --confirmed-master >/dev/null; [[ $? == 3 ]] && ok 'drift: never approves changed policy' || bad 'drift policy'
printf 'IDE_NEXTDNS_ID=\n' > "$T/c.conf"; relay_out=$(IDE_CONF=$T/c.conf python3 "$S/relay-health.py" 2>&1); [[ $relay_out == *'not configured'* ]] && ok "relay module is a no-op when unconfigured" || bad "relay noop"
[[ $fail == 0 ]] && echo 'ALL SANDBOX TESTS PASSED' || { echo 'SANDBOX TESTS FAILED'; exit 1; }
