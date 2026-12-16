#!/usr/bin/env python3
"""dns_bench.py - per-host, per-resolver DNS / TCP / TLS / HTTP latency benchmark.

Stdlib only. Python >= 3.8. Linux, macOS, Windows.
Each phase (dns, tcp, tls, http) is measured separately; no metric includes
another phase's time. See README.md for methodology and limits.

Examples:
  python dns_bench.py
  python dns_bench.py --resolver google=8.8.8.8 --resolver cf=1.1.1.1 --samples 10 --rounds 3 --pause 600
  python dns_bench.py --categories google meta --samples 5
  python dns_bench.py --compare before.json after.json
"""

import argparse
import csv
import datetime
import ipaddress
import json
import math
import os
import platform
import random
import socket
import ssl
import statistics
import struct
import sys
import tempfile
import time
import urllib.parse
import urllib.request

VERSION = "1.0"
DOH_URL = "https://dns.google/resolve"
ECS_NAME = "o-o.myaddr.l.google.com"
GOOGLE_RESOLVERS = ("8.8.8.8", "8.8.4.4")
MAX_READ = 1024 * 1024          # max bytes read per HTTP GET (headers included)
MIN_KIBPS_BYTES = 16 * 1024     # throughput only computed when >= 16 KiB was read
LOW_N = 5                       # compare warns when either side has fewer samples
UA = "intelligent-dns-bench/" + VERSION
HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_HOSTSETS = os.path.join(HERE, "hostsets")
DEFAULT_OUT = os.path.join(tempfile.gettempdir(), "intelligent-dns-bench")
QTYPES = {"A": 1, "AAAA": 28}
HTTP_METRICS = ("http.status", "http.ttfb", "http.total", "http.small_object_kibps")
CSV_FIELDS = ["run_id", "round", "timestamp_utc", "resolver", "category", "host", "metric",
              "sample_index", "ok", "value_ms", "error", "detail"]


# --------------------------------------------------------------------------- inputs
def load_hostsets(path, only):
    sets, seen, cats = [], set(), set()
    for fn in sorted(os.listdir(path)):
        cat, ext = os.path.splitext(fn)
        if ext != ".txt":
            continue
        cats.add(cat)
        if only and cat not in only:
            continue
        with open(os.path.join(path, fn), encoding="utf-8") as fh:
            for line in fh:
                host = line.split("#", 1)[0].strip().lower().rstrip(".")
                if host and host not in seen:  # first category wins on duplicates
                    seen.add(host)
                    sets.append((cat, host))
    if only and set(only) - cats:
        raise SystemExit("unknown categories: %s" % ", ".join(sorted(set(only) - cats)))
    if not sets:
        raise SystemExit("no hosts loaded from %s" % path)
    return sets


def parse_resolver(spec):
    if spec == "system":
        return {"name": "system", "ip": None, "port": None}
    if "=" not in spec:
        raise argparse.ArgumentTypeError("expected NAME=IP[:PORT] or 'system', got %r" % spec)
    name, addr = spec.split("=", 1)
    if addr.startswith("["):                       # [v6]:port
        host, _, rest = addr[1:].partition("]")
        port = int(rest[1:]) if rest.startswith(":") else 53
    elif addr.count(":") == 1:                     # v4:port
        host, port_s = addr.split(":")
        port = int(port_s)
    else:                                          # bare v4 or v6
        host, port = addr, 53
    ipaddress.ip_address(host)                     # validates
    return {"name": name, "ip": host, "port": port}


# --------------------------------------------------------------------------- DNS wire
def encode_name(name):
    out = bytearray()
    for label in name.split("."):
        raw = label.encode("ascii")
        if not raw or len(raw) > 63:
            raise ValueError("bad DNS label in %r" % name)
        out.append(len(raw))
        out += raw
    out.append(0)
    return bytes(out)


def build_query(name, qtype, txid):
    header = struct.pack(">HHHHHH", txid, 0x0100, 1, 0, 0, 0)  # RD set
    return header + encode_name(name) + struct.pack(">HH", QTYPES[qtype], 1)


def _skip_name(buf, off):
    while True:
        ln = buf[off]
        if ln & 0xC0 == 0xC0:
            return off + 2
        if ln == 0:
            return off + 1
        off += 1 + ln


def parse_response(buf, txid):
    rid, flags, qd, an = struct.unpack(">HHHH", buf[:8])
    if rid != txid or not (flags & 0x8000):
        raise ValueError("not a matching response")
    off = 12
    for _ in range(qd):
        off = _skip_name(buf, off) + 4
    addrs = []
    for _ in range(an):
        off = _skip_name(buf, off)
        rtype, _cls, _ttl, rdlen = struct.unpack(">HHIH", buf[off:off + 10])
        off += 10
        rdata = buf[off:off + rdlen]
        off += rdlen
        if rtype == 1 and rdlen == 4:
            addrs.append(socket.inet_ntop(socket.AF_INET, rdata))
        elif rtype == 28 and rdlen == 16:
            addrs.append(socket.inet_ntop(socket.AF_INET6, rdata))
    return {"rcode": flags & 0x000F, "tc": bool(flags & 0x0200), "addrs": addrs}


def udp_query(ip, port, name, qtype, timeout):
    """Return (ms, parsed, src_ip). Packets with a foreign transaction id are ignored."""
    txid = random.randint(1, 0xFFFF)
    pkt = build_query(name, qtype, txid)
    fam = socket.AF_INET6 if ":" in ip else socket.AF_INET
    with socket.socket(fam, socket.SOCK_DGRAM) as s:
        t0 = time.perf_counter()
        s.sendto(pkt, (ip, port))
        deadline = t0 + timeout
        while True:
            left = deadline - time.perf_counter()
            if left <= 0:
                raise socket.timeout("no response")
            s.settimeout(left)
            data, src = s.recvfrom(4096)
            t1 = time.perf_counter()
            try:
                return (t1 - t0) * 1000.0, parse_response(data, txid), src[0]
            except (ValueError, IndexError, struct.error):
                continue


def udp_answer(res, host, qtype, timeout):
    want6 = qtype == "AAAA"
    try:
        ms, parsed, src = udp_query(res["ip"], res["port"], host, qtype, timeout)
    except socket.timeout:
        return {"ms": None, "rcode": None, "addrs": [], "src": None, "tc": False, "error": "timeout"}
    except OSError as e:
        return {"ms": None, "rcode": None, "addrs": [], "src": None, "tc": False,
                "error": "os_error(%s)" % e.errno}
    addrs = [a for a in parsed["addrs"] if (":" in a) == want6]
    return {"ms": ms, "rcode": parsed["rcode"], "addrs": addrs, "src": src,
            "tc": parsed["tc"], "error": None}


def resolve(res, host, qtype, timeout):
    """Resolve host/qtype with one resolver. Returns dict ms, addrs, error, detail."""
    if res["ip"] is None:  # system resolver: OS API, no raw packet control
        fam = socket.AF_INET6 if qtype == "AAAA" else socket.AF_INET
        t0 = time.perf_counter()
        try:
            infos = socket.getaddrinfo(host, 443, fam, socket.SOCK_STREAM)
        except socket.gaierror as e:
            return {"ms": None, "addrs": [], "error": "gai_error(%s)" % e.errno,
                    "detail": "system resolver cannot tell NODATA from NXDOMAIN"}
        ms = (time.perf_counter() - t0) * 1000.0
        addrs = []
        for info in infos:
            if info[4][0] not in addrs:
                addrs.append(info[4][0])
        return {"ms": ms, "addrs": addrs, "error": None, "detail": ""}

    r = udp_answer(res, host, qtype, timeout)
    if r["error"]:
        return {"ms": None, "addrs": [], "error": r["error"], "detail": ""}
    if r["src"] != res["ip"]:
        return {"ms": None, "addrs": [], "error": "src_mismatch", "detail": "from=%s" % r["src"]}
    detail = "tc" if r["tc"] else ""
    if r["rcode"] == 3:
        return {"ms": None, "addrs": [], "error": "nxdomain", "detail": detail}
    if r["rcode"] != 0:
        return {"ms": None, "addrs": [], "error": "rcode_%d" % r["rcode"], "detail": detail}
    if not r["addrs"]:
        return {"ms": r["ms"], "addrs": [], "error": None, "detail": "nodata"}
    return {"ms": r["ms"], "addrs": r["addrs"], "error": None, "detail": detail}


# --------------------------------------------------------------------------- TCP / TLS / HTTP
def err_label(e):
    if isinstance(e, socket.timeout):
        return "timeout"
    if isinstance(e, ssl.SSLCertVerificationError):
        return "cert_error"
    if isinstance(e, ssl.SSLError):
        return "tls_error"
    if isinstance(e, ConnectionRefusedError):
        return "refused"
    if isinstance(e, OSError):
        return "os_error(%s)" % e.errno
    return "error(%s)" % type(e).__name__


def tcp_open(ip, port, timeout):
    fam = socket.AF_INET6 if ":" in ip else socket.AF_INET
    s = socket.socket(fam, socket.SOCK_STREAM)
    s.settimeout(timeout)
    try:
        t0 = time.perf_counter()
        s.connect((ip, port))
        ms = (time.perf_counter() - t0) * 1000.0
    except BaseException:
        s.close()
        raise
    return s, ms


def sample_tcp(ip, timeout):
    try:
        sock, ms = tcp_open(ip, 443, timeout)
    except Exception as e:  # noqa: BLE001 - every failure is a recorded sample
        return {"ms": None, "error": err_label(e), "detail": ""}
    sock.close()
    return {"ms": ms, "error": None, "detail": ""}


def sample_tls(ip, host, ctx, timeout):
    conn = None
    try:
        sock, _ = tcp_open(ip, 443, timeout)   # TCP connect happens here, NOT timed
        conn = sock
        conn = ctx.wrap_socket(sock, server_hostname=host, do_handshake_on_connect=False)
        t0 = time.perf_counter()
        conn.do_handshake()                    # only the handshake is timed
        ms = (time.perf_counter() - t0) * 1000.0
        return {"ms": ms, "error": None, "detail": conn.version() or ""}
    except Exception as e:  # noqa: BLE001
        detail = getattr(e, "verify_message", "") or ""
        return {"ms": None, "error": err_label(e), "detail": str(detail)[:120]}
    finally:
        if conn is not None:
            conn.close()


def _status_code(head):
    parts = head.split(b"\r\n", 1)[0].split()
    if len(parts) >= 2 and parts[0].startswith(b"HTTP/") and parts[1].isdigit():
        return int(parts[1])
    return -1


def sample_http(ip, host, ctx, timeout):
    """GET / once over a fresh TLS connection. Reads at most MAX_READ bytes."""
    conn = None
    req = ("GET / HTTP/1.1\r\nHost: %s\r\nUser-Agent: %s\r\nAccept: */*\r\n"
           "Accept-Encoding: identity\r\nConnection: close\r\n\r\n" % (host, UA)).encode("ascii")
    try:
        sock, _ = tcp_open(ip, 443, timeout)
        conn = sock
        conn = ctx.wrap_socket(sock, server_hostname=host)   # handshake NOT timed here
        t0 = time.perf_counter()
        conn.sendall(req)
        first, total, head, status = None, 0, b"", None
        while total < MAX_READ:
            chunk = conn.recv(min(65536, MAX_READ - total))
            if not chunk:
                break
            if first is None:
                first = time.perf_counter()
            total += len(chunk)
            if status is None:
                head += chunk
                if b"\r\n" in head:
                    status = _status_code(head)
        t_end = time.perf_counter()
    except Exception as e:  # noqa: BLE001
        return {"status": None, "error": err_label(e), "detail": "", "ttfb_ms": None,
                "total_ms": None, "kibps": None}
    finally:
        if conn is not None:
            conn.close()
    if first is None:
        return {"status": None, "error": "no_response", "detail": "", "ttfb_ms": None,
                "total_ms": None, "kibps": None}
    if status is None or status < 0:
        return {"status": status, "error": "bad_status_line", "detail": "", "ttfb_ms": None,
                "total_ms": None, "kibps": None}
    detail = "status=%d bytes=%d" % (status, total)
    if status >= 400:  # 4xx/5xx are failures, not successful content loads
        return {"status": status, "error": "http_%dxx" % (status // 100), "detail": detail,
                "ttfb_ms": None, "total_ms": None, "kibps": None}
    window = t_end - first
    kibps = (total / 1024.0) / window if (window > 0 and total >= MIN_KIBPS_BYTES) else None
    return {"status": status, "error": None, "detail": detail,
            "ttfb_ms": (first - t0) * 1000.0, "total_ms": (t_end - t0) * 1000.0, "kibps": kibps}


# --------------------------------------------------------------------------- DoH checks
def doh_json(name, qtype, timeout):
    url = DOH_URL + "?" + urllib.parse.urlencode({"name": name, "type": qtype})
    req = urllib.request.Request(url, headers={"Accept": "application/dns-json", "User-Agent": UA})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read(MAX_READ).decode("utf-8"))


def doh_a(host, timeout):
    data = doh_json(host, "A", timeout)
    addrs = [a.get("data") for a in data.get("Answer", []) if a.get("type") == 1]
    return {"rcode": data.get("Status"), "addrs": addrs}


def is_special(addr):
    ip = ipaddress.ip_address(addr)
    return (ip.is_private or ip.is_loopback or ip.is_unspecified or ip.is_link_local
            or ip.is_reserved or ip.is_multicast)


def ecs_check(timeout):
    try:
        data = doh_json(ECS_NAME, "TXT", timeout)
    except Exception as e:  # noqa: BLE001
        return {"error": err_label(e)}
    txts = [a.get("data") for a in data.get("Answer", [])]
    subnet = next((t.split(" ", 1)[1] for t in txts
                   if t and t.startswith("edns0-client-subnet ")), None)
    return {"error": None, "status": data.get("Status"), "txt_answers": txts,
            "edns_client_subnet": subnet,
            "note": "reports the egress address Google sees for this machine; shared only with dns.google"}


def interception_check(res, hosts, timeout):
    rows, counts = [], {}
    for _cat, host in hosts:
        udp = udp_answer(res, host, "A", timeout)
        doh_err, doh = None, None
        try:
            doh = doh_a(host, timeout)
        except Exception as e:  # noqa: BLE001
            doh_err = err_label(e)
        if udp["error"]:
            verdict = "udp_error"
        elif udp["src"] != res["ip"]:
            verdict = "src_mismatch"
        elif doh_err:
            verdict = "doh_error"
        elif udp["rcode"] != doh["rcode"]:
            verdict = "rcode_mismatch"
        elif any(is_special(a) for a in udp["addrs"]) and not any(is_special(a) for a in doh["addrs"]):
            verdict = "suspicious_special_answer"
        elif set(udp["addrs"]) != set(doh["addrs"]):
            verdict = "answer_mismatch"
        else:
            verdict = "match"
        counts[verdict] = counts.get(verdict, 0) + 1
        rows.append({"host": host, "verdict": verdict, "udp_rcode": udp["rcode"],
                     "udp_addrs": udp["addrs"], "udp_error": udp["error"],
                     "doh_rcode": doh["rcode"] if doh else None,
                     "doh_addrs": doh["addrs"] if doh else [], "doh_error": doh_err})
    return {"resolver": res["name"], "resolver_ip": res["ip"], "reference": DOH_URL,
            "compared": len(rows), "counts": counts,
            "note": "CDN answers are location-dependent; answer_mismatch is a flag to inspect, not proof of interception",
            "rows": rows}


def run_checks(resolvers, hosts, timeout):
    out = {"ecs": ecs_check(timeout), "interception": []}
    for res in resolvers:
        if res["ip"] is None:
            out["interception"].append({"resolver": "system", "skipped":
                                        "system resolver has no raw UDP path; pass NAME=IP to check"})
        elif res["ip"] not in GOOGLE_RESOLVERS:
            out["interception"].append({"resolver": res["name"], "skipped":
                                        "only Google DoH is used as reference; it is the same resolver only for 8.8.8.8/8.8.4.4"})
        else:
            out["interception"].append(interception_check(res, hosts, timeout))
    return out


# --------------------------------------------------------------------------- runner
def emit(out, meta, rnd, res, cat, host, metric, idx, ok, value, error, detail):
    out.append({"run_id": meta["run_id"], "round": rnd, "timestamp_utc": meta["ts"],
                "resolver": res["name"], "category": cat, "host": host, "metric": metric,
                "sample_index": idx, "ok": bool(ok),
                "value_ms": None if value is None else round(value, 3),
                "error": error or "", "detail": detail or ""})


def run_round(rnd, meta, hosts, resolvers, samples, timeout, tls_ctx, out):
    addr = {}
    # Phase 1: DNS (A and AAAA). Sample 0 = 'first', samples 1.. = 'repeat'.
    for res in resolvers:
        for cat, host in hosts:
            for qtype in ("A", "AAAA"):
                for i in range(samples):
                    label = "first" if i == 0 else "repeat"
                    r = resolve(res, host, qtype, timeout)
                    if i == 0 and r["addrs"] and (res["name"], host) not in addr:
                        addr[(res["name"], host)] = r["addrs"][0]
                    ok = r["error"] is None
                    emit(out, meta, rnd, res, cat, host, "dns.%s.%s" % (qtype, label), i,
                         ok, r["ms"] if ok else None, r["error"], r["detail"])
    # Phase 2: TCP connect to the address the resolver returned (first A, else first AAAA).
    for res in resolvers:
        for cat, host in hosts:
            ip = addr.get((res["name"], host))
            for i in range(samples):
                if ip is None:
                    emit(out, meta, rnd, res, cat, host, "tcp.connect", i, False, None, "no_address", "")
                    continue
                r = sample_tcp(ip, timeout)
                ok = r["error"] is None
                emit(out, meta, rnd, res, cat, host, "tcp.connect", i, ok,
                     r["ms"] if ok else None, r["error"], ip)
    # Phase 3: TLS handshake only (certificate validation ON).
    for res in resolvers:
        for cat, host in hosts:
            ip = addr.get((res["name"], host))
            for i in range(samples):
                if ip is None:
                    emit(out, meta, rnd, res, cat, host, "tls.handshake", i, False, None, "no_address", "")
                    continue
                r = sample_tls(ip, host, tls_ctx, timeout)
                ok = r["error"] is None
                emit(out, meta, rnd, res, cat, host, "tls.handshake", i, ok,
                     r["ms"] if ok else None, r["error"], r["detail"] or ip)
    # Phase 4: HTTP GET / (status, TTFB, total, small-object throughput).
    for res in resolvers:
        for cat, host in hosts:
            ip = addr.get((res["name"], host))
            for i in range(samples):
                if ip is None:
                    for m in HTTP_METRICS:
                        emit(out, meta, rnd, res, cat, host, m, i, False, None, "no_address", "")
                    continue
                r = sample_http(ip, host, tls_ctx, timeout)
                if r["error"]:
                    for m in HTTP_METRICS:
                        emit(out, meta, rnd, res, cat, host, m, i, False, None, r["error"], r["detail"])
                    continue
                emit(out, meta, rnd, res, cat, host, "http.status", i, True, None, "", r["detail"])
                emit(out, meta, rnd, res, cat, host, "http.ttfb", i, True, r["ttfb_ms"], "", r["detail"])
                emit(out, meta, rnd, res, cat, host, "http.total", i, True, r["total_ms"], "", r["detail"])
                kib_ok = r["kibps"] is not None
                emit(out, meta, rnd, res, cat, host, "http.small_object_kibps", i, kib_ok,
                     r["kibps"], "" if kib_ok else "read<16KiB", r["detail"])


def _mean(v):
    return sum(v) / len(v)


def _pct(sv, p):  # nearest-rank percentile on a sorted list
    return sv[max(1, math.ceil(p / 100.0 * len(sv))) - 1]


def summarize(samples):
    groups, order = {}, []
    for s in samples:
        key = (s["resolver"], s["host"], s["metric"])
        if key not in groups:
            groups[key] = []
            order.append(key)
        groups[key].append(s)
    rows = []
    for key in order:
        rs = groups[key]
        n = len(rs)
        n_ok = sum(1 for r in rs if r["ok"])
        vals = [r["value_ms"] for r in rs if r["ok"] and r["value_ms"] is not None]
        sv = sorted(vals)
        seq = [v for v in vals]  # sample order, ok only
        jitter = _mean([abs(b - a) for a, b in zip(seq, seq[1:])]) if len(seq) >= 2 else None
        item = {"key": "|".join(key), "resolver": key[0], "category": rs[0]["category"],
                "host": key[1], "metric": key[2], "n": n, "n_ok": n_ok,
                "fail_rate": round(1.0 - n_ok / n, 4), "n_value": len(vals)}
        if vals:
            item.update({"avg_ms": round(_mean(vals), 3), "median_ms": round(statistics.median(vals), 3),
                         "p95_ms": round(_pct(sv, 95), 3), "p99_ms": round(_pct(sv, 99), 3),
                         "min_ms": round(sv[0], 3), "max_ms": round(sv[-1], 3),
                         "stdev_ms": round(statistics.stdev(vals), 3) if len(vals) >= 2 else None,
                         "jitter_ms": round(jitter, 3) if jitter is not None else None})
        else:
            item.update({k: None for k in ("avg_ms", "median_ms", "p95_ms", "p99_ms", "min_ms",
                                           "max_ms", "stdev_ms", "jitter_ms")})
        rows.append(item)
    return rows


def print_summary(rows):
    print("%-10s %-26s %-26s %4s %6s %9s %9s %9s" %
          ("resolver", "host", "metric", "n", "fail%", "avg_ms", "med_ms", "p95_ms"))
    for r in rows:
        def f(x):
            return "-" if x is None else "%.1f" % x
        print("%-10s %-26s %-26s %4d %6.1f %9s %9s %9s" %
              (r["resolver"], r["host"][:26], r["metric"][:26], r["n"], r["fail_rate"] * 100,
               f(r.get("avg_ms")), f(r.get("median_ms")), f(r.get("p95_ms"))))


def write_outputs(out_dir, run_id, doc, samples):
    os.makedirs(out_dir, exist_ok=True)
    jpath = os.path.join(out_dir, run_id + ".json")
    cpath = os.path.join(out_dir, run_id + ".csv")
    with open(jpath, "w", encoding="utf-8") as fh:
        json.dump(doc, fh, indent=2)
    with open(cpath, "w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=CSV_FIELDS)
        w.writeheader()
        for s in samples:
            w.writerow(s)
    return jpath, cpath


# --------------------------------------------------------------------------- compare
def compare(before_path, after_path):
    with open(before_path, encoding="utf-8") as fh:
        a = json.load(fh)
    with open(after_path, encoding="utf-8") as fh:
        b = json.load(fh)
    ha, hb = set(a["params"]["hosts"]), set(b["params"]["hosts"])
    print("before: run %s  %s" % (a["run_id"], a["started_utc"]))
    print("after : run %s  %s" % (b["run_id"], b["started_utc"]))
    if ha != hb:
        print("WARNING: host sets differ; only common hosts compared. only_before=%d only_after=%d"
              % (len(ha - hb), len(hb - ha)))
    sa = {s["key"]: s for s in a["summary"]}
    sb = {s["key"]: s for s in b["summary"]}
    keys = sorted(set(sa) & set(sb))
    if not keys:
        raise SystemExit("no common resolver/host/metric keys")

    def f(x):
        return "-" if x is None else "%.1f" % x

    def d(x, y):
        return "-" if x is None or y is None else "%+.1f" % (y - x)

    print("%-10s %-24s %-24s %9s %9s %9s %9s %9s %9s %9s %9s %9s" % (
        "resolver", "host", "metric", "n_bef", "n_aft", "avg_bef", "avg_aft", "d_avg",
        "d_med", "d_p95", "fail_bef", "fail_aft"))
    low = False
    for k in keys:
        x, y = sa[k], sb[k]
        if min(x["n"], y["n"]) < LOW_N:
            low = True
        print("%-10s %-24s %-24s %9d %9d %9s %9s %9s %9s %9s %8.1f%% %8.1f%%" % (
            x["resolver"], x["host"][:24], x["metric"][:24], x["n"], y["n"],
            f(x.get("avg_ms")), f(y.get("avg_ms")), d(x.get("avg_ms"), y.get("avg_ms")),
            d(x.get("median_ms"), y.get("median_ms")), d(x.get("p95_ms"), y.get("p95_ms")),
            x["fail_rate"] * 100, y["fail_rate"] * 100))
    print("Deltas are after - before (ms; fail in percentage points). n = attempts per side.")
    if low:
        print("WARNING: some rows have fewer than %d samples; those deltas are not evidence." % LOW_N)
    print("A single pair of runs does not establish a trend; use several rounds/time windows.")


# --------------------------------------------------------------------------- main
def main(argv=None):
    ap = argparse.ArgumentParser(description="Per-host, per-resolver DNS/TCP/TLS/HTTP benchmark.")
    ap.add_argument("--hostsets", default=DEFAULT_HOSTSETS, help="dir with CATEGORY.txt files")
    ap.add_argument("--categories", nargs="+", metavar="CAT", help="limit to these categories")
    ap.add_argument("--resolver", action="append", default=[], metavar="NAME=IP[:PORT]|system",
                    help="repeatable; default: system")
    ap.add_argument("--samples", type=int, default=10, help="samples per host per metric (default 10)")
    ap.add_argument("--rounds", type=int, default=1, help="rounds (time windows) (default 1)")
    ap.add_argument("--pause", type=float, default=0.0, help="seconds between rounds")
    ap.add_argument("--timeout", type=float, default=8.0, help="per-operation timeout seconds")
    ap.add_argument("--out-dir", default=DEFAULT_OUT, help="output dir (default: system temp)")
    ap.add_argument("--compare", nargs=2, metavar=("BEFORE.json", "AFTER.json"))
    args = ap.parse_args(argv)

    if args.compare:
        compare(args.compare[0], args.compare[1])
        return 0
    if args.samples < 1 or args.rounds < 1 or args.pause < 0 or args.timeout <= 0:
        ap.error("samples/rounds must be >= 1, pause >= 0, timeout > 0")

    resolvers = [parse_resolver(s) for s in (args.resolver or ["system"])]
    hosts = load_hostsets(args.hostsets, args.categories)
    now = datetime.datetime.now(datetime.timezone.utc)
    run_id = now.strftime("%Y%m%dT%H%M%SZ") + "-" + os.urandom(3).hex()
    meta = {"run_id": run_id, "ts": now.isoformat(timespec="seconds")}
    tls_ctx = ssl.create_default_context()     # CERT_REQUIRED + check_hostname
    print("run %s: %d hosts, resolvers=%s, samples=%d, rounds=%d"
          % (run_id, len(hosts), [r["name"] for r in resolvers], args.samples, args.rounds),
          file=sys.stderr)
    print("NOTE: DNS latency alone does not determine CDN performance; one run is not evidence.",
          file=sys.stderr)

    samples = []
    for rnd in range(1, args.rounds + 1):
        print("round %d/%d ..." % (rnd, args.rounds), file=sys.stderr)
        run_round(rnd, meta, hosts, resolvers, args.samples, args.timeout, tls_ctx, samples)
        if rnd < args.rounds and args.pause > 0:
            time.sleep(args.pause)

    checks = run_checks(resolvers, hosts, args.timeout)
    summary = summarize(samples)
    doc = {
        "schema": "intelligent-dns-bench/1",
        "tool": {"name": "dns_bench.py", "version": VERSION},
        "run_id": run_id,
        "started_utc": meta["ts"],
        "platform": platform.platform(),
        "python": sys.version.split()[0],
        "params": {"resolvers": resolvers, "samples": args.samples, "rounds": args.rounds,
                   "pause_s": args.pause, "timeout_s": args.timeout,
                   "hosts": [h for _c, h in hosts],
                   "hostsets": {c: [h for cc, h in hosts if cc == c]
                                for c in sorted(set(c for c, _ in hosts))}},
        "checks": checks,
        "summary": summary,
        "samples": samples,
    }
    jpath, cpath = write_outputs(args.out_dir, run_id, doc, samples)
    print_summary(summary)
    print("\nwrote %s\nwrote %s" % (jpath, cpath), file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
