import json, os, sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'engine'))
import semdedup


def run(*texts):
    with tempfile.TemporaryDirectory() as d:
        files = []
        for i, t in enumerate(texts):
            p = Path(d) / ('in%d.txt' % i)
            p.write_text(t, encoding='utf-8')
            files.append(str(p))
        stats = semdedup.run(files, str(Path(d) / 'out'))
        outs = [(Path(d) / 'out' / Path(f).name).read_text(encoding='utf-8').splitlines() for f in files]
        removed = (Path(d) / 'out' / 'SEMANTIC_REMOVED.txt').read_text(encoding='utf-8').splitlines()
        return outs, removed, stats


class SemDedup(unittest.TestCase):
    def test_child_of_plain_parent_removed(self):
        outs, rem, _ = run('||ads.example.com^\n||example.com^\n||a.b.example.com^\n')
        self.assertEqual(outs[0], ['||example.com^'])
        self.assertEqual(set(rem), {'||ads.example.com^', '||a.b.example.com^'})

    def test_exact_duplicate_across_files_and_case(self):
        outs, _, st = run('||Example.COM^\n', '||example.com^\n')
        self.assertEqual(outs, [['||example.com^'], []])
        self.assertEqual(st['exact_duplicate'], 1)

    def test_exceptions_modifiers_regex_never_removed(self):
        src = '||example.com^\n@@||ok.example.com^\n||x.example.com^$important\n/ads[0-9]+\\.example\\.com/\n'
        outs, rem, _ = run(src)
        self.assertEqual(outs[0], src.splitlines())
        self.assertEqual(rem, [])

    def test_badfilter_blocks_merge(self):
        src = '||example.com^\n||sub.example.com^\n||example.com^$badfilter\n'
        outs, _, _ = run(src)
        self.assertIn('||sub.example.com^', outs[0])

    def test_hosts_rule_covered_only_for_0000(self):
        outs, rem, _ = run('||example.com^\n0.0.0.0 a.example.com\n127.0.0.1 b.example.com\n')
        self.assertEqual(outs[0], ['||example.com^', '127.0.0.1 b.example.com'])
        self.assertEqual(rem, ['0.0.0.0 a.example.com'])

    def test_wildcard_covered_and_unrelated_kept(self):
        outs, rem, _ = run('||example.com^\n||ad*.example.com^\n||ad*.other.net^\n')
        self.assertEqual(outs[0], ['||example.com^', '||ad*.other.net^'])

    def test_tld_is_never_a_parent(self):
        outs, _, _ = run('||com^\n||example.com^\n')
        self.assertEqual(outs[0], ['||com^', '||example.com^'])

    def test_idn_canonicalised(self):
        outs, _, _ = run('||b\u00fccher.example^\n||xn--bcher-kva.example^\n')
        self.assertEqual(outs[0], ['||xn--bcher-kva.example^'])

    def test_comments_preserved(self):
        outs, _, _ = run('! comment\n||a.com^\n')
        self.assertEqual(outs[0], ['! comment', '||a.com^'])


if __name__ == '__main__':
    unittest.main()
