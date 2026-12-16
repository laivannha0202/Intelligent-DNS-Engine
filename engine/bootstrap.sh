#!/bin/bash
# bootstrap.sh - first Master build for a NEW installation (before AdGuard Home is started for the first time).
# Same gates as the daily updater: staged download -> exact+semantic dedup -> differential semantic gate -> full equivalence/regression gate
# (isolated AdGuard Home instances, one at a time) -> checksums -> seed serving/previous/current and the two files AdGuard reads.
set -euo pipefail
umask 077
. "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")/ide-env.sh"; cd "$IDE_HOME" || exit 1
if [[ -z ${IDE_LOCK_HELD:-} ]]; then exec 8>>update.lock; flock -n 8 || exit 75; fi
[[ -L filters/serving ]] && { echo 'already bootstrapped (filters/serving exists)'; exit 0; }
systemctl is-active --quiet AdGuardHome 2>/dev/null && { echo 'AdGuardHome is running: use ide update, not bootstrap' >&2; exit 1; }
python3 scripts/governor.py --quiet || { echo 'not enough free resources for the first build; retry later' >&2; exit 75; }
mkdir -p filters reports logs staging "$AGH_DIR/userfilters" "$AGH_DIR/data/filters"; [[ -e $AGH_DIR/data/querylog.json ]] || install -m600 /dev/null "$AGH_DIR/data/querylog.json"
[[ -s config/top20k.txt ]] || { echo 'config/top20k.txt missing (installer downloads the Tranco list)' >&2; exit 1; }
stage=$(mktemp -d filters/rev.XXXXXXXX); ok=0; trap '(( ok )) || rm -rf -- "$stage"' EXIT
python3 scripts/deduplicate.py "$stage" download
cat "$stage"/C/master-{ads,security,vietnam}.txt >"$stage/master.txt"
if [[ -f $stage/semantic/master.pre.txt ]]; then
  python3 scripts/semantic-gate.py "$stage/semantic/master.pre.txt" "$stage/master.txt" "$stage/semantic/SEMANTIC_REMOVED.csv" "$stage/semantic/GATE.json"
  rm -rf "$stage/semantic/pre" "$stage/semantic/post" "$stage/semantic/master.pre.txt"
fi
python3 scripts/gate.py "$stage" "$stage" initial
( cd "$stage"; sha256sum ./*/*.txt ./*.csv ./*.json master.txt PASS >SHA256SUMS; sha256sum --quiet -c SHA256SUMS )
rev=$(basename "$stage")
for l in serving previous current; do ln -sfn "$rev" "filters/.swap" && mv -Tf filters/.swap "filters/$l"; done
install -m600 "$stage/master.txt" "$AGH_DIR/userfilters/validated.txt"
install -m600 "$stage/master.txt" "$AGH_DIR/data/filters/1900000001.txt"
mkdir -p config/p2; touch config/p2/live; sha256sum config/sources.json >config/p2/source-manifest.sha
[[ -s $stage/fetch-state.json ]] && install -m600 "$stage/fetch-state.json" config/fetch-state.json
# shellcheck disable=SC2034  # read by the EXIT trap
ok=1; echo "bootstrap complete: $(wc -l <"$stage/master.txt") rules, revision $rev"
