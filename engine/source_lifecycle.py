#!/usr/bin/python3
"""Source lifecycle operations for config/sources.json:   Production -> Quarantine -> Review -> Restore | Remove.

  source_lifecycle.py list
  source_lifecycle.py quarantine ID --reason TEXT      move a production source out of the build (Master is rebuilt by the next update)
  source_lifecycle.py review ID [--accept-license NAME] fetch (SSRF-safe) and run the size/syntax/scope/budget/licence gates on a quarantined source
  source_lifecycle.py restore ID [--force]              put a source back; requires a passing review newer than 7 days
  source_lifecycle.py remove ID                         delete a quarantined source for good (kept in logs/source-lifecycle.jsonl)

Safety: exclusive update.lock, refuses while a native refresh is pending, backs up sources/policy first, rewrites the source manifest
checksum the updater verifies.  Nothing here edits the Master or restarts AdGuard Home."""
import argparse
import calendar
import hashlib
import json
import os
import re
import sys
import time

import idecfg

MIN_BYTES, MAX_BYTES = 2048, 32 * 1024 * 1024
MAX_RULES = int(os.environ.get('IDE_MAX_SOURCE_RULES', '600000'))
REVIEW_TTL = 7 * 86400
OPEN_LICENSES = {'mit', 'apache-2.0', 'gpl-3.0', 'gpl-2.0', 'lgpl-3.0', 'agpl-3.0', 'bsd-3-clause', 'bsd-2-clause', 'cc0-1.0', 'unlicense',
                 'cc-by-sa-4.0', 'cc-by-4.0', 'mpl-2.0', 'isc'}
RULE = re.compile(r'^(?:@@)?\|\|[a-z0-9_.*-]+\^(?:\$[a-z0-9=,~_.|-]+)?$|^(?:0\.0\.0\.0|127\.0\.0\.1|::1?)\s+\S+$|^[a-z0-9][a-z0-9._-]*\.[a-z0-9-]{2,}$', re.I)


class LifecycleError(Exception):
    pass


def evaluate(data, license_name):
    """Pure gate evaluation over raw bytes. Returns (passed, {gate: (ok, detail)})."""
    g = {}
    size = len(data)
    g['size'] = (MIN_BYTES <= size <= MAX_BYTES, '%d bytes' % size)
    text = data.decode('utf-8', 'replace')
    lines = [l.strip() for l in text.splitlines()]
    body = [l for l in lines if l and not l.startswith(('!', '#', '['))]
    html = '<html' in text[:4096].lower() or '<!doctype' in text[:4096].lower()
    good = sum(1 for l in body if RULE.match(l))
    ratio = good / len(body) if body else 0.0
    g['syntax'] = (not html and ratio >= 0.90, 'valid-rule ratio %.3f, html=%s' % (ratio, html))
    cosm = sum(1 for l in body if '##' in l or '#@#' in l or '#$#' in l)
    g['scope'] = (not body or cosm / len(body) < 0.02, 'cosmetic/script rules %d of %d' % (cosm, len(body)))
    g['budget'] = (len(body) <= MAX_RULES, '%d rules (cap %d)' % (len(body), MAX_RULES))
    lic = (license_name or '').lower()
    g['license'] = (lic in OPEN_LICENSES, 'licence %r %s' % (license_name, 'is open' if lic in OPEN_LICENSES else 'not verified as open: pass --accept-license NAME after reading the source terms'))
    return all(ok for ok, _ in g.values()), g


class Store:
    def __init__(self, home=None):
        self.home = home or idecfg.HOME
        self.cfg = os.path.join(self.home, 'config')
        self.qdir = os.path.join(self.cfg, 'quarantine')

    def p(self, *a):
        return os.path.join(self.home, *a)

    def load(self, name):
        with open(os.path.join(self.cfg, name)) as f:
            return json.load(f)

    def save(self, name, obj):
        path = os.path.join(self.cfg, name)
        tmp = path + '.tmp'
        with open(tmp, 'w') as f:
            json.dump(obj, f, indent=1)
        os.chmod(tmp, 0o600)
        os.replace(tmp, path)

    def manifest(self):
        os.makedirs(os.path.join(self.cfg, 'p2'), exist_ok=True)
        with open(os.path.join(self.cfg, 'sources.json'), 'rb') as f:
            h = hashlib.sha256(f.read()).hexdigest()
        tmp = os.path.join(self.cfg, 'p2', 'source-manifest.sha.tmp')
        with open(tmp, 'w') as f:
            f.write('%s  config/sources.json\n' % h)
        os.replace(tmp, os.path.join(self.cfg, 'p2', 'source-manifest.sha'))

    def backup(self, tag):
        d = os.path.join(self.cfg, 'backup-lifecycle')
        os.makedirs(d, exist_ok=True)
        ts = int(time.time())
        for n in ('sources.json', 'policy.json'):
            with open(os.path.join(self.cfg, n)) as f, open(os.path.join(d, '%s-%s-%d' % (n, tag, ts)), 'w') as o:
                o.write(f.read())

    def audit(self, action, sid, **kw):
        os.makedirs(self.p('logs'), exist_ok=True)
        with open(self.p('logs', 'source-lifecycle.jsonl'), 'a') as f:
            f.write(json.dumps(dict(ts=time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()), action=action, id=sid, **kw)) + '\n')

    def guard(self):
        if os.path.islink(self.p('filters', 'pending')):
            raise LifecycleError('a native refresh is pending; try again after it is confirmed or rejected')

    def qpath(self, sid):
        if not re.fullmatch(r'[A-Za-z0-9_-]{1,32}', sid):
            raise LifecycleError('bad source id')
        return os.path.join(self.qdir, sid + '.json')

    def quarantine(self, sid, reason):
        self.guard()
        src, pol = self.load('sources.json'), self.load('policy.json')
        if sid not in src:
            raise LifecycleError('%s is not a production source' % sid)
        if len(src) <= 1:
            raise LifecycleError('refusing to quarantine the last source')
        os.makedirs(self.qdir, mode=0o700, exist_ok=True)
        self.backup('quarantine')
        rec = {'id': sid, 'source': src.pop(sid), 'policy': pol.pop(sid, None), 'reason': reason,
               'quarantined_utc': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()), 'reviewed_utc': None, 'review': None}
        with open(self.qpath(sid), 'w') as f:
            json.dump(rec, f, indent=1)
        os.chmod(self.qpath(sid), 0o600)
        self.save('sources.json', src)
        self.save('policy.json', pol)
        self.manifest()
        self.audit('quarantine', sid, reason=reason)

    def review(self, sid, license_name, fetch):
        rec = json.load(open(self.qpath(sid)))
        data = fetch(rec['source']['url'])
        ok, gates = evaluate(data, license_name)
        rec['review'] = {k: {'ok': v[0], 'detail': v[1]} for k, v in gates.items()}
        rec['review']['sha256'] = hashlib.sha256(data).hexdigest()
        rec['reviewed_utc'] = time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()) if ok else None
        with open(self.qpath(sid), 'w') as f:
            json.dump(rec, f, indent=1)
        self.audit('review', sid, passed=ok, gates={k: v[0] for k, v in gates.items()})
        return ok, gates

    def restore(self, sid, force=False, now=None):
        self.guard()
        rec = json.load(open(self.qpath(sid)))
        now = now or time.time()
        if not force:
            if not rec.get('reviewed_utc'):
                raise LifecycleError('no passing review on record: run review first')
            age = now - calendar.timegm(time.strptime(rec['reviewed_utc'], '%Y-%m-%dT%H:%M:%SZ'))
            if age > REVIEW_TTL:
                raise LifecycleError('the passing review is older than 7 days: run review again')
        src, pol = self.load('sources.json'), self.load('policy.json')
        if sid in src:
            raise LifecycleError('%s already in production' % sid)
        self.backup('restore')
        src[sid] = rec['source']
        if rec.get('policy'):
            pol[sid] = rec['policy']
        self.save('sources.json', src)
        self.save('policy.json', pol)
        self.manifest()
        os.rename(self.qpath(sid), self.qpath(sid) + '.restored')
        self.audit('restore', sid, forced=force)

    def remove(self, sid):
        rec = json.load(open(self.qpath(sid)))
        self.audit('remove', sid, url=rec['source'].get('url'), reason=rec.get('reason'))
        os.remove(self.qpath(sid))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    sub = ap.add_subparsers(dest='cmd', required=True)
    sub.add_parser('list')
    for c in ('quarantine', 'review', 'restore', 'remove'):
        s = sub.add_parser(c)
        s.add_argument('id')
        if c == 'quarantine':
            s.add_argument('--reason', required=True)
        if c == 'review':
            s.add_argument('--accept-license', default='')
        if c == 'restore':
            s.add_argument('--force', action='store_true')
    a = ap.parse_args(argv)
    os.umask(0o077)
    st = Store()
    os.makedirs(st.p('logs'), exist_ok=True)
    if a.cmd == 'list':
        pol = st.load('policy.json')
        for sid, s in sorted(st.load('sources.json').items()):
            print('production  %-6s %-9s %s' % (sid, 'enabled' if s.get('enabled', True) else 'disabled', s['name']))
        if os.path.isdir(st.qdir):
            for f in sorted(os.listdir(st.qdir)):
                if f.endswith('.json'):
                    r = json.load(open(os.path.join(st.qdir, f)))
                    print('quarantine  %-6s %-9s %s (%s)' % (r['id'], 'reviewed' if r.get('reviewed_utc') else 'pending', r['source']['name'], r['reason']))
        return 0
    import fcntl                                   # POSIX only; imported here so the gates stay testable anywhere
    lock = open(st.p('update.lock'), 'a')
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB if not os.environ.get('IDE_LOCK_HELD') else fcntl.LOCK_SH)
    except OSError:
        print('update.lock busy; try again later', file=sys.stderr)
        return 75
    try:
        if a.cmd == 'quarantine':
            st.quarantine(a.id, a.reason)
            print('quarantined %s: removed from the next build (run `ide update`)' % a.id)
        elif a.cmd == 'review':
            sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
            import safefetch
            ok, gates = st.review(a.id, a.accept_license, lambda u: safefetch.fetch(u, maxbytes=MAX_BYTES, timeout=60, ua=idecfg.UA)[0])
            for k, (g_ok, d) in gates.items():
                print('%-8s %-5s %s' % (k, 'PASS' if g_ok else 'FAIL', d))
            print('review %s' % ('PASSED: restore allowed for 7 days' if ok else 'FAILED'))
            return 0 if ok else 1
        elif a.cmd == 'restore':
            st.restore(a.id, a.force)
            print('restored %s: it enters the next build and still passes every build gate (run `ide update`)' % a.id)
        elif a.cmd == 'remove':
            st.remove(a.id)
            print('removed %s' % a.id)
    except (LifecycleError, OSError, ValueError) as e:
        print('error: %s' % e, file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
