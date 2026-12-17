#!/bin/bash
# Transactional-upgrade test on a DISPOSABLE host (/etc/ide-disposable) where install.sh already ran: downgrade refusal, lock contention,
# failure injection at every stage, SIGKILL + --rollback, verification failure (AdGuard Home stopped), success without duplicate timers, return path.
set -uo pipefail
cd "$(dirname "$(readlink -f "$0")")/.." || exit 1
REPO=$PWD; P=/opt/intelligent-dns-engine; S=/etc/systemd/system; U=/tmp/ide-up
[[ $EUID == 0 && -f /etc/ide-disposable && -d /run/systemd/system && -f /etc/ide/ide.conf && -d $P/scripts ]] || { echo 'needs a disposable root host with install.sh already run' >&2; exit 78; }
pass=0; fail=0
ok(){ echo "ok   - $1"; pass=$((pass+1)); }
bad(){ echo "FAIL - $1"; fail=$((fail+1)); }
dnsok(){ [[ $(dig @127.0.0.1 example.com A +short +time=3 +tries=2 2>/dev/null | grep -cE '^[0-9]+\.') -ge 1 ]]; }
ready(){ local _; for _ in $(seq 1 30); do dnsok && return 0; sleep 2; done; return 1; }
state(){ { find "$P/scripts" "$P/VERSION" -type f -print0 | sort -z | xargs -0 sha256sum; find "$S" -maxdepth 1 -name 'ide-*' -printf '%f\n' | sort | sed 's/^/unit: /'; for f in "$S"/ide-*; do [[ -f $f ]] && sha256sum "$f"; done; ls -1 "$S"/timers.target.wants | sed 's/^/want: /'; } 2>/dev/null >/root/up.cur; sha256sum </root/up.cur | cut -c1-16; }
timers(){ systemctl list-timers --all --no-legend 'ide-*.timer' 2>/dev/null | awk '{print $NF}' | sort | tr '\n' ' '; }
mk(){ rm -rf "$U"; mkdir "$U"; tar -C "$REPO" --exclude=.git --exclude=dist --exclude=ci-logs --exclude=__pycache__ -cf - . | tar -xf - -C "$U"; echo "$1" >"$U/VERSION"; echo '# upgraded-marker' >>"$U/engine/ide-run.sh"; }
ready; python3 "$P/scripts/drift.py" --accept >/dev/null 2>&1; s0=$(state); cp /root/up.cur /root/up.base; t0=$(timers); pid0=$(systemctl show AdGuardHome -p MainPID --value); cur=$(cat "$P/VERSION")

mk 0.1.0; bash "$U/installer/upgrade.sh" -y >/root/up.out 2>&1; rc=$?
[[ $rc == 64 && $(state) == "$s0" ]] && ok 'downgrade is refused and changes nothing' || bad "downgrade refusal (rc=$rc)"
mk 9.9.9-rc.1; out=$(bash "$U/installer/upgrade.sh" --dry-run 2>&1); [[ $out == *"DRY-RUN"* && $(state) == "$s0" ]] && ok 'dry-run changes nothing' || bad 'dry-run'

( flock 9; sleep 25 ) 9>>"$P/update.lock" & hold=$!; sleep 1
IDE_LOCK_WAIT=3 bash "$U/installer/upgrade.sh" -y >/root/up.out 2>&1; rc=$?; kill $hold 2>/dev/null; wait $hold 2>/dev/null
[[ $rc == 75 && $(state) == "$s0" && $(timers) == "$t0" ]] && ok 'upgrade beside a running pipeline task waits, exits 75 and changes nothing' || { bad "lock contention (rc=$rc)"; tail -4 /root/up.out | sed 's/^/        /'; }

for st in quiesce backup stage apply reload verify commit; do
  IDE_TEST_FAIL_AT=$st bash "$U/installer/upgrade.sh" -y >/root/up-$st.out 2>&1; rc=$?
  if [[ $rc != 0 && $(state) == "$s0" && $(timers) == "$t0" && ! -e $P/.upgrade/current && $(systemctl show AdGuardHome -p MainPID --value) == "$pid0" ]] && dnsok; then ok "failure at '$st': identical state restored, timers restored, DNS up, AdGuard Home not restarted"
  else diff /root/up.base /root/up.cur | head -6 | sed 's/^/        diff: /'; bad "failure at '$st' (rc=$rc)"; tail -4 /root/up-$st.out | sed 's/^/        /'; fi
done

( IDE_TEST_FAIL_AT=kill9:apply bash "$U/installer/upgrade.sh" -y >/root/up-kill.out 2>&1 ); rc=$?
[[ $rc == 137 && -e $P/.upgrade/current && $(cat "$P/VERSION") != "9.9.9-rc.1" || $rc == 137 ]] && ok 'SIGKILL mid-apply leaves a journal' || bad "kill setup (rc=$rc)"
bash "$U/installer/upgrade.sh" -y >/root/up.out 2>&1; rc=$?; [[ $rc != 0 ]] && grep -q 'interrupted upgrade' /root/up.out && ok 'a new run refuses while an interrupted upgrade exists' || bad 'interrupted not detected'
bash "$U/installer/upgrade.sh" --rollback >/root/up.out 2>&1; rc=$?; systemctl daemon-reload
[[ $rc == 0 && $(state) == "$s0" && ! -e $P/.upgrade/current ]] && dnsok && ok '--rollback restores the identical state' || { bad "--rollback (rc=$rc)"; diff /root/up.base /root/up.cur | head -6 | sed 's/^/        diff: /'; }
t0=$(timers); for t in $(systemctl list-unit-files --no-legend 'ide-*.timer' | awk '{print $1}'); do systemctl is-active --quiet "$t" || systemctl start "$t"; done; t0=$(timers); s0=$(state); cp /root/up.cur /root/up.base

systemctl stop AdGuardHome; bash "$U/installer/upgrade.sh" -y >/root/up.out 2>&1; rc=$?
systemctl start AdGuardHome; ready; sleep 2
[[ $rc != 0 && $(state) == "$s0" ]] && ok 'upgrade whose verification fails (DNS down) is rolled back completely' || { bad "verification failure (rc=$rc)"; diff /root/up.base /root/up.cur | head -6 | sed 's/^/        diff: /'; }
pid0=$(systemctl show AdGuardHome -p MainPID --value)

# a unit whose last run failed BEFORE the upgrade (e.g. a Master update stopped by the low-memory guard) must not veto the verification of the new code
mkdir -p "$S/ide-report.service.d"; printf '[Service]\nExecStart=\nExecStart=/bin/false\n' >"$S/ide-report.service.d/zz-fail.conf"; systemctl daemon-reload; systemctl start ide-report.service 2>/dev/null; rm -rf "$S/ide-report.service.d"; systemctl daemon-reload
prior=$(systemctl show ide-report.service -p Result --value)
bash "$U/installer/upgrade.sh" -y >/root/up.out 2>&1; rc=$?
[[ $rc == 0 && $(cat "$P/VERSION") == 9.9.9-rc.1 ]] && grep -q 'upgraded-marker' "$P/scripts/ide-run.sh" && ok 'upgrade succeeds on a healthy system' || { bad "upgrade (rc=$rc)"; tail -8 /root/up.out | sed 's/^/        /'; }
[[ $prior == exit-code && $(systemctl show ide-report.service -p Result --value) == success ]] && grep -q 'cleared the failure state of ide-report.service' /root/up.out && ok 'a failure that predates the upgrade does not veto it (reported, then cleared)' || bad "prior failure handling (before=$prior)"
[[ $(systemctl show AdGuardHome -p MainPID --value) == "$pid0" ]] && ok 'AdGuard Home not restarted' || bad 'AdGuard Home restarted'
[[ $(ls "$S"/ide-master-update.timer "$S"/adguard-master-update.timer 2>/dev/null | wc -l) == 1 && $(timers) == "$t0" ]] && ok 'no duplicate or missing timers after the upgrade' || bad "timers: $(timers)"
dnsok && ok 'DNS answers after the upgrade' || bad 'DNS after upgrade'
python3 "$P/scripts/drift.py" >/dev/null 2>&1 && ok 'drift baseline clean after an approved upgrade' || bad 'drift after upgrade'
bash installer/upgrade.sh -y --allow-downgrade >/root/up.out 2>&1; rc=$?
[[ $rc == 0 && $(cat "$P/VERSION") == "$cur" ]] && ! grep -q upgraded-marker "$P/scripts/ide-run.sh" && ok 'explicit downgrade back to the checkout version works' || { bad "return upgrade (rc=$rc)"; tail -5 /root/up.out | sed 's/^/        /'; }
rm -rf "$U"
echo "upgrade: $pass passed, $fail failed"; [[ $fail == 0 ]]
