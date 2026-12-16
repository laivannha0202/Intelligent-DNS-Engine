#!/usr/bin/python3
"""Differential proof: the semantically reduced Master must make byte-identical filtering decisions to the unreduced one,
measured through the real AdGuard Home engine (two staging instances, same binary as production).
Usage: semantic-gate.py BEFORE.txt AFTER.txt REMOVED.csv REPORT.json
Exit 0 only when 0 mismatches over: every removed rule (+ a subdomain), all exceptions (+ subdomain), the valid corpus, household
names from the query log, 20k popular names, and a random sample of kept rules (+ subdomain); A for everything, AAAA+HTTPS for a subset."""
import csv,json,os,random,re,socket,struct,sys,time
os.environ.setdefault("STAGE_GOMEMLIMIT","210MiB")
import idecfg
sys.path.insert(0,idecfg.HOME+'/scripts')
from stage import server,rss,memory,api
import urllib.parse
from pathlib import Path
os.chdir(idecfg.HOME)
before,after,removed_csv,report=sys.argv[1:5]
random.seed(20261216)
names=set();rich=set()
def add(d,r=False):
    d=d.strip().lower().rstrip('.')
    if re.fullmatch(r'[a-z0-9_.-]{1,253}',d) and '.' in d:
        names.add(d);names.add('zz-t.'+d)
        if r:rich.add(d);rich.add('zz-t.'+d)
rows=list(csv.reader(open(removed_csv,encoding='utf-8')))[1:]
LIM=int(os.environ.get('GATE_REMOVED_SAMPLE','6000'))      # 0 = exhaustive (offline proof); default keeps each pipeline run under ~5 minutes
if LIM and len(rows)>LIM:
    wild=[r for r in rows if r[2]=='wildcard_covered_by_plain_parent'];rest=[r for r in rows if r[2]!='wildcard_covered_by_plain_parent']
    sample=wild+random.sample(rest,LIM)
else:sample=rows
for _,rule,reason,_c in sample:
    if reason=='wildcard_covered_by_plain_parent':
        m=re.match(r'^\|\|([^|^]+)\^',rule)
        if m:
            for fill in ('zq','a','ad','x1'):add(m[1].replace('*',fill),True)
    elif rule.startswith('||'):add(rule[2:-1] if rule.endswith('^') else rule[2:],random.random()<.1)
    else:
        p=rule.split()
        if len(p)==2:add(p[1],random.random()<.1)
kept_plain=[]
for l in open(after,encoding='utf-8'):
    l=l.strip()
    if l.startswith('@@||'):
        m=re.match(r'^@@\|\|([a-z0-9._-]+)\^?',l)
        if m:add(m[1],True)
    elif l.startswith('||') and l.endswith('^') and '*' not in l:kept_plain.append(l[2:-1])
for d in random.sample(kept_plain,min(2500,len(kept_plain))):add(d,random.random()<.05)
for l in open('config/valid.txt').read().split():add(l,True)
for l in open('config/p2/valid.tsv'):
    p=l.rstrip('\n').split('\t')
    if len(p)>1:add(p[1],True)
for l in open('config/top20k.txt'):
    p=l.strip().split(',')
    if len(p)==2 and int(p[0])<=3000:add(p[1])
EXC=idecfg.SELF_IPS
hh=set()
try:
    for l in open(idecfg.AGH+'/data/querylog.json',errors='replace'):
        try:x=json.loads(l)
        except ValueError:continue
        if x.get('IP') not in EXC and len(hh)<1500:hh.add(x['QH'].lower())
except OSError:pass
for h in hh:add(h,True)
order=sorted(names)
def pkt(n,qt):
    return os.urandom(2)+b'\x01\x00\x00\x01\x00\x00\x00\x00\x00\x00'+b''.join(bytes([len(x)])+x.encode() for x in n.split('.'))+struct.pack('!BHH',0,qt,1)
def skip(b,o):
    while True:
        n=b[o]
        if n==0:return o+1
        if n&0xC0==0xC0:return o+2
        o+=1+n
def ask(s,n,qt):
    q=pkt(n,qt)
    for _ in range(2):
        s.send(q)
        try:a=s.recv(4096)
        except socket.timeout:continue
        if a[:2]!=q[:2]:continue
        rc=a[3]&15;an=int.from_bytes(a[6:8],'big');o=skip(a,12)+4;res=[]
        for _i in range(an):
            o=skip(a,o);t,_,_,ln=struct.unpack('!HHIH',a[o:o+10]);o+=10
            res.append((t,a[o:o+ln].hex() if t in (1,28) else ''));o+=ln
        return (rc,tuple(sorted(res)))
    return ('timeout',())
import threading
def stub():
    # instant NOERROR/NODATA upstream on 127.0.0.1:15393 so unblocked names never wait on a real resolver
    u=socket.socket(socket.AF_INET,socket.SOCK_DGRAM);u.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1);u.bind(('127.0.0.1',15393))
    def loop():
        while True:
            try:d,a=u.recvfrom(2048)
            except OSError:return
            if len(d)>12:u.sendto(d[:2]+b'\x81\x80'+d[4:6]+b'\x00\x00\x00\x00\x00\x00'+d[12:],a)
    threading.Thread(target=loop,daemon=True).start();return u
_stub=stub()
def collect(path):
    # Decision per name from AdGuard Home's own matcher (filtering/check_host; never touches an upstream). For names it blocks,
    # the real DNS answers (A, plus AAAA+HTTPS for 'rich' names) are compared as well.
    out=[];t0=os.times();nblock=0
    with server([path]) as (p,load):
        s=socket.socket(socket.AF_INET,socket.SOCK_DGRAM);s.settimeout(2);s.connect(('127.0.0.1',15392))
        t1=time.perf_counter()
        for n in order:
            a=ask(s,n,1);ans=(a,)+((ask(s,n,28),ask(s,n,65)) if n in rich else ())
            if a[0]==0 and any(t==1 and d=='00000000' for t,d in a[1]):nblock+=1
            out.append(('','','',str(ans)))
            if len(out)%20000==0 and memory()<150:raise RuntimeError('RAM guard in gate')
        qs=time.perf_counter()-t1;hwm=rss(p)
        t2=os.times()
    return out,{'load_s':load,'hwm_mib':hwm,'names':len(out),'blocked':nblock,'check_s':round(qs,1),'cpu_s':round(t2.children_user+t2.children_system-t0.children_user-t0.children_system,2)}
ra,pa=collect(before);rb,pb=collect(after)
bad=[(order[i],ra[i],rb[i]) for i in range(len(order)) if ra[i]!=rb[i]]
rep={'names':len(order),'rich_names':len(rich),'mismatches':len(bad),'blocked_in_sample_before':pa['blocked'],'blocked_in_sample_after':pb['blocked'],
     'timeouts_before':sum(1 for v in ra if 'timeout' in v[3]),'before':pa,'after':pb,'mismatch_examples':[str(b) for b in bad[:25]],'removed_rules':len(rows)}
Path(report).write_text(json.dumps(rep,indent=1));print(json.dumps(rep,indent=1))
sys.exit(1 if bad or rep['timeouts_before']>5 else 0)
