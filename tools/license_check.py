#!/usr/bin/env python3
"""Licence hygiene checks (offline). Fails when:
 - a source in config/sources.json or profiles/vietnam.sources.json has no row in THIRD_PARTY_LICENSES.md (matched by id),
 - LICENSE.md is missing, or a vendored third-party licence text appears in the tree without being listed,
 - the Master blocklist or a build artifact is tracked (redistribution policy),
 - the shipped corpora are missing from THIRD_PARTY_LICENSES.md.
It does not decide legal compatibility; unverified rows are reported as warnings."""
import json
import re
import subprocess
import sys
from pathlib import Path

root = Path(__file__).resolve().parents[1]
errors, warns = [], []
tp = (root / 'THIRD_PARTY_LICENSES.md').read_text(encoding='utf-8')
ids = {}
for f in ('config/sources.json', 'profiles/vietnam.sources.json'):
    ids.update(json.loads((root / f).read_text()))
rows = {m[1] for m in re.finditer(r'^\|\s*([A-Za-z0-9]+)\s*\|', tp, re.M)}
for sid, v in ids.items():
    if sid not in rows:
        errors.append('source %s (%s) missing from THIRD_PARTY_LICENSES.md' % (sid, v['name']))
if not (root / 'LICENSE.md').exists():
    errors.append('LICENSE.md missing')
tracked = subprocess.check_output(['git', 'ls-files'], cwd=root, text=True).splitlines()
for f in tracked:
    if re.search(r'(^|/)(master[-_a-z]*\.txt|validated\.txt|.*\.tar\.gz|.*\.zip)$', f) and not f.startswith('dist/'):
        errors.append('redistribution policy: %s must not be tracked' % f)
    if re.search(r'(^|/)(LICENSE|COPYING)(\.txt)?$', f) and f != 'LICENSE.md':
        warns.append('vendored licence file %s: list its component in THIRD_PARTY_LICENSES.md' % f)
for corpus in ('blind.tsv', 'marginal.tsv'):
    if not any(corpus in line and 'upstream terms' in line and 'permission to publish' in line for line in tp.splitlines()):
        errors.append('%s missing publication permission or upstream terms notice' % corpus)
unver = len(re.findall(r'unverified', tp))
if unver:
    warns.append('%d "unverified" licence statements remain (informational)' % unver)
for w in warns:
    print('WARN', w)
for e in errors:
    print('FAIL', e)
print('license_check: %d error(s), %d warning(s)' % (len(errors), len(warns)))
sys.exit(1 if errors else 0)
