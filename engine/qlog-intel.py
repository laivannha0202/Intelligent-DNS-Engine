#!/usr/bin/python3
"""Query-log intelligence: finds UNBLOCKED household names that look like ad/tracker infrastructure.
Read-only. Never edits Master. Output: staging/qlog-candidates-<window>.csv (+ .json summary).
Windows: 24h / 72h / 7d (limited by what AdGuard Home retains in data/querylog.json).
Benchmark/own traffic is excluded by client IP (config/qlog-exclude-clients.txt, default loopback + VPS IPs).
A name becomes candidate level A only with >=2 independent strong signals; frequency alone is never a signal."""
import base64,collections,csv,datetime as dt,json,os,re,struct,sys
import idecfg
os.umask(0o077);os.chdir(idecfg.HOME)
LOG=idecfg.AGH+'/data/querylog.json'
WINDOWS={'24h':24,'72h':72,'7d':168}
EXC=set(l.strip() for l in open('config/qlog-exclude-clients.txt') if l.strip() and not l.startswith('#')) if os.path.exists('config/qlog-exclude-clients.txt') else idecfg.SELF_IPS
H=re.compile(r'^\|\|([a-z0-9][a-z0-9._-]*[a-z0-9])\^$')
rules=set();hostrules=set()
for l in open(idecfg.AGH+'/userfilters/validated.txt'):
    l=l.strip().lower();m=H.match(l)
    if m:rules.add(m[1])
    elif l.startswith('0.0.0.0 '):hostrules.add(l.split()[1])
def blocked(d):
    if d in hostrules:return True
    p=d.split('.');return any('.'.join(p[i:]) in rules for i in range(len(p)-1))
def apex(d):
    p=d.split('.');return '.'.join(p[-3:]) if len(p)>2 and p[-2] in('co','com','net','org','gov','edu','ac') and len(p[-1])==2 else '.'.join(p[-2:])
top=set(l.strip().split(',')[1].lower() for l in open('config/top20k.txt') if ',' in l)
rank={}
for l in open('config/top20k.txt'):
    q_=l.strip().split(',')
    if len(q_)==2:rank[q_[1].lower()]=int(q_[0])
# shared infrastructure / big first-party sites are never a 'tracker family' (CDN CNAME targets, search/cloud/OS vendors)
SHARED=set('cloudflare.net cloudflare.com akadns.net akamai.net akamaiedge.net edgesuite.net edgekey.net fastly.net cloudfront.net amazonaws.com azure.com azurefd.net azureedge.net trafficmanager.net msedge.net windows.net cloudapp.net herokudns.com google.com googleusercontent.com gstatic.com appspot.com b-cdn.net stackpathdns.com cdn77.org llnwd.net github.io pages.dev workers.dev netlify.app vercel.app web.app firebaseapp.com microsoft.com apple.com facebook.com tiktok.com xiaomi.com miui.com samsung.com'.split())
fam=collections.Counter(a for a in (apex(r) for r in rules) if a not in SHARED and rank.get(a,99999)>2000)   # apex -> blocked rules (tracker-family strength)
valid=set(l.split('\t')[1] for l in open('config/p2/valid.tsv') if '\t' in l)
ext=set()                                                   # external-list evidence (staging, multi-source consensus)
for f in ('staging/consensus3.json',):
    if os.path.exists(f):ext|=set(json.load(open(f)))
def parse_answer(b64):
    try:b=base64.b64decode(b64)
    except Exception:return []
    def name(o):
        parts=[];j=0
        while True:
            if o>=len(b) or j>40:return None,o
            n=b[o]
            if n==0:o+=1;break
            if n&0xC0==0xC0:
                p=((n&0x3F)<<8)|b[o+1];o+=2;r,_=name(p);parts.append(r or '');return '.'.join(x for x in parts if x),o
            parts.append(b[o+1:o+1+n].decode('ascii','replace'));o+=1+n;j+=1
        return '.'.join(parts),o
    try:
        qd,an=struct.unpack('>HH',b[4:8]);o=12
        for _ in range(qd):_,o=name(o);o+=4
        out=[]
        for _ in range(an):
            _,o=name(o);t,_,_,ln=struct.unpack('>HHIH',b[o:o+10]);o+=10
            if t==5:n,_=name(o);out.append(n.lower().rstrip('.'))
            o+=ln
        return out
    except Exception:return []
now=dt.datetime.now(dt.timezone.utc);rows=[]
entries=[]
for l in open(LOG,errors='replace'):
    try:x=json.loads(l)
    except ValueError:continue
    if x.get('IP') in EXC:continue
    entries.append(x)
if not entries:print('no household entries');sys.exit(0)
first=min(e['T'] for e in entries)
print('household entries',len(entries),'oldest',first)
for w,hrs in WINDOWS.items():
    cut=(now-dt.timedelta(hours=hrs)).strftime('%Y-%m-%dT%H:%M:%S')
    cov=first[:19]<=cut
    agg=collections.defaultdict(lambda:{'n':0,'clients':set(),'cn':set(),'t':collections.Counter()})
    for e in entries:
        if e['T'][:19]<cut or e.get('Result',{}).get('IsFiltered'):continue
        q=e['QH'].lower().rstrip('.')
        if not re.fullmatch(r'[a-z0-9_.-]+\.[a-z]{2,}',q):continue
        a=agg[q];a['n']+=1;a['clients'].add(e['IP']);a['t'][e['T'][:13]]+=1
        for c in parse_answer(e.get('Answer','')):a['cn'].add(c)
    out=[]
    for q,a in agg.items():
        if q in valid:continue
        sig=[]
        cn_blocked=[c for c in a['cn'] if blocked(c)]
        if cn_blocked:sig.append('cname-target-blocked-but-not-uncloaked:'+cn_blocked[0])   # strong
        tgt=[c for c in a['cn'] if fam[apex(c)]>=20 and not blocked(c)]
        if tgt:sig.append('cname-into-tracker-family:'+tgt[0])                              # strong
        if q in ext:sig.append('multi-list-consensus')                                       # strong
        if fam[apex(q)]>=20 and apex(q) not in SHARED and not blocked(q):sig.append('sibling-of-tracker-family:%s(%d rules)'%(apex(q),fam[apex(q)]))  # medium
        if not sig:continue
        strong=sum(s.startswith(('cname-','multi-list')) for s in sig)
        level='A' if strong>=2 else 'B' if strong==1 else 'C'
        risk=[]
        if apex(q) in top or q in top:risk.append('top20k-apex')
        out.append([level,q,a['n'],len(a['clients']),';'.join(sig),';'.join(risk),'|'.join(sorted(a['cn']))[:120]])
    out.sort(key=lambda r:(r[0],-r[2]))
    p='staging/qlog-candidates-%s.csv'%w
    with open(p,'w',newline='') as f:
        c=csv.writer(f);c.writerow(['level','name','queries','clients','signals','risk','cname_chain']);c.writerows(out)
    print(w,'covered' if cov else 'PARTIAL (log shorter than window)','unblocked names',len(agg),'candidates',len(out),'levelA',sum(r[0]=='A' for r in out),'->',p)
print('Candidates are never auto-applied; promote only after false-positive review (see PLAYBOOK in report).')
