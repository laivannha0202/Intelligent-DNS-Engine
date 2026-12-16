#!/usr/bin/python3
"""If the updater fails after a discovered source was auto-promoted, remove ALL auto-promoted sources (ids 'd*') so the normal
sources keep updating. Exit 0 if something was removed (caller retries once), 1 otherwise."""
import hashlib,json,os,time
from pathlib import Path
import idecfg
os.chdir(idecfg.HOME);os.umask(0o077)
src=json.load(open('config/sources.json'));pol=json.load(open('config/policy.json'))
bad=[i for i in src if i.startswith('d') and i[1:].isalnum() and len(i)==7]
if not bad:raise SystemExit(1)
Path('config/backup-promote').mkdir(exist_ok=True);ts=int(time.time())
for f in ('sources.json','policy.json','p2/source-manifest.sha'):Path('config/backup-promote/%s-q%s'%(f.replace('/','_'),ts)).write_text(Path('config/'+f).read_text())
urls=[src[i]['url'] for i in bad]
for i in bad:src.pop(i);pol.pop(i,None)
Path('config/sources.json').write_text(json.dumps(src,indent=1));Path('config/policy.json').write_text(json.dumps(pol,indent=1))
Path('config/p2/source-manifest.sha').write_text('%s  config/sources.json\n'%hashlib.sha256(Path('config/sources.json').read_bytes()).hexdigest())
R=Path('config/sources-registry.json')
if R.exists():
    reg=json.loads(R.read_text())
    for u in urls:
        if u in reg['sources']:reg['sources'][u].update(status='quarantined',quarantined=time.strftime('%Y-%m-%dT%H:%M:%SZ'),verdict_reasons=['pipeline failed after promotion'])
    R.write_text(json.dumps(reg,indent=1))
print('quarantined',bad)
