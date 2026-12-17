"""The streaming semdedup must produce byte-identical output to the list-based rc.5 implementation (frozen as a test oracle)."""
import random, sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'engine'))
sys.path.insert(0, str(Path(__file__).resolve().parent / 'fixtures'))
import semdedup
import semdedup_reference as ref

LABELS = ['a', 'ad', 'ads', 'cdn', 'x1', 'b\u00fccher', 'xn--bcher-kva', 'Mixed', 'www']
TLDS = ['com', 'net', 'co.uk', 'example', 'vn']


def rand_domain(r):
    return '.'.join(r.choice(LABELS) for _ in range(r.randint(0, 3))).strip('.') + ('.' if False else '') + ('.' if r.random() < .0 else '') + '.' + r.choice(TLDS)


def rand_line(r):
    d = rand_domain(r).lstrip('.')
    k = r.random()
    if k < .45: return '||%s^' % d
    if k < .55: return '||%s^' % d.upper()
    if k < .70: return '0.0.0.0 %s' % d
    if k < .75: return '127.0.0.1 %s' % d
    if k < .82: return '||*%s^' % ('.' + d)
    if k < .86: return '||ad*.%s^' % d
    if k < .90: return '@@||%s^' % d
    if k < .93: return '||%s^$important' % d
    if k < .95: return '||%s^$badfilter' % d
    if k < .97: return '/ads[0-9]+\\.%s/' % d.replace('.', '\\.')
    if k < .98: return '! comment %s' % d
    return ''


class Stream(unittest.TestCase):
    def test_random_inputs_identical_to_reference(self):
        r = random.Random(20261217)
        for trial in range(40):
            with tempfile.TemporaryDirectory() as d:
                files = []
                for i in range(r.randint(1, 3)):
                    p = Path(d) / ('in%d.txt' % i)
                    p.write_text(''.join(rand_line(r) + '\n' for _ in range(r.randint(0, 200))), encoding='utf-8')
                    files.append(str(p))
                s_old = ref.run(files, str(Path(d) / 'old'))
                s_new = semdedup.run(files, str(Path(d) / 'new'))
                self.assertEqual(s_old, s_new, 'stats trial %d' % trial)
                names = [Path(f).name for f in files] + ['SEMANTIC_REMOVED.csv', 'SEMANTIC_REMOVED.txt', 'SEMANTIC_STATS.json']
                for n in names:
                    self.assertEqual((Path(d) / 'old' / n).read_bytes().replace(b'\r\n', b'\n'), (Path(d) / 'new' / n).read_bytes().replace(b'\r\n', b'\n'), '%s trial %d' % (n, trial))   # the rc.5 oracle writes CRLF on Windows only
