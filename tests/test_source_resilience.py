import csv
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


ENGINE = Path(__file__).resolve().parents[1] / 'engine' / 'deduplicate.py'


def sha(data):
    return hashlib.sha256(data).hexdigest()


def rules(prefix, start=0, end=400):
    return ''.join('||%s%03d.example.net^\n' % (prefix, i) for i in range(start, end)).encode()


GOOD = rules('ads') + b'@@||allowed.example.net^\n'
SECURITY = rules('threat')
CHANGED_SECURITY = SECURITY + b'||new-threat.example.net^\n'
ETAG = '"last-good"'
LM = 'Wed, 01 Jan 2020 00:00:00 GMT'


# sitecustomize installs only the network boundary; the actual engine runs as a
# separate process with its real configuration, filesystem and rule processing.
FAKE_FETCH = '''
import base64, json, os, sys, time, types
responses = json.load(open(os.environ['RESPONSES'], encoding='utf-8'))
class UnsafeURL(ValueError):
    pass
def request(url, **kwargs):
    response = responses[url]
    if response.get('error'):
        if response['error'] == 'io':
            raise OSError(28, 'out of disk space')
        if response['error'] == 'unsafe':
            raise UnsafeURL('private address')
        raise ConnectionError(response['error'])
    data = base64.b64decode(response['body'])
    if len(data) > kwargs['maxbytes']:
        raise ValueError('response too large')
    kwargs['dest'].write(data)
    return 200, {'ETag': '"candidate"', 'Last-Modified': 'candidate-date'}, None
module = types.ModuleType('safefetch')
module.UnsafeURL = UnsafeURL
module.request = request
sys.modules['safefetch'] = module
time.sleep = lambda _: None
'''


class SourceResilience(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.home = Path(self.temp.name)
        self.config = self.home / 'config'
        self.config.mkdir()
        self.filters = self.home / 'filters'
        self.filters.mkdir()
        self.current = self.filters / 'revision'
        (self.current / 'sources').mkdir(parents=True)
        try:
            (self.filters / 'current').symlink_to('revision', target_is_directory=True)
            (self.filters / 'serving').symlink_to('current', target_is_directory=True)
        except OSError as exc:
            self.skipTest('directory symlinks unavailable: %s' % exc)
        self.sources = {
            '646': {'id': 1, 'name': 'Ads', 'url': 'https://a.example/list', 'enabled': True},
            '651': {'id': 2, 'name': 'Security', 'url': 'https://b.example/list', 'enabled': True},
        }
        self.good = {'646': GOOD, '651': SECURITY}
        self._install_revision()
        self.fake = self.home / 'fake'
        self.fake.mkdir()
        (self.fake / 'sitecustomize.py').write_text(FAKE_FETCH, encoding='utf-8')
        self.sequence = 0

    def _install_revision(self):
        (self.config / 'sources.json').write_text(json.dumps(self.sources), encoding='utf-8')
        (self.config / 'policy.json').write_text(json.dumps({i: {'hours': 24} for i in self.sources}), encoding='utf-8')
        state = {'sem': {'ver': 2}, 'cb': {'sha': ''}}
        for sid, data in self.good.items():
            (self.current / 'sources' / (sid + '.txt')).write_bytes(data)
            state[sid] = {'sha': sha(data), 'etag': ETAG, 'lm': LM, 'checked': 0,
                          'last_ok': 1, 'fail_count': 0, 'backoff_until': 0, 'status': 'ok'}
        (self.current / 'sources.json').write_text(json.dumps(self.sources), encoding='utf-8')
        (self.current / 'fetch-state.json').write_text(json.dumps(state), encoding='utf-8')
        (self.config / 'fetch-state.json').write_text(json.dumps(state), encoding='utf-8')
        paths = [self.current / 'sources' / (i + '.txt') for i in self.good]
        paths += [self.current / 'fetch-state.json', self.current / 'sources.json']
        (self.current / 'SHA256SUMS').write_text(''.join(
            '%s  %s\n' % (sha(p.read_bytes()), p.relative_to(self.current).as_posix()) for p in paths
        ), encoding='utf-8')

    def _run(self, responses, review=None, auto=False):
        import base64
        self.sequence += 1
        path = self.home / ('responses%d.json' % self.sequence)
        data = {}
        for sid, value in responses.items():
            url = sid if sid.startswith('https://') else self.sources[sid]['url']
            data[url] = ({'error': value[1]} if isinstance(value, tuple)
                else {'body': base64.b64encode(value).decode('ascii')})
        path.write_text(json.dumps(data), encoding='utf-8')
        stage = self.home / ('stage%d' % self.sequence)
        env = os.environ.copy()
        env.update(IDE_HOME=str(self.home), IDE_CONF=str(self.home / 'absent.conf'),
                   AGH_DIR=str(self.home / 'agh'), SEMANTIC='0', RESPONSES=str(path),
                   PYTHONPATH=str(self.fake))
        env.pop('SRC_CFG', None)
        env.pop('POL_CFG', None)
        env.pop('IDE_REVIEW_DIR', None)
        env['IDE_AUTO_RECOVERY'] = '1' if auto else '0'
        if review:
            (self.fake / 'manifest.json').write_text(json.dumps(review))
            env['IDE_REVIEW_DIR'] = str(self.fake)
        result = subprocess.run([sys.executable, str(ENGINE), str(stage), 'download'],
                                env=env, capture_output=True, text=True, timeout=30)
        return result, stage

    def _assert_revision_intact(self):
        for line in (self.current / 'SHA256SUMS').read_text(encoding='utf-8').splitlines():
            expected, name = line.split('  ', 1)
            self.assertEqual(sha((self.current / name).read_bytes()), expected, name)

    def _assert_stale(self, stage, sid, rejected=None):
        state = json.loads((stage / 'fetch-state.json').read_text(encoding='utf-8'))[sid]
        self.assertEqual(state['status'], 'STALE_SERVING_LAST_GOOD')
        self.assertEqual((state['sha'], state['etag'], state['lm']), (sha(self.good[sid]), ETAG, LM))
        self.assertTrue(state['last_error'])
        self.assertEqual(state['fail_count'], 1)
        self.assertGreater(state['backoff_until'], state.get('last_fail', 0))
        if rejected is not None:
            self.assertEqual(state['rejected_sha'], sha(rejected))
        self.assertEqual((stage / 'sources' / (sid + '.txt')).read_bytes(), self.good[sid])

    def _assert_output(self, stage, ads, security):
        self.assertEqual((stage / 'C' / 'master-ads.txt').read_bytes(), ads)
        self.assertEqual((stage / 'C' / 'master-security.txt').read_bytes(), security)
        self.assertEqual((stage / 'C' / 'master-vietnam.txt').read_bytes(), b'')
        stats = json.loads((stage / 'stats.json').read_text(encoding='utf-8'))
        self.assertEqual(stats['before'], len(ads.splitlines()) + len(security.splitlines()))
        self.assertEqual(stats['unique'], stats['before'])
        self.assertEqual(stats['invalid'], 0)
        with (stage / 'QUARANTINE_RULES.csv').open(newline='', encoding='utf-8') as f:
            for row in csv.DictReader(f):
                self.assertNotIn(row['SHA256'], {sha(x) for x in ads.splitlines() + security.splitlines()})
        self._assert_revision_intact()

    def test_rejected_candidates_preserve_good_output_and_metadata(self):
        candidates = {
            'turnover31': rules('ads', 0, 338) + rules('new', 0, 62) + b'@@||allowed.example.net^\n',
            'turnover80': rules('ads', 0, 239) + rules('new', 0, 161) + b'@@||allowed.example.net^\n',
            'html': b'<!DOCTYPE html><html>error</html>' + b' ' * 9000,
            'empty': b'',
            'size': b'||tiny.example.net^\n',
            'unsupported': GOOD + b'example.net##.advertisement\n',
            'removed exception': rules('ads'),
            'bare domain': GOOD + b'bare.example.net\n',
            'loopback hosts': GOOD + b'127.0.0.1 local.example.net\n',
            'empty label': GOOD + b'||broken..example.net^\n',
            'long label': GOOD + b'||' + b'a' * 64 + b'.example.net^\n',
            'shared suffix': GOOD + b'||pages.dev^\n',
            'encoding': GOOD + b'\\xff\\n',
            'wildcard': GOOD + b'||*.example.net^\\n',
            'regex': GOOD + b'/tracker[0-9]/\\n',
            'modifier': GOOD + b'||domain.example^$important\\n',
            'high-risk': GOOD + b'@@||new-exception.example.net^\n',
            'network': ('error', 'network unavailable'),
        }
        for name, candidate in candidates.items():
            with self.subTest(name=name):
                result, stage = self._run({'646': candidate, '651': CHANGED_SECURITY})
                self.assertEqual(result.returncode, 0, result.stderr)
                self._assert_stale(stage, '646', None if isinstance(candidate, tuple) else candidate)
                self._assert_output(stage, GOOD, CHANGED_SECURITY)

    def test_private_conflict_isolated_without_leaking_queries(self):
        log = self.home / 'agh/data/querylog.json'
        log.parent.mkdir(parents=True)
        log.write_text(json.dumps({'QH': 'Login.Account.Example.', 'Result': {'IsFiltered': False}}) + '\n')
        candidate = GOOD + b'||account.example^\n'
        other = CHANGED_SECURITY + b'0.0.0.0 account.example\n'
        result, stage = self._run({'646': candidate, '651': other})
        self.assertEqual(result.returncode, 0, result.stderr)
        self._assert_stale(stage, '646', candidate)
        self._assert_output(stage, GOOD, other)
        report = (stage / 'failures.json').read_text()
        self.assertIn('private-review', report)
        self.assertNotIn('account.example', (report + result.stdout + result.stderr).lower())

    def test_removed_complex_rule_preserves_previous_source(self):
        self.good['646'] = GOOD + b'||*.legacy.example.net^\n'
        self._install_revision()
        result, stage = self._run({'646': GOOD, '651': CHANGED_SECURITY})
        self.assertEqual(result.returncode, 0, result.stderr)
        self._assert_stale(stage, '646', GOOD)
        self._assert_output(stage, self.good['646'], CHANGED_SECURITY)

    def test_reviewed_turnover_is_bound_to_exact_input_and_baseline(self):
        candidate = rules('ads', 0, 300) + rules('new', 0, 100) + b'@@||allowed.example.net^\n'
        path = self.fake / '646.txt'
        path.write_bytes(candidate)
        entry = {'url': self.sources['646']['url'], 'from': sha(GOOD), 'to': sha(candidate), 'turnover': 200}
        result, stage = self._run({'651': SECURITY}, {'646': entry})
        self.assertEqual(result.returncode, 0, result.stderr)
        self._assert_output(stage, candidate, SECURITY)
        result, stage = self._run({'651': CHANGED_SECURITY}, {'646': dict(entry, turnover=201)})
        self.assertEqual(result.returncode, 0, result.stderr)
        self._assert_stale(stage, '646', candidate)
        self._assert_output(stage, GOOD, CHANGED_SECURITY)
        path.write_bytes(candidate + b'||tampered.example.org^\n')
        result, _ = self._run({'651': SECURITY}, {'646': entry})
        self.assertIn('review digest mismatch', result.stderr)
        entry['from'] = sha(SECURITY)
        result, _ = self._run({'651': SECURITY}, {'646': entry})
        self.assertIn('review baseline or URL mismatch', result.stderr)
        self._assert_revision_intact()

    def test_omissions_exclude_only_exact_blocks_and_keep_exceptions(self):
        bad = b'-unsupported.example.org^'
        good = GOOD + b'||new.example.org^\n'
        (self.config / 'omitted-rules.json').write_text(json.dumps({
            '646': [sha(bad), sha(b'@@||allowed.example.net^')]}))
        result, stage = self._run({'646': good + bad + b'\n', '651': SECURITY})
        self.assertEqual(result.returncode, 0, result.stderr)
        self._assert_output(stage, good, SECURITY)
        self.assertEqual((stage / 'sources/646.txt').read_bytes(), good)

    def test_auto_isolates_only_new_problem_blocks(self):
        log = self.home / 'agh/data/querylog.json'
        log.parent.mkdir(parents=True)
        log.write_text(json.dumps({'QH': 'signin.account.example', 'Result': {'IsFiltered': False}}) + '\n')
        safe = GOOD + b'||real-ad.example.net^\n'
        for conflict in (b'||account.example^', b'-inapps.tracker.test^', b'||github.io^'):
            result, stage = self._run({'646': safe + conflict + b'\n', '651': SECURITY}, auto=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self._assert_output(stage, safe, SECURITY)
            entry = json.loads((stage / 'fetch-state.json').read_text())['646']
            self.assertEqual((entry['sha'], entry['isolated_blocks']), (sha(safe), 1))
        for unsafe in (b'@@||account.example^\n', b'||important.example^$important\n',
                       b'||account.example^\n||github.io^\n'):
            result, stage = self._run({'646': safe + unsafe, '651': CHANGED_SECURITY}, auto=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self._assert_stale(stage, '646', safe + unsafe)
            self._assert_output(stage, GOOD, CHANGED_SECURITY)

    def test_auto_confirms_rotation_and_defers_other_changes(self):
        self.sources['646']['url'] = 'https://cdn.jsdelivr.net/gh/hagezi/dns-blocklists@latest/adblock/gambling.mini.txt'
        mirror = 'https://raw.githubusercontent.com/hagezi/dns-blocklists/main/adblock/gambling.mini.txt'
        self._install_revision()
        rotated = rules('ads', 0, 200) + rules('rotated', 0, 200) + b'@@||allowed.example.net^\n'
        result, stage = self._run({'646': rotated, '651': CHANGED_SECURITY, mirror: rotated}, auto=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self._assert_output(stage, rotated, SECURITY)
        state = json.loads((stage / 'fetch-state.json').read_text())
        self.assertEqual((state['651']['checked'], state['651']['sha']), (0, sha(SECURITY)))
        for candidate, upstream in ((rotated, GOOD), (rotated, ('error', 'offline')),
                                    (rules('poison'), rules('poison')),
                                    (rotated.split(b'@@')[0], rotated.split(b'@@')[0])):
            result, stage = self._run({'646': candidate, '651': CHANGED_SECURITY, mirror: upstream}, auto=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self._assert_stale(stage, '646')
            self._assert_output(stage, GOOD, CHANGED_SECURITY)

    def test_auto_coordinates_not_yet_due_ad_feed_with_retry(self):
        import time
        policy = {k: {'hours': 24, 'group': 'ads-tracking'} for k in self.sources}
        (self.config / 'policy.json').write_text(json.dumps(policy))
        path = self.config / 'fetch-state.json'
        state = json.loads(path.read_text())
        state['646'].update(checked=time.time(), fail_count=1)
        state['651']['checked'] = time.time()
        path.write_text(json.dumps(state))
        result, stage = self._run({'646': GOOD, '651': CHANGED_SECURITY}, auto=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self._assert_output(stage, GOOD, CHANGED_SECURITY)

    def test_multiple_failures_and_valid_change(self):
        # A third source changes, forcing the stage to build rather than exit 3.
        self.sources['647'] = {'id': 3, 'name': 'Vietnam', 'url': 'https://c.example/list', 'enabled': True}
        self.good['647'] = rules('vietnam')
        self._install_revision()
        bad = GOOD + b'example.net##.advertisement\n'
        changed = self.good['647'] + b'||new-vietnam.example.net^\n'
        result, stage = self._run({'646': bad, '651': ('error', 'offline'), '647': changed})
        self.assertEqual(result.returncode, 0, result.stderr)
        self._assert_stale(stage, '646', bad)
        self._assert_stale(stage, '651')
        self.assertEqual((stage / 'C' / 'master-ads.txt').read_bytes(), GOOD)
        self.assertEqual((stage / 'C' / 'master-security.txt').read_bytes(), SECURITY)
        self.assertEqual((stage / 'C' / 'master-vietnam.txt').read_bytes(), changed)
        stats = json.loads((stage / 'stats.json').read_text(encoding='utf-8'))
        self.assertEqual(stats['before'], 1202)
        self.assertEqual(stats['unique'], 1202)
        self.assertEqual(stats['invalid'], 0)
        self._assert_revision_intact()

    def test_unchanged_with_rejected_source_exits_three(self):
        bad = b'<html>error</html>'
        result, stage = self._run({'646': bad, '651': SECURITY})
        self.assertEqual(result.returncode, 3, result.stderr)
        self._assert_stale(stage, '646', bad)
        self.assertFalse((stage / 'C').exists())
        self._assert_revision_intact()

    def test_missing_or_corrupt_last_good_is_fatal(self):
        for kind in ('missing', 'corrupt'):
            with self.subTest(kind=kind):
                p = self.current / 'sources' / '646.txt'
                if kind == 'missing':
                    p.unlink()
                else:
                    p.write_bytes(b'corrupted previous source\n')
                result, _ = self._run({'646': b'<html>error</html>', '651': CHANGED_SECURITY})
                self.assertNotIn(result.returncode, (0, 3), result.stdout + result.stderr)
                p.write_bytes(GOOD)
        self._assert_revision_intact()

    def test_recovery_after_rejection(self):
        bad = GOOD + b'example.net##.advertisement\n'
        result, stage = self._run({'646': bad, '651': CHANGED_SECURITY})
        self.assertEqual(result.returncode, 0, result.stderr)
        self._assert_stale(stage, '646', bad)
        state = json.loads((stage / 'fetch-state.json').read_text(encoding='utf-8'))
        for value in (state['646'], state['651']):
            value['checked'] = 0
            value['backoff_until'] = 0
        (self.config / 'fetch-state.json').write_text(json.dumps(state), encoding='utf-8')
        recovered = GOOD + b'||recovered.example.net^\n'
        result, stage = self._run({'646': recovered, '651': SECURITY})
        self.assertEqual(result.returncode, 0, result.stderr)
        entry = json.loads((stage / 'fetch-state.json').read_text(encoding='utf-8'))['646']
        self.assertEqual(entry['status'], 'RECOVERED')
        self.assertEqual(entry['sha'], sha(recovered))
        self.assertEqual(entry['fail_count'], 0)
        self.assertEqual(entry['backoff_until'], 0)
        self._assert_output(stage, recovered, SECURITY)

    def test_backoff_skips_network_and_retains_rejected_identity(self):
        bad = GOOD + b'@@||bad.example.net^\n'
        result, stage = self._run({'646': bad, '651': SECURITY})
        self.assertEqual(result.returncode, 3, result.stderr)
        (self.config / 'fetch-state.json').write_bytes((stage / 'fetch-state.json').read_bytes())
        result, stage = self._run({})  # any network request would fail
        self.assertEqual(result.returncode, 3, result.stderr)
        entry = json.loads((stage / 'fetch-state.json').read_text())['646']
        self.assertEqual((entry['status'], entry['fail_count'], entry['rejected_sha']), ('BACKOFF', 1, sha(bad)))

    def test_no_trusted_copy_or_non_content_fault_aborts(self):
        for reason in ('unsafe', 'io'):
            result, stage = self._run({'646': ('error', reason), '651': CHANGED_SECURITY})
            self.assertNotIn(result.returncode, (0, 3))
            self.assertFalse((stage / 'failures.json').exists())
        self.sources['dabc123'] = {'id': 3, 'name': 'New', 'url': 'https://c.example/list'}
        self._install_revision()
        result, stage = self._run({'646': GOOD, '651': CHANGED_SECURITY, 'dabc123': b''})
        self.assertNotIn(result.returncode, (0, 3))
        self.assertIn('FAILED_NO_LAST_GOOD', result.stderr)
        self.assertFalse((stage / 'C').exists())
        self._assert_revision_intact()

    def test_raw_fallback_recomputes_derived_rules_and_preserves_exceptions(self):
        self.sources['ep'] = {'id': 3, 'name': 'Plain', 'convert': 'plain', 'url': 'https://c.example/list'}
        self.good['ep'] = rules('conv')
        self._install_revision()
        raw = b'!' + b'x' * 21000 + b'\n@@||protected.example.net^\n||protected.example.net^\n' + self.good['ep']
        rawdir = self.current / 'sources/raw'
        rawdir.mkdir()
        (rawdir / 'ep.txt').write_bytes(raw)
        state = json.loads((self.current / 'fetch-state.json').read_text())
        state['ep']['sha'] = sha(raw)
        for p in (self.current, self.config):
            (p / 'fetch-state.json').write_text(json.dumps(state))
        manifest = self.current / 'SHA256SUMS'
        manifest.write_text(''.join(sha(self.current.joinpath(name).read_bytes()) + '  ' + name + '\n'
                                    for name in [line.split()[1] for line in manifest.read_text().splitlines()]))
        (self.config / 'p2').mkdir()
        (self.home / 'agh/data').mkdir(parents=True)
        for p in ('config/p2/valid.tsv', 'config/top20k.txt', 'config/p3-exclude.txt', 'agh/data/querylog.json'):
            (self.home / p).touch()
        for bad in (raw.replace(b'conv', b'poison'), raw + b'@@||conv001.example.net^\n',
                    raw + b'<html>upstream error</html>\n'):
            result, stage = self._run({'646': GOOD, '651': CHANGED_SECURITY, 'ep': bad})
            self.assertEqual(result.returncode, 0, result.stderr)
            entry = json.loads((stage / 'fetch-state.json').read_text())['ep']
            self.assertEqual((entry['sha'], entry['rejected_sha'], entry['etag']), (sha(raw), sha(bad), ETAG))
            self.assertEqual((stage / 'sources/raw/ep.txt').read_bytes(), raw)
            self._assert_output(stage, GOOD + self.good['ep'], CHANGED_SECURITY)
            self.assertNotIn('poison', (stage / 'CONVERT_EXCLUDED.csv').read_text())
        # Removed exclusions stay protective; new ones can only suppress
        # extracted blocks, never become @@ rules in the Master.
        auto = raw.replace(b'@@||protected.example.net^\n', b'@@||conv001.example.net^\n')
        result, stage = self._run({'646': GOOD, '651': CHANGED_SECURITY, 'ep': auto}, auto=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        state = json.loads((stage / 'fetch-state.json').read_text())['ep']
        self.assertEqual(state['retained_exceptions'], ['protected.example.net'])
        self.assertEqual(state['sha'], sha(auto))
        self._assert_output(stage, GOOD + self.good['ep'].replace(b'||conv001.example.net^\n', b''), CHANGED_SECURITY)
        flood = raw + b''.join(b'@@||conv%03d.example.net^\n' % i for i in range(11))
        result, stage = self._run({'646': GOOD, '651': CHANGED_SECURITY, 'ep': flood}, auto=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual((stage / 'sources/raw/ep.txt').read_bytes(), raw)
        self._assert_output(stage, GOOD + self.good['ep'], CHANGED_SECURITY)
        reviewed = raw + b'@@||another.example.org^\n'
        approvals = self.config / 'reviewed-exceptions.json'
        approvals.write_text(json.dumps({'ep': [sha(raw), sha(reviewed)]}))
        result, stage = self._run({'646': GOOD, '651': CHANGED_SECURITY, 'ep': reviewed})
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual((stage / 'sources/raw/ep.txt').read_bytes(), reviewed)
        self._assert_output(stage, GOOD + self.good['ep'], CHANGED_SECURITY)
        changed = reviewed + b'@@||other.example.net^\n'
        result, stage = self._run({'646': GOOD, '651': CHANGED_SECURITY, 'ep': changed})
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual((stage / 'sources/raw/ep.txt').read_bytes(), raw)
        removed = reviewed.replace(b'@@||protected.example.net^\n', b'')
        approvals.write_text(json.dumps({'ep': [sha(raw), sha(removed)]}))
        result, stage = self._run({'646': GOOD, '651': CHANGED_SECURITY, 'ep': removed})
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual((stage / 'sources/raw/ep.txt').read_bytes(), raw)
        (rawdir / 'ep.txt').write_bytes(raw + b'!tamper')
        result, _ = self._run({'646': GOOD, '651': SECURITY, 'ep': raw})
        self.assertIn('FAILED_NO_LAST_GOOD', result.stderr)

    def test_auto_promoted_source_next_to_bad_base(self):
        self.sources['dabc123'] = {'id': 3, 'name': 'Discovered', 'url': 'https://d.example/list', 'enabled': True}
        self._install_revision()
        promoted = rules('discovered')
        bad = GOOD + b'@@||new-exception.example.net^\n'
        result, stage = self._run({'646': bad, '651': SECURITY, 'dabc123': promoted})
        self.assertEqual(result.returncode, 0, result.stderr)
        self._assert_stale(stage, '646', bad)
        self.assertEqual((stage / 'C' / 'master-ads.txt').read_bytes(), GOOD + promoted)
        self.assertEqual((stage / 'C' / 'master-security.txt').read_bytes(), SECURITY)
        self.assertEqual((stage / 'C' / 'master-vietnam.txt').read_bytes(), b'')
        stats = json.loads((stage / 'stats.json').read_text(encoding='utf-8'))
        self.assertEqual(stats['before'], 1201)
        self.assertEqual(stats['unique'], 1201)
        self.assertEqual(stats['invalid'], 0)
        self._assert_revision_intact()


if __name__ == '__main__':
    unittest.main()
