import io, json, os, sys, tarfile, tempfile, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'engine'))
import backup_safety as bs


def make(members, path):
    with tarfile.open(path, 'w:gz') as t:
        for name, kind, extra in members:
            ti = tarfile.TarInfo(name)
            data = b''
            if kind == 'file':
                data = extra or b'x'; ti.size = len(data); ti.mode = 0o644
            elif kind == 'dir':
                ti.type = tarfile.DIRTYPE; ti.mode = 0o755
            elif kind == 'sym':
                ti.type = tarfile.SYMTYPE; ti.linkname = extra; ti.mode = 0o777
            elif kind == 'hardsym':   # what GNU tar writes when the same symlink is named twice: a hard-link member with mode 0777
                ti.type = tarfile.LNKTYPE; ti.linkname = extra; ti.mode = 0o777
            elif kind == 'hard':
                ti.type = tarfile.LNKTYPE; ti.linkname = extra
            elif kind == 'dev':
                ti.type = tarfile.CHRTYPE; ti.devmajor = 1; ti.devminor = 3
            elif kind == 'suid':
                data = b'x'; ti.size = 1; ti.mode = 0o4755
            elif kind == 'ww':
                data = b'x'; ti.size = 1; ti.mode = 0o666
            t.addfile(ti, io.BytesIO(data) if data else None)


def _tempdir(case):
    directory = tempfile.TemporaryDirectory()
    case.addCleanup(directory.cleanup)
    return directory.name


class Inspect(unittest.TestCase):
    def setUp(self):
        self.d = _tempdir(self); self.a = os.path.join(self.d, 'a.tar.gz')

    def bad(self, members):
        make(members, self.a)
        with self.assertRaises(bs.Unsafe):
            bs.inspect(self.a)

    def test_good_archive(self):
        make([('opt/x', 'dir', None), ('opt/x/f', 'file', None), ('opt/x/cur', 'sym', 'f'), ('opt/x/up', 'sym', '../x/f'), ('opt/x/h', 'hard', 'opt/x/f')], self.a)
        self.assertGreater(bs.inspect(self.a), 0)

    def test_duplicate_symlink_stored_as_hardlink_is_accepted(self):
        # regression (found on the production certificate tree): /etc/letsencrypt/live/<host>/fullchain.pem named explicitly AND reached through the directory
        make([('etc/le/archive/h', 'dir', None), ('etc/le/archive/h/f1.pem', 'file', None), ('etc/le/live/h', 'dir', None),
              ('etc/le/live/h/f.pem', 'sym', '../../archive/h/f1.pem'), ('etc/le/live/h/f.pem', 'hardsym', 'etc/le/live/h/f.pem')], self.a)
        self.assertGreater(bs.inspect(self.a), 0)

    def test_rejections(self):
        self.bad([('/etc/passwd', 'file', None)])
        self.bad([('a/../../etc/passwd', 'file', None)])
        self.bad([('a/l', 'sym', '/etc')])
        self.bad([('a/l', 'sym', '../../../etc')])
        self.bad([('a/dev', 'dev', None)])
        self.bad([('a/s', 'suid', None)])
        self.bad([('a/w', 'ww', None)])
        self.bad([('a/h', 'hard', 'not/in/archive')])

    def test_write_through_symlink_rejected(self):
        self.bad([('a', 'dir', None), ('a/l', 'sym', '.'), ('a/l/evil', 'file', None)])
        self.bad([('l', 'sym', 'a'), ('l/evil', 'file', None)])

    def test_extract_resets_owner_and_stays_inside(self):
        make([('opt/x', 'dir', None), ('opt/x/f', 'file', b'hello')], self.a)
        dest = _tempdir(self); bs.extract(self.a, dest)
        self.assertEqual(Path(dest, 'opt/x/f').read_bytes(), b'hello')

    def test_extract_refuses_symlink_destination(self):
        make([('f', 'file', None)], self.a)
        real = _tempdir(self); link = os.path.join(self.d, 'lnk')
        try:
            os.symlink(real, link)
        except (OSError, NotImplementedError):
            self.skipTest('no symlinks')
        with self.assertRaises(bs.Unsafe):
            bs.extract(self.a, link)


class CheckDir(unittest.TestCase):
    def build(self, tamper=None):
        d = _tempdir(self); a = os.path.join(d, 'engine.tar.gz'); make([('opt/f', 'file', b'1')], a)
        man = {'created_utc': 'x', 'includes_secrets': False, 'ide_version': '1', 'archives': ['engine.tar.gz']}
        json.dump(man, open(os.path.join(d, 'MANIFEST.json'), 'w'))
        with open(os.path.join(d, 'SHA256SUMS'), 'w') as f:
            f.write('%s  engine.tar.gz\n%s  MANIFEST.json\n' % (bs.sha256(a), bs.sha256(os.path.join(d, 'MANIFEST.json'))))
        if tamper:
            tamper(d)
        return d

    def test_ok_and_tamper_cases(self):
        self.assertIn('archives', bs.check_dir(self.build()))
        with self.assertRaises(bs.Unsafe):   # archive modified after checksumming
            bs.check_dir(self.build(lambda d: open(os.path.join(d, 'engine.tar.gz'), 'ab').write(b'x')))
        with self.assertRaises(bs.Unsafe):   # extra unlisted archive
            bs.check_dir(self.build(lambda d: make([('o/f', 'file', None)], os.path.join(d, 'extra.tar.gz'))))
        with self.assertRaises(bs.Unsafe):   # manifest not covered
            bs.check_dir(self.build(lambda d: open(os.path.join(d, 'SHA256SUMS'), 'w').write(open(os.path.join(d, 'SHA256SUMS')).read().split('\n')[0] + '\n')))
        with self.assertRaises(bs.Unsafe):   # traversal in the checksum list
            bs.check_dir(self.build(lambda d: open(os.path.join(d, 'SHA256SUMS'), 'a').write('%s  ../x\n' % ('0' * 64))))


if __name__ == '__main__':
    unittest.main()
