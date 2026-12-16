#!/bin/bash
set -euo pipefail
umask 077
. "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")/ide-env.sh"; cd "$IDE_HOME"
d=benchmarks/${1:-before}
[[ $d == benchmarks/before || $d == benchmarks/after ]] || exit 64
exec >"$d/audit-$(date -u +%FT%H%M%S).log" 2>&1
date -u; uname -r; lscpu; uptime; free -m; vmstat 1 3; vmstat -d; df -hT /; du -sh /var/log $AGH_DIR/data/*; ps -eo comm,rss,%cpu --sort=-rss | head -20 || :
cat /proc/pressure/{cpu,io,memory} /proc/interrupts /proc/net/softnet_stat
ip -s link; ip route; ip -6 route; ss -s; ss -lnupt; nstat -az; tc -s qdisc; ethtool -k $IDE_IFACE; cat /sys/class/net/$IDE_IFACE/queues/rx-0/rps_*
sysctl -a 2>/dev/null | grep -E '^net\.(core|ipv4\.(tcp|udp)|netfilter\.nf_conntrack)|^vm.swappiness'
systemctl list-units --type=service --state=running; systemctl list-timers; systemctl show AdGuardHome -p MainPID -p MemoryCurrent -p WorkingDirectory -p FragmentPath -p LimitNOFILE
grep -E 'VmRSS|VmHWM' /proc/$(systemctl show AdGuardHome -p MainPID --value)/status
grep -E 'oom_kill|pswp' /proc/vmstat; journalctl --disk-usage
python3 scripts/queries.py
