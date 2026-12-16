#!/usr/bin/python3
"""Global filter-source discovery (weekly). Read-only with respect to production: writes only config/sources-registry.json,
staging/discovery/* and reports/discovery-YYYYMMDD.md. Downloaded files are parsed as DATA (line classification); nothing is executed,
no repository is cloned, only raw text files fetched over https with size caps.
Channels: GitHub search, GitLab search, Codeberg search, curated registries (AdGuard HostlistsRegistry, Pi-hole Firebog, uBlock assets).
Pipeline per candidate: metadata trust score -> raw list file selection -> staged download -> syntax/size/HTML checks ->
overlap with Master -> false-positive corpus -> liveness sample -> verdict.
Status ladder: discovered -> rejected | watch | qualified -> promotable (qualified in >=2 consecutive weekly runs).
`--promote` adds at most MAX_PROMOTE promotable sources to config/sources.json (+manifest, policy) for the normal updater, which still
applies every gate and automatic rollback."""
import argparse,collections,concurrent.futures as cf,datetime as dt,hashlib,json,math,os,re,subprocess,sys,time,urllib.error,urllib.parse,urllib.request
from pathlib import Path
import idecfg
os.chdir(idecfg.HOME);os.umask(0o077)
REG=Path('config/sources-registry.json');STAGE=Path('staging/discovery');STAGE.mkdir(parents=True,exist_ok=True)
UA={'User-Agent':idecfg.UA}
NOW=dt.datetime.now(dt.timezone.utc)
MAX_REPOS=int(os.environ.get('DISC_MAX_REPOS','30'));MAX_EVAL=int(os.environ.get('DISC_MAX_EVAL','40'));MAX_PROMOTE=1
MAXBYTES=40*1024*1024;MINBYTES=2048
GH_Q=['topic:adblock','topic:blocklist','topic:dns-blocklist','topic:hosts-file','topic:ad-blocking','topic:filter-list','topic:pihole','topic:adguard-home',
 'smart tv ads blocklist','android ads tracking domains blocklist','ios tracking blocklist dns','vietnam adblock filter','popup ads blocklist dns','cname tracking blocklist','anti-adblock filter list','telemetry blocklist windows dns']
GL_Q=['blocklist','adblock','hosts ads','dns filter']
CB_Q=['blocklist','adblock','hosts','dns filter']
OPEN_LIC={'mit','apache-2.0','gpl-3.0','gpl-2.0','lgpl-3.0','agpl-3.0','bsd-3-clause','bsd-2-clause','cc0-1.0','unlicense','cc-by-sa-4.0','cc-by-4.0','mpl-2.0','isc','wtfpl','gpl-3.0-only','gpl-3.0-or-later','cc-by-sa-3.0'}
def log(*a):print(*a,flush=True)
def get(url,headers=None,timeout=25,maxb=4*1024*1024,raw=False):
    req=urllib.request.Request(url,headers={**UA,**(headers or {})})
    with urllib.request.urlopen(req,timeout=timeout) as r:
        data=r.read(maxb+1)
        if len(data)>maxb:raise ValueError('too large')
        return (data,dict(r.headers)) if raw else json.loads(data.decode('utf-8','replace'))
def safe_get(url,**kw):
    try:return get(url,**kw)
    except urllib.error.HTTPError as e:
        if e.code in (403,429):raise RuntimeError('rate-limited %s'%url)
        return None
    except Exception:return None
def load_reg():return json.loads(REG.read_text()) if REG.exists() else {'sources':{},'runs':[]}
def apex(d):
    p=d.split('.');return '.'.join(p[-3:]) if len(p)>2 and p[-2] in('co','com','net','org','gov','edu','ac') and len(p[-1])==2 else '.'.join(p[-2:])
# ---------- reference data ----------
H=re.compile(r'^\|\|([a-z0-9][a-z0-9._-]*[a-z0-9])\^$');HOSTL=re.compile(r'^(?:0\.0\.0\.0|127\.0\.0\.1|::1?)\s+([a-z0-9][a-z0-9._-]*[a-z0-9])$');DOM=re.compile(r'^([a-z0-9][a-z0-9._-]*\.[a-z][a-z0-9-]{1,62})$')
rules=set();hostset=set()
for l in open(idecfg.AGH+'/userfilters/validated.txt',encoding='utf-8'):
    l=l.strip().lower();m=H.match(l)
    if m:rules.add(m[1])
    elif l.startswith('0.0.0.0 '):hostset.add(l.split()[1])
def blocked(d):
    if d in hostset or d in rules:return True
    p=d.split('.');return any('.'.join(p[i:]) in rules for i in range(1,len(p)-1))
top=set();toprank={}
for l in open('config/top20k.txt'):
    q=l.strip().split(',')
    if len(q)==2:top.add(q[1].lower());toprank[q[1].lower()]=int(q[0])
valid=set(l.strip().lower() for l in open('config/valid.txt') if l.strip())
for l in open('config/p2/valid.tsv'):
    q=l.rstrip('\n').split('\t')
    if len(q)>1:valid.add(q[1].lower())
managed={x['url'] for x in json.load(open('config/sources.json')).values()}
# ---------- channels ----------
def ch_github(reg_hits):
    since=(NOW-dt.timedelta(days=365)).strftime('%Y-%m-%d');seen=0
    for q in GH_Q:
        url='https://api.github.com/search/repositories?'+urllib.parse.urlencode({'q':q+' pushed:>='+since+' stars:>=20','sort':'stars','order':'desc','per_page':15})
        try:d=safe_get(url,headers={'Accept':'application/vnd.github+json'})
        except RuntimeError as e:log('github rate limit',e);break
        time.sleep(7)           # unauthenticated search: 10 req/min
        for r in (d or {}).get('items',[]):
            lic=(r.get('license') or {}).get('spdx_id') or ''
            reg_hits.append(dict(host='github',full=r['full_name'],url=r['html_url'],stars=r['stargazers_count'],forks=r['forks_count'],pushed=r['pushed_at'],created=r['created_at'],
              archived=r['archived'],license=lic.lower() if lic not in ('NOASSERTION','') else lic,branch=r['default_branch'],owner_type=r['owner']['type'],issues=r['open_issues_count'],desc=(r.get('description') or '')[:160],query=q));seen+=1
    log('github candidates',seen)
def ch_gitlab(reg_hits):
    for q in GL_Q:
        d=safe_get('https://gitlab.com/api/v4/projects?'+urllib.parse.urlencode({'search':q,'order_by':'last_activity_at','sort':'desc','per_page':15,'simple':'false','visibility':'public'}))
        time.sleep(2)
        for r in d or []:
            reg_hits.append(dict(host='gitlab',full=r['path_with_namespace'],id=r['id'],url=r['web_url'],stars=r.get('star_count',0),forks=r.get('forks_count',0),pushed=r.get('last_activity_at'),created=r.get('created_at'),
              archived=r.get('archived',False),license='',branch=r.get('default_branch') or 'master',owner_type='?',issues=r.get('open_issues_count',0),desc=(r.get('description') or '')[:160],query=q))
def ch_codeberg(reg_hits):
    for q in CB_Q:
        d=safe_get('https://codeberg.org/api/v1/repos/search?'+urllib.parse.urlencode({'q':q,'sort':'updated','order':'desc','limit':15}))
        time.sleep(2)
        for r in (d or {}).get('data',[]):
            reg_hits.append(dict(host='codeberg',full=r['full_name'],url=r['html_url'],stars=r.get('stars_count',0),forks=r.get('forks_count',0),pushed=r.get('updated_at'),created=r.get('created_at'),
              archived=r.get('archived',False),license='',branch=r.get('default_branch') or 'main',owner_type=r['owner'].get('type','?'),issues=r.get('open_issues_count',0),desc=(r.get('description') or '')[:160],query=q))
def ch_registries():
    out=[]
    d=safe_get('https://adguardteam.github.io/HostlistsRegistry/assets/filters.json')
    for f in (d or {}).get('filters',[]):
        out.append(dict(name=f.get('name'),url=f.get('downloadUrl'),origin='adguard-hostlists-registry',tags=f.get('tags',[]),home=f.get('homepage')))
    r=safe_get('https://v.firebog.net/hosts/lists.php?type=tick',raw=True)
    if r:
        for u in r[0].decode('utf-8','replace').split():
            if u.startswith('https://'):out.append(dict(name=u.rsplit('/',1)[-1],url=u,origin='pihole-firebog-tick',tags=[],home='https://firebog.net'))
    a=safe_get('https://raw.githubusercontent.com/gorhill/uBlock/master/assets/assets.json',maxb=2*1024*1024)
    for k,v in (a or {}).items():
        if isinstance(v,dict) and v.get('content')=='filters' and v.get('contentURL'):
            u=v['contentURL'];u=u[0] if isinstance(u,list) else u
            if u.startswith('https://'):out.append(dict(name=v.get('title',k),url=u,origin='ublock-assets',tags=[v.get('group','')],home=v.get('supportURL','')))
    log('registry lists',len(out));return out
# ---------- repo trust ----------
def trust(r):
    s=0;why=[];hard=[]
    lic=r.get('license','').lower()
    if r.get('archived'):hard.append('archived')
    if lic in OPEN_LIC:s+=15;why.append('license:'+lic)
    elif lic in ('','noassertion','other'):why.append('license-unknown')
    else:why.append('license:'+lic)
    try:
        age=(NOW-dt.datetime.fromisoformat(r['created'].replace('Z','+00:00'))).days;push=(NOW-dt.datetime.fromisoformat(r['pushed'].replace('Z','+00:00'))).days
    except Exception:age=0;push=9999
    s+=10 if age>=365 else 5 if age>=180 else 0;why.append('age:%dd'%age)
    s+=22 if push<=30 else 14 if push<=90 else 5 if push<=365 else 0;why.append('last-push:%dd'%push)
    if push>365:hard.append('stale>365d')
    s+=min(25,int(math.log10(max(1,r.get('stars',0)))*8));s+=min(8,int(math.log10(max(1,r.get('forks',0)))*4))
    if r.get('owner_type')=='Organization':s+=3
    return min(100,s),why,hard
def pick_files(r):
    full=r['full'];b=r['branch'];files=[]
    if r['host']=='github':
        t=safe_get('https://api.github.com/repos/%s/git/trees/%s?recursive=1'%(full,b),maxb=8*1024*1024)
        for x in (t or {}).get('tree',[]):
            if x['type']=='blob':files.append((x['path'],x.get('size',0),'https://raw.githubusercontent.com/%s/%s/%s'%(full,b,urllib.parse.quote(x['path']))))
    elif r['host']=='codeberg':
        t=safe_get('https://codeberg.org/api/v1/repos/%s/git/trees/%s?recursive=true&per_page=1000'%(full,b),maxb=8*1024*1024)
        for x in (t or {}).get('tree',[]):
            if x['type']=='blob':files.append((x['path'],x.get('size',0),'https://codeberg.org/%s/raw/branch/%s/%s'%(full,b,urllib.parse.quote(x['path']))))
    else:
        t=safe_get('https://gitlab.com/api/v4/projects/%s/repository/tree?recursive=true&per_page=100'%r['id'],maxb=4*1024*1024)
        for x in t or []:
            if x['type']=='blob':files.append((x['path'],0,'https://gitlab.com/api/v4/projects/%s/repository/files/%s/raw?ref=%s'%(r['id'],urllib.parse.quote(x['path'],safe=''),b)))
    name=re.compile(r'(^|/)(hosts|[^/]*(block|ads?|adblock|filter|tracker|telemetry|domains?|hosts|list)[^/]*\.(txt|list|hosts|conf)|[^/]*\.hosts)$',re.I)
    skip=re.compile(r'(readme|license|changelog|contributing|\.github/|test|sample|example|whitelist|allowlist|allow\b)',re.I)
    sel=[f for f in files if name.search(f[0]) and not skip.search(f[0]) and (f[1]==0 or MINBYTES<=f[1]<=MAXBYTES)]
    sel.sort(key=lambda f:(-(f[1] or 0)))
    lic=next((f for f in files if re.match(r'(^|/)(licen[sc]e|copying)(\.[a-z]+)?$',f[0],re.I)),None)
    return sel[:6],bool(lic)
# ---------- content evaluation (data only) ----------
def evaluate(url,out_name):
    try:data,hd=get(url,raw=True,maxb=MAXBYTES,timeout=60)
    except Exception as e:return {'error':'download:%s'%str(e)[:60]}
    if b'\x00' in data[:4096] or data[:200].lstrip().lower().startswith((b'<!doctype',b'<html')):return {'error':'not-a-text-list'}
    text=data.decode('utf-8','replace');sha=hashlib.sha256(data).hexdigest()
    (STAGE/('%s.txt'%out_name)).write_bytes(data[:2*1024*1024])      # keep a 2 MiB head for human review
    valid_n=0;doms=set();other=0;cosm=0;modl=0
    for l in text.splitlines():
        l=l.strip().lower()
        if not l or l[0] in '!#[':continue
        m=H.match(l) or HOSTL.match(l) or (DOM.match(l) if ' ' not in l and '/' not in l else None)
        if m:valid_n+=1;doms.add(m[1])
        elif '##' in l or '#@#' in l or '#$#' in l or '#?#' in l:cosm+=1
        elif '$' in l or l.startswith('@@'):modl+=1           # network rules with modifiers/exceptions: not DNS-convertible, not garbage
        else:other+=1
    n=valid_n+other
    if not n:return {'error':'no-dns-usable-rules'}
    new=[d for d in doms if not blocked(d)]
    fp=[d for d in doms if d in valid]
    newtop=[d for d in new if apex(d) in top and toprank.get(apex(d),99999)<=2000]
    samp=sorted(new)[::max(1,len(new)//120)][:120]
    live=dead=0
    def q(h):
        o=subprocess.run(['dig','+time=3','+tries=1','@8.8.8.8',h,'A','+noall','+comment','+answer'],capture_output=True,text=True).stdout
        return 'NXDOMAIN' if 'NXDOMAIN' in o else ('live' if 'ANSWER: 0' not in o and 'status: NOERROR' in o else 'other')
    with cf.ThreadPoolExecutor(6) as ex:res=list(ex.map(q,samp))
    live=res.count('live');dead=res.count('NXDOMAIN')
    return {'sha256':sha,'bytes':len(data),'lines':n,'valid':valid_n,'valid_ratio':round(valid_n/n,3),'cosmetic_or_scriptlet_lines':cosm,'modifier_or_exception_lines':modl,'unsupported_lines':other,
      'domains':len(doms),'new_vs_master':len(new),'new_pct':round(100*len(new)/max(1,len(doms)),1),'valid_corpus_hits':fp[:10],'new_in_top2000_apex':len(newtop),
      'live_ratio_sample':round(live/max(1,len(samp)),2),'nxdomain_ratio_sample':round(dead/max(1,len(samp)),2),'sample_n':len(samp),'last_modified':hd.get('Last-Modified',''),'etag':hd.get('ETag','')}
CATX=re.compile(r'gambl|casino|\bbet(ting)?\b|porn|adult|nsfw|xxx|piracy|torrent|dating|\bsex',re.I)   # out of scope for an ad/tracker/telemetry/threat DNS filter
BYTES_PER_RULE=170                      # measured: AdGuard Home idle RSS ~ (121 MiB @577k rules) -> ~170 B/rule marginal incl. matcher overhead
MAX_NEW_PER_SOURCE=60000                # ~10 MiB; the VPS has ~480 MiB MemAvailable and 1 GiB total
def verdict(trust_score,hard,ev,text=''):
    reasons=list(hard)
    if CATX.search(text):return 'rejected',['category-out-of-scope']
    if 'error' in ev:return 'rejected',reasons+[ev['error']]
    if ev['valid_ratio']<0.9:reasons.append('syntax-valid<90%')
    if ev['valid_corpus_hits']:reasons.append('hits-valid-corpus:%s'%','.join(ev['valid_corpus_hits'][:3]))
    if ev['new_in_top2000_apex']>max(5,0.02*ev['new_vs_master']):reasons.append('new-rules-under-top2000-sites')
    if reasons:return 'rejected',reasons
    if trust_score<55:return 'watch',['trust<55']
    if ev['new_vs_master']>MAX_NEW_PER_SOURCE:return 'watch',['over-resource-budget:+%d rules (~%.0f MiB RAM) > %d'%(ev['new_vs_master'],ev['new_vs_master']*BYTES_PER_RULE/1048576,MAX_NEW_PER_SOURCE)]
    if ev['new_vs_master']<500 or ev['new_pct']<3:return 'watch',['low-incremental-value(%d new,%.1f%%)'%(ev['new_vs_master'],ev['new_pct'])]
    if ev['live_ratio_sample']<0.3 and ev['nxdomain_ratio_sample']>0.6:return 'watch',['mostly-dead-new-domains']
    return 'qualified',['ok']
def main():
    ap=argparse.ArgumentParser();ap.add_argument('--promote',action='store_true');ap.add_argument('--no-eval',action='store_true');ap.add_argument('--reclassify',action='store_true');a=ap.parse_args()
    reg=load_reg();S=reg['sources'];t0=time.time();hits=[]
    if a.reclassify:                       # re-apply the current verdict rules to stored evaluations (no network)
        for u,v in S.items():
            if v.get('status')=='managed' or 'eval' not in v:continue
            lic=str(v.get('meta',{}).get('license','')).lower();curated=v.get('meta',{}).get('trust_origin')=='curated-registry'
            st,why=verdict(v.get('trust',0),[],v['eval'],' '.join([str(v.get('path','')),str(v.get('repo','')),str(v.get('meta',{}).get('desc','')),str(v.get('meta',{}).get('tags',''))]))
            if st=='qualified' and not curated and lic not in OPEN_LIC:st,why='watch',['license-not-verified-open:%s'%(lic or 'none')]
            v['verdict_reasons']=why;v['qualified_runs']=v.get('qualified_runs',0) if st=='qualified' else 0
            v['status']='promotable' if st=='qualified' and v['qualified_runs']>=2 else st
        REG.write_text(json.dumps(reg,indent=1));report(reg,[]);return
    for sid,x in json.load(open('config/sources.json')).items():      # every managed source is tracked in the registry too
        S.setdefault(x['url'],{}).update(status='managed',source_id=sid,name=x['name'],origin=S.get(x['url'],{}).get('origin','managed'))
    for fn in (ch_github,ch_gitlab,ch_codeberg):
        try:fn(hits)
        except Exception as e:log('channel error',fn.__name__,str(e)[:80])
    # dedupe repos, trust-score, take the best N
    repos={}
    for h in hits:repos.setdefault((h['host'],h['full']),h)
    scored=[]
    for k,r in repos.items():
        sc,why,hard=trust(r);r['trust']=sc;r['why']=why;r['hard']=hard;scored.append(r)
    scored.sort(key=lambda r:-r['trust'])
    known_repos={v.get('repo') for v in S.values() if v.get('repo')}
    todo=[r for r in scored if not r['hard']][:MAX_REPOS]
    log('repos found',len(repos),'after trust gate',len(todo))
    evaluated=0;new_found=0
    cand=[]    # (key, record)
    cache=reg.setdefault('repos',{});gh_limited=False
    for r in todo:
        ck='%s:%s'%(r['host'],r['full']);c=cache.get(ck)
        if c and time.time()-c['ts']<6*86400:files,has_lic=[tuple(x) for x in c['files']],c['has_lic']
        elif r['host']=='github' and gh_limited:continue
        else:
            try:files,has_lic=pick_files(r)
            except RuntimeError as e:
                log('rate limit, skipping remaining tree lookups this run:',str(e)[:60]);gh_limited=True;continue
            cache[ck]={'ts':time.time(),'files':files,'has_lic':has_lic};time.sleep(1.5 if r['host']=='github' else .5)
        if r['host']!='github' and has_lic:r['license']=r['license'] or 'present-file'
        for path,size,raw in files:
            cand.append((raw,dict(origin=r['host']+'-search',repo='%s:%s'%(r['host'],r['full']),path=path,meta={k:r[k] for k in ('stars','forks','pushed','created','license','owner_type','desc','trust','why')},trust=r['trust'],size_hint=size)))
    for e in ch_registries():
        cand.append((e['url'],dict(origin=e['origin'],repo='registry:'+(e.get('home') or e['origin']),path=e['name'],meta={'tags':e.get('tags'),'trust_origin':'curated-registry'},trust=70,size_hint=0)))
    for url,rec in cand:
        if url in managed:S.setdefault(url,{}).update(status='managed',last_seen=NOW.isoformat());continue
        isnew=url not in S
        if isnew:S[url]={'first_seen':NOW.isoformat(),'status':'discovered','qualified_runs':0};new_found+=1
        S[url].update(rec);S[url]['last_seen']=NOW.isoformat()
    # evaluate: newest/unevaluated first, bounded
    pending=[u for u,v in S.items() if v.get('status')!='managed' and not a.no_eval and (v.get('status')=='discovered' or (NOW-dt.datetime.fromisoformat(v.get('evaluated',"2000-01-01T00:00:00+00:00"))).days>=6)]
    pending.sort(key=lambda u:(-S[u].get('trust',0),S[u].get('size_hint',0)))
    for u in pending[:MAX_EVAL]:
        v=S[u];name=hashlib.sha1(u.encode()).hexdigest()[:10]
        ev=evaluate(u,name);v['eval']=ev;v['evaluated']=NOW.isoformat();evaluated+=1
        lic=str(v['meta'].get('license','')).lower();curated=v['meta'].get('trust_origin')=='curated-registry'
        st,why=verdict(v['trust'],[],ev,' '.join([str(v.get('path','')),str(v.get('repo','')),str(v['meta'].get('desc','')),str(v['meta'].get('tags',''))]))
        if st=='qualified' and not curated and lic not in OPEN_LIC:st,why='watch',['license-not-verified-open:%s'%(lic or 'none')]   # unknown license cannot be activated
        v['verdict_reasons']=why;prev=v.get('status')
        v['qualified_runs']=(v.get('qualified_runs',0)+1) if st=='qualified' else 0
        v['status']='promotable' if st=='qualified' and v['qualified_runs']>=2 else st
        log('eval',u[:90],st,why[:2],{k:ev.get(k) for k in ('domains','new_vs_master','new_pct','live_ratio_sample','nxdomain_ratio_sample')})
    reg['runs'].append({'ts':NOW.isoformat(),'repos_found':len(repos),'repos_after_gate':len(todo),'urls_considered':len(cand),'new_urls':new_found,'evaluated':evaluated,'seconds':round(time.time()-t0)})
    reg['runs']=reg['runs'][-60:]
    promoted=[]
    if a.promote:
        for u,v in S.items():
            if v.get('status')=='promotable' and len(promoted)<MAX_PROMOTE:promoted.append(u)
        for u in promoted:promote(u,S[u])
    tmp=REG.with_suffix('.tmp');tmp.write_text(json.dumps(reg,indent=1));tmp.replace(REG)
    report(reg,promoted)
def promote(u,v):
    src=json.load(open('config/sources.json'));pol=json.load(open('config/policy.json'))
    sid='d'+hashlib.sha1(u.encode()).hexdigest()[:6]
    if sid in src:return
    Path('config/backup-promote').mkdir(exist_ok=True)
    for f in ('sources.json','policy.json','p2/source-manifest.sha'):
        Path('config/backup-promote/%s-%s'%(f.replace('/','_'),int(time.time()))).write_text(Path('config/'+f).read_text())
    src[sid]={'id':1920000000+int(sid[1:],16)%99999999,'name':'Discovered: %s'%v.get('path','')[:60],'url':u,'enabled':True,'convert':'plain'}
    pol[sid]={'hours':24,'group':'discovered'}
    Path('config/sources.json').write_text(json.dumps(src,indent=1));Path('config/policy.json').write_text(json.dumps(pol,indent=1))
    h=hashlib.sha256(Path('config/sources.json').read_bytes()).hexdigest();Path('config/p2/source-manifest.sha').write_text('%s  config/sources.json\n'%h)
    v['status']='active';v['source_id']=sid;v['promoted']=NOW.isoformat();log('PROMOTED',sid,u)
def report(reg,promoted):
    S=reg['sources'];c=collections.Counter(v.get('status') for v in S.values())
    lines=['# Source discovery report %s'%NOW.strftime('%Y-%m-%d'),'','Run: `%s`'%json.dumps(reg['runs'][-1]),'','Status counts: `%s`'%dict(c),'']
    lines+=['| status | origin | repo | file | trust | domains | new | new% | live | nx | reasons |','|---|---|---|---|---:|---:|---:|---:|---:|---:|---|']
    for u,v in sorted(S.items(),key=lambda kv:(kv[1].get('status')!='promotable',kv[1].get('status')!='qualified',-kv[1].get('trust',0))):
        if v.get('status')=='managed':continue
        e=v.get('eval',{});lines.append('| %s | %s | %s | %s | %s | %s | %s | %s | %s | %s | %s |'%(v.get('status'),v.get('origin'),v.get('repo','')[:40],str(v.get('path',''))[:30],v.get('trust',''),e.get('domains',''),e.get('new_vs_master',''),e.get('new_pct',''),e.get('live_ratio_sample',''),e.get('nxdomain_ratio_sample',''),'; '.join(v.get('verdict_reasons',[]))[:70]))
    if promoted:lines+=['','Promoted this run: '+', '.join(promoted)]
    Path('reports/discovery-%s.md'%NOW.strftime('%Y%m%d')).write_text('\n'.join(lines)+'\n');log('report written')
if __name__=='__main__':main()
