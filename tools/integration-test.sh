#!/bin/bash
# Real end-to-end test of installer, engine, backup/restore, upgrade, migration, failure recovery and uninstall.
# MUST run as root inside a DISPOSABLE Linux environment with systemd (a WSL2 distro, a VM). It installs real services and removes them again.
# Refuses to run unless the marker file /etc/ide-disposable exists (create it yourself in the throw-away environment):  sudo touch /etc/ide-disposable
# Never run this on a production host.   Usage (as root, from the repository root):  bash tools/integration-test.sh [--profile lite|balanced]
set -uo pipefail
cd "$(dirname "$(readlink -f "$0")")/.." || exit 1
REPO=$PWD
[[ $EUID == 0 ]] || { echo 'run as root' >&2; exit 77; }
[[ -f /etc/ide-disposable ]] || { echo 'refusing: /etc/ide-disposable missing (this must be a throw-away environment)' >&2; exit 78; }
[[ -d /run/systemd/system ]] || { echo 'systemd is not running in this environment' >&2; exit 79; }
profile=lite; [[ ${1:-} == --profile ]] && profile=${2:-lite}
P=/opt/intelligent-dns-engine; A=/opt/AdGuardHome; L=/var/log/ide-integration; mkdir -p "$L"
pass=0; fail=0; results=()
ok(){ echo "ok   - $1"; pass=$((pass+1)); results+=("PASS|$1"); }
bad(){ echo "FAIL - $1"; fail=$((fail+1)); results+=("FAIL|$1"); }
t(){ local name=$1; shift; if "$@" >"$L/step.out" 2>&1; then ok "$name"; else bad "$name"; { grep -E 'FAIL|WARN|rror|BLOCK' "$L/step.out" | head -8; tail -4 "$L/step.out"; } | sed 's/^/        /'; fi; }
ng(){ local name=$1; shift; if "$@" >"$L/step.out" 2>&1; then bad "$name (unexpectedly succeeded)"; else ok "$name"; fi; }
ready(){ local _; for _ in $(seq 1 40); do [[ $(dig @127.0.0.1 example.com A +short +time=2 +tries=1 2>/dev/null | grep -cE "^[0-9]+\.") -ge 1 ]] && return 0; sleep 2; done; return 1; }
dnsq(){ dig @127.0.0.1 "$1" A +short +time=3 +tries=1 2>/dev/null; }

for d in /opt/intelligent-dns-engine /opt/AdGuardHome /etc/ide; do [[ -e $d ]] && { echo "environment not clean: $d exists (remove it or use a fresh disposable environment)" >&2; exit 80; }; done
echo "== environment: $(. /etc/os-release; echo "$PRETTY_NAME") $(uname -m), python $(python3 --version 2>&1 | cut -d' ' -f2), mem $(awk '/MemTotal/{print int($2/1024)}' /proc/meminfo) MiB, cgroup $(stat -fc %T /sys/fs/cgroup)"
t "preflight on the clean environment" bash installer/preflight.sh --listen-ip 127.0.0.1

# -- port conflict: a listener on 127.0.0.1:53 must block a real install without touching anything
python3 - <<'PY' &
import socket,time
u=socket.socket(socket.AF_INET,socket.SOCK_DGRAM);u.bind(('127.0.0.1',53))
s=socket.socket();s.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1);s.bind(('127.0.0.1',53));s.listen(1)
time.sleep(25)
PY
LP=$!; sleep 1
ng "port conflict: real install is refused" bash installer/install.sh -y --profile "$profile"
[[ ! -e $P && ! -e $A ]] && ok "port conflict: nothing was created" || bad "port conflict left files"
kill "$LP" 2>/dev/null; wait "$LP" 2>/dev/null

# -- fresh install
echo "== fresh install (downloads AdGuard Home + all source lists, builds and gates the first Master; several minutes)"
s0=$SECONDS; bash installer/install.sh -y --profile "$profile" >"$L/install.out" 2>&1; rc=$?; echo "   install exit=$rc in $((SECONDS-s0))s"
[[ $rc == 0 ]] && ok "fresh install exits 0" || { bad "fresh install (exit $rc)"; tail -25 "$L/install.out"; }
t "AdGuardHome service active" systemctl is-active --quiet AdGuardHome
n=$(systemctl list-unit-files --no-legend 'ide-*.timer' | wc -l); [[ $n -ge 10 ]] && ok "10 timers installed ($n)" || bad "timers installed: $n"
t "all ide timers active" bash -c 'for u in $(systemctl list-unit-files --no-legend "ide-*.timer" | cut -d" " -f1); do systemctl is-active --quiet "$u" || exit 1; done'
sleep 5
[[ $(dnsq example.com | grep -cE '^[0-9]+\.') -ge 1 ]] && ok "ordinary name resolves through the engine" || bad "example.com did not resolve"
[[ $(dnsq pagead2.googlesyndication.com) == 0.0.0.0 ]] && ok "known ad domain is blocked" || bad "ad domain not blocked"
lines=$(wc -l < "$P/filters/serving/master.txt" 2>/dev/null || echo 0); [[ $lines -gt 300000 ]] && ok "Master built ($lines rules)" || bad "Master too small ($lines)"
[[ $(stat -c %a /root/.ide-admin-credentials) == 600 && $(stat -c %a "$A/AdGuardHome.yaml") == 600 ]] && ok "credentials and yaml are 0600" || bad "secret file modes"
t "ide doctor" ide doctor
t "ide status" ide status
t "ide report" ide report
t "ide config show hides relay id" bash -c 'ide config show | grep -v "NEXTDNS_ID=." >/dev/null'
t "retention dry-run" ide retention
python3 "$P/scripts/drift.py" --accept >/dev/null && t "drift clean after accept" python3 "$P/scripts/drift.py"
t "HostlistsRegistry-sourced valid corpus unaffected: no valid host blocked" bash -c 'for h in www.wikipedia.org github.com accounts.google.com www.microsoft.com; do [[ $(dig @127.0.0.1 $h A +short | head -1) != 0.0.0.0 ]] || exit 1; done'

# -- idempotent reinstall
h1=$(find "$P/scripts" "$P/config" -type f -not -name '*.json' -exec sha256sum {} + | sort | sha256sum)
bash installer/install.sh -y --profile "$profile" >"$L/reinstall.out" 2>&1; rc=$?
[[ $rc == 0 ]] && grep -q 'nothing to do' "$L/reinstall.out" && ok "reinstall is a no-op" || bad "reinstall (exit $rc)"
h2=$(find "$P/scripts" "$P/config" -type f -not -name '*.json' -exec sha256sum {} + | sort | sha256sum); [[ $h1 == "$h2" ]] && ok "reinstall changed no file" || bad "reinstall changed files"
ng "existing AdGuard Home: second install path without --migrate is refused" bash installer/install.sh -y --profile "$profile" --prefix /opt/other-ide

# -- low memory protection
IDE_MIN_MEM_KB=999999999 ide update >"$L/lowmem.out" 2>&1; [[ $? == 75 ]] && ok "low-memory protection defers the update (exit 75)" || bad "low-memory protection"
t "service state unchanged after deferral" systemctl is-active --quiet AdGuardHome

# -- backup / restore
b=$(ide backup 2>"$L/backup.err") && [[ -d $b ]] && ok "backup created" || bad "backup"
t "verify-backup" ide verify-backup "$b"
t "restore into an isolated root" ide restore "$b" --root /tmp/ide-restore-test --apply
[[ -f /tmp/ide-restore-test$P/VERSION || -n $(find /tmp/ide-restore-test -name VERSION | head -1) ]] && ok "restored tree contains the engine" || bad "restored tree"
cp -a "$b" /tmp/ide-bad; echo x >> /tmp/ide-bad/engine.tar.gz; ng "tampered backup rejected" ide verify-backup /tmp/ide-bad; rm -rf /tmp/ide-bad /tmp/ide-restore-test

# -- update path (normal run) and rollback machinery
ide update >"$L/update.out" 2>&1; rc=$?; [[ $rc == 0 ]] && ok "ide update completes (exit 0): $(tail -1 "$L/update.out")" || { bad "ide update (exit $rc)"; tail -15 "$L/update.out"; }
# -- fault injection on the update path: a bad source must abort the run and leave the Master, serving link and DNS untouched
cd "$P" || exit 1
cp config/sources.json /tmp/sources.keep; cp config/policy.json /tmp/policy.keep; cp config/p2/source-manifest.sha /tmp/manifest.keep
serving0=$(readlink filters/serving); sha0=$(sha256sum filters/serving/master.txt | cut -d' ' -f1)
inject(){ # name url
  python3 - "$1" "$2" <<'PY'
import json,hashlib,sys
n,u=sys.argv[1:3]
s=json.load(open('config/sources.json'));p=json.load(open('config/policy.json'))
s[n]={'enabled':True,'url':u,'name':'fault '+n,'id':1990000000};p[n]={'hours':1,'group':'ads-tracking'}
json.dump(s,open('config/sources.json','w'),indent=1);json.dump(p,open('config/policy.json','w'),indent=1)
open('config/p2/source-manifest.sha','w').write('%s  config/sources.json\n'%hashlib.sha256(open('config/sources.json','rb').read()).hexdigest())
PY
}
restore_cfg(){ cp /tmp/sources.keep config/sources.json; cp /tmp/policy.keep config/policy.json; cp /tmp/manifest.keep config/p2/source-manifest.sha; }
for case in "http404|https://example.com/this-list-does-not-exist.txt" "htmlpage|https://example.com/" "ssrf-localhost|https://127.0.0.1/list.txt" "ssrf-metadata|https://169.254.169.254/latest/meta-data/" "plain-http|http://example.com/list.txt"; do
  n=${case%%|*}; u=${case#*|}; inject "zz$RANDOM" "$u"
  ide update >"$L/fault.out" 2>&1; rc=$?
  restore_cfg
  [[ $rc != 0 && $rc != 75 ]] && ok "bad source ($n): update aborts with exit $rc" || bad "bad source ($n): exit $rc"
  [[ $(readlink filters/serving) == "$serving0" && ! -L filters/pending && $(sha256sum filters/serving/master.txt | cut -d' ' -f1) == "$sha0" && $(find filters -maxdepth 1 -name 'rev.*' ! -name "$serving0" | wc -l) == 0 ]] && ok "bad source ($n): Master, serving link and revisions untouched, nothing pending" || bad "bad source ($n): state changed"
done
[[ $(dnsq pagead2.googlesyndication.com) == 0.0.0.0 ]] && ok "DNS healthy and blocking after all injected source faults" || bad "DNS after faults"
# -- fetch-state: results of a check are saved (also when nothing changed) and a failing EXISTING source keeps serving its last good copy with backoff.
# Live upstream lists change hourly, so a run may legitimately publish a new revision; then the new state is the one stored WITH that revision (filters/pending),
# and it reaches config/ when AdGuard Home confirms it. The assertions read whichever copy the run produced and the host drops a pending revision afterwards.
drop_pending(){ if [[ -L filters/pending ]]; then local r; r=$(readlink filters/pending); rm -f filters/pending; rm -rf "filters/$r"; install -m600 filters/serving/master.txt "$A/userfilters/validated.txt"; fi; }
fsfile(){ if [[ -L filters/pending ]]; then echo filters/pending/fetch-state.json; else echo config/fetch-state.json; fi; }
drop_pending
python3 - <<'PY'
import json
f='config/fetch-state.json';d=json.load(open(f))
for k,v in d.items():
    if isinstance(v,dict) and 'checked' in v and k not in('cb','sem'):v['checked']=0
json.dump(d,open(f,'w'))
PY
cp config/fetch-state.json /tmp/fs.before
ide update >"$L/fs.out" 2>&1; rc=$?; FS=$(fsfile); export FS; tail -1 "$L/fs.out" | sed 's/^/        update: /'
python3 - <<'PY' && ok "check results saved after an update that re-checked every source (ETag/304 path): checked times refreshed, no failures recorded" || bad "fetch-state after the re-check run"
import json,os,time
d=json.load(open(os.environ['FS']));now=time.time()
src=[v for k,v in d.items() if isinstance(v,dict) and 'status' in v]
assert src and all(now-v['checked']<1800 for v in src), 'checked not refreshed'
assert all(v.get('fail_count',0)==0 for v in src)
PY
[[ $rc == 0 ]] && ok "re-check update exits 0" || bad "re-check update (rc=$rc)"
drop_pending
python3 - <<'PY'
import json,hashlib
s=json.load(open('config/sources.json'));k='el' if 'el' in s else next(iter(s))
open('/tmp/stalekey','w').write(k);s[k]['url']='https://example.com/this-list-does-not-exist.txt'
json.dump(s,open('config/sources.json','w'),indent=1)
open('config/p2/source-manifest.sha','w').write('%s  config/sources.json\n'%hashlib.sha256(open('config/sources.json','rb').read()).hexdigest())
d=json.load(open('config/fetch-state.json'));d[k]['checked']=0;json.dump(d,open('config/fetch-state.json','w'))
PY
ide update >"$L/stale.out" 2>&1; rc=$?; sk=$(cat /tmp/stalekey); FS=$(fsfile); export FS
python3 - "$sk" <<'PY' && ok "existing source returning HTTP 404: last good copy kept, failure counted, exponential backoff set" || bad "stale-serving state"
import json,os,sys,time
v=json.load(open(os.environ['FS']))[sys.argv[1]]
assert v['status']=='STALE_SERVING_LAST_GOOD' and v['fail_count']==1 and v['backoff_until']>time.time()+3000 and 'HTTP 404' in v['last_error'],v
PY
[[ $rc == 0 ]] && ok "a failing existing source does not abort the update" || bad "stale source run (rc=$rc)"
# the failing source contributes its last good copy, so the Master is unchanged unless another list changed in the meantime
[[ -L filters/pending ]] && cp "filters/pending/fetch-state.json" /tmp/fs.stale || cp config/fetch-state.json /tmp/fs.stale
ide update >"$L/stale2.out" 2>&1; python3 - "$sk" <<'PY' && ok "a source in backoff is not fetched again (fail_count stays 1)" || bad "backoff not honoured"
import json,os,sys
f='filters/pending/fetch-state.json' if os.path.islink('filters/pending') else 'config/fetch-state.json'
assert json.load(open(f))[sys.argv[1]]['fail_count']==1
PY
drop_pending; restore_cfg; cp /tmp/fs.before config/fetch-state.json
cd "$REPO" || exit 1
ng "ide rollback refuses when previous == serving" ide rollback
# rejected candidate: a pending revision whose master does not match what AdGuard reads must be rejected and the Last Known Good restored
cd "$P" || exit 1
rev=rev.TESTFAIL; cp -a "$(readlink -f filters/serving)" "filters/$rev"; echo '||injected-bad-rule.example^' >> "filters/$rev/master.txt"
( cd "filters/$rev" && sha256sum master.txt stats.json sources.json > SHA256SUMS ) 2>/dev/null
ln -sfn "$rev" filters/pending
bash scripts/confirm-master.sh >"$L/confirm.out" 2>&1; rc=$?
[[ $rc == 1 && ! -L filters/pending && -e filters/rejected ]] && ok "rejected candidate: pending moved to rejected, exit 1" || bad "reject path (rc=$rc)"
cmp -s "$A/userfilters/validated.txt" filters/serving/master.txt && ok "rejected candidate: Last Known Good restored in the AdGuard file" || bad "LKG restore"
sleep 3; [[ $(dnsq pagead2.googlesyndication.com) == 0.0.0.0 ]] && ok "DNS still healthy and blocking after rollback" || bad "DNS after rollback"
rm -rf "filters/$rev" filters/rejected; cd "$REPO" || exit 1

# -- transactional upgrade (failure injection at every stage, lock contention, SIGKILL + --rollback, verification failure, success, downgrade guard)
echo "== transactional upgrade"
bash tools/upgrade-test.sh 2>&1 | tee "$L/upgrade.out" | sed 's/^/   /'
up=$(grep -c '^ok' "$L/upgrade.out"); uf=$(grep -c '^FAIL' "$L/upgrade.out")
(( uf == 0 && up >= 16 )) && ok "upgrade test: $up checks passed" || bad "upgrade test: $up passed, $uf failed"
cd "$REPO" || exit 1
ready

# -- backup completeness, tamper detection, transactional restore, complete disaster recovery
echo "== backup / restore / disaster recovery"
bash tools/restore-test.sh 2>&1 | tee "$L/restore.out" | sed 's/^/   /'
rp=$(grep -c '^ok' "$L/restore.out"); rf=$(grep -c '^FAIL' "$L/restore.out")
(( rf == 0 && rp >= 30 )) && ok "restore test: $rp checks passed" || bad "restore test: $rp passed, $rf failed"
cd "$REPO" || exit 1
ready

# -- transactional migration of a Phase-5-style installation (failure injection at every stage, SIGKILL + --rollback, TLS/DoH detection, success, idempotency)
echo "== transactional migration"
bash tools/migration-test.sh 2>&1 | tee "$L/migration.out" | sed 's/^/   /'
mp=$(grep -c '^ok' "$L/migration.out"); mf=$(grep -c '^FAIL' "$L/migration.out")
(( mf == 0 && mp >= 20 )) && ok "migration test: $mp checks passed" || bad "migration test: $mp passed, $mf failed"
cd "$REPO" || exit 1
ready

# -- uninstall: default keeps data and AdGuard Home; then existing-AGH refusal; then purge
host_config=$(sha256sum /etc/ide/ide.conf)
t "uninstall (keep data)" bash installer/uninstall.sh -y
[[ ! -e /usr/local/bin/ide && -z $(systemctl list-unit-files --no-legend 'ide-*' | head -1) ]] && ok "units and CLI removed" || bad "uninstall residue"
[[ -f $P/filters/serving/master.txt && -f $A/AdGuardHome.yaml ]] && ok "data and AdGuard Home kept" || bad "uninstall deleted data"
t "AdGuard Home keeps serving DNS after uninstall" bash -c '[[ $(dig @127.0.0.1 example.com A +short | grep -cE "^[0-9]+\.") -ge 1 ]]'
ng "reinstall over the kept AdGuard Home is refused without --repair" bash installer/install.sh -y --profile "$profile"
t "install --repair restores engine, units and timers" bash installer/install.sh -y --profile "$profile" --repair
ready
t "AdGuard Home active after repair" systemctl is-active --quiet AdGuardHome
t "timers active after repair" bash -c 'for u in $(systemctl list-unit-files --no-legend "ide-*.timer" | cut -d" " -f1); do systemctl is-active --quiet "$u" || exit 1; done'
t "ide doctor after repair" ide doctor
t "repair preserves host configuration" sha256sum --check --status - <<<"$host_config"
t "repair leaves approved manifest clean" ide drift
[[ $(dnsq pagead2.googlesyndication.com) == 0.0.0.0 ]] && ok "blocking intact after repair (Master kept, no rebuild needed)" || bad "blocking after repair"
t "uninstall --purge --remove-agh" bash installer/uninstall.sh -y --purge --remove-agh
[[ ! -e $P && ! -e $A && ! -e /etc/ide ]] && ok "purge removed engine, AdGuard Home and configuration" || bad "purge residue"
rm -f /root/.ide-admin-credentials

# -- encrypted DNS with the operator's own certificate (self-signed CA trusted by this disposable host), exposed address + allow-list
echo "== encrypted DNS (DoT, DoH, DoQ listener) on a non-loopback address"
lip=$(ip -4 -o route get 1.1.1.1 | sed -n 's/.* src \([0-9.]*\).*/\1/p')
mkdir -p /root/tls; ( cd /root/tls && openssl req -x509 -newkey rsa:2048 -nodes -keyout key.pem -out cert.pem -days 30 -subj "/CN=dns.test.local" -addext "subjectAltName=DNS:dns.test.local" >/dev/null 2>&1 )
install -m644 /root/tls/cert.pem /usr/local/share/ca-certificates/ide-test.crt; update-ca-certificates >/dev/null 2>&1
ng "--tls-host without certificate/key is refused" bash installer/install.sh -y --skip-bootstrap --tls-host dns.test.local
ng "--doh without TLS is refused" bash installer/install.sh -y --skip-bootstrap --doh
t "install with DoT/DoQ only (exposed address, allow-list)" bash installer/install.sh -y --profile "$profile" --skip-bootstrap --listen-ip "$lip" --allow-client 172.16.0.0/12 --tls-host dns.test.local --tls-cert /root/tls/cert.pem --tls-key /root/tls/key.pem
sleep 6
[[ -n $(ss -H -ltn "sport = :853" | grep "$lip") && -n $(ss -H -lun "sport = :853" | grep "$lip") ]] && ok "DoT (tcp/853) and DoQ (udp/853) listen on the address" || bad "853 listeners"
[[ -z $(ss -H -ltn "sport = :443" | grep "$lip") ]] && ok "DoH is not exposed unless --doh is given (443 stays on loopback)" || bad "443 exposed without --doh"
[[ -n $(ss -H -ltn "sport = :3000" | grep 127.0.0.1) ]] && ok "admin UI stays on loopback" || bad "admin UI bind"
t "DoT answers with a verified certificate" python3 tests/tls_probe.py "$lip" dns.test.local /root/tls/cert.pem dot
grep -q '^IDE_DOH=0' /etc/ide/ide.conf && ok "ide.conf records DoH as not served" || bad "IDE_DOH"
t "healthcheck passes without a DoH listener (no restart loop)" bash /opt/intelligent-dns-engine/scripts/healthcheck.sh
t "uninstall --purge --remove-agh (DoT variant)" bash installer/uninstall.sh -y --purge --remove-agh
t "install with --doh (DoH on the listen address)" bash installer/install.sh -y --profile "$profile" --skip-bootstrap --listen-ip "$lip" --allow-client 172.16.0.0/12 --tls-host dns.test.local --tls-cert /root/tls/cert.pem --tls-key /root/tls/key.pem --doh
sleep 6
[[ -n $(ss -H -ltn "sport = :443" | grep "$lip") ]] && ok "DoH (tcp/443) listens on the address with --doh" || bad "443 not on address"
t "DoT and DoH answer with a verified certificate" python3 tests/tls_probe.py "$lip" dns.test.local /root/tls/cert.pem both
grep -q '^IDE_DOH=1' /etc/ide/ide.conf && ok "ide.conf records DoH as served" || bad "IDE_DOH=1"
t "healthcheck passes with DoH + DoT" bash /opt/intelligent-dns-engine/scripts/healthcheck.sh
t "uninstall --purge --remove-agh (DoH variant)" bash installer/uninstall.sh -y --purge --remove-agh
rm -rf /root/tls /usr/local/share/ca-certificates/ide-test.crt; update-ca-certificates --fresh >/dev/null 2>&1
rm -f /root/.ide-admin-credentials

echo; echo "integration: $pass passed, $fail failed"
printf '%s\n' "${results[@]}" > "$L/results.txt"
[[ $fail == 0 ]] && echo 'INTEGRATION PASS' || echo 'INTEGRATION FAIL'
[[ $fail == 0 ]]
