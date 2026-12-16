#!/usr/bin/env python3
"""Generate static status badges (SVG, no external service) from real results:
version (VERSION), AdGuard Home pin (installer/versions.env), Local CI result (a ci-logs result.json), integration checks (a log with the summary line).
Usage: make_badges.py --ci RESULT.json [--integration LOG ...]   -> docs/assets/badge-*.svg
Never invents a result: a missing input produces an 'unknown' badge."""
import argparse
import json
import re
from pathlib import Path

root = Path(__file__).resolve().parents[1]
out = root / 'docs/assets'


def width(t):
    return int(len(t) * 6.6) + 14


def badge(name, label, value, color):
    lw, vw = width(label), width(value)
    svg = ('<svg xmlns="http://www.w3.org/2000/svg" width="%d" height="20" role="img" aria-label="%s: %s">'
           '<title>%s: %s</title><rect width="%d" height="20" rx="3" fill="#2f3b4c"/>'
           '<rect x="%d" width="%d" height="20" rx="3" fill="%s"/><rect x="%d" width="4" height="20" fill="%s"/>'
           '<g fill="#fff" font-family="Verdana,DejaVu Sans,sans-serif" font-size="11" text-anchor="middle">'
           '<text x="%d" y="14">%s</text><text x="%d" y="14">%s</text></g></svg>') % (
        lw + vw, label, value, label, value, lw + vw, lw, vw, color, lw, color, lw // 2, label, lw + vw // 2, value)
    (out / ('badge-%s.svg' % name)).write_text(svg, encoding='utf-8')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--ci')
    ap.add_argument('--integration', nargs='*', default=[])
    a = ap.parse_args()
    ver = (root / 'VERSION').read_text().strip()
    badge('version', 'version', 'v' + ver, '#1f6feb' if '-rc' not in ver else '#d29922')
    badge('status', 'status', 'release candidate' if '-rc' in ver else 'stable', '#d29922' if '-rc' in ver else '#2da44e')
    agh = re.search(r'AGH_VERSION=(\S+)', (root / 'installer/versions.env').read_text())[1]
    badge('adguardhome', 'AdGuard Home', agh, '#68bc71')
    if a.ci and Path(a.ci).is_file():
        d = json.loads(Path(a.ci).read_text(encoding='utf-8-sig'))
        ok = d['result'].endswith('PASS')
        badge('localci', 'local CI', '%s (%s)' % ('pass' if ok else 'FAIL', d['commit'][:7]), '#2da44e' if ok else '#cf222e')
    else:
        badge('localci', 'local CI', 'unknown', '#6e7781')
    tot = []
    for f in a.integration:
        m = re.search(r'^integration: (\d+) passed, (\d+) failed', Path(f).read_text(encoding='utf-8', errors='replace'), re.M)
        if m:
            tot.append((int(m[1]), int(m[2])))
    if tot and a.integration:
        good = all(f == 0 for _, f in tot)
        badge('integration', 'integration', '%d/%d x%d distros' % (min(p for p, _ in tot), min(p for p, _ in tot) + max(f for _, f in tot), len(tot)) if good else 'FAIL', '#2da44e' if good else '#cf222e')
    else:
        badge('integration', 'integration', 'unknown', '#6e7781')
    badge('license', 'license', 'all rights reserved', '#6e7781')


if __name__ == '__main__':
    main()
