#!/usr/bin/python3
from stage import *
import collections,hashlib,re
folder=Path(sys.argv[1]);report=Path(sys.argv[2]);report.mkdir(exist_ok=True)
initial=sys.argv[3]=='initial'
if not initial and sys.argv[3]!='daily':sys.exit(64)
validset={h:'service' for h in valid}
for h in 'api.push.apple.com firebaseinstallations.googleapis.com oauth2.googleapis.com accounts.google.com www.gstatic.com recaptcha.net graph.facebook.com api.github.com login.microsoftonline.com api.stripe.com api.paypal.com www.vietinbank.vn www.bidv.com.vn www.agribank.com.vn www.acb.com.vn www.vpbank.com.vn accounts.spotify.com securepayments.sberbank.ru'.split():validset[h]='api'
for cat,h,_ in csv.reader(open('config/p2/valid.tsv'),delimiter='\t'):validset.setdefault(h,cat)
if len(validset)<1000:raise ValueError('valid corpus')
controls={}
for name in ['blind','marginal']:
 rows=list(csv.reader(open('config/p2/'+name+'.tsv'),delimiter='\t'))
 if len(rows)!=600:raise ValueError('missing corpus')
 for cat,h,label in rows:controls.setdefault(h,[]).append((name,cat,label))
private=set()
with open(prod/'data/querylog.json') as log:
 for l in log:
  x=json.loads(l);h=x['QH']
  if h not in validset and re.fullmatch('[A-Za-z0-9_.-]{1,253}',h):private.add(h)
  if len(private)>=2000:break
samples=list(dict.fromkeys(list(validset)+list(controls)+sorted(private)))
profiles={'raw':sorted((folder/'sources').glob('*.txt'))} if initial else {'live':[prod/'userfilters/validated.txt']}
if initial:
 for k in ['A','B']:profiles[k]=sorted(x for x in (folder/k).glob('*.txt') if x.stat().st_size)
profiles['C']=[folder/'master.txt'];decisions={};perf={}
for k,paths in profiles.items():
 prior=os.times();res={}
 with server(paths) as (p,t):
  for i,h in enumerate(samples):
   r=api('filtering/check_host?'+urllib.parse.urlencode({'name':h}))['reason'];res[h]=r
   if not i%128 and memory()<165:raise Deferred('RAM guard in gate: MemAvailable %d MiB < 165 MiB'%memory())
  ts=[]
  # With 120 probes p99 is the second slowest packet. Use the same
  # 400-probe window for both profiles so isolated scheduler stalls do not dominate.
  for h in ads[:2]*200:
   ms,code,n=query(h);time.sleep(.01)
   if code not in (0,3):raise ValueError('DNS canary')
   ts.append(ms)
  high=rss(p)
 after=os.times();perf[k]=[t,high,round(after.children_user+after.children_system-prior.children_user-prior.children_system,3),*summary(ts)];decisions[k]=res
 print(k,perf[k],flush=True)
def blocked(k,h):return decisions[k][h].startswith('Filtered')
base=next(iter(profiles));bad=[]
with (report/'REGRESSION_TEST.csv').open('w') as f:
 w=csv.writer(f);w.writerow(['category','domain',*profiles])
 for h,c in validset.items():
  w.writerow([c,h,*[decisions[k][h] for k in profiles]])
  if blocked('C',h) and (not blocked(base,h) or c in ('service','api')):bad.append('valid')
with (report/'AD_TRACKER_COVERAGE.csv').open('w') as f:
 w=csv.writer(f);w.writerow(['panel','type','source','n',*profiles]);groups=collections.defaultdict(list)
 for h,labels in controls.items():
  for pair in labels:groups[pair].append(h)
 for label,hosts in groups.items():w.writerow([*label,len(hosts),*[sum(blocked(k,h) for h in hosts) for k in profiles]])
summarydata={'valid':len(validset),'private':len(private),'performance':perf}
for k in profiles:
 d={'valid_block':sum(blocked(k,h) for h in validset),'private_delta':sum(blocked(k,h)!=blocked(base,h) for h in private),'all_delta':sum(blocked(k,h)!=blocked(base,h) for h in samples)}
 for panel in ('blind','marginal'):
  for cat in ('ad','tracker','threat'):
   d[panel+'_'+cat]=sum(blocked(k,h) for h,labels in controls.items() if any(z[:2]==(panel,cat) for z in labels))
 summarydata[k]=d
print(summarydata,flush=True);(report/'gate.json').write_text(json.dumps(summarydata,indent=2))
if initial and summarydata['C']['all_delta']:bad.append('equivalence')
if not initial and any(blocked('C',h) and not blocked(base,h) for h in private):bad.append('private-review')
if any(summarydata['C']['blind_'+cat]+3<summarydata[base]['blind_'+cat] for cat in ('ad','tracker','threat')):bad.append('coverage')
if perf['C'][1]>235 or perf['C'][-2]>max(4,2*perf[base][-2]) or perf['C'][-1]>max(20,3*perf[base][-1]):bad.append('resources')
if bad:raise RuntimeError(str(set(bad)))
(report/'PASS').write_text(hashlib.sha256((folder/'master.txt').read_bytes()).hexdigest()+'\n')
