#!/bin/bash
# preflight.sh [--listen-ip IP] [--agh-dir DIR] [--prefix DIR]  - read-only host assessment. Exit 0 = ok (warnings allowed), 1 = blockers found.
set -uo pipefail
listen=127.0.0.1; agh=/opt/AdGuardHome; prefix=/opt/intelligent-dns-engine; nosysd=0
while [[ $# -gt 0 ]]; do case $1 in --listen-ip) listen=$2; shift;; --agh-dir) agh=$2; shift;; --prefix) prefix=$2; shift;; --no-systemd-check) nosysd=1;; *) echo "unknown option $1" >&2; exit 64;; esac; shift; done
blockers=0; warn(){ echo "WARN   $*"; }; block(){ echo "BLOCK  $*"; blockers=$((blockers+1)); }; ok(){ echo "OK     $*"; }
# OS
. /etc/os-release 2>/dev/null || true
case "${ID:-}:${VERSION_ID:-}" in
  ubuntu:20.04) warn "Ubuntu 20.04 is past standard support; keep only if you cannot upgrade (not recommended for new Internet-facing installs)";;
  ubuntu:22.04|ubuntu:24.04|debian:11|debian:12|debian:13) ok "OS ${PRETTY_NAME:-}";;
  *) warn "OS ${PRETTY_NAME:-unknown} is not in the tested list (Ubuntu 20.04/22.04/24.04, Debian 11-13)";;
esac
# arch
case $(uname -m) in x86_64|amd64) arch=amd64; ok "arch x86_64";; aarch64|arm64) arch=arm64; ok "arch arm64";; armv7l) arch=armv7; warn "armv7 is untested";; *) arch=; block "unsupported CPU $(uname -m)";; esac
echo "ARCH=$arch"
# resources
mem_kb=$(awk '/MemTotal:/{print $2}' /proc/meminfo); avail_kb=$(awk '/MemAvailable:/{print $2}' /proc/meminfo)
echo "MEM_TOTAL_MB=$((mem_kb/1024)) MEM_AVAILABLE_MB=$((avail_kb/1024)) CPUS=$(nproc)"
(( mem_kb >= 700000 )) && ok "RAM $((mem_kb/1024)) MiB" || block "RAM $((mem_kb/1024)) MiB is below 700 MiB (the Master needs ~175 MiB RSS plus build headroom)"
[[ -n $(swapon --noheadings 2>/dev/null) ]] && ok "swap present" || warn "no swap: builds on <1.5 GiB RAM may be killed; add swap or zram"
d=$prefix; while [[ ! -d $d ]]; do d=$(dirname "$d"); done
free_mb=$(df -Pm "$d" | awk 'END{print $4}'); (( free_mb >= 3072 )) && ok "disk free ${free_mb} MiB" || block "disk free ${free_mb} MiB < 3072"
# systemd / cgroup
if [[ -d /run/systemd/system ]]; then ok "systemd $(systemctl --version | head -1 | awk '{print $2}')"; elif (( nosysd )); then warn "systemd not running (staged/packaging mode: units are rendered but not enabled)"; else block "systemd not running"; fi
cg=$(stat -fc %T /sys/fs/cgroup 2>/dev/null); case $cg in cgroup2fs) ok "cgroup v2";; tmpfs) warn "cgroup v1/hybrid: CPUQuota/MemoryMax work; IOWeight is not applied";; *) warn "cgroup type $cg unknown";; esac
# dependencies
for c in curl dig openssl python3 tar flock sha256sum awk; do command -v "$c" >/dev/null && ok "dep $c" || warn "missing $c (installer will apt-get it)"; done
python3 -c 'import yaml' 2>/dev/null && ok "python3-yaml" || warn "missing python3-yaml (installer will apt-get it)"
python3 -c 'import sys;sys.exit(0 if sys.version_info>=(3,8) else 1)' 2>/dev/null && ok "python >= 3.8" || block "python3 >= 3.8 required"
# ports on the intended listen address
ours=0; mp=$(systemctl show AdGuardHome -p MainPID --value 2>/dev/null || true)
[[ -n $mp && $mp != 0 && $(readlink "/proc/$mp/exe" 2>/dev/null) == "$agh/AdGuardHome" ]] && ours=1   # the listener is this installation's own AdGuard Home
check_port(){ local proto=$1 port=$2 line
  # `ss -H -l<proto>n` prints: State Recv-Q Send-Q Local Peer (no Netid column when a single protocol is selected) -> local address is field 4
  line=$(ss -H -l"${proto}"n 2>/dev/null | awk -v p=":$port" -v ip="$listen" '$4 ~ p"$" && ($4 ~ "^"ip":" || $4 ~ "^\\*:" || $4 ~ "^0\\.0\\.0\\.0:" || $4 ~ "^\\[::\\]:") {print $4}' | head -1)
  if [[ -z $line ]]; then ok "${proto}/$port free on $listen"; elif (( ours )); then warn "${proto}/$port held by this installation's AdGuard Home ($line)"; else block "${proto}/$port in use: $line"; fi; }
check_port u 53; check_port t 53
for p in 443 853; do [[ -n $(ss -H -ltn 2>/dev/null | awk -v p=":$p" '$4 ~ p"$"') ]] && warn "tcp/$p in use: DoH/DoT will not start until freed (not required for plain DNS)"; done
[[ -n $(ss -H -ltn 2>/dev/null | awk '$4 ~ /:3000$/') ]] && warn "tcp/3000 in use (admin UI bind)"
# existing installs
[[ -e $prefix/VERSION ]] && warn "existing Intelligent-DNS-Engine $(cat "$prefix/VERSION") at $prefix: use upgrade.sh"
if [[ -x $agh/AdGuardHome || -f $agh/AdGuardHome.yaml ]]; then warn "existing AdGuard Home at $agh: install.sh will refuse to overwrite it without --migrate"; fi
systemctl is-active --quiet AdGuardHome 2>/dev/null && warn "AdGuardHome service already running"
systemctl is-active --quiet systemd-resolved 2>/dev/null && warn "systemd-resolved active (stub listener is on 127.0.0.53, no conflict with a different listen IP)"
echo "BLOCKERS=$blockers"; (( blockers == 0 ))
