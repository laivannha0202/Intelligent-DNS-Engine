"""Bounded-memory difference of two rule files (replaces two in-RAM sets of ~580k lines in publish-gate).
Both files are sorted by the system `sort` (byte order, spills to the staging directory) and merged as streams: O(1) Python memory,
RAM used by `sort` is capped with -S. Returns the same facts the set-based code derived:
  n_old   distinct lines of the old file (a set had no duplicates)
  n_new   lines of the new file; dup_new  True when the new file contains a repeated line
  added   lines only in new, removed  lines only in old (as sets, they are bounded by the 15 % volume guard before use)"""
import os
import subprocess
import tempfile


def _sorted(path, tmpdir, unique):
    fd, out = tempfile.mkstemp(dir=tmpdir, suffix='.sorted')
    os.close(fd)
    args = ['sort', '-S', '24M', '-T', tmpdir] + (['-u'] if unique else []) + ['-o', out, str(path)]
    subprocess.run(args, check=True, env=dict(os.environ, LC_ALL='C'))
    return out


def _stream(path):
    with open(path, 'rb') as f:
        for l in f:
            yield l.rstrip(b'\n')


def diff(old_path, new_path, tmpdir):
    so, sn = _sorted(old_path, tmpdir, True), _sorted(new_path, tmpdir, False)
    try:
        added, removed = set(), set()
        n_old = n_new = 0
        dup = False
        a, b = _stream(so), _stream(sn)
        x, y = next(a, None), next(b, None)
        prev = None
        while x is not None or y is not None:
            if y is not None:
                if y == prev:
                    dup = True
            if y is None or (x is not None and x < y):
                n_old += 1; removed.add(x.decode('utf-8', 'replace')); x = next(a, None)
            elif x is None or y < x:
                n_new += 1; prev = y; added.add(y.decode('utf-8', 'replace')); y = next(b, None)
            else:                                   # equal: present in both
                n_old += 1; n_new += 1; prev = y; x = next(a, None); y = next(b, None)
                while y is not None and y == prev:  # repeated lines in new
                    dup = True; n_new += 1; y = next(b, None)
        return n_old, n_new, dup, added, removed
    finally:
        for p in (so, sn):
            try:
                os.unlink(p)
            except OSError:
                pass
