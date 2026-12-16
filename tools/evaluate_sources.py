#!/usr/bin/env python3
"""Offline evaluation of candidate blocklists against an existing Master (run on a dev machine, never on the DNS host).
For every candidate it reports: domains parsed, already covered by the Master (exact or parent rule), NEW domains (marginal contribution),
growth of the rule count, collisions with the protected corpora (valid corpus, operator exclusions, top-ranked sites), and - when an aggregate
query-count file is supplied - how many REAL household queries the new domains would have blocked and which of those are the most queried
(manual review list). Output: table + JSON. Decision hints follow the project rule: add a source only with marginal value, zero protected
collisions, an acceptable licence and a RAM budget (new-rule growth).
Usage: evaluate_sources.py --master master.txt --config-dir config [--top config/top20k.txt] [--qcounts counts.json] NAME=URL [NAME=URL ...]
qcounts.json: {"allowed": {domain: n}, "blocked": {domain: n}} (domains only, no client data)."""
import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'engine'))
import psl  # noqa: E402
import safefetch  # noqa: E402

ADB = re.compile(r'^\|\|([a-z0-9][a-z0-9._-]*[a-z0-9])\^(?:\$[^\s]*)?$')
HOSTS = re.compile(r'^(?:0\.0\.0\.0|127\.0\.0\.1|::1?)\s+([a-z0-9][a-z0-9._-]*[a-z0-9])(?:\s|$)')
PLAIN = re.compile(r'^[a-z0-9][a-z0-9._-]*\.[a-z0-9-]{2,}$')
IGNORE_HOSTS = {'localhost', 'localhost.localdomain', 'local', 'broadcasthost', 'ip6-localhost', 'ip6-loopback', '0.0.0.0'}


def parse_domains(text):
    out, skipped = set(), 0
    for line in text.splitlines():
        s = line.strip().lower()
        if not s or s[0] in '!#[':
            continue
        if s.startswith('@@') or '##' in s or '#@#' in s:
            skipped += 1
            continue
        m = ADB.match(s) or HOSTS.match(s)
        d = m[1] if m else (s if PLAIN.match(s) else None)
        if d and d not in IGNORE_HOSTS and '.' in d:
            out.add(d)
        else:
            skipped += 1
    return out, skipped


def covered(d, master):
    p = d.split('.')
    return any('.'.join(p[i:]) in master for i in range(len(p) - 1))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--master', required=True)
    ap.add_argument('--config-dir', required=True)
    ap.add_argument('--top')
    ap.add_argument('--top-rank', type=int, default=5000, help='sites ranked at or above this are protected')
    ap.add_argument('--qcounts')
    ap.add_argument('--json-out')
    ap.add_argument('candidates', nargs='+', metavar='NAME=URL')
    a = ap.parse_args()
    cfg = Path(a.config_dir)
    master, _ = parse_domains(Path(a.master).read_text(encoding='utf-8', errors='replace'))
    protected = set()
    for f in ('p2/valid.tsv',):
        for l in (cfg / f).read_text().splitlines():
            p = l.split('\t')
            if len(p) > 1:
                protected.add(p[1].lower())
    for f in ('valid.txt', 'p3-exclude.txt'):
        if (cfg / f).exists():
            protected |= {x.strip().lower() for x in (cfg / f).read_text().split() if x.strip() and not x.startswith('#')}
    top = set()
    if a.top:
        for l in Path(a.top).read_text().splitlines():
            r = l.split(',')
            if len(r) == 2 and r[0].isdigit() and int(r[0]) <= a.top_rank:
                top.add(r[1].lower())
    q = json.load(open(a.qcounts)) if a.qcounts else {'allowed': {}, 'blocked': {}}
    total_allowed = sum(q['allowed'].values())
    print('master: %d domains | protected corpus %d | top-%d sites %d | household allowed queries %d' % (len(master), len(protected), a.top_rank, len(top), total_allowed))
    results = []
    for spec in a.candidates:
        name, _, url = spec.partition('=')
        try:
            data, _ = safefetch.fetch(url, maxbytes=64 * 1024 * 1024, timeout=90)
        except Exception as e:
            print('%-18s FETCH FAILED: %s' % (name, e))
            results.append({'name': name, 'url': url, 'error': str(e)})
            continue
        doms, skipped = parse_domains(data.decode('utf-8', 'replace'))
        new = {d for d in doms if d not in master and not covered(d, master)}
        coll = sorted(d for d in new if d in protected or psl.registrable(d) in protected or d in top or psl.registrable(d) in top)
        hits = sorted(((q['allowed'][d], d) for d in new if d in q['allowed']), reverse=True)
        res = {'name': name, 'url': url, 'domains': len(doms), 'unsupported_lines': skipped, 'already_covered': len(doms) - len(new), 'new': len(new),
               'growth_pct': round(100 * len(new) / max(1, len(master)), 2), 'protected_collisions': len(coll), 'collision_examples': coll[:8],
               'household_queries_newly_blockable': sum(n for n, _ in hits), 'household_share_pct': round(100 * sum(n for n, _ in hits) / max(1, total_allowed), 3),
               'top_newly_blockable': [(d, n) for n, d in hits[:8]]}
        results.append(res)
        print('%-18s domains %7d covered %7d NEW %7d (+%5.2f%%)  protected-collisions %4d  household queries %5d (%.3f%% of allowed)' % (
            name, res['domains'], res['already_covered'], res['new'], res['growth_pct'], res['protected_collisions'], res['household_queries_newly_blockable'], res['household_share_pct']))
    if a.json_out:
        Path(a.json_out).write_text(json.dumps(results, indent=1))
    return 0


if __name__ == '__main__':
    sys.exit(main())
