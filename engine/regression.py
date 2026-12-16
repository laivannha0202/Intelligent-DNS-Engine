#!/usr/bin/python3
from stage import *
import resource,collections
folder=Path(sys.argv[1]);sources=json.load(open('config/sources.json'));before=sorted((folder/'sources').glob('*.txt'))
if len(before)!=len(sources):raise ValueError('sources')
# Select only local list entries. No external DNS in this namespace.
def sample(path,n):
 import re
 a=[]
 for line in path.open():
  m=re.fullmatch(r'\|\|([a-zA-Z0-9.-]+)\^',line.strip())
  if m and len(m[1])<200:a.append(m[1])
  if len(a)==n:return a
 return a
threat=sample(folder/'sources/674.txt',12)+sample(folder/'sources/675.txt',12)
if len(threat)<12:raise ValueError('threat corpus')
probe=valid+ads+threat;results={};stats={}
with open(folder/'FALSE_POSITIVE_TEST.csv','w') as f,open(folder/'FILTER_PERFORMANCE.csv','w') as g:
 w=csv.writer(f);w.writerow(['profile','type','host_or_index','reason']);z=csv.writer(g);z.writerow('profile startup_s HWM_MiB valid_block ads_block threat_block avg_ms median_ms p95_ms p99_ms CPU_s available_MiB'.split())
 for profile in ['raw','A','B','C']:
  paths=before if profile=='raw' else sorted(x for x in (folder/profile).glob('*.txt') if x.stat().st_size)
  prior=os.times();reasons=[];times=[]
  with server(paths) as (p,t):
   for i,h in enumerate(probe):
    r=api('filtering/check_host?'+urllib.parse.urlencode(dict(name=h)))['reason'];reasons.append(r.startswith('Filtered'))
    w.writerow([profile,'valid' if h in valid else 'ad' if h in ads else 'threat',h if h not in threat else i,r])
   for h in (ads[:2]+threat[:6])*10:
    time.sleep(.012)
    ms,code,n=query(h)
    if code not in (0,3):raise ValueError('DNS block test failed')
    times.append(ms)
   high=rss(p)
   if memory()<175:raise ValueError('free RAM')
  now=os.times();a=len(valid);b=a+len(ads);row=[profile,t,high,sum(reasons[:a]),sum(reasons[a:b]),sum(reasons[b:]),*summary(times),round(now.children_user+now.children_system-prior.children_user-prior.children_system,2),memory()];print(*row,flush=True);z.writerow(row);g.flush();f.flush();results[profile]=reasons;stats[profile]=row
if results['C']!=results['raw'] or stats['C'][3] or stats['C'][5]!=len(threat) or stats['C'][4]<2:raise ValueError('regression')
if stats['C'][2]>260 or stats['C'][8]>max(3,stats['raw'][8]*2) or stats['C'][9]>max(10,stats['raw'][9]*2):raise ValueError('resource guard')
