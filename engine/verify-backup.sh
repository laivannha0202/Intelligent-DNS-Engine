#!/bin/bash
# verify-backup.sh BACKUP_DIR  - complete offline verification in an isolated temp dir (no production writes):
#   checksums (every file listed, nothing unlisted), manifest schema, every archive member inspected (no absolute/.. paths, no escaping or chained symlinks,
#   no devices, no setuid/world-writable files, size caps), AdGuardHome.yaml parses, Master hash equals the manifest, the serving revision named in the manifest
#   is really in the backup (a link without its revision is an incomplete recovery set).
set -euo pipefail
umask 077
here=$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")
b=${1:?usage: verify-backup.sh BACKUP_DIR}
[[ -d $b && ! -L $b && -f $b/SHA256SUMS && -f $b/MANIFEST.json ]] || { echo 'not a backup directory' >&2; exit 66; }
python3 "$here/backup_safety.py" check-dir "$b" || exit 65
t=$(mktemp -d); trap 'rm -rf "$t"' EXIT
if [[ -f $b/adguard.tar.gz ]]; then
  python3 "$here/backup_safety.py" extract "$b/adguard.tar.gz" "$t"
  y=$(find "$t" -name AdGuardHome.yaml | sed -n 1p)
  [[ -n $y ]] && python3 -c 'import sys,yaml;d=yaml.safe_load(open(sys.argv[1]));assert d["dns"]["port"]>0;print("AdGuardHome.yaml parses, schema",d.get("schema_version"))' "$y"
fi
read -r want rev < <(python3 -c 'import json,sys;m=json.load(open(sys.argv[1]));print(m.get("master_sha256") or "-",m.get("serving_rev") or "-")' "$b/MANIFEST.json")
for a in revisions master-lkg; do   # master-lkg = archives written by 1.0.0-rc.1/rc.2
  [[ -f $b/$a.tar.gz ]] || continue
  python3 "$here/backup_safety.py" extract "$b/$a.tar.gz" "$t"; break
done
if [[ $want != - ]]; then
  # the SERVING revision's Master (the archive also holds the previous revision, whose Master differs)
  m=; [[ $rev == - ]] || m=$(find "$t" -name master.txt -path "*/$rev/*" | sed -n 1p)
  [[ -n $m ]] || m=$(find "$t" -name master.txt | sed -n 1p)
  [[ -n $m ]] || { echo 'incomplete recovery set: manifest has a Master hash but the backup contains no Master' >&2; exit 1; }
  [[ $(sha256sum "$m" | cut -d' ' -f1) == "$want" ]] && echo 'Master hash matches manifest' || { echo 'Master hash mismatch' >&2; exit 1; }
  if [[ $rev != - && -f $b/revisions.tar.gz ]]; then find "$t" -type d -name "$rev" | grep -q . || { echo "serving revision $rev missing from the backup" >&2; exit 1; }; fi
fi
echo "backup OK: $b"
