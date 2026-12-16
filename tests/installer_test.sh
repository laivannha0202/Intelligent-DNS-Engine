#!/bin/bash
# Installer behaviour tests that need no root and no services: dry-run, refusals, staged (--destdir) install, idempotency, failure rollback.
# Needs Linux (bash, python3+PyYAML, curl) and Internet for the Tranco/PSL data downloads. Usage: bash tests/installer_test.sh
set -uo pipefail
here=$(cd "$(dirname "$0")/.." && pwd); I=$here/installer/install.sh
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT; fail=0
ok(){ echo "ok   - $1"; }; bad(){ echo "FAIL - $1"; fail=1; }
common=(-y --no-agh-install --skip-bootstrap --profile balanced --prefix /opt/ide --agh-dir /opt/AGH)

out=$(bash "$I" --dry-run -y --profile lite --vietnam --prefix /opt/ide-t --agh-dir /opt/agh-t 2>&1); rc=$?
[[ $rc == 0 && $out == *"dry-run complete"* ]] && ok "dry-run completes and changes nothing" || bad "dry-run (rc=$rc)"
[[ ! -e /opt/ide-t && ! -e /opt/agh-t ]] && ok "dry-run created no directories" || bad "dry-run residue"
bash "$I" --dry-run -y --listen-ip 203.0.113.9 >/dev/null 2>&1; [[ $? == 64 ]] && ok "public listen IP without --allow-client is refused" || bad "open-resolver guard"
bash "$I" --dry-run -y --listen-ip 203.0.113.9 --allow-client 203.0.113.0/24 >/dev/null 2>&1; [[ $? == 0 ]] && ok "public listen IP with --allow-client is accepted" || bad "allow-client path"
for o in "--nextdns-id a;b" "--profile huge" "--listen-ip not_an_ip" "--allow-client x/y/z" "--bogus"; do
  bash "$I" --dry-run -y $o >/dev/null 2>&1; [[ $? == 64 ]] && ok "rejects: $o" || bad "validation: $o"
done

# guided wizard (-i) fed through stdin: defaults, exposed resolver with allow-list, refusal of an empty allow-list, TLS argument checks
out=$(printf '\n\n1\nn\nn\n' | bash "$I" -i --dry-run 2>&1); rc=$?
[[ $rc == 0 && $out == *"installation plan"* && $out == *"listens on: 127.0.0.1:53"* || $out == *"DNS listens on: 127.0.0.1:53; allowed clients: this machine only"* ]] && ok "wizard: defaults give a loopback-only plan" || bad "wizard defaults (rc=$rc)"
out=$(printf 'lite\ny\n2\n203.0.113.5\n203.0.113.0/24, 198.51.100.7\nn\nn\n' | bash "$I" -i --dry-run 2>&1); rc=$?
[[ $rc == 0 && $out == *"DNS listens on: 203.0.113.5:53; allowed clients: 203.0.113.0/24 198.51.100.7"* && $out == *"Vietnam overlay"* ]] && ok "wizard: exposed resolver needs and records the allow-list" || { bad "wizard exposed (rc=$rc)"; echo "$out" | grep -E "plan|listens|profile" | head -4; }
printf 'lite\nn\n2\n203.0.113.5\n\n\n\n\n' | bash "$I" -i --dry-run >/dev/null 2>&1; [[ $? == 64 ]] && ok "wizard: empty allow-list aborts (no open resolver)" || bad "wizard empty allow-list"
printf 'huge\nhuge\nhuge\nhuge\n' | bash "$I" -i --dry-run >/dev/null 2>&1; [[ $? == 64 ]] && ok "wizard: invalid profile is rejected" || bad "wizard profile validation"
out=$(printf 'lite\nn\n1\ny\nexample.test\n/nonexistent/fullchain.pem\n/nonexistent/key.pem\nn\n' | bash "$I" -i --dry-run 2>&1)
[[ $out == *"encrypted DNS:  example.test"* ]] && ok "wizard: encrypted DNS recorded in the plan" || bad "wizard tls plan"
bash "$I" --dry-run -y --doh >/dev/null 2>&1; [[ $? == 64 ]] && ok "--doh without TLS is refused" || bad "doh without tls"
bash "$I" --dry-run -y --tls-host example.test >/dev/null 2>&1; [[ $? == 64 ]] && ok "--tls-host without certificate and key is refused" || bad "tls trio"
bash "$I" -y --destdir "$T/tlsmissing" --no-agh-install --skip-bootstrap --tls-host example.test --tls-cert /nonexistent/c.pem --tls-key /nonexistent/k.pem >/dev/null 2>&1; [[ $? == 64 ]] && ok "unreadable certificate files are refused before any change" || bad "tls files"
D=$T/d1
bash "$I" "${common[@]}" --destdir "$D" --vietnam >"$T/o1" 2>&1; rc=$?
[[ $rc == 0 ]] && ok "staged install succeeds" || { bad "staged install rc=$rc"; tail -5 "$T/o1"; }
[[ -x $D/opt/ide/scripts/ide-run.sh && -f $D/etc/ide/ide.conf && -f $D/etc/systemd/system/ide-master-update.timer ]] && ok "engine, conf and units installed" || bad "layout"
[[ $(stat -c %a "$D/opt/AGH/AdGuardHome.yaml") == 600 && $(stat -c %a "$D/etc/ide/ide.conf") == 640 ]] && ok "file modes (yaml 0600, conf 0640)" || bad "modes"
grep -q 'IDE_PROFILE=balanced' "$D/etc/ide/ide.conf" && ok "profile recorded" || bad "profile"
python3 - "$D" <<'PY' && ok "Vietnam overlay merged; yaml binds loopback only" || bad "overlay/yaml"
import json,sys,yaml
d=sys.argv[1]
assert '647' in json.load(open(d+'/opt/ide/config/sources.json'))
c=yaml.safe_load(open(d+'/opt/AGH/AdGuardHome.yaml'))
assert c['dns']['bind_hosts']==['127.0.0.1'] and c['http']['address'].startswith('127.0.0.1')
PY
! grep -rq '@[A-Z_]*@' "$D/etc/systemd/system" && ok "no unrendered placeholders in units" || bad "placeholders"
before=$(find "$D" -type f -exec sha256sum {} + | grep -v 'ide-install.log\|ide.conf' | sort | sha256sum)
bash "$I" "${common[@]}" --destdir "$D" --vietnam >"$T/o2" 2>&1
grep -q 'nothing to do' "$T/o2" && ok "re-run is a no-op (idempotent)" || bad "idempotency message"
after=$(find "$D" -type f -exec sha256sum {} + | grep -v 'ide-install.log\|ide.conf' | sort | sha256sum)
[[ $before == "$after" ]] && ok "re-run changed no file" || bad "idempotency content"

for step in engine yaml units; do
  D2=$T/f_$step
  IDE_TEST_FAIL_AT=$step bash "$I" "${common[@]}" --destdir "$D2" >"$T/of" 2>&1; rc=$?
  left=$(find "$D2" -type f 2>/dev/null | grep -v 'ide-install.log' | wc -l)
  [[ $rc != 0 && $left == 0 && $(grep -c 'rolling back' "$T/of") == 1 ]] && ok "failure at '$step' rolls back every file" || { bad "rollback at $step (rc=$rc, leftover=$left)"; find "$D2" -type f | head -5; }
done
D3=$T/existing; mkdir -p "$D3/opt/AGH"; echo 'x: 1' > "$D3/opt/AGH/AdGuardHome.yaml"
bash "$I" "${common[@]}" --destdir "$D3" >"$T/oe" 2>&1; rc=$?
[[ $rc != 0 && $(cat "$D3/opt/AGH/AdGuardHome.yaml") == 'x: 1' && $(grep -c 'Refusing to overwrite' "$T/oe") == 1 ]] && ok "existing AdGuard Home is refused and untouched" || bad "existing AGH guard (rc=$rc)"
[[ $fail == 0 ]] && echo 'ALL INSTALLER TESTS PASSED' || { echo 'INSTALLER TESTS FAILED'; exit 1; }
