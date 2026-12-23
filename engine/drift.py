#!/usr/bin/python3
"""Configuration drift detection.  Tracks sha256 of the files that define behaviour and compares with an operator-approved manifest.
  drift.py            report differences (exit 0 = none, 3 = drift)
  drift.py --accept   record the current state as approved (an administrator decision; never done automatically)
Tracked: AdGuardHome.yaml, engine scripts, ide.conf, source/policy/custom rule files, systemd units (ide-*/AdGuardHome), serving Master checksum.
A drift is only reported, never reverted: the cause (admin change vs unexpected change) must be decided by a human."""
import glob
import hashlib
import json
import os
import sys
import time

import idecfg


def sha(p):
    h = hashlib.sha256()
    with open(p, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def tracked():
    files = [os.path.join(idecfg.AGH, 'AdGuardHome.yaml'), os.environ.get('IDE_CONF', '/etc/ide/ide.conf')]
    files += glob.glob(os.path.join(idecfg.HOME, 'scripts', '*.py')) + glob.glob(os.path.join(idecfg.HOME, 'scripts', '*.sh'))
    files += [os.path.join(idecfg.HOME, 'config', n) for n in ('sources.json', 'policy.json', 'custom-block.txt', 'p3-exclude.txt', 'qlog-exclude-clients.txt')]
    files.append(os.path.join(idecfg.HOME, 'config', 'omitted-rules.json'))
    files += glob.glob('/etc/systemd/system/ide-*') + glob.glob('/etc/systemd/system/adguard-*') + ['/etc/systemd/system/AdGuardHome.service']
    files += glob.glob('/etc/systemd/system/adguard-*.d/*')
    srv = os.path.join(idecfg.HOME, 'filters', 'serving', 'master.txt')
    files.append(srv)
    return sorted(set(f for f in files if os.path.isfile(f)))


def snapshot():
    return {f: sha(f) for f in tracked()}


def main(argv):
    mpath = os.path.join(idecfg.HOME, 'config', 'drift-manifest.json')
    cur = snapshot()
    if '--confirmed-master' in argv:
        # Never approve configuration changes as a side effect of a refresh.
        if not os.path.exists(mpath):
            return 3
        with open(mpath) as f:
            manifest = json.load(f)
        key = os.path.join(idecfg.HOME, 'filters', 'serving', 'master.txt')
        previous = os.path.join(idecfg.HOME, 'filters', 'previous', 'master.txt')
        with open(os.path.join(os.path.dirname(key), 'PASS')) as f:
            approved = f.read().strip()
        old = manifest['files'].get(key)
        manifest['files'][key] = approved
        if cur.get(key) != approved or old != sha(previous) or manifest['files'] != cur:
            print('unexpected drift: keeping the previous baseline')
            return 3
        manifest['master_confirmed_utc'] = time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())
        with open(mpath + '.tmp', 'w') as f:
            json.dump(manifest, f, indent=1)
        os.chmod(mpath + '.tmp', 0o600)
        os.replace(mpath + '.tmp', mpath)
        return 0
    if '--accept' in argv:
        os.makedirs(os.path.dirname(mpath), exist_ok=True)
        tmp = mpath + '.tmp'
        with open(tmp, 'w') as f:
            json.dump({'accepted_utc': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()), 'files': cur}, f, indent=1)
        os.chmod(tmp, 0o600)
        os.replace(tmp, mpath)
        print('accepted %d files' % len(cur))
        return 0
    if not os.path.exists(mpath):
        print('no approved manifest yet: review the system, then run: drift.py --accept')
        return 3
    old = json.load(open(mpath))['files']
    changed = sorted(f for f in cur if f in old and cur[f] != old[f])
    added = sorted(set(cur) - set(old))
    removed = sorted(set(old) - set(cur))
    for tag, items in (('CHANGED', changed), ('ADDED', added), ('REMOVED', removed)):
        for f in items:
            print('%-8s %s' % (tag, f))
    if not (changed or added or removed):
        print('no drift (%d files)' % len(cur))
        return 0
    return 3


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
