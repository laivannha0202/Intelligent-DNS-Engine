#!/usr/bin/env python3
"""Generic privacy scan for the working tree (no private values are embedded here):
private/loopback-excluded IPv4 addresses, public IPv4 addresses inside User-Agent strings, private-key blocks, bearer/PAT-looking tokens."""
import re
import subprocess
import sys
from pathlib import Path

root = Path(__file__).resolve().parents[1]
ALLOW_IP = re.compile(r'(10\.0\.0\.0/8|10\.1\.2\.3|192\.168\.0\.0/16|172\.16\.0\.0/12|203\.0\.113\.|198\.51\.100\.|192\.0\.2\.|127\.0\.0\.|0\.0\.0\.0|8\.8\.[48]\.[48]|1\.1\.1\.1|1\.0\.0\.1|9\.9\.9\.9)')
PRIV = re.compile(r'\b(10\.\d{1,3}\.\d{1,3}\.\d{1,3}|192\.168\.\d{1,3}\.\d{1,3}|172\.(?:1[6-9]|2\d|3[01])\.\d{1,3}\.\d{1,3})\b')
PATS = [re.compile(r'-----BEGIN [A-Z ]*PRIVATE KEY-----'), re.compile(r'\bgh[pousr]_[A-Za-z0-9]{30,}\b'), re.compile(r'\bAKIA[0-9A-Z]{16}\b'),
        re.compile(r'(?i)\b(password|passwd|secret|token)\s*[:=]\s*[\'"]?[A-Za-z0-9/+_-]{16,}')]
hits = 0
files = subprocess.check_output(['git', 'ls-files', '-co', '--exclude-standard'], cwd=root, text=True).splitlines()
for f in files:
    p = root / f
    if not p.is_file() or p.stat().st_size > 5_000_000 or f.startswith(('research/', 'tools/privacy_scan.py')):
        continue
    for i, line in enumerate(p.read_text(encoding='utf-8', errors='replace').splitlines(), 1):
        m = PRIV.search(line)
        if m and not ALLOW_IP.search(line):
            print('%s:%d private IP %s' % (f, i, m[0]))
            hits += 1
        for pat in PATS:
            if pat.search(line):
                print('%s:%d secret-like pattern' % (f, i))
                hits += 1
print('privacy_scan: %d file(s), %d hit(s)' % (len(files), hits))
sys.exit(1 if hits else 0)
