#!/usr/bin/python3
from stage import *
import collections,hashlib,re
phase=sys.argv[1]
if not re.fullmatch(r'[a-z0-9-]{2,40}',phase):sys.exit(64)
# No private names or threat-feed entries are sent to a public resolver.
import idecfg
addr=idecfg.DNS_ADDR;cases=[h for h in valid if h!='gateway.push.apple.com']+['api.push.apple.com']
def vm():return {x.split()[0]:int(x.split()[1]) for x in open('/proc/vmstat') if x.split()[0] in ('pswpin','pswpout','oom_kill')}
def usage():
 pid=int(sp.check_output(['systemctl','show','AdGuardHome','-p','MainPID','--value']));path=Path('/proc/%d'%pid)
 m={x.split(':')[0]:int(x.split()[1]) for x in (path/'status').read_text().splitlines() if x.startswith(('VmRSS','VmHWM'))};m.update(vm());m['cpu_s']=sum(map(int,(path/'stat').read_text().split()[13:15]))/os.sysconf('SC_CLK_TCK');m['available']=memory();return m
report=Path('benchmarks/p2');report.mkdir(parents=True,exist_ok=True);start=usage();rows=[]   # absent on hosts that never ran the initial load: its absence must not reject a good candidate
for i in range(3):
 for h in cases:
  ms,r,n=query(h,53,addr);rows.append([i,h,ms,r,n]);time.sleep(.055)
with (report/(phase+'.csv')).open('w') as f:
 w=csv.writer(f);w.writerow('round host ms rcode answers'.split());w.writerows(rows)
rr=[]
for h in ['www.youtube.com','www.facebook.com','www.tiktok.com','www.google.com','chat.zalo.me','www.apple.com','www.vietcombank.com.vn','www.microsoft.com','vnexpress.net','shopee.vn']:
 for typ in ['A','AAAA','HTTPS','SVCB','CNAME']:
  code={'HTTPS':'TYPE65','SVCB':'TYPE64'}.get(typ,typ)
  a=sp.run(['dig','@'+addr,h,code,'+time=3','+tries=1','+noall','+comments','+answer'],capture_output=True,text=True,timeout=6);status=re.search('status: ([A-Z]+)',a.stdout);answer=[x for x in a.stdout.splitlines() if x and not x.startswith(';')];rr.append([h,typ,status[1] if status else 'ERROR',len(answer),' '.join(x.split()[-1] for x in answer if 'CNAME' in x)]);time.sleep(.14)
with (report/(phase+'-rr.csv')).open('w') as f:
 w=csv.writer(f);w.writerow(['host','type','status','records','cname']);w.writerows(rr)
blocked=[]
for h in ads:
 ans=sp.run(['dig','@'+addr,h,'A','+short','+time=3','+tries=1'],capture_output=True,text=True,timeout=5);blocked.append('0.0.0.0' in ans.stdout.splitlines());time.sleep(.12)
protocols={}
for scheme in (('tls','https','quic') if idecfg.TLS_HOST else ()):
 url=scheme+'://'+idecfg.TLS_HOST+('/dns-query' if scheme=='https' else '')
 with server(target=url) as (p,t):
  samples=[]
  for h in ['example.com','www.google.com','www.facebook.com','www.youtube.com','www.tiktok.com','vnexpress.net']:
   ms,r,n=query(h);samples.append((ms,r,n));time.sleep(.16)
  protocols[scheme]=[sum(bool(r or not n) for ms,r,n in samples),*summary([ms for ms,r,n in samples])]
end=usage();warm=[x for x in rows if x[0]];result=dict(start=start,end=end,all=summary([x[2] for x in rows]),warm=summary([x[2] for x in warm]),errors=sum(bool(x[3] or not x[4]) for x in rows),servfail=sum(x[3]==2 for x in rows),timeouts=sum(x[3]==-1 for x in rows),rr=dict(collections.Counter(x[2] for x in rr)),blocked=blocked,protocols=protocols)
print(result,flush=True);(report/(phase+'.json')).write_text(json.dumps(result,indent=2))
if any(v[0] for v in protocols.values()) or end['oom_kill']>start['oom_kill'] or end['available']<185 or result['errors'] or not all(blocked[:2]):raise RuntimeError('endpoint guard')
if phase=='refresh':
 ref_path=report/'before.json'
 if not ref_path.exists():   # hosts installed by installer/install.sh never ran the legacy 'before' measurement: this first healthy measurement (all endpoint guards above passed) becomes the reference
  ref_path.write_text(json.dumps(dict(result,blocked=blocked),indent=2));print('no reference found: baseline established from this measurement',flush=True)
 reference=json.loads(ref_path.read_text())
 if any(x and not y for x,y in zip(reference['blocked'],blocked)) or result['warm'][1]>max(5,reference['warm'][1]*3) or result['warm'][2]>max(80,reference['warm'][2]*4):raise RuntimeError('refresh regression')
if phase=='after':
 before=json.loads((report/'before.json').read_text())
 if result['warm'][2]>max(12,before['warm'][2]*2) or result['warm'][3]>max(100,before['warm'][3]*2) or any(x and not y for x,y in zip(before['blocked'],blocked)):raise RuntimeError('latency/block regression')
