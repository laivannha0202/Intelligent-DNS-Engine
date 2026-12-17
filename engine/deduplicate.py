#!/usr/bin/python3
import csv,collections,hashlib,json,os,re,sys,subprocess as sp,shutil,itertools,time
from pathlib import Path
import idecfg,safefetch,pubdiff
def mark(label):   # IDE_MEMTRACE=1: print current/peak RSS (MiB) at stage boundaries, for low-memory tuning on a constrained host
 if os.environ.get('IDE_MEMTRACE'):
  v={l.split(':')[0]:int(l.split()[1])//1024 for l in open('/proc/self/status') if l.startswith(('VmRSS','VmHWM'))};print('MEM',label,v,file=sys.stderr,flush=True)
os.umask(0o077);os.chdir(idecfg.HOME)
sources=idecfg.enabled_sources(json.load(open(os.environ.get('SRC_CFG','config/sources.json'))));aux=[i for i,x in sources.items() if x.get('convert')=='exceptions'];conv=[i for i,x in sources.items() if x.get('convert')=='plain'];ids=[i for i in sources if i not in aux];old=Path('filters/current');dest=Path(sys.argv[1]);src=dest/'sources';src.mkdir(parents=True);(src/'raw').mkdir()
profiles={'A':[i for i in ['673','674','675'] if i in ids],'B':[i for i in ['646','670','647','673','674','675'] if i in ids],'C':ids}   # A/B are diagnostic subsets; sources absent from a profile are skipped
security={'651','670','674','675'}
def group(i):return 'vietnam' if i=='647' else 'security' if i in security else 'ads'
def prior_size(p):return p.stat().st_size
def table(name,header):
 f=open(dest/(name+'.csv'),'w',newline='');w=csv.writer(f);w.writerow(header.split());return f,w
qf,q=table('QUARANTINE_RULES','source line SHA256 reason')
def digest(x):return hashlib.sha256(x.encode()).hexdigest()
def rules(path,i):
 for n,line in enumerate(path.open(encoding='utf-8-sig'),1):
  s=line.strip()
  if not s or s.startswith(('!','#','[Adblock')):continue
  if len(s)>8192 or any(x in s for x in ('##','#@#','#$#','<html','<!DOCTYPE','\x00')) or ('/' in s and not s.lstrip('@').startswith(('/', '://')) and '/' in s.split('$')[0]) or not re.fullmatch(r'(?:@@)?(?:[|.*:/~-]|[A-Za-z0-9_])[^<>]*',s) or s.lower().startswith(('error ', 'not found','bad gateway','http://','https://')):
   q.writerow([i,n,digest(s),'unsupported']);continue
  yield s
SEMVER=2   # 2: disabled sources (incl. exceptions-only lists) are no longer downloaded or applied; forces one gated rebuild after upgrade
policy=json.load(open(os.environ.get('POL_CFG','config/policy.json')));sf=Path('config/fetch-state.json');state=json.load(sf.open()) if sf.exists() else {};new_state={};changed=[];reused=0;stale=[];failed=[]
if sys.argv[2]=='download':
 for i in ids+aux:
  raw=i in conv or i in aux;path=(src/'raw'/(i+'.txt')) if raw else src/(i+'.txt');st=state.get(i,{});serving=Path('filters/serving/sources/'+('raw/' if raw else '')+i+'.txt');hours=policy[i]['hours'];limit='33554432' if raw else '16777216'
  if serving.exists() and time.time()-st.get('checked',0)<hours*3600*.9:
   shutil.copyfile(serving,path);new_state[i]=st;reused+=1;continue
  now=time.time()
  if serving.exists() and st.get('backoff_until',0)>now:   # failing source: do not hammer it, keep serving the last good copy
   shutil.copyfile(serving,path);new_state[i]=st;reused+=1;stale.append(i);continue
  hdrs={}
  if serving.exists() and st.get('etag'):hdrs['If-None-Match']=st['etag']
  elif serving.exists() and st.get('lm'):hdrs['If-Modified-Since']=st['lm']
  code=0;err='';head={}
  for attempt in range(3):   # bounded retries for transient errors only; every attempt re-validates and pins the address (safefetch)
   ra=0
   try:
    with open(path,'wb') as fh:code,head,_=safefetch.request(sources[i]['url'],maxbytes=int(limit),timeout=15,deadline=90,headers=hdrs,dest=fh)
    head={k.lower():v for k,v in head.items()}
    if code in (200,304):break
    err='HTTP %d'%code
    if code not in (429,500,502,503,504):break
    ra=int(head['retry-after']) if str(head.get('retry-after','')).isdigit() else 0
   except (safefetch.UnsafeURL,ValueError) as e:err=type(e).__name__+': '+str(e)[:80];code=0;break   # unsafe or oversized: not retryable
   except Exception as e:err=type(e).__name__+': '+str(e)[:80];code=0
   if attempt<2:time.sleep(min(30,ra) if ra else (2,6)[attempt])
  if code==304:
   shutil.copyfile(serving,path);reused+=1
   new_state[i]={**st,'checked':now,'last_ok':now,'fail_count':0,'backoff_until':0,'status':'not-modified'}
  elif code==200:
   sha=hashlib.sha256(path.read_bytes()).hexdigest()
   new_state[i]={'etag':head.get('etag',''),'lm':head.get('last-modified',''),'checked':now,'sha':sha,'last_ok':now,'fail_count':0,'backoff_until':0,'status':'ok'}
   if not (serving.exists() and sha==st.get('sha')):changed.append(i)
  else:
   if not serving.exists():raise ValueError('source %s failed (%s) and there is no previous copy to keep serving'%(i,err))
   fc=st.get('fail_count',0)+1
   shutil.copyfile(serving,path);failed.append(i)
   new_state[i]={**st,'last_fail':now,'last_error':err,'fail_count':fc,'backoff_until':now+min(86400,3600*2**min(fc,5)),'status':'stale-serving-last-good'}
 cbp=Path('config/custom-block.txt');cbsha=hashlib.sha256(cbp.read_bytes()).hexdigest() if cbp.exists() else ''
 if cbsha!=state.get('cb',{}).get('sha',''):changed.append('cb')
 new_state['cb']={'sha':cbsha}
 if state.get('sem',{}).get('ver')!=SEMVER:changed.append('sem')
 new_state['sem']={'ver':SEMVER}
 (dest/'fetch-state.json').write_text(json.dumps(new_state,indent=1))
 print('sources changed',changed,'reused',reused,'failed-kept-last-good',failed,'in-backoff',stale,flush=True)
 with open('config/source-history.jsonl','a') as hf:
  for i in changed:
   if i in new_state and 'sha' in new_state[i]:hf.write(json.dumps({'ts':time.time(),'id':i,'sha':new_state[i]['sha']})+'\n')
 if not changed and Path('filters/serving').exists():sys.exit(3)
cbp=Path('config/custom-block.txt')
if cbp.exists():
 (src/'cb.txt').write_text(''.join(l if l.endswith('\n') else l+'\n' for l in cbp.read_text().splitlines() if l.strip() and not l.startswith(('!','#'))))
 if (src/'cb.txt').stat().st_size:   # a template with comments only contributes no source (and no empty file the gates would trip on)
  sources['cb']={'id':1900000099,'name':'Operator-verified custom block','url':'local','enabled':True};ids.append('cb')
 else:(src/'cb.txt').unlink()
HOST=re.compile(r'^\|\|([a-z0-9][a-z0-9._-]{0,250}[a-z0-9])\^$');EXC=re.compile(r'^@@\|\|([a-z0-9][a-z0-9._-]*)[\^/$:*]')
VALID=re.compile(r'^(?:[a-z0-9_](?:[a-z0-9_-]{0,61}[a-z0-9_])?\.)+[a-z][a-z0-9-]{1,62}$')
SHARED=('amazonaws.com','cloudfront.net','azurewebsites.net','googleusercontent.com','appspot.com','herokuapp.com','github.io','pages.dev','workers.dev','netlify.app','vercel.app','web.app','firebaseapp.com','blogspot.com','wordpress.com','akamaihd.net','akamaized.net','fastly.net','edgekey.net','edgesuite.net','azureedge.net','trafficmanager.net','windows.net','cloudapp.net','herokudns.com')
def conv_host(l):
 l=l.strip().lower();m=HOST.match(l)
 if m:return m[1]
 m=re.match(r'^(?:0\.0\.0\.0|127\.0\.0\.1)\s+([a-z0-9][a-z0-9._-]{0,250}[a-z0-9])$',l)
 if m:return m[1]
 if l and l[0] not in '#!' and '.' in l and re.fullmatch(r'[a-z0-9][a-z0-9._-]{0,250}[a-z0-9]',l):return l
def apex(d):
 p=d.split('.');return '.'.join(p[-3:]) if len(p)>2 and p[-2] in ('co','com','net','org','gov','edu','ac') and len(p[-1])==2 else '.'.join(p[-2:])
mark('before-convert')
if conv:
 top=set(l.split(',')[1] for l in open('config/top20k.txt').read().split() if ',' in l)
 exc=set()
 for i in conv+aux:
  for l in (src/'raw'/(i+'.txt')).open(errors='replace'):
   if l[:2]=='@@':
    m=EXC.match(l.strip().lower())
    if m:exc.add(m[1])
 excs=set(exc);suffix=set()
 for e in exc:
  p=e.split('.')
  for k in range(len(p)-1):suffix.add('.'.join(p[k:]))
 plain=set()
 for i in ids:
  if i in conv:continue
  for l in (src/(i+'.txt')).open(errors='replace'):
   m=HOST.match(l.strip().lower())
   if m:plain.add(m[1])
 def parent_blocked(d):
  p=d.split('.');return any('.'.join(p[k:]) in plain for k in range(len(p)-1))
 BENCH=set(l.strip() for l in open('config/qlog-exclude-clients.txt') if l.strip() and not l.startswith('#')) if Path('config/qlog-exclude-clients.txt').exists() else idecfg.SELF_IPS
 used=set()
 for l in open(idecfg.AGH+'/data/querylog.json',errors='replace'):
  try:x=json.loads(l)
  except ValueError:continue
  if x.get('IP') in BENCH:continue
  if not x.get('Result',{}).get('IsFiltered') and VALID.match(x.get('QH','').lower()):used.add(apex(x['QH'].lower()))
 for l in open('config/p2/valid.tsv'):
  p=l.rstrip('\n').split('\t')
  if len(p)>1 and VALID.match(p[1]):used.add(apex(p[1]))
 for l in open('config/p3-exclude.txt'):
  l=l.strip().lower()
  if l and not l.startswith('#'):used.add(l)
 mark('convert-indexes');cstats={};excl=collections.Counter();outx=open(dest/'CONVERT_EXCLUDED.csv','w',newline='');cw=csv.writer(outx);cw.writerow(['source','host','reason'])
 for i in conv:
  keep=set();seen=0
  for l in (src/'raw'/(i+'.txt')).open(errors='replace'):
   h=conv_host(l)
   if not h:continue
   seen+=1
   if not VALID.match(h):reason='invalid'
   elif h in plain or parent_blocked(h):reason=None
   elif h in suffix or any('.'.join(h.split('.')[k:]) in excs for k in range(len(h.split('.'))-1)):reason='exception-on-host-parent-or-child'
   elif h.endswith(SHARED):reason='shared-infrastructure'
   elif apex(h) in used or h in used:reason='family-used-or-operator-excluded-service'
   elif apex(h) in top and (h==apex(h) or h=='www.'+apex(h)):reason='top-ranked-site-itself'
   else:reason='ok'
   if reason=='ok':keep.add(h)
   elif reason:excl[reason]+=1;cw.writerow([i,h,reason])
  (src/(i+'.txt')).write_text(''.join('||%s^\n'%h for h in sorted(keep)));cstats[i]=dict(plain_seen=seen,kept=len(keep))
 outx.close();print('converted',cstats,dict(excl),flush=True)
 del plain,suffix,exc,excs,top,used,parent_blocked,BENCH   # convert-time indexes (~60 MiB) are not needed by the stages below
mark('after-convert');masks={};stats={};flags=collections.Counter();conflicts={};count=0
for j,i in enumerate(ids):
 f=sources[i];path=src/(i+'.txt');local=Path(idecfg.AGH+'/data/filters/%s.txt'%f['id']);ref=old/'sources'/path.name
 if sys.argv[2]=='local':shutil.copyfile(local,path)
 size=path.stat().st_size;base=ref if ref.exists() else (local if local.exists() else None)
 if i in conv:
  rs=(src/'raw'/(i+'.txt')).stat().st_size
  if not (20000 if i not in ('ubof','ubop','ubob') else 5000)<rs<33554432:raise ValueError('raw size guard '+i)
 elif i!='cb' and (not 256<size<33554432 or (base and not .65*prior_size(base)<size<1.55*prior_size(base))):raise ValueError('size guard '+i)
 raw=unique=0;bit=1<<j
 for s in rules(path,i):
  raw+=1;before=masks.get(s,0);unique+=not before&bit;masks[s]=before|bit
  if before:continue
  if s.startswith('@@'):flags['exception']+=1
  if '*' in s:flags['wildcard']+=1
  if s.lstrip('@').startswith('/'):flags['regex']+=1
  if '$' in s or s.startswith('@@'):conflicts[s]=i
 if ref.exists():
  existing=set(rules(ref,i));fresh=set(rules(path,i));diff=fresh-existing
  highrisk=[x for x in diff if x.startswith(('@@','/')) or '$' in x or x in ('*','||*^') or (x.startswith('||') and '.' not in x)]
  if highrisk:
   for x in highrisk:q.writerow([i,0,digest(x),'new exception/regex/modifier/broad'])
   qf.flush();raise ValueError('manual review '+i)
  if len(fresh^existing)>max(100,len(existing)*.30):raise ValueError('source turnover '+i)
  del existing,fresh,diff
 if not raw:raise ValueError('empty '+i)
 stats[i]=(raw,unique);count+=raw
mark('masks-built');qf.close();invalid=sum(1 for _ in open(dest/'QUARANTINE_RULES.csv'))-1
if invalid:raise ValueError('unsupported rules: %d'%invalid)
for s,i in conflicts.items():
 base=s.lstrip('@').split('$')[0];flags['exception_vs_block']+=s.startswith('@@') and base in masks;flags['modifier_vs_base']+='$' in s and base in masks
freq=collections.Counter(masks.values());uf,u=table('UNIQUE_COVERAGE','ID name raw distinct intra_duplicates exclusive incremental')
for j,i in enumerate(ids):
 a,b=stats[i];u.writerow([i,sources[i]['name'],a,b,a-b,freq[1<<j],sum(v for k,v in freq.items() if k&-k==1<<j)])
uf.close();mf,m=table('OVERLAP_MATRIX','ID1 ID2 exact union Jaccard shared_domain')
counts=dict(before=count,unique=len(masks),exact=count-len(masks),cross=sum(v for k,v in freq.items() if k&(k-1)),invalid=invalid,**flags)
# Compare simple domains only; never delete by parent match or syntax conversion.
dom={};hosts=0;simple=0
while masks:
 s,mask=masks.popitem()
 if s.startswith('||') and s.endswith('^') and '*' not in s:domain=s[2:-1];simple+=1
 elif s.startswith(('0.0.0.0 ','127.0.0.1 ',':: ')):domain=s.split()[1];hosts+=1
 else:continue
 domain=domain.lower();dom[domain]=dom.get(domain,0)|mask
counts.update(hosts=hosts,simple_adblock=simple,domain_unique=len(dom),parent_overlap=sum(any(d[k+1:] in dom for k,c in enumerate(d) if c=='.') for d in dom))
df=collections.Counter(dom.values())
for a,b in itertools.combinations(range(len(ids)),2):
 bits=1<<a|1<<b;inter=sum(v for k,v in freq.items() if k&bits==bits);union=stats[ids[a]][1]+stats[ids[b]][1]-inter;m.writerow([ids[a],ids[b],inter,union,round(inter/union,6),sum(v for k,v in df.items() if k&bits==bits)])
mf.close();del dom;mark('after-dom')
del masks,freq,conflicts;mark('masks-freed')   # the per-rule index (~110 MiB) is no longer needed: build/reduce the profile files with it released
for profile,inc in profiles.items():
 folder=dest/profile;folder.mkdir();seen=set();files={g:open(folder/('master-'+g+'.txt'),'w') for g in ['ads','security','vietnam']}
 for i in inc:
  for s in rules(src/(i+'.txt'),i):
   if s not in seen:
    files[group(i)].write(s+'\n');seen.add(s)
 for f in files.values():f.close()
 print(profile,len(seen),flush=True);seen.clear()
mark('profiles-done')
if os.environ.get('SEMANTIC','1')=='1':
 sys.path.insert(0,'scripts');import semdedup
 sd=dest/'semantic';(sd/'pre').mkdir(parents=True);gs=('ads','security','vietnam')
 for g in gs:shutil.copyfile(dest/'C'/('master-%s.txt'%g),sd/'pre'/('master-%s.txt'%g))
 st=semdedup.run([str(sd/'pre'/('master-%s.txt'%g)) for g in gs],str(sd/'post'))
 for g in gs:shutil.copyfile(sd/'post'/('master-%s.txt'%g),dest/'C'/('master-%s.txt'%g))
 for f in ('SEMANTIC_REMOVED.csv','SEMANTIC_REMOVED.txt','SEMANTIC_STATS.json'):shutil.copyfile(sd/'post'/f,sd/f)
 with open(sd/'master.pre.txt','w') as o:
  for g in gs:o.write((sd/'pre'/('master-%s.txt'%g)).read_text())
 print('semantic',st,flush=True)
mark('after-semantic');SEMRM=set((dest/'semantic/SEMANTIC_REMOVED.txt').read_text().splitlines()) if (dest/'semantic/SEMANTIC_REMOVED.txt').exists() else set()
for p in dest.glob('*/*.txt'):
 if p.parent==src or p.parent.name=='semantic':continue
 prev=old/p.relative_to(dest)
 if prev.exists():
  n_prev,_n,_dup,added,removed=pubdiff.diff(prev,p,dest)   # sorted-stream difference: no two 470k-line sets in RAM (same added/removed/len(prev-set) as the set code)
  counts[str(p.relative_to(dest))]=[len(added),len(removed)]
  if len((removed-SEMRM)|added)>max(100,n_prev*.25):raise ValueError('churn guard '+p.name)   # lines removed by the proven semantic reducer do not count as churn
  del added,removed
mark('end');(dest/'stats.json').write_text(json.dumps(counts,indent=2));print(counts)
shutil.copyfile('config/sources.json',dest/'sources.json')
