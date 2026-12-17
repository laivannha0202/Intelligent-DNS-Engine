#!/bin/bash
set -euo pipefail
umask 077
. "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")/ide-env.sh"; cd "$IDE_HOME"
if [[ -z ${IDE_LOCK_HELD:-} ]]; then exec 8>>update.lock; flock -n 8 || exit 75; fi
[[ $# == 0 || ( $# == 1 && $1 == --dry-run ) ]] || exit 64
if [[ -L filters/pending ]]; then echo 'Pending native refresh; skip'; exit 0; fi
[[ -f config/p2/live && -L filters/serving ]]
sha256sum --quiet -c config/p2/source-manifest.sha
awk '/MemAvailable:/ {exit ($2<335872)}' /proc/meminfo || exit 75
[ $(df -Pm . | awk 'END{print $4}') -gt 1024 ]
target=$AGH_DIR/userfilters/validated.txt
cmp "$target" filters/serving/master.txt
cmp "$target" $AGH_DIR/data/filters/1900000001.txt
scripts/healthcheck.sh
stage=$(mktemp -d filters/rev.XXXXXXXX)
cleanup(){
 if [[ -s $stage/QUARANTINE_RULES.csv ]] && (( $(wc -l < "$stage/QUARANTINE_RULES.csv") > 1 )); then cp "$stage/QUARANTINE_RULES.csv" reports/last-rejected.csv; fi
 if [[ ! -L filters/pending || ! $stage -ef filters/pending ]]; then rm -rf -- "$stage"; fi
}
trap cleanup EXIT
rc=0; python3 scripts/deduplicate.py "$stage" download || rc=$?
if [[ $rc == 75 ]]; then exit 75; fi
if [[ $rc != 0 && $rc != 3 ]] && python3 scripts/quarantine-discovered.py; then
 echo 'Retrying after quarantining auto-promoted sources'; find "$stage" -mindepth 1 -delete
 rc=0; python3 scripts/deduplicate.py "$stage" download || rc=$?
fi
if [[ $rc == 3 ]]; then   # nothing to build or reload, but the check results (ETag, last checked, failure/backoff state) must still be saved, atomically
 echo 'No source changed; nothing reloaded'
 install -m600 "$stage/fetch-state.json" config/fetch-state.json.new && mv -f config/fetch-state.json.new config/fetch-state.json
 exit 0
fi
[[ $rc == 0 ]] || exit $rc
cat "$stage"/C/master-{ads,security,vietnam}.txt >"$stage/master.txt"
python3 scripts/publish-gate.py "$stage"
if [[ -f $stage/semantic/master.pre.txt ]]; then
 python3 scripts/semantic-gate.py "$stage/semantic/master.pre.txt" "$stage/master.txt" "$stage/semantic/SEMANTIC_REMOVED.csv" "$stage/semantic/GATE.json"
 rm -rf "$stage/semantic/pre" "$stage/semantic/post" "$stage/semantic/master.pre.txt"
fi
unshare -n sh -ec 'ip link set lo up; exec python3 scripts/gate.py "$1" "$1" daily' sh "$stage"
(cd "$stage"; sha256sum */*.txt *.csv *.json master.txt PASS >SHA256SUMS; sha256sum --quiet -c SHA256SUMS; echo "$(cat PASS)  master.txt" | sha256sum --quiet -c -)
scripts/healthcheck.sh
awk '/MemAvailable:/ {exit ($2<320000)}' /proc/meminfo || exit 75
[[ $# == 0 ]] || exit 0
if cmp -s "$stage/master.txt" "$target"; then echo 'Rules unchanged after normalization'; install -m600 "$stage/fetch-state.json" config/fetch-state.json.new && mv -f config/fetch-state.json.new config/fetch-state.json; exit 0; fi
cmp "$target" filters/serving/master.txt
# Measure the known serving revision, never the candidate under review.
if [[ ! -s benchmarks/p2/before.json ]]; then
 python3 scripts/acceptance.py before
 awk '/MemAvailable:/ {exit ($2<320000)}' /proc/meminfo || exit 75
fi
install -m600 "$stage/master.txt" "$target.new"
ln -s "$(basename "$stage")" filters/pending
mv -Tf "$target.new" "$target"
echo 'Published local file; awaiting native reader confirmation'
