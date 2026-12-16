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


if __name__ == '__main__':
    unittest.main()
