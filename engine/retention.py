#!/usr/bin/python3
"""Bounded-disk retention for the engine's working tree.  Dry-run unless --apply.

Removes (never touching anything a live symlink points to):
  staging/*          older than IDE_KEEP_STAGING_DAYS (default 3) or beyond IDE_MAX_STAGING_MB (default 150, oldest first)
  filters/tmp*       orphaned AdGuard staging workdirs older than 1 day
  filters/rev.*      beyond the newest IDE_KEEP_REVS (default 5) that are not serving/previous/current/pending/rejected
  reports/*          older than IDE_KEEP_REPORT_DAYS (default 60)
  logs/*.log|jsonl   truncated to their last IDE_MAX_LOG_LINES (default 5000) lines
  backups            managed by backup.sh (its own retention); this script only prunes legacy dirs older than IDE_KEEP_BACKUP_DAYS (default 30)
Prints a JSON summary."""
import collections
import fcntl
import json
import os
import shutil
import sys
import time
from pathlib import Path

import idecfg


def env_int(k, d):
    try:
        return int(os.environ.get(k, d))
    except ValueError:
        return int(d)


def du(p):
    if p.is_symlink() or p.is_file():
        return p.lstat().st_size
    return sum(f.lstat().st_size for f in p.rglob('*') if not f.is_dir())


def main(apply):
    root = Path(idecfg.HOME)
    if apply and not os.environ.get('IDE_LOCK_HELD'):   # a manual --apply must not race a running update/backup/restore (they hold the same lock)
        lock = open(root / 'update.lock', 'a')
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            print('update.lock busy: another task is running; nothing was removed', file=sys.stderr)
            sys.exit(75)
    now = time.time()
    protected = set()
    for name in ('serving', 'previous', 'current', 'pending', 'rejected'):
        l = root / 'filters' / name
        if l.is_symlink():
            protected.add(os.path.realpath(l))
    freed = 0
    actions = []

    def rm(p, why):
        nonlocal freed
        rp = os.path.realpath(p)
        if rp in protected:
            return
        size = du(p)
        actions.append({'path': str(p.relative_to(root)), 'mb': round(size / 1048576, 1), 'why': why})
        freed += size
        if apply:
            shutil.rmtree(p) if p.is_dir() and not p.is_symlink() else p.unlink()

    st = root / 'staging'
    if st.is_dir():
        entries = sorted(st.iterdir(), key=lambda p: p.lstat().st_mtime)
        age = env_int('IDE_KEEP_STAGING_DAYS', 3) * 86400
        keep = []
        for p in entries:
            if now - p.lstat().st_mtime > age:
                rm(p, 'staging older than %dd' % (age // 86400))
            else:
                keep.append(p)
        cap = env_int('IDE_MAX_STAGING_MB', 150) * 1048576
        total = sum(du(p) for p in keep)
        for p in keep:
            if total <= cap:
                break
            total -= du(p)
            rm(p, 'staging over %d MB cap' % (cap // 1048576))

    fl = root / 'filters'
    if fl.is_dir():
        for p in fl.glob('tmp*'):
            if p.is_dir() and now - p.lstat().st_mtime > 86400:
                rm(p, 'orphan staging workdir')
        revs = sorted((p for p in fl.glob('rev.*') if p.is_dir()), key=lambda p: p.lstat().st_mtime, reverse=True)
        for p in revs[env_int('IDE_KEEP_REVS', 5):]:
            rm(p, 'old filter revision')

    rp = root / 'reports'
    if rp.is_dir():
        age = env_int('IDE_KEEP_REPORT_DAYS', 60) * 86400
        for p in rp.iterdir():
            if p.is_file() and now - p.lstat().st_mtime > age and p.name != 'last-rejected.csv':
                rm(p, 'report older than %dd' % (age // 86400))

    bk = root / 'backups'
    if bk.is_dir():
        age = env_int('IDE_KEEP_BACKUP_DAYS', 30) * 86400
        for p in bk.iterdir():
            if p.is_dir() and now - p.lstat().st_mtime > age:
                rm(p, 'legacy backup older than %dd' % (age // 86400))

    lg = root / 'logs'
    maxl = env_int('IDE_MAX_LOG_LINES', 5000)
    truncated = []
    if lg.is_dir():
        for p in list(lg.glob('*.log')) + list(lg.glob('*.jsonl')):
            if p.stat().st_size > maxl * 40:
                # streaming: one pass, only the last maxl lines are ever held in memory (a runaway log cannot exhaust RAM)
                tail = collections.deque(maxlen=maxl)
                n = 0
                with p.open('rb') as f:
                    for line in f:
                        tail.append(line)
                        n += 1
                if n > maxl:
                    truncated.append(p.name)
                    if apply:
                        tmp = p.with_suffix(p.suffix + '.tmp')
                        with tmp.open('wb') as o:
                            o.writelines(tail)
                        os.replace(tmp, p)
    print(json.dumps({'applied': apply, 'freed_mb': round(freed / 1048576, 1), 'removed': actions, 'logs_truncated': truncated}, indent=1))


if __name__ == '__main__':
    if any(a not in ('--apply',) for a in sys.argv[1:]):
        print(__doc__.split('\n')[0], file=sys.stderr)
        sys.exit(2)
    main('--apply' in sys.argv)
