#!/bin/bash
# Resource regression on a DISPOSABLE host with a finished install: runs a FULL Master rebuild under the same cgroup limits the production unit uses
# (MemoryHigh/MemoryMax/CPUQuota from /etc/ide/ide.conf) and records peak memory, CPU time, wall time, swap and DNS latency/availability DURING the job.
# A multi-core, 32 GiB WSL host cannot prove behaviour on a 952 MiB VPS: the memory numbers (cgroup peak) are meaningful, the timings are not.
set -uo pipefail
[[ $EUID == 0 && -f /etc/ide-disposable && -f /etc/ide/ide.conf && -d /run/systemd/system ]] || { echo 'needs a disposable root host with a finished install' >&2; exit 78; }
. /etc/ide/ide.conf; P=$IDE_HOME
mem=${LIMIT_UPDATE_MEM:-312M}; cpu=${LIMIT_UPDATE_CPU:-45%}; high=$(( ${mem%M} * 80 / 100 ))M
if [[ -L $P/filters/pending ]]; then   # a previous run left a revision waiting for AdGuard Home's hourly native refresh: drop it (disposable host) so this run can rebuild
  r=$(readlink "$P/filters/pending"); rm -f "$P/filters/pending"; rm -rf "$P/filters/$r"; install -m600 "$P/filters/serving/master.txt" "$AGH_DIR/userfilters/validated.txt"
fi
python3 - <<'PY'
import json
f='/opt/intelligent-dns-engine/config/fetch-state.json'
try:d=json.load(open(f));d.pop('sem',None);json.dump(d,open(f,'w'))
except Exception as e:print('state edit failed',e)
PY
cat >/tmp/dnsprobe.py <<'PY'
import socket,struct,os,time,sys,statistics,json
end=time.time()+float(sys.argv[1]);lat=[];fail=0
names=['example.com','wikipedia.org','github.com','python.org','debian.org','kernel.org']
while time.time()<end and not os.path.exists('/tmp/probe.stop'):
    n=names[len(lat)%len(names)]+'.'
    q=b''.join(bytes([len(p)])+p.encode() for p in n.strip('.').split('.'))+b'\0'
    pkt=os.urandom(2)+b'\x01\x00\x00\x01\x00\x00\x00\x00\x00\x00'+q+struct.pack('!HH',1,1)
    s=socket.socket(socket.AF_INET,socket.SOCK_DGRAM);s.settimeout(2);t=time.perf_counter()
    try:s.sendto(pkt,('127.0.0.1',53));s.recvfrom(2000);lat.append((time.perf_counter()-t)*1000)
    except Exception:fail+=1
    s.close();time.sleep(0.2)
lat.sort();p=lambda x:round(lat[min(len(lat)-1,int(len(lat)*x))],2) if lat else None
print(json.dumps({'n':len(lat),'fail':fail,'median_ms':p(.5),'p95_ms':p(.95),'p99_ms':p(.99)}))
PY
python3 /tmp/dnsprobe.py 20 | sed 's/^/idle   /'
rm -f /tmp/probe.stop /tmp/mempeak; python3 /tmp/dnsprobe.py 900 >/tmp/during.json & probe=$!
swap0=$(awk '/pswpout/{print $2}' /proc/vmstat); t0=$(date +%s)
( peak=0; cg=/sys/fs/cgroup/system.slice/ide-restest.service; while [[ ! -f /tmp/probe.stop ]]; do
    v=$(cat $cg/memory.current 2>/dev/null || echo 0); (( v > peak )) && { peak=$v; echo $peak >/tmp/mempeak; }; p2=$(cat $cg/memory.peak 2>/dev/null || echo 0); (( p2 > peak )) && { peak=$p2; echo $peak >/tmp/mempeak; }; sleep 0.25; done ) & sampler=$!
systemd-run --unit=ide-restest --wait -p Type=oneshot -p MemoryHigh=$high -p MemoryMax=$mem -p CPUQuota=$cpu -p Nice=15 -p TasksMax=48 -p WorkingDirectory=$P \
  "$P/scripts/ide-run.sh" --heavy --lock-wait 60 -- "$P/scripts/update-blocklists.sh" >/tmp/restest.out 2>&1; rc=$?
t1=$(date +%s); touch /tmp/probe.stop; wait $probe 2>/dev/null
peak=$(cat /tmp/mempeak 2>/dev/null || echo 0); wait $sampler 2>/dev/null
cpu=$(sed -n 's/^CPU time consumed: //p' /tmp/restest.out)
echo "job exit=$rc wall=$((t1-t0))s cgroup peak memory=$(( ${peak:-0} / 1048576 )) MiB (limit $mem, high $high) CPU time=$cpu swapouts_during=$(( $(awk '/pswpout/{print $2}' /proc/vmstat) - swap0 )) pages"
tail -3 /tmp/restest.out | sed 's/^/log    /'
systemctl stop ide-restest.service 2>/dev/null; systemctl reset-failed ide-restest.service 2>/dev/null
python3 /tmp/dnsprobe.py 20 >/dev/null
echo "during $(cat /tmp/during.json 2>/dev/null || echo '(probe interrupted)')"
rm -f /tmp/dnsprobe.py /tmp/during.json /tmp/probe.stop /tmp/mempeak
