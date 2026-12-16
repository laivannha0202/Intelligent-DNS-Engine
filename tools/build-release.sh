#!/bin/bash
# build-release.sh [--allow-dirty]  -> dist/: tar.gz + zip (git archive of tracked files only), SHA256SUMS, MANIFEST.json, RELEASE_NOTES.md
# Reproducible: gzip -n, timestamps from the commit. Refuses a dirty tree unless --allow-dirty. Does not tag or push.
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")/.."
dirty=0; [[ ${1:-} == --allow-dirty ]] && dirty=1
[[ -z $(git status --porcelain) || $dirty == 1 ]] || { echo 'working tree not clean: commit first (or --allow-dirty)' >&2; exit 1; }
ver=$(cat VERSION); sha=$(git rev-parse HEAD); name=intelligent-dns-engine-v$ver
rm -rf dist; mkdir dist
git archive --format=tar --prefix="$name/" HEAD | gzip -n -9 > "dist/$name.tar.gz"
git archive --format=zip --prefix="$name/" HEAD -o "dist/$name.zip"
python3 - "$ver" "$sha" "$name" <<'PY'
import hashlib,json,os,sys,tarfile,time
ver,sha,name=sys.argv[1:4]
files={}
with tarfile.open('dist/%s.tar.gz'%name) as t:
    for m in t.getmembers():
        if m.isfile():files[m.name[len(name)+1:]]=hashlib.sha256(t.extractfile(m).read()).hexdigest()
ci=None
if os.path.exists('ci-logs/latest/result.json'):
    c=json.load(open('ci-logs/latest/result.json'));ci={k:c[k] for k in ('result','commit','tree','passed','failed','skipped','strict')}
json.dump({'name':'Intelligent-DNS-Engine','version':ver,'commit':sha,'built_utc':time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime()),'file_count':len(files),'files':files,'local_ci':ci},open('dist/MANIFEST.json','w'),indent=1)
PY
sed -n "/^## $ver/,/^## /p" CHANGELOG.md | sed '$d' > dist/RELEASE_NOTES.md || true
{ echo; echo "Commit: \`$sha\`"; echo "Verify: \`sha256sum -c SHA256SUMS\` then \`bash tools/verify-release.sh .\` from an extracted archive."; echo "This is a local, zero-cost release build; GitHub Actions was not used."; } >> dist/RELEASE_NOTES.md
( cd dist && sha256sum "$name.tar.gz" "$name.zip" MANIFEST.json RELEASE_NOTES.md > SHA256SUMS && sha256sum -c SHA256SUMS )
ls -l dist
