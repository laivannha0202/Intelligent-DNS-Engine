#!/bin/bash
# Local CI: runs every check the (optional) GitHub workflows run, plus Linux behaviour tests, on this machine. Zero cost, no network service needed
# except the data downloads of tests/installer_test.sh.
#   tools/local-ci.sh [--strict] [--skip-network] [--only STEP[,STEP]] [--log-dir DIR]
# Result: LOCAL CI PASS (no step failed; with --strict also no step skipped) or LOCAL CI FAIL. Exit code 0/1.
# Logs: <log-dir>/<step>.log, results.tsv, result.json, SUMMARY.md with commit SHA, tree state, OS, tool versions.
set -uo pipefail
cd "$(dirname "$(readlink -f "$0")")/.." || exit 1
strict=0; nonet=0; only=; logdir=
while [[ $# -gt 0 ]]; do case $1 in --strict) strict=1;; --skip-network) nonet=1;; --only) only=${2:?}; shift;; --log-dir) logdir=${2:?}; shift;; *) echo "unknown option $1" >&2; exit 64;; esac; shift; done
PY=$(command -v python3 || command -v python); [[ -n $PY ]] || { echo 'python not found' >&2; exit 2; }
ts=$(date -u +%Y%m%dT%H%M%SZ); logdir=${logdir:-ci-logs/$ts}; mkdir -p "$logdir"; : > "$logdir/results.tsv"
sha=$(git rev-parse HEAD 2>/dev/null || echo unknown); dirty=$([[ -n $(git status --porcelain 2>/dev/null) ]] && echo dirty || echo clean)
ver() { "$@" 2>&1 | head -1; }
{
 echo "# Local CI run $ts"; echo
 echo "- commit: \`$sha\` (working tree: $dirty)"; echo "- version file: $(cat VERSION)"
 echo "- host: $(uname -srm); $(. /etc/os-release 2>/dev/null; echo "${PRETTY_NAME:-unknown}")"
 [[ -n ${WSL_DISTRO_NAME:-} ]] && echo "- WSL distro: $WSL_DISTRO_NAME"
 echo "- bash: ${BASH_VERSION}; python: $(ver "$PY" --version); PyYAML: $("$PY" -c 'import yaml;print(yaml.__version__)' 2>/dev/null || echo missing)"
 echo "- shellcheck: $(command -v shellcheck >/dev/null && shellcheck --version | sed -n 2p || echo 'not installed')"
 echo "- gitleaks: $(command -v gitleaks >/dev/null && gitleaks version || echo 'not installed')"
 echo "- actionlint: $(command -v actionlint >/dev/null && actionlint -version | head -1 || echo 'not installed')"
 echo "- cpus: $(nproc 2>/dev/null || echo ?); mem: $(awk '/MemTotal/{printf "%d MiB",$2/1024}' /proc/meminfo 2>/dev/null)"
} > "$logdir/SUMMARY.head"
is_linux=0; [[ $(uname -s) == Linux ]] && is_linux=1
pass=0; failn=0; skipn=0
step() { # name, requires (any|linux|net|tool:NAME), command...
  local name=$1 req=$2; shift 2
  [[ -n $only && ,$only, != *",$name,"* ]] && return
  local why=
  case $req in
    linux) (( is_linux )) || why='needs Linux';;
    net) (( nonet )) && why='--skip-network';;
    linuxnet) (( is_linux )) || why='needs Linux'; (( nonet )) && why='--skip-network';;
    tool:*) command -v "${req#tool:}" >/dev/null || why="${req#tool:} not installed";;
  esac
  if [[ -n $why ]]; then echo "SKIP  $name ($why)"; printf '%s\tSKIP\t-\t0\t%s\n' "$name" "$why" >> "$logdir/results.tsv"; skipn=$((skipn+1)); return; fi
  local t0=$SECONDS; "$@" > "$logdir/$name.log" 2>&1; local rc=$?
  local dt=$((SECONDS-t0))
  if (( rc == 0 )); then echo "PASS  $name (${dt}s)"; pass=$((pass+1)); printf '%s\tPASS\t0\t%d\t\n' "$name" "$dt" >> "$logdir/results.tsv"
  else echo "FAIL  $name (exit $rc, ${dt}s) -> $logdir/$name.log"; failn=$((failn+1)); printf '%s\tFAIL\t%d\t%d\t\n' "$name" "$rc" "$dt" >> "$logdir/results.tsv"; fi
}
yaml_check() { "$PY" - <<'PYEOF'
import glob,sys,yaml
n=0
for f in glob.glob('.github/workflows/*.yml')+glob.glob('profiles/*.json')+glob.glob('config/*.json'):
    (yaml.safe_load if f.endswith('.yml') else __import__('json').load)(open(f,encoding='utf-8')); n+=1
print('parsed',n,'files')
PYEOF
}
shell_syntax() { local f; for f in engine/*.sh engine/ide installer/*.sh tests/*.sh tools/*.sh; do bash -n "$f" || return 1; done; }
shellcheck_run() { shellcheck --severity=error engine/*.sh engine/ide installer/*.sh tests/*.sh tools/*.sh && shellcheck --severity=warning engine/ide-run.sh engine/ide-backup.sh engine/restore.sh engine/verify-backup.sh engine/bootstrap.sh engine/ide installer/*.sh tests/sandbox.sh tests/installer_test.sh tools/*.sh; }
secrets_run() {
  "$PY" tools/privacy_scan.py || return 1
  if command -v gitleaks >/dev/null; then gitleaks detect --redact --no-banner -v || return 1; else echo 'gitleaks not installed: history scan not performed'; fi
  if [[ -n ${IDE_PRIVATE_DENYLIST:-} ]]; then "$PY" tools/denylist_scan.py --history || return 1; else echo 'IDE_PRIVATE_DENYLIST not set: private-value scan not performed'; fi
}
release_run() { [[ -d dist ]] && bash tools/verify-release.sh dist; }
step py-compile any "$PY" -m compileall -q engine installer tools tests performance
step unit-tests any "$PY" -m unittest discover -s tests -v
step config-validation any "$PY" tools/validate_config.py
step yaml-validation any yaml_check
step actionlint tool:actionlint actionlint
step shell-syntax any shell_syntax
step shellcheck tool:shellcheck shellcheck_run
step sandbox-behaviour linux bash tests/sandbox.sh
step installer-tests linuxnet bash tests/installer_test.sh
step license-check any "$PY" tools/license_check.py
step secret-scan any secrets_run
[[ -d dist ]] && step release-verify any release_run
{ cat "$logdir/SUMMARY.head"; echo; echo '| step | result | exit | seconds | note |'; echo '|---|---|---|---|---|'; awk -F'\t' '{printf "| %s | %s | %s | %s | %s |\n",$1,$2,$3,$4,$5}' "$logdir/results.tsv"; } > "$logdir/SUMMARY.md"; rm -f "$logdir/SUMMARY.head"
result=PASS; (( failn > 0 )) && result=FAIL; (( strict && skipn > 0 )) && result=FAIL
"$PY" - "$logdir" "$sha" "$dirty" "$result" "$pass" "$failn" "$skipn" "$strict" <<'PYEOF'
import json,sys
d,sha,dirty,res,p,f,s,st=sys.argv[1:9]
rows=[l.rstrip('\n').split('\t') for l in open(d+'/results.tsv')]
json.dump({'result':'LOCAL CI '+res,'commit':sha,'tree':dirty,'strict':st=='1','passed':int(p),'failed':int(f),'skipped':int(s),
 'steps':[{'name':r[0],'result':r[1],'exit':r[2],'seconds':int(r[3]),'note':r[4] if len(r)>4 else ''} for r in rows]},open(d+'/result.json','w'),indent=1)
PYEOF
echo; echo "passed=$pass failed=$failn skipped=$skipn  commit=${sha:0:12} ($dirty)  logs=$logdir"
echo "LOCAL CI $result"
[[ $result == PASS ]]
