#!/usr/bin/python3
"""Archive safety for backups (stdlib only, Python >= 3.8).

  backup_safety.py inspect ARCHIVE            exit 0 when every member is acceptable, else print the first problem and exit 65
  backup_safety.py extract ARCHIVE DEST       inspect, then extract into the (existing, empty-or-staging) directory DEST with owner 0:0
  backup_safety.py check-dir BACKUP_DIR       checksums, manifest schema, archive set == SHA256SUMS set, every archive inspected

Accepted members: regular files, directories, relative symlinks that stay inside the archive root, hardlinks to a member under the same rule.
Rejected: absolute names, '..' components, NUL, device/fifo/socket entries, setuid/setgid bits, world-writable files, symlinks with absolute or escaping
targets, any member reached THROUGH a symlink of the same archive (symlink-then-write attack), more than MAX_MEMBERS members or MAX_BYTES unpacked."""
import hashlib
import json
import os
import posixpath
import sys
import tarfile

MAX_MEMBERS = 200000
MAX_BYTES = 8 << 30
REQUIRED = ('created_utc', 'includes_secrets', 'ide_version', 'archives')


class Unsafe(Exception):
    pass


def _norm(name):
    if '\0' in name or name.startswith('/'):
        raise Unsafe('absolute or malformed name %r' % name)
    parts = name.split('/')
    if any(p == '..' for p in parts):
        raise Unsafe('parent traversal in %r' % name)
    return posixpath.normpath(name)


def _inside(base_dir, target):
    r = posixpath.normpath(posixpath.join(base_dir, target))
    return not (r == '..' or r.startswith('../') or posixpath.isabs(r))


def check_members(members):
    syms = set()
    total = 0
    names = set()
    if len(members) > MAX_MEMBERS:
        raise Unsafe('too many members (%d)' % len(members))
    for m in members:
        n = _norm(m.name)
        pre = n.split('/')
        for i in range(1, len(pre)):
            if '/'.join(pre[:i]) in syms:
                raise Unsafe('%r is reached through a symlink' % m.name)
        if m.issym():
            if posixpath.isabs(m.linkname) or '\0' in m.linkname or not _inside(posixpath.dirname(n), m.linkname):
                raise Unsafe('symlink %r -> %r leaves the archive root' % (m.name, m.linkname))
            syms.add(n)
        elif m.islnk():
            _norm(m.linkname)
            if posixpath.normpath(m.linkname) not in names:
                raise Unsafe('hardlink %r to a member that is not in the archive' % m.name)
        elif not (m.isreg() or m.isdir()):
            raise Unsafe('special file %r (type %r)' % (m.name, m.type))
        if m.mode & 0o6000:
            raise Unsafe('setuid/setgid bit on %r' % m.name)
        if m.mode & 0o002 and not (m.issym() or m.islnk()):   # symlink/hardlink members carry 0777 or the target's mode; a hardlink target is itself a member and checked there
            raise Unsafe('world-writable %r' % m.name)
        total += max(m.size, 0)
        if total > MAX_BYTES:
            raise Unsafe('unpacked size exceeds %d bytes' % MAX_BYTES)
        names.add(n)
    return total


def inspect(archive):
    with tarfile.open(archive, 'r:gz') as t:
        return check_members(t.getmembers())


def extract(archive, dest):
    if os.path.islink(dest) or not os.path.isdir(dest):
        raise Unsafe('destination %s is not a plain directory' % dest)
    with tarfile.open(archive, 'r:gz') as t:
        members = t.getmembers()
        check_members(members)
        for m in members:
            m.uid = m.gid = 0
            m.uname = m.gname = ''
            m.mode &= 0o777
        t.extractall(dest, members=members)


def sha256(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for c in iter(lambda: f.read(1 << 20), b''):
            h.update(c)
    return h.hexdigest()


def check_dir(b):
    if os.path.islink(b) or not os.path.isdir(b):
        raise Unsafe('not a backup directory')
    sums = {}
    for line in open(os.path.join(b, 'SHA256SUMS'), encoding='utf-8'):
        line = line.rstrip('\n')
        if not line:
            continue
        h, _, name = line.partition('  ')
        if len(h) != 64 or not name or '/' in name or name.startswith('.'):
            raise Unsafe('bad SHA256SUMS line %r' % line)
        sums[name] = h
    for name, h in sums.items():
        p = os.path.join(b, name)
        if os.path.islink(p) or not os.path.isfile(p):
            raise Unsafe('%s listed but missing or not a regular file' % name)
        if sha256(p) != h:
            raise Unsafe('checksum mismatch: %s' % name)
    man = json.load(open(os.path.join(b, 'MANIFEST.json'), encoding='utf-8'))
    for k in REQUIRED:
        if k not in man:
            raise Unsafe('MANIFEST.json lacks %r' % k)
    on_disk = sorted(f for f in os.listdir(b) if f.endswith('.tar.gz'))
    if on_disk != sorted(man['archives']) or sorted(n for n in sums if n.endswith('.tar.gz')) != on_disk:
        raise Unsafe('archive set differs between directory, MANIFEST.json and SHA256SUMS')
    if 'MANIFEST.json' not in sums:
        raise Unsafe('MANIFEST.json is not covered by SHA256SUMS')
    for a in on_disk:
        inspect(os.path.join(b, a))
    return man


def main(argv):
    try:
        if len(argv) == 3 and argv[1] == 'inspect':
            inspect(argv[2])
        elif len(argv) == 4 and argv[1] == 'extract':
            extract(argv[2], argv[3])
        elif len(argv) == 3 and argv[1] == 'check-dir':
            check_dir(argv[2])
        else:
            print(__doc__.split('\n')[0], file=sys.stderr)
            return 64
    except (Unsafe, tarfile.TarError, OSError, ValueError, KeyError) as e:
        print('unsafe or corrupt backup: %s' % e, file=sys.stderr)
        return 65
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
