#!/usr/bin/python3
"""Manual quarantine of one explicitly identified promotion; never infer blame from a failed build."""
import hashlib,json,os,time,sys,fcntl
from pathlib import Path
import idecfg
os.chdir(idecfg.HOME);os.umask(0o077)
lock=open('update.lock','a')
fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
if Path('filters/pending').is_symlink():raise SystemExit(75)
src=json.load(open('config/sources.json'));pol=json.load(open('config/policy.json'))
bad=[i for i in src if sys.argv[1:]==[i] and i.startswith('d') and i[1:].isalnum() and len(i)==7]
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
        if u in reg['sources']:reg['sources'][u].update(status='quarantined',quarantined=time.strftime('%Y-%m-%dT%H:%M:%SZ'),verdict_reasons=['explicit quarantine after review'])
    R.write_text(json.dumps(reg,indent=1))
print('quarantined',bad)
