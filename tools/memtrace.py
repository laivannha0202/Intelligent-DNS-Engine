#!/usr/bin/env python3
"""Per-stage memory trace for a Master Update on a disposable host (Linux only, read-only /proc sampling, no daemon).
usage: memtrace.py OUT.json [interval_s] [unit_cgroup_path]   (runs until /tmp/memtrace.stop exists)
Every sample records MemAvailable, the update unit's cgroup memory.current and, per process class, RSS+PSS:
  prod_agh (the resident AdGuard Home), stage_agh (staging instance, `-w .../filters/tmp*`), python scripts by name (deduplicate, publish-gate, semantic-gate, gate, ...).
Stage = the script that is running; the summary gives peak RSS/PSS per class, min MemAvailable and peak cgroup memory per stage."""
import json, os, sys, time, glob, re
out = sys.argv[1]; iv = float(sys.argv[2]) if len(sys.argv) > 2 else 0.5
cg = sys.argv[3] if len(sys.argv) > 3 else '/sys/fs/cgroup/system.slice/ide-restest.service'
STAGES = ['deduplicate', 'semdedup', 'publish-gate', 'semantic-gate', 'gate.py', 'confirm-master', 'healthcheck', 'update-blocklists']


def memavail():
    for l in open('/proc/meminfo'):
        if l.startswith('MemAvailable:'):
            return int(l.split()[1]) // 1024


def rd(p):
    try:
        return open(p, 'rb').read().replace(b'\0', b' ').decode('utf8', 'replace')
    except OSError:
        return ''


def classify(pid, cmd):
    if 'AdGuardHome' in cmd:
        return 'stage_agh' if re.search(r'-w \S*filters/', cmd) else 'prod_agh'
    for s in STAGES:
        if s in cmd and ('python' in cmd or s == 'update-blocklists'):
            return s
    return None


def pss(pid):
    for l in rd('/proc/%d/smaps_rollup' % pid).splitlines():
        if l.startswith('Pss:'):
            return int(l.split()[1]) // 1024
    return 0


def rss(pid):
    for l in rd('/proc/%d/status' % pid).splitlines():
        if l.startswith('VmRSS:'):
            return int(l.split()[1]) // 1024
    return 0


rows = []; stop = '/tmp/memtrace.stop'
if os.path.exists(stop):
    os.remove(stop)
while not os.path.exists(stop):
    t = time.time(); cur = {}
    for d in glob.glob('/proc/[0-9]*'):
        pid = int(d[6:]); cmd = rd(d + '/cmdline')
        k = classify(pid, cmd) if cmd else None
        if k:
            r, p = rss(pid), pss(pid)
            a = cur.setdefault(k, [0, 0]); a[0] += r; a[1] += p
    try:
        c = int(open(cg + '/memory.current').read()) // 1048576
    except OSError:
        c = 0
    rows.append({'t': round(t, 2), 'avail': memavail(), 'cg': c, 'p': cur})
    time.sleep(iv)
summ = {}
active = [s for s in STAGES if s != 'update-blocklists']
for r in rows:
    stg = next((s for s in active if s in r['p']), 'other')
    if 'stage_agh' in r['p'] and stg == 'other':
        stg = 'staging'
    e = summ.setdefault(stg, {'samples': 0, 'min_avail': 10**9, 'peak_cgroup': 0, 'peak_rss': {}, 'peak_pss': {}})
    e['samples'] += 1; e['min_avail'] = min(e['min_avail'], r['avail']); e['peak_cgroup'] = max(e['peak_cgroup'], r['cg'])
    for k, (rs, ps) in r['p'].items():
        e['peak_rss'][k] = max(e['peak_rss'].get(k, 0), rs); e['peak_pss'][k] = max(e['peak_pss'].get(k, 0), ps)
json.dump({'interval': iv, 'summary': summ, 'overall_min_avail': min(r['avail'] for r in rows), 'overall_peak_cgroup': max(r['cg'] for r in rows), 'samples': rows}, open(out, 'w'))
print(json.dumps({'overall_min_avail_MiB': min(r['avail'] for r in rows), 'overall_peak_cgroup_MiB': max(r['cg'] for r in rows), 'stages': summ}, indent=1))
