#!/bin/bash
# Transactional-migration test with failure injection. Needs a DISPOSABLE host (/etc/ide-disposable) where install.sh already ran
# (run from tools/integration-test.sh, or by hand after `bash installer/install.sh -y --profile lite`).
# It builds a Phase-5-style copy of the installation (/opt/adguard-optimization, legacy script set from tag v0.5.0, adguard-* units, no /etc/ide),
# runs migrate.sh with an injected failure at every stage (state must be byte-identical afterwards), a hard kill (SIGKILL) followed by --rollback,
# a DoH/TLS detection check, and finally one successful migration. It restores the original ide layout at the end.
set -uo pipefail
cd "$(dirname "$(readlink -f "$0")")/.." || exit 1
P=/opt/intelligent-dns-engine; A=/opt/AdGuardHome; L5=/opt/adguard-optimization; S=/etc/systemd/system; SAVE=/root/mig-save
[[ $EUID == 0 && -f /etc/ide-disposable && -d /run/systemd/system ]] || { echo 'needs root, /etc/ide-disposable and systemd' >&2; exit 78; }
[[ -d $P/filters/serving && -f /etc/ide/ide.conf ]] || { echo 'install.sh must have run first' >&2; exit 78; }
pass=0; fail=0
ok(){ echo "ok   - $1"; pass=$((pass+1)); }
bad(){ echo "FAIL - $1"; fail=$((fail+1)); }
dnsok(){ [[ $(dig @127.0.0.1 example.com A +short +time=3 +tries=2 2>/dev/null | grep -cE '^[0-9]+\.') -ge 1 ]]; }
state(){
  { find "$L5" -path "$L5/.migrate" -prune -o -path "$L5/scripts.pre-ide-*" -prune -o \( -type f -o -type l \) -print0 2>/dev/null | sort -z | xargs -0 -r sha256sum 2>/dev/null | grep -vE 'logs/|\.lock$'
    echo "conf: $(2>/dev/null sha256sum </etc/ide/ide.conf)"; find "$S" -maxdepth 1 \( -name 'adguard-*' -o -name 'ide-*' \) -printf '%f\n' | sort | sed 's/^/unit: /'
    echo "cli: $(readlink /usr/local/bin/ide 2>/dev/null)"; ls -1 "$S"/timers.target.wants | sed 's/^/want: /'; } >/root/state.cur
  sha256sum </root/state.cur | cut -c1-16
}
timers_active(){ systemctl list-timers --all --no-legend 'adguard-*.timer' 'ide-*.timer' 2>/dev/null | awk '{print $NF}' | sort | tr '\n' ' '; }

# ---- save the ide layout and build the Phase-5-style copy ----
rm -rf "$SAVE" "$L5"; mkdir -p "$SAVE"
cp -a /etc/ide "$SAVE/etc-ide"; cp -a "$S"/ide-* "$SAVE/"; readlink /usr/local/bin/ide >"$SAVE/cli"; systemctl list-unit-files --no-legend 'ide-*.timer' | awk '{print $1}' | while read -r t; do systemctl is-active --quiet "$t" && echo "$t"; done >"$SAVE/timers"   # timer unit names (not the services they activate: enabling a .service with --now would RUN it)
cp -a "$P" "$L5"; rm -rf "$L5/scripts" "$L5/VERSION" "$L5/config/drift-manifest.json" "$L5/.migrate"; mkdir "$L5/scripts"
for f in $(git ls-tree --name-only v0.5.0 engine/); do git show "v0.5.0:$f" >"$L5/scripts/$(basename "$f")"; done; chmod 755 "$L5"/scripts/*
declare -A scr=([master-update]=update-blocklists.sh [discover]=discover-sources.py [quality]=source-quality.py [qlog-intel]=qlog-intel.py [source-watch]=source-watch.py [relay-health]=relay-health.py)
for u in "${!scr[@]}"; do
  printf '[Unit]\nDescription=legacy %s\n[Service]\nType=oneshot\nExecStart=%s/scripts/%s\n' "$u" "$L5" "${scr[$u]}" >"$S/adguard-$u.service"
  printf '[Unit]\nDescription=legacy %s\n[Timer]\nOnCalendar=*-*-* 03:%02d:00\nPersistent=true\n[Install]\nWantedBy=timers.target\n' "$u" $((RANDOM%50+5)) >"$S/adguard-$u.timer"
done
rm -f "$S"/ide-*; rm -rf "$S"/ide-*.d; systemctl daemon-reload
for t in "${!scr[@]}"; do systemctl enable --now "adguard-$t.timer" >/dev/null 2>&1; done
systemctl disable --now ide-retention.timer ide-backup.timer ide-report.timer ide-health.timer >/dev/null 2>&1 || true
rm -rf /etc/ide /usr/local/bin/ide
# production has a PREVIOUS revision whose Master differs from the serving one (the backup archive holds both)
sv=$(readlink "$L5/filters/serving"); rm -rf "$L5/filters/rev.PREVIOUS1"; cp -a "$L5/filters/$sv" "$L5/filters/rev.PREVIOUS1"; echo '||previous-only.example^' >>"$L5/filters/rev.PREVIOUS1/master.txt"; ln -sfn rev.PREVIOUS1 "$L5/filters/previous"
cmp -s "$A/userfilters/validated.txt" "$L5/filters/serving/master.txt" || { bad 'fixture: Master mismatch'; exit 1; }
pid0=$(systemctl show AdGuardHome -p MainPID --value); t0=$(timers_active); s0=$(state); cp /root/state.cur /root/state.base
echo "fixture ready: legacy scripts $(ls "$L5/scripts" | wc -l), timers: $t0"

out=$(bash installer/migrate.sh --ide-home "$L5" --agh-dir "$A" 2>&1); rc=$?
[[ $rc == 0 && $out == *"DOH=0"* && $out == *"DRY RUN"* && $(state) == "$s0" && ! -e /etc/ide ]] && ok 'dry-run changes nothing (and creates no /etc/ide)' || bad "dry-run (rc=$rc)"

# ---- failure injection at every stage after the transaction opens ----
for st in quiesce backup stage apply-config apply-scripts apply-units reload verify commit; do
  IDE_TEST_FAIL_AT=$st bash installer/migrate.sh --apply --ide-home "$L5" --agh-dir "$A" >/root/mig-$st.out 2>&1; rc=$?
  s1=$(state); t1=$(timers_active)
  if [[ $rc != 0 && $s1 == "$s0" && ! -e /etc/ide && ! -e /usr/local/bin/ide && ! -e $L5/.migrate/current && $t1 == "$t0" && $(systemctl show AdGuardHome -p MainPID --value) == "$pid0" ]] && dnsok; then
    ok "failure at '$st': rolled back to the identical state, timers restored, DNS up, AdGuard Home not restarted"
  else diff /root/state.base /root/state.cur | head -6 | sed 's/^/        diff: /'; bad "failure at '$st' (rc=$rc state-equal=$([[ $s1 == "$s0" ]] && echo y || echo n) timers-equal=$([[ $t1 == "$t0" ]] && echo y || echo n))"; tail -5 /root/mig-$st.out | sed 's/^/        /'; fi
done

# ---- hard kill in the middle of the apply phase, then --rollback ----
( IDE_TEST_FAIL_AT=kill9:apply-units bash installer/migrate.sh --apply --ide-home "$L5" --agh-dir "$A" >/root/mig-kill.out 2>&1 ); rc=$?
[[ $rc == 137 && -e $L5/.migrate/current && -e /etc/ide/ide.conf && $(state) != "$s0" ]] && ok 'SIGKILL mid-apply leaves a journal and a half-migrated tree' || bad "kill test setup (rc=$rc)"
bash installer/migrate.sh --apply --ide-home "$L5" --agh-dir "$A" >/root/mig-again.out 2>&1; rc=$?
[[ $rc != 0 ]] && grep -q 'interrupted migration' /root/mig-again.out && ok 'a new run refuses while an interrupted migration exists' || bad 'interrupted run not detected'
bash installer/migrate.sh --rollback --ide-home "$L5" --agh-dir "$A" >/root/mig-rb.out 2>&1; rc=$?
systemctl daemon-reload; sleep 1
[[ $rc == 0 && $(state) == "$s0" && ! -e /etc/ide && ! -e $L5/.migrate/current ]] && dnsok && ok '--rollback restores the identical state after a hard kill' || { bad "--rollback (rc=$rc)"; tail -5 /root/mig-rb.out | sed 's/^/        /'; }
for t in "${!scr[@]}"; do systemctl is-active --quiet "adguard-$t.timer" || systemctl start "adguard-$t.timer"; done; t0=$(timers_active)

# ---- TLS / DoH detection from an existing AdGuardHome.yaml ----
y=/root/agh-tls.yaml; python3 - "$A/AdGuardHome.yaml" "$y" <<'PY'
import sys,yaml
c=yaml.safe_load(open(sys.argv[1])); c['tls']={'enabled':True,'server_name':'dns.test.local','port_https':443,'port_dns_over_tls':853}
c['http']['address']='0.0.0.0:3000'
yaml.safe_dump(c,open(sys.argv[2],'w'))
PY
mkdir -p /root/aghfix; cp "$y" /root/aghfix/AdGuardHome.yaml
out=$(bash installer/migrate.sh --ide-home "$L5" --agh-dir /root/aghfix 2>&1)
[[ $out == *"TLS_HOST=dns.test.local DOH=1"* ]] && ok 'existing TLS + shared HTTPS listener: DoH detected (migration keeps IDE_DOH=1)' || bad "doh detection: $(echo "$out" | head -2)"
python3 - /root/aghfix/AdGuardHome.yaml <<'PY'
import sys,yaml
c=yaml.safe_load(open(sys.argv[1])); c['dns']['bind_hosts']=['203.0.113.10']; c['http']['address']='127.0.0.1:3000'
yaml.safe_dump(c,open(sys.argv[1],'w'))
PY
out=$(bash installer/migrate.sh --ide-home "$L5" --agh-dir /root/aghfix 2>&1)
[[ $out == *"DOH=0"* ]] && ok 'TLS with the UI on loopback and DNS on another address: DoH not reachable (IDE_DOH=0)' || bad "doh=0 detection: $(echo "$out" | head -2)"
rm -rf /root/aghfix "$y"

# ---- one successful migration, then idempotency ----
bash installer/migrate.sh --apply --ide-home "$L5" --agh-dir "$A" >/root/mig-ok.out 2>&1; rc=$?
[[ $rc == 0 ]] && ok 'migration commits' || { bad "migration (rc=$rc)"; tail -8 /root/mig-ok.out | sed 's/^/        /'; }
[[ $(cat "$L5/VERSION") == "$(cat VERSION)" && -L /usr/local/bin/ide && -f /etc/ide/ide.conf && ! -e $L5/.migrate/current && -f $L5/.migrate/last-migration.json ]] && ok 'new version, CLI, config in place; no open transaction' || bad 'post-migration layout'
[[ $(timers_active) == *ide-retention* && $(systemctl show AdGuardHome -p MainPID --value) == "$pid0" ]] && ok 'new timers armed; AdGuard Home not restarted' || bad 'timers or AdGuard Home restarted'
for t in "${!scr[@]}"; do systemctl is-active --quiet "adguard-$t.timer" || bad "legacy timer adguard-$t not active again"; done
systemctl show adguard-master-update.service -p ExecStart --value | grep -q ide-run.sh && ok 'legacy unit now runs through the governor and shared lock' || bad 'legacy unit ExecStart'
out=$(bash installer/migrate.sh --apply --ide-home "$L5" --agh-dir "$A" 2>&1); [[ $out == *"already migrated"* ]] && ok 'second run is a no-op' || bad 'idempotency'
dnsok && ok 'DNS answers after the migration' || bad 'DNS after migration'
# an adopted host keeps its legacy timers when upgraded: no second (ide-*) updater may appear
rm -rf /tmp/ide-up2; mkdir /tmp/ide-up2; tar --exclude=.git --exclude=dist --exclude=ci-logs --exclude=__pycache__ -cf - . | tar -xf - -C /tmp/ide-up2; echo 9.9.9-rc.2 >/tmp/ide-up2/VERSION
bash /tmp/ide-up2/installer/upgrade.sh -y >/root/mig-up.out 2>&1; rc=$?
[[ $rc == 0 && $(cat "$L5/VERSION") == 9.9.9-rc.2 ]] && ok 'upgrade of an adopted host succeeds' || { bad "upgrade after migration (rc=$rc)"; tail -6 /root/mig-up.out | sed 's/^/        /'; }
[[ ! -e $S/ide-master-update.timer && ! -e $S/ide-discover.timer && -e $S/adguard-master-update.timer && -e $S/adguard-master-update.service.d/10-ide.conf ]] && ok 'adopted host: no duplicate updater timers, legacy drop-ins kept' || bad 'duplicate timers after upgrade of an adopted host'
rm -rf /tmp/ide-up2

# ---- restore the original ide layout ----
systemctl stop 'ide-*.timer' 'adguard-*.timer' 2>/dev/null; systemctl disable 'adguard-*.timer' >/dev/null 2>&1
rm -rf "$L5" "$S"/adguard-* /etc/ide "$S"/ide-* "$S"/ide-*.d "$S"/timers.target.wants/ide-*; cp -a "$SAVE/etc-ide" /etc/ide; cp -a "$SAVE"/ide-* "$S"/; ln -sfn "$(cat "$SAVE/cli")" /usr/local/bin/ide
systemctl daemon-reload; for t in $(cat "$SAVE/timers"); do systemctl enable --now "$t" >/dev/null 2>&1; done; rm -rf "$SAVE"
echo "migration: $pass passed, $fail failed"; [[ $fail == 0 ]]
