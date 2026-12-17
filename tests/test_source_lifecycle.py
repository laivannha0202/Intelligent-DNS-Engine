import hashlib, json, os, subprocess, sys, tempfile, time, unittest
from pathlib import Path
ENGINE = Path(__file__).resolve().parents[1] / 'engine'
sys.path.insert(0, str(ENGINE))
import source_lifecycle as sl

GOOD = ('! list\n' + ''.join('||ads%d.example.net^\n' % i for i in range(400))).encode()
HTML = b'<!DOCTYPE html><html><body>Not Found</body></html>' + b' ' * 3000


def make_home(tmp):
    cfg = Path(tmp) / 'config'
    (cfg / 'p2').mkdir(parents=True)
    src = {'646': {'enabled': True, 'url': 'https://a.example/list.txt', 'name': 'A', 'id': 1},
           '651': {'enabled': True, 'url': 'https://b.example/list.txt', 'name': 'B', 'id': 2}}
    pol = {'646': {'hours': 24, 'group': 'ads'}, '651': {'hours': 6, 'group': 'threat'}}
    (cfg / 'sources.json').write_text(json.dumps(src))
    (cfg / 'policy.json').write_text(json.dumps(pol))
    (Path(tmp) / 'filters').mkdir()
    return sl.Store(tmp)


class Gates(unittest.TestCase):
    def test_good_list_passes_with_open_license(self):
        ok, g = sl.evaluate(GOOD, 'MIT')
        self.assertTrue(ok, g)

    def test_unverified_license_fails_only_license_gate(self):
        ok, g = sl.evaluate(GOOD, 'unknown')
        self.assertFalse(ok)
        self.assertFalse(g['license'][0])
        self.assertTrue(g['syntax'][0] and g['size'][0])

    def test_html_error_page_fails_syntax(self):
        ok, g = sl.evaluate(HTML, 'mit')
        self.assertFalse(g['syntax'][0])

    def test_too_small_and_cosmetic_heavy_fail(self):
        self.assertFalse(sl.evaluate(b'||a.example^\n', 'mit')[1]['size'][0])
        cosm = ('! x\n' + ''.join('example.com##.ad%d\n' % i for i in range(300))).encode()
        self.assertFalse(sl.evaluate(cosm, 'mit')[1]['scope'][0])

    def test_rule_budget(self):
        old = sl.MAX_RULES
        sl.MAX_RULES = 100
        try:
            self.assertFalse(sl.evaluate(GOOD, 'mit')[1]['budget'][0])
        finally:
            sl.MAX_RULES = old


class Lifecycle(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.TemporaryDirectory()
        self.st = make_home(self.d.name)

    def tearDown(self):
        self.d.cleanup()

    def sources(self):
        return json.loads((Path(self.d.name) / 'config/sources.json').read_text())

    def manifest_ok(self):
        want = (Path(self.d.name) / 'config/p2/source-manifest.sha').read_text().split()[0]
        return want == hashlib.sha256((Path(self.d.name) / 'config/sources.json').read_bytes()).hexdigest()

    def test_quarantine_removes_from_production_and_updates_manifest(self):
        self.st.quarantine('651', 'false positives')
        self.assertNotIn('651', self.sources())
        self.assertTrue(self.manifest_ok())
        self.assertTrue(Path(self.st.qpath('651')).exists())
        self.assertNotIn('651', json.loads((Path(self.d.name) / 'config/policy.json').read_text()))

    def test_cannot_quarantine_last_source_or_unknown(self):
        self.st.quarantine('651', 'x')
        with self.assertRaises(sl.LifecycleError):
            self.st.quarantine('646', 'x')
        with self.assertRaises(sl.LifecycleError):
            self.st.quarantine('nope', 'x')

    def test_restore_requires_passing_review(self):
        self.st.quarantine('651', 'x')
        with self.assertRaises(sl.LifecycleError):
            self.st.restore('651')
        ok, _ = self.st.review('651', 'mit', lambda url: HTML)
        self.assertFalse(ok)
        with self.assertRaises(sl.LifecycleError):
            self.st.restore('651')
        ok, _ = self.st.review('651', 'mit', lambda url: GOOD)
        self.assertTrue(ok)
        self.st.restore('651')
        self.assertIn('651', self.sources())
        self.assertTrue(self.manifest_ok())

    def test_stale_review_is_rejected_and_force_overrides(self):
        self.st.quarantine('651', 'x')
        self.st.review('651', 'mit', lambda url: GOOD)
        with self.assertRaises(sl.LifecycleError):
            self.st.restore('651', now=time.time() + 8 * 86400)
        self.st.restore('651', force=True)
        self.assertIn('651', self.sources())

    def test_remove_is_permanent_and_audited(self):
        self.st.quarantine('651', 'dead')
        self.st.remove('651')
        self.assertFalse(Path(self.st.qpath('651')).exists())
        log = (Path(self.d.name) / 'logs/source-lifecycle.jsonl').read_text().splitlines()
        self.assertEqual([json.loads(l)['action'] for l in log], ['quarantine', 'remove'])

    def test_pending_refresh_blocks_changes(self):
        try:
            os.symlink('rev.x', str(Path(self.d.name) / 'filters/pending'))
        except OSError:
            self.skipTest('symlinks need privileges on this OS (covered on Linux CI)')
        with self.assertRaises(sl.LifecycleError):
            self.st.quarantine('651', 'x')

    def test_bad_id_rejected(self):
        with self.assertRaises(sl.LifecycleError):
            self.st.qpath('../etc/passwd')


class QuarantineDiscovered(unittest.TestCase):
    def test_removes_only_auto_promoted_ids_and_fixes_manifest(self):
        with tempfile.TemporaryDirectory() as d:
            st = make_home(d)
            src = st.load('sources.json')
            src['dabc123'] = {'enabled':True,'url':'https://c.example/l.txt','name':'auto','id':9}
            src['dabc456'] = {'enabled':True,'url':'https://d.example/l.txt','name':'other','id':10}
            st.save('sources.json', src)
            pol = st.load('policy.json')
            pol['dabc123'] = {'hours': 24, 'group': 'x'}
            pol['dabc456'] = {'hours':24,'group':'x'}
            st.save('policy.json', pol)
            st.manifest()
            env = dict(os.environ, IDE_HOME=d, IDE_CONF=os.devnull)
            cmd = [sys.executable, str(ENGINE / 'quarantine-discovered.py')]
            for args in ([], ['658']):
                self.assertNotEqual(subprocess.run(cmd + args, env=env).returncode, 0)
                self.assertEqual(st.load('sources.json'), src)
            r = subprocess.run(cmd + ['dabc123'], env=env, capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stderr)
            after = json.loads((Path(d) / 'config/sources.json').read_text())
            self.assertEqual(sorted(after), ['646', '651', 'dabc456'])
            want = (Path(d) / 'config/p2/source-manifest.sha').read_text().split()[0]
            self.assertEqual(want, hashlib.sha256((Path(d) / 'config/sources.json').read_bytes()).hexdigest())
            r2 = subprocess.run(cmd + ['dabc123'], env=env, capture_output=True, text=True)
            self.assertEqual(r2.returncode, 1)


if __name__ == '__main__':
    unittest.main()
