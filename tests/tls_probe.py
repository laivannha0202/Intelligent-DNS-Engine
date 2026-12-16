#!/usr/bin/env python3
"""Encrypted-DNS probe for the integration test (stdlib). Sends one A query over DoT (853) and DoH (POST, 443) to IP, verifying the server certificate
against CAFILE for HOST. Exit 0 only when the answer has rcode 0 and at least one A record.   usage: tls_probe.py IP HOST CAFILE|- (system store) [dot|doh|both] [name]"""
import http.client
import os
import socket
import ssl
import struct
import sys


def query(name):
    txid = os.urandom(2)
    q = b''.join(bytes([len(p)]) + p.encode() for p in name.split('.')) + b'\x00'
    return txid, txid + b'\x01\x00\x00\x01\x00\x00\x00\x00\x00\x00' + q + struct.pack('!HH', 1, 1)


def check(buf, txid):
    return buf[:2] == txid and (buf[3] & 15) == 0 and int.from_bytes(buf[6:8], 'big') >= 1


def dot(ip, host, ca, name):
    ctx = ssl.create_default_context(cafile=None if ca == "-" else ca)
    txid, pkt = query(name)
    with socket.create_connection((ip, 853), 8) as s, ctx.wrap_socket(s, server_hostname=host) as t:
        t.sendall(struct.pack('!H', len(pkt)) + pkt)
        n = struct.unpack('!H', t.recv(2))[0]
        buf = b''
        while len(buf) < n:
            buf += t.recv(n - len(buf))
    return check(buf, txid)


def doh(ip, host, ca, name):
    ctx = ssl.create_default_context(cafile=None if ca == "-" else ca)
    txid, pkt = query(name)
    c = http.client.HTTPSConnection(ip, 443, timeout=8, context=ctx)
    c.sock = ctx.wrap_socket(socket.create_connection((ip, 443), 8), server_hostname=host)
    c.request('POST', '/dns-query', body=pkt, headers={'Content-Type': 'application/dns-message', 'Accept': 'application/dns-message', 'Host': host})
    r = c.getresponse()
    return r.status == 200 and check(r.read(), txid)


if __name__ == '__main__':
    ip, host, ca = sys.argv[1:4]
    mode = sys.argv[4] if len(sys.argv) > 4 else 'both'
    name = sys.argv[5] if len(sys.argv) > 5 else 'example.com'
    ok = True
    for m, f in (('dot', dot), ('doh', doh)):
        if mode in (m, 'both'):
            try:
                r = f(ip, host, ca, name)
            except Exception as e:
                r = False
                print(m, 'error', type(e).__name__, e)
            print(m, 'OK' if r else 'FAIL')
            ok = ok and r
    sys.exit(0 if ok else 1)
