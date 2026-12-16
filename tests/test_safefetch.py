import sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'engine'))
import safefetch as sf


class Validate(unittest.TestCase):
    def bad(self, url):
        with self.assertRaises(sf.UnsafeURL):
            sf.validate_url(url)

    def test_scheme(self):
        for u in ('http://example.com/x', 'file:///etc/passwd', 'ftp://example.com/x', 'gopher://example.com'):
            self.bad(u)

    def test_private_and_special_ip_literals(self):
        for host in ('127.0.0.1', '10.1.2.3', '192.168.0.5', '172.16.0.1', '169.254.169.254', '0.0.0.0',
                     '100.64.0.1', '[::1]', '[fe80::1]', '[fc00::1]', '[::ffff:127.0.0.1]', '[::ffff:169.254.169.254]',
                     '224.0.0.1'):
            self.bad('https://%s/list.txt' % host)

    def test_credentials_port_whitespace(self):
        self.bad('https://user:pw@example.com/x')
        self.bad('https://example.com:8443/x')
        self.bad('https://example.com/a b')
        self.bad('https://example.com/\r\nHost: evil')

    def test_localhost_name_rejected(self):
        self.bad('https://localhost/x')

    def test_public_literal_accepted(self):
        host, ips = sf.validate_url('https://8.8.8.8/dns-query')
        self.assertEqual(ips, ['8.8.8.8'])

    def test_redirect_to_private_is_blocked(self):
        h = sf._SafeRedirect()
        import urllib.request
        req = urllib.request.Request('https://8.8.8.8/a')
        with self.assertRaises(sf.UnsafeURL):
            h.redirect_request(req, None, 302, 'Found', {}, 'https://169.254.169.254/latest/meta-data/')
        with self.assertRaises(sf.UnsafeURL):
            h.redirect_request(req, None, 302, 'Found', {}, 'http://8.8.4.4/')



class Pinning(unittest.TestCase):
    """The connection must go to an address validated at connect time (DNS rebinding) and never through an environment proxy."""
    def test_rebinding_to_private_address_refused_at_connect(self):
        import socket as so
        from unittest import mock
        answers = iter([[(2, 1, 6, '', ('93.184.216.34', 443))], [(2, 1, 6, '', ('198.51.100.9', 443))]])
        with mock.patch.object(so, 'getaddrinfo', side_effect=lambda *a, **k: next(answers)):
            sf.validate_url('https://rebind.example/list.txt')                # first lookup is public: validation passes
            conn = sf._PinnedConnection('rebind.example', 443)
            with mock.patch.object(so, 'create_connection') as cc:
                with self.assertRaises(sf.UnsafeURL):                       # second lookup is private: the connect itself refuses
                    conn.connect()
                cc.assert_not_called()

    def test_connects_to_the_validated_address_only(self):
        import socket as so
        from unittest import mock
        with mock.patch.object(so, 'getaddrinfo', return_value=[(2, 1, 6, '', ('93.184.216.34', 443))]):
            conn = sf._PinnedConnection('ok.example', 443)
            with mock.patch.object(so, 'create_connection', side_effect=OSError('stop')) as cc:
                with self.assertRaises(OSError):
                    conn.connect()
                self.assertEqual(cc.call_args[0][0][0], '93.184.216.34')

    def test_environment_proxy_is_ignored(self):
        import os
        from unittest import mock
        with mock.patch.dict(os.environ, {'HTTPS_PROXY': 'http://127.0.0.1:3128', 'https_proxy': 'http://127.0.0.1:3128'}):
            op = sf._opener()
            self.assertEqual([type(h).__name__ for h in op.handle_open['https']], ['_PinnedHandler'])   # a default ProxyHandler would add its own https_open
            self.assertNotIn('proxy', op.handle_open)

    def test_status_codes_are_returned_not_raised_and_size_is_capped(self):
        import io
        from unittest import mock

        class R:
            def __init__(self, status, body, hdr):
                self.status, self._b, self.headers = status, io.BytesIO(body), hdr
            def read(self, n=-1): return self._b.read(n)
            def __enter__(self): return self
            def __exit__(self, *a): return False

        def run(resp, **kw):
            op = mock.Mock(); op.open.return_value = resp
            with mock.patch.object(sf, 'validate_url'), mock.patch.object(sf, '_opener', return_value=op):
                return sf.request('https://x.example/l.txt', **kw)

        st, h, body = run(R(200, b'||a.example^\n', {}))
        self.assertEqual((st, body), (200, b'||a.example^\n'))
        with self.assertRaises(ValueError):
            run(R(200, b'x' * 5000, {}), maxbytes=1000)
        with self.assertRaises(ValueError):
            run(R(200, b'x', {'Content-Length': '999999'}), maxbytes=1000)
        with self.assertRaises(ValueError):
            run(R(200, b'x', {'Content-Encoding': 'gzip'}))
        buf = io.BytesIO(); st, h, body = run(R(200, b'abc', {}), dest=buf)
        self.assertEqual((buf.getvalue(), body), (b'abc', None))

    def test_deadline(self):
        import io
        from unittest import mock

        class Slow:
            status, headers = 200, {}
            def read(self, n=-1): return b'x'
            def __enter__(self): return self
            def __exit__(self, *a): return False
        op = mock.Mock(); op.open.return_value = Slow()
        with mock.patch.object(sf, 'validate_url'), mock.patch.object(sf, '_opener', return_value=op):
            with self.assertRaises(TimeoutError):
                sf.request('https://x.example/', deadline=0.2, maxbytes=10**12, dest=io.BytesIO())


if __name__ == '__main__':
    unittest.main()
