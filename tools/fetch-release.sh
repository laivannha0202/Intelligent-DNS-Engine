#!/bin/bash
# fetch-release.sh TAG [OUTDIR]  - download a GitHub release of this project and verify it. Works for the PRIVATE repository.
#   GITHUB_TOKEN   a read-only fine-grained token (Contents: Read) for the repository; read from the environment, never printed,
#                  never put on a command line (it is passed to curl through a mode-0600 header file). Not needed for a public repository.
#   IDE_REPO       owner/name (default laivannha0202/Intelligent-DNS-Engine)
# Verifies: SHA256SUMS of every asset, VERSION inside the archive equals TAG, archive file names. Then prints how to install.
set -euo pipefail
umask 077
tag=${1:?usage: fetch-release.sh TAG [OUTDIR]}; out=${2:-.}
[[ $tag =~ ^v[0-9]+\.[0-9]+\.[0-9]+(-[A-Za-z0-9.]+)?$ ]] || { echo 'TAG must look like v1.0.0-rc.2' >&2; exit 64; }
repo=${IDE_REPO:-laivannha0202/Intelligent-DNS-Engine}
[[ $repo =~ ^[A-Za-z0-9._-]+/[A-Za-z0-9._-]+$ ]] || { echo 'bad IDE_REPO' >&2; exit 64; }
for c in curl python3 sha256sum tar; do command -v "$c" >/dev/null || { echo "missing: $c" >&2; exit 69; }; done
mkdir -p "$out"; cd "$out"
t=$(mktemp -d); trap 'rm -rf "$t"' EXIT
hdr=$t/h; : > "$hdr"; chmod 600 "$hdr"
printf 'User-Agent: ide-fetch-release\n' >> "$hdr"
[[ -n ${GITHUB_TOKEN:-} ]] && printf 'Authorization: Bearer %s\n' "$GITHUB_TOKEN" >> "$hdr"
api() { curl --proto '=https' --tlsv1.2 -fsSL -H @"$hdr" "$@"; }
if ! api -H 'Accept: application/vnd.github+json' "https://api.github.com/repos/$repo/releases/tags/$tag" -o "$t/rel.json"; then
  echo "cannot read release $tag of $repo (wrong tag, or the repository is private and GITHUB_TOKEN is missing/insufficient)" >&2; exit 1
fi
python3 - "$t/rel.json" > "$t/assets.tsv" <<'PY'
import json,re,sys
r=json.load(open(sys.argv[1]))
for a in r['assets']:
    assert re.fullmatch(r'[A-Za-z0-9._-]+',a['name']),a['name']
    print('%s\t%s'%(a['id'],a['name']))
PY
[[ -s $t/assets.tsv ]] || { echo 'release has no assets' >&2; exit 1; }
while IFS=$'\t' read -r id name; do
  api -H 'Accept: application/octet-stream' "https://api.github.com/repos/$repo/releases/assets/$id" -o "$name"; echo "downloaded $name"
done < "$t/assets.tsv"
sha256sum -c SHA256SUMS
tgz=intelligent-dns-engine-$tag.tar.gz
[[ -f $tgz ]] || { echo "expected archive $tgz not in the release" >&2; exit 1; }
v=$(tar -xzOf "$tgz" "intelligent-dns-engine-$tag/VERSION")
[[ v$v == "$tag" ]] || { echo "VERSION inside the archive ($v) does not match $tag" >&2; exit 1; }
echo "verified: $tgz (VERSION $v). Next:"
echo "  tar -xzf $tgz && cd intelligent-dns-engine-$tag && sudo bash installer/install.sh"
