#!/usr/bin/env python3
"""Long-tail upstream A/B: which public resolver answers rarely-asked real names fastest FROM THIS HOST (run it on the VPS, not on a client).
Stdlib only, Python >= 3.8.  Read-only: it sends ordinary A queries to the resolvers you name.

Why this exists: popular names are cached by every big resolver (1-5 ms from a Tokyo VPS) and say nothing about the ~25 % of real queries that miss
the local cache. Those are long-tail names, and their latency is dominated by the upstream's recursion, not by the transport.
Method: sample N names from a PUBLIC ranking (Tranco, rank range --min-rank..--max-rank; never from anybody's query log), query each name ONCE per resolver
over UDP in a random resolver order per name (caches of different resolvers are independent, so one cold query per resolver per name is a fair paired
comparison), then repeat the same names once more to separate cold from warm.  Reports paired statistics: per-name winner counts and the median/P95 of each
resolver's first (cold-ish) answer, SERVFAIL/timeout rates.  "Cold-ish": a name may already be cached by other users of that resolver.
usage: longtail_ab.py --resolver google=8.8.8.8 --resolver gateway=tls://HOST --resolver cloudflare=1.1.1.1 --resolver quad9=9.9.9.9 [--n 300] [--seed 1] [--names-file F | --tranco]"""
import argparse
import csv
import io
import json
import os
import random
import socket
import ssl
import statistics
import struct
import sys
import time
import urllib.request
import zipfile


def query(ip, name, timeout):
    txid = os.urandom(2)
    q = b''.join(bytes([len(p)]) + p.encode('idna') for p in name.split('.')) + b'\x00'
    pkt = txid + b'\x01\x20\x00\x01\x00\x00\x00\x00\x00\x01' + q + struct.pack('!HH', 1, 1) + b'\x00\x00\x29\x04\xd0\x00\x00\x80\x00\x00\x00'   # EDNS0 with DO bit (as production's enable_dnssec sends), no ECS
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.settimeout(timeout)
    t0 = time.perf_counter()
    try:
        s.sendto(pkt, (ip, 53))
        while True:
            data, _ = s.recvfrom(4096)
            if data[:2] == txid:
                break
        ms = (time.perf_counter() - t0) * 1000
        return ms, data[3] & 15, int.from_bytes(data[6:8], 'big')
    except socket.timeout:
        return None, 'timeout', 0
    finally:
        s.close()


class DoT:
    """DNS over TLS with ONE persistent connection (certificate verified); the connection setup is excluded from the timings (reported separately)."""
    def __init__(self, spec):
        h = spec[len('tls://'):]
        h, _, sni = h.partition('#')
        self.host, _, port = h.partition(':')
        self.port = int(port or 853)
        self.sni = sni or self.host
        self.ctx = ssl.create_default_context()
        self.sock = None
        self.connect_ms = None

    def _open(self, timeout):
        t0 = time.perf_counter()
        raw = socket.create_connection((self.host, self.port), timeout)
        self.sock = self.ctx.wrap_socket(raw, server_hostname=self.sni)
        self.connect_ms = (time.perf_counter() - t0) * 1000

    def query(self, name, timeout):
        txid = os.urandom(2)
        q = b''.join(bytes([len(p)]) + p.encode('idna') for p in name.split('.')) + b'\x00'
        pkt = txid + b'\x01\x20\x00\x01\x00\x00\x00\x00\x00\x01' + q + struct.pack('!HH', 1, 1) + b'\x00\x00\x29\x04\xd0\x00\x00\x80\x00\x00\x00'
        for attempt in (0, 1):
            try:
                if self.sock is None:
                    self._open(timeout)
                self.sock.settimeout(timeout)
                t0 = time.perf_counter()
                self.sock.sendall(struct.pack('!H', len(pkt)) + pkt)
                n = struct.unpack('!H', self._read(2))[0]
                data = self._read(n)
                ms = (time.perf_counter() - t0) * 1000
                if data[:2] != txid:
                    continue
                self.last = data
                return ms, data[3] & 15, int.from_bytes(data[6:8], 'big')
            except socket.timeout:
                self.sock = None
                return None, 'timeout', 0
            except (OSError, ssl.SSLError, struct.error):
                self.sock = None
                if attempt:
                    return None, 'error', 0
        return None, 'error', 0

    def _read(self, n):
        b = b''
        while len(b) < n:
            c = self.sock.recv(n - len(b))
            if not c:
                raise OSError('closed')
            b += c
        return b


class UDP:
    def __init__(self, ip):
        self.ip = ip

    def query(self, name, timeout):
        return query(self.ip, name, timeout)


def make(spec):
    return DoT(spec) if spec.startswith('tls://') else UDP(spec)


def tranco(minr, maxr):
    with urllib.request.urlopen('https://tranco-list.eu/top-1m.csv.zip', timeout=60) as r:
        z = zipfile.ZipFile(io.BytesIO(r.read(40_000_000)))
    rows = csv.reader(io.TextIOWrapper(z.open(z.namelist()[0])))
    return [d for rank, d in rows if minr <= int(rank) <= maxr]


def pct(a, p):
    a = sorted(a)
    return round(a[min(len(a) - 1, int(len(a) * p))], 1) if a else None


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--resolver', action='append', required=True, metavar='NAME=IP | NAME=tls://HOST[:853][#sni]')
    ap.add_argument('--n', type=int, default=300)
    ap.add_argument('--seed', type=int, default=1)
    ap.add_argument('--min-rank', type=int, default=100000)
    ap.add_argument('--max-rank', type=int, default=1000000)
    ap.add_argument('--names-file')
    ap.add_argument('--timeout', type=float, default=4.0)
    ap.add_argument('--out')
    a = ap.parse_args()
    rs = [(n, make(v)) for n, v in (x.split('=', 1) for x in a.resolver)]
    pool = [l.strip() for l in open(a.names_file)] if a.names_file else tranco(a.min_rank, a.max_rank)
    rnd = random.Random(a.seed)
    names = rnd.sample(pool, min(a.n, len(pool)))
    first = {r: [] for r, _ in rs}
    second = {r: [] for r, _ in rs}
    rcodes = {r: {} for r, _ in rs}
    wins = {r: 0 for r, _ in rs}
    paired = 0
    for nm in names:
        order = rs[:]
        rnd.shuffle(order)
        got = {}
        for r, ip in order:
            ms, rc, an = ip.query(nm, a.timeout)
            rcodes[r][str(rc)] = rcodes[r].get(str(rc), 0) + 1
            if ms is not None and rc == 0 and an:
                first[r].append(ms)
                got[r] = ms
        if len(got) == len(rs):
            paired += 1
            wins[min(got, key=got.get)] += 1
        time.sleep(0.05)
    for nm in names:
        for r, ip in rs:
            ms, rc, an = ip.query(nm, a.timeout)
            if ms is not None and rc == 0 and an:
                second[r].append(ms)
    doc = {'when': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()), 'host': socket.gethostname() and 'redacted', 'names': len(names), 'paired_names': paired, 'rank_range': [a.min_rank, a.max_rank],
           'resolvers': {r: {'first_median_ms': pct(first[r], .5), 'first_p90_ms': pct(first[r], .9), 'first_p95_ms': pct(first[r], .95), 'first_p99_ms': pct(first[r], .99), 'answered': len(first[r]),
                             'second_median_ms': pct(second[r], .5), 'second_p95_ms': pct(second[r], .95), 'rcodes_first_pass': rcodes[r], 'wins_paired': wins[r], 'tls_connect_ms': (round(ip.connect_ms, 1) if getattr(ip, 'connect_ms', None) else None)} for r, ip in rs}}
    print(json.dumps(doc, indent=1))
    if a.out:
        open(a.out, 'w').write(json.dumps(doc, indent=1))


if __name__ == '__main__':
    sys.exit(main())
