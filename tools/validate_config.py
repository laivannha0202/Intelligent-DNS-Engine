#!/usr/bin/env python3
"""Static validation of shipped configuration: JSON parse, source/policy consistency, unit rendering for every profile, config renderer output."""
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

import yaml

root = Path(__file__).resolve().parents[1]
errors = []
src = json.loads((root / 'config/sources.json').read_text())
pol = json.loads((root / 'config/policy.json').read_text())
vn = json.loads((root / 'profiles/vietnam.sources.json').read_text())
for k, v in {**src, **vn}.items():
    for f in ('url', 'name', 'id'):
        if f not in v:
            errors.append('source %s lacks %s' % (k, f))
    if not v['url'].startswith('https://'):
        errors.append('source %s is not https' % k)
    if k not in pol:
        errors.append('source %s has no policy entry' % k)
ids = [v['id'] for v in {**src, **vn}.values()]
if len(ids) != len(set(ids)):
    errors.append('duplicate source ids')
for n in ('valid', 'blind', 'marginal'):
    rows = [l for l in (root / ('config/p2/%s.tsv' % n)).read_text().splitlines() if l]
    if n != 'valid' and len(rows) != 600:
        errors.append('%s corpus must have 600 rows (gate.py requirement), has %d' % (n, len(rows)))
    if any(len(r.split('\t')) != 3 for r in rows):
        errors.append('%s corpus has malformed rows' % n)
for prof in ('lite', 'balanced', 'performance'):
    with tempfile.TemporaryDirectory() as d:
        r = subprocess.run([sys.executable, str(root / 'installer/render_units.py'), '--src', str(root / 'systemd'), '--out', d,
                            '--conf', str(root / ('profiles/%s.conf' % prof)), '--ide-home', '/opt/ide', '--agh-dir', '/opt/AdGuardHome'],
                           capture_output=True, text=True)
        if r.returncode:
            errors.append('render_units %s: %s' % (prof, r.stderr.strip()))
        else:
            for f in os.listdir(d):
                t = (Path(d) / f).read_text()
                if '@' in t and any(w.startswith('@') and w.endswith('@') for w in t.split()):
                    errors.append('unrendered placeholder in %s (%s)' % (f, prof))
with tempfile.TemporaryDirectory() as d:
    out = Path(d) / 'a.yaml'
    r = subprocess.run([sys.executable, str(root / 'installer/render_config.py'), '--out', str(out), '--agh-dir', '/opt/AdGuardHome',
                        '--password-hash', 'x'], capture_output=True, text=True)
    if r.returncode:
        errors.append('render_config: ' + r.stderr)
    else:
        c = yaml.safe_load(out.read_text())
        assert c['dns']['bind_hosts'] == ['127.0.0.1'] and c['schema_version'] == 35
        if oct(out.stat().st_mode & 0o777) not in ('0o600', '0o666', '0o644'):
            errors.append('config mode')
    r = subprocess.run([sys.executable, str(root / 'installer/render_config.py'), '--out', str(Path(d) / 'b.yaml'), '--agh-dir', '/x',
                        '--password-hash', 'x', '--listen-ip', '203.0.113.5'], capture_output=True, text=True)
    if r.returncode == 0:
        errors.append('render_config must refuse a public listen IP without --allow-client')
for w in (root / '.github/workflows').glob('*.yml'):
    yaml.safe_load(w.read_text())
print('validate_config: %d error(s)' % len(errors))
for e in errors:
    print(' -', e)
sys.exit(1 if errors else 0)
