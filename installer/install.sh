#!/bin/bash
# Intelligent-DNS-Engine installer. Idempotent. Never overwrites an existing AdGuard Home without --migrate.
# Usage: sudo bash installer/install.sh [options]
#   --profile lite|balanced|performance   (default: chosen from RAM)      --vietnam   add the Vietnam overlay
#   --prefix DIR (/opt/intelligent-dns-engine)   --agh-dir DIR (/opt/AdGuardHome)
#   --listen-ip IP (127.0.0.1)   --allow-client CIDR (repeatable; REQUIRED for a non-loopback listen IP)
#   --tls-host NAME --tls-cert FILE --tls-key FILE      (optional DoH/DoT/DoQ; certificate is yours, never shipped)
#   --doh                                                (serve DoH on the listen address; NOTE the admin web UI shares that HTTPS listener: restrict port 443 with your firewall)
#   --upstream URL (repeatable; default tls://dns.google + https://dns.google/dns-query; env IDE_UPSTREAMS = space-separated list)  e.g. IP-literal tls://8.8.8.8 on networks that hijack or block names/port 53
#   --nextdns-id ID                                      (optional YouTube/Reddit relay module)
#   --admin-bind HOST:PORT (127.0.0.1:3000)  --skip-bootstrap  --no-agh-install  --migrate  --repair
#   --dry-run  -y|--non-interactive  --destdir DIR (stage into DIR; no systemctl, for packaging/tests)
#   -i|--interactive   guided wizard (profile, overlay, who may query, encrypted DNS, relay, plan, confirmation); starts by itself when run on a terminal without arguments
set -euo pipefail
umask 022
SRC=$(cd "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")/.." && pwd)
ups=(); profile=; vietnam=0; prefix=/opt/intelligent-dns-engine; agh=/opt/AdGuardHome; listen=127.0.0.1; allow=(); tlshost=; tlscert=; tlskey=
nextdns=; adminbind=127.0.0.1:3000; skipboot=0; noagh=0; migrate=0; repair=0; dry=0; yes=0; destdir=; interactive=0; doh=0; argc=$#
while [[ $# -gt 0 ]]; do
  case $1 in
    --profile) profile=${2:?}; shift;; --vietnam) vietnam=1;; --prefix) prefix=${2:?}; shift;; --agh-dir) agh=${2:?}; shift;;
    --listen-ip) listen=${2:?}; shift;; --allow-client) allow+=("${2:?}"); shift;; --tls-host) tlshost=${2:?}; shift;;
    --tls-cert) tlscert=${2:?}; shift;; --tls-key) tlskey=${2:?}; shift;; --nextdns-id) nextdns=${2:?}; shift;; --upstream) ups+=("${2:?}"); shift;;
    --admin-bind) adminbind=${2:?}; shift;; --skip-bootstrap) skipboot=1;; --no-agh-install) noagh=1;; --migrate) migrate=1;;
    --repair) repair=1;; --doh) doh=1;; -i|--interactive) interactive=1;; --dry-run) dry=1;; -y|--non-interactive) yes=1;; --destdir) destdir=${2:?}; shift;;
    -h|--help) sed -n '2,15p' "${BASH_SOURCE[0]}"; exit 0;; *) echo "unknown option $1" >&2; exit 64;;
  esac; shift
done
[[ $argc == 0 && -t 0 && -t 1 ]] && interactive=1
(( ${#ups[@]} )) || read -r -a ups <<<"${IDE_UPSTREAMS:-}"
for u in "${ups[@]}"; do [[ $u =~ ^((tls|https|quic|tcp|udp)://)?[][A-Za-z0-9._:/#-]+$ ]] || { echo "bad --upstream $u" >&2; exit 64; }; done
ask(){ local a; printf '%s%s: ' "$1" "${2:+ [$2]}" >&2; read -r a || a=; REPLY_=${a:-${2:-}}; }
yn(){ ask "$1 (y/n)" "${2:-n}"; [[ $REPLY_ == [yY]* ]]; }
wizard(){
  local mem cpus free os sug a n=0 det
  mem=$(awk '/MemTotal:/{print int($2/1024)}' /proc/meminfo); cpus=$(nproc); free=$(df -Pm / | awk 'END{print int($4/1024)}'); os=$(. /etc/os-release 2>/dev/null; echo "${PRETTY_NAME:-unknown}")
  if (( mem < 1500 )); then sug=lite; elif (( mem < 4000 )); then sug=balanced; else sug=performance; fi
  echo >&2; echo "Intelligent-DNS-Engine $(cat "$SRC/VERSION") guided installation" >&2
  echo "Detected: $os, $(uname -m), ${cpus} CPU, ${mem} MiB RAM, ${free} GiB free; suggested profile: $sug" >&2; echo >&2
  while :; do ask 'Profile (lite = under 1.5 GiB RAM, balanced, performance)' "${profile:-$sug}"; [[ $REPLY_ =~ ^(lite|balanced|performance)$ ]] && { profile=$REPLY_; break; }; echo 'choose lite, balanced or performance' >&2; (( ++n > 3 )) && exit 64; done
  yn 'Add the Vietnam overlay (ABPVN list + exclusions for Vietnamese services)?' n && vietnam=1 || vietnam=0
  echo >&2; echo 'Who may send DNS queries to this server?' >&2
  echo '  1) only this machine (safest; good for a first test)' >&2
  echo '  2) other devices: your own network ranges only (never open to the Internet)' >&2
  ask 'Choice' 1
  if [[ $REPLY_ == 2 ]]; then
    det=$(ip -4 -o route get 1.1.1.1 2>/dev/null | sed -n 's/.* src \([0-9.]*\).*/\1/p')
    ask 'Address to listen on' "${det:-}"; listen=$REPLY_
    allow=(); n=0
    while (( ${#allow[@]} == 0 )); do
      ask 'Allowed client networks, comma separated (CIDR, e.g. your home/VPN range)'; local c; for c in ${REPLY_//,/ }; do allow+=("$c"); done
      (( ${#allow[@]} == 0 )) && { echo 'at least one network is required (the installer never creates an open resolver)' >&2; (( ++n > 3 )) && exit 64; }
    done
  fi
  echo >&2
  if yn 'Enable encrypted DNS (DoH, DoT, DoQ)? Needs your own TLS certificate for a hostname that points to this server' n; then
    ask 'TLS hostname'; tlshost=$REPLY_; ask 'Certificate (fullchain) file'; tlscert=$REPLY_; ask 'Private key file'; tlskey=$REPLY_
    if [[ $listen != 127.0.0.1 && $listen != ::1 ]]; then yn 'Also serve DoH on 443? (DoT and DoQ are always on; DoH makes the admin web UI reachable on the same address, so restrict port 443 in your firewall)' n && doh=1; fi
  fi
  yn 'Use the optional NextDNS relay for selected YouTube/Reddit hosts?' n && { ask 'NextDNS profile ID'; nextdns=$REPLY_; }
  echo >&2; echo '---------------- installation plan ----------------' >&2
  { echo "  profile:        $profile$( ((vietnam)) && echo ' + Vietnam overlay')"
    echo "  install into:   $prefix (engine), $agh (AdGuard Home $(. "$SRC/installer/versions.env"; echo "$AGH_VERSION"))"
    echo "  DNS listens on: $listen:53; allowed clients: ${allow[*]:-this machine only}"
    echo "  encrypted DNS:  ${tlshost:-no}${tlshost:+ (DoT + DoQ on port 853$( ((doh)) && echo ", DoH on 443") with $tlscert)}"
    echo "  NextDNS relay:  $([[ -n $nextdns ]] && echo yes || echo no)"
    echo "  admin UI:       $adminbind (reach it with an SSH tunnel; random password saved in /root/.ide-admin-credentials)"
    echo "  changes:        systemd units + timers, /etc/ide/ide.conf, AdGuard Home config; first Master build takes several minutes"; } >&2
  echo '---------------------------------------------------' >&2
  if (( dry )); then echo '(dry-run: nothing will be changed)' >&2; else yn 'Proceed with the installation?' n || { echo 'cancelled' >&2; exit 1; }; fi
  yes=1
}
(( interactive )) && wizard
if [[ -n $tlshost$tlscert$tlskey ]]; then
  [[ -n $tlshost && -n $tlscert && -n $tlskey ]] || { echo '--tls-host, --tls-cert and --tls-key must be given together' >&2; exit 64; }
  [[ $dry == 1 || ( -r $tlscert && -r $tlskey ) ]] || { echo "certificate or key not readable: $tlscert / $tlskey" >&2; exit 64; }
fi
if (( doh )) && [[ -z $tlshost ]]; then echo '--doh needs --tls-host, --tls-cert and --tls-key' >&2; exit 64; fi
[[ $profile =~ ^(|lite|balanced|performance)$ ]] || { echo 'bad --profile' >&2; exit 64; }
[[ $nextdns =~ ^[A-Za-z0-9]{0,32}$ ]] || { echo 'bad --nextdns-id' >&2; exit 64; }
[[ $listen =~ ^[0-9a-fA-F:.]+$ ]] || { echo 'bad --listen-ip' >&2; exit 64; }
for c in "${allow[@]}"; do [[ $c =~ ^[0-9a-fA-F:.]+(/[0-9]{1,3})?$ ]] || { echo "bad --allow-client $c" >&2; exit 64; }; done
if [[ $listen != 127.0.0.1 && $listen != ::1 && ${#allow[@]} == 0 ]]; then echo "refusing: --listen-ip $listen needs --allow-client CIDR (no open resolvers by default)" >&2; exit 64; fi
(( doh )) && [[ $adminbind == 127.0.0.1:3000 && $listen != 127.0.0.1 && $listen != ::1 ]] && adminbind=$listen:3000
[[ $dry == 1 || $EUID == 0 || -n $destdir ]] || { echo 'run as root (sudo), or use --dry-run' >&2; exit 77; }
D=$destdir; P=$D$prefix; A=$D$agh; ETC=$D/etc; SD=$ETC/systemd/system
LOG=${D}/var/log/ide-install.log; [[ $dry == 1 ]] && LOG=/dev/null
[[ $dry == 1 ]] || { mkdir -p "$(dirname "$LOG")"; exec > >(tee -a "$LOG") 2>&1; }
say(){ echo "[ide-install] $*"; }
UNDO=()
fail_at(){ if [[ ${IDE_TEST_FAIL_AT:-} == "$1" ]]; then echo "test failure injected at $1" >&2; return 1; fi; }   # used only by tests/installer_test.sh and tools/integration-test.sh
run(){ if (( dry )); then echo "  DRY-RUN: $*"; else "$@"; fi; }
undo(){ UNDO+=("$1"); }
rollback(){ local rc=$?; trap - ERR; say "FAILED (exit $rc); rolling back changes made by this run"; for ((i=${#UNDO[@]}-1;i>=0;i--)); do eval "${UNDO[$i]}" || true; done; say "rollback complete; log: $LOG"; exit "$rc"; }
(( dry )) || trap rollback ERR

# 1 preflight
keep_conf=0
if (( repair && ! migrate )) && [[ -s $ETC/ide/ide.conf && -f $A/AdGuardHome.yaml ]]; then
  if ! grep -Fxq "IDE_HOME=$prefix" "$ETC/ide/ide.conf" || ! grep -Fxq "AGH_DIR=$agh" "$ETC/ide/ide.conf"; then
    say "repair paths do not match ide.conf"; exit 64
  fi
  keep_conf=1
fi
say "preflight"; bash "$SRC/installer/preflight.sh" --listen-ip "$listen" --agh-dir "$agh" --prefix "$prefix" ${destdir:+--no-systemd-check} | tee /tmp/ide-preflight.$$ || { [[ $dry == 1 ]] || { rm -f /tmp/ide-preflight.$$; exit 1; }; }
arch=$(sed -n 's/^ARCH=//p' /tmp/ide-preflight.$$); memmb=$(sed -n 's/^MEM_TOTAL_MB=\([0-9]*\).*/\1/p' /tmp/ide-preflight.$$); rm -f /tmp/ide-preflight.$$
if [[ -z $profile ]]; then if (( memmb < 1500 )); then profile=lite; elif (( memmb < 4000 )); then profile=balanced; else profile=performance; fi; say "profile chosen from RAM (${memmb} MiB): $profile"; fi
# 2 existing installation detection
if [[ -e $P/VERSION && $repair == 0 ]]; then
  if [[ $(cat "$P/VERSION") == "$(cat "$SRC/VERSION")" ]]; then say "version $(cat "$P/VERSION") already installed; nothing to do (use --repair to re-apply files)"; exit 0; fi
  say "an older installation exists ($(cat "$P/VERSION")): use installer/upgrade.sh"; exit 1
fi
if [[ ( -e $A/AdGuardHome.yaml || -x $A/AdGuardHome ) && $migrate == 0 && $repair == 0 ]]; then
  say "an AdGuard Home installation already exists at $agh. Refusing to overwrite. Use installer/migrate.sh (backs up first) or pass --migrate."; exit 1
fi
if (( ! dry && ! yes )); then read -r -p "Install profile=$profile vietnam=$vietnam listen=$listen into $prefix and $agh ? [y/N] " a; [[ $a == y || $a == Y ]] || exit 1; fi

# 3 dependencies
need=(); for c in curl:curl dig:dnsutils openssl:openssl python3:python3 flock:util-linux; do command -v "${c%%:*}" >/dev/null || need+=("${c##*:}"); done
python3 -c 'import yaml' 2>/dev/null || need+=(python3-yaml)
python3 -c 'import bcrypt' 2>/dev/null || command -v htpasswd >/dev/null || need+=(apache2-utils)
if (( ${#need[@]} )); then say "installing packages: ${need[*]}"; [[ -z $destdir ]] && run env DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends "${need[@]}" || say "skipped package install (destdir/dry-run)"; fi

# 4 AdGuard Home binary (pinned, checksum verified)
. "$SRC/installer/versions.env"
if (( ! noagh )) && [[ ! -x $A/AdGuardHome ]]; then
  say "downloading AdGuard Home $AGH_VERSION linux_$arch"
  if (( dry )); then echo "  DRY-RUN: download + sha256 verify $AGH_URL_BASE/$AGH_VERSION/AdGuardHome_linux_$arch.tar.gz"; else
    tmp=$(mktemp -d); undo "rm -rf '$tmp'"
    curl --proto '=https' --tlsv1.2 -fsSL --max-time 300 -o "$tmp/agh.tgz" "$AGH_URL_BASE/$AGH_VERSION/AdGuardHome_linux_$arch.tar.gz"
    curl --proto '=https' --tlsv1.2 -fsSL --max-time 60 -o "$tmp/checksums.txt" "$AGH_URL_BASE/$AGH_VERSION/checksums.txt"
    want=$(awk -v f="./AdGuardHome_linux_$arch.tar.gz" '$2==f{print $1}' "$tmp/checksums.txt"); have=$(sha256sum "$tmp/agh.tgz" | cut -d' ' -f1)
    [[ -n $want && $want == "$have" ]] || { echo "checksum mismatch for AdGuard Home download" >&2; exit 1; }
    mkdir -p "$A"; undo "rm -rf '$A'"; tar -xzf "$tmp/agh.tgz" -C "$tmp"; install -m755 "$tmp/AdGuardHome/AdGuardHome" "$A/AdGuardHome"; cp "$tmp/AdGuardHome/LICENSE.txt" "$A/" 2>/dev/null || true
  fi
fi

# 5 engine files (never overwrite operator state/config that already exists)
say "installing engine into $prefix"
run install -d -m755 "$P" "$P/scripts"; run install -d -m700 "$P/filters" "$P/logs" "$P/reports" "$P/staging" "$P/config" "$P/config/p2" "$P/config/quality"
(( dry )) || undo "rm -rf '$P'"
for f in "$SRC"/engine/*; do [[ -f $f ]] || continue; run install -m755 "$f" "$P/scripts/$(basename "$f")"; done
run install -m644 "$SRC/VERSION" "$P/VERSION"
[[ -n $destdir ]] || run ln -sfn "$prefix/scripts/ide" /usr/local/bin/ide
for f in "$SRC"/config/*.json "$SRC"/config/*.txt "$SRC"/config/p2/*.tsv; do
  [[ -f $f ]] || continue; rel=${f#"$SRC/config/"}; [[ -e $P/config/$rel ]] || run install -m600 "$f" "$P/config/$rel"
done
if (( vietnam )); then
  say "applying Vietnam overlay"
  if (( ! dry )); then
    python3 - "$P/config/sources.json" "$SRC/profiles/vietnam.sources.json" <<'PY'
import json,sys
a=json.load(open(sys.argv[1]));a.update(json.load(open(sys.argv[2])));json.dump(a,open(sys.argv[1],'w'),indent=1)
PY
    grep -vxFf "$P/config/p3-exclude.txt" "$SRC/profiles/vietnam.exclude.txt" >>"$P/config/p3-exclude.txt" || true
  fi
fi
(( dry )) || sha256sum "$P/config/sources.json" >"$P/config/p2/source-manifest.sha"
# Tranco ranking: used to avoid auto-blocking top-ranked sites themselves (data downloaded, not redistributed)
if [[ ! -s $P/config/top20k.txt ]]; then
  say "downloading Tranco top list"
  if (( dry )); then echo "  DRY-RUN: fetch https://tranco-list.eu/top-1m.csv.zip -> top 20000"; else
    t=$(mktemp -d); curl --proto '=https' --tlsv1.2 -fsSL --max-time 120 --max-filesize 30000000 -o "$t/t.zip" https://tranco-list.eu/top-1m.csv.zip
    python3 - "$t/t.zip" "$P/config/top20k.txt" <<'PY'
import sys,zipfile
z=zipfile.ZipFile(sys.argv[1]);n=z.namelist()[0];assert z.getinfo(n).file_size<80*1024*1024
rows=[]
with z.open(n) as f:
    for line in f:
        rows.append(line.decode().strip())
        if len(rows)>=20000:break
assert len(rows)==20000 and all(',' in r for r in rows)
open(sys.argv[2],'w').write('\n'.join(rows)+'\n')
PY
    chmod 600 "$P/config/top20k.txt"; rm -rf "$t"
  fi
fi

# Public Suffix List (MPL-2.0 data, downloaded not redistributed): registrable-domain logic for query-log intelligence
if [[ ! -s $P/config/psl.dat ]]; then
  say "downloading Public Suffix List"
  if (( dry )); then echo "  DRY-RUN: fetch https://publicsuffix.org/list/public_suffix_list.dat"; else
    curl --proto '=https' --tlsv1.2 -fsSL --max-time 60 --max-filesize 5000000 -o "$P/config/psl.dat.tmp" https://publicsuffix.org/list/public_suffix_list.dat
    [[ $(wc -l <"$P/config/psl.dat.tmp") -gt 5000 ]] && mv "$P/config/psl.dat.tmp" "$P/config/psl.dat" && chmod 600 "$P/config/psl.dat" || { rm -f "$P/config/psl.dat.tmp"; say "PSL download looked invalid; using built-in heuristic"; }
  fi
fi

fail_at engine
# 6 configuration file (/etc/ide/ide.conf): host values live here, nowhere else
if (( keep_conf )); then
  say "keeping existing $ETC/ide/ide.conf with AdGuardHome.yaml"
elif (( ! dry )); then
  say "writing $ETC/ide/ide.conf"
  iface=$(ip -o route get 1.1.1.1 2>/dev/null | sed -n 's/.* dev \([^ ]*\).*/\1/p' || true)
  install -d -m755 "$ETC/ide"
  if [[ -e $ETC/ide/ide.conf ]]; then cb=$ETC/ide/ide.conf.bak.$(date +%s); cp -p "$ETC/ide/ide.conf" "$cb"; undo "mv -f '$cb' '$ETC/ide/ide.conf'"; else undo "rm -f '$ETC/ide/ide.conf'"; fi
  { echo "# Intelligent-DNS-Engine host configuration (generated $(date -u +%FT%TZ)); edit, then run: ide doctor"
    echo "IDE_HOME=$prefix"; echo "AGH_DIR=$agh"; echo "IDE_DNS_ADDR=$listen"; echo "IDE_IFACE=$iface"; echo "IDE_TLS_HOST=$tlshost"; echo "IDE_DOH=$( [[ $doh == 1 || $listen == 127.0.0.1 || $listen == ::1 ]] && echo 1 || echo 0 )"
    echo "IDE_NEXTDNS_ID=$nextdns"; echo "IDE_BACKUP_DIR=/var/backups/ide"; cat "$SRC/profiles/$profile.conf"; (( vietnam )) && cat "$SRC/profiles/vietnam.conf"; } >"$ETC/ide/ide.conf.new"
  chmod 640 "$ETC/ide/ide.conf.new"; mv -f "$ETC/ide/ide.conf.new" "$ETC/ide/ide.conf"
fi
set -a; [[ $dry == 1 ]] || . "$ETC/ide/ide.conf"; set +a

# 7 AdGuardHome.yaml
if [[ ! -f $A/AdGuardHome.yaml || $migrate == 1 ]]; then
  say "rendering AdGuardHome.yaml (admin UI bound to $adminbind; no open resolver)"
  if (( dry )); then echo "  DRY-RUN: generate random admin password, bcrypt, render_config.py"; else
    if [[ -f $A/AdGuardHome.yaml ]]; then yb=$A/AdGuardHome.yaml.bak.$(date +%s); cp -p "$A/AdGuardHome.yaml" "$yb"; undo "mv -f '$yb' '$A/AdGuardHome.yaml'"; else undo "rm -f '$A/AdGuardHome.yaml'"; fi
    undo "rm -f '${D}/root/.ide-admin-credentials'"
    pw=$(head -c 24 /dev/urandom | base64 | tr -d '/+=' | head -c 20)
    if [[ -n $destdir ]]; then hash='$2y$10$stagedinstallplaceholderhashxxxxxxxxxxxxxxxxxxxxxxxxxxxxx'; pw=staged-install-no-login  # packaging/test only: replaced on the real host
    elif python3 -c 'import bcrypt' 2>/dev/null; then hash=$(python3 -c 'import bcrypt,sys;print(bcrypt.hashpw(sys.argv[1].encode(),bcrypt.gensalt(10)).decode())' "$pw"); else hash=$(htpasswd -nbB -C 10 x "$pw" | cut -d: -f2); fi
    cred=${D}/root/.ide-admin-credentials; mkdir -p "$(dirname "$cred")"; ( umask 077; printf 'user=admin\npassword=%s\nadmin_ui=%s\n' "$pw" "$adminbind" >"$cred" ); unset pw
    args=(--out "$A/AdGuardHome.yaml" --agh-dir "$agh" --listen-ip "$listen" --password-hash "$hash" --admin-bind "$adminbind" --cache-size "${AGH_CACHE_SIZE:-33554432}")
    for c in "${allow[@]}"; do args+=(--allow-client "$c"); done
    [[ -n $tlshost ]] && args+=(--tls-host "$tlshost" --tls-cert "$tlscert" --tls-key "$tlskey"); (( doh )) && args+=(--doh); for u in "${ups[@]}"; do args+=(--upstream "$u"); done; [[ -n $nextdns ]] && args+=(--nextdns-id "$nextdns")
    [[ -d $A ]] || undo "rmdir '$A/userfilters' '$A/data/filters' '$A/data' '$A' 2>/dev/null"
    mkdir -p "$A/userfilters" "$A/data/filters"; chmod 700 "$A/userfilters" "$A/data"
    python3 "$SRC/installer/render_config.py" "${args[@]}"; unset hash
    say "admin credentials written to $cred (mode 0600); the UI listens on $adminbind only"
  fi
fi

fail_at yaml
# 8 first Master (before AdGuard Home first starts => no restart ever needed)
if (( skipboot )); then say "bootstrap skipped (run: ide bootstrap)"; else
  say "bootstrap: first Master build (several minutes, sequential, memory-guarded)"
  if (( dry )); then echo "  DRY-RUN: $prefix/scripts/bootstrap.sh"; elif [[ -z $destdir ]]; then IDE_CONF=$ETC/ide/ide.conf "$P/scripts/bootstrap.sh"; else say "destdir mode: bootstrap not run"; fi
fi

fail_at units
# 9 systemd units + timers
say "installing systemd units"
if (( dry )); then echo "  DRY-RUN: render ide-*.service/.timer and AdGuardHome.service into $SD"; else
  install -d -m755 "$SD"
  skip=(); [[ $migrate == 1 && -f $SD/AdGuardHome.service ]] && skip=(--skip AdGuardHome.service.in)
  mapfile -t units < <(python3 "$SRC/installer/render_units.py" --src "$SRC/systemd" --out "$SD" --conf "$ETC/ide/ide.conf" --ide-home "$prefix" --agh-dir "$agh" "${skip[@]}")
  for u in "${units[@]}"; do undo "rm -f '$SD/$u'"; done
  if [[ -z $destdir ]]; then
    systemctl daemon-reload
    systemctl enable --now AdGuardHome.service
    for t in health master-update qlog-intel source-watch discover quality retention backup relay-health report; do systemctl enable --now "ide-$t.timer"; done
  else say "destdir mode: units rendered only"; fi
fi

# 10 verify
if (( ! dry )) && [[ -z $destdir ]]; then
  sleep 5; if "$P/scripts/healthcheck.sh" >/dev/null 2>&1; then say "healthcheck OK"; else say "healthcheck did not pass yet (AdGuard Home may still be loading rules): run 'ide doctor'"; fi
fi
trap - ERR
if (( dry )); then say "dry-run complete: nothing was changed"; exit 0; fi
cat <<MSG

Installed Intelligent-DNS-Engine $(cat "$SRC/VERSION") (profile $profile).
  Status:        ide status | ide doctor          Timers: systemctl list-timers 'ide-*'
  Admin login:   see ${D}/root/.ide-admin-credentials (change the password after first login). Reach the UI via: ssh -L 3000:127.0.0.1:3000 you@host
  DNS listens:   $listen:53  (clients allowed: ${allow[*]:-loopback only})
  Install log:   $LOG
MSG
