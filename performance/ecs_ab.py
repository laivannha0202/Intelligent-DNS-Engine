#!/usr/bin/env python3
"""ECS A/B for CDN mapping.  Stdlib only, Python >= 3.8.

Question: when a resolver in Tokyo answers for a client in Vietnam, does forwarding the client's /24 (EDNS Client Subnet) give CDN addresses that are CLOSER TO THE CLIENT
than answers without ECS (which the CDN maps to the resolver's own location)?
Two steps, deliberately separate because they run on different machines:
  resolve  (run ON THE RESOLVER HOST, e.g. the VPS)   python ecs_ab.py resolve --upstream 8.8.8.8 --ecs 203.0.113.0/24 [--categories ...] --out ips.json
           Asks each host of the host sets (performance/hostsets/*.txt) for A records twice: without ECS and with the given client subnet. The subnet is an
           ARGUMENT: it is never stored in the repository and only the resulting addresses are written.
  connect  (run ON THE CLIENT, the machine whose view matters)   python ecs_ab.py connect --in ips.json --out result.json
           TCP-connects (port 443, --rounds times) to every address of both answer sets and reports, per category, the median of each host's best address
           and the share of hosts for which ECS gave a faster set.  TCP connect time is a proxy for path RTT, not a download-speed measurement.
Read the result as one client, one network, one moment."""
import argparse
import json
import os
import random
import socket
import statistics
import struct
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent


def hosts(cats):
    out = {}
    for f in sorted((HERE / 'hostsets').glob('*.txt')):
        if cats and f.stem not in cats:
            continue
        out[f.stem] = [l.strip() for l in f.read_text().splitlines() if l.strip() and not l.startswith('#')]
    return out


def ecs_opt(cidr):
    ip, _, plen = cidr.partition('/')
    plen = int(plen or 24)
    addr = socket.inet_aton(ip)[:(plen + 7) // 8]
    data = struct.pack('!HBB', 1, plen, 0) + addr
    return struct.pack('!HH', 8, len(data)) + data


def resolve_a(upstream, name, cidr=None, timeout=4):
    txid = os.urandom(2)
    q = b''.join(bytes([len(p)]) + p.encode('idna') for p in name.split('.')) + b'\x00'
    opt = ecs_opt(cidr) if cidr else b''
    pkt = txid + b'\x01\x20\x00\x01\x00\x00\x00\x00\x00\x01' + q + struct.pack('!HH', 1, 1) + b'\x00\x00\x29\x04\xd0\x00\x00\x00\x00' + struct.pack('!H', len(opt)) + opt
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.settimeout(timeout)
    try:
        s.sendto(pkt, (upstream, 53))
        while True:
            data, _ = s.recvfrom(4096)
            if data[:2] == txid:
                break
    except socket.timeout:
        return []
    finally:
        s.close()
    return parse_a(data)


def skip_name(d, o):
    while True:
        l = d[o]
        if l == 0:
            return o + 1
        if l & 0xC0 == 0xC0:
            return o + 2
        o += l + 1


def parse_a(d):
    qd, an = struct.unpack('!HH', d[4:8])
    o = 12
    for _ in range(qd):
        o = skip_name(d, o) + 4
    ips = []
    for _ in range(an):
        o = skip_name(d, o)
        t, c, ttl, rl = struct.unpack('!HHIH', d[o:o + 10])
        o += 10
        if t == 1 and rl == 4:
            ips.append(socket.inet_ntoa(d[o:o + 4]))
        o += rl
    return ips


def cmd_resolve(a):
    res = {}
    dot = None
    if a.upstream.startswith('tls://'):   # DoT upstream (e.g. a private gateway): no ECS can be sent, so 'ecs' repeats the plain answer
        sys.path.insert(0, str(HERE))
        from longtail_ab import DoT
        dot = DoT(a.upstream)

    def ask(h, cidr=None):
        if dot is None:
            return resolve_a(a.upstream, h, cidr)
        dot.last = None
        dot.query(h, 4)
        return parse_a(dot.last) if dot.last else []
    for cat, hs in hosts(a.categories).items():
        for h in hs:
            n = ask(h)
            res[h] = {'cat': cat, 'noecs': n, 'ecs': n if dot is not None else ask(h, a.ecs)}
            time.sleep(0.05)
    Path(a.out).write_text(json.dumps({'upstream': a.upstream, 'when': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()), 'hosts': res}, indent=1))
    same = sum(1 for v in res.values() if sorted(v['noecs']) == sorted(v['ecs']))
    print('resolved %d hosts; identical answer sets with and without ECS: %d' % (len(res), same))


def tcp_ms(ip, port=443, timeout=3):
    s = socket.socket()
    s.settimeout(timeout)
    t0 = time.perf_counter()
    try:
        s.connect((ip, port))
        return (time.perf_counter() - t0) * 1000
    except OSError:
        return None
    finally:
        s.close()


def best(ips, rounds):
    v = {}
    for ip in ips:
        t = [x for x in (tcp_ms(ip) for _ in range(rounds)) if x is not None]
        if t:
            v[ip] = statistics.median(t)
    return min(v.values()) if v else None


def cmd_connect(a):
    d = json.loads(Path(a.inp).read_text())['hosts']
    cats = {}
    names = list(d)
    random.Random(1).shuffle(names)
    for h in names:
        e = d[h]
        n = best(e['noecs'], a.rounds)
        w = best(e['ecs'], a.rounds)
        if n is None or w is None:
            continue
        cats.setdefault(e['cat'], []).append((n, w, sorted(e['noecs']) == sorted(e['ecs'])))
    rows = {}
    allr = []
    for c, v in sorted(cats.items()):
        allr += v
        rows[c] = {'hosts': len(v), 'median_noecs_ms': round(statistics.median(x[0] for x in v), 1), 'median_ecs_ms': round(statistics.median(x[1] for x in v), 1),
                   'ecs_faster_by_>5ms': sum(1 for x in v if x[0] - x[1] > 5), 'ecs_slower_by_>5ms': sum(1 for x in v if x[1] - x[0] > 5), 'identical_sets': sum(1 for x in v if x[2])}
    rows['ALL'] = {'hosts': len(allr), 'median_noecs_ms': round(statistics.median(x[0] for x in allr), 1), 'median_ecs_ms': round(statistics.median(x[1] for x in allr), 1),
                   'ecs_faster_by_>5ms': sum(1 for x in allr if x[0] - x[1] > 5), 'ecs_slower_by_>5ms': sum(1 for x in allr if x[1] - x[0] > 5), 'identical_sets': sum(1 for x in allr if x[2])} if allr else {}
    out = {'when': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()), 'rounds': a.rounds, 'categories': rows}
    print(json.dumps(out, indent=1))
    if a.out:
        Path(a.out).write_text(json.dumps(out, indent=1))


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    sp = ap.add_subparsers(dest='cmd', required=True)
    r = sp.add_parser('resolve')
    r.add_argument('--upstream', default='8.8.8.8')
    r.add_argument('--ecs', required=True, help='client subnet to forward, e.g. 203.0.113.0/24')
    r.add_argument('--categories', nargs='+')
    r.add_argument('--out', required=True)
    c = sp.add_parser('connect')
    c.add_argument('--in', dest='inp', required=True)
    c.add_argument('--rounds', type=int, default=3)
    c.add_argument('--out')
    a = ap.parse_args()
    cmd_resolve(a) if a.cmd == 'resolve' else cmd_connect(a)


if __name__ == '__main__':
    sys.exit(main())
