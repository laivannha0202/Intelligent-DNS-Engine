#!/bin/bash
# verify-backup.sh BACKUP_DIR  - checksum, archive listing, YAML parse and Master hash check in an isolated temp dir (no production writes).
set -euo pipefail
umask 077
b=${1:?usage: verify-backup.sh BACKUP_DIR}
[[ -d $b && -f $b/SHA256SUMS && -f $b/MANIFEST.json ]] || { echo 'not a backup directory' >&2; exit 66; }
( cd "$b" && sha256sum -c SHA256SUMS )
for a in "$b"/*.tar.gz; do
  tar -tzf "$a" >/dev/null
  # refuse archives with absolute paths or parent traversal
  if grep -Eq '(^/|(^|/)\.\.(/|$))' < <(tar -tzf "$a"); then echo "unsafe path in $a" >&2; exit 65; fi
done
t=$(mktemp -d); trap 'rm -rf "$t"' EXIT
[[ -f $b/adguard.tar.gz ]] && tar -xzf "$b/adguard.tar.gz" -C "$t"
if y=$(find "$t" -name AdGuardHome.yaml | head -1) && [[ -n $y ]]; then python3 -c 'import sys,yaml;d=yaml.safe_load(open(sys.argv[1]));assert d["dns"]["port"]>0;print("AdGuardHome.yaml parses, schema",d.get("schema_version"))' "$y"; fi
if [[ -f $b/master-lkg.tar.gz ]]; then
  tar -xzf "$b/master-lkg.tar.gz" -C "$t"; m=$(find "$t" -name master.txt | head -1)
  want=$(python3 -c 'import json,sys;print(json.load(open(sys.argv[1]))["master_sha256"])' "$b/MANIFEST.json")
  [[ $(sha256sum "$m" | cut -d' ' -f1) == "$want" ]] && echo 'Master hash matches manifest' || { echo 'Master hash mismatch' >&2; exit 1; }
fi
echo "backup OK: $b"
