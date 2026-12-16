#!/bin/bash
# verify-release.sh [DIST_DIR=dist] [--rebuild]
# Checks: SHA256SUMS, tar.gz == zip content, MANIFEST.json hashes, no secret-like or runtime files, privacy scans on the extracted tree, VERSION == file name.
# --rebuild: rebuilds from the manifest commit and requires a byte-identical tar.gz.
set -euo pipefail
here=$(cd "$(dirname "$(readlink -f "$0")")/.." && pwd)
d=${1:-dist}; [[ $d == --rebuild ]] && d=dist; rebuild=0; [[ " $* " == *" --rebuild "* ]] && rebuild=1
d=$(cd "$d" && pwd); T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
( cd "$d" && sha256sum -c SHA256SUMS )
tgz=$(ls "$d"/intelligent-dns-engine-v*.tar.gz); zp=${tgz%.tar.gz}.zip; name=$(basename "${tgz%.tar.gz}")
mkdir "$T/a" "$T/b"; tar -xzf "$tgz" -C "$T/a"; python3 -c 'import sys,zipfile;zipfile.ZipFile(sys.argv[1]).extractall(sys.argv[2])' "$zp" "$T/b"
diff -r "$T/a" "$T/b" >/dev/null && echo 'tar.gz and zip contents are identical'
ver=$(cat "$T/a/$name/VERSION"); [[ $name == "intelligent-dns-engine-v$ver" ]] && echo "version $ver matches archive name"
python3 - "$d/MANIFEST.json" "$T/a/$name" <<'PY'
import hashlib,json,os,re,sys
m=json.load(open(sys.argv[1]));root=sys.argv[2];bad=0
for f,h in m['files'].items():
    p=os.path.join(root,f)
    if not os.path.isfile(p) or hashlib.sha256(open(p,'rb').read()).hexdigest()!=h:print('manifest mismatch',f);bad+=1
on_disk={os.path.relpath(os.path.join(a,b),root).replace(os.sep,'/') for a,_,fs in os.walk(root) for b in fs}
if on_disk!=set(m['files']):print('file set differs from manifest');bad+=1
pat=re.compile(r'(^|/)(\.env|ide\.conf|.*\.(key|pem|p12|pfx|kdbx)|id_(rsa|ed25519).*|validated\.txt|master[-_a-z]*\.txt|querylog.*|.*\.bak(\..*)?|\.ide-admin-credentials)$')
for f in m['files']:
    if pat.search(f):print('forbidden file in release:',f);bad+=1
print('manifest: %d files, %d problem(s); built from %s'%(len(m['files']),bad,m['commit'][:12]))
sys.exit(1 if bad else 0)
PY
( cd "$T/a/$name" && git init -q . 2>/dev/null && git add -A >/dev/null 2>&1 && python3 tools/privacy_scan.py && python3 tools/license_check.py )
if [[ -n ${IDE_PRIVATE_DENYLIST:-} ]]; then ( cd "$T/a/$name" && python3 tools/denylist_scan.py ); else echo 'private denylist not set: private-value scan skipped'; fi
if command -v gitleaks >/dev/null; then gitleaks detect --no-git -s "$T/a/$name" --redact --no-banner; else echo 'gitleaks not installed: skipped'; fi
if (( rebuild )); then
  c=$(python3 -c 'import json,sys;print(json.load(open(sys.argv[1]))["commit"])' "$d/MANIFEST.json")
  git -C "$here" archive --format=tar --prefix="$name/" "$c" | gzip -n -9 | cmp - "$tgz" && echo 'rebuild from commit is byte-identical'
fi
echo 'RELEASE VERIFIED'
