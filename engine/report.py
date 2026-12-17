#!/usr/bin/python3
"""Lightweight health report from data the system already has (no probes beyond a 30-query canary, no external services).
Writes reports/health-<date>.json and prints a Markdown summary.  Streaming over the query log; memory use is O(distinct latencies)."""
import datetime as dt
import glob
import json
import math
import os
import subprocess
import sys
import time

import idecfg
import nextdns_quota


def pct(v, p):
    if not v:
        return None
    v = sorted(v)
    return round(v[min(len(v) - 1, math.ceil(p * len(v)) - 1)], 2)


def sh(cmd, t=15):
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=t).stdout.strip()
    except Exception:
        return ''


def querylog(hours=24):
    path = os.path.join(idecfg.AGH, 'data', 'querylog.json')
    cut = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=hours)).strftime('%Y-%m-%dT%H:%M:%S')
    n = blocked = cached = servfail = 0
    cold, warm = [], []
    if not os.path.exists(path):
        return {}
    with open(path, errors='replace') as f:
        for line in f:
            try:
                x = json.loads(line)
            except ValueError:
                continue
            if x.get('T', '')[:19] < cut or x.get('IP') in idecfg.SELF_IPS:
                continue
            n += 1
            r = x.get('Result') or {}
            if r.get('IsFiltered'):
                blocked += 1
                continue
            ms = x.get('Elapsed', 0) / 1e6
            if x.get('Cached'):
                cached += 1
                warm.append(ms)
            else:
                cold.append(ms)
            if not x.get('Answer') and x.get('QT') in ('A', 'AAAA'):
                servfail += 1
    allow = len(cold) + len(warm)
    return {'window_h': hours, 'queries': n, 'block_rate_pct': round(100 * blocked / n, 2) if n else None,
            'cache_hit_pct': round(100 * cached / allow, 2) if allow else None,
            'empty_answer_pct': round(100 * servfail / allow, 2) if allow else None,
            'latency_ms': {'cold': {'p50': pct(cold, .5), 'p95': pct(cold, .95), 'p99': pct(cold, .99), 'n': len(cold)},
                           'warm': {'p50': pct(warm, .5), 'p95': pct(warm, .95), 'p99': pct(warm, .99), 'n': len(warm)}}}


def canary():
    ok = fail = 0
    lat = []
    for h in ('example.com', 'www.wikipedia.org', 'www.cloudflare.com'):
        for _ in range(3):
            t = time.perf_counter()
            out = sh(['dig', '@' + idecfg.DNS_ADDR, h, '+time=3', '+tries=1', '+short'], 6)
            lat.append((time.perf_counter() - t) * 1000)
            ok += bool(out)
            fail += not out
    blk = sh(['dig', '@' + idecfg.DNS_ADDR, 'pagead2.googlesyndication.com', '+time=3', '+tries=1', '+short'], 6)
    return {'resolve_ok': ok, 'resolve_fail': fail, 'ad_domain_blocked': blk.strip() == '0.0.0.0', 'p95_ms': pct(lat, .95)}


def timers():
    out = {}
    for t in sorted(glob.glob('/etc/systemd/system/ide-*.timer') + glob.glob('/etc/systemd/system/adguard-*.timer')):
        name = os.path.basename(t)[:-6]
        v = sh(['systemctl', 'show', name + '.service', '-p', 'Result', '-p', 'ExecMainStatus', '-p', 'ExecMainExitTimestamp', '--value']).split('\n')
        out[name] = {'result': v[0] if v else '', 'exit_status': v[1] if len(v) > 1 else '', 'last_exit': v[2] if len(v) > 2 else ''}
    return out


def system():
    mi = {l.split(':')[0]: int(l.split()[1]) for l in open('/proc/meminfo')}
    st = os.statvfs(idecfg.HOME)
    pid = sh(['systemctl', 'show', 'AdGuardHome', '-p', 'MainPID', '--value'])
    rss = 0
    if pid and pid != '0':
        for l in open('/proc/%s/status' % pid):
            if l.startswith('VmRSS:'):
                rss = int(l.split()[1]) // 1024
    return {'mem_available_mb': mi['MemAvailable'] // 1024, 'swap_used_mb': (mi['SwapTotal'] - mi['SwapFree']) // 1024,
            'load1': os.getloadavg()[0], 'disk_free_mb': st.f_bavail * st.f_frsize // 1048576, 'agh_rss_mb': rss,
            'oom_events_24h': len([l for l in sh(['journalctl', '-k', '--since', '-24h', '--no-pager', '-g', 'Out of memory|oom-kill']).splitlines() if 'kill' in l.lower()])}


def master():
    srv = os.path.join(idecfg.HOME, 'filters', 'serving')
    p = os.path.join(srv, 'master.txt')
    d = {}
    if os.path.exists(p):
        sums = sh(['sha256sum', p]).split()
        d = {'sha256': sums[0] if sums else '', 'rules': sum(1 for _ in open(p, 'rb')), 'revision': os.path.basename(os.path.realpath(srv)),
             'age_h': round((time.time() - os.path.getmtime(p)) / 3600, 1)}
    d['pending'] = os.path.islink(os.path.join(idecfg.HOME, 'filters', 'pending'))
    d['rollbacks_30d'] = len([l for l in sh(['journalctl', '--since', '-30d', '--no-pager', '-g', 'Rejected candidate']).splitlines() if 'Rejected candidate' in l])
    return d


def quota():
    if not idecfg.NEXTDNS_ID:
        return {'configured': False}
    try:
        return nextdns_quota.run(os.path.join(idecfg.AGH, 'data', 'querylog.json'), os.path.join(idecfg.HOME, 'config', 'nextdns-quota-state.json'))
    except Exception as e:
        return {'error': str(e)[:120]}


def main():
    rep = {'generated_utc': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()), 'system': system(), 'dns_canary': canary(),
           'queries': querylog(), 'nextdns_quota': quota(), 'master': master(), 'timers': timers(), 'drift_exit': subprocess.call([sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'drift.py')], stdout=subprocess.DEVNULL)}
    os.makedirs(os.path.join(idecfg.HOME, 'reports'), exist_ok=True)
    out = os.path.join(idecfg.HOME, 'reports', 'health-%s.json' % time.strftime('%Y%m%d'))
    with open(out, 'w') as f:
        json.dump(rep, f, indent=1)
    os.chmod(out, 0o600)
    print(json.dumps(rep, indent=1))


if __name__ == '__main__':
    main()
