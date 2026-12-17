import os, random, sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'engine'))
import shutil
import pubdiff


@unittest.skipUnless(shutil.which('sort') and os.name == 'posix', 'needs POSIX sort')
class PubDiff(unittest.TestCase):
    def check(self, old, new):
        with tempfile.TemporaryDirectory() as d:
            po, pn = Path(d) / 'o', Path(d) / 'n'
            po.write_text(''.join(l + '\n' for l in old)); pn.write_text(''.join(l + '\n' for l in new))
            n_old, n_new, dup, added, removed = pubdiff.diff(po, pn, d)
            so, sn = set(old), set(new)
            self.assertEqual((n_old, n_new, dup), (len(so), len(new), len(sn) != len(new)))
            self.assertEqual((added, removed), (sn - so, so - sn))

    def test_basic_and_duplicates(self):
        self.check(['||a.com^', '||b.com^'], ['||b.com^', '||c.com^'])
        self.check(['||a.com^'], ['||a.com^', '||a.com^'])
        self.check([], ['||a.com^'])
        self.check(['||a.com^'], [])
        self.check(['||a.com^', '||a.com^'], ['||a.com^'])        # old duplicates count once, like a set

    def test_random_equivalence_with_sets(self):
        r = random.Random(5)
        pool = ['||%s.example^' % ''.join(r.choice('abcxyz') for _ in range(r.randint(1, 4))) for _ in range(300)]
        for _ in range(25):
            self.check([r.choice(pool) for _ in range(r.randint(0, 120))], [r.choice(pool) for _ in range(r.randint(0, 120))])
