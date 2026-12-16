#!/bin/bash
# ide-backup.sh [--secrets] [--keep N] [--dir DIR]
# Consistent backup of engine configuration + state under the shared update.lock.
#   default: config, custom rules, source registry, scripts, systemd units, AdGuardHome.yaml, Last-Known-Good Master (no query log, no TLS private keys)
#   --secrets: ALSO include TLS material and AdGuard state/query log (private backup, mode 0600; NEVER publish)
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
rel() { local p; for p in "$@"; do [[ -e $p ]] && echo "${p#/}"; done; }
P="nice -n 15 ionice -c3"
srv=$(readlink -f filters/serving 2>/dev/null || true)
mapfile -t cfg < <(rel "$IDE_HOME/config" "$IDE_HOME/scripts" "$IDE_HOME/VERSION" "$IDE_HOME/filters/custom-allow.txt" /etc/ide)
$P tar -C / -czf "$out/engine.tar.gz" --exclude='__pycache__' --exclude="${IDE_HOME#/}/config/quality/*.gz" "${cfg[@]}"
mapfile -t agh < <(rel "$AGH_DIR/AdGuardHome.yaml" "$AGH_DIR/userfilters")
$P tar -C / -czf "$out/adguard.tar.gz" "${agh[@]}"
if [[ -n $srv && -d $srv ]]; then $P tar -C / -czf "$out/master-lkg.tar.gz" "${srv#/}/master.txt" "${srv#/}/SHA256SUMS" "${srv#/}/stats.json" "${srv#/}/sources.json" 2>/dev/null || true; fi
mapfile -t units < <(ls -d /etc/systemd/system/ide-* /etc/systemd/system/adguard-* /etc/systemd/system/AdGuardHome.service* 2>/dev/null | sed 's#^/##') || true
(( ${#units[@]} )) && $P tar -C / -czf "$out/systemd.tar.gz" "${units[@]}"
if (( secrets )); then
  mapfile -t sec < <(rel "$AGH_DIR/data" /etc/letsencrypt)
  (( ${#sec[@]} )) && $P tar -C / -czf "$out/secrets-state.tar.gz" "${sec[@]}"
fi
python3 - "$out" "$ts" "$secrets" "$srv" <<'PY'
import hashlib,json,os,sys,subprocess
out,ts,secrets,srv=sys.argv[1:5]
def sh(c):
    try:return subprocess.run(c,shell=True,capture_output=True,text=True,timeout=10).stdout.strip()
    except Exception:return ''
m={'created_utc':ts,'includes_secrets':secrets=='1','ide_version':open(os.path.join(os.environ.get('IDE_HOME','.'),'VERSION')).read().strip() if os.path.exists(os.path.join(os.environ.get('IDE_HOME','.'),'VERSION')) else 'unknown',
 'agh_version':sh('%s/AdGuardHome --version'%os.environ.get('AGH_DIR','/opt/AdGuardHome')),'kernel':os.uname().release,'master_sha256':'','master_lines':0,'archives':sorted(f for f in os.listdir(out) if f.endswith('.tar.gz'))}
p=os.path.join(srv,'master.txt') if srv else ''
if p and os.path.exists(p):
    m['master_sha256']=hashlib.sha256(open(p,'rb').read()).hexdigest();m['master_lines']=sum(1 for _ in open(p,'rb'))
json.dump(m,open(os.path.join(out,'MANIFEST.json'),'w'),indent=1)
PY
( cd "$out" && sha256sum -- *.tar.gz MANIFEST.json > SHA256SUMS && sha256sum --quiet -c SHA256SUMS )
mv -T "$out" "$dir/ide-$ts"; trap - ERR
# retention: keep the newest $keep finished backups
mapfile -t all < <(ls -1d "$dir"/ide-2* 2>/dev/null | sort)
if (( ${#all[@]} > keep )); then for d in "${all[@]:0:${#all[@]}-keep}"; do rm -rf -- "$d"; done; fi
echo "$dir/ide-$ts"
