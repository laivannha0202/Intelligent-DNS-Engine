#!/usr/bin/python3
# Weekly health check of configured sources. Read-only: never enables or changes a source.
import json,subprocess as sp,csv,time,email.utils,os
from pathlib import Path
import idecfg
os.chdir(idecfg.HOME);os.umask(0o077)
src=json.load(open('config/sources.json'));st=json.load(open('config/fetch-state.json')) if Path('config/fetch-state.json').exists() else {}
out=Path('reports/source-watch-%s.csv'%time.strftime('%Y%m%d'));warn=0
with out.open('w',newline='') as f:
 w=csv.writer(f);w.writerow('id name http last_modified_age_days etag_seen state_checked_age_h verdict'.split())
 for i,x in src.items():
  r=sp.run(['curl','--proto','=https','-sSI','--max-time','25','-o','/dev/stdout',x['url']],capture_output=True,text=True)
  lines=r.stdout.replace('\r','').splitlines();code=lines[0].split()[1] if lines and len(lines[0].split())>1 else 'ERR'
  h={k.lower():v for k,v in (l.split(': ',1) for l in lines[1:] if ': ' in l)}
  age=''
  if 'last-modified' in h:
   try:age=round((time.time()-email.utils.mktime_tz(email.utils.parsedate_tz(h['last-modified'])))/86400,1)
   except Exception:pass
  chk=round((time.time()-st[i]['checked'])/3600,1) if i in st else ''
  verdict='OK'
  if code not in ('200','301','302'):verdict='UNAVAILABLE';warn+=1
  elif age!='' and age>90:verdict='STALE>90d';warn+=1
  w.writerow([i,x['name'],code,age,'yes' if 'etag' in h else 'no',chk,verdict]);time.sleep(1)
print('warnings',warn,out)
