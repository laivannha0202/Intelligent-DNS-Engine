"""Query-log intelligence v2: multi-signal classification of UNBLOCKED household names.

Read-only with respect to production: never edits the Master, never contacts external services, never sends log data anywhere.
Classes (output column `class`):
  critical    - protected service (valid corpus services/APIs, operator exclusions, allowlist) : never a candidate
  legitimate  - top-ranked site, or any entry of the valid corpus
  confirmed   - >= 2 independent STRONG signals
  suspicious  - 1 strong signal, or >= 2 medium signals
  unknown     - only weak signals (informational)
  shared_infrastructure - would be confirmed/suspicious, but the name lives on shared infrastructure (CDN/cloud/platform): needs a hostname-exact review, never a suffix rule
  already_covered       - blocked natively right now (e.g. AdGuard Home CNAME check): counted in the summary, not listed as a gap
Signals (a frequency or a keyword such as ads/track/stat is NEVER a signal by itself):
  strong : cname-target-blocked, cname-into-tracker-family, multi-list-consensus (staging/consensus*.json if present)
  medium : sibling-of-tracker-family, rotating-subdomain-pattern (many random-looking subdomains of one apex, each rarely queried)
  weak   : first-seen-recently, client-diversity (>=3 clients), punycode-name
Persistent state (config/qlog-state.json) records first/last seen and days seen per name (bounded) for first-seen/history signals.
Operator false-positive history: config/qlog-fp.txt (one name per line) suppresses a name permanently."""
import base64
import collections
import csv
import datetime as dt
import json
import math
import os
import re
import struct
import subprocess
import sys

import idecfg
import psl

WINDOWS = {'24h': 24, '72h': 72, '7d': 168}
HOST_RULE = re.compile(r'^\|\|([a-z0-9][a-z0-9._-]*[a-z0-9])\^$')
NAME_OK = re.compile(r'^[a-z0-9_.-]+\.[a-z0-9-]{2,}$')
SHARED = set('cloudflare.net cloudflare.com akadns.net akamai.net akamaiedge.net edgesuite.net edgekey.net fastly.net cloudfront.net amazonaws.com '
             'azure.com azurefd.net azureedge.net trafficmanager.net msedge.net windows.net cloudapp.net herokudns.com google.com googleusercontent.com '
             'gstatic.com appspot.com b-cdn.net stackpathdns.com cdn77.org llnwd.net github.io pages.dev workers.dev netlify.app vercel.app web.app '
             'firebaseapp.com microsoft.com apple.com facebook.com tiktok.com xiaomi.com miui.com samsung.com'.split())
STATE_MAX = 200000


def apex(d):
    return psl.registrable(d)


def entropy(s):
    c = collections.Counter(s)
    n = len(s)
    return -sum(v / n * math.log2(v / n) for v in c.values())


def random_looking(label):
    return len(label) >= 10 and entropy(label) >= 3.1 and sum(ch.isdigit() for ch in label) >= 2


def parse_cnames(b64):
    """CNAME targets in a base64 DNS answer (compression-pointer safe)."""
    try:
        b = base64.b64decode(b64)
    except Exception:
        return []

    def name(o, depth=0):
        parts = []
        while True:
            if o >= len(b) or depth > 20:
                return None, o
            n = b[o]
            if n == 0:
                return '.'.join(parts), o + 1
            if n & 0xC0 == 0xC0:
                if o + 1 >= len(b):
                    return None, o
                ptr = ((n & 0x3F) << 8) | b[o + 1]
                r, _ = name(ptr, depth + 1)
                if r:
                    parts.append(r)
                return '.'.join(parts), o + 2
            parts.append(b[o + 1:o + 1 + n].decode('ascii', 'replace'))
            o += 1 + n
    try:
        qd, an = struct.unpack('>HH', b[4:8])
        o = 12
        for _ in range(qd):
            _, o = name(o)
            o += 4
        out = []
        for _ in range(an):
            _, o = name(o)
            t, _, _, ln = struct.unpack('>HHIH', b[o:o + 10])
            o += 10
            if t == 5:
                n, _ = name(o)
                if n:
                    out.append(n.lower().rstrip('.'))
            o += ln
        return out
    except Exception:
        return []


class Context:
    def __init__(self, home=None, agh=None):
        self.home = home or idecfg.HOME
        self.agh = agh or idecfg.AGH
        h = self.home
        self.rules, self.hostrules = set(), set()
        p = os.path.join(self.agh, 'userfilters/validated.txt')
        if os.path.exists(p):
            for line in open(p, encoding='utf-8', errors='replace'):
                line = line.strip().lower()
                m = HOST_RULE.match(line)
                if m:
                    self.rules.add(m[1])
                elif line.startswith('0.0.0.0 '):
                    self.hostrules.add(line.split()[1])
        psl.load(os.path.join(h, 'config/psl.dat'))
        self.rank = {}
        tp = os.path.join(h, 'config/top20k.txt')
        if os.path.exists(tp):
            for line in open(tp):
                q = line.strip().split(',')
                if len(q) == 2 and q[0].isdigit():
                    self.rank[q[1].lower()] = int(q[0])
        self.fam = collections.Counter(a for a in (apex(r) for r in self.rules) if a not in SHARED and self.rank.get(a, 99999) > 2000)
        self.critical, self.valid = set(), set()
        vt = os.path.join(h, 'config/p2/valid.tsv')
        if os.path.exists(vt):
            for line in open(vt):
                f = line.rstrip('\n').split('\t')
                if len(f) > 1:
                    self.valid.add(f[1].lower())
                    if f[0] in ('service', 'api', 'bank', 'payment', 'os', 'push'):
                        self.critical.add(f[1].lower())
        vx = os.path.join(h, 'config/valid.txt')
        if os.path.exists(vx):
            self.critical |= set(x.lower() for x in open(vx).read().split())
        for fn in ('config/p3-exclude.txt', 'filters/custom-allow.txt'):
            fp = os.path.join(h, fn)
            if os.path.exists(fp):
                self.critical |= set(l.strip().lower() for l in open(fp) if l.strip() and not l.startswith(('#', '!')))
        self.fp = set()
        fpp = os.path.join(h, 'config/qlog-fp.txt')
        if os.path.exists(fpp):
            self.fp = set(l.strip().lower() for l in open(fpp) if l.strip() and not l.startswith('#'))
        self.ext = set()
        for f in ('staging/consensus3.json', 'staging/consensus.json'):
            fp = os.path.join(h, f)
            if os.path.exists(fp):
                self.ext |= set(json.load(open(fp)))
        ex = os.path.join(h, 'config/qlog-exclude-clients.txt')
        self.exclude_clients = set(idecfg.SELF_IPS)
        if os.path.exists(ex):
            self.exclude_clients |= set(l.strip() for l in open(ex) if l.strip() and not l.startswith('#'))

    def blocked(self, d):
        if d in self.hostrules:
            return True
        p = d.split('.')
        return any('.'.join(p[i:]) in self.rules for i in range(len(p) - 1))


def classify(ctx, name, agg, siblings, state_entry, now):
    """Return (class, signals, risk) for one unblocked name. Pure function: unit-tested."""
    a = apex(name)
    if name in ctx.fp:
        return 'legitimate', ['operator-false-positive-history'], []
    if name in ctx.critical or a in ctx.critical:
        return 'critical', [], []
    risk = []
    if name in ctx.valid or a in ctx.valid or ctx.rank.get(a, 99999) <= 2000 or name in ctx.rank:
        return 'legitimate', [], ['valid-corpus-or-top-ranked']
    strong, medium, weak = [], [], []
    cn = agg['cn']
    hit = [c for c in cn if ctx.blocked(c)]
    if hit:
        strong.append('cname-target-blocked:' + hit[0])
    tgt = [c for c in cn if ctx.fam[apex(c)] >= 20 and not ctx.blocked(c) and apex(c) not in SHARED]
    if tgt:
        strong.append('cname-into-tracker-family:' + tgt[0])
    if name in ctx.ext:
        strong.append('multi-list-consensus')
    if ctx.fam[a] >= 20 and a not in SHARED:
        medium.append('sibling-of-tracker-family:%s(%d rules)' % (a, ctx.fam[a]))
    labels = siblings.get(a, {})
    if len(labels) >= 8:
        rnd = [s for s in labels if random_looking(s.split('.')[0]) and labels[s] <= 3]
        if len(rnd) >= 8 and len(rnd) >= 0.7 * len(labels):
            medium.append('rotating-subdomain-pattern:%d' % len(rnd))
    first = state_entry.get('first') if state_entry else None
    created = getattr(ctx, 'state_created', None)
    if first and created and first > created and (now - dt.datetime.strptime(first, '%Y-%m-%d').replace(tzinfo=dt.timezone.utc)).days <= 7:
        weak.append('first-seen-recently')
    if len(agg['clients']) >= 3:
        weak.append('client-diversity')
    if 'xn--' in name:
        weak.append('punycode-name')
    if a in SHARED:
        risk.append('shared-infrastructure')
    if len(strong) >= 2:
        cls = 'confirmed'
    elif len(strong) == 1 or len(medium) >= 2:
        cls = 'suspicious'
    elif strong or medium or weak:
        cls = 'unknown'
    else:
        return None, [], risk
    # weak signals alone never rise above 'unknown'; shared infrastructure caps at suspicious
    if cls in ('confirmed', 'suspicious') and 'shared-infrastructure' in risk:
        cls = 'shared_infrastructure'
    return cls, strong + medium + weak, risk


def live_blocked(name, cache):
    """Ask the local resolver now: if it already answers with a block address the name is covered natively (e.g. by AdGuard Home's CNAME check)."""
    if name not in cache:
        try:
            out = subprocess.run(['dig', '@' + idecfg.DNS_ADDR, name, 'A', '+time=2', '+tries=1', '+short'],
                                 capture_output=True, text=True, timeout=6).stdout.split()
        except (OSError, subprocess.SubprocessError):
            out = ['?']
        cache[name] = bool(out) and all(x in ('0.0.0.0', '::') for x in out)
    return cache[name]


def load_state(path):
    try:
        return json.load(open(path))
    except (OSError, ValueError):
        return {}


def main():
    os.umask(0o077)
    os.chdir(ctx_home := idecfg.HOME)
    ctx = Context(ctx_home)
    log = os.path.join(ctx.agh, 'data/querylog.json')
    now = dt.datetime.now(dt.timezone.utc)
    today = now.strftime('%Y-%m-%d')
    state_path = 'config/qlog-state.json'
    state = load_state(state_path)
    meta = state.pop('__meta__', None) or {'created': today}
    ctx.state_created = meta['created']
    os.makedirs('staging', exist_ok=True)
    first_ts = None
    per_window = {w: {'agg': collections.defaultdict(lambda: {'n': 0, 'clients': set(), 'cn': set()}), 'sib': collections.defaultdict(dict)} for w in WINDOWS}
    cuts = {w: (now - dt.timedelta(hours=h)).strftime('%Y-%m-%dT%H:%M:%S') for w, h in WINDOWS.items()}
    n_entries = 0
    if not os.path.exists(log):
        print('no query log')
        return 0
    seen_today = set()
    with open(log, errors='replace') as f:
        for line in f:
            try:
                x = json.loads(line)
            except ValueError:
                continue
            if x.get('IP') in ctx.exclude_clients:
                continue
            n_entries += 1
            t = x.get('T', '')[:19]
            first_ts = t if first_ts is None or t < first_ts else first_ts
            if (x.get('Result') or {}).get('IsFiltered'):
                continue
            q = (x.get('QH') or '').lower().rstrip('.')
            if not NAME_OK.match(q):
                continue
            if t[:10] == today:
                seen_today.add(q)
            cname = None
            for w in WINDOWS:
                if t < cuts[w]:
                    continue
                a = per_window[w]['agg'][q]
                a['n'] += 1
                a['clients'].add(x.get('IP'))
                if cname is None:
                    cname = parse_cnames(x.get('Answer', ''))
                a['cn'].update(cname)
                ap = apex(q)
                per_window[w]['sib'][ap][q] = per_window[w]['sib'][ap].get(q, 0) + 1
    if not n_entries:
        print('no household entries')
        return 0
    print('household entries', n_entries, 'oldest', first_ts)
    summary = {}
    live_cache = {}
    live_budget = int(os.environ.get('IDE_QLOG_LIVE_CHECKS', '80'))
    covered_now = collections.Counter()
    for w in WINDOWS:
        covered = first_ts[:19] <= cuts[w]
        rows = []
        for q, a in per_window[w]['agg'].items():
            if ctx.blocked(q):
                continue
            cls, sig, risk = classify(ctx, q, a, per_window[w]['sib'], state.get(q), now)
            if cls is None or cls in ('critical', 'legitimate'):
                continue
            if cls in ('confirmed', 'suspicious') and any(x.startswith('cname-target-blocked') for x in sig) and (q in live_cache or len(live_cache) < live_budget):
                if live_blocked(q, live_cache):
                    covered_now[w] += 1
                    continue                      # blocked natively right now: historical entry, not a gap
            rows.append([cls, q, a['n'], len(a['clients']), ';'.join(sig), ';'.join(risk), '|'.join(sorted(a['cn']))[:120]])
        order = {'confirmed': 0, 'suspicious': 1, 'shared_infrastructure': 2, 'unknown': 3}
        rows.sort(key=lambda r: (order[r[0]], -r[2]))
        p = 'staging/qlog-candidates-%s.csv' % w
        tmp = p + '.tmp'
        with open(tmp, 'w', newline='') as fh:
            c = csv.writer(fh)
            c.writerow(['class', 'name', 'queries', 'clients', 'signals', 'risk', 'cname_chain'])
            c.writerows(rows)
        os.replace(tmp, p)
        counts = collections.Counter(r[0] for r in rows)
        summary[w] = {'covered': covered, 'names': len(per_window[w]['agg']), 'already_covered': covered_now[w], **dict(counts)}
        print(w, 'covered' if covered else 'PARTIAL (log shorter than window)', 'names', len(per_window[w]['agg']), dict(counts), '->', p)
    # history: first/last seen, bounded
    for q in seen_today:
        e = state.setdefault(q, {'first': today, 'days': 0, 'last': ''})
        if e['last'] != today:
            e['days'] += 1
            e['last'] = today
    if len(state) > STATE_MAX:
        keep = sorted(state.items(), key=lambda kv: kv[1]['last'], reverse=True)[:STATE_MAX]
        state = dict(keep)
    state['__meta__'] = meta
    tmp = state_path + '.tmp'
    json.dump(state, open(tmp, 'w'))
    os.replace(tmp, state_path)
    json.dump({'generated': now.isoformat(), 'windows': summary}, open('staging/qlog-summary.json', 'w'), indent=1)
    print('Candidates are never auto-applied; promote only after false-positive review.')
    return 0


if __name__ == '__main__':
    sys.exit(main())
