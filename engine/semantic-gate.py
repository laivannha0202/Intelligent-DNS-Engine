#!/usr/bin/python3
"""Differential proof: the semantically reduced Master must make byte-identical filtering decisions to the unreduced one,
measured through the real AdGuard Home engine (two staging instances, same binary as production).
Usage: semantic-gate.py BEFORE.txt AFTER.txt REMOVED.csv REPORT.json
Require complete matching answers for sampled removals, wildcard probes, exceptions, valid and household names,
top 3000 and sampled kept rules. A for everything, AAAA+HTTPS for the rich subset."""
import csv,gc,json,os,random,re,socket,struct,sys,tempfile,time
os.environ.setdefault("STAGE_GOMEMLIMIT","210MiB")
import idecfg
sys.path.insert(0,idecfg.HOME+'/scripts')
from stage import server,rss,memory,api,Deferred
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
rows=list(csv.reader(open(removed_csv,encoding='utf-8')))[1:];rows_n=len(rows)
LIM=int(os.environ.get('GATE_REMOVED_SAMPLE','6000'))      # 0 = exhaustive (offline proof); default keeps each pipeline run under ~5 minutes
if LIM and len(rows)>LIM:
    wild=[r for r in rows if r[2]=='wildcard_covered_by_plain_parent'];rest=[r for r in rows if r[2]!='wildcard_covered_by_plain_parent']
    sample=wild+random.sample(rest,min(LIM,len(rest)))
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
def plain_kept(l):return l.startswith('||') and l.endswith('^') and '*' not in l
# A dropped exception must still contribute probes even when absent from AFTER.
n_plain=0
for is_after,path in enumerate((before,after)):
    with open(path,encoding='utf-8') as rules:
        for line in rules:
            l=line.strip()
            if l.startswith('@@||'):
                m=re.match(r'^@@\|\|([a-zA-Z0-9._*-]+)',l)
                if not m:raise ValueError('unsupported exception probe')
                host=m[1]
                for fill in (('zq','a','ad','x1') if '*' in host else ('',)):
                    add(host.replace('*',fill),True)
            elif is_after and plain_kept(l):n_plain+=1
# Same uniform 2,500-rule sample as before (random.sample over the same population gives the same picks for a list and for a range),
# but the ~570k-entry list of kept rules is no longer held in RAM: pick indices first, then read just those lines.
picks=random.sample(range(n_plain),min(2500,n_plain));want=set(picks);got={};n=0
for l in open(after,encoding='utf-8'):
    l=l.strip()
    if l.startswith('@@||'):continue
    if plain_kept(l):
        if n in want:got[n]=l[2:-1]
        n+=1
for j in picks:add(got[j],random.random()<.05)
del got,want,picks,rows,sample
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
        if x.get('IP') not in EXC:hh.add(x['QH'].lower())
        if len(hh)>=1500:break                     # enough household names: stop reading the (tens of MiB) log
except OSError:pass
for h in hh:add(h,True)
order=sorted(names);del names;gc.collect()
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
    s.send(q)
    a=s.recv(65535)
    if a[:2]!=q[:2]:raise ValueError('wrong DNS transaction')
    if len(a)<len(q) or a[2]&0x82!=0x80 or a[4:6]!=q[4:6] or a[12:len(q)]!=q[12:]:
        raise ValueError('incomplete or unrelated DNS response')
    rc=a[3]&15
    if rc not in (0,3):raise ValueError('staging DNS error: %d'%rc)
    an=int.from_bytes(a[6:8],'big');o=len(q);res=[]
    for _i in range(an):
        o=skip(a,o);t,_,_,ln=struct.unpack('!HHIH',a[o:o+10]);o+=10
        if o+ln>len(a) or (t==1 and ln!=4) or (t==28 and ln!=16):raise ValueError('incomplete DNS answer')
        res.append((t,a[o:o+ln].hex()));o+=ln
    return (rc,tuple(sorted(res)))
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
CHUNK=max(500,int(os.environ.get('GATE_CHUNK','4000')))   # names answered per staging instance
def collect(path):
    # Compare actual DNS answers against a deterministic loopback upstream.
    # Bound staging heap growth by recycling the process, not by shrinking the corpus.
    fd,ans_path=tempfile.mkstemp(dir=work,suffix='.ans');nblock=n_out=0;hwm=0;load_first=None;qs=0.0;cpu=0.0
    with os.fdopen(fd,'w',encoding='utf-8') as af:
        for lo in range(0,len(order),CHUNK):
            with server([path]) as (p,load):
                load_first=load if load_first is None else load_first
                s=socket.socket(socket.AF_INET,socket.SOCK_DGRAM);s.settimeout(2);s.connect(('127.0.0.1',15392))
                t0=os.times();t1=time.perf_counter()
                for n in order[lo:lo+CHUNK]:
                    a=ask(s,n,1);ans=(a,)+((ask(s,n,28),ask(s,n,65)) if n in rich else ())
                    if a[0]==0 and any(t==1 and d=='00000000' for t,d in a[1]):nblock+=1
                    af.write(str(ans)+'\n');n_out+=1
                    if n_out%20000==0 and memory()<150:raise Deferred('RAM guard in gate: MemAvailable %d MiB < 150 MiB'%memory())
                qs+=time.perf_counter()-t1;hwm=max(hwm,rss(p))
                s.close()
            t2=os.times();cpu+=t2.children_user+t2.children_system-t0.children_user-t0.children_system   # after the instance exited: its CPU time is only charged then
    return ans_path,{'load_s':load_first,'hwm_mib':hwm,'names':n_out,'blocked':nblock,'check_s':round(qs,1),'cpu_s':round(cpu,2),'instances':-(-len(order)//CHUNK)}
bad=0;examples=[]
with tempfile.TemporaryDirectory(dir=Path(report).resolve().parent) as work:
    ra,pa=collect(before);rb,pb=collect(after)
    with open(ra,encoding='utf-8') as fa,open(rb,encoding='utf-8') as fb:
        for name in order:
            la,lb=fa.readline(),fb.readline()
            if not la.endswith('\n') or not lb.endswith('\n'):raise ValueError('short answer file')
            if la!=lb:
                bad+=1
                if len(examples)<25:examples.append(str((name,la.strip(),lb.strip())))
        if fa.read(1) or fb.read(1):raise ValueError('extra answers')
rep={'names':len(order),'rich_names':len(rich),'mismatches':bad,'blocked_in_sample_before':pa['blocked'],'blocked_in_sample_after':pb['blocked'],
     'timeouts_before':0,'before':pa,'after':pb,'mismatch_examples':examples,'removed_rules':rows_n}
Path(report).write_text(json.dumps(rep,indent=1));print(json.dumps(rep,indent=1))
sys.exit(1 if bad or not order else 0)
