"""SSRF-safe HTTPS fetcher for untrusted URLs (discovered sources, registries).  Stdlib only, Python >= 3.8.

Guarantees: https only; no credentials in URL; port 443 only; every address the host resolves to must be a global
unicast address (no loopback, private, link-local/cloud-metadata, multicast, reserved); the connection is made to the
address that was validated (no second DNS lookup -> no DNS-rebinding window); every redirect is re-validated; body size
and redirect count are capped; no content-encoding is requested, so there is no decompression to bomb."""
import http.client
import ipaddress
import socket
import ssl
import urllib.error
import urllib.parse
import urllib.request


class UnsafeURL(ValueError):
    pass


def _check_ip(ip):
    a = ipaddress.ip_address(ip)
    if getattr(a, 'ipv4_mapped', None):
        a = a.ipv4_mapped
    if not a.is_global or a.is_multicast:
        raise UnsafeURL('non-global address %s' % ip)
    return str(a)


def resolve(host, port=443):
    """Return validated addresses for host or raise UnsafeURL."""
    try:
        ipaddress.ip_address(host)
        return [_check_ip(host)]
    except UnsafeURL:
        raise
    except ValueError:
        pass
    try:
        infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except socket.gaierror as e:
        raise UnsafeURL('unresolvable host %s' % host) from e
    ips = []
    for info in infos:
        ip = _check_ip(info[4][0])
        if ip not in ips:
            ips.append(ip)
    if not ips:
        raise UnsafeURL('no addresses for %s' % host)
    return ips


def validate_url(url):
    """Syntactic + resolution check. Returns (host, ips)."""
    if len(url) > 2048 or any(c in url for c in '\r\n\x00 '):
        raise UnsafeURL('malformed url')
    u = urllib.parse.urlsplit(url)
    if u.scheme != 'https':
        raise UnsafeURL('scheme %r not allowed' % u.scheme)
    if u.username or u.password or '@' in u.netloc:
        raise UnsafeURL('credentials in url')
    if not u.hostname:
        raise UnsafeURL('no host')
    if u.port not in (None, 443):
        raise UnsafeURL('port %s not allowed' % u.port)
    return u.hostname, resolve(u.hostname)


class _PinnedConnection(http.client.HTTPSConnection):
    def connect(self):
        ips = resolve(self.host, self.port or 443)          # validated at connect time, used directly
        last = None
        for ip in ips:
            try:
                sock = socket.create_connection((ip, self.port or 443), self.timeout)
                break
            except OSError as e:
                last = e
        else:
            raise last or OSError('connect failed')
        self.sock = self._context.wrap_socket(sock, server_hostname=self.host)


class _PinnedHandler(urllib.request.HTTPSHandler):
    def https_open(self, req):
        return self.do_open(_PinnedConnection, req, context=ssl.create_default_context())


class _SafeRedirect(urllib.request.HTTPRedirectHandler):
    max_redirections = 3

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        validate_url(urllib.parse.urljoin(req.full_url, newurl))
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def fetch(url, maxbytes=4 * 1024 * 1024, timeout=25, headers=None, ua='intelligent-dns-engine/1.0'):
    """GET url and return (body_bytes, response_headers_dict).  Raises UnsafeURL / urllib errors / ValueError('too large')."""
    validate_url(url)
    opener = urllib.request.build_opener(_PinnedHandler(), _SafeRedirect())
    hdr = {'User-Agent': ua}
    hdr.update(headers or {})
    req = urllib.request.Request(url, headers=hdr)
    with opener.open(req, timeout=timeout) as r:
        if r.headers.get('Content-Encoding', 'identity').lower() not in ('identity', ''):
            raise ValueError('unexpected content-encoding')
        declared = r.headers.get('Content-Length')
        if declared and declared.isdigit() and int(declared) > maxbytes:
            raise ValueError('too large')
        data = r.read(maxbytes + 1)
        if len(data) > maxbytes:
            raise ValueError('too large')
        return data, dict(r.headers)
