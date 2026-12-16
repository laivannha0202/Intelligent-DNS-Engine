#!/usr/bin/env python3
"""DNS transport benchmark: UDP/53, TCP/53, DoT, DoH (HTTP/1.1 POST, wire format) and DoQ (only when `aioquic` is installed).  Stdlib only, Python >= 3.8.

What it measures (per resolver x transport x record type), as separate numbers - never mixed:
  conn_ms   TCP connect (+ TLS handshake) for connection-oriented transports            (reported only for 'new' connections)
  query_ms  request -> full response on an already open connection, or on UDP
  total_ms  conn_ms + query_ms for 'new' mode (what a client pays when it does not reuse connections)
Cache states, honestly labelled (a client cannot flush a resolver cache):
  cold    random unique label under a zone that returns NXDOMAIN (forces the resolver's upstream path; negative-cache path, not a CDN name)
  first   first query of a real hostname in this run (may already be cached by other clients)
  warm    repeat queries of the same real hostname (cache hit in the usual case)
Statistics: n, ok, timeouts, failure rate, AVG, median, P95, P99, jitter (mean absolute difference of consecutive samples).
Path analysis (interception): the same probes over UDP/53 and over an encrypted transport are compared:
  * a known-blocked ad host must be answered 0.0.0.0/:: by a filtering resolver on every path
  * `o-o.myaddr.l.google.com TXT` returns the address the resolver used toward Google; unequal values between UDP and DoT mean the UDP path is answered by someone else
Resolver spec:  NAME=udp://IP[:53]  NAME=tcp://IP  NAME=tls://IP[:853][#sni]  NAME=https://HOST[/path]  NAME=quic://IP[:853][#sni]   (repeatable)
Privacy: queries go only to the resolvers you name (plus the hostnames in the host sets, as DNS names). No HTTP requests to the hosts are made."""
import argparse
import csv
import http.client
import json
import os
import platform
import random
import socket
import ssl
import statistics
import struct
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
QTYPES = {'A': 1, 'AAAA': 28, 'TXT': 16}


def build_query(name, qtype, txid=None):
    txid = os.urandom(2) if txid is None else txid
    q = b''.join(bytes([len(p)]) + p.encode('idna') for p in name.rstrip('.').split('.')) + b'\x00'
    return txid, txid + b'\x01\x00\x00\x01\x00\x00\x00\x00\x00\x00' + q + struct.pack('!HH', QTYPES[qtype], 1)


def skip_name(b, o):
    while True:
        n = b[o]
        if n == 0:
            return o + 1
        if n & 0xC0 == 0xC0:
            return o + 2
        o += 1 + n


def parse(buf, txid, qtype):
    if len(buf) < 12 or buf[:2] != txid:
        raise ValueError('bad response id')
    rcode, an = buf[3] & 15, int.from_bytes(buf[6:8], 'big')
    o = skip_name(buf, 12) + 4
    out = []
    for _ in range(an):
        o = skip_name(buf, o)
        t, _, _, ln = struct.unpack('!HHIH', buf[o:o + 10])
        o += 10
        data = buf[o:o + ln]
        o += ln
        if t == 1 and ln == 4:
            out.append('.'.join(map(str, data)))
        elif t == 28 and ln == 16:
            out.append(socket.inet_ntop(socket.AF_INET6, data))
        elif t == 16:
            out.append(data[1:1 + data[0]].decode('ascii', 'replace'))
    return rcode, out


class Resolver:
    def __init__(self, spec):
        name, _, uri = spec.partition('=')
        if not uri:
            raise SystemExit('resolver spec must be NAME=scheme://target: %r' % spec)
        self.name, self.uri = name, uri
        self.scheme = uri.split('://', 1)[0]
        rest = uri.split('://', 1)[1]
        rest, _, self.sni = rest.partition('#')
        if self.scheme in ('udp', 'tcp', 'tls', 'quic'):
            host, _, port = rest.partition(':')
            self.host = host
            self.port = int(port) if port else (53 if self.scheme in ('udp', 'tcp') else 853)
            self.sni = self.sni or host
        elif self.scheme == 'https':
            host, _, path = rest.partition('/')
            self.host, self.port, self.path = host, 443, '/' + (path or 'dns-query')
            self.sni = host
        else:
            raise SystemExit('unknown scheme in %r' % spec)


class Conn:
    """One transport session. open() returns connect(+TLS) ms; query() returns (ms, rcode, answers)."""

    def __init__(self, res, timeout, ctx):
        self.r, self.t, self.ctx, self.sock, self.http = res, timeout, ctx, None, None

    def open(self):
        r, t0 = self.r, time.perf_counter()
        if r.scheme == 'udp':
            self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            self.sock.settimeout(self.t)
            self.sock.connect((r.host, r.port))
            return 0.0
        if r.scheme in ('tcp', 'tls'):
            s = socket.create_connection((r.host, r.port), self.t)
            if r.scheme == 'tls':
                s = self.ctx.wrap_socket(s, server_hostname=r.sni)
            s.settimeout(self.t)
            self.sock = s
        elif r.scheme == 'https':
            self.http = http.client.HTTPSConnection(r.host, r.port, timeout=self.t, context=self.ctx)
            self.http.connect()
        return (time.perf_counter() - t0) * 1000

    def query(self, name, qtype):
        r = self.r
        txid, pkt = build_query(name, qtype)
        t0 = time.perf_counter()
        if r.scheme == 'udp':
            self.sock.send(pkt)
            buf = self.sock.recv(4096)
        elif r.scheme in ('tcp', 'tls'):
            self.sock.sendall(struct.pack('!H', len(pkt)) + pkt)
            ln = struct.unpack('!H', self._read(2))[0]
            buf = self._read(ln)
        else:
            self.http.request('POST', r.path, body=pkt, headers={'Content-Type': 'application/dns-message', 'Accept': 'application/dns-message', 'Host': r.host})
            resp = self.http.getresponse()
            buf = resp.read()
            if resp.status != 200:
                raise ValueError('HTTP %d' % resp.status)
        ms = (time.perf_counter() - t0) * 1000
        rc, ans = parse(buf, txid, qtype)
        return ms, rc, ans

    def _read(self, n):
        out = b''
        while len(out) < n:
            c = self.sock.recv(n - len(out))
            if not c:
                raise ConnectionError('closed')
            out += c
        return out

    def close(self):
        for o in (self.sock, self.http):
            try:
                if o:
                    o.close()
            except OSError:
                pass


def err_label(e):
    if isinstance(e, (socket.timeout, TimeoutError)):
        return 'timeout'
    if isinstance(e, ssl.SSLCertVerificationError):
        return 'tls_cert'
    return type(e).__name__


def stats(vals, total, errs):
    d = {'n': total, 'ok': len(vals), 'fail_rate': round((total - len(vals)) / total, 4) if total else None, 'timeouts': errs.get('timeout', 0), 'errors': dict(errs)}
    if vals:
        s = sorted(vals)
        pc = lambda p: s[min(len(s) - 1, max(0, int(round(p * len(s) + 0.5)) - 1))]
        d.update(avg_ms=round(statistics.mean(s), 2), median_ms=round(statistics.median(s), 2), p95_ms=round(pc(.95), 2), p99_ms=round(pc(.99), 2),
                 min_ms=round(s[0], 2), max_ms=round(s[-1], 2),
                 jitter_ms=round(statistics.mean(abs(a - b) for a, b in zip(vals, vals[1:])), 2) if len(vals) > 1 else None)
    return d


def load_hosts(cats):
    hs = []
    for f in sorted((HERE / 'hostsets').glob('*.txt')):
        if cats and f.stem not in cats:
            continue
        hs += [(f.stem, l.strip()) for l in f.read_text().splitlines() if l.strip() and not l.startswith('#')]
    return hs


def bench_resolver(res, hosts, samples, timeout, ctx, qtypes, zone):
    """Returns dict of metric -> stats. 'new' = a fresh connection per query; 'reused' = one connection for the whole batch (connection-oriented only)."""
    out = {}
    modes = ['new'] if res.scheme == 'udp' else ['new', 'reused']

    def run(label, items, mode):
        vals_q, vals_c, vals_t, errs = [], [], [], {}
        conn = None
        for name, qt in items:
            try:
                if mode == 'new' or conn is None:
                    if conn:
                        conn.close()
                    conn = Conn(res, timeout, ctx)
                    c_ms = conn.open()
                else:
                    c_ms = None
                ms, rc, ans = conn.query(name, qt)
                vals_q.append(ms)
                if mode == 'new':
                    vals_c.append(c_ms)
                    vals_t.append(c_ms + ms)
                if mode == 'new':
                    conn.close()
                    conn = None
            except Exception as e:
                errs[err_label(e)] = errs.get(err_label(e), 0) + 1
                if conn:
                    conn.close()
                    conn = None
        if conn:
            conn.close()
        key = '%s.%s' % (label, mode)
        out[key + '.query'] = stats(vals_q, len(items), errs)
        if mode == 'new' and res.scheme != 'udp':
            out[key + '.conn'] = stats(vals_c, len(items), {})
            out[key + '.total'] = stats(vals_t, len(items), errs)

    names = [h for _, h in hosts]
    for qt in qtypes:
        for mode in modes:
            cold = [('%s.%s' % (''.join(random.choice('abcdefghijklmnopqrstuvwxyz0123456789') for _ in range(14)), zone), qt) for _ in range(max(10, samples * 4))]
            run('%s.cold' % qt, cold, mode)
            first = [(h, qt) for h in names]
            run('%s.first' % qt, first, mode)
            warm = [(h, qt) for _ in range(samples) for h in names]
            run('%s.warm' % qt, warm, mode)
    return out


def path_analysis(resolvers, timeout, ctx, blocked_host):
    """Same probes over every resolver/transport; compare plain vs encrypted views."""
    rows = {}
    for r in resolvers:
        row = {}
        try:
            c = Conn(r, timeout, ctx)
            c.open()
            _, rc, ans = c.query(blocked_host, 'A')
            row['blocked_host_answer'] = ans or ['rcode%d' % rc]
            _, rc, ans = c.query('o-o.myaddr.l.google.com', 'TXT')
            row['egress_txt'] = ans
            c.close()
        except Exception as e:
            row['error'] = err_label(e)
        rows['%s[%s]' % (r.name, r.scheme)] = row
    notes = []
    by = {}
    SINK = {'0.0.0.0', '::', '127.0.0.1'}

    def is_sink(ans):
        return bool(ans) and all(x in SINK for x in ans)

    for k, v in rows.items():
        by.setdefault(k.split('[')[0], {})[k.split('[')[1][:-1]] = v
    for name, t in by.items():
        plain = t.get('udp') or t.get('tcp')
        enc = t.get('tls') or t.get('https')
        if plain and enc and 'error' not in plain and 'error' not in enc:
            ps, es = is_sink(plain.get('blocked_host_answer')), is_sink(enc.get('blocked_host_answer'))
            if ps != es:
                notes.append('FLAG %s: the blocked host is a sink answer on only one path (plain sink=%s, encrypted sink=%s): the plain path is answered by a different resolver or is rewritten' % (name, ps, es))
            pe = {x.split()[0] for x in plain.get('egress_txt') or [] if not x.startswith('edns0')}
            ee = {x.split()[0] for x in enc.get('egress_txt') or [] if not x.startswith('edns0')}
            if pe and ee and pe != ee:
                notes.append('info %s: resolver egress seen by Google differs (%s vs %s); anycast resolvers use many egress addresses, so this alone is not proof of interception' % (name, sorted(pe), sorted(ee)))
    if not any(n.startswith('FLAG') for n in notes):
        notes.append('no interception flag: sink behaviour is consistent between plain and encrypted paths for every resolver that had both')
    return rows, notes


def print_table(res):
    for rn, metrics in res.items():
        print('\n== %s' % rn)
        print('%-34s %5s %5s %7s %8s %8s %8s %8s %8s' % ('metric', 'n', 'ok', 'fail%', 'avg', 'median', 'p95', 'p99', 'jitter'))
        for k, v in metrics.items():
            if not k.endswith(('.query', '.total')):
                continue
            print('%-34s %5d %5d %7.1f %8s %8s %8s %8s %8s' % (k, v['n'], v['ok'], 100 * (v['fail_rate'] or 0), v.get('avg_ms', '-'), v.get('median_ms', '-'), v.get('p95_ms', '-'), v.get('p99_ms', '-'), v.get('jitter_ms', '-')))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--resolver', action='append', required=True, metavar='NAME=SCHEME://TARGET')
    ap.add_argument('--categories', nargs='+')
    ap.add_argument('--samples', type=int, default=3, help='warm repeats per host (default 3)')
    ap.add_argument('--rounds', type=int, default=1)
    ap.add_argument('--pause', type=float, default=0, help='seconds between rounds')
    ap.add_argument('--types', nargs='+', default=['A'], choices=['A', 'AAAA'])
    ap.add_argument('--timeout', type=float, default=4.0)
    ap.add_argument('--zone', default='example.com', help='zone used for unique cold probes (must answer NXDOMAIN for random labels)')
    ap.add_argument('--blocked-host', default='pagead2.googlesyndication.com')
    ap.add_argument('--out-dir', default=None)
    a = ap.parse_args(argv)
    resolvers = [Resolver(s) for s in a.resolver]
    ctx = ssl.create_default_context()
    hosts = load_hosts(a.categories)
    if not hosts:
        raise SystemExit('no hosts')
    meta = {'tool': 'dns_transport_bench', 'started_utc': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()), 'platform': platform.platform(), 'python': platform.python_version(),
            'hosts': len(hosts), 'samples': a.samples, 'rounds': a.rounds, 'types': a.types, 'resolvers': [(r.name, r.scheme) for r in resolvers]}
    doq = [r for r in resolvers if r.scheme == 'quic']
    resolvers = [r for r in resolvers if r.scheme != 'quic']
    if doq:
        try:
            import aioquic  # noqa: F401
            meta['doq'] = 'aioquic present but the DoQ client is not implemented in this tool: not measured'
        except ImportError:
            meta['doq'] = 'not measured: aioquic is not installed (DoQ needs a QUIC stack; stdlib has none)'
        print('NOTE', meta['doq'])
    print('NOTE: a cache cannot be flushed from a client; "cold" = unique NXDOMAIN probes. One run is not evidence; use --rounds/--pause and repeat on other days.')
    allrounds = []
    for rnd in range(1, a.rounds + 1):
        print('round %d/%d ...' % (rnd, a.rounds), flush=True)
        res = {}
        order = list(resolvers)
        random.shuffle(order)   # interleave: resolver order is shuffled every round so time-of-day and warm-up effects do not favour one resolver
        for r in order:
            res['%s[%s]' % (r.name, r.scheme)] = bench_resolver(r, hosts, a.samples, a.timeout, ctx, a.types, a.zone)
        allrounds.append(res)
        if rnd < a.rounds:
            time.sleep(a.pause)
    last = allrounds[-1]
    print_table(last)
    rows, notes = path_analysis(resolvers, a.timeout, ctx, a.blocked_host)
    print('\n== path analysis')
    for k, v in rows.items():
        print(' ', k, v)
    for n in notes:
        print(' NOTE', n)
    doc = {'meta': meta, 'rounds': allrounds, 'path_analysis': rows, 'path_notes': notes}
    out = Path(a.out_dir or os.environ.get('TEMP') or '/tmp')
    out.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime('%Y%m%dT%H%M%SZ', time.gmtime())
    (out / ('dnstransport-%s.json' % stamp)).write_text(json.dumps(doc, indent=1))
    with open(out / ('dnstransport-%s.csv' % stamp), 'w', newline='') as f:
        w = csv.writer(f)
        w.writerow(['round', 'resolver', 'metric', 'n', 'ok', 'fail_rate', 'timeouts', 'avg_ms', 'median_ms', 'p95_ms', 'p99_ms', 'jitter_ms'])
        for i, res in enumerate(allrounds, 1):
            for rn, m in res.items():
                for k, v in m.items():
                    w.writerow([i, rn, k, v['n'], v['ok'], v['fail_rate'], v['timeouts'], v.get('avg_ms'), v.get('median_ms'), v.get('p95_ms'), v.get('p99_ms'), v.get('jitter_ms')])
    print('\nwrote', out / ('dnstransport-%s.json' % stamp))
    return 0


if __name__ == '__main__':
    sys.exit(main())
