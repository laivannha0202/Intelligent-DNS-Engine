#!/usr/bin/env python3
"""Corpus probe over DoT: how a resolver answers the project's test corpora (config/p2/*.tsv: ad/tracker/threat hosts and must-not-block valid hosts).
usage: corpus_probe.py --resolver NAME=tls://HOST[#sni] [--corpus blind marginal valid] [--limit N]
Counts per corpus: sink (all A records 0.0.0.0), answered, nxdomain, empty, other.  For a FALLBACK resolver the interesting numbers are 'valid sink' (false positives
introduced by its own filtering policy) and 'answered' for the ad corpora (it does not need to block anything).  Run it on the machine whose view matters."""
import argparse
import collections
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from ecs_ab import parse_a          # noqa: E402
from longtail_ab import DoT         # noqa: E402


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--resolver', action='append', required=True)
    ap.add_argument('--corpus', nargs='+', default=['blind', 'marginal', 'valid'])
    ap.add_argument('--limit', type=int, default=0)
    ap.add_argument('--pace', type=float, default=0, help='seconds between queries (some resolvers, e.g. private gateways, rate-limit bursts with REFUSED)')
    a = ap.parse_args()
    for spec in a.resolver:
        name, v = spec.split('=', 1)
        r = DoT(v)
        for c in a.corpus:
            rows = [l.rstrip('\n').split('\t') for l in open(HERE.parent / 'config' / 'p2' / (c + '.tsv'), encoding='utf-8')]
            if a.limit:
                rows = rows[:a.limit]
            cnt = collections.Counter()
            for row in rows:
                ms, rc, an = r.query(row[1], 4)
                if a.pace:
                    time.sleep(a.pace)
                if ms is None:
                    cnt['timeout/error'] += 1
                elif rc == 3:
                    cnt['nxdomain'] += 1
                elif rc != 0:
                    cnt['rcode%s' % rc] += 1
                else:
                    ips = parse_a(r.last)
                    cnt['empty' if not ips else 'sink' if all(x == '0.0.0.0' for x in ips) else 'answered'] += 1
            print(name, c, len(rows), dict(cnt), flush=True)


if __name__ == '__main__':
    main()
