import collections, datetime as dt, os, sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'engine'))
import qlog_intel as q
import psl


def make_ctx(tmp, blocked=(), valid=(), fam=None, ext=()):
    os.makedirs(tmp / 'config' / 'p2', exist_ok=True)
    os.makedirs(tmp / 'agh' / 'userfilters', exist_ok=True)
    (tmp / 'agh' / 'userfilters' / 'validated.txt').write_text(''.join('||%s^\n' % b for b in blocked))
    (tmp / 'config' / 'p2' / 'valid.tsv').write_text(''.join('service\t%s\tx\n' % v for v in valid))
    (tmp / 'config' / 'top20k.txt').write_text('1,google.com\n5000,popular.example\n')
    ctx = q.Context(str(tmp), str(tmp / 'agh'))
    if fam:
        ctx.fam.update(fam)
    ctx.ext = set(ext)
    return ctx


def agg(cn=(), clients=('a',), n=3):
    return {'n': n, 'clients': set(clients), 'cn': set(cn)}


NOW = dt.datetime(2026, 12, 16, tzinfo=dt.timezone.utc)


class Classify(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.TemporaryDirectory()
        self.tmp = Path(self.d.name)

    def tearDown(self):
        self.d.cleanup()

    def test_frequency_and_keywords_are_never_signals(self):
        ctx = make_ctx(self.tmp)
        cls, sig, _ = q.classify(ctx, 'ads.stats.tracker-analytics.example', agg(n=100000, clients=('a',)), {}, None, NOW)
        self.assertIsNone(cls)

    def test_two_strong_signals_confirmed(self):
        ctx = make_ctx(self.tmp, blocked=['adnet.example'], fam={'trk.example': 40}, ext=['x.site.example'])
        cls, sig, _ = q.classify(ctx, 'x.site.example', agg(cn=['edge.adnet.example']), {}, None, NOW)
        self.assertEqual(cls, 'confirmed')
        self.assertTrue(any(s.startswith('cname-target-blocked') for s in sig))

    def test_one_strong_is_suspicious(self):
        ctx = make_ctx(self.tmp, blocked=['adnet.example'])
        cls, _, _ = q.classify(ctx, 'metrics.shop.example', agg(cn=['a.adnet.example']), {}, None, NOW)
        self.assertEqual(cls, 'suspicious')

    def test_unblocked_shared_cdn_cname_is_not_evidence(self):
        ctx = make_ctx(self.tmp, blocked=['adnet.example'])
        cls, _, _ = q.classify(ctx, 'm.site.example', agg(cn=['x.cloudfront.net', 'edge.akamaiedge.net']), {}, None, NOW)
        self.assertIsNone(cls)

    def test_shared_infrastructure_name_is_own_class(self):
        ctx = make_ctx(self.tmp, blocked=['adnet.example'], ext=['t.github.io'])
        cls, _, risk = q.classify(ctx, 't.github.io', agg(cn=['a.adnet.example']), {}, None, NOW)
        self.assertEqual(cls, 'shared_infrastructure')
        self.assertIn('shared-infrastructure', risk)
        self.assertIn('shared-infrastructure', risk)

    def test_critical_and_legitimate_never_candidates(self):
        ctx = make_ctx(self.tmp, blocked=['adnet.example'], valid=['bank.example'])
        cls, _, _ = q.classify(ctx, 'api.bank.example', agg(cn=['a.adnet.example']), {}, None, NOW)
        self.assertEqual(cls, 'critical')
        cls, _, _ = q.classify(ctx, 'www.google.com', agg(cn=['a.adnet.example']), {}, None, NOW)
        self.assertEqual(cls, 'legitimate')

    def test_operator_false_positive_history_wins(self):
        ctx = make_ctx(self.tmp, blocked=['adnet.example'])
        ctx.fp.add('m.shop.example')
        cls, _, _ = q.classify(ctx, 'm.shop.example', agg(cn=['a.adnet.example']), {}, None, NOW)
        self.assertEqual(cls, 'legitimate')

    def test_rotating_subdomains_medium_only(self):
        ctx = make_ctx(self.tmp)
        sib = {'rot.example': {('a1b2c3d4e5f6g%d.rot.example' % i): 1 for i in range(10)}}
        cls, sig, _ = q.classify(ctx, 'a1b2c3d4e5f6g0.rot.example', agg(), sib, None, NOW)
        self.assertEqual(cls, 'unknown')            # one medium signal alone is not suspicious
        self.assertTrue(any(s.startswith('rotating-subdomain') for s in sig))

    def test_first_seen_needs_prior_history(self):
        ctx = make_ctx(self.tmp)
        ctx.state_created = '2026-12-16'                    # tracking just started: everything is 'first seen today' -> no signal
        cls, _, _ = q.classify(ctx, 'new.site.example', agg(), {}, {'first': '2026-12-16'}, NOW)
        self.assertIsNone(cls)

    def test_weak_signals_alone_stay_unknown(self):
        ctx = make_ctx(self.tmp)
        ctx.state_created = '2026-12-01'
        cls, _, _ = q.classify(ctx, 'xn--new-site.example', agg(clients=('a', 'b', 'c')), {}, {'first': '2026-12-15'}, NOW)
        self.assertEqual(cls, 'unknown')


class CnameParsing(unittest.TestCase):
    def test_parse_cname_answer(self):
        import base64
        # query a.example A; answer CNAME -> b.cdn.example
        hdr = bytes.fromhex('123481800001000100000000')
        qn = b'\x01a\x07example\x00'
        question = qn + bytes.fromhex('00010001')
        target = b'\x01b\x03cdn\x07example\x00'
        ans = b'\xc0\x0c' + bytes.fromhex('0005000100000010') + len(target).to_bytes(2, 'big') + target
        self.assertEqual(q.parse_cnames(base64.b64encode(hdr + question + ans).decode()), ['b.cdn.example'])

    def test_garbage_and_pointer_loop_safe(self):
        import base64
        self.assertEqual(q.parse_cnames('!!!'), [])
        loop = bytes.fromhex('123481800001000100000000') + b'\xc0\x0c' + bytes.fromhex('00010001') + b'\xc0\x0c' + bytes.fromhex('0005000100000010') + b'\x00\x02\xc0\x0c'
        self.assertIsInstance(q.parse_cnames(base64.b64encode(loop).decode()), list)


class Psl(unittest.TestCase):
    def test_fallback_and_rules(self):
        psl._RULES = None
        self.assertEqual(psl.registrable('a.b.example.co.uk'), 'example.co.uk')
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / 'psl.dat'
            p.write_text('// c\ncom\nuk\nco.uk\n*.ck\n!www.ck\ngithub.io\n')
            psl.load(str(p))
            self.assertEqual(psl.registrable('x.y.foo.github.io'), 'foo.github.io')
            self.assertEqual(psl.registrable('a.b.test.ck'), 'b.test.ck')
            self.assertEqual(psl.registrable('www.ck'), 'www.ck')
            self.assertEqual(psl.registrable('github.io'), 'github.io')
            self.assertEqual(psl.registrable('a.example.com'), 'example.com')
        psl._RULES = None


if __name__ == '__main__':
    unittest.main()
