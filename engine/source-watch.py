#!/usr/bin/python3
# Weekly health check of configured sources. Read-only: never enables or changes a source.
import json,subprocess as sp,csv,time,email.utils,os
from pathlib import Path
import idecfg,safefetch
os.chdir(idecfg.HOME);os.umask(0o077)
src=json.load(open('config/sources.json'));st=json.load(open('config/fetch-state.json')) if Path('config/fetch-state.json').exists() else {}
out=Path('reports/source-watch-%s.csv'%time.strftime('%Y%m%d'));warn=0
with out.open('w',newline='') as f:
 w=csv.writer(f);w.writerow('id name http last_modified_age_days etag_seen state_checked_age_h verdict'.split())
 for i,x in src.items():
  try:c,hh,_=safefetch.request(x['url'],method='HEAD',timeout=15,deadline=25);code=str(c);h={k.lower():v for k,v in hh.items()}   # validated + address-pinned, no proxy, redirects re-validated
  except Exception:code='ERR';h={}
  age=''
  if 'last-modified' in h:
   try:age=round((time.time()-email.utils.mktime_tz(email.utils.parsedate_tz(h['last-modified'])))/86400,1)
   except Exception:pass
  last=st.get(i,{}).get('last_ok') or st.get(i,{}).get('checked')
  chk=round((time.time()-last)/3600,1) if last else ''
  verdict='OK'
  if st.get(i,{}).get('fail_count'):verdict=st[i].get('review') or st[i]['status'];warn+=1
  elif code not in ('200','301','302'):verdict='UNAVAILABLE';warn+=1
  elif age!='' and age>90:verdict='STALE>90d';warn+=1
  w.writerow([i,x['name'],code,age,'yes' if 'etag' in h else 'no',chk,verdict]);time.sleep(1)
print('warnings',warn,out)
