#!/usr/bin/python3
"""Monthly source quality evaluation for every managed source (config/sources.json + custom block 'cb').
Per source: valid rules, intra-source duplicates, exclusive/effective-exclusive coverage (what would be LOST if the source were removed,
judged with parent-domain coverage), NXDOMAIN/live sample (dead domains are NOT treated as useless: weight is small and zero for
threat/malware groups), false-positive hits (valid corpus), real household traffic uniquely blocked by the source, update frequency
(config/source-history.jsonl), HTTP availability, upstream repository maintenance (archived/stale/renamed/owner change), and anomalies
(size jump, new rules under top-1000 sites = possible poisoning/takeover).
Outputs: reports/source-quality-YYYYMMDD.{csv,json}, config/quality/snapshot-YYYYMMDD.json, config/source-actions.json.
`--apply` may retire a source ONLY if effective-exclusive coverage is 0 (no filtering scope lost) and score < 50; the change is backed up and the
normal updater re-verifies everything."""
import argparse,collections,concurrent.futures as cf,csv,datetime as dt,json,os,re,subprocess,time,urllib.request,urllib.error,hashlib
from pathlib import Path
import idecfg
os.chdir(idecfg.HOME);os.umask(0o077)
NOW=dt.datetime.now(dt.timezone.utc);TAG=NOW.strftime('%Y%m%d')
src=json.load(open('config/sources.json'));pol=json.load(open('config/policy.json'))
Path('config/quality').mkdir(exist_ok=True)
H=re.compile(r'^\|\|([a-z0-9][a-z0-9._-]*[a-z0-9])\^$');HL=re.compile(r'^(?:0\.0\.0\.0|127\.0\.0\.1)\s+(\S+)$')
def apex(d):
    p=d.split('.');return '.'.join(p[-3:]) if len(p)>2 and p[-2] in('co','com','net','org','gov','edu','ac') and len(p[-1])==2 else '.'.join(p[-2:])
def anc(d):
    p=d.split('.');return ['.'.join(p[i:]) for i in range(1,len(p)-1)]
files={}
sdir=Path('filters/serving/sources')
for i,x in src.items():
    p=sdir/(i+'.txt')
    if p.exists():files[i]=p
if (sdir/'cb.txt').exists():files['cb']=sdir/'cb.txt';src['cb']={'name':'Operator-verified custom block','url':'local'}
ids=list(files);bit={i:1<<k for k,i in enumerate(ids)}
mask={};per={i:{'lines':0,'valid':0,'dups':0,'doms':set()} for i in ids}
for i in ids:
    seen=set()
    for l in files[i].read_text(errors='replace').splitlines():
        l=l.strip().lower()
        if not l or l[0] in '!#[':continue
        per[i]['lines']+=1
        m=H.match(l)
        d=m[1] if m else (HL.match(l)[1] if HL.match(l) else None)
        if not d:continue
        per[i]['valid']+=1
        if d in seen:per[i]['dups']+=1;continue
        seen.add(d);per[i]['doms'].add(d);mask[d]=mask.get(d,0)|bit[i]
def covered_by_others(d,i):
    b=~bit[i]
    if mask.get(d,0)&b:return True
    return any(mask.get(a,0)&b for a in anc(d))
top1k=set();toprank={}
for l in open('config/top20k.txt'):
    q=l.strip().split(',')
    if len(q)==2:
        toprank[q[1].lower()]=int(q[0])
        if int(q[0])<=500:top1k.add(q[1].lower())              # very top sites: a NEW rule exactly on one of these is a poisoning/takeover signal
valid=set(l.strip().lower() for l in open('config/valid.txt') if l.strip())
for l in open('config/p2/valid.tsv'):
    q=l.rstrip('\n').split('\t')
    if len(q)>1:valid.add(q[1].lower())
VA=set(valid)                                                      # a rule d is a false positive iff some valid name equals d or lives under d
for v in valid:VA.update(anc(v))
EXC=idecfg.SELF_IPS
# real household traffic blocked, attributed to sources that cover the name
hh=collections.Counter()
try:
    for l in open(idecfg.AGH+'/data/querylog.json',errors='replace'):
        try:x=json.loads(l)
        except ValueError:continue
        if x.get('IP') in EXC or not x.get('Result',{}).get('IsFiltered'):continue
        hh[x['QH'].lower().rstrip('.')]+=1
except OSError:pass
hh_total=sum(hh.values());hh_unique=collections.Counter();hh_any=collections.Counter()
for d,n in hh.items():
    m=mask.get(d,0)
    for a in anc(d):m|=mask.get(a,0)
    if not m:continue
    owners=[i for i in ids if m&bit[i]]
    for i in owners:hh_any[i]+=n
    if len(owners)==1:hh_unique[owners[0]]+=n
def dig(h):
    o=subprocess.run(['dig','+time=3','+tries=1','@8.8.8.8',h,'A','+noall','+comment'],capture_output=True,text=True).stdout
    return 'nx' if 'NXDOMAIN' in o else 'live' if 'status: NOERROR' in o else 'err'
fetch_state=json.loads(Path('config/fetch-state.json').read_text()) if Path('config/fetch-state.json').exists() else {}
hist=collections.defaultdict(list)
if Path('config/source-history.jsonl').exists():
    for l in open('config/source-history.jsonl'):
        try:x=json.loads(l);hist[x['id']].append(x)
        except Exception:pass
prev=sorted(Path('config/quality').glob('snapshot-*.json'))
prevs=json.loads(prev[-1].read_text()) if prev else {}
# availability from weekly source-watch csvs
avail=collections.defaultdict(list)
for f in sorted(Path('reports').glob('source-watch-*.csv'))[-4:]:
    for r in csv.DictReader(open(f)):avail[r['id']].append(r['http'] in ('200','301','302'))
# repository maintenance (GitHub only; unauthenticated, ~10 calls)
REPO={'646':'hagezi/dns-blocklists','658':'hagezi/dns-blocklists','670':'hagezi/dns-blocklists','671':'hagezi/dns-blocklists','659':'TG-Twilight/AWAvenue-Ads-Rule',
 '647':'AdguardTeam/HostlistsRegistry','651':'AdguardTeam/HostlistsRegistry','656':'AdguardTeam/HostlistsRegistry','664':'AdguardTeam/HostlistsRegistry','673':'AdguardTeam/HostlistsRegistry','674':'AdguardTeam/HostlistsRegistry','675':'AdguardTeam/HostlistsRegistry',
 'ep':'easylist/easylist','el':'easylist/easylist','ag3':'AdguardTeam/AdguardFilters','ag2':'AdguardTeam/AdguardFilters','ag11':'AdguardTeam/AdguardFilters','ubof':'uBlockOrigin/uAssets','ubop':'uBlockOrigin/uAssets','ubob':'uBlockOrigin/uAssets','ubou':'uBlockOrigin/uAssets','ubq':'uBlockOrigin/uAssets'}
repo_cache={}
def repo_info(full):
    if full in repo_cache:return repo_cache[full]
    try:
        r=urllib.request.Request('https://api.github.com/repos/'+full,headers={'User-Agent':'adguard-optimization-quality/1.0','Accept':'application/vnd.github+json'})
        with urllib.request.urlopen(r,timeout=20) as f:
            d=json.load(f);repo_cache[full]={'full_name':d['full_name'],'owner':d['owner']['login'],'archived':d['archived'],'pushed':d['pushed_at'],'license':(d.get('license') or {}).get('spdx_id'),'stars':d['stargazers_count'],'moved':d['full_name'].lower()!=full.lower()}
    except Exception as e:repo_cache[full]={'error':str(e)[:40]}
    time.sleep(1);return repo_cache[full]
rows=[];actions={};snap={}
for i in ids:
    P=per[i];doms=P['doms'];n=len(doms)
    excl=[d for d in doms if not (mask[d]&~bit[i])];eff=[d for d in doms if not covered_by_others(d,i)]
    ssamp=sorted(eff or excl or doms)[::max(1,len(eff or excl or doms)//150)][:150]
    with cf.ThreadPoolExecutor(6) as ex:res=list(ex.map(dig,ssamp)) if ssamp else []
    nx=res.count('nx')/max(1,len(res));live=res.count('live')/max(1,len(res))
    group=pol.get(i,{}).get('group','custom' if i=='cb' else '?');threat=group in ('threat',)
    fp=[d for d in doms if d in VA]
    import gzip
    dp=Path('config/quality/domains-%s.txt.gz'%i);prevdoms=set(gzip.open(dp,'rt').read().split()) if dp.exists() else None
    if prevdoms is not None:
        top_hit=[d for d in doms-prevdoms if d in top1k]                   # rules added since the last snapshot that sit exactly on a top-500 site
        added_n=len(doms-prevdoms);removed_n=len(prevdoms-doms)
    else:top_hit=[];added_n=removed_n=None
    if dp.exists():dp.replace(dp.with_suffix('.gz.prev'))
    with gzip.open(dp,'wt') as g:g.write('\n'.join(sorted(doms)))
    size=files[i].stat().st_size;ps=prevs.get(i,{})
    jump=abs(size-ps['size'])/ps['size'] if ps.get('size') else 0
    changes=[h for h in hist.get(i,[]) if time.time()-h['ts']<90*86400]
    repo=REPO.get(i);ri=repo_info(repo) if repo and i!='cb' else {}
    flags=[]
    if jump>0.30:flags.append('size-jump:%.0f%%'%(100*jump))
    if top_hit:flags.append('rules-on-top1000-sites:%s'%','.join(top_hit[:3]))      # name kept for action matching; means top-500 sites
    if ri.get('archived'):flags.append('repo-archived')
    if ri.get('moved'):flags.append('repo-renamed-or-moved:%s'%ri.get('full_name'))
    if ps.get('owner') and ri.get('owner') and ps['owner']!=ri['owner']:flags.append('OWNER-CHANGED:%s->%s'%(ps['owner'],ri['owner']))
    if ri.get('pushed'):
        age=(NOW-dt.datetime.fromisoformat(ri['pushed'].replace('Z','+00:00'))).days
        if age>180:flags.append('repo-stale:%dd'%age)
    av=avail.get(i,[]);
    if av and not all(av):flags.append('availability-failures:%d/%d'%(av.count(False),len(av)))
    if fp:flags.append('false-positive-hits:%d'%len(fp))
    score=0.0
    score+=30*min(1,(len(eff)/max(1,n))*3)                        # marginal value (30)
    score+=10*(P['valid']/max(1,P['lines']))                      # syntax (10)
    score+=10*(1-min(1,P['dups']/max(1,P['valid'])*5))            # internal hygiene (10)
    score+=15 if not fp else max(0,15-5*len(fp))                  # false positives (15)
    score+=10*(1-(0 if threat else max(0,nx-.3)/.7))              # dead ratio, ignored for threat feeds (10)
    score+=10 if (changes or i in ('cb',)) else 5                 # update frequency (10)
    score+=10 if not [f for f in flags if f.startswith(('repo-archived','repo-stale','availability'))] else 3   # maintenance/reliability (10)
    score+=5*min(1,hh_unique.get(i,0)/max(1,hh_total)*200)        # real traffic uniquely blocked (5)
    score-=20*bool([f for f in flags if f.startswith('OWNER')])+10*bool([f for f in flags if f.startswith(('size-jump','rules-on-top'))])
    score=max(0,min(100,round(score)))
    act='keep'
    if fetch_state.get(i,{}).get('fail_count'):
        flags.append('stale-serving-last-good')
        act='REVIEW-integrity'
    elif flags and any(f.startswith(('OWNER','rules-on-top')) for f in flags):act='REVIEW-integrity'
    elif not eff and score<50:act='retire-proven-no-coverage-loss'
    elif not eff:act='redundant-watch'
    elif score<50:act='watch'
    row=dict(id=i,name=src[i]['name'],group=group,rules=n,raw_lines=P['lines'],valid=P['valid'],intra_dups=P['dups'],exclusive=len(excl),effective_exclusive=len(eff),
      effective_pct=round(100*len(eff)/max(1,n),1),nxdomain_sample=round(nx,2),live_sample=round(live,2),fp_hits=len(fp),household_blocked=hh_any.get(i,0),household_unique=hh_unique.get(i,0),
      changes_90d=len(changes),bytes=size,repo=repo or '',score=score,action=act,flags=';'.join(flags))
    rows.append(row);actions[i]={'action':act,'score':score,'flags':flags}
    snap[i]={'size':size,'rules':n,'sha':hashlib.sha256(files[i].read_bytes()).hexdigest(),'owner':ri.get('owner'),'pushed':ri.get('pushed')}
    print('%-5s score %3d %-30s rules %7d eff-excl %7d (%5.1f%%) nx %.2f live %.2f fp %d hh %d/%d %s'%(i,score,act,n,len(eff),row['effective_pct'],nx,live,len(fp),row['household_unique'],row['household_blocked'],';'.join(flags)),flush=True)
with open('reports/source-quality-%s.csv'%TAG,'w',newline='') as f:
    w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
Path('reports/source-quality-%s.json'%TAG).write_text(json.dumps(rows,indent=1))
Path('config/quality/snapshot-%s.json'%TAG).write_text(json.dumps(snap,indent=1))
Path('config/source-actions.json').write_text(json.dumps({'ts':NOW.isoformat(),'actions':actions},indent=1))
for old in sorted(Path('config/quality').glob('snapshot-*.json'))[:-12]:old.unlink()
ap=argparse.ArgumentParser();ap.add_argument('--apply',action='store_true');a=ap.parse_args()
if a.apply:
    ret=[i for i,x in actions.items() if x['action']=='retire-proven-no-coverage-loss' and i in src and i!='cb']
    if ret:
        Path('config/backup-quality').mkdir(exist_ok=True);ts=int(time.time())
        for f in ('sources.json','policy.json','p2/source-manifest.sha'):Path('config/backup-quality/%s-%s'%(f.replace('/','_'),ts)).write_text(Path('config/'+f).read_text())
        s2=json.load(open('config/sources.json'));p2=json.load(open('config/policy.json'))
        for i in ret:s2.pop(i,None);p2.pop(i,None);print('RETIRED',i)
        Path('config/sources.json').write_text(json.dumps(s2,indent=1));Path('config/policy.json').write_text(json.dumps(p2,indent=1))
        Path('config/p2/source-manifest.sha').write_text('%s  config/sources.json\n'%hashlib.sha256(Path('config/sources.json').read_bytes()).hexdigest())
    else:print('nothing to retire')
