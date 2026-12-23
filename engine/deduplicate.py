#!/usr/bin/python3
import csv,collections,json,os,re,sys,shutil,itertools
from pathlib import Path
import idecfg,pubdiff,source_guard
def mark(label):   # IDE_MEMTRACE=1: print current/peak RSS (MiB) at stage boundaries, for low-memory tuning on a constrained host
 if os.environ.get('IDE_MEMTRACE'):
  v={l.split(':')[0]:int(l.split()[1])//1024 for l in open('/proc/self/status') if l.startswith(('VmRSS','VmHWM'))};print('MEM',label,v,file=sys.stderr,flush=True)
os.umask(0o077);os.chdir(idecfg.HOME)
sources=idecfg.enabled_sources(json.load(open(os.environ.get('SRC_CFG','config/sources.json'))));aux=[i for i,x in sources.items() if x.get('convert')=='exceptions'];conv=[i for i,x in sources.items() if x.get('convert')=='plain'];ids=[i for i in sources if i not in aux];old=Path('filters/current');dest=Path(sys.argv[1]);src=dest/'sources';src.mkdir(parents=True);(src/'raw').mkdir()
profiles={'A':[i for i in ['673','674','675'] if i in ids],'B':[i for i in ['646','670','647','673','674','675'] if i in ids],'C':ids}   # A/B are diagnostic subsets; sources absent from a profile are skipped
security={'651','670','674','675'}
def group(i):return 'vietnam' if i=='647' else 'security' if i in security else 'ads'
def table(name,header):
 f=open(dest/(name+'.csv'),'w',newline='');w=csv.writer(f);w.writerow(header.split());return f,w
qf,q=table('QUARANTINE_RULES','source line SHA256 reason')
EXC=re.compile(r'^@@\|\|([a-z0-9][a-z0-9._-]*)[\^/$:*]')
SEMVER=2
download=sys.argv[2]=='download'
if download:
 policy=json.load(open(os.environ.get('POL_CFG','config/policy.json')))
 sf=Path('config/fetch-state.json');state=json.loads(sf.read_text()) if sf.exists() else {}
 selection=source_guard.Selection(dest,state,EXC,idecfg.AGH)
 together=selection.coordinate(sources,policy)
 for i in ids+aux:
  selection.select(i,sources[i],0 if i in together else policy[i]['hours'])
 selection.isolate_bulk(sources)
 new_state=selection.selected
 cbp=Path('config/custom-block.txt')
 new_state['cb']={'sha':source_guard.checksum(cbp) if cbp.exists() else ''}
 new_state['sem']={'ver':SEMVER}
 def checkpoint():
  changed=sorted(selection.changed)
  if state.get('cb',{}).get('sha','')!=new_state['cb']['sha']:changed.append('cb')
  if state.get('sem')!=new_state['sem']:changed.append('sem')
  (dest/'fetch-state.json').write_text(json.dumps(new_state,indent=1))
  print('sources changed',changed,'stale',[i for i,s in new_state.items() if s.get('fail_count')],flush=True)
  if not changed and selection.live.exists():
   qf.close()
   sys.exit(3)
 checkpoint()
else:
 for i in ids:
  local=Path(idecfg.AGH)/'data/filters'/('%s.txt'%sources[i]['id'])
  shutil.copyfile(local,src/(i+'.txt'))
cbp=Path('config/custom-block.txt')
if cbp.exists():
 (src/'cb.txt').write_text(''.join(l if l.endswith('\n') else l+'\n' for l in cbp.read_text().splitlines() if l.strip() and not l.startswith(('!','#'))))
 if (src/'cb.txt').stat().st_size:   # a template with comments only contributes no source (and no empty file the gates would trip on)
  sources['cb']={'id':1900000099,'name':'Operator-verified custom block','url':'local','enabled':True};ids.append('cb')
 else:(src/'cb.txt').unlink()
HOST=re.compile(r'^\|\|([a-z0-9][a-z0-9._-]{0,250}[a-z0-9])\^$')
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
def convert():
 top=set(l.split(',')[1] for l in open('config/top20k.txt').read().split() if ',' in l)
 exc=set()
 for i in conv+aux:
  if download:exc.update(new_state[i].get('retained_exceptions',()))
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
if conv:
 convert()
 # Each retry has replaced at least one changed raw input. Rebuild every
 # derived list and exclusion report from the final inputs, not cached indexes.
 while download and selection.check_converted(conv):
  checkpoint()
  convert()
for i in ids:
 if not download or i=='cb':
  path=src/(i+'.txt');ref=old/'sources'/path.name
  base=ref if ref.exists() else None
  source_guard.validate(path,base,converted=i=='cb' or i in conv,base=base)
mark('after-convert');masks={};stats={};flags=collections.Counter();conflicts={};count=0
for j,i in enumerate(ids):
 path=src/(i+'.txt')
 raw=unique=0;bit=1<<j
 for s in source_guard.rules(path):
  raw+=1;before=masks.get(s,0);unique+=not before&bit;masks[s]=before|bit
  if before:continue
  if s.startswith('@@'):flags['exception']+=1
  if '*' in s:flags['wildcard']+=1
  if s.lstrip('@').startswith('/'):flags['regex']+=1
  if '$' in s or s.startswith('@@'):conflicts[s]=i
 if not raw:raise ValueError('empty '+i)
 stats[i]=(raw,unique);count+=raw
mark('masks-built')
if download:
 for i,record in new_state.items():
  if record.get('event')=='CONTENT_REJECTED':
   q.writerow([i,0,record.get('rejected_sha'),record['last_error']])
qf.close()
for s,i in conflicts.items():
 base=s.lstrip('@').split('$')[0];flags['exception_vs_block']+=s.startswith('@@') and base in masks;flags['modifier_vs_base']+='$' in s and base in masks
freq=collections.Counter(masks.values());uf,u=table('UNIQUE_COVERAGE','ID name raw distinct intra_duplicates exclusive incremental')
for j,i in enumerate(ids):
 a,b=stats[i];u.writerow([i,sources[i]['name'],a,b,a-b,freq[1<<j],sum(v for k,v in freq.items() if k&-k==1<<j)])
uf.close();mf,m=table('OVERLAP_MATRIX','ID1 ID2 exact union Jaccard shared_domain')
# Invalid selected rules raise before indexing; quarantined sources are not counted.
counts=dict(before=count,unique=len(masks),exact=count-len(masks),cross=sum(v for k,v in freq.items() if k&(k-1)),invalid=0,**flags)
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
  for s in source_guard.rules(src/(i+'.txt')):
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
