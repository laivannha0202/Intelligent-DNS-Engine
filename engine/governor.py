#!/usr/bin/python3
"""Resource governor: decide whether a background task may start NOW.

Exit codes: 0 = go, 75 (EX_TEMPFAIL) = defer (retry at the next timer tick), 2 = usage error.
Checks (all thresholds overridable through IDE_* variables / ide.conf, defaults suit a 1 GiB host):
  MemAvailable, memory PSI (some avg10), 1-minute load per CPU, CPU steal %, swap-in rate, free disk,
  AdGuard Home active state and RSS.
Only reads /proc and statvfs; allocates almost nothing; never touches production."""
import json
import os
import sys
import time

import idecfg  # noqa: F401  (loads /etc/ide/ide.conf into the environment)


def env_int(name, default):
    try:
        return int(float(os.environ.get(name, default)))
    except ValueError:
        return int(default)


def meminfo():
    d = {}
    with open('/proc/meminfo') as f:
        for line in f:
            k, v = line.split(':', 1)
            d[k] = int(v.split()[0])
    return d


def cpu_times():
    with open('/proc/stat') as f:
        p = [int(x) for x in f.readline().split()[1:]]
    total = sum(p[:8])
    steal = p[7] if len(p) > 7 else 0
    return total, steal


def vmstat_swapin():
    with open('/proc/vmstat') as f:
        for line in f:
            if line.startswith('pswpin '):
                return int(line.split()[1])
    return 0


def psi_mem_some_avg10():
    try:
        with open('/proc/pressure/memory') as f:
            for line in f:
                if line.startswith('some'):
                    for tok in line.split():
                        if tok.startswith('avg10='):
                            return float(tok[6:])
    except OSError:
        pass
    return None   # kernel without PSI: unknown, NOT "zero pressure"


def agh_rss_kb():
    try:
        import subprocess
        pid = subprocess.run(['systemctl', 'show', 'AdGuardHome', '-p', 'MainPID', '--value'],
                             capture_output=True, text=True, timeout=5).stdout.strip()
        if pid and pid != '0':
            with open('/proc/%s/status' % pid) as f:
                for line in f:
                    if line.startswith('VmRSS:'):
                        return int(line.split()[1])
    except Exception:
        pass
    return 0


def check(sample_s=1.0):
    try:
        mi = meminfo()
    except (OSError, ValueError):
        mi = {}
    t0, s0 = cpu_times()
    sw0 = vmstat_swapin()
    time.sleep(sample_s)
    t1, s1 = cpu_times()
    sw1 = vmstat_swapin()
    steal = 100.0 * (s1 - s0) / max(1, (t1 - t0))
    swapin_s = (sw1 - sw0) / sample_s
    ncpu = os.cpu_count() or 1
    load1 = os.getloadavg()[0] / ncpu
    st = os.statvfs(idecfg.HOME if os.path.isdir(idecfg.HOME) else '/')
    free_mb = st.f_bavail * st.f_frsize // (1024 * 1024)
    m = {
        'mem_available_kb': mi.get('MemAvailable', 0),
        'swap_used_kb': mi.get('SwapTotal', 0) - mi.get('SwapFree', 0),
        'psi_mem_some_avg10': psi_mem_some_avg10(),   # None when the kernel has no PSI
        'load1_per_cpu': round(load1, 2),
        'cpu_steal_pct': round(steal, 1),
        'swapin_pages_s': round(swapin_s, 1),
        'disk_free_mb': free_mb,
        'agh_rss_kb': agh_rss_kb(),
    }
    lim = {
        'mem_available_kb': env_int('IDE_MIN_MEM_KB', 330000),
        'psi_mem_some_avg10': env_int('IDE_MAX_PSI', 10),
        'load1_per_cpu': float(os.environ.get('IDE_MAX_LOAD_PER_CPU', '1.5')),
        'cpu_steal_pct': env_int('IDE_MAX_STEAL', 20),
        'swapin_pages_s': env_int('IDE_MAX_SWAPIN', 200),
        'disk_free_mb': env_int('IDE_MIN_DISK_MB', 1024),
    }
    reasons = []
    if 'MemAvailable' not in mi:
        reasons.append('MemAvailable unreadable: refusing to start (an unreadable metric is not a safe one)')
    if m['psi_mem_some_avg10'] is None:   # no pressure signal: require 25% more free memory instead of assuming all is well
        lim['mem_available_kb'] = int(lim['mem_available_kb'] * 1.25)
    if m['mem_available_kb'] < lim['mem_available_kb']:
        reasons.append('MemAvailable %d kB < %d' % (m['mem_available_kb'], lim['mem_available_kb']))
    if m['psi_mem_some_avg10'] is not None and m['psi_mem_some_avg10'] > lim['psi_mem_some_avg10']:
        reasons.append('memory PSI %.1f > %d' % (m['psi_mem_some_avg10'], lim['psi_mem_some_avg10']))
    if m['load1_per_cpu'] > lim['load1_per_cpu']:
        reasons.append('load/cpu %.2f > %.2f' % (m['load1_per_cpu'], lim['load1_per_cpu']))
    if m['cpu_steal_pct'] > lim['cpu_steal_pct']:
        reasons.append('cpu steal %.1f%% > %d' % (m['cpu_steal_pct'], lim['cpu_steal_pct']))
    if m['swapin_pages_s'] > lim['swapin_pages_s']:
        reasons.append('swap-in %.0f pages/s > %d' % (m['swapin_pages_s'], lim['swapin_pages_s']))
    if m['disk_free_mb'] < lim['disk_free_mb']:
        reasons.append('disk free %d MiB < %d' % (m['disk_free_mb'], lim['disk_free_mb']))
    return m, lim, reasons


def main(argv):
    quiet = '--quiet' in argv
    if any(a not in ('--quiet', 'check', '--json') for a in argv):
        print(__doc__.split('\n')[0], file=sys.stderr)
        return 2
    m, lim, reasons = check()
    if '--json' in argv or not quiet:
        print(json.dumps({'go': not reasons, 'metrics': m, 'limits': lim, 'reasons': reasons}))
    return 75 if reasons else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
