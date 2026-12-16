#!/usr/bin/env python3
"""Render systemd unit templates (*.in -> *) using values from ide.conf. Fails on any unresolved @PLACEHOLDER@."""
import argparse
import os
import re
import sys


def parse_conf(path):
    conf = {}
    for line in open(path, encoding='utf-8'):
        line = line.strip()
        if line and not line.startswith('#') and '=' in line:
            k, v = line.split('=', 1)
            conf[k.strip()] = v.strip().strip('"').strip("'")
    return conf


def mem_high(v):
    m = re.fullmatch(r'(\d+)([MG])', v)
    if not m:
        raise SystemExit('bad memory value %r' % v)
    mb = int(m[1]) * (1024 if m[2] == 'G' else 1)
    return '%dM' % (mb * 80 // 100)


def render(text, conf, ide_home, agh_dir):
    vals = {'IDE_HOME': ide_home, 'AGH_DIR': agh_dir}
    for k, v in conf.items():
        if k.startswith('LIMIT_'):
            vals[k] = v
            if k.endswith('_MEM'):
                vals[k + '_HIGH'] = mem_high(v)
    def sub(m):
        if m[1] not in vals:
            raise SystemExit('unresolved placeholder @%s@' % m[1])
        return vals[m[1]]
    return re.sub(r'@([A-Z_]+)@', sub, text)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--src', required=True)
    ap.add_argument('--out', required=True)
    ap.add_argument('--conf', required=True)
    ap.add_argument('--ide-home', required=True)
    ap.add_argument('--agh-dir', required=True)
    ap.add_argument('--skip', action='append', default=[])
    a = ap.parse_args()
    conf = parse_conf(a.conf)
    os.makedirs(a.out, exist_ok=True)
    for name in sorted(os.listdir(a.src)):
        if name in a.skip:
            continue
        text = open(os.path.join(a.src, name), encoding='utf-8').read()
        out_name = name[:-3] if name.endswith('.in') else name
        tmp = os.path.join(a.out, out_name + '.tmp')
        with open(tmp, 'w', encoding='utf-8', newline='\n') as f:
            f.write(render(text, conf, a.ide_home, a.agh_dir) if name.endswith('.in') else text)
        os.replace(tmp, os.path.join(a.out, out_name))
        print(out_name)


if __name__ == '__main__':
    main()
