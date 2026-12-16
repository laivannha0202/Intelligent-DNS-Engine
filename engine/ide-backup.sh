#!/bin/bash
# ide-backup.sh [--secrets] [--keep N] [--dir DIR]
# Consistent backup of everything needed to rebuild a working resolver, taken under the shared update.lock. Any archive error aborts the backup.
#   recovery (default): engine config + scripts + VERSION + /etc/ide, custom rules, source registry/policy/fetch-state, filter revision links,
#       the SERVING and PREVIOUS revisions (Master, per-source cache, checksums), AdGuardHome.yaml + userfilters, systemd units + drop-ins,
#       timer enable/active state and the CLI link (recorded in MANIFEST.json). Contains NO query log and NO TLS private key, but it is still PRIVATE:
#       AdGuardHome.yaml holds the admin password hash and upstream/relay identifiers. Never publish a backup.
#   --secrets = full private backup: ALSO AdGuard state/query log/statistics (data/) and the TLS certificate + key named in AdGuardHome.yaml (and /etc/letsencrypt).
# Portable migration: restore the engine/revisions archives onto another host (restore.sh --only ... or --root) and re-run install.sh there; host values
# (/etc/ide/ide.conf, units) are host-specific and are restored only with --only systemd/engine on the same layout.
# Output: $DIR/ide-<UTC>/ with *.tar.gz, MANIFEST.json, SHA256SUMS (dir 0700, files 0600). Retention: newest N (default 8) are kept.
set -euo pipefail
umask 077
. "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")/ide-env.sh"
secrets=0; keep=${IDE_BACKUP_KEEP:-8}; dir=${IDE_BACKUP_DIR:-/var/backups/ide}
while [[ $# -gt 0 ]]; do
  case $1 in --secrets) secrets=1;; --keep) keep=${2:?}; shift;; --dir) dir=${2:?}; shift;; *) echo "unknown option $1" >&2; exit 64;; esac; shift
done
[[ $keep =~ ^[0-9]+$ ]] && (( keep >= 2 )) || { echo '--keep must be >= 2' >&2; exit 64; }
cd "$IDE_HOME"
if [[ -z ${IDE_LOCK_HELD:-} ]]; then exec 8>>update.lock; flock -w 300 8 || { echo 'update.lock busy' >&2; exit 75; }; fi
ts=$(date -u +%Y%m%dT%H%M%SZ); install -d -m700 "$dir"; out="$dir/.ide-$ts.partial"; rm -rf "$out"; install -d -m700 "$out"
trap 'rm -rf "$out"' ERR
rel() { local p; for p in "$@"; do if [[ -e $p || -L $p ]]; then echo "${p#/}"; fi; done; return 0; }
P="nice -n 15 ionice -c3"
srv=$(readlink -f filters/serving 2>/dev/null || true); prv=$(readlink -f filters/previous 2>/dev/null || true)
links=(); for l in serving previous current master-ads.txt master-security.txt master-vietnam.txt custom-allow.txt custom-block.txt; do [[ -e filters/$l || -L filters/$l ]] && links+=("$IDE_HOME/filters/$l"); done
mapfile -t cfg < <(rel "$IDE_HOME/config" "$IDE_HOME/scripts" "$IDE_HOME/VERSION" /etc/ide "${links[@]}")
$P tar -C / -czf "$out/engine.tar.gz" --exclude='__pycache__' --exclude="${IDE_HOME#/}/config/quality/*.gz" "${cfg[@]}"
mapfile -t agh < <(rel "$AGH_DIR/AdGuardHome.yaml" "$AGH_DIR/userfilters")
$P tar -C / -czf "$out/adguard.tar.gz" "${agh[@]}"
revs=(); [[ -n $srv && -d $srv ]] && revs+=("${srv#/}"); [[ -n $prv && -d $prv && $prv != "$srv" ]] && revs+=("${prv#/}")
(( ${#revs[@]} )) && $P tar -C / -czf "$out/revisions.tar.gz" "${revs[@]}"
mapfile -t units < <(ls -d /etc/systemd/system/ide-* /etc/systemd/system/adguard-* /etc/systemd/system/AdGuardHome.service* 2>/dev/null | sed 's#^/##') || true
(( ${#units[@]} )) && $P tar -C / -czf "$out/systemd.tar.gz" "${units[@]}"
if (( secrets )); then
  mapfile -t tlsf < <(python3 - "$AGH_DIR/AdGuardHome.yaml" <<'PY'
import sys,yaml
try:
    t=(yaml.safe_load(open(sys.argv[1])) or {}).get('tls') or {}
    for k in ('certificate_path','private_key_path'):
        if t.get(k): print(t[k])
except Exception: pass
PY
)
  # a certificate path inside /etc/letsencrypt is already covered by the directory: naming it again makes tar store a second (hard-link) member
  tlsx=(); for f in "${tlsf[@]}"; do [[ $f == /etc/letsencrypt/* ]] || tlsx+=("$f"); done
  mapfile -t sec < <(rel "$AGH_DIR/data" /etc/letsencrypt "${tlsx[@]}")
  (( ${#sec[@]} )) && $P tar -C / -czf "$out/secrets-state.tar.gz" "${sec[@]}"
fi
python3 - "$out" "$ts" "$secrets" "$srv" "$prv" <<'PY'
import hashlib,json,os,sys,subprocess
out,ts,secrets,srv,prv=sys.argv[1:6]
def sh(c):
    try:return subprocess.run(c,shell=True,capture_output=True,text=True,timeout=15).stdout.strip()
    except Exception:return ''
home=os.environ.get('IDE_HOME','.')
timers=[]
for l in sh("systemctl list-unit-files --no-legend 'ide-*.timer' 'adguard-*.timer'").splitlines():
    u=l.split()[0]
    timers.append({'unit':u,'enabled':sh('systemctl is-enabled %s 2>/dev/null'%u) or 'disabled','active':sh('systemctl is-active %s 2>/dev/null'%u) or 'inactive'})
m={'created_utc':ts,'kind':'full-private' if secrets=='1' else 'recovery','includes_secrets':secrets=='1',
 'ide_version':open(os.path.join(home,'VERSION')).read().strip() if os.path.exists(os.path.join(home,'VERSION')) else 'unknown',
 'agh_version':sh('%s/AdGuardHome --version'%os.environ.get('AGH_DIR','/opt/AdGuardHome')),'kernel':os.uname().release,
 'ide_home':home,'agh_dir':os.environ.get('AGH_DIR','/opt/AdGuardHome'),'serving_rev':os.path.basename(srv) if srv else '','previous_rev':os.path.basename(prv) if prv else '',
 'cli_link':os.readlink('/usr/local/bin/ide') if os.path.islink('/usr/local/bin/ide') else '','timers':timers,
 'master_sha256':'','master_lines':0,'archives':sorted(f for f in os.listdir(out) if f.endswith('.tar.gz'))}
p=os.path.join(srv,'master.txt') if srv else ''
if p and os.path.exists(p):
    h=hashlib.sha256();n=0
    with open(p,'rb') as f:
        for line in f:h.update(line);n+=1
    m['master_sha256']=h.hexdigest();m['master_lines']=n
json.dump(m,open(os.path.join(out,'MANIFEST.json'),'w'),indent=1)
PY
( cd "$out" && sha256sum -- *.tar.gz MANIFEST.json > SHA256SUMS && sha256sum --quiet -c SHA256SUMS )
python3 "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")/backup_safety.py" check-dir "$out"
mv -T "$out" "$dir/ide-$ts"; trap - ERR
# retention: keep the newest $keep finished backups
mapfile -t all < <(ls -1d "$dir"/ide-2* 2>/dev/null | sort)
if (( ${#all[@]} > keep )); then for d in "${all[@]:0:${#all[@]}-keep}"; do rm -rf -- "$d"; done; fi
echo "$dir/ide-$ts"
