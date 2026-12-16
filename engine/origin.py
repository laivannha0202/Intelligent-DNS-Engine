#!/usr/bin/python3
import sys,json,os
from pathlib import Path
import idecfg
os.chdir(idecfg.HOME);os.umask(0o077)
if len(sys.argv)!=2 or sys.argv[1] not in ('initial','serving','current','previous','pending'):sys.exit(64)
folder=Path('filters/test1' if sys.argv[1]=='initial' else 'filters/'+sys.argv[1]);f=json.load(open('config/sources.json'));rule=sys.stdin.readline(8194).strip()
if not rule or len(rule)>8192:sys.exit(64)
found=False
for i,x in f.items():
 p=folder/'sources'/(i+'.txt')
 if not p.exists():continue
 for n,line in enumerate(p.open(encoding='utf-8-sig'),1):
  if line.strip()==rule:print(i,x['name'],n);found=True
sys.exit(0 if found else 1)
