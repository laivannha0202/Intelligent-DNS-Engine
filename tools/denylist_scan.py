#!/usr/bin/env python3
"""Scan the working tree and (with --history) every commit for strings listed in a PRIVATE denylist file (one literal per line, case-insensitive).
The denylist itself must never be committed: pass its path as argv[1] or via IDE_PRIVATE_DENYLIST. Exit 1 on any hit; 2 if no denylist is available."""
import os
import subprocess
import sys
from pathlib import Path

root = Path(__file__).resolve().parents[1]
args = [a for a in sys.argv[1:] if not a.startswith('--')]
path = args[0] if args else os.environ.get('IDE_PRIVATE_DENYLIST', '')
if not path or not Path(path).is_file():
    print('denylist_scan: no denylist file (set IDE_PRIVATE_DENYLIST)')
    sys.exit(2)
deny = [l.strip().lower() for l in Path(path).read_text(encoding='utf-8').splitlines() if l.strip()]
hits = 0


def scan(name, text):
    global hits
    low = text.lower()
    for d in deny:
        if d in low:
            hits += 1
            print('HIT %s contains a denylisted string (entry #%d)' % (name, deny.index(d) + 1))


for f in subprocess.check_output(['git', 'ls-files'], cwd=root, text=True).splitlines():
    p = root / f
    if p.is_file() and p.stat().st_size < 8_000_000:
        scan(f, p.read_text(encoding='utf-8', errors='replace'))
if '--history' in sys.argv:
    scan('<git history>', subprocess.run(['git', 'log', '--all', '-p', '--no-color'], cwd=root, capture_output=True, text=True, errors='replace').stdout)
print('denylist_scan: %d hit(s), %d entries' % (hits, len(deny)))
sys.exit(1 if hits else 0)
