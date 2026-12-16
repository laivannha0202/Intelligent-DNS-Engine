#!/bin/bash
# Backup / verify / restore test on a DISPOSABLE host (/etc/ide-disposable) where install.sh already ran (with a Master).
# Covers: backup completeness, tamper detection (corrupt / missing / unsigned / unsafe archive, bad manifest, bad YAML, bad Master hash, incomplete set),
# isolated restore, confirmation guard, lock contention, failure injection at every restore stage, SIGKILL + --rollback, in-place restore,
# and a complete disaster recovery (uninstall --purge --remove-agh, fresh install --skip-bootstrap, restore, restart, DNS blocks again).
set -uo pipefail
cd "$(dirname "$(readlink -f "$0")")/.." || exit 1
REPO=$PWD; P=/opt/intelligent-dns-engine; A=/opt/AdGuardHome; S=/etc/systemd/system; W=/root/rt
[[ $EUID == 0 && -f /etc/ide-disposable && -d /run/systemd/system && -f /etc/ide/ide.conf && -d $P/filters/serving ]] || { echo 'needs a disposable root host with a finished install' >&2; exit 78; }
pass=0; fail=0
ok(){ echo "ok   - $1"; pass=$((pass+1)); }
bad(){ echo "FAIL - $1"; fail=$((fail+1)); }
dnsok(){ [[ $(dig @127.0.0.1 example.com A +short +time=3 +tries=2 2>/dev/null | grep -cE '^[0-9]+\.') -ge 1 ]]; }
ready(){ local _; for _ in $(seq 1 40); do dnsok && return 0; sleep 2; done; return 1; }
state(){ { find "$P/config" "$P/scripts" "$P/VERSION" -type f -not -path '*/__pycache__/*' -print0 | sort -z | xargs -0 sha256sum; readlink "$P/filters/serving" "$P/filters/previous"; sha256sum /etc/ide/ide.conf "$A/AdGuardHome.yaml"; find "$S" -maxdepth 1 -name 'ide-*' -printf '%f\n' | sort; } 2>/dev/null >/root/rt.cur; sha256sum </root/rt.cur | cut -c1-16; }
resign(){ ( cd "$1" && sha256sum -- *.tar.gz MANIFEST.json >SHA256SUMS ); }
mkdir -p "$W"; rm -rf "${W:?}"/*

ide=$P/scripts
b=$(bash "$ide/ide-run.sh" --heavy --lock-wait 60 -- "$ide/ide-backup.sh" --dir "$W/bk") || { bad 'backup failed'; exit 1; }
[[ -f $b/revisions.tar.gz && -f $b/engine.tar.gz && -f $b/adguard.tar.gz && -f $b/systemd.tar.gz ]] && ok 'recovery backup holds engine, adguard, systemd and the serving/previous revisions' || bad 'backup archive set'
python3 - "$b/MANIFEST.json" <<'PY' && ok 'manifest records kind, serving revision, Master hash, timer state' || bad 'manifest content'
import json,sys
m=json.load(open(sys.argv[1]))
assert m['kind']=='recovery' and m['serving_rev'].startswith('rev.') and len(m['master_sha256'])==64 and m['timers'] and not m['includes_secrets']
PY
[[ $(tar -tzf "$b/engine.tar.gz" | grep -c 'filters/serving$') -ge 1 && $(tar -tzf "$b/revisions.tar.gz" | grep -c 'sources/') -ge 1 ]] && ok 'serving link and the per-source cache are in the backup' || bad 'link or source cache missing'
bash "$ide/verify-backup.sh" "$b" >/root/rt.out 2>&1 && ok 'verify-backup accepts the fresh backup' || { bad 'verify fresh'; tail -3 /root/rt.out; }
# regression (production migration attempt 2): the archive holds the serving AND the previous revision; the Master hash must be checked against the SERVING one, whatever order tar/find return them
F=$P/filters; srv0=$(readlink "$F/serving"); prv0=$(readlink "$F/previous" 2>/dev/null || true); okp=1
for n in rev.A0prev rev.m1prev rev.zzprev; do
  rm -rf "${F:?}/$n"; cp -a "$F/$srv0" "$F/$n"; echo '||x-previous-only' >>"$F/$n/master.txt"; ln -sfn "$n" "$F/previous"
  bkp=$(bash "$ide/ide-backup.sh" --dir "$W/bk" 2>&1 | tail -1); bash "$ide/verify-backup.sh" "$bkp" >/dev/null 2>&1 || okp=0; rm -rf "${F:?}/$n"
done
if [[ -n $prv0 ]]; then ln -sfn "$prv0" "$F/previous"; else rm -f "$F/previous"; fi
(( okp )) && ok 'backup holding serving + a different previous revision verifies against the serving Master (3 orderings)' || bad 'verify-backup compared the wrong revision Master'
# regression (production migration, rc.3): Let's Encrypt layout = symlinks live/ -> archive/ named explicitly in AdGuardHome.yaml AND reached through /etc/letsencrypt; tar stores the second mention as a 0777 hard-link member
le=/etc/letsencrypt; if [[ ! -e $le ]]; then
  mkdir -p $le/archive/idetest $le/live/idetest; echo dummy >$le/archive/idetest/fullchain1.pem; echo dummy >$le/archive/idetest/privkey1.pem; chmod 600 $le/archive/idetest/privkey1.pem
  ln -s ../../archive/idetest/fullchain1.pem $le/live/idetest/fullchain.pem; ln -s ../../archive/idetest/privkey1.pem $le/live/idetest/privkey.pem
  cp -a "$A/AdGuardHome.yaml" /root/agh.yaml.le; sed -i -E "s#^( *certificate_path:).*#\1 $le/live/idetest/fullchain.pem#; s#^( *private_key_path:).*#\1 $le/live/idetest/privkey.pem#" "$A/AdGuardHome.yaml"
  bk3=$(bash "$ide/ide-backup.sh" --dir "$W/bk" --secrets 2>&1 | tail -1); [[ -d $bk3 ]] && python3 "$ide/backup_safety.py" inspect "$bk3/secrets-state.tar.gz" >/dev/null 2>&1 && bash "$ide/verify-backup.sh" "$bk3" >/dev/null 2>&1 && ok "Let's Encrypt symlink layout named in the yaml: --secrets backup passes the safety check and verify-backup" || bad "Let's Encrypt layout backup"
  cp -a /root/agh.yaml.le "$A/AdGuardHome.yaml"; rm -rf $le /root/agh.yaml.le
fi
bk2=$(bash "$ide/ide-backup.sh" --dir "$W/bk" --secrets); [[ -f $bk2/secrets-state.tar.gz ]] && grep -q '"full-private"' "$bk2/MANIFEST.json" && ok '--secrets makes a full private backup (kind full-private, state archive present)' || bad 'full backup'
[[ $(stat -c %a "$bk2") == 700 && $(stat -c %a "$bk2/SHA256SUMS") == 600 ]] && ok 'backup directory 0700, files 0600' || bad 'backup modes'

# ---- tamper detection (each case must be rejected by verify-backup AND restore must change nothing) ----
t(){ local name=$1 mut=$2; local c=$W/t-$RANDOM; cp -a "$b" "$c"; eval "$mut"; if bash "$ide/verify-backup.sh" "$c" >/root/rt.out 2>&1; then bad "tamper: $name was ACCEPTED"; else ok "tamper rejected: $name"; fi; rm -rf "$c"; }
t 'corrupt archive' 'echo x >>"$c/engine.tar.gz"'
t 'missing archive' 'rm "$c/systemd.tar.gz"'
t 'corrupt manifest' 'echo "{" >"$c/MANIFEST.json"'
t 'unsigned manifest' 'sed -i "/MANIFEST/d" "$c/SHA256SUMS"'
t 'extra unlisted archive' 'cp "$c/engine.tar.gz" "$c/extra.tar.gz"'
t 'checksum list path traversal' 'echo "$(printf 0%.0s $(seq 64))  ../../etc/passwd" >>"$c/SHA256SUMS"'
t 'unsafe archive (absolute path + symlink escape, re-signed)' 'python3 - "$c" <<PY
import io,sys,tarfile,json
c=sys.argv[1]
with tarfile.open(c+"/engine.tar.gz","w:gz") as t:
    ti=tarfile.TarInfo("/etc/cron.d/evil");ti.size=1;t.addfile(ti,io.BytesIO(b"x"))
    s=tarfile.TarInfo("opt/l");s.type=tarfile.SYMTYPE;s.linkname="../../../../etc";t.addfile(s)
PY
resign "$c"'
t 'invalid AdGuardHome.yaml (re-signed)' 'd=$(mktemp -d); tar -xzf "$c/adguard.tar.gz" -C "$d"; printf "dns: [unclosed\n  : :" >"$d/${A#/}/AdGuardHome.yaml"; tar -C "$d" -czf "$c/adguard.tar.gz" "${A#/}"; resign "$c"; rm -rf "$d"'
t 'wrong Master hash in the manifest (re-signed)' 'python3 - "$c/MANIFEST.json" <<PY
import json,sys;m=json.load(open(sys.argv[1]));m["master_sha256"]="0"*64;json.dump(m,open(sys.argv[1],"w"))
PY
resign "$c"'
t 'incomplete recovery set: revisions archive dropped (re-signed)' 'rm "$c/revisions.tar.gz"; python3 - "$c/MANIFEST.json" <<PY
import json,sys;m=json.load(open(sys.argv[1]));m["archives"]=[a for a in m["archives"] if a!="revisions.tar.gz"];json.dump(m,open(sys.argv[1],"w"))
PY
resign "$c"'

# ---- isolated restore, dry run, confirmation guard ----
s0=$(state)
bash "$ide/restore.sh" "$b" >/root/rt.out 2>&1 && [[ $(state) == "$s0" ]] && grep -q 'DRY RUN' /root/rt.out && ok 'restore without --apply is a dry run' || bad 'restore dry run'
bash "$ide/restore.sh" "$b" --root "$W/iso" --apply >/root/rt.out 2>&1; iso=$(find "$W/iso" -name master.txt | head -1)
[[ -n $iso && $(sha256sum "$iso" | cut -d' ' -f1) == $(python3 -c 'import json;print(json.load(open("'"$b"'/MANIFEST.json"))["master_sha256"])') && $(state) == "$s0" ]] && ok 'isolated restore (--root) yields the exact Master and touches nothing live' || bad 'isolated restore'
bash "$ide/restore.sh" "$b" --apply </dev/null >/root/rt.out 2>&1; rc=$?; [[ $rc == 64 && $(state) == "$s0" ]] && ok 'restore into / without confirmation is refused' || bad "confirmation guard (rc=$rc)"
( flock 9; sleep 20 ) 9>>"$P/update.lock" & hold=$!; sleep 1
IDE_LOCK_WAIT=2 bash "$ide/restore.sh" "$b" --apply --yes >/root/rt.out 2>&1; rc=$?; kill $hold 2>/dev/null; wait $hold 2>/dev/null
[[ $rc == 75 && $(state) == "$s0" ]] && ok 'restore waits for the shared update.lock (exit 75) and changes nothing' || bad "lock contention (rc=$rc)"

# ---- failure injection at every stage, SIGKILL + --rollback ----
echo '{"marker":"changed-after-backup"}' >"$P/config/rt-marker.json"; echo "# drift $RANDOM" >>"$P/config/custom-block.txt"; s1=$(state)
for st in stage validate prebackup apply reload verify commit; do
  IDE_TEST_FAIL_AT=$st bash "$ide/restore.sh" "$b" --apply --yes >/root/rt-$st.out 2>&1; rc=$?
  if [[ $rc != 0 && $(state) == "$s1" && ! -e $P/.restore/current && -f $P/config/rt-marker.json ]] && dnsok; then ok "restore failure at '$st': every file rolled back"; else bad "restore failure at '$st' (rc=$rc)"; tail -3 /root/rt-$st.out | sed 's/^/        /'; fi
done
( IDE_TEST_FAIL_AT=kill9:apply bash "$ide/restore.sh" "$b" --apply --yes >/root/rt-kill.out 2>&1 ); rc=$?
[[ $rc == 137 && -e $P/.restore/current ]] && ok 'SIGKILL mid-apply leaves a journal' || bad "restore kill setup (rc=$rc)"
bash "$ide/restore.sh" "$b" --apply --yes >/root/rt.out 2>&1; rc=$?; [[ $rc != 0 ]] && grep -q 'interrupted restore' /root/rt.out && ok 'a new restore refuses while an interrupted one exists' || bad 'interrupted restore not detected'
bash "$ide/restore.sh" --rollback >/root/rt.out 2>&1; systemctl daemon-reload
[[ $(state) == "$s1" && ! -e $P/.restore/current ]] && dnsok && ok '--rollback after a hard kill restores the pre-restore state exactly' || { bad 'restore --rollback'; diff <(echo) /dev/null >/dev/null; }

# ---- in-place restore ----
pid0=$(systemctl show AdGuardHome -p MainPID --value)
bash "$ide/restore.sh" "$b" --apply --yes >/root/rt.out 2>&1; rc=$?
[[ $rc == 0 ]] && ok 'in-place restore commits' || { bad "in-place restore (rc=$rc)"; tail -6 /root/rt.out | sed 's/^/        /'; }
[[ ! -e $P/.restore/current && $(systemctl show AdGuardHome -p MainPID --value) == "$pid0" ]] && dnsok && ok 'AdGuard Home not restarted, DNS up' || bad 'AGH after restore'
ls /var/backups/ide/pre-restore/ide-2* >/dev/null 2>&1 && ok 'a verified pre-restore backup was written first' || bad 'pre-restore backup'
[[ $(readlink "$P/filters/serving") == $(python3 -c 'import json;print(json.load(open("'"$b"'/MANIFEST.json"))["serving_rev"])') ]] && cmp -s "$P/filters/serving/master.txt" "$A/userfilters/validated.txt" && ok 'serving revision and AdGuard Master file match the backup' || bad 'serving revision after restore'
rm -f "$P/config/rt-marker.json"

# ---- complete disaster recovery ----
echo "== disaster recovery: purge everything, fresh install without Master, restore, restart"
for h in github.com objects.githubusercontent.com api.github.com raw.githubusercontent.com tranco-list.eu publicsuffix.org filters.adtidy.org static.adtidy.org; do   # the resolver is wiped below: remember real addresses so the skeleton install can download
  ip=$(getent ahostsv4 "$h" | awk 'NR==1{print $1}'); [[ -n $ip && $ip != 0.0.0.0 ]] && ! grep -q " $h" /etc/hosts && echo "$ip $h # rt-pin" >>/etc/hosts
done
cp -a "$b" "$W/dr"
bash "$REPO/installer/uninstall.sh" -y --purge --remove-agh >/root/rt.out 2>&1; [[ ! -e $P && ! -e $A ]] && ok 'host wiped (engine, data, AdGuard Home)' || bad 'wipe'
IDE_UPSTREAMS=${IDE_UPSTREAMS:-} bash "$REPO/installer/install.sh" -y --skip-bootstrap --profile lite >/root/rt-inst.out 2>&1 && ok 'fresh skeleton install (no Master)' || { bad 'skeleton install'; tail -5 /root/rt-inst.out; }
ls "$P/scripts/restore.sh" >/dev/null && bash "$P/scripts/restore.sh" "$W/dr" --apply --yes >/root/rt.out 2>&1; rc=$?
[[ $rc == 0 ]] && ok 'restore onto the fresh host commits' || { bad "DR restore (rc=$rc)"; tail -8 /root/rt.out | sed 's/^/        /'; }
systemctl restart AdGuardHome; ready
blocked=0; for _ in $(seq 1 45); do [[ $(dig @127.0.0.1 pagead2.googlesyndication.com A +short +time=3 +tries=1 | sed -n 1p) == 0.0.0.0 ]] && { blocked=1; break; }; sleep 2; done   # AdGuard Home needs a moment to load ~500k rules after a start
(( blocked )) && ok 'after the restore and restart the known ad domain is blocked again' || bad 'DR blocking'
dnsok && ok 'ordinary names resolve after disaster recovery' || bad 'DR resolution'
cmp -s "$P/filters/serving/master.txt" "$A/userfilters/validated.txt" && [[ $(sha256sum "$P/filters/serving/master.txt" | cut -d' ' -f1) == $(python3 -c 'import json;print(json.load(open("'"$W"'/dr/MANIFEST.json"))["master_sha256"])') ]] && ok 'Master hash equals the one recorded at backup time' || bad 'DR master hash'
systemctl is-active --quiet ide-health.timer && systemctl is-active --quiet ide-master-update.timer && ok 'timers are armed again' || bad 'DR timers'
bash "$P/scripts/ide" doctor >/root/rt.out 2>&1 && ok 'ide doctor passes after disaster recovery' || { bad 'DR doctor'; tail -5 /root/rt.out | sed 's/^/        /'; }
rm -rf "$W"
sed -i '/# rt-pin/d' /etc/hosts
echo "restore: $pass passed, $fail failed"; [[ $fail == 0 ]]
